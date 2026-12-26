"""The company's own LinkedIn page, read from SEARCH RESULTS only (plan workstream E; docs/adr/0012; B5 brief §3 and
REVISIONS 22:10 and 6): a fitting lead's company page link, never a person's profile, never a fetch of linkedin.com.
A visitor's scout also buys ONE provider search for a study lane whose free search answered nothing (ledger Ruling 63)
— the LinkedIn lookup, and the company-news research — within ``Settings.study_paid_cap`` and never once the free
searches are used up or paid search is switched off. And the whole offline loop now carries its studies.

Offline: the fixture web, OfflineLLM or a stand-in model, a fake search service; no network, no key. Every name below
is invented."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from phiuto import publicview
from phiuto.config import Settings
from phiuto.deliver import lead_allow, scrub_lead
from phiuto.engine import _FindState, _studies
from phiuto.gateway import FetchResult
from phiuto.llm import SearchHit
from phiuto.models import Company, Evidence, Lead, RunOptions, RunResult
from phiuto.plan import preview_from_probe
from phiuto.qualify import Assessed
from phiuto.research import free_research, linkedin_company_from_hits, linkedin_company_page
from phiuto.schemas import ResearchOut
from phiuto.signals import find_signals
from phiuto.sources import Sources
from phiuto.store import Store
from phiuto.urls import registrable_domain
from phiuto.websearch import RunSearch, WebResult
from tests.conftest import _run
from tests.test_reddit import GOAL, MODEL, FakeSearch, StudyLLM, _ctx, _settings, events, rows, run, spy_fetches

HALLSTA = Company(id="c1", name="Hallsta Verkstad AB", domain="hallsta-verkstad.example",
                  website="https://hallsta-verkstad.example/", country="SE")
PAGE = "https://se.linkedin.com/company/hallsta-verkstad"      # as a search result gives it
CANONICAL = PAGE + "/"                                          # as the lead keeps it (review B5-1 M-5)
QUERY = '"Hallsta Verkstad AB" linkedin'


def _result(url: str, title: str, snippet: str = "") -> WebResult:
    return WebResult(url=url, title=title, snippet=snippet)


SERP = [
    _result(PAGE + "?trk=public_profile", "Hallsta Verkstad AB | LinkedIn", "Tillverkare i Hallstahammar. 240 följare."),
    _result("https://se.linkedin.com/in/someone-at-hallsta", "Someone – Inköpare – Hallsta Verkstad AB | LinkedIn"),
    _result("https://se.linkedin.com/company/hallsta-bygg", "Hallsta Bygg AB | LinkedIn", "A namesake"),
    _result("https://se.linkedin.com/posts/hallsta-verkstad_activity-123", "Hallsta Verkstad AB on LinkedIn: news"),
    _result("https://hallsta-verkstad.example/", "Hallsta Verkstad AB", "Their own site"),
]


# ── 1. which search result is the company's page ────────────────────────────


def test_the_exact_company_page_is_accepted_from_a_search_result_and_never_marked_grounded():
    found = linkedin_company_from_hits(SERP, "Hallsta Verkstad AB")
    assert found == Evidence(url=CANONICAL,
                             quote="Hallsta Verkstad AB | LinkedIn — Tillverkare i Hallstahammar. 240 följare.",
                             grounded=False, source_kind="search_hit", fetched_at=found.fetched_at)
    assert found.independence_group == "linkedin.com"
    as_hits = [SearchHit(url=PAGE, title="Hallsta Verkstad AB | LinkedIn")]
    assert linkedin_company_from_hits(as_hits, "Hallsta Verkstad AB").quote == "Hallsta Verkstad AB | LinkedIn"


@pytest.mark.parametrize("url", [PAGE + "?trk=public_profile", PAGE + "/", PAGE + "#about",
                                 "https://SE.LinkedIn.com/company/hallsta-verkstad/?trk=x",
                                 "http://user@se.linkedin.com:443/company/hallsta-verkstad"])
def test_a_company_page_is_kept_at_its_one_canonical_address(url):
    """Review B5-1 M-5: the address loses its query, fragment, port and credentials, and ends in one slash."""
    assert linkedin_company_from_hits([_result(url, "Hallsta Verkstad AB | LinkedIn")], "Hallsta Verkstad AB").url \
        == CANONICAL


@pytest.mark.parametrize("hit", [
    _result("https://se.linkedin.com/company/hallsta-bygg", "Hallsta Bygg AB | LinkedIn"),              # a namesake
    _result("https://se.linkedin.com/in/someone", "Someone – Hallsta Verkstad AB | LinkedIn"),         # a person
    _result("https://linkedin.example.com/company/hallsta-verkstad", "Hallsta Verkstad AB | LinkedIn"),  # not LinkedIn
    _result("https://notlinkedin.com/company/hallsta-verkstad", "Hallsta Verkstad AB | LinkedIn"),
    _result("https://se.linkedin.com/company/hallstaverkstad", "HallstaVerkstadGruppen | LinkedIn"),     # not the words
    _result("https://se.linkedin.com/posts/hallsta-verkstad_x", "Hallsta Verkstad AB on LinkedIn"),     # not a page
    _result("https://se.linkedin.com/company/", "Hallsta Verkstad AB | LinkedIn"),                      # no page at all
    # review B5-1 M-5: a tab of the company's page is not its page — "People" lists its employees
    _result(PAGE + "/people/", "Hallsta Verkstad AB: People | LinkedIn"),
    _result(PAGE + "/jobs", "Hallsta Verkstad AB: Jobs | LinkedIn"),
    _result(PAGE + "/posts/?feedView=all", "Hallsta Verkstad AB: Posts | LinkedIn"),
])
def test_a_namesake_a_profile_another_host_or_another_kind_of_page_is_refused(hit):
    assert linkedin_company_from_hits([hit], "Hallsta Verkstad AB") is None


def test_a_name_with_no_distinctive_word_finds_nothing():
    assert linkedin_company_from_hits(SERP, "Svenska AB") is None


# ── 2. the lookup, on the free tier ──────────────────────────────────────────


def _sources(answers: dict[str, list[WebResult]] | None = None, **kw: Any) -> tuple[Sources, FakeSearch]:
    backend = FakeSearch(answers)
    paid = kw.pop("paid", "fallback")
    return Sources(web=RunSearch(backend, **kw), paid_search=paid), backend


def test_the_lookup_asks_one_free_question_keeps_linkedin_results_for_it_and_records_company_pages_only(tmp_path):
    settings = _settings(tmp_path)
    store = Store(settings.db_path)
    sources, backend = _sources({QUERY: SERP})
    llm = StudyLLM(settings)
    ctx = _ctx(settings, store, llm=llm, sources=sources)
    fetched = spy_fetches(ctx)
    page, asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is not None and page.evidence.url == CANONICAL and asked == 1
    assert page.title == "Hallsta Verkstad AB | LinkedIn"
    assert [(q, kw["keep_hosts"]) for q, kw in backend.asked] == [(QUERY, frozenset({"linkedin.com"}))]
    assert fetched == [] and llm.search_calls == []
    recorded = rows(store)
    assert {r["lane"] for r in recorded} == {"linkedin"}
    assert [r["url"] for r in recorded if r["kind"] == "hit"] == [SERP[0].url, SERP[2].url], \
        "the lane holds the company pages the search showed: no profile, no post, no other site"
    assert [e["data"] for e in events(store) if e["kind"] == "study"] == [
        {"study": "linkedin", "engine": "searxng", "n_hits": 2, "company": "hallsta-verkstad.example"}]


def test_the_lookup_is_the_operators_switch_and_asks_nothing_when_it_is_off(tmp_path):
    settings = _settings(tmp_path, linkedin_company_lookup=False)
    sources, backend = _sources({QUERY: SERP})
    ctx = _ctx(settings, Store(settings.db_path), sources=sources)
    assert run(linkedin_company_page(ctx, HALLSTA)) == (None, 0) and backend.asked == []


def test_outside_a_visitors_scout_the_lookup_needs_the_free_tier(tmp_path):
    settings = _settings(tmp_path)
    llm = StudyLLM(settings)
    ctx = _ctx(settings, Store(settings.db_path), llm=llm, sources=Sources())
    assert run(linkedin_company_page(ctx, HALLSTA)) == (None, 0) and llm.search_calls == []


# ── 3. REVISION 6 / Ruling 63: a visitor's scout buys one search, within bounds ─


PAID = ([{"url": PAGE, "title": "", "snippet": "Tillverkare i Hallstahammar"},
         {"url": "https://se.linkedin.com/in/someone-at-hallsta", "title": "Someone", "snippet": "a person"}],
        [SearchHit(url=PAGE, title="Hallsta Verkstad AB | LinkedIn"),
         SearchHit(url="https://se.linkedin.com/in/someone-at-hallsta",
                   title="Someone – Inköpare – Hallsta Verkstad AB | LinkedIn"),
         SearchHit(url="https://se.linkedin.com/pulse/some-article", title="An article", cited=False)])


def _visitor(tmp_path, *, sources: Sources | None, study_cap: int = 12, **over: Any):
    settings = _settings(tmp_path, visitor=True, people=False, linkedin_lookup=False, study_paid_cap=study_cap, **over)
    store = Store(settings.db_path)
    llm = StudyLLM(settings, searches={"linkedin.company": PAID})
    ctx = _ctx(settings, store, llm=llm, sources=sources)
    return ctx, llm, store


def test_a_visitors_scout_with_no_free_tier_buys_one_search_restricted_to_linkedin(tmp_path):
    ctx, llm, store = _visitor(tmp_path, sources=Sources())
    fetched = spy_fetches(ctx)
    page, asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is not None and page.evidence.url == CANONICAL and asked == 1 and ctx.study_paid == 1
    (seam, prompt, options), = llm.search_calls
    assert seam == "linkedin.company" and options.allowed_domains == ["linkedin.com"] and options.blocked_domains == []
    assert "COMPANY: Hallsta Verkstad AB — https://hallsta-verkstad.example/" in prompt
    assert fetched == []
    hits = [r["url"] for r in rows(store) if r["kind"] == "hit"]
    assert hits == [PAGE], "a returned LinkedIn address is kept only when it is a company page"
    assert "someone" not in json.dumps(rows(store)).casefold()
    assert [e["data"]["engine"] for e in events(store) if e["kind"] == "study"] == ["provider_search"]


def test_a_visitors_scout_buys_one_search_when_the_free_tier_answered_nothing(tmp_path):
    sources, backend = _sources({})
    ctx, llm, _store = _visitor(tmp_path, sources=sources)
    page, asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is not None and asked == 2 and len(backend.asked) == 1
    assert [seam for seam, _, _ in llm.search_calls] == ["linkedin.company"] and ctx.study_paid == 1


def test_an_answer_with_no_company_page_is_an_answer_and_buys_nothing(tmp_path):
    sources, _backend = _sources({QUERY: [SERP[1], SERP[4]]})
    ctx, llm, _store = _visitor(tmp_path, sources=sources)
    assert run(linkedin_company_page(ctx, HALLSTA)) == (None, 1) and llm.search_calls == []


@pytest.mark.parametrize("case", ["capped", "never", "study_cap_spent"])
def test_nothing_is_bought_once_the_free_cap_is_spent_paid_search_is_off_or_the_study_cap_is_used(tmp_path, case):
    sources, backend = {"capped": lambda: _sources({}, cap=0), "never": lambda: _sources({}, paid="never"),
                        "study_cap_spent": lambda: _sources({})}[case]()
    ctx, llm, store = _visitor(tmp_path, sources=sources, study_cap=0 if case == "study_cap_spent" else 12)
    page, _asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is None and llm.search_calls == [] and ctx.study_paid == 0
    if case == "capped":
        assert backend.asked == []
        capped = [r for r in rows(store) if r["outcome"] == "capped"]
        assert [(r["query"], r["lane"]) for r in capped] == [(QUERY, "web_search")]


def test_the_study_cap_is_counted_across_lookups(tmp_path):
    ctx, llm, _store = _visitor(tmp_path, sources=Sources(), study_cap=2)
    for _ in range(3):
        run(linkedin_company_page(ctx, HALLSTA))
    assert len(llm.search_calls) == 2 and ctx.study_paid == 2


def test_a_visitors_scout_keeps_no_name_from_a_company_pages_search_result(tmp_path):
    named = [_result(PAGE, "Hallsta Verkstad AB | LinkedIn", "Grundare Anna Svensson leder bolaget sedan 1998")]
    sources, _backend = _sources({QUERY: named})
    ctx, _llm, store = _visitor(tmp_path, sources=sources)
    page, _asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is not None and page.evidence.quote == page.title == "Hallsta Verkstad AB | LinkedIn"
    assert "Svensson" not in json.dumps(rows(store), ensure_ascii=False)


def test_the_study_lists_a_company_page_under_the_title_its_search_result_showed(tmp_path):
    """Review B5-1 M-4: the title is the result's own — never cut back out of the quote, whose " — " also joins the
    snippet (a title may hold one: "Hallsta Verkstad AB — Maskiner | LinkedIn")."""
    title = "Hallsta Verkstad AB — Maskiner | LinkedIn"
    sources, _backend = _sources({QUERY: [_result(PAGE, title, "Tillverkare i Hallstahammar")]})
    ctx = _ctx(_settings(tmp_path), Store(tmp_path / "s.sqlite3"), sources=sources)
    page, asked = run(linkedin_company_page(ctx, HALLSTA))
    assert page is not None and page.title == title
    lead = Lead(id="l1", status="company_only", company=HALLSTA.model_copy(update={"profiles": [page.evidence]}))
    state = _FindState(goal=GOAL, model=MODEL, rejected=[], linkedin_asked=asked,
                       linkedin_titles={HALLSTA.domain: page.title})
    study = _studies(state, [lead])["linkedin"]
    assert [(p.title, p.url) for p in study.top] == [(title, CANONICAL)] and (study.n_queries, study.n_hits) == (1, 1)
    # a visitor's snapshot scrub that blanked the page's quote (a name the run learnt later) leaves it out of the study
    blanked = lead.model_copy(update={"company": lead.company.model_copy(update={
        "profiles": [page.evidence.model_copy(update={"quote": ""})]})})
    assert _studies(state, [blanked])["linkedin"].top == []


def test_a_visitors_snapshot_scrub_reaches_the_company_page_too():
    """Review B5-1 M-6: ``Company.profiles`` is evidence like any other — its quote and its address are screened again
    with every name the run has learnt, not only at lookup time."""
    evidence = Evidence(url="https://se.linkedin.com/company/hallsta-verkstad-lindqvist/",
                        quote="Hallsta Verkstad AB | LinkedIn — Styrelse: Lindqvist och Berg", source_kind="search_hit")
    lead = Lead(id="l1", status="company_only", company=HALLSTA.model_copy(update={"profiles": [evidence]}))
    scrub_lead(lead, lead_allow(lead, MODEL, GOAL), {"lindqvist"})
    assert [(e.quote, e.url) for e in lead.company.profiles] == [("", "https://se.linkedin.com/")]


# ── 4. the company-news research: the same rule for the news lane ─────────────


def _news(tmp_path, *, visitor: bool = True, cap: int = 60, paid: str = "fallback", study_cap: int = 12):
    settings = _settings(tmp_path, visitor=visitor, people=not visitor, study_paid_cap=study_cap)
    backend = FakeSearch({})
    sources = Sources(web=RunSearch(backend, cap=cap), paid_search=paid)  # type: ignore[arg-type]
    ctx = _ctx(settings, Store(settings.db_path), sources=sources)
    return ctx, run(free_research(ctx, GOAL, MODEL, HALLSTA, None))


def test_a_visitors_news_research_that_found_nothing_lets_the_caller_buy_one_search(tmp_path):
    ctx, out = _news(tmp_path)
    assert out is None and ctx.study_paid == 1, "None: the caller (signals) buys its one provider search"


@pytest.mark.parametrize("over", [{"visitor": False}, {"paid": "never"}, {"study_cap": 0}])
def test_news_that_found_nothing_is_an_answer_outside_a_visitors_scout_or_when_nothing_may_be_bought(tmp_path, over):
    ctx, out = _news(tmp_path, **over)
    assert out == (ResearchOut(signals=[], person_mentions=[]), []) and ctx.study_paid == 0


def test_a_spent_free_cap_still_buys_no_news(tmp_path):
    ctx, out = _news(tmp_path, cap=0)
    assert out is not None and out[0].signals == [] and ctx.study_paid == 0


class NewsLLM(StudyLLM):
    """The stand-in model, answering the company-news research's provider search with nothing found."""

    async def search(self, seam, system, user, schema, *, options=None):
        self.search_calls.append((seam, user, options))
        return schema.model_validate({"signals": [], "person_mentions": []}), []


