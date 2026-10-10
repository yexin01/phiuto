"""Public mode, task B1c: what a public server refuses to boot on — and the Chromium sandbox rule both internet-facing
modes share (REVISION 6) — what its log may say about a request, how long a request body may take, the one way a
scout's removal ends, the one log line per scout at its start and its end, and the legacy fields of ``/api/health``
(ledger Rulings 18 REVISED, 19, 31, 32, 39, 49, 66, 79; architecture plan WP2; docs/security/HANDOFF-v1-public-mode.md
§2, §3.2(6), §4, §5, §6). The operator's commands and the uvicorn call are tests/test_cli.py's; the number parsers
are tests/test_config.py's.

Offline. No test dials an address: ``hosting.metadata_reachable`` answers "not reachable" for every test
(tests/conftest.py), a test about the tripwire replaces it, and the real probe runs only against a replaced
``socket.create_connection``."""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
import typing
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import BaseModel
from starlette.requests import Request
from starlette.testclient import TestClient

import phiuto.config as config
import phiuto.hosting as hosting_module
import phiuto.server as server
from phiuto.api import middleware
from phiuto.api import documents as api_documents
from phiuto.api import session as api_session
import phiuto.tenancy as tenancy
from phiuto.auth import RateLimiter
from phiuto.config import Settings
from phiuto.control import PUBLIC_DELETED
from phiuto.hosting import Hosting, HostingConfigError, load_hosting
from phiuto.server import create_app
from phiuto.tenancy import open_tenancy
from tests.conftest import BASE_URL, SITE, canary_key, hosted_config, join, service_secret, wait_until
from tests.test_public_mode import small  # noqa: F401  (a fixture)
from tests.test_public_mode import ENV, VISITOR, Clock, held, public_config, public_runs, until

UTC = timezone.utc
REAL_PROBE = hosting_module.metadata_reachable          # bound at import, before conftest replaces it per test
HOSTED_ENV = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": "https://app.phiuto.example",
              "PHIUTO_SECRET": service_secret(), "PHIUTO_TERMS_URL": "https://phiuto.example/terms",
              "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy", "OPENAI_API_KEY": canary_key(),
              "PHIUTO_CHROMIUM_SANDBOX": "1"}
# the two internet-facing modes, each booting as configured: the sandbox rule (REVISION 6) is theirs alike
MODES = {"hosted": HOSTED_ENV, "public": ENV}
ACKNOWLEDGED = "chromium sandbox OFF, acknowledged"


class Probe:
    """Stands in for ``hosting.metadata_reachable``: answers ``reachable`` and counts how often it was asked."""

    def __init__(self) -> None:
        self.reachable, self.calls = False, 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.reachable


@pytest.fixture
def probe(monkeypatch) -> Probe:
    fake = Probe()
    monkeypatch.setattr(hosting_module, "metadata_reachable", fake)
    return fake


def refused(env: dict[str, str]) -> str:
    with pytest.raises(HostingConfigError) as caught:
        load_hosting(env)
    return str(caught.value)


def without(*names: str) -> dict[str, str]:
    return {name: value for name, value in ENV.items() if name not in names}


OFFLINE_BARE = {**without("PHIUTO_CHROMIUM_SANDBOX", "PHIUTO_EGRESS_FIREWALL", "PHIUTO_CONTACT_URL",
                          "PHIUTO_PRIVACY_URL"), "PHIUTO_OFFLINE": "1"}


# ── 1. the boot gates (hosting.load_hosting, public branch) ──────────────────


def test_a_public_server_that_passes_every_gate_boots_after_one_look_at_the_metadata_address(probe):
    hosting = load_hosting(ENV)
    assert hosting.public and hosting.chromium_sandbox and hosting.contact_url == "https://phiuto.example/bot"
    assert hosting.sandbox_off_acknowledged is False
    assert probe.calls == 1, "the tripwire runs once, after the configuration checks pass"


# ── the browser's sandbox, in BOTH internet-facing modes (REVISION 6; audit ssrf-05) ──


