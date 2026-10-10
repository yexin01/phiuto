"""``python -m phiuto doctor``: the first-run risks of the 2026-10-06 audit, said before they bite. Offline, no key, no browser
needed: the browser lookup is injected."""

from __future__ import annotations

import asyncio
import os
import sqlite3
from datetime import date, timedelta

import httpx
import pytest

import phiuto.config as config
import phiuto.hosting as hosting_module
from phiuto import doctor
from phiuto.__main__ import main
from phiuto.config import Settings
from phiuto.doctor import FAIL, OK, WARN
from tests.conftest import canary_key, service_secret


@pytest.fixture(autouse=True)
def env_file(tmp_path_factory, monkeypatch):
    """The doctor reads settings as the server does — ``config.load_env``: the environment, then backend/.env and the
    repository's .env — so every test here gets an empty stand-in for both directories, and a developer's own .env
    decides nothing. A test that needs one writes the returned backend/.env."""
    root = tmp_path_factory.mktemp("envfiles")
    (root / "backend").mkdir()
    monkeypatch.setattr(config, "REPO_ROOT", root)
    monkeypatch.setattr(config, "BACKEND_DIR", root / "backend")
    return root / "backend" / ".env"


def _settings(tmp_path, **kw) -> Settings:
    base = dict(data_dir=tmp_path, openai_api_key="sk-" + "a" * 40, contact="https://phiuto.example/contact", registers=True)
    base.update(kw)
    return Settings(**base)


def _by_name(checks):
    return {c.name: c for c in checks}


def _index(tmp_path, days_old: int) -> None:
    from phiuto.registers_se import DB_NAME
    con = sqlite3.connect(tmp_path / DB_NAME)
    con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute("INSERT INTO meta VALUES ('synced_at', ?)", ((date.today() - timedelta(days=days_old)).isoformat(),))
    con.commit()
    con.close()


def test_a_missing_key_fails_and_offline_needs_none(tmp_path):
    assert _by_name(doctor.run(_settings(tmp_path, openai_api_key=""), executable_path=lambda: ""))["OpenAI key"].level == FAIL
    assert _by_name(doctor.run(_settings(tmp_path, openai_api_key="", offline=True)))["OpenAI key"].level == OK
    assert "sk-" not in doctor.render(doctor.run(_settings(tmp_path), executable_path=lambda: ""))        # a key is never printed


@pytest.mark.parametrize("age, level", [(3, OK), (20, WARN), (40, WARN)])
def test_the_register_index_age_is_graded(tmp_path, age, level):
    _index(tmp_path, age)
    check = _by_name(doctor.run(_settings(tmp_path), executable_path=lambda: ""))["Swedish register"]
    assert check.level == level and (level == OK or "registers_se" in check.detail)


def test_no_index_warns_with_the_command_and_a_missing_chromium_warns(tmp_path):
    checks = _by_name(doctor.run(_settings(tmp_path), executable_path=lambda: str(tmp_path / "no-chrome")))
    assert checks["Swedish register"].level == WARN and "phiuto.registers_se" in checks["Swedish register"].detail
    assert checks["Browser (JavaScript rendering)"].level == WARN and "scrapling install" in checks["Browser (JavaScript rendering)"].detail
    present = tmp_path / "chrome"
    present.write_text("x")
    assert _by_name(doctor.run(_settings(tmp_path), executable_path=lambda: str(present)))["Browser (JavaScript rendering)"].level == OK


def test_a_browser_lookup_that_raises_is_a_warning_not_a_crash(tmp_path):
    def boom():
        raise RuntimeError("driver missing")
    assert _by_name(doctor.run(_settings(tmp_path), executable_path=boom))["Browser (JavaScript rendering)"].level == WARN


def test_the_contact_and_the_vendors_that_send_data_out_are_named(tmp_path):
    checks = _by_name(doctor.run(_settings(tmp_path, contact="", typesafe_api_key="k" * 20, people_provider="treg", treg_token="t" * 20),
                                 executable_path=lambda: ""))
    assert checks["Open-data contact"].level == WARN and "PHIUTO_CONTACT" in checks["Open-data contact"].detail
    assert checks["TypeSafe (Jev)"].level == WARN and checks["People-data provider"].level == WARN


