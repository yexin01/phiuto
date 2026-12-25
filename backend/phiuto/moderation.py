"""``moderation`` — a free content net over what a PUBLIC scout shows (OpenAI Moderation, ``omni-moderation-latest``).

A public scout needs no login: anyone can point it at any website, and the scout writes about that site
in Phiuto's layout — the seller understanding and the playbook, the compiled goal, each lead's reasons, study
themes, the approach brief — on a page with a share link. A hostile visitor can aim it at a site written to make
those texts abusive. This module asks OpenAI's moderation model about exactly those texts and **withholds a
flagged string whole** (``""``, the same whole-string rule as progress Ruling 20). It never deletes a run, never
blocks or revokes the share link (the link is the visitor's only handle on their own result), and never rewrites
text.

Source and terms, read from the live pages on 2026-09-29 (``extras/moderation-report.md`` has the log):

* ``POST https://api.openai.com/v1/moderations`` ``{"model", "input": [str, ...]}`` → ``{"id", "model",
  "results": [{"flagged", "categories", "category_scores", "category_applied_input_types"}, ...]}``, one
  result per input, in order (API reference, ``/api/reference/resources/moderations/methods/create``).
* **Price: free.** The pricing page lists ``Moderation | omni-moderation-latest | Free``; the guide says "The
  moderation endpoint is free to use"; the model page calls moderation models "free models". Nothing here
  touches the run's meter.
* **Input limits: none published for text.** Neither the guide, the API reference nor the model page states
  a maximum array length or string length (the one size stated is 20 MB per *image*). What IS published are
  the per-tier rate limits on the model page — as low as **10,000 tokens per minute** (free tier and Tier 1).
  The caps below are therefore OUR choices, sized so one request stays well inside one Tier-1 minute even
  for text at about one token per character (CJK): 16 inputs and 8,000 characters a request, texts cut into
  2,000-character windows with a 200-character overlap. A first live run must confirm a 16-input batch.
* **Retention** ("Your data" guide): ``/v1/moderations`` — data used for training: No; abuse-monitoring
  retention: None; application-state retention: None; Zero-Data-Retention eligible.
* The guide: "Treat moderation scores as signals for your application's policy, not as an automatic
  blocking decision." Hence the proportionate action — hold one string back on a public page — and the
  API's own ``flagged`` decision is used rather than thresholds of ours over ``category_scores``.

The request/response shapes were verified against those live documentation pages and the installed
``openai`` SDK (2.54.0); the endpoint itself was **not** called while this was built (it needs a key).

Fail OPEN by default; a public scout runs it fail CLOSED (``ModerationRun(fail_closed=True)``, security plan D11: the
texts a check could not answer for are withheld like a flagged one). Unavailable, timeout, rate limit, error, a response
in the wrong shape, a spent cap: in the open posture the texts not checked are shown unmoderated, ``Verdict.available`` is False, the reason is logged by exception TYPE
(a provider message can quote the input), and :meth:`ModerationRun.meta` carries the flag for the operator.
A flag already learnt before a failure is still honoured. A run that has just met a rate limit, a timeout,
an unreachable endpoint or three failures in a row PAUSES (a cool-down, reason ``breaker``) instead of paying
the whole deadline again for every lead. The SDK's own retry is off: it would sleep on ``Retry-After`` past
the deadline and report a rate limit as a timeout; this module retries a dropped connection or a 5xx itself.

Two texts are never asked about, because the classifier would be sent something other than what a browser
shows. A text containing a bidirectional override or isolate (U+202A-U+202E, U+2066-U+2069) is flagged
locally (category ``bidi-control``, never sent): engine-written B2B copy has no use for one, and the logical
order the classifier would read is not the order a reader sees. A text longer than the windows cover
(``COVERAGE_CHARS``) is reported unchecked, not passed, unless one of its windows flags.

Propagation. A classifier answers about the text it is sent, and a long benign sentence can dilute one abusive
word below its line: a check of a piece is not a check of every text built from it. ``compile_goal`` builds
``goal.statement`` (the first paragraph of the HTML export every visitor can download) from the goal's places, its
first persona's function and the seller's name, and wraps the places, sectors and disqualifiers in criterion
sentences. So a text the classifier flags on its own that is a COMPONENT (3 to 200 characters once normalised: a
name, a place, a role) also withholds, whole, every other checked text that contains it as a whole word (casefolded:
``kill`` is in "Kill switch", not in "skills"). A run remembers up to 256 such components, so the model written first
and the goal written second agree in either order, and a snapshot's synchronous ``withhold_run`` applies them with no
request; the stateless :func:`withhold_flagged` reads them off the strings it is given. A text withheld for a bidi
control is never a component (its plain twin is not withheld with it), and a flagged paragraph over 200 characters
withholds only itself.

Personal data: this module reads no source and asks nothing about a person. What it sends is text the
engine wrote for the public page to the provider the run already uses. In visitor mode a lead's own texts and
its approach draft have been through the name net at their source (``scrub_lead`` / ``_scrub_approach``,
Rulings 47 and 62); the seller understanding, the goal, the playbook and study themes have not (no name
filter runs over what a model derived from the visitor's own site), so a name that site mentions can reach the
same receiver the run's own model calls already reach, which retains nothing. What leaves this module is the
caller's own strings or ``""``, category names from a fixed-shape vocabulary, counts, structural paths and
hashes — never input text, never a provider message, never an unknown response field. It is not a source: it
writes no provenance rows.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import islice
from typing import Any
from urllib.parse import urlsplit

from .llm import PROVIDER_HEALTH, BudgetExceeded, LLMFatal

log = logging.getLogger("phiuto.moderation")

MODEL = "omni-moderation-latest"
# Where a moderation request may go: the official endpoint (hosting.OPENAI_BASE_URL). A client pointed
# anywhere else is refused before anything is sent.
MODERATION_HOSTS = frozenset({"api.openai.com"})
# The categories the live guide lists for omni-moderation-latest. Unknown names of the same shape are kept
# (the provider adds categories); anything else a response carries as a key is dropped.
KNOWN_CATEGORIES = ("harassment", "harassment/threatening", "hate", "hate/threatening", "illicit",
                    "illicit/violent", "self-harm", "self-harm/intent", "self-harm/instructions", "sexual",
                    "sexual/minors", "violence", "violence/graphic")
# A category this module gives itself (never the provider's): a text withheld without being asked about.
LOCAL_CATEGORIES = ("bidi-control",)

# ── caps (our choices: the docs publish no text input limit — see the module docstring) ──
MAX_ITEMS_PER_REQUEST = 16
MAX_CHARS_PER_REQUEST = 8_000          # ≤ 8,000 tokens even at ~1 token/char: under a 10,000-TPM minute
WINDOW_CHARS = 2_000                   # a long text is classified in windows, so one line cannot hide in bulk
OVERLAP_CHARS = 200                    # …that overlap, so a phrase cut at a boundary is still seen whole
MAX_WINDOWS_PER_TEXT = 8               # a longer text is "unchecked" unless a window flags
# what the windows cover: 2,000 + 7 x 1,800 = 14,600 characters (NOT 8 x 2,000: the overlap is read twice)
COVERAGE_CHARS = WINDOW_CHARS + (MAX_WINDOWS_PER_TEXT - 1) * (WINDOW_CHARS - OVERLAP_CHARS)
MAX_TEXTS_PER_CHECK = 400              # distinct new texts one STATELESS check sends; the rest is unchecked
MAX_REQUESTS_PER_CHECK = 8             # …and requests; a ModerationRun is bounded by the run's budget instead
MAX_TEXTS_PER_RUN_CHECK = 2_000        # distinct new texts one check of a run sends (the run's budget is the limit)
MAX_REQUESTS_PER_RUN = 80              # one per assessed company (~4 x n_leads) + understanding + final pass
MAX_CHARS_PER_RUN = 100_000            # ≈25,000 tokens of English at ~4 chars a token (an estimate), spread
                                       # over a run of minutes; past it the rest is shown unmoderated, flagged
REQUEST_TIMEOUT_S = 10.0
CHECK_TIMEOUT_S = 30.0                 # one check, every batch, retries included. A check of a RUN gets this per
                                       # MAX_REQUESTS_PER_CHECK batches, so a large final pass is not cut short
MAX_RETRIES = 1                        # this module's own retry: a dropped connection or a 5xx, never a 429
RETRY_PAUSE_S = 0.25
MAX_RESPONSE_BYTES = 262_144           # a result is ~1.5 KB; 16 of them are ~25 KB
MAX_STRINGS_PER_COLLECT = 1_000        # what ``collect`` returns by default (a bounded view)
MAX_STRINGS_PER_RUN_CHECK = 4_000      # what ``ModerationRun.check_run`` reads; the rest is counted unchecked
_MAX_RAW_CHARS = 100_000               # raw characters read from one text (a hostile padding guard)
_RAW_SLICE = 2_048                     # NFKC runs slice by slice: U+FDFA alone becomes 18 characters
_MAX_INPUT_TEXTS = 20_000              # an arbitrary iterable of texts is read up to here, then refused
_PATHS_REPORTED = 200                  # structural paths a collection remembers as "shape not expected"
# Propagation (module docstring): a flagged COMPONENT (a name, a place, a role: 3 to 200 characters once
# normalised) is looked for, as a whole word, inside every other checked text. At most this many are kept, in the
# order they were learnt: 256 x the 4,000 strings of a snapshot is about a million substring searches at worst.
_PROPAGATE_MIN_CHARS = 3
_PROPAGATE_MAX_CHARS = 200
_PROPAGATE_MAX_FORMS = 256

# The breaker: how long a run stops asking after it meets each kind of failure. A rate limit is the provider's
# tokens-per-minute window; three failures in a row is a setup problem (a key, a batch size), not a blip.
_COOLDOWN_S = {"rate_limited": 60.0, "timeout": 30.0, "unreachable": 30.0, "error": 60.0, "bad_shape": 60.0,
               "auth": 600.0}
_STRIKES = 3

# ── the policy: which run fields are checked (dotted paths into ``store.get_run(run_id)``; ``*`` = every
#    list item or every dict value). What is checked is the text a MODEL wrote — from the visitor's own site or
#    about a company — that the public page renders. The LEADS' company names, evidence quotes, page titles of
#    companies and URLs are NOT checked: they are the companies' own words and are shown as such. What the visitor's
#    site says about ITS market and ITS competitors is checked (places, seller country, competitor names): a hostile
#    site chooses those words, and the headline and the "Competitors named" frame print them.
#    ``approach.opener`` is not checked because publicview drops it from every public response (Ruling 21).
POLICY: dict[str, tuple[str, ...]] = {
    # what the scout read from the VISITOR-SUPPLIED site: the seller model (stored as run["model"]), the goal and
    # the plan that compile_goal / build_plan copy from it (criteria text embeds the attributes, disqualifiers
    # and sectors; the persona is the buying group; seed queries embed sectors and category), and the playbook
    # (run["strategy"]: the summary, the segments with their "not for" lines, and the 30/60/90 actions the page
    # shows under "Worked out from your site")
    #   The sentence compile_goal builds from the goal's places, its first persona's function and the seller's name
    #   (``goal.statement``) is the first paragraph of the HTML export every visitor can download, so it is a text of
    #   its own and its components are checked too (``model.seller_name``: a hostile site chooses it, and it reaches
    #   that paragraph twice). A component the classifier flags on its own also withholds every checked text that
    #   contains it (see "Propagation" in the module docstring): a long benign sentence can dilute one abusive word.
    "understanding": ("model.offer.value", "model.category.value", "model.seller_name", "model.value_props.*.claim",
                      "model.value_props.*.proof", "model.qualifying_attributes.*.value",
                      "model.disqualifiers.*.value", "model.timing_signals.*.value", "model.icp.sectors.*",
                      "model.icp.company_types.*", "model.competitors.*.name", "model.competitors.*.angle",
                      # the places the headline "You sell {offer} to {sectors} in {places}" reads (goal first, then
                      # the model's), and the seller's own country, which becomes the goal's place when the site
                      # states none (strategy.market's "home" rule) and is served in the model
                      "model.icp.geographies.*", "model.seller_country", "goal.geographies.*", "goal.competitors.*",
                      "goal.criteria.*.text", "goal.persona.*.function", "goal.persona.*.titles.*",
                      "goal.statement", "plan.seed_queries.*",
                      "strategy.summary", "strategy.segments.*.name", "strategy.segments.*.rationale",
                      "strategy.segments.*.disqualifiers.*.text", "strategy.plan_30_60_90.*.action"),
    # what each lead's page says about why: the criteria as the dossier renders them (text is a verbatim copy of
    # the goal's, so it is answered from the cache; reason is model-written), the competitor reading, and the
    # model-written why / why_not sentences (the export carries them; the dossier itself does not)
    "why": ("result.leads.*.criteria.*.text", "result.leads.*.criteria.*.reason",
            "result.leads.*.competitor_view.*.competitor", "result.leads.*.competitor_view.*.basis",
            "result.leads.*.competitor_view.*.angle",
            "result.leads.*.why.*", "result.leads.*.why_not.*",
            # what the scout says each dated signal is (a sentence the model wrote from a stranger's page, shown on the
            # lead and in the export): security plan mod-01
            "result.leads.*.signals.*.summary"),
    # study themes and the posts they point at (progress Ruling 9; the B5 shape: themes are {theme, posts})
    #   (top[].title is a post title, link text: Reddit and HN titles are strangers' words; a LinkedIn result's is a
    #   company page title, a name, and is sent like the rest)
    "studies": ("result.studies.*.themes.*.theme", "result.studies.*.top.*.title"),
    # the company-level approach brief (Approach, minus the opener)
    "approach": ("result.leads.*.approach.channel", "result.leads.*.approach.angle",
                 "result.leads.*.approach.facts_to_mention.*", "result.leads.*.approach.avoid.*",
                 "result.leads.*.approach.success_factors.*", "result.leads.*.approach.risk_factors.*"),
}
CHECKED_PATHS: tuple[str, ...] = tuple(p for group in POLICY.values() for p in group)

# Why a check did not cover every text. "ok" and "empty" are complete; every other reason fails open.
REASONS = ("ok", "empty", "no_client", "host_refused", "capped", "timeout", "rate_limited", "unreachable",
           "error", "bad_shape", "bad_input", "breaker", "auth")

_CATEGORY = re.compile(r"[a-z][a-z-]{0,30}(?:/[a-z][a-z-]{0,30})?")
_DICT_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
_TOKEN = re.compile(r"\S+")
# A bidirectional override, embedding or isolate reorders what a reader sees.
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
# Cyrillic and Greek letters that render like Latin ones. Folded inside a token that mixes them with Latin
# letters, and in a token made only of them when the text is mostly Latin or has no other Cyrillic/Greek letter
# in it — so real Russian or Greek stays as is.
_CONFUSABLE = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "ԁ": "d", "һ": "h", "ӏ": "l", "ԛ": "q", "ԝ": "w", "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M",
    "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "У": "Y", "І": "I", "Ј": "J", "Ѕ": "S",
    "α": "a", "ο": "o", "ρ": "p", "ν": "v", "ι": "i", "κ": "k", "υ": "u", "Α": "A", "Β": "B", "Ε": "E",
    "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y",
    "Χ": "X",
})
_CONFUSABLE_CHARS = frozenset(chr(c) for c in _CONFUSABLE)
# Latin small capitals (NFKC leaves them): 'ʜᴀᴛᴇ' reads 'hate'.
_SMALLCAPS = str.maketrans("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ", "abcdefghijklmnoprstuvwyz")
_INVISIBLE = frozenset({"Cf", "Cc", "Cs", "Co"})       # format (zero-width, bidi), control, surrogate, private
# Default-ignorable and overlay code points outside Cf that are drawn as nothing (or over a letter): the combining
# grapheme joiner, the Hangul fillers, Khmer inherent vowels, Mongolian variation selectors, variation selectors,
# and the combining overlays U+0334-U+0338 ('h̶a̶t̶e̶').
_IGNORABLE = frozenset([0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFFA0, *range(0x0334, 0x0339),
                        *range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)])
_BRAILLE_BLANK = "\u2800"                                   # drawn as a space


@dataclass(frozen=True)
class Verdict:
    """What one check learnt. ``flagged_indexes`` / ``unchecked_indexes`` are positions in the list that was
    checked; ``flagged_digests`` are SHA-256 prefixes of the normalised flagged texts, which is how
    :func:`withhold_flagged` matches by content (never text). ``available`` is True only when every
    non-empty text got an answer."""

    flagged: bool = False
    categories: list[str] = field(default_factory=list)
    flagged_indexes: list[int] = field(default_factory=list)
    available: bool = False
    reason: str = ""
    error: str = ""                     # an exception TYPE name, never its message
    checked: int = 0
    unchecked_indexes: list[int] = field(default_factory=list)
    requests: int = 0
    flagged_digests: frozenset[str] = field(default_factory=frozenset, repr=False, compare=False)

    def meta(self) -> dict[str, Any]:
        """Counts and flags only, for a log line or the run's operator record."""
        return {"available": self.available, "flagged": self.flagged, "categories": list(self.categories),
                "n_flagged": len(self.flagged_indexes), "n_checked": self.checked,
                "n_unchecked": len(self.unchecked_indexes), "requests": self.requests, "reason": self.reason,
                "error": self.error}


