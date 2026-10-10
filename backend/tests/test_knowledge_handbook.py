"""The platform handbook: loader, placeholders, shape and build-time hygiene (knowledge spec 3.1 to 3.4).

Part 1 runs on a three-entry seed fixture, so the loader is proven before any real wording exists. Part 2 reads the
shipped ``platform_handbook.json`` (Tasks 5 to 7). Part 3 is the hygiene scan (Task 9): nothing from the internal
documents may enter a visitor-facing text field, and a scanner that cannot fail proves nothing, so it is tested
against known sentences.
"""

from __future__ import annotations

import copy
import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

from phiuto.htmltext import normalise
from phiuto.knowledge import handbook
from phiuto.knowledge.closed import CLOSED_PATH
from phiuto.knowledge.handbook import Handbook, load, parse, placeholder_values, render
from tests.test_public_mode import public_config

SEED = Path(__file__).parent / "fixtures" / "knowledge" / "handbook_seed.json"
TTL_MINUTES = 5          # agentplane.TURN_TTL_S // 60 (backend spec section 2); the backend passes the real one in


def _seed(**hosting) -> Handbook:
    return load(public_config(**hosting), chat_buffer_minutes=TTL_MINUTES, path=SEED)


def _rows() -> list[dict]:
    return copy.deepcopy(json.loads(SEED.read_text(encoding="utf-8"))["entries"])


def _parse(rows: list[dict]):
    return parse({"version": 1, "entries": rows}, placeholder_values(public_config(), TTL_MINUTES))


# ── part 1: the loader, on the seed ──────────────────────────────────────────────────────────────────────────────


def test_placeholders_render_from_the_running_config_not_from_the_compiled_in_defaults() -> None:
    """With ``public_config(runs_per_ip_hour=3, runs_per_ip_day=9)`` the limits entry says 3 and 9; with the
    defaults, 5 and 20; the retention days follow ``anon_retention_days``.

    Mutation (must go red): read ``auth.PUBLIC_RATE_LIMITS["run_start.ip"][0]`` instead of
    ``rate_limit("run_start.ip", hosting)[0]`` in ``placeholder_values``. Seen red 2026-10-08 (scratch copy).
    """
    tuned = _seed(runs_per_ip_hour=3, runs_per_ip_day=9, anon_retention_days=11)
    assert tuned.by_id["seed-limits"].text_en.startswith("One address can start 3 scouts an hour and 9 a day.")
    assert "after 11 days" in tuned.by_id["seed-delete"].text_en
    default = _seed()
    assert "start 5 scouts an hour and 20 a day" in default.by_id["seed-limits"].text_en
    assert "after 30 days" in default.by_id["seed-delete"].text_en


def test_the_page_cache_and_chat_buffer_placeholders_come_from_their_homes() -> None:
    values = placeholder_values(public_config(payload_retention_days=4), 7)
    assert (values["page_cache_days"], values["chat_buffer_minutes"]) == ("4", "7")
    assert render("kept {page_cache_days} days, {chat_buffer_minutes} minutes", values) == "kept 4 days, 7 minutes"


def test_an_unknown_placeholder_or_a_stray_brace_fails_at_load_and_names_no_text() -> None:
    rows = _rows()
    rows[0]["text_en"] = "A secret-sounding SENTINEL sentence with {retention_dys} in it."
    with pytest.raises(ValueError) as caught:
        _parse(rows)
    assert "SENTINEL" not in str(caught.value) and "seed-limits" in str(caught.value)
    rows = _rows()
    rows[0]["text_en"] = "A stray } brace."
    with pytest.raises(ValueError):
        _parse(rows)


def test_a_draft_a_blocked_entry_and_a_closed_pointer_are_never_served_in_production_mode() -> None:
    rows = _rows()
    rows[1]["draft"] = True
    rows.append({**rows[0], "id": "seed-pointer", "text_en": "", "closed": True})
    book = Handbook(_parse(rows), include_draft=False)
    assert [book.served(e.id) for e in book.entries] == [True, False, False, False]      # blocked, draft, pointer
    assert len(book.index) == 1
    assert len(Handbook(_parse(rows), include_draft=True).index) == 2        # a draft is previewed, never a block


@pytest.mark.parametrize("field,value", [
    ("id", "scout"), ("id", "Not A Slug"), ("title", ""), ("topics", []), ("text_en", "x" * 901),
    ("text_en", "See https://example.invalid/page"), ("text_en", "A [link](x) in markdown"),
    ("text_en", "**bold** words"), ("reviewed_on", "yesterday"), ("stale_if", ""), ("draft", "no"),
])
def test_a_malformed_entry_is_refused_with_its_id_and_the_rule(field: str, value) -> None:
    rows = _rows()
    rows[0][field] = value
    with pytest.raises(ValueError) as caught:
        _parse(rows)
    assert "platform_handbook.json" in str(caught.value)


