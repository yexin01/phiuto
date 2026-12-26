"""A saved reason read back, what the page promises with company memory off, the funnel's count of usable websites, a
query the free cap refused, the preview of a continued run and the newsroom of a hosting platform's customer.

Every company here is invented; pages and search answers come from memory or from ``tests/fixtures``.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from phiuto import continuation, newsroom, plan
from phiuto import engine as engine_module
from phiuto.models import RunOptions, RunResult
from phiuto.searchapis import KeyedSearch
from phiuto.websearch import RunSearch, WebResult
from tests.conftest import CSRF, SITE, await_status
from tests.test_consistency_pass import served
from tests.test_continuation import LOCAL, Session, _reading, one_at_a_time  # noqa: F401  (fixture)
from tests.test_discovery_fixes import _discovery, _goal, _plan, _Search

UI = Path(__file__).resolve().parent.parent / "phiuto" / "ui" / "run.js"


# ── a saved "bad fit" reason ─────────────────────────────────────────────────


def test_a_saved_reason_is_read_back_with_the_run_and_exported(serve):
    client = serve()
    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 4}}, headers=CSRF).json()["run_id"]
    await_status(client, run_id, "done")
    lead = client.get(f"/api/runs/{run_id}").json()["result"]["leads"][0]["id"]
    url = f"/api/runs/{run_id}/leads/{lead}/outcome"

    def saved() -> tuple[dict, dict]:
        return (client.get(f"/api/runs/{run_id}").json()["outcome_reasons"],
                client.get(f"/api/runs/{run_id}/export/json").json()["outcome_reasons"])

    assert client.post(url, json={"mark": "bad_fit", "reason": "too_small"}, headers=CSRF).status_code == 200
    assert saved() == ({lead: "too_small"}, {lead: "too_small"})
    assert client.post(url, json={"mark": "won"}, headers=CSRF).status_code == 200      # the reason was the bad fit's
    assert saved() == ({}, {})


# ``outcomeControls`` as the page runs it, over elements that only remember what was done to them
_DOSSIER = r"""
const fs = require("fs");
const page = fs.readFileSync(process.argv[1], "utf8");
const part = (from, to) => page.slice(page.indexOf(from), page.indexOf(to, page.indexOf(from)) + to.length);
const source = part("const BAD_FIT_REASONS", "\n};") + "\n" + part("function outcomeControls(", "\n}\n");
const h = (tag, attrs, ...kids) => ({ tag, attrs, kids: kids.flat(), value: "", on: {},
  addEventListener(name, fn) { this.on[name] = fn; } });
const run = { id: "r1", outcomes: { a: "bad_fit" }, outcome_reasons: { a: "too_small" } };
const state = { run, session: { outcome_marks: ["bad_fit", "won"] } };
const controls = new Function("h", "api", "say", "state", source + "\nreturn outcomeControls;")(
  h, () => Promise.resolve(), () => {}, state);
const open = () => controls(run, { id: "a" });
const select = (made) => made[1].kids.find((k) => k.tag === "select");
(async () => {
  const seen = [];
  const first = select(open());
  seen.push(first.value);
  first.value = "wrong_geo";
  first.on.change();
  await new Promise((done) => setImmediate(done));
  const made = open();
  seen.push(select(made).value);
  const won = made[0].kids[1];
  const pressed = { getAttribute: () => "false", parentNode: { querySelectorAll: () => [] } };
  await won.attrs.on.click({ currentTarget: pressed });
  seen.push(select(open()).value);
  console.log(JSON.stringify(seen));
})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node to run the page's script")
def test_the_reopened_dossier_shows_the_reason_last_saved():
    done = subprocess.run(["node", "-e", _DOSSIER, str(UI)], capture_output=True, text=True, timeout=30, check=True)
    assert json.loads(done.stdout) == ["too_small", "wrong_geo", ""]


# ── what the page promises with company memory off ───────────────────────────


@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("kept", ["memory", "history"])
def test_the_session_says_whether_company_memory_and_source_history_are_on(serve, settings, kept, on):
    setattr(settings, kept, on)
    assert serve().get("/api/session").json()[kept] is on