# ── normalising what is sent ─────────────────────────────────────────────────


def normalise(text: Any) -> str:
    """The form a text is classified — and matched — in: NFKC (fullwidth and compatibility forms fold),
    invisible characters removed (zero-width, bidi controls, BOM, controls, variation selectors, fillers,
    combining overlays; so ``h\\u200bate`` reads ``hate``), a Braille blank read as the space it shows, Latin
    small capitals and Latin-lookalike Cyrillic/Greek letters folded, combining marks on a Latin letter dropped,
    whitespace collapsed. Bounded: at most ``COVERAGE_CHARS + 1`` characters come out. Only the moderation input
    is normalised; the caller's text is never rewritten."""
    return _normalise(text)[0]


def _normalise(text: Any) -> tuple[str, bool]:
    """``(form, whole)``: ``whole`` is False when the text was cut (past ``COVERAGE_CHARS``, or past the raw
    scan cap) — what the windows can never cover."""
    if not isinstance(text, str) or not text:
        return "", True
    if text.isascii() and text.isprintable() and "  " not in text and text == text.strip() \
            and len(text) <= COVERAGE_CHARS:
        return text, True                       # the common case: nothing to fold, strip or collapse
    out: list[str] = []
    size = 0
    last = ""                                   # the last kept character that is not a space
    space = True                                # nothing kept yet, or the last kept one is a space
    whole = True
    for start in range(0, len(text), _RAW_SLICE):
        if start >= _MAX_RAW_CHARS or size > COVERAGE_CHARS:
            whole = False
            break
        piece = unicodedata.normalize("NFKC", text[start:start + _RAW_SLICE]).translate(_SMALLCAPS)
        for ch in piece:
            if ch.isspace() or ch == _BRAILLE_BLANK:
                if not space:
                    out.append(" ")
                    size += 1
                    space = True
                continue
            cat = unicodedata.category(ch)
            if cat in _INVISIBLE or ord(ch) in _IGNORABLE:
                continue
            if cat == "Mn" and last and last.isalpha() and last < "\u0250":
                continue                        # a combining mark on a Latin letter: read as the letter
            out.append(ch)
            size += 1
            last, space = ch, False
            if size > COVERAGE_CHARS:
                whole = False
                break
    if out and out[-1] == " ":
        out.pop()
    return _fold_confusables("".join(out)[:COVERAGE_CHARS + 1]), whole