def test_an_id_may_not_repeat() -> None:
    rows = _rows()
    rows[1]["id"] = rows[0]["id"]
    with pytest.raises(ValueError):
        _parse(rows)


def test_a_wrong_top_level_shape_is_refused() -> None:
    for raw in ([], {"version": 2, "entries": []}, {"version": 1}):
        with pytest.raises(ValueError):
            parse(raw, {})


# ── part 2: the shipped file ────────────────────────────────────────────────────────────────────────────────────

REPO = Path(__file__).resolve().parents[2]
KSPEC = "docs/superpowers/specs/2026-10-06-phiuto-superagent-knowledge.md"
APPROVED_ENTRY_IDS: frozenset[str] = frozenset()    # D-K1: edited ONLY with the founder's written approval (Task 12)


def _raw_entries() -> list[dict]:
    return json.loads(handbook.HANDBOOK_PATH.read_text(encoding="utf-8"))["entries"]


def _shipped(**hosting) -> Handbook:
    return load(public_config(**hosting), chat_buffer_minutes=TTL_MINUTES, include_draft=True)


def test_only_the_entries_the_founder_approved_are_not_drafts() -> None:
    """Ships dark (Global Constraints, DATA-04): no implementer flips a ``draft``. The ledger above changes only with the
    founder's written D-K1 answer, so a flip without it is red and a ledger edit without it is a reviewer's refusal.

    Mutation (must go red): set ``"draft": false`` on one entry of the data file.
    seen red 2026-10-08 (scratch copy): ``"draft": true`` -> ``"draft": false`` on the first entry.
    """
    assert {row["id"] for row in _raw_entries() if not row["draft"]} == APPROVED_ENTRY_IDS


def test_every_shipped_entry_renders_under_the_default_and_a_tuned_config_and_fits_the_budget() -> None:
    for book in (_shipped(), _shipped(runs_per_ip_hour=3, runs_per_ip_day=9, anon_retention_days=11)):
        assert all(len(entry.text_en) <= handbook.TEXT_MAX for entry in book.entries)
    tuned = _shipped(runs_per_ip_hour=3, runs_per_ip_day=9).by_id["limits-on-starting-scouts"].text_en
    assert "3 scouts an hour and 9 a day" in tuned


def test_production_mode_serves_exactly_the_approved_entries_that_are_not_blocked() -> None:
    """Ships dark: while every entry is a draft the production handbook serves nothing, and an approved entry is
    served only when the founder has flipped its ``draft`` flag (D-K1)."""
    book = load(public_config(), chat_buffer_minutes=TTL_MINUTES)
    for entry in book.entries:
        assert book.served(entry.id) == (entry.servable and not entry.draft)


def test_no_entry_text_contains_the_stale_statement_its_reviewer_listed() -> None:
    for row in _raw_entries():
        for stale in row["avoid"]:
            assert stale.casefold() not in row["text_en"].casefold(), (row["id"], stale)


def test_no_number_is_typed_by_hand_where_a_placeholder_exists() -> None:
    """30, 2, 5 and 20 are the compiled-in values of the retention, the page cache and the two start limits."""
    number = re.compile(r"\b(30|2|5|20|two|five|thirty|twenty)\b", re.IGNORECASE)
    for row in _raw_entries():
        assert not number.search(row["text_en"]), (row["id"], number.findall(row["text_en"]))


def test_authority_points_only_at_allowed_files_that_exist_and_names_a_symbol() -> None:
    """3.1: a file under backend/phiuto or frontend/src with a symbol, PRODUCT.md, SECURITY-OVERVIEW.md, the privacy
    notice, or (entries 20 to 22, 27 and 28, until the agent code exists) the knowledge spec. Never docs, identity,
    .claude, AGENTS.md, DESIGN.md or README.md. This test checks only what K0 controls (the allow-list, that the file
    exists, that a symbol is named). Whether the symbol is still in the file is DRIFT, reported by the read-only
    preflight script of Step 0 and never by this suite (a peer's refactor must not turn the shared tests red).

    Mutation (must go red): replace one entry's authority list by ``["identity/01-identity.md#Not a general-purpose
    agent"]``.
    seen red 2026-10-08 (scratch copy): what-phiuto-is authority replaced by that identity reference.
    """
    spec_citers = {"what-ask-phiuto-is", "what-ask-phiuto-sends", "languages", "cost-provider-key", "what-i-will-not-do"}
    for row in _raw_entries():
        assert row["authority"], row["id"]
        for ref in row["authority"]:
            path, _, symbol = ref.partition("#")
            under_code = path.startswith(("backend/phiuto/", "frontend/src/"))
            named = path in {"PRODUCT.md", "docs/security/SECURITY-OVERVIEW.md"} or re.fullmatch(
                r"docs/legal/privacy-notice[\w.-]*\.md", path)
            spec = path == KSPEC and row["id"] in spec_citers
            assert under_code or named or spec, (row["id"], ref)
            assert (REPO / path).is_file(), (row["id"], ref)
            assert symbol, (row["id"], ref)