@pytest.mark.parametrize(("paid", "bought"), [("fallback", ["signals.research"]), ("never", [])])
def test_a_visitors_empty_news_buys_exactly_one_research_search_and_none_when_paid_search_is_off(tmp_path, paid, bought):
    """Review B5-1 M-7, the news lane of REVISION 6 end to end: ``find_signals`` makes ONE ``signals.research`` call
    after the free tier answered nothing — and none under ``PHIUTO_PAID_SEARCH=never``."""
    settings = _settings(tmp_path, visitor=True, people=False, linkedin_lookup=False)
    backend = FakeSearch({})
    llm = NewsLLM(settings)
    ctx = _ctx(settings, Store(settings.db_path), llm=llm,
               sources=Sources(web=RunSearch(backend), paid_search=paid))  # type: ignore[arg-type]
    assessed = Assessed(company=HALLSTA, criteria=[], home=FetchResult(url=HALLSTA.website), pages=[])
    run(find_signals(ctx, GOAL, MODEL, assessed, None))
    assert backend.asked and [seam for seam, _, _ in llm.search_calls] == bought
    assert ctx.study_paid == len(bought)


# ── the plan's estimate counts the studies (review B5-1 M-8) ─────────────────


def test_the_estimate_counts_what_the_studies_are_expected_to_buy():
    base = {"goal": GOAL.model_copy(update={"n_leads": 4}), "candidates": 8, "sampled": 6, "usable": 5,
            "people_pages": 0, "candidate_multiplier": 4, "queries": 3, "people": False, "visitor": True}
    free = preview_from_probe(**base, free_web=True, company_pages=True, study_cap=12)
    none = preview_from_probe(**base, free_web=False, company_pages=True, study_cap=12)
    off = preview_from_probe(**base, free_web=False, company_pages=False, study_cap=12)
    capped = preview_from_probe(**base, free_web=False, company_pages=True, study_cap=0)
    assert none.est_cost_eur > off.est_cost_eur > capped.est_cost_eur >= free.est_cost_eur > 0
    assert "€" not in none.narrative, "a visitor reads no amount"


