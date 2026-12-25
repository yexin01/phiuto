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
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path, PurePosixPath

import pytest

from phiuto import hosting as hosting_module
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
                 "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "PHIUTO_OFFLINE"):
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


def refused_when_set(base: dict[str, str]) -> set[str]:
    """Every variable a server booted from ``base`` refuses once it is set. Read from the code — each name the package
    mentions is set and ``load_hosting`` asked — so that a new refusal cannot be left out of a template unnoticed."""
    source = "".join(p.read_text(encoding="utf-8") for p in Path(hosting_module.__file__).parent.rglob("*.py"))
    named = set(re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b", source))
    named |= {name.upper() for name in hosting_module._PROXY_ENV | hosting_module._NO_PROXY_ENV}
    load_hosting(base)
    refused: set[str] = set()
    for name in sorted(named):
        for value in ("1", "off", "https://elsewhere.example"):      # a flag, a switch turned off, anything read as text
            try:
                load_hosting({**base, name: value})
            except HostingConfigError as exc:
                if any(re.search(rf"\b{name}\b", line) and re.search("must not be set|are not available", line, re.I)
                       for line in str(exc).splitlines()):
                    refused.add(name)
                    break
    return refused


def unnamed(refused: set[str], section: str) -> list[str]:
    return sorted(name for name in refused if not re.search(rf"\b{name}\b", section))


# what both modes are known to refuse: the reading above must at least see these, or it has gone blind
KNOWN_REFUSALS = {"PHIUTO_STEALTH", "PHIUTO_PROXIES", "PHIUTO_PIXELRAG_URL", "PHIUTO_CAPTURE_XHR", "PHIUTO_DOH",
                  "TYPESAFE_API_KEY", "TYPESAFE_BASE_URL", "SCB_API_KEY", "PHIUTO_PEOPLE_PROVIDER", "TREG_TOKEN",
                  "OPENAI_LOG", "NO_PROXY", "HTTPS_PROXY", "OPENAI_BASE_URL", "AZURE_OPENAI_API_KEY",
                  "GOOGLE_MAPS_API_KEY", "LINKUP_API_KEY", "MOJEEK_API_KEY"}


def test_the_hosted_env_example_lists_every_variable_hosted_mode_refuses():
    refused = refused_when_set({"PHIUTO_MODE": "hosted", **SAMPLES, **FLY_SANDBOX_DECISION})
    assert KNOWN_REFUSALS <= refused
    text = HOSTED_ENV_EXAMPLE.read_text(encoding="utf-8")
    assert unnamed(refused, text.partition("── must NOT be set")[2].partition("── required")[0]) == []


def test_the_public_env_example_lists_every_variable_public_mode_refuses():
    refused = refused_when_set({**public_env_example(), **PUBLIC_FILL, **PUBLIC_SUPPLIED_BY_COMPOSE})
    assert KNOWN_REFUSALS | {"PHIUTO_CLIENT_IP_HEADER", "PHIUTO_EXTRA_DNS", "PHIUTO_EXTRA_WAYBACK",
                             "PHIUTO_OSM_PLACES", "PHIUTO_MODERATION"} <= refused
    text = (DEPLOY / "public.env.example").read_text(encoding="utf-8")
    assert unnamed(refused, text.partition("# Must NOT be set")[2].partition("# Format:")[0]) == []


def test_compose_env_file_comment_requires_the_key_instead_of_refusing_it():
    """docker-compose.yml is the RECOMMENDED deploy path (DEPLOY.md) — the one actually measured
    working, unlike fly.toml. Its env_file comment must not send an operator into the restart loop
    hosted mode now produces for the OPPOSITE reason: a missing key, not a present one."""
    text = COMPOSE.read_text(encoding="utf-8")
    assert "refuses to boot with OPENAI_API_KEY" not in text
    assert "clients bring their own" not in text
    assert "OPENAI_API_KEY" in text and "refuses to boot" in text


def public_env_example() -> dict[str, str]:
    """deploy/public.env.example read the way an env file is: KEY=value lines, comments skipped."""
    env: dict[str, str] = {}
    for line in (DEPLOY / "public.env.example").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


# what the operator writes into the example's blanks — the attestation among them: it is their statement, never the
# template's — and what docker-compose.yml's `app` service sets beside the file
PUBLIC_FILL = {"PHIUTO_SECRET": "dummy-" + "x" * 40, "OPENAI_API_KEY": canary_key(),
               "PHIUTO_CLIENT_ORIGIN": "https://example.com", "PHIUTO_PRIVACY_URL": "https://example.com/privacy",
               "PHIUTO_CONTACT_URL": "https://example.com/bot", "PHIUTO_MAX_DAILY_SPEND_EUR": "8",   # the file's own advice: 2 and 8
               "PHIUTO_EGRESS_FIREWALL": "attested"}
PUBLIC_SUPPLIED_BY_COMPOSE = {"PHIUTO_PUBLIC_URL": "https://api.example.com", "PHIUTO_CHROMIUM_SANDBOX": "1",
                              "FORWARDED_ALLOW_IPS": "172.28.0.0/24"}


def test_the_public_env_example_boots_public_mode_once_its_blanks_are_filled():
    """deploy/public.env.example plus what docker-compose.yml itself supplies is everything public mode needs: a
    new refuse-to-boot variable that the example does not name fails here, not on the operator's first boot."""
    env = public_env_example()
    assert env["PHIUTO_MODE"] == "public"
    assert env["PHIUTO_BUDGET_EUR"] == "2", "the example's advised budget is a live line, or the advised ceiling of 8 refuses to boot"
    assert set(PUBLIC_FILL) <= set(env), "the example must name every blank"
    compose = COMPOSE.read_text(encoding="utf-8")
    for name in PUBLIC_SUPPLIED_BY_COMPOSE:
        assert name in compose, f"docker-compose.yml no longer sets {name}"
    hosting = load_hosting({**env, **PUBLIC_FILL, **PUBLIC_SUPPLIED_BY_COMPOSE})
    assert hosting.mode == "public" and hosting.max_daily_spend_eur == 8.0


def test_the_public_env_example_does_not_attest_the_egress_firewall_for_the_operator():
    """PHIUTO_EGRESS_FIREWALL=attested is the operator's word that DEPLOY.md step 9 is in force on THEIR host. A
    template that shipped it filled in satisfied that boot gate for everyone who copied it (review 2026-10-06): the
    line is blank, and the template with every other blank filled is refused for that line alone."""
    env = public_env_example()
    assert env["PHIUTO_EGRESS_FIREWALL"] == ""
    others = {name: value for name, value in PUBLIC_FILL.items() if name != "PHIUTO_EGRESS_FIREWALL"}
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**env, **others, **PUBLIC_SUPPLIED_BY_COMPOSE})
    message = str(refused.value)
    assert message.count("\n  - ") == 1 and "PHIUTO_EGRESS_FIREWALL=attested is required" in message


