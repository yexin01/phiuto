"""Public mode — the model layer (docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md, workstreams
A + B): anyone may start a scout with only a website, no account and no cookie, on an internet-facing
server that keeps every guard hosted mode has, and whose spend is bounded service-wide.

Boot, the mode flags, the per-run settings, the supervisor's public path (admission, the global € gate,
spend settling, anonymous retention) and the guards that must not read "not hosted" as "local". The share
handle is tests/test_public_handle.py's, per-visitor fairness, the reservation and the watchdog are
tests/test_public_admission.py's, and the public routes themselves are tests/test_public_api.py's. Offline
fixtures, no network, no key; every address is from the documentation ranges."""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import hmac
import inspect
import logging
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest

import phiuto.config as config
import phiuto.hosting as hosting_module
import phiuto.tenancy as tenancy
from phiuto import __version__, auth
from phiuto.config import Settings
from phiuto.control import ControlError, ControlPlane
from phiuto.engine import Engine, RunHandle
from phiuto.hosting import Hosting, HostingConfigError, load_hosting
from phiuto.models import RunOptions
from phiuto.store import Store
from phiuto.tenancy import (LOCAL, PublicScout, RunRefused, Runs, Workspaces, clamp_options, open_tenancy,
                            run_settings, safety_identifier)
from tests.conftest import BASE_URL, CSRF, SITE, FakeClock, canary_key, hosted_config, service_secret, wait_until

UTC = timezone.utc
VISITOR = "203.0.113.9"
NEIGHBOUR = "198.51.100.7"          # another visitor: each visitor may have one live scout (Ruling 17 REVISED)
# a live engine is never reached here; the key is the operator's, and only its shape is checked at boot
ENV = {"PHIUTO_MODE": "public", "PHIUTO_PUBLIC_URL": "https://api.phiuto.example", "PHIUTO_SECRET": service_secret(),
       "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy", "PHIUTO_CLIENT_ORIGIN": "https://phiuto.example",
       "PHIUTO_MAX_DAILY_SPEND_EUR": "40", "OPENAI_API_KEY": canary_key(),
       # the boot gates of B1c (Ruling 18 REVISED, Ruling 66): the browser's sandbox, the operator's word on the
       # egress firewall, and the contact the crawler's User-Agent carries
       "PHIUTO_CHROMIUM_SANDBOX": "1", "PHIUTO_EGRESS_FIREWALL": "attested",
       "PHIUTO_CONTACT_URL": "https://phiuto.example/bot",
       # B1d (audit boot-02): the reverse proxy whose X-Forwarded-For names the visitor — the compose file's `edge`
       "FORWARDED_ALLOW_IPS": "172.28.0.0/24"}
NO_ACCOUNTS = {"detail": "This public service has no accounts.", "code": "public_mode"}


def public_config(**over: Any) -> Hosting:
    """A public server on the loopback test address, built by hand as ``conftest.hosted_config`` is. The
    daily ceiling is generous unless a test is about it: each live scout reserves the default €4 budget, and
    one visitor may hold a quarter of the day (Hosting.max_visitor_share)."""
    fields = {"public_url": BASE_URL, "allowed_hosts": ("127.0.0.1",), "secret": service_secret(),
              "contact_url": "https://phiuto.example/bot", "client_origin": "http://localhost:3000",
              "max_daily_spend_eur": 100.0, "privacy_url": "https://phiuto.example/privacy", **over}
    return Hosting(mode="public", **fields)


class Clock:
    """The control plane's (and the supervisor's) clock: aware UTC datetimes, ``advance`` instead of waiting."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class HeldEngine:
    """A run that holds its slot until it is cancelled — a real engine would finish on the fixture web
    before a test could look. ``meter_eur`` gives it a live meter reading, which is what the supervisor
    must record in preference to the row's last snapshot."""

    built: list["HeldEngine"] = []

    def __init__(self, settings: Settings, store: Store, meter_eur: float | None = None) -> None:
        self.s, self.store, self.handles, self.meter_eur = settings, store, {}, meter_eur
        HeldEngine.built.append(self)

    async def _body(self) -> None:
        await asyncio.sleep(3600)

    def start(self, website: str, options: RunOptions) -> str:
        run_id = uuid.uuid4().hex[:12]
        self.store.create_run(run_id, website, options.model_dump())
        handle = RunHandle(run_id=run_id, task=asyncio.create_task(self._body()))
        if self.meter_eur is not None:
            handle.ctx = SimpleNamespace(llm=SimpleNamespace(meter=SimpleNamespace(total_eur=self.meter_eur)))
        self.handles[run_id] = handle
        return run_id

    def cancel(self, run_id: str) -> bool:
        return self.handles[run_id].task.cancel()


def held(meter_eur: float | None = None) -> Callable[[Settings, Store], HeldEngine]:
    return lambda settings, store: HeldEngine(settings, store, meter_eur)


def public_runs(settings: Settings, hosting: Hosting | None = None, *, clock: Clock | None = None,
                **runs: Any) -> tuple[ControlPlane, Runs]:
    hosting = hosting or public_config()
    control, workspaces = open_tenancy(settings, hosting, clock=clock)
    assert control is not None
    return control, Runs(workspaces, settings, hosting, control=control, clock=clock, **runs)


def ws_dirs(settings: Settings) -> list[str]:
    root = settings.data_dir / "ws"
    return sorted(p.name for p in root.iterdir()) if root.is_dir() else []


def ws_of(runs: Runs, scout: PublicScout) -> str:
    """The workspace a scout's share token opens (``Runs.public_lookup`` answers ``(ws_id, run_id)``)."""
    found = runs.public_lookup(scout.token)
    assert found is not None and found[1] == scout.run_id, found
    return found[0]


async def until(predicate: Callable[[], bool], what: str, timeout_s: float = 10.0) -> None:
    """Wait on the event loop for ``predicate``, and FAIL — saying what never happened — instead of hanging."""
    deadline = time.monotonic() + timeout_s
    while not predicate():
        assert time.monotonic() < deadline, f"{what}: did not happen within {timeout_s:g} s"
        await asyncio.sleep(0.01)


@pytest.fixture
def small(settings: Settings) -> Settings:
    """The operator's envelope for a real offline scout — four leads, so the fixture web answers quickly.
    A public scout takes its size from here and never from the caller (Ruling 12)."""
    return dataclasses.replace(settings, default_n_leads=4)


def failing_once(fail: BaseException, *, gate: threading.Event | None = None) -> tuple[Callable[..., Any], list[bool]]:
    """A stand-in for ``shutil.rmtree`` that fails the first time with ``fail``, then removes for real —
    after ``gate`` is set, when one is given. Records, per call, whether it ran off the calling thread."""
    real, loop_thread, off_loop = shutil.rmtree, threading.get_ident(), []

    def rmtree(path: Any, *args: Any, **kwargs: Any) -> None:
        off_loop.append(threading.get_ident() != loop_thread)
        if len(off_loop) == 1:
            raise fail
        if gate is not None:
            gate.wait(5)
        real(path, *args, **kwargs)

    return rmtree, off_loop


# ── boot (load_hosting) ──────────────────────────────────────────────────────


def test_a_public_server_boots_with_what_it_requires_and_nothing_about_accounts():
    h = load_hosting(ENV)
    assert (h.mode, h.public, h.internet_facing, h.hosted) == ("public", True, True, False)
    assert h.client_origin == "https://phiuto.example" and h.max_daily_spend_eur == 40.0
    assert (h.anon_retention_days, h.runs_per_ip_hour, h.runs_per_ip_day) == (30, 5, 20)
    assert (h.max_visitor_share, h.runs_per_visitor_live, h.watchdog_grace_s, h.watchdog_abandon_s) == \
        (0.25, 1, 120.0, 60.0)
    assert h.allowed_hosts == ("api.phiuto.example",) and h.origin == "https://api.phiuto.example"
    assert (h.terms_url, h.privacy_url) == ("", "https://phiuto.example/privacy")
    assert h.secret == service_secret() and service_secret() not in repr(h)
    tuned = load_hosting({**ENV, "PHIUTO_ANON_RETENTION_DAYS": "7", "PHIUTO_RUNS_PER_IP_HOUR": "3",
                          "PHIUTO_RUNS_PER_IP_DAY": "9", "PHIUTO_MAX_RUNS": "2", "PHIUTO_MAX_BUDGET_EUR": "3"})
    assert (tuned.anon_retention_days, tuned.runs_per_ip_hour, tuned.runs_per_ip_day) == (7, 3, 9)
    assert (tuned.max_runs_global, tuned.max_budget_eur) == (2, 3.0)
    # B1d (audit boot-05): more than a year is refused rather than kept — a huge value boots, then every sweep
    # overflows computing its cutoff (tests/test_public_boot.py)
    with pytest.raises(HostingConfigError, match="PHIUTO_ANON_RETENTION_DAYS"):
        load_hosting({**ENV, "PHIUTO_ANON_RETENTION_DAYS": "99999999"})
    # nobody signs up and nobody accepts processor terms: neither switch is read, so neither can refuse
    ignored = load_hosting({**ENV, "PHIUTO_SIGNUP": "everyone", "PHIUTO_TERMS_URL": "javascript:alert(1)"})
    assert ignored.terms_url == "" and ignored.public