def test_the_engine_estimates_the_studies_from_the_runs_own_sources(tmp_path, monkeypatch):
    import phiuto.engine as engine
    seen: list[dict[str, Any]] = []

    def spy(*args: Any, **kwargs: Any):
        seen.append(kwargs)
        return preview_from_probe(*args, **kwargs)
    monkeypatch.setattr(engine, "preview_from_probe", spy)
    _offline_run(_settings(tmp_path, study_paid_cap=5))
    (kwargs,) = seen
    assert (kwargs["free_web"], kwargs["company_pages"], kwargs["study_cap"]) == (False, True, 5), \
        "the offline ladder has no free search tier, and paid search is allowed"


# ── 5. the whole offline loop carries its studies ────────────────────────────


def _offline_run(settings: Settings) -> tuple[dict, RunResult, Store]:
    store = Store(settings.db_path)
    got = asyncio.run(_run(settings, store, RunOptions(n_leads=4)))
    assert got["status"] == "done", got.get("error")
    return got, RunResult.model_validate(got["result"]), store


def _never_fetched_a_platform(store: Store, run_id: str) -> None:
    """Every answer the gateway gave is a ``fetch`` row: a Reddit or LinkedIn address appears only as one it REFUSED
    before any network (another stage's link, e.g. a job ad on LinkedIn), and no study lane asked it anything."""
    fetches = [r for r in store.sources_after(run_id, 0, limit=500) if r["kind"] == "fetch"]
    platform = [r for r in fetches if registrable_domain(r["url"]) in {"reddit.com", "linkedin.com"}]
    assert fetches and all(r["outcome"] == "gateway_refused" for r in platform), platform
    assert not [r for r in fetches if r["lane"] in {"reddit", "linkedin"}]