def test_the_compose_stack_lets_the_mode_be_chosen_and_defaults_to_the_one_it_always_was():
    compose = COMPOSE.read_text(encoding="utf-8")
    assert "PHIUTO_MODE: ${PHIUTO_MODE:-hosted}" in compose


# Every secret the app's settings file may hold. The register-sync sidecar reads the same file and uses none of them:
# its User-Agent comes from registers_se.sync_user_agent(), which catches the refusal its load_hosting() always gets there.
# The list was kept by hand, and PHIUTO_JEV_API_KEY — read by `test-jev` — reached the sidecar from the settings file
# (review 2026-10-07): it is DERIVED now, from every quoted variable name ending in KEY, TOKEN, SECRET or PASSWORD (a
# suffix after it allowed: PHIUTO_SECRET_PREVIOUS) in the modules that read the environment's secrets.
_SECRET_READERS = ("config.py", "hosting.py", "jev.py", "treg.py", "keycheck.py", "__main__.py")
_SECRET_NAME = re.compile(r"""["']([A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*)["']""")
# Read by the code under such a name, and no secret: each may reach the sidecar as the settings file has it, for its reason.
SIDECAR_MAY_KEEP = {"PHIUTO_PROMPT_CACHE_KEY": "an on/off switch for OpenAI's prompt-cache key (env_flag), not a "
                                              "credential, and the sync makes no model call"}
# Blanked as well although no module reads them under such a name: what an operator's settings file may also hold.
SIDECAR_ALSO_BLANKED = ("REDDIT_CLIENT_ID", "BRAVE_API_KEY", "SEARXNG_SECRET")


def secret_variables() -> set[str]:
    return {name for module in _SECRET_READERS
            for name in _SECRET_NAME.findall((BACKEND / "phiuto" / module).read_text(encoding="utf-8"))}


def sidecar_blanked() -> list[str]:
    return sorted((secret_variables() - set(SIDECAR_MAY_KEEP)) | set(SIDECAR_ALSO_BLANKED))


