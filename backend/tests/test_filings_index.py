"""The annual-report directory and the lookup built on it (``filings_se``: ``FilingsIndex``, ``sync_index``, ``RunFilings``;
``discover.filing_verdicts``; ``qualify._with_annual_report``). The weekly parts are synthetic — invented companies, served by
a fake host that honours HTTP Range and answers 404 for a part that does not exist, the way the real one does."""

from __future__ import annotations

import asyncio
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from phiuto.apiclient import ApiClient
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.discover import filing_verdicts
from phiuto.filings_se import (
    BULK_HOST, AnnualFacts, FilingsIndex, MAX_AGE_DAYS, RunFilings, index_part, main, part_key, part_url, sync_index,
)
from phiuto.models import Company, Criterion, GoalSpec, Icp, ModelField, ProductModel
from phiuto.qualify import _with_annual_report
from phiuto.sources import make_sources
from tests.test_filings_se import nested, report, weekly_part

ACME = "4020125797"           # the invented company every `report()` is about; it passes the Luhn check
OTHER = "4020125789"
TODAY = date(2026, 9, 21)     # ISO week 39 of 2026


class Host:
    """The bulk host: ``parts`` is {url: bytes}; anything else is a 404. Every request is kept."""

    def __init__(self, parts: dict[str, bytes], *, fail: dict[str, int] | None = None) -> None:
        self.parts, self.fail, self.seen = parts, fail or {}, []

    def client(self, **kw) -> ApiClient:
        def handler(request: httpx.Request) -> httpx.Response:
            url, rng = str(request.url), request.headers.get("range", "")
            self.seen.append((url, rng))
            if url in self.fail:
                return httpx.Response(self.fail[url])
            blob = self.parts.get(url)
            if blob is None:
                return httpx.Response(404)
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng)
            assert m, "the host is only ever asked by byte range"
            a, b = m.groups()
            start, end = (len(blob) - int(b), len(blob) - 1) if a == "" else (int(a), min(int(b) if b else len(blob) - 1, len(blob) - 1))
            return httpx.Response(206, content=blob[max(start, 0): end + 1],
                                  headers={"content-range": f"bytes {max(start, 0)}-{end}/{len(blob)}"})
        return ApiClient({BULK_HOST}, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(handler), **kw)


def acme_part(*, employees: str | None = "12", revenue: str = "1 178", filler: int = 0) -> bytes:
    entries = [nested(f"{ACME}_2025-12-31", report(employees=employees, revenue=revenue))]
    entries += [(f"40{i:08d}_2025-12-31.zip", b"x" * 40) for i in range(filler)]
    return weekly_part(entries)


@pytest.fixture
def index(tmp_path: Path) -> FilingsIndex:
    return FilingsIndex(tmp_path)


def synced(index: FilingsIndex, parts: dict[str, bytes], *, weeks: int = 3) -> Host:
    host = Host(parts)
    api = host.client()
    asyncio.run(sync_index(api, index, weeks=weeks, today=TODAY))
    asyncio.run(api.aclose())
    return host


# ── the directory ────────────────────────────────────────────────────────────


def test_an_index_nobody_has_synced_is_not_a_directory(index: FilingsIndex):
    assert not index.synced and index.age_days() is None


def test_a_later_part_replaces_an_earlier_one_for_the_same_report_whatever_the_order_synced(index: FilingsIndex):
    api = Host({}).client()
    early, late = part_url(2026, 30, 1), part_url(2026, 31, 1)
    entries = asyncio.run(index_part(Host({early: acme_part(), late: acme_part()}).client(), early))
    # the corrected filing (week 31) is synced FIRST, then the original (week 30) arrives: the later one stays
    index.add_part(late, part_key(2026, 31, 1), [e.__class__(**{**e.__dict__, "offset": 777}) for e in entries])
    index.add_part(early, part_key(2026, 30, 1), entries)
    entry, url = index.latest_entry(ACME)
    assert url == late and entry.offset == 777
    # …and the other way round (the usual order) gives the same
    other = FilingsIndex(index.db_path.parent / "other")
    other.add_part(early, part_key(2026, 30, 1), entries)
    other.add_part(late, part_key(2026, 31, 1), [e.__class__(**{**e.__dict__, "offset": 777}) for e in entries])
    assert other.latest_entry(ACME)[1] == late
    asyncio.run(api.aclose())


