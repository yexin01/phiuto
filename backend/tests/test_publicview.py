"""The public minimiser (``phiuto.publicview``) on its own — ledger Rulings 15, 20, 21, 22, 25, 30, 47, 59, 62 and B2's
REVISIONS 3-10: an allow-list projection, a key net and two withholding levels behind it.

Every fixture here is HOSTED-shaped: a run that DID collect people, spend euros and fail on a provider error. A public
scout never holds most of this (people are off at the source, P1), so these tests prove the minimiser stands on its
own and not on the engine's flags. Synthetic names only (the fixture web's own), no network."""

from __future__ import annotations

import copy
import json
import re
from typing import Any, get_args

import pytest

from phiuto import booking, keycheck, publicplane, publicview, tenancy
from phiuto.models import (Approach, BuyingRole, Company, CompetitorView, Confidence, ContactRoute, CostLine,
                           Criterion, CriterionResult, Evidence, FunnelStep, GapReport, GoalSpec, Icp, Lead, ModelField,
                           Person, Plan, PlanPreview, ProductModel, Rejected, Routing, RunOptions, RunResult, Rung,
                           Signal, StackItem, StackSummary, ValueProp)
from phiuto.strategy import (Alternative, Assumption, Claim, GtmStrategy, Message, OpenQuestion, PlanStep, SearchRecipe,
                             Segment, SegmentCriterion, SegmentRole, Trigger, _plan as playbook_plan, _tier_rule)

TOKEN = "0123456789abcdef" * 2
RUN_ID = "a1b2c3d4e5f6"                 # the engine's internal id: never in a public answer
PEOPLE = ("Anna Svensson", "Erik Berg", "Olle Provsson", "Svensson", "Provsson", "anna-svensson", "erik-berg",
          "anna.svensson@", "Hi Anna")
PROVIDER_ERROR = ("LLMUnavailable: no usable strong model for seam understand.model: Error code: 403 - {'error': "
                  "{'message': 'Project `proj_TEST123` does not have access to model `gpt-5` at OpenAI', 'type': "
                  "'invalid_request_error', 'code': 'model_not_found'}}")


def ev(url: str, quote: str = "", kind: str = "company_site") -> Evidence:
    return Evidence(url=url, quote=quote, grounded=True, source_kind=kind)  # type: ignore[arg-type]


def anna() -> Person:
    route = ContactRoute(kind="email", value="anna.svensson@acme.example", scope="personal_work",
                         evidence=ev("https://acme.example/team", "anna.svensson@acme.example"))
    return Person(id="p1", name="Anna Svensson", title="Hållbarhetschef", function="Sustainability",
                  evidence=[ev("https://acme.example/team", "Anna Svensson — Hållbarhetschef")], contact_route=route,
                  profile_url="https://www.linkedin.com/in/anna-svensson-1a2b")


def hosted_lead() -> Lead:
    press = ev("https://branschnytt.example/erik-berg-utsedd-till-ny-cfo", "Erik Berg utsedd till ny CFO", "press")
    return Lead(
        id="l1", status="qualifying", rank=1, cost_eur=0.12,
        company=Company(id="c1", name="Acme Stål AB", domain="acme.example", website="https://acme.example/",
                        city="Västerås", country="SE", sector="Steel",
                        description="Grundare Anna Svensson leder bolaget",
                        evidence=[ev("https://acme.example/om-oss", "Grundare Anna Svensson leder bolaget"),
                                  ev("https://acme.example/", "Acme Stål AB welds steel parts for Nordic industry")]),
        person=anna(), buying_group=[anna()],
        company_route=ContactRoute(kind="email", value="info@acme.example", scope="generic",
                                   evidence=ev("https://acme.example/kontakt", "info@acme.example")),
        criteria=[CriterionResult(criterion_id="C-q1", text="Welds steel", kind="hard", verdict="pass",
                                  reason="Anna Svensson says they weld steel",
                                  evidence=[ev("https://acme.example/om-oss", "Grundare Anna Svensson leder bolaget")]),
                  CriterionResult(criterion_id="C-q2", text="Nordic customers", kind="soft", verdict="pass",
                                  reason="Serves European customers from Sweden",
                                  evidence=[ev("https://acme.example/", "We serve European customers")])],
        signals=[Signal(type="leadership_change", summary="Erik Berg appointed CFO", evidence=[press]),
                 Signal(type="expansion", summary="Anna Svensson opens a new plant in Köping",
                        evidence=[ev("https://branschnytt.example/anna-svensson-oppnar-fabrik",
                                     "Anna Svensson öppnar")]),
                 Signal(type="hiring_relevant_role", summary="Hiring a sustainability lead",
                        evidence=[ev("https://acme.example/karriar", "Vi söker en hållbarhetsansvarig", "job_post")])],
        competitor_view=[CompetitorView(competitor="Rival", present=True, basis="Erik Berg said they run Rival",
                                        angle="Rival costs them €400 a month", evidence=[press])],
        why=["Timing — Erik Berg appointed CFO", "Welds steel for Nordic industry"],
        why_not=["It costs them time to switch", "Costs €0.05 so far"],
        confidence=Confidence(company_fit=0.8, person_identification=0.9, timing=0.5, headline=0.7,
                              limited_by="timing", basis=["Person named with a title on the company's own site."]),
        routing=Routing(route="personal_priority", reason="Strong fit and a named owner", automation_allowed=True),
        approach=Approach(channel="email", angle="Their new plant", opener="Hi Anna, congratulations on the plant.",
                          facts_to_mention=["Anna Svensson leads the company", "A new plant in Köping"],
                          avoid=["Price talk"], success_factors=["Plant data"], risk_factors=["Timing"]),
        raise_confidence=["A press mention naming them in the role would date it (one search, ~€0.05)."],
        gaps=["person_identification"],
        # C2: seen on a colleague's own page, so its address names her
        stack=[StackItem(vendor="HubSpot", category="crm-marketing", kind="script_host",
                         basis="script from hs-scripts.com", url="https://acme.example/team/anna-svensson",
                         seen_at="2026-09-29T10:01:00+00:00")])