def test_the_text_is_plain_sentences_with_no_abbreviation_that_would_split_a_claim() -> None:
    for row in _raw_entries():
        assert not re.search(r"\b(e\.g|i\.e|etc|vs)\.", row["text_en"]), row["id"]


EXPECTED_IDS = [
    "what-phiuto-is", "what-a-scout-does", "what-a-scout-never-does", "the-brief", "read-the-brief-back",
    "limits-on-starting-scouts", "lead-role-reason", "stated-inferred-unknown", "table-board-dossier", "filters",
    "evidence-and-sources", "gap-report-and-rejected", "studies", "market-size-card", "exports", "share-link",
    "deleting-a-scout", "how-long-kept", "privacy-in-short", "what-ask-phiuto-is", "what-ask-phiuto-sends",
    "languages", "data-sources-sweden-first", "not-available-yet", "examples-and-samples", "report-a-problem",
    "cost-provider-key", "what-i-will-not-do",
]


def test_the_shipped_handbook_holds_the_28_entries_of_the_spec_in_its_order() -> None:
    assert [row["id"] for row in _raw_entries()] == EXPECTED_IDS


def test_entries_19_21_and_26_are_blocked_and_27_is_the_pointer_to_the_closed_answers() -> None:
    book = _shipped()
    blocked = {e.id for e in book.entries if e.blocked}
    assert blocked == {"privacy-in-short", "what-ask-phiuto-sends", "report-a-problem"}
    pointer = book.by_id["cost-provider-key"]
    assert pointer.closed and pointer.text_en == "" and not pointer.servable
    assert all(e.servable for e in book.entries if e.id not in blocked | {"cost-provider-key"})
    assert sum(1 for e in book.entries if e.servable) == 24                    # 28 minus 3 blocked minus 1 pointer


# ── part 3: nothing internal enters a visitor-facing text field ──────────────────────────────────────────────────

PLAN = "docs/superpowers/plans/2026-10-06-phiuto-superagent-w1c-knowledge-front-door-k0.md"
SCAN_DIRS = ("docs", "identity", ".claude")
SCAN_FILES = ("AGENTS.md", "DESIGN.md", "README.md")
# most specific first: a file belongs to the first root it sits under
ROOTS = ("docs/security/internal", "docs/security", "docs/legal", "docs/adr", "docs/superpowers", "identity",
         ".claude", "AGENTS.md", "DESIGN.md", "README.md")
# honest reuse of PRODUCT.md, the security overview, the privacy notice and the knowledge spec (its 3.3 table) is allowed
# (3.4). This plan holds the draft wording the data files came from: it is skipped as a scanned file (it is in ALLOWED) but
# its words are never exempt (see _exempt_paths).
ALLOWED = ("PRODUCT.md", "docs/security/SECURITY-OVERVIEW.md", KSPEC, PLAN)
TEXT_SUFFIXES = {".md", ".txt", ".json", ".sh", ".yml", ".yaml", ".mjs", ".ts", ".tsx", ".toml"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".next"}
# gitignored, hook-written and different on every machine: a scan that read them would not be the same scan in CI
RUNTIME_DIRS = (".claude/logs/", ".claude/agent-sessions/", ".claude/worktrees/")
BIG_FILE = 3_000_000
SHINGLE = 8


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", normalise(text))


