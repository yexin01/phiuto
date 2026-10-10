"""The model's answer, resolved: the schema it fills, and the one function that turns it into what the page receives.

The model returns claims (text, a PROPOSED status, source ids, an optional quote) and, separately, how it would like the page to be
driven. Nothing it says about status, tier, source, link or intent is trusted: ``resolve`` grades every claim through the knowledge
part's ONE implementation (``knowledge.claims.grade``), takes every source field from the turn's ``SourceTable`` only, strips every
URL and link syntax, derives each block's text from its graded claims (so there is no prose that was never graded), applies the
caps, and hands the intent to ``actions.validate_intent``.

Claim rule R4 lives here, not in ``grade``: ``unknown`` ("couldn't verify") needs at least one tool call this turn, or it is
``inferred`` (no faked diligence). Pure and synchronous, because it runs on the plane's own pool (``resolve_pooled``): the grading
normalises a cited page once, which on the event loop would stall every stream."""

from __future__ import annotations

import asyncio
import copy
import functools
import re
import unicodedata
from collections.abc import Iterable, Sequence
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..knowledge.claims import ProposedClaim, grade, vet_suggestions
from ..knowledge.hygiene import drop_surrogates, normalise_text
from ..knowledge.sources import SourceTable
from . import actions, chatnet
from .wire import (ANSWER_BLOCKS_MAX, ANSWER_CHARS_MAX, ANSWER_CLAIMS_MAX, ANSWER_SOURCES_MAX, FRAME_BYTES_MAX, NOTICES,
                   SOURCE_STR_MAX, frame_size)

MAX_BLOCKS, MAX_CLAIMS, MAX_SOURCES, MAX_CHARS = ANSWER_BLOCKS_MAX, ANSWER_CLAIMS_MAX, ANSWER_SOURCES_MAX, ANSWER_CHARS_MAX
MAX_SUGGESTIONS = 4
SUGGESTION_CHARS_MAX = 300        # what ``wire.project_frame`` reads of one suggestion (a longer one drops the frame); a test pins both sides
PARTIAL_LEAD_IN = "I ran out of room for this question before I could write an answer. Here is what I found."
Status = Literal["stated", "inferred", "unknown"]


class _Closed(BaseModel):
    """What every part of the model's answer shares: no key the schema does not list (a ``tier`` or a ``mode`` of the model's own is
    refused, not ignored), and nothing changed after validation (``validate_intent`` meets exactly the strings the schema checked)."""
    model_config = {"frozen": True, "extra": "forbid"}


class ClaimOut(_Closed):
    text: str = Field(description="One plain sentence. No links, no markdown, no names of people.")
    status: Status = Field(description="Your own guess; the server decides the real status from the sources.")
    source_ids: list[str] = Field(description="Ids a tool returned this turn, such as s1 or own:scout. Never a URL.")
    quote: str = Field(description="A verbatim sentence from a source you read, at most 25 words, or ''.")


class BlockOut(_Closed):
    claims: list[ClaimOut] = Field(description="The sentences of one short paragraph, in order.")


class StepOut(_Closed):
    action_id: str = Field(description="One of the listed available actions.")
    args_json: str = Field(description="A JSON object holding that action's arguments, or {}.")


class ChatAnswerOut(_Closed):
    blocks: list[BlockOut]
    suggestions: list[str] = Field(description="Up to four short next questions, with no figures.")
    lang: Literal["sv", "en"] = Field(description="The language you wrote in.")
    draft: bool = Field(description="True when the answer contains sample outreach wording.")
    intent_mode: Literal["none", "guide", "act"] = Field(description="none unless you propose steps on the page.")
    steps: list[StepOut]


@dataclass(frozen=True)
class Resolved:
    answer: dict[str, Any] = field(repr=False)              # the answer frame's body: blocks, suggestions, sources, notices, lang [, partial]
    intent: dict[str, Any] | None = field(repr=False)       # the intent frame's body, or None


