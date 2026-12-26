"""Deployment mode and secret redaction (docs/adr/0011, spec §4 and §5.3).

Two modules with one thing in common: each is a last line. ``load_hosting`` is the last chance to
refuse a half-configured internet-facing service before it answers a request, and ``redact.scrub``
is the last thing between a client's key and a log line or a database row nobody designed.
"""

import asyncio
import logging

import pytest

from phiuto.apiclient import ApiClient
from phiuto.auth import cookie_name, csrf_problem, host_allowed
from phiuto.hosting import OPENAI_BASE_URL, TERMS_VERSION, Hosting, HostingConfigError, load_hosting
from phiuto.redact import REDACTED, install_log_scrubbing, looks_like_key, scrub

# ≥ 32 characters, assembled at runtime: the commit guard has no placeholder rule — any quoted literal of
# 20+ characters assigned to a name containing SECRET is refused (tools/guard/secret-patterns.txt).
SECRET = "dummy-" + "x" * 40
# Built at runtime: the repo's commit guard refuses anything in a file that is shaped like a real key.
CANARY = "sk-" + "proj-" + "A1b2C3d4" * 5
# GOOD now carries a key: every hosted config is now the operator's, and load_hosting requires one.
# ... and says how Chromium runs: an internet-facing server has no default for it (B1c REVISION 6).
GOOD = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": "https://app.phiuto.example", "PHIUTO_SECRET": SECRET,
        "PHIUTO_TERMS_URL": "https://phiuto.example/terms", "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy",
        "OPENAI_API_KEY": CANARY, "PHIUTO_CHROMIUM_SANDBOX": "1"}


# ── load_hosting ─────────────────────────────────────────────────────────────

def test_local_is_the_default_and_needs_nothing():
    for env in ({}, {"PHIUTO_MODE": ""}, {"PHIUTO_MODE": " Local "}):
        hosting = load_hosting(env)
        assert hosting == Hosting() and not hosting.hosted and hosting.origin == "" and not hosting.secure_cookies
    # local mode is the demo of docs/adr/0009: its own key and its evasion switch stay available
    local = load_hosting({"OPENAI_API_KEY": CANARY, "PHIUTO_STEALTH": "1", "PHIUTO_CHROMIUM_SANDBOX": "yes",
                          "PHIUTO_CONTACT_URL": " https://phiuto.example/contact "})
    assert not local.hosted and local.chromium_sandbox and local.contact_url == "https://phiuto.example/contact"


def test_a_well_configured_hosted_service_boots():
    hosting = load_hosting({**GOOD, "PHIUTO_PUBLIC_URL": "https://App.Phiuto.example/",
                            "PHIUTO_ALLOWED_HOSTS": " phiuto-staging.example, APP.phiuto.example ,,",
                            "PHIUTO_SIGNUP": "open", "PHIUTO_SESSION_DAYS": "7", "PHIUTO_MAX_RUNS": "5",
                            "PHIUTO_RUNS_PER_DAY": "12", "PHIUTO_MAX_BUDGET_EUR": "10", "PHIUTO_MAX_RUN_MINUTES": "30",
                            "PHIUTO_UPLOAD_MAX_MB": "10", "PHIUTO_RETENTION_DAYS": "90",
                            "PHIUTO_PAYLOAD_RETENTION_DAYS": "7", "PHIUTO_CONTACT_URL": "https://phiuto.example/contact"})
    assert hosting.hosted and hosting.origin == "https://app.phiuto.example" and hosting.secure_cookies
    assert hosting.allowed_hosts == ("app.phiuto.example", "phiuto-staging.example")          # de-duplicated, lower-cased
    assert (hosting.signup, hosting.session_days, hosting.max_runs_global, hosting.runs_per_day) == ("open", 7, 5, 12)
    assert (hosting.max_budget_eur, hosting.max_minutes, hosting.upload_max_bytes) == (10.0, 30.0, 10 * 1024 * 1024)
    assert (hosting.retention_days, hosting.payload_retention_days) == (90, 7)
    assert hosting.secret == SECRET and SECRET not in repr(hosting), "a logged Hosting must not carry the secret"


