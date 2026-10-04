# Phiuto's Own Key, Zero-Cost Client — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove bring-your-own-key, run every workspace on Phiuto's `OPENAI_API_KEY`, collapse signup to email + password + website that starts the first run, turn the engine's review pause into a plain-words confirmation screen, and make *Find more* continue the register instead of repeating it.

**Architecture:** The run stays the unit of work and the engine's existing `review=True` pause is the confirmation screen (`engine.py:205`). BYOK is deleted along one seam — `X-OpenAI-Key` header → `_client_key` → `Runs.start(api_key=)` → `run_settings` — and hosted mode inverts from *refusing* `OPENAI_API_KEY` to *requiring* it. Two per-workspace additions to `Store` (a register cursor; a derived delivered-domains set) let a second run continue where the first stopped. Everything the client used to configure becomes an operator setting from the environment.

**Tech Stack:** Python 3.13, FastAPI, SQLite (stdlib `sqlite3`), pydantic 2, httpx, the existing `openai` SDK; a framework-free browser UI (`backend/phiuto/ui/*.js`). No new dependency of any kind.

**Spec:** `docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md` — every task below cites its section.

## Global Constraints

- **No new Python dependency.** `backend/pyproject.toml` and `backend/uv.lock` are HARD STOP paths; they are not touched. Stdlib and what is locked only.
- **No new npm dependency; no edits under `frontend/`.** The marketing site is untouched by this plan.
- **Never `git add` / `commit` / `push` / branch.** The founder lands history. Every task ends at a green test run, not a commit. `.githooks` is armed and `tools/guard/guard.sh` runs on staged files when the founder commits.
- **Write repo files with the Write/Edit tools, never a bash heredoc, `sed` or `tee`** — the HARD STOP guard and the audit log only see tool writes.
- **Offline only.** `cd backend && uv run pytest -p no:warnings` needs no key and no network. No live run, no real key, no real site, no stated latency or cost figure.
- **Evasion stays off.** `stealth=False, stealth_proxies=[]` in every hosted run (`tenancy.run_settings`).
- **Copy rules.** Client-facing sentences are plain, non-alarming, and say what is true; nothing key-shaped or euro-shaped reaches a client screen. Every legal document keeps its `DRAFT — NOT LEGAL ADVICE` banner.
- **Comment style.** Comments explain *why*, densely; a comment that made a claim now false is corrected, not deleted.
- **Test discipline.** Every new test is run and seen to FAIL before the code that makes it pass is written; the report says what the failure looked like.

## Review Focus

Inputs the spec implies but no test would otherwise exercise, most likely to bite first — each is pinned to a test in the task named:

1. **A website with a path or query at signup** (`https://acme.se/about?x=1`): the workspace should store the origin and the run should crawl from it, not fail. → Task 5 test `test_signup_normalises_the_website_to_its_origin`.
2. **The invited workspace already has a website** (a second user joining an existing workspace): signup must not overwrite it and must not start a second first-run. → Task 5 test `test_joining_an_existing_workspace_keeps_its_website_and_starts_no_run`.
3. **Approve with an edit, then the run is released for capacity**: the next run must read the *edited* model. → Task 6 test `test_an_approved_edit_survives_a_parked_release`.
4. **A register that answers an empty page on the first call after a cursor resume** (the register shrank): the cursor must not advance past the end forever or loop. → Task 8 test `test_a_resumed_cursor_past_the_end_marks_the_register_exhausted`.
5. **An old browser tab posting `budget_eur` after the deploy**: the server must ignore it, not 422, so a client mid-session is not stranded. → Task 10 test `test_client_sent_money_fields_are_ignored_not_refused`.

---

### Task 1: Hosted mode requires the operator's key (spec §4.1)

**Files:**
- Modify: `backend/phiuto/hosting.py:100–156` (`_OPENAI_ENV`, `load_hosting`)
- Test: `backend/tests/test_hosting.py`

**Interfaces:**
- Consumes: `redact.looks_like_key(value: str) -> bool` (exists).
- Produces: `load_hosting(env) -> Hosting` unchanged signature; in hosted mode it raises `HostingConfigError` when `OPENAI_API_KEY` is missing or malformed, and no longer raises for `OPENAI_ORG_ID` / `OPENAI_PROJECT_ID`.

- [ ] **Step 1: Write the failing tests**

In `backend/tests/test_hosting.py`, replace the parametrized case `({"OPENAI_API_KEY": CANARY}, "OPENAI_API_KEY must NOT be set")` with nothing (delete that tuple), and add the key to `GOOD`:

```python
GOOD = {"PHIUTO_MODE": "hosted", "PHIUTO_PUBLIC_URL": "https://app.phiuto.example", "PHIUTO_SECRET": SECRET,
        "PHIUTO_TERMS_URL": "https://phiuto.example/terms", "PHIUTO_PRIVACY_URL": "https://phiuto.example/privacy",
        "OPENAI_API_KEY": CANARY}
```

Then add:

```python
def test_hosted_mode_requires_the_operators_key_and_says_where_it_goes():
    """Phiuto pays: every run spends the operator's key, so a hosted server without one serves nobody."""
    bare = {k: v for k, v in GOOD.items() if k != "OPENAI_API_KEY"}
    with pytest.raises(HostingConfigError) as refused:
        load_hosting(bare)
    message = str(refused.value)
    assert "OPENAI_API_KEY is required" in message and "backend/.env" in message and "secret" in message.lower()
    with pytest.raises(HostingConfigError, match="does not look like an OpenAI API key"):
        load_hosting({**bare, "OPENAI_API_KEY": "not-a-key"})
    assert CANARY not in str(refused.value), "the refusal must not echo a secret"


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
```

Update `test_every_problem_is_reported_at_once_not_one_per_restart` so its env carries no key and its count includes the new problem:

```python
def test_every_problem_is_reported_at_once_not_one_per_restart():
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({"PHIUTO_MODE": "hosted", "PHIUTO_PROXIES": "http://proxy.example:8080"})
    assert str(refused.value).count("\n  - ") == 6          # url, secret, KEY, evasion, and the two links
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && uv run pytest -p no:warnings tests/test_hosting.py -q`
Expected: `test_hosted_mode_requires_the_operators_key_and_says_where_it_goes` FAILS (`DID NOT RAISE`), `test_org_and_project_attribution_...` FAILS (`HostingConfigError: ... OPENAI_ORG_ID ... must NOT be set`), several existing tests FAIL because `GOOD` now carries a key the current code refuses.

- [ ] **Step 3: Implement**

In `backend/phiuto/hosting.py`, replace the `_OPENAI_ENV` block and its comment:

```python
# Read by the OpenAI SDK itself (openai/_client.py), behind our back, whenever a client is built. Every
# run now spends the OPERATOR's key, so an org or project id is the operator's own attribution and is
# allowed. What stays refused is anything no code here reads — an operator's leftover from another
# project would silently change where Phiuto's own spend goes, or which endpoint it is sent to.
_OPENAI_ENV = ("OPENAI_BASE_URL", "OPENAI_ADMIN_KEY", "OPENAI_CUSTOM_HEADERS", "OPENAI_WEBHOOK_SECRET",
               "OPENAI_API_TYPE", "OPENAI_API_VERSION",
               "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_AD_TOKEN",
               # not a routing variable: OPENAI_LOG=debug makes the SDK log every request's options —
               # the prompts, and so the pages and people in them — into the container log, which no
               # erasure and no retention sweep reaches
               "OPENAI_LOG")
```

In `load_hosting`, replace the `OPENAI_API_KEY` refusal:

```python
    key = env.get("OPENAI_API_KEY", "").strip()
    if not key:
        problems.append("OPENAI_API_KEY is required: every run spends Phiuto's own key (docs/adr/0013). Put it in "
                        "backend/.env locally; in production it is a secret of the deployment (DEPLOY.md).")
    elif not looks_like_key(key):
        problems.append("OPENAI_API_KEY does not look like an OpenAI API key (keys start with sk- and are copied "
                        "whole from the API keys page).")
```

Add the import at the top of `hosting.py`: `from .redact import looks_like_key`. Update the `leftovers` message so it no longer says "every client's requests":

```python
        problems.append(f"{', '.join(leftovers)} must NOT be set in hosted mode: the OpenAI SDK reads them from the "
                        "environment by itself, and they would re-route Phiuto's own requests without any code asking "
                        "for it.")
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd backend && uv run pytest -p no:warnings tests/test_hosting.py -q`
Expected: all pass. Then run `uv run pytest -p no:warnings tests/test_api_hosted.py tests/test_golden_hosted.py tests/test_isolation.py -q` — expect FAILURES here (their fixtures still refuse a key or send the header); Task 3 fixes them. Note the count.

---

### Task 2: A URL-shape check usable without a Gateway (spec §5.1)

**Files:**
- Modify: `backend/phiuto/gateway.py:180–200` (`Gateway._check_url`)
- Test: `backend/tests/test_gateway.py`

**Interfaces:**
- Produces: `gateway.check_url_shape(url: str) -> None`, raising `GatewayRefused` for a non-http(s) scheme, no host, a disallowed port, credentials in the URL, a deny-listed registrable domain, an IP-literal host, or an internal hostname. Pure; no DNS. `Gateway._check_url` calls it first, then resolves.

- [ ] **Step 1: Write the failing test**