@pytest.mark.parametrize("mode", ["hosted", "public"])
@pytest.mark.parametrize("change", [
    {"PHIUTO_CHROMIUM_SANDBOX": ""},                                              # unset: there is no default
    {"PHIUTO_CHROMIUM_SANDBOX": "0"},                                             # off, and nobody said so
    {"PHIUTO_CHROMIUM_SANDBOX": "maybe"},
    {"PHIUTO_CHROMIUM_SANDBOX": "0", "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "yes"},   # the acknowledgement is spelled 1
    {"PHIUTO_CHROMIUM_SANDBOX": "", "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"},      # ... and goes with an explicit 0
    {"PHIUTO_CHROMIUM_SANDBOX": "", "PHIUTO_ACCEPT_UNSANDBOXED_BROWSER": "1"},    # the withdrawn name opens nothing
    {"PHIUTO_CHROMIUM_SANDBOX": "", "PHIUTO_RENDER": "1"},
])
def test_an_internet_facing_server_refuses_to_boot_until_the_sandbox_is_on_or_its_absence_acknowledged(
        probe, mode, change):
    message = refused({**MODES[mode], **change})
    assert message.startswith(f"{mode.capitalize()} mode cannot start:") and message.count("\n  - ") == 1
    assert "PHIUTO_CHROMIUM_SANDBOX=1" in message and "PHIUTO_CHROMIUM_SANDBOX=0" in message
    assert "PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1" in message and "PHIUTO_RENDER=0" in message
    assert "DEPLOY.md step 10" in message and "maybe" not in message
    assert probe.calls == 0, "a configuration that is refused never gets as far as the tripwire"


@pytest.mark.parametrize("mode", ["hosted", "public"])
def test_the_sandbox_on_or_off_by_a_recorded_acknowledgement_boots(probe, mode):
    for on in ("1", "true", " Yes ", "on"):
        hosting = load_hosting({**MODES[mode], "PHIUTO_CHROMIUM_SANDBOX": on})
        assert hosting.mode == mode and hosting.chromium_sandbox and not hosting.sandbox_off_acknowledged, on
    for off in ("0", "false", " No ", "off"):
        if mode == "public":      # decision D2: the public service has no "unsandboxed, acknowledged" posture
            message = refused({**MODES[mode], "PHIUTO_CHROMIUM_SANDBOX": off, "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"})
            assert "Public mode requires Chromium's sandbox" in message and "PHIUTO_RENDER=0" in message, off
            continue
        hosting = load_hosting({**MODES[mode], "PHIUTO_CHROMIUM_SANDBOX": off, "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"})
        assert hosting.mode == mode and not hosting.chromium_sandbox and hosting.sandbox_off_acknowledged, off
    # with the sandbox on there is nothing to acknowledge
    assert not load_hosting({**MODES[mode], "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"}).sandbox_off_acknowledged


@pytest.mark.parametrize("mode", ["hosted", "public"])
def test_a_server_that_renders_nothing_or_serves_offline_fixtures_has_no_chromium_to_sandbox(probe, monkeypatch,
                                                                                            tmp_path, mode):
    """``Settings.render`` is the one door to Chromium on an internet-facing server (``Gateway._fetch_live``'s
    rendering rung; the stealth rung is refused at boot). So the gate stands aside exactly where
    ``config.get_settings`` reads rendering as off, and nowhere else. Offline fixtures fetch and render nothing."""
    bare = {name: value for name, value in MODES[mode].items() if name != "PHIUTO_CHROMIUM_SANDBOX"}
    for render in ("0", "false", "no", "off", "", "maybe", "1", "true", " Yes ", "on"):
        env = {**bare, "PHIUTO_RENDER": render}
        monkeypatch.setattr(config, "load_env", lambda env=env: {**env, "PHIUTO_DATA_DIR": str(tmp_path)})
        if config.get_settings().render:
            assert "PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1" in refused(env), render
            continue
        hosting = load_hosting(env)
        assert hosting.mode == mode and not hosting.chromium_sandbox and not hosting.sandbox_off_acknowledged, render
    offline = load_hosting({**bare, "PHIUTO_OFFLINE": "1"})
    assert offline.mode == mode and not offline.sandbox_off_acknowledged


def test_the_local_demo_boots_whatever_the_sandbox_variables_say(probe):
    for env in ({}, {"PHIUTO_CHROMIUM_SANDBOX": "0"}, {"PHIUTO_CHROMIUM_SANDBOX": "maybe"},
                {"PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"}, {"PHIUTO_CHROMIUM_SANDBOX": "0",
                                                          "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"}):
        hosting = load_hosting(env)
        assert hosting.mode == "local" and not hosting.chromium_sandbox and not hosting.sandbox_off_acknowledged
    assert load_hosting({"PHIUTO_CHROMIUM_SANDBOX": "1"}).chromium_sandbox
    assert probe.calls == 0


@pytest.mark.parametrize("value", ["", "yes", "1", "verified", "attested later"])
def test_a_public_server_refuses_to_boot_until_the_operator_attests_the_egress_firewall(probe, value):
    message = refused({**ENV, "PHIUTO_EGRESS_FIREWALL": value})
    assert "PHIUTO_EGRESS_FIREWALL=attested is required" in message and "DEPLOY.md step 9" in message
    # the reason, in words: the gap the gateway itself documents, and why a public website field makes it matter
    assert "resolve" in message and "again" in message and "stranger" in message


def test_the_attestation_is_read_without_regard_to_case_or_spaces(probe):
    assert load_hosting({**ENV, "PHIUTO_EGRESS_FIREWALL": " Attested "}).public


def test_the_tripwire_refuses_a_host_that_reaches_the_metadata_address(probe):
    probe.reachable = True
    message = refused(ENV)
    assert message.startswith("Public mode cannot start:") and "169.254.169.254" in message
    assert "DEPLOY.md step 9" in message and "PHIUTO_EGRESS_FIREWALL" in message
    assert probe.calls == 1


def test_the_real_probe_counts_only_an_opened_connection_as_reachable(monkeypatch):
    calls: list[tuple] = []

    class Opened:
        closed = False

        def close(self) -> None:
            Opened.closed = True

    def dial(outcome):
        def create_connection(address, timeout=None):
            calls.append((address, timeout))
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        return create_connection

    for failure in (ConnectionRefusedError(), TimeoutError(), OSError(101, "Network is unreachable")):
        monkeypatch.setattr(hosting_module.socket, "create_connection", dial(failure))
        assert REAL_PROBE() is False, failure
    monkeypatch.setattr(hosting_module.socket, "create_connection", dial(Opened()))
    assert REAL_PROBE() is True and Opened.closed, "an opened connection is closed again at once"
    assert set(calls) == {(("169.254.169.254", 80), 1.5)}


def test_a_public_server_on_fly_refuses_to_boot_offline_too(probe):
    message = refused({**ENV, "FLY_APP_NAME": "phiuto-api"})
    assert "public mode is supported on the compose path only" in message and "Fly" in message
    assert "phiuto-api" not in message
    offline = refused({**OFFLINE_BARE, "FLY_APP_NAME": "phiuto-api"})
    assert "compose path only" in offline and offline.count("\n  - ") == 1


@pytest.mark.parametrize("value", ["*", "0.0.0.0/0", "::/0", "127.0.0.1, *", "172.28.0.0/24,::/0", " * "])
def test_a_public_server_refuses_a_proxy_trust_that_believes_every_address(probe, value):
    message = refused({**ENV, "FORWARDED_ALLOW_IPS": value})
    assert "FORWARDED_ALLOW_IPS must not trust every address" in message and "X-Forwarded-For" in message
    assert "172.28.0.0/24" in message, "the message names what the compose file sets"


@pytest.mark.parametrize("value", ["172.28.0.0/24", "10.0.0.0/8, 172.28.0.0/24", "fd00::/8", "172.28.0.5",
                                   "127.0.0.1, 172.28.0.0/24", " 172.28.0.0/24 ", "0.0.0.0/1"])
def test_a_public_server_boots_behind_a_named_proxy_network(probe, value):
    """B1d (audit boot-02): '' and 127.0.0.1 no longer boot (below). What boots names a proxy that is not this
    machine, and ``Hosting.forwarded_allow_ips`` is exactly what uvicorn is then handed (``__main__``). Half the
    address space is not all of it: the gate is about trusting EVERY address (boot-07)."""
    hosting = load_hosting({**ENV, "FORWARDED_ALLOW_IPS": value})
    assert hosting.public and hosting.forwarded_allow_ips == value.strip()


@pytest.mark.parametrize("value, complaint", [
    ("", "PHIUTO_CONTACT_URL is required"),
    ("http://phiuto.example/bot", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("phiuto.example/bot", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("https://phiuto.example/bot (ops)", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("https://phiuto.example/bot;x", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("https://phiuto.example/\r\nX-Evil: 1", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("mailto:", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
    ("https://", "PHIUTO_CONTACT_URL must be an https:// or mailto: address"),
])
def test_a_public_server_refuses_to_boot_without_a_contact_the_crawler_can_carry(probe, value, complaint):
    message = refused({**ENV, "PHIUTO_CONTACT_URL": value})
    assert complaint in message and "User-Agent" in message
    assert "X-Evil" not in message and "(ops)" not in message


@pytest.mark.parametrize("value", ["https://phiuto.example/bot", "mailto:abuse@phiuto.example",
                                   "HTTPS://Phiuto.example/"])
def test_a_contact_address_the_user_agent_can_carry_boots(probe, value):
    assert load_hosting({**ENV, "PHIUTO_CONTACT_URL": value}).contact_url == value


@pytest.mark.parametrize("name", ["PHIUTO_BUDGET_EUR", "PHIUTO_MAX_MINUTES"])
@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "-1", "0", "a lot", "1e999"])
def test_a_public_server_refuses_a_run_envelope_that_is_not_a_finite_number_above_zero(probe, name, value):
    message = refused({**ENV, name: value})
    assert f"{name} must be a number" in message and "above 0" in message
    assert "misconfigured" not in message


def test_the_run_envelope_defaults_boot(probe):
    for env in (ENV, {**ENV, "PHIUTO_BUDGET_EUR": "", "PHIUTO_MAX_MINUTES": ""},
                {**ENV, "PHIUTO_BUDGET_EUR": "2.5", "PHIUTO_MAX_MINUTES": "12"}):
        assert load_hosting(env).public


@pytest.mark.parametrize("change, fits", [
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "10"}, False),                                # 0.25 x 10 = 2.50 < 4.00
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "16"}, True),                                 # 4.00: exactly one scout
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "3", "PHIUTO_MAX_VISITOR_SHARE": "1"}, False),    # the day itself is too small
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "10", "PHIUTO_BUDGET_EUR": "2"}, True),
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "10", "PHIUTO_MAX_BUDGET_EUR": "2"}, True),   # the service clamps the budget
    ({"PHIUTO_MAX_DAILY_SPEND_EUR": "10", "PHIUTO_MAX_VISITOR_SHARE": "0.5"}, True),
])
def test_a_public_server_refuses_to_boot_when_a_visitors_share_cannot_pay_for_one_scout(probe, change, fits):
    """Review B1b concern 1 / peer finding: with share x ceiling below one scout's budget, EVERY visitor is refused
    ``visitor_share`` while health says the service is accepting."""
    env = {**ENV, **change}
    if fits:
        assert load_hosting(env).public
        return
    message = refused(env)
    assert "cannot pay for one scout" in message
    share, ceiling = float(env.get("PHIUTO_MAX_VISITOR_SHARE", "0.25")), float(env["PHIUTO_MAX_DAILY_SPEND_EUR"])
    for number in (f"{share:g}", f"{ceiling:g}", "4.00"):
        assert number in message, number