# URLs and link syntax. Bare host names stay ("Node.js"); a host with a path, a www host or any scheme does not.
_IMAGE = re.compile(r"!\[[^\]\n]{0,200}\]\([^)\n]{0,600}\)")
_LINK = re.compile(r"\[([^\]\n]{0,200})\]\([^)\n]{0,600}\)")
_REFERENCE = re.compile(r"\[([^\]\n]{0,200})\]\[[^\]\n]{0,40}\]")
_DEFINITION = re.compile(r"(?m)^[ \t]{0,3}\[[^\]\n]{1,40}\]:[ \t]*\S{0,600}[ \t]*$")
_AUTOLINK = re.compile(r"<[A-Za-z][A-Za-z0-9+.-]{1,20}:[^>\s]{0,600}>")
_SCHEME = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]{1,20}:(?://|[A-Za-z0-9%])\S{0,600}")
_SCHEME_BROKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]{1,20}[ \t]+:(?://|[A-Za-z0-9%])\S{0,600}")      # "http<TAB>://host"
_WWW = re.compile(r"\bwww\.\S{1,300}", re.I)
_HOST_PATH = re.compile(r"\b(?:[A-Za-z0-9-]{1,63}\.){1,5}[A-Za-z]{2,24}/\S{0,300}")
# The Unicode default-ignorable code points that are NOT format characters (every Cf is dropped by category, below): a renderer draws
# them as nothing, so one inside "https", a host or "euros" hides it from every pattern here and from the output net. Agent side on
# purpose: ``knowledge.hygiene.STRIPPED_RANGES`` is the cross-language contract (the corpus parity of X1) and is not widened here.
IGNORABLE_RANGES: tuple[tuple[int, int], ...] = (
    (0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFFA0, 0xFFA0),
    (0xE0100, 0xE01EF),
)
_IGNORABLE = re.compile("[" + "".join(f"\\U{low:08x}-\\U{high:08x}" for low, high in IGNORABLE_RANGES) + "]")


def _visible(text: str) -> str:
    """``text`` without any default-ignorable code point: every format character (Cf) and ``IGNORABLE_RANGES``. Linear."""
    return _IGNORABLE.sub("", "".join(c for c in text if unicodedata.category(c) != "Cf"))


def strip_links(text: str) -> str:
    """``text`` with every URL, link, image and reference definition removed (a link keeps its label); white space tidied. Every
    unseen character goes FIRST (``_visible``, then ``normalise_text``, which also drops the C0 and C1 controls and composes)."""
    out = _IMAGE.sub("", normalise_text(_visible(drop_surrogates(text or ""))))     # unseen characters out FIRST: one can hide a link
    out = _LINK.sub(r"\1", out)
    out = _REFERENCE.sub(r"\1", out)
    for pattern in (_DEFINITION, _AUTOLINK, _SCHEME_BROKEN, _SCHEME, _WWW, _HOST_PATH):
        out = pattern.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def _get(obj: Any, name: str) -> Any:
    return obj[name] if isinstance(obj, dict) else getattr(obj, name)


def left_out_block() -> dict[str, Any]:
    """The fixed block that stands where a block was withheld: authored, so it carries no claims and renders unmarked."""
    return {"text": chatnet.LEFT_OUT, "claims": []}


def _derive(claims: list[dict[str, Any]]) -> dict[str, Any]:
    return {"text": " ".join(c["text"] for c in claims), "claims": claims}


def fit(answer: dict[str, Any]) -> dict[str, Any]:
    """``answer`` shrunk until its frame fits ``FRAME_BYTES_MAX``, so what ``project_frame`` reads is never silently dropped: quotes go
    first (a claim keeps its status), then the sources no claim cites, then trailing claims. Works on a copy: ``answer`` is unchanged."""
    answer = copy.deepcopy(answer)

    def size() -> int:
        return frame_size({"seq": 10 ** 11, "kind": "answer", **answer})

    while size() > FRAME_BYTES_MAX:
        quoted = [c for b in answer["blocks"] for c in b["claims"] if c.get("quote")]
        idle = [r for r in answer["sources"] if not r["cited"]]
        if quoted:
            quoted[-1].pop("quote")
        elif idle:
            answer["sources"].remove(idle[-1])
        elif answer["blocks"]:
            _drop_last_claim(answer["blocks"])
            _recite(answer)
        else:
            break
    return answer


def _drop_last_claim(blocks: list[dict[str, Any]]) -> None:
    last = blocks[-1]
    if last["claims"]:                                       # an authored block has none: it goes whole
        last["claims"].pop()
    if last["claims"]:
        last["text"] = " ".join(c["text"] for c in last["claims"])
    else:
        blocks.pop()


def _recite(answer: dict[str, Any]) -> None:
    """``cited`` again from the claims that are left (spec R6), so a source only a dropped claim cited is idle and may go too."""
    left = {i for b in answer["blocks"] for c in b["claims"] for i in c["source_ids"]}
    for row in answer["sources"]:
        row["cited"] = row["id"] in left


def _proposed(out: ChatAnswerOut) -> tuple[list[ProposedClaim], list[int]]:
    """The claims to grade (links stripped, at most ``MAX_CLAIMS``) and how many of each block's claims were kept."""
    proposed: list[ProposedClaim] = []
    shape: list[int] = []
    for block in out.blocks[:MAX_BLOCKS]:
        kept = 0
        for claim in block.claims:
            text = strip_links(claim.text[:MAX_CHARS + 1])
            if text and len(proposed) < MAX_CLAIMS:
                proposed.append(ProposedClaim(text=text, source_ids=tuple(claim.source_ids), quote=claim.quote, status=claim.status))
                kept += 1
        shape.append(kept)
    return proposed, shape


def _wire_claim(claim: Any, in_table: set[str], tool_calls: int) -> dict[str, Any]:
    status = _get(claim, "status")
    if status == "unknown" and tool_calls < 1:
        status = "inferred"                                                                  # claim rule R4
    quote = strip_links((_get(claim, "quote") or "")[:400])
    ids = [i for i in _get(claim, "source_ids") if i in in_table]
    return {"text": _get(claim, "text"), "status": status, "source_ids": ids, **({"quote": quote} if quote else {})}


def _blocks(graded: list[Any], shape: list[int], in_table: set[str], tool_calls: int) -> tuple[list[dict[str, Any]], int]:
    """The wire blocks and the characters they use, the space that joins a claim included: no claim past ``MAX_CHARS`` is kept."""
    blocks: list[dict[str, Any]] = []
    used, at, full = 0, 0, False
    for count in shape:
        claims = []
        for claim in graded[at:at + count]:
            size = len(_get(claim, "text")) + 1
            full = full or used + size > MAX_CHARS
            if full:
                break
            used += size
            claims.append(_wire_claim(claim, in_table, tool_calls))
        at += count
        if claims:
            blocks.append(_derive(claims))
    return blocks, used


def _next_steps(out: ChatAnswerOut, blocks: list[dict[str, Any]], used: int) -> list[str]:
    """The suggestions that stay (at most ``MAX_SUGGESTIONS``); one that holds a figure is a claim in disguise and, within the claim and
    character budget, becomes an ``unknown`` claim in a last block. Knowledge's ``vet_suggestions`` decides what holds a figure."""
    kept, moved = vet_suggestions(strip_links(s[:400]) for s in out.suggestions)
    room = MAX_CLAIMS - sum(len(b["claims"]) for b in blocks)
    fits: list[dict[str, Any]] = []
    for claim in moved[:max(room, 0)]:
        if used + len(claim.text) + 1 > MAX_CHARS:
            break
        used += len(claim.text) + 1
        fits.append({"text": claim.text, "status": "unknown", "source_ids": []})
    if fits and len(blocks) < MAX_BLOCKS:
        blocks.append(_derive(fits))
    return [s for s in kept if len(s) <= SUGGESTION_CHARS_MAX][:MAX_SUGGESTIONS]


def _source_rows(table: SourceTable, cited: set[str]) -> list[dict[str, Any]]:
    rows = [{**s, "cited": s["id"] in cited} for s in table.wire_sources()]
    rows = sorted(rows, key=lambda r: not r["cited"])[:MAX_SOURCES]                         # cited first, table order kept
    for row in rows:                                                                         # a link only ever from this turn's table
        row["url"] = row["url"] if row["url"].startswith("https://") and len(row["url"]) <= SOURCE_STR_MAX else ""
        _plain_slots(row)
    return rows


def _plain_slots(row: dict[str, Any]) -> dict[str, Any]:
    """``row`` with its two page-written slots (``title``, ``publisher``) blanked when :func:`strip_links` would change them (a link, a
    markdown link, a www host, a hidden character): a page writes them and the visitor reads them beside the source's real link, so
    they are withheld, never repaired. Returns the row it was given (a row this module built)."""
    for key in ("title", "publisher"):
        if strip_links(row[key]) != row[key]:
            row[key] = ""
    return row


def _notices(rows: list[dict[str, Any]], draft: bool, withheld: int, unavailable: bool) -> list[str]:
    stale = any(r["stale"] and r["access"] == "reviewed" for r in rows)
    on = {"instructions_ignored": withheld > 0, "source_unavailable": unavailable, "module_stale": stale, "ai_draft": draft}
    return [n for n in NOTICES if on.get(n)]


def resolve(out: ChatAnswerOut, table: SourceTable, *, tool_calls: int, client_actions: Iterable[str] = (),
            action_requested: bool = False, visitor_texts: Sequence[str] = (), known: Sequence[str] = (), scout: Any = None,
            withheld: int = 0, unavailable: bool = False) -> Resolved:
    """The answer and the intent frame for ``out``. ``tool_calls``: tools the turn called (claim rule R4). ``withheld``: lines of
    fetched text the quarantine withheld this turn; ``unavailable``: a source the turn needed was not reachable (they give the
    closed ``instructions_ignored`` and ``source_unavailable`` notices). ``known``: the scout's company names, vouched for a text
    argument of a step. ``scout``: handed to ``grade`` unchanged. The last three arguments of ``validate_intent`` are
    ``client_actions``, ``action_requested`` and ``visitor_texts``. What it builds always fits the projector (:func:`fit`).
    NOT yet screened: BE2 must run every block through :func:`screen_block` and the answer through :func:`finish_screen` before it is
    projected, or a name the model or a page wrote reaches the wire."""
    proposed, shape = _proposed(out)
    graded = grade(proposed, table, scout) if proposed else []
    if len(graded) != len(proposed):
        raise ValueError("grade changed the number of claims")
    blocks, used = _blocks(graded, shape, {s["id"] for s in table.wire_sources()}, tool_calls)
    suggestions = _next_steps(out, blocks, used)
    rows = _source_rows(table, {i for b in blocks for c in b["claims"] for i in c["source_ids"]})
    answer = fit({"blocks": blocks, "suggestions": suggestions, "sources": rows,
                  "notices": _notices(rows, out.draft, withheld, unavailable), "lang": out.lang})
    intent = actions.validate_intent(out, client_actions, action_requested=action_requested, visitor_texts=visitor_texts, known=known)
    return Resolved(answer, intent)


async def resolve_pooled(pool: Executor, out: ChatAnswerOut, table: SourceTable, **kwargs: Any) -> Resolved:
    """``resolve`` on the plane's own pool: the ONE way the turn calls it. Never ``asyncio.to_thread`` (the default executor)."""
    return await asyncio.get_running_loop().run_in_executor(pool, functools.partial(resolve, out, table, **kwargs))


def partial_answer(table: SourceTable, lang: str = "en") -> dict[str, Any]:
    """The deterministic answer of a turn that ran out of budget or time: one authored lead-in, no claims, and the sources the turn
    read, none of them cited, shrunk by :func:`fit` like every other answer. No model, no extra spend. NOT yet screened: BE2 must run
    it through :func:`finish_screen` (its block is authored) before it is projected, or a name in a page's title reaches the wire."""
    rows = [_plain_slots({**s, "cited": False, "url": s["url"] if s["url"].startswith("https://") and len(s["url"]) <= SOURCE_STR_MAX
                          else ""}) for s in table.wire_sources()]
    return fit({"blocks": [{"text": PARTIAL_LEAD_IN, "claims": []}], "suggestions": [], "sources": rows[:MAX_SOURCES],
                "notices": [], "lang": lang if lang in ("sv", "en") else "en", "partial": True})


def screen_block(block: dict[str, Any], *, known: Iterable[str] = (), supply: str | chatnet.Supply = "", base_allow: frozenset[str] = frozenset(),
                 authored: Iterable[str] = ()) -> dict[str, Any]:
    """One answer block through the output net. A name or a contact anywhere in it leaves the whole block out; a sentence the money
    or provider rules drop is removed from its claim; a claim with nothing left goes; a quote the net changes goes. A block with no
    claims is authored and passes."""
    if not block["claims"]:
        return block
    rules = {"known": list(known), "supply": chatnet.supply_of(supply) if isinstance(supply, str) else supply,
             "base_allow": base_allow, "authored": list(authored)}
    if not chatnet.public_chat_text(block["text"], **rules):
        return left_out_block()
    claims = []
    for claim in block["claims"]:
        text = chatnet.public_chat_text(claim["text"], **rules)
        if not text:
            continue
        kept = {**claim, "text": text}
        if claim.get("quote") and chatnet.public_chat_text(claim["quote"], **rules) != claim["quote"]:
            kept.pop("quote")
        claims.append(kept)
    return _derive(claims) if claims else left_out_block()


def screen_suggestions(suggestions: Sequence[str], **rules: Any) -> list[str]:
    """Suggestions through the same net, which drops any that name a person or say Phiuto's cost."""
    return [s for s in suggestions if chatnet.public_chat_text(s, **rules) == s]


def finish_screen(answer: dict[str, Any], blocks: Sequence[dict[str, Any]], **rules: Any) -> dict[str, Any]:
    """``answer`` with ``blocks`` (each already through :func:`screen_block`, one pool call apiece) and everything else the net owes it:
    the suggestions, the two slots a PAGE writes in a source row (``title``, ``publisher``: a name there is withheld to ""), and ``cited``
    recomputed from the claims that are left (spec R6: cited iff a final claim names the id). BE2 calls it last."""
    cited = {i for block in blocks for claim in block["claims"] for i in claim["source_ids"]}
    rows = []
    for row in answer["sources"]:
        kept = {**row, "cited": row["id"] in cited}
        for key in ("title", "publisher"):
            if kept[key] and chatnet.public_chat_text(kept[key], **rules) != kept[key]:
                kept[key] = ""
        rows.append(kept)
    return {**answer, "blocks": list(blocks), "suggestions": screen_suggestions(answer["suggestions"], **rules), "sources": rows}
