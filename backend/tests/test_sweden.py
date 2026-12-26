"""Sweden first (docs/adr/0012): the bulk-file register, the open job-ads API, website resolution by
organisation number, and LinkedIn read from search results — never fetched.

The bulk file's layout (35 tab-separated columns, Windows-1252, the code values) and the job-ads
response shape are the live ones of 2026-09-21; every value in these fixtures is invented.
"""

from __future__ import annotations

import asyncio
import io
import json
import sqlite3
import zipfile
from pathlib import Path

import httpx
import pytest

from phiuto.apiclient import ApiClient, ApiUnavailable
from phiuto.discover import Sources, domain_guesses
from phiuto.htmltext import normalise
from phiuto.jobs import JOBTECH_HOST, JobAd, JobAds
from phiuto.llm import SearchHit
from phiuto.registers import RegisterQuery
from phiuto.registers_se import DB_NAME, SCB_BULK_URL, SwedenRegister, _Capped, build_index, download, sync
from phiuto.research import profile_from_hits
from phiuto.signals import role_terms
from phiuto.websearch import RunSearch, Searxng, WebResult
from tests.conftest import canary_key
from tests.test_discover import PLAN, FakeSearch, _signals_answer, run_ladder  # noqa: F401  (run_ladder is a fixture)

HEADER = ["ForAndrTyp", "COAdress", "Foretagsnamn", "FtgStat", "Gatuadress", "JEStat", "JurForm", "Namn", "Ng1", "Ng2",
          "Ng3", "Ng4", "Ng5", "PeOrgNr", "PostNr", "PostOrt", "RegDatKtid", "Reklamsparrtyp"] + [f"m{i}" for i in range(16)] + [""]


def _row(pe_org_nr: str, name: str, *, jur="49", ftg="1", je="1", ng=("25530",), opt="1", town="FIXTUREBY", reg="19900101",
         co="", street="Testgatan 1") -> str:
    ngs = list(ng) + [""] * (5 - len(ng))
    cells = ["1", co, "", ftg, street, je, jur, name, *ngs, pe_org_nr, "12345", town, reg, opt] + [""] * 17
    return "\t".join(cells)


def _bulk_zip(path: Path, rows: list[str], header: list[str] = HEADER) -> Path:
    body = "\r\n".join(["\t".join(header), *rows]) + "\r\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("scb_bulkfil_JE_fixture.txt", body.encode("cp1252"))
    return path


ROWS = [
    _row("165561234567", "Hallsta Verkstad AB", reg="19720101"),
    _row("165566789011", "Dalarna Mekan AB", reg="20050301", ng=("46690", "25530")),          # machining is SECONDARY here
    _row("165562345677", "Östgöta Gjuteri AB", reg="19850101", co="c/o Greta Påhittad-Privatperson"),
    _row("165568901234", "Värmland Stål AB", reg="19600101", ng=("24100",)),                  # another industry
    _row("197001011234", "Sven Enskild-Firmasson", jur="10", je="2"),                         # a sole trader IS a person
    _row("165560000001", "Reklamspärrat AB", opt="2"),                                        # opted out of advertising
    _row("165560000002", "Vilande AB", ftg="9"),                                              # not trading
    _row("165560000003", "Avregistrerat AB", je="9"),
]


@pytest.fixture
def index(tmp_path: Path) -> Path:
    build_index(_bulk_zip(tmp_path / "bulk.zip", ROWS), tmp_path / DB_NAME)
    return tmp_path


# ── the bulk file ────────────────────────────────────────────────────────────