@pytest.mark.parametrize("given, kept", [("0.5", 0.5), ("1", 1.0), ("5", 1.0), ("0.001", 0.05), ("", 0.25),
                                         ("0", None), ("-1", None), ("nan", None), ("inf", None), ("a lot", None),
                                         ("0,5", None), ("10%", None)])
def test_a_visitors_share_of_the_day_is_kept_between_a_twentieth_and_the_whole_day(given, kept):
    """PHIUTO_MAX_VISITOR_SHARE (Ruling 17 REVISED): what one visitor may hold of the day's ceiling, clamped to a
    twentieth .. the whole day — never a share nobody could use. A value that is not a number above 0 is REFUSED
    (B1d, audit boot-06): it used to become the default quietly, so '0,5' meant a quarter while the operator read a
    half. The day is €80 here so that even a twentieth of it pays for one €4 scout, which boot requires (B1c)."""
    env = {**ENV, "PHIUTO_MAX_DAILY_SPEND_EUR": "80", "PHIUTO_MAX_VISITOR_SHARE": given}
    if kept is None:
        with pytest.raises(HostingConfigError, match="PHIUTO_MAX_VISITOR_SHARE must be a number above 0"):
            load_hosting(env)
        return
    assert load_hosting(env).max_visitor_share == kept


@pytest.mark.parametrize("given, kept", [
    ("https://phiuto.example", "https://phiuto.example"),
    ("HTTPS://Phiuto.Example/", "https://phiuto.example"),
    ("https://phiuto.example:443", "https://phiuto.example"),
    ("https://phiuto.example:8443", "https://phiuto.example:8443"),
    ("http://localhost:3000", "http://localhost:3000"),
    ("http://127.0.0.1:3000", "http://127.0.0.1:3000"),
    ("http://[::1]:3000", "http://[::1]:3000"),
])
def test_the_client_origin_is_kept_as_a_browser_writes_its_origin_header(given, kept):
    """CORS compares the ``Origin`` header with the allowed origin as TEXT, and a browser never sends a
    default port, an upper-case host or a trailing slash: kept as typed, a well-meant value would boot
    and then refuse every request the site makes."""
    assert load_hosting({**ENV, "PHIUTO_CLIENT_ORIGIN": given}).client_origin == kept


@pytest.mark.parametrize("change, complaint", [
    ({"PHIUTO_CLIENT_ORIGIN": ""}, "PHIUTO_CLIENT_ORIGIN is required"),
    ({"PHIUTO_CLIENT_ORIGIN": "http://phiuto.example"}, "PHIUTO_CLIENT_ORIGIN must be https://"),
    ({"PHIUTO_CLIENT_ORIGIN": "https://phiuto.example/scout"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "https://phiuto.example/?utm=1"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "https://phiuto.example#top"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "https://deploy@phiuto.example"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "phiuto.example"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "ftp://phiuto.example"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_CLIENT_ORIGIN": "https://[::1"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),        # urlparse raises
    ({"PHIUTO_CLIENT_ORIGIN": "https://phiuto.example:99999"}, "PHIUTO_CLIENT_ORIGIN must be an origin"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": ""}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "0"}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "-5"}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "nan"}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "inf"}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "plenty"}, "PHIUTO_MAX_DAILY_SPEND_EUR is required"),
    ({"OPENAI_API_KEY": ""}, "OPENAI_API_KEY is required"),
    ({"OPENAI_API_KEY": "held by the operator"}, "does not look like an OpenAI API key"),
    ({"Https_Proxy": "http://intercept.phiuto.example:8080"}, "Https_Proxy must NOT be set in public mode"),
    ({"PHIUTO_STEALTH": "1"}, "not available in public mode"),
    ({"PHIUTO_PROXIES": "http://proxy.example:8080"}, "not available in public mode"),
    ({"OPENAI_LOG": "debug"}, "OPENAI_LOG must NOT be set in public mode"),
    ({"OPENAI_BASE_URL": "https://llm-proxy.phiuto.example/v1"}, "OPENAI_BASE_URL must NOT be set in public mode"),
    ({"TYPESAFE_BASE_URL": "https://typesafe.attacker.example/v1"}, "TYPESAFE_BASE_URL must NOT be set"),
    ({"TREG_TOKEN": "t" * 32}, "TREG_TOKEN must NOT be set in public mode"),
    ({"TYPESAFE_API_KEY": "k" * 32}, "TYPESAFE_API_KEY must NOT be set in public mode"),
    ({"PHIUTO_PEOPLE_PROVIDER": "treg"}, "PHIUTO_PEOPLE_PROVIDER must NOT be set in public mode"),
    ({"PHIUTO_CAPTURE_XHR": "1"}, "PHIUTO_CAPTURE_XHR must NOT be set in public mode"),
    ({"PHIUTO_CAPTURE_XHR": "0"}, "PHIUTO_CAPTURE_XHR must NOT be set in public mode"),   # a regex to config, not "off"
    ({"PHIUTO_CAPTURE_XHR": "false"}, "PHIUTO_CAPTURE_XHR must NOT be set in public mode"),
    ({"PHIUTO_DOH": "https://dns.example/query"}, "PHIUTO_DOH must NOT be set in public mode"),
    # the words that turn DNS-over-HTTPS ON (config.env_flag), not only an address that reads as off
    ({"PHIUTO_DOH": "1"}, "PHIUTO_DOH must NOT be set in public mode"),
    ({"PHIUTO_DOH": "true"}, "PHIUTO_DOH must NOT be set in public mode"),
    ({"PHIUTO_DOH": "on"}, "PHIUTO_DOH must NOT be set in public mode"),
    ({"PHIUTO_SECRET": "y" * 31}, "at least 32"),
    ({"PHIUTO_PUBLIC_URL": ""}, "PHIUTO_PUBLIC_URL is required"),
    ({"PHIUTO_PUBLIC_URL": "http://api.phiuto.example"}, "PHIUTO_PUBLIC_URL must be https://"),
    ({"PHIUTO_PRIVACY_URL": ""}, "PHIUTO_PRIVACY_URL is required"),
    ({"PHIUTO_PRIVACY_URL": "http://phiuto.example/privacy"}, "PHIUTO_PRIVACY_URL must be an https://"),
])
def test_public_mode_refuses_to_boot_misconfigured(change, complaint):
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**ENV, **change})
    message = str(refused.value)
    assert message.startswith("Public mode cannot start:") and complaint in message, message
    # every sentence speaks of the mode it refused, and none echoes a secret or a malformed value
    assert "hosted mode" not in message and "cookie" not in message
    assert canary_key() not in message and "held by the operator" not in message and "y" * 31 not in message


def test_every_problem_of_a_public_server_is_reported_at_once():
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({"PHIUTO_MODE": " Public ", "PHIUTO_PROXIES": "http://proxy.example:8080"})
    message = str(refused.value)
    for name in ("PHIUTO_PUBLIC_URL", "PHIUTO_SECRET", "OPENAI_API_KEY", "PHIUTO_PROXIES", "PHIUTO_PRIVACY_URL",
                 "PHIUTO_CLIENT_ORIGIN", "PHIUTO_MAX_DAILY_SPEND_EUR", "PHIUTO_CHROMIUM_SANDBOX",
                 "PHIUTO_EGRESS_FIREWALL", "PHIUTO_CONTACT_URL", "FORWARDED_ALLOW_IPS"):
        assert name in message, name
    assert message.count("\n  - ") == 11 and "PHIUTO_TERMS_URL" not in message and "PHIUTO_SIGNUP" not in message


def test_the_privacy_notice_is_required_unless_the_server_only_serves_offline_fixtures():
    """Ruling 5: an anonymous visitor accepts nothing, so the privacy notice is the only disclosure they
    get, and the scout page must be able to link it."""
    bare = {k: v for k, v in ENV.items() if k != "PHIUTO_PRIVACY_URL"}
    with pytest.raises(HostingConfigError, match="PHIUTO_PRIVACY_URL is required"):
        load_hosting(bare)
    assert load_hosting({**bare, "PHIUTO_OFFLINE": "1"}).privacy_url == ""
    with pytest.raises(HostingConfigError, match="PHIUTO_PRIVACY_URL is required"):
        load_hosting({**bare, "PHIUTO_OFFLINE": "on"})            # read exactly as config.get_settings reads it


def test_hosted_parsing_is_unchanged_and_the_mode_error_names_all_three_modes():
    hosted_env = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": "https://app.phiuto.example",
                  "PHIUTO_SECRET": service_secret(), "PHIUTO_TERMS_URL": "https://phiuto.example/terms",
                  "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy", "OPENAI_API_KEY": canary_key(),
                  "PHIUTO_CHROMIUM_SANDBOX": "1",           # both internet-facing modes answer it (B1c REVISION 6)
                  # public-only variables: a hosted server does not read them
                  "PHIUTO_CLIENT_ORIGIN": "https://phiuto.example", "PHIUTO_MAX_DAILY_SPEND_EUR": "40",
                  "PHIUTO_RUNS_PER_IP_HOUR": "2", "PHIUTO_ANON_RETENTION_DAYS": "3", "PHIUTO_MAX_VISITOR_SHARE": "0.5"}
    assert load_hosting(hosted_env) == Hosting(
        mode="hosted", public_url="https://app.phiuto.example", allowed_hosts=("app.phiuto.example",),
        secret=service_secret(), terms_url="https://phiuto.example/terms", privacy_url="https://phiuto.example/privacy",
        chromium_sandbox=True)
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**hosted_env, "PHIUTO_TERMS_URL": "", "PHIUTO_STEALTH": "1", "HTTPS_PROXY": "http://x.example:1"})
    message = str(refused.value)
    assert message.startswith("Hosted mode cannot start:") and "public mode" not in message
    assert "PHIUTO_TERMS_URL is required: clients accept these terms at sign-up" in message
    assert "not available in hosted mode" in message and "HTTPS_PROXY must NOT be set in hosted mode" in message
    with pytest.raises(HostingConfigError, match="PHIUTO_MODE must be 'local', 'hosted' or 'public'"):
        load_hosting({"PHIUTO_MODE": "production"})


