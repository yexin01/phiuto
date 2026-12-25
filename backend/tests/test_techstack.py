"""C2 — "What they run" (competitor spec §Build C2): the vendors a company's own pages load, read by ``techdetect`` off
the pages its assessment already fetched — no request, no model call — as ``Lead.stack``, one ``hit`` per vendor in
the ``tech`` lane, one ``study`` event per company, and ``RunResult.stack_summary`` across the leads. A detection is
evidence that a page LOADS the vendor, dated by the fetch: never a contract, never a signal, never a confidence dial.

Offline: the fixture web (Hallsta Verkstad's home page loads HubSpot, its about page names WordPress in its generator
tag, its team page — which a run reads for people and a scout never opens — loads Intercom), OfflineLLM, no network, no key. Every name below is
invented."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from phiuto import namesafe, publicview, techdetect
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.deliver import scrub_lead, to_csv, to_html
from phiuto.engine import Engine, _stack_summary
from phiuto.gateway import FetchResult
from phiuto.lanes import LANE_POLICY
from phiuto.models import Company, Lead, RunOptions, RunResult, StackItem, StackKind, StackSummary
from phiuto.offline import OfflineLLM
from phiuto.qualify import Assessed
from phiuto.store import Store
from tests.conftest import SITE
from tests.test_public_api import events_text, finish, frames, started
from tests.test_public_api import scout  # noqa: F401 — scout is a fixture
from tests.test_publicview import TOKEN, hosted_row

RUN = "r1"
FETCHED_AT = "2026-09-30T08:00:00+00:00"
HALLSTA = "hallsta-verkstad.example"
HOME, ABOUT, TEAM = (f"https://{HALLSTA}/", f"https://{HALLSTA}/om-oss", f"https://{HALLSTA}/team")
# what the fixture web's Hallsta pages load, as the scout reports it: detect's order (category, then vendor)
HALLSTA_STACK = [("WordPress", "cms", "generator", "generator tag names WordPress", ABOUT),
                 ("HubSpot", "crm-marketing", "script_host", "script from hs-scripts.com", HOME)]
# what a run that looks for people sees as well: it has opened the team page by the time the stack is read
TEAM_CHAT = ("Intercom", "chat-support", "script_host", "script from intercom.io", TEAM)
ITEM_KEYS = {"vendor", "category", "kind", "basis", "url", "seen_at"}


def page(url: str, head: str = "", body: str = "", *, final_url: str = "", outcome: str = "ok",
         fetched_at: str = FETCHED_AT) -> FetchResult:
    html = f"<html><head>{head}</head><body><main><p>Fiktivia Pumpar tillverkar pumpar.</p>{body}</main></body></html>"
    return FetchResult(url=url, final_url=final_url or url, html=html, outcome=outcome, fetched_at=fetched_at)


class NoFetch:
    """A gateway that fails the test the moment anything asks it for a page: the check reads pages already held."""

    fetches = 0

    async def fetch(self, *_args: Any, **_kwargs: Any) -> FetchResult:
        raise AssertionError("the tech check asked the gateway for a page")


def ctx_for(settings: Settings, store: Store) -> Ctx:
    return Ctx(run_id=RUN, s=settings, store=store, gw=NoFetch(),  # type: ignore[arg-type]
               llm=OfflineLLM(settings, 1.0))


def assessed(home: FetchResult, *more: FetchResult) -> Assessed:
    """Fiktivia Pumpar as the assessment leaves it: its home page, then the pages read beside it."""
    company = Company(id="c1", name="Fiktivia Pumpar AB", domain="fiktivia.example",
                      website="https://fiktivia.example/")
    return Assessed(company=company, criteria=[], home=home, pages=[home, *more])


def tech_rows(store: Store, run_id: str = RUN) -> list[dict[str, Any]]:
    return store.sources_after(run_id, 0, limit=500, lane="tech")


def tech_studies(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e["data"] for e in events if e["kind"] == "study" and e["data"].get("study") == "tech"]


def as_tuples(stack: list[Any]) -> list[tuple[str, str, str, str, str]]:
    items = [item if isinstance(item, dict) else item.model_dump() for item in stack]
    return [(i["vendor"], i["category"], i["kind"], i["basis"], i["url"]) for i in items]


# ── 1. the detector's words ──────────────────────────────────────────────────


def test_the_basis_is_phiutos_own_words_from_its_rules_never_the_pages_text():
    """The basis leaves in every export and on the public page: a generator tag's text and a script's or a link's host
    are the page's to write, so a hostile page could put a person in them. The basis names the RULE that matched."""
    hostile = page("https://fiktivia.example/",
                   '<meta name="generator" content="WordPress 6.6 — ring Anna Svensson 070-123 45 67">'
                   '<script src="https://anna-svensson.hs-scripts.com/1.js"></script>',
                   '<a href="https://karin-lindqvist.teamtailor.com/jobs">Lediga jobb</a>'
                   '<script src="/wp-content/themes/anna-svensson/x.js"></script>')
    basis = {d.vendor: (d.kind, d.basis) for d in techdetect.detect([hostile])}
    assert basis == {"WordPress": ("generator", "generator tag names WordPress"),
                     "HubSpot": ("script_host", "script from hs-scripts.com"),
                     "Teamtailor": ("link_host", "links to teamtailor.com")}
    path_only = page("https://fiktivia.example/", body='<script src="/wp-content/themes/anna-svensson/x.js"></script>')
    assert [(d.kind, d.basis) for d in techdetect.detect([path_only])] == [("script_path",
                                                                            "script path contains /wp-content/")]