def hosted_row(**over: Any) -> dict[str, Any]:
    """A stored run row as ``Store.get_run`` returns it, plus what the legacy route adds (``review_token``,
    ``error_help`` with its key-holder sentence) — of a hosted run that found people and failed on a provider error."""
    result = RunResult(
        leads=[hosted_lead()],
        rejected=[Rejected(company_name="Beta Verkstad AB", domain="beta.example", reason_code="failed_hard_criterion",
                           reason="Olle Provsson runs it alone",
                           evidence=[ev("https://beta.example/team", "Olle Provsson — VD")])],
        gap_report=GapReport(requested=3, qualifying=1, termination="budget_ceiling",
                             narrative="Found 1 of 3. Stopped at the budget ceiling of €4.00.",
                             next_steps=["Raise the budget to €8 to finish.",
                                         "Add a competitor to sharpen the search."],
                             funnel=[FunnelStep(label="Candidate companies", count=5,
                                                note="paid search is switched off (PHIUTO_PAID_SEARCH=never)"),
                                     FunnelStep(label="Fit the criteria", count=1)],
                             source_yield=[FunnelStep(label="Web search", count=4, note="OpenAI web search")]),
        costs=[CostLine(seam="qualify", est_eur=0.1)], total_cost_eur=0.4, fetches=12, people=True,
        stack_summary=[StackSummary(vendor="HubSpot", category="crm-marketing", n_companies=1)])
    model = ProductModel(
        seller_name="Nordlys", seller_domain="nordlys.example", seller_country="SE",
        offer=ModelField(value="ESG reporting software", status="stated",
                         evidence=[ev("https://nordlys.example/", "ESG reporting for industry", "seller_site")]),
        category=ModelField(value="Sustainability software"),
        value_props=[ValueProp(claim="Saves weeks of reporting", proof="Founded by Olle Provsson in 2019",
                               evidence=[ev("https://nordlys.example/about", "Olle Provsson grundade Nordlys")])],
        icp=Icp(sectors=["Manufacturing"], geographies=["Sweden"]),
        buying_group=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])],
        price_band=ModelField(value="€500 per month"), named_customers=["Hallsta Verkstad"],
        pages_read=["https://nordlys.example/", "https://nordlys.example/team/olle-provsson"])
    goal = GoalSpec(statement="Find 3 companies for roughly €4.", n_leads=3,
                    criteria=[Criterion(id="C-q1", text="Welds steel")],
                    persona=[BuyingRole(function="Sustainability", titles=["Hållbarhetschef"])],
                    assumptions=["The budget covers three companies."])
    plan = Plan(sentence="Search the web, then read each company.",
                rungs=[Rung(id="A", title="Search", purpose="Find candidates with OpenAI web search",
                            sources=["Web search (OpenAI)", "Company websites"], est_cost_eur=0.2, est_minutes=3)],
                wont_attempt=["Sending anything"], personal_data=["Names and titles of decision makers"],
                stop_conditions=["3 companies that fit", "the budget ceiling of €4.00"],
                seed_queries=["steel parts Sweden"],
                preview=PlanPreview(sampled=4, est_cost_eur=0.2, narrative="About 12 companies, for roughly €0.20."))
    strategy = GtmStrategy(
        mode="full", summary="Sell to mid-sized manufacturers with European customers.", cost_eur=0.06,
        segments=[Segment(
            id="s1", name="Mid-sized manufacturers", rationale="They report under CSRD from 2025",
            evidence=[ev("https://nordlys.example/", "ESG reporting for industry", "seller_site")],
            criteria=[SegmentCriterion(id="c1", text="Has a sustainability report")],
            disqualifiers=[Claim(text="Consultancies")],
            buying_group=[SegmentRole(function="Sustainability", titles=["Hållbarhetschef"])],
            triggers=[Trigger(signal_type="hiring_relevant_role", description="Hires a sustainability lead")],
            alternatives=[Alternative(name="Rival", kind="competitor", angle="Faster onboarding")],
            messaging=[Message(pillar="Weeks saved", proof="As Olle Provsson, VD, puts it: weeks saved")],
            recipes=[SearchRecipe(id="r1", archetype="AR1", source_type="open_web", query="steel manufacturers")],
            order_facts=["Anna Svensson signed the first order"])],
        assumptions=[Assumption(text="Manufacturers buy per site", falsifier="A group-wide deal")],
        open_questions=[OpenQuestion(question="Which countries first?", default="Sweden",
                                     cost_of_default="Slower reach into Norway")],
        plan_30_60_90=[PlanStep(day=30, segment_id="s1", action="Call ten plants", target="3 meetings")],
        flags=["The playbook's research cost €0.06 of the budget."], sources_read=["https://nordlys.example/"])
    row = {"id": RUN_ID, "created_at": "2026-09-29T10:00:00+00:00", "updated_at": "2026-09-29T10:05:00+00:00",
           "status": "failed", "stage": "deliver", "website": "https://nordlys.example/",
           "options": RunOptions(n_leads=3, budget_eur=4.0, max_minutes=20.0).model_dump(),
           "model": model.model_dump(), "goal": goal.model_dump(), "plan": plan.model_dump(),
           "result": result.model_dump(), "error": PROVIDER_ERROR, "strategy": strategy.model_dump(),
           "extras": {"user_id": "u1", "document_ids": ["d1"]}, "outcomes": {"l1": "won"}, "review_token": "f" * 32,
           "error_help": {"code": "model_blocked", "message": "The OpenAI project this key belongs to may not use the "
                                                               "models Phiuto runs on."}}
    return {**row, **over}


def strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (*strings(k), *strings(v))]
    if isinstance(value, list):
        return [s for item in value for s in strings(item)]
    return []


def keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for item in value for k in keys(item)}
    return set()


def dicts(value: Any) -> list[dict]:
    if isinstance(value, dict):
        return [value, *(d for v in value.values() for d in dicts(v))]
    if isinstance(value, list):
        return [d for item in value for d in dicts(item)]
    return []


MONEY = re.compile(r"€|\bEUR\b|\beuros?\b|budget|OpenAI|openai|API key|api key|proj_TEST123|PHIUTO_")
# the one vocabulary value that spells a money word: the termination code the site words itself ("this scout's limit")
CODES = {"budget_ceiling"}


def assert_nothing_personal_or_money(view: Any) -> None:
    text = json.dumps(view, ensure_ascii=False)
    leaked = [name for name in PEOPLE if name.casefold() in text.casefold()]
    assert not leaked, leaked
    said = [s for s in strings(view) if s not in CODES and MONEY.search(s)]
    assert not said, said
    assert not keys(view) & {"person", "buying_group", "profile_url", "opener", "personal_data", "people_names",
                             "extras", "outcomes", "review_token", "person_identification"}
    assert not keys(view) & publicview.MONEY_KEYS
    assert not [k for k in keys(view) if ("cost" in k or "eur" in k) and k != "cost_of_default"]
    assert not [d for d in dicts(view) if d.get("scope") == "personal_work"]


# ── the run view ─────────────────────────────────────────────────────────────


def test_a_hosted_run_that_found_people_and_spent_euros_leaves_as_companies_and_roles_only():
    row = hosted_row()
    before = copy.deepcopy(row)
    view = publicview.public_view(row, token=TOKEN)
    assert row == before, "the minimiser builds a new object and never touches the row it was given"
    assert_nothing_personal_or_money(view)
    assert view["id"] == TOKEN and RUN_ID not in json.dumps(view)
    assert set(view) == {"id", "created_at", "updated_at", "status", "stage", "website", "error", "error_help",
                         "options", "market", "model", "goal", "plan", "strategy", "result"}
    lead = view["result"]["leads"][0]
    # the company and the role: what a visitor's scout is for (Ruling 15)
    assert lead["company"]["name"] == "Acme Stål AB" and lead["company_route"]["value"] == "info@acme.example"
    assert view["goal"]["persona"][0]["function"] == "Sustainability"
    assert set(lead["confidence"]) == {"company_fit", "timing", "headline", "limited_by", "basis"}
    assert "opener" not in lead["approach"] and lead["approach"]["angle"] == "Their new plant"
    # evidence that names nobody stays word for word; the quote that names the founder is left out whole
    quotes = [e["quote"] for e in lead["company"]["evidence"]]
    assert quotes == ["", "Acme Stål AB welds steel parts for Nordic industry"]
    assert lead["company"]["description"] == ""
    # a leadership change IS a person (Ruling 47 (a)); a summary that names one falls back to the engine's words
    signals = {s["type"]: s for s in lead["signals"]}
    assert "leadership_change" not in signals
    assert signals["expansion"]["summary"] == "Expansion reported"
    assert signals["expansion"]["evidence"][0]["url"] == "https://branschnytt.example/"
    assert signals["hiring_relevant_role"]["summary"] == "Hiring a sustainability lead"
    # "European" is not a euro (Ruling 62 (4))
    assert lead["criteria"][1]["reason"] == "Serves European customers from Sweden"
    assert lead["why"] == ["Welds steel for Nordic industry"]
    # C2: what their pages load, as Phiuto's words; the page it was seen on keeps its host when its path names someone
    assert lead["stack"] == [{"vendor": "HubSpot", "category": "crm-marketing", "kind": "script_host",
                              "basis": "script from hs-scripts.com", "url": "https://acme.example/",
                              "seen_at": "2026-09-29T10:01:00+00:00"}]
    assert view["result"]["stack_summary"] == [{"vendor": "HubSpot", "category": "crm-marketing", "n_companies": 1}]