```python
def test_check_url_shape_refuses_what_check_url_refuses_before_dns():
    from phiuto.gateway import GatewayRefused, check_url_shape
    check_url_shape("https://acme.se/")                                   # fine
    check_url_shape("https://www.acme.se:443/about?x=1")
    for bad, why in (("ftp://acme.se/", "scheme"), ("https:///", "no host"), ("https://acme.se:8081/", "port"),
                     ("https://user:pw@acme.se/", "credentials"), ("https://www.linkedin.com/in/x", "deny-listed"),
                     ("http://127.0.0.1/", "IP-literal"), ("http://[::1]/", "IP-literal"),
                     ("http://intranet.local/", "internal"), ("http://localhost/", "internal")):
        with pytest.raises(GatewayRefused, match=why):
            check_url_shape(bad)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && uv run pytest -p no:warnings tests/test_gateway.py::test_check_url_shape_refuses_what_check_url_refuses_before_dns -q`
Expected: FAIL with `ImportError: cannot import name 'check_url_shape'`.

- [ ] **Step 3: Implement**

In `backend/phiuto/gateway.py`, add above `class Gateway`:

```python
def check_url_shape(url: str) -> None:
    """The half of the fetch policy that needs no network: scheme, host, port, credentials, the
    deny-list, IP literals and internal names. Sign-up runs it on the website a client types, so a
    private address is refused at the form and not ten seconds later inside their first run.
    ``Gateway._check_url`` runs it first and then resolves the host."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise GatewayRefused(f"scheme not allowed: {parsed.scheme or '(none)'}")
    host = (parsed.hostname or "").lower()
    if not host:
        raise GatewayRefused("no host")
    if parsed.port not in _ALLOWED_PORTS:
        raise GatewayRefused(f"port not allowed: {parsed.port}")
    if parsed.username or parsed.password:
        raise GatewayRefused("credentials in URL")
    if registrable_domain(host) in DENY_HOSTS:
        raise GatewayRefused(f"deny-listed host: {registrable_domain(host)}")
    try:
        ipaddress.ip_address(host.strip("[]"))
        raise GatewayRefused("IP-literal host")
    except ValueError:
        pass
    if host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        raise GatewayRefused("internal hostname")
```

Then make `Gateway._check_url` begin with `check_url_shape(url)` and delete the lines it now duplicates (everything from `parsed = urlparse(url)` down to the `internal hostname` raise), keeping `host = (urlparse(url).hostname or "").lower()` for the DNS part that follows.

- [ ] **Step 4: Run the tests**

Run: `cd backend && uv run pytest -p no:warnings tests/test_gateway.py -q`
Expected: all pass, including every existing `_check_url` test.

---

### Task 3: Remove the client-key seam (spec §4.2–4.4)

**Files:**
- Modify: `backend/phiuto/server.py` (`KEY_HEADER` :75, `_NO_KEY`/`_BAD_KEY` :114–116, `_client_key` :503, `/api/session` :769, `/api/key/check` :892–915, run start :1274, transcribe :1424, `create_app` :1749–1752 and :1766)
- Modify: `backend/phiuto/tenancy.py` (`run_settings` :128–150, `Runs.start` :601–609, `_admit` :637–644)
- Test: `backend/tests/test_tenancy.py`, `backend/tests/test_api_hosted.py`, `backend/tests/test_golden_hosted.py`, `backend/tests/test_isolation.py`
- Delete: `backend/tests/test_byok.py`

**Interfaces:**
- Produces: `run_settings(base: Settings, hosting: Hosting, ws_dir: Path, *, safety_id: str = "") -> Settings`; `Runs.start(principal_workspace_id, website, options, *, extras=None) -> str`; `Runs._admit(ws_id, store) -> None`. `/api/session` no longer carries `has_key`, `budget_eur`, `max_minutes`, `default_n_leads`, `max_n_leads`.

- [ ] **Step 1: Write the failing tests**

In `backend/tests/test_tenancy.py`:

```python
def test_a_hosted_run_spends_the_operators_key_from_settings(settings, tmp_path):
    from phiuto.hosting import Hosting
    from phiuto.tenancy import run_settings
    base = dataclasses.replace(settings, openai_api_key="sk-" + "proj-" + "A1b2C3d4" * 5)
    hosted = Hosting(mode="hosted", public_url="https://app.phiuto.example", secret="x" * 40)
    run = run_settings(base, hosted, tmp_path / "ws" / "abc")
    assert run.openai_api_key == base.openai_api_key and run.stealth is False and run.stealth_proxies == []
    assert run.data_dir == tmp_path / "ws" / "abc"
```

In `backend/tests/test_api_hosted.py`, delete `test_the_key_check_runs_on_the_header_key_against_the_provider` and `test_on_offline_fixtures_the_key_check_still_refuses_what_a_run_would_refuse`, and add:

```python
def test_the_session_says_nothing_about_keys_or_money(client):
    karin = join(client, KARIN)
    session = karin.get("/api/session").json()
    for gone in ("has_key", "budget_eur", "max_minutes", "default_n_leads", "max_n_leads"):
        assert gone not in json.dumps(session), gone
    assert client.get("/api/key/check").status_code == 404 and client.post("/api/key/check").status_code == 404


def test_a_run_starts_with_no_key_header(client):
    karin = join(client, KARIN)
    started = karin.post("/api/runs", json={"website": "https://nordlys.example/"})
    assert started.status_code == 200 and started.json()["run_id"]
```

Remove every `"X-OpenAI-Key"` header and every `key=` argument from the fixtures and helpers in `tests/test_api_hosted.py`, `tests/test_golden_hosted.py`, `tests/test_isolation.py` and `tests/conftest.py` (`grep -rn "X-OpenAI-Key\|canary_key" tests/` lists them). No key needs adding to the hosted test servers: `hosted_config()` builds a `Hosting` dataclass directly (it never goes through `load_hosting`), and the `settings` fixture is offline, which `_admit` already allows without a key. Delete `tests/test_byok.py`.

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_tenancy.py::test_a_hosted_run_spends_the_operators_key_from_settings tests/test_api_hosted.py::test_the_session_says_nothing_about_keys_or_money -q`
Expected: the first FAILS with `TypeError: run_settings() missing 1 required positional argument: 'api_key'`; the second FAILS on `has_key` being present.

- [ ] **Step 3: Implement — `tenancy.py`**

`run_settings`: drop the `api_key` parameter; in `changes`, drop the `"openai_api_key"` entry; in the hosted `update`, drop `openai_api_key=api_key`. Rewrite the docstring's last sentence: "the default envelope stays under the service's ceilings, and the key is the operator's own from `Settings`, in both modes."

`Runs.start`: signature `def start(self, principal_workspace_id: str, website: str, options: RunOptions, *, extras: dict[str, Any] | None = None) -> str`; delete `api_key = (api_key or "").strip()`; call `self._admit(ws_id, store)`; build the engine with `run_settings(self.base, self.hosting, ws_dir, safety_id=safety_id)`.

`_admit`: signature `def _admit(self, ws_id: str, store: Store) -> None`; replace the two `no_key` refusals with one:

```python
        if not self.base.has_key and not self.base.offline:
            raise RunRefused("no_key", "OPENAI_API_KEY is not set. Put it in backend/.env and restart — "
                                       "or start with PHIUTO_OFFLINE=1.")
```

- [ ] **Step 4: Implement — `server.py`**

Delete `KEY_HEADER`, `_NO_KEY`, `_BAD_KEY`, `_client_key`, the whole `check_key` route (`@router.post("/api/key/check")` … `return report.model_dump()`), and the `key_check.workspace` bucket in `_limits` if it is listed there. At the two remaining call sites (`key = _client_key(request)` in the run-start route and the transcribe route) delete the line and every use of `key` that follows — `runs.start(..., api_key=key, ...)` becomes `runs.start(principal.workspace_id, website, options, extras=extras)`; the transcription path reads the key from `state.settings` as local mode already does. In `/api/session`, delete `"has_key"`, `"budget_eur"`, `"max_minutes"`, `"default_n_leads"`, `"max_n_leads"`. In `create_app`, delete the `if hosting.hosted and settings.openai_api_key:` block and `state.key_http_client = None`. Update the module docstring bullet "The client's key is never stored" to:

```
* **One key, the operator's.** ``OPENAI_API_KEY`` from the environment in both modes (docs/adr/0013).
  Nothing key-shaped is read from a request, kept in a browser, or written anywhere.