def test_a_detection_is_dated_by_the_fetch_of_the_page_it_was_seen_on():
    loads = '<script src="https://js.hs-scripts.com/1.js"></script>'
    found = techdetect.detect([page("https://fiktivia.example/om", loads, fetched_at="2026-09-01T10:00:00+00:00")])
    assert [(d.url, d.seen_at) for d in found] == [("https://fiktivia.example/om", "2026-09-01T10:00:00+00:00")]


def test_the_kinds_a_detection_has_are_the_kinds_a_stack_item_may_have():
    assert set(get_args(StackKind)) == set(techdetect._KIND_ORDER)


def test_every_rule_reads_whole_through_the_public_nets():
    """Every vendor, category and basis the rules can produce passes the name net, the contact net and HARD whole: the
    ``tech`` lane's titles stay name-filtered (B4 REVISION 7) and cost no vendor its name, and the public projection's
    nets never blank a stack item Phiuto wrote."""
    probes = []
    for rule in techdetect.load_rules():
        head = "".join(f'<script src="https://cdn.{host}/a.js"></script>' for host in rule.script_hosts)
        head += "".join(f'<meta name="generator" content="{prefix} 1.0">' for prefix in rule.generator_prefixes[:1])
        body = "".join(f'<a href="https://x.{host}/">x</a>' for host in rule.link_hosts)
        body += "".join(f'<script src="https://cdn.fiktivia.example{token}x.js"></script>'
                        for token in rule.script_path_tokens)
        found = {d.vendor: d for d in techdetect.detect([page("https://fiktivia.example/", head, body)])}
        assert rule.vendor in found, rule.vendor
        probes.append(found[rule.vendor])
    for d in probes:
        for text in (d.vendor, d.category, d.basis):
            assert namesafe.safe_text(text) == text, text
            assert publicview.withhold(text, publicview.HARD) == text, text
            assert not namesafe.has_contact(text), text


# ── 2. the recorder: rows, one study event, no request ───────────────────────


