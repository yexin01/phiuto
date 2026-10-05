"""Jev System One: the wire contract and the rules callers read an answer by (docs/adr/0018).

TypeSafe's published contract (docs.typesafe.ai, 2026-10-04): a Choice's ``criteria`` is a map of option → description, a
Score's ``criteria`` an ordered list of levels. This client used to send ``options`` and ``levels`` — fields the API
does not know, so it answered 422 and every caller, which fails open, ran without Jev's Choices and Scores. These tests
pin the shape on the wire, and the four rules that replaced the old shortcuts:

* a Noul is decided at a clear yes or a clear no; the middle is *unsure*, and unsure gets the check Phiuto had before;
* a criterion is recovered only from a ``pass``, by a sentence Jev judged on its own;
* Jev can confirm a claim and save a model call, never refute one;
* a list query is never triaged as if it were a company search.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.gateway import FetchResult
from phiuto.htmltext import Page
from phiuto.jev import NO, YES, JevClient, JevError, JevUnavailable, decide, wire_question
from phiuto.llm import Meter
from phiuto.qualify import recover_criterion_evidence
from tests.conftest import jev_echo


def _client(handler) -> JevClient:
    return JevClient(api_key="test-key", transport=httpx.MockTransport(handler))


def _noul(p: float):
    return lambda request: httpx.Response(200, json={"model": "jev-latest", "answers": {
        "proposition": {"type": "noul", "noul": p}}})


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch):
    """Retries back off by real sleeps; none of these tests is about how long."""
    async def instant(_seconds):
        return None
    monkeypatch.setattr("phiuto.jev.asyncio.sleep", instant)


# ── the wire ────────────────────────────────────────────────────────────────

def test_a_choice_and_a_score_go_out_as_criteria_never_as_options_or_levels():
    assert wire_question({"type": "choice", "options": ["a", "b"], "instructions": "x"}) == {
        "type": "choice", "instructions": "x", "criteria": {"a": None, "b": None}}
    assert wire_question({"type": "choice", "options": {"a": "the first", "b": None}})["criteria"] == {
        "a": "the first", "b": None}
    assert wire_question({"type": "score", "levels": ["low", "high"]}) == {"type": "score", "criteria": ["low", "high"]}
    assert wire_question({"type": "noul", "instructions": "x", "criteria": {"true": "t", "false": "f"}}) == {
        "type": "noul", "instructions": "x", "criteria": {"true": "t", "false": "f"}}


def test_the_request_the_api_receives_has_the_documented_shape():
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"model": "jev-1.13.0", "answers": {
            "choice": {"type": "choice", "choice": "a", "confidence": 0.9, "probabilities": {"a": 0.9, "b": 0.1}},
            "score": {"type": "score", "score": 1.5, "confidence": 0.8, "legend": {}, "probabilities": {}}}})

    client = _client(handler)

    async def go():
        await client.evaluate_choice("state", {"a": "first", "b": "second"}, instruction="which")
        await client.evaluate_score("state", ["low", "mid", "high"], instruction="how much")
        await client.aclose()

    asyncio.run(go())
    choice_q, score_q = seen[0]["questions"]["choice"], seen[1]["questions"]["score"]
    assert choice_q == {"type": "choice", "instructions": "which", "criteria": {"a": "first", "b": "second"}}
    assert score_q == {"type": "score", "instructions": "how much", "criteria": ["low", "mid", "high"]}
    assert not {"options", "levels"} & (set(choice_q) | set(score_q))


# ── failure ─────────────────────────────────────────────────────────────────

def test_529_is_retried_and_a_422_is_not():
    calls: list[int] = []

    def overloaded_once(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(529, json={"error": "overloaded"}, headers={"retry-after": "0"})
        return _noul(0.7)(request)

    client = _client(overloaded_once)
    assert asyncio.run(client.evaluate_noul("s", "x")) == 0.7 and len(calls) == 2
    rejected: list[int] = []
    bad = _client(lambda r: (rejected.append(1), httpx.Response(422, json={"detail": "questions.q.criteria"}))[1])
    with pytest.raises(JevError, match="422"):
        asyncio.run(bad.evaluate_noul("s", "x"))
    assert len(rejected) == 1                        # our request is wrong; asking again cannot change that
    assert bad.available                             # and it is no reason to stop asking about other things


def test_a_refused_key_stops_every_later_request_without_sending_one():
    sent: list[int] = []
    client = _client(lambda r: (sent.append(1), httpx.Response(401, json={"detail": "bad key"}))[1])
    with pytest.raises(JevError, match="refused"):
        asyncio.run(client.evaluate_noul("s", "x"))
    assert client.available is False
    with pytest.raises(JevUnavailable):
        asyncio.run(client.evaluate_noul("s", "x"))
    assert len(sent) == 1


def test_five_requests_in_a_row_that_fail_after_every_retry_open_the_circuit():
    sent: list[int] = []
    client = _client(lambda r: (sent.append(1), httpx.Response(503, text="down"))[1])
    for _ in range(5):
        with pytest.raises(JevUnavailable, match="after 3 attempts"):
            asyncio.run(client.evaluate_noul("s", "x"))
    assert client.available is False and len(sent) == 15
    with pytest.raises(JevUnavailable, match="not being asked"):
        asyncio.run(client.evaluate_noul("s", "x"))
    assert len(sent) == 15                           # nothing more is sent


def test_a_success_resets_the_count_of_failures():
    flaky = {"n": 0}

    def handler(request):
        flaky["n"] += 1
        return httpx.Response(503) if flaky["n"] <= 3 else _noul(0.5)(request)

    client = _client(handler)
    with pytest.raises(JevUnavailable):
        asyncio.run(client.evaluate_noul("s", "x"))
    assert client._failed_in_a_row == 1
    asyncio.run(client.evaluate_noul("s", "x"))
    assert client._failed_in_a_row == 0


# ── cost and fan-out ────────────────────────────────────────────────────────

def test_the_cost_booked_is_what_typesafe_billed_not_an_estimate():
    def handler(request):
        return httpx.Response(200, json={"model": "jev-1.13.0", "usage": {"input_tokens": 1000, "output_tokens": 7},
                                         "answers": {"proposition": {"type": "noul", "noul": 0.9}}})

    meter = Meter(budget_eur=5.0, settings=Settings())
    client = _client(handler)
    asyncio.run(client.evaluate("a short state", {"proposition": {"type": "noul", "instructions": "x"}}, meter=meter))
    line = meter.lines["jev.evaluate"]
    assert (line.input_tokens, line.output_tokens) == (1000, 7)          # the estimate would have said ~103
    assert line.est_eur == pytest.approx(1000 * 0.042 / 1_000_000 * 0.92, abs=1e-5)       # $0.042 per million, in euro


def test_one_request_asks_every_proposition_and_each_comes_back_under_its_id():
    asked: list[dict] = []

    def handler(request):
        body = json.loads(request.content)
        asked.append(body)
        return jev_echo(0.6)(request)

    client = _client(handler)
    got = asyncio.run(client.evaluate_nouls({"text": "t"}, {
        "a": "first?", "b": ("second?", {"true": "yes means this", "false": "no means that"})}))
    assert got == {"a": 0.6, "b": 0.6} and len(asked) == 1
    assert asked[0]["questions"]["b"]["criteria"] == {"true": "yes means this", "false": "no means that"}


def test_a_noul_is_decided_at_a_clear_yes_or_no_and_the_middle_is_unsure():
    assert (decide(YES), decide(NO), decide(0.5), decide(0.79), decide(0.21)) == ("yes", "no", "unsure", "unsure", "unsure")
    assert decide(0.69, yes=0.7) == "unsure" and decide(0.7, yes=0.7) == "yes"


# ── recovering a criterion's evidence ───────────────────────────────────────

CRITERION = "Company must manufacture industrial pumps"
TEXT = ("Acme Industrial AB is a Swedish engineering firm. "
        "We manufacture high-precision industrial pumps and fluid equipment across Scandinavia. "
        "Contact our Stockholm office today.")


def _ctx(client: JevClient | None) -> Ctx:
    return Ctx(run_id="r1", s=Settings(use_jev=True), store=SimpleNamespace(add_event=lambda *a, **k: None),  # type: ignore[arg-type]
               gw=None, llm=SimpleNamespace(meter=SimpleNamespace(note_spend=lambda *a, **k: None)), jev=client)  # type: ignore[arg-type]


def _page(text: str = TEXT) -> FetchResult:
    url = "https://acme.example/about"
    return FetchResult(url=url, final_url=url, status=200, outcome="ok",
                       _page=Page(url=url, text=text, title="About", main_text=text, links=[], lang="en"))


def test_only_a_pass_is_recovered_a_fail_stays_undecidable_and_jev_is_not_even_asked():
    asked: list[int] = []
    client = _client(lambda r: (asked.append(1), jev_echo(0.95)(r))[1])
    for verdict in ("fail", "undecidable"):
        out = asyncio.run(recover_criterion_evidence(_ctx(client), CRITERION, "why", [_page()], verdict))
        assert out == ("undecidable", [])
    assert asked == []
    verdict, ev = asyncio.run(recover_criterion_evidence(_ctx(client), CRITERION, "why", [_page()], "pass"))
    assert verdict == "pass" and "manufacture high-precision industrial pumps" in ev[0].quote and ev[0].grounded


def test_a_maybe_is_not_evidence_and_the_sentence_is_judged_alone():
    seen: list[dict] = []
    maybe = _client(lambda r: (seen.append(json.loads(r.content)), jev_echo(0.6)(r))[1])
    assert asyncio.run(recover_criterion_evidence(_ctx(maybe), CRITERION, "why", [_page()], "pass")) == ("undecidable", [])
    state = seen[0]["state"]
    assert isinstance(state, dict) and set(state) == {"claim", "candidates"}     # not the page: the candidates, singly
    assert any("industrial pumps" in sentence for sentence in state["candidates"].values())
    assert all(len(sentence) < 200 for sentence in state["candidates"].values())


def test_a_sentence_that_is_not_on_the_page_is_never_quoted():
    # Jev answers yes to whatever it is asked, but there is no sentence of the page that overlaps the criterion
    asked: list[int] = []
    client = _client(lambda r: (asked.append(1), jev_echo(0.99)(r))[1])
    page = _page("We sell coffee and run a small bakery in Uppsala. Visit us on weekdays.")
    assert asyncio.run(recover_criterion_evidence(_ctx(client), CRITERION, "why", [page], "pass")) == ("undecidable", [])
    assert asked == []                  # no sentence overlaps the criterion, so there is nothing to ask Jev about


# ── discovery: a list query is not a company search ─────────────────────────

class _Fake:
    name = "fixture"

    def __init__(self):
        self.queries: list[str] = []

    async def search(self, query, **_kw):
        from phiuto.websearch import WebResult
        self.queries.append(query)
        return [WebResult(url="https://directory.example/", title="Medlemmar", snippet="Alla våra medlemsföretag " * 3)]

    async def aclose(self): ...


def test_a_list_query_is_never_triaged_a_company_query_is(monkeypatch, tmp_path):
    from phiuto.discover import Discovery, _Tally
    from phiuto.models import BuyingRole, GoalSpec, Icp, ModelField, ProductModel
    from phiuto.schemas import DiscoveryPlanOut, SearchQueryOut
    from phiuto.sources import Sources
    from phiuto.websearch import RunSearch

    triaged: list[int] = []

    async def spy(ctx, results, **kw):
        triaged.append(len(results))
        return results, []

    monkeypatch.setattr("phiuto.discover.triage_search_candidates", spy)
    meter = SimpleNamespace(exhausted=False, note_free=lambda *a, **k: None, refused=lambda *a, **k: None)
    ctx = Ctx(run_id="r1", s=Settings(offline=True, data_dir=tmp_path, use_jev=True),
              store=SimpleNamespace(add_event=lambda *a, **k: None), gw=SimpleNamespace(fetch=_not_ok),  # type: ignore[arg-type]
              llm=SimpleNamespace(meter=meter), sources=Sources(web=RunSearch(_Fake())), jev=object())  # type: ignore[arg-type]
    goal = GoalSpec(statement="x", n_leads=3, geographies=["Sweden"], persona=[BuyingRole(function="ops", titles=["chef"])])
    model = ProductModel(seller_name="N", seller_domain="n.example", offer=ModelField(value="o"),
                         category=ModelField(value="c"), icp=Icp(sectors=["m"]))

    def run(kind: str):
        disc = Discovery(ctx, goal, model, set(), [])
        disc.plan = DiscoveryPlanOut(industry_classes=[], industry_terms=[], language="sv",
                                     queries=[SearchQueryOut(query="medlemmar förbund", kind=kind)])  # type: ignore[arg-type]
        asyncio.run(disc._tier_search(5, _Tally()))

    run("list")
    assert triaged == []
    run("companies")
    assert triaged == [1]


async def _not_ok(url, **kw):
    return SimpleNamespace(ok=False)


# ── what is sent to a third party ───────────────────────────────────────────

def test_a_route_is_chosen_without_sending_the_person_s_name():
    from phiuto.deliver import calibrate_lead_route
    from phiuto.models import Company, Confidence, Lead, Person, Routing

    sent: list[str] = []

    class Jev:
        async def evaluate_choice(self, state, options, **kw):
            sent.append(state)
            return "personal_priority", 0.9

    ctx = SimpleNamespace(jev=Jev(), s=Settings(use_jev=True), llm=SimpleNamespace(meter=None))
    lead = Lead(id="l", status="qualifying", company=Company(id="c", name="Acme Nordic AB", domain="acme.example",
                                                             website="https://acme.example"),
                person=Person(id="p", name="Sven Larsson", title="Chief Executive Officer"),
                confidence=Confidence(headline=0.68, company_fit=0.75, timing=0.6, limited_by="timing"))
    asyncio.run(calibrate_lead_route(ctx, lead, Routing(route="sequence_candidate", reason="r", automation_allowed=True)))  # type: ignore[arg-type]
    assert "Sven" not in sent[0] and "Larsson" not in sent[0] and "Chief Executive" not in sent[0]   # neither name nor title


# ── review findings, 2026-10-04 ──────────────────────────────────────────────

def test_finding_the_sentences_to_judge_is_linear_in_the_page_not_quadratic():
    """A page of 3,000 sentences took 42 seconds on the event loop every run shares, because every sentence re-normalised the
    whole page. A hostile company page could have stalled every tenant's run."""
    import time
    from phiuto.htmltext import best_sentences
    text = " ".join(f"Sentence number {i} about pumps and industrial fluid equipment manufacturing in Sweden today."
                    for i in range(3000))
    started = time.monotonic()
    found = best_sentences("manufacturing industrial pumps equipment", text, 3)
    assert len(found) == 3 and time.monotonic() - started < 3.0