def test_the_latest_fiscal_year_is_the_one_a_lookup_follows(index: FilingsIndex):
    from phiuto.filings_se import Entry
    index.add_part("u1", part_key(2025, 20, 1), [Entry(ACME, "2024-12-31", 10, 100, 8)])
    index.add_part("u2", part_key(2026, 20, 1), [Entry(ACME, "2025-12-31", 20, 200, 8)])
    entry, url = index.latest_entry(ACME)
    assert (entry.fiscal_year_end, entry.offset, url) == ("2025-12-31", 20, "u2")
    assert index.latest_entry(OTHER) is None


def test_a_part_is_known_once_it_is_filed(index: FilingsIndex):
    assert not index.has_part("u1")
    assert index.add_part("u1", part_key(2026, 1, 1), []) == 0
    assert index.has_part("u1") and index.synced
    assert index.age_days() is None, "one part is not a sync"


# ── the weekly sync ──────────────────────────────────────────────────────────


def test_the_sync_files_each_weeks_parts_and_stops_at_the_first_404(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part(), part_url(2026, 39, 2): acme_part(), part_url(2026, 38, 1): acme_part()}
    host = Host(parts)
    api = host.client()
    report_ = asyncio.run(sync_index(api, index, weeks=3, today=TODAY))
    assert (report_.parts_added, report_.entries_added, report_.failures, report_.weeks_probed) == (3, 3, 0, 3)
    assert index.latest_entry(ACME) is not None
    # each part cost its tail and (when the directory lay before it) one more; none was read whole, and no report was fetched
    assert all(rng.startswith("bytes=") for _url, rng in host.seen)
    asyncio.run(api.aclose())


def test_a_second_sync_asks_only_for_what_it_does_not_have(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part(), part_url(2026, 38, 1): acme_part()}
    synced(index, parts, weeks=2)
    host = Host(parts)
    api = host.client()
    again = asyncio.run(sync_index(api, index, weeks=2, today=TODAY))
    assert (again.parts_added, again.parts_known) == (0, 2)
    assert [url for url, _rng in host.seen] == [part_url(2026, 39, 2), part_url(2026, 38, 2)]     # the next part number, 404
    asyncio.run(api.aclose())


def test_a_sync_that_finds_nothing_new_is_still_a_sync_that_ran(index: FilingsIndex):
    api = Host({}).client()
    asyncio.run(sync_index(api, index, weeks=2, today=TODAY))
    assert index.synced and index.age_days() == 0
    asyncio.run(api.aclose())


def test_a_part_that_fails_is_left_for_the_next_sync_and_does_not_stop_the_others(index: FilingsIndex):
    ok, bad = part_url(2026, 38, 1), part_url(2026, 39, 1)
    host = Host({ok: acme_part()}, fail={bad: 503})
    api = host.client()
    result = asyncio.run(sync_index(api, index, weeks=2, today=TODAY))
    assert (result.parts_added, result.failures) == (1, 1)
    assert index.has_part(ok) and not index.has_part(bad)
    assert index.age_days() is None, "a company filed in the missing week would read as one that has not filed"
    asyncio.run(api.aclose())
    api = Host({ok: acme_part(), bad: acme_part()}).client()
    result = asyncio.run(sync_index(api, index, weeks=2, today=TODAY))
    assert (result.parts_added, result.parts_known) == (1, 1) and index.age_days() == 0
    asyncio.run(api.aclose())


def test_one_week_in_ten_may_be_broken_at_its_source_for_ever(index: FilingsIndex):
    host = Host({part_url(2026, 39, 1): acme_part()}, fail={part_url(2026, 38, 1): 500})
    api = host.client()
    assert asyncio.run(sync_index(api, index, weeks=10, today=TODAY)).complete and index.age_days() == 0
    asyncio.run(api.aclose())


