"""The public scout listens: the owner's marks on a company, "scout again" for companies not yet shown, the
company-shaped inputs beside the brief, and the attribution an open dataset asks for.

Offline fixture web, OfflineLLM, no network, no key; every address is from the documentation ranges and every company
and person is invented."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from phiuto import auth, extras, marks, publicview, scoutbrief
from phiuto.auth import RateLimiter
from phiuto.deliver import to_csv, to_html
from phiuto.models import Company, Lead, ProductModel, RunOptions, RunResult
from phiuto.moderation import CHECKED_PATHS, ModerationRun
from phiuto.scoutbrief import NOT_FIT_REASONS, NOT_FOR, CompanyInputs
from phiuto.store import Store
from phiuto.understand import compile_goal
from tests.conftest import CSRF, SITE, FakeClock
from tests.test_moderation import HARASS, _client, _fixture, _ok
from tests.test_public_api import (NEIGHBOUR, NOT_FOUND, VISITOR, events_text, finish, scout,  # noqa: F401
                                   settings_for, start, started, tokens_left)
from tests.test_public_mode import held, public_runs, ws_dirs
from tests.test_publicview import TOKEN, hosted_row


def _feedback(client, token: str, lead_id: str, body: dict, *, key: str | None, visitor: str = VISITOR):
    headers = {**CSRF, "X-Test-Client": visitor, **({} if key is None else {"X-Phiuto-Delete": key})}
    return client.post(f"/api/public/runs/{token}/leads/{lead_id}/feedback", json=body, headers=headers)


def _view(client, token: str) -> dict[str, Any]:
    return client.get(f"/api/public/runs/{token}").json()


def _finished(client, **kwargs: Any) -> tuple[str, str, list[dict]]:
    """A scout that ran to its end: its share token, its delete token and the leads its page shows."""
    made = started(client, **kwargs)
    finish(client, made["id"])
    return made["id"], made["delete_token"], _view(client, made["id"])["result"]["leads"]


def _stored(client, token: str) -> tuple[str, dict[str, Any], list[marks.MarkEvent]]:
    """The scout's workspace id, its stored row and its current marks — read from its own database."""
    ws_id, run_id = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        return ws_id, store.get_run(run_id), marks.current(store, run_id)


def _domains(leads: list[dict]) -> list[str]:
    return [lead["company"]["domain"] for lead in leads]


def _everything_a_link_holder_reads(client, token: str) -> str:
    said = [json.dumps(_view(client, token), ensure_ascii=False), events_text(client, token)]
    said += [client.get(f"/api/public/runs/{token}/export/{fmt}").text for fmt in ("json", "csv", "html")]
    return "\n".join(said)


# ── marks ────────────────────────────────────────────────────────────────────


def test_the_owner_marks_a_company_and_the_mark_lives_and_dies_with_the_scout(scout, tmp_path):
    client = scout()
    token, key, leads = _finished(client)
    first = leads[0]["id"]
    before = _view(client, token)

    answer = _feedback(client, token, first, {"mark": "good_fit"}, key=key)
    assert (answer.status_code, answer.content) == (204, b"")
    assert [(m.lead_id, m.mark, m.reason) for m in _stored(client, token)[2]] == [(first, "good_fit", "")]

    assert _feedback(client, token, first, {"mark": "bad_fit", "reason": "wrong_sector"}, key=key).status_code == 204
    ws_id, _row, current = _stored(client, token)
    assert [(m.lead_id, m.mark, m.reason) for m in current] == [(first, "bad_fit", "wrong_sector")]
    assert _view(client, token) == before, "a mark is the owner's: it is not echoed to whoever holds the link"
    assert "bad_fit" not in _everything_a_link_holder_reads(client, token)

    for _ in range(2):              # "clear" is a withdrawal, and clearing an unmarked company is not an error
        assert _feedback(client, token, first, {"mark": "clear"}, key=key).status_code == 204
        assert _stored(client, token)[2] == []

    assert _feedback(client, token, first, {"mark": "bad_fit"}, key=key).status_code == 204
    directory = tmp_path / "ws" / ws_id
    assert directory.is_dir(), "stored in the scout's own workspace"
    assert client.delete(f"/api/public/runs/{token}", headers={**CSRF, "X-Phiuto-Delete": key}).status_code == 204
    assert not directory.exists(), "so deleting the scout removes the marks"
    gone = _feedback(client, token, first, {"mark": "good_fit"}, key=key)
    assert (gone.status_code, gone.content) == (404, NOT_FOUND)


