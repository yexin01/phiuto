"""What the 2026-10-11 review asked of the Jev integration, in tests: every silent seam leaves a decision in the ledger with the
model version that answered; a table of items is judged a chunk to a request; and a register row's ICP fit — judged by Jev from
its facts, before any page is read — orders the queue. Jev here is a fake or a real ``JevClient`` over a mock transport."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.jev import JevClient, noul_table, note
from phiuto.jevprior import MAX_PER_RUN, icp_fit_priors, icp_sentence, prior_from
from phiuto.models import Company, GoalSpec, Icp, ModelField, ProductModel
from phiuto.priors import NEUTRAL, prior_of, queue_key


# ── the answering model is recorded ──────────────────────────────────────────


def _transport(model: str = "jev-1.13.2", noul: float = 0.9) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode()
        import json
        questions = json.loads(body)["questions"]
        return httpx.Response(200, json={"model": model, "answers": {q: {"type": "noul", "noul": noul} for q in questions}})
    return httpx.MockTransport(handler)


def _ctx(jev, events: list, **settings) -> Ctx:
    store = SimpleNamespace(add_event=lambda run_id, kind, message, data: events.append((kind, message, data)))
    return Ctx(run_id="r", s=Settings(use_jev=True, **settings), store=store, gw=None, llm=SimpleNamespace(  # type: ignore[arg-type]
        meter=SimpleNamespace(note_spend=lambda *a, **k: None, exhausted=False)), jev=jev)


def test_the_client_remembers_which_model_version_answered_and_the_ledger_says_so():
    events: list = []
    client = JevClient(api_key="k" * 20, transport=_transport("jev-1.13.2"))
    assert client.model_seen == ""
    asyncio.run(client.evaluate_noul("state", "question"))
    assert client.model_seen == "jev-1.13.2"
    ctx = _ctx(client, events)
    ctx.emit_jev("qualify.operating_screen", "acme.example", 80.0, "operating", confidence=0.9)
    (kind, _message, data), = events
    assert kind == "system_one.decision" and data["model"] == "jev-1.13.2" and data["seam"] == "qualify.operating_screen"
    asyncio.run(client.aclose())


def test_a_vendors_model_string_is_tamed_before_it_reaches_the_ledger():
    client = JevClient(api_key="k" * 20, transport=_transport('jev "1.13" <script>' + "x" * 200))
    asyncio.run(client.evaluate_noul("state", "question"))
    assert client.model_seen == "jev1.13scriptx" + "x" * 46 and len(client.model_seen) == 60
    asyncio.run(client.aclose())


def test_no_model_field_when_there_is_no_client_or_no_answer_yet():
    events: list = []
    _ctx(None, events).emit_jev("s", "t", 1.0, "v")
    _ctx(JevClient(api_key="k" * 20, transport=_transport()), events).emit_jev("s", "t", 1.0, "v")
    assert all("model" not in data for _k, _m, data in events)


def test_a_note_without_a_ledger_or_with_a_failing_one_is_skipped_never_raised():
    import time
    note(SimpleNamespace(), "seam", "acme.example", time.monotonic(), "yes", 0.9)                       # no emit_jev at all

    def broken(*a, **k):
        raise RuntimeError("the ledger is down")

    note(SimpleNamespace(emit_jev=broken), "seam", "acme.example", time.monotonic(), "yes")           # a ledger that raises
    seen: list = []
    note(SimpleNamespace(emit_jev=lambda *a, **k: seen.append((a, k))), "seam", "", time.monotonic(), "yes", 0.91234)
    (args, kwargs), = seen
    assert args[0] == "seam" and args[1] == "-" and args[3] == "yes" and kwargs["confidence"] == 0.912
    note(SimpleNamespace(emit_jev=lambda *a, **k: seen.append((a, k))), "seam", "x.example", time.monotonic(), "v" * 500)
    assert len(seen[-1][0][3]) == 60                                                            # a vendor's own word is clipped


# ── the silent seams now leave a decision ────────────────────────────────────


def _decisions(events: list) -> dict[str, dict]:
    return {data["seam"]: data for kind, _m, data in events if kind == "system_one.decision"}


def test_the_role_classification_logs_the_function_chosen_and_never_the_title():
    from phiuto.models import BuyingRole
    from phiuto.people import _classify_person_jev

    class Jev:
        model_seen = "jev-x"

        async def evaluate_choice(self, state, options, **kw):
            return "Sustainability", 0.77

    events: list = []
    persona = [BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])]
    got = asyncio.run(_classify_person_jev(_ctx(Jev(), events), "Head of Circular Transformation", persona))
    assert got is not None
    d = _decisions(events)["people.role_choice"]
    assert (d["target"], d["verdict"], d["confidence"], d["model"]) == ("-", "Sustainability", 0.77, "jev-x")
    assert "Circular" not in str(events)


def test_the_signal_urgency_and_the_route_choice_log_their_scores():
    from phiuto.deliver import calibrate_lead_route
    from phiuto.models import Confidence, Lead, Routing, Signal
    from phiuto.signals import calibrate_signal_urgency

    class Jev:
        model_seen = "jev-x"

        async def evaluate_score(self, state, levels, **kw):
            return 1.5, 0.8

        async def evaluate_choice(self, state, options, **kw):
            return "hold_for_signal", 0.9

    events: list = []
    ctx = _ctx(Jev(), events)
    asyncio.run(calibrate_signal_urgency(ctx, Signal(type="hiring_relevant_role", summary="Hiring a CFO")))
    lead = Lead(id="l", status="qualifying", company=Company(id="c", name="Acme AB", domain="acme.example",
                                                             website="https://acme.example"),
                confidence=Confidence(headline=0.7, company_fit=0.7, timing=0.6, limited_by="timing"))
    asyncio.run(calibrate_lead_route(ctx, lead, Routing(route="sequence_candidate", reason="r", automation_allowed=True)))
    d = _decisions(events)
    assert d["signals.urgency"]["verdict"] == "score 1.50" and d["signals.urgency"]["confidence"] == 0.8
    assert d["deliver.route_choice"]["target"] == "acme.example" and d["deliver.route_choice"]["verdict"] == "hold_for_signal"


def test_the_operating_company_screen_logs_a_rejection_with_the_domain_and_the_model():
    from phiuto.gateway import FetchResult
    from phiuto.models import Rejected
    from phiuto.qualify import assess_company
    from phiuto.seed import Exclusions

    text = "<html><body><main><p>" + "Browse our directory of local businesses and listings in Stockholm. " * 6 + "</p></main></body></html>"
    url = "https://yellowpages.example/listing"
    page = FetchResult(url=url, final_url=url, html=text, fetched_at="2026-10-01T00:00:00+00:00")

    class Gateway:
        async def fetch(self, target, **kw):
            return page

    events: list = []
    client = JevClient(api_key="k" * 20, transport=_transport("jev-9", noul=0.04))
    ctx = _ctx(client, events)
    ctx.gw = Gateway()                                                                       # type: ignore[assignment]
    ctx.store = SimpleNamespace(add_event=lambda run_id, kind, message, data: events.append((kind, message, data)),
                                is_erased=lambda *a, **k: False)
    goal = GoalSpec(statement="Test", criteria=[])
    model = ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="reporting"),
                         category=ModelField(value="software"))
    result = asyncio.run(assess_company(ctx, goal, model, Company(id="c", name="YP", domain="yellowpages.example", website=url),
                                        Exclusions(goal)))
    assert isinstance(result, Rejected)
    d = _decisions(events)["qualify.operating_screen"]
    assert (d["target"], d["verdict"], d["model"]) == ("yellowpages.example", "rejected", "jev-9") and d["confidence"] == 0.96
    asyncio.run(client.aclose())


# ── a table, a chunk to a request ────────────────────────────────────────────


class FakeJev:
    """Answers each row of a table by its text; remembers the requests."""

    def __init__(self, answer, *, fail_on: int | None = None) -> None:
        self.answer, self.fail_on, self.requests = answer, fail_on, []

    async def evaluate_nouls(self, state, propositions, **kw):
        self.requests.append((state, propositions))
        if self.fail_on is not None and len(self.requests) == self.fail_on:
            raise RuntimeError("the service failed")
        (label, rows), = state.items()
        return {rid: self.answer(rows[rid]) for rid in propositions}


def test_a_table_is_asked_a_chunk_to_a_request_and_each_row_gets_its_own_reference():
    rows = {f"r{i}": {"title": f"Row {i}"} for i in range(30)}
    jev = FakeJev(lambda row: 0.9 if row["title"].endswith("7") else 0.1)
    got = asyncio.run(noul_table(jev, "items", rows, "Is `{ref}` a company?"))
    assert len(jev.requests) == 3 and sorted(len(s["items"]) for s, _p in jev.requests) == [6, 12, 12]
    assert got["r7"] == 0.9 and got["r17"] == 0.9 and got["r3"] == 0.1 and len(got) == 30
    state, propositions = jev.requests[0]
    assert propositions["r0"] == "Is `items.r0` a company?" and set(propositions) == set(state["items"])


def test_a_chunk_the_service_could_not_answer_leaves_only_its_rows_unjudged():
    rows = {f"r{i}": {"title": f"Row {i}"} for i in range(30)}
    got = asyncio.run(noul_table(FakeJev(lambda row: 0.5, fail_on=2), "items", rows, "Is `{ref}` a company?"))
    assert len(got) == 18


def test_nothing_is_asked_without_a_client_or_rows():
    jev = FakeJev(lambda row: 0.5)
    assert asyncio.run(noul_table(None, "items", {"a": {}}, "q {ref}")) == {}
    assert asyncio.run(noul_table(jev, "items", {}, "q {ref}")) == {} and jev.requests == []


# ── the prior ────────────────────────────────────────────────────────────────


def test_a_probability_becomes_a_monotone_prior_that_is_never_the_neutral_value():
    values = [prior_from(p / 100) for p in range(0, 101)]
    assert values == sorted(values) and 0.2 <= min(values) and max(values) <= 0.95
    assert all(abs(v - NEUTRAL) >= 1e-3 for v in values)                         # 0.5 would read as "nothing recorded"
    assert prior_from(-5) == prior_from(0) and prior_from(9) == prior_from(1)


def _model(**icp) -> ProductModel:
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="sustainability reporting"),
                        category=ModelField(value="software"), icp=Icp(**icp))


def test_the_ideal_customer_is_one_sentence_from_the_reviewed_model():
    sentence = icp_sentence(_model(sectors=["Manufacturing", "Logistics"], size_min=50, size_max=500),
                            GoalSpec(statement="x", geographies=["Sweden"]))
    assert sentence == "Nordlys sells sustainability reporting to companies in Manufacturing, Logistics with 50–500 employees in Sweden"
    assert icp_sentence(_model(size_min=100), GoalSpec(statement="x")).endswith("with at least 100 employees")


def _register_rows(n: int, **kw) -> list[Company]:
    return [Company(id=f"c{i}", name=f"Firma {i} AB", domain=f"firma-{i}.example", website=f"https://firma-{i}.example/",
                    origin=kw.get("origin", "register"), sector="Tillverkning av metallvaror", city="Hallsta",
                    employees=str(40 + i)) for i in range(n)]


def _prior_ctx(jev, **settings):
    return SimpleNamespace(jev=jev, s=Settings(**{"use_jev": True, **settings}), llm=SimpleNamespace(meter=None),
                           untrusted=SimpleNamespace(line=lambda t, n: t[:n]), emit_jev=lambda *a, **k: None)


def test_a_wave_is_ordered_by_the_fit_jev_judges_from_the_registers_facts():
    queue = _register_rows(30)
    jev = FakeJev(lambda row: 0.95 if row["name"] in {"Firma 25 AB", "Firma 3 AB"} else 0.2)
    asked = asyncio.run(icp_fit_priors(_prior_ctx(jev), _model(sectors=["Manufacturing"]), GoalSpec(statement="x"), queue))
    assert asked == 30 and len(jev.requests) == 3
    ordered = sorted(queue, key=lambda c: queue_key(c, {"register": 2}))
    assert [c.name for c in ordered[:2]] == ["Firma 3 AB", "Firma 25 AB"]            # equal fit keeps the register's own order
    assert all(prior_of(c) > prior_of(ordered[2]) or c is ordered[2] for c in ordered[:2])      # the judged-high pair lead the rest
    assert len({prior_of(c) for c in ordered[2:]}) == 1 and prior_of(ordered[2]) < prior_of(ordered[0])


def test_what_is_sent_is_the_facts_a_register_publishes_and_the_sellers_sentence_and_nothing_else():
    queue = _register_rows(3)
    jev = FakeJev(lambda row: 0.5)
    asyncio.run(icp_fit_priors(_prior_ctx(jev), _model(sectors=["Manufacturing"]), GoalSpec(statement="x"), queue))
    (state, propositions), = jev.requests
    assert set(state) == {"companies"} and set(state["companies"]["c0"]) == {"name", "website", "industry", "town", "employees"}
    question = propositions["c0"]
    assert "`companies.c0`" in question and "Nordlys sells sustainability reporting to companies in Manufacturing" in question


def test_braces_in_the_sellers_own_words_cannot_break_the_question():
    queue = _register_rows(3)
    jev = FakeJev(lambda row: 0.5)
    model = ProductModel(seller_name="Nordlys {x}", seller_domain="n.example", offer=ModelField(value="a {b} c"),
                         category=ModelField(value="c"), icp=Icp())
    assert asyncio.run(icp_fit_priors(_prior_ctx(jev), model, GoalSpec(statement="x"), queue)) == 3
    assert "(b)" in jev.requests[0][1]["c0"]


@pytest.mark.parametrize("why,ctx_args,kw", [
    ("no client", dict(jev=None), {}),
    ("Jev switched off", dict(jev=FakeJev(lambda r: 0.5), use_jev=False), {}),
    ("the prior switched off", dict(jev=FakeJev(lambda r: 0.5), jev_prior=False), {}),
    ("the run's cap spent", dict(jev=FakeJev(lambda r: 0.5)), dict(asked_so_far=MAX_PER_RUN - 1)),
])
def test_nothing_is_asked_when_jev_is_off_or_the_runs_allowance_is_spent(why, ctx_args, kw):
    queue = _register_rows(8)
    jev = ctx_args.pop("jev")
    ctx = _prior_ctx(jev, **ctx_args)
    assert asyncio.run(icp_fit_priors(ctx, _model(), GoalSpec(statement="x"), queue, **kw)) == 0, why
    assert all(prior_of(c) == 0.9 for c in queue) and (jev is None or jev.requests == [])


def test_a_sellers_own_list_and_a_prior_already_recorded_are_left_alone():
    queue = _register_rows(6, origin="seller_list") + _register_rows(5)
    queue[7]._prior = 0.8
    jev = FakeJev(lambda row: 0.1)
    asked = asyncio.run(icp_fit_priors(_prior_ctx(jev), _model(), GoalSpec(statement="x"), queue))
    assert asked == 4 and sum(len(s["companies"]) for s, _p in jev.requests) == 4
    assert all(prior_of(c) == 1.0 for c in queue[:6]) and queue[7]._prior == 0.8


def test_the_candidates_of_a_chunk_the_service_did_not_answer_sit_in_the_middle_of_the_judged_ones():
    queue = _register_rows(24)
    jev = FakeJev(lambda row: 0.9 if int(row["employees"]) % 2 == 0 else 0.1, fail_on=1)       # the first chunk fails
    asked = asyncio.run(icp_fit_priors(_prior_ctx(jev), _model(), GoalSpec(statement="x"), queue))
    assert asked == 24
    unjudged, judged = queue[:12], queue[12:]
    assert {prior_of(c) for c in unjudged} == {prior_from(0.5)}                    # the mean of what was judged, not 0.9
    assert max(prior_of(c) for c in judged) == prior_from(0.9) and min(prior_of(c) for c in judged) == prior_from(0.1)
    assert prior_from(0.1) < prior_of(unjudged[0]) < prior_from(0.9)


def test_when_nothing_is_answered_every_candidate_keeps_the_prior_it_had():
    queue = _register_rows(8)
    asyncio.run(icp_fit_priors(_prior_ctx(FakeJev(lambda row: 0.1, fail_on=1)), _model(), GoalSpec(statement="x"), queue))
    assert [prior_of(c) for c in queue] == [0.9] * 8


def test_a_few_candidates_are_ordered_well_enough_by_what_they_carry():
    jev = FakeJev(lambda row: 0.1)
    assert asyncio.run(icp_fit_priors(_prior_ctx(jev), _model(), GoalSpec(statement="x"), _register_rows(2))) == 0
    assert jev.requests == []


# ── in the engine ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("flag,calls", [(True, True), (False, False)])
def test_the_engine_asks_for_the_prior_only_when_the_candidate_prior_is_on(settings, run_engine, monkeypatch, flag, calls):
    seen: list[int] = []

    async def spy(ctx, model, goal, queue, *, asked_so_far=0, turned_away=()):
        seen.append(len(queue))
        return 0

    monkeypatch.setattr("phiuto.engine.icp_fit_priors", spy)
    settings.candidate_prior = flag
    run_engine()
    assert bool(seen) is calls