def test_internet_facing_covers_hosted_and_public_while_hosted_still_means_accounts():
    local, hosted, public = Hosting(), hosted_config(), public_config()
    assert (local.internet_facing, local.hosted, local.public) == (False, False, False)
    assert (hosted.internet_facing, hosted.hosted, hosted.public) == (True, True, False)
    assert (public.internet_facing, public.hosted, public.public) == (True, False, True)


# ── what a public run is allowed to be ───────────────────────────────────────


def test_a_public_run_is_forced_into_everything_a_hosted_run_is(tmp_path):
    base = Settings(offline=True, data_dir=tmp_path, stealth=True, stealth_proxies=["http://proxy.example:8080"],
                    budget_eur=90.0, max_minutes=600.0)
    ceilings = public_config(max_budget_eur=4.0, max_minutes=20.0)
    got = run_settings(base, ceilings, tmp_path / "ws" / ("a" * 12))
    assert (got.stealth, got.stealth_proxies) == (False, [])
    assert got.user_agent == f"Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)"
    assert (got.budget_eur, got.max_minutes) == (4.0, 20.0)
    # clamped to the service's ceilings, never widened to the operator's own envelope as local mode is
    wide = clamp_options(RunOptions(budget_eur=1000.0, max_minutes=900.0), ceilings, base)
    assert (wide.budget_eur, wide.max_minutes) == (4.0, 20.0)


def test_only_a_public_run_is_people_free_and_worded_for_a_visitor(tmp_path):
    """Ruling 15 (the founder's "Companies + roles only"): a public scout collects and shows companies and the role
    to reach, never a named person — and the run's own text is written for an anonymous visitor. Hosted and local
    runs get exactly the settings they got before, field by field."""
    base = Settings(offline=True, data_dir=tmp_path, budget_eur=90.0, max_minutes=600.0, extra={"k": "v"})
    ws_dir = tmp_path / "ws" / ("a" * 12)
    product = f"Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)"
    # what each mode's run was given before this change, spelled out
    hosted = dataclasses.replace(base, data_dir=ws_dir, extra={"k": "v"}, stealth=False, stealth_proxies=[],
                                 user_agent=product, budget_eur=4.0, max_minutes=20.0)
    local = dataclasses.replace(base, data_dir=ws_dir, extra={"k": "v"}, stealth_proxies=[])
    for hosting, expected in ((hosted_config(max_budget_eur=4.0, max_minutes=20.0), hosted), (Hosting(), local)):
        got = run_settings(base, hosting, ws_dir)
        for f in dataclasses.fields(Settings):
            assert getattr(got, f.name) == getattr(expected, f.name), (hosting.mode, f.name)
        assert (got.people, got.linkedin_lookup, got.visitor) == (True, True, False), hosting.mode
    public = run_settings(base, public_config(max_budget_eur=4.0, max_minutes=20.0), ws_dir)
    assert (public.people, public.linkedin_lookup, public.visitor) == (False, False, True)
    assert public.linkedin_company_lookup is True, "the company's own page from search results stays"
    # B1d (audit boot-04): the open-data APIs are told the contact the boot gates checked, as the User-Agent is
    assert public.contact == "https://phiuto.example/bot" and base.contact == ""
    for f in dataclasses.fields(Settings):
        if f.name not in {"people", "linkedin_lookup", "visitor", "contact"}:
            assert getattr(public, f.name) == getattr(hosted, f.name), f.name
    assert (base.people, base.linkedin_lookup, base.visitor) == (True, True, False), "the base is never mutated"


def test_a_public_server_has_a_control_plane_that_needs_the_secret_and_no_local_workspace(settings):
    control, workspaces = open_tenancy(settings, public_config())
    try:
        assert control is not None and workspaces.all_ids() == []
    finally:
        workspaces.close_all()
        control.close()
    with pytest.raises(ControlError, match="PHIUTO_SECRET"):
        open_tenancy(settings, public_config(secret=""))


# ── the control plane's two public tables ────────────────────────────────────


def test_the_control_plane_maps_tokens_to_runs_and_keeps_a_daily_spend_ledger_with_nothing_personal(tmp_path):
    clock = Clock(datetime(2026, 9, 28, 23, 30, tzinfo=UTC))
    plane = ControlPlane(tmp_path / "control.sqlite3", service_secret(), clock=clock, require_secret=True)
    run, ws, other = "a1" * 6, "b2" * 6, "c3" * 6
    token, delete_token = plane.add_public_run(run, ws)
    assert plane.public_run(token) == (run, ws) and plane.public_run(uuid.uuid4().hex) is None
    assert plane.public_delete_allowed(token, delete_token) and not plane.public_delete_allowed(delete_token, token)
    assert plane.reserve_spend(run, 4.0) is True and plane.reserve_spend(run, 9.0) is False    # the first stands
    assert plane.settle_spend(run, 0.4) is True and plane.settle_spend(run, 9.0) is False      # settled once
    assert plane.reserve_spend(other, 4.0) and plane.spend_today() == pytest.approx(4.4), "reservations count"
    clock.advance(hours=1)                                   # past midnight UTC: a new day starts from nothing
    assert plane.spend_today() == 0.0
    assert plane.reserve_spend("d4" * 6, 1.5) and plane.spend_today() == pytest.approx(1.5)
    assert plane.public_runs_older_than("2026-09-28T23:30:00+00:00") == []
    assert plane.public_runs_older_than("2026-09-29T00:00:00+00:00") == [(run, ws)]
    assert plane.delete_public_run_row(token) is True and plane.delete_public_run_row(token) is False
    assert plane.public_run(token) is None
    token, _delete = plane.add_public_run(other, ws)
    # by run id, with its record in the same transaction (B1d, audit R1): tenancy.finish_scout_removal's one call
    assert plane.remove_public_run(other, ws, actor="retention", reason="retention") is True
    assert plane.public_run(token) is None and plane.remove_public_run(other, ws, actor="retention",
                                                                       reason="retention") is False
    columns = {table: [r[1] for r in plane._db.execute(f"PRAGMA table_info({table})")]
               for table in ("public_runs", "run_spend")}
    assert columns == {"public_runs": ["token_sha256", "delete_sha256", "run_id", "workspace_id", "created_at"],
                       "run_spend": ["run_id", "day", "cost_eur", "ts", "settled"]}, \
        "no address, website or name (Ruling 3), and no token (Ruling 16)"
    plane.close()
    # a control database written before these tables existed gains them on the next open
    con = sqlite3.connect(str(tmp_path / "control.sqlite3"))
    con.executescript("DROP TABLE public_runs; DROP TABLE run_spend;")
    con.close()
    reopened = ControlPlane(tmp_path / "control.sqlite3", service_secret(), clock=clock, require_secret=True)
    token, _delete = reopened.add_public_run(run, ws)
    assert reopened.public_run(token) == (run, ws) and reopened.spend_today() == 0.0
    reopened.close()


# ── starting a public scout ──────────────────────────────────────────────────