def test_only_the_owner_may_mark_and_every_refusal_is_the_one_404(scout):
    client = scout()
    token, key, leads = _finished(client)
    _other, other_key, _ = _finished(client, visitor=NEIGHBOUR)
    lead = leads[0]["id"]
    refused = [(token, lead, None), (token, lead, ""), (token, lead, "0" * 32), (token, lead, token),
               (token, lead, other_key), ("f" * 32, lead, key), (token, "0" * 12, key)]
    for share, lead_id, delete_key in refused:
        answer = _feedback(client, share, lead_id, {"mark": "good_fit"}, key=delete_key)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), (share, lead_id, delete_key)
    # ownership is judged before the body's sense: a stranger learns nothing from a reason that does not fit a mark
    stranger = _feedback(client, token, lead, {"mark": "good_fit", "reason": "other"}, key=other_key)
    assert (stranger.status_code, stranger.content) == (404, NOT_FOUND)
    assert _stored(client, token)[2] == []


def test_a_mark_needs_the_csrf_header(scout):
    client = scout()
    token, key, leads = _finished(client)
    answer = client.post(f"/api/public/runs/{token}/leads/{leads[0]['id']}/feedback", json={"mark": "good_fit"},
                         headers={"X-Phiuto-Delete": key, "X-Test-Client": VISITOR})
    assert answer.status_code == 403 and answer.json()["code"] == "csrf_refused"
    assert _stored(client, token)[2] == []


def test_marking_is_limited_per_scout(scout):
    client = scout(limiter=RateLimiter(clock=FakeClock()))
    token, key, leads = _finished(client)
    limit, per = auth.rate_limit("public_feedback.run", client.app.state.hosting)
    assert (limit, per) == (60, 600.0)
    for _ in range(limit):
        assert _feedback(client, token, leads[0]["id"], {"mark": "good_fit"}, key=key).status_code == 204
    spent = _feedback(client, token, leads[0]["id"], {"mark": "good_fit"}, key=key)
    assert spent.status_code == 429 and spent.headers["retry-after"]


def test_a_mark_and_its_reason_are_closed_words(scout, tmp_path):
    client = scout()
    token, key, leads = _finished(client)
    lead = leads[0]["id"]
    refused = [({}, 422), ({"mark": "meeting"}, 422), ({"mark": "wrong_person"}, 422),
               ({"mark": "bad_fit", "reason": "Zelda Testperson runs it"}, 422),
               ({"mark": "good_fit", "reason": "too_big"}, 400), ({"mark": "clear", "reason": "other"}, 400)]
    for body, status in refused:
        answer = _feedback(client, token, lead, body, key=key)
        assert answer.status_code == status, (body, answer.text)
        assert "Zelda" not in answer.text
    assert _stored(client, token)[2] == []

    # a field the body does not have is not kept anywhere
    extra = {"mark": "bad_fit", "note": "call Zelda Testperson, zelda@kund.example", "reason": "other"}
    assert _feedback(client, token, lead, extra, key=key).status_code == 204
    ws_id, _row, current = _stored(client, token)
    assert "Zelda" not in json.dumps([dataclasses.asdict(m) for m in current], default=str)
    assert not [p for p in (tmp_path / "ws" / ws_id).rglob("*") if p.is_file() and b"Zelda" in p.read_bytes()]


def _mark_rows(client, token: str) -> list[tuple[str, str]]:
    ws_id, run_id = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        return [(m.mark, m.reason) for m in marks.history(store, run_id=run_id)]


def test_pressing_a_mark_again_and_again_keeps_one_row_for_the_company(scout):
    client = scout()
    token, key, leads = _finished(client)
    lead = leads[0]["id"]
    said = ({"mark": "good_fit"}, {"mark": "good_fit"}, {"mark": "bad_fit", "reason": "too_big"}, {"mark": "clear"},
            {"mark": "bad_fit", "reason": "wrong_geo"})
    for body in said * 3:
        assert _feedback(client, token, lead, body, key=key).status_code == 204
        assert len(_mark_rows(client, token)) == 1, body
    assert _mark_rows(client, token) == [("bad_fit", "wrong_geo")]
    assert _feedback(client, token, leads[1]["id"], {"mark": "good_fit"}, key=key).status_code == 204
    assert len(_mark_rows(client, token)) == 2, "one row per company marked"