def test_a_sync_that_was_interrupted_goes_on_at_the_next_one_and_is_not_used_until_then(index: FilingsIndex):
    """Every part dated the directory: a container restarted after the first read as fresh for a week."""
    parts = {part_url(2026, 39, 1): weekly_part([]), part_url(2026, 39, 2): acme_part()}
    host, cut = Host(parts), [True]
    inner = host.client()._client._transport.handler                 # noqa: SLF001

    def handler(request: httpx.Request) -> httpx.Response:
        if cut[0] and str(request.url) == part_url(2026, 39, 2):
            raise KeyboardInterrupt
        return inner(request)

    def client() -> ApiClient:
        return ApiClient({BULK_HOST}, user_agent="t", min_interval_s=0.0, transport=httpx.MockTransport(handler))
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(sync_index(client(), index, weeks=1, today=TODAY))
    assert index.has_part(part_url(2026, 39, 1)) and index.age_days() is None
    assert not lookup(index, host).available
    cut[0] = False
    result = asyncio.run(sync_index(client(), index, weeks=1, today=TODAY))
    assert (result.parts_known, result.parts_added) == (1, 1) and lookup(index, host).available


def test_a_sync_in_which_every_part_failed_does_not_make_the_directory_look_fresh(index: FilingsIndex):
    """A host that is down must not keep the staleness guard (45 days) from ever tripping: freshness is the date of a sync that
    reached the host, not of one that tried."""
    host = Host({}, fail={part_url(2026, 39, 1): 503, part_url(2026, 38, 1): 503, part_url(2026, 37, 1): 503})
    api = host.client()
    result = asyncio.run(sync_index(api, index, weeks=3, today=TODAY))
    assert (result.parts_added, result.failures) == (0, 3)
    assert index.age_days() is None and not RunFilings(index, api).available
    asyncio.run(api.aclose())


def test_the_request_budget_ends_the_sync(index: FilingsIndex):
    parts = {part_url(2026, 39, n): acme_part() for n in range(1, 6)}
    api = Host(parts).client()
    result = asyncio.run(sync_index(api, index, weeks=1, max_requests=2, today=TODAY))
    assert result.stopped == "request budget" and result.parts_added < 5 and index.age_days() is None
    asyncio.run(api.aclose())


def test_the_weeks_run_across_a_year_boundary_by_iso_week():
    from phiuto.filings_se import _weeks_back
    assert _weeks_back(date(2026, 1, 5), 3) == [(2026, 2), (2026, 1), (2025, 52)]
    assert _weeks_back(date(2026, 9, 21), 1) == [(2026, 39)]


def test_the_command_exits_clean_after_a_sync_and_reports_its_counts(monkeypatch, tmp_path: Path, capsys):
    import phiuto.config as config
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path)})

    async def fake(api, idx, *, weeks, max_requests):
        from phiuto.filings_se import IndexReport
        return IndexReport(parts_added=1, entries_added=1, failures=0)

    monkeypatch.setattr("phiuto.filings_se.sync_index", fake)
    assert main(["--weeks", "1"]) == 0
    assert "1 new parts" in capsys.readouterr().out


# ── one company at run time ──────────────────────────────────────────────────


def lookup(index: FilingsIndex, host: Host, **kw) -> RunFilings:
    return RunFilings(index, host.client(), **kw)


def test_a_lookup_reads_one_report_by_range_and_the_next_run_asks_nobody(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part(filler=1_500)}                # a directory long enough to lie before the tail
    synced(index, parts, weeks=1)
    host = Host(parts)
    run = lookup(index, host)
    facts = asyncio.run(run.facts_for("402012-5797"))                          # written the way a register prints it
    assert (facts.orgnr, facts.employees, facts.revenue_sek, facts.fiscal_year_end) == (ACME, 12.0, 1_178_000, "2025-12-31")
    assert len(host.seen) == 1 and host.seen[0][1].startswith("bytes=") and run.asked == 1
    assert asyncio.run(run.facts_for(ACME)) == facts and len(host.seen) == 1       # this run's memory
    later = lookup(index, host)                                                   # …and the index's: a new run, no request
    assert asyncio.run(later.facts_for(ACME)) == facts and len(host.seen) == 1 and later.asked == 0
    asyncio.run(run.aclose())
    asyncio.run(later.aclose())


