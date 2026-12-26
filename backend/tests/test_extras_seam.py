"""The extras' seam, before anything calls them (X1a; INTEGRATION-extras §14 landing steps 1 and 3 and the lane table §4).

phiuto-12's extras (``phiuto.extras`` and its nine modules) are wired in three steps. This one gives them a place to
land and a door to leave by, and calls nothing: the stored fields (``Lead.extra_facts``, ``RunResult.market``,
``RunResult.moderation``), the flags ``Settings`` carries (``extras_flags``, built lazily: ``extras -> llm -> config``
is a cycle), the context's two slots, the two lanes the extras asked for (``statistics``, ``archive``) with the
policies §4 decided, the one-line re-screen in ``deliver.scrub_lead``, the wording ``deliver`` needs the day DNS or the
timeline is switched on, and the public projections ``publicview`` calls (``extras.public_lead`` / ``public_group`` /
``public_market`` / ``public_moderation``). The golden runs at the end prove the rest: with every default flag on, a
run is what it was, byte for byte, until X1b and X1c make the calls.

Offline: the fixture web, the canned model, no network."""

from __future__ import annotations

import asyncio
import copy
import dataclasses
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, get_args

import pytest

from phiuto import config, deliver, dnsfacts, extras, extras_types, publicview, store as store_module, timeline
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.engine import Engine
from phiuto.extras import ExtrasFlags
from phiuto.lanes import LANE_POLICY, Lane, LanePolicy
from phiuto.models import (Company, CompetitorView, Evidence, GoalSpec, Lead, ModelField, ProductModel, RunOptions,
                           RunResult, Signal)
from phiuto.store import SOURCE_LANES, Store
from tests.test_public_privacy import EXTRAS, extras_row
from tests.test_publicview import TOKEN, hosted_row, keys

BACKEND = Path(__file__).resolve().parent.parent

# every key the extras add to what a visitor reads: the lead's (``extras.PUBLIC_LEAD_KEYS``), the company's group,
# the result's market card and moderation count — and the stored field itself, which never leaves
PUBLIC_EXTRAS_KEYS = {*extras.PUBLIC_LEAD_KEYS.values(), "group", "market_size", "market_context", "market_omitted",
                      "market_context_for", "market_scout", "moderation", "extra_facts"}


# ── 1. what a lead and a result store ────────────────────────────────────────


def test_a_lead_and_a_result_stored_before_the_extras_still_read_and_read_as_having_none():
    stored = RunResult(leads=[Lead(id="l1", status="company_only", company=Company(
        id="c1", name="Acme Stål AB", domain="acme.example", website="https://acme.example/"))]).model_dump()
    for lead in stored["leads"]:
        del lead["extra_facts"]
    del stored["market"], stored["moderation"]
    old = RunResult.model_validate(stored)
    assert old.leads[0].extra_facts == {} and old.market == {} and old.moderation is None


def test_the_extras_are_stored_as_the_facade_made_them_json_plain_and_back():
    lead = Lead(id="l1", status="company_only", extra_facts=EXTRAS["extra_facts"], company=Company(
        id="c1", name="Fiktivia Mjukvara AB", domain="fiktivia.example", website="https://fiktivia.example/"))
    result = RunResult(leads=[lead], market=EXTRAS["market"], moderation=EXTRAS["moderation"])
    again = RunResult.model_validate(json.loads(json.dumps(result.model_dump(mode="json"))))
    assert again.leads[0].extra_facts == EXTRAS["extra_facts"]
    assert (again.market, again.moderation) == (EXTRAS["market"], EXTRAS["moderation"])
    assert set(again.leads[0].extra_facts) <= set(extras.FACT_KEYS)


def test_the_field_is_not_called_extras_so_neither_net_nor_the_run_row_can_take_it_for_another():
    """``publicview.DROP_KEYS`` drops ``extras`` (the run row's ``extras_json``) and ``Store.get_run`` returns a run-level
    ``extras``: the lead's field has its own name, and the key net drops THAT name too — the raw facts are the
    operator's record, a visitor reads only the projections."""
    assert "extra_facts" in Lead.model_fields and "extras" not in Lead.model_fields
    assert {"extras", "extra_facts"} <= publicview.DROP_KEYS
    assert publicview._scrubbed({"a": {"extra_facts": {"ats": {}}, "b": 1}}) == {"a": {"b": 1}}


# ── 2. the flags Settings carries ────────────────────────────────────────────