def test_the_defaults_are_the_ones_the_spec_states_and_an_empty_variable_means_them():
    hosting = load_hosting({**GOOD, "PHIUTO_MAX_RUNS": "", "PHIUTO_SESSION_DAYS": " ", "PHIUTO_MAX_BUDGET_EUR": ""})
    assert (hosting.signup, hosting.max_runs_global, hosting.max_runs_per_workspace) == ("invite", 3, 1)
    assert hosting.runs_per_day == 20
    assert hosting.session_days == 14 and hosting.max_budget_eur == 25.0
    assert (hosting.max_minutes, hosting.upload_max_bytes, hosting.workspace_upload_bytes) == (45.0, 25 << 20, 200 << 20)
    assert (hosting.max_documents, hosting.retention_days, hosting.payload_retention_days) == (40, 180, 2)
    assert hosting.chromium_sandbox is True and TERMS_VERSION      # GOOD's own answer: the sandbox has no default


@pytest.mark.parametrize("change, complaint", [
    ({"PHIUTO_SECRET": ""}, "PHIUTO_SECRET"),
    ({"PHIUTO_SECRET": "y" * 31}, "at least 32"),                                            # one short of the minimum
    ({"PHIUTO_PUBLIC_URL": ""}, "PHIUTO_PUBLIC_URL is required"),
    ({"PHIUTO_PUBLIC_URL": "app.phiuto.example"}, "PHIUTO_PUBLIC_URL is required"),          # no scheme: no host parsed
    ({"PHIUTO_PUBLIC_URL": "http://app.phiuto.example"}, "must be https://"),
    ({"PHIUTO_PUBLIC_URL": "https://[::1"}, "PHIUTO_PUBLIC_URL cannot be read as an address"),
    ({"PHIUTO_PUBLIC_URL": "https://[app.phiuto.example]"}, "PHIUTO_PUBLIC_URL cannot be read as an address"),
    # no browser's Origin can match it: every change a client made would answer 403
    ({"PHIUTO_PUBLIC_URL": "https://app.phiuto.example:99999"}, "PHIUTO_PUBLIC_URL cannot be read as an address"),
    ({"PHIUTO_STEALTH": "1"}, "PHIUTO_STEALTH"),
    ({"PHIUTO_PROXIES": "http://proxy.example:8080"}, "PHIUTO_PROXIES"),
    ({"PHIUTO_SIGNUP": "everyone"}, "PHIUTO_SIGNUP"),
    ({"PHIUTO_TERMS_URL": ""}, "PHIUTO_TERMS_URL is required"),        # clients accept terms they could not open
    ({"PHIUTO_PRIVACY_URL": " "}, "PHIUTO_PRIVACY_URL is required"),
    ({"PHIUTO_TERMS_URL": "http://phiuto.example/terms"}, "PHIUTO_TERMS_URL must be an https://"),
    ({"TYPESAFE_API_KEY": "k" * 32}, "TYPESAFE_API_KEY must NOT be set in hosted mode"),          # decision D5
    ({"PHIUTO_PEOPLE_PROVIDER": "treg"}, "PHIUTO_PEOPLE_PROVIDER must NOT be set in hosted mode"),
    ({"GOOGLE_MAPS_API_KEY": "fake-" + "k" * 30}, "PHIUTO_GOOGLE_MAPS_CHECK must NOT be set in hosted mode"),
    ({"PHIUTO_GOOGLE_MAPS_CHECK": "1"}, "PHIUTO_GOOGLE_MAPS_CHECK must NOT be set in hosted mode"),
    ({"LINKUP_API_KEY": "fake-" + "x" * 30}, "LINKUP_API_KEY must NOT be set in hosted mode"),        # docs/adr/0026
    ({"MOJEEK_API_KEY": "fake-" + "x" * 30}, "MOJEEK_API_KEY must NOT be set in hosted mode"),
])
def test_hosted_mode_refuses_to_boot_misconfigured(change, complaint):
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**GOOD, **change})
    message = str(refused.value)
    assert complaint in message and message.startswith("Hosted mode cannot start:")
    assert CANARY not in message and "only-thirty-one" not in message, "the refusal must not echo a secret"


