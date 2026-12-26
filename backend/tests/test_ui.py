"""The browser UI (``phiuto/ui``) and the server must agree: every ``/api/...`` path its scripts call is a route
the app registers, no script sends an OpenAI key, and a hosted client can start a run from the start page. That page
once kept its button disabled until a check passed on a route that had been removed: no test read the two together."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.routing import APIRoute
from playwright.sync_api import sync_playwright

import phiuto
from phiuto.models import RunOptions
from phiuto.server import create_app
from tests.conftest import BASE_URL, CSRF, SITE, Tenant, await_status, hosted_config, join
from tests.test_continuation import _reading
from tests.test_watch import NOW, TERMS, Starter, finished_run, row, scout, tick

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


def test_a_standing_scouts_run_is_not_said_to_have_been_started_on_its_schedule():
    """"Run now" starts one too, and nothing stored with the run says which way it was started."""
    for script in SCRIPTS:
        assert "on its schedule" not in script.read_text(encoding="utf-8"), script.name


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


def test_the_scout_list_says_how_the_last_run_ended_and_links_the_finds_before_it(serve, store, settings):
    """A slot skipped at the month's ceiling read "3 new companies last time", and a company is delivered once: after two
    empty weeks the run that holds it could only be found in the list of all runs."""
    now = datetime.now(timezone.utc)
    watch_id = scout(store, settings, terms=replace(TERMS, cadence_days=1, month_cap_eur=4.0))
    starter = Starter(store)
    for day, ending in enumerate(({"leads": 3}, {"leads": 0}), 1):
        assert tick(store, settings, starter, NOW + timedelta(days=day)) == ["started"]
        starter.end(starter.calls[-1][0], cost=1.5, **ending)
    assert tick(store, settings, starter, NOW + timedelta(days=3)) == ["month_cap"]
    # a second scout, skipped right after the run that found its companies
    capped = scout(store, settings, "c" * 12, website="https://skipped.example/",
                   terms=replace(TERMS, cadence_days=1, month_cap_eur=TERMS.budget_eur))
    assert "started" in tick(store, settings, starter, NOW + timedelta(days=4))
    starter.end(starter.calls[-1][0], cost=1.5, leads=2)
    assert tick(store, settings, starter, NOW + timedelta(days=5)) == ["month_cap", "month_cap"]
    assert row(store, capped)["last_new_count"] == 2
    finished_run(store, "b" * 12, options=RunOptions(budget_eur=0.8, max_minutes=2), extras={"continues": "9" * 12})
    client = Tenant(serve(clock=lambda: now))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", through(client))
        page.goto(BASE_URL + "/")
        page.wait_for_selector(".scout")
        # the count on file is an earlier run's after a skipped slot: it is not said to be "last time"'s, and its finds
        # are listed by their date instead
        first, second = (page.locator(".scout").filter(has_text=host) for host in ("nordlys.example", "skipped.example"))
        said = first.inner_text()
        assert "this scout's ceiling for a month is reached" in said and "last time" not in said, said
        assert first.locator(".src a").get_attribute("href") == "#/run/000000000001" and "3 on 2030-01-11" in said, said
        said = second.inner_text()
        assert "was skipped" in said and "last time" not in said and "2 on 2030-01-11" in said, said

        page.goto(BASE_URL + "/#/run/" + "b" * 12)
        page.get_by_role("button", name="Keep scouting").click()
        form = page.locator("section[aria-label='Keep scouting']")
        boxes = form.locator("input[type=number]")
        assert [boxes.nth(i).input_value() for i in range(2)] == ["", ""], "what was left of a budget is not offered"
        form.get_by_role("button", name="Show the terms").click()
        form.get_by_role("button", name="Approve and keep scouting").wait_for()
        assert f"€{settings.budget_eur:.2f}" in form.inner_text() and errors == []
        browser.close()
    assert row(store, watch_id)["state"] == "active"


def test_a_run_page_whose_live_stream_is_refused_goes_on_by_polling(serve):
    """The server caps open streams (api/runs.py), so a tab too many is refused. It must go on asking: also after a
    refresh of its own is refused, and without reading the ledger it already holds a second time."""
    owner = Tenant(serve())
    run_id = owner.run_to("awaiting_user", options={"n_leads": 2, "review": True})
    streams: list[str] = []                 # the query of every stream the page opened
    polls_refused: list[str] = []
    entry = 'retry: 10\n\nid: 1\ndata: {"seq": 1, "kind": "info", "message": "Read the site once."}\n\n'

    def handle(route) -> None:
        url = urlsplit(route.request.url)
        if url.path.endswith("/events"):
            streams.append(url.query)
            if len(streams) == 1:           # one response as the server ends one: the browser comes back by itself…
                route.fulfill(status=200, headers={"content-type": "text/event-stream"}, body=entry)
            else:                           # …and is turned away: every place is taken
                route.fulfill(status=429, json={"detail": "busy", "code": "streams_busy"})
        elif url.path == f"/api/runs/{run_id}" and len(streams) > 1 and not polls_refused:
            polls_refused.append(url.path)
            route.fulfill(status=429, json={"detail": "busy", "code": "rate_limited"})
        else:
            through(owner)(route)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", handle)
        page.goto(f"{BASE_URL}/#/run/{run_id}")
        page.wait_for_selector(".review")
        page.wait_for_timeout(1_500)        # past the refused stream, the refused refresh and the refresh an entry asks
        assert polls_refused
        assert owner.post(f"/api/runs/{run_id}/cancel", json={}).status_code == 200
        page.wait_for_selector("text=Cancelled.", timeout=20_000)       # learnt by polling: no stream ever says so
        assert page.inner_text("#log").count("Read the site once.") == 1
        assert streams[:3] == ["after=0", "after=0", "after=1"], streams
        assert errors == []
        browser.close()


def test_a_continuation_says_which_leads_are_from_the_earlier_run_and_what_they_were_marked_there(serve, settings,
                                                                                                 monkeypatch):
    settings.company_concurrency = 1
    client = serve()
    _reading(monkeypatch, stop_after=4)
    old_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 8}}, headers=CSRF).json()["run_id"]
    await_status(client, old_id, "done")
    lead = client.get(f"/api/runs/{old_id}").json()["result"]["leads"][0]
    marked = client.post(f"/api/runs/{old_id}/leads/{lead['id']}/outcome", json={"mark": "wrong_person"}, headers=CSRF)
    assert marked.status_code == 200, marked.text
    _reading(monkeypatch)
    new_id = client.post(f"/api/runs/{old_id}/continue", json={}, headers=CSRF).json()["run_id"]
    await_status(client, new_id, "done")
    new = client.get(f"/api/runs/{new_id}").json()
    carried = next(x for x in new["result"]["leads"] if x["company"]["domain"] == lead["company"]["domain"])
    assert new["earlier_marks"] == {carried["id"]: "wrong_person"}
    assert new["outcomes"] == {}, "the mark is not copied: it would count twice"
    again = client.get(f"/api/runs/{old_id}").json()
    assert again["earlier_marks"] == {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", through(client))
        page.goto(f"{BASE_URL}/#/run/{new_id}")
        row_of_it = page.locator(f"#lead-{carried['id']}")
        row_of_it.wait_for()
        assert "from the earlier run" in row_of_it.inner_text() and "marked wrong person there" in row_of_it.inner_text()
        found_now = next(x for x in new["result"]["leads"] if not x.get("carried"))
        assert "earlier run" not in page.locator(f"#lead-{found_now['id']}").inner_text()
        row_of_it.click()
        assert "marked wrong person there" in page.locator(".dossier-head").inner_text()
        assert errors == []
        browser.close()


def test_a_dossier_calls_nothing_absent_that_nobody_looked_for(serve, store):
    """The news and the competitors of a company are looked for once its fit is established. Of one whose fit is not, and
    of one whose search failed, the dossier said "No dated buying signal was found"."""
    finished_run(store, "d" * 12)
    base = {"why": [], "why_not": [], "criteria": [], "signals": [], "competitor_view": [], "buying_group": [], "raise_confidence": [],
            "confidence": {"company_fit": 0.6, "person_identification": 0, "timing": 0.1, "headline": 0.4, "limited_by": "", "basis": []}}
    said = {"open": ("undecidable", [], "No news about them was looked for", "Not looked for: the company's fit was not established."),
            "failed": ("company_only", ["timing_not_checked"], "Timing was not checked", "None of your named competitors"),
            "quiet": ("company_only", [], "No dated buying signal was found", "None of your named competitors")}
    store.update_run("d" * 12, result_json={"leads": [
        {**base, "id": key, "status": status, "gaps": gaps, "company": {"domain": f"{key}.example", "name": key, "website": "", "employees": "",
                                                                        "description": "", "evidence": []}}
        for key, (status, gaps, _news, _rivals) in said.items()]})
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", through(Tenant(serve())))
        page.goto(f"{BASE_URL}/#/run/" + "d" * 12)
        for key, (_status, _gaps, news, rivals) in said.items():
            page.locator(f"#lead-{key}").click()
            sheet = page.locator(".sheet")
            assert news in sheet.inner_text() and rivals in sheet.inner_text(), key
            assert ("No dated buying signal" in sheet.inner_text()) is (key == "quiet"), key
            page.get_by_role("button", name="Close").click()
        assert errors == []
        browser.close()


def test_a_new_search_made_from_a_continuation_has_the_first_runs_ceilings(serve, store):
    """A continuation's ceilings are what the run before it had left, and both buttons took them for a search's own."""
    finished_run(store, "1" * 12, options=RunOptions(budget_eur=1.5, max_minutes=20))
    finished_run(store, "b" * 12, options=RunOptions(budget_eur=0.3, max_minutes=2), extras={"continues": "1" * 12})
    finished_run(store, "c" * 12, options=RunOptions(budget_eur=0.2, max_minutes=1), extras={"continues": "b" * 12})
    store.update_run("c" * 12, status="interrupted")
    client = Tenant(serve())
    asked: list[dict] = []

    def handle(route) -> None:
        request = route.request
        if request.method == "POST" and urlsplit(request.url).path == "/api/runs":
            asked.append(request.post_data_json)
            route.fulfill(status=409, json={"detail": "not this time", "code": "no"})
        else:
            through(client)(route)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", handle)
        page.goto(f"{BASE_URL}/#/run/" + "b" * 12)
        page.get_by_role("button", name="Find more like this run").click()
        page.wait_for_selector("text=not this time")
        assert (asked[0]["options"]["budget_eur"], asked[0]["options"]["max_minutes"]) == (1.5, 20)
        page.goto(f"{BASE_URL}/#/run/" + "c" * 12)
        page.get_by_role("button", name="Run again").click()
        page.wait_for_selector("#website")
        assert page.get_by_label("Budget ceiling, €").input_value() == "1.5"
        assert page.get_by_label("Time ceiling, minutes").input_value() == "20"
        assert errors == []
        browser.close()


def test_an_erasure_that_found_nobody_does_not_say_erased(serve, store):
    """A title beside the name cannot be told from a name, so nothing is found, and "Erased." went on to the person who asked."""
    finished_run(store, "b" * 12)
    store.update_run("b" * 12, result_json={"leads": [
        {"id": "l1", "company": {"domain": "firm.example", "name": "Firma AB"}, "why": ["Kajsa Provsson leder inköpen."]}]})
    client = Tenant(serve())
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", through(client))
        page.goto(f"{BASE_URL}/#/run/" + "b" * 12)
        page.get_by_role("tab", name="Report").click()
        for name, says in (("inköpschef Kajsa Provsson", "Nothing stored here had this name in it. No later search will collect them under it. "
                                                         "If a title or a company stands beside the name, erase the name alone as well."),
                           ("Kajsa Provsson", "Erased. 1 stored run was rewritten"), ("Ylva Provsson", "Nothing stored here had this name")):
            page.fill("#erase-name", name)
            page.fill("#erase-domain", "firm.example")
            page.get_by_role("button", name="Erase", exact=True).click()
            page.wait_for_function("([box, text]) => document.querySelector(box).closest('.card').innerText.includes(text)",
                                   arg=["#erase-name", says])
        assert "alone as well" not in page.locator(".card", has=page.locator("#erase-name")).inner_text()
        assert errors == []
        browser.close()