def test_a_damaged_store_fails_and_an_unwritable_data_dir_fails(tmp_path):
    (tmp_path / "phiuto.sqlite3").write_bytes(b"this is not a database" * 100)
    settings = _settings(tmp_path)
    assert _by_name(doctor.run(settings, executable_path=lambda: ""))["Store integrity"].level == FAIL
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert _by_name(doctor.run(_settings(blocker / "sub"), executable_path=lambda: ""))["Data directory"].level == FAIL


def test_the_exit_status_is_one_only_when_something_failed(tmp_path, capsys, monkeypatch):
    assert doctor.main(_settings(tmp_path, openai_api_key=""), out=None) == 1
    assert "FAIL" in capsys.readouterr().out
    monkeypatch.setattr(doctor, "_chromium_path", lambda stealth=False: str(tmp_path))          # present
    assert doctor.main(_settings(tmp_path), out=None) == 0                                      # only warnings (no register, ...)
    assert "FAIL" not in capsys.readouterr().out


def test_a_percent_in_the_data_path_is_not_read_as_a_uri_escape(tmp_path):
    odd = tmp_path / "with%41pct"
    odd.mkdir()
    (odd / "phiuto.sqlite3").write_bytes(b"")
    sqlite3.connect(odd / "phiuto.sqlite3").close()
    assert _by_name(doctor.run(_settings(odd), executable_path=lambda: ""))["Store integrity"].level == OK


def test_online_says_so_when_there_is_nothing_to_try_and_a_local_run_is_only_warned_about_moderation(tmp_path, monkeypatch):
    from phiuto import keycheck, moderation
    from phiuto.moderation import Verdict
    off = asyncio.run(doctor.online(_settings(tmp_path, offline=True)))
    assert off and off[0].name == "Live checks" and "skipped" in off[0].detail

    async def fine(*a, **k):
        return keycheck._report("ok", "fine")

    async def refused(client, texts, **k):
        return Verdict(available=False, reason="auth")

    monkeypatch.setattr(keycheck, "check_key", fine)
    monkeypatch.setattr(moderation, "check", refused)
    monkeypatch.delenv("PHIUTO_MODE", raising=False)
    assert _by_name(asyncio.run(doctor.online(_settings(tmp_path))))["Moderation endpoint (live)"].level == WARN
    monkeypatch.setenv("PHIUTO_MODE", "public")
    assert _by_name(asyncio.run(doctor.online(_settings(tmp_path))))["Moderation endpoint (live)"].level == FAIL


def test_online_reports_a_key_the_moderation_endpoint_refuses(tmp_path, monkeypatch):
    from phiuto import keycheck, moderation
    from phiuto.moderation import Verdict

    async def fine(*a, **k):
        return keycheck._report("ok", "fine")

    async def refused(client, texts, **k):
        return Verdict(available=False, reason="auth", error="PermissionDeniedError")

    monkeypatch.setattr(keycheck, "check_key", fine)
    monkeypatch.setattr(moderation, "check", refused)
    monkeypatch.setenv("PHIUTO_MODE", "public")
    checks = _by_name(asyncio.run(doctor.online(_settings(tmp_path))))
    assert checks["OpenAI key (live)"].level == OK and checks["Moderation endpoint (live)"].level == FAIL
    assert "Moderations" in checks["Moderation endpoint (live)"].detail

    async def clean(client, texts, **k):
        return Verdict(available=True, reason="ok")
    monkeypatch.setattr(moderation, "check", clean)
    assert _by_name(asyncio.run(doctor.online(_settings(tmp_path))))["Moderation endpoint (live)"].level == OK


def test_online_stops_at_a_key_that_does_not_work_and_does_nothing_offline(tmp_path, monkeypatch):
    from phiuto import keycheck

    async def bad(*a, **k):
        return keycheck._report("invalid_key", "That key is not accepted.")

    monkeypatch.setattr(keycheck, "check_key", bad)
    checks = asyncio.run(doctor.online(_settings(tmp_path)))
    assert [c.name for c in checks] == ["OpenAI key (live)"] and checks[0].level == FAIL
    assert [c.name for c in asyncio.run(doctor.online(_settings(tmp_path, offline=True)))] == ["Live checks"]