def test_each_public_scout_gets_a_workspace_of_its_own_that_its_token_opens(small):
    async def body() -> None:
        control, runs = public_runs(small)
        a = runs.start_public(SITE, client_ip=VISITOR)
        b = runs.start_public(SITE, client_ip=NEIGHBOUR)
        await asyncio.gather(runs.wait(a.run_id), runs.wait(b.run_id))
        wa, wb = ws_of(runs, a), ws_of(runs, b)
        assert wa and wb and wa != wb and ws_dirs(small) == sorted([wa, wb])
        for run_id, ws_id in ((a.run_id, wa), (b.run_id, wb)):
            assert (small.data_dir / "ws" / ws_id / "phiuto.sqlite3").is_file()
            with runs.workspaces.reading(ws_id) as store:
                assert store.get_run(run_id)["status"] == "done"
        with runs.workspaces.reading(wa) as store:
            assert store.get_run(b.run_id) is None, "isolation by file, as for accounts"
        assert not small.db_path.exists(), "nothing of a public run lands in a local workspace"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_public_scout_takes_the_services_envelope_and_never_parks(small):
    """Ruling 12, enforced where the options enter the run: ``start_public`` takes only the market (C1:
    canonical place names only, re-checked there — tests/test_public_market.py), the short brief with its roles
    and signals, and ``company`` (closed codes, bare domains and a count never above the operator's, re-checked
    there — tests/test_public_feedback.py), so no other field a client sent — a language, a budget — has a way in.
    A review pause would hold a run slot for an approval no public route can give, the thorough search spends on
    the operator's key, and a budget the caller chose would break the € gate's sum."""
    assert list(inspect.signature(Runs.start_public).parameters) == ["self", "website", "client_ip", "market", "brief",
                                                                    "personas", "signals", "company"]

    async def body() -> None:
        seen: list[Settings] = []

        def factory(s: Settings, store: Store) -> Engine:
            seen.append(s)
            return Engine(s, store)

        control, runs = public_runs(small, public_config(max_budget_eur=3.0), engine_factory=factory)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 3.0, "settled": False}], \
            "the day reserves the budget the run really has, under the ceiling"
        await runs.wait(scout.run_id)
        with runs.workspaces.reading(ws_of(runs, scout)) as store:
            run = store.get_run(scout.run_id)
        assert run["status"] == "done", run["error"]
        assert run["options"] == RunOptions(review=False, thorough=False).model_dump(), "the default envelope"
        assert (seen[0].budget_eur, seen[0].default_n_leads) == (3.0, 4), "sized by the operator, under the ceiling"
        assert run["extras"] == {"strategy": "auto"}, "the service's own playbook ask; no documents, nothing sent"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_public_scout_runs_the_playbook_while_a_run_started_without_extras_still_does_not(small):
    """Ruling 59 (G1): a run with no extras at all is understand.py's mode "off" — the CLI's run, the golden run — so
    a public scout started with ``extras={}`` never ran the playbook and its ``strategy`` was always null. The service
    asks for ``auto`` itself, with no documents (``strategy.choose_mode`` sizes it by the budget); no client option
    reaches it (Ruling 12). ``Runs.start`` with no extras, hosted or local, is still exactly the run it was."""
    async def public() -> dict[str, Any]:
        control, runs = public_runs(small)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await runs.wait(scout.run_id)
        with runs.workspaces.reading(ws_of(runs, scout)) as store:
            run = store.get_run(scout.run_id)
        await runs.shutdown()
        control.close()
        return run

    run = asyncio.run(public())
    assert run["status"] == "done", run["error"]
    assert run["extras"] == {"strategy": "auto"}
    strategy = run["strategy"]
    assert strategy is not None and strategy["mode"] in ("lite", "full") and strategy["segments"], strategy

    async def own(hosting: Hosting, ws_id: str) -> dict[str, Any]:
        s = dataclasses.replace(small, data_dir=small.data_dir / hosting.mode)
        runs = Runs(Workspaces(s, hosting), s, hosting)
        run_id = runs.start(ws_id, SITE, RunOptions(n_leads=4))
        await runs.wait(run_id)
        run = runs.workspaces.store_for(ws_id).get_run(run_id)
        await runs.shutdown()
        return run

    for hosting, ws_id in ((Hosting(), LOCAL), (hosted_config(), "a1b2c3d4e5f6")):
        run = asyncio.run(own(hosting, ws_id))
        assert run["status"] == "done", run["error"]
        assert (run["extras"], run["strategy"]) == ({}, None), hosting.mode


def test_a_public_scout_is_attributed_per_visitor_and_the_address_is_kept_nowhere(small):
    """Ruling 4: the provider can tell one visitor's scouts from another's — and link one visitor's
    scouts to each other, which is what its abuse handling needs to act on that visitor rather than on the
    operator's key. The identifier is a hash of a keyed hash of the address's bucket, not of the scout's
    workspace (new for every scout, it would make every scout a stranger), and lives in the run's memory
    only (Ruling 3: no address, and no hash of one, is stored)."""
    addresses = ("2001:db8:0:1::7", "2001:db8:0:1::99", VISITOR)       # the first two share a /64

    async def body() -> None:
        seen: list[Settings] = []

        def factory(s: Settings, store: Store) -> Engine:
            seen.append(s)
            return Engine(s, store)

        control, runs = public_runs(small, engine_factory=factory)
        scouts = []
        for ip in addresses:                     # one after the other: a visitor has one live scout at a time
            scouts.append(runs.start_public(SITE, client_ip=ip))
            await runs.wait(scouts[-1].run_id)

        def tag(ip: str) -> str:
            return "anon-" + hmac.new(service_secret().encode(), auth.ip_bucket(ip).encode(),
                                      hashlib.sha256).hexdigest()[:16]

        sent = [s.extra["safety_identifier"] for s in seen]
        assert sent == [safety_identifier("public", tag(ip)) for ip in addresses]
        assert sent[0] == sent[1] != sent[2], "one visitor's two scouts share it; another visitor's differs"
        assert len({ws_of(runs, s) for s in scouts}) == 3, "while each scout has its own workspace"
        await runs.shutdown()
        control.close()
        on_disk = b"".join(p.read_bytes() for p in small.data_dir.rglob("*") if p.is_file())
        for ip in addresses:
            for trace in (ip, auth.ip_bucket(ip), tag(ip)):
                assert trace.encode() not in on_disk, trace

    asyncio.run(body())


def test_a_public_start_that_fails_leaves_no_workspace_and_no_run_behind(settings, monkeypatch):
    """And its id is retired: the retention sweep's thread may have listed the directory a moment before,
    and would otherwise recreate it — an empty workspace no control row points to and no sweep finds."""
    async def body() -> None:
        HeldEngine.built.clear()
        control, runs = public_runs(settings, engine_factory=held())
        minted: list[str] = []
        mint = runs.workspaces.unused_id
        runs.workspaces.unused_id = lambda: minted.append(mint()) or minted[-1]    # which ids the starts got

        def locked(*_args: Any) -> None:
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(control, "add_public_run", locked)      # after the task exists, and its reservation
        with pytest.raises(sqlite3.OperationalError):
            runs.start_public(SITE, client_ip=VISITOR)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert runs.active() == 0 and runs._live == {} and ws_dirs(settings) == []
        assert HeldEngine.built[0].handles == {}
        assert control.spend_today() == 0.0, "it never took a step: its reservation is released, not kept"
        monkeypatch.undo()

        def broken(_s: Settings, _store: Store) -> Engine:
            raise RuntimeError("the engine could not be built")

        runs._engine_factory = broken                                 # before the task exists
        with pytest.raises(RuntimeError):
            runs.start_public(SITE, client_ip=VISITOR)
        assert ws_dirs(settings) == [] and control.spend_today() == 0.0
        for discarded in minted:
            with pytest.raises(ValueError):
                runs.workspaces.dir_for(discarded)
        assert ws_dirs(settings) == []
        runs._engine_factory = held()
        scout = runs.start_public(SITE, client_ip=VISITOR)        # nothing was lost on the way
        assert ws_dirs(settings) == [ws_of(runs, scout)]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_that_has_ended_holds_no_database_open_and_is_read_on_a_private_connection(small):
    """A Store cached per scout for the life of the process is a file descriptor and a page cache per
    visitor, for as long as the server runs. A live scout writes through its cached Store; once it has
    ended the Store goes, and a public route reads through ``Workspaces.reading`` — its own connection,
    closed when the block ends, so no eviction can close a connection a stream is still reading."""
    async def body() -> None:
        control, runs = public_runs(small)
        scouts = [runs.start_public(SITE, client_ip=ip) for ip in (VISITOR, NEIGHBOUR)]
        live = {ws_of(runs, s) for s in scouts}
        assert set(runs.workspaces._stores) == live, "a live scout writes through its cached Store"
        await asyncio.gather(*(runs.wait(s.run_id) for s in scouts))
        await asyncio.sleep(0)
        assert runs.workspaces._stores == {}, "and gives it up once it has ended"
        ws_id = ws_of(runs, scouts[0])
        with runs.workspaces.reading(ws_id) as store:
            assert store.get_run(scouts[0].run_id)["status"] == "done"
        assert runs.workspaces._stores == {}
        with pytest.raises(sqlite3.ProgrammingError):
            store.get_run(scouts[0].run_id)                      # closed when the block ended
        with pytest.raises(ValueError):
            with runs.workspaces.reading("0" * 12):             # a read opens, it never creates
                pass
        assert ws_dirs(small) == sorted(live)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_an_ended_scouts_store_is_closed_off_the_event_loop_and_a_shutdown_waits_for_it(settings, monkeypatch):
    """Ruling 26: ``Store.close()`` folds the WAL back with a TRUNCATE checkpoint, which waits — up to its 5 s busy
    timeout — while any reader holds a snapshot. Closed in the run's done-callback, on the loop, that wait stalled
    every other request and stream. The Store now leaves the cache under the lock and closes in a worker thread;
    a shutdown waits for such a close before the process goes, and nothing is left open."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=0.1))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id = ws_of(runs, scout)
        store = runs.workspaces.store_for(ws_id)                 # the cached Store the run writes through
        store.add_event(scout.run_id, "info", "A page was read.", {})
        reader = sqlite3.connect(str(store.path))                # a reader that holds its snapshot
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM events").fetchone()
        loop_thread, closed_on, closed = threading.get_ident(), [], []
        close = Store.close

        def recorded(self: Store) -> None:
            closed_on.append(threading.get_ident())
            close(self)
            closed.append(self)

        monkeypatch.setattr(Store, "close", recorded)
        started = time.monotonic()
        assert runs.cancel(ws_id, scout.run_id)
        await runs.wait(scout.run_id)
        await asyncio.sleep(0.05)
        assert time.monotonic() - started < 4.0, "the event loop waited on the checkpoint (5 s on the loop)"
        assert runs.workspaces._stores == {} and store not in closed, "evicted at once, still closing in its thread"
        await until(lambda: bool(closed_on), "the close reaching its worker thread")
        assert loop_thread not in closed_on
        asyncio.get_running_loop().call_later(0.1, reader.rollback)     # the reader lets go while the shutdown waits
        await runs.shutdown()
        assert store in closed and runs._store_closes == {}, "the shutdown waited for the close to finish"
        reader.close()
        control.close()

    asyncio.run(body())


def test_opening_a_workspace_cannot_bring_back_one_a_visitor_is_deleting(settings, monkeypatch):
    """Ruling 26: the retired check, the directory and the database were made in two holds of the lock. A visitor's
    delete (retire, then remove) landing between them left ``Store()`` — which makes its parent directory — to
    bring the workspace back where no control row, no link and no sweep can reach it. Here the delete is let in
    at exactly that moment, from another thread, as the retention sweep's walk would meet it."""
    control, workspaces = open_tenancy(settings, public_config())
    ws_id = "e5" * 6
    workspaces.store_for(ws_id).create_run("0" * 12, "https://nordlys.example", {})
    workspaces.close_all()
    deleted, real_store = threading.Event(), tenancy.Store

    def delete() -> None:
        workspaces.retire(ws_id)
        workspaces.purge(ws_id)
        deleted.set()

    def racing_store(path: Path, **kwargs: Any) -> Store:
        visitor = threading.Thread(target=delete)
        visitor.start()
        deleted.wait(0.5)                   # unlocked, the delete finishes now; under the lock it has to wait
        racing_store.visitor = visitor      # type: ignore[attr-defined]
        return real_store(path, **kwargs)

    monkeypatch.setattr(tenancy, "Store", racing_store)
    for _ws, store in workspaces.each_store():
        store.close()
    racing_store.visitor.join(5)            # type: ignore[attr-defined]
    assert deleted.is_set() and ws_dirs(settings) == [], "a retired workspace came back"
    monkeypatch.undo()
    workspaces.close_all()
    control.close()


