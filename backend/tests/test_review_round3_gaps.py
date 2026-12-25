"""Gaps the third review found in the TESTS (not the code): each behaviour below could be deleted with every test green,
because the tests called a helper below the production path (``HEALTH.ok()`` by hand, a stub that raises on every check)
or covered only part of a function. Each test now drives the path production takes."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from phiuto import extras
from phiuto import llm as llm_module
from phiuto.api.bodies import PublicStartBody, public_brief_or_400
from phiuto.api.errors import Problem
from phiuto.config import Settings
from phiuto.engine import Engine
from phiuto.models import RunOptions
from phiuto.moderation import ModerationRun
from phiuto.store import Store
from tests.test_llm_hardening import _llm
from tests.test_llm_review_fixes import MODEL, _ask, _ok_handler
from tests.test_moderation import _client as moderation_client, _ok as moderation_ok
from tests.test_public_mode import _two_faults

HEALTH = llm_module.PROVIDER_HEALTH
REFUSED_KEY = {"error": {"message": "You have insufficient permissions for this operation. Missing scopes: "
                                    "api.moderations.write.", "type": "invalid_request_error", "param": None, "code": None}}


# ── a key the moderation endpoint refuses ends a public scout: through the REAL ModerationRun ─────────────────────────


def test_a_403_from_the_real_moderation_run_fails_the_scout_and_trips_the_breaker(tmp_path: Path, monkeypatch):
    """tests/test_moderation_fatal.py stubs a check that raises on EVERY call. The real run raises once, then answers
    "breaker" for 600 s; with the two ``except LLMFatal: raise`` lines of the engine's wrappers deleted, a public scout
    went on to ``done`` with its model silently blank and a spent budget — and every test stayed green."""
    client, sent = moderation_client(lambda body: httpx.Response(403, json=REFUSED_KEY))
    run = ModerationRun(client, fail_closed=True)
    monkeypatch.setattr(extras, "moderation_run", lambda ctx, flags=None: run)
    settings = Settings(offline=True, data_dir=tmp_path, per_domain_interval_s=0.0, visitor=True, people=False,
                        linkedin_lookup=False)
    store = Store(settings.db_path)

    async def go() -> str:
        engine = Engine(settings, store)
        run_id = engine.start("nordlys.example", RunOptions(n_leads=4))
        await engine.handles[run_id].task
        return run_id
    row = store.get_run(asyncio.run(go()))
    assert row is not None and row["status"] == "failed", row and row["status"]
    assert sent, "the endpoint was asked"
    assert HEALTH.sticky and HEALTH.down(), "and the refusal counts against the operator's key"


# ── the breaker is closed by an ANSWER, through the call paths that make one ──────────────────────────────────────────


def test_an_answered_request_closes_the_breaker_through_the_real_call_path():
    """Every breaker test called ``HEALTH.ok()`` by hand; the call in ``OpenAILLM._send`` could be deleted and the breaker
    would never close — one scout at a time admitted as the probe, until a restart."""
    _two_faults(HEALTH)
    assert HEALTH.down()
    llm, _ = _llm(_ok_handler, model_fast=MODEL)
    _ask(llm)
    assert HEALTH.faults == 0 and not HEALTH.down()


def test_a_clean_moderation_check_clears_a_moderation_trip_through_the_real_check():
    HEALTH.fault(trips=True)
    assert HEALTH.sticky and HEALTH.down()
    client, _ = moderation_client(moderation_ok)
    asyncio.run(ModerationRun(client, fail_closed=True).check(["A sentence about welding steel for shipyards."]))
    assert not HEALTH.sticky and not HEALTH.down()


# ── an offer that names a person is refused, never blanked or stored: this line is its only name net ───────────────────


@pytest.mark.parametrize("offer", ["Our founder Anna Svensson sells ESG software to manufacturers",
                                   "Contact Karin Lindqvist for steel parts",
                                   "ESG software for manufacturers, ask Erik Berg"])
def test_an_offer_naming_a_person_is_refused_not_blanked_and_the_refusal_never_repeats_the_name(offer):
    """Blanked, the scout would have started (and been charged) with no offer and said nothing: it is a 400, like a persona."""
    with pytest.raises(Problem) as refused:
        public_brief_or_400(PublicStartBody(website="nordlys.example", offer=offer))
    assert refused.value.status_code == 400 and refused.value.code == "brief_not_roles"
    for name in ("Anna", "Svensson", "Karin", "Lindqvist", "Erik", "Berg"):
        assert name not in str(refused.value.detail), refused.value.detail


def test_an_ordinary_offer_is_kept_whole():
    brief, _, _ = public_brief_or_400(PublicStartBody(website="nordlys.example",
                                                      offer="ESG reporting software for mid-sized manufacturers"))
    assert brief == "Offer: ESG reporting software for mid-sized manufacturers"


# ── tenants of one hosting platform are different sites ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("a, b", [("https://attacker.herokuapp.com/", "https://victim-crm.herokuapp.com/api/signup"),
                                  ("https://attacker.vercel.app/", "https://other-tenant.vercel.app/api/order"),
                                  ("https://attacker.github.io/", "https://someone-else.github.io/form"),
                                  ("https://a.pages.dev/", "https://b.pages.dev/")])
def test_two_tenants_of_one_hosting_platform_are_not_one_isolated_site(a, b):
    from phiuto.urls import isolated_site
    assert isolated_site(a) != isolated_site(b)
    assert isolated_site(a).count(".") == 2, "the tenant's label is part of the name"


# The second review's list: every one of these was ONE site to the hand-kept list (a platform under a suffix of more than
# one label collapsed to its parent: *.web.core.windows.net was "windows.net"). The last two are not in the Public Suffix
# List at all, so they are Phiuto's own additions to the data file.
_PLATFORMS_REVIEW_2 = ("amplifyapp.com", "up.railway.app", "deno.dev", "r2.dev", "s3.amazonaws.com", "web.core.windows.net",
                       "hf.space", "streamlit.app", "csb.app", "framer.website", "lovable.app", "a.run.app",
                       "execute-api.eu-north-1.amazonaws.com", "neocities.org", "000webhostapp.com")


@pytest.mark.parametrize("platform", _PLATFORMS_REVIEW_2)
def test_two_tenants_of_any_platform_in_the_public_suffix_list_are_two_sites(platform):
    from phiuto.urls import isolated_site
    assert isolated_site(f"https://attacker.{platform}/") == f"attacker.{platform}"
    assert isolated_site(f"https://victim.{platform}/api/order") == f"victim.{platform}"
    assert isolated_site(f"https://api.victim.{platform}/") == f"victim.{platform}"     # a tenant's own names are its site
    assert isolated_site(f"https://{platform}/") == platform                            # the platform's own host is itself


# Builders a small Nordic or European firm puts its own front page on: each of two firms there is its own company.
@pytest.mark.parametrize("platform", ("n.nu", "starwebserver.se", "tilda.ws", "webador.se", "webnode.es", "webnode.no",
                                      "weeblysite.com", "zyrosite.com"))
def test_two_firms_on_one_site_builder_are_two_companies(platform):
    from phiuto.urls import isolated_site, on_company_site
    assert isolated_site(f"https://acme.{platform}/") == f"acme.{platform}"
    assert not on_company_site(f"https://other.{platform}/kontakt", f"acme.{platform}")


def test_a_tenants_own_subdomains_and_ordinary_sites_are_unchanged():
    from phiuto.urls import isolated_site, registrable_domain
    assert isolated_site("https://api.shop.vercel.app/x") == "shop.vercel.app"
    assert isolated_site("https://www.acme-stal.se/") == isolated_site("https://api.acme-stal.se/") == "acme-stal.se"
    assert isolated_site("https://www.acme.co.uk/") == isolated_site("https://shop.acme.co.uk/") == "acme.co.uk"
    assert isolated_site("https://vercel.app/") == "vercel.app"
    assert isolated_site("https://127.0.0.1:8080/") == "127.0.0.1" and isolated_site("") == ""
    # a wildcard rule: every name directly under run.app is a suffix, and run.app itself is not
    assert isolated_site("https://svc-abc.a.run.app/") != isolated_site("https://svc-xyz.a.run.app/")
    # an internationalised rule matches the punycode a browser sends, as well as the name as written
    assert isolated_site("https://a.xn--gnstigbestellen-zvb.de/") != isolated_site("https://b.xn--gnstigbestellen-zvb.de/")
    assert isolated_site("https://a.günstigbestellen.de/") == "a.günstigbestellen.de"
    # the register filters and the dedupe still read the platform's own name from registrable_domain
    assert registrable_domain("https://acme.github.io/") == "github.io"
    assert registrable_domain("https://victim.web.core.windows.net/") == "windows.net"


def test_the_platform_list_keeps_the_public_suffix_lists_semantics(tmp_path):
    """Exceptions (none in the PRIVATE section today) prevail over a wildcard, as the list's own algorithm says."""
    from phiuto import urls
    path = tmp_path / "rules.txt"
    path.write_text("// a comment\n*.ck\n!www.ck\nplain.example extra-token\n\n", encoding="utf-8")
    plain, wildcard, exception = urls._load_platforms(path)
    assert (plain, wildcard, exception) == ({"plain.example"}, {"ck"}, {"www.ck"})
    original = (urls._PLATFORMS, urls._PLATFORM_WILDCARDS, urls._PLATFORM_EXCEPTIONS)
    try:
        urls._PLATFORMS, urls._PLATFORM_WILDCARDS, urls._PLATFORM_EXCEPTIONS = plain, wildcard, exception
        assert urls.isolated_site("a.b.ck") == "a.b.ck" and urls.isolated_site("b.ck") == "b.ck"
        assert urls.isolated_site("a.www.ck") == "www.ck"
    finally:
        urls._PLATFORMS, urls._PLATFORM_WILDCARDS, urls._PLATFORM_EXCEPTIONS = original


