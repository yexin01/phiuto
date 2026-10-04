"""What produced a result: the code, the formula, the prompts, the models (spec 2026-09-24 §5.2 A6).

A figure measured on one version of the engine says nothing about the next one. Every evaluation
report is stamped with this manifest so a number can be tied to the exact code, confidence formula,
prompts and models behind it — and a calibration refit can say which version it replaces."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .. import angles, deliver, people, qualify, research, signals
from ..config import FAST_MODELS, STRONG_MODELS, Settings

_PROMPTS = {
    "company.assess": qualify._SYSTEM,
    "page.find_people": people._SYSTEM,
    "people.explore": people._EXPLORE_SYSTEM,
    "signals.extract": research._SYSTEM,
    "signals.research": signals._SYSTEM,
    "signal.quote_check": signals._CHECK_SYSTEM,
    "approach.draft": deliver._APPROACH_SYSTEM,
    "replan.angles": angles.SYSTEM,
}


def _git_head(start: Path) -> str:
    """The commit this code came from, read from .git without running git; "unknown" outside a
    checkout (a container image, a copy)."""
    for folder in [start, *start.parents]:
        git = folder / ".git"
        if not git.is_dir():
            continue
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        loose = git / ref
        if loose.exists():
            return loose.read_text(encoding="utf-8").strip()
        packed = git / "packed-refs"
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
        "prompts": {seam: hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] for seam, text in _PROMPTS.items()},
        "models": {"strong": strong, "fast": fast},
    }