def test_every_gate_of_a_public_server_is_reported_at_once_and_none_echoes_a_value(probe):
    env = {**without("PHIUTO_CHROMIUM_SANDBOX", "PHIUTO_EGRESS_FIREWALL", "PHIUTO_CONTACT_URL"),
           "FLY_APP_NAME": "phiuto-api", "FORWARDED_ALLOW_IPS": "*", "PHIUTO_BUDGET_EUR": "nan",
           "PHIUTO_MAX_MINUTES": "-3"}
    message = refused(env)
    for name in ("PHIUTO_CHROMIUM_SANDBOX", "PHIUTO_EGRESS_FIREWALL", "PHIUTO_CONTACT_URL", "FLY_APP_NAME",
                 "FORWARDED_ALLOW_IPS", "PHIUTO_BUDGET_EUR", "PHIUTO_MAX_MINUTES"):
        assert name in message, name
    assert message.count("\n  - ") == 7 and probe.calls == 0
    assert "phiuto-api" not in message and "-3" not in message


def test_offline_fixtures_are_exempt_from_the_browser_the_egress_the_contact_and_the_tripwire(probe):
    hosting = load_hosting(OFFLINE_BARE)
    assert hosting.public and hosting.contact_url == "" and hosting.sandbox_off_acknowledged is False
    assert probe.calls == 0, "offline fixtures dial nothing, the metadata address included"
    probe.reachable = True
    assert load_hosting(OFFLINE_BARE).public and probe.calls == 0
    # ... but never from the platform gate, the proxy trust or the envelope
    for change in ({"FLY_APP_NAME": "x"}, {"FORWARDED_ALLOW_IPS": "*"}, {"PHIUTO_BUDGET_EUR": "nan"}):
        assert refused({**OFFLINE_BARE, **change}).count("\n  - ") == 1, change


def test_the_public_gates_leave_a_hosted_server_as_it_was(probe):
    """Only the sandbox rule is both modes' (REVISION 6); HOSTED_ENV answers it."""
    hosting = load_hosting({**HOSTED_ENV, "FLY_APP_NAME": "phiuto-app", "FORWARDED_ALLOW_IPS": "*",
                            "PHIUTO_BUDGET_EUR": "nan"})
    assert hosting.hosted and hosting.contact_url == "" and hosting.chromium_sandbox
    assert probe.calls == 0, "the tripwire is a public-mode gate"


@pytest.mark.parametrize("given, kept", [("", 200), ("50", 50), ("3", 10), ("999999", 10_000), ("nan", 200),
                                         ("lots", 200), ("149", 149), ("150", 150)])
def test_the_connection_limit_of_an_internet_facing_server_is_bounded(probe, given, kept):
    """Clamped in both modes. Nonsense is the default on a hosted server, as every hosted number is; a public one
    refuses it (B1d, audit boot-06: its money and abuse knobs never fall back quietly) — and refuses a limit that
    leaves no room beside the event streams (B1d review M-3): Guards' cap counts every request inside the app, up to
    ``publicplane.LIVE_STREAMS_MAX`` of them open streams, so at 100 the watchers held every place and each start
    answered 503."""
    assert load_hosting({**HOSTED_ENV, "PHIUTO_LIMIT_CONCURRENCY": given}).limit_concurrency == kept
    if given in {"nan", "lots"}:
        assert "PHIUTO_LIMIT_CONCURRENCY must be a whole number above 0" in \
            refused({**ENV, "PHIUTO_LIMIT_CONCURRENCY": given})
        return
    if kept < 150:
        message = refused({**ENV, "PHIUTO_LIMIT_CONCURRENCY": given})
        assert "PHIUTO_LIMIT_CONCURRENCY must be at least 150 in public mode" in message and \
            message.count("\n  - ") == 1, message
        return
    assert load_hosting({**ENV, "PHIUTO_LIMIT_CONCURRENCY": given}).limit_concurrency == kept


# ── B1d: the gates the B1c review found open (audit boot-01 .. boot-07, G3, G4, T-04, T-05) ──


def test_a_public_server_refuses_a_client_address_header_any_caller_could_write(probe):
    """boot-01 / G3: ``auth.client_ip`` believes that header from ANY peer. A public server's peer is the reverse
    proxy (or anyone, without one), so every per-visitor limit would be keyed on a value the visitor writes."""
    message = refused({**ENV, "PHIUTO_CLIENT_IP_HEADER": "Fly-Client-IP"})
    assert "PHIUTO_CLIENT_IP_HEADER must not be set in public mode" in message and "Fly-Client-IP" not in message
    assert message.count("\n  - ") == 1
    assert load_hosting({**ENV, "PHIUTO_CLIENT_IP_HEADER": "  "}).client_ip_header == ""


def test_the_client_address_header_has_one_reader_and_the_app_takes_it_from_there(settings, monkeypatch):
    """Hosting reads PHIUTO_CLIENT_IP_HEADER; create_app takes it from Hosting and nowhere else — so the refusal
    above holds for the app a public server really builds."""
    monkeypatch.setattr(hosting_module, "load_env", lambda: {**ENV, "PHIUTO_CLIENT_IP_HEADER": "X-Real-IP"})
    with pytest.raises(HostingConfigError, match="PHIUTO_CLIENT_IP_HEADER"):
        create_app(settings)
    hosted = load_hosting({**HOSTED_ENV, "PHIUTO_CLIENT_IP_HEADER": " Fly-Client-IP "})
    assert hosted.client_ip_header == "Fly-Client-IP"
    monkeypatch.setattr(server, "load_env", lambda: {"PHIUTO_CLIENT_IP_HEADER": "X-Forged"})
    assert create_app(settings, hosted).state.client_ip_header == "Fly-Client-IP"
    assert create_app(settings, public_config()).state.client_ip_header == ""
    assert load_hosting({"PHIUTO_CLIENT_IP_HEADER": "X-Local"}).client_ip_header == "X-Local", "local reads it too"


@pytest.mark.parametrize("value", ["", "   ", "127.0.0.1", "::1", "127.0.0.1, ::1", "127.0.0.0/8", "localhost",
                                   "172.28.0.0/33", "172.28.0.0/24, edge-proxy", ",,"])
def test_a_public_server_refuses_a_proxy_trust_that_would_make_every_visitor_one(probe, value):
    """boot-02 / G4: unset, empty or loopback-only, uvicorn believes no proxy here, so every visitor arrives as the
    reverse proxy's address — one bucket, one visitor, one live scout for the whole internet. A typo trusts nobody
    for that entry the same way. Named in the sentence; the value is not echoed."""
    message = refused({**ENV, "FORWARDED_ALLOW_IPS": value})
    assert "FORWARDED_ALLOW_IPS" in message and "172.28.0.0/24" in message and message.count("\n  - ") == 1
    for echoed in ("localhost", "edge-proxy", "/33", "127.0.0.0/8"):
        assert echoed not in message, echoed


@pytest.mark.parametrize("value", ["0.0.0.0/1, 128.0.0.0/1", "::/1, 8000::/1", "0.0.0.0/2,64.0.0.0/2,128.0.0.0/1",
                                   "172.28.0.0/24, 0.0.0.0/1, 128.0.0.0/1", "::ffff:0:0/96"])