def test_hosted_mode_requires_the_operators_key_and_says_where_it_goes():
    """Phiuto pays: every run spends the operator's key, so a hosted server without one serves nobody."""
    bare = {k: v for k, v in GOOD.items() if k != "OPENAI_API_KEY"}
    with pytest.raises(HostingConfigError) as refused:
        load_hosting(bare)
    message = str(refused.value)
    assert "OPENAI_API_KEY is required" in message and "backend/.env" in message and "secret" in message.lower()
    with pytest.raises(HostingConfigError, match="does not look like an OpenAI API key") as bad:
        load_hosting({**bare, "OPENAI_API_KEY": "not-a-key"})
    assert "not-a-key" not in str(bad.value), "the refusal must not echo its malformed input"


def test_org_and_project_attribution_are_the_operators_own_and_are_allowed():
    hosting = load_hosting({**GOOD, "OPENAI_ORG_ID": "org-phiuto", "OPENAI_PROJECT_ID": "proj-phiuto"})
    assert hosting.hosted


def test_what_is_still_refused_in_hosted_mode():
    for change, complaint in (({"OPENAI_LOG": "debug"}, "OPENAI_LOG"),
                              ({"Https_Proxy": "http://intercept.example:8080"}, "https_proxy"),
                              ({"OPENAI_BASE_URL": "https://attacker.example/v1"}, "OPENAI_BASE_URL"),
                              ({"AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com"}, "AZURE_OPENAI_ENDPOINT"),
                              ({"PHIUTO_STEALTH": "1"}, "PHIUTO_STEALTH")):
        with pytest.raises(HostingConfigError) as refused:
            load_hosting({**GOOD, **change})
        assert complaint.lower() in str(refused.value).lower()


def test_every_problem_is_reported_at_once_not_one_per_restart():
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({"PHIUTO_MODE": "hosted", "PHIUTO_PROXIES": "http://proxy.example:8080"})
    assert str(refused.value).count("\n  - ") == 7          # url, secret, KEY, evasion, the two links, the sandbox
    with pytest.raises(HostingConfigError, match="'local', 'hosted' or 'public'"):
        load_hosting({"PHIUTO_MODE": "production"})


def test_a_live_hosted_server_needs_the_terms_and_privacy_links_and_offline_fixtures_do_not():
    """Sign-up records each client's acceptance of the processor terms. A live server used to boot
    without the links, and the sign-up screen then showed the terms as plain text nobody could open."""
    bare = {k: v for k, v in GOOD.items() if k not in {"PHIUTO_TERMS_URL", "PHIUTO_PRIVACY_URL"}}
    with pytest.raises(HostingConfigError) as refused:
        load_hosting(bare)
    assert "PHIUTO_TERMS_URL is required" in str(refused.value) and "PHIUTO_PRIVACY_URL is required" in str(refused.value)
    # the keyless smoke test and a demo on fixtures serve nobody real; the switch is read exactly as config reads it
    assert load_hosting({**bare, "PHIUTO_OFFLINE": "1"}).terms_url == ""
    with pytest.raises(HostingConfigError, match="PHIUTO_TERMS_URL is required"):
        load_hosting({**bare, "PHIUTO_OFFLINE": "on"})            # config.get_settings reads "on" as live
    with pytest.raises(HostingConfigError, match="must be an https"):
        load_hosting({**bare, "PHIUTO_OFFLINE": "1", "PHIUTO_TERMS_URL": "javascript:alert(1)"})
    linked = load_hosting(GOOD)
    assert (linked.terms_url, linked.privacy_url) == ("https://phiuto.example/terms", "https://phiuto.example/privacy")
    assert load_hosting({}).terms_url == "" and not load_hosting({}).hosted, "local mode needs neither"