# ── the global governance: the € gate, the slots, a restart ──────────────────


def test_the_daily_ceiling_counts_every_live_scout_at_its_whole_budget(settings):
    """A live scout is reserved at its whole ceiling (the €4 default) until its real cost settles it, so a busy
    morning cannot admit more than the day can pay for — and never commits past the ceiling."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=10.0, max_runs_global=5,
                                                            max_visitor_share=1.0), engine_factory=held(meter_eur=0.0))
        started = [runs.start_public(SITE, client_ip=ip) for ip in (VISITOR, NEIGHBOUR)]    # 0 + 4 and 4 + 4 ≤ 10
        assert runs.admission_state() == (False, "daily_cap")                                # 8 + 4 > 10
        with pytest.raises(RunRefused) as paused:
            runs.start_public(SITE, client_ip="192.0.2.44")
        assert (paused.value.code, paused.value.http_status) == ("budget_paused", 429)
        assert paused.value.message == "Phiuto has reached today's limit for new scouts. It opens again tomorrow."
        assert len(ws_dirs(settings)) == 2, "a refused scout creates no workspace"
        first = started[0]
        assert runs.cancel(ws_of(runs, first), first.run_id)
        await runs.wait(first.run_id)
        await asyncio.sleep(0)
        # its meter read nothing (a stub): its reservation settles to that, and what it had reserved is free again
        assert control.spend_today() == pytest.approx(4.0) and runs.admission_state() == (True, "ok")
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_what_was_spent_today_pauses_new_scouts_until_the_next_utc_day(settings):
    async def body() -> None:
        clock = Clock(datetime(2026, 9, 28, 23, 0, tzinfo=UTC))
        control, runs = public_runs(settings, public_config(max_daily_spend_eur=5.0, max_visitor_share=1.0),
                                    clock=clock, engine_factory=held())
        control.reserve_spend("e5" * 6, 4.0)
        control.settle_spend("e5" * 6, 1.5)
        state = runs.admission_state()
        assert state == (False, "daily_cap") and "€" not in repr(state)                   # 1.5 + 4 > 5
        with pytest.raises(RunRefused) as paused:
            runs.start_public(SITE, client_ip=VISITOR)
        assert paused.value.code == "budget_paused" and ws_dirs(settings) == []
        clock.advance(hours=1, minutes=1)
        assert runs.admission_state() == (True, "ok")
        runs.start_public(SITE, client_ip=VISITOR)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_the_concurrency_cap_and_a_restart_refuse_in_their_own_words(settings):
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=1), engine_factory=held())
        assert runs.admission_state() == (True, "ok")
        runs.start_public(SITE, client_ip=VISITOR)
        assert runs.admission_state() == (False, "concurrency")
        with pytest.raises(RunRefused, match="every run slot is in use") as full:
            runs.start_public(SITE, client_ip=NEIGHBOUR)
        assert full.value.code == "at_capacity"
        await runs.shutdown()
        assert runs.admission_state() == (False, "closing")
        with pytest.raises(RunRefused, match="not starting new scouts") as closing:
            runs.start_public(SITE, client_ip=VISITOR)
        assert closing.value.code == "at_capacity" and len(ws_dirs(settings)) == 1
        control.close()

    asyncio.run(body())


def test_the_operators_pause_file_stops_new_scouts_without_a_restart_and_resumes_when_removed(settings):
    """C1-02: `touch /data/PAUSED` is the lever for an abuse run — no env edit, no restart that would kill live scouts."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        live = runs.start_public(SITE, client_ip=VISITOR)
        pause = settings.data_dir / "PAUSED"
        pause.write_text("abuse run, 2026-10-05")
        assert runs.admission_state() == (False, "closing")
        with pytest.raises(RunRefused, match="not starting new scouts") as paused:
            runs.start_public(SITE, client_ip=NEIGHBOUR)
        assert paused.value.code == "at_capacity"
        assert runs.active() == 1 and live is not None              # the running scout is untouched
        pause.unlink()
        assert runs.admission_state() == (True, "ok")
        runs.start_public(SITE, client_ip=NEIGHBOUR)
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_an_unreadable_data_directory_is_not_a_pause_and_does_not_break_admission(settings, monkeypatch):
    """C1-02: the pause file's stat may raise (EACCES); admission must keep answering, as _paused() documents."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        real = Path.exists

        def exists(self: Path) -> bool:
            if self.name == "PAUSED":
                raise PermissionError(13, "denied")
            return real(self)
        monkeypatch.setattr(Path, "exists", exists)
        assert runs.admission_state() == (True, "ok")
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def _two_faults(health) -> None:
    """Two separate incidents: a fault inside ``DEBOUNCE_S`` of the last is the same incident, so the first is moved back."""
    health.fault()
    health.last_fault -= health.DEBOUNCE_S + 1
    health.fault()


def test_a_refused_key_or_an_empty_account_closes_admission_until_the_provider_answers_again(settings, monkeypatch):
    """C1-02, the breaker: two account faults in a row (key refused, out of quota) and no answer between them close a public
    server to new scouts, instead of letting each visitor start a run that fails; an answer, or the cool-down, opens it."""
    from phiuto import llm

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        assert runs.admission_state() == (True, "ok")
        llm.PROVIDER_HEALTH.fault()
        assert runs.admission_state() == (True, "ok")                       # one is a blip
        llm.PROVIDER_HEALTH.last_fault -= llm.ProviderHealth.DEBOUNCE_S + 1
        llm.PROVIDER_HEALTH.fault()
        assert runs.admission_state() == (False, "closing")
        llm.PROVIDER_HEALTH.ok()
        assert runs.admission_state() == (True, "ok")
        _two_faults(llm.PROVIDER_HEALTH)
        assert runs.admission_state() == (False, "closing")
        monkeypatch.setattr(llm.time, "monotonic", lambda: llm.PROVIDER_HEALTH.last_fault + llm.ProviderHealth.COOL_DOWN_S + 1)
        assert runs.admission_state() == (True, "ok")                       # the cool-down lets one through to find out
        control.close()
        await runs.shutdown()

    asyncio.run(body())


@pytest.mark.parametrize("answer, faults", [
    # not the account's: a page's content, a rate limit (pace, not money), a server error, a lost connection
    (lambda r: _provider_error(400, "Your request was rejected as a result of our safety system.", "content_policy_violation"), 0),
    (lambda r: _provider_error(400, "This model's maximum context length is exceeded.", "context_length_exceeded"), 0),
    (lambda r: _provider_error(429, "Rate limit reached for requests", "rate_limit_exceeded"), 0),
    (lambda r: _provider_error(500, "The server had an error", "server_error"), 0),
    # the account's: the key refused, the project out of money
    (lambda r: _provider_error(401, "Incorrect API key provided", "invalid_api_key"), 1),
    (lambda r: _provider_error(429, "You exceeded your current quota", "insufficient_quota"), 1),
])
def test_only_the_accounts_own_faults_count_not_a_pages_or_a_rate_limit(answer, faults):
    """Through the real call path: what a page can make a model call fail with must never be able to close a public server."""
    from phiuto import llm
    from tests.test_llm_hardening import SYS, USER, _llm
    from phiuto.schemas import QuoteCheckOut

    client, _ = _llm(answer)
    with pytest.raises(Exception):
        asyncio.run(client.structured("s", SYS, USER, QuoteCheckOut))
    assert llm.PROVIDER_HEALTH.faults == faults and not llm.PROVIDER_HEALTH.down()


def _provider_error(status: int, message: str, code: str):
    import httpx
    return httpx.Response(status, json={"error": {"message": message, "type": "invalid_request_error", "param": None, "code": code}})


def test_the_health_route_repeats_an_answer_for_a_second_but_a_start_never_uses_it(settings, monkeypatch):
    """pub-04: the anonymous health route runs on the shared event loop and reads spend and storage under the control plane's
    lock; hammering it must not cost a database read each time. A start asks the gate itself, so a cap is never one second
    stale for it."""
    from phiuto import tenancy

    monkeypatch.setattr(tenancy.Runs, "HEALTH_CACHE_S", 1.0)

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        reads: list[int] = []
        original = runs._gate
        runs._gate = lambda visitor, budget: (reads.append(1), original(visitor, budget))[1]
        for _ in range(50):
            assert runs.admission_state_for(VISITOR) == (True, "ok")
        assert len(reads) == 1, "fifty health checks in a row read the database once"
        assert runs.admission_state_for(NEIGHBOUR) == (True, "ok") and len(reads) == 2      # another visitor, another answer
        (settings.data_dir / "PAUSED").write_text("x")
        assert runs.admission_state_for(VISITOR) == (True, "ok")                           # health: up to a second late
        with pytest.raises(RunRefused):
            runs.start_public(SITE, client_ip=VISITOR)                                      # a start: never late
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_public_start_needs_public_mode_and_its_control_plane(settings):
    async def body() -> None:
        control, workspaces = open_tenancy(settings, hosted_config())
        hosted_runs = Runs(workspaces, settings, hosted_config(), control=control)
        with pytest.raises(RuntimeError, match="public"):
            hosted_runs.start_public(SITE, client_ip=VISITOR)
        orphan = Runs(workspaces, settings, public_config())
        with pytest.raises(RuntimeError, match="public"):
            orphan.start_public(SITE, client_ip=VISITOR)
        assert ws_dirs(settings) == []
        workspaces.close_all()
        control.close()

    asyncio.run(body())


# ── what a scout cost, settled once ──────────────────────────────────────────


def test_a_finished_scout_settles_its_metered_cost_exactly_once(small):
    async def body() -> None:
        control, runs = public_runs(small)
        scout = runs.start_public(SITE, client_ip=VISITOR)
        task = runs._live[scout.run_id].task
        await runs.wait(scout.run_id)
        await asyncio.sleep(0)
        with runs.workspaces.reading(ws_of(runs, scout)) as store:
            run = store.get_run(scout.run_id)
        spent = control.spend_today()
        assert run["status"] == "done" and 0 < spent < 4.0
        assert spent >= run["result"]["total_cost_eur"] * tenancy.SETTLE_SAFETY, "never below what it metered"
        runs._finished(scout.run_id, task)                     # the supervisor's own idempotence…
        assert control.settle_spend(scout.run_id, 99.0) is False   # …and the table's: a settled row stays settled
        assert control.spend_today() == spent
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": spent, "settled": True}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_settles_at_the_larger_of_its_meter_and_snapshot_and_with_neither_keeps_its_reservation(settings):
    """Each known figure times ``tenancy.SETTLE_SAFETY`` (1.5): the live meter, else the row's snapshot; the larger
    of the two when both are known. With neither, the reservation stays whole and unsettled."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=1.25))
        metered = runs.start_public(SITE, client_ip=VISITOR)
        store = runs.workspaces.store_for(ws_of(runs, metered))
        store.update_run(metered.run_id, result_json={"leads": [], "total_cost_eur": 0.5})     # an older snapshot
        runs._engine_factory = held()                                                           # no meter at all
        snapshot = runs.start_public(SITE, client_ip=NEIGHBOUR)
        other = runs.workspaces.store_for(ws_of(runs, snapshot))
        other.update_run(snapshot.run_id, result_json={"leads": [], "total_cost_eur": 0.75})
        unknown = runs.start_public(SITE, client_ip="192.0.2.44")                               # and no snapshot
        for scout in (metered, snapshot, unknown):
            assert runs.cancel(ws_of(runs, scout), scout.run_id)
            await runs.wait(scout.run_id)
        await asyncio.sleep(0)
        assert control.spend_today() == pytest.approx(7.0)
        assert control.spend_rows_today() == [{"run_id": metered.run_id, "cost_eur": 1.875, "settled": True},
                                              {"run_id": snapshot.run_id, "cost_eur": 1.125, "settled": True},
                                              {"run_id": unknown.run_id, "cost_eur": 4.0, "settled": False}]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_stopped_by_a_shutdown_still_settles_what_it_spent(settings):
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held(meter_eur=0.8))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id = ws_of(runs, scout)
        await asyncio.sleep(0)
        await runs.shutdown()
        store = Store(settings.data_dir / "ws" / ws_id / "phiuto.sqlite3")
        assert store.get_run(scout.run_id)["status"] == "interrupted"
        store.close()
        assert control.spend_today() == pytest.approx(1.2)                     # 0.8 metered × SETTLE_SAFETY
        control.close()

    asyncio.run(body())


