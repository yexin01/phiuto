"""The lanes of the provenance record, and what each may show (architecture plan WP15; ledger Rulings 8, 22, 33, 46;
B4 REVISION 7).

A lane is the study a visitor sees a search, a result or a page under — the company's own website, the registers, the
job ads, the open web, the news, Reddit … (progress Ruling 8). ONE Literal names them, and ONE table says what each may
show, so a lane cannot exist without a policy (``tests/test_studies.py`` holds the two equal) and no reader keeps a
list of its own:

* ``publicview`` — what the sources explorer serves of a row: its snippet, and its title read by the name net;
* the record (``store.SOURCE_LANES``) — the lanes it files rows under, and so every lane the retention sweep and an
  erasure reach;
* the studies runner (``phiuto.studies``) — whether a study runs in a person's scope, and whether the record keeps
  what it reads at all.

A leaf that imports nothing of the package: the store reads it, and ``phiuto.studies`` — the table's home in the
architecture plan, which re-exports it — imports the context, which imports the store.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Lane = Literal["website", "registers", "job_ads", "web_search", "news", "linkedin", "reddit", "filings", "tech",
               "hackernews", "visibility", "statistics", "archive"]


@dataclass(frozen=True)
class LanePolicy:
    # the sources explorer serves a row's snippet (through the name and contact nets): the lane reads COMPANY data — a
    # register's entry, a job ad, a vendor Phiuto detected, a company's own page — not other people's words (Ruling 22)
    snippet_public: bool
    # the sources explorer reads the lane's titles through the name net and withholds one that names someone
    # (REVISION 7: a register lists sole traders, a team page's title names its people — so every lane but the
    # official statistics, whose titles are Phiuto's own publisher-and-dataset labels)
    title_name_filtered: bool
    # the lane's studies look for a person: what they record keeps its addresses only (Ruling 33). Today no lane does
    # — the scope is set by the seam that looks for one (the exploration, the owner's corroboration), and a scout names
    # nobody (Ruling 15)
    person_scope: bool


_COMPANY_DATA = LanePolicy(snippet_public=True, title_name_filtered=True, person_scope=False)
_OTHER_PEOPLES_WORDS = LanePolicy(snippet_public=False, title_name_filtered=True, person_scope=False)
# The extras' market card (``marketsize``; INTEGRATION-extras §4): an aggregate about a market — no company, no
# person. Nothing to show as a snippet (none is sent), so the safe default for a new lane holds. A title is Phiuto's
# own label, a publisher and a dataset code ("Statistics Sweden (SCB) TAB5166"), which the name net reads as a name —
# filtering it would blank every one. The contact and money nets still read it, as they read every string a visitor
# gets.
_OFFICIAL_FIGURES = LanePolicy(snippet_public=False, title_name_filtered=False, person_scope=False)

LANE_POLICY: dict[Lane, LanePolicy] = {
    "website": _COMPANY_DATA,
    "registers": _COMPANY_DATA,
    "job_ads": _COMPANY_DATA,
    "tech": _COMPANY_DATA,
    "web_search": _OTHER_PEOPLES_WORDS,
    "news": _OTHER_PEOPLES_WORDS,
    "linkedin": _OTHER_PEOPLES_WORDS,
    "reddit": _OTHER_PEOPLES_WORDS,
    "filings": _OTHER_PEOPLES_WORDS,        # built, not wired (B4): served as the open web's until a task decides
    "hackernews": _OTHER_PEOPLES_WORDS,     # C3: strangers' story titles (Ruling 46)
    "visibility": _OTHER_PEOPLES_WORDS,     # C4: a web-search model's answers and the pages it cited (Ruling 46)
    "statistics": _OFFICIAL_FIGURES,        # the extras' market card (X1)
    # the extras' Internet Archive captures (``timeline`` with ``wayback``; X1): a third party's copy of a company page
    # — no snippet, and its title, Phiuto's own label, through the name net all the same
    "archive": _OTHER_PEOPLES_WORDS,
}