def test_plain_http_is_allowed_on_loopback_only_for_tests():
    hosting = load_hosting({**GOOD, "PHIUTO_PUBLIC_URL": "http://127.0.0.1:8000"})
    assert hosting.hosted and hosting.allowed_hosts == ("127.0.0.1",) and hosting.origin == "http://127.0.0.1:8000"
    assert hosting.secure_cookies is False           # so auth.cookie_name falls back to the un-prefixed cookie
    assert load_hosting({**GOOD, "PHIUTO_STEALTH": "0"}).hosted, "an explicit OFF is not a refusal"


@pytest.mark.parametrize("public_url", ["https://app.phiuto.example:443", "https://deploy@app.phiuto.example",
                                        "https://app.phiuto.example:443/"])
def test_a_public_url_with_a_default_port_or_userinfo_boots_into_a_service_that_works(public_url):
    """Whatever ``load_hosting`` accepts must not be a half-working service: this one used to answer every
    GET and refuse every POST, because a browser's ``Origin`` never carries a default port or userinfo.
    ``auth.csrf_problem`` compares parsed origins, so it holds whatever ``Hosting.origin`` looks like."""
    hosting = load_hosting({**GOOD, "PHIUTO_PUBLIC_URL": public_url})
    assert hosting.allowed_hosts == ("app.phiuto.example",) and hosting.secure_cookies
    assert host_allowed("app.phiuto.example", hosting) and cookie_name(hosting) == "__Host-phiuto_session"
    browser = {"X-Phiuto-Request": "1", "Origin": "https://app.phiuto.example", "Sec-Fetch-Site": "same-origin"}
    assert csrf_problem("POST", browser, hosting) is None
    assert csrf_problem("POST", {**browser, "Origin": "https://evil.example"}, hosting) is not None


# Found by the accounts review and fixed in hosting.py the same day: three ways a hosted service could
# boot half-working. They stay as ordinary tests.


@pytest.mark.parametrize("name", [
    "PHIUTO_MAX_RUNS", "PHIUTO_MAX_RUN_MINUTES", "PHIUTO_MAX_BUDGET_EUR", "PHIUTO_BUDGET_EUR", "PHIUTO_MAX_MINUTES",
    "PHIUTO_LIMIT_CONCURRENCY", "PHIUTO_RETENTION_DAYS", "PHIUTO_PAYLOAD_RETENTION_DAYS", "PHIUTO_SESSION_DAYS",
    "PHIUTO_SESSION_MAX_DAYS", "PHIUTO_MAX_RUNS_PER_WORKSPACE", "PHIUTO_RUNS_PER_DAY", "PHIUTO_UPLOAD_MAX_MB",
    "PHIUTO_WORKSPACE_UPLOAD_MB", "PHIUTO_MAX_DOCUMENTS"])
def test_a_hosted_server_refuses_a_number_it_cannot_use_and_names_the_variable(name):
    """It read "0,5", "ten" or a minus sign as the default, or the floor, while the operator read their own number."""
    for value in ("0", "-3", "nan", "inf", "1e999", "0,5", "ten"):
        with pytest.raises(HostingConfigError) as refused:
            load_hosting({**GOOD, name: value})
        message = str(refused.value)
        assert message.count("\n  - ") == 1 and f"- {name} must be " in message, (value, message)
    assert load_hosting({**GOOD, name: ""}) == load_hosting(GOOD), "empty is the default"


def test_a_session_lifetime_is_capped_at_load_not_left_to_overflow_later():
    assert load_hosting({**GOOD, "PHIUTO_SESSION_DAYS": "99999999999"}).session_days <= 3650
    # (until then ControlPlane.create_session and auth.set_session_cookie clamp it — tests/test_control.py, test_auth.py)