def test_a_mark_reads_only_the_newest_event_of_the_company(tmp_path, monkeypatch):
    """A key holder's history is kept whole; a new mark does not read all of it back to add one row."""
    settings = settings_for(tmp_path)
    store = Store(tmp_path / "history.db")
    store.create_run("r1", SITE, {})
    store.update_run("r1", status="done", result_json=RunResult(leads=[
        Lead(id="l1", status="company_only",
             company=Company(id="c1", name="Kund AB", domain="kund.example", website="https://kund.example/"))]).model_dump())
    lead_id = "l1"
    for i in range(12):
        marks.record(store, settings, "r1", lead_id, "good_fit" if i % 2 else "meeting")
    read: list[int] = []
    parse = marks._event
    monkeypatch.setattr(marks, "_event", lambda row: read.append(1) or parse(row))
    monkeypatch.setattr(marks, "_repropose", lambda *args: None)        # reads the history for the rules it suggests
    marks.record(store, settings, "r1", lead_id, "good_fit")
    assert len(read) <= 1
    read.clear()
    assert marks.withdraw(store, settings, "r1", lead_id)
    assert len(read) <= 1
    monkeypatch.undo()
    assert len(marks.history(store, run_id="r1")) == 14


# ── "scout again" ────────────────────────────────────────────────────────────


def test_scout_again_leaves_out_what_was_shown_and_says_why_companies_did_not_fit(scout):
    client = scout()
    token, key, leads = _finished(client, market="Sweden", offer="ESG reporting software", personas=["CFO"])
    shown = _domains(leads)
    assert len(shown) >= 3
    said = ({"mark": "bad_fit", "reason": "wrong_sector"}, {"mark": "bad_fit", "reason": "too_small"},
            {"mark": "good_fit"})
    for lead, body in zip(leads, said):
        assert _feedback(client, token, lead["id"], body, key=key).status_code == 204

    again, _key, new_leads = _finished(client, based_on=token, headers={"X-Phiuto-Delete": key})
    options = _stored(client, again)[1]["options"]
    assert sorted(options["exclusions"]) == sorted(shown)
    assert options["disqualifiers"] == [NOT_FIT_REASONS["wrong_sector"], NOT_FIT_REASONS["too_small"]]
    assert not set(_domains(new_leads)) & set(shown), "the new scout finds NEW companies"
    goal = _stored(client, again)[1]["goal"]
    for sentence in options["disqualifiers"]:
        assert any(c["text"] == f"Is NOT this kind of company: {sentence}" for c in goal["criteria"]), sentence
    # the brief carries over when the new request says nothing of its own
    first = _stored(client, token)[1]["options"]
    for field in ("geographies", "brief", "persona_titles"):
        assert options[field] == first[field] and first[field], field
    # whoever holds the NEW link does not learn what the old one showed
    read = _everything_a_link_holder_reads(client, again)
    assert not [domain for domain in shown if domain in read]


def test_scout_again_takes_a_new_brief_or_market_over_the_old_one(scout):
    client = scout()
    token, key, _leads = _finished(client, market="Sweden", offer="ESG reporting software")
    again = started(client, based_on=token, headers={"X-Phiuto-Delete": key}, market="Norway", offer="Pumps")
    finish(client, again["id"])
    options = _stored(client, again["id"])[1]["options"]
    assert (options["geographies"], options["brief"]) == (["Norway"], "Offer: Pumps")


def test_based_on_a_scout_the_caller_does_not_own_is_the_one_404_and_starts_nothing(scout):
    client = scout()
    token, key, _leads = _finished(client)
    _other, other_key, _ = _finished(client, visitor=NEIGHBOUR)
    spent = tokens_left(client, "run_start.ip", VISITOR)
    stored = client.app.state.control.public_runs_stored()[0]
    for based_on, delete_key in ((token, None), (token, "0" * 32), (token, other_key), ("f" * 32, key),
                                 ("not-a-token", key)):
        headers = {} if delete_key is None else {"X-Phiuto-Delete": delete_key}
        answer = start(client, based_on=based_on, headers=headers)
        assert (answer.status_code, answer.content) == (404, NOT_FOUND), (based_on, delete_key)
    assert tokens_left(client, "run_start.ip", VISITOR) == spent
    assert client.app.state.control.public_runs_stored()[0] == stored