def test_the_sentences_found_are_verbatim_and_a_page_is_read_only_so_far():
    from phiuto.htmltext import best_sentences
    early = "Acme Industrial AB manufactures high precision industrial pumps for the Nordic market."
    filler = " ".join(f"Filler sentence number {i} says nothing at all about the subject." for i in range(4000))
    late = "Acme Industrial AB also manufactures industrial pumps at a second plant."
    found = best_sentences("manufactures industrial pumps", f"{early} {filler} {late}", 5)
    assert early in found and late not in found           # past the cap a quote is not found: bounded, and said so


def test_the_signals_sent_to_choose_a_route_are_their_kind_and_strength_never_their_words():
    from phiuto.deliver import calibrate_lead_route
    from phiuto.models import Company, Confidence, Lead, Person, Routing, Signal

    sent: list[str] = []

    class Jev:
        async def evaluate_choice(self, state, options, **kw):
            sent.append(state)
            return "personal_priority", 0.9

    ctx = SimpleNamespace(jev=Jev(), s=Settings(use_jev=True), llm=SimpleNamespace(meter=None))
    lead = Lead(id="l", status="qualifying", company=Company(id="c", name="Acme Nordic AB", domain="acme.example",
                                                             website="https://acme.example"),
                person=Person(id="p", name="Sven Larsson", title="Chief Executive Officer"),
                confidence=Confidence(headline=0.68, company_fit=0.75, timing=0.6, limited_by="timing"),
                signals=[Signal(type="leadership_change", summary="Anna Bergström appointed CEO of Acme Nordic",
                                strength_label="strong")])
    asyncio.run(calibrate_lead_route(ctx, lead, Routing(route="sequence_candidate", reason="r", automation_allowed=True)))  # type: ignore[arg-type]
    assert "leadership_change (strong)" in sent[0] and "Bergström" not in sent[0] and "Anna" not in sent[0]