def test_a_scout_that_outlasts_the_shutdown_grace_still_settles_what_it_spent(settings):
    class Deaf(HeldEngine):
        """Unwinds for a while once cancelled, as a Chromium page closing does."""

        async def _body(self) -> None:
            try:
                await asyncio.sleep(3600)
            finally:
                await asyncio.shield(asyncio.sleep(0.3))

    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=lambda s, store: Deaf(s, store, 0.25))
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await asyncio.sleep(0)
        await runs.shutdown(grace_s=0.05)
        assert control.spend_today() == pytest.approx(0.375)                   # 0.25 metered × SETTLE_SAFETY
        await asyncio.sleep(0.4)                                   # it ends later: nothing is counted twice
        assert control.spend_rows_today() == [{"run_id": scout.run_id, "cost_eur": 0.375, "settled": True}]
        control.close()

    asyncio.run(body())


# ── anonymous retention ──────────────────────────────────────────────────────


def test_anonymous_scouts_are_deleted_after_their_retention_but_never_under_a_live_run(settings):
    async def body() -> None:
        clock = Clock(datetime(2026, 8, 1, 12, 0, tzinfo=UTC))
        control, runs = public_runs(settings, public_config(anon_retention_days=30), clock=clock,
                                    engine_factory=held())
        live = runs.start_public(SITE, client_ip=VISITOR)
        live_ws = ws_of(runs, live)
        old_ws, old_run = "e5" * 6, uuid.uuid4().hex[:12]
        runs.workspaces.store_for(old_ws).create_run(old_run, "https://nordlys.example", {})
        old_token, _delete = control.add_public_run(old_run, old_ws)
        clock.advance(days=31)
        young_ws, young_run = "f6" * 6, uuid.uuid4().hex[:12]
        runs.workspaces.store_for(young_ws).create_run(young_run, "https://nordlys.example", {})
        young_token, _delete = control.add_public_run(young_run, young_ws)

        assert await runs.sweep_public() == 1
        assert old_ws not in ws_dirs(settings) and control.public_run(old_token) is None
        assert young_ws in ws_dirs(settings) and control.public_run(young_token) == (young_run, young_ws)
        assert live_ws in ws_dirs(settings) and control.public_run(live.token) == (live.run_id, live_ws)
        # kept on disk while it runs — though its link, past its retention, opens nothing (B2 review access-3)
        assert runs.public_lookup(live.token) is None
        # once it has ended, the next sweep takes it
        assert runs.cancel(live_ws, live.run_id)
        await runs.wait(live.run_id)
        await asyncio.sleep(0)
        assert await runs.sweep_public(clock.now) == 1 and ws_dirs(settings) == [young_ws]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_scout_whose_removal_failed_keeps_its_row_until_a_later_sweep_removes_it(settings, monkeypatch):
    """The id is retired before its directory goes. Read as "already gone", the next sweep dropped the row
    and left the directory — a scout's leads, people's names among them, kept past retention where no
    sweep could ever find them again. The row goes only once the directory has."""
    async def body() -> None:
        clock = Clock(datetime(2026, 8, 1, 12, 0, tzinfo=UTC))
        control, runs = public_runs(settings, clock=clock)
        ws_id, run_id = "e5" * 6, uuid.uuid4().hex[:12]
        store = Store(settings.data_dir / "ws" / ws_id / "phiuto.sqlite3")
        store.create_run(run_id, "https://nordlys.example", {})
        store.close()
        token, _delete = control.add_public_run(run_id, ws_id)
        clock.advance(days=31)
        rmtree, calls = failing_once(PermissionError(13, "Permission denied"))
        monkeypatch.setattr(tenancy.shutil, "rmtree", rmtree)

        assert await runs.sweep_public() == 0
        assert ws_dirs(settings) == [ws_id] and control.public_run(token) == (run_id, ws_id), "the row outlives it"
        with pytest.raises(ValueError):
            runs.workspaces.store_for(ws_id)                   # still retired: nothing writes there meanwhile
        assert await runs.sweep_public() == 1
        assert ws_dirs(settings) == [] and control.public_run(token) is None
        assert calls == [True, True], "tried again, and off the event loop both times"
        assert await runs.sweep_public() == 0
        assert [d["reason"] for d in control.public_deletions_since("2026-01-01")] == ["retention"], "recorded once"
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_a_visitors_delete_runs_off_the_loop_and_can_be_retried_after_a_failed_removal(settings, monkeypatch):
    """The removal an anonymous caller triggers runs in a worker thread: every other request and stream
    goes on meanwhile, and a second delete of the same scout does not race the first. A removal that
    fails says so, keeps the row, and the visitor's retry finishes it."""
    async def body() -> None:
        control, runs = public_runs(settings, engine_factory=held())
        scout = runs.start_public(SITE, client_ip=VISITOR)
        ws_id = ws_of(runs, scout)
        gate = threading.Event()
        rmtree, calls = failing_once(PermissionError(13, "Permission denied"), gate=gate)
        monkeypatch.setattr(tenancy.shutil, "rmtree", rmtree)

        with pytest.raises(PermissionError):
            await runs.delete_public_run(scout.token, scout.delete_token)
        assert runs.active() == 0 and runs.public_lookup(scout.token) == (ws_id, scout.run_id)
        assert ws_dirs(settings) == [ws_id] and control.public_deletions_since("2026-01-01") == [], \
            "nothing is recorded as deleted until it is"

        first = asyncio.create_task(runs.delete_public_run(scout.token, scout.delete_token))
        await until(lambda: len(calls) >= 2, "the retried removal reaching its worker thread")
        # a concurrent delete does not race the first — nor answer as a link that opens nothing, which the site
        # reads as "gone" and drops the owner's delete token for (B2 review access-4)
        with pytest.raises(RunRefused) as busy:
            await runs.delete_public_run(scout.token, scout.delete_token)
        assert busy.value.code == "workspace_busy"
        assert await runs.sweep_public(datetime.now(UTC) + timedelta(days=365)) == 0, "nor does the sweep"
        assert not first.done()
        gate.set()
        assert await first is True
        assert ws_dirs(settings) == [] and runs.public_lookup(scout.token) is None
        assert calls == [True, True]
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def _expired_scout(settings: Settings) -> str:
    """A scout 40 days old on disk and in the control plane, as a server that stopped long ago left it. Returns
    its share token."""
    past = Clock(datetime.now(UTC) - timedelta(days=40))
    control, workspaces = open_tenancy(settings, public_config(), clock=past)
    old_ws, old_run = "a7" * 6, uuid.uuid4().hex[:12]
    workspaces.store_for(old_ws).create_run(old_run, "https://nordlys.example", {})
    token, _delete = control.add_public_run(old_run, old_ws)
    workspaces.close_all()
    control.close()
    return token


