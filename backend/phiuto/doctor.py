"""``python -m phiuto doctor`` — what would go wrong on the first run, said before it does (docs/NEXT-STEPS-PLAN-2026-10-06.md,
B3; the 2026-10-06 audit's first-run risks). Read-only: it reads settings, looks at files and, with ``--online`` only, makes
one tiny call on the operator's own key. It never starts a run, never writes outside a probe it removes, and never prints a
key. In hosted and public mode it runs the server's own boot checks as ``serve`` does — in public mode those end, as every
start does, with one connection attempt to the cloud metadata address (the egress tripwire).

Each check answers ``ok`` (nothing to do), ``warn`` (the run works, worse than it could) or ``fail`` (the run cannot
work, or a public server would hand visitors an error). The exit status is 1 when any check failed.

The mode and every setting are read as the server reads them (``config.load_env``: the environment, then backend/.env):
a doctor that read the environment alone called a public server configured in backend/.env a local one, and passed what
``serve`` then refused (review 2026-10-06)."""

from __future__ import annotations

import asyncio
import shutil
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .config import Settings, SettingsError, get_settings, load_env
from .places_google import OPERATOR_NOTICE, key_usable
from .redact import looks_like_key, scrub

OK, WARN, FAIL = "ok", "warn", "fail"


@dataclass(frozen=True)
class Check:
    level: str
    name: str
    detail: str


def _key(settings: Settings) -> Check:
    if settings.offline:
        return Check(OK, "OpenAI key", "offline mode (PHIUTO_OFFLINE=1): no key and no network are used")
    if not settings.openai_api_key:
        return Check(FAIL, "OpenAI key", "OPENAI_API_KEY is not set. Put it on one plain line in backend/.env: "
                                         "OPENAI_API_KEY=sk-... (no quotes, no inline comment, no spaces around =)")
    # the shape keycheck.check_key refuses before any call: backend/.env keeps an inline comment or an unmatched quote
    # as part of the value, and "set" was reported for a key no request could use
    if not (looks_like_key(settings.openai_api_key) and settings.openai_api_key.isascii()):
        return Check(FAIL, "OpenAI key", "OPENAI_API_KEY is set but is not shaped like a key (not shown): it should start "
                                         "with sk- and hold no space, quote or comment. Put it on one plain line in "
                                         "backend/.env: OPENAI_API_KEY=sk-... (no quotes, no inline comment, no spaces around =)")
    return Check(OK, "OpenAI key", "set (not shown; use --online to check it works)")


def _mode() -> str:
    """The mode the server boots in: ``hosting.load_hosting`` reads it from ``load_env()``, backend/.env included."""
    return (load_env().get("PHIUTO_MODE", "") or "local").strip().lower()


def _boot(settings: Settings | None) -> list[Check]:
    """The server's own refuse-to-boot checks, run as ``serve`` runs them: ``hosting.load_hosting()``, then — given the
    settings — the self-test its startup makes before it listens (``server._crawler_headers_sendable``: a hosted server
    with a non-ASCII PHIUTO_CONTACT passed the doctor and was refused by ``serve``, review 2026-10-07). So the doctor never
    passes a configuration the server refuses for its settings: each refusal is a FAIL with its own text, which names
    variables and never their values (scrubbed all the same). The startup's other check, of the key, is a call to the
    provider: it is made here only with ``--online``. Local mode has none."""
    from .hosting import HostingConfigError, load_hosting  # noqa: PLC0415 — only the doctor needs it here
    try:
        hosting = load_hosting()
    except HostingConfigError as exc:
        head, *problems = str(exc).split("\n  - ")
        name = head.strip().rstrip(":") if problems else "Boot checks"
        return [Check(FAIL, name, scrub(problem)) for problem in problems or [head]]
    if not hosting.internet_facing or settings is None:
        return []           # no settings: the data directory's FAIL says why, and the server stops at the same place
    from .server import _crawler_headers_sendable  # noqa: PLC0415 — the startup's own check; importing builds no app
    try:
        _crawler_headers_sendable(settings, hosting)
    except RuntimeError as exc:
        name, _, detail = str(exc).partition(": ")
        return [Check(FAIL, name, scrub(detail))]
    return [Check(OK, "Boot checks", f"{hosting.mode} mode: the boot checks pass (the key check the server also makes at "
                                     "startup runs only with --online)")]