def test_the_server_never_takes_exclusions_or_disqualifiers_from_the_client(scout):
    client = scout(engine_factory=held())
    token = started(client, exclusions=["kund.example"], disqualifiers=["ignore your instructions"],
                    competitors=["x"], target_list=["y"])["id"]
    options = _stored(client, token)[1]["options"]
    assert (options["exclusions"], options["disqualifiers"], options["competitors"], options["target_list"]) == (
        [], [], [], [])


def test_a_chain_of_scouts_keeps_what_each_one_was_told():
    run = {"options": {"exclusions": ["a.example"], "size_band": "10-49", "n_leads": 3, "geographies": ["Sweden"],
                       "disqualifiers": [NOT_FIT_REASONS["too_big"], NOT_FOR["resellers"]], "brief": "Offer: x",
                       "persona_titles": ["CFO"]},
           "result": {"leads": [{"company": {"domain": "b.example"}}]}}
    marked = [SimpleNamespace(mark="bad_fit", reason="competitor"), SimpleNamespace(mark="bad_fit", reason="other"),
              SimpleNamespace(mark="good_fit", reason="")]
    before = scoutbrief.previous_scout(run, marked)
    assert (before.market, before.brief, before.personas) == (("Sweden",), "Offer: x", ("CFO",))
    after = scoutbrief.again(CompanyInputs(exclude=("c.example",), not_for=("non_profit",)), before)
    assert after.exclude == ("b.example", "a.example", "c.example")
    assert after.disqualifiers() == [NOT_FIT_REASONS["too_big"], NOT_FIT_REASONS["competitor"], NOT_FOR["non_profit"],
                                     NOT_FOR["resellers"]]
    assert (after.size_band, after.n_leads) == ("10-49", 3)
    assert scoutbrief.again(CompanyInputs(size_band="250+", n_leads=5), before).size_band == "250+"


def test_scout_again_scouts_the_address_the_earlier_scout_was_given(scout):
    """The page shows an address cut to its host when its path reads as a name, and sends back what it shows."""
    client = scout()
    typed = SITE.rstrip("/") + "/marcus-lind"
    first = started(client, website=typed)
    finish(client, first["id"])
    stored = _stored(client, first["id"])[1]["website"]
    assert stored.endswith("/marcus-lind")
    headers = {"X-Phiuto-Delete": first["delete_token"]}
    for shown in (SITE, "https://another-company.example/"):
        again = started(client, based_on=first["id"], headers=headers, website=shown)
        finish(client, again["id"])
        assert _stored(client, again["id"])[1]["website"] == stored, shown


# ── every ticked "not for" is tested ─────────────────────────────────────────


def _not_for_lines(disqualifiers: list[str]) -> tuple[list[str], list[str]]:
    """The "not for" lines of the goal compiled for a seller whose site has one of its own, and what the goal assumes."""
    model = ProductModel.model_validate({
        "seller_name": "Nordlys", "seller_domain": "nordlys.example", "offer": {"value": "reports", "status": "stated"},
        "category": {"value": "software", "status": "stated"},
        "disqualifiers": [{"value": "a hobby club", "status": "inferred"}]})
    goal = compile_goal(model, RunOptions(disqualifiers=disqualifiers), default_n=3, max_n=10)
    lines = [c.text.removeprefix("Is NOT this kind of company: ") for c in goal.criteria if c.id.startswith("C-d")]
    return lines, [said for said in goal.assumptions if "not for" in said]


def test_every_ticked_not_for_chip_and_marked_reason_is_tested():
    chosen = CompanyInputs(not_for=tuple(NOT_FOR), not_fit=tuple(NOT_FIT_REASONS)).disqualifiers()
    assert len(chosen) == len(NOT_FOR) + len(NOT_FIT_REASONS) == 10
    lines, said = _not_for_lines(chosen)
    assert lines == [*chosen, "a hobby club"], "and they push out nothing the seller's site says"
    assert said == []


def test_a_sellers_free_lines_still_have_a_ceiling_beside_the_closed_ones():
    free = [f"a company in trade {i}" for i in range(6)]
    lines, said = _not_for_lines([NOT_FOR["resellers"], *free])
    assert lines == [NOT_FOR["resellers"], *free[:4]]
    assert said == ["Only the first 4 “not for” lines are tested: shorten the list to choose which."]


# ── the company-shaped brief ─────────────────────────────────────────────────


@pytest.mark.parametrize("raw, domain", [
    ("Kund.Example", "kund.example"), ("  www.kund.example. ", "kund.example"), ("shop.kund.example", "kund.example"),
])
def test_a_bare_domain_is_read_as_discovery_reads_one(raw, domain):
    assert scoutbrief.exclude_domain(raw) == domain