def test_a_company_with_no_report_in_the_directory_costs_no_request(index: FilingsIndex):
    synced(index, {part_url(2026, 39, 1): acme_part()}, weeks=1)
    host = Host({})
    run = lookup(index, host)
    assert asyncio.run(run.facts_for(OTHER)) is None and host.seen == [] and run.asked == 0
    asyncio.run(run.aclose())


@pytest.mark.parametrize("given", ["", "not a number", "1234567890", "556000", "5560000000"])
def test_a_value_that_is_not_an_organisation_number_asks_nobody(index: FilingsIndex, given: str):
    synced(index, {part_url(2026, 39, 1): acme_part()}, weeks=1)
    host = Host({})
    run = lookup(index, host)
    assert asyncio.run(run.facts_for(given)) is None and host.seen == []
    asyncio.run(run.aclose())


def test_a_directory_nobody_has_built_answers_nothing_and_asks_nobody(index: FilingsIndex):
    host = Host({})
    run = lookup(index, host)
    assert not run.available and asyncio.run(run.facts_for(ACME)) is None and host.seen == []
    asyncio.run(run.aclose())


def test_a_directory_past_its_age_is_not_trusted_for_the_latest_report(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part()}
    synced(index, parts, weeks=1)
    old = (date.today() - timedelta(days=MAX_AGE_DAYS + 1)).isoformat()
    with sqlite3.connect(index.db_path) as con:
        con.execute("UPDATE meta SET value=? WHERE key='synced_at'", (old,))
    host = Host(parts)
    run = lookup(index, host)
    assert not run.available and asyncio.run(run.facts_for(ACME)) is None and host.seen == []
    with sqlite3.connect(index.db_path) as con:
        con.execute("UPDATE meta SET value=? WHERE key='synced_at'", (date.today().isoformat(),))
    assert lookup(index, host).available
    asyncio.run(run.aclose())


def test_the_report_must_be_the_companys_own(index: FilingsIndex):
    """The directory is only a pointer. If the entry it points to holds another company's report, nothing is returned and
    nothing is remembered as that company's."""
    parts = {part_url(2026, 39, 1): weekly_part([nested(f"{OTHER}_2025-12-31", report())])}    # named OTHER, says ACME inside
    synced(index, parts, weeks=1)
    run = lookup(index, Host(parts))
    assert asyncio.run(run.facts_for(OTHER)) is None
    assert index.cached(OTHER, "2025-12-31") is None and index.cached(ACME, "2025-12-31") is None
    asyncio.run(run.aclose())


def test_a_run_reads_at_most_its_cap_of_reports(index: FilingsIndex):
    entries = [nested(f"{ACME}_2025-12-31", report()),
               nested(f"{OTHER}_2025-12-31", report().replace(b"4020125797", OTHER.encode()).replace(b"402012-5797", b"402012-5789"))]
    parts = {part_url(2026, 39, 1): weekly_part(entries)}
    synced(index, parts, weeks=1)
    host = Host(parts)
    run = lookup(index, host, cap=1)
    assert asyncio.run(run.facts_for(ACME)) is not None
    assert asyncio.run(run.facts_for(OTHER)) is None and run.asked == 1
    asyncio.run(run.aclose())


def test_three_failures_in_a_row_end_the_runs_lookups(index: FilingsIndex):
    entries = [nested(f"40{n:08d}_2025-12-31", report()) for n in (20125797, 20125789, 20125771, 20125763)]
    parts = {part_url(2026, 39, 1): weekly_part(entries)}
    synced(index, parts, weeks=1)
    broken = Host({part_url(2026, 39, 1): b"this is no longer a zip file at all" * 20})        # the directory points into garbage
    run = lookup(index, broken)
    outcomes = [asyncio.run(run.facts_for(f"40{n:08d}")) for n in (20125797, 20125789, 20125771, 20125763)]
    assert outcomes == [None, None, None, None] and not run.available
    assert run.asked == 3                                                  # the fourth never left: the breaker was open
    asyncio.run(run.aclose())