def test_the_secret_variables_are_derived_from_the_code_and_the_allow_list_is_still_true():
    """The anchor under the two tests below: a regex that matched nothing would let every secret through."""
    found = secret_variables()
    assert {"OPENAI_API_KEY", "PHIUTO_SECRET", "PHIUTO_SECRET_PREVIOUS", "TYPESAFE_API_KEY", "PHIUTO_JEV_API_KEY",
            "TREG_TOKEN", "REDDIT_CLIENT_SECRET"} <= found, found
    assert set(SIDECAR_MAY_KEEP) <= found, "an allow-list entry the code no longer reads: delete it"


def test_the_register_sync_sidecar_does_not_receive_the_vendor_secrets_the_app_reads():
    """ops-08: it shares the app's env_file, so each secret is blanked by an `environment:` entry of its own — the
    operator's OpenAI key and PHIUTO_SECRET (and the secrets before it) too, since 2026-10-06: the comment that kept them
    claimed load_hosting() needed them there, and the sync catches that refusal whatever they hold."""
    compose = COMPOSE.read_text(encoding="utf-8")
    block = compose[compose.index("  register-sync:"):compose.index("\nnetworks:")]
    missing = [name for name in sidecar_blanked() if f'{name}: ""' not in block]
    assert not missing, f"the register-sync sidecar receives {missing} from the settings file: blank each in its environment"


@pytest.mark.skipif(shutil.which("docker") is None, reason="needs the docker CLI with its compose plugin")
def test_compose_renders_the_sidecar_without_any_secret_of_the_settings_file(tmp_path):
    """The compose file as Compose itself reads it (`docker compose config`: it renders, it starts nothing and needs no
    daemon), with a settings file that holds every secret: the app gets them, the register-sync sidecar none."""
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode != 0:
        pytest.skip("the docker CLI has no compose plugin")
    secrets_file = tmp_path / "hosted.env"
    values = {name: f"secret-of-{name.lower()}-" + "x" * 32 for name in sidecar_blanked()}
    values["OPENAI_API_KEY"] = canary_key()
    secrets_file.write_text("".join(f"{name}={value}\n" for name, value in values.items())
                            + "PHIUTO_CONTACT_URL=https://example.com/bot\n", encoding="utf-8")
    (tmp_path / "compose.env").write_text("", encoding="utf-8")          # not deploy/.env: the developer's own settings
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", str(tmp_path)),
           "DOCKER_HOST": f"unix://{tmp_path}/no-daemon.sock", "PHIUTO_ENV_FILE": str(secrets_file),
           "PHIUTO_DOMAIN": "api.example.com", "PHIUTO_ACME_EMAIL": "ops@example.com", "SEARXNG_SECRET": "s" * 32}
    rendered = subprocess.run(["docker", "compose", "-f", str(COMPOSE), "--project-directory", str(DEPLOY), "--env-file",
                               str(tmp_path / "compose.env"), "config", "--format", "json"],
                              capture_output=True, text=True, env=env, timeout=120)
    assert rendered.returncode == 0, rendered.stderr
    services = json.loads(rendered.stdout)["services"]
    sidecar, app = services["register-sync"]["environment"], services["app"]["environment"]
    assert app["PHIUTO_SECRET"] == values["PHIUTO_SECRET"] and app["OPENAI_API_KEY"] == canary_key()   # the file reached the stack
    assert {name: sidecar.get(name) for name in sidecar_blanked()} == {name: "" for name in sidecar_blanked()}
    assert not any(value in json.dumps(sidecar) for value in values.values())
    assert sidecar["PHIUTO_CONTACT_URL"] == "https://example.com/bot"                       # what it does need still arrives


# ── where backups go (review 2026-10-07) ─────────────────────────────────────────────────────────────────────────────
# `admin backup` refuses every directory inside the data dir, in every mode — and DEPLOY.md's nightly and pre-upgrade
# backups both wrote to /data/backups/…, inside the volume the compose file sets as PHIUTO_DATA_DIR=/data, while the app
# container's only other writable paths were two tmpfs. The upgrade block then went on to build and `up -d`: an upgrade
# with no backup. The app now gets a host directory at /backups.