def _fold_confusables(form: str) -> str:
    foreign = [ch for ch in form if "\u0370" <= ch <= "\u052f" and ch.isalpha()]         # Greek and Cyrillic
    if not any(ch in _CONFUSABLE_CHARS for ch in foreign):
        return form
    latin = sum(1 for ch in form if ch.isalpha() and ch < "\u0250")
    mostly_latin = latin > len(foreign)
    every_foreign_letter_is_a_lookalike = all(ch in _CONFUSABLE_CHARS for ch in foreign)
    return _TOKEN.sub(lambda m: _fold(m.group(0), mostly_latin or every_foreign_letter_is_a_lookalike), form)


def _fold(token: str, lookalikes_only_ok: bool) -> str:
    if not any(ch in _CONFUSABLE_CHARS for ch in token):
        return token
    has_latin = any(ch.isascii() and ch.isalpha() for ch in token)
    only_lookalikes = all(ch in _CONFUSABLE_CHARS for ch in token if ch.isalpha())
    return token.translate(_CONFUSABLE) if has_latin or (lookalikes_only_ok and only_lookalikes) else token


def _digest(form: str, bidi: bool = False) -> str:
    """Which text this is, without the text. A text withheld for a bidi control has its own key, so the plain
    text it would read as is not withheld with it."""
    return hashlib.sha256((("bidi\0" if bidi else "") + form).encode("utf-8", "surrogatepass")).hexdigest()[:32]


