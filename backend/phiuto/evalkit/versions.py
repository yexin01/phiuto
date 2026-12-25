"""What produced a result: the code, the formula, the prompts, the models (spec 2026-09-24 §5.2 A6).

A figure measured on one version of the engine says nothing about the next one. Every evaluation
report is stamped with this manifest so a number can be tied to the exact code, confidence formula,
prompts and models behind it — and a calibration refit can say which version it replaces.

Every system prompt the package can send is hashed under the seam that sends it; a seam with more than
one (a variant, an appended rule) has one entry per part, so a comparison says which part changed.
``tests/test_scorecard.py`` reads the seams and the prompts off the source and fails on a missing one."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .. import (angles, deliver, discover, documents, llm, people, qualify, research, seed, signals, strategy,
                understand)
from ..config import FAST_MODELS, STRONG_MODELS, Settings
from ..studies import hackernews, reddit


def _prompts() -> dict[str, str]:
    """Read at each call, not at import: the manifest says what the code holds now."""
    return {
        "product.model": understand._SYSTEM,
        "product.model.documents": understand._DOCUMENTS_NOTE,
        "product.model.lost_deals": understand._LOST_DEALS_NOTE,
        "doc.transcribe": documents._TRANSCRIBE_SYSTEM,
        "strategy.segments": strategy._SEGMENTS_SYSTEM,
        "strategy.market": strategy._MARKET_SYSTEM,
        "strategy.rivals": strategy._RIVALS_SYSTEM,
        "strategy.buyers": strategy._BUYERS_SYSTEM,
        "strategy.critic": strategy._CRITIC_SYSTEM,
        "strategy.synthesis": strategy._SYNTHESIS_SYSTEM,
        "strategy.lite": strategy._LITE_SYSTEM,
        "plan.discovery": discover._PLAN_SYSTEM,
        "plan.followup": discover._FOLLOWUP_SYSTEM,
        "directory.extract": discover._LIST_SYSTEM,
        "seed.search": seed._SYSTEM,
        "seed.deep": seed._DEEP_SYSTEM,
        "replan.angles": angles.SYSTEM,
        "company.assess": qualify._SYSTEM,
        "page.find_people": people._SYSTEM,
        "people.explore": people._EXPLORE_SYSTEM,
        "signals.extract": research._SYSTEM,
        "signals.research": signals._SYSTEM,
        "signal.quote_check": signals._CHECK_SYSTEM,
        "reddit.search": research._STUDY_SYSTEM,
        "linkedin.company": research._STUDY_SYSTEM,
        "reddit.themes": reddit._THEMES_SYSTEM,
        "hackernews.themes": hackernews._THEMES_SYSTEM,
        "approach.draft": deliver._APPROACH_SYSTEM,
        "approach.draft.company": deliver._COMPANY_APPROACH_SYSTEM,
        "approach.draft.playbook_rule": deliver._PLAYBOOK_RULE,
        "llm.structure": llm._STRUCTURE_SYSTEM,     # the second call of any "<seam>.structure" (search, then shape)
    }


def _git_head(start: Path) -> str:
    """The commit this code came from, read from .git without running git; "unknown" outside a
    checkout (a container image, a copy). In a linked worktree or a submodule ``.git`` is a file that
    points at the real directory: walking past it named the surrounding checkout's commit instead."""
    for folder in [start, *start.parents]:
        git = folder / ".git"
        if git.is_file():
            pointer = git.read_text(encoding="utf-8").strip()
            if not pointer.startswith("gitdir: "):
                return "unknown"
            git = folder / pointer.removeprefix("gitdir: ")     # an absolute pointer replaces ``folder``
        if not git.is_dir():
            continue
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        # a worktree's branches live in the repository's common directory, which it names
        common = git / "commondir"
        shared = git / common.read_text(encoding="utf-8").strip() if common.is_file() else git
        loose = shared / ref
        if loose.exists():
            return loose.read_text(encoding="utf-8").strip()
        packed = shared / "packed-refs"
        if packed.exists():
            for line in packed.read_text(encoding="utf-8").splitlines():
                if line.endswith(" " + ref):
                    return line.split(" ", 1)[0]
        return "unknown"
    return "unknown"


def manifest(settings: Settings | None = None) -> dict[str, Any]:
    strong = (settings.model_strong if settings else "") or STRONG_MODELS[0]
    fast = (settings.model_fast if settings else "") or FAST_MODELS[0]
    return {
        "git_head": _git_head(Path(__file__).resolve().parent),
        "confidence_version": deliver.CONFIDENCE_VERSION,
        "prompts": {name: hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
                    for name, text in _prompts().items()},
        "models": {"strong": strong, "fast": fast},
    }


def difference(before: Mapping[str, Any] | None, after: Mapping[str, Any] | None) -> dict[str, Any]:
    """What changed between two manifests; ``known`` False when a side recorded none."""
    if not before or not after:
        return {"known": False}
    old, new = before.get("prompts") or {}, after.get("prompts") or {}
    out: dict[str, Any] = {"known": True,
                           "prompts_changed": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
                           "prompts_added": sorted(new.keys() - old.keys()),
                           "prompts_removed": sorted(old.keys() - new.keys())}
    for field in ("git_head", "confidence_version", "models"):
        if before.get(field) != after.get(field):
            out[field] = [before.get(field), after.get(field)]
    return out