def _compose_config(tmp_path: Path, **extra: str) -> dict | None:
    """docker-compose.yml as Compose itself renders it (`docker compose config`: no daemon, nothing started), or ``None``
    when this machine has no docker CLI with its compose plugin."""
    if shutil.which("docker") is None or subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
        return None
    settings = tmp_path / "settings.env"
    settings.write_text("PHIUTO_CONTACT_URL=https://example.com/bot\n", encoding="utf-8")
    (tmp_path / "compose.env").write_text("", encoding="utf-8")          # not deploy/.env: the developer's own settings
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", str(tmp_path)),
           "DOCKER_HOST": f"unix://{tmp_path}/no-daemon.sock", "PHIUTO_ENV_FILE": str(settings),
           "PHIUTO_DOMAIN": "api.example.com", "PHIUTO_ACME_EMAIL": "ops@example.com", "SEARXNG_SECRET": "s" * 32, **extra}
    rendered = subprocess.run(["docker", "compose", "-f", str(COMPOSE), "--project-directory", str(DEPLOY), "--env-file",
                               str(tmp_path / "compose.env"), "config", "--format", "json"],
                              capture_output=True, text=True, env=env, timeout=120)
    assert rendered.returncode == 0, rendered.stderr
    return json.loads(rendered.stdout)


def _app_from_text() -> dict:
    """The app service's mounts, tmpfs and read_only read from the file's text — the fallback without docker. Short
    syntax only, as the file writes them; ``${VAR:-default}`` reads as its default."""
    lines = COMPOSE.read_text(encoding="utf-8").split("\n  caddy:\n")[0].split("\n  app:\n")[1].splitlines()

    def entries(key: str) -> list[str]:
        out = []
        for line in lines[lines.index(f"    {key}:") + 1:]:
            if not line.strip() or line.strip().startswith("#"):
                continue
            if not line.startswith("      - "):
                break
            out.append(re.sub(r"\$\{[A-Z_]+:-([^}]*)\}", r"\1", line.strip()[2:].split(" #")[0].strip()))
        return out

    volumes = []
    for entry in entries("volumes"):
        source, target = entry.split(":")[:2]
        volumes.append({"type": "bind" if source.startswith(("/", ".")) else "volume", "source": source, "target": target})
    return {"volumes": volumes, "tmpfs": entries("tmpfs"), "read_only": "    read_only: true" in "\n".join(lines)}


def test_the_app_container_backs_up_to_a_host_directory_outside_the_data_volume(tmp_path):
    rendered = _compose_config(tmp_path)
    app = rendered["services"]["app"] if rendered else _app_from_text()
    mounts = {volume["target"]: (volume["type"], volume["source"]) for volume in app["volumes"]}
    # the data volume, and the backups: the only two writable paths beside the two tmpfs, as before
    assert mounts == {"/data": ("volume", "phiuto_data"), "/backups": ("bind", "/var/backups/phiuto")}, mounts
    assert app["read_only"] is True and sorted(entry.split(":")[0] for entry in app["tmpfs"]) == ["/home/phiuto", "/tmp"]
    assert not PurePosixPath("/backups").is_relative_to("/data")
    if rendered:                                  # the operator's other disk, through deploy/.env
        moved = _compose_config(tmp_path, PHIUTO_BACKUP_DIR="/mnt/second-disk/phiuto")["services"]["app"]["volumes"]
        assert {"type": "bind", "source": "/mnt/second-disk/phiuto", "target": "/backups"}.items() <= \
            next(volume for volume in moved if volume["target"] == "/backups").items()
        environment = rendered["services"]["app"]["environment"]
        assert environment["PHIUTO_DATA_DIR"] == "/data" and "PHIUTO_BACKUP_DIR" not in environment


def _documented(text: str) -> str:
    stamp = "20261007T020000Z"
    return text.replace("$(date -u +%Y%m%dT%H%M%SZ)", stamp).replace("$STAMP", stamp)


def test_every_backup_command_in_the_guide_is_one_the_cli_accepts_in_the_compose_layout(tmp_path, monkeypatch, capsys):
    """Each `admin backup <dir>` DEPLOY.md tells the operator to run, run through the real CLI with the compose layout
    mapped onto a temporary directory — /data the data dir, /backups the host directory — must back up and exit 0.
    The nightly and the pre-upgrade backups both named /data/backups/…, which the command refuses."""
    import phiuto.config as config
    import phiuto.hosting as hosting_module
    from phiuto.__main__ import main

    from tests.conftest import service_secret
    data, backups = tmp_path / "data", tmp_path / "backups"
    values = {"PHIUTO_MODE": "hosted", "PHIUTO_SECRET": service_secret(), "PHIUTO_PUBLIC_URL": "https://app.example.com",
              "PHIUTO_DATA_DIR": str(data), "PHIUTO_OFFLINE": "1", "OPENAI_API_KEY": canary_key()}
    monkeypatch.setattr(config, "load_env", lambda: dict(values))
    monkeypatch.setattr(hosting_module, "load_env", lambda: dict(values))
    commands = re.findall(r"python -m phiuto admin backup (\S+)", _documented(DEPLOY_MD.read_text(encoding="utf-8")))
    assert len(commands) >= 2, commands                    # the nightly one, and the one before an upgrade
    for given in commands:
        path = PurePosixPath(given)
        assert path.parts[1] == "backups", f"{given}: not the host directory the compose file mounts at /backups"
        assert main(["admin", "backup", str(backups.joinpath(*path.parts[2:]))]) == 0, (given, capsys.readouterr())
        assert (backups.joinpath(*path.parts[2:]) / "control.sqlite3").is_file()
    capsys.readouterr()
    assert main(["admin", "backup", str(data / "backups" / "x")]) == 1      # the old path, refused as it always was
    assert "inside the data directory" in capsys.readouterr().err