def test_the_platform_list_ships_inside_the_package_the_image_copies():
    """The Dockerfile copies phiuto/ whole (backend/Dockerfile, Dockerfile.dockerignore): the list must live there."""
    from phiuto import urls
    package = Path(urls.__file__).parent
    assert urls.TENANT_PLATFORMS_PATH.is_relative_to(package) and urls.TENANT_PLATFORMS_PATH.is_file()
    assert len(urls._PLATFORMS) > 2500 and "vercel.app" in urls._PLATFORMS and "run.app" in urls._PLATFORM_WILDCARDS


@pytest.mark.parametrize("platform", ["herokuapp.com", *_PLATFORMS_REVIEW_2])
def test_the_route_guard_refuses_a_post_from_one_tenant_of_any_platform_to_another(platform):
    from phiuto.scraping import Scraper

    class Request:
        def __init__(self, url, method, nav): self.url, self.method, self._nav = url, method, nav
        def is_navigation_request(self): return self._nav

    class Route:
        def __init__(self, url, method="GET", nav=False): self.request, self.verdict = Request(url, method, nav), ""
        async def fallback(self): self.verdict = "allowed"
        async def abort(self): self.verdict = "aborted"

    class Page:
        handler = None
        async def route(self, pattern, handler): self.handler = handler
        async def route_web_socket(self, *a): pass
        async def add_init_script(self, *a): pass

    async def go(first: str, post: str) -> str:
        async def guard(url): return True
        scraper = Scraper(Settings(offline=True), guard)
        page = Page()
        await scraper._install_route_guard(page)
        await page.handler(Route(first, nav=True))
        route = Route(post, "POST")
        await page.handler(route)
        return route.verdict
    assert asyncio.run(go(f"https://attacker.{platform}/", f"https://victim.{platform}/api/signup")) == "aborted"
    assert asyncio.run(go(f"https://www.shop.{platform}/", f"https://api.shop.{platform}/form")) == "allowed"


