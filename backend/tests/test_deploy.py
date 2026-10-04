"""The deployment artefacts under ``backend/deploy/``, checked against the code they configure.

These files are not executed by the test suite and not exercised by any deploy in this repo
(``fly.toml`` has never been run, DEPLOY.md says so), so nothing else notices when one of them
drifts away from ``phiuto/hosting.py``, ``phiuto/auth.py`` or ``phiuto/engine.py``. What is
asserted here is only what can be checked offline: that the documented deploy sequence produces an
environment hosted mode will actually boot with, that the shipped settings do not hand a client
its own rate-limit bucket, and that the operator guide does not describe behaviour the code does
not have.

No network, no key, no container: fly.toml is parsed with ``tomllib`` and the rest is read as text.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from phiuto.auth import login_email_key, rate_limit
from phiuto.hosting import HostingConfigError, load_hosting
from tests.conftest import canary_key

BACKEND = Path(__file__).resolve().parent.parent
DEPLOY = BACKEND / "deploy"
FLY_TOML = DEPLOY / "fly.toml"
DEPLOY_MD = BACKEND / "DEPLOY.md"
HOSTED_ENV_EXAMPLE = DEPLOY / "hosted.env.example"
COMPOSE = DEPLOY / "docker-compose.yml"

# Plausible values for every variable the documented Fly sequence sets, so the sequence can be
# replayed against load_hosting(). A name with no sample here is a deliberate failure: a new
# boot-relevant variable has to be given one, and that is the moment to ask whether the sequence
# still sets everything hosted mode needs.
SAMPLES = {
    "PHIUTO_SECRET": "dummy-" + "x" * 40,           # >= 32 chars, worded so the commit guard sees a placeholder
    "PHIUTO_PUBLIC_URL": "https://app.example.com",
    "PHIUTO_CONTACT_URL": "https://example.com/contact",
    "PHIUTO_TERMS_URL": "https://example.com/terms",
    "PHIUTO_PRIVACY_URL": "https://example.com/privacy",
    "OPENAI_API_KEY": canary_key(),                 # hosted mode now requires the operator's key (docs/adr/0013);
                                                      # canary_key() assembles it at runtime so the commit guard
                                                      # never sees a key-shaped literal in this file
}

# fly.toml ships Chromium's sandbox OFF (its header: whether the sandbox starts inside a Fly microVM is unknown).
# Since B1c REVISION 6 an internet-facing server no longer boots on that silently: it needs PHIUTO_CHROMIUM_SANDBOX=1,
# or =0 with PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1. Writing that decision into fly.toml is the founder's / D1's, not a
# test's; until it is written, the operator adds it — this is the posture fly.toml's header describes.
FLY_SANDBOX_DECISION = {"PHIUTO_CHROMIUM_SANDBOX": "0", "PHIUTO_ACK_UNSANDBOXED_CHROMIUM": "1"}


def fly() -> dict:
    return tomllib.loads(FLY_TOML.read_text(encoding="utf-8"))


def fly_text() -> str:
    return FLY_TOML.read_text(encoding="utf-8")


def documented_secret_names() -> set[str]:
    """The variable names the `fly secrets set` command in fly.toml's header sets, following a
    trailing backslash onto the next comment line — the command is too long for one. PHIUTO_-prefixed
    names plus the one non-PHIUTO secret the command now also sets, OPENAI_API_KEY (docs/adr/0013) —
    named explicitly, not a wildcard, so an unrelated word in the command is still never matched."""
    names: set[str] = set()
    reading = False
    for line in fly_text().splitlines():
        if "fly secrets set" in line or reading:
            names.update(re.findall(r"\b(PHIUTO_[A-Z0-9_]+|OPENAI_API_KEY)=", line))
            reading = line.rstrip().endswith("\\")
    return names


# ── the client-address header ────────────────────────────────────────────────────────────────────

def test_fly_ships_the_client_ip_header_switched_off():
    """Enabled, it lets every caller pick its own bucket for every per-address limit — so it may
    only be turned on after UNKNOWN ON FLY 6 has been tested on staging (DEPLOY.md)."""
    assert "PHIUTO_CLIENT_IP_HEADER" not in fly()["env"]
    # still documented, and still one uncomment away for an operator who ran the staging test
    assert re.search(r"^\s*#\s*PHIUTO_CLIENT_IP_HEADER\s*=", fly_text(), re.M)


def test_fly_does_not_claim_the_per_email_limits_survive_a_forged_header():
    """``login.email`` is keyed by the account AND the caller's /64 (auth.login_email_key), so a
    caller who chooses its own address gets a fresh 10/hour bucket too. Only the address-free
    ``login_any_ip.email`` cap and the per-workspace scopes are independent of the header."""
    assert login_email_key("a@example.com", "198.51.100.1") != login_email_key("a@example.com", "203.0.113.1")
    assert rate_limit("login_any_ip.email")[0] > 0       # keyed by the e-mail alone: the header cannot move it
    assert "per-e-mail and per-workspace limits do not" not in " ".join(fly_text().split())
    assert "login_any_ip.email" in fly_text()


# ── the documented deploy sequence ───────────────────────────────────────────────────────────────

def fly_env() -> dict[str, str]:
    """The environment the documented sequence produces, followed literally: fly.toml's [env] plus every name its
    `fly secrets set` command sets, each given its sample."""
    env = {name: str(value) for name, value in fly()["env"].items()}
    for name in documented_secret_names():
        assert name in SAMPLES, f"{name} has no sample value in this test — add one and re-read the sequence"
        env[name] = SAMPLES[name]
    return env


def test_fly_deploy_sequence_produces_an_environment_hosted_mode_boots_with():
    """Followed literally, `fly secrets set` + [env] must satisfy every refuse-to-boot check but the sandbox
    decision (the test below). The two link variables are the easy ones to forget: without them the Machine never
    turns healthy."""
    hosting = load_hosting({**fly_env(), **FLY_SANDBOX_DECISION})   # raises HostingConfigError listing what is missing
    assert hosting.mode == "hosted"
    assert hosting.terms_url and hosting.privacy_url


def test_fly_as_shipped_is_refused_for_the_sandbox_decision_it_does_not_record_and_nothing_else():
    """A pin, not a goal: fly.toml leaves the sandbox unset, which an internet-facing boot refuses (B1c REVISION 6).
    When fly.toml records a decision, this fails — then delete it and FLY_SANDBOX_DECISION with it."""
    with pytest.raises(HostingConfigError) as refused:
        load_hosting(fly_env())
    message = str(refused.value)
    assert message.count("\n  - ") == 1 and "PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1" in message


def test_hosted_mode_really_refuses_to_boot_without_the_two_links():
    """The anchor under the test above: it would pass vacuously if these ever stopped being required."""
    env = {**fly_env(), **FLY_SANDBOX_DECISION}
    for missing in ("PHIUTO_TERMS_URL", "PHIUTO_PRIVACY_URL"):
        with pytest.raises(HostingConfigError, match=missing):
            load_hosting({k: v for k, v in env.items() if k != missing})


# ── capacity ─────────────────────────────────────────────────────────────────────────────────────

def test_fly_sets_the_concurrency_it_sizes_the_machine_for():
    """The Machine is sized for two concurrent runs; hosting.py defaults to three. A Fly Machine
    has no mem_limit, so the third Chromium is not killed — it takes the Machine down."""
    assert load_hosting({**fly_env(), **FLY_SANDBOX_DECISION}).max_runs_global == 2
    assert fly()["vm"][0]["memory"] == "4gb"


# ── the register-sync sidecar ────────────────────────────────────────────────────────────────────

def register_sync():
    spec = importlib.util.spec_from_file_location("phiuto_register_sync", DEPLOY / "register-sync.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_register_sync_child_can_load_a_hosted_configuration(tmp_path, monkeypatch):
    """The child is ``python -m phiuto.registers_se``, whose ``sync_user_agent`` calls
    ``load_hosting()``. Handed a hosted environment with PHIUTO_SECRET removed, that call cannot
    validate — so a sync would fail on a deployment that names the mode in the shared settings
    file. Whatever the child then does about it, the environment it is given must be loadable."""
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy",
                 "ALL_PROXY", "all_proxy", "PHIUTO_OFFLINE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PHIUTO_MODE", "hosted")
    monkeypatch.setenv("PHIUTO_REGISTER_DIR", str(tmp_path))
    # hosted mode now REQUIRES the operator's key (docs/adr/0013), so it belongs in the simulated
    # deployment environment just like PHIUTO_SECRET does via SAMPLES below — it is no longer one
    # of the names a clean environment must be free of
    monkeypatch.setenv("OPENAI_API_KEY", canary_key())
    for name, value in {**SAMPLES, **FLY_SANDBOX_DECISION}.items():     # the sandbox decision, as above
        monkeypatch.setenv(name, value)

    captured: dict[str, dict[str, str]] = {}

    class FakeChild:
        def __init__(self, argv, cwd=None, env=None):
            captured["env"] = dict(env or {})

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(subprocess, "Popen", FakeChild)
    module = register_sync()
    assert module.sync_once(tmp_path) == 0
    assert load_hosting(captured["env"]).mode == "hosted"


# ── the operator guide ───────────────────────────────────────────────────────────────────────────

def test_deploy_md_does_not_claim_a_cancel_is_logged_at_shutdown():
    """At shutdown the supervisor sets ``handle.shutdown`` precisely so the engine does NOT write
    "Run cancelled." (engine.py: it returns instead) — the client must not read a cancel nobody
    made. The ledger holds the interrupted message alone."""
    text = DEPLOY_MD.read_text(encoding="utf-8")
    assert 'Its log reads "Run cancelled."' not in text
    assert "Interrupted by a server restart" in text


def test_deploy_md_matches_what_fly_toml_ships():
    text = DEPLOY_MD.read_text(encoding="utf-8")
    assert "`fly.toml` sets\n`PHIUTO_CLIENT_IP_HEADER=Fly-Client-IP`" not in text
    assert "PHIUTO_CLIENT_IP_HEADER" in text


def test_hosted_env_example_requires_the_key_instead_of_refusing_it():
    """The template an operator copies to /etc/phiuto/hosted.env (DEPLOY.md step 6). OPENAI_API_KEY
    must sit under '-- required --', never under '-- must NOT be set --': hosted mode now refuses
    to boot WITHOUT it (docs/adr/0013), the opposite of the pre-pivot rule this file used to state.
    Matched with a left boundary so AZURE_OPENAI_API_KEY — a different, still-refused variable that
    merely ends in the same letters — is never mistaken for it."""
    text = HOSTED_ENV_EXAMPLE.read_text(encoding="utf-8")
    must_not_section, _, required_and_after = text.partition("── must NOT be set")[2].partition("── required")
    assert not re.search(r"(?<!AZURE_)\bOPENAI_API_KEY\b", must_not_section)
    assert "OPENAI_API_KEY=" in required_and_after


def test_compose_env_file_comment_requires_the_key_instead_of_refusing_it():
    """docker-compose.yml is the RECOMMENDED deploy path (DEPLOY.md) — the one actually measured
    working, unlike fly.toml. Its env_file comment must not send an operator into the restart loop
    hosted mode now produces for the OPPOSITE reason: a missing key, not a present one."""
    text = COMPOSE.read_text(encoding="utf-8")
    assert "refuses to boot with OPENAI_API_KEY" not in text
    assert "clients bring their own" not in text
    assert "OPENAI_API_KEY" in text and "refuses to boot" in text
