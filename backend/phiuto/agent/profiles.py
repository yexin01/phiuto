"""The three chat profiles and the constants the wallet and the connection floor read.

A LEAF: stdlib only, no ``phiuto`` import, because ``hosting.py`` imports this module at load and ``agentplane`` imports
``control`` and ``tenancy``, which import ``hosting``: any other edge closes a cycle. The reserves are therefore literals, and
``test_agent_layers.py`` pins them against the price-table computation so keeping the leaf import-free cannot let them drift.
Every number is a STARTING VALUE [S] to calibrate from the first live run; the euros are arithmetic [A]; nothing here is a
first-party performance figure and none may reach a user-facing sentence.

reserve = Meter cap + the largest single-request hold (16k input tokens for P1 and P2, 8k for P0, at the dearest fast row for
P0 and P1 and at the default strong row with two hosted searches for P2), rounded UP; settled later at 1.5x what the Meter read
(``tenancy.SETTLE_SAFETY``)."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

CHAT_MAX_TURNS_DEFAULT = 8        # live chat turns at once, process-wide ([S]; PHIUTO_CHAT_MAX_TURNS)
CHAT_READERS_PER_TURN = 2         # open event streams per turn ([S])
CHAT_READER_SLOTS_PER_TURN = 3  # pool slots per live-turn slot: two readers plus a spare for a re-send ([S])
GATE_OUT_CAP = 1_000              # max_output_tokens of the gate: ~35 visible tokens, the rest is reasoning headroom ([S])


def chat_reader_pool(turns: int) -> int:
    """Open chat streams the whole process may hold: 24 at the default 8 live turns."""
    return CHAT_READER_SLOTS_PER_TURN * turns


@dataclass(frozen=True)
class Profile:
    name: str                 # "P0" front door, "P1" scout (fast), "P2" deep
    tier: str                 # llm tier: "fast" or "strong"
    rounds: int               # max_rounds: function-calling rounds (the final request is one more)
    out_cap: int              # max_output_tokens per request, reasoning tokens included
    history_chars: int        # history sent, at most
    max_calls: int            # function calls a turn: the binding total
    wall_s: int               # wall clock of a turn
    meter_cap_eur: float      # the LLM's budget_eur
    reserve_eur: float        # held before the turn runs: Meter cap + the largest single-request hold, rounded up

    @property
    def meter_cap_micro(self) -> int:
        """The Meter cap in integer micro-euros: a sum of reserves is exact in integers and drifts in binary floats."""
        return round(self.meter_cap_eur * 1_000_000)

    @property
    def reserve_micro(self) -> int:
        return round(self.reserve_eur * 1_000_000)


P0 = Profile("P0", "fast", 1, 2_000, 12_000, 4, 25, 0.01, 0.025)
P1 = Profile("P1", "fast", 3, 3_000, 12_000, 6, 45, 0.03, 0.06)
P2 = Profile("P2", "strong", 3, 4_000, 12_000, 8, 75, 0.25, 0.38)
PROFILES = MappingProxyType({p.name: p for p in (P0, P1, P2)})