def test_an_offline_local_run_buys_no_study_of_the_market(tmp_path):
    got, result, store = _offline_run(_settings(tmp_path))
    assert result.studies == {}, "no screen of a seller's own run shows one"
    assert not [s for s in got["_llm"].meter.lines if s.startswith(("reddit.", "hackernews.", "linkedin."))]
    _never_fetched_a_platform(store, got["id"])


def test_an_offline_visitor_scout_studies_reddit_from_the_paid_fallback(tmp_path):
    settings = _settings(tmp_path, visitor=True, people=False, linkedin_lookup=False)
    got, result, store = _offline_run(settings)
    reddit = result.studies["reddit"]
    assert (reddit.study, reddit.source, reddit.n_queries) == ("reddit", "search", 1)
    assert [t.theme for t in reddit.themes] == ["Teams want CSRD reporting off spreadsheets",
                                                "Buyers weigh software against consultants"]
    assert all(t.posts and all(0 <= i < len(reddit.top) for i in t.posts) for t in reddit.themes)
    assert reddit.top and all(p.url.startswith("https://www.reddit.com/r/") and "/r/u_" not in p.url for p in reddit.top)
    text = json.dumps(reddit.model_dump())
    assert "phiuto-scout.example" not in text and "nstructions" not in text and "canary_poster" not in text
    assert "reddit.themes" in got["_llm"].meter.lines and "reddit.search" in got["_llm"].meter.lines
    _never_fetched_a_platform(store, got["id"])
    assert [e["data"] for e in got["events"] if e["kind"] == "study" and e["data"]["study"] == "reddit"] == [
        {"study": "reddit", "engine": "provider_search", "n_hits": len(reddit.top), "company": ""}]