def test_the_command_is_wired_to_the_cli(tmp_path, monkeypatch, capsys):
    from phiuto.__main__ import main
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PHIUTO_OFFLINE", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    assert main(["doctor"]) == 0                          # offline: no key needed, nothing failed
    assert "check(s)" in capsys.readouterr().out


def test_the_real_lookup_reads_the_pinned_revision_from_files_and_honours_the_browsers_path(tmp_path, monkeypatch):
    import json
    import playwright
    from pathlib import Path
    # scrapling renders with playwright (and `scrapling install` runs `playwright install chromium`): its pinned revision
    revision = next(b["revision"] for b in json.loads((Path(playwright.__file__).parent / "driver" / "package" / "browsers.json").read_text())["browsers"]
                    if b["name"] == "chromium")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    assert doctor._chromium_path() == str(tmp_path / f"chromium-{revision}")
    assert _by_name(doctor.run(_settings(tmp_path / "d")))["Browser (JavaScript rendering)"].level == WARN      # not installed there
    (tmp_path / f"chromium-{revision}").mkdir()
    assert _by_name(doctor.run(_settings(tmp_path / "d")))["Browser (JavaScript rendering)"].level == OK


# ── through `python -m phiuto doctor`, with the settings where an operator keeps them (review 2026-10-06) ─────────────

@pytest.fixture
def shell(monkeypatch, tmp_path):
    """The operator's shell, emptied of every variable the server reads: the settings come from backend/.env (env_file)."""
    for name in list(os.environ):
        if name.startswith(("PHIUTO_", "OPENAI_", "AZURE_OPENAI_", "TYPESAFE_", "TREG_", "REDDIT_", "FORWARDED_", "FLY_")) \
                or name.lower() in {"https_proxy", "http_proxy", "all_proxy", "no_proxy"}:
            monkeypatch.delenv(name)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "no-browsers"))


def _public_dotenv(tmp_path, **over: str) -> str:
    """Everything public mode needs, as an operator's backend/.env holds it — PHIUTO_MODE included, and nothing of it in
    the process environment."""
    values = {"PHIUTO_MODE": "public", "PHIUTO_PUBLIC_URL": "https://api.example.com", "PHIUTO_SECRET": service_secret(),
              "OPENAI_API_KEY": canary_key(), "PHIUTO_CLIENT_ORIGIN": "https://example.com",
              "PHIUTO_PRIVACY_URL": "https://example.com/privacy", "PHIUTO_CONTACT_URL": "https://example.com/bot",
              "PHIUTO_MAX_DAILY_SPEND_EUR": "40", "PHIUTO_CHROMIUM_SANDBOX": "1", "PHIUTO_EGRESS_FIREWALL": "attested",
              "FORWARDED_ALLOW_IPS": "172.28.0.0/24", "PHIUTO_DATA_DIR": str(tmp_path / "data"), **over}
    return "".join(f"{name}={value}\n" for name, value in values.items() if value is not None)


def _no_secret_in(text: str) -> None:
    assert canary_key() not in text and "C4n4ryK3y" not in text and service_secret() not in text


def test_a_public_server_set_up_in_backend_env_fails_the_doctor_on_a_key_moderation_refuses(env_file, shell, tmp_path,
                                                                                           monkeypatch, capsys):
    """The doctor read PHIUTO_MODE from the process environment alone; the server reads backend/.env too. A public server
    configured there was told a refused moderation key mattered "only in public mode", as a warning, exit 0."""
    from phiuto import keycheck, moderation
    from phiuto.moderation import Verdict

    async def fine(*a, **k):
        return keycheck._report("ok", "fine")

    async def refused(client, texts, **k):
        return Verdict(available=False, reason="auth", error="PermissionDeniedError")

    monkeypatch.setattr(keycheck, "check_key", fine)
    monkeypatch.setattr(moderation, "check", refused)
    env_file.write_text(_public_dotenv(tmp_path), encoding="utf-8")
    code = main(["doctor", "--online"])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "[ FAIL] Moderation endpoint (live): the key is refused there" in out
    # "the boot checks", not "every check": the startup's key check is a call, made only with --online (review 2026-10-07)
    assert "[  ok ] Boot checks: public mode: the boot checks pass (the key check the server also makes at startup runs " \
           "only with --online)" in out
    _no_secret_in(out)