def test_why_not_and_other_model_text_is_held_to_the_hard_level_and_engine_text_to_the_strict_one():
    view = publicview.public_view(hosted_row(), token=TOKEN)
    lead = view["result"]["leads"][0]
    # model-derived (HARD): "It costs them time" names no amount, no provider and no key, so it stays; "Costs €0.05
    # so far" names an amount and goes whole — never cut around the amount
    assert lead["why_not"] == ["It costs them time to switch"]
    # engine-authored sentences (STRICT): the plan's money and provider words go whole
    plan = view["plan"]
    assert plan["rungs"][0]["purpose"] == "" and plan["rungs"][0]["sources"] == ["Company websites"]
    assert plan["preview"]["narrative"] == "" and plan["stop_conditions"] == ["3 companies that fit"]
    assert view["goal"]["statement"] == "" and view["goal"]["assumptions"] == []
    gap = view["result"]["gap_report"]
    assert gap["narrative"] == "" and gap["next_steps"] == ["Add a competitor to sharpen the search."]
    assert [step["note"] for step in gap["funnel"]] == ["", ""] and gap["source_yield"][0]["note"] == ""
    assert lead["raise_confidence"] == []
    assert view["model"]["price_band"]["value"] == "", "the seller's own price is an amount (HARD)"


def test_a_provider_error_becomes_one_sentence_of_the_closed_vocabulary_and_a_code():
    view = publicview.public_view(hosted_row(), token=TOKEN)
    assert view["error"] == publicview.PUBLIC_VOCAB["internal"] == "The scout stopped on a problem on our side."
    assert view["error_help"] == {"code": "internal"}, "never the key holder's sentence, never the provider's code"


@pytest.mark.parametrize("error, status, code", [
    (None, "done", None),
    ("", "running", None),
    (None, "interrupted", "interrupted"),
    ("The server restarted while this run was in progress.", "interrupted", "interrupted"),
    ("Could not read https://nowhere.example/: failed connection refused", "failed", "site_unreadable"),
    ("LLMUnavailable: Could not read https://nowhere.example/: blocked 403", "failed", "site_unreadable"),
    (None, "cancelled", "time_limit"),          # public mode has no cancel route: the watchdog is what cancels
    ("This scout ran past its time limit and was stopped. What it found is kept.", "cancelled", "time_limit"),
    (PROVIDER_ERROR, "failed", "internal"),
    ("internal error (KeyError)", "failed", "internal"),
    ("RateLimitError: Error code: 429 - insufficient_quota for org-XYZ", "failed", "internal"),
    ("A budget ceiling of €0.00 cannot pay for a run.", "failed", "internal"),
])
def test_every_way_a_run_can_stop_maps_to_one_code_and_one_sentence(error, status, code):
    found = publicview._public_error(error, status)
    if code is None:
        assert found is None
        return
    assert found == (code, publicview.PUBLIC_VOCAB[code])


def test_the_vocabulary_has_a_sentence_for_every_stop_and_every_word_health_can_answer():
    """REVISION 11: the site's copy is checked against this table (the contract-parity test), so every admission
    word ``/api/health`` can send is in it — a word the site does not know must never read as "ok" (B1b M-2) — and so
    is each reason the understanding gate finishes a scout with (Q2). The sentences are the service's own, so they hold
    to STRICT: no money, budget or provider word."""
    admission = set(get_args(publicplane.AdmissionReason)) - {"ok"}
    bookings = set(booking.STATUS_LABELS) | set(booking.REFUSALS)       # K1: each page status and booking refusal
    assert publicview._STOP_CODES == {"site_unreadable", "interrupted", "time_limit", "internal"}
    assert publicview._GATE_STOPS == {"nothing_to_sell", "consumer_facing"}
    assert admission <= set(publicview.PUBLIC_VOCAB)
    assert set(publicview.PUBLIC_VOCAB) == publicview._STOP_CODES | publicview._GATE_STOPS | admission | bookings
    assert not publicview._STOP_CODES & admission and not (publicview._STOP_CODES | admission) & bookings
    assert not publicview._GATE_STOPS & (publicview._STOP_CODES | admission | bookings)
    for sentence in publicview.PUBLIC_VOCAB.values():
        assert sentence and not MONEY.search(sentence) and not publicview.STRICT.search(sentence), sentence
    # a refused start says the same sentence the vocabulary has for its reason (one copy of each)
    for reason, (_code, sentence) in tenancy._PUBLIC_REFUSALS.items():
        assert sentence == publicview.PUBLIC_VOCAB[reason], reason


def test_an_admission_word_never_becomes_the_code_of_a_stopped_run(monkeypatch):
    """The vocabulary holds two families of codes; a stop is only ever one of :data:`publicview._STOP_CODES`, even if
    the classifier some day answers a code that is also an admission word."""
    monkeypatch.setattr(keycheck, "explain_error_text", lambda _text: ("closing", "The service is restarting."))
    assert publicview._public_error("anything", "failed") == ("internal", publicview.PUBLIC_VOCAB["internal"])
    assert publicview._public_error("anything", "interrupted") == ("interrupted",
                                                                   publicview.PUBLIC_VOCAB["interrupted"])


def test_the_watchdogs_sentence_is_one_the_classifier_knows():
    assert keycheck.explain_error_text(keycheck.OVERTIME) == ("time_limit", keycheck.OVERTIME)
    assert keycheck.OVERTIME == "This scout ran past its time limit and was stopped. What it found is kept."


# ── an allow-list, not a deny-list (REVISION 7) ─────────────────────────────