@pytest.mark.parametrize("kept, promise", [
    ("memory", "Companies you already know are skipped."),
    ("memory", "A later search skips them, whichever website it is for, unless you restore them."),
    ("memory", "Later searches skip a company you were given or marked"),
    ("history", "A bad fit also counts against the source that found the company")])
def test_every_promise_about_later_searches_depends_on_what_is_kept(kept, promise):
    lines = [line for line in UI.read_text(encoding="utf-8").splitlines() if promise in line]
    assert len(lines) == 1 and f"state.session.{kept} ?" in lines[0]


# ── the funnel's usable websites ─────────────────────────────────────────────


def _usable(result: RunResult) -> int:
    assert result.gap_report is not None
    return next(step.count for step in result.gap_report.funnel if step.label == "Usable website")


def _turned_away_after_reading(result: RunResult) -> list:
    return [r for r in result.rejected if r.criteria and r.reason_code != "not_attempted"]


def test_a_site_that_was_read_is_usable_whatever_the_verdict(run_engine):
    _run, result = run_engine(n_leads=8)
    turned_away = _turned_away_after_reading(result)
    assert turned_away and any(r.reason_code == "unresolvable_entity" for r in result.rejected)    # a dead site too
    assert _usable(result) == len(result.leads) + len(turned_away)


def test_a_continued_run_keeps_the_count_of_the_sites_already_read(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=7)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        _run, old = await s.finish(old_id)
        _reading(monkeypatch)
        _run, new = await s.finish(s.runs.continue_run(LOCAL, old_id))
        await s.runs.shutdown()
        return old, new

    old, new = asyncio.run(body())
    carried = _turned_away_after_reading(old)
    assert carried and _usable(old) == len(old.leads) + len(carried)
    assert _usable(new) == len(new.leads) + len(_turned_away_after_reading(new))


def test_a_company_to_be_read_again_is_not_carried_as_read():
    """One assessed and then not researched further is in the stopped run's count and is read anew by the next."""
    funnel = [{"label": "Candidate companies", "count": 9}, {"label": "Usable website", "count": 4}]
    criterion = {"criterion_id": "c", "text": "Makes things", "kind": "hard", "verdict": "pass"}
    result = {"gap_report": {"funnel": funnel}, "rejected": [
        {"company_name": "Kö AB", "domain": "ko.example", "stage": "queue", "reason_code": "not_attempted",
         "reason": "Not researched further", "criteria": [criterion]}]}
    assert continuation._sites_read(result) == 3
    assert continuation._sites_read({"sites_read": 3}) == 3     # a continuation stopped before it wrote a report


# ── a query the free cap refused ─────────────────────────────────────────────


class _Keyed(_Search):
    name = "linkup"


def test_a_query_the_free_cap_refused_is_still_put_to_the_keyed_provider(settings, store):
    hits = {f"q{i}": [WebResult(url=f"https://firma{i}{j}.example/", title=f"Firma {i}{j}") for j in range(2)]
            for i in range(9)}
    free, paid = _Search(hits), _Keyed(hits)
    disc = _discovery(settings, store, search=free)
    disc.sources.web = RunSearch(free, cap=1)           # q0 is sent; q1 and q2 of the same wave are refused
    disc.sources.paid_search = "fallback"
    disc.sources.keyed = KeyedSearch([(paid, 0.01)], cap=60)          # type: ignore[list-item]
    disc.plan = _plan(*[(f"q{i}", "companies") for i in range(9)])
    for wave in (1, 2, 3, 4):
        assert len(asyncio.run(disc.wave(wave, [], 2))) == 2
    assert (free.queries, paid.queries) == (["q0"], ["q1", "q2", "q3"])


# ── the plan pause of a continued run ────────────────────────────────────────


async def _paused_continuation(s: Session, old_id: str) -> tuple[str, dict]:
    new_id = s.runs.continue_run(LOCAL, old_id, review=True)
    for _ in range(2000):
        run = s.store.get_run(new_id)
        if run["status"] == "awaiting_user" and run["stage"] == "plan":
            break
        await asyncio.sleep(0.01)
    return new_id, run["plan"]["preview"]