def test_the_index_never_holds_a_person_an_opt_out_or_an_address_line(tmp_path: Path):
    report = build_index(_bulk_zip(tmp_path / "bulk.zip", ROWS), tmp_path / DB_NAME)
    assert (report.rows_read, report.kept, report.people_skipped, report.opted_out_skipped) == (8, 4, 1, 1)
    con = sqlite3.connect(tmp_path / DB_NAME)
    assert [r[0] for r in con.execute("SELECT name FROM company ORDER BY name")] == [
        "Dalarna Mekan AB", "Hallsta Verkstad AB", "Värmland Stål AB", "Östgöta Gjuteri AB"]          # åäö survive cp1252
    assert con.execute("SELECT orgnr, city, registered FROM company WHERE name LIKE 'Hallsta%'").fetchone() == (
        "556123-4567", "Fixtureby", "19720101")
    con.close()
    # the personal-data boundary, checked against the file's bytes — not against what a query happens to return
    raw = (tmp_path / DB_NAME).read_bytes()
    for never in ("Enskild-Firmasson", "197001011234", "Greta", "Privatperson", "Testgatan", "Reklamspärrat".encode("utf-8").decode("utf-8")):
        assert never.encode("utf-8") not in raw, never


def test_a_changed_layout_is_unavailable_and_leaves_the_old_index_alone(index: Path, tmp_path: Path):
    before = (index / DB_NAME).read_bytes()
    broken = _bulk_zip(tmp_path / "broken.zip", ROWS, header=[c if c != "Reklamsparrtyp" else "Reklam" for c in HEADER])
    with pytest.raises(ApiUnavailable, match="Reklamsparrtyp"):
        build_index(broken, index / DB_NAME)          # without that column an opt-out could not be honoured: refuse
    assert (index / DB_NAME).read_bytes() == before


@pytest.mark.parametrize("rows", [ROWS[:1], [], [ROWS[0].replace("25530", "25.530")]],
                         ids=["a cut file", "an empty one", "codes respelled"])
def test_a_file_that_would_lose_most_of_the_index_leaves_it_in_place_and_says_how_to_force_it(index: Path, tmp_path: Path, rows):
    before = (index / DB_NAME).read_bytes()
    with pytest.raises(ApiUnavailable, match="delete"):
        build_index(_bulk_zip(tmp_path / "cut.zip", rows), index / DB_NAME)
    assert (index / DB_NAME).read_bytes() == before and not list(index.glob("*.building"))
    assert build_index(_bulk_zip(tmp_path / "half.zip", ROWS[:2]), index / DB_NAME).kept == 2        # half is not "most"


def test_a_first_sync_that_keeps_nothing_writes_no_index(tmp_path: Path):
    with pytest.raises(ApiUnavailable, match="no index was written"):
        build_index(_bulk_zip(tmp_path / "empty.zip", []), tmp_path / DB_NAME)
    assert not list(tmp_path.glob("*.sqlite*")) and not list(tmp_path.glob("*.building"))


def test_an_archive_that_inflates_without_end_is_refused_and_leaves_no_partial_index(index: Path, tmp_path: Path, monkeypatch):
    """The data directory is shared with the application in a hosted deployment: the DOWNLOAD cap bounds
    the zip, so something else has to bound what comes out of it — and a failed build must not leave a
    half-written file on that volume."""
    before = (index / DB_NAME).read_bytes()
    big = _bulk_zip(tmp_path / "big.zip", ROWS + [_row(f"16556{i:07d}", f"Fyllnad {i} AB") for i in range(400)])

    monkeypatch.setattr("phiuto.registers_se._MAX_INFLATED", 10**9)
    assert build_index(big, tmp_path / "ok.sqlite3").kept == 404                  # the cap is headroom, not a limit on real files

    monkeypatch.setattr("phiuto.registers_se._MAX_INFLATED", 2_000)                # the declared size already exceeds it
    with pytest.raises(ApiUnavailable, match="declares"):
        build_index(big, index / DB_NAME)

    # …and a declared size is a claim, not a fact: the stream is counted as it is read
    assert _Capped(io.BytesIO(b"abc"), 64).readall() == b"abc"
    with pytest.raises(ApiUnavailable, match="inflated past"):
        _Capped(io.BytesIO(b"x" * 100), 64).readall()
    # build_index really reads THROUGH that cap: hand it a small one while the declared-size check passes
    monkeypatch.setattr("phiuto.registers_se._MAX_INFLATED", 10**9)
    monkeypatch.setattr("phiuto.registers_se._Capped", lambda inner, _limit: _Capped(inner, 3_000))
    with pytest.raises(ApiUnavailable, match="inflated past"):
        build_index(big, index / DB_NAME)
    assert (index / DB_NAME).read_bytes() == before and not (index / DB_NAME).with_suffix(".building").exists()