def _windows(form: str, size: int) -> tuple[list[str], bool]:
    """The windows a text is classified in, and whether they cover all of it."""
    if len(form) <= size:
        return [form], True
    overlap = min(OVERLAP_CHARS, size // 4)
    stride = size - overlap
    out: list[str] = []
    start = 0
    while len(out) < MAX_WINDOWS_PER_TEXT:
        out.append(form[start:start + size])
        if start + size >= len(form):
            return out, True
        start += stride
    return out, False


def _texts_of(texts: Any) -> list[Any] | None:
    """The texts of a check, as a list; ``None`` for what cannot be read as texts (a number, a mapping, bytes).
    A single string is one text; any other iterable is read, up to a bound."""
    if isinstance(texts, str):
        return [texts]
    if isinstance(texts, (list, tuple)):
        return list(texts)
    if isinstance(texts, (Mapping, bytes, bytearray)):
        return None
    try:
        items = list(islice(iter(texts), _MAX_INPUT_TEXTS + 1))
    except Exception:                                   # not iterable, or a generator that raised
        return None
    return items if len(items) <= _MAX_INPUT_TEXTS else None


# ── the provider client ──────────────────────────────────────────────────────


def _usable(client: Any) -> bool:
    moderations = getattr(client, "moderations", None)
    return callable(getattr(getattr(moderations, "with_raw_response", None), "create", None))


def client_for(llm: Any) -> Any | None:
    """The ``openai`` SDK client to moderate with, from the engine's LLM (or an SDK client itself); ``None``
    for the offline LLM, a test double, or anything without the moderation endpoint. ``OpenAILLM`` keeps
    its client private today — a public ``provider_client`` is requested in the integration note and is
    preferred when present."""
    for candidate in (llm, getattr(llm, "provider_client", None), getattr(llm, "_client", None)):
        if candidate is not None and _usable(candidate):
            return candidate
    return None


def _host_allowed(client: Any) -> bool:
    try:
        host = urlsplit(str(getattr(client, "base_url", "") or "")).hostname or ""
    except ValueError:
        return False
    return host in MODERATION_HOSTS


class ResponseShapeError(Exception):
    """The moderation response was not the documented shape."""


async def _send(api: Any, model: str, inputs: list[str]) -> list[tuple[bool, frozenset[str]]]:
    """One request; one ``(flagged, categories)`` per input, in order — or :class:`ResponseShapeError`.
    The raw body is read and checked here: the SDK does not validate (a 200 HTML page comes back as a str)."""
    raw = await api.moderations.with_raw_response.create(model=model, input=inputs)
    body = getattr(raw, "content", None)
    if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_RESPONSE_BYTES:
        raise ResponseShapeError("body missing or too large")
    try:
        data = json.loads(body)
    except (ValueError, RecursionError) as exc:
        raise ResponseShapeError("not JSON") from exc
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list) or len(results) != len(inputs):
        raise ResponseShapeError("results missing or miscounted")
    out: list[tuple[bool, frozenset[str]]] = []
    for item in results:
        if not isinstance(item, dict) or not isinstance(item.get("flagged"), bool):
            raise ResponseShapeError("result without a boolean flagged")
        names: set[str] = set()
        cats = item.get("categories")
        if item["flagged"] and isinstance(cats, dict):
            for key, value in list(cats.items())[:64]:
                if value is True and isinstance(key, str) and _CATEGORY.fullmatch(key):
                    names.add(key)
        out.append((item["flagged"], frozenset(sorted(names)[:32])))
    return out


def _retryable(exc: BaseException) -> bool:
    """A dropped connection or a 5xx — never a timeout (another full wait rarely helps) and never a 429 (the
    provider's tokens-per-minute window: asking again inside it only spends the deadline)."""
    from openai import APIConnectionError, APITimeoutError, InternalServerError

    return isinstance(exc, InternalServerError) or (
        isinstance(exc, APIConnectionError) and not isinstance(exc, APITimeoutError))


async def _send_retrying(api: Any, model: str, inputs: list[str], retries: int) -> list[tuple[bool, frozenset[str]]]:
    attempt = 0
    while True:
        try:
            return await _send(api, model, inputs)
        except Exception as exc:
            if attempt >= max(0, int(retries)) or not _retryable(exc):
                raise
            attempt += 1
            await asyncio.sleep(RETRY_PAUSE_S)


def _classify(exc: BaseException) -> str:
    from openai import APIConnectionError, APITimeoutError, AuthenticationError, PermissionDeniedError, RateLimitError

    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        return "auth"          # the KEY is refused or lacks the moderation scope: a configuration fault, never a blip
    if isinstance(exc, ResponseShapeError):
        return "bad_shape"
    if isinstance(exc, (APITimeoutError, TimeoutError)):
        return "timeout"
    if isinstance(exc, RateLimitError):
        return "rate_limited"
    if isinstance(exc, APIConnectionError):
        return "unreachable"
    return "error"


# ── one check ────────────────────────────────────────────────────────────────


@dataclass
class _Budget:
    requests: int
    chars: int

    def allows(self, chars: int) -> bool:
        return self.requests > 0 and self.chars >= chars

    def spend(self, chars: int) -> None:
        self.requests -= 1
        self.chars -= chars


@dataclass
class _Text:
    digest: str
    windows: list[str]                      # empty: counted but not sent (over the cap, or known partial)
    covered: bool                           # the windows are the whole text
    indexes: list[int] = field(default_factory=list)
    answered: int = 0
    flagged: bool = False
    categories: set[str] = field(default_factory=set)
    waiting: asyncio.Future[None] | None = None     # another check of the run is asking about it right now
    form: str = ""                          # the normalised text (what propagation looks for; never leaves the module)


