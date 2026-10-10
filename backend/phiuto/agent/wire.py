"""The chat's wire contract, in one pure module: the request body, the frames, and the allow-list every stored event passes
again on its way out (backend spec section 3).

``parse_chat_body`` validates the shape and the caps of the POST body; ``hygiene`` then masks what must not reach a model (step 4
of the turn). Every failure is a ``ChatRefused`` with a fixed sentence from ``CHAT_VOCAB`` that never echoes input: ``chat_body``
comes only from here, ``chat_history`` for the history's shape and caps. Unknown top-level keys are a 400, so a client typo is
visible; ``actions`` ids the server does not know are dropped silently, so a newer client does not break.

``project_frame`` is the defence in depth of the event stream: events are stored already serialised, and are rebuilt key by key
from the allow-list at read time, so a raw ``debug`` event, an extra key or a source field nobody listed never leaves.
Pure, no clock; the one read is ``actions.load_table()`` (the action table, a packaged data file read once and cached), which
``project_frame`` uses to check a step's tier.

Compatibility rule (the site and the engine deploy separately, so a stale tab meets a newer server and the reverse): a release never
removes a body key or a frame field and never changes one's meaning; it may ADD a body key (an older server refuses it with
``chat_body``, so a new client sends it only after the server ships) or a frame kind (a client skips a kind it does not know). A
change that breaks this bumps ``WIRE_VERSION`` and the golden fixture of the parity task (X1) in the same sitting."""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from ..knowledge.claims import STATUSES
from ..knowledge.limits import STEP_LABELS, TOOL_NAMES
from ..knowledge.sources import ACCESSES, CLASSES, NOTICES
from ..knowledge.sources import TIERS as SOURCE_TIERS
from . import actions
from .hygiene import strip_text
from .vocab import CHAT_VOCAB, ChatRefused

WIRE_VERSION = 1                     # bumped only by a change an older client or server cannot read; see the compatibility rule below
MESSAGE_MAX = 2_000
HISTORY_ITEMS_MAX = 8
HISTORY_ITEM_MAX = 3_000
HISTORY_TOTAL_MAX = 12_000
SCREEN_BYTES_MAX = 4_096
SCREEN_STR_MAX = 40
ACTIONS_MAX = 64
SCOUT_MAX = 32                       # a share token's length: ``control``'s public-token shape, 32 lowercase hex (the X2 plan reads it)
FRAME_BYTES_MAX = 24 * 1024          # one stored event, at most
# The bounds of the answer frame, defined ONCE: ``answer.resolve`` imports them, so what it builds is what the projector accepts.
ANSWER_BLOCKS_MAX, ANSWER_CLAIMS_MAX, ANSWER_SOURCES_MAX = 8, 24, 12
ANSWER_CHARS_MAX = 8_000          # characters of block text, the spaces that join claims included
SOURCE_STR_MAX = 600              # the longest string of a source row, its https address included (``resolve`` blanks a longer one)
SOURCE_ID_MAX = 64                # the longest source id, in a row and in a claim: what ``knowledge.sources`` accepts (a test pins both)
BODY_KEYS = frozenset({"message", "turn_id", "history", "screen", "actions", "lang", "scout", "depth"})
_TURN_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
_ACTION_ID = re.compile(r"[a-z0-9_.]{1,48}")
_HEX32 = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?![0-9A-Fa-f])")
_SCOUT = re.compile(rf"[a-f0-9]{{{SCOUT_MAX}}}")      # a share token: ``control``'s public-token shape, read with fullmatch
# ``knowledge.sources``' date shape (a day, an optional time); a test pins that the two keep and refuse the same values
_DATE = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])(?:T[0-9:.+Z-]{1,20})?")

# The frontend's DIGEST_SHAPE (its check script compares the two). For ``route`` the tuple lists the allowed VALUES of one
# scalar; for every other slice it lists the allowed KEYS, and the values are scalars only.
SCREEN_KEYS: dict[str, tuple[str, ...]] = {
    "route": ("entry", "run", "other"),
    "entry": ("step", "website_filled", "readback", "blocked"),
    "run": ("phase", "stage", "leads_total", "retrying"),
    "board": ("view", "shown", "total", "fit80", "timing", "phone", "disposition", "has_search", "paused", "selected_lead"),
    "sources": ("lane", "outcome", "has_filter_text"),
    "ui": ("drawer_open", "nav_open"),
}