def test_an_offline_visitor_scout_studies_reddit_and_finds_company_pages_without_opening_linkedin(tmp_path):
    settings = _settings(tmp_path, visitor=True, people=False, linkedin_lookup=False)
    got, result, store = _offline_run(settings)
    assert "reddit" in result.studies
    linkedin = result.studies["linkedin"]
    fitting = [lead for lead in result.leads if lead.status != "undecidable"]
    assert (linkedin.study, linkedin.source, linkedin.themes) == ("linkedin", "search", [])
    assert linkedin.n_queries == len(fitting) and linkedin.n_hits == len(linkedin.top) >= 1
    pages = {lead.company.name: lead.company.profiles for lead in result.leads}
    assert pages["Hallsta Verkstad AB"][0].url == CANONICAL
    assert pages["Hallsta Verkstad AB"][0].source_kind == "search_hit"
    assert {(p.title, p.url) for p in linkedin.top} >= {("Hallsta Verkstad AB | LinkedIn", CANONICAL)}
    assert all(p.url.startswith("https://se.linkedin.com/company/") for p in linkedin.top)
    _never_fetched_a_platform(store, got["id"])
    recorded = store.sources_after(got["id"], 0, limit=500)
    assert not [r for r in recorded if "/in/" in r["url"]], "no profile address is ever recorded"
    assert got["_llm"].meter.lines["linkedin.company"].calls == len(fitting)