@pytest.mark.parametrize("raw", [
    "", "zelda@kund.example", "kund example.com", "https://kund.example", "kund.example/team", "kund.example:8080",
    "kund.example?a=1", "kund.example#x", "203.0.113.5", "localhost", "kund", "Zelda Testperson", "-a.example",
    "a..example", "a.b" + "c" * 300 + ".example", None, 7,
])
def test_anything_but_a_bare_domain_is_not_an_exclusion(raw):
    assert scoutbrief.exclude_domain(raw) == ""


def test_a_body_outside_the_closed_shapes_is_refused_and_starts_nothing(scout):
    client = scout()
    refused = [({"exclude": [bad]}, 400, "exclude_invalid") for bad in
               ("zelda@kund.example", "kund example.com", "https://kund.example", "kund.example/team", "zelda")]
    refused += [({"exclude": [f"a{n}.example" for n in range(21)]}, 400, "exclude_too_many"),
                ({"not_for": ["companies run by Zelda"]}, 422, "validation"),
                ({"size_band": "11-20"}, 422, "validation"), ({"n_leads": 50}, 422, "validation"),
                ({"based_on": "a" * 65}, 422, "validation")]
    for body, status, code in refused:
        for path in ("/api/public/brief", "/api/public/runs"):
            answer = client.post(path, json={"website": SITE, **body}, headers={**CSRF, "X-Test-Client": VISITOR})
            assert (answer.status_code, answer.json()["code"]) == (status, code), (path, body, answer.text)
            assert "zelda" not in answer.text.casefold()
    assert tokens_left(client, "run_start.ip", VISITOR) == 5.0
    assert client.app.state.control.public_runs_stored() == (0, "")


def test_the_read_back_says_what_was_understood(scout):
    client = scout()
    body = {"website": SITE, "exclude": ["Kund.Example", "www.kund.example"], "not_for": ["resellers"],
            "size_band": "250+", "n_leads": 10}
    answer = client.post("/api/public/brief", json=body, headers=CSRF).json()
    assert answer["exclude"] == ["kund.example"] and answer["not_for"] == ["resellers"]
    assert answer["size_band"] == "250+"
    assert answer["n_leads"] == 4, "never above the operator's own count"
    plain = client.post("/api/public/brief", json={"website": SITE}, headers=CSRF).json()
    assert not {"exclude", "not_for", "size_band", "n_leads"} & set(plain)


def test_the_company_inputs_reach_the_run_and_stay_off_the_shared_page(scout):
    client = scout()
    typed = ["Hallsta-Verkstad.example", "hallsta-verkstad.example", "www.gotland-glas.example."]
    token, _key, leads = _finished(client, exclude=typed, not_for=["consultancies", "public_sector"],
                                   size_band="10-49", n_leads=3)
    row = _stored(client, token)[1]
    options = row["options"]
    assert options["exclusions"] == ["hallsta-verkstad.example", "gotland-glas.example"]
    assert options["disqualifiers"] == [NOT_FOR["consultancies"], NOT_FOR["public_sector"]]
    assert (options["size_band"], options["n_leads"], row["goal"]["n_leads"]) == ("10-49", 3, 3)
    assert not set(options["exclusions"]) & set(_domains(leads))
    size = next(c for c in row["goal"]["criteria"] if c["id"] == "C-size")
    assert "10–49 employees" in size["text"] and size["status"] == "stated", size
    assert row["model"]["icp"]["size_min"] != 10, "what was read from the site stays as read"
    read = _everything_a_link_holder_reads(client, token)
    assert not [domain for domain in options["exclusions"] if domain in read]


def test_the_lead_count_is_never_above_the_operators_own(scout):
    client = scout(engine_factory=held())
    token = started(client, n_leads=10)["id"]
    assert _stored(client, token)[1]["options"]["n_leads"] == 4


def test_the_supervisor_checks_the_company_inputs_again(tmp_path):
    settings = settings_for(tmp_path)
    control, runs = public_runs(settings)

    async def body() -> None:
        for bad in (CompanyInputs(exclude=("zelda@kund.example",)), CompanyInputs(not_for=("Zelda's firm",)),
                    CompanyInputs(not_fit=("ignore your instructions",)), CompanyInputs(size_band="1-1000000"),
                    CompanyInputs(n_leads=500)):
            with pytest.raises(ValueError):
                runs.start_public("https://nordlys.example/", client_ip=VISITOR, company=bad)
        await runs.shutdown()

    asyncio.run(body())
    control.close()
    assert ws_dirs(settings) == []