def test_a_leadership_change_is_sent_as_its_kind_when_its_urgency_is_scored():
    from phiuto.models import Signal
    from phiuto.signals import calibrate_signal_urgency
    sent: list[str] = []

    class Jev:
        async def evaluate_score(self, state, levels, **kw):
            sent.append(state)
            return 1.0, 0.9

    ctx = SimpleNamespace(jev=Jev(), s=Settings(use_jev=True), llm=SimpleNamespace(meter=None))
    asyncio.run(calibrate_signal_urgency(ctx, Signal(type="leadership_change", summary="Anna Bergström appointed CEO")))   # type: ignore[arg-type]
    asyncio.run(calibrate_signal_urgency(ctx, Signal(type="funding", summary="Acme raised a Series B round")))   # type: ignore[arg-type]
    assert "Bergström" not in sent[0] and "leadership change" in sent[0]
    assert sent[1] == "Acme raised a Series B round"      # a company event is sent as written


def test_the_person_a_draft_addresses_is_redacted_before_its_voice_is_judged():
    from phiuto.deliver import _without_name, audit_approach_voice
    assert _without_name("Hej Anna, jag såg att Bergström-gruppen växer. Anna?", "Anna Bergström") == \
        "Hej [name], jag såg att [name]-gruppen växer. [name]?"
    assert _without_name("Hello there", "") == "Hello there"
    sent: list[str] = []

    class Jev:
        async def evaluate_score(self, state, levels, **kw):
            sent.append(state)
            return 1.9, 0.9

    ctx = SimpleNamespace(jev=Jev(), s=Settings(use_jev=True), llm=SimpleNamespace(meter=None),
                          emit_jev=lambda *a, **k: None)
    asyncio.run(audit_approach_voice(ctx, "Cut your reporting time", "Hej Anna, ...", person_name="Anna Bergström"))   # type: ignore[arg-type]
    assert "Anna" not in sent[0] and "[name]" in sent[0]