def test_hosted_mode_refuses_every_variable_the_openai_sdk_would_read_behind_our_back():
    """``AsyncOpenAI`` (keycheck.py, llm.py) reads these from the environment by itself: an operator's
    leftover from another project would silently re-route Phiuto's own key — and OPENAI_LOG is not a
    routing variable at all, it makes the SDK log every prompt into the container log. OPENAI_ORG_ID and
    OPENAI_PROJECT_ID are deliberately not among these any more: every run now spends the operator's own
    key, so their own attribution is allowed (see test_org_and_project_attribution_...)."""
    accepted = []
    for name, value in (("OPENAI_BASE_URL", "https://llm-proxy.phiuto.example/v1"), ("OPENAI_ADMIN_KEY", "set"),
                        ("OPENAI_CUSTOM_HEADERS", "X-Route: operator"), ("OPENAI_LOG", "debug")):
        try:
            load_hosting({**GOOD, name: value})
            accepted.append(name)
        except HostingConfigError as refused:
            assert name in str(refused)
    assert accepted == []
    # Local mode does not boot-refuse them — and does not have to for the one that matters: every
    # client this package builds is given ``base_url=hosting.OPENAI_BASE_URL`` explicitly, so the
    # SDK never reaches its own ``os.environ["OPENAI_BASE_URL"]`` fallback (tests/test_keycheck.py,
    # tests/test_llm_contract.py). The refusal is the visible half, this constant the other.
    assert not load_hosting({"OPENAI_BASE_URL": "https://llm-proxy.phiuto.example/v1"}).hosted, "local mode keeps them"
    assert OPENAI_BASE_URL == "https://api.openai.com/v1"


def test_the_refusal_gives_openai_log_its_own_reason_and_not_the_routing_one():
    """It re-routes nothing. An operator told a logging switch would "re-route" their requests learns
    the wrong risk, and may read the check as over-broad and look for a way round it."""
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**GOOD, "OPENAI_LOG": "debug"})
    said = str(refused.value)
    assert "re-route" not in said and "container log" in said and "erasure" in said, said
    # and the routing sentence still names every routing variable when one of those is the problem
    # (OPENAI_ORG_ID would not do here any more: it is now allowed, see test_org_and_project_attribution_...)
    with pytest.raises(HostingConfigError) as both:
        load_hosting({**GOOD, "OPENAI_LOG": "debug", "OPENAI_BASE_URL": "https://llm-proxy.phiuto.example/v1"})
    assert "re-route" in str(both.value) and "container log" in str(both.value)


def test_hosted_mode_refuses_an_http_proxy_the_whole_process_would_inherit():
    """httpx trusts the environment, so one of these sends every client's OpenAI request AND every
    page fetch through an endpoint the operator picked. Nothing in this package asks for a proxy, so
    a leftover cannot be deliberate on our behalf. Local mode is the operator's own machine and keeps
    whatever they set."""
    accepted = []
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        try:
            load_hosting({**GOOD, name: "http://intercept.phiuto.example:8080"})
            accepted.append(name)
        except HostingConfigError as refused:
            assert name in str(refused) and "egress firewall" in str(refused)
    assert accepted == []
    assert not load_hosting({"HTTPS_PROXY": "http://intercept.phiuto.example:8080"}).hosted, "local mode keeps it"


def test_a_proxy_variable_is_refused_whatever_its_letter_case():
    """httpx and urllib both resolve these names case-INsensitively, so a refusal that enumerated six
    exact spellings was one keystroke wide: ``Https_Proxy`` in the unit file, the compose environment
    or ``fly secrets set`` booted cleanly and still routed every client's key through whatever endpoint
    it named. Anything that lower-cases to one of the three names is a proxy."""
    accepted = []
    for name in ("Https_Proxy", "HTTPS_proxy", "hTTp_pRoxy", "Http_PROXY", "All_Proxy", "ALL_proxy"):
        try:
            load_hosting({**GOOD, name: "http://intercept.phiuto.example:8080"})
            accepted.append(name)
        except HostingConfigError as refused:
            # named in the spelling the operator actually used, so they can find the line they wrote
            assert name in str(refused) and "egress firewall" in str(refused)
    assert accepted == []
    # an empty value routes nothing
    assert load_hosting({**GOOD, "Https_Proxy": "", "No_Proxy": "", "NO_PROXY": ""}).hosted