```

- [ ] **Step 5: Run the affected suites**

Run: `cd backend && uv run pytest -p no:warnings tests/test_tenancy.py tests/test_api_hosted.py tests/test_golden_hosted.py tests/test_isolation.py tests/test_lifecycle.py -q`
Expected: all pass. `grep -rn "X-OpenAI-Key\|_client_key\|key_http_client\|api_key=" phiuto/ tests/` returns only `llm.py`/`keycheck.py` SDK construction lines and `run_settings`' internals.

---

### Task 4: The key is checked once, at boot (spec §4.2)

**Files:**
- Modify: `backend/phiuto/server.py` (`_lifespan`)
- Test: `backend/tests/test_api_hosted.py`

**Interfaces:**
- Consumes: `keycheck.check_key(api_key, *, http_client=None, strong_models=None, fast_models=None, confirm_strong=False, base_url=None) -> KeyReport` with `.ok: bool`, `.code: str`, `.message: str`.
- Produces: `app.state.key_check_client: httpx.AsyncClient | None` — a test injects a `MockTransport` client before startup; `None` means the SDK builds its own. Startup raises `RuntimeError` with the report's message when `report.ok` is False.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_hosted_server_refuses_to_boot_on_a_key_the_provider_rejects(settings, tmp_path):
    from phiuto.server import create_app
    from phiuto.hosting import load_hosting
    import httpx
    from starlette.testclient import TestClient

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key provided", "code": "invalid_api_key"}})

    # offline=False so the boot check runs; nothing else in the lifespan touches the network before it
    app = create_app(dataclasses.replace(settings, offline=False, openai_api_key=canary_key()), hosted_config())
    app.state.key_check_client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    with pytest.raises(RuntimeError, match="invalid_key"):      # the report's code is in the message
        with TestClient(app):
            pass


def test_offline_fixtures_skip_the_boot_key_check(serve):
    client = serve(hosted_config())          # conftest serves offline fixtures: no provider is reachable
    assert client.get("/api/session").status_code == 200
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_api_hosted.py::test_a_hosted_server_refuses_to_boot_on_a_key_the_provider_rejects -q`
Expected: FAIL — `DID NOT RAISE` (the server boots and never asks the provider).

- [ ] **Step 3: Implement**

In `create_app`, after `state.llm_factory = _make_llm`, add `state.key_check_client = None`. In `_lifespan`, before the runs supervisor is built:

```python
    if hosting.hosted and not settings.offline:
        # Once, as the operator: a key the provider rejects, or an account with no credit, serves
        # nobody, and finding that out on a client's first run is the wrong moment. The same
        # fail-closed rule as every hosting check — refuse to start, say why. Offline fixtures
        # reach no provider and skip it, exactly as they skip the terms-URL check.
        report = await keycheck.check_key(settings.openai_api_key, http_client=state.key_check_client,
                                          strong_models=[settings.model_strong] if settings.model_strong else None)
        if not report.ok:
            raise RuntimeError(f"OPENAI_API_KEY was refused at startup — {report.code}: {report.message}. "
                               "Hosted mode cannot start on a key that does not work.")
        log.info("startup key check: ok (%s)", report.code)
```

Ensure `from . import keycheck` is imported at module level in `server.py` (it already is for the deleted route — keep it).

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_api_hosted.py -q`
Expected: all pass.

---

### Task 5: Signup takes a website and starts the first run (spec §5)

**Files:**
- Modify: `backend/phiuto/server.py` (`SignupBody` :204, `signup` :778–801, `_signed_in` :635)
- Modify: `backend/phiuto/control.py` (`sign_up` :482–510)
- Test: `backend/tests/test_api_hosted.py`, `backend/tests/test_control.py`

**Interfaces:**
- Consumes: `gateway.check_url_shape`, `gateway.normalise_url(raw) -> str` (exists), `models.registrable_domain(url) -> str`, `Runs.start(...)` (Task 3), `RunRefused(code, message)`.
- Produces: `SignupBody(email, password, website, invite=None, accept_terms=False)`; `ControlPlane.sign_up(email, password_hash, *, invite_token=None, website="", terms_version="") -> tuple[User, Workspace]` — creates the workspace named from the domain and stores `website` only when it creates the workspace; response JSON gains `"run_id": str | None` and `"run_refused": {"code": str, "message": str} | None`.

- [ ] **Step 1: Write the failing tests**

In `backend/tests/test_api_hosted.py`, replace `test_open_sign_up_needs_no_invitation_when_the_operator_says_so`:

```python
def test_sign_up_is_email_password_website_and_the_first_run_starts_at_once(serve):
    client = serve(hosted_config(signup="open"))
    signed = Tenant(client).post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD, "accept_terms": True,
                                                           "website": "nordlys.example"})
    body = signed.json()
    assert signed.status_code == 200 and body["workspace"]["name"] == "Nordlys"
    assert body["run_id"] and body["run_refused"] is None
    run = Tenant(client).adopt(signed).get(f"/api/runs/{body['run_id']}").json()
    assert run["website"] == "https://nordlys.example/" and run["options"]["review"] is True
    ws = client.app.state.control.get_workspace(body["workspace"]["id"])
    assert ws.website == "https://nordlys.example/"


def test_signup_normalises_the_website_to_its_origin(serve):
    client = serve(hosted_config(signup="open"))
    body = Tenant(client).post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD, "accept_terms": True,
                                                         "website": "https://www.nordlys.example/about?x=1"}).json()
    assert client.app.state.control.get_workspace(body["workspace"]["id"]).website == "https://www.nordlys.example/"


def test_a_private_or_deny_listed_website_is_refused_at_the_form(serve):
    client = serve(hosted_config(signup="open"))
    for site in ("http://127.0.0.1/", "https://linkedin.com/company/x", "not a website", "ftp://nordlys.example/"):
        refused = Tenant(client).post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD,
                                                                "accept_terms": True, "website": site})
        assert refused.status_code == 400 and refused.json()["code"] == "invalid_website", site


def test_signup_succeeds_even_when_no_run_slot_is_free(serve):
    client = serve(hosted_config(signup="open", max_runs_global=1))
    first = Tenant(client).post("/api/auth/signup", json={"email": KARIN, "password": PASSWORD, "accept_terms": True,
                                                          "website": "nordlys.example"}).json()
    assert first["run_id"]
    second = Tenant(client).post("/api/auth/signup", json={"email": "sven@dalarna.example", "password": PASSWORD,
                                                           "accept_terms": True, "website": "dalarna-mekan.example"})
    body = second.json()
    assert second.status_code == 200 and body["run_id"] is None and body["run_refused"]["code"] == "at_capacity"


def test_joining_an_existing_workspace_keeps_its_website_and_starts_no_run(client):
    karin = join(client, KARIN)
    invite = client.app.state.control.create_invite(karin.workspace_id, workspace_name="")
    body = Tenant(client).post("/api/auth/signup", json={"email": "tove@nordlys.example", "password": PASSWORD,
                                                         "accept_terms": True, "invite": invite,
                                                         "website": "https://elsewhere.example/"}).json()
    assert body["run_id"] is None and body["run_refused"] is None
    assert client.app.state.control.get_workspace(karin.workspace_id).website == "https://nordlys.example/"
```

Update `conftest.join(client, email, workspace_name="Nordlys AB", password=PASSWORD)` to `join(client, email, website="nordlys.example", password=PASSWORD)` posting `"website"` instead of `"workspace_name"`. **Its third argument changes meaning**, and the suite calls it positionally with a company name in several places (`grep -rn 'join(client, [A-Za-z_"@.]*, "' tests/` — e.g. `join(client, SVEN, "Dalarna Mekan AB")` in `test_lifecycle.py`): change each to `website="<that tenant's fixture site>"` (`dalarna-mekan.example`, `varmland-stal.example`, …), or they will post a company name as a website and be refused with `invalid_website`. `hosted_config(max_runs_global=1)` sets the `Hosting` field of that name directly. `control.create_invite(workspace_id=None, workspace_name="", ttl_hours=...)` is the real signature.

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_api_hosted.py -k "sign_up or signup or joining" -q`
Expected: all five FAIL — `422` on the unknown `website` field, or `KeyError: 'run_id'`.

- [ ] **Step 3: Implement — `control.py`**

Change `sign_up`'s signature to `(self, email, password_hash, *, invite_token=None, website="", terms_version="")`. Where it creates a workspace:

```python
            else:
                # named from the site: "acme.se" → "Acme". The account page lets a client rename it.
                label = registrable_domain(website).split(".")[0].capitalize() if website else ""
                name = (invite.workspace_name if invite else "") or label
                ws_id, created = self._insert_workspace(name, website), True
```

Add `from .models import registrable_domain` to `control.py` if not imported. Delete the `workspace_name` parameter everywhere it was threaded (`grep -n workspace_name phiuto/control.py phiuto/server.py`).

- [ ] **Step 4: Implement — `server.py`**

```python
class SignupBody(BaseModel):
    email: str = Field(max_length=400)
    password: str = Field(max_length=1024)
    website: str = Field(max_length=2000)
    invite: str | None = Field(default=None, max_length=600)
    accept_terms: bool = False
```

In `signup`, after the terms check and before the invite check:

```python
    try:
        website = normalise_url(body.website)
        check_url_shape(website)
    except GatewayRefused as exc:
        raise Problem(400, f"That does not look like a website Phiuto can read ({exc}). Enter your company's "
                           "public address, like acme.se.", code="invalid_website") from None
```

Import `from .gateway import GatewayRefused, check_url_shape, normalise_url`. Pass `website=website` to `control.sign_up` (drop `workspace_name=`). Replace `return _signed_in(request, user.id)` with:

```python
    response = _signed_in(request, user.id)
    payload = json.loads(response.body)
    payload["run_id"], payload["run_refused"] = None, None
    if _workspace_created(payload, control, website):
        try:
            payload["run_id"] = request.app.state.runs.start(
                user.workspace_id, website, RunOptions(review=True), extras={"user_id": user.id})
        except RunRefused as exc:
            # the account exists either way: a full queue is the service's problem, not a reason to
            # refuse a sign-up. The run screen offers the retry.
            payload["run_refused"] = {"code": exc.code, "message": str(exc)}
    out = JSONResponse(payload)
    out.raw_headers = [h for h in response.raw_headers if h[0].lower() == b"set-cookie"] + out.raw_headers
    return out
```

with the helper:

```python
def _workspace_created(payload: dict[str, Any], control: ControlPlane, website: str) -> bool:
    """Only a sign-up that CREATED the workspace starts its first run; a second user joining an
    existing one has nothing to start and must not overwrite the website that is already there."""
    ws = control.get_workspace(payload["workspace"]["id"])
    return ws is not None and ws.website == website and control.count_users(ws.id) == 1
```

Add `ControlPlane.count_users(ws_id) -> int` (`SELECT COUNT(*) FROM users WHERE workspace_id=?`) if it does not exist. Confirm the `set-cookie` header copy works with Starlette's `JSONResponse` in a test; if `raw_headers` is awkward, build the session with `state.control.create_session` directly in `signup` and call `auth.set_session_cookie(out, state.hosting, token)` — the same two lines `_signed_in` uses.

- [ ] **Step 5: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_api_hosted.py tests/test_control.py tests/test_auth.py -q`
Expected: all pass.

---

### Task 6: An approved edit is stored and reused (spec §6.2)

**Files:**
- Modify: `backend/phiuto/context.py` (`Ctx`), `backend/phiuto/understand.py:620–632`, `backend/phiuto/store.py:1101–1106`, `backend/phiuto/engine.py:205–216`
- Test: `backend/tests/test_lifecycle.py`

**Interfaces:**
- Produces: `Ctx.content_key: str = ""` (set by `derive_product_model`); `Store.save_seller_model(content_key, model, status="derived", *, document_ids=None)` — `None` inherits `document_ids` from the newest row with the same key; the engine saves `status="approved"` on a model edit.

- [ ] **Step 1: Write the failing test**

```python
def test_an_approved_edit_survives_a_parked_release(serve):
    """The client corrects the offer at review; the run is released for capacity; the next run must
    read the CORRECTED model — and pay nothing to derive it."""
    client = serve(hosted_config(max_runs_global=1))
    karin = join(client, KARIN)
    run_id = karin.post("/api/runs", json={"website": "https://nordlys.example/", "options": {"review": True}}).json()["run_id"]
    await_status(client, run_id, "awaiting_user", karin.workspace_id)
    run = karin.get(f"/api/runs/{run_id}").json()
    edited = {**run["model"], "offer": {**run["model"]["offer"], "value": "Sustainability reporting for mid-sized manufacturers"}}
    assert karin.post(f"/api/runs/{run_id}/approve", json={"stage": "model", "model": edited,
                                                         "review_token": run["review_token"]}).json()["ok"] is True
    await_status(client, run_id, "done", karin.workspace_id)
    store = client.app.state.workspaces.store_for(karin.workspace_id)
    latest = store.latest_seller_model()
    assert latest["status"] == "approved" and latest["offer"]["value"].startswith("Sustainability reporting")

    again = karin.post("/api/runs", json={"website": "https://nordlys.example/"}).json()["run_id"]
    await_status(client, again, "done", karin.workspace_id)
    second = karin.get(f"/api/runs/{again}").json()
    assert second["model"]["offer"]["value"].startswith("Sustainability reporting")
    assert any(ev.get("reused") == "product_model" for ev in second["events"]), "no product.model call for run two"
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py::test_an_approved_edit_survives_a_parked_release -q`
Expected: FAIL — `latest["status"] == "derived"` (the edit was written to the run row only).

- [ ] **Step 3: Implement**

`context.py`, in `Ctx`: add `content_key: str = ""   # what the seller model and playbook are stored under; set by understand.derive_product_model`.

`understand.py`, in `derive_product_model`, after `key = await asyncio.to_thread(_content_key, ...)`: add `ctx.content_key = key`.

`store.py`, `save_seller_model`:

```python
    def save_seller_model(self, content_key: str, model: dict[str, Any], status: str = "derived", *,
                          document_ids: Sequence[str] | None = None) -> str:
        """A NEW row; the newest one wins (latest_seller_model). Without ``document_ids`` (the approve
        path) the row is read from what the newest row with the same key was read from — an approved
        edit is the derived model it was made from, edited — so deleting one of those documents
        still deletes the edit."""
        if document_ids is None:
            prior = self.latest_seller_model(content_key=content_key)
            document_ids = _loads(prior.get("document_ids", "[]")) if prior and "document_ids" in prior else []
        model_id = uuid.uuid4().hex[:12]
        ...
```

(`latest_seller_model` must include `"document_ids": row["document_ids"]` in its returned dict — add it.)

`engine.py`, after `model = ProductModel.model_validate(edits["model"])`:

```python
                store.update_run(run_id, model_json=model.model_dump())
                if ctx.content_key:
                    # the workspace's model from now on: a release, or the next run, reads THIS, not
                    # the derived one it corrects (latest_seller_model: the newest row wins)
                    store.save_seller_model(ctx.content_key, model.model_dump(), status="approved")
```

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py tests/test_understand_documents.py tests/test_store_hosted.py -q`
Expected: all pass.

---

### Task 7: Parked release says why, and a day-old park is released anyway (spec §6.2)

**Files:**
- Modify: `backend/phiuto/tenancy.py` (`_release_parked` :670–706, `sweep_all` :899)
- Test: `backend/tests/test_lifecycle.py`

**Interfaces:**
- Produces: the release event is `add_event(run_id, "info", <message>, {"reason": "parked_released"})`; `Runs.release_stale_parked(max_age_s: float = 86400.0, now: datetime | None = None) -> int` returns how many were released; `sweep_all` calls it.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_released_park_is_labelled_so_the_screen_can_say_what_happened(serve):
    """Same set-up as test_a_run_parked_at_its_review_gives_its_slot_up_to_a_waiting_client_only_after_the_limit
    above: SVEN, SITE, PARKED and Tenant.run_to are this module's helpers."""
    client = serve(hosted_config(max_runs_global=1))
    karin, sven = join(client, KARIN), join(client, SVEN, website="dalarna-mekan.example")
    parked = karin.run_to("awaiting_user", options=PARKED)
    runs = client.app.state.runs
    runs._parked_limit_s = 0.0                                       # noqa: SLF001 — "ten minutes later", for a test
    refused = sven.post("/api/runs", json={"website": "https://dalarna-mekan.example/"})
    assert (refused.status_code, refused.json()["code"]) == (429, "at_capacity")
    await_status(client, parked, "cancelled", karin.workspace_id)
    events = karin.get(f"/api/runs/{parked}").json()["events"]
    release = next(ev for ev in events if ev.get("reason") == "parked_released")
    assert "your reading is saved" in release["message"] and "Find companies" in release["message"]


def test_a_park_older_than_a_day_is_released_on_a_quiet_service(serve):
    from datetime import datetime, timedelta, timezone
    client = serve(hosted_config())
    karin = join(client, KARIN)
    parked = karin.run_to("awaiting_user", options=PARKED)
    runs = client.app.state.runs
    assert runs.release_stale_parked(now=datetime.now(timezone.utc) + timedelta(hours=23)) == 0
    assert runs.release_stale_parked(now=datetime.now(timezone.utc) + timedelta(hours=25)) == 1
    await_status(client, parked, "cancelled", karin.workspace_id)
```

(`release_stale_parked` compares against `runs.updated_at`, which `Runs._clock()` writes in UTC; the test passes an aware `now` for the same reason. If `_clock()` returns naive datetimes, pass naive ones — match what `_release_parked` already does with `datetime.fromisoformat(row["updated_at"])`.)

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py -k "released_park or older_than_a_day" -q`
Expected: the first FAILS (`StopIteration` — the reason is `parked_limit`); the second FAILS with `AttributeError: 'Runs' object has no attribute 'release_stale_parked'`.

- [ ] **Step 3: Implement**

In `_release_parked`, replace the `add_event` call:

```python
        try:
            live.store.add_event(live.run_id, "info",
                                 "We paused this run to let another client through — your reading is saved. Press "
                                 "Find companies to continue; what Phiuto understood is reused, at no cost.",
                                 {"reason": "parked_released"})
```

Extract the closing of one live run into a helper and add the stale path:

```python
    def _release(self, live: _LiveRun) -> None:
        live.store.add_event(live.run_id, "info",
                             "We paused this run to let another client through — your reading is saved. Press "
                             "Find companies to continue; what Phiuto understood is reused, at no cost.",
                             {"reason": "parked_released"})
        live.stopping = "parked"
        if not live.engine.cancel(live.run_id):
            live.task.cancel()

    def release_stale_parked(self, max_age_s: float = 24 * 3600.0, now: datetime | None = None) -> int:
        """A review nobody came back to. On a quiet service a parked run is never cut off for another
        client — but a run parked for a day is holding a slot and a Chromium for nobody. Its reading is
        kept (Task 6 stored what was approved; the derived model was stored before the pause)."""
        now = now or self._clock()
        released = 0
        for live in list(self._live.values()):
            if live.stopping or live.task.done():
                continue
            try:
                row = live.store.get_run(live.run_id)
                if row is None or row["status"] != "awaiting_user":
                    continue
                since = datetime.fromisoformat(str(row["updated_at"]))
            except (sqlite3.Error, TypeError, ValueError):
                continue
            if (now - since).total_seconds() >= max_age_s:
                self._release(live)
                released += 1
        return released
```

Have `_release_parked` call `self._release(live)` instead of its inline event + cancel. In `sweep_all`, first line of the body: `total = {"workspaces": 0, "payloads": 0, "runs": 0, "events": 0, "parked_released": self.release_stale_parked(now=now)}`.

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py -q`
Expected: all pass, including `test_a_run_parked_at_its_review_gives_its_slot_up_to_a_waiting_client_only_after_the_limit` (update its expected `reason` if it asserts `parked_limit`).