def test_a_proxy_trust_that_covers_every_address_by_union_is_refused(probe, value):
    """boot-07 / T-05: two halves are the whole — uvicorn trusted every IPv4 peer through 0.0.0.0/1 + 128.0.0.0/1,
    which passed a check for prefix length 0. So is every IPv4 address written as IPv4-mapped IPv6 (a dual-stack
    socket reports an IPv4 peer that way)."""
    message = refused({**ENV, "FORWARDED_ALLOW_IPS": value})
    assert "FORWARDED_ALLOW_IPS must not trust every address" in message and "X-Forwarded-For" in message


def test_the_proxy_trust_is_read_once_and_a_hosted_server_keeps_uvicorns_default(probe):
    """Hosted mode keeps its documented posture (fly.toml: unset, uvicorn's own default, every caller in one
    bucket rather than a header a client can forge) — but through the same one reading."""
    assert load_hosting(HOSTED_ENV).forwarded_allow_ips == "127.0.0.1"
    assert load_hosting({**HOSTED_ENV, "FORWARDED_ALLOW_IPS": " 172.28.0.0/24 "}).forwarded_allow_ips == \
        "172.28.0.0/24"
    assert load_hosting({}).forwarded_allow_ips == "127.0.0.1"


@pytest.mark.parametrize("character", ["(", ")", ";", ",", "\\", '"', " ", "\t", "\x7f", "​", "ø", "ü"])
def test_every_character_that_would_break_the_user_agent_is_refused_in_the_contact(probe, character):
    """T-04 / boot-03: the contact is written into the User-Agent header's comment. Each of the five characters that
    end or split a comment, the whitespace and control checks — and now non-ASCII, which booted and then made every
    scout die of UnicodeEncodeError building its HTTP client."""
    for value in (f"https://phiuto.example/bo{character}t", f"mailto:ops{character}@phiuto.example"):
        message = refused({**ENV, "PHIUTO_CONTACT_URL": value})
        assert "PHIUTO_CONTACT_URL must be an https:// or mailto: address" in message and "ASCII" in message, value
        assert value not in message


def test_a_hosted_server_refuses_a_contact_or_user_agent_its_runs_could_not_send(probe):
    """The same header in hosted mode: an optional contact, and the operator's own ``PHIUTO_USER_AGENT``, must be
    printable ASCII too — or every hosted run dies the same way."""
    assert "PHIUTO_CONTACT_URL" in refused({**HOSTED_ENV, "PHIUTO_CONTACT_URL": "https://phiuto.example/bøt"})
    message = refused({**HOSTED_ENV, "PHIUTO_USER_AGENT": "Phiuto/1.0 (+https://phiuto.example/bøt)"})
    assert "PHIUTO_USER_AGENT must be printable ASCII" in message and "bøt" not in message
    assert load_hosting({**HOSTED_ENV, "PHIUTO_USER_AGENT": "Acme/2.0 (+https://acme.example)"}).hosted


@pytest.mark.parametrize("mode", ["hosted", "public"])
@pytest.mark.parametrize("change, variable", [
    ({"contact_url": "https://phiuto.example/bøt"}, "PHIUTO_CONTACT_URL"),
    ({"user_agent": "Acme/2.0 (+https://acme.example/bøt)"}, "PHIUTO_USER_AGENT"),
    ({"contact": "mailto:öppen@phiuto.example"}, "PHIUTO_CONTACT"),
])
def test_a_server_whose_crawler_could_not_send_its_user_agent_refuses_to_start(settings, mode, change, variable):
    """boot-03's self-test: the lifespan builds the headers a run sends — its User-Agent and the open-data one — and
    encodes them as ASCII, so what the gates above miss (a hand-built Hosting, a Settings field) still stops the boot
    rather than every scout. A public scout never sends the operator's own User-Agent or open-data contact (boot-04),
    so only its contact can break it there."""
    hosting = (public_config if mode == "public" else hosted_config)(
        **{k: v for k, v in change.items() if k == "contact_url"})
    base = dataclasses.replace(settings, **{k: v for k, v in change.items() if k != "contact_url"})
    app = create_app(base, hosting)
    if mode == "public" and variable != "PHIUTO_CONTACT_URL":
        with TestClient(app, base_url=BASE_URL) as client:
            assert client.get("/healthz").status_code == 200
        return
    with pytest.raises(RuntimeError) as failed:
        with TestClient(app, base_url=BASE_URL):
            pass
    assert variable in str(failed.value) and "ASCII" in str(failed.value) and "ø" not in str(failed.value)


def test_a_public_scout_names_itself_with_the_checked_contact_whatever_else_the_environment_says(settings):
    """boot-04: ``PHIUTO_USER_AGENT`` used to replace the product string — and with it the checked contact — and the
    open-data APIs carried ``PHIUTO_CONTACT`` (usually unset: "no contact configured"). A public scout sends ONE
    identity, built from ``PHIUTO_CONTACT_URL``, which the gates checked; hosted keeps the operator's own name."""
    from phiuto import __version__

    named = dataclasses.replace(settings, user_agent="Acme/2.0 (+https://acme.example; respects robots.txt)",
                                contact="")
    per_run = tenancy.run_settings(named, public_config(), settings.data_dir)
    assert per_run.user_agent == f"Phiuto/{__version__} (+https://phiuto.example/bot; respects robots.txt)"
    assert per_run.open_data_user_agent == f"Phiuto/{__version__} (open-data client; https://phiuto.example/bot)"
    assert tenancy.run_settings(named, hosted_config(), settings.data_dir).user_agent == named.user_agent


@pytest.mark.parametrize("mode", ["hosted", "public"])
@pytest.mark.parametrize("name, field", [("PHIUTO_RETENTION_DAYS", "retention_days"),
                                         ("PHIUTO_PAYLOAD_RETENTION_DAYS", "payload_retention_days"),
                                         ("PHIUTO_ANON_RETENTION_DAYS", "anon_retention_days")])
def test_a_retention_of_more_than_a_year_is_refused_before_a_sweep_can_overflow_on_it(probe, mode, name, field):
    """boot-05: a huge value booted, then every sweep raised OverflowError computing its cutoff — and the cached
    pages it should have removed outlived the two days the privacy notice promises."""
    if mode == "hosted" and name == "PHIUTO_ANON_RETENTION_DAYS":
        assert load_hosting({**HOSTED_ENV, name: "99999999"}).hosted, "a hosted server has no anonymous scouts"
        return
    for too_long in ("366", "99999999", "1e9"):
        message = refused({**MODES[mode], name: too_long})
        assert name in message and "365" in message and too_long not in message.replace("365", ""), too_long
    assert getattr(load_hosting({**MODES[mode], name: "365"}), field) == 365


# the public server's money and abuse knobs, and its retention: none falls back to a default quietly (boot-06)
PUBLIC_KNOBS = ["PHIUTO_MAX_VISITOR_SHARE", "PHIUTO_RUNS_PER_IP_HOUR", "PHIUTO_RUNS_PER_IP_DAY",
                "PHIUTO_MAX_BUDGET_EUR", "PHIUTO_MAX_RUN_MINUTES", "PHIUTO_MAX_RUNS", "PHIUTO_LIMIT_CONCURRENCY",
                "PHIUTO_MAX_STORED_SCOUTS", "PHIUTO_MIN_FREE_DISK_MB", "PHIUTO_ANON_RETENTION_DAYS",
                "PHIUTO_RETENTION_DAYS", "PHIUTO_PAYLOAD_RETENTION_DAYS", "PHIUTO_BUDGET_EUR", "PHIUTO_MAX_MINUTES"]