def test_no_proxy_is_refused_because_libcurl_would_skip_the_egress_proxy_for_what_it_names():
    """Not a proxy, but it undoes one: every page fetch now connects through Phiuto's pinning proxy
    (phiuto.egress), and libcurl reads NO_PROXY itself and connects DIRECTLY to a host it lists — past
    the connect-time address check (tests/test_security_egress.py shows curl doing it). A wildcard or a
    public suffix there would switch DNS-rebinding protection off for the fetches it matches."""
    accepted = []
    for name in ("NO_PROXY", "no_proxy", "No_Proxy"):
        try:
            load_hosting({**GOOD, name: "*"})
            accepted.append(name)
        except HostingConfigError as refused:
            assert name in str(refused) and "egress proxy" in str(refused)
    assert accepted == []
    from phiuto.hosting import _internet_facing_problems       # public mode has its own boot fields: ask its checks
    problems = _internet_facing_problems({"NO_PROXY": "*"}, "public", "https://api.phiuto.example", SECRET)
    assert any("NO_PROXY" in p and "public mode" in p for p in problems)
    assert not any("NO_PROXY" in p for p in _internet_facing_problems({"NO_PROXY": ""}, "public", "https://api.phiuto.example", SECRET))
    assert not load_hosting({"NO_PROXY": "*"}).hosted, "local mode keeps it"


def test_the_http_clients_this_package_builds_never_read_a_proxy_from_the_environment(monkeypatch):
    """The braces to load_hosting's belt. An enumeration of variable names can never be proven
    complete — the six exact spellings above were not — so the clients are built with
    ``trust_env=False`` and no environment variable can route them even when a check is missed.
    ``keycheck`` and ``registers_se`` are held to the same rule in their own test files."""
    monkeypatch.setenv("HTTPS_PROXY", "http://intercept.phiuto.example:8080")
    monkeypatch.setenv("ALL_PROXY", "http://intercept.phiuto.example:8080")
    client = ApiClient({"data.example"}, user_agent="PhiutoTest/0")
    try:
        assert client._client.trust_env is False
        assert not client._client._mounts, "a proxy transport was mounted from the environment"
    finally:
        asyncio.run(client.aclose())


# ── redact.scrub ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("secret", [CANARY, "sk-" + "svcacct-" + "Zz9_-" * 12, "sk-" + "A1b2C3d4" * 6])
def test_a_key_is_scrubbed_wherever_it_turns_up(secret):
    for text in (secret, f"Incorrect API key provided: {secret}.", f"{{'api_key': '{secret}'}}", f"key={secret}&x=1",
                 f"Authorization: Bearer {secret}", f"headers={{'X-OpenAI-Key': '{secret}'}}", f"x-openai-key: {secret}",
                 f"X-OpenAI-Key={secret}"):
        cleaned = scrub(text)
        assert secret not in cleaned and secret[-12:] not in cleaned and "redacted" in cleaned, text


def test_a_bearer_token_or_key_header_is_scrubbed_even_when_it_is_not_key_shaped():
    assert scrub("Authorization: Bearer eyJhbGciOi.payload-part.sig_nature") == "Authorization: Bearer …redacted"
    assert scrub("authorization: bearer abcdefgh12345678==") == "authorization: bearer …redacted"
    assert scrub('"x-openai-key": "not-even-an-sk-value"') == '"x-openai-key": "…redacted"'
    assert scrub(f"two keys {CANARY} and {CANARY}") == f"two keys {REDACTED} and {REDACTED}"


def test_ordinary_text_is_left_alone_and_nothing_makes_it_raise():
    for text in ("Hallsta Verkstad AB — 180 anställda", "task-list sk- and ask-me", "the bearer of this letter", ""):
        assert scrub(text) == text
    assert scrub(None) == "" and scrub(42) == "42" and scrub(ValueError(f"bad {CANARY}")) == f"bad {REDACTED}"
    assert scrub({"key": CANARY}) == "{'key': '" + REDACTED + "'}"