def test_the_check_files_one_hit_per_vendor_in_the_tech_lane_and_says_one_study_for_the_company(settings, store):
    home = page("https://fiktivia.example/", '<script src="https://js.hs-scripts.com/1.js"></script>',
                '<a href="https://fiktivia.teamtailor.com/jobs">Jobb</a>')
    board = '<script src="https://scripts.teamtailor-cdn.com/w.js"></script>'
    careers = page("https://fiktivia.example/karriar", board, fetched_at="2026-09-30T08:01:00+00:00")
    ctx = ctx_for(settings, store)
    stack = techdetect.company_stack(ctx, assessed(home, careers))

    # one vendor once, at its strongest sighting: the careers page LOADS Teamtailor, the home page only links to it
    assert [(i.vendor, i.kind, i.url, i.seen_at) for i in stack] == [
        ("HubSpot", "script_host", "https://fiktivia.example/", FETCHED_AT),
        ("Teamtailor", "script_host", "https://fiktivia.example/karriar", "2026-09-30T08:01:00+00:00")]
    assert all(isinstance(i, StackItem) for i in stack)
    rows = tech_rows(store)
    assert [(r["kind"], r["engine"], r["tier"], r["url"], r["title"], r["snippet"], r["meta"]) for r in rows] == [
        ("hit", "techdetect", "free", "https://fiktivia.example/", "HubSpot", "script from hs-scripts.com",
         {"category": "crm-marketing", "kind": "script_host"}),
        ("hit", "techdetect", "free", "https://fiktivia.example/karriar", "Teamtailor",
         "script from teamtailor-cdn.com", {"category": "recruiting", "kind": "script_host"})]
    assert tech_studies(store.events_after(RUN, 0)) == [{"study": "tech", "engine": "techdetect", "n_hits": 2,
                                                         "company": "fiktivia.example"}]


def test_a_page_that_is_not_the_companys_own_or_did_not_load_is_not_read(settings, store):
    """A redirect that ended on a vendor's hosted page is the VENDOR's page (it loads its own scripts), and a page the
    gateway refused or could not read says nothing."""
    own = page("https://fiktivia.example/", body="<p>Hej</p>")
    hosted_board = page("https://fiktivia.example/jobb", '<script src="https://widget.intercom.io/w.js"></script>',
                        final_url="https://fiktivia.teamtailor.com/jobs")
    failed = page("https://fiktivia.example/kontakt", '<script src="https://js.hs-scripts.com/1.js"></script>',
                  outcome="blocked")
    assert techdetect.company_stack(ctx_for(settings, store), assessed(own, hosted_board, failed)) == []
    assert tech_rows(store) == []
    # the check ran and recognised nothing: said as such, with its count, never as "not run"
    assert tech_studies(store.events_after(RUN, 0)) == [{"study": "tech", "engine": "techdetect", "n_hits": 0,
                                                         "company": "fiktivia.example"}]


def test_the_site_a_companys_home_page_landed_on_is_its_own_too(settings, store):
    """A ``.se`` that forwards to the group's ``.com``: the home page and the about page its links lead to are on the
    site the redirect landed on (``context.site_map`` reads the landed page), and they are the company's own pages."""
    home = page("https://fiktivia.example/", '<script src="https://js.hs-scripts.com/1.js"></script>',
                final_url="https://fiktivia-group.example/")
    about = page("https://fiktivia-group.example/om-oss", '<meta name="generator" content="WordPress 6.6.2">')
    board = page("https://fiktivia-group.example/jobb", '<script src="https://widget.intercom.io/w.js"></script>',
                 final_url="https://fiktivia.teamtailor.com/jobs")
    ctx = ctx_for(settings, store)
    stack = techdetect.company_stack(ctx, assessed(home, about, board))
    assert [(i.vendor, i.url) for i in stack] == [("WordPress", "https://fiktivia-group.example/om-oss"),
                                                  ("HubSpot", "https://fiktivia-group.example/")]
    assert tech_studies(store.events_after(RUN, 0)) == [{"study": "tech", "engine": "techdetect", "n_hits": 2,
                                                         "company": "fiktivia.example"}]