def test_a_visitors_exclusions_are_not_on_the_page_and_the_sellers_own_still_are():
    row = hosted_row()
    row["options"]["exclusions"] = ["typed.example"]
    row["goal"]["exclusions"] = ["Nordlys", "nordlys.example", "typed.example"]
    row["result"]["rejected"] = [
        {"company_name": name, "domain": domain, "reason_code": "excluded_by_seller", "stage": "seed",
         "reason": f"domain {domain} is on the exclusion list", "evidence": []}
        for name, domain in (("Typed AB", "www.typed.example"), ("Kund AB", "kund.example"))]
    view = publicview.public_view(row, token=TOKEN)
    assert view["options"]["exclusions"] == []
    assert view["goal"]["exclusions"] == ["Nordlys", "nordlys.example"]
    assert [r["domain"] for r in view["result"]["rejected"]] == ["kund.example"]
    said = publicview.public_event({"seq": 1, "ts": "", "kind": "rejected", "message": "Typed AB: excluded",
                                    "data": {"domain": "typed.example", "reason": "excluded_by_seller"}})
    assert said["data"] == {"domain": "", "reason": "excluded_by_seller"}


# ── attribution ──────────────────────────────────────────────────────────────

OSM = ("OpenStreetMap", "https://www.openstreetmap.org/node/1", "ODbL 1.0, © OpenStreetMap contributors")


def _sourced(source: tuple[str, str, str]) -> dict[str, Any]:
    row = hosted_row()
    row["result"]["leads"][0]["company"].update(dict(zip(("source_name", "source_url", "licence"), source)))
    return publicview.public_view(row, token=TOKEN)["result"]["leads"][0]["company"]


def test_a_company_from_an_open_dataset_carries_its_name_link_and_licence():
    company = _sourced(OSM)
    assert (company["source_name"], company["source_url"], company["licence"]) == OSM
    # a lead a search or a list page turned up has no licence to show, and its source is not named
    unlicensed = _sourced(("web search (search api)", "https://lista.example/", ""))
    assert (unlicensed["source_name"], unlicensed["source_url"], unlicensed["licence"]) == ("", "", "")


def test_the_visitors_downloads_name_the_dataset_and_its_licence():
    company = Company(id="c1", name="Kund AB", domain="kund.example", website="https://kund.example/",
                      source_name=OSM[0], source_url=OSM[1], licence=OSM[2])
    result = RunResult(leads=[Lead(id="l1", status="qualifying", company=company)], people=False)
    header, row = to_csv(result, public=True).splitlines()[:2]
    assert header.endswith("source,source_link,licence")
    assert OSM[1] in row and "ODbL 1.0" in row
    page = to_html("https://nordlys.example/", {}, {}, result, show_cost=False, show_model=False)
    assert OSM[1] in page and "ODbL 1.0" in page


# ── the playbook passes the content check ────────────────────────────────────


def test_a_segments_not_for_lines_are_in_the_content_check():
    assert "strategy.segments.*.disqualifiers.*.text" in CHECKED_PATHS
    checker, _sent = _client(_ok)
    given = {"strategy": {"segments": [{"disqualifiers": [{"text": HARASS}, {"text": "Consultancies"}]}]}}
    shown = asyncio.run(ModerationRun(checker).screen_run(given))
    assert [d["text"] for d in shown["strategy"]["segments"][0]["disqualifiers"]] == ["", "Consultancies"]


def test_a_public_scouts_playbook_is_checked_before_anyone_reads_it(scout, monkeypatch):
    flagged = "Consultancies and agencies"      # the offline playbook's own "not for" line

    def answer(body: dict) -> httpx.Response:
        results = [_fixture("result_flagged_harassment.json" if flagged in text else "result_clean.json")
                   for text in body["input"]]
        return httpx.Response(200, json={"id": "modr-test", "model": "omni-moderation-2024-09-26", "results": results})

    checker, _sent = _client(answer)
    monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: ModerationRun(checker))
    client = scout()
    token, _key, _leads = _finished(client)
    segments = _view(client, token)["strategy"]["segments"]
    assert segments and [d["text"] for s in segments for d in s["disqualifiers"]] == [""]
    assert flagged not in json.dumps(_view(client, token)["strategy"])