def test_a_deployment_can_identify_itself_under_its_own_name(tmp_path: Path, monkeypatch):
    from phiuto.config import get_settings
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHIUTO_USER_AGENT", "PhiutoBot/1.0 (+https://phiuto.example/bot; respects robots.txt)")
    monkeypatch.setenv("PHIUTO_CONTACT", "https://phiuto.example/bot")
    s = get_settings()
    assert s.user_agent.startswith("PhiutoBot/1.0") and "Demo" not in s.user_agent
    assert s.open_data_user_agent == "PhiutoBot/1.0 (open-data client; https://phiuto.example/bot)"


def test_the_sync_still_names_itself_where_a_hosted_configuration_cannot_be_read(tmp_path: Path, monkeypatch):
    """The register-sync sidecar shares the hosted server's settings file, so it sees PHIUTO_MODE=hosted
    — but not the server's secrets: deploy/register-sync.py strips PHIUTO_SECRET from the child, and
    should, because a cron job that downloads one public file has no use for the session key. The hosted
    branch of load_hosting can therefore never validate there, and a sync that only wants a name for its
    User-Agent must not die of it. It degrades to the honest Settings string instead."""
    from phiuto.config import get_settings
    from phiuto.registers_se import sync_user_agent

    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHIUTO_MODE", "hosted")       # …with no PHIUTO_PUBLIC_URL and no PHIUTO_SECRET
    for name in ("PHIUTO_PUBLIC_URL", "PHIUTO_SECRET", "PHIUTO_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    assert sync_user_agent() == get_settings().open_data_user_agent

    # a fully configured hosted deployment still identifies itself under the product's name, never the demo's
    monkeypatch.setenv("PHIUTO_PUBLIC_URL", "https://app.phiuto.example")
    monkeypatch.setenv("PHIUTO_SECRET", "dummy-" + "x" * 40)
    monkeypatch.setenv("PHIUTO_TERMS_URL", "https://phiuto.example/terms")
    monkeypatch.setenv("PHIUTO_PRIVACY_URL", "https://phiuto.example/privacy")
    monkeypatch.setenv("PHIUTO_CONTACT", "https://phiuto.example/bot")
    monkeypatch.setenv("OPENAI_API_KEY", canary_key())      # hosted mode now requires the operator's key (docs/adr/0013)
    monkeypatch.setenv("PHIUTO_CHROMIUM_SANDBOX", "1")      # ... and says how Chromium runs (B1c REVISION 6)
    assert sync_user_agent().startswith("Phiuto/") and "Demo" not in sync_user_agent()


def test_sync_downloads_one_fixed_url_and_never_keeps_the_raw_file(tmp_path: Path, monkeypatch):
    seen: list[str] = []

    def fake_download(zip_path: Path, *, user_agent: str, transport=None) -> None:
        seen.append(user_agent)
        _bulk_zip(zip_path, ROWS)

    monkeypatch.setattr("phiuto.registers_se.download", fake_download)
    assert sync(tmp_path, user_agent="PhiutoTest/0").kept == 4
    assert not (tmp_path / "scb_bulkfil.zip").exists() and (tmp_path / DB_NAME).is_file()      # every sole trader was in it

    def redirecting(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == SCB_BULK_URL
        return httpx.Response(302, headers={"location": "http://169.254.169.254/"})

    with pytest.raises(ApiUnavailable, match="HTTP 302"):
        download(tmp_path / "x.zip", user_agent="PhiutoTest/0", transport=httpx.MockTransport(redirecting))


def test_the_bulk_download_never_reads_a_proxy_from_the_environment(tmp_path: Path, monkeypatch):
    """httpx trusts the environment by default, so an ``HTTPS_PROXY`` left in a hosted deployment would
    route this download — one fixed URL on one fixed host — through whatever endpoint it names, TLS
    terminated there. ``hosting.load_hosting`` refuses those variables, but an enumeration of names
    cannot be proven complete (it missed every mixed-case spelling), so this client does not read them."""
    monkeypatch.setenv("HTTPS_PROXY", "http://intercept.phiuto.example:8080")
    monkeypatch.setenv("ALL_PROXY", "http://intercept.phiuto.example:8080")
    asked: list[dict] = []
    real = httpx.Client

    def spy(**kwargs):
        asked.append(kwargs)
        return real(**kwargs)

    monkeypatch.setattr(httpx, "Client", spy)
    download(tmp_path / "x.zip", user_agent="PhiutoTest/0",
             transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"")))
    assert asked and asked[0].get("trust_env") is False
    # and that really is what keeps a proxy off the live path, where there is no test transport
    with real(**{**asked[0], "transport": None}) as live:
        assert not live._mounts, "a proxy transport was mounted from the environment"


def test_the_register_counts_by_class_and_puts_hiring_and_main_activity_first(index: Path):
    reg = SwedenRegister(index)
    q = RegisterQuery(country="SE", industry_codes=("25.53",), limit=10)
    assert asyncio.run(reg.count(q)) == 3
    assert asyncio.run(reg.count(RegisterQuery(country="SE", industry_codes=("25.62",)))) == 0      # the pre-2025 code
    # main activity before secondary, then the longest established
    assert [h.name for h in asyncio.run(reg.enumerate(q)).hits] == ["Hallsta Verkstad AB", "Östgöta Gjuteri AB", "Dalarna Mekan AB"]
    reg.prefer = {"556678-9011"}                                                                   # Dalarna has a live ad
    page = asyncio.run(reg.enumerate(q))
    assert page.hits[0].name == "Dalarna Mekan AB" and page.hits[0].note.startswith("Hiring for your buyer")
    # what the file says of a row is a note: it names no industry, and the index holds no class names to give instead
    assert [(h.sector, "SNI 2025 class match (file of " in h.note) for h in page.hits] == [("", True)] * 3
    assert (page.total, page.hits[0].website, page.hits[0].employees, page.hits[0].country) == (3, "", None, "SE")
    assert [h.name for h in asyncio.run(reg.enumerate(RegisterQuery(country="SE", industry_codes=("25.53",), limit=2, page=1))).hits] == [
        "Östgöta Gjuteri AB"]


def test_a_per_workspace_data_dir_does_not_move_or_multiply_the_shared_register(tmp_path: Path, monkeypatch):
    """The hosted product builds each run's Settings with dataclasses.replace(base, data_dir=<workspace>).
    The register index is not tenant data and is 100 MB: every workspace must read the ONE shared copy."""
    import dataclasses

    from phiuto.config import get_settings
    from phiuto.discover import make_sources

    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path / "base"))
    monkeypatch.delenv("PHIUTO_REGISTER_DIR", raising=False)
    monkeypatch.delenv("PHIUTO_OFFLINE", raising=False)
    base = get_settings()
    workspace = dataclasses.replace(base, data_dir=tmp_path / "base" / "ws" / "tenant-1")
    assert workspace.registers_path == base.registers_path == tmp_path / "base"
    sources = make_sources(workspace, None)
    assert sources.registers[0].db_path == tmp_path / "base" / DB_NAME
    asyncio.run(sources.aclose())

    monkeypatch.setenv("PHIUTO_REGISTER_DIR", str(tmp_path / "shared"))
    assert get_settings().registers_path == tmp_path / "shared"
    # a Settings built by hand (tests, the offline fixture run) still works: it falls back to data_dir
    from phiuto.config import Settings
    assert Settings(data_dir=tmp_path).registers_path == tmp_path