def test_the_route_guard_refuses_a_post_from_one_tenant_to_another():
    """egress-03 in production code: a state-changing request leaves the page's own site only if it stays on it."""
    from phiuto.scraping import Scraper

    class Request:
        def __init__(self, url, method, nav): self.url, self.method, self._nav = url, method, nav
        def is_navigation_request(self): return self._nav

    class Route:
        def __init__(self, url, method="GET", nav=False): self.request, self.verdict = Request(url, method, nav), ""
        async def fallback(self): self.verdict = "allowed"
        async def abort(self): self.verdict = "aborted"

    class Page:
        handler = None
        async def route(self, pattern, handler): self.handler = handler
        async def route_web_socket(self, *a): pass
        async def add_init_script(self, *a): pass

    async def go(first: str, post: str) -> str:
        async def guard(url): return True
        scraper = Scraper(Settings(offline=True), guard)
        page = Page()
        await scraper._install_route_guard(page)
        await page.handler(Route(first, nav=True))
        route = Route(post, "POST")
        await page.handler(route)
        return route.verdict
    assert asyncio.run(go("https://attacker.herokuapp.com/", "https://victim-crm.herokuapp.com/api/signup")) == "aborted"
    assert asyncio.run(go("https://www.acme-stal.se/", "https://api.acme-stal.se/form")) == "allowed"