def test_a_settings_built_by_hand_carries_no_flags_and_reads_as_the_defaults():
    assert Settings().extras_flags is None and extras.flags_of(Settings()) == ExtrasFlags()


def test_the_defaults_are_the_ones_the_ledger_ruled(monkeypatch, tmp_path):
    """Ruling 93 / X1-brief REVISION: ON ats, sitefacts, newsroom, marketsize, gleif, moderation; OFF dns (dns.google
    is not yet a listed recipient), timeline (the gateway still renders short XML), wayback (the Archive's terms were
    not read) and register_fr (Sweden first: its gates G2-G4 are not done in v1)."""
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path)})
    flags = config.get_settings().extras_flags
    assert isinstance(flags, ExtrasFlags) and flags == ExtrasFlags()
    on = {name for name in ("ats", "sitefacts", "newsroom", "marketsize", "gleif", "moderation") if getattr(flags, name)}
    off = {name for name in ("dns", "timeline", "wayback", "register_fr") if not getattr(flags, name)}
    assert flags.enabled and len(on) == 6 and len(off) == 4


def test_one_variable_switches_every_enrichment_extra_off_and_moderation_keeps_its_own(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_EXTRAS": "0"})
    flags = extras.flags_of(config.get_settings())
    assert not flags.enabled and not flags.any_company and extras.extras_hosts(flags) == frozenset()
    assert flags.moderation, "moderation is a visitor's safety net with its own variable (INTEGRATION-extras §5)"
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_MODERATION": "off"})
    assert not config.get_settings().extras_flags.moderation


@pytest.mark.parametrize("name", [f.name for f in dataclasses.fields(ExtrasFlags)])
def test_every_flag_is_read_from_its_own_variable(monkeypatch, tmp_path, name):
    default = getattr(ExtrasFlags(), name)
    low, high = ExtrasFlags.BOUNDS.get(name, (0, 0))
    raw = ("0" if default else "1") if isinstance(default, bool) else str(high if default != high else low)
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path), ExtrasFlags.ENV[name]: raw})
    assert getattr(config.get_settings().extras_flags, name) != default, ExtrasFlags.ENV[name]


def test_a_public_scouts_settings_keep_the_flags_the_operator_set():
    """``tenancy.run_settings`` copies the base settings (``dataclasses.replace``): the operator's flags reach every run."""
    flags = ExtrasFlags(ats=False)
    assert extras.flags_of(dataclasses.replace(Settings(extras_flags=flags), visitor=True, people=False)) is flags


@pytest.mark.parametrize("first", ["phiuto.config", "phiuto.publicview", "phiuto.deliver", "phiuto.engine"])
def test_each_module_of_the_seam_imports_first_in_a_fresh_interpreter_and_builds_the_flags(first, tmp_path):
    """``config`` cannot import ``extras`` at its top (``extras -> llm -> config``) and ``publicview`` does not (a module
    every route imports must not load the engine's clients): both load it only when it is used."""
    code = (f"import sys, {first}\n"
            "light = 'phiuto.extras' not in sys.modules\n"
            "from phiuto import config\n"
            "flags = config.get_settings().extras_flags\n"
            "print(light, type(flags).__name__, flags.enabled)")
    env = {**os.environ, "PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_EXTRAS": "0", "PHIUTO_OFFLINE": "1"}
    done = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    light, kind, enabled = done.stdout.split()
    assert (kind, enabled) == ("ExtrasFlags", "False")
    if first in ("phiuto.config", "phiuto.publicview"):
        assert light == "True", f"{first} loaded the extras at import"


# ── 3. the context's two slots ───────────────────────────────────────────────


def test_the_context_declares_the_extras_run_and_the_moderation_run_empty():
    fields = {f.name: f for f in dataclasses.fields(Ctx)}
    assert fields["extras_run"].default is None and fields["moderation"].default is None
    assert fields["extras_run"].init and fields["moderation"].init


# ── 4. the two lanes the extras asked for ────────────────────────────────────


def test_every_lane_has_one_policy_and_the_extras_lanes_have_the_policies_section_4_decided():
    assert set(LANE_POLICY) == set(get_args(Lane))
    # official statistics: an aggregate about a market, no company, no person — no snippet to show; titles are a
    # publisher and a dataset code ("Statistics Sweden (SCB) TAB5166"), which the name net reads as a name
    assert LANE_POLICY["statistics"] == LanePolicy(snippet_public=False, title_name_filtered=False, person_scope=False)
    # a third party's capture of a company page: no snippet, the title through the name net all the same
    assert LANE_POLICY["archive"] == LanePolicy(snippet_public=False, title_name_filtered=True, person_scope=False)