def test_the_public_view_carries_a_study_through_and_names_nobody_in_it():
    """A stored study as the public reads it. Some of these items are ones the adapter no longer stores (a snippet, a
    /u/<name> title, RULING 19:05): a result stored before that, or by another engine, still meets the second net."""
    named = {"study": "reddit", "source": "search", "n_queries": 1, "n_hits": 4,
             "themes": [{"theme": "Teams leave spreadsheets", "posts": [0]},
                        {"theme": "Grundare Anna Svensson says CSRD is a mess", "posts": [1]},
                        {"theme": "u/erik_b recommends Reportly", "posts": [3]}],
             "top": [{"title": "Moving CSRD off sheets", "url": "https://www.reddit.com/r/esg/comments/a1/x/",
                      "subreddit": "", "score": 0, "num_comments": 0, "created_utc": 0.0, "snippet": ""},
                     {"title": "Anna Svensson on ESRS", "url": "https://www.reddit.com/r/esg/comments/a2/anna-svensson/",
                      "subreddit": "", "score": 0, "num_comments": 0, "created_utc": 0.0,
                      "snippet": "Erik Berg utsedd till ny CFO"},
                     {"title": "u/erik_b wrote", "url": "https://www.reddit.com/r/u_erik_b/comments/a3/x/",
                      "subreddit": "u/erik_b", "score": 0, "num_comments": 0, "created_utc": 0.0, "snippet": ""},
                     {"title": "Thanks to /u/erik_b for the ESRS template",
                      "url": "https://www.reddit.com/r/esg/comments/a4/thanks/", "subreddit": "esg", "score": 3,
                      "num_comments": 1, "created_utc": 0.0, "snippet": ""}]}
    company = {"study": "linkedin", "source": "search", "n_queries": 2, "n_hits": 2, "themes": [],
               "top": [{"title": "Hallsta Verkstad AB | LinkedIn", "url": PAGE, "subreddit": "", "score": 0,
                        "num_comments": 0, "created_utc": 0.0, "snippet": ""},
                       {"title": "Anna Svensson – VD – Hallsta Verkstad AB | LinkedIn",
                        "url": "https://se.linkedin.com/company/hallsta-verkstad/people", "subreddit": "", "score": 0,
                        "num_comments": 0, "created_utc": 0.0, "snippet": ""}]}
    shown = publicview.public_view({"result": {"studies": {"reddit": named, "linkedin": company}}},
                                   token="t")["result"]["studies"]
    text = json.dumps(shown, ensure_ascii=False)
    for word in ("Anna", "Svensson", "Erik", "Berg", "erik_b", "u/"):
        assert word not in text, word
    assert shown["reddit"]["top"][0] == named["top"][0] and shown["linkedin"]["top"][0] == company["top"][0]
    assert shown["reddit"]["themes"] == [{"theme": "Teams leave spreadsheets", "posts": [0]}]
    assert [p["snippet"] for p in shown["reddit"]["top"]] == ["", "", "", ""]
    for lane, title in (("reddit", "Anna Svensson on ESRS"), ("linkedin", "Anna Svensson – VD – Hallsta Verkstad AB")):
        row = publicview.public_source({"seq": 1, "ts": "", "kind": "hit", "lane": lane, "engine": "searxng",
                                        "tier": "free", "query": "", "url": PAGE, "title": title,
                                        "snippet": "Grundare Anna Svensson", "outcome": "", "bytes": 0, "meta": {}})
        assert "Svensson" not in json.dumps(row, ensure_ascii=False), lane
