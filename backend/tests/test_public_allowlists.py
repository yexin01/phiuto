"""What a visitor reads of an enumeration is an allow-list, never a deny-list (B2f; B2 review privacy-07, tests-02).

An event kind, a signal type or a lane the projection has never heard of was passed through as it came: a later change
that adds a kind carrying a person's words, a signal that IS a person, or a lane whose snippets are someone's post would
have reached every visitor on the day it landed. Now an unknown event kind is not sent, an unknown signal type is left
out of the lead, an unknown lane is read as a neutral one that serves no snippet, and an unknown study is not announced.

Also the Reddit/LinkedIn studies (``result.studies``), which no fixture of the field walk in ``test_public_privacy``
holds: every string of a study is walked with the same contact and name probes.

Pure functions over hosted-shaped rows; no network."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from phiuto import publicview
from phiuto.lanes import LANE_POLICY
from phiuto.models import SIGNALS
from phiuto.store import SOURCE_LANES
from tests.test_public_api import FakePlane, events_text, frames, scout  # noqa: F401
from tests.test_public_privacy import CONTACT_PROBES, NAME_PROBE, _generic, _leaves
from tests.test_publicview import TOKEN, hosted_row

# the kinds the engine and the supervisor write to a scout's ledger, and the site's reducer reads
SENT_KINDS = ("stage", "info", "warn", "model", "plan", "strategy", "replan", "lead", "rejected", "search", "fetch",
              "study", "done", "error")


def event(kind: Any, **data: Any) -> dict[str, Any]:
    return {"seq": 4, "ts": "t", "kind": kind, "message": "Reading the site", "data": data}


# ── event kinds ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", SENT_KINDS)
def test_every_kind_a_scout_writes_is_sent(kind):
    out = publicview.public_event(event(kind, **({"study": "news"} if kind == "study" else {})))
    assert out is not None and out["kind"] == kind and out["seq"] == 4


@pytest.mark.parametrize("kind", ["person_found", "erasure_applied", "await", "", None, 7, "STAGE"])
def test_a_kind_the_projection_does_not_know_is_not_sent(kind):
    assert publicview.public_event(event(kind, name="Anna Svensson", note="kontakta anna@acme.example")) is None


def test_a_stream_skips_what_it_does_not_send_and_still_ends(scout):
    row = hosted_row(status="done", error=None)
    ledger = [{"seq": 1, "ts": "t", "kind": "stage", "message": "", "data": {"stage": "understand"}},
              {"seq": 2, "ts": "t", "kind": "person_found", "message": "Anna Svensson, VD", "data": {"n": 1}},
              {"seq": 3, "ts": "t", "kind": "stage", "message": "", "data": {"stage": "find"}}]
    client = scout(public=FakePlane(row, ledger))
    text = events_text(client, FakePlane.TOKEN)
    assert [f["seq"] for f in frames(text)] == [1, 3] and "Anna" not in text
    assert text.endswith('event: end\ndata: {"status": "done"}\n\n')


# ── lanes ────────────────────────────────────────────────────────────────────


def test_a_lane_the_record_does_not_know_is_read_as_a_neutral_one_that_serves_no_snippet():
    row = {"seq": 1, "ts": "t", "kind": "hit", "lane": "people_pages", "engine": "searxng", "tier": "free",
           "query": "", "url": "https://acme.example/team", "title": "Our team", "snippet": "Meet the people",
           "outcome": "ok", "bytes": 0, "meta": {}}
    shown = publicview.public_source(row)
    assert (shown["lane"], shown["snippet"]) == (publicview.NEUTRAL_LANE, "")
    assert publicview.NEUTRAL_LANE in SOURCE_LANES and not LANE_POLICY[publicview.NEUTRAL_LANE].snippet_public
    for lane in sorted(SOURCE_LANES):
        assert publicview.public_source({**row, "lane": lane})["lane"] == lane, lane


def test_a_lane_the_record_does_not_know_is_neutral_in_the_live_counts_too():
    search = publicview.public_event(event("search", lane="people_pages", engine="searxng", tier="free", n_hits=3))
    assert search is not None and search["data"]["lane"] == publicview.NEUTRAL_LANE
    fetch = publicview.public_event(event("fetch", lanes={
        "website": {"ok": 2}, "people_pages": {"ok": 3, "failed": 1}, "web_search": {"ok": 1}}))
    assert fetch is not None and set(fetch["data"]["lanes"]) == {"website", "web_search"}
    assert fetch["data"]["lanes"]["web_search"] == {"ok": 4, "blocked": 0, "refused": 0, "cache_hit": 0, "failed": 1}


def test_a_study_the_projection_does_not_know_is_not_announced():
    assert publicview.public_event(event("study", study="people_search", engine="x", n_hits=2, company="")) is None
    known = publicview.public_event(event("study", study="news", engine="searxng", n_hits=2, company="acme.example"))
    assert known is not None and known["data"]["study"] == "news"


# ── signal types ─────────────────────────────────────────────────────────────


def with_signals(*types: str) -> dict[str, Any]:
    row = hosted_row()
    template = row["result"]["leads"][0]["signals"][2]
    row["result"]["leads"][0]["signals"] = [{**copy.deepcopy(template), "type": kind} for kind in types]
    return row


def test_a_signal_type_the_projection_does_not_know_is_left_out_of_the_lead():
    public = sorted(kind for kind, spec in SIGNALS.items() if spec.public_label)
    view = publicview.public_view(with_signals(*public, "board_appointment", "leadership_change", "", "funding "),
                                  token=TOKEN)
    assert [s["type"] for s in view["result"]["leads"][0]["signals"]] == public


# ── Ruling 9: a user's own Reddit profile, however its community is written ─


@pytest.mark.parametrize("community", ["u_erik_b", "u/erik_b", "user/erik_b", "User/Erik_B", " /r/u_erik_b ",
                                       "/u/erik_b", "/user/erik_b"])
def test_a_post_on_a_users_own_profile_leads_nowhere_near_the_user(community):
    """B2f brief NOTE 01:30: one helper for the explorer's rows and the studies' posts (``publicview._users_own``);
    ``user/<name>`` is the third way a profile community is written, and each may be written as a path, with its
    leading slash (B4-review-3 M-1, B2f review m-10)."""
    row = {"seq": 1, "ts": "t", "kind": "hit", "lane": "reddit", "engine": "reddit_api", "tier": "free", "query": "",
           "url": "https://www.reddit.com/r/sweden/comments/abc/x/", "title": "Erik B's take on CSRD", "snippet": "",
           "outcome": "ok", "bytes": 0, "meta": {"subreddit": community, "score": 3}}
    shown = publicview.public_source(row)
    assert (shown["title"], shown["meta"]) == ("", {"score": 3}) and "erik" not in json.dumps(shown).casefold()
    study = {"study": "reddit", "source": "api", "n_queries": 1, "n_hits": 1, "themes": [],
             "top": [{"title": "Erik B's take on CSRD", "url": row["url"], "subreddit": community, "score": 3}]}
    post = publicview.public_view({"result": {"studies": {"reddit": study}}}, token=TOKEN)["result"]["studies"]
    assert (post["reddit"]["top"][0]["title"], post["reddit"]["top"][0]["subreddit"]) == ("", "")
    assert publicview.public_source({**row, "meta": {"subreddit": "unitedkingdom"}})["meta"] == \
        {"subreddit": "unitedkingdom"}, "an ordinary community is not a user"


# ── tests-02: the studies, walked field by field ─────────────────────────────


def studies_row() -> dict[str, Any]:
    row = hosted_row(status="done", error=None)
    post = {"title": "Anyone using Rival for CSRD?", "url": "https://www.reddit.com/r/sweden/comments/abc/x/",
            "subreddit": "sweden", "score": 12, "num_comments": 4, "created_utc": 1_700_000_000.0,
            "snippet": "We switched last year and it was fine"}
    row["result"]["studies"] = {
        "reddit": {"study": "reddit", "source": "api", "n_queries": 2, "n_hits": 3,
                   "themes": [{"theme": "Reporting takes weeks", "posts": [0]}, "Switching is slow"],
                   "top": [post, {**post, "title": "CSRD tooling in Sweden", "snippet": "Plenty of options"}]},
        "linkedin": {"study": "linkedin", "source": "search", "n_queries": 1, "n_hits": 1,
                     "themes": ["Acme Stål AB hires for sustainability"],
                     "top": [{"title": "Acme Stål AB | LinkedIn", "url": "https://www.linkedin.com/company/acme",
                              "snippet": "Steel parts for Nordic industry"}]},
    }
    return row


# a study's identifiers and counts, not text anybody wrote
STUDY_STRUCTURED = {"study", "source", "subreddit", "url"}


def walk_studies(probe: str) -> tuple[set[str], int]:
    base = studies_row()
    shown = json.dumps(publicview.public_view(base, token=TOKEN)["result"]["studies"], ensure_ascii=False)
    chosen = [(p, v) for p, v in _leaves(base["result"]["studies"]) if v and v in shown]
    row, marks = copy.deepcopy(base), {}
    for i, (path, _value) in enumerate(chosen):
        mark = f"ZQ{i}X"
        marks[mark] = _generic(path)
        target = row["result"]["studies"]
        for p in path[:-1]:
            target = target[p]
        target[path[-1]] = f"{probe} {mark}"
    out = json.dumps(publicview.public_view(row, token=TOKEN)["result"]["studies"], ensure_ascii=False)
    return {pattern for mark, pattern in marks.items() if mark in out}, len(chosen)


@pytest.mark.parametrize("what, probe", CONTACT_PROBES.items())
def test_a_contact_detail_comes_out_of_no_field_of_a_study(what, probe):
    leaked, tried = walk_studies(probe)
    assert tried >= 12, "the fixture no longer exercises the studies"
    assert leaked == set(), f"{what} passes through: {sorted(leaked)}"


def test_a_name_comes_out_of_no_text_field_of_a_study():
    leaked, tried = walk_studies(NAME_PROBE)
    assert tried >= 12
    text = {field for field in leaked if field.rsplit(".", 1)[-1].rstrip("[]") not in STUDY_STRUCTURED}
    assert text == set(), f"a name passes through a study's text: {sorted(text)}"