def test_the_doctor_fails_on_every_refusal_serve_makes_and_says_it_in_the_same_words(env_file, shell, tmp_path,
                                                                                    monkeypatch, capsys):
    """`doctor` passed configurations `serve` refused: it never ran the boot checks. Now it runs them as serve does and
    says each refusal as a FAIL — here two in the .env, then the egress tripwire of a host whose firewall is not in force."""
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: pytest.fail("serve must not start on a refused configuration"))
    env_file.write_text(_public_dotenv(tmp_path, PHIUTO_EGRESS_FIREWALL=None, PHIUTO_SECRET="too-short"), encoding="utf-8")
    assert main(["serve"]) == 2
    refusals = capsys.readouterr().err.strip().split("\n  - ")[1:]
    assert len(refusals) == 2 and any("PHIUTO_EGRESS_FIREWALL" in r for r in refusals) and any("PHIUTO_SECRET" in r for r in refusals)
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    for refusal in refusals:
        assert f"[ FAIL] Public mode cannot start: {refusal}" in out, (refusal, out)
    _no_secret_in(out)
    env_file.write_text(_public_dotenv(tmp_path), encoding="utf-8")
    monkeypatch.setattr(hosting_module, "metadata_reachable", lambda: True)      # no egress firewall on this host
    assert main(["serve"]) == 2 and "169.254.169.254" in capsys.readouterr().err
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "[ FAIL] Public mode cannot start: this host opened a connection to the cloud metadata address" in out
    _no_secret_in(out)


@pytest.mark.parametrize("line", [lambda key: f"OPENAI_API_KEY={key}  # my personal key",
                                  lambda key: f"OPENAI_API_KEY='{key}"], ids=["inline-comment", "unmatched-quote"])
def test_a_key_the_env_file_spoils_with_a_comment_or_a_quote_fails_and_is_never_printed(env_file, shell, tmp_path,
                                                                                        capsys, line):
    """backend/.env keeps an inline comment, or a quote with no partner, as part of the value: the doctor said "set" for
    a key no request could use."""
    env_file.write_text(f"{line(canary_key())}\nPHIUTO_DATA_DIR={tmp_path / 'data'}\n", encoding="utf-8")
    code = main(["doctor"])
    out = capsys.readouterr().out
    assert code == 1 and "[ FAIL] OpenAI key: OPENAI_API_KEY is set but is not shaped like a key" in out, out
    _no_secret_in(out)
    env_file.write_text(f"OPENAI_API_KEY={canary_key()}\nPHIUTO_DATA_DIR={tmp_path / 'data'}\n", encoding="utf-8")
    main(["doctor"])
    out = capsys.readouterr().out
    assert "[  ok ] OpenAI key: set" in out                                     # the same key on a plain line is fine
    _no_secret_in(out)


def test_a_data_dir_that_cannot_be_created_is_a_fail_not_a_traceback(shell, tmp_path, monkeypatch, capsys):
    """get_settings() creates the data dir, and a path under a regular file raised NotADirectoryError out of the command
    before any check was said."""
    blocker = tmp_path / "a-file"
    blocker.write_text("x")
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(blocker / "sub"))
    monkeypatch.setenv("OPENAI_API_KEY", canary_key())
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert f"[ FAIL] Data directory: {blocker / 'sub'} cannot be created (NotADirectoryError)" in out, out
    _no_secret_in(out)


NO_SUCH_USER = "~phiuto-no-such-user-9"