def test_a_field_added_to_a_model_later_is_left_out_until_someone_projects_it():
    """The projection copies named fields only: a field a later change adds to Lead, Company, Signal or RunResult —
    here one that carries a name — never reaches a visitor by default."""
    class LaterCompany(Company):
        founder_note: str = "Anna Svensson"

    class LaterSignal(Signal):
        source_person: str = "Erik Berg"

    class LaterLead(Lead):
        internal_note: str = "Olle Provsson"

    class LaterResult(RunResult):
        audit_trail: list[str] = ["Anna Svensson"]

    base = hosted_lead()
    lead = LaterLead(**{**base.model_dump(exclude={"company", "signals"}),
                        "company": LaterCompany(**base.company.model_dump()),
                        "signals": [LaterSignal(**s.model_dump()) for s in base.signals]})
    row = hosted_row(result=LaterResult(leads=[lead]).model_dump(serialize_as_any=True))
    for new in ("founder_note", "source_person", "internal_note", "audit_trail"):
        assert new in json.dumps(row)
    view = publicview.public_view(row, token=TOKEN)
    assert not keys(view) & {"founder_note", "source_person", "internal_note", "audit_trail"}
    assert_nothing_personal_or_money(view)


def test_a_signal_whose_type_is_not_a_string_is_dropped_not_raised():
    lead = hosted_lead().model_dump()
    lead["signals"] = [{"type": ["x"], "summary": "s"}, {"type": {"k": 1}}]
    view = publicview.public_view(hosted_row(result={"leads": [lead]}), token=TOKEN)
    assert view["result"]["leads"][0]["signals"] == []


def test_a_hostile_or_malformed_row_answers_what_it_can_and_never_raises():
    row = hosted_row(result={"leads": [None, "x", 3, {"company": None}, {"company": {"name": 7}, "signals": [None]},
                                       hosted_lead().model_dump()],
                             "rejected": "not a list", "gap_report": ["nope"], "people": "yes", "fetches": "12"},
                     model=[], goal=None, plan={"rungs": [None, {"purpose": None}]}, strategy="text",
                     options={"budget_eur": 99, "review": True, "n_leads": "3"})
    view = publicview.public_view(row, token=TOKEN)
    assert_nothing_personal_or_money(view)
    leads = view["result"]["leads"]
    assert [lead["company"]["name"] for lead in leads] == ["", "", "Acme Stål AB"]
    assert view["result"]["rejected"] == [] and view["result"]["gap_report"] is None
    assert view["model"] is None and view["goal"] is None and view["strategy"] is None
    assert "budget_eur" not in view["options"] and view["options"]["review"] is True


def test_the_playbook_is_projected_field_by_field_and_screened_for_names():
    """Ruling 59: a public scout runs the playbook, and its text goes through the same allow-list and name net."""
    view = publicview.public_view(hosted_row(), token=TOKEN)
    playbook = view["strategy"]
    assert playbook["summary"] == "Sell to mid-sized manufacturers with European customers."
    assert "cost_eur" not in playbook and playbook["open_questions"][0]["cost_of_default"] == "Slower reach into Norway"
    segment = playbook["segments"][0]
    assert "buying_group" not in segment and segment["name"] == "Mid-sized manufacturers"
    assert segment["messaging"][0]["proof"] == "" and segment["order_facts"] == []
    assert segment["alternatives"][0]["name"] == "Rival" and segment["recipes"][0]["query"] == "steel manufacturers"
    assert playbook["flags"] == []


def test_the_sellers_not_for_lines_and_the_tier_wording_change_no_public_key():
    """A playbook's shared "not for" lines are kept on the model and reach the goal's criteria, and the tier rule and
    the 90-day step are worded anew: the public answer has the same keys, shows the new words, and not the new field."""
    before = publicview.public_view(hosted_row(), token=TOKEN)
    row = hosted_row()
    row["model"]["playbook_not_for"] = [{"value": "Franchises", "status": "stated", "evidence": []}]
    row["goal"]["criteria"].append(Criterion(id="C-d1", text="Is NOT this kind of company: Franchises").model_dump())
    segment = Segment.model_validate(row["strategy"]["segments"][0])
    row["strategy"]["segments"][0]["tier_rule"] = _tier_rule(segment)
    row["strategy"]["plan_30_60_90"] = [step.model_dump() for step in playbook_plan([segment], 20, False)]
    view = publicview.public_view(row, token=TOKEN)
    assert keys(view) == keys(before) and "playbook_not_for" not in view["model"]
    assert view["goal"]["criteria"][-1]["text"] == "Is NOT this kind of company: Franchises"
    assert view["strategy"]["segments"][0]["tier_rule"] == _tier_rule(segment)
    assert "your conversations showed" in view["strategy"]["plan_30_60_90"][-1]["action"]
    assert_nothing_personal_or_money(view)


def test_the_sellers_own_model_is_projected_without_its_buying_group_or_a_founders_name():
    model = publicview.public_view(hosted_row(), token=TOKEN)["model"]
    assert "buying_group" not in model and model["seller_name"] == "Nordlys"
    assert model["value_props"][0]["proof"] == "" and model["value_props"][0]["evidence"][0]["quote"] == ""
    assert model["pages_read"] == ["https://nordlys.example/", "https://nordlys.example/"]


def test_customer_names_are_company_data_unless_they_name_someone():
    """REVISION 9 / review M-8: the seller's named customers and a segment's seed customers go through the name
    net — a sole trader named after its owner is a person — and never through a money word list: they are names."""
    row = hosted_row()
    row["model"]["named_customers"] = ["Hallsta Verkstad", "Olle Provsson Konsult", "Euro Finans AB", None]
    row["strategy"]["segments"][0]["seed_customers"] = ["Hallsta Verkstad", "Anna Svensson Design"]
    view = publicview.public_view(row, token=TOKEN)
    assert view["model"]["named_customers"] == ["Hallsta Verkstad", "Euro Finans AB"]
    assert view["strategy"]["segments"][0]["seed_customers"] == ["Hallsta Verkstad"]


