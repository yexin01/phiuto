"""The word lists, the name net and the key net, pinned field by field (B2f; B2 review tests-03, tests-10, tests-11,
privacy-08).

``test_public_privacy`` walks the fields its fixture shows with a contact and a name probe. The money and provider
WORDS were pinned only through the euro sign — which the last net catches on every string anyway — so an engine
sentence read as a model's (STRICT lost) or a model's line read as raw (HARD lost) passed every test, and a field the
fixture left empty was never probed at all. Here every string of a hosted-shaped run with every field filled is
replaced by a probe carrying such words and no amount: an engine-written field may let none of them out, a
model-written one not the provider's, and only a field no word list reads by design (a quote, a name, a URL, an
identifier: Ruling 20 REFINED) may carry them; the name probe as ``test_public_privacy`` has it. And the key net over
what no projection shapes — an event's data — is pinned for every key it drops.

Pure functions over hosted-shaped rows; no network."""

from __future__ import annotations

import copy
import json
import re
from typing import Any

import pytest

from phiuto import publicview
from phiuto.api.responses import JSONResponse
from tests.test_public_privacy import ENGINE, NAME_PROBE, STRUCTURED, VOUCHING_SOURCES, _generic, _leaves
from tests.test_publicview import TOKEN, hosted_row, keys

STRICT_PROBE = "within the budget ceiling, at list price"          # no amount: only STRICT reads these words
HARD_PROBE = "as OpenAI says, paste your api key"                   # the provider and a key, no amount

# Fields the ENGINE writes, held to STRICT (``_Screen.engine``) — or composed around a model's words and held to STRICT
# and the name net (``_Screen.mixed``).
ENGINE_SCREENED = {
    "plan.sentence", "plan.rungs[].title", "plan.rungs[].purpose", "plan.rungs[].sources[]", "plan.wont_attempt[]",
    "plan.stop_conditions[]", "plan.preview.binding_constraint", "plan.preview.narrative",
    "result.gap_report.narrative", "result.gap_report.next_steps[]", "result.gap_report.funnel[].label",
    "result.gap_report.funnel[].note", "result.gap_report.source_yield[].label",
    "result.gap_report.source_yield[].note",
    "result.leads[].confidence.limited_by", "result.leads[].confidence.basis[]", "result.leads[].routing.reason",
    "result.leads[].raise_confidence[]", "goal.statement", "goal.assumptions[]", "model.gaps_flagged[]",
    "strategy.flags[]"}
MIXED = {"goal.statement", "goal.assumptions[]", "model.gaps_flagged[]", "strategy.flags[]"}      # and the name net
# Fields no word list reads, by design: evidence quotes, names of companies and of the seller, URLs, identifiers and
# enumerations the engine chose. Everything else is text a model or the engine wrote, and is screened.
NOT_WORD_SCREENED = re.compile(
    r"(^|\.)(quote|url|source_url|website|pages_read\[\]|sources_read\[\]|named_customers\[\]|domain|seller_name|"
    r"seller_domain|seller_country|company_name|competitor|gaps\[\]|id|criterion_id|segment_id|kind|status|stage|mode|"
    r"origin|relation|language|verdict|route|reason_code|source_type|archetype|signal_type|confidence|created_at|"
    r"updated_at|fetched_at|independence_group|source_kind|termination)$"
    r"|^result\.leads\[\]\.company\.(name|city|country)$|^(strategy\.segments\[\]\.alternatives|model\.competitors)"
    r"\[\]\.name$"
    r"|^result\.studies\.\w+\.(study|source|top\[\]\.(title|snippet|subreddit))$")


def walked_row() -> dict[str, Any]:
    """``hosted_row`` with every text field the projection shows filled in: the walk probes what is there."""
    row = hosted_row()
    field = {"value": "Publishes a sustainability report", "status": "stated", "evidence": []}
    row["model"].update(tone="plain", gaps_flagged=["Nothing states the number of employees"],
                        competitors=[{"name": "Rival", "angle": "Faster onboarding", "status": "stated"}],
                        qualifying_attributes=[dict(field)], disqualifiers=[dict(field)], timing_signals=[dict(field)])
    row["model"]["icp"]["company_types"] = ["Manufacturers"]
    row["plan"]["preview"]["binding_constraint"] = "Few companies publish a sustainability report."
    row["goal"]["criteria"][0]["test_hint"] = "the about page"
    row["options"]["brief"] = "steel parts"
    row["result"]["leads"][0]["company"]["origin_note"] = "Found by a search for steel parts"
    segment = row["strategy"]["segments"][0]
    segment.update(tier_rule="Tier 1 above 100 staff")
    segment["criteria"][0]["test_hint"] = "the report page"
    segment["recipes"][0].update(rationale="They publish reports", source_url="https://nordlys.example/sources")
    segment["triggers"][0]["where_observable"] = "Job boards"
    row["strategy"]["plan_30_60_90"][0]["basis"] = "Three plants in Köping"
    post = {"title": "Anyone using Rival?", "url": "https://www.reddit.com/r/sweden/comments/abc/x/",
            "subreddit": "sweden", "score": 3, "num_comments": 1, "created_utc": 1.0, "snippet": "It was fine"}
    row["result"]["studies"] = {"reddit": {"study": "reddit", "source": "api", "n_queries": 1, "n_hits": 1,
                                           "themes": ["Reporting takes weeks", {"theme": "Switching", "posts": [0]}],
                                           "top": [post]}}
    return row