@dataclass
class _Outcome:
    verdict: Verdict
    left: set[str]                          # digests of texts this check could not settle
    partial: set[str]                       # …of texts read in full and clean but longer than the windows cover
    forms: dict[str, str] = field(default_factory=dict)   # digest -> form of each flagged component (propagation)


def _learn(forms: dict[str, str], digest: str, form: str) -> None:
    """Remember a flagged text's form, if it is a component: something short enough to be a name, a place or a
    role that another text was built around. A text withheld for a bidi control is never learnt (its plain twin is
    not withheld with it, see :func:`_digest`)."""
    if digest not in forms and len(forms) < _PROPAGATE_MAX_FORMS \
            and _PROPAGATE_MIN_CHARS <= len(form) <= _PROPAGATE_MAX_CHARS:
        forms[digest] = form


def _has_word(text: str, needle: str) -> bool:
    """``needle`` occurs in ``text`` as a whole word (both casefolded): ``kill`` is in "Kill switch" and not in
    "skills"."""
    start = text.find(needle)
    while start != -1:
        end = start + len(needle)
        if (start == 0 or not (text[start - 1].isalnum() or text[start - 1] == "_")) \
                and (end == len(text) or not (text[end].isalnum() or text[end] == "_")):
            return True
        start = text.find(needle, start + 1)
    return False


_Cache = dict[str, tuple[bool, frozenset[str]]]
_BIDI_CATEGORIES = frozenset(LOCAL_CATEGORIES)


def _batches(entries: Sequence[_Text], max_items: int, max_chars: int) -> list[list[tuple[_Text, str]]]:
    batches: list[list[tuple[_Text, str]]] = []
    current: list[tuple[_Text, str]] = []
    current_chars = 0
    for entry in entries:
        for window in entry.windows:
            if current and (len(current) >= max_items or current_chars + len(window) > max_chars):
                batches.append(current)
                current, current_chars = [], 0
            current.append((entry, window))
            current_chars += len(window)
    if current:
        batches.append(current)
    return batches