def test_a_data_dir_under_a_user_this_machine_does_not_have_is_a_fail_not_a_traceback(shell, monkeypatch, capsys):
    """``Path.expanduser`` raises RuntimeError for ``~name/`` when there is no user ``name``: get_settings' failure was
    caught, and then the doctor's own sentence about it expanded the same path again and raised out of the command."""
    monkeypatch.setenv("PHIUTO_DATA_DIR", f"{NO_SUCH_USER}/data")
    monkeypatch.setenv("OPENAI_API_KEY", canary_key())
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert f"[ FAIL] Data directory: {NO_SUCH_USER}/data cannot be created (RuntimeError)" in out and "~name/" in out, out
    _no_secret_in(out)
    from pathlib import Path
    checks = _by_name(doctor.run(Settings(data_dir=Path(NO_SUCH_USER) / "data", offline=True)))   # handed such a path
    assert checks["Data directory"].level == FAIL and "(RuntimeError)" in checks["Data directory"].detail


def test_a_stale_register_index_and_one_the_engine_refuses_are_told_apart(tmp_path):
    """Both answer WARN, so the level alone cannot say which: past STALE_AFTER_DAYS the free tier still runs on old data,
    past MAX_AGE_DAYS the engine refuses the index and Sweden's free tier is skipped. Each boundary, in its words."""
    from phiuto.registers_se import MAX_AGE_DAYS, STALE_AFTER_DAYS
    said = {}
    for age in (STALE_AFTER_DAYS, STALE_AFTER_DAYS + 1, MAX_AGE_DAYS, MAX_AGE_DAYS + 1):
        directory = tmp_path / str(age)
        directory.mkdir()
        _index(directory, age)
        said[age] = _by_name(doctor.run(_settings(directory), executable_path=lambda: ""))["Swedish register"]
    assert said[STALE_AFTER_DAYS].level == OK
    for age in (STALE_AFTER_DAYS + 1, MAX_AGE_DAYS):                  # stale: used, and missing what is new
        assert said[age].level == WARN and "weekly is the cadence" in said[age].detail, said[age]
        assert "refuses" not in said[age].detail and "skips" not in said[age].detail
    refused = said[MAX_AGE_DAYS + 1]
    assert refused.level == WARN and f"the engine refuses an index past {MAX_AGE_DAYS} days" in refused.detail
    assert "skips Sweden's free tier" in refused.detail and "weekly" not in refused.detail


# ── the doctor against the server's real startup, setting by setting (review 2026-10-07) ─────────────────────────────
# A hosted server with PHIUTO_CONTACT=Åsa Öberg <…> passed the doctor ("every check the server makes before it starts
# passes", exit 0) and `serve` refused it at startup: the crawler's User-Agent could not be sent. Each case below boots
# the real app — load_hosting, create_app, its lifespan — and runs the real `doctor` command on the same backend/.env, so a
# startup check added later that the doctor does not make fails here.

_HOSTED_DOTENV = {"PHIUTO_MODE": "hosted", "PHIUTO_SECRET": service_secret(), "OPENAI_API_KEY": canary_key(),
                  "PHIUTO_PUBLIC_URL": "https://app.example.com", "PHIUTO_TERMS_URL": "https://example.com/terms",
                  "PHIUTO_PRIVACY_URL": "https://example.com/privacy", "PHIUTO_CHROMIUM_SANDBOX": "1"}
_VARIANTS = {
    "as configured": {},
    "offline fixtures": {"PHIUTO_OFFLINE": "1"},
    "non-ASCII contact": {"PHIUTO_CONTACT": "Åsa Öberg <asa@exempel.se>"},
    "non-ASCII contact, offline": {"PHIUTO_CONTACT": "Åsa Öberg <asa@exempel.se>", "PHIUTO_OFFLINE": "1"},
    "non-ASCII user agent": {"PHIUTO_USER_AGENT": "Phiuto/1.0 (+https://example.com/bøt)"},
    "non-ASCII contact URL": {"PHIUTO_CONTACT_URL": "https://example.com/bøt"},
    "no key": {"OPENAI_API_KEY": ""},
    "a TypeSafe key": {"TYPESAFE_API_KEY": "ts-" + "k" * 30},
    "an OpenAI base URL": {"OPENAI_BASE_URL": "https://elsewhere.example/v1"},
}
# Where the doctor is deliberately stricter than `serve`, and why: nothing else may differ.
_DOCTOR_STRICTER = {("local", "no key"): "a local server serves its page without a key (it only warns), and every run then "
                                         "fails: the doctor says so as a FAIL"}