def test_an_unsynced_server_says_which_command_to_run(tmp_path: Path):
    with pytest.raises(ApiUnavailable, match=r"python -m phiuto\.registers_se"):
        asyncio.run(SwedenRegister(tmp_path).count(RegisterQuery(country="SE", industry_codes=("25.53",))))


# ── job ads ──────────────────────────────────────────────────────────────────


def _ad(orgnr: str | None, headline: str, *, removed: bool = False, occupation: str = "Hållbarhetschef") -> dict:
    return {"headline": headline, "publication_date": "2026-09-01T09:00:00", "removed": removed,
            "webpage_url": "https://arbetsformedlingen.se/platsbanken/annonser/1", "occupation": {"label": occupation},
            "employer": {"name": "Hallsta Verkstad AB", "organization_number": orgnr, "email": "rekrytering@hallsta-verkstad.example"},
            "application_contacts": [{"name": "Rut Rekryterare-Påhittad", "email": "rut@hallsta-verkstad.example"}],
            "description": {"text": "Kontakta Rut Rekryterare-Påhittad på 070-000 00 00"}}


def test_job_ads_are_keyed_on_the_organisation_number_and_never_read_a_recruiter():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"total": {"value": 3}, "hits": [
            _ad("5561234567", "Hållbarhetscontroller till Hallsta"), _ad(None, "Privatperson söker barnvakt"),
            _ad("5561234567", "Borttagen annons", removed=True)]})

    api = ApiClient({JOBTECH_HOST}, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(handler))
    ads = asyncio.run(JobAds(api).for_employer("556123-4567", about="Hållbarhetschef"))
    assert dict(seen[0].url.params) == {"employer": "5561234567", "limit": "25", "q": "Hållbarhetschef"}
    assert ads == [JobAd(headline="Hållbarhetscontroller till Hallsta", occupation="Hållbarhetschef", employer="Hallsta Verkstad AB",
                         orgnr="556123-4567", published="2026-09-01", url="https://arbetsformedlingen.se/platsbanken/annonser/1")]
    assert "Rut" not in repr(ads) and "rekrytering@" not in repr(ads)
    # what the engine matches an ad with (signals._job_ad_signal): the persona's terms over the headline and occupation
    ad_text = normalise(f"{ads[0].headline} {ads[0].occupation}")
    assert any(t.search(ad_text) for t in role_terms(["Hållbarhetschef"], "Sustainability"))
    assert not any(t.search(ad_text) for t in role_terms(["Ekonomichef"], "Finance"))
    assert asyncio.run(JobAds(api).for_employer("912345678")) == [] and len(seen) == 1      # a Norwegian number: never sent

    reshaped = ApiClient({JOBTECH_HOST}, user_agent="x", min_interval_s=0.0,
                         transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"hits": ["renamed"]})))
    with pytest.raises(ApiUnavailable, match="expected shape"):
        asyncio.run(JobAds(reshaped).hiring_for("hållbarhetschef"))