def test_the_server_sweeps_expired_scouts_at_boot(settings, serve):
    old_token = _expired_scout(settings)
    client = serve(public_config(), settings_=settings)
    # behind the open port (B1d, audit R9): waited for, with a deadline
    wait_until(lambda: client.app.state.control.public_run(old_token) is None, timeout_s=10)
    assert ws_dirs(settings) == []


def test_a_failing_payload_sweep_does_not_keep_anonymous_scouts_past_their_retention(settings, serve, monkeypatch,
                                                                                    caplog):
    """The two halves of a sweep fail on their own: an error in the payload sweep (here the control plane's
    purge of expired tokens, outside its per-workspace isolation) must not skip the anonymous one, or one
    persistent fault keeps every scout past its retention."""
    old_token = _expired_scout(settings)

    def locked(_self: ControlPlane) -> int:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(ControlPlane, "purge_expired", locked)
    with caplog.at_level(logging.ERROR, logger="phiuto.server"):
        client = serve(public_config(), settings_=settings)
        wait_until(lambda: client.app.state.control.public_run(old_token) is None, timeout_s=10)
    assert ws_dirs(settings) == []
    assert "the retention sweep failed: OperationalError" in caplog.text and "locked" not in caplog.text


# ── the HTTP guards that must not read "not hosted" as "local" ───────────────


def _from(stack: ExitStack, settings: Settings, address: str):
    from starlette.testclient import TestClient

    from phiuto.server import create_app

    app = create_app(settings, public_config())
    app.state.client_ip_header, app.state.allow_lan = "", False       # whatever the developer's shell says
    return stack.enter_context(TestClient(app, base_url=BASE_URL, client=(address, 5555)))


def test_a_public_server_answers_the_internet_and_keeps_every_hosted_guard(settings):
    with ExitStack() as stack:
        internet = _from(stack, settings, VISITOR)
        answered = internet.get("/api/session")
        assert answered.status_code == 200, answered.text            # not 403 peer_refused: it is meant for the internet
        assert answered.json()["authenticated"] is False and "set-cookie" not in answered.headers
        assert answered.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
        assert internet.get("/api/session", headers={"Host": "evil.example"}).status_code == 421
        assert internet.post("/api/runs", json={"website": SITE}).json()["code"] == "csrf_refused"
        # what an anonymous caller is told holds no money and no key, as in hosted mode
        health = internet.get("/api/health").json()
        assert not {"has_key", "budget_eur", "max_minutes", "default_n_leads", "max_n_leads"} & set(health)
        assert "max_budget_eur" not in health["limits"] and "budget_eur" not in health["defaults"]
        assert health["ready"] is True and health["signup"] == "off" and health["mode"] == "public"


def test_a_public_server_refuses_to_boot_on_a_key_the_provider_rejects(settings):
    """The boot key check guards an internet-facing server, whichever mode: an anonymous visitor's first
    scout is the wrong moment to learn the operator's key is dead."""
    import dataclasses

    import httpx
    from starlette.testclient import TestClient

    from phiuto.server import create_app

    def refuse(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}})

    app = create_app(dataclasses.replace(settings, offline=False, openai_api_key=canary_key()), public_config())
    app.state.key_check_client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    with pytest.raises(RuntimeError, match="Public mode cannot start on a key that does not work"):
        with TestClient(app):
            pass


@pytest.mark.parametrize("mode", ["hosted", "public"])
@pytest.mark.parametrize("status", [503, 429, None], ids=["server error", "rate limited", "no network"])
def test_a_provider_that_is_down_or_throttling_does_not_keep_the_server_from_starting(settings, caplog, mode, status):
    """Neither says anything about the key, and the links, results, deletion and sign-in call no provider."""
    import dataclasses

    import httpx
    from starlette.testclient import TestClient

    from phiuto.server import create_app

    def fault(request: httpx.Request) -> httpx.Response:
        if status is None:
            raise httpx.ConnectError("no route", request=request)
        return httpx.Response(status, json={"error": {"message": "try later", "code": "slow_down"}})

    app = create_app(dataclasses.replace(settings, offline=False, openai_api_key=canary_key()),
                     public_config() if mode == "public" else hosted_config())
    app.state.key_check_client = httpx.AsyncClient(transport=httpx.MockTransport(fault))
    with TestClient(app, base_url=BASE_URL) as client:
        assert client.get("/healthz").status_code == 200
    assert "startup key check could not be done" in caplog.text and canary_key() not in caplog.text


def test_the_register_sync_of_a_public_deployment_names_itself_as_the_product(tmp_path: Path, monkeypatch):
    from phiuto.registers_se import sync_user_agent

    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PHIUTO_CONTACT_URL", "https://phiuto.example/bot")
    monkeypatch.delenv("PHIUTO_USER_AGENT", raising=False)
    assert sync_user_agent().startswith("Phiuto/") and "Demo" not in sync_user_agent()


def test_no_route_that_needs_an_account_answers_in_public_mode(settings, serve):
    """Ruling 2. Read as "not hosted", public mode would have handed every caller the synthetic local
    principal — and with it the data dir's own database."""
    client = serve(public_config(), settings_=settings)
    for method, path, body in (("GET", "/api/runs", None), ("GET", "/api/workspace", None),
                               ("POST", "/api/runs", {"website": SITE}), ("GET", "/api/documents", None),
                               ("POST", "/api/auth/login", {"email": "karin@nordlys.example", "password": "x" * 12}),
                               ("POST", "/api/auth/signup", {"email": "karin@nordlys.example", "password": "x" * 12}),
                               ("POST", "/api/auth/logout", None)):
        answered = client.request(method, path, headers=CSRF, json=body)
        assert (answered.status_code, answered.json()) == (404, NO_ACCOUNTS), (method, path)
    assert not settings.db_path.exists() and client.app.state.workspaces.all_ids() == []


def test_the_public_rate_scopes_are_per_address_and_the_deployment_sets_the_start_limits():
    assert auth.PUBLIC_RATE_LIMITS == {"run_start.ip": (5, 3600.0), "run_start_daily.ip": (20, 86_400.0),
                                       "public_erase.ip": (10, 3600.0), "public_miss.ip": (30, 600.0),
                                       "public_events.ip": (20, 60.0), "public_events.run": (120, 60.0),
                                       "public_read.run": (120, 60.0), "public_export.run": (20, 60.0),
                                       "public_sources.run": (120, 60.0),
                                       "public_feedback.run": (60, 600.0),     # the owner's marks, per scout
                                       # booking links (K1)
                                       "book_view.ip": (60, 60.0), "book_report.ip": (10, 3600.0),
                                       "book_report.page": (5, 3600.0), "booking_owner.ip": (30, 3600.0),
                                       "booking_verify.ip": (6, 3600.0),
                                       # K1g M3: a scout's checks an hour, and the minute's calls to Calendly
                                       "booking_verify.run": (6, 3600.0), "booking_verify.calls": (60, 60.0)}
    tuned = public_config(runs_per_ip_hour=3, runs_per_ip_day=9)
    for configured in ("run_start.ip", "run_start_daily.ip"):
        with pytest.raises(TypeError, match="Hosting"):
            auth.rate_limit(configured)            # a route that forgets the deployment fails its first test
    assert auth.rate_limit("run_start.ip", tuned) == (3, 3600.0)
    assert auth.rate_limit("run_start_daily.ip", tuned) == (9, 86_400.0)
    assert auth.rate_limit("public_erase.ip", tuned) == (10, 3600.0)
    assert auth.rate_limit("login.ip", tuned) == auth.RATE_LIMITS["login.ip"]
    with pytest.raises(KeyError):
        auth.rate_limit("run_start.nobody", tuned)
    limiter = auth.RateLimiter(FakeClock())
    limit, per = auth.rate_limit("run_start.ip", tuned)
    rotating = [limiter.allow("run_start.ip", f"2001:db8:0:1::{n:x}", limit=limit, per_seconds=per)[0] for n in range(4)]
    assert rotating == [True, True, True, False], "one /64 is one visitor"


