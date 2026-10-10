"""The constants every part of the assistant shares: tool names, their caps, deadlines and step labels.

All values are STARTING values (labelled S in the specs): no live run with a real key has happened, so none of them
is measured. Pure: standard library only, no file, no network, no clock.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from types import MappingProxyType

# The nine tools a model may call (knowledge spec 7.2). ``verify_quote`` is not one: it is code inside ``claims.grade``.
# The backend's STATIC_TOOL_NAMES is its five own-data names plus this set, and a test there pins that every name
# ``build_tools`` can return is a member.
TOOL_NAMES: frozenset[str] = frozenset({
    "platform_help_lookup", "craft_pack_lookup", "market_size", "companies_in_segment", "hiring_demand",
    "tech_chatter", "search_open_web_free", "search_trusted_web", "read_source",
})

# Calls a tool may make in one turn (spec 7.2, column "Caps per turn"). The profile's own total (backend: 4, 6 and 8)
# is the binding one and sits outside; these sit inside it.
DEFAULT_TOOL_CAPS: Mapping[str, int] = MappingProxyType({
    "platform_help_lookup": 2, "craft_pack_lookup": 2, "market_size": 3, "companies_in_segment": 2,
    "hiring_demand": 1, "tech_chatter": 1, "search_open_web_free": 2, "search_trusted_web": 1, "read_source": 3,
})

# Seconds a handler may await I/O (spec 7.1 item 5). None: no I/O, so no deadline (the two lookups), or a deadline
# that is the wall time left minus a margin (``search_trusted_web``: see :func:`tool_deadline`).
TOOL_DEADLINE_S: Mapping[str, float | None] = MappingProxyType({
    "platform_help_lookup": None, "craft_pack_lookup": None, "market_size": 12.0, "companies_in_segment": 10.0,
    "hiring_demand": 10.0, "tech_chatter": 10.0, "search_open_web_free": 15.0, "search_trusted_web": None,
    "read_source": 30.0,
})
# The nested hosted search keeps this much of the turn's wall clock for the answer that follows it.
# [S] source: knowledge spec 7.1 item 5 ("the wall time left minus 5 s").
TRUSTED_WEB_MARGIN_S = 5.0

# A page is graded on at most this many characters, normalised once (spec 8.1). The same value as
# ``htmltext._BEST_SENTENCES_TEXT_MAX``: a pool thread does not release the GIL inside one ``re`` or ``unicodedata``
# call, and the fetch cap is 2.5 MB. A quote further down the page is graded inferred.
# [S] source: knowledge spec 8.1 (equals ``htmltext._BEST_SENTENCES_TEXT_MAX``; a test pins it).
QUOTE_TEXT_MAX = 150_000
# The longest verbatim quote a stated claim may carry (spec 6.4 and 8.2).
# [S] source: knowledge spec 6.4 and 8.2 (Phiuto's own quote policy, "at most 25 words").
QUOTE_MAX_WORDS = 25
# The body of one fenced source block (spec 7.3 step 3), the part of a body ``fence`` reads at all (the filters run
# on it, and the fetch cap is 2.5 MB: 2.5 MB of hostile text cost three seconds on the event loop), and the longest
# search snippet shown to a model.
# [S] FENCE_MAX_CHARS: knowledge spec 7.3 step 3 ("clip to 6,000 characters").
FENCE_MAX_CHARS = 6_000
# [S] FENCE_INPUT_MAX: this plan's choice (SQ12); eight times the clip, so the filters see the whole shown part and more.
FENCE_INPUT_MAX = 48_000
# [S] SNIPPET_MAX: this plan's choice (SQ12), a search snippet is a sentence or two.
SNIPPET_MAX = 400
# [S] NORMALISE_SLICE: this plan's choice (review pass): the reviewer measured one 150,000-character NFKC call at 280 ms.
# Characters per ``htmltext.normalise`` call when a page is normalised for the quote check: NFKC over 150,000
# characters that each expand (U+FDFA becomes 18 letters) held the GIL for 280 ms in ONE call, where the same count of
# ASCII takes 3 ms, so ``Source.norm_text`` works in slices of this size and stops at ``QUOTE_TEXT_MAX`` of output.
NORMALISE_SLICE = 8_192
# The longest url ``wire_sources`` sends [S]. It MUST equal BE0's source-string cap in ``answer.resolve`` (600): a longer
# link is refused here, at the source, instead of being blanked silently further down.
WIRE_URL_MAX = 600
# The most characters of fenced BODY ``fence`` returns after the datamark is added, header and footer not counted [S]:
# twice ``FENCE_MAX_CHARS``. A body of bare line breaks is three characters out per character in ("| " and the break).
FENCE_OUTPUT_MAX = 12_000
# The most authors of one source ``bylines`` reads [S]: a page lists a handful; 100,000 authors cost 350 ms of CPU.
AUTHORS_PER_SOURCE_MAX = 200

# One fixed sentence per tool for the ``step`` frame. Closed strings: they never echo an argument, a URL or a result,
# carry no digit and name no vendor. English until native Swedish copy exists (F14).
STEP_LABELS: Mapping[str, str] = MappingProxyType({
    "platform_help_lookup": "Looking in the platform guide",
    "craft_pack_lookup": "Looking in the sales craft notes",
    "market_size": "Checking official statistics",
    "companies_in_segment": "Checking the company registers",
    "hiring_demand": "Checking public job ads",
    "tech_chatter": "Checking public tech discussions",
    "search_open_web_free": "Searching the open web",
    "search_trusted_web": "Searching trusted sources",
    "read_source": "Reading a source",
})


def tool_deadline(tool: str, wall_left: float | None) -> float | None:
    """How long ``tool`` may await I/O when the turn has ``wall_left`` seconds of wall clock left: the smaller of its own
    deadline and the wall time left (spec 7.1 item 5). ``None`` means no deadline. A tool of ours that is not in
    :data:`TOOL_NAMES` is a programming error and raises ``KeyError``."""
    if tool == "search_trusted_web":
        base = None if wall_left is None else wall_left - TRUSTED_WEB_MARGIN_S
        return None if base is None else max(0.0, base)
    own = TOOL_DEADLINE_S[tool]
    if own is None:
        return None                                         # a lookup: nothing to wait for
    return own if wall_left is None else max(0.0, min(own, wall_left))


class TurnCaps:
    """The per-tool call counters of ONE turn. ``take`` is the check-and-increment a handler runs BEFORE its first
    await, so ten parallel calls to a tool of cap two make exactly two (it has no await in it, and a lock for a thread
    that is not the loop's)."""

    def __init__(self, caps: Mapping[str, int] | None = None) -> None:
        caps = dict(DEFAULT_TOOL_CAPS if caps is None else caps)
        bad = [name for name, cap in caps.items() if name not in TOOL_NAMES or not isinstance(cap, int)
               or isinstance(cap, bool) or cap < 0]
        if bad:
            raise ValueError(f"not a tool name or not a count: {sorted(bad)}")
        self._caps = caps
        self._used = dict.fromkeys(caps, 0)
        self._lock = threading.Lock()

    def cap(self, tool: str) -> int:
        return self._caps.get(tool, 0)

    def used(self, tool: str) -> int:
        return self._used.get(tool, 0)

    def left(self, tool: str) -> int:
        return self.cap(tool) - self.used(tool)

    def take(self, tool: str) -> bool:
        """Count one call of ``tool`` if the cap allows it. False (and nothing counted) when it does not, or when the
        name is not one of ours."""
        with self._lock:
            if self._used.get(tool, 0) >= self._caps.get(tool, 0):
                return False
            self._used[tool] += 1
            return True