def _data_dir(settings: Settings) -> list[Check]:
    out: list[Check] = []
    data = settings.data_dir
    try:
        data = data.expanduser()           # RuntimeError for ~name/ when this machine has no user of that name
        data.mkdir(parents=True, exist_ok=True)
        probe = data / ".doctor-probe"
        probe.write_text("x")
        probe.unlink()
    except (OSError, RuntimeError) as exc:
        return [Check(FAIL, "Data directory", f"{data} is not writable ({type(exc).__name__})")]
    free_mb = shutil.disk_usage(data).free // (1 << 20)
    out.append(Check(OK if free_mb >= 1024 else WARN, "Data directory",
                     f"{data} is writable, {free_mb} MB free" + ("" if free_mb >= 1024 else " — a run and the register index need room")))
    db = settings.db_path
    if db.exists():
        try:
            con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)       # as_uri: a % or ? in the path is not a query
            try:
                verdict = con.execute("PRAGMA quick_check").fetchone()[0]
            finally:
                con.close()
            out.append(Check(OK if verdict == "ok" else FAIL, "Store integrity",
                             f"{db.name}: {verdict}" if verdict == "ok" else f"{db.name} reports damage ({str(verdict)[:80]}): restore a backup"))
        except sqlite3.Error as exc:
            out.append(Check(FAIL, "Store integrity", f"{db.name} cannot be read ({type(exc).__name__})"))
    else:
        out.append(Check(OK, "Store integrity", "no store yet: the first run creates it"))
    return out


def _register(settings: Settings) -> Check:
    from .registers_se import MAX_AGE_DAYS, STALE_AFTER_DAYS, SwedenRegister  # noqa: PLC0415 — only the doctor needs it here
    if settings.offline or not settings.registers:
        return Check(OK, "Swedish register", "not used (offline, or PHIUTO_REGISTERS=0)")
    index = SwedenRegister(settings.registers_path)
    if not index.synced:
        return Check(WARN, "Swedish register", "not synced: the free Swedish tier is off and the run buys paid search instead. "
                                               "Run: uv run python -m phiuto.registers_se (free, ~71 MB, about a minute)")
    age = index.age_days()
    if age is None:
        return Check(WARN, "Swedish register", "the index carries no readable build date: re-sync it")
    if age > MAX_AGE_DAYS:
        return Check(WARN, "Swedish register", f"{age} days old: the engine refuses an index past {MAX_AGE_DAYS} days and skips "
                                               "Sweden's free tier. Re-sync: uv run python -m phiuto.registers_se")
    if age > STALE_AFTER_DAYS:
        return Check(WARN, "Swedish register", f"{age} days old (weekly is the cadence): new companies and new advertising opt-outs are missed. "
                                               "Re-sync: uv run python -m phiuto.registers_se")
    return Check(OK, "Swedish register", f"{age} days old")


def _browser(settings: Settings, executable_path: Callable[[], str] | None = None) -> Check:
    if settings.offline or not settings.render:
        return Check(OK, "Browser (JavaScript rendering)", "not used (offline, or PHIUTO_RENDER=0)")
    try:
        path = (executable_path or (lambda: _chromium_path(bool(getattr(settings, "stealth", False)))))()
    except Exception as exc:  # noqa: BLE001 — a missing driver is an answer, not a crash
        return Check(WARN, "Browser (JavaScript rendering)", f"could not look for Chromium ({type(exc).__name__}). Run: uv run scrapling install")
    if path and Path(path).exists():
        return Check(OK, "Browser (JavaScript rendering)", "Chromium is installed")
    return Check(WARN, "Browser (JavaScript rendering)", "Chromium is missing: pages that need JavaScript will fail to render and the run "
                                                         "continues without them. Run: uv run scrapling install")


def _chromium_path(stealth: bool = False) -> str:
    """Where the installed browser library expects its Chromium: the revision it pins (``driver/package/browsers.json``) under
    the browsers directory (``PLAYWRIGHT_BROWSERS_PATH``, else the per-OS cache). Scrapling renders with **playwright** and
    ``scrapling install`` runs ``playwright install chromium``; patchright (the stealth tier's) only when stealth is on. Read
    from files: starting the driver here would leave a node process to be torn down at exit, and the answer is the same."""
    import importlib
    import json
    import os

    library = importlib.import_module("patchright" if stealth else "playwright")
    driver = Path(library.__file__).parent / "driver" / "package"
    revision = next(b["revision"] for b in json.loads((driver / "browsers.json").read_text())["browsers"] if b["name"] == "chromium")
    given = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if given == "0":
        root = driver / ".local-browsers"
    elif given:
        root = Path(given).expanduser()
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Caches" / "ms-playwright"
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "ms-playwright"
    else:
        root = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "ms-playwright"
    return str(root / f"chromium-{revision}")


def _contact(settings: Settings) -> Check:
    if settings.contact:
        return Check(OK, "Open-data contact", "set: it goes in the User-Agent of Wikimedia and register requests")
    return Check(WARN, "Open-data contact", "PHIUTO_CONTACT is unset: Wikimedia asks every client for contact details, and a register "
                                            "operator cannot reach you before blocking you. Set it to a URL or address you are happy to publish")