---

### Task 8: The register cursor lives in the workspace (spec §7.1)

**Files:**
- Modify: `backend/phiuto/store.py` (schema, `_MIGRATIONS`, new methods), `backend/phiuto/discover.py` (`Discovery.__init__` :243, `_next_hit` :510–531)
- Test: `backend/tests/test_discover.py`, `backend/tests/test_store_hosted.py`

**Interfaces:**
- Produces: `Store.get_register_cursor(country: str, register: str, codes_hash: str) -> int` (0 when absent); `Store.set_register_cursor(country, register, codes_hash, next_page: int) -> None`; `discover.codes_hash(codes: Sequence[str]) -> str` (sha256 of the sorted, casefolded codes, 16 hex chars).

- [ ] **Step 1: Write the failing tests**

In `backend/tests/test_store_hosted.py`:

```python
def test_the_register_cursor_is_per_query_and_survives_reopening(settings):
    from phiuto.store import Store
    store = Store(settings)
    assert store.get_register_cursor("SE", "scb", "abc123") == 0
    store.set_register_cursor("SE", "scb", "abc123", 3)
    store.set_register_cursor("SE", "scb", "other", 1)
    assert Store(settings).get_register_cursor("SE", "scb", "abc123") == 3
    assert Store(settings).get_register_cursor("SE", "scb", "other") == 1
    assert Store(settings).get_register_cursor("NO", "brreg", "abc123") == 0
```

In `backend/tests/test_discover.py`, using the module's own helpers — `FakeRegister(hits, counts)` (`code == "fixture"`, `countries == {"SE"}`, `enumerate(q)` slices `hits[q.page*q.limit:]` and records every `q` in `.queries`), `_hit(name, domain, orgnr, employees)`, `_ctx(settings, store, sources)` and `_goal_and_model(geographies)`:

```python
def _rows(n: int) -> list[RegisterHit]:
    return [_hit(f"c{i}", f"c{i}.example", str(5560000000 + i), 20) for i in range(n)]


async def _two_runs_share_a_cursor(settings, store, register: FakeRegister) -> tuple[list[str], int]:
    from phiuto.discover import Discovery, codes_hash
    seen: list[str] = []
    for _ in range(2):                                   # two runs, one workspace store
        ctx = _ctx(settings, store, Sources(registers=[register]))
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        disc.codes = ["25.11"]
        hits = [await disc._next_hit("SE", register, [1]) for _ in range(50)]   # one page per run
        seen.extend(h.name for h in hits if h)
    return seen, store.get_register_cursor("SE", register.code, codes_hash(["25.11"]))


def test_a_second_run_continues_the_register_where_the_first_stopped(settings, store):
    register = FakeRegister(_rows(150), {"25.11": 150})
    seen, cursor = asyncio.run(_two_runs_share_a_cursor(settings, store, register))
    assert seen == [f"c{i}" for i in range(100)], "run two read page 1, not page 0 again"
    assert cursor == 2 and [q.page for q in register.queries] == [0, 1]


def test_a_changed_query_starts_its_own_cursor(settings, store):
    from phiuto.discover import codes_hash
    store.set_register_cursor("SE", "fixture", codes_hash(["25.11"]), 2)
    assert store.get_register_cursor("SE", "fixture", codes_hash(["25.11", "25.62"])) == 0
    assert codes_hash(["25.62", "25.11"]) == codes_hash(["25.11", "25.62"]), "order-independent"


def test_a_resumed_cursor_past_the_end_marks_the_register_exhausted(settings, store):
    from phiuto.discover import Discovery, codes_hash
    register = FakeRegister(_rows(20), {"25.11": 20})
    store.set_register_cursor("SE", register.code, codes_hash(["25.11"]), 5)     # the register shrank
    async def go():
        ctx = _ctx(settings, store, Sources(registers=[register]))
        goal, model = _goal_and_model(["Sweden"])
        disc = Discovery(ctx, goal, model, {"nordlys.example"}, [])
        disc.codes = ["25.11"]
        first = await disc._next_hit("SE", register, [3])
        return first, ("SE", register.code) in disc._exhausted, store.get_register_cursor("SE", register.code, codes_hash(["25.11"]))
    first, exhausted, cursor = asyncio.run(go())
    assert first is None and exhausted and cursor == 5, "an empty page past the end exhausts; it does not advance forever"
```