# ── the command line ─────────────────────────────────────────────────────────


@pytest.fixture
def public_env(monkeypatch, tmp_path: Path) -> dict[str, str]:
    values = {**ENV, "PHIUTO_DATA_DIR": str(tmp_path), "PHIUTO_OFFLINE": "1"}
    monkeypatch.setattr(config, "load_env", lambda: dict(values))
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(values))
    return values


def test_serving_public_mode_runs_behind_the_proxy_and_the_terminal_run_is_refused(public_env, monkeypatch, capsys):
    """The per-address limits are keyed by the peer uvicorn reports, which is the reverse proxy unless
    ``--proxy-headers`` rewrites it: served as local mode is, every visitor would share one bucket."""
    import uvicorn

    from phiuto.__main__ import main

    calls: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    # B1d (audit boot-02): uvicorn is handed the value the boot gates checked — Hosting's reading of the operator's
    # environment, backend/.env included — never a second reading of os.environ
    public_env["FORWARDED_ALLOW_IPS"] = "172.30.0.0/24"
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    assert main(["serve"]) == 0
    out = capsys.readouterr().out
    assert calls[0][1]["proxy_headers"] is True and calls[0][1]["forwarded_allow_ips"] == "172.30.0.0/24"
    assert "limit_concurrency" not in calls[0][1], "Guards caps concurrency, and keeps the health probe answering"
    assert calls[0][1]["access_log"] is False and calls[0][1]["timeout_graceful_shutdown"] == 25
    assert "public" in out and "https://api.phiuto.example" in out and "https://phiuto.example" in out
    assert "Sign-up" not in out and service_secret() not in out
    assert main(["run", SITE]) == 2 and "local demo" in capsys.readouterr().err
    assert main(["admin", "workspaces"]) == 2 and "hosted mode only" in capsys.readouterr().err


def test_a_deleted_scout_leaves_nothing_of_what_the_visitor_typed_anywhere_under_the_data_directory(settings):
    """C3-07, the erasure-reach invariant: run a whole scout over the offline fixtures with the visitor's own words in
    it, delete it with the delete secret, and read EVERY file under the data directory (SQLite files, their journals, any
    cache) for those words and for the scout's share token and delete secret. What the control plane keeps of a deletion
    is ids and a reason, never the website or the brief."""
    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3))
        offer = "Offer: erasurecanary compliance software"
        scout = runs.start_public(SITE, client_ip=VISITOR, brief=offer, personas=["Erasurecanary VP Sales"],
                                  signals=["funding"])
        await runs.wait(scout.run_id)
        await asyncio.sleep(0)
        ws = ws_of(runs, scout)
        assert any("erasurecanary" in p.read_bytes().decode("latin-1").lower()
                   for p in (settings.data_dir / "ws" / ws).rglob("*") if p.is_file()), "the control: it IS stored while it lives"
        assert await runs.delete_public_run(scout.token, scout.delete_token) is True
        await asyncio.sleep(0)
        needles = [b"erasurecanary", scout.token.encode(), scout.delete_token.encode()]
        left = [str(p.relative_to(settings.data_dir)) for p in settings.data_dir.rglob("*")
                if p.is_file() and any(n in p.read_bytes().lower() for n in [n.lower() for n in needles])]
        assert left == [], f"a deleted scout's words survive in: {left}"
        assert ws not in ws_dirs(settings) and control.public_run(scout.token) is None
        await runs.shutdown()
        control.close()

    asyncio.run(body())


def test_after_the_cool_down_exactly_one_scout_is_let_through_to_find_out_and_the_rest_stay_refused(monkeypatch):
    from phiuto import llm
    health = llm.ProviderHealth()
    now = [1000.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    assert health.claim_probe() is True and health.probe_at is None             # a healthy account: nobody is a probe
    _two_faults(health)
    assert health.down() and health.claim_probe() is False                      # inside the cool-down: refused
    now[0] += health.COOL_DOWN_S + 1
    assert health.down() is False                                               # asking is free and never takes the slot
    assert health.down() is False
    results = [health.claim_probe() for _ in range(5)]                          # five scouts arrive in the same tick
    assert results == [True, False, False, False, False]
    assert health.down() is True                                                # while the probe is out, the health route says closed
    health.fault()                                                              # the probe found the key still refused
    assert health.down() is True and health.probe_at is None
    now[0] += health.COOL_DOWN_S + 1
    assert health.claim_probe() is True and health.claim_probe() is False       # a new cool-down, a new single probe
    health.ok()                                                                 # the probe's answer closes the breaker at once
    assert health.down() is False and [health.claim_probe() for _ in range(3)] == [True, True, True]


def test_a_probe_that_never_reached_the_provider_does_not_hold_the_door_shut_for_ever(monkeypatch):
    from phiuto import llm
    health = llm.ProviderHealth()
    now = [0.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    _two_faults(health)
    now[0] += health.COOL_DOWN_S + 1
    assert health.claim_probe() is True and health.claim_probe() is False        # that scout was refused elsewhere: no answer, no fault
    now[0] += health.PROBE_TIMEOUT_S + 1
    assert health.claim_probe() is True                                          # the next one becomes the probe


def test_the_admission_lets_one_scout_through_a_cooled_down_breaker_and_refuses_a_second_in_the_same_tick(settings, monkeypatch):
    from phiuto import llm
    from phiuto.tenancy import RunRefused

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        _two_faults(llm.PROVIDER_HEALTH)
        monkeypatch.setattr(llm.time, "monotonic", lambda: llm.PROVIDER_HEALTH.last_fault + llm.ProviderHealth.COOL_DOWN_S + 1)
        runs._admit_public("visitor-a", 0.5)                                    # the probe
        with pytest.raises(RunRefused) as refused:
            runs._admit_public("visitor-b", 0.5)
        from phiuto.tenancy import _PUBLIC_REFUSALS
        assert refused.value.code == _PUBLIC_REFUSALS["closing"][0]
        control.close()
        await runs.shutdown()

    asyncio.run(body())


def test_a_moderation_refusal_opens_the_breaker_at_once_and_only_a_moderation_answer_closes_it(monkeypatch):
    from phiuto import llm
    health = llm.ProviderHealth()
    now = [10.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    health.fault(trips=True)
    assert health.down() and health.sticky
    health.ok()                                   # the Responses endpoint answered: the key works THERE, not at moderation
    assert health.down() and health.faults == health.FAULTS_TO_OPEN
    now[0] += health.COOL_DOWN_S + 1
    assert health.claim_probe() is True           # one probe, after the cool-down
    health.ok()                                   # its first LLM call answers: still not a moderation answer
    assert health.sticky and health.probe_at is not None
    health.fault(trips=True)                      # its moderation check is refused again: a new cool-down, no probe out
    assert health.down() and health.probe_at is None
    now[0] += health.COOL_DOWN_S + 1
    assert health.claim_probe() is True
    health.ok(moderation=True)                    # the moderation endpoint answered
    assert not health.down() and not health.sticky and health.faults == 0


def test_two_calls_of_one_incident_are_one_fault_and_a_later_one_is_another(monkeypatch):
    from phiuto import llm
    health = llm.ProviderHealth()
    now = [0.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    health.fault(); health.fault()                # two concurrent calls of one run, answered 401 together
    assert health.faults == 1 and not health.down()
    now[0] += health.DEBOUNCE_S + 0.1
    health.fault()
    assert health.faults == 2 and health.down()


def test_a_probe_scout_that_ends_without_asking_the_provider_gives_the_probe_back(settings, monkeypatch):
    from phiuto import llm
    from phiuto.tenancy import RunRefused

    async def body() -> None:
        control, runs = public_runs(settings, public_config(max_runs_global=3), engine_factory=held())
        _two_faults(llm.PROVIDER_HEALTH)
        monkeypatch.setattr(llm.time, "monotonic", lambda: llm.PROVIDER_HEALTH.last_fault + llm.ProviderHealth.COOL_DOWN_S + 1)
        token = runs._admit_public("visitor-a", 0.5)
        assert token is not None and llm.PROVIDER_HEALTH.probe_at == token
        with pytest.raises(RunRefused):
            runs._admit_public("visitor-b", 0.5)
        llm.PROVIDER_HEALTH.release_probe(token)        # what start_public's failure path and _finished do
        assert runs._admit_public("visitor-b", 0.5) is not None     # the next visitor is the probe
        llm.PROVIDER_HEALTH.release_probe(12345.0)      # a stamp that is not the current probe's: a no-op
        assert llm.PROVIDER_HEALTH.probe_at is not None
        control.close()
        await runs.shutdown()

    asyncio.run(body())