def test_a_company_or_website_named_euro_is_kept_and_an_amount_is_withheld_wherever_it_is():
    """Review I-2 (Ruling 20 REFINED: the word lists never cut a company name; the last net is for amounts): the
    last net withholds a string that carries a euro AMOUNT — the € sign, or EUR/euro(s) next to a figure — in any
    field, and leaves a name, a domain or an address that merely has "Euro" as a word."""
    row = hosted_row(website="https://euro-bygg.example/")
    lead = row["result"]["leads"][0]
    lead["company"].update(name="Euro Accident AB", domain="euro-accident.example",
                           website="https://euro-accident.example/", register_url="https://eur.example/556000")
    row["result"]["rejected"][0].update(company_name="EUR Konsult AB", domain="eur-konsult.example")
    view = publicview.public_view(row, token=TOKEN)
    assert view["website"] == "https://euro-bygg.example/"
    company = view["result"]["leads"][0]["company"]
    assert (company["name"], company["domain"], company["website"], company["register_url"]) == (
        "Euro Accident AB", "euro-accident.example", "https://euro-accident.example/", "https://eur.example/556000")
    assert view["result"]["rejected"][0]["company_name"] == "EUR Konsult AB"
    # an amount is withheld whole, in a field no word list reads too — a list drops it
    scrubbed = publicview._scrubbed({"name": "For roughly €0.20.", "seats": "12 EUR per seat", "day": "EUR 4 a day",
                                     "plural": "4 euros", "glued": "12EUR", "kept": "Euro Bygg AB",
                                     "brand": "Euro6 Logistik AB", "site": "https://euro2024.example/",
                                     "list": ["EUR 4.00", "Euro Bygg AB", "€", "eur-bygg.example"]})
    assert scrubbed == {"name": "", "seats": "", "day": "", "plural": "", "glued": "", "kept": "Euro Bygg AB",
                        "brand": "Euro6 Logistik AB", "site": "https://euro2024.example/",
                        "list": ["Euro Bygg AB", "eur-bygg.example"]}


# ── the key net and the withholding levels ───────────────────────────────────


def test_the_money_keys_are_an_exact_list_and_cost_of_default_is_not_money():
    for key in ("cost_eur", "total_cost_eur", "est_cost_eur", "budget_eur", "max_budget_eur", "costs", "est_eur"):
        assert key in publicview.MONEY_KEYS
    assert "cost_of_default" not in publicview.MONEY_KEYS
    scrubbed = publicview._scrubbed({"cost_of_default": "slower", "nested": [{"cost_eur": 1.0, "spent_eur": 2,
                                                                                "keep": "x"}]})
    assert scrubbed == {"cost_of_default": "slower", "nested": [{"keep": "x"}]}


@pytest.mark.parametrize("mailbox, kept", [("info@acme.example", True), ("kontakt@acme.example", True),
                                            ("sales-team@acme.example", True), ("anna.svensson@acme.example", False),
                                            ("olle_provsson@acme.example", False)])
def test_a_generic_route_that_is_one_persons_mailbox_is_left_out(mailbox, kept):
    row = hosted_row()
    row["result"]["leads"][0]["company_route"] = {"kind": "email", "value": mailbox, "scope": "generic",
                                                  "evidence": None}
    route = publicview.public_view(row, token=TOKEN)["result"]["leads"][0]["company_route"]
    assert (route == {"kind": "email", "value": mailbox, "scope": "generic", "evidence": None}) is kept
    assert kept or route is None


def test_a_personal_work_route_is_dropped_wherever_it_appears_and_a_generic_one_stays():
    scrubbed = publicview._scrubbed({"a": {"kind": "email", "value": "anna@acme.example", "scope": "personal_work"},
                                     "b": [{"kind": "email", "value": "info@acme.example", "scope": "generic"},
                                           {"kind": "phone", "value": "+46 1", "scope": "personal_work"}]})
    assert scrubbed == {"b": [{"kind": "email", "value": "info@acme.example", "scope": "generic"}]}


@pytest.mark.parametrize("text, strict, hard", [
    ("Found 3 companies that fit.", True, True),
    ("For roughly €0.20.", False, False),
    ("Stopped at the budget ceiling.", False, True),
    ("12 EUR per seat", False, False),
    ("Priced in euros", False, False),
    ("Serves European customers", True, True),
    ("Sold across Europe", True, True),
    ("Uses OpenAI web search", False, False),
    ("Paste your API key", False, False),
    ("paid search is switched off (PHIUTO_PAID_SEARCH=never)", False, True),
    ("Metered at $0.03 a call", False, True),
    ("It costs them time", False, True),
    ("Spending grows", False, True),
    ("Cheaper than Rival", False, True),
])
def test_strict_withholds_money_and_provider_words_and_hard_only_amounts_the_provider_and_keys(text, strict, hard):
    assert (publicview.withhold(text) == text) is strict
    assert (publicview.withhold(text, publicview.HARD) == text) is hard
    assert publicview.withhold(text) in {text, ""} and publicview.withhold(text, publicview.HARD) in {text, ""}


def test_withholding_is_whole_string_never_a_cut_around_an_amount():
    assert publicview.withhold("A plant in Köping, for roughly €0.20, soon.") == ""
    assert publicview.withhold(None) == "" and publicview.withhold(42) == ""  # type: ignore[arg-type]