def test_both_vocabularies_and_the_record_now_list_the_two_lanes():
    assert SOURCE_LANES == set(LANE_POLICY)
    assert {"statistics", "archive"} <= extras_types.LANES <= SOURCE_LANES


def test_the_record_files_rows_in_the_new_lanes_and_the_sweep_and_an_erasure_reach_them(tmp_path):
    store = Store(tmp_path / "p.sqlite3")
    store.create_run("r", "nordlys.example", {})
    store.add_source("r", "hit", lane="statistics", engine="scb", url="https://statistikdatabasen.scb.se/x",
                     title="Statistics Sweden (SCB) TAB5166")
    store.add_source("r", "hit", lane="archive", engine="wayback_cdx", url="https://web.archive.org/web/2026/x",
                     title="Karin Lindqvist presenterar")
    assert store.source_counts("r") == {"statistics": {"hit": 1}, "archive": {"hit": 1}}
    store.erase_person_report("Karin Lindqvist", "fiktivia.example")
    assert [r["title"] for r in store.sources_after("r", 0)] == ["Statistics Sweden (SCB) TAB5166", ""]


def test_the_facade_now_files_the_market_and_archive_rows_under_the_lanes_they_asked_for():
    """``extras.route`` upgrades a row the moment BOTH vocabularies list its lane (INTEGRATION-extras §3)."""
    for engine in ("eurostat", "scb", "ssb"):
        assert extras.route(extras_types.SourceRow(kind="hit", lane="registers", engine=engine)).lane == "statistics"
    assert extras.route(extras_types.SourceRow(kind="query", lane="website", engine="wayback_cdx")).lane == "archive"
    assert extras.route(extras_types.SourceRow(kind="hit", lane="registers", engine="gleif")).lane == "registers"
    assert extras.route(extras_types.SourceRow(kind="query", lane="website", engine="sitemap")).lane == "website"


def _row(lane: str, title: str, snippet: str = "") -> dict[str, Any]:
    return {"seq": 1, "ts": "t", "kind": "hit", "lane": lane, "engine": "scb", "tier": "free", "query": "",
            "url": "https://statistikdatabasen.scb.se/pxweb/sv/ssd/", "title": title, "snippet": snippet,
            "outcome": "ok", "bytes": 0, "meta": {}}


def test_the_explorer_shows_a_statistics_title_as_it_is_and_no_snippet_and_an_archive_title_through_the_name_net():
    shown = publicview.public_source(_row("statistics", "Statistics Sweden (SCB) TAB5166", "Antal företag 1 458"))
    assert (shown["lane"], shown["title"], shown["snippet"]) == ("statistics", "Statistics Sweden (SCB) TAB5166", "")
    archived = publicview.public_source(_row("archive", "Om oss — Grundare Anna Svensson", "Anna Svensson"))
    assert (archived["lane"], archived["title"], archived["snippet"]) == ("archive", "", "")
    plain = publicview.public_source(_row("archive", "Pricing page", "x"))
    assert (plain["title"], plain["snippet"]) == ("Pricing page", "")


def test_a_statistics_title_still_passes_the_contact_and_money_nets():
    shown = publicview.public_source(_row("statistics", "SCB TAB5166 kontakta lars@fiktivia.example"))
    assert shown["title"] == ""
    assert publicview.public_source(_row("statistics", "Eurostat sbs_sc_ovw €40"))["title"] == ""


# ── 5. deliver: the re-screen, and the words the day DNS or the timeline is switched on ──

MODEL = ProductModel(seller_name="Nordlys AB", seller_domain="nordlys.example",
                     offer=ModelField(value="Quality analytics for factories"),
                     category=ModelField(value="Manufacturing analytics"))
GOAL = GoalSpec(statement="x")


def _lead(**over: Any) -> Lead:
    return Lead(id="l1", status="company_only", company=Company(
        id="c1", name="Fiktivia Mjukvara AB", domain="fiktivia.example", website="https://fiktivia.example/",
        city="Göteborg", country="SE"), **over)


def test_scrub_lead_holds_the_extras_to_the_names_the_run_knows_now_in_one_call(monkeypatch):
    calls = []
    real = extras.scrub_facts

    def spy(facts, allow, known, *, company_name=""):
        calls.append((facts, allow, known, company_name))
        return real(facts, allow, known, company_name=company_name)

    monkeypatch.setattr(extras, "scrub_facts", spy)
    lead = _lead(extra_facts=copy.deepcopy(EXTRAS["extra_facts"]))
    allow, known = frozenset({"fiktivia"}), {"varga"}
    deliver.scrub_lead(lead, allow, known)
    (facts, got_allow, got_known, name), = calls
    assert facts == EXTRAS["extra_facts"] and got_allow is allow and got_known is known
    assert name == "Fiktivia Mjukvara AB"