WHOLE_KNOBS = ["PHIUTO_RUNS_PER_IP_HOUR", "PHIUTO_RUNS_PER_IP_DAY", "PHIUTO_MAX_RUNS", "PHIUTO_LIMIT_CONCURRENCY",
               "PHIUTO_MAX_STORED_SCOUTS", "PHIUTO_MIN_FREE_DISK_MB", "PHIUTO_ANON_RETENTION_DAYS",
               "PHIUTO_RETENTION_DAYS", "PHIUTO_PAYLOAD_RETENTION_DAYS"]


@pytest.mark.parametrize("name", PUBLIC_KNOBS)
@pytest.mark.parametrize("value", ["0,5", "10%", "nan", "inf", "-1", "0", "a lot", "1e999"])
def test_a_public_money_or_abuse_knob_refuses_a_value_that_is_not_a_number_above_zero(probe, name, value):
    """'0,5', '10%' and 'nan' became the default without a word while the ceiling beside them refused: a public
    server boots on the numbers the operator wrote or not at all."""
    message = refused({**ENV, name: value})
    assert f"{name} must be a" in message and "above 0" in message and message.count("\n  - ") == 1, message
    for echoed in ("0,5", "10%", "a lot", "1e999"):
        assert echoed not in message


@pytest.mark.parametrize("name", WHOLE_KNOBS)
def test_a_count_is_a_whole_number(probe, name):
    assert f"{name} must be a whole number above 0" in refused({**ENV, name: "2.5"})
    # the request limit has a floor of its own in public mode (M-3, above); 12 is a whole number every other count takes
    assert load_hosting({**ENV, name: "300" if name == "PHIUTO_LIMIT_CONCURRENCY" else "12"}).public


def test_a_public_server_boots_on_every_default(probe):
    hosting = load_hosting({name: value for name, value in ENV.items() if name not in PUBLIC_KNOBS})
    assert (hosting.max_visitor_share, hosting.runs_per_ip_hour, hosting.runs_per_ip_day) == (0.25, 5, 20)
    assert (hosting.max_runs_global, hosting.limit_concurrency, hosting.anon_retention_days) == (3, 200, 30)
    assert (hosting.max_stored_scouts, hosting.min_free_disk_mb) == (5000, 512)


# ── 3. the guards: the unhandled-exception line, and a body's deadline ───────


QUOTED = "a page quoting " + "Anna Svensson"         # built at runtime: the frames show source lines, never this


class _RaisingLimiter(RateLimiter):
    """Raises — as a bug would — inside the REAL public route: its 404 for a token that opens nothing is charged to
    the caller first (``api/deps.scout_not_found``). The guards' own ``allow`` still answers."""

    def charge(self, *args, **kwargs):
        raise RuntimeError(QUOTED)


def _raising_app(settings: Settings) -> TestClient:
    """A public server whose own scout route raises (B2 built it; before, this test stood in with a route of its own
    at the same path), and a mounted app with no route at all."""
    app = create_app(settings, public_config())
    app.state.client_ip_header = ""
    app.state.limiter = _RaisingLimiter()

    async def raw(scope, receive, send) -> None:
        raise RuntimeError(QUOTED)

    app.mount("/raw", raw)
    return TestClient(app, base_url=BASE_URL, raise_server_exceptions=False)


def test_the_unhandled_exception_line_names_the_route_never_the_token_and_cannot_be_forged(settings, caplog):
    """HANDOFF §3.2(6): the line logged the decoded path — the share token of a visitor's link, and a ``%0A``
    that starts a forged line of its own."""
    client, token = _raising_app(settings), uuid.uuid4().hex
    with client, caplog.at_level(logging.ERROR, logger="phiuto.server"):
        for path in (f"/api/public/runs/{token}", "/api/public/runs/abc%0AERROR%20x", f"/raw/runs/{token}/events",
                     "/raw/abc%1B%5B2K%09ERROR%20x"):
            answered = client.get(path)
            assert (answered.status_code, answered.json()["code"]) == (500, "internal_error"), path
    lines = [record.getMessage() for record in caplog.records if record.name == "phiuto.server"]
    assert len(lines) == 4
    for line in lines:
        assert token not in line and "abc\nERROR" not in line and "\x1b" not in line and "\t" not in line
        assert not any(row.startswith("ERROR x") for row in line.splitlines()), line
    assert "unhandled RuntimeError serving GET /api/public/runs/{token}\n" in lines[0]
    assert "unhandled RuntimeError serving GET /api/public/runs/{token}\n" in lines[1]
    assert "unhandled RuntimeError serving GET /raw/runs/:id/events\n" in lines[2], \
        "no route: the run segment is masked"
    # a mount's own pattern stops at a newline, so what reaches one unrouted carries other controls: escaped
    assert "unhandled RuntimeError serving GET /raw/abc\\x1b[2K\\tERROR x\n" in lines[3], lines[3]
    assert "Anna Svensson" not in "".join(lines), "the type and where, never the exception's text"


class _Echo(BaseModel):
    website: str


def _json_app(serve, monkeypatch, *, idle_s: float, deadline_s: float) -> TestClient:
    monkeypatch.setattr(middleware, "JSON_BODY_IDLE_S", idle_s)
    monkeypatch.setattr(middleware, "JSON_BODY_DEADLINE_S", deadline_s)
    client = serve(hosted_config())

    async def echo(body: _Echo) -> dict:
        return {"website": body.website}

    async def then_waits(request: Request) -> dict:
        await request.body()
        after = await request.receive()           # a route that waits for the client to go, after the whole body
        return {"then": after["type"]}

    client.app.add_api_route("/api/echo", echo, methods=["POST"])
    client.app.add_api_route("/api/then-waits", then_waits, methods=["POST"])
    return client


def _scope(method: str, path: str, *, content_type: str = "application/json") -> dict:
    headers = {"host": "127.0.0.1:8000", "x-phiuto-request": "1", "content-type": content_type}
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
            "client": ("198.51.100.7", 50_000), "server": ("127.0.0.1", 8000),
            "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}


async def _drive(app, scope: dict, receive, timeout_s: float = 5.0) -> tuple[int, dict, dict]:
    """With a client timeout (audit T-06): with the body clock removed, a test here FAILS on it instead of hanging."""
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    await asyncio.wait_for(app(scope, receive, send), timeout_s)
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    headers = {k.decode().lower(): v.decode() for k, v in sent[0].get("headers", [])}
    return sent[0]["status"], json.loads(body) if body else {}, headers


def _chunks(*chunks: bytes, then: str = "never", every_s: float = 0.0):
    """A receive() that hands over ``chunks`` (``more_body`` on all but the last when ``then == "end"``), then:
    ``never`` — waits for good; ``drip`` — one byte every ``every_s``, for ever; ``end`` — the body is whole, and
    ``http.disconnect`` follows ``every_s`` later."""
    queue, ended = list(chunks), False

    async def receive() -> dict:
        nonlocal ended
        if queue:
            data = queue.pop(0)
            return {"type": "http.request", "body": data, "more_body": then != "end" or bool(queue)}
        if then == "drip":
            await asyncio.sleep(every_s)
            return {"type": "http.request", "body": b" ", "more_body": True}
        if then == "end" and not ended:
            ended = True
            await asyncio.sleep(every_s)
            return {"type": "http.disconnect"}
        await asyncio.Event().wait()
        raise AssertionError("unreachable")
    return receive


