"""The browser UI (``phiuto/ui``) and the server must agree: every ``/api/...`` path its scripts call is a route
the app registers, no script sends an OpenAI key, and a hosted client can start a run from the start page. That page
once kept its button disabled until a check passed on a route that had been removed: no test read the two together."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.routing import APIRoute
from playwright.sync_api import sync_playwright

import phiuto
from phiuto.server import create_app
from tests.conftest import BASE_URL, hosted_config, join

SCRIPTS = sorted((Path(phiuto.__file__).parent / "ui").glob("*.js"))
# a quoted or template literal that starts with /api/
API_LITERAL = re.compile(r"""["'`](/api/[^"'`\s]*)""")


def called_paths() -> dict[str, str]:
    """``{path as written, without its query: the script that has it}``."""
    found: dict[str, str] = {}
    for script in SCRIPTS:
        for literal in API_LITERAL.findall(script.read_text(encoding="utf-8")):
            path = literal.split("?", 1)[0]
            if path.endswith("/"):                  # "/api/rules/" + action: the last segment is a value
                path += "${}"
            found.setdefault(path, script.name)
    return found


def served(path: str, routes: set[str]) -> bool:
    """A route's ``{id}`` takes whatever the script puts there. A script's ``${…}`` may stand for a route's fixed
    word only in the last segment, where it is an action ("pause", "resume")."""
    called = path.split("/")
    for route in routes:
        parts = route.split("/")
        if len(parts) == len(called) and all(
                part.startswith("{") or part == piece or (piece.startswith("${") and i == len(parts) - 1)
                for i, (part, piece) in enumerate(zip(parts, called))):
            return True
    return False


def test_every_api_path_the_ui_calls_is_a_registered_route(settings):
    routes = {route.path for route in create_app(settings, hosted_config()).routes if isinstance(route, APIRoute)}
    called = called_paths()
    # the scripts are really being read: a pattern that matched nothing would find nothing unserved
    assert {"/api/session", "/api/runs", "/api/runs/${run.id}/approve"} <= set(called)
    unserved = {path: script for path, script in called.items() if not served(path, routes)}
    assert not unserved, f"the UI calls paths no route serves: {unserved}"


def test_the_ui_sends_no_openai_key():
    assert SCRIPTS
    for script in SCRIPTS:
        assert "x-openai-key" not in script.read_text(encoding="utf-8").lower(), script.name


def through(tenant):
    """Every request of the page is answered by the app itself, as this signed-in client; no port is opened."""
    def handle(route) -> None:
        request = route.request
        url = urlsplit(request.url)
        if url.path.endswith("/events"):        # a stream that stays open: the page copes without it
            route.fulfill(status=204)
            return
        sent = {"content-type": request.headers["content-type"]} if "content-type" in request.headers else {}
        answer = tenant.request(request.method, url.path + (f"?{url.query}" if url.query else ""),
                                content=request.post_data_buffer, headers=sent)
        route.fulfill(status=answer.status_code, headers=dict(answer.headers), body=answer.content)
    return handle


def test_a_hosted_client_starts_a_run_from_the_start_page_and_is_quoted_no_figure_the_server_did_not_send(serve):
    client = serve(hosted_config())
    karin = join(client, "karin@nordlys.example")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", through(karin))
        page.goto(BASE_URL + "/")
        page.wait_for_selector("#website")
        start = page.locator("form button[type=submit]")
        assert start.is_enabled(), page.inner_text("#start-gate")

        # a hosted session reports no budget and no time ceiling: none may be printed as "undefined" or "€0.00"
        page.locator("details.opt > summary").click()
        options = page.inner_text("details.opt")
        assert "undefined" not in options and "€0.00" not in options, options

        start.click()
        page.wait_for_selector(".review .approve button", timeout=60_000)        # the hosted default is to review
        approve = page.inner_text(".review .approve")
        assert "Approve and continue" in approve and "€" not in approve, approve
        assert errors == []
        browser.close()