def _shingles(text: str) -> set[str]:
    words = _words(text)
    return {" ".join(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


def _root_of(rel: str) -> str | None:
    return next((r for r in ROOTS if rel == r or rel.startswith(r + "/")), None)


def _vanished(path: Path) -> bool:
    """Gone since the walk listed it (a peer's delete, an editor's swap file): nothing is left to leak. A dangling link
    is NOT vanished: it still names a file the scan cannot clear."""
    return not path.exists() and not path.is_symlink()


def _read(path: Path) -> str | None:
    """The file's text, or None when it vanished between the listing and this read. Any other failure raises (fail
    closed), and so does a file that is still there but cannot be read."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        if _vanished(path):
            return None
        raise


def _sources() -> list[tuple[str, Path]]:
    """Every readable text file of the scanned roots, found by walking the working tree (not ``git ls-files``, so an
    untracked draft or a stray copy such as ``docs/security/internal 2`` is read too). The tree is live (peers edit it
    while the suite runs): a file that vanishes after ``os.walk`` lists it is skipped, here and in :func:`scan`; a file
    that is present and unreadable, too big, or a dangling link fails the scan."""
    found: list[tuple[str, Path]] = []
    unreadable: list[str] = []
    for top in SCAN_DIRS:
        for dirpath, dirnames, filenames in os.walk(REPO / top):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                path = Path(dirpath) / name
                rel = path.relative_to(REPO).as_posix()
                if path.suffix not in TEXT_SUFFIXES or rel.startswith(RUNTIME_DIRS) or _vanished(path):
                    continue
                try:
                    too_big = path.is_file() and path.stat().st_size >= BIG_FILE
                except FileNotFoundError:
                    continue                               # vanished between the two checks
                if not path.is_file() or too_big:
                    unreadable.append(rel)             # a file the scan cannot read is a file it cannot clear: fail, never skip
                    continue
                found.append((rel, path))
    found += [(name, REPO / name) for name in SCAN_FILES if (REPO / name).is_file()]
    assert not unreadable, f"the scan cannot read (dangling link, or {BIG_FILE} bytes or more): {unreadable}"
    return found


def _exempt_paths() -> list[Path]:
    """Authorities whose words may recur in visitor text. Not the plan: it holds the draft text itself, so exempting its words
    would exempt every draft sentence from the check (measured: 1,392 of 1,422 needles are in the plan)."""
    return [p for p in _allowed_paths() if p.relative_to(REPO).as_posix() != PLAN]


def _allowed_paths() -> list[Path]:
    privacy = sorted((REPO / "docs/legal").glob("privacy-notice*.md"))
    return [REPO / rel for rel in ALLOWED if (REPO / rel).is_file()] + privacy


def scan(fields: list[str]) -> tuple[dict[str, list[str]], Counter]:
    """``({non-exempt shingle: [files holding it]}, {root: files read})`` for the given text fields. Each field is
    shingled on its own, so no window straddles two fields.

    Where a quote of visitor text may live: a decision record (D-K1, Task 12) or any note that quotes 8 or more
    consecutive words of a handbook entry or closed answer belongs under ``.superpowers/`` (never scanned) or in an
    ALLOWED authority file. Anywhere else under ``docs/``, ``identity/``, ``.claude/`` or the root files it is flagged,
    on purpose: the scan cannot tell an honest quote from a leak."""
    needles: set[str] = set()
    for field in fields:
        needles |= _shingles(field)
    exempt: set[str] = set()
    allowed = {p.relative_to(REPO).as_posix() for p in _allowed_paths()}
    for path in _exempt_paths():
        exempt |= _shingles(path.read_text(encoding="utf-8", errors="replace"))
    hits: dict[str, list[str]] = {}
    read: Counter = Counter()
    for rel, path in _sources():
        if rel in allowed:
            continue
        text = _read(path)
        if text is None:
            continue
        read[_root_of(rel)] += 1
        for shingle in (_shingles(text) & needles) - exempt:
            hits.setdefault(shingle, []).append(rel)
    return hits, read


def probe_from(rel: str) -> str:
    """Eight consecutive words from the middle of ``rel`` that no allowed file shares: a known sentence from that file.
    Used by the self-test and by the mutation steps."""
    exempt: set[str] = set()
    for path in _exempt_paths():
        exempt |= _shingles(path.read_text(encoding="utf-8", errors="replace"))
    words = _words((REPO / rel).read_text(encoding="utf-8", errors="replace"))
    for i in range(len(words) // 2, len(words) - SHINGLE):
        window = " ".join(words[i:i + SHINGLE])
        if window not in exempt:
            return window
    raise AssertionError(f"no usable probe in {rel}")


def probe_for(root: str) -> str:
    """A known sentence from the first big file under ``root`` (an allowed file never counts)."""
    allowed = {p.relative_to(REPO).as_posix() for p in _allowed_paths()}
    for rel, path in _sources():
        text = _read(path) if _root_of(rel) == root and rel not in allowed else None
        if text is not None and len(_words(text)) > 200:
            return probe_from(rel)
    raise AssertionError(f"no usable probe under {root}")


def _visitor_text() -> list[str]:
    """Every field a visitor can be shown, from the handbook and the closed answers, rendered."""
    fields: list[str] = []
    for entry in _shipped().entries:
        fields += [entry.title, *entry.topics, entry.text_en]
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        fields += [row["title"], *(s["text"] for s in row["stems"]), row["text_en"], row.get("text_sv", ""),
                   row["holding_en"]]
    return [f for f in fields if f]


def test_the_scanner_reads_every_forbidden_root_and_flags_a_known_sentence_from_each() -> None:
    """The self-test: a net that cannot fail proves nothing. One synthetic field per root holds a sentence taken from
    that root; the scan must have read a file under the root AND flag the sentence in a file under it.

    Mutation (must go red): drop ``"identity"`` from ``SCAN_DIRS``.
    seen red 2026-10-09 (scratch copy): ``SCAN_DIRS = ("docs", ".claude")`` -> "no usable probe under identity".
    seen red 2026-10-09 (scratch copy): ``if rel.startswith("identity/"): continue`` first in the ``scan()`` loop -> "the
    scan read no file under identity".
    """
    probes = {root: probe_for(root) for root in ROOTS}
    hits, read = scan(list(probes.values()))
    for root, probe in probes.items():
        assert read[root] >= 1, f"the scan read no file under {root}"
        assert any(_root_of(rel) == root for rel in hits.get(probe, [])), f"a sentence from {root} was not flagged"


def test_a_file_that_vanishes_between_the_listing_and_the_read_is_skipped_and_a_dangling_link_still_fails(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The scan reads the live tree; a peer deleting a file mid-run must not turn the suite red (K0 lane I1), and the
    fail-closed rule must survive the fix.

    seen red 2026-10-10 (scratch copy): the pre-fix read put back in ``scan`` (``path.read_text`` with no ``_read``) ->
    FileNotFoundError on the vanished path.
    seen red 2026-10-10 (scratch copy): ``_read`` returning None for every FileNotFoundError (``if _vanished(path):``
    to ``if True:``) -> "DID NOT RAISE" for the dangling link.
    """
    import tests.test_knowledge_handbook as me
    kept = tmp_path / "kept.md"
    kept.write_text("alpha beta gamma delta epsilon zeta eta theta iota", encoding="utf-8")
    gone = tmp_path / "gone.md"                            # listed, then deleted before the read
    monkeypatch.setattr(me, "_sources", lambda: [("docs/adr/gone.md", gone), ("docs/adr/kept.md", kept)])
    monkeypatch.setattr(me, "_exempt_paths", lambda: [])
    monkeypatch.setattr(me, "_allowed_paths", lambda: [])
    hits, read = scan(["alpha beta gamma delta epsilon zeta eta theta"])
    assert read == Counter({"docs/adr": 1}) and hits == {"alpha beta gamma delta epsilon zeta eta theta": ["docs/adr/kept.md"]}
    dangling = tmp_path / "dangling.md"
    dangling.symlink_to(tmp_path / "no-such-target.md")
    monkeypatch.setattr(me, "_sources", lambda: [("docs/adr/dangling.md", dangling)])
    with pytest.raises(FileNotFoundError):
        scan(["alpha beta gamma delta epsilon zeta eta theta"])


def test_a_known_sentence_pasted_into_an_entry_is_flagged_and_honest_reuse_is_not() -> None:
    probe = probe_from("identity/01-identity.md")
    entry = "This entry is fine, but then it says " + probe + " and carries on."
    assert scan([entry])[0], "eight words from identity/ must be flagged"
    product = _words((REPO / "PRODUCT.md").read_text(encoding="utf-8"))
    assert not scan([" ".join(product[40:60])])[0], "words from PRODUCT.md are an allowed authority"


def test_no_visitor_text_shares_eight_words_with_an_internal_document() -> None:
    """The shipped handbook and closed answers, scanned against docs, identity, .claude and the root files.

    Mutation (must go red), four times: append to one entry's ``text_en`` (Edit) the output of
    ``probe_from("identity/01-identity.md")``, then of ``probe_from("docs/superpowers/specs/2026-10-06-phiuto-superagent-design.md")``,
    then of ``probe_from("docs/security/FOUNDER-ACTIONS.md")``, then of ``probe_from("AGENTS.md")``.
    seen red 2026-10-09 (scratch copy), ``what-phiuto-is`` text_en + "number of records searches or agents is the"
    (identity/01-identity.md), + "which matters because a flag off build may" (the superagent design spec), + "built
    for and drop features the scout does" (docs/security/FOUNDER-ACTIONS.md), + "the linkedin cta per page metadata and
    content" (AGENTS.md): each flagged with its file.
    """
    hits, _ = scan(_visitor_text())
    assert not hits, {shingle: files[:2] for shingle, files in list(hits.items())[:3]}


FORBIDDEN = ("docs/security/internal", "identity/", ".claude", "adr-", "ruling", "hard stop", "phiuto_", "ceiling",
             "byok")
HANDBOOK_ONLY = ("budget", "openai", "gpt-", "api key")      # the closed answers' reviewed sentences may say these
FINDING_ID = re.compile(r"\b[a-z]{2,6}-\d{2}\b")


def test_no_forbidden_token_appears_in_visitor_text() -> None:
    """3.4 check 2. The closed answers' ``which_model`` and ``need_key`` sentences are the reviewed exceptions for the
    last four; ``who_pays`` says "API key" only in a negation."""
    for entry in _shipped().entries:
        low = " ".join([entry.title, *entry.topics, entry.text_en]).casefold()
        for token in FORBIDDEN + HANDBOOK_ONLY:
            assert token not in low, (entry.id, token)
        assert not FINDING_ID.search(low) and not re.search(r"\bEUR\b", entry.text_en), entry.id
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        low = " ".join([row["title"], row["text_en"], row.get("text_sv", ""), row["holding_en"]]).casefold()
        for token in FORBIDDEN:
            assert token not in low, (row["id"], token)
        assert not re.search(r"\bEUR\b", row["text_en"]), row["id"]


# the Global Constraint "the handbook never says euros, budget, ceiling, vendor or key" (F10), on the text only: entry 27's
# title and topics legitimately say "cost" and "provider", and the closed answers are where the words live
F10_WORDS = re.compile(r"\b(euros?|cost|costs|vendor|provider|key|price|pricing|budget|ceiling)\b|€", re.IGNORECASE)


def test_the_handbook_text_never_states_a_cost_a_vendor_or_a_key() -> None:
    for entry in _shipped().entries:
        assert not F10_WORDS.search(entry.text_en), (entry.id, F10_WORDS.findall(entry.text_en))


# identity/01-identity.md, "Voice and tone" (lines 84 and 85, read on 2026-10-07): no AI hype vocabulary, no sales-bro
# vocabulary; plus the two first-party claims the knowledge spec bans (13.1, "No hype, no first-party numbers in content")
HYPE = ("revolutionary", "seamless", "unleash", "supercharge", "10x", "10\U000000d7", "crush your quota",
        "pipeline on autopilot", "phiuto users get", "our customers see")


def _hype_in(text: str) -> list[str]:
    low = normalise(text)
    return [word for word in HYPE if word in low]


def test_no_hype_or_first_party_number_in_visitor_text() -> None:
    """Every visitor-visible field of the 28 entries and the six closed answers: no hype word, no first-party claim, no
    digit except the Fit chip's own ``80%`` label (a changeable number is a placeholder, rendered from the config).

    Negative control: the scanner flags a synthetic sentence of each kind. Mutation (must go red): append `` supercharge``
    to the ``text_en`` of ``what-phiuto-is`` in ``platform_handbook.json``.
    seen red 2026-10-09 (scratch copy): `` supercharge`` appended -> ``['supercharge']``.
    """
    assert _hype_in("We supercharge your quota") == ["supercharge"]
    assert _hype_in("Phiuto users get 10x more meetings") == ["10x", "phiuto users get"]
    assert _hype_in("Our customers see a seamless pipeline on autopilot") == ["seamless", "pipeline on autopilot",
                                                                            "our customers see"]
    assert _hype_in("A scout lists the companies it found.") == []
    for field in _visitor_text():
        assert not _hype_in(field), (field[:60], _hype_in(field))
    raw = [row["text_en"] for row in _raw_entries()]
    for row in json.loads(CLOSED_PATH.read_text(encoding="utf-8"))["intents"]:
        raw += [row["text_en"], row.get("text_sv", ""), row["holding_en"]]
    for text in raw:
        assert set(re.findall(r"\d+%?", text)) <= {"80%"}, text[:60]


# ── part 3b: the gaps the K0 Task 2 and Task 5 reviews found (added by the K0-T9 dispatch, tests only) ────────────────

# ``check_text`` refuses only "://", "www.", markdown and a leading "#": an invisible or bidi character, a NUL, an address
# or a bare host would pass the loader, so the shipped files are held to them here. Newline is a control too: every
# authored text is single-spaced. Categories: control, format, surrogate, private use, line and paragraph separator.
HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})
BARE_HOST = re.compile(r"\b[\w-]+\.(com|se|org|net|io|eu|no|fi|fr|dk|de|uk|co|dev|app|ai|nu|info)\b", re.IGNORECASE)