def _upgrade_block() -> str:
    section = DEPLOY_MD.read_text(encoding="utf-8").split("## Upgrades, and what happens to runs in flight", 1)[1]
    start = section.index("```bash\n") + len("```bash\n")
    return section[start:section.index("```", start)]


@pytest.mark.skipif(shutil.which("bash") is None, reason="runs the guide's shell lines")
@pytest.mark.parametrize("backup_works", [False, True])
def test_the_upgrade_block_stops_when_its_backup_fails(tmp_path, backup_works):
    """The guide's upgrade lines, run by bash against a stand-in `docker` that records its calls: when the backup fails,
    nothing after it runs — no tag, no build, no `up -d` — and when it succeeds the build follows."""
    block = _upgrade_block()
    assert "docker compose up -d" not in block, "`up -d` must not sit in the block a failed backup is meant to stop"
    lines = block.splitlines()
    chain = "\n".join(lines[next(i for i, line in enumerate(lines) if "admin backup" in line):])
    bin_dir, log = tmp_path / "bin", tmp_path / "calls"
    bin_dir.mkdir()
    fake = bin_dir / "docker"
    fake.write_text("#!/usr/bin/env bash\n"
                    f'printf "%s\\n" "$*" >> "{log}"\n'
                    f'case "$*" in *"admin backup"*) exit {0 if backup_works else 1} ;; esac\n'
                    "exit 0\n", encoding="utf-8")
    fake.chmod(0o755)
    run = subprocess.run(["bash", "-c", chain], capture_output=True, text=True, timeout=60,
                         env={"PATH": f"{bin_dir}:{os.environ.get('PATH', '')}"})
    calls = log.read_text(encoding="utf-8").splitlines()
    assert "admin backup /backups/pre-upgrade-" in calls[0]
    if backup_works:
        assert run.returncode == 0 and any(call.startswith("compose build app") for call in calls), calls
    else:
        assert run.returncode != 0 and calls == calls[:1], f"the upgrade went on after a failed backup: {calls}"


# ── the host egress firewall ─────────────────────────────────────────────────────────────────────

EGRESS_FIREWALL = DEPLOY / "egress-firewall.sh"
# Every range the firewall DROPs, in its order: changing either list is a reviewed change, here too.
DROPPED_V4 = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8", "100.64.0.0/10",
              "0.0.0.0/8", "192.0.0.0/24", "198.18.0.0/15", "224.0.0.0/3"]
DROPPED_V6 = ["fc00::/7", "fe80::/10", "::1/128", "::/128", "::ffff:0:0/96", "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16",
              "ff00::/8"]


def _nat64_local_use(v4: str) -> ipaddress.IPv6Address:
    """``v4`` inside 64:ff9b:1::/48 laid out as RFC 6052 §2.2 has it for a /48: 16 bits, the u octet, 16 bits."""
    whole = int(ipaddress.IPv4Address(v4))
    return ipaddress.IPv6Address(int(ipaddress.IPv6Address("64:ff9b:1::")) | (whole >> 16) << 64 | (whole & 0xFFFF) << 40)