def test_a_json_body_that_stops_arriving_is_refused_408_with_the_security_headers(serve, monkeypatch):
    client = _json_app(serve, monkeypatch, idle_s=0.2, deadline_s=30.0)

    async def stalls():
        started = time.monotonic()
        answer = await _drive(client.app, _scope("POST", "/api/echo"), _chunks(b'{"website": "nord'))
        return answer, time.monotonic() - started

    (status, body, headers), took = client.portal.call(stalls)
    assert (status, body["code"]) == (408, "request_timeout") and body["detail"], body
    assert headers["x-content-type-options"] == "nosniff" and "strict-transport-security" in headers
    assert 0.15 < took < 5, took


def test_a_json_body_that_drips_is_refused_at_its_total_deadline(serve, monkeypatch):
    client = _json_app(serve, monkeypatch, idle_s=0.3, deadline_s=0.6)

    async def drips():
        started = time.monotonic()
        answer = await _drive(client.app, _scope("POST", "/api/echo"), _chunks(b'{"website": "', then="drip",
                                                                                    every_s=0.05))
        return answer, time.monotonic() - started

    (status, body, _headers), took = client.portal.call(drips)
    assert (status, body["code"]) == (408, "request_timeout")
    assert 0.5 < took < 5, "never idle for 0.3 s, so the 0.6 s total deadline is what stopped it"


def test_a_whole_body_is_read_as_before_and_waiting_after_it_has_no_deadline(serve, monkeypatch):
    client = _json_app(serve, monkeypatch, idle_s=0.2, deadline_s=0.4)

    async def calls():
        whole = await _drive(client.app, _scope("POST", "/api/echo"),
                             _chunks(b'{"website": ', b'"nordlys.example"}', then="end", every_s=0.0))
        waits = await _drive(client.app, _scope("POST", "/api/then-waits"),
                             _chunks(b'{"website": "nordlys.example"}', then="end", every_s=0.6))
        return whole, waits

    whole, waits = client.portal.call(calls)
    assert whole[:2] == (200, {"website": "nordlys.example"})
    assert waits[:2] == (200, {"then": "http.disconnect"}), "the disconnect came 0.6 s after a whole body: no 408"


def test_an_upload_keeps_its_own_clock(serve, monkeypatch):
    """PUT /api/documents streams under UPLOAD_IDLE_S and its own byte cap: the JSON deadline does not apply."""
    monkeypatch.setattr(api_documents, "UPLOAD_IDLE_S", 0.5)
    client = _json_app(serve, monkeypatch, idle_s=0.1, deadline_s=0.2)
    karin = join(client, "karin@nordlys.example")
    scope = _scope("PUT", "/api/documents", content_type="application/octet-stream")
    scope["query_string"] = b"name=halv.txt"
    scope["headers"].append((b"cookie", karin.cookie.encode()))

    async def stalls():
        return await _drive(client.app, scope, _chunks(b"Nordlys AB\n"))

    status, body, _headers = client.portal.call(stalls)
    assert (status, body["code"]) == (408, "upload_too_slow")


# ── 5. /api/health (Ruling 31; HANDOFF §5 "Legacy surface") ──────────────────


def test_health_names_the_models_to_the_local_demo_only_and_is_answered_on_the_event_loop(tmp_path, serve):
    assert inspect.iscoroutinefunction(api_session.health), "admission_state is loop-affine (Ruling 31)"
    local = serve(Hosting(), settings_=Settings(offline=True, data_dir=tmp_path / "local")).get("/api/health").json()
    assert local["models"] == {"strong": "auto", "fast": "auto"} and "has_key" in local
    for name, hosting in (("hosted", hosted_config()), ("public", public_config())):
        health = serve(hosting, settings_=Settings(offline=True, data_dir=tmp_path / name)).get("/api/health").json()
        assert health["mode"] == name and "models" not in health, name
        assert "strong" not in str(health) and "gpt" not in str(health), name


# ── the lifespan: the supervisor's clock, and the unsandboxed browser said at every boot ──


def test_the_supervisor_runs_on_the_clock_the_server_was_given(settings, serve):
    """REVISION 3: ``Runs`` was built without ``clock=state.clock``: the boot sweep then judged a scout's age by
    the wall clock while the control plane used the injected one."""
    control, workspaces = open_tenancy(settings, public_config())
    ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
    workspaces.store_for(ws_id).create_run(run_id, f"https://{SITE}/", {})
    token, _delete = control.add_public_run(run_id, ws_id)
    workspaces.close_all()
    control.close()
    month_later = datetime.now(UTC) + timedelta(days=31)
    client = serve(public_config(), settings_=settings, clock=lambda: month_later)
    # the boot sweep runs behind the open port (B1d, audit R9): waited for, with a deadline — on the handle's ROW, which
    # only the sweep removes (the link itself opens nothing past its retention at once: B2 review access-3)
    wait_until(lambda: client.app.state.control.public_run(token) is None, timeout_s=10)
    assert not (settings.data_dir / "ws" / ws_id).exists(), "swept at boot, on the server's clock"


@pytest.mark.parametrize("mode", ["hosted"])      # public no longer accepts the acknowledgement (decision D2)
def test_an_unsandboxed_chromium_the_operator_acknowledged_is_said_at_every_boot(settings, caplog, mode):
    """REVISION 6: one boot line, "chromium sandbox OFF, acknowledged", on every boot of a server that
    ``load_hosting`` let through on the acknowledgement — and on no other boot."""
    acknowledged = dataclasses.replace(
        load_hosting({**MODES[mode], "PHIUTO_CHROMIUM_SANDBOX": "0", "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"}),
        public_url=BASE_URL, allowed_hosts=("127.0.0.1",))
    sandboxed = dataclasses.replace(acknowledged, chromium_sandbox=True, sandbox_off_acknowledged=False)

    def boot(hosting: Hosting) -> None:
        with TestClient(create_app(settings, hosting), base_url=BASE_URL):
            pass

    with caplog.at_level(logging.WARNING, logger="phiuto.server"):
        boot(acknowledged)
        boot(acknowledged)
        boot(sandboxed)
    said = [r for r in caplog.records if ACKNOWLEDGED in r.getMessage()]
    assert len(said) == 2 and {r.levelno for r in said} == {logging.WARNING}
    assert said[0].getMessage().startswith(ACKNOWLEDGED) and "PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1" in said[0].getMessage()


# ── REVISION 5 (a): the one way a scout's removal ends ───────────────────────


@pytest.fixture
def plane(settings):
    control, workspaces = open_tenancy(settings, public_config())
    yield control, workspaces
    workspaces.close_all()
    control.close()


def _scout(control, workspaces) -> tuple[str, str, str]:
    ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
    workspaces.store_for(ws_id).create_run(run_id, f"https://{SITE}/", {})
    token, _delete = control.add_public_run(run_id, ws_id)
    store = workspaces.retire(ws_id)
    if store is not None:
        store.close()
    return token, run_id, ws_id


@pytest.mark.parametrize("reason, actor", [("owner", "visitor"), ("retention", "retention"),
                                           ("takedown", "operator"), ("reapplied", "operator")])
def test_every_scout_removal_ends_the_same_way_and_says_who_removed_it(settings, plane, reason, actor):
    control, workspaces = plane
    token, run_id, ws_id = _scout(control, workspaces)
    tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason=reason)
    assert not (settings.data_dir / "ws" / ws_id).exists() and control.public_run(token) is None
    assert [(a["actor"], a["action"], a["detail"]) for a in control.recent_audit(ws_id)] == \
        [(actor, PUBLIC_DELETED, {"run_id": run_id, "reason": reason})]