def _strings(node: object) -> list[str]:
    """Every string value of a parsed JSON document, depth first."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [text for value in node.values() for text in _strings(value)]
    if isinstance(node, list):
        return [text for value in node for text in _strings(value)]
    return []


def _hidden_in(text: str) -> list[str]:
    return [f"U+{ord(ch):04X}" for ch in text if unicodedata.category(ch) in HIDDEN_CATEGORIES]


def test_no_string_in_the_data_files_holds_an_invisible_control_or_separator_character() -> None:
    """Every string of both data files as parsed (titles, topics, text, stems, holding sentences and the reviewer's own
    fields), so an escaped invisible character is caught as well as a raw one.

    Negative control: the detector names each hidden character of a synthetic string and passes plain accented text.
    Mutation (must go red): append U+200B to the ``title`` of ``what-phiuto-is``.
    seen red 2026-10-09 (scratch copy): a raw U+200B after "What Phiuto is" -> ``['U+200B']``.
    """
    synthetic = "".join(map(chr, [97, 0x200B, 0x202E, 0, 10, 0xD800, 0xE000, 0x2028, 98]))
    assert _hidden_in(synthetic) == ["U+200B", "U+202E", "U+0000", "U+000A", "U+D800", "U+E000", "U+2028"]
    assert _hidden_in("".join(map(chr, [0xE5, 0xE4, 0xF6, 0x2013, 0x20AC, 32]))) == []
    for path in (handbook.HANDBOOK_PATH, CLOSED_PATH):
        for text in _strings(json.loads(path.read_text(encoding="utf-8"))):
            assert not _hidden_in(text), (path.name, text[:60].encode("unicode_escape"), _hidden_in(text))


def test_no_visitor_text_holds_an_address_or_a_bare_host() -> None:
    """No "@" and no bare host in any field a visitor can be shown (the ``avoid`` lists may name "@"; they are never shown).

    Negative control: a bare host is flagged whatever its case, and a sentence break before a capital is not.
    Mutation (must go red): append `` See phiuto.se.`` to the ``text_en`` of ``what-phiuto-is``.
    seen red 2026-10-09 (scratch copy): that append -> match "phiuto.se"; and `` Write to hello@example.`` appended to the
    ``who_pays`` closed answer -> "@" found.
    """
    assert BARE_HOST.search("see phiuto.se for more") and BARE_HOST.search("at Example-Site.COM today")
    for host in ("tool.co", "agent.dev", "seller.app", "scout.ai", "shop.co.uk", "firma.de", "byra.nu", "x.info", "y.dk"):
        assert BARE_HOST.search(f"try {host} now"), host       # the TLDs the K0-T9 review found missing
    # seen red 2026-10-10 (scratch copy): BARE_HOST back to the nine K0-T9 TLDs -> "tool.co" not flagged
    assert not BARE_HOST.search("Statistics Sweden. For other countries, Statistics Norway or Eurostat.")
    for field in _visitor_text():
        assert "@" not in field and not BARE_HOST.search(field), field[:60]


# An ``avoid`` phrase is a stale statement its entry's reviewer listed, and the per-entry test above checks only that
# entry. Here every phrase is checked against every entry's text as a whole word. The pairs below are the cross hits in
# the shipped file on 2026-10-09, each read and judged honest ("contact details of people", "the contact named in the
# privacy notice", "will not ... contact anyone", "no way to re-sort it"); a new pair is red until a reviewer adds it.
AVOID_ELSEWHERE_OK = frozenset({("contact", "what-ask-phiuto-sends"), ("contact", "report-a-problem"),
                                ("contact", "what-i-will-not-do"), ("sort", "table-board-dossier")})


def _phrase(text: str) -> re.Pattern[str]:
    """``text`` as a whole word or phrase, any case (a boundary only at an edge that is a word character)."""
    head = r"\b" if re.match(r"\w", text) else ""
    tail = r"\b" if re.search(r"\w$", text) else ""
    return re.compile(head + re.escape(text) + tail, re.IGNORECASE)


def test_no_entry_text_says_a_stale_statement_that_any_entry_listed() -> None:
    """Negative control: "sort" is found in "re-sort", "euros" is not found in "Eurostat".
    Mutation (must go red): append `` It takes hours.`` to the ``text_en`` of ``filters`` (``hours`` is in the avoid list
    of ``what-a-scout-does`` only, so the per-entry test stays green).
    seen red 2026-10-09 (scratch copy): that append -> ``[('hours', 'filters')]``; the per-entry test passed on it.
    """
    assert _phrase("sort").search("no way to re-sort it") and not _phrase("euros").search("Statistics from Eurostat")
    rows = _raw_entries()
    found = {(stale, row["id"]) for owner in rows for stale in owner["avoid"] for row in rows
             if row is not owner and _phrase(stale).search(row["text_en"])}
    assert found <= AVOID_ELSEWHERE_OK, sorted(found - AVOID_ELSEWHERE_OK)


# The topics of every entry on 2026-10-09 (K0 Tasks 5 to 7). Retrieval finds an entry by these words, so a dropped topic
# is a question that silently stops finding its answer. Adding a topic is free; dropping one edits this table on purpose.
REQUIRED_TOPICS: dict[str, tuple[str, ...]] = {
    "what-phiuto-is": ("phiuto", "what is phiuto", "about", "overview", "who is it for", "scouting agent", "sellers"),
    "what-a-scout-does": ("scout", "how does a scout work", "how does it work", "how long does a scout take",
        "how long does it take to run", "what will a scout give me", "what do i get", "results", "steps", "process",
        "registers", "job ads", "sources", "duration", "run time"),
    "what-a-scout-never-does": ("never", "does not", "contact my leads", "contact anyone", "send emails", "e-mail",
        "message", "linkedin", "reddit", "named people", "outreach"),
    "the-brief": ("brief", "website", "offer", "roles", "signals", "add context", "what do you sell", "what do i type",
        "start a scout", "fields", "fill in"),
    "read-the-brief-back": ("read back", "review the brief", "confirm and scout", "start", "preview", "nothing has run",
        "adjust"),
    "limits-on-starting-scouts": ("limits", "rate limit", "per hour", "per day", "one at a time",
        "already have a scout running", "scout running", "too many", "try again", "busy"),
    "lead-role-reason": ("lead", "company", "role to reach", "reason to call", "company only", "title", "fit"),
    "stated-inferred-unknown": ("stated", "inferred", "unknown", "honesty", "labels", "marks", "confidence", "verified",
        "checked"),
    "table-board-dossier": ("views", "table", "board", "dossier", "tabs", "difference between table and board", "sort",
        "order", "rank", "detail"),
    "filters": ("filter", "search", "fit", "timing", "phone", "starred", "queue", "contacted", "narrow", "80%"),
    "evidence-and-sources": ("evidence", "where does the evidence come from", "evidence for a company", "drawer",
        "sources", "quote", "snippet", "verified", "explorer", "searches", "pages", "refused"),
    "gap-report-and-rejected": ("gap report", "rejected", "not found", "could not close", "set aside", "why not",
        "candidates", "missing"),
    "studies": ("studies", "reddit", "linkedin", "buyers say", "themes", "news", "hacker news", "company pages"),
    "market-size-card": ("market size", "your market", "how many companies", "statistics", "segment", "count",
        "establishments", "estimate", "year"),
    "exports": ("export", "download", "csv", "json", "html", "report", "copy brief", "spreadsheet", "crm import"),
    "share-link": ("link", "share", "come back", "get back to my scout", "later", "bookmark", "copy link", "no account",
        "return to my scout", "url", "hash"),
    "deleting-a-scout": ("delete", "what happens if i delete", "erase", "remove", "stop", "cancel", "undo", "forget",
        "owner"),
    "how-long-kept": ("retention", "how long", "kept", "expires", "deleted automatically", "days", "storage", "stored"),
    "privacy-in-short": ("privacy", "data", "ip address", "browser storage", "notice", "personal data", "tracking",
        "cookies"),
    "what-ask-phiuto-is": ("ask phiuto", "assistant", "chat", "guide", "highlight", "act", "help", "what can you do",
        "agent"),
    "what-ask-phiuto-sends": ("ask phiuto sends", "what is sent", "language model", "conversation", "history",
        "typed text", "data"),
    "languages": ("language", "swedish", "english", "svenska", "translate", "stated inferred unknown in swedish"),
    "data-sources-sweden-first": ("data sources", "sweden", "sverige", "bolagsverket", "scb", "job ads", "registers",
        "coverage", "which countries does phiuto cover", "norway", "countries"),
    "not-available-yet": ("not available", "roadmap", "connect a crm", "crm", "monitor", "alerts", "save my lists",
        "saved lists", "refine", "re-run", "booking", "accounts", "integrations"),
    "examples-and-samples": ("examples", "sample", "sample run", "fictional", "see a result", "without starting"),
    "report-a-problem": ("report", "problem", "bug", "complaint", "privacy request", "contact", "erase my data",
        "gdpr"),
    "cost-provider-key": ("cost", "price", "free", "model", "key", "who pays", "pricing", "provider"),
    "what-i-will-not-do": ("will not", "refuse", "legal advice", "send for me", "off topic", "limits of the assistant",
        "not allowed"),
}


def test_every_entry_keeps_every_topic_it_shipped_with() -> None:
    """Mutation (must go red): drop ``"overview"`` from the topics of ``what-phiuto-is``.
    seen red 2026-10-09 (scratch copy): that drop -> ``('what-phiuto-is', ['overview'])``.
    """
    topics = {row["id"]: set(row["topics"]) for row in _raw_entries()}
    assert set(topics) == set(REQUIRED_TOPICS)
    for entry_id, required in REQUIRED_TOPICS.items():
        assert set(required) <= topics[entry_id], (entry_id, sorted(set(required) - topics[entry_id]))