def walk(probe: str, *, skip: re.Pattern[str] | None = None) -> tuple[set[str], set[str]]:
    """Every string of the stored run (but the ``skip`` fields) replaced by ``probe`` and its own mark, projected once:
    the field patterns the marks came out of, and every pattern that was probed."""
    base = walked_row()
    chosen = [path for path, value in _leaves(base) if value and not (skip and skip.match(_generic(path)))]
    row, marks = copy.deepcopy(base), {}
    for i, path in enumerate(chosen):
        mark = f"ZQ{i}X"
        marks[mark] = _generic(path)
        target = row
        for p in path[:-1]:
            target = target[p]
        target[path[-1]] = f"{probe} {mark}"
    out = json.dumps(publicview.public_view(row, token=TOKEN), ensure_ascii=False)
    return {pattern for mark, pattern in marks.items() if mark in out}, set(marks.values())


def test_no_engine_sentence_lets_a_budget_or_price_word_out():
    leaked, probed = walk(STRICT_PROBE)
    assert ENGINE_SCREENED <= probed, f"the fixture no longer holds: {sorted(ENGINE_SCREENED - probed)}"
    assert leaked & ENGINE_SCREENED == set(), sorted(leaked & ENGINE_SCREENED)


def test_only_a_field_no_word_list_reads_lets_the_provider_or_a_key_out():
    leaked, probed = walk(HARD_PROBE)
    assert len(probed) > 150, "the fixture no longer exercises the projection"
    text = {field for field in leaked if not NOT_WORD_SCREENED.search(field)}
    assert text == set(), f"a model's or the engine's text says the provider: {sorted(text)}"


def test_a_name_passes_only_through_fields_no_model_or_page_wrote_with_every_field_filled():
    """``test_public_privacy``'s name walk probes the fields its fixture SHOWS; a field left empty there (an origin
    note, a tone, a tier rule, a study's themes, …) was never probed. The same rule, over every field filled."""
    leaked, probed = walk(NAME_PROBE, skip=VOUCHING_SOURCES)
    assert len(probed) > 160
    # the engine's own sentences (STRICT, no name net: Ruling 20), and the brief — a client's words, which a public
    # scout never takes (Ruling 12: its options are the service's envelope)
    engine_only = ENGINE_SCREENED - MIXED | {"options.brief"}
    text = {field for field in leaked if not STRUCTURED.search(field) and not ENGINE.match(field)
            and field not in engine_only
            and not re.match(r"^result\.studies\.\w+\.(study|source|top\[\]\.subreddit)$", field)}
    assert text == set(), f"a name passes through model or page text: {sorted(text)}"


def test_the_walk_can_see_a_lost_word_list(monkeypatch):
    """The walks prove nothing if they cannot fail: with STRICT read as HARD, the engine's budget words come out."""
    monkeypatch.setattr(publicview._Screen, "engine", lambda self, value: publicview.withhold(value, publicview.HARD))
    leaked, _probed = walk(STRICT_PROBE)
    assert leaked & ENGINE_SCREENED


# ── tests-11: guards that had no assertion ───────────────────────────────────


def test_a_number_json_cannot_carry_is_never_answered_and_a_boolean_is_not_a_count():
    """A stored NaN or infinity made the whole answer unwritable (``allow_nan=False``: a 500 for every read of the
    scout, for good), and ``True`` is an ``int`` to Python. Both guards — the projection's own readers and the last
    net's — had no test that fails without them (B2 review tests-11)."""
    row = hosted_row()
    lead = row["result"]["leads"][0]
    lead["signals"][2]["strength"], lead["confidence"]["headline"], lead["rank"] = float("nan"), float("inf"), True
    row["result"]["fetches"], row["plan"]["rungs"][0]["est_minutes"] = True, float("-inf")
    view = publicview.public_view(row, token=TOKEN)
    JSONResponse(view).render(view)                         # raises on a number JSON cannot carry
    shown = view["result"]["leads"][0]
    assert (shown["rank"], shown["confidence"]["headline"], view["result"]["fetches"]) == (0, 0, 0)
    hiring = next(s for s in shown["signals"] if s["type"] == "hiring_relevant_role")
    assert hiring["strength"] == 0 and view["plan"]["rungs"][0]["est_minutes"] == 0
    event = publicview.public_event({"seq": 1, "ts": "t", "kind": "plan", "message": "", "data": {
        "ratio": float("nan"), "spread": [float("inf"), 1], "deep": {"x": float("-inf")}}})
    assert event is not None and event["data"] == {"ratio": None, "spread": [None, 1], "deep": {"x": None}}
    JSONResponse(event).render(event)