def test_a_defect_in_the_check_costs_the_stack_never_the_company(settings, store, monkeypatch, caplog):
    def broken(pages, rules=None):
        raise RuntimeError("Anna Svensson")

    monkeypatch.setattr(techdetect, "detect", broken)
    with caplog.at_level(logging.ERROR, logger="phiuto.techdetect"):
        stack = techdetect.company_stack(ctx_for(settings, store), assessed(page("https://fiktivia.example/")))
    assert stack == []
    assert "RuntimeError" in caplog.text and "Anna Svensson" not in caplog.text, "the type, never the message"
    assert tech_rows(store) == [] and tech_studies(store.events_after(RUN, 0)) == []


# ── 3. a whole run, offline ──────────────────────────────────────────────────


async def _engine_run(settings: Settings, **options: Any) -> tuple[dict[str, Any], Store]:
    store = Store(settings.db_path)
    engine = Engine(settings, store)
    run_id = engine.start(SITE, RunOptions(**options))
    await engine.handles[run_id].task
    run = store.get_run(run_id)
    assert run is not None and run["status"] == "done", run and run.get("error")
    run["events"] = store.events_after(run_id, 0)
    return run, store


def engine_run(tmp_path: Path, name: str) -> tuple[dict[str, Any], Store]:
    settings = Settings(offline=True, data_dir=tmp_path / name, per_domain_interval_s=0.0)
    return asyncio.run(_engine_run(settings, n_leads=4))