# ── resolving a website, and LinkedIn ────────────────────────────────────────


def test_domain_guesses_are_candidates_in_the_countrys_tld():
    assert domain_guesses("Hallsta Verkstad AB", "SE") == ["hallstaverkstad.se", "hallsta-verkstad.se", "hallsta.se", "hallstaverkstad.com"]
    assert domain_guesses("Östgöta Gjuteri Aktiebolag", "SE")[0] == "ostgotagjuteri.se"
    assert domain_guesses("AB", "SE") == [] and domain_guesses("Koodipaja Oy", "FI")[0] == "koodipaja.fi"


def test_a_profile_link_needs_the_name_and_the_employer_in_the_search_result_itself():
    good = SearchHit(url="https://se.linkedin.com/in/karin-lindqvist-1a2b?trk=x", cited=False,
                     title="Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn")
    namesake = SearchHit(url="https://www.linkedin.com/in/karin-lindqvist-9z", title="Karin Lindqvist-Testperson – Rektor – Annan Skola | LinkedIn")
    slug_only = SearchHit(url="https://www.linkedin.com/in/karin-lindqvist-testperson-hallsta", title="")
    company_page = SearchHit(url="https://www.linkedin.com/company/hallsta-verkstad", title="Hallsta Verkstad AB – Karin Lindqvist-Testperson")
    press = SearchHit(url="https://branschnytt.example/x", title="Karin Lindqvist-Testperson, Hallsta Verkstad AB")

    assert profile_from_hits([namesake, slug_only, company_page, press], "Karin Lindqvist-Testperson", "Hallsta Verkstad AB") is None
    ev = profile_from_hits([namesake, good], "Karin Lindqvist-Testperson", "Hallsta Verkstad AB")
    assert ev.url == "https://se.linkedin.com/in/karin-lindqvist-1a2b"                         # tracking stripped
    assert (ev.grounded, ev.source_kind, ev.independence_group) == (False, "search_hit", "linkedin.com")