def test_a_report_that_cannot_be_read_costs_a_figure_not_the_run(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part()}
    synced(index, parts, weeks=1)
    run = lookup(index, Host({part_url(2026, 39, 1): b"\0" * 5_000}))
    assert asyncio.run(run.facts_for(ACME)) is None
    asyncio.run(run.aclose())


def test_a_report_that_does_not_tag_employees_still_gives_the_turnover(index: FilingsIndex):
    parts = {part_url(2026, 39, 1): acme_part(employees=None)}
    synced(index, parts, weeks=1)
    run = lookup(index, Host(parts))
    facts = asyncio.run(run.facts_for(ACME))
    assert facts.employees is None and facts.revenue_sek == 1_178_000
    assert index.cached(ACME, "2025-12-31") == facts                     # a missing figure is remembered as missing, not as 0
    asyncio.run(run.aclose())


# ── the size verdict ─────────────────────────────────────────────────────────


def _goal(*ids: str) -> GoalSpec:
    return GoalSpec(statement="Find companies", criteria=[Criterion(id=i, text=f"criterion {i}") for i in ids])


def _model(lo: int | None = 10, hi: int | None = 50) -> ProductModel:
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="Software"),
                        category=ModelField(value="Software"), icp=Icp(size_min=lo, size_max=hi))


def _facts(employees: float | None, revenue: int | None = 5_000_000) -> AnnualFacts:
    return AnnualFacts(orgnr=ACME, fiscal_year_start="2025-01-01", fiscal_year_end="2025-12-31", revenue_sek=revenue,
                       employees=employees)


URL = "https://" + BULK_HOST + "/arsredovisningar-bulkfiler/arsredovisningar/2026/39_1.zip#4020125797_2025-12-31"


@pytest.mark.parametrize("employees,lo,hi,verdict", [
    (25, 10, 50, "pass"), (10, 10, 50, "pass"), (50, 10, 50, "pass"), (12.5, 10, 50, "pass"), (300, 10, None, "pass"),
    (1, None, 50, "pass"),
    # a figure about a year old: near the edge it decides nothing (the company may have crossed it), far from it it fails
    (9, 10, 50, None), (5, 10, 50, None), (4.9, 10, 50, "fail"), (51, 10, 50, None), (75, 10, 50, None), (76, 10, 50, "fail"),
    (0.4, None, 50, "fail"), (0.5, None, 50, None), (3, 10, None, "fail"), (7, 10, None, None),
])
def test_the_reports_head_count_decides_the_size_criterion_against_the_icp(employees, lo, hi, verdict):
    got = filing_verdicts(_goal("C-size"), _model(lo, hi), _facts(employees), URL)
    assert (got["C-size"].verdict if got else None) == verdict
    if got:
        evidence = got["C-size"].evidence[0]
        assert evidence.grounded and evidence.source_kind == "register" and evidence.url == URL
        assert "annual report" in evidence.quote and "2025-12-31" in evidence.quote


def test_a_report_without_a_head_count_or_a_goal_without_a_size_decides_nothing():
    assert filing_verdicts(_goal("C-size"), _model(), _facts(None), URL) == {}          # never a zero
    assert filing_verdicts(_goal("C-geo"), _model(), _facts(25), URL) == {}
    assert filing_verdicts(_goal("C-size"), _model(), None, URL) == {}


# ── the call in the assessment ───────────────────────────────────────────────


class Filings:
    def __init__(self, facts: AnnualFacts | None) -> None:
        self.facts, self.asked = facts, []

    async def facts_for(self, orgnr: str):
        self.asked.append(orgnr)
        return self.facts


def _ctx(tmp_path: Path, filings: Filings | None) -> tuple[Ctx, list]:
    rows: list = []
    store = SimpleNamespace(add_source=lambda run_id, kind, **row: rows.append((kind, row)) or len(rows))
    ctx = Ctx(run_id="r", s=Settings(offline=True, data_dir=tmp_path), store=store, gw=None, llm=None)   # type: ignore[arg-type]
    ctx.sources = SimpleNamespace(filings=filings) if filings is not None else None            # type: ignore[assignment]
    return ctx, rows