def test_a_removal_whose_directory_would_not_go_keeps_the_row_and_records_nothing(settings, plane, monkeypatch):
    control, workspaces = plane
    token, run_id, ws_id = _scout(control, workspaces)

    def refuse(*_args, **_kwargs):
        raise PermissionError("read-only volume")

    monkeypatch.setattr(shutil, "rmtree", refuse)
    with pytest.raises(OSError):
        tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason="takedown")
    assert control.public_run(token) == (run_id, ws_id), "the row is how a retry finds the directory again"
    assert control.recent_audit(ws_id) == []
    monkeypatch.undo()
    tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason="takedown")
    assert control.public_run(token) is None and len(control.recent_audit(ws_id)) == 1


def test_a_removal_needs_the_workspace_retired_first(plane):
    control, workspaces = plane
    ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
    workspaces.store_for(ws_id).create_run(run_id, f"https://{SITE}/", {})
    with pytest.raises(ValueError, match="retire"):
        tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason="takedown")


def test_a_removal_whose_record_cannot_be_written_keeps_its_row_so_a_retry_finishes_it(settings, plane, monkeypatch,
                                                                                     caplog):
    """B1d (audit R1) — the new contract. The row and its ``public_run.deleted`` record were two autocommit
    statements, and a failed record was swallowed: the scout gone with nothing a restored backup could be checked
    against. Now they are ONE transaction — neither, or both — the error is raised to whoever removes (a sweep catches
    it per scout), the row stays so the next attempt finds the scout, and only a removal that was recorded writes its
    ``scout_deleted`` line, ids only, to the scouts log outside control.sqlite3 — the one record a restore of that
    database cannot roll back."""
    control, workspaces = plane
    token, run_id, ws_id = _scout(control, workspaces)
    real = control.audit

    def locked(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked by Karin Lindqvist")

    monkeypatch.setattr(control, "audit", locked)
    with caplog.at_level(logging.INFO, logger="phiuto.scouts"), pytest.raises(sqlite3.OperationalError):
        tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason="owner")
    assert control.public_run(token) == (run_id, ws_id), "the row outlives a record that failed: the retry finds it"
    assert not (settings.data_dir / "ws" / ws_id).exists(), "the directory had gone first"
    assert control.recent_audit(ws_id) == [] and _scout_lines(caplog) == []
    monkeypatch.setattr(control, "audit", real)
    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        tenancy.finish_scout_removal(workspaces, control, ws_id, run_id, reason="owner")
    assert control.public_run(token) is None
    assert [(a["actor"], a["detail"]) for a in control.recent_audit(ws_id)] == \
        [("visitor", {"run_id": run_id, "reason": "owner"})]
    assert _scout_lines(caplog) == [f"scout_deleted run={run_id} workspace={ws_id} reason=owner"]
    assert token not in caplog.text and "Lindqvist" not in caplog.text


def test_the_row_and_its_record_go_in_one_transaction(plane):
    """R1 at the control plane: the delete of a handle and its audit row commit together."""
    control, workspaces = plane
    token, run_id, ws_id = _scout(control, workspaces)
    assert control.remove_public_run(run_id, ws_id, actor="operator", reason="takedown") is True
    assert control.public_run(token) is None and len(control.recent_audit(ws_id)) == 1
    assert control.remove_public_run(run_id, ws_id, actor="operator", reason="takedown") is False, "no row: said so"
    assert len(control.recent_audit(ws_id)) == 2, "and still recorded: a takedown of what a restore brought back"


def _expired(control, workspaces, settings, count: int) -> list[tuple[str, str, str]]:
    made = []
    for _ in range(count):
        ws_id, run_id = workspaces.unused_id(), uuid.uuid4().hex[:12]
        workspaces.store_for(ws_id).create_run(run_id, f"https://{SITE}/", {})
        token, _delete = control.add_public_run(run_id, ws_id)
        made.append((token, run_id, ws_id))
    workspaces.close_all()
    return made


def test_one_scout_the_sweep_cannot_remove_does_not_stop_the_sweep_of_the_others(settings, monkeypatch, caplog):
    """R1: a database error on one scout aborted the whole anonymous sweep, every later scout kept past retention."""
    clock = Clock(datetime(2026, 8, 1, 12, 0, tzinfo=UTC))
    control, runs = public_runs(settings, clock=clock)
    (ta, _ra, _wa), (tb, rb, wb), (tc, _rc, _wc) = _expired(control, runs.workspaces, settings, 3)
    clock.advance(days=31)
    real = control.remove_public_run

    def locked(run_id: str, *args, **kwargs):
        if run_id == rb:
            raise sqlite3.OperationalError("database is locked")
        return real(run_id, *args, **kwargs)

    monkeypatch.setattr(control, "remove_public_run", locked)

    async def sweep() -> int:
        return await runs.sweep_public()

    with caplog.at_level(logging.ERROR, logger="phiuto.tenancy"):
        assert asyncio.run(sweep()) == 2
    assert control.public_run(ta) is None and control.public_run(tc) is None
    assert control.public_run(tb) == (rb, wb), "kept, so the next sweep finds it"
    assert f"workspace {wb} could not be deleted by the anonymous retention sweep (OperationalError)" in caplog.text
    monkeypatch.setattr(control, "remove_public_run", real)
    assert asyncio.run(sweep()) == 1 and control.public_run(tb) is None
    control.close()


def _age(path, days: float) -> None:
    then = time.time() - days * 86_400
    for entry in [path, *path.iterdir()]:
        os.utime(entry, (then, then))


def test_the_sweep_removes_a_workspace_directory_no_scout_points_to_once_it_is_a_retention_old(settings, caplog):
    """R7: a directory whose handle row is gone — a crash between the two, a restore of the volume without the
    control database — was never removed: no row, so no sweep could find it, and its pages stayed for good. Removed
    once it is older than one retention period, counted in the log, never a hosted workspace and never a young one
    (a scout being started has its directory a moment before its row)."""
    control, runs = public_runs(settings)
    workspaces = runs.workspaces
    ((token, run_id, kept_ws),) = _expired(control, workspaces, settings, 1)
    old_orphan, young_orphan = "0a" * 6, "0b" * 6
    for ws_id in (old_orphan, young_orphan):
        workspaces.store_for(ws_id).create_run(uuid.uuid4().hex[:12], f"https://{SITE}/", {})
    account = control.create_workspace("Nordlys AB").id
    workspaces.store_for(account)
    workspaces.close_all()
    for ws_id in (old_orphan, account, kept_ws):
        _age(settings.data_dir / "ws" / ws_id, 40)
    with caplog.at_level(logging.WARNING, logger="phiuto.tenancy"):
        assert asyncio.run(runs.sweep_public()) == 0, "its own scout is young by its row, whatever its directory's age"
    left = sorted(p.name for p in (settings.data_dir / "ws").iterdir())
    assert left == sorted([young_orphan, account, kept_ws]), left
    assert control.public_run(token) == (run_id, kept_ws)
    assert "1 workspace director" in caplog.text and old_orphan not in caplog.text
    control.close()


# ── B1d, audit R9: what is stored bounds new scouts, and the boot sweep runs behind the open port ──