def by_domain(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {lead["company"]["domain"]: lead for lead in result["leads"]}


def fetched_urls(store: Store, run_id: str) -> set[str]:
    """Every address the run's gateway answered for, whatever the answer (the provenance record, paged)."""
    rows: list[dict[str, Any]] = []
    while page_ := store.sources_after(run_id, rows[-1]["seq"] if rows else 0, limit=500):
        rows += page_
    return {row["url"] for row in rows if row["kind"] == "fetch"}


def test_a_run_gives_each_lead_what_its_own_pages_load_and_the_result_counts_them(tmp_path):
    run, store = engine_run(tmp_path, "run")
    result = RunResult.model_validate(run["result"])
    leads = {lead.company.domain: lead for lead in result.leads}
    expected = [TEAM_CHAT, *HALLSTA_STACK]
    assert as_tuples(leads[HALLSTA].stack) == expected
    assert all(item.seen_at for item in leads[HALLSTA].stack)
    assert all(lead.stack == [] for domain, lead in leads.items() if domain != HALLSTA)
    assert result.stack_summary == [StackSummary(vendor="HubSpot", category="crm-marketing", n_companies=1),
                                    StackSummary(vendor="Intercom", category="chat-support", n_companies=1),
                                    StackSummary(vendor="WordPress", category="cms", n_companies=1)]

    rows = tech_rows(store, run["id"])
    assert [(r["url"], r["title"], r["snippet"]) for r in rows] == [(u, v, b) for v, _c, _k, b, u in expected]
    # one study event per lead, each naming the company it read — the live view counts them as they land
    studies = tech_studies(run["events"])
    assert sorted(s["company"] for s in studies) == sorted(leads)
    assert {s["company"]: s["n_hits"] for s in studies}[HALLSTA] == 3
    assert all(set(s) == {"study", "engine", "n_hits", "company"} and s["engine"] == "techdetect" for s in studies)


def test_the_summary_counts_each_company_once_per_vendor_most_shared_first():
    def item(vendor: str, category: str) -> StackItem:
        return StackItem(vendor=vendor, category=category, kind="script_host", url="https://x.example/")

    def lead(domain: str, *items: StackItem) -> Lead:
        return Lead(id=domain, status="company_only", stack=list(items),
                    company=Company(id=domain, name=domain, domain=domain, website=f"https://{domain}/"))

    hubspot, apsis, klaviyo = (item("HubSpot", "crm-marketing"), item("Apsis", "marketing-automation"),
                               item("Klaviyo", "email-marketing"))
    # a stored stack that lists a vendor twice still counts its company once
    leads = [lead("a.example", klaviyo, hubspot, item("HubSpot", "crm-marketing")), lead("b.example", hubspot, apsis),
             lead("c.example"), lead("d.example", apsis, hubspot)]
    assert [(s.vendor, s.category, s.n_companies) for s in _stack_summary(leads)] == [
        ("HubSpot", "crm-marketing", 3), ("Apsis", "marketing-automation", 2), ("Klaviyo", "email-marketing", 1)]
    assert _stack_summary([lead("c.example")]) == []


def test_the_check_adds_no_request_and_moves_no_dial(tmp_path, monkeypatch):
    """The same run with the detector switched off fetches exactly the same pages, and every lead keeps the same
    status, signals, confidence and route: a detection is not a signal and never moves a dial (techdetect)."""
    with_check, store = engine_run(tmp_path, "with")
    monkeypatch.setattr(techdetect, "detect", lambda pages, rules=None: [])
    without, bare = engine_run(tmp_path, "without")

    assert fetched_urls(store, with_check["id"]) == fetched_urls(bare, without["id"])
    assert with_check["result"]["fetches"] == without["result"]["fetches"]
    assert TEAM in fetched_urls(store, with_check["id"]), "the team page is in the run's cache, and still not read"
    ours, theirs = by_domain(with_check["result"]), by_domain(without["result"])
    assert set(ours) == set(theirs)
    for domain, lead in ours.items():
        other = theirs[domain]
        assert (lead["status"], lead["confidence"], lead["routing"]) == (other["status"], other["confidence"],
                                                                         other["routing"]), domain
        assert [s["type"] for s in lead["signals"]] == [s["type"] for s in other["signals"]], domain
    assert by_domain(without["result"])[HALLSTA]["stack"] == [] and without["result"]["stack_summary"] == []


# ── 4. the public scout ──────────────────────────────────────────────────────


def test_a_public_scout_shows_what_they_run_as_vendors_and_pages_only(scout):  # noqa: F811
    client = scout()
    token = started(client)["id"]
    run_id = finish(client, token)
    view = client.get(f"/api/public/runs/{token}").json()
    lead = by_domain(view["result"])[HALLSTA]
    assert as_tuples(lead["stack"]) == HALLSTA_STACK
    assert all(set(item) == ITEM_KEYS and item["seen_at"] for item in lead["stack"])
    assert view["result"]["stack_summary"] == [{"vendor": "HubSpot", "category": "crm-marketing", "n_companies": 1},
                                               {"vendor": "WordPress", "category": "cms", "n_companies": 1}]

    # the rows: the page, the vendor, Phiuto's words — the tech lane serves its snippet (company data, Ruling 22)
    tech = client.get(f"/api/public/runs/{token}/sources?lane=tech").json()["items"]
    assert [(r["kind"], r["lane"], r["engine"], r["url"], r["title"], r["snippet"]) for r in tech] == [
        ("hit", "tech", "techdetect", u, v, b) for v, _c, _k, b, u in HALLSTA_STACK]
    assert LANE_POLICY["tech"].snippet_public and LANE_POLICY["tech"].title_name_filtered

    # the team page a scout never opens is never fetched, so its Intercom is never read
    ws_id, _internal = client.app.state.runs.public_lookup(token)
    with client.app.state.workspaces.reading(ws_id) as store:
        assert TEAM not in fetched_urls(store, run_id) and HOME in fetched_urls(store, run_id)
    assert "Intercom" not in json.dumps(view)

    # one study event per company, counts and the company's domain only
    said = [f["data"] for f in frames(events_text(client, token)) if f["kind"] == "study"
            and f["data"]["study"] == "tech"]
    assert said and {s["company"]: s["n_hits"] for s in said}[HALLSTA] == 2
    assert all(set(s) == {"study", "engine", "n_hits", "company"} for s in said)

    # the exports: the CSV's last column lists the vendors, the JSON and the HTML carry the items
    table = list(csv.reader(io.StringIO(client.get(f"/api/public/runs/{token}/export/csv").text.lstrip("﻿"))))
    header, rows = table[0], table[1:]
    assert header[-1] == "stack"
    cells = {row[header.index("domain")]: row[-1] for row in rows}
    assert cells[HALLSTA] == "WordPress; HubSpot" and all(cell == "" for d, cell in cells.items() if d != HALLSTA)
    exported = client.get(f"/api/public/runs/{token}/export/json").json()
    assert by_domain(exported["result"])[HALLSTA]["stack"] == lead["stack"]
    report = client.get(f"/api/public/runs/{token}/export/html").text
    assert "What they run" in report and "HubSpot" in report and "script from hs-scripts.com" in report


# ── 5. what a visitor may read of a stored stack ─────────────────────────────


def _stored(stack: list[dict[str, Any]], summary: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    row = hosted_row(status="done", error=None)
    row["result"]["leads"][0]["stack"] = stack
    row["result"]["stack_summary"] = summary or []
    return row


GOOD = {"vendor": "HubSpot", "category": "crm-marketing", "kind": "script_host", "basis": "script from hs-scripts.com",
        "url": "https://acme.example/", "seen_at": FETCHED_AT}


def test_the_projection_keeps_the_named_fields_of_a_stack_item_and_nothing_else():
    view = publicview.public_view(_stored([{**GOOD, "html": "<script>", "detail": "Anna Svensson"}],
                                          [{"vendor": "HubSpot", "category": "crm-marketing", "n_companies": 3,
                                            "leads": ["l1"]}]), token=TOKEN)
    assert view["result"]["leads"][0]["stack"] == [GOOD]
    assert view["result"]["stack_summary"] == [{"vendor": "HubSpot", "category": "crm-marketing", "n_companies": 3}]
    RunResult.model_validate(view["result"])        # what the CSV and HTML writers lay out (api.exports.laid_out)


@pytest.mark.parametrize("hostile, shown", [
    ({**GOOD, "vendor": "Anna Svensson"}, None),                       # a vendor that names someone: not a vendor
    ({**GOOD, "vendor": "OpenAI €4 per month"}, None),                 # HARD
    ({**GOOD, "kind": "person_page"}, None),                          # a kind this version never wrote
    ({**GOOD, "kind": None}, None),
    ({**GOOD, "vendor": 7}, None),
    ({**GOOD, "basis": "script from Grundare Anna Svensson"}, {**GOOD, "basis": ""}),
    ({**GOOD, "category": "kontakta lars@fiktivia.example"}, {**GOOD, "category": ""}),
    ({**GOOD, "category": "Grundare Anna Svensson"}, {**GOOD, "category": ""}),       # the name net, not the last one
    ({**GOOD, "url": "https://acme.example/medarbetare/anna-svensson"}, {**GOOD, "url": "https://acme.example/"}),
    ({**GOOD, "seen_at": "Anna Svensson"}, {**GOOD, "seen_at": ""}),
    ({**GOOD, "seen_at": ["2026"]}, {**GOOD, "seen_at": ""}),
    ({**GOOD, "seen_at": "2026-09-30"}, {**GOOD, "seen_at": "2026-09-30"}),
    ("HubSpot", None),
])
def test_a_hostile_stored_stack_item_leaves_screened_or_not_at_all(hostile, shown):
    view = publicview.public_view(_stored([hostile, GOOD]), token=TOKEN)
    assert view["result"]["leads"][0]["stack"] == ([shown] if shown else []) + [GOOD]
    assert "Anna" not in json.dumps(view["result"]["leads"][0]["stack"])
    RunResult.model_validate(view["result"])


def test_a_hostile_stored_summary_leaves_screened_or_not_at_all():
    summary = [{"vendor": "Erik Berg", "category": "crm", "n_companies": 2},
               {"vendor": "HubSpot", "category": "€4 a month", "n_companies": "7"},
               {"vendor": "Klaviyo", "category": "email-marketing", "n_companies": True}, "Rival", None]
    view = publicview.public_view(_stored([GOOD], summary), token=TOKEN)
    assert view["result"]["stack_summary"] == [{"vendor": "HubSpot", "category": "", "n_companies": 0},
                                               {"vendor": "Klaviyo", "category": "email-marketing", "n_companies": 0}]


def test_a_result_stored_before_the_stack_existed_reads_as_none_everywhere():
    row = hosted_row(status="done", error=None)
    for lead in row["result"]["leads"]:
        lead.pop("stack", None)
    row["result"].pop("stack_summary", None)
    old = RunResult.model_validate(row["result"])
    assert old.stack_summary == [] and all(lead.stack == [] for lead in old.leads)
    view = publicview.public_view(row, token=TOKEN)
    assert view["result"]["stack_summary"] == [] and view["result"]["leads"][0]["stack"] == []
    assert Lead.model_validate({"id": "l1", "status": "company_only",
                                "company": {"id": "c", "name": "Acme AB", "domain": "acme.example",
                                            "website": "https://acme.example/"}}).stack == []


def test_a_stack_item_of_another_kind_is_not_one_the_model_accepts():
    with pytest.raises(ValidationError):
        StackItem(vendor="HubSpot", category="crm-marketing", kind="person_page", url="https://acme.example/")


# ── 6. at the source, and in the files ───────────────────────────────────────


def _lead(stack: list[StackItem]) -> Lead:
    return Lead(id="l1", status="company_only", rank=1, stack=stack,
                company=Company(id="c1", name="Acme Stål AB", domain="acme.example", website="https://acme.example/"))


def test_a_visitors_scout_keeps_no_named_page_address_in_a_stack_item():
    """Ruling 47 at the source: the page a vendor was seen on is a company page, and its path can name somebody (a
    colleague's page, a name learnt from a card grid) — cut to the host as every evidence address is."""
    lead = _lead([StackItem(vendor="HubSpot", category="crm-marketing", kind="script_host",
                            basis="script from hs-scripts.com", url="https://acme.example/medarbetare/provsson"),
                  StackItem(vendor="WordPress", category="cms", kind="generator", basis="generator tag names WordPress",
                            url="https://acme.example/om-oss")])
    scrub_lead(lead, frozenset(), {"provsson"})
    assert [item.url for item in lead.stack] == ["https://acme.example/", "https://acme.example/om-oss"]
    assert [item.vendor for item in lead.stack] == ["HubSpot", "WordPress"]


def test_the_csv_lists_each_leads_vendors_in_its_last_column_and_the_html_says_where_each_was_seen():
    stack = [StackItem(vendor="WordPress", category="cms", kind="generator", basis="generator tag names WordPress",
                       url="https://acme.example/om-oss", seen_at=FETCHED_AT),
             StackItem(vendor="HubSpot", category="crm-marketing", kind="script_host",
                       basis="script from hs-scripts.com", url="https://acme.example/", seen_at=FETCHED_AT)]
    result = RunResult(leads=[_lead(stack), Lead(id="l2", status="company_only", rank=2, company=Company(
        id="c2", name="Beta AB", domain="beta.example", website="https://beta.example/"))], people=False)
    for public in (False, True):
        table = list(csv.reader(io.StringIO(to_csv(result, public=public).lstrip("﻿"))))
        last = -1 if public else -2                    # the owner's file also says when each source was read, after it
        assert table[0][last] == "stack" and [row[last] for row in table[1:]] == ["WordPress; HubSpot", ""]
    report = to_html("https://nordlys.example/", {}, {}, result, show_cost=False, show_model=False)
    assert report.count("What they run") == 1
    assert "<a href='https://acme.example/om-oss'>" in report and "generator tag names WordPress" in report
    assert "not proof" in report, "a detection says a page loads the vendor, never that they are a customer"