PHASES = ("checking", "working", "writing")
END_STATUSES = frozenset({"done", "stopped", "refused", "limit", "failed"})
IN_TASK_REFUSALS = ("chat_off_topic", "chat_person", "chat_flagged", "chat_failed")
# ``STATUSES`` (claim statuses) and ``NOTICES`` are the knowledge core's own tuples, imported above, never a second copy.
TIERS = ("T0", "T1", "T2", "T3")
SOURCE_CLASSES = ("", *CLASSES)       # "": a page off the registry has no evidence class (``knowledge.sources``)
SOURCE_STR_KEYS = ("id", "host", "url", "title", "publisher", "tier", "cls", "access", "fetched_at", "published")
_TEXT_MAX = ANSWER_CHARS_MAX


@dataclass(frozen=True)
class ChatRequest:
    """What the visitor sent. ``repr`` shows no text, no history, no digest, no handle and no share token: a log line, an f-string or a
    traceback that formats the request must not leak them (backend spec section 4: never logged)."""
    message: str = field(repr=False)
    turn_id: str | None = field(default=None, repr=False)
    history: tuple[dict[str, str], ...] = field(default=(), repr=False)
    screen: dict[str, Any] = field(default_factory=dict, repr=False)
    actions: tuple[str, ...] = ()
    lang: str = ""
    scout: str | None = field(default=None, repr=False)
    depth: str | None = None


def _history(raw: Any) -> tuple[dict[str, str], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or len(raw) > HISTORY_ITEMS_MAX:
        raise ChatRefused("chat_history")
    items: list[dict[str, str]] = []
    total = 0
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"role", "text"} or item["role"] not in ("user", "assistant") \
                or not isinstance(item["text"], str):
            raise ChatRefused("chat_history")
        text = strip_text(item["text"])
        total += len(text)
        if not text or len(text) > HISTORY_ITEM_MAX or total > HISTORY_TOTAL_MAX:
            raise ChatRefused("chat_history")
        items.append({"role": item["role"], "text": text})
    return tuple(items)