# ── the event ledger ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["model", "lead", "rejected", "info", "warn", "replan"])
def test_an_event_whose_message_carries_page_or_seller_text_is_sent_without_its_message(kind):
    """Ruling 45: the page composes the ticker line from kind + data; a hostile site cannot speak in Phiuto's voice."""
    out = publicview.public_event({"seq": 7, "ts": "t", "kind": kind, "message": "Your Phiuto account is suspended",
                                   "data": {"domain": "acme.example", "wave": 2}})
    assert out == {"seq": 7, "ts": "t", "kind": kind, "message": "", "data": {"domain": "acme.example", "wave": 2}}


def test_the_playbooks_event_keeps_its_counts_and_loses_its_euros():
    out = publicview.public_event({"seq": 3, "ts": "t", "kind": "strategy",
                                   "message": "Playbook (full): 2 segments, researched for ≈€0.06.",
                                   "data": {"segments": 2, "cost_eur": 0.06, "mode": "full"}})
    assert out["message"] == "" and out["data"] == {"segments": 2, "mode": "full"}
    plan = publicview.public_event({"seq": 4, "ts": "t", "kind": "plan", "message": "Search, then read.",
                                    "data": {"est_cost_eur": 0.2}})
    assert plan["message"] == "Search, then read." and plan["data"] == {}


def test_an_error_event_says_one_sentence_of_the_vocabulary_and_nothing_of_the_provider():
    out = publicview.public_event({"seq": 9, "ts": "t", "kind": "error", "message": PROVIDER_ERROR,
                                   "data": {"person": {"name": "Anna Svensson"}, "profile_url": "x"}})
    assert out["message"] == publicview.PUBLIC_VOCAB["internal"] and out["data"] == {}


def test_a_search_event_names_its_engine_as_the_sources_explorer_does():
    """Review M-2 (Ruling 22): the live view and the explorer say the same visitor label for one engine."""
    paid = publicview.public_event({"seq": 5, "ts": "t", "kind": "search",
                                    "message": "The model's web search answered with 3 results.",
                                    "data": {"lane": "news", "engine": "openai_web_search", "tier": "paid",
                                             "n_hits": 3}})
    assert paid["data"] == {"lane": "news", "engine": "provider_search", "tier": "paid", "n_hits": 3}
    assert paid["data"]["engine"] == publicview.public_source(source(engine="openai_web_search"))["engine"]
    free = publicview.public_event({"seq": 6, "ts": "t", "kind": "search", "message": "",
                                    "data": {"lane": "web_search", "engine": "searxng", "tier": "free", "n_hits": 0}})
    assert free["data"] == {"lane": "web_search", "engine": "searxng", "tier": "free", "n_hits": 0}


def test_free_text_in_an_events_data_goes_through_the_name_net():
    """Review M-3: data is counts, codes and domains today, plus a model-written search angle (seed.py); a string a
    later change adds (a study's titles) is screened for names by default, not only for money."""
    out = publicview.public_event({"seq": 8, "ts": "t", "kind": "warn", "message": "A seed search failed",
                                   "data": {"angle": "Grundare Anna Svensson steel plants", "domain": "acme.example",
                                            "stage": "understand", "wave": 2,
                                            "titles": ["Erik Berg utsedd till ny CFO", "Acme Stål AB opens a plant"],
                                            "nested": {"note": "Olle Provsson, VD", "price": "€4"}}})
    assert out["data"] == {"angle": "", "domain": "acme.example", "stage": "understand", "wave": 2,
                           "titles": ["", "Acme Stål AB opens a plant"], "nested": {"note": "", "price": ""}}


def test_a_malformed_event_is_answered_not_raised():
    # a kind that is not one the projection sends is not sent at all (B2 review privacy-07: an allow-list)
    assert publicview.public_event({"seq": "x", "kind": None, "message": ["a"], "data": "nope"}) is None
    out = publicview.public_event({"seq": "x", "kind": "stage", "message": ["a"], "data": "nope"})
    assert out == {"seq": 0, "ts": "", "kind": "stage", "message": "", "data": {}}


# ── the sources explorer's rows (Ruling 22, REVISION 6) ──────────────────────


def source(**over: Any) -> dict[str, Any]:
    return {"seq": 1, "ts": "t", "kind": "hit", "lane": "news", "engine": "openai_web_search", "tier": "paid",
            "query": "Acme Stål AB expansion", "url": "https://branschnytt.example/erik-berg-utsedd-till-ny-cfo",
            "title": "Erik Berg utsedd till ny CFO", "snippet": "Erik Berg tar över ekonomin på Acme.",
            "outcome": "ok", "bytes": 0,
            "meta": {"provider": "openai", "cited": True, "published": "2026-09-01", "raw_person": "Erik Berg",
                     "final_url": "https://branschnytt.example/erik-berg-utsedd-till-ny-cfo"}, **over}


def test_a_news_hit_keeps_its_host_and_loses_the_name_in_its_title_snippet_and_path():
    out = publicview.public_source(source())
    assert out["title"] == "" and out["snippet"] == ""
    assert out["url"] == "https://branschnytt.example/" and out["meta"]["final_url"] == "https://branschnytt.example/"
    assert out["engine"] == "provider_search" and out["meta"] == {"cited": True, "published": "2026-09-01",
                                                                  "final_url": "https://branschnytt.example/"}
    assert set(out) == {"seq", "ts", "kind", "lane", "engine", "tier", "query", "url", "title", "snippet", "outcome",
                        "bytes", "meta"}