@pytest.mark.skipif(shutil.which("bash") is None, reason="the firewall script is bash")
def test_the_egress_firewall_drops_every_ipv6_spelling_of_the_private_ipv4_ranges(tmp_path):
    """BLOCK6 said the NAT64 prefix was covered and named only the well-known 64:ff9b::/96: RFC 8215's local-use prefix
    64:ff9b:1::/48 carries an IPv4 address just as well (review 2026-10-06). Read from the script's own dry run (no root,
    nothing changed), the ranges it would DROP are exactly the lists above, each a network Python's ipaddress accepts
    with its host bits zero, and every IPv6 form of the metadata, loopback and RFC 1918 addresses falls in one."""
    assert subprocess.run(["bash", "-n", str(EGRESS_FIREWALL)], capture_output=True).returncode == 0
    resolv = tmp_path / "resolv.conf"
    resolv.write_text("nameserver 1.1.1.1\n", encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", ""), "PHIUTO_SUBNETS6": "fd00:1::/64", "PHIUTO_RESOLV_CONF": str(resolv),
           "PHIUTO_DAEMON_JSON": str(tmp_path / "no-daemon.json")}
    dry = subprocess.run(["bash", str(EGRESS_FIREWALL), "--dry-run"], capture_output=True, text=True, env=env, timeout=60)
    assert dry.returncode == 0, dry.stdout + dry.stderr
    dropped = {family: re.findall(rf"(?<!\S){family} PHIUTO-EGRESS \[append\]: -d (\S+) -j DROP", dry.stdout)
               for family in ("iptables", "ip6tables")}
    assert dropped == {"iptables": DROPPED_V4, "ip6tables": DROPPED_V6}
    nets = [ipaddress.ip_network(text, strict=True) for text in DROPPED_V4 + DROPPED_V6]

    def dropped_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        return any(address.version == net.version and address in net for net in nets)

    for v4 in ("169.254.169.254", "127.0.0.1", "10.0.0.1", "192.168.1.1"):
        whole = int(ipaddress.IPv4Address(v4))
        spellings = [ipaddress.IPv4Address(v4), ipaddress.IPv6Address(f"::ffff:{v4}"),
                     ipaddress.IPv6Address(int(ipaddress.IPv6Address("64:ff9b::")) | whole),
                     _nat64_local_use(v4), ipaddress.IPv6Address((0x2002 << 112) | whole << 80)]
        assert all(dropped_address(a) for a in spellings), [str(a) for a in spellings if not dropped_address(a)]
    assert str(_nat64_local_use("169.254.169.254")) == "64:ff9b:1:a9fe:a9:fe00::"
    assert not dropped_address(ipaddress.ip_address("2001:4860:4860::8888"))      # the public internet still answers


def test_the_firewall_header_names_every_range_the_script_drops():
    """The header an operator reads named three IPv6 ranges (fc00::/7, fe80::/10, ::1) and six IPv4 ones while BLOCK6 and
    BLOCK4 dropped nine and ten (review 2026-10-07). Every range of the two arrays — which the dry run above pins — is
    named in the comment above `set -euo pipefail`, whole (0.0.0.0/8 is not found inside 10.0.0.0/8)."""
    text = EGRESS_FIREWALL.read_text(encoding="utf-8")
    header = text[:text.index("\nset -euo pipefail")]
    arrays = {name: re.search(rf"^{name}=\(([^)]*)\)", text, re.M).group(1).split() for name in ("BLOCK4", "BLOCK6")}
    assert arrays == {"BLOCK4": DROPPED_V4, "BLOCK6": DROPPED_V6}
    unnamed = [cidr for cidr in DROPPED_V4 + DROPPED_V6
               if not re.search(rf"(?<![\w:./]){re.escape(cidr)}(?![\w/])", header)]
    assert not unnamed, f"the header of egress-firewall.sh does not name {unnamed}"