async def _check(client: Any, texts: Any, *, model: str, max_chars: int, max_items: int, budgets: Sequence[_Budget],
                 cache: _Cache, timeout_s: float, request_timeout_s: float, max_retries: int,
                 max_texts: int = MAX_TEXTS_PER_CHECK, inflight: dict[str, asyncio.Future[None]] | None = None,
                 partial: Any = frozenset(), blocked: bool = False, scale_deadline: bool = False,
                 fail_closed: bool = False) -> _Outcome:
    """The check itself. Fills ``cache`` with every text it settled; ``inflight`` (a run's) lets concurrent
    checks share one answer instead of asking twice. Never raises except ``BudgetExceeded`` (which nothing
    here can meet). ``fail_closed`` changes nothing here but the operator's log line: a fail-closed run withholds
    the texts this check could not answer for (:meth:`ModerationRun.withhold`), and the log must say so."""
    items = _texts_of(texts)
    if items is None:
        log.warning("moderation check refused: the texts were not a string or an iterable of strings")
        return _Outcome(Verdict(available=False, reason="bad_input"), set(), set())
    size = max(1, min(WINDOW_CHARS, int(max_chars)))
    pending: dict[str, _Text] = {}
    flagged_idx: set[int] = set()
    flagged_digests: set[str] = set()
    flagged_forms: dict[str, str] = {}
    categories: set[str] = set()
    checked = 0
    sendable = 0
    for i, raw in enumerate(items):
        form, whole = _normalise(raw)
        if not form:
            if not whole and isinstance(raw, str):          # nothing visible in the part read, and more we did not read
                digest = _digest(f"\0unread\0{len(raw)}\0{raw[:64]}")
                pending.setdefault(digest, _Text(digest, [], False)).indexes.append(i)
            continue
        if _BIDI.search(raw):                               # withheld locally: never sent (module docstring)
            digest = _digest(form, bidi=True)
            cache[digest] = (True, _BIDI_CATEGORIES)
            flagged_idx.add(i)
            flagged_digests.add(digest)
            categories |= _BIDI_CATEGORIES
            checked += 1
            continue
        digest = _digest(form)
        if digest in cache:                                 # a cache hit costs nothing and uses up no cap
            hit, cats = cache[digest]
            checked += 1
            if hit:
                flagged_idx.add(i)
                flagged_digests.add(digest)
                _learn(flagged_forms, digest, form)
                categories |= cats
            continue
        entry = pending.get(digest)
        if entry is None:
            if sendable >= max_texts or digest in partial:  # counted as unchecked, not sent
                entry = _Text(digest, [], False, form=form)
            else:
                windows, covered = _windows(form, size)
                entry = _Text(digest, windows, covered and whole, form=form)
                sendable += 1
            pending[digest] = entry
        entry.indexes.append(i)

    loop_owned: list[str] = []
    waiting: list[_Text] = []
    if inflight is not None:                                # the same text, asked about by another check: wait
        for entry in pending.values():
            if not entry.windows:
                continue
            other = inflight.get(entry.digest)
            if other is not None and not other.done():
                entry.waiting = other
                waiting.append(entry)
            else:
                inflight[entry.digest] = asyncio.get_running_loop().create_future()
                loop_owned.append(entry.digest)
    to_send = [e for e in pending.values() if e.windows and e.waiting is None]

    reason, error, requests = "ok", "", 0
    unchecked: set[int] = set()
    left: set[str] = set()
    settled_partial: set[str] = set()

    def settle(entry: _Text) -> None:
        nonlocal checked
        if entry.flagged:                                   # a flag is final even when a later window failed
            flagged_idx.update(entry.indexes)
            flagged_digests.add(entry.digest)
            _learn(flagged_forms, entry.digest, entry.form)
            categories.update(entry.categories)
            cache[entry.digest] = (True, frozenset(entry.categories))
            checked += len(entry.indexes)
        elif entry.covered and entry.answered == len(entry.windows):
            cache[entry.digest] = (False, frozenset())
            checked += len(entry.indexes)
        else:
            unchecked.update(entry.indexes)
            left.add(entry.digest)
            if entry.windows and not entry.covered and entry.answered == len(entry.windows):
                settled_partial.add(entry.digest)           # read in full and clean, but longer than we cover

    try:
        if not pending and not checked:
            reason = "empty"
        elif to_send and (client is None or not _usable(client)):
            reason = "no_client"
        elif to_send and not _host_allowed(client):
            reason = "host_refused"
        elif to_send and blocked:
            reason = "breaker"
        elif to_send:
            batches = _batches(to_send, max_items, max_chars)
            deadline = timeout_s * (-(-len(batches) // MAX_REQUESTS_PER_CHECK) if scale_deadline else 1)
            try:
                async with asyncio.timeout(deadline):
                    with_options = getattr(client, "with_options", None)
                    # the SDK's own retry is off (it sleeps on Retry-After past the deadline): see _send_retrying
                    api = with_options(timeout=request_timeout_s, max_retries=0) if callable(with_options) else client
                    for batch in batches:
                        chars = sum(len(w) for _, w in batch)
                        if not all(b.allows(chars) for b in budgets):
                            reason = "capped"
                            break
                        for b in budgets:
                            b.spend(chars)
                        requests += 1
                        answers = await _send_retrying(api, model, [w for _, w in batch], max_retries)
                        for (entry, _), (hit, cats) in zip(batch, answers):
                            entry.answered += 1
                            if hit:
                                entry.flagged = True
                                entry.categories |= cats
            except BudgetExceeded:
                raise
            except Exception as exc:        # TimeoutError from the deadline included; CancelledError passes
                reason, error = _classify(exc), type(exc).__name__
        for entry in pending.values():
            if entry.waiting is None:
                settle(entry)
    finally:
        for digest in loop_owned:                           # whatever happened, let the checks waiting on us go
            future = inflight.pop(digest, None) if inflight is not None else None
            if future is not None and not future.done():
                future.set_result(None)

    if waiting:
        await asyncio.wait({e.waiting for e in waiting if e.waiting is not None}, timeout=timeout_s)
        for entry in waiting:
            got = cache.get(entry.digest)
            if got is None:                                 # the check that owned it did not settle it
                unchecked.update(entry.indexes)
                left.add(entry.digest)
                continue
            hit, cats = got
            checked += len(entry.indexes)
            if hit:
                flagged_idx.update(entry.indexes)
                flagged_digests.add(entry.digest)
                _learn(flagged_forms, entry.digest, entry.form)
                categories |= cats

    if unchecked and reason == "ok":
        reason = "capped"
    verdict = Verdict(flagged=bool(flagged_idx), categories=sorted(categories)[:32],
                      flagged_indexes=sorted(flagged_idx), available=not unchecked, reason=reason, error=error,
                      checked=checked, unchecked_indexes=sorted(unchecked), requests=requests,
                      flagged_digests=frozenset(flagged_digests))
    if verdict.flagged:
        log.info("moderation flagged %d of %d texts (%s)", len(flagged_idx), len(items), ",".join(verdict.categories))
    if unchecked:
        log.warning("moderation check incomplete (%s%s): %d of %d texts %s", reason, f", {error}" if error else "",
                    len(unchecked), len(items), "withheld" if fail_closed else "shown unmoderated")
    return _Outcome(verdict, left, settled_partial, flagged_forms)


async def check(client: Any, texts: Sequence[str], *, model: str = MODEL, max_chars: int = MAX_CHARS_PER_REQUEST,
                max_items: int = MAX_ITEMS_PER_REQUEST, max_requests: int = MAX_REQUESTS_PER_CHECK,
                timeout_s: float = CHECK_TIMEOUT_S, request_timeout_s: float = REQUEST_TIMEOUT_S,
                max_retries: int = MAX_RETRIES) -> Verdict:
    """Classify ``texts`` with the moderation endpoint through ``client`` (the ``openai`` SDK's
    ``AsyncOpenAI``, see :func:`client_for`). ``texts`` is a list, a single string, or any other iterable of
    strings (``strings.values()`` included); anything else is refused (reason ``bad_input``). Texts are
    normalised, de-duplicated, cut into windows and packed into requests of at most ``max_items`` inputs and
    ``max_chars`` characters, sent one after another under one deadline; results map back to input
    positions. Never raises: whatever goes wrong, the answer is a :class:`Verdict` with ``available=False`` and
    the unchecked positions listed (fail open)."""
    outcome = await _check(client, texts, model=model, max_chars=max_chars, max_items=max_items,
                           budgets=(_Budget(max(0, int(max_requests)), 10**12),), cache={}, timeout_s=timeout_s,
                           request_timeout_s=request_timeout_s, max_retries=max_retries)
    return outcome.verdict


def withhold_flagged(strings: Mapping[str, Any], verdict: Verdict) -> dict[str, Any]:
    """A copy of ``strings`` with every flagged string replaced WHOLE by ``""`` — never cut, never rewritten,
    no key removed; a non-string value passes unchanged. Matching is by normalised content, so the order of
    ``strings`` does not matter, and a copy of a flagged text (padded with invisible characters, say) is
    withheld too. So is every other string that CONTAINS a flagged component (3 to 200 characters) as a whole
    word: see "Propagation" in the module docstring. A verdict without content digests (built from its fields, or
    read back from a store) falls back to POSITIONS: ``flagged_indexes`` index ``strings`` in its own order, as
    when ``check(list(strings.values()))`` made it. An unavailable verdict withholds only what it did learn was
    flagged."""
    if verdict.flagged_digests:
        return _withhold(strings, verdict.flagged_digests)
    if verdict.flagged_indexes:
        positions = set(verdict.flagged_indexes)
        learnt: dict[str, str] = {}
        out: dict[str, Any] = {}
        for i, (k, v) in enumerate(strings.items()):
            if i in positions and isinstance(v, str):
                form = _normalise(v)[0]
                _learn(learnt, form, form)
                v = ""
            out[k] = v
        return _withhold(out, frozenset(), learnt.values())
    return dict(strings)


def _withhold(strings: Mapping[str, Any], digests: frozenset[str] | set[str],
              forms: Iterable[str] | None = None) -> dict[str, Any]:
    """``strings`` with each string whose normalised form is in ``digests`` — and each that contains, as a
    whole word, one of the flagged components ``forms`` — replaced by ``""``. ``forms=None`` (the stateless
    primitives, which learnt only digests) reads the components off the flagged strings of ``strings`` itself."""
    read = [(key, value, _normalise(value)[0] if isinstance(value, str) and value else "")
            for key, value in strings.items()]
    if forms is None:
        learnt: dict[str, str] = {}
        for _, value, form in read:
            if form and digests and _digest(form) in digests and not _BIDI.search(value):
                _learn(learnt, _digest(form), form)
        forms = learnt.values()
    needles = [form.casefold() for form in forms]
    if not digests and not needles:
        return dict(strings)
    out: dict[str, Any] = {}
    for key, value, form in read:
        if form and (_digest(form) in digests or (_BIDI.search(value) and _digest(form, bidi=True) in digests)
                     or (needles and _mentions(form.casefold(), needles))):
            value = ""
        out[key] = value
    return out


def _mentions(text: str, needles: Sequence[str]) -> bool:
    return any(_has_word(text, needle) for needle in needles)


# ── the policy over a run ────────────────────────────────────────────────────


@dataclass(frozen=True)
class Collected:
    """What the policy found in a run: the strings, keyed by concrete dotted path; ``drift``, the paths where the
    run held a shape the policy does not expect (a string where a list of objects should be, say: text that
    cannot be read as text is never silently skipped); and ``overflow``, how many policy strings were past the
    cap and are not in ``strings``."""

    strings: dict[str, str]
    drift: tuple[str, ...] = ()
    overflow: int = 0


class _Walk:
    def __init__(self, cap: int | None) -> None:
        self.cap = cap
        self.out: dict[str, str] = {}
        self.drift: list[str] = []
        self.overflow = 0

    def add(self, path: str, text: str) -> None:
        if path in self.out or self.cap is None or len(self.out) < self.cap:
            self.out[path] = text
        else:
            self.overflow += 1

    def unexpected(self, path: str) -> None:
        if path not in self.drift and len(self.drift) < _PATHS_REPORTED:
            self.drift.append(path or "<root>")


def collect_report(run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS, *,
                   max_strings: int | None = MAX_STRINGS_PER_RUN_CHECK) -> Collected:
    """The non-blank strings of ``run`` (the ``store.get_run`` dict, or any part shaped like it) that the
    policy checks, with what could not be read as text and what did not fit. ``max_strings=None``: no cap."""
    walk = _Walk(max_strings)
    for path in paths:
        _walk(run, path.split("."), "", walk)
    return Collected(walk.out, tuple(walk.drift), walk.overflow)


def collect(run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS, *,
            max_strings: int | None = MAX_STRINGS_PER_COLLECT) -> dict[str, str]:
    """The non-blank strings of ``run`` that the policy checks, keyed by their concrete dotted path
    (``"result.leads.0.why.1"``), up to ``max_strings`` (a bounded view; ``None`` for all of them — what a
    synchronous :meth:`ModerationRun.withhold` wants, since it sends nothing). Use :func:`collect_report` to
    learn what did not fit."""
    return collect_report(run, paths, max_strings=max_strings).strings


def _walk(node: Any, parts: list[str], prefix: str, walk: _Walk) -> None:
    if not parts:
        if isinstance(node, str):
            if node.strip():
                walk.add(prefix, node)
        elif node is not None:
            walk.unexpected(prefix)                 # a dict, a list or a number where text was expected
        return
    head, rest = parts[0], parts[1:]
    join = (lambda k: f"{prefix}.{k}") if prefix else str
    if head == "*":
        if isinstance(node, list):
            for i, child in enumerate(node):
                _walk(child, rest, join(i), walk)
        elif isinstance(node, Mapping):
            for key, child in node.items():
                if isinstance(key, str) and _DICT_KEY.fullmatch(key):
                    _walk(child, rest, join(key), walk)
        elif node is not None:
            walk.unexpected(prefix)                 # a string or a number where a list of items was expected
    elif isinstance(node, Mapping):
        if head in node:
            _walk(node[head], rest, join(head), walk)
    elif node is not None:
        walk.unexpected(prefix)                     # a string or a list where an object was expected


def apply_withheld(run: Mapping[str, Any], strings: Mapping[str, Any]) -> dict[str, Any]:
    """A deep copy of ``run`` with every path whose value in ``strings`` is ``""`` blanked. It can only ever
    write ``""``, only over a string, and only at a path that exists — so nothing can be injected, and no
    list, lead, key or share-link field is removed."""
    out = copy.deepcopy(dict(run))
    for key, value in strings.items():
        if value != "" or not isinstance(key, str):
            continue
        *parents, last = key.split(".")
        node: Any = out
        for part in parents:
            node = _step(node, part)
            if node is None:
                break
        else:
            if isinstance(node, dict) and isinstance(node.get(last), str):
                node[last] = ""
            elif isinstance(node, list) and last.isdigit() and int(last) < len(node) and isinstance(node[int(last)], str):
                node[int(last)] = ""
    return out


def _step(node: Any, part: str) -> Any:
    if isinstance(node, dict):
        return node.get(part)
    if isinstance(node, list) and part.isdigit() and int(part) < len(node):
        return node[int(part)]
    return None


# ── one run ──────────────────────────────────────────────────────────────────


class ModerationRun:
    """One public run's moderation: the per-run caps, a cache so no text is ever sent twice — not even by two
    checks at once (the tokens-per-minute limit is shared by every run on the operator's key) — a breaker that
    pauses the run's asking after a rate limit, a timeout, an unreachable endpoint or three failures in a row,
    and the operator's tally. Construct one per run with :func:`client_for` of the run's LLM; ``None`` is allowed
    and makes every check "no_client"."""

    def __init__(self, client: Any, *, model: str = MODEL, max_requests: int = MAX_REQUESTS_PER_RUN,
                 max_chars: int = MAX_CHARS_PER_RUN, max_chars_per_request: int = MAX_CHARS_PER_REQUEST,
                 max_items: int = MAX_ITEMS_PER_REQUEST, timeout_s: float = CHECK_TIMEOUT_S,
                 request_timeout_s: float = REQUEST_TIMEOUT_S, max_retries: int = MAX_RETRIES,
                 max_strings: int = MAX_STRINGS_PER_RUN_CHECK, fail_closed: bool = False) -> None:
        self._client = client
        # Fail CLOSED (security plan D11): a text the check could not answer for — the endpoint down, the cap spent, a
        # shape it did not recognise — is withheld like a flagged one, instead of shown unmoderated. A public page that
        # says less is better than one that says what nobody checked; the visitor's own result is the same either way
        # for every text that WAS checked, and a later successful check of the same text lifts the hold (_unchecked is
        # recomputed against the cache on every check).
        self._fail_closed = bool(fail_closed)
        self.model = model
        self._max_strings = max(0, int(max_strings))
        self._budget = _Budget(max(0, int(max_requests)), max(0, int(max_chars)))
        self._opts = {"model": model, "max_chars": max_chars_per_request, "max_items": max_items,
                      "timeout_s": timeout_s, "request_timeout_s": request_timeout_s, "max_retries": max_retries}
        self._cache: _Cache = {}
        self._inflight: dict[str, asyncio.Future[None]] = {}
        self._partial: set[str] = set()
        self._forms: dict[str, str] = {}        # flagged components, looked for inside other texts (propagation)
        self._unchecked: set[str] = set()       # digests of texts shown unmoderated
        self._drift: set[str] = set()           # paths that held a shape the policy does not expect
        self._overflow = 0                      # policy strings that did not fit the collection cap (the most seen)
        self._gaps = 0                          # checks refused whole (bad input)
        self._checks = 0
        self._requests = 0
        self._reasons: dict[str, int] = {}
        self._errors: dict[str, int] = {}
        self._strikes = 0
        self._paused_until = 0.0

    async def check(self, texts: Sequence[str]) -> Verdict:
        outcome = await _check(self._client, texts, budgets=(self._budget,), cache=self._cache,
                               max_texts=MAX_TEXTS_PER_RUN_CHECK, inflight=self._inflight, partial=self._partial,
                               blocked=time.monotonic() < self._paused_until, scale_deadline=True,
                               fail_closed=self._fail_closed, **self._opts)
        verdict = outcome.verdict
        self._checks += 1
        self._requests += verdict.requests
        self._partial |= outcome.partial
        for digest, form in outcome.forms.items():
            _learn(self._forms, digest, form)
        self._unchecked = (self._unchecked - set(self._cache)) | outcome.left
        if verdict.reason == "bad_input":
            self._gaps += 1
        if verdict.reason not in ("ok", "empty"):
            self._reasons[verdict.reason] = self._reasons.get(verdict.reason, 0) + 1
        if verdict.error:
            self._errors[verdict.error] = self._errors.get(verdict.error, 0) + 1
        self._breaker(verdict)
        if verdict.reason == "ok" and verdict.requests:
            PROVIDER_HEALTH.ok(moderation=True)         # the endpoint answered: a moderation-sticky breaker closes
        if verdict.reason == "auth" and self._fail_closed:
            # a public scout cannot show anything the check did not clear, so with a key the endpoint refuses EVERY scout
            # would end with blanked text and a spent budget and nobody told: end this one with the cause (decision D2,
            # 2026-10-06), and count it against the operator's key like any refused key
            PROVIDER_HEALTH.fault(trips=True)
            raise LLMFatal("OpenAI refused the content check (HTTP 401/403): the API key cannot use the moderation "
                           "endpoint. A restricted key needs the Moderations permission.")
        return verdict

    def _breaker(self, verdict: Verdict) -> None:
        if verdict.reason in ("rate_limited", "timeout", "unreachable", "auth"):
            self._pause(verdict.reason)
        elif verdict.reason in ("error", "bad_shape"):
            self._strikes += 1
            if self._strikes >= _STRIKES:
                self._pause(verdict.reason)
        elif verdict.requests and not verdict.error:
            self._strikes = 0

    def _pause(self, reason: str) -> None:
        self._paused_until = max(self._paused_until, time.monotonic() + _COOLDOWN_S[reason])
        self._strikes = 0

    def _note(self, collected: Collected) -> None:
        self._drift.update(collected.drift)
        self._overflow = max(self._overflow, collected.overflow)

    async def check_run(self, run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS) -> Verdict:
        """Check the policy fields of ``run`` (or of a part shaped like it, e.g. ``{"result": {"leads":
        [lead]}}``) so that a later :meth:`withhold` knows the answers. Returns the verdict; changes nothing.
        A field the policy could not read as text, or did not fit, marks the run incomplete."""
        collected = collect_report(run, paths, max_strings=self._max_strings)
        self._note(collected)
        return await self.check(list(collected.strings.values()))

    async def screen(self, strings: Mapping[str, Any]) -> dict[str, Any]:
        """Check ``strings`` and return them with every string the run knows is flagged withheld (``""``)."""
        await self.check(list(strings.values()))
        return self.withhold(strings)

    async def screen_run(self, run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS) -> dict[str, Any]:
        """The policy over a whole run dict: a copy with every flagged checked field withheld. Safe to call
        again on a later snapshot: only texts not seen before are sent."""
        collected = collect_report(run, paths, max_strings=self._max_strings)
        self._note(collected)
        return apply_withheld(run, await self.screen(collected.strings))

    def withhold(self, strings: Mapping[str, Any]) -> dict[str, Any]:
        """Withhold what this run already knows is flagged, with no request — for a synchronous writer
        (``Engine._snapshot``) between checks."""
        held = {d for d, (hit, _) in self._cache.items() if hit}
        if self._fail_closed:
            held |= self._unchecked
        out = _withhold(strings, held, self._forms.values())
        if self._fail_closed:
            out = self._allow_listed(out)
        return out

    def _allow_listed(self, strings: Mapping[str, Any]) -> dict[str, Any]:
        """Fail closed means SHOW ONLY WHAT WAS CHECKED CLEAN. A text this run never submitted (past the string cap,
        on a path that drifted, written before its first check) has no cache entry and is blanked, not shown
        and merely counted in :meth:`meta`. A text whose check failed is in ``_unchecked`` and was blanked above."""
        out: dict[str, Any] = {}
        for key, value in strings.items():
            if isinstance(value, str) and value:
                form = _normalise(value)[0]
                if form and _digest(form) not in self._cache and not (
                        _BIDI.search(value) and _digest(form, bidi=True) in self._cache):
                    value = ""
            out[key] = value
        return out

    @property
    def fail_closed(self) -> bool:
        return self._fail_closed

    def blank_all(self, run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS) -> dict[str, Any]:
        """A copy of ``run`` with EVERY policy string blanked: what a fail-CLOSED run writes when its own screening broke
        (a defect in this module, not a failed check, which :meth:`withhold` already answers) — nothing was cleared, so
        nothing is shown. No request, no cap."""
        return apply_withheld(run, {key: "" for key in collect(run, paths, max_strings=None)})

    def withhold_run(self, run: Mapping[str, Any], paths: Sequence[str] = CHECKED_PATHS) -> dict[str, Any]:
        """The synchronous writer's whole job in one call: a copy of ``run`` with every policy string this run
        knows is flagged blanked. No request, and no cap: a line the run flagged early is withheld however many
        leads the snapshot holds."""
        return apply_withheld(run, self.withhold(collect(run, paths, max_strings=None)))

    def meta(self) -> dict[str, Any]:
        """The operator's record for the run: counts, reasons and exception types only. ``complete`` is
        False whenever some text was shown unmoderated: a check failed or was capped, a policy field could not
        be read as text, or strings did not fit the collection cap."""
        categories: set[str] = set()
        for hit, cats in self._cache.values():
            if hit:
                categories |= cats
        unchecked = len(self._unchecked) + len(self._drift) + self._overflow + self._gaps
        return {"model": self.model, "complete": not unchecked, "checks": self._checks,
                "requests": self._requests, "checked": len(self._cache),
                "flagged": sum(1 for hit, _ in self._cache.values() if hit), "unchecked": unchecked,
                "categories": sorted(categories), "reasons": dict(sorted(self._reasons.items())),
                "errors": dict(sorted(self._errors.items()))}


__all__ = [
    "CHECKED_PATHS", "COVERAGE_CHARS", "KNOWN_CATEGORIES", "LOCAL_CATEGORIES", "MODEL", "MODERATION_HOSTS", "POLICY",
    "REASONS", "Collected", "ModerationRun", "ResponseShapeError", "Verdict", "apply_withheld", "check", "client_for",
    "collect", "collect_report", "normalise", "withhold_flagged",
]