def _company(orgnr: str = ACME) -> Company:
    return Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/", orgnr=orgnr,
                   register_name="Acme AB", register_url="https://register.example/acme", register_country="SE")


def _call(ctx, goal, company, on_file=None):
    return asyncio.run(_with_annual_report(ctx, goal, _model(), company, on_file or {}))


def test_a_company_the_register_could_not_size_is_sized_from_its_report(tmp_path: Path):
    filings = Filings(_facts(25))
    ctx, rows = _ctx(tmp_path, filings)
    company = _company()
    got = _call(ctx, _goal("C-size", "C-geo"), company)
    assert got["C-size"].verdict == "pass" and filings.asked == [ACME]
    assert [kind for kind, _ in rows] == ["hit"] and rows[0][1]["engine"] == "filings_se" and rows[0][1]["lane"] == "registers"
    assert any("5 000 000 SEK" in e.quote and e.grounded for e in company.evidence)         # the turnover is kept as evidence


def test_a_size_the_register_already_decided_is_not_looked_up_again(tmp_path: Path):
    filings = Filings(_facts(25))
    ctx, rows = _ctx(tmp_path, filings)
    decided = filing_verdicts(_goal("C-size"), _model(), _facts(300), URL)
    got = _call(ctx, _goal("C-size"), _company(), decided)
    assert got is decided and filings.asked == [] and rows == []


def _found_by_search(orgnr: str = ACME) -> Company:
    """A lead a web search found: the number is whatever its page printed first, and no register vouched for it."""
    return Company(id="c2", name="Acme AB", domain="acme.example", website="https://acme.example/", orgnr=orgnr)


@pytest.mark.parametrize("why,filings,company,goal,asks", [
    ("no directory built", None, _company(), _goal("C-size"), []),
    ("not an organisation number", Filings(_facts(25)), _company("ABC-123"), _goal("C-size"), []),
    ("no size criterion", Filings(_facts(25)), _company(), _goal("C-geo"), []),
    ("a number a page printed is not the register's", Filings(_facts(25)), _found_by_search(), _goal("C-size"), []),
    ("no report on file", Filings(None), _company(), _goal("C-size"), [ACME]),
])
def test_without_a_report_to_read_the_verdicts_are_left_as_they_were(tmp_path: Path, why, filings, company, goal, asks):
    ctx, rows = _ctx(tmp_path, filings)
    before = {"C-geo": object()}
    assert _call(ctx, goal, company, dict(before)) == before, why
    assert rows == [] and (filings is None or filings.asked == asks), why


def test_the_report_without_a_head_count_gives_turnover_but_decides_no_size(tmp_path: Path):
    ctx, rows = _ctx(tmp_path, Filings(_facts(None)))
    company = _company()
    assert _call(ctx, _goal("C-size"), company) == {}
    assert any("SEK" in e.quote for e in company.evidence) and rows[0][1]["meta"]["employees_known"] is False


# ── make_sources ─────────────────────────────────────────────────────────────


def _hosted_settings(tmp_path: Path, **kw) -> Settings:
    return Settings(data_dir=tmp_path, register_dir=tmp_path / "registers", registers=True, **kw)


def test_the_lookup_is_built_only_when_a_directory_exists(tmp_path: Path):
    from phiuto.store import Store
    s = _hosted_settings(tmp_path)
    assert make_sources(s, Store(s.db_path)).filings is None                    # nobody has run the sync: nothing to look up
    FilingsIndex(s.registers_path).touch()
    sources = make_sources(s, Store(s.db_path))
    assert isinstance(sources.filings, RunFilings) and sources.filings.cap == s.filings_lookup_cap
    assert make_sources(_hosted_settings(tmp_path, filings_se=False), Store(s.db_path)).filings is None
    assert make_sources(_hosted_settings(tmp_path, filings_lookup_cap=0), Store(s.db_path)).filings is None
    assert make_sources(Settings(data_dir=tmp_path, offline=True), Store(s.db_path)).filings is None