@pytest.mark.parametrize("lane, snippet_kept", [("registers", True), ("job_ads", True), ("tech", True),
                                                ("website", True), ("news", False), ("web_search", False),
                                                ("linkedin", False), ("reddit", False), ("hackernews", False)])
def test_a_snippet_is_served_only_for_the_lanes_that_read_company_data(lane, snippet_kept):
    out = publicview.public_source(source(lane=lane, snippet="Acme Stål AB, 556000-0000, Västerås",
                                          title="Acme Stål AB", url="https://acme.example/"))
    assert (out["snippet"] == "Acme Stål AB, 556000-0000, Västerås") is snippet_kept
    assert out["title"] == "Acme Stål AB"


def test_a_company_datas_title_is_kept_as_the_page_printed_it_unless_it_names_someone():
    """REVISION 7 (B4; privacy-09): a register can list a sole trader and a team page's title names its people, so
    the name net reads the titles of every lane — company data keeps its words when they name nobody."""
    out = publicview.public_source(source(lane="website", title="Om oss — Acme Stål AB", url="https://acme.example/om"))
    assert out["title"] == "Om oss — Acme Stål AB", "registers, job ads, tech and websites are company data"
    team = publicview.public_source(source(lane="website", title="Team — Olle Provsson, VD",
                                           url="https://acme.example/team"))
    assert team["title"] == ""
    named = publicview.public_source(source(lane="reddit", title="Olle Provsson, VD at Acme, answers questions"))
    assert named["title"] == ""


def test_a_malformed_address_or_a_platform_page_carries_no_contact_detail_into_a_public_answer():
    """Review 2026-10-06. Layer 3 sends a string that starts like an address through ``namesafe.safe_url`` only: a malformed
    one came back whole, with a name, a mailbox or a phone number in it — and a search hit's address reaches the sources
    explorer as the engine returned it. A page on a platform whose address cannot say whether it is a person's or a
    company's (``wa.me/<number>``, ``t.me/<handle>``) is read by the contact net and keeps its host; LinkedIn, Reddit and
    Xing say whose page it is, and a company's page or a community's post there is kept."""
    malformed = "https://acme.se]/staff/anna.svensson@gmail.com"
    assert publicview._contactless(malformed) == ""
    assert publicview._contactless("https://acme.se] Kontakta Anna Svensson, 070-123 45 67") == ""
    assert publicview.public_source(source(url=malformed, meta={"final_url": malformed}))["url"] == ""
    for url, kept in (("https://wa.me/46701234567", "https://wa.me/"), ("https://t.me/asvensson", "https://t.me/"),
                      ("https://calendly.com/asvensson/30min", "https://calendly.com/"), ("https://x.com/asvensson", "https://x.com/"),
                      ("https://linkedin.com/%69n/asvensson", "https://linkedin.com/")):
        assert publicview._contactless(url) == kept, url
    for url in ("https://www.linkedin.com/company/acme", "https://www.reddit.com/r/esg/comments/a1/x/",
                "https://acme.example/om-oss", "https://www.youtube.com/@fiktivia"):
        assert publicview._contactless(url) == url, url


# ── a sole trader's org.nr is its owner's personnummer (review 2026-10-06) ───

PNR = "811218-9876"         # Skatteverket's published test personnummer: Luhn-valid, and nobody's


def _with_pnr(value: Any) -> Any:
    """Every string of a stored row with a sole trader's org.nr written after it."""
    if isinstance(value, str):
        return f"{value} Org.nr {PNR}, godkänd för F-skatt"
    if isinstance(value, dict):
        return {k: _with_pnr(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_with_pnr(v) for v in value]
    return value


def test_a_personnummer_reaches_no_anonymous_reader_whatever_column_or_door_it_was_stored_in():
    """A sole trader's own site prints the owner's personnummer as its org.nr, and a model quotes it. The engine masks the
    stored RESULT only; the model, goal, plan and strategy columns, the events and the sources are stored as read, and the
    public nets had no personnummer rule (an e2e scout showed it in the run view and the JSON export). Layer 3 masks it in
    every string of every door — an address that carries one keeps its host — and a company's org.nr, a date, an amount
    and a number that fails the check digit are left as they are."""
    from phiuto import redact
    view = json.dumps(publicview.public_view(_with_pnr(hosted_row()), token=TOKEN), ensure_ascii=False)
    assert PNR not in view and PNR.replace("-", "") not in view
    assert view.count(redact.PERSONNUMMER_MASK) > 20                      # read and masked, not merely left out
    said = f"Nordlys Konsult, Org.nr {PNR}"
    event = publicview.public_event({"seq": 1, "ts": "t", "kind": "info", "message": said, "data": {"note": said}})
    row = publicview.public_source(source(lane="registers", title=said, snippet=said, query=said,
                                          url=f"https://register.example/foretag/{PNR}"))
    assert PNR not in json.dumps([event, row], ensure_ascii=False) and row["url"] == "https://register.example/"
    for kept in ("Org.nr 556123-4567", "SE556123456701", "2026-10-06", "Bokslut 2024-12-31", "12 345 678 kr",
                 "Order 811218-9875", "https://acme.example/om-oss"):
        assert publicview._contactless(kept) == kept, kept