def _scalar(value: Any) -> bool | int | str | None:
    """A digest value the server keeps: a bool, an int, or a short clean string with no token shape, no ``#``, ``?`` or ``://``."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if -10 ** 9 <= value <= 10 ** 9 else None
    if isinstance(value, str):
        text = strip_text(value)
        if not text or len(text) > SCREEN_STR_MAX or _HEX32.search(text) or any(m in text for m in ("#", "?", "://")):
            return None
        return text
    return None


def clean_screen(raw: Any) -> dict[str, Any]:
    """The digest as the server reads it: only the slices and keys of ``SCREEN_KEYS``, scalar values only. Anything else is
    dropped silently; an oversized or non-object digest is a ``chat_body``."""
    if not isinstance(raw, dict):
        raise ChatRefused("chat_body")
    try:
        too_big = frame_size(raw) > SCREEN_BYTES_MAX
    except (RecursionError, TypeError, ValueError):              # nesting beyond the encoder's depth
        too_big = True
    if too_big:
        raise ChatRefused("chat_body")
    out: dict[str, Any] = {}
    route = raw.get("route")
    if isinstance(route, str) and route in SCREEN_KEYS["route"]:
        out["route"] = route
    for slice_name, keys in SCREEN_KEYS.items():
        if slice_name == "route" or not isinstance(raw.get(slice_name), dict):
            continue
        kept = {k: v for k in keys if (v := _scalar(raw[slice_name].get(k))) is not None}
        if kept:
            out[slice_name] = kept
    return out


def _need(ok: bool) -> None:
    """The one refusal of a body that cannot be read: ``chat_body``, never the input."""
    if not ok:
        raise ChatRefused("chat_body")


def _message(body: dict[str, Any]) -> str:
    _need(isinstance(body.get("message"), str))
    message = strip_text(body["message"])
    _need(1 <= len(message) <= MESSAGE_MAX)                  # the cap is read after cleaning
    return message


def _turn_id(body: dict[str, Any]) -> str | None:
    turn_id = body.get("turn_id")
    _need(turn_id is None or (isinstance(turn_id, str) and bool(_TURN_ID.fullmatch(turn_id))))
    return turn_id


def _action_ids(body: dict[str, Any]) -> tuple[str, ...]:
    ids = body.get("actions", [])
    _need(isinstance(ids, list) and len(ids) <= ACTIONS_MAX and all(isinstance(i, str) for i in ids))
    return tuple(dict.fromkeys(i for i in ids if _ACTION_ID.fullmatch(i) and i in actions.ACTION_IDS))


def _hints(body: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """``lang``, ``scout`` and ``depth``: the three optional scalars."""
    lang, scout, depth = body.get("lang", ""), body.get("scout"), body.get("depth")
    _need(lang in ("", "sv", "en"))
    _need(scout in (None, "") or (isinstance(scout, str) and bool(_SCOUT.fullmatch(scout))))
    _need(depth in (None, "deep"))
    return lang, scout or None, depth


def parse_chat_body(body: Any) -> ChatRequest:
    """The POST body as a ``ChatRequest``, or ``ChatRefused`` (``chat_body`` or ``chat_history``). Nothing is echoed."""
    _need(isinstance(body, dict) and BODY_KEYS >= set(body))
    message, turn_id, ids, (lang, scout, depth) = _message(body), _turn_id(body), _action_ids(body), _hints(body)
    history = _history(body.get("history"))
    screen = clean_screen(body["screen"]) if "screen" in body else {}
    return ChatRequest(message, turn_id, history, screen, ids, lang, scout, depth)


# -- frames: what the serializer stores, one dict per event (the ledger adds ``seq``) --------------------------------------

def status_frame(phase: str) -> dict[str, Any]:
    return {"kind": "status", "phase": phase}


def step_frame(tool: str, label: str, ok: bool) -> dict[str, Any]:
    return {"kind": "step", "tool": tool, "label": label, "ok": ok}


def answer_frame(answer: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "answer", **answer}


def intent_frame(mode: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {"kind": "intent", "mode": mode, "steps": steps}


def refusal_frame(code: str) -> dict[str, Any]:
    return {"kind": "refusal", "code": code, "detail": CHAT_VOCAB[code]}


def limit_frame(left_today: int, retry_after_s: int | None = None) -> dict[str, Any]:
    frame: dict[str, Any] = {"kind": "limit", "left_today": left_today}
    if retry_after_s is not None:
        frame["retry_after_s"] = retry_after_s
    return frame


# -- the allow-list, kind by kind -------------------------------------------------------------------------------------------

def frame_size(frame: Any, *, compact: bool = False) -> int:
    """Bytes of ``frame`` as JSON text (``compact``: no spaces, the way a model writes ``args_json``). A lone surrogate counts
    three bytes instead of raising; a NaN or an infinity is not JSON and raises ``ValueError`` (every caller refuses it)."""
    text = json.dumps(frame, ensure_ascii=False, allow_nan=False, separators=(",", ":") if compact else None)
    return len(text.encode("utf-8", "surrogatepass"))


def _str(value: Any, limit: int = _TEXT_MAX) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("not a short string")
    return value


def _int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("not a count")
    return value


def _bool(value: Any) -> bool:
    """A real boolean: ``"false"`` would read as true and ``[]`` as false, so neither is one."""
    if not isinstance(value, bool):
        raise ValueError("not a boolean")
    return value


def _url(value: Any) -> str:
    """"" or a plain https address: ASCII, printable, no space (``knowledge.sources``' rule; a test pins that the two agree)."""
    text = _str(value, SOURCE_STR_MAX)
    if text and not (text.startswith("https://") and text.isascii() and text.isprintable() and " " not in text):
        raise ValueError("not a plain https address")
    return text


def _date(value: Any) -> str:
    """"" or an ISO day with an optional time, the shape ``knowledge.sources`` writes."""
    text = _str(value, SOURCE_STR_MAX)
    if text and not _DATE.fullmatch(text):
        raise ValueError("not a date")
    return text


def _in(value: Any, closed: Collection[str]) -> str:
    if value not in closed:
        raise ValueError("outside the closed list")
    return value


def _items(value: Any, cap: int) -> list[Any]:
    """The first ``cap`` items of a list or tuple. Anything else (a string would split into characters) is not a list."""
    if not isinstance(value, (list, tuple)):
        raise ValueError("not a list")
    return list(value[:cap])


def _claim(raw: dict[str, Any]) -> dict[str, Any]:
    claim = {"text": _str(raw["text"]), "status": _in(raw["status"], STATUSES),
             "source_ids": [_str(i, SOURCE_ID_MAX) for i in _items(raw["source_ids"], 12)]}
    if isinstance(raw.get("quote"), str) and raw["quote"]:
        claim["quote"] = _str(raw["quote"], 400)
    return claim


def _source(raw: dict[str, Any]) -> dict[str, Any]:
    """One ``sources[]`` row in the order of ``SOURCE_STR_KEYS``: the closed fields from the knowledge core's own lists, a link that
    is a plain https address, dates in the ISO shape, and real booleans. Free text is only the host, the title and the publisher."""
    return {"id": _str(raw["id"], SOURCE_ID_MAX), "host": _str(raw["host"], SOURCE_STR_MAX), "url": _url(raw["url"]),
            "title": _str(raw["title"], SOURCE_STR_MAX), "publisher": _str(raw["publisher"], SOURCE_STR_MAX),
            "tier": _in(raw["tier"], SOURCE_TIERS), "cls": _in(raw["cls"], SOURCE_CLASSES), "access": _in(raw["access"], ACCESSES),
            "fetched_at": _date(raw["fetched_at"]), "published": _date(raw["published"]),
            "stale": _bool(raw["stale"]), "cited": _bool(raw["cited"])}


def _answer(event: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "blocks": [{"text": _str(b["text"]), "claims": [_claim(c) for c in _items(b["claims"], 24)]}
                   for b in _items(event["blocks"], 8)],
        "suggestions": [_str(s, 300) for s in _items(event["suggestions"], 8)],
        "sources": [_source(s) for s in _items(event["sources"], 12)],
        "notices": [_in(n, NOTICES) for n in _items(event["notices"], 8)],
        "lang": _in(event["lang"], ("sv", "en"))}
    if event.get("partial") is True:
        out["partial"] = True
    return out


def _intent(event: dict[str, Any]) -> dict[str, Any]:
    steps = []
    for step in _items(event["steps"], 8):
        args = step["args"]
        if not isinstance(args, dict) or frame_size(args, compact=True) > actions.ARGS_JSON_MAX:
            raise ValueError("args")
        action_id = _in(step["action_id"], actions.ACTION_IDS)                       # the closed table, not a short string
        tier = _in(step["tier"], (actions.load_table()[action_id]["tier"],))        # and the tier the table gives that id
        steps.append({"action_id": action_id, "args": args, "tier": tier})
    return {"mode": _in(event["mode"], ("guide", "act")), "steps": steps}


def _step(event: dict[str, Any]) -> dict[str, Any]:
    tool = _in(event["tool"], TOOL_NAMES)                                           # the closed tool list of the knowledge core
    return {"tool": tool, "label": _in(event["label"], (STEP_LABELS[tool],)), "ok": _bool(event["ok"])}  # and that tool's own sentence


_PROJECTORS = {
    "status": lambda e: {"phase": _in(e["phase"], PHASES)},
    "step": _step,
    "answer": _answer,
    "intent": _intent,
    "refusal": lambda e: {"code": _in(e["code"], IN_TASK_REFUSALS), "detail": CHAT_VOCAB[e["code"]]},
    "limit": lambda e: {"left_today": _int(e["left_today"]),
                        **({"retry_after_s": _int(e["retry_after_s"])} if "retry_after_s" in e else {})},
}


def project_frame(event: Any) -> dict[str, Any] | None:
    """The event as the visitor may read it, rebuilt key by key from the allow-list, or ``None`` (the stream skips it): an
    unknown kind, a malformed event, a value outside its closed list, or one over ``FRAME_BYTES_MAX``. A refusal's sentence is
    always the vocabulary's, never the event's own."""
    if not isinstance(event, dict) or isinstance(event.get("seq"), bool) or not isinstance(event.get("seq"), int) \
            or event["seq"] < 1:
        return None
    kind = event.get("kind")
    projector = _PROJECTORS.get(kind) if isinstance(kind, str) else None
    if projector is None:
        return None
    try:
        shown = {"seq": event["seq"], "kind": event["kind"], **projector(event)}
        return shown if frame_size(shown) <= FRAME_BYTES_MAX else None           # a NaN is a ValueError here too
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
