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
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
WEBSITE = "nordlys.example"          # the synthetic seller in tests/fixtures/web
TERMINAL = {"done", "failed", "cancelled", "interrupted"}


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    # X-Phiuto-Request is the CSRF header the hosted-capable server requires on every non-GET
    # (spec §5.2); the older server ignores it.
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", "X-Phiuto-Request": "1"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def fail(message: str) -> int:
    print(f"SMOKE TEST FAILED: {message}", file=sys.stderr)
    return 1


def main() -> int:
    health: dict = {}
    for _ in range(30):                                   # the server needs a second or two to bind
        try:
            health = call("GET", "/api/health")
            break
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    else:
        return fail("the server did not answer on 127.0.0.1:8000 within 30 s")
    if not health.get("offline"):
        return fail("this server is NOT in offline mode — refusing to start a run on it")
    print(f"server up: version {health.get('version')}, offline fixtures")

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