def _startup() -> str | None:
    """What `serve` does before it listens, without uvicorn: ``load_hosting()``, then the app uvicorn would import
    (``create_app()``) through its lifespan. The metadata tripwire answers "not reachable" (tests/conftest.py) and the
    startup's key check "ok" (the doctor makes that call only with --online). ``None`` when it starts, else the refusal."""
    from starlette.testclient import TestClient

    from phiuto.hosting import HostingConfigError, load_hosting
    from phiuto.server import create_app
    try:
        load_hosting()
        with TestClient(create_app()):
            pass
    except (HostingConfigError, RuntimeError) as exc:
        return str(exc)
    return None


@pytest.mark.parametrize("mode", ["local", "hosted", "public"])
@pytest.mark.parametrize("variant", list(_VARIANTS))
def test_the_doctor_fails_exactly_where_the_server_refuses_to_start(env_file, shell, tmp_path, monkeypatch, capsys,
                                                                    mode, variant):
    from phiuto import keycheck

    async def accepted(*a, **k):
        return keycheck._report("ok", "fine")

    monkeypatch.setattr(keycheck, "check_key", accepted)
    public = dict(line.split("=", 1) for line in _public_dotenv(tmp_path).splitlines())
    base = {"local": {"OPENAI_API_KEY": canary_key()}, "hosted": _HOSTED_DOTENV, "public": public}[mode]

    def dotenv(data: str) -> str:
        values = {**base, **_VARIANTS[variant], "PHIUTO_DATA_DIR": str(tmp_path / data), "PHIUTO_REGISTERS": "0"}
        return "".join(f"{name}={value}\n" for name, value in values.items())

    env_file.write_text(dotenv("served"), encoding="utf-8")
    refusal = _startup()
    env_file.write_text(dotenv("doctored"), encoding="utf-8")
    code = main(["doctor"])
    out = capsys.readouterr().out
    _no_secret_in(out)
    if refusal is None:
        expected = 1 if (mode, variant) in _DOCTOR_STRICTER else 0
        assert code == expected, f"serve starts, the doctor exits {code}:\n{out}"
        assert "cannot start" not in out, out
        if mode != "local":
            assert f"[  ok ] Boot checks: {mode} mode: the boot checks pass" in out, out
        return
    assert code == 1, f"serve refuses ({refusal}), the doctor exits 0:\n{out}"
    problems = refusal.split("\n  - ")[1:] or [refusal.partition(": ")[2]]
    for problem in problems:                                   # every refusal, in the server's own words
        assert f"cannot start: {problem}" in out, (problem, out)


def test_the_parity_matrix_covers_both_kinds_of_refusal_and_both_outcomes(env_file, shell, tmp_path, monkeypatch):
    """The anchor under the matrix above: it would pass vacuously if every case booted, or if none reached the lifespan."""
    from phiuto import keycheck

    async def accepted(*a, **k):
        return keycheck._report("ok", "fine")

    monkeypatch.setattr(keycheck, "check_key", accepted)
    outcomes = {}
    for mode, base in (("hosted", _HOSTED_DOTENV), ("local", {"OPENAI_API_KEY": canary_key()})):
        for variant in ("as configured", "non-ASCII contact", "no key"):
            values = {**base, **_VARIANTS[variant], "PHIUTO_DATA_DIR": str(tmp_path / f"{mode}-{variant}")}
            env_file.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
            outcomes[mode, variant] = _startup()
    assert outcomes["hosted", "as configured"] is None and outcomes["local", "non-ASCII contact"] is None
    assert "the crawler's User-Agent cannot be sent" in outcomes["hosted", "non-ASCII contact"]      # the lifespan's
    assert "\n  - " in outcomes["hosted", "no key"]                                                  # load_hosting's