`Sources` and `RegisterHit` are already imported at the top of `test_discover.py` (`_ctx`'s signature and `_hit` use them); add them to the import line if a name is missing.

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_store_hosted.py::test_the_register_cursor_is_per_query_and_survives_reopening tests/test_discover.py -k cursor -q`
Expected: FAIL — `AttributeError: 'Store' object has no attribute 'get_register_cursor'`; the two-runs test reads `c0..c49` twice.

- [ ] **Step 3: Implement — `store.py`**

Add to the schema string, after `strategies`:

```sql
CREATE TABLE IF NOT EXISTS register_cursor (
  country TEXT NOT NULL, register TEXT NOT NULL, codes_hash TEXT NOT NULL,
  next_page INTEGER NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY (country, register, codes_hash)
);
```

(`CREATE TABLE IF NOT EXISTS` is how every table here is created, so an existing workspace gains it on open; nothing in `_MIGRATIONS` is needed.) Add the methods beside `save_seller_model`:

```python
    # -- the register cursor: where paging got to, per query, so a later run continues instead of
    # re-reading page 0 (docs/adr/0013). Keyed by the query — a changed sector is a new query.
    def get_register_cursor(self, country: str, register: str, codes_hash: str) -> int:
        row = self._one("SELECT next_page FROM register_cursor WHERE country=? AND register=? AND codes_hash=?",
                        (country, register, codes_hash))
        return int(row["next_page"]) if row else 0

    def set_register_cursor(self, country: str, register: str, codes_hash: str, next_page: int) -> None:
        self._run("INSERT INTO register_cursor(country,register,codes_hash,next_page,updated_at) VALUES(?,?,?,?,?) "
                  "ON CONFLICT(country,register,codes_hash) DO UPDATE SET next_page=excluded.next_page, "
                  "updated_at=excluded.updated_at", (country, register, codes_hash, int(next_page), now_iso()))
```

(`self._one` — use whatever single-row helper `Store` already has; `grep -n "def _one\|def _row\|fetchone" phiuto/store.py`.)

- [ ] **Step 4: Implement — `discover.py`**

Add near `_REGISTER_PAGE`:

```python
def codes_hash(codes: Sequence[str]) -> str:
    """The cursor's key for a set of NACE classes: order- and case-independent, short."""
    return hashlib.sha256("|".join(sorted(c.strip().casefold() for c in codes if c.strip())).encode()).hexdigest()[:16]
```

In `_next_hit`, replace `page_no = self._register_page.get(key, 0)` with:

```python
            if key not in self._register_page:
                # seeded from the workspace on first use, AFTER the codes are confirmed (they are the key)
                self._register_page[key] = self.ctx.store.get_register_cursor(country, reg.code, codes_hash(self.codes))
            page_no = self._register_page[key]
```

and after `self._register_page[key] = page_no + 1` add:

```python
            self.ctx.store.set_register_cursor(country, reg.code, codes_hash(self.codes), page_no + 1)
```

Keep `if not page.hits: self._exhausted.add(key)` — a resumed cursor past the end reads one empty page, marks the register exhausted, and advances by exactly one (the test pins `cursor == 5`: make the write-back conditional on `page.hits`, so an empty page does not move the cursor).

- [ ] **Step 5: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_discover.py tests/test_store_hosted.py tests/test_golden.py tests/test_golden_hosted.py -q`
Expected: all pass. The goldens must not move: a fresh workspace's cursor is 0, exactly as before.

---

### Task 9: A delivered company is never qualified twice (spec §7.2)

**Files:**
- Modify: `backend/phiuto/store.py` (new method), `backend/phiuto/tenancy.py` (`Runs.start`), `backend/phiuto/engine.py:222`
- Test: `backend/tests/test_store_hosted.py`, `backend/tests/test_lifecycle.py`

**Interfaces:**
- Produces: `Store.delivered_domains() -> set[str]` — registrable domains of every lead in every run's `result_json`; `Runs.start` puts them in `extras["exclude_domains"]`; the engine adds them to `known` before discovery.

- [ ] **Step 1: Write the failing tests**

```python
def test_delivered_domains_are_read_from_every_runs_result(settings):
    from phiuto.store import Store
    store = Store(settings)
    store.create_run("run-a", "https://nordlys.example/", {})
    store.update_run("run-a", result_json={"leads": [{"company": {"domain": "hallsta-verkstad.example"}},
                                                     {"company": {"domain": "www.smaland-plast.example"}}]})
    store.create_run("run-b", "https://nordlys.example/", {})
    store.update_run("run-b", result_json={"leads": [{"company": {"domain": "dalarna-mekan.example"}}]})
    store.create_run("run-c", "https://nordlys.example/", {})                    # never finished: no result
    assert store.delivered_domains() == {"hallsta-verkstad.example", "smaland-plast.example", "dalarna-mekan.example"}
    assert Store(settings).delivered_domains() == store.delivered_domains()
```

(`Store.create_run(run_id, website, options)` and `update_run(run_id, **columns)` are the store's real methods; `www.` is stripped by `registrable_domain`.)

```python
def test_find_more_never_delivers_a_company_the_workspace_already_has(serve):
    client = serve(hosted_config())
    karin = join(client, KARIN)
    first = karin.post("/api/runs", json={"website": "https://nordlys.example/"}).json()["run_id"]
    await_status(client, first, "done", karin.workspace_id)
    got = {l["company"]["domain"] for l in karin.get(f"/api/runs/{first}").json()["result"]["leads"]}
    assert got
    second = karin.post("/api/runs", json={"website": "https://nordlys.example/"}).json()["run_id"]
    await_status(client, second, "done", karin.workspace_id)
    run2 = karin.get(f"/api/runs/{second}").json()
    again = {l["company"]["domain"] for l in run2["result"]["leads"]}
    assert not (got & again), f"delivered twice: {got & again}"
    assert set(run2["extras"]["exclude_domains"]) >= got
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_store_hosted.py::test_delivered_domains_are_read_from_every_runs_result tests/test_lifecycle.py::test_find_more_never_delivers_a_company_the_workspace_already_has -q`
Expected: `AttributeError: 'Store' object has no attribute 'delivered_domains'`; the second delivers the same fixture companies twice.

- [ ] **Step 3: Implement**

`store.py`:

```python
    def delivered_domains(self) -> set[str]:
        """Every company this workspace has already been given, from every run's result. A later run
        treats them as known — never qualified again on the operator's bill, never shown twice."""
        out: set[str] = set()
        for row in self._all("SELECT result_json FROM runs WHERE result_json IS NOT NULL"):
            payload = _loads(row["result_json"])
            for lead in (payload.get("leads") or []) if isinstance(payload, dict) else []:
                domain = ((lead or {}).get("company") or {}).get("domain") or ""
                if domain:
                    out.add(registrable_domain(domain))
        return out
```

(`self._all` — the store's fetchall helper; `registrable_domain` from `.models`.)

`tenancy.py`, in `Runs.start`, after `extras = _plain_json(extras or {})` and before `self._admit`:

```python
        # what this workspace already has: the engine qualifies none of them again (docs/adr/0013)
        extras["exclude_domains"] = sorted(store.delivered_domains())
```

(move `store = self.workspaces.store_for(ws_id)` above this line.)

`engine.py`, at `known: set[str] = {model.seller_domain}`:

```python
        known: set[str] = {model.seller_domain, *_run_extras(ctx).get("exclude_domains", [])}
```

(`_run_extras` lives in `understand.py`; import it, or read `store.get_run(run_id)["extras"]` the same way.)

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_store_hosted.py tests/test_lifecycle.py tests/test_golden_hosted.py -q`
Expected: all pass.

---

### Task 10: The batch, and what the client cannot set (spec §7.3, §8)

**Files:**
- Modify: `backend/phiuto/config.py:109,186`, `backend/phiuto/tenancy.py` (`clamp_options` :152–171)
- Test: `backend/tests/test_tenancy.py`, `backend/tests/test_api_hosted.py`

**Interfaces:**
- Produces: `Settings.default_n_leads` default **25** (`PHIUTO_N_LEADS`); in hosted mode `clamp_options` returns `RunOptions` with `n_leads=None`, `budget_eur=None`, `max_minutes=None`, `thorough=False` whatever the client sent.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_batch_is_twenty_five_by_default():
    from phiuto.config import Settings
    assert Settings().default_n_leads == 25


def test_client_sent_money_fields_are_ignored_not_refused(client):
    karin = join(client, KARIN)
    started = karin.post("/api/runs", json={"website": "https://nordlys.example/",
                                            "options": {"budget_eur": 0.01, "max_minutes": 1, "n_leads": 50, "thorough": True}})
    assert started.status_code == 200
    run = karin.get(f"/api/runs/{started.json()['run_id']}").json()
    assert run["options"]["budget_eur"] is None and run["options"]["max_minutes"] is None
    assert run["options"]["n_leads"] is None and run["options"]["thorough"] is False


def test_local_mode_still_honours_its_own_envelope(settings):
    from phiuto.hosting import Hosting
    from phiuto.models import RunOptions
    from phiuto.tenancy import clamp_options
    out = clamp_options(RunOptions(budget_eur=2.0, n_leads=7), Hosting(), settings)
    assert out.budget_eur == 2.0 and out.n_leads == 7
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_tenancy.py -k "batch or envelope" tests/test_api_hosted.py::test_client_sent_money_fields_are_ignored_not_refused -q`
Expected: `assert 10 == 25` fails; the hosted test finds `budget_eur == 0.5` (clamped, not ignored).

- [ ] **Step 3: Implement**

`config.py:109`: `default_n_leads: int = 25` and the comment `# the batch a run qualifies; Find more asks for the next one (docs/adr/0013)`; line 186 default `25`.

`clamp_options`, after `update["brief"] = ...`:

```python
    if hosting.hosted:
        # the client sees counts, never euros (docs/adr/0013 §8): the envelope, the batch and the
        # long-running search are the operator's settings. Sent anyway — an older tab — they are
        # dropped, not refused: a client mid-session must not be stranded by a deploy.
        update.update(n_leads=None, budget_eur=None, max_minutes=None, thorough=False)
        return options.model_copy(update=update)
```

before the existing `if options.n_leads is not None:` block, which then applies to local mode only.

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_tenancy.py tests/test_api_hosted.py tests/test_golden.py -q`
Expected: all pass. If a golden pinned `n_leads == 10`, its expectation moves to 25 — say so in the report; that is the batch, not a regression.

---

### Task 11: The universe on the run, and *Find more* (spec §7.4)

**Files:**
- Modify: `backend/phiuto/models.py` (`RunResult`), `backend/phiuto/engine.py` (deliver stage ~:326), `backend/phiuto/server.py` (`GET /api/runs/{id}`, `POST /api/runs` when the body has no options)
- Test: `backend/tests/test_lifecycle.py`, `backend/tests/test_api_hosted.py`

**Interfaces:**
- Produces: `RunResult.register_total: int | None = None`, `RunResult.covered: list[str] = []`, `RunResult.uncovered: list[str] = []`; `GET /api/runs/{id}` JSON gains `"delivered_count": int`; `POST /api/runs` with `{"website": ..., "continue": true}` copies `options_json` from the workspace's newest run for that website and sets `review=False`.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_result_carries_the_universe_and_its_coverage(serve):
    client = serve(hosted_config())
    karin = join(client, KARIN)
    run_id = karin.post("/api/runs", json={"website": "https://nordlys.example/"}).json()["run_id"]
    await_status(client, run_id, "done", karin.workspace_id)
    run = karin.get(f"/api/runs/{run_id}").json()
    assert isinstance(run["result"]["register_total"], int) and run["result"]["covered"] == ["SE"]
    assert run["delivered_count"] == len(run["result"]["leads"])


def test_find_more_reuses_the_approved_options_so_the_model_is_reused(serve):
    client = serve(hosted_config())
    karin = join(client, KARIN)
    first = karin.post("/api/runs", json={"website": "https://nordlys.example/",
                                          "options": {"review": True, "geographies": ["Sweden"], "brief": "foundries only"}}).json()["run_id"]
    await_status(client, first, "awaiting_user", karin.workspace_id)
    run = karin.get(f"/api/runs/{first}").json()
    karin.post(f"/api/runs/{first}/approve", json={"stage": "model", "review_token": run["review_token"]})
    await_status(client, first, "done", karin.workspace_id)
    more = karin.post("/api/runs", json={"website": "https://nordlys.example/", "continue": True}).json()["run_id"]
    await_status(client, more, "done", karin.workspace_id)
    second = karin.get(f"/api/runs/{more}").json()
    assert second["options"]["geographies"] == ["Sweden"] and second["options"]["brief"] == "foundries only"
    assert second["options"]["review"] is False
    assert any(ev.get("reused") == "product_model" for ev in second["events"])
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py -k "universe or find_more_reuses" -q`
Expected: `KeyError: 'register_total'`; the second re-derives (no `reused` event) because a fresh `RunOptions()` has a different content key.

- [ ] **Step 3: Implement**

`models.py`, `RunResult`: add `register_total: int | None = None`, `covered: list[str] = []`, `uncovered: list[str] = []` with the comment `# the open registers' count for this query and which countries it covers (docs/adr/0013 §7.4); free — a register total`.

`engine.py`, where `RunResult` is built at the deliver stage: `covered, uncovered = disc.coverage()` and pass `register_total=disc.register_total, covered=covered, uncovered=uncovered` (guard `disc` being `None` when discovery was skipped: then all three stay default).

`server.py`, `StartBody`: add `continue_: bool = Field(default=False, alias="continue")` with `model_config = ConfigDict(populate_by_name=True)`. In the run-start handler, before clamping:

```python
    options = body.options
    if body.continue_:
        # Find more: the same envelope the client approved, so strategy.content_key matches and the
        # model is reused rather than derived again on the operator's bill (docs/adr/0013 §7.4)
        prior = store.latest_run_for(website)
        if prior and prior.get("options"):
            options = RunOptions.model_validate(prior["options"]).model_copy(update={"review": False})
```

Add `Store.latest_run_for(website: str) -> dict | None` (newest row by `created_at` with that website, `options_json` parsed). In `GET /api/runs/{id}`, add `"delivered_count": len(store.delivered_domains())` to the payload.

- [ ] **Step 4: Run**

Run: `cd backend && uv run pytest -p no:warnings tests/test_lifecycle.py tests/test_api_hosted.py tests/test_deliver.py -q`
Expected: all pass.

---

### Task 12: The browser — nothing about keys or money, one confirmation, *Find more* (spec §4.4, §5.3, §6.1, §7.4, §8)

**Files:**
- Modify: `backend/phiuto/ui/app.js` (:124–222 key storage and `api()`; :297–302 sign-out copy), `backend/phiuto/ui/start.js` (delete :39–148 key panels and `KEY_CODE`, :30–36 `STRATEGY_MODES`, the options form and strategy radios in `renderStart`), `backend/phiuto/ui/auth.js` (:24 `TERMS_ACCEPTANCE`, :119–160 `renderJoin`, delete `keyDisclosure`/`heldKeyNotice`), `backend/phiuto/ui/run.js` (:190–320 `reviewPause`, the summary aside, the `interrupted`/`cancelled` notices, `PANELS.leads`), `backend/phiuto/ui/app.css`
- Test: `node --check` on each file; the browser pass in Task 14.

**Interfaces:**
- Consumes: signup response `{..., run_id, run_refused}` (Task 5); run JSON `result.register_total`, `result.covered`, `result.uncovered`, `delivered_count` (Task 11); `POST /api/runs {website, continue: true}` (Task 11); ledger event `reason === "parked_released"` (Task 7).

- [ ] **Step 1: `app.js`** — delete `KEY_STORES`, `keyEntry`, `keyGet`, `keySet`, `keyRemove`, `keyRemembered`, `keyFromBrowser`, `keyStore`; in `api()` delete the line `if (opts.key) { const k = keyGet(); if (k) headers["X-OpenAI-Key"] = k; }`; in sign-out delete the `sessionStorage` cleanup and make the message `"Signed out."`. Rewrite the header comment's key paragraph: `* No key ever passes through this browser: every run spends the operator's own (docs/adr/0013).`

- [ ] **Step 2: `auth.js`** — new acceptance text:

```js
const TERMS_ACCEPTANCE = "By creating an account you accept, on behalf of your organisation, Phiuto's processor terms (version {terms_version}) for the documents and lists you upload, and you confirm that you may lawfully upload that material. Phiuto reads public web pages and uses OpenAI's API under Phiuto's own account to do the work; you supply no key and pay nothing for it. We record the version you accepted and when. People found in public sources are handled as described in our privacy notice. These terms are a draft that has not yet had professional legal review.";
```

In `renderJoin`: replace the `ws` input with

```js
  const site = h("input", { type: "text", id: "website", autocomplete: "url", required: true, maxlength: 2000, placeholder: "yourcompany.com" });
```

post `website: site.value.trim()` instead of `workspace_name`; delete the `keyDisclosure()` `<details>` and `heldKeyNotice()`; field label `"Your company website"` with the hint `"the only thing Phiuto needs — it reads the rest"`. After `afterSignIn(payload)`:

```js
    if (payload.run_id) go("#/run/" + payload.run_id);
    else if (payload.run_refused) { say("Account created. " + payload.run_refused.message); go("#/"); }
```

- [ ] **Step 3: `start.js`** — delete `KEY_CODE`, `STRATEGY_MODES`, `keyReportView`, `keyPanel`, `envKeyPanel`. In `renderStart`: delete `opts`, `radios`, `modeInputs`, `refresh`, the `keyPanel(gate)` call, the `<details class="opt">` block, and the `gate` key logic (`btn.disabled = !s.ready`). The body posted becomes `{ website: url.value.trim(), document_ids: Array.from(state.docSelected) }`. The hero copy stays. The "server has no key" notice stays for local mode (it reads `s.ready`). Keep `documentsPanel()` but move it under a collapsed `<details>` titled `"Add anything we couldn't see"`.

- [ ] **Step 4: `run.js` — the confirmation** — replace `reviewPause` for `run.stage === "model"` with:

```js
function reviewPause(run) {
  const key = run.id + ":" + run.stage;
  if (state.pause && state.pause.key === key) return state.pause.el;
  if (run.stage !== "model") return planPause(run);            // the plan pause keeps its old shape
  const m = run.model || {};
  const geo = (m.icp && m.icp.geographies && m.icp.geographies.length) ? m.icp.geographies : null;
  const draft = JSON.parse(JSON.stringify(m));                   // edits are made on a copy, approved against review_token
  const err = h("div", { class: "notice", id: "review-notice", hidden: true, role: "alert" });
  const card = (title, value, onEdit) => {
    const input = h("input", { type: "text", value, maxlength: 400 });
    input.addEventListener("input", () => onEdit(input.value));
    return h("div", { class: "card confirm" }, h("h3", {}, title), input);
  };
  const sell = card("What you sell", [m.offer && m.offer.value, m.category && m.category.value].filter(Boolean).join(" — "),
    (v) => { draft.offer = { ...(draft.offer || {}), value: v.split(" — ")[0], status: "stated" }; });
  const buyers = card("Who buys it", [(m.icp && m.icp.sectors || []).join(", "), (m.buying_group || []).map((r) => r.title).filter(Boolean).join(", ")].filter(Boolean).join(" · "),
    (v) => { draft.icp = { ...(draft.icp || {}), sectors: v.split("·")[0].split(",").map((s) => s.trim()).filter(Boolean), status: "stated" }; });
  const where = h("div", { class: "card confirm" }, h("h3", {}, "Where"),
    geo ? card("", geo.join(", "), (v) => { draft.icp = { ...(draft.icp || {}), geographies: v.split(",").map((s) => s.trim()).filter(Boolean) }; }).lastChild
        : h("p", {}, "Your site does not say. We will search ", h("b", {}, "Sweden only — the country you operate from"), ", unless you tell us otherwise:",
            card("", "", (v) => { draft.icp = { ...(draft.icp || {}), geographies: v.split(",").map((s) => s.trim()).filter(Boolean) }; }).lastChild));
  const note = h("textarea", { id: "brief", rows: 3, placeholder: "Anything we could not see: who you are best for, who you are not, a product we missed…" });
  const btn = h("button", { class: "btn accent", type: "button" }, "Find companies");
  const send = async () => {
    err.hidden = true; btn.disabled = true;
    const body = { stage: "model", review_token: run.review_token };
    if (JSON.stringify(draft) !== JSON.stringify(m)) body.model = draft;
    if (note.value.trim()) body.options = { brief: note.value.trim() };
    try {
      await api(`/api/runs/${run.id}/approve`, { method: "POST", body });
      say("Finding companies."); state.pause = null; await refresh();
    } catch (e) {
      if (e.status === 409 && e.code === "review_stale") { state.pause = null; say("What Phiuto stored changed while you were looking; the screen was reloaded. Check it once more."); await refresh(); return; }
      mount(err, e.message); err.hidden = false;
    } finally { btn.disabled = false; }
  };
  btn.addEventListener("click", send);
  const el = h("section", { class: "notice review", "aria-labelledby": "review-heading" },
    h("h2", { id: "review-heading" }, "Here's what we understood from " + host(run.website) + "."),
    h("p", { class: "src" }, "Read from " + ((m.pages_read || []).length) + " pages of your site. Correct anything; everything is optional."),
    sell, buyers, where,
    h("details", { class: "edit" }, h("summary", {}, "Add anything we couldn't see"), h("label", { class: "sr", for: "brief" }, "A note"), note, documentsPanel()),
    err, h("p", { class: "approve" }, btn));
  state.pause = { key, el, sync: () => {} };
  return el;
}
```

Rename the old function's non-model branch to `planPause(run)` and strip its `ceiling`/`spentNote`/"your OpenAI dashboard" lines. `documentsPanel` is exported from `start.js` (same global scope — both files are loaded by `index.html`; confirm the load order puts `start.js` first).

- [ ] **Step 5: `run.js` — the leads screen** — in `renderRun`'s summary aside, delete the `["Estimated cost", cost]` stat and `costNote`; add above the tabs:

```js
    result.register_total ? h("p", { class: "universe" },
      `${result.register_total.toLocaleString()} companies match in ${result.covered.join(", ")}`,
      result.uncovered.length ? ` (no open register for ${result.uncovered.join(", ")} — those come from Wikidata and search)` : "",
      ` · ${run.delivered_count} checked`,
      !live && run.status === "done" ? h("button", { class: "btn small", type: "button", on: { click: () => findMore(run) } }, `Find ${state.session.batch || 25} more`) : null) : null,
```

with

```js
async function findMore(run) {
  try { const { run_id } = await api("/api/runs", { method: "POST", body: { website: run.website, continue: true } }); go("#/run/" + run_id); }
  catch (e) { say(e.message); }
}
```

Replace the `cancelled` notice so a release reads honestly:

```js
    run.status === "cancelled" ? h("div", { class: "notice" }, h("b", {}, state.log.some((ev) => ev.reason === "parked_released") ? "We paused to let another client through. " : "Cancelled. "),
      state.log.some((ev) => ev.reason === "parked_released") ? ["Your reading is saved. ", h("button", { class: "btn small", type: "button", on: { click: () => findMore(run) } }, "Find companies")]
        : run.result ? "What it found before it was stopped is below." : "It was stopped before it found anything.") : null,
```

Make sure the ledger `state.log` entries keep the event's `reason` field (check `refresh()` where events are mapped). In the `interrupted` notice delete the `keyFromBrowser()` clause. Add `batch` to the session payload in `server.py` (`"batch": s.default_n_leads`) — one field, no money.

- [ ] **Step 6: `app.css`** — add:

```css
.card.confirm { margin: 10px 0; padding: 12px 14px; }
.card.confirm h3 { margin: 0 0 6px; font-size: 0.95rem; }
.card.confirm input { width: 100%; }
.universe { margin: 8px 0 14px; }
.universe .btn { margin-left: 10px; }
```

- [ ] **Step 7: Check** — `cd backend && for f in phiuto/ui/*.js; do node --check "$f" || exit 1; done`; then `grep -n "keyGet\|X-OpenAI-Key\|budget_eur\|OpenAI dashboard\|your key\|your OpenAI" phiuto/ui/*.js` must return nothing.

---

### Task 13: ADR-0013, supersession banners, legal and operator docs (spec §9)

**Files:**
- Create: `docs/adr/0013-phiuto-own-key-zero-cost-client.md`
- Modify: `docs/adr/0011-hosted-bring-your-own-key-product.md` (banner under the title), `docs/adr/README.md` (index + counts), `docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md` (banner), `docs/legal/byok-disclosure.md` (withdrawn banner), `docs/legal/processor-terms.DRAFT.md` (§2, §5, §14), `docs/legal/privacy-notice.DRAFT.md` (A.1, A.4, B.4), `docs/legal/E6-legitimate-interest-assessment.DRAFT.md` (§12, §13, §16), `docs/legal/README.md` (rows on the key), `backend/README.md`, `backend/DEPLOY.md`, `backend/deploy/fly.toml:38–41`, `backend/deploy/hosted.env.example:23–31`, `AGENTS.md`, `.claude/CLAUDE.md`, `README.md`, `backend/phiuto/hosting.py` (`TERMS_VERSION`)
- Test: `node tools/checks/check-doc-links.mjs`; `backend/tests/test_hosting.py` (the `TERMS_VERSION` pin); `backend/tests/test_cli.py` (holds byok-disclosure and the constant equal — update to the withdrawn state)

- [ ] **Step 1: `TERMS_VERSION`** — in `hosting.py`: `TERMS_VERSION = "2026-09-23-draft"`. Run `uv run pytest -p no:warnings tests/test_hosting.py tests/test_cli.py -q` and update the pinned text in whichever test holds the acceptance text (it must now equal `auth.js`'s new `TERMS_ACCEPTANCE`, byte for byte).

- [ ] **Step 2: ADR-0013** — write `docs/adr/0013-phiuto-own-key-zero-cost-client.md` with the header the other backend records carry (`**Status:** Accepted — built, not yet run for a real client` · `**Decided:** 2026-09-23` · `**Review trigger:** the first invited client's first run; the E6 reviewer's answer on the controller/processor position now that Phiuto's own OpenAI account processes prospects' public data; the first month's OpenAI invoice against the caps in §8 of the spec`), a *Context* paragraph quoting the founder's words from the spec §1, a *Decision* list numbered 1–8 copied from the spec's §1 table plus §4.1's allowed/refused variables, §7.1–7.4's cursor/delivered/batch/Find-more, and §8's operator table, and a *Departures* table copied from the spec §12. End with *What this does not settle* copied from spec §11.

- [ ] **Step 3: Banners** — under ADR-0011's title line, in the style of ADR-0010's:

```markdown
> **Update 2026-09-23 — decision 3 is superseded by [ADR-0013](0013-phiuto-own-key-zero-cost-client.md).**
> The client's OpenAI key is gone: every run spends Phiuto's own `OPENAI_API_KEY`, from the
> environment in both modes, and the client pays nothing. The key-related sentences of decisions 1,
> 6, 9 and 10 fall with it ("on your key", "the client's, never the operator's"); everything else
> in this record — isolation by file, accounts, guards, the runs supervisor, documents, the
> playbook, erasure, retention, deployment — stands. Hosted mode now REQUIRES the key it used to refuse.
```

Same banner (one sentence) at the top of the 2026-09-21 spec pointing at the 2026-09-23 spec. At the top of `byok-disclosure.md`, above the DRAFT banner: `> **WITHDRAWN 2026-09-23.** No client supplies a key any more (ADR-0013). Block 1 is shown nowhere; block 2's replacement lives in `backend/phiuto/ui/auth.js` and is versioned `2026-09-23-draft`. Kept for the record.`

- [ ] **Step 4: `docs/adr/README.md`** — add the 0013 row (title, status, date), change "those five" to "those six" where it counts backend records, and re-check the split sentence (0001–0007 site, 0008–0013 backend).

- [ ] **Step 5: Legal edits** — processor terms §2: replace the sentence naming the client's OpenAI account as the model provider with: "Model calls are made to OpenAI under **Phiuto's own account**; OpenAI is Phiuto's sub-processor for them (§5)." §5: add OpenAI to the sub-processor table with purpose "model calls for every run", location per OpenAI's data-processing addendum, and the retention position from ADR-0011 d.10 (store=false, with the background-search exception). §14: paste the new acceptance text. Privacy notice A.1: delete the key bullet; A.4 and B.4: "OpenAI, under Phiuto's account, as our processor". E6 §12: rewrite the opening to state that Phiuto's own OpenAI account now processes prospects' public data; §13: OpenAI as recipient under Phiuto's contract; §16: add "Q: with Phiuto's own OpenAI account processing prospect data, is Phiuto controller or joint controller for that step, and does the LIA in §6 still hold? The drafts were written for the client-key design." `docs/legal/README.md`: correct every row that says the client's key is used or never stored (grep `your key|client's key|X-OpenAI-Key`).

- [ ] **Step 6: Operator docs** — `fly.toml:38–41`: replace the `NEVER fly secrets set OPENAI_API_KEY` comment with `# fly secrets set OPENAI_API_KEY=sk-...  — required: hosted mode refuses to boot without it and checks it once at start (ADR-0013). Never put it in [env].` `hosted.env.example:23–31`: `OPENAI_API_KEY   [boot, required] Phiuto's own key; every run spends it. Locally in backend/.env; in production a secret, never this file.` and drop `OPENAI_ORG_ID`/`OPENAI_PROJECT_ID` from the refused list. `DEPLOY.md`: lines 19, 47–50, 247, 302, 313, 1078 — invert each "refuses with the key" statement to "requires the key", and add `OPENAI_API_KEY` to the secrets step. `backend/README.md`, `AGENTS.md`, `.claude/CLAUDE.md`, `README.md`: replace every BYOK sentence (`grep -n "bring their own\|own OpenAI key\|X-OpenAI-Key\|never stored"`) with "runs on Phiuto's own key; the client supplies a website and pays nothing (ADR-0013)".

- [ ] **Step 7: Check** — `node tools/checks/check-doc-links.mjs` → `OK`; `grep -rn "X-OpenAI-Key\|bring your own\|byok" --include=*.md . | grep -v "WITHDRAWN\|superseded\|0011\|0013\|2026-09-21-hosted"` returns nothing.

---

### Task 14: The whole journey in a browser, and the gate

**Files:**
- No repo file. Playwright against the offline fixture server.

- [ ] **Step 1: Full suite** — `cd backend && uv run pytest -p no:warnings`. Expected: green, count reported.

- [ ] **Step 2: Serve offline hosted** — `cd backend && PHIUTO_MODE=hosted PHIUTO_OFFLINE=1 PHIUTO_PUBLIC_URL=http://127.0.0.1:8000 PHIUTO_SECRET=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))') OPENAI_API_KEY="sk-proj-$(python3 -c "print('offlinefixture'*3)")" PHIUTO_SIGNUP=open uv run python -m phiuto serve` (the offline flag skips the startup key check; the key only has to pass `redact.looks_like_key`'s shape test).

  The fake key is **assembled by the shell, never spelled out** — same reason
  `backend/tests/test_hosting.py:21` builds its canary from pieces. `tools/guard/secret-patterns.txt`
  matches `\bsk-(proj-|svcacct-)?[A-Za-z0-9_-]{32,}` on the file's own bytes, so a literal
  placeholder of the right shape refuses the commit even though it is not a credential. Do not
  "simplify" this back into one string.

- [ ] **Step 3: Drive it** — with the Playwright MCP tools: open `http://127.0.0.1:8000/#/join/open` → fill email, password, website `nordlys.example`, tick accept → *Create the account* → assert the URL becomes `#/run/<id>` and the page shows "Here's what we understood from nordlys.example." → edit the *What you sell* card → *Find companies* → wait for status `done` → assert the universe line shows "companies match in SE" and a *Find 25 more* button → click it → wait for `done` → assert the second run's leads share no domain with the first (compare the two runs' JSON exports). Screenshot each screen to the scratchpad. Any sentence on any screen containing "key", "€", "budget" or "OpenAI dashboard" fails the pass.

- [ ] **Step 4: Frontend gate is untouched** — `cd frontend && npm run typecheck && npm run lint && npm run build` (nothing under `frontend/` changed; run it anyway because the repo rule is the gate for whatever was touched, and `.claude/CLAUDE.md` was).

- [ ] **Step 5: Guard and graph** — `bash tools/guard/guard.sh tracked` → `guard: clean`; `~/.local/bin/graphify update .`; `git status --porcelain` shows no stray top-level file. Stop. **Do not commit** — hand the tree to the founder.