def test_scrub_lead_withholds_an_extras_string_that_names_someone_the_run_learnt_later():
    facts = copy.deepcopy(EXTRAS["extra_facts"])
    facts["ats"]["matching"][0]["title"] = "Senior Data Engineer, team Varga"
    lead = _lead(extra_facts=copy.deepcopy(facts))
    deliver.scrub_lead(lead, deliver.lead_allow(lead, MODEL, GOAL), set())
    assert lead.extra_facts["ats"]["matching"][0]["title"] == "Senior Data Engineer, team Varga"
    deliver.scrub_lead(lead, deliver.lead_allow(lead, MODEL, GOAL), {"varga"})
    assert "Varga" not in json.dumps(lead.extra_facts, ensure_ascii=False) and set(lead.extra_facts) == set(facts)
    once = copy.deepcopy(lead.extra_facts)
    deliver.scrub_lead(lead, deliver.lead_allow(lead, MODEL, GOAL), {"varga"})
    assert lead.extra_facts == once, "idempotent: Engine._snapshot runs it again"


def test_scrub_lead_leaves_a_lead_without_extras_without_them():
    lead = _lead()
    deliver.scrub_lead(lead, frozenset(), set())
    assert lead.extra_facts == {}


def _views(*bases: str) -> list[CompetitorView]:
    return [CompetitorView(competitor=name, present=True, confidence="moderate", basis=basis) for name, basis in bases]


def test_a_competitor_the_companys_dns_names_is_worded_for_what_the_record_shows():
    """An MX record says who handles their mail; an SPF include only that a service MAY send mail as them, and the
    record can be stale; a verification token only that an account existed once — no fact to raise at all. The prompt's
    rule is "the angle addresses it honestly" (INTEGRATION-extras §8)."""
    basis = dnsfacts._BASIS_TEXT
    lead = _lead(competitor_view=_views(("Microsoft 365", basis["MX"]), ("Google Workspace", basis["SPF include"]),
                                        ("Stripe", basis["TXT verification"]), ("HubSpot", "Their site loads it")))
    facts = [text for _id, text in deliver._facts(lead, MODEL)]
    assert "Their mail is handled by Microsoft 365 (MX record)." in facts
    assert ("Their DNS names Google Workspace as a service allowed to send e-mail as them (SPF include); actual use is "
            "not shown.") in facts
    assert "Competitor HubSpot is present (their site loads it)." in facts
    assert not [text for text in facts if "Stripe" in text or "dns record" in text.lower()]


def test_every_dns_basis_the_module_writes_has_its_wording_or_is_left_out_on_purpose():
    assert set(deliver._DNS_FACTS) == {dnsfacts._BASIS_TEXT["MX"], dnsfacts._BASIS_TEXT["SPF include"]}
    assert all(text.startswith(deliver._DNS_BASIS) for text in dnsfacts._BASIS_TEXT.values())


def test_the_sellers_angle_still_follows_a_dns_competitor():
    view = CompetitorView(competitor="Microsoft 365", present=True, basis=dnsfacts._BASIS_TEXT["MX"],
                          angle="We sync with Outlook")
    facts = [text for _id, text in deliver._facts(_lead(competitor_view=[view]), MODEL)]
    assert facts == ["Fiktivia Mjukvara AB is based in Göteborg, SE.",
                     "Their mail is handled by Microsoft 365 (MX record). The seller's own words about them: "
                     "“We sync with Outlook”"]


def _sitemap_signal() -> Signal:
    summary = timeline._SITEMAP_SUMMARY.format(label="pricing pages", pages=3, date="2026-08-22")
    return Signal(type="expansion", summary=summary, evidence=[Evidence(
        url="https://fiktivia.example/no/priser", source_kind="company_site")])


def test_a_timeline_signal_says_why_it_is_unverified_and_never_that_its_page_could_not_be_fetched():
    signal, plain = _sitemap_signal(), Signal(type="news_mention", summary="Mentioned in a trade paper")
    assert timeline.timeline_signal_basis(signal) == "sitemap"
    lead = _lead(signals=[signal, plain])
    deliver.explain(lead, [])
    assert f"Unverified signal — {timeline.unread_note(signal)}: {signal.summary}" in lead.why_not
    assert "Unverified signal — the source page could not be fetched: Mentioned in a trade paper" in lead.why_not
    assert not [line for line in lead.why_not if "could not be fetched" in line and "sitemap" in line]


