"""Before the strong-tier exploration agent starts, Jev picks the homepage links that present the company's people, and the
extractor ``find_people`` uses reads them (``people._owner_from_chosen_pages``). The agent runs only when nobody is found."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.models import BuyingRole, Company, GoalSpec
from phiuto.people import _PEOPLE_LINKS_ASKED, _PEOPLE_PAGES_OPENED, explore_for_person
from phiuto.qualify import Assessed
from phiuto.llm import LLMFatal, LLMUnavailable
from phiuto.schemas import PeopleOut, PersonMentionsOut, PersonOut

TEAM = ('<html><body><main><div class="team"><div class="card"><h3>Lina Holm</h3><p>Produktionschef</p></div>'
        '<div class="card"><h3>Per Ekström</h3><p>Inköpschef</p></div></div></main></body></html>')
NOBODY = "<html><body><main><p>Vi är ett litet företag som tillverkar saker i Hallsta sedan 1974.</p></main></body></html>"
BYSTANDERS = ('<html><body><main><div class="team"><div class="card"><h3>Per Ekström</h3><p>Inköpschef</p></div>'
              '</div></main></body></html>')


def fetched(url: str, html: str) -> FetchResult:
    return FetchResult(url=url, final_url=url, status=200, html=html, fetched_at="2026-10-11T00:00:00Z")


def home_page(*links: tuple[str, str]) -> FetchResult:
    anchors = "".join(f'<a href="{href}">{text}</a>' for href, text in links)
    return fetched("https://acme.example/", f"<html><body><main><p>Acme AB tillverkar saker.</p></main><nav>{anchors}</nav></body></html>")


class Gateway:
    def __init__(self, pages: dict[str, str]) -> None:
        self.pages, self.fetched = pages, []

    async def fetch(self, url: str, **_kw) -> FetchResult:
        self.fetched.append(url)
        if url in self.pages:
            return fetched(url, self.pages[url])
        return FetchResult(url=url, final_url=url, status=404, outcome="error")


class FakeJev:
    def __init__(self, answer) -> None:
        self.answer, self.requests = answer, []

    async def evaluate_nouls(self, state, propositions, **kw):
        self.requests.append((state, propositions))
        (_label, rows), = state.items()
        return {rid: self.answer(rows[rid]) for rid in propositions}


class Llm:
    meter = SimpleNamespace(exhausted=False, note_spend=lambda *a, **k: None)

    def __init__(self, *, people: list[PersonOut] | None = None, fail: Exception | None = None) -> None:
        self.agent_calls = 0
        self.people, self.fail = people or [], fail

    async def agent(self, *a, **k):
        self.agent_calls += 1
        return PersonMentionsOut(mentions=[]), []

    async def structured(self, seam, *a, **k):
        assert seam == "page.find_people", seam              # the extractor's own fallback for a page that is not a card grid
        if self.fail is not None:
            raise self.fail
        return PeopleOut(people=self.people)


def build(tmp_path: Path, gateway: Gateway, jev, *, links, smap=None, pages=None, llm: Llm | None = None, **settings):
    events: list = []
    store = SimpleNamespace(add_event=lambda run_id, kind, message, data: events.append((kind, message, data)),
                            is_erased=lambda *a, **k: False, drop_payload=lambda *a: None)
    llm = llm or Llm()
    ctx = Ctx(run_id="r", s=Settings(**{"offline": True, "data_dir": tmp_path, "use_jev": True, **settings}),
              store=store, gw=gateway, llm=llm, jev=jev)                                  # type: ignore[arg-type]
    home = home_page(*links)
    company = Company(id="c", name="Acme AB", domain="acme.example", website="https://acme.example/")
    goal = GoalSpec(statement="", persona=[BuyingRole(function="Production", titles=["Produktionschef"])])
    assessed = Assessed(company=company, criteria=[], home=home, pages=pages if pages is not None else [home], smap=smap or {})
    return ctx, goal, assessed, llm, events


def explore(ctx, goal, assessed):
    return asyncio.run(explore_for_person(ctx, goal, assessed))


MOT_OSS = lambda row: 0.95 if "Möt oss" in row["text"] else 0.05          # noqa: E731
LINKS = (("/mot-oss", "Möt oss"), ("/produkter", "Produkter"), ("/kontakt", "Kontakt"), ("https://other.example/team", "Team elsewhere"))


def test_a_team_page_the_vocabulary_does_not_know_is_found_without_the_agent(tmp_path: Path):
    gateway, jev = Gateway({"https://acme.example/mot-oss": TEAM}), FakeJev(MOT_OSS)
    ctx, goal, assessed, llm, events = build(tmp_path, gateway, jev, links=LINKS)
    owner = explore(ctx, goal, assessed)
    assert owner is not None and owner.name == "Lina Holm" and owner.title == "Produktionschef"
    assert owner.evidence[0].url == "https://acme.example/mot-oss" and owner.evidence[0].source_kind == "company_site"
    assert llm.agent_calls == 0 and gateway.fetched == ["https://acme.example/mot-oss"]
    (state, propositions), = jev.requests
    assert set(state["links"]["l0"]) == {"text", "path"} and "other.example" not in str(state)       # only the company's own site
    assert propositions["l0"].startswith("The link `links.l0`")
    d = next(data for kind, _m, data in events if data.get("seam") == "people.page_choice")
    assert d["target"] == "acme.example" and d["verdict"] == "1 opened, owner" and d["confidence"] == 0.95


CEO_ONLY = "<html><body><main><p>Vår VD Anna Berg leder bolaget sedan 2019. Anna Berg, VD.</p></main></body></html>"
CEO = PersonOut(name="Anna Berg", title="VD", function="other", seniority="executive", work_email="", source_url="")


def test_a_page_that_names_only_the_ceo_is_a_fallback_not_an_answer_and_the_agent_still_runs(tmp_path: Path):
    """No person in the role the seller sells to: the CEO "likely decides" is an assumption (``people._select``'s fallback), and
    the exploration agent exists to do better than that. The shortcut must not stop the search at it."""
    gateway = Gateway({"https://acme.example/mot-oss": CEO_ONLY})
    ctx, goal, assessed, llm, _events = build(tmp_path, gateway, FakeJev(MOT_OSS), links=LINKS, llm=Llm(people=[CEO]))
    assert explore(ctx, goal, assessed) is None
    assert llm.agent_calls == 1 and gateway.fetched == ["https://acme.example/mot-oss"]


def test_a_refused_model_call_while_reading_the_chosen_page_costs_the_shortcut_not_the_company(tmp_path: Path):
    gateway = Gateway({"https://acme.example/mot-oss": CEO_ONLY})
    ctx, goal, assessed, llm, events = build(tmp_path, gateway, FakeJev(MOT_OSS), links=LINKS, llm=Llm(fail=LLMUnavailable()))
    assert explore(ctx, goal, assessed) is None and llm.agent_calls == 1
    assert any(kind == "warn" and "Jev chose" in message for kind, message, _data in events)


def test_a_model_service_that_refuses_the_run_still_ends_it(tmp_path: Path):
    class Fatal(LLMFatal):
        pass

    gateway = Gateway({"https://acme.example/mot-oss": CEO_ONLY})
    ctx, goal, assessed, llm, _events = build(tmp_path, gateway, FakeJev(MOT_OSS), links=LINKS, llm=Llm(fail=Fatal()))
    with pytest.raises(LLMFatal):
        explore(ctx, goal, assessed)


def test_when_jev_sees_no_people_page_the_agent_starts_as_it_always_did(tmp_path: Path):
    gateway = Gateway({})
    ctx, goal, assessed, llm, events = build(tmp_path, gateway, FakeJev(lambda row: 0.1), links=LINKS)
    assert explore(ctx, goal, assessed) is None
    assert llm.agent_calls == 1 and gateway.fetched == []
    assert next(data for _k, _m, data in events if data.get("seam") == "people.page_choice")["verdict"] == "none chosen"


def test_a_chosen_page_that_names_nobody_for_the_role_falls_through_to_the_agent(tmp_path: Path):
    for html in (NOBODY, BYSTANDERS):
        gateway = Gateway({"https://acme.example/mot-oss": html})
        ctx, goal, assessed, llm, _events = build(tmp_path, gateway, FakeJev(MOT_OSS), links=LINKS)
        assert explore(ctx, goal, assessed) is None
        assert llm.agent_calls == 1 and gateway.fetched == ["https://acme.example/mot-oss"]


def test_an_unfetchable_chosen_page_costs_nothing_but_the_fetch(tmp_path: Path):
    ctx, goal, assessed, llm, _events = build(tmp_path, Gateway({}), FakeJev(MOT_OSS), links=LINKS)
    assert explore(ctx, goal, assessed) is None and llm.agent_calls == 1


def test_no_more_than_two_pages_are_opened(tmp_path: Path):
    links = tuple((f"/sida-{i}", f"Möt oss {i}") for i in range(6))
    gateway = Gateway({})
    ctx, goal, assessed, _llm, _events = build(tmp_path, gateway, FakeJev(lambda row: 0.9), links=links)
    explore(ctx, goal, assessed)
    assert len(gateway.fetched) == _PEOPLE_PAGES_OPENED == 2


@pytest.mark.parametrize("probability,opened", [(0.79, 0), (0.6, 0), (0.8, 1), (0.95, 1)])
def test_a_page_is_opened_only_on_a_clear_yes_never_on_unsure(tmp_path: Path, probability, opened):
    gateway = Gateway({})
    ctx, goal, assessed, _llm, _events = build(tmp_path, gateway, FakeJev(lambda row: probability), links=(("/kanske", "Kanske"),))
    explore(ctx, goal, assessed)
    assert len(gateway.fetched) == opened


def test_a_link_already_read_or_already_named_a_team_page_is_not_asked_about(tmp_path: Path):
    about = fetched("https://acme.example/om-oss", NOBODY)
    jev = FakeJev(MOT_OSS)
    ctx, goal, assessed, _llm, _events = build(
        tmp_path, Gateway({}), jev, links=(("/om-oss", "Om oss"), ("/team", "Team"), ("/mot-oss", "Möt oss"), ("/ny", "Ny")),
        smap={"team": ["https://acme.example/team"]}, pages=[home_page(), about])
    explore(ctx, goal, assessed)
    (state, _p), = jev.requests
    assert [row["path"] for row in state["links"].values()] == ["/mot-oss", "/ny"]


def test_at_most_twenty_four_links_are_put_to_jev_in_two_requests(tmp_path: Path):
    links = tuple((f"/sida-{i}", f"Sida {i}") for i in range(60))
    jev = FakeJev(lambda row: 0.1)
    ctx, goal, assessed, _llm, _events = build(tmp_path, Gateway({}), jev, links=links)
    explore(ctx, goal, assessed)
    assert sum(len(s["links"]) for s, _p in jev.requests) == _PEOPLE_LINKS_ASKED == 24 and len(jev.requests) == 2


@pytest.mark.parametrize("why,jev,settings", [
    ("no client", None, {}),
    ("Jev switched off", FakeJev(MOT_OSS), {"use_jev": False}),
    ("this use switched off", FakeJev(MOT_OSS), {"jev_people_links": False}),
])
def test_without_jev_nothing_changes_and_the_agent_runs(tmp_path: Path, why, jev, settings):
    gateway = Gateway({"https://acme.example/mot-oss": TEAM})
    ctx, goal, assessed, llm, _events = build(tmp_path, gateway, jev, links=LINKS, **settings)
    assert explore(ctx, goal, assessed) is None, why
    assert llm.agent_calls == 1 and gateway.fetched == [] and (jev is None or jev.requests == [])


def test_a_site_with_no_links_left_to_ask_about_starts_the_agent_without_a_request(tmp_path: Path):
    jev = FakeJev(MOT_OSS)
    ctx, goal, assessed, llm, _events = build(tmp_path, Gateway({}), jev, links=(("https://other.example/", "Elsewhere"),))
    assert explore(ctx, goal, assessed) is None and llm.agent_calls == 1 and jev.requests == []


def test_a_failing_jev_leaves_the_exploration_exactly_as_it_was(tmp_path: Path):
    class Down:
        async def evaluate_nouls(self, *a, **k):
            raise RuntimeError("the service is down")

    ctx, goal, assessed, llm, _events = build(tmp_path, Gateway({"https://acme.example/mot-oss": TEAM}), Down(), links=LINKS)
    assert explore(ctx, goal, assessed) is None and llm.agent_calls == 1
