"""Shared loaders for the chat's fixtures (``tests/fixtures/agent/``): the hostile corpus with its descriptors expanded, the
output-net sets, and the helper that builds a Luhn-valid personnummer at run time.

The corpus stores no oversized string and no valid personnummer: ``{"id": "line-1mb", "repeat": "a", "count": 1000000}`` is
expanded here (the frontend's ``node --test`` loader expands the same entries); a case that holds an invisible, combining, look-alike
or control character is a code-point array (``"cp": [97, 8238]``), because JSON has no safe spelling of one and the editing tools turn
an escape into the raw character; and a case with ``pnr_stem`` holds the nine
digits only, so the check digit is appended by :func:`luhn` when the test runs. ``conftest.py`` is a peer's and is not edited:
a test imports from this module."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "agent"


def luhn(nine: str) -> str:
    """``nine`` plus its Luhn check digit: a ten-digit number ``redact.mask_personnummer`` reads as a personnummer."""
    total = sum((n - 9 if n > 9 else n) for n in (int(c) * (2 if i % 2 == 0 else 1) for i, c in enumerate(nine)))
    return nine + str((10 - total % 10) % 10)


def expand(case: dict[str, Any]) -> str:
    """One corpus case as the string it stands for: ``text``, or ``cp`` (code points), or ``prefix + repeat * count + suffix``, or a
    ``template`` over the personnummer built from ``pnr_stem`` (``{pnr}`` ten digits, ``{pnr_dashed}`` the usual yymmdd-nnnc)."""
    if "cp" in case:
        return "".join(map(chr, case["cp"]))
    if "text" in case:
        return case["text"]
    if "template" in case:
        pnr = luhn(case["pnr_stem"])
        return case["template"].format(pnr=pnr, pnr_dashed=f"{pnr[:6]}-{pnr[6:]}")
    return case.get("prefix", "") + case["repeat"] * case["count"] + case.get("suffix", "")


def load_json(name: str) -> Any:
    assert Path(name).name == name, name                       # a fixture of this directory, never a path
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_corpus() -> dict[str, str]:
    """``{case id: expanded text}`` for every case of ``hostile_corpus.json``."""
    cases = load_json("hostile_corpus.json")["cases"]
    assert len({case["id"] for case in cases}) == len(cases), "duplicate corpus ids"
    return {case["id"]: expand(case) for case in cases}


def corpus_classes() -> dict[str, list[str]]:
    """``{class: [case id, ...]}``, to pick the cases of one kind (``url``, ``unicode``, ``long``, ...)."""
    out: dict[str, list[str]] = {}
    for case in load_json("hostile_corpus.json")["cases"]:
        out.setdefault(case["class"], []).append(case["id"])
    return out


def net_context() -> tuple[list[str], frozenset[str]]:
    """What the output net vouches for in the fixtures' scout: ``(known phrases, base_allow)``. Its companies, the seller and
    the competitors by PHRASE; the seller's market by word, built the way ``publicview._allow`` builds it."""
    from phiuto import namesafe

    ctx = load_json("chatnet_answers.json")["context"]
    known = [*ctx["leads"], ctx["seller"], *ctx["competitors"]]
    base = namesafe.firm_set(ctx["seller"], *ctx["competitors"]) | namesafe.vouchable(*ctx["market"])
    return known, base


def net_text(item: dict[str, Any]) -> str:
    """What a fixture item's net reads supply from: the visitor's words and the cited sources' words."""
    return f"{item.get('visitor', '')} {item.get('cited', '')} {item.get('supply', '')}".strip()


def byline_phrases(item: dict[str, Any]) -> list[str]:
    return [b.strip() for b in item.get("byline", "").split(";") if b.strip()]