# ── 6. what a visitor reads: the facade's projections, one call each ─────────


def test_a_lead_with_extras_leaves_as_the_frontends_wire_shapes_and_never_as_the_stored_field():
    """The lead's keys are ``extras.public_lead``'s, the company's group ``extras.public_group``'s — with the lead's own
    vouching (``publicview._allow``: its name and place) and no known names (publicview is pure over stored rows) —
    and, like everything a visitor reads, behind the key net (layer 3)."""
    view = publicview.public_view(extras_row(), token=TOKEN)
    lead = view["result"]["leads"][0]
    co = view["result"]["leads"][0]["company"]
    facts = EXTRAS["extra_facts"]
    allow = publicview._allow(extras_row()["model"], extras_row()["goal"], "Acme Stål AB", "Västerås", "SE")
    expected = publicview._scrubbed(extras.public_lead(facts, allow, frozenset(), company_name="Acme Stål AB"))
    assert {k: lead[k] for k in expected} == expected
    assert set(expected) == {"hiring", "site", "dns", "newsroom", "site_timeline"}
    assert lead["hiring"]["matching"][0]["title"] == "Senior Data Engineer"
    assert co["group"] == publicview._scrubbed(extras.public_group(facts, allow, frozenset(), company_name="Acme Stål AB"))
    assert co["group"]["legal_name"] == "Fiktivia Mjukvara AB" and co["group"]["merged"] == 0
    assert "extra_facts" not in keys(view) and "same_as" in lead["site"]["org"] and "vat_id" not in lead["site"]["org"]


def test_a_result_with_a_market_card_and_a_moderation_record_leaves_with_the_card_and_a_count_only():
    result = publicview.public_view(extras_row(), token=TOKEN)["result"]
    card = publicview._scrubbed(extras.public_market(EXTRAS["market"], frozenset()))
    assert {k: result[k] for k in card} == card and card["market_size"] and card["market_context"]
    assert result["market_scout"] == EXTRAS["market"]["market_scout"]
    assert "data_url" not in json.dumps(result["market_size"])
    assert result["moderation"] == {"withheld": 3}
    assert "categories" not in json.dumps(result) and "harassment" not in json.dumps(result)


def test_nothing_was_held_back_says_nothing():
    row = extras_row()
    row["result"]["moderation"] = {**EXTRAS["moderation"], "flagged": 0}
    assert "moderation" not in publicview.public_view(row, token=TOKEN)["result"]


def test_a_run_stored_without_extras_leaves_exactly_as_before():
    """Byte for byte: the projections add a key only when there is something under it, so a result stored before the
    extras — and every result until X1b and X1c call them — reads as it did."""
    row = hosted_row()
    before = publicview.public_view(row, token=TOKEN)
    assert not keys(before) & PUBLIC_EXTRAS_KEYS
    stripped = copy.deepcopy(row)
    for lead in stripped["result"]["leads"]:
        del lead["extra_facts"]
    del stripped["result"]["market"], stripped["result"]["moderation"]
    assert json.dumps(publicview.public_view(stripped, token=TOKEN)) == json.dumps(before)


@pytest.mark.parametrize("bad", [None, "text", 7, [], ["ats"], {"ats": "x", "group": ["y"]}, {"timeline": {"a": 1}}])
def test_extras_of_a_shape_nobody_expected_show_nothing_and_never_raise(bad):
    row = extras_row()
    row["result"]["leads"][0]["extra_facts"] = bad
    row["result"]["market"], row["result"]["moderation"] = bad, bad
    view = publicview.public_view(row, token=TOKEN)
    assert not keys(view["result"]["leads"][0]) & {"hiring", "site", "dns", "newsroom", "site_timeline"}
    assert "group" not in view["result"]["leads"][0]["company"] and "moderation" not in view["result"]
    # a card of the wrong shape projects to an empty one (``extras.public_market`` fails closed): nothing is sent
    assert not set(view["result"]) & {"market_size", "market_context", "market_omitted", "market_context_for",
                                      "market_scout"}


# ── 7. nothing is called yet: a run is what it was ───────────────────────────

_ALL_OFF = ExtrasFlags(enabled=False, ats=False, sitefacts=False, newsroom=False, marketsize=False, gleif=False,
                       moderation=False)
