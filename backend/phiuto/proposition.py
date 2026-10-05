"""Does ONE sentence, on its own, support a claim? — the check a quote has to pass before it is evidence.

A claim a model made about a company, or a criterion it said was met, counts only with a verbatim quote that supports it.
When the model gave none (or one that is not on the page), the pipeline can look for a sentence itself: lexical overlap
(``htmltext.best_sentences``) finds the few worth judging, and Jev judges each **on its own** — never the page as a
whole, which was the old shortcut and let a sentence that merely shared words with the claim ride on a verdict about
text it was not part of. One request asks about every candidate (speculative fan-out: the questions run in parallel and
cost only their own tokens).

Only a clear yes (:data:`jev.YES`) returns a sentence. Anything less returns ``None``, and the caller does what it did
before Jev — it never reads a "no" or a "maybe" as a refutation, because a probability from a short window of a page is
not a reading of the page.

A leaf: it imports the Jev vocabulary and the sentence finder, nothing of the pipeline.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from .htmltext import best_sentences
from .jev import YES, decide

log = logging.getLogger("phiuto.proposition")

_CANDIDATES = 3
_SENTENCE_MAX = 600       # a "sentence" longer than this is a run-on block, not something to judge or quote


@dataclass(frozen=True)
class Supported:
    sentence: str          # verbatim from the page


async def supported_sentence(ctx: Any, claim: str, texts: list[str], *, seam: str, target: str) -> Supported | None:
    """The sentence of ``texts`` that Jev judges, alone, to support ``claim`` with probability >= :data:`jev.YES` — the
    best such — or ``None`` (no Jev, no candidate, an unsure answer, a failed call). Never raises."""
    jev = getattr(ctx, "jev", None)
    if jev is None or not getattr(ctx.s, "use_jev", False) or not claim.strip():
        return None
    candidates: list[str] = []
    for text in texts:
        for sentence in best_sentences(claim, text, _CANDIDATES):
            if len(sentence) <= _SENTENCE_MAX and sentence not in candidates:
                candidates.append(sentence)
    candidates = candidates[: _CANDIDATES + 1]
    if not candidates:
        return None
    claim_line = ctx.untrusted.line(claim, 300)
    ids = {f"c{i}": sentence for i, sentence in enumerate(candidates)}
    state = {"claim": claim_line, "candidates": ids}
    questions = {cid: f"The sentence in `candidates.{cid}` explicitly states, on its own and without speculation, "
                      "what `claim` says." for cid in ids}
    t0 = time.monotonic()
    try:
        answers = await jev.evaluate_nouls(state, questions, meter=getattr(getattr(ctx, "llm", None), "meter", None))
    except Exception as exc:
        log.warning("Jev sentence check failed (%s) — the caller's own check decides", type(exc).__name__)
        return None
    answers = {cid: p for cid, p in answers.items() if cid in ids}      # only what was asked
    best_id = max(answers, key=answers.get, default=None)      # type: ignore[arg-type]
    best_p = answers[best_id] if best_id is not None else 0.0
    verdict = decide(best_p)
    if hasattr(ctx, "emit_jev"):
        ctx.emit_jev(seam, target, (time.monotonic() - t0) * 1000, "supported" if verdict == "yes" else verdict,
                     confidence=round(best_p, 3))
    return Supported(ids[best_id]) if best_id is not None and best_p >= YES else None