def test_the_search_client_keeps_profile_results_only_when_asked_and_only_linkedin():
    body = {"results": [{"url": "https://www.linkedin.com/in/x", "title": "X"}, {"url": "https://www.facebook.com/x", "title": "X"},
                        {"url": "https://hallsta-verkstad.example/", "title": "Hallsta"}]}
    sx = Searxng("http://searxng.internal:8080", user_agent="t", min_interval_s=0.0,
                 transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    assert [r.domain for r in asyncio.run(sx.search("q"))] == ["hallsta-verkstad.example"]
    assert [r.domain for r in asyncio.run(sx.search("q", keep_profiles=True))] == ["linkedin.com", "hallsta-verkstad.example"]


# ── end to end ───────────────────────────────────────────────────────────────


class FakeJobs:
    def __init__(self) -> None:
        self.asked: list[str] = []

    async def hiring_for(self, title: str, limit: int = 100) -> list[JobAd]:
        self.asked.append(title)
        return [JobAd("Hållbarhetschef", "Hållbarhetschef", "Dalarna Mekan AB", "556678-9011", "2026-09-10", "https://arbetsformedlingen.se/platsbanken/annonser/2")]

    async def for_employer(self, orgnr: str, about: str = "", limit: int = 25) -> list[JobAd]:
        if orgnr != "556123-4567":
            return []
        return [JobAd("Hållbarhetscontroller till Hallsta", "Hållbarhetschef", "Hallsta Verkstad AB", orgnr, "2026-09-01",
                      "https://arbetsformedlingen.se/platsbanken/annonser/1")]


def test_a_swedish_run_end_to_end_register_resolution_job_ads_and_a_profile_link(index: Path, run_ladder, monkeypatch):
    monkeypatch.setattr("phiuto.discover._COUNTRY_TLD", {"SE": "example"})       # the fixture web lives on .example
    serp = {'"Karin Lindqvist-Testperson"': [
        WebResult(url="https://se.linkedin.com/in/karin-lindqvist-testperson", snippet="Hallstahammar",
                  title="Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn")]}
    jobs = FakeJobs()
    sources = Sources(registers=[SwedenRegister(index)], web=RunSearch(FakeSearch(serp)), jobs=jobs)
    plan = {**PLAN, "industry_classes": [{"code": "25.53", "label": "Machining of metals"}, {"code": "25.62", "label": "pre-2025 code"}]}
    run, result, _llm = run_ladder(sources, {"plan.discovery": plan, "signals.extract": _signals_answer}, n_leads=4)
    leads = {l.company.name: l for l in result.leads}
    blob = json.dumps(run["result"], ensure_ascii=False)

    # the register had no websites: each was guessed from the name and believed only by its organisation number
    hallsta = leads["Hallsta Verkstad AB"]
    assert hallsta.company.origin == "register" and hallsta.company.domain == "hallsta-verkstad.example"
    assert "confirmed by the registration number" in hallsta.company.origin_note and hallsta.company.orgnr == "556123-4567"
    assert any("25.62" in e["message"] and "match no active company" in e["message"] for e in run["events"])
    assert jobs.asked and any("live job ad" in e["message"] for e in run["events"])            # hiring-first ordering
    # the file's note stays with the row's origin; the industry is what the company's own pages say, never the note
    assert "SNI 2025 class match (file of " in hallsta.company.origin_note
    assert not any(l.company.sector.startswith(("SNI", "Hiring")) for l in result.leads)
    assert next(c for c in hallsta.criteria if c.criterion_id == "C-geo").evidence[0].source_kind == "register"

    # a free, dated hiring signal from the job-ads API — this company's, by number
    ad = next(s for s in hallsta.signals if "Platsbanken" in s.summary)
    assert (ad.verified, ad.date, ad.evidence[0].source_kind) == (True, "2026-09-01", "job_post")

    # LinkedIn: the link came from a search result; the profile was never requested from anyone
    assert hallsta.person.profile_url == "https://se.linkedin.com/in/karin-lindqvist-testperson"
    assert hallsta.person.corroborated is True
    assert any("LinkedIn" in line and "never opened" in line for line in run["plan"]["personal_data"])
    # the ledger carries no person values: no profile address and no name — the LinkedIn LANE is named by its study's
    # and its searches' events (B4), a lane and never a value
    ledger = " ".join(json.dumps(e, ensure_ascii=False) for e in run["events"]).lower()
    assert "linkedin.com" not in ledger and "/in/" not in ledger and "lindqvist" not in ledger
    assert blob.count("linkedin.com") >= 1 and result.fetches >= 1


def test_the_profile_lookup_can_be_switched_off(index: Path, run_ladder, settings, monkeypatch):
    monkeypatch.setattr("phiuto.discover._COUNTRY_TLD", {"SE": "example"})
    settings.linkedin_lookup = False
    serp = {'"Karin Lindqvist-Testperson"': [WebResult(url="https://se.linkedin.com/in/karin-lindqvist-testperson",
                                                       title="Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn")],
            # the company-page lookup's own question: a profile beside the company's page, as a search returns them
            '"Hallsta Verkstad AB" linkedin': [
                WebResult(url="https://se.linkedin.com/in/karin-lindqvist-testperson",
                          title="Karin Lindqvist-Testperson – Hållbarhetschef – Hallsta Verkstad AB | LinkedIn"),
                WebResult(url="https://se.linkedin.com/company/hallsta-verkstad?trk=x", title="Hallsta Verkstad AB | LinkedIn")]}
    sources = Sources(registers=[SwedenRegister(index)], web=RunSearch(FakeSearch(serp)))
    plan = {**PLAN, "industry_classes": [{"code": "25.53", "label": "Machining of metals"}]}
    run, result, _llm = run_ladder(sources, {"plan.discovery": plan, "signals.extract": _signals_answer}, n_leads=4)
    # the company-page lookup is its own switch (Settings.linkedin_company_lookup, B5): it still asks and keeps company
    # pages only — on the lead's company (``profiles``) and in the study, the only places LinkedIn may appear
    leads = [{**lead, "company": {k: v for k, v in lead["company"].items() if k != "profiles"}}
             for lead in run["result"]["leads"]]
    beside = {name: value for name, value in run["result"].items() if name not in ("studies", "leads")}
    assert "linkedin" not in json.dumps([beside, leads]).lower() and "linkedin" not in json.dumps(run["plan"]).lower()
    assert [(item["title"], item["url"]) for item in run["result"]["studies"]["linkedin"]["top"]] == [
        ("Hallsta Verkstad AB | LinkedIn", "https://se.linkedin.com/company/hallsta-verkstad/")]
    assert "lindqvist" not in json.dumps(run["result"]["studies"]).lower()


def test_the_raw_bulk_file_is_created_readable_by_its_owner_only_and_replaces_a_leftover(tmp_path):
    """data-04: the download holds every sole trader's identity number; it must never exist with the process umask's mode."""
    import os as _os
    import httpx as _httpx
    from phiuto import registers_se as _registers_se

    old = _os.umask(0o022)
    try:
        target = tmp_path / "scb_bulkfil.zip"
        target.write_bytes(b"leftover of a killed process")
        transport = _httpx.MockTransport(lambda request: _httpx.Response(200, content=b"PK-new"))
        _registers_se.download(target, user_agent="phiuto-test", transport=transport)
        assert target.read_bytes() == b"PK-new"
        assert (target.stat().st_mode & 0o777) == 0o600
    finally:
        _os.umask(old)