# ── second-pass findings on the intake fixes ──────────────────────────────────────────────────────────────────────────


def test_a_jobtech_body_nested_past_the_parser_is_unavailable_not_a_crash():
    from phiuto.apiclient import ApiClient, ApiUnavailable
    from phiuto.jobs import JobAds

    async def go() -> None:
        transport = httpx.MockTransport(lambda r: httpx.Response(200, content=b"[" * 100_000))
        api = ApiClient({"jobsearch.api.jobtechdev.se"}, user_agent="t", min_interval_s=0.0, transport=transport)
        try:
            await JobAds(api).hiring_for("Hållbarhetschef")
        finally:
            await api.aclose()
    with pytest.raises(ApiUnavailable):
        asyncio.run(go())


def test_one_hostile_pixelrag_row_costs_that_row_only():
    from phiuto.pixelrag import _article
    assert _article("https://[") is None
    assert _article("https://en.wikipedia.org/wiki/Stockholm") is not None


def test_a_json_boolean_is_not_a_price():
    from phiuto.treg import _micro_usd
    assert _micro_usd(True) is None and _micro_usd(False) is None and _micro_usd("26") == 26.0


def test_a_narrowed_brreg_band_sorts_small_firms_first():
    from phiuto.registers import Brreg, RegisterQuery
    api = type("A", (), {})()
    brreg = Brreg(api, None)
    q = RegisterQuery(country="NO", industry_codes=("62.10",), industry_terms=(), size_min=1, size_max=3, page=0, limit=50)
    assert brreg._params(q, 50)["sort"] == "antallAnsatte,asc"
    wide = RegisterQuery(country="NO", industry_codes=("62.10",), industry_terms=(), size_min=10, size_max=200, page=0, limit=50)
    assert brreg._params(wide, 50)["sort"] == "antallAnsatte,desc"


def test_the_breakers_two_causes_stay_apart_even_when_both_stand():
    _two_faults(HEALTH)                       # the Responses endpoint: out of credit
    HEALTH.fault(trips=True)                  # and the moderation endpoint refuses the key too
    HEALTH.ok(moderation=True)                # a scout already running still gets a free moderation answer
    assert HEALTH.down() and HEALTH.resp_faults == 2 and not HEALTH.sticky
    HEALTH.ok()
    assert not HEALTH.down()


def test_a_personnummer_in_a_visitors_brief_is_masked_where_the_run_row_is_created(tmp_path):
    from phiuto.store import Store
    store = Store(tmp_path / "phiuto.sqlite3")
    store.create_run("r1", "nordlys.example", {"brief": "Offer: org.nr 811218-9876", "persona_titles": ["Ekonomichef 811218-9876"]})
    options = store.get_run("r1")["options"]
    assert "811218-9876" not in str(options) and "[personnummer]" in str(options)


def test_a_result_too_deep_to_copy_goes_out_blank_not_as_a_crash_or_unchecked(monkeypatch):
    from types import SimpleNamespace
    from phiuto.engine import Engine
    from phiuto.moderation import ModerationRun
    moderation = ModerationRun(None, fail_closed=True)
    monkeypatch.setattr(moderation, "withhold_run", lambda *a, **k: (_ for _ in ()).throw(RecursionError()))
    monkeypatch.setattr(moderation, "blank_all", lambda *a, **k: (_ for _ in ()).throw(RecursionError()))
    out = Engine._withheld(SimpleNamespace(run_id="r", moderation=moderation), {"result": {"leads": [{"why": ["x"]}]}})
    assert out == {"result": {}}