# a random lead id can be all digits where the redactor sees a personnummer, so the id may be stored mangled
_LEAD_ID = re.compile(r'"(?:lead_id|id)": "(?:[0-9a-f]{12}|[0-9a-f]*\[personnummer\][0-9a-f]*)"')
# how many stages happened to overlap is scheduling, not content
_OVERLAP = re.compile(r'at most \d+ at once|"max_inflight": \d+|"max_waiting": \d+|, \d+ waiting at most')
# the run's own clock rides on its ``done`` event (``round(ctx.elapsed)``), and the aggregate ``fetch`` line is "one a second at
# most" with whatever count the second held: both are time, not content (10 of 20 runs differed by a second under load)
_CLOCK = re.compile(r'"seconds": \d+')


def _normalised(run: dict[str, Any], events: list[dict], sources: list[dict]) -> tuple[str, Counter, Counter]:
    """A run's stored result, its ledger and its provenance with what differs between two IDENTICAL runs taken out:
    the random lead ids, the second a page was fetched, how long it took (the result's, and the ``done`` event's), the
    running page-count lines, and the order concurrent calls were costed in (measured: nothing else differs)."""
    result = copy.deepcopy(run["result"])
    result.pop("elapsed_seconds", None)
    result["costs"] = sorted(result.get("costs", []), key=lambda c: json.dumps(c, sort_keys=True))
    # rejections are appended as concurrent company tasks finish, so their order is scheduling, not content
    result["rejected"] = sorted(result.get("rejected", []), key=lambda r: json.dumps(r, sort_keys=True))
    text = re.sub(r'"(fetched_at|seen_at)": "[^"]*"', r'"\1": ""', json.dumps(result, sort_keys=True, ensure_ascii=False))
    ledger = Counter((e["kind"], _OVERLAP.sub("", e["message"]),
                      _CLOCK.sub('"seconds": 0', _OVERLAP.sub("", _LEAD_ID.sub('"id": ""', json.dumps(e["data"], sort_keys=True)))))
                     for e in events if e["kind"] != "fetch")
    record = Counter(json.dumps({k: v for k, v in r.items() if k not in ("seq", "ts")}, sort_keys=True) for r in sources)
    return _LEAD_ID.sub('"id": ""', text), ledger, record


def _offline(tmp: Path, **over: Any) -> tuple[dict[str, Any], tuple[str, Counter, Counter]]:
    settings = Settings(offline=True, data_dir=tmp, per_domain_interval_s=0.0, **over)
    store = Store(settings.db_path)

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return run_id

    run_id = asyncio.run(go())
    run = store.get_run(run_id)
    assert run is not None and run["status"] == "done", run and run.get("error")
    return run, _normalised(run, store.events_after(run_id, 0), store.sources_after(run_id, 0, limit=500))


@pytest.mark.parametrize("shape", ["local", "visitor"])
def test_with_every_default_flag_on_a_run_is_byte_for_byte_the_run_with_every_extra_off_but_its_site_facts(tmp_path, shape):
    """Landing steps 1 and 3 changed what a run CAN carry; step 2 (X1b) calls the extras, and offline only sitefacts
    runs (no client, no page read for an extra): it reads the pages the run already holds. So the golden offline run
    with the defaults ON (ats, sitefacts, newsroom, marketsize, gleif, moderation) stores the same result — less each
    lead's ``extra_facts`` — and the same ledger and provenance as with every extra off; with every extra off, no lead
    carries an extras key and the public view shows none."""
    over = {"visitor": True, "people": False, "linkedin_lookup": False} if shape == "visitor" else {}
    on_run, on = _offline(tmp_path / "on", extras_flags=ExtrasFlags(), **over)
    off_run, off = _offline(tmp_path / "off", extras_flags=_ALL_OFF, **over)
    assert on[1] == off[1] and on[2] == off[2]
    without = copy.deepcopy(on_run)
    for lead in without["result"]["leads"]:
        lead["extra_facts"] = {}
    assert _normalised(without, [], [])[0] == off[0]
    assert {key for lead in on_run["result"]["leads"] for key in lead["extra_facts"]} == {"sitefacts"}
    stored = off_run["result"]
    assert all(lead["extra_facts"] == {} for lead in stored["leads"]) and stored["leads"]
    assert stored["market"] == {} and stored["moderation"] is None
    view = publicview.public_view(off_run, token=TOKEN)
    assert not keys(view) & PUBLIC_EXTRAS_KEYS