# ── tests-10: the key net over what no projection shapes ─────────────────────


# The keys the key net drops, NAMED here (Rulings 6, 20 REFINED, 21, 15; X1a: a lead's raw ``extra_facts``): a list
# read from the module would lose a key together with the module, and the test would follow it.
NETTED_KEYS = ("cost_eur", "total_cost_eur", "est_cost_eur", "est_eur", "costs", "budget_eur", "max_budget_eur",
               "spent_eur", "reserved_eur", "settled_eur", "max_daily_spend_eur", "person", "buying_group",
               "profile_url", "opener", "personal_data", "people_names", "extras", "extra_facts", "outcomes",
               "review_token")


def test_the_key_net_is_exactly_the_keys_pinned_here():
    """A key added to the net is pinned here too; a key gone from it fails here, whatever else still passes."""
    assert publicview.DROP_KEYS == frozenset(NETTED_KEYS)


@pytest.mark.parametrize("key", NETTED_KEYS)
def test_the_key_net_drops_every_key_it_names_at_any_depth_of_an_events_data(key):
    """An event's data is the one object no allow-list shapes (``_counted`` rebuilds only the aggregate kinds), so the
    key net is what stands between it and a visitor: every key it names, at any depth, in a list or not."""
    out = publicview.public_event({"seq": 1, "ts": "t", "kind": "plan", "message": "", "data": {
        key: 4.0, "wave": 2, "nested": {key: {"x": 1}, "kept": 1}, "rows": [{key: "anything", "n": 3}]}})
    assert out is not None and key not in keys(out)
    assert out["data"] == {"wave": 2, "nested": {"kept": 1}, "rows": [{"n": 3}]}


# ── privacy-08: the screens no walk reaches ──────────────────────────────────


def test_an_address_whose_path_names_someone_is_cut_to_its_host_in_every_url_field_of_a_company():
    """The walks put a probe in place of a WHOLE string, so no address's path is ever probed: the company's website,
    its register page and its contact page each go through ``namesafe.safe_url``, and removing any one of the three
    failed no test (B2 review privacy-08)."""
    row = hosted_row()
    lead = row["result"]["leads"][0]
    lead["company"].update(website="https://acme.example/om-oss/anna-svensson/",
                           register_url="https://register.example/foretag/anna-svensson-konsult")
    lead["company_route"] = {"kind": "contact_page", "value": "https://acme.example/team/anna-svensson",
                             "scope": "generic", "evidence": None}
    shown = publicview.public_view(row, token=TOKEN)["result"]["leads"][0]
    assert (shown["company"]["website"], shown["company"]["register_url"], shown["company_route"]["value"]) == \
        ("https://acme.example/", "https://register.example/", "https://acme.example/")
    # through the whole view the projection's screen (layer 1) and the last net's cut (layer 3, which exempts only the
    # generic route) cover each other, so taking either one away alone changes no answer: each is pinned on its own
    alone = publicview._company(lead["company"], publicview._Screen(frozenset()))
    assert (alone["website"], alone["register_url"]) == ("https://acme.example/", "https://register.example/")
    assert publicview._contactless(lead["company"]["website"]) == "https://acme.example/"


def test_a_geography_that_names_someone_is_left_out_of_the_goal():
    """``goal.geographies`` vouches for words, so the name walks leave it out (a probe there would vouch for itself):
    its own screen is pinned here."""
    row = hosted_row()
    row["goal"]["geographies"] = ["Sweden", NAME_PROBE]
    assert publicview.public_view(row, token=TOKEN)["goal"]["geographies"] == ["Sweden"]


def test_a_sources_rows_query_is_held_as_a_models_words():
    """A row's query is the words a model or the engine searched with: the name net and HARD, as all model text —
    only a row's title and snippet had a test (``test_lanes``)."""
    row = {"seq": 1, "ts": "t", "kind": "query", "lane": "web_search", "engine": "searxng", "tier": "free",
           "url": "", "title": "", "snippet": "", "outcome": "ok", "bytes": 0, "meta": {}}
    for said in (f"{NAME_PROBE} Acme", HARD_PROBE):
        assert publicview.public_source({**row, "query": said})["query"] == "", said
    assert publicview.public_source({**row, "query": "steel parts Sweden"})["query"] == "steel parts Sweden"


def test_a_personal_route_is_dropped_from_an_events_data_and_a_leads_company_route():
    out = publicview.public_event({"seq": 1, "ts": "t", "kind": "info", "message": "", "data": {
        "route": {"kind": "email", "value": "anna.svensson@acme.example", "scope": "personal_work"},
        "routes": [{"kind": "phone", "value": "+46 70 123 45 67", "scope": "personal_work"}, {"n": 1}]}})
    assert out is not None and out["data"] == {"routes": [{"n": 1}]}
    row = hosted_row()
    row["result"]["leads"][0]["company_route"] = {"kind": "email", "value": "anna.svensson@acme.example",
                                                  "scope": "personal_work", "evidence": None}
    assert publicview.public_view(row, token=TOKEN)["result"]["leads"][0]["company_route"] is None