def test_a_continued_runs_preview_is_for_what_is_left_to_find(one_at_a_time, monkeypatch):
    real, priors = engine_module.Engine._policy, []

    def policy(*args, **kw):
        priors.append(real(*args, **kw).prior_cpl_eur)
        return real(*args, **kw)

    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        old_run, old = await s.finish(old_id)
        held = len(continuation.unfinished(s.store, old_run))
        monkeypatch.setattr(engine_module.Engine, "_policy", policy)
        _reading(monkeypatch)
        new_id, preview = await _paused_continuation(s, old_id)
        assert s.runs.approve(LOCAL, new_id, "plan", {})
        await s.finish(new_id)
        await s.runs.shutdown()
        return old, old_run["plan"]["preview"], held, preview

    old, whole, held, preview = asyncio.run(body())
    carried = sum(1 for lead in old.leads if lead.person)
    left = 8 - carried
    assert 0 < carried < 8 and held
    said = preview["narrative"]
    assert said.startswith(f"{carried} of the 8 leads asked for are carried over from the stopped run")
    assert f"{left} are still wanted" in said and f"{held} companies it found and had not read" in said
    assert "search angle" not in said and "sampled" not in said.replace("No search was made", "")
    assert preview["est_universe"] == left * one_at_a_time.candidate_multiplier and preview["sampled"] == 0
    assert preview["est_qualifying"] <= left and preview["est_company_only"] <= left
    assert 0 < preview["est_cost_eur"] < whole["est_cost_eur"] and f"€{preview['est_cost_eur']:.2f}" in said
    assert '.continues ? "Preview: what is left to do (estimates)"' in UI.read_text(encoding="utf-8")   # no sample taken
    assert priors == [pytest.approx(preview["est_cost_eur"] / left)]     # what one more lead is expected to cost


def test_a_continuation_with_nothing_held_does_not_blame_the_criteria(one_at_a_time, monkeypatch):
    async def body():
        s = Session(one_at_a_time)
        _reading(monkeypatch, stop_after=4)
        old_id = s.runs.start(LOCAL, SITE, RunOptions(n_leads=8))
        old_run, _old = await s.finish(old_id)
        # as when the clock runs out between waves: everything found had been read
        s.store.write("DELETE FROM run_candidates WHERE run_id=?", (old_id,))
        result = old_run["result"]
        result["rejected"] = [r for r in result["rejected"] if r["reason_code"] != "not_attempted"]
        s.store.update_run(old_id, result_json=result)
        _reading(monkeypatch)
        new_id, preview = await _paused_continuation(s, old_id)
        assert s.runs.approve(LOCAL, new_id, "plan", {})
        await s.finish(new_id)
        await s.runs.shutdown()
        return preview

    preview = asyncio.run(body())
    assert "No company it found is waiting to be read, so more are searched for." in preview["narrative"]
    assert "too narrow" not in preview["narrative"] and not preview["binding_constraint"]


def test_a_goal_the_carried_leads_already_meet_costs_only_the_drafts_still_owed():
    goal = _goal(["Sweden"]).model_copy(update={"n_leads": 5})
    done = plan.preview_of_remainder(goal, carried=5, held=3, undrafted=0, candidate_multiplier=4)
    assert (done.est_cost_eur, done.est_universe, done.est_qualifying) == (0, 0, 0)
    assert "nothing is left to search for or read" in done.narrative
    owed = plan.preview_of_remainder(goal, carried=6, held=0, undrafted=2, candidate_multiplier=4)
    assert owed.est_cost_eur > 0 and "approaches for 2 carried leads that have none" in owed.narrative


# ── the newsroom of a hosting platform's customer ────────────────────────────


def test_a_platforms_customer_has_its_own_newsroom_and_never_a_neighbours():
    head = '<link rel="alternate" type="application/rss+xml" title="Nyheter" href="https://{}/nyheter/feed.xml">'
    mine, theirs = "acme.wixsite.com", "annan.wixsite.com"
    own = served(f"https://{mine}/", head.format(mine), f'<a href="https://{theirs}/press">Press</a>')
    neighbour = served(f"https://{theirs}/", head.format(theirs))
    offered = [url for url, _kind in newsroom.rank_sources([own, neighbour], mine)]
    assert offered == [f"https://{mine}/nyheter/feed.xml"]
    # a platform's own name is nobody's site
    assert newsroom.rank_sources([served("https://wixsite.com/", head.format("wixsite.com"))], "wixsite.com") == []