def test_a_full_store_or_a_full_disk_refuses_new_scouts_for_storage_as_health_says(settings, monkeypatch):
    from phiuto.publicplane import AdmissionReason
    from phiuto.publicview import PUBLIC_VOCAB
    from phiuto.tenancy import RunRefused

    assert "storage" in typing.get_args(AdmissionReason) and PUBLIC_VOCAB["storage"]
    control, runs = public_runs(settings, public_config(max_stored_scouts=2), engine_factory=held())

    async def scenario() -> None:
        runs.start_public(SITE, client_ip=VISITOR)
        assert runs.admission_state() == (True, "ok")
        runs.start_public(SITE, client_ip="198.51.100.7")
        assert runs.admission_state() == (False, "storage")
        assert runs.admission_state_for("192.0.2.1") == (False, "storage")
        with pytest.raises(RunRefused) as refused:
            runs.start_public(SITE, client_ip="192.0.2.1")
        assert (refused.value.code, refused.value.message) == ("at_capacity", PUBLIC_VOCAB["storage"])
        await runs.shutdown()

    asyncio.run(scenario())
    control.close()
    control, runs = public_runs(settings, public_config(min_free_disk_mb=512))
    monkeypatch.setattr(tenancy.shutil, "disk_usage", lambda _path: SimpleNamespace(total=10 << 30, used=0,
                                                                                  free=100 << 20))
    assert runs.admission_state() == (False, "storage"), "100 MB free, under the 512 MB floor"
    control.close()


def test_health_and_the_start_route_say_storage(settings, serve, monkeypatch):
    client = serve(public_config(), settings_=settings, engine_factory=held())
    monkeypatch.setattr(tenancy.shutil, "disk_usage", lambda _path: SimpleNamespace(total=10 << 30, used=0, free=0))
    health = client.get("/api/health").json()
    assert (health["accepting"], health["reason"]) == (False, "storage")
    started = client.post("/api/public/runs", json={"website": SITE}, headers={"X-Phiuto-Request": "1"})
    assert (started.status_code, started.json()["code"]) == (429, "at_capacity") and "Retry-After" in started.headers


def test_the_boot_sweep_runs_behind_the_open_port_so_a_large_store_cannot_delay_readiness(settings, serve,
                                                                                         monkeypatch):
    """R9: the sweep at boot walked every stored scout — three passes, milliseconds each — BEFORE the port opened,
    and nothing bounded their number. It runs in the background now: the server answers while it is still going."""
    swept, release = threading.Event(), threading.Event()
    real = server._sweep_once

    def slow(app):
        release.wait(10)
        try:
            return real(app)
        finally:
            swept.set()

    monkeypatch.setattr(server, "_sweep_once", slow)
    started = time.monotonic()
    client = serve(public_config(), settings_=settings)
    assert time.monotonic() - started < 5, "the lifespan did not wait for the sweep"
    assert client.get("/healthz").json() == {"ok": True} and not swept.is_set()
    release.set()
    assert swept.wait(10), "and the sweep still ran"


def test_a_row_that_names_no_workspace_is_removed_and_recorded_without_touching_a_directory(settings, plane):
    control, workspaces = plane
    run_id = uuid.uuid4().hex[:12]
    token, _delete = control.add_public_run(run_id, "not-an-id")
    (settings.data_dir / "keep").mkdir()
    tenancy.finish_scout_removal(workspaces, control, "not-an-id", run_id, reason="retention")
    assert control.public_run(token) is None and (settings.data_dir / "keep").is_dir()
    assert control.recent_audit("not-an-id")[0]["detail"] == {"run_id": run_id, "reason": "retention"}


# ── REVISION 4: one line per scout at its start and at its end ───────────────


def _scout_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "phiuto.scouts"]


def test_a_scout_is_logged_when_it_starts_and_when_it_ends_by_its_run_id_and_numbers_only(small, caplog):
    control, runs = public_runs(small)

    async def scenario():
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await runs.wait(scout.run_id)
        return scout

    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        scout = asyncio.run(scenario())
    lines = _scout_lines(caplog)
    assert len(lines) == 2, lines
    assert lines[0] == f"scout_started run={scout.run_id} reserved_eur=4.00"
    finished = re.fullmatch(rf"scout_finished run={scout.run_id} status=done settled_eur=(\d+\.\d\d) "
                            r"seconds=(\d+\.\d)", lines[1])
    assert finished, lines[1]
    row = next(r for r in control.spend_rows_today() if r["run_id"] == scout.run_id)
    assert float(finished.group(1)) == pytest.approx(row["cost_eur"], abs=0.005)
    for secret in (scout.token, scout.delete_token, VISITOR, runs._visitor_tag(VISITOR), SITE, "nordlys"):
        assert secret not in " ".join(lines), secret
    control.close()


def test_a_scout_whose_cost_nobody_knows_is_logged_with_its_reservation_standing(settings, caplog):
    """A scout the shutdown interrupted before any meter or snapshot existed: its reservation stays whole, and its
    line says so rather than printing a cost of zero."""
    control, runs = public_runs(settings, engine_factory=held())

    async def scenario():
        scout = runs.start_public(SITE, client_ip=VISITOR)
        await asyncio.sleep(0)
        await runs.shutdown(grace_s=1.0)
        return scout

    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        scout = asyncio.run(scenario())
    lines = _scout_lines(caplog)
    assert len(lines) == 2 and lines[1].startswith(f"scout_finished run={scout.run_id} status=interrupted "
                                                    "settled_eur=none reserved_eur=4.00 seconds="), lines
    control.close()


def test_a_scout_taken_off_the_books_is_logged_once_and_its_later_end_adds_nothing(settings, caplog):
    """The watchdog abandons a scout whose teardown hangs: that is where its line is written; its task ending later
    (after the release) finds nothing to log."""
    from tests.test_public_admission import Hung

    hosting = public_config(max_minutes=0.001, watchdog_grace_s=0.05, watchdog_abandon_s=0.1)
    control, runs = public_runs(settings, hosting, engine_factory=lambda s, store: Hung(s, store))

    async def scenario():
        scout = runs.start_public(SITE, client_ip=VISITOR)
        engine = runs._live[scout.run_id].engine
        try:
            await until(lambda: scout.run_id not in runs._live, "the supervisor abandoning the scout")
        finally:
            engine.release.set()
        await until(lambda: not runs._off_books, "the hung task ending")
        return scout

    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        scout = asyncio.run(scenario())
    lines = _scout_lines(caplog)
    assert len(lines) == 2 and lines[1].startswith(f"scout_finished run={scout.run_id} status=cancelled "
                                                    "settled_eur=none reserved_eur=4.00"), lines
    control.close()


def test_a_start_that_failed_logs_neither_a_start_nor_an_end(settings, monkeypatch, caplog):
    """Its task existed and was cancelled before its first step, and its done-callback ran as any run's does: it
    must not log the end of a scout whose start was never logged — nor a cost for one that was never a scout."""
    control, runs = public_runs(settings, engine_factory=held())

    def locked(*_args) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(control, "add_public_run", locked)

    async def scenario():
        with pytest.raises(sqlite3.OperationalError):
            runs.start_public(SITE, client_ip=VISITOR)
        await until(lambda: not runs._live, "the cancelled task's done-callback")

    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        asyncio.run(scenario())
    assert _scout_lines(caplog) == []
    control.close()


def test_scout_lines_are_written_for_public_scouts_only(settings, caplog):
    from phiuto.models import RunOptions
    from phiuto.tenancy import LOCAL, Runs, Workspaces

    runs = Runs(Workspaces(settings, Hosting()), settings, Hosting(), engine_factory=held())

    async def scenario():
        run_id = runs.start(LOCAL, SITE, RunOptions())
        runs.cancel(LOCAL, run_id)
        await runs.wait(run_id)

    with caplog.at_level(logging.INFO, logger="phiuto.scouts"):
        asyncio.run(scenario())
    assert _scout_lines(caplog) == []
    runs.workspaces.close_all()


def test_the_scout_lines_are_written_by_the_logger_the_serve_command_turns_on():
    assert tenancy.scout_log.name == "phiuto.scouts"