def test_the_shape_check_refuses_junk_before_any_network_call():
    assert looks_like_key(CANARY) and looks_like_key(f"  {CANARY}\n")
    for junk in ("", "sk-short", "pk-" + "x" * 40, "sk-" + "x" * 20 + " " + "y" * 20, "sk-" + "x" * 20 + "\r\nX: 1",
                 "sk-" + "x" * 400):
        assert not looks_like_key(junk), junk


# ── the log-record factory ───────────────────────────────────────────────────

@pytest.fixture
def scrubbed_logging():
    original = logging.getLogRecordFactory()
    install_log_scrubbing()
    yield
    logging.setLogRecordFactory(original)


def test_every_log_record_is_scrubbed_including_child_loggers_and_other_libraries(scrubbed_logging, caplog):
    caplog.set_level(logging.DEBUG)
    logging.getLogger("phiuto.engine.deep.child").warning("run failed: %s", f"Incorrect API key provided: {CANARY}")
    logging.getLogger("openai._base_client").debug("Request options: %s", {"headers": {"Authorization": f"Bearer {CANARY}"}})
    logging.getLogger("uvicorn.error").info("settings=Settings(openai_api_key='%s')", CANARY)
    assert len(caplog.records) == 3
    # Both halves of every record, not just the formatted line: a key left sitting in ``record.args``
    # is invisible to ``caplog.text`` and would be formatted straight back out by any handler that
    # consumes the arguments itself.
    assert all(CANARY not in r.getMessage() and CANARY not in repr(r.args) for r in caplog.records)
    assert CANARY not in caplog.text and "A1b2C3d4" not in caplog.text
    assert caplog.text.count("redacted") == 3 and "run failed: Incorrect API key provided" in caplog.text
    # Template and arguments are kept apart where scrubbing the parts is provably as thorough as
    # scrubbing the whole, so uvicorn's AccessFormatter — which unpacks five values out of
    # ``record.args`` — still has something to unpack…
    assert caplog.records[0].args == ("Incorrect API key provided: sk-…redacted",)
    # …and given up the moment it is not: this credential sits inside a *nested* dict, which the
    # argument scrub does not reach, so the record falls back to the structure-less form that is
    # safe whatever a handler does with it. Secrets before formatters.
    assert caplog.records[1].args == ()


def test_an_exception_traceback_is_scrubbed_too(scrubbed_logging, caplog):
    try:
        raise RuntimeError(f"provider said: invalid key {CANARY}")
    except RuntimeError:
        logging.getLogger("phiuto.server").exception("unhandled error in a run")
    record = caplog.records[-1]
    assert record.exc_info is None and "RuntimeError: provider said: invalid key" in record.exc_text
    assert "Traceback (most recent call last)" in caplog.text                          # the traceback is kept…
    assert CANARY not in caplog.text and CANARY not in record.exc_text                 # …without the key


def test_installing_twice_wraps_once_and_a_broken_record_does_not_break_logging(scrubbed_logging):
    factory = logging.getLogRecordFactory()
    install_log_scrubbing()
    assert logging.getLogRecordFactory() is factory
    # "%d" with a string cannot be formatted: the factory hands the record on untouched instead of raising
    odd = factory("phiuto.odd", logging.WARNING, __file__, 1, "%d items", ("not-a-number",), None)
    assert odd.msg == "%d items" and odd.args == ("not-a-number",)


def test_without_the_factory_the_same_line_would_have_leaked(caplog):
    """The positive control for the three tests above: it is the factory that removes the key."""
    original = logging.getLogRecordFactory()
    logging.setLogRecordFactory(logging.LogRecord)       # another test's app may have installed the scrubber already
    try:
        logging.getLogger("phiuto.engine.deep.child").warning("run failed: %s", CANARY)
    finally:
        logging.setLogRecordFactory(original)
    assert CANARY in caplog.text