def test_a_200_that_is_not_json_is_a_failed_request_that_counts_toward_the_circuit():
    client = _client(lambda r: httpx.Response(200, text="<html>proxy error page</html>"))
    with pytest.raises(JevUnavailable, match="not JSON"):
        asyncio.run(client.evaluate_noul("s", "x"))
    assert client._failed_in_a_row == 1


def test_a_choice_or_score_asked_without_an_instruction_still_sends_one():
    seen: list[dict] = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"model": "m", "answers": {
            "choice": {"type": "choice", "choice": "a", "confidence": 0.9, "probabilities": {}},
            "score": {"type": "score", "score": 1.0, "confidence": 0.9, "legend": {}, "probabilities": {}}}})

    client = _client(handler)
    asyncio.run(client.evaluate_choice("s", ["a", "b"]))
    asyncio.run(client.evaluate_score("s", ["low", "high"]))
    assert seen[0]["questions"]["choice"]["instructions"] and seen[1]["questions"]["score"]["instructions"]


def test_the_company_reject_cut_off_is_stricter_than_a_no():
    from phiuto.jev import REJECT
    assert REJECT < NO


def test_the_pages_the_owner_search_found_are_not_screened_for_a_business_event():
    """The screen asks "does this article report a business event?" — a question a page that merely names the person in the
    role need not answer yes to, and ADR-0013 lifts a provider's person on exactly such pages."""
    from phiuto.models import Company, GoalSpec, ModelField, Person, ProductModel
    from phiuto.research import _read_pages_for_signals
    from phiuto.schemas import ResearchOut
    from phiuto.websearch import WebResult

    def handler(request):
        content = request.content.decode()
        return _noul(0.05 if ("irrelevant" in content or "ownerpage" in content) else 0.85)(request)

    def page(url, text):
        return FetchResult(url=url, final_url=url, status=200, outcome="ok", html=f"<p>{text}</p>",
                           _page=Page(url=url, text=text, title="t", main_text=text))

    pages = {
        "https://news.example/one": page("https://news.example/one", "Acme AB announces a large expansion in Stockholm."),
        "https://news.example/two": page("https://news.example/two", "Acme AB hires a new chief technology officer."),
        "https://news.example/irrelevant": page("https://news.example/irrelevant", "irrelevant market wrap mentioning Acme AB."),
        "https://people.example/ownerpage": page("https://people.example/ownerpage", "ownerpage: Anna Testsson is head of sustainability at Acme AB."),
    }

    class Gateway:
        async def fetch(self, url):
            return pages[url]

    class LLM:
        def __init__(self):
            self.meter = SimpleNamespace(note_spend=lambda *a, **k: None, note_free=lambda *a, **k: None)
            self.prompt = ""

        async def structured(self, seam, system, prompt, schema, **kw):
            self.prompt = prompt
            return ResearchOut(signals=[], person_mentions=[])

    llm = LLM()
    client = _client(handler)
    ctx = Ctx(run_id="r", s=Settings(use_jev=True), store=SimpleNamespace(is_erased=lambda *a: False, drop_payload=lambda *a: None,
              add_event=lambda *a, **k: None), gw=Gateway(), llm=llm, jev=client,  # type: ignore[arg-type]
              untrusted=SimpleNamespace(line=lambda t, n: t, text=lambda t: t))
    company = Company(id="c", name="Acme AB", domain="acme.example", website="https://acme.example")
    owner = Person(id="p", name="Anna Testsson", title="Head of Sustainability")
    goal = GoalSpec(statement="x", criteria=[], persona=[], signal_focus=["expansion"])
    model = ProductModel(seller_name="N", seller_domain="n.example", offer=ModelField(value="o"), category=ModelField(value="c"))
    batches = [[WebResult(url=u, title="t", snippet="s") for u in list(pages)[:3]], [],
               [WebResult(url="https://people.example/ownerpage", title="t", snippet="s")]]
    asyncio.run(_read_pages_for_signals(ctx, goal, model, company, owner, batches))
    assert "ownerpage" in llm.prompt and "news.example/irrelevant" not in llm.prompt     # the owner page stays; the wrap goes