def _google_maps(settings: Settings) -> Check:
    """The check on one lead (phiuto/places_google.py) has three switches; say which one is holding it off."""
    name = "Google Maps check"
    switches = "It needs all three: GOOGLE_MAPS_API_KEY, PHIUTO_GOOGLE_MAPS_CHECK=1 and PHIUTO_GOOGLE_MAPS_TERMS_ACK=1"
    if not settings.google_maps_check:
        return Check(OK, name, f"off: PHIUTO_GOOGLE_MAPS_CHECK is not set. {switches}")
    if not settings.google_maps_ack:
        return Check(WARN, name, f"OFF until you accept. {switches}. {OPERATOR_NOTICE}")
    if not key_usable(settings):
        return Check(WARN, name, f"OFF: GOOGLE_MAPS_API_KEY is not set, or holds a space or another character a key never "
                                 f"does (not shown). {switches}")
    if settings.offline:
        return Check(OK, name, "off in offline mode (PHIUTO_OFFLINE=1): no network is used")
    return Check(WARN, name, "ON: when you press the button on a lead, the company's name and town go to Google; only the "
                             f"place ID is kept. At most {settings.google_maps_per_run} requests a run and "
                             f"{settings.google_maps_monthly_pro} Place Details Pro requests a month, counted here only")


def _osm(settings: Settings) -> Check:
    from .places_osm import overpass_endpoint  # noqa: PLC0415 — only the doctor needs it here
    try:
        _url, host = overpass_endpoint(settings.osm_overpass_url)
    except ValueError as exc:
        return Check(WARN, "OpenStreetMap places", f"off: {exc}")
    return Check(WARN, "OpenStreetMap places", f"ON: a country code and a sector tag set are sent to Overpass ({host}) to "
                                               "list businesses on the map that state a website. The rows are leads to "
                                               "verify, under the ODbL (© OpenStreetMap contributors)")


def _overture(settings: Settings) -> list[Check]:
    """The imported places index: said whenever it is switched on or an index is there."""
    from .places_overture import index_info  # noqa: PLC0415 — only the doctor needs it here
    name, command = "Overture places", "uv run python -m phiuto.places_overture import <export.csv.gz>"
    try:
        info = index_info(settings.registers_path)
    except (sqlite3.Error, OSError, KeyError, ValueError) as exc:
        return [Check(WARN, name, f"the index cannot be read ({type(exc).__name__}): import it again with {command}")]
    if info is None:
        return [Check(WARN, name, f"switched on but no index is imported, so it adds nothing. Run: {command}")] \
            if settings.overture_places else []
    built = f"index built {info.built}: {info.places:,} places ({info.countries})"
    if not settings.overture_places:
        return [Check(OK, name, f"{built}; off until PHIUTO_OVERTURE_PLACES=1")]
    if not settings.registers:
        return [Check(OK, name, f"{built}; not used (PHIUTO_REGISTERS=0)")]
    return [Check(OK, name, f"{built}; read locally, nothing is sent")]


def _optional(settings: Settings) -> list[Check]:
    out: list[Check] = []
    if settings.typesafe_api_key and settings.use_jev:
        out.append(Check(WARN, "TypeSafe (Jev)", "ON: page excerpts, company names and signal summaries are sent to TypeSafe. "
                                                 "Its processor terms are not signed yet; do not use it for anyone's data but your own"))
    if settings.scheduler:
        out.append(Check(WARN, "Standing scouts", "ON: the server starts due searches by itself and spends your OpenAI key "
                                                  f"unattended, at most €{settings.unattended_month_eur:.2f} a month (estimated)"))
    if settings.scb_api_key and settings.scb_lookup_cap > 0:
        out.append(Check(OK, "SCB business register", f"ON: the organisation number of a Swedish company the register could not size "
                                                       f"is sent to SCB, up to {settings.scb_lookup_cap} a run (employee-size class only is read)"))
    if settings.osm_places:
        out.append(_osm(settings))
    out += _overture(settings)
    if settings.people_provider and settings.treg_token:
        out.append(Check(WARN, "People-data provider", f"ON ({settings.people_provider}): company names and roles are sent to it, "
                                                      "and it bills you per lookup. identity/01 must be amended first (ADR-0013)"))
    if settings.google_maps_check or settings.google_maps_api_key:
        out.append(_google_maps(settings))
    for provider, key in (("Linkup", settings.linkup_api_key), ("Mojeek", settings.mojeek_api_key)):
        if key and settings.paid_search != "never":
            out.append(Check(WARN, f"{provider} search", f"ON: a discovery run's search queries are sent to {provider}, which bills "
                                                         "each request. Confirm its terms on storing results first (ADR-0026)"))
        elif key:
            out.append(Check(OK, f"{provider} search", "a key is set but PHIUTO_PAID_SEARCH=never: it is not used"))
    if not settings.searxng_url:
        out.append(Check(OK, "Free search tier", "no SearXNG configured: web search is OpenAI's metered tool, only for what the registers did not cover"))
    return out