def test_the_public_smoke_leg_passes_against_a_real_public_server_and_fails_on_a_leaky_one(tmp_path):
    """deploy/smoke.py's public leg, run for real: a subprocess serving PHIUTO_MODE=public over the offline fixtures, the
    script pointed at it. Then the control: the same script against a LOCAL-mode server (which serves /docs and operator
    facts) must fail, or the leg proves nothing."""
    import socket
    import subprocess
    import sys

    def free_port() -> int:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    from tests.conftest import canary_key
    common = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "PHIUTO_OFFLINE": "1", "PHIUTO_DATA_DIR": str(tmp_path / "d")}
    public = {**common, "PHIUTO_MODE": "public", "PHIUTO_PUBLIC_URL": "https://api.example.com",
              "PHIUTO_SECRET": "dummy-" + "x" * 40, "PHIUTO_PRIVACY_URL": "https://example.com/privacy",
              "PHIUTO_CLIENT_ORIGIN": "https://example.com", "PHIUTO_MAX_DAILY_SPEND_EUR": "40",
              "OPENAI_API_KEY": canary_key(), "PHIUTO_CHROMIUM_SANDBOX": "1", "PHIUTO_EGRESS_FIREWALL": "attested",
              "PHIUTO_CONTACT_URL": "https://example.com/bot", "FORWARDED_ALLOW_IPS": "172.28.0.0/24",
              "PHIUTO_ALLOWED_HOSTS": "127.0.0.1"}

    def smoke_against(env: dict[str, str]) -> subprocess.CompletedProcess:
        port = free_port()
        server = subprocess.Popen([sys.executable, "-m", "phiuto", "serve", "--port", str(port)], env=env, cwd=BACKEND,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return subprocess.run([sys.executable, str(DEPLOY / "smoke.py")], capture_output=True, text=True, timeout=240,
                                  env={**os.environ, "SMOKE_BASE": f"http://127.0.0.1:{port}"})
        finally:
            server.terminate()
            server.wait(timeout=30)

    good = smoke_against(public)
    assert good.returncode == 0 and "SMOKE TEST OK (public)" in good.stdout, good.stdout + good.stderr

    # the control: the leg must be able to FAIL. Fed a server that serves its docs, or an operator fact in /api/health, or a
    # public view with the run id in it, it says so; the same script with its HTTP calls replaced by a leaky server.
    spec = importlib.util.spec_from_file_location("phiuto_smoke", DEPLOY / "smoke.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    assert smoke.public_leg({"accepting": True, "has_key": True}) == 1            # an operator fact in /api/health
    smoke.status_of = lambda method, path, body=None, headers=None: 200            # /docs and friends answer 200
    assert smoke.public_leg({"accepting": True}) == 1


def test_the_public_smoke_leg_needs_the_public_host_and_says_so_when_it_has_none(tmp_path):
    """The real image has no PHIUTO_ALLOWED_HOSTS escape: a public server answers 421 to any Host but PHIUTO_PUBLIC_URL's.
    Inside the container smoke.py reaches it as 127.0.0.1, so without SMOKE_HOST the leg must stop at once and name the
    cause (not wait 30 s and call it 'no answer'), and with SMOKE_HOST it must pass. Found 2026-10-06 running the built image."""
    import socket
    import subprocess
    import sys

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    from tests.conftest import canary_key
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "PHIUTO_OFFLINE": "1", "PHIUTO_DATA_DIR": str(tmp_path / "d"),
           "PHIUTO_MODE": "public", "PHIUTO_PUBLIC_URL": "https://api.example.com", "PHIUTO_SECRET": "dummy-" + "x" * 40,
           "PHIUTO_PRIVACY_URL": "https://example.com/privacy", "PHIUTO_CLIENT_ORIGIN": "https://example.com",
           "PHIUTO_MAX_DAILY_SPEND_EUR": "40", "OPENAI_API_KEY": canary_key(), "PHIUTO_CHROMIUM_SANDBOX": "1",
           "PHIUTO_EGRESS_FIREWALL": "attested", "PHIUTO_CONTACT_URL": "https://example.com/bot",
           "FORWARDED_ALLOW_IPS": "172.28.0.0/24"}
    server = subprocess.Popen([sys.executable, "-m", "phiuto", "serve", "--port", str(port)], env=env, cwd=BACKEND,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = {**os.environ, "SMOKE_BASE": f"http://127.0.0.1:{port}"}
        base.pop("SMOKE_HOST", None)
        bare = subprocess.run([sys.executable, str(DEPLOY / "smoke.py")], capture_output=True, text=True, timeout=60, env=base)
        assert bare.returncode == 1 and "421" in bare.stderr and "SMOKE_HOST" in bare.stderr, bare.stdout + bare.stderr
        hosted = subprocess.run([sys.executable, str(DEPLOY / "smoke.py")], capture_output=True, text=True, timeout=240,
                                env={**base, "SMOKE_HOST": "api.example.com"})
        assert hosted.returncode == 0 and "SMOKE TEST OK (public)" in hosted.stdout, hosted.stdout + hosted.stderr
    finally:
        server.terminate()
        server.wait(timeout=30)


def test_every_deploy_script_parses_and_is_in_the_guides_inventory():
    """A script the operator is told to run on a production host must at least parse, start with a shebang and be named in
    DEPLOY.md's inventory table, or it drifts out of the guide unnoticed (prove-egress.sh and firewall-flow-test.sh were
    added 2026-10-06 and are what the guide's host proofs rest on)."""
    import subprocess
    scripts = sorted(DEPLOY.glob("*.sh"))
    assert {p.name for p in scripts} >= {"egress-firewall.sh", "prove-egress.sh", "firewall-flow-test.sh"}
    guide = DEPLOY_MD.read_text(encoding="utf-8")
    start = guide.index("## What is in `backend/deploy/`")
    inventory = guide[start:guide.index("\n## ", start + 5)]          # the table only: the guide names these scripts elsewhere too
    for script in scripts:
        first = script.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("#!") and "bash" in first, script.name
        assert subprocess.run(["bash", "-n", str(script)], capture_output=True).returncode == 0, f"{script.name} does not parse"
        assert f"`{script.name}`" in inventory, f"{script.name} is not in DEPLOY.md's inventory table"


def test_the_egress_proof_script_refuses_to_run_without_the_stack_instead_of_passing():
    """prove-egress.sh answers PASS or FAIL for a firewall on a running stack. With no root, no Docker or no firewall it
    must stop with status 2 and say why: a proof script that exits 0 when it had nothing to prove is worse than none."""
    import subprocess
    run = subprocess.run(["bash", str(DEPLOY / "prove-egress.sh")], capture_output=True, text=True, timeout=60,
                         env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"})
    assert run.returncode == 2, run.stdout + run.stderr
    assert "prove-egress:" in run.stdout and "PASS" not in run.stdout, run.stdout


def test_the_egress_proof_waits_for_the_xtables_lock_like_the_firewall_script_does():
    """Every iptables call of egress-firewall.sh passes `-w 5`, because dockerd edits the same tables at start. The proof
    script read the chain and the DROP counter without it: a held lock made `iptables -S` fail, and the proof said "no
    PHIUTO-EGRESS chain" (or "no 169.254.0.0/16 DROP rule at all") about a firewall that was in place (review 2026-10-07)."""
    text = (DEPLOY / "prove-egress.sh").read_text(encoding="utf-8")
    calls = re.findall(r"(?<![\w-])iptables\b[^\n|;&]*", re.sub(r"(?m)^\s*#.*$", "", text))
    calls = [c for c in calls if re.match(r"iptables\s+-", c)]            # commands, not the word in an echoed sentence
    assert calls, "no iptables call found: the pattern is stale"
    assert all(re.match(r"iptables\s+-w\s+\d+\s", c) for c in calls), [c for c in calls if not re.match(r"iptables\s+-w\s+\d+\s", c)]


def _load_smoke():
    spec = importlib.util.spec_from_file_location("phiuto_smoke_partway", DEPLOY / "smoke.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    return smoke


def test_the_smoke_test_names_the_address_it_waited_for_not_a_fixed_one(monkeypatch, capsys):
    """"did not answer on 127.0.0.1:8000" was printed whatever SMOKE_BASE said."""
    smoke = _load_smoke()
    monkeypatch.setattr(smoke, "BASE", "http://127.0.0.1:1")                  # nothing listens there
    monkeypatch.setattr(smoke.time, "sleep", lambda s: None)
    assert smoke.main() == 1
    assert "http://127.0.0.1:1" in capsys.readouterr().err


def test_a_request_that_fails_part_way_through_the_smoke_test_is_a_failure_in_a_sentence_not_a_traceback(tmp_path):
    """The polling loops called the server without a net: a 500 after the run had started was an uncaught HTTPError, a
    traceback (which can quote the scout's link) in a CI log instead of "SMOKE TEST FAILED"."""
    import http.server
    import sys
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/api/health":
                self._send(200, {"offline": True, "version": "t"})
            else:
                self._send(500, {"error": "boom"})                              # the run's status poll

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self._send(200, {"run_id": "r1"})

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        run = subprocess.run([sys.executable, str(DEPLOY / "smoke.py")], capture_output=True, text=True, timeout=60,
                             env={**os.environ, "SMOKE_BASE": f"http://127.0.0.1:{server.server_address[1]}"})
    finally:
        server.shutdown()
    assert run.returncode == 1, run.stdout + run.stderr
    assert "SMOKE TEST FAILED" in run.stderr and "500" in run.stderr and "Traceback" not in run.stderr, run.stderr


def test_the_guide_says_the_pre_upgrade_copy_is_not_pruned_and_is_the_operators_to_delete():
    """`--keep-days` removes only directories named like a dated backup. The upgrade block writes /backups/pre-upgrade-<stamp>,
    which that prune never touches, so each upgrade left a full copy of the personal data with no time limit and no word in
    the guide about it (review 2026-10-07). Pinned from the code side: the name is not a stamp, and the guide says so."""
    from phiuto.__main__ import _BACKUP_STAMP
    guide = DEPLOY_MD.read_text(encoding="utf-8")
    block = guide[guide.index("## Upgrades, and what happens to runs in flight"):]
    name = re.search(r"admin backup /backups/(pre-upgrade-)\$\(date", block)
    assert name and not _BACKUP_STAMP.match("pre-upgrade-20261007T120000Z"), "the upgrade block no longer names its copy so"
    assert re.search(r"pre-upgrade-<stamp>.{0,400}never removes it", block, re.S), "the guide does not say the prune skips it"
