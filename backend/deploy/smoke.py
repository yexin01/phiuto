"""Keyless smoke test for a Phiuto image — no OpenAI key, no network, no real person.

It runs INSIDE a throwaway container started with PHIUTO_OFFLINE=1, where the web is the synthetic
corpus under tests/fixtures and the model is a set of canned answers. The engine, the grounding
gates, the confidence arithmetic and delivery are the real code paths. It proves that the image
you are about to deploy starts, writes its database and completes a run. It proves nothing about
live sites, a client's key, speed or cost.

    docker run -d --rm --name phiuto-smoke --network none -e PHIUTO_OFFLINE=1 \
        --read-only --tmpfs /tmp --tmpfs /home/phiuto:uid=10001,gid=10001,mode=0700 phiuto-app
    docker exec -i phiuto-smoke python - < deploy/smoke.py ; echo "exit=$?"
    docker stop phiuto-smoke      # --rm then removes the container AND its anonymous /data volume;
                                  # `docker rm -f` would leave that volume behind

Never point it at the production container: it refuses unless the server says it is offline.
Standard library only. Exit 0 = a run finished with at least one lead; anything else = 1.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("SMOKE_BASE", "http://127.0.0.1:8000")      # SMOKE_BASE: only the leg's own test points elsewhere
# SMOKE_HOST: the host of PHIUTO_PUBLIC_URL. A public server answers 421 to any other Host, and the box's own address is
# one, so the public leg inside the real image needs `docker exec -e SMOKE_HOST=<domain> ...`.
HOST = os.environ.get("SMOKE_HOST", "")
WEBSITE = "nordlys.example"          # the synthetic seller in tests/fixtures/web
TERMINAL = {"done", "failed", "cancelled", "interrupted"}


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    # X-Phiuto-Request is the CSRF header the hosted-capable server requires on every non-GET
    # (spec §5.2); the older server ignores it.
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", "X-Phiuto-Request": "1",
                                          **({"Host": HOST} if HOST else {})})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def fail(message: str) -> int:
    print(f"SMOKE TEST FAILED: {message}", file=sys.stderr)
    return 1


def status_of(method: str, path: str, body: dict | None = None, headers: dict | None = None) -> int:
    """The HTTP status of one request, errors included, and nothing else."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **({"Host": HOST} if HOST else {}),
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code


def public_leg(health: dict) -> int:
    """The public no-login scout (PHIUTO_MODE=public), keyless: what an anonymous visitor can and cannot reach, then one
    whole scout over the offline fixtures, read, and deleted with the delete secret. It proves the image boots as a PUBLIC
    server and that its surface is the one the design says (no docs, no operator facts, a CSRF header on every write, the
    same 404 for an unknown scout); it proves nothing about a live site, a key, a proxy in front of it, speed or cost."""
    leaked = sorted({"models", "has_key", "budget_eur", "default_n_leads", "max_n_leads", "max_minutes"} & set(health))
    if leaked:
        return fail(f"/api/health hands an anonymous caller operator facts: {leaked}")
    for path in ("/docs", "/openapi.json", "/redoc", "/", "/ui", "/api/runs"):
        code = status_of("GET", path)
        if code not in (404, 405):
            return fail(f"GET {path} answered {code} on a public server (expected 404)")
    session_leak = sorted({"models", "has_key", "budget_eur", "default_n_leads", "max_n_leads", "max_minutes"}
                          & set(call("GET", "/api/session")))
    if session_leak:
        return fail(f"/api/session hands an anonymous caller operator facts: {session_leak}")
    if status_of("GET", "/api/public/runs/" + "0" * 32) != 404:
        return fail("an unknown scout link is not a 404")
    if status_of("POST", "/api/public/runs", {"website": WEBSITE}) < 400:
        return fail("a start without the CSRF header was accepted")
    try:
        started = call("POST", "/api/public/runs", {"website": WEBSITE})
    except urllib.error.HTTPError as exc:
        return fail(f"POST /api/public/runs answered {exc.code}: {exc.read()[:300]!r}")
    token, secret = started.get("id", ""), started.get("delete_token", "")
    if len(token) < 32 or not secret or token == secret:
        return fail("the start did not hand back a share token and a separate delete secret")
    deadline = time.monotonic() + 180
    view: dict = {}
    while time.monotonic() < deadline:
        view = call("GET", f"/api/public/runs/{token}")
        if view.get("status") in TERMINAL:
            break
        time.sleep(1)
    print(f"public scout: {view.get('status')} · keys {sorted(view)[:8]}")
    if view.get("status") != "done":
        return fail(f"the public scout ended as {view.get('status')!r}")
    text = json.dumps(view)
    for private in ("run_id", "delete_token", secret):
        if private in text:
            return fail(f"the public view of a scout contains {private!r}")
    if status_of("DELETE", f"/api/public/runs/{token}", headers={"X-Phiuto-Request": "1", "X-Phiuto-Delete": "wrong"}) != 404:
        return fail("a wrong delete secret did not look like an unknown scout")
    if status_of("DELETE", f"/api/public/runs/{token}", headers={"X-Phiuto-Request": "1", "X-Phiuto-Delete": secret}) != 204:
        return fail("the delete secret did not delete the scout")
    if status_of("GET", f"/api/public/runs/{token}") != 404:
        return fail("a deleted scout is still readable")
    print("SMOKE TEST OK (public)")
    return 0


def main() -> int:
    """``_main``, with a request that fails part-way (the server went away, a 5xx in the polling, a body that is not JSON)
    said as a failure in a sentence — it was a traceback, which a CI log buries and which can quote the scout's link."""
    try:
        return _main()
    except urllib.error.HTTPError as exc:
        return fail(f"a request answered {exc.code} part-way through the smoke test")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return fail(f"a request failed part-way through the smoke test ({type(exc).__name__})")


def _main() -> int:
    health: dict = {}
    for _ in range(30):                                   # the server needs a second or two to bind
        try:
            health = call("GET", "/api/health")
            break
        except urllib.error.HTTPError as exc:             # it answered: waiting longer will not change the answer
            hint = " (a public server refuses any Host but its own: set SMOKE_HOST to the PHIUTO_PUBLIC_URL host)" \
                if exc.code == 421 else ""
            return fail(f"GET /api/health answered {exc.code}{hint}")
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    else:
        return fail(f"the server did not answer on {BASE} within 30 s")
    if not health.get("offline"):
        return fail("this server is NOT in offline mode — refusing to start a run on it")
    print(f"server up: version {health.get('version')}, offline fixtures")
    if "accepting" in health:                             # only a public server says whether it is accepting a scout
        return public_leg(health)

    started = time.monotonic()
    try:
        run_id = call("POST", "/api/runs", {"website": WEBSITE, "options": {}})["run_id"]
    except urllib.error.HTTPError as exc:
        return fail(f"POST /api/runs answered {exc.code}: {exc.read()[:300]!r}")
    run: dict = {}
    while time.monotonic() - started < 180:
        run = call("GET", f"/api/runs/{run_id}")
        if run.get("status") in TERMINAL:
            break
        time.sleep(1)
    status = run.get("status")
    result = run.get("result") or {}
    leads = result.get("leads") or []
    print(f"run {run_id}: {status} · {len(leads)} leads · {len(result.get('rejected') or [])} rejected "
          f"(every company and person is invented)")
    if status != "done":
        return fail(f"the run ended as {status!r}: {run.get('error')}")
    if not leads:
        return fail("the run finished but delivered no lead")
    print("SMOKE TEST OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