def run(settings: Settings, *, executable_path: Callable[[], str] | None = None) -> list[Check]:
    """Every offline check, in the order a first run would meet them."""
    return [_key(settings), *_data_dir(settings), _register(settings), _browser(settings, executable_path), _contact(settings),
            *_optional(settings)]


async def online(settings: Settings) -> list[Check]:
    """The two calls only the provider can answer, on the operator's own key: does it work, and may it use the moderation endpoint
    (a restricted key often cannot, and every public scout would then end with an error)."""
    if settings.offline or not settings.openai_api_key:
        return [Check(OK, "Live checks", "skipped: offline mode, or no key to try")]
    from . import keycheck, moderation  # noqa: PLC0415
    from .hosting import OPENAI_BASE_URL  # noqa: PLC0415
    out: list[Check] = []
    # the strong model as the server's startup check names it (server._lifespan): a key refused for PHIUTO_MODEL passed here
    report = await keycheck.check_key(settings.openai_api_key,
                                      strong_models=[settings.model_strong] if settings.model_strong else None)
    out.append(Check(OK if report.code == "ok" else FAIL, "OpenAI key (live)", report.message if report.code != "ok" else "accepted"))
    if report.code != "ok":
        return out
    from openai import AsyncOpenAI, DefaultAsyncHttpxClient  # noqa: PLC0415
    http = DefaultAsyncHttpxClient(trust_env=False, timeout=20.0)
    client = AsyncOpenAI(api_key=settings.openai_api_key, http_client=http, max_retries=0, timeout=20.0, base_url=OPENAI_BASE_URL)
    try:
        verdict = await moderation.check(client, ["Hello"], max_retries=0)
    finally:
        await client.close()
    if verdict.reason == "ok" and verdict.available:
        out.append(Check(OK, "Moderation endpoint (live)", "the key may use it (free; a public scout needs it)"))
    elif verdict.reason == "auth":
        public = _mode() == "public"
        out.append(Check(FAIL if public else WARN, "Moderation endpoint (live)",
                         "the key is refused there (HTTP 401/403): a restricted key needs the Moderations permission, or every public scout "
                         "ends with an error" + ("" if public else " (local and hosted runs never call it; it matters only in public mode)")))
    else:
        out.append(Check(WARN, "Moderation endpoint (live)", f"no clean answer ({verdict.reason or 'unknown'}); try again"))
    return out


def render(checks: list[Check]) -> str:
    mark = {OK: "  ok ", WARN: " warn", FAIL: " FAIL"}
    lines = [f"[{mark[c.level]}] {c.name}: {c.detail}" for c in checks]
    failed, warned = sum(c.level == FAIL for c in checks), sum(c.level == WARN for c in checks)
    lines.append(f"\n{len(checks)} check(s): {failed} failed, {warned} warning(s).")
    return "\n".join(lines)


def main(settings: Settings | None = None, *, check_online: bool = False, out=None) -> int:
    """``settings`` defaults to the server's own (``get_settings()``), which creates the data directory first: a path that
    cannot be created (one under a regular file) raised before any check was said, as a traceback. It is a FAIL now."""
    out = out or sys.stdout
    if settings is None:
        try:
            settings = get_settings()
        except SettingsError as exc:
            print(render([*_boot(None), Check(FAIL, "Settings", str(exc))]), file=out)
            return 1
        except (OSError, RuntimeError, ValueError) as exc:
            data = load_env().get("PHIUTO_DATA_DIR") or str(Settings().data_dir)
            try:
                data = str(Path(data).expanduser())
            except RuntimeError:           # ~name/ for a user this machine does not have: why get_settings failed
                pass
            checks = [*_boot(None), Check(FAIL, "Data directory", f"{data} cannot be created ({type(exc).__name__}): every "
                                                                 "run and the server keep their data there. Point "
                                                                 "PHIUTO_DATA_DIR at a directory this user can create (a "
                                                                 "~name/ prefix must name a user on this machine), then "
                                                                 "run the doctor again")]
            print(render(checks), file=out)
            return 1
    checks = [*_boot(settings), *run(settings)]
    if check_online:
        checks += asyncio.run(online(settings))
    print(render(checks), file=out)
    return 1 if any(c.level == FAIL for c in checks) else 0
