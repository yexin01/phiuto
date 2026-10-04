"""Gate G1 for France (``registers_fr``): does the register's filter reach every company, or is a material part of
them filed under a legal-form code the filter cannot ask for?  ONE operator script, run by a human, counts only.

The question. The API Recherche d'entreprises accepts 260 four-digit legal-form codes in ``nature_juridique``
(``fixtures/extras/registers_fr/nature_juridique_accepted.json``, copied from its own HTTP 400). The register asks
for 81 of them (``registers_fr_codes.json``). The list holds neither ``5498`` (SARL unipersonnelle) nor ``5720``
(SAS à associé unique), so a company the API files under one of them can never be asked for: it is missing from
``count`` and ``enumerate`` and nothing says so. Small-company ideal customers (INSEE bands 01-12) are mostly EURL
and SASU, so this matters exactly where the offline evidence is thinnest. What is missing is the answer to one
question, and only the live API can give it.

Why not a sample of rows. The first version of this probe read 25 rows of one cell in unknown order. If 5 % of the
cell were 5720 that sample shows none of them 28 % of the time (0.95 ** 25), and the non-employer band ``NN``, where
one-person companies sit, was not looked at at all. So this asks for EXACT COUNTS, per cell (NAF subclass x INSEE
band x département), four requests each, always with ``est_entrepreneur_individuel=false`` (no sole trader is ever
counted) and always ``per_page=1``, and it reads ``total_results`` and nothing else:

* ``all``   — active companies, no legal-form filter;
* ``table`` — the 81 forms the register asks for: exactly the register's own request for that cell;
* ``rest``  — the 179 forms the API accepts and the register leaves out (associations, civil companies, public
  bodies …), in two requests: the counts add up because the two lists are disjoint.

``all - table`` is what the register's universe leaves out of the cell in any way (the number a plain subtraction
gives). ``all - table - rest`` — ``unlisted`` — is what is filed under a code that NONE of the 260 covers: the
companies the filter cannot ask for, 5498 and 5720 among them. That is the gap; ``share = unlisted / all``.

Traps the verdict refuses (each has a test):

* **The API stops counting at 10 000.** A national ``NN`` cell of a popular NAF is over that, so ``all`` and
  ``table`` both read 10 000 and their difference reads ZERO. A capped cell is not evidence; the default plan
  narrows every cell to one département (33, Gironde), and ``--departement`` picks another.
* A cell with fewer than ``MIN_CELL`` companies says little about a share; a failed, malformed or inconsistent
  count (the index moved between two requests) is not evidence; fewer than ``MIN_EVIDENCE`` exact cells, or none in
  ``NN``, is "inconclusive" — never "closed".
* The verdict is recomputed from the raw counts each time (``verdict``, ``recorded_verdict``): a hand-edited
  "closed" in the recorded file is refused.

Decision table (thresholds are Phiuto's choice in place of a founder decision, in the report):

===================== ==================================================================== =========================
verdict               meaning                                                              gate G1
===================== ==================================================================== =========================
``closed``            every exact cell has ``unlisted == 0``                               closed
``closed_with_residual`` ``unlisted > 0`` but at most 1 % of the cell in EVERY exact cell   closed (share recorded)
``contingency``       some exact cell has more than 1 % unlisted                           OPEN: build the design
``inconclusive``      too few exact cells, or none in ``NN``                               OPEN: run again, narrower
===================== ==================================================================== =========================

Running it (48 requests at least one second apart, about a minute; the host is the API's, keyless)::

    cd backend
    .venv/bin/python tests/fixtures/extras/registers_fr/probe_legal_forms.py --dry-run     # prints the 48 URLs
    .venv/bin/python tests/fixtures/extras/registers_fr/probe_legal_forms.py \\
        --out tests/fixtures/extras/registers_fr/legal_form_probe_result.json

Exit status: 0 the gate is closed, 1 it is open, 2 a usage error. Then write the ADR: date, départements, NAFs, the
counts (the JSON), the verdict. The G1 gate test in ``tests/test_registers_fr.py`` reads that JSON and passes when
it closes the gate. The script asks for no person and no company name: the one row a ``per_page=1`` answer carries
is dropped unread. It makes no request in ``--dry-run``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[4]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

import httpx  # noqa: E402

from phiuto import registers_fr as fr  # noqa: E402
from phiuto.apiclient import ApiClient, ApiUnavailable  # noqa: E402
from phiuto.registers_fr import RechercheEntreprises  # noqa: E402

PROBE_UA = "phiuto-dev-verification/0.1 (+https://phiuto.com)"
SEARCH_HOST = "recherche-entreprises.api.gouv.fr"
NAFS = ("62.01Z", "70.22Z", "73.11Z")       # programming, business consulting, advertising: where one-person firms sit
BANDS = ("NN", "00", "01", "02")            # non-employer units, then the smallest employers
DEPARTEMENTS = ("33",)                       # one département keeps a cell under the API's 10 000 ceiling
CHUNK = 90                                   # legal forms per request: 88 answered live
MAX_REQUESTS = 60                            # planned requests AND the hard stop, retries included
MIN_INTERVAL_S = 1.0                         # the brief: at least a second apart
RETRY_PAUSE_S = 3.0
TIMEOUT_S = 15.0
MIN_CELL = 100                               # companies: a smaller cell is shown, never used
MIN_EVIDENCE = 6                             # exact cells the verdict needs
REQUIRED_BAND = "NN"                         # where one-person companies sit: no evidence there, no verdict
TRIVIAL_SHARE = 0.01                         # an unlisted share up to this is a note, above it is a design change
COUNT_KEYS = ("all", "table", "rest")
FIXTURES = Path(__file__).resolve().parent
_DEPARTEMENT = re.compile(r"[0-9]{2,3}|2[AB]")
ACTIONS = {
    "closed": "Nothing is filed under a code the filter cannot ask for in any exact cell. G1 is closed: record the "
              "date and the counts in an ADR; change nothing.",
    "closed_with_residual": "A small share is filed under a code the filter cannot ask for. G1 is closed: record the "
                            "date, the counts and the share in an ADR; the scope note keeps its EURL / SASU clause.",
    "contingency": "A material share is filed under a code the filter cannot ask for. G1 stays OPEN: build the "
                   "contingency design (report, Residual risks) BEFORE France is switched on.",
    "inconclusive": "The counts cannot say. G1 stays OPEN: run again with other NAFs or another département "
                    "(--nafs, --departement); a capped cell needs a smaller one.",
}


# ── the two lists of legal forms ─────────────────────────────────────────────────────────────────────────────────

def accepted() -> tuple[str, ...]:
    """The 260 legal forms the API accepts, in the order its own message lists them."""
    data = json.loads((FIXTURES / "nature_juridique_accepted.json").read_text(encoding="utf-8"))
    return tuple(str(c) for c in data["codes"])


def rest_chunks() -> tuple[tuple[str, ...], ...]:
    """The accepted forms the register does NOT ask for, in requests of at most :data:`CHUNK` codes. Disjoint from
    the register's own 81 and from each other, so the counts over them add up."""
    table = set(fr.codes().legal_forms)
    rest = tuple(c for c in accepted() if c not in table)
    return tuple(rest[i:i + CHUNK] for i in range(0, len(rest), CHUNK))


# ── the plan: cells and the requests of one cell ─────────────────────────────────────────────────────────────────

def plan(nafs: tuple[str, ...] = NAFS, bands: tuple[str, ...] = BANDS,
         departements: tuple[str, ...] = DEPARTEMENTS) -> list[tuple[str, str, str]]:
    """``(naf, band, département)`` cells; a département of ``""`` is the whole country."""
    return [(n, b, d) for n in nafs for b in bands for d in departements]


def requests_needed(cells: list[tuple[str, str, str]]) -> int:
    return len(cells) * (2 + len(rest_chunks()))


def cell_requests(reg: RechercheEntreprises, naf: str, band: str, departement: str) -> dict[str, dict[str, Any]]:
    """The four requests of one cell. ``table`` is the register's OWN request for it (``reg._params``: the probe asks
    the question production asks) plus the two filters only a probe needs; ``all`` is the same without the legal-form
    filter; each ``restN`` swaps in one chunk of the forms the register leaves out."""
    base = reg._params((naf,), (band,), page=1, per_page=1, siege=False)
    base["est_entrepreneur_individuel"] = "false"
    if departement:
        base["departement"] = departement
    out = {"all": {k: v for k, v in base.items() if k != "nature_juridique"}, "table": base}
    for i, chunk in enumerate(rest_chunks()):
        out[f"rest{i}"] = dict(base, nature_juridique=",".join(chunk))
    return {k: out[k] for k in ("all", "table", *(f"rest{i}" for i in range(len(rest_chunks()))))}


# ── asking ───────────────────────────────────────────────────────────────────────────────────────────────────────

async def _count(api: ApiClient, params: dict[str, Any], pause: float) -> tuple[int | None, bool]:
    """``(total_results, rate_limited)``: the count, or ``None``. A 429 is retried once after ``pause``; a second one
    says the run should stop (``True``). Anything unexpected in the answer is a failed count, never a zero."""
    for attempt in (0, 1):
        try:
            data = await api.get_json(fr.SEARCH_URL, params, timeout_s=TIMEOUT_S)
        except ApiUnavailable as exc:
            if exc.status == 429:
                if attempt == 0:
                    await asyncio.sleep(pause)
                    continue
                return None, True
            return None, False
        except RecursionError:
            return None, False
        total = data.get("total_results") if isinstance(data, dict) else None
        return (total if type(total) is int and total >= 0 else None), False
    return None, True


async def run(api: ApiClient, cells: list[tuple[str, str, str]], *, pause: float = RETRY_PAUSE_S,
              max_requests: int = MAX_REQUESTS) -> list[dict[str, Any]]:
    """Ask for every cell's counts. Raises ``ValueError`` BEFORE the first request when the plan is over the request
    cap. A cell ends at its first failed count; a second 429, or ``max_requests`` requests spent, ends the run: the
    cells left are recorded as failed and cost nothing. Returns raw records (``naf``, ``band``, ``departement``,
    ``all``, ``table``, ``rest`` — counts, ``None`` for a failed one): no name, no row."""
    if requests_needed(cells) > max_requests:
        raise ValueError(f"the plan needs {requests_needed(cells)} requests, over the request cap of {max_requests}")
    reg = RechercheEntreprises(api)
    start, stop = api.calls, False
    records: list[dict[str, Any]] = []
    for naf, band, departement in cells:
        record: dict[str, Any] = {"naf": naf, "band": band, "departement": departement,
                                  "all": None, "table": None, "rest": None}
        counts: dict[str, int] = {}
        if not stop:
            for name, params in cell_requests(reg, naf, band, departement).items():
                if api.calls - start >= max_requests:
                    stop = True
                    break
                n, rate_limited = await _count(api, params, pause)
                if n is None:
                    stop = rate_limited
                    break
                counts[name] = n
            else:
                record.update(all=counts["all"], table=counts["table"],
                              rest=sum(v for k, v in counts.items() if k.startswith("rest")))
        records.append(record)
    return records


# ── reading the counts ───────────────────────────────────────────────────────────────────────────────────────────

def _number(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None          # a bool, a float, a string is no count


def measure(record: Any) -> dict[str, Any]:
    """One cell as the verdict reads it, derived from the RAW counts only (a derived field in the record is ignored).
    ``status``: ``ok``; ``failed`` (a count is missing or not a count); ``capped`` (a count reached the API's 10 000
    ceiling, so it is a floor and any difference of floors is meaningless); ``inconsistent`` (the parts add up to more
    than the whole: the index moved between two requests)."""
    rec = record if isinstance(record, dict) else {}
    total, table, rest = (_number(rec.get(k)) for k in COUNT_KEYS)
    out: dict[str, Any] = {"naf": str(rec.get("naf", "")), "band": str(rec.get("band", "")),
                           "departement": str(rec.get("departement", "")), "all": total, "table": table, "rest": rest,
                           "outside_table": None, "unlisted": None, "share": None, "status": "failed"}
    if total is None or table is None or rest is None:
        return out
    out["outside_table"] = total - table
    if max(total, table, rest) >= fr.TOTAL_CAP:
        out["status"] = "capped"
    elif total - table - rest < 0:
        out["status"] = "inconsistent"
    else:
        out.update(unlisted=total - table - rest, share=(total - table - rest) / total if total else 0.0, status="ok")
    return out


def verdict(records: Any) -> dict[str, Any]:
    """``{verdict, gate_closed, evidence_cells, worst_share, pooled_share, reasons}`` — see the decision table in the
    module docstring. Never raises, and never closes on what it cannot read."""
    cells = [measure(r) for r in (records if isinstance(records, list) else [])]
    evidence = [c for c in cells if c["status"] == "ok" and c["all"] >= MIN_CELL]
    statuses = ", ".join(f"{n} {s}" for s, n in sorted(Counter(c["status"] for c in cells).items())) or "no cells"
    result: dict[str, Any] = {"verdict": "inconclusive", "gate_closed": False, "evidence_cells": len(evidence),
                              "worst_share": None, "pooled_share": None, "reasons": []}
    if len(evidence) < MIN_EVIDENCE:
        result["reasons"].append(f"only {len(evidence)} exact cells hold {MIN_CELL}+ companies "
                                 f"({MIN_EVIDENCE} are needed; cells: {statuses})")
        return result
    if REQUIRED_BAND not in {c["band"] for c in evidence}:
        result["reasons"].append(f"no exact cell in band {REQUIRED_BAND}, the non-employer band where one-person "
                                 f"companies sit (cells: {statuses})")
        return result
    worst = max(c["share"] for c in evidence)
    everything = sum(c["all"] for c in evidence)
    result.update(worst_share=worst, pooled_share=sum(c["unlisted"] for c in evidence) / everything)
    if worst > TRIVIAL_SHARE:
        bad = [c for c in evidence if c["share"] > TRIVIAL_SHARE]
        result["verdict"] = "contingency"
        result["reasons"].append(f"{len(bad)} cells have more than {TRIVIAL_SHARE:.0%} filed under a code the filter "
                                 f"cannot ask for (worst {worst:.1%})")
    elif worst > 0:
        result.update(verdict="closed_with_residual", gate_closed=True)
        result["reasons"].append(f"at most {worst:.2%} of an exact cell is filed under a code the filter cannot ask for")
    else:
        result.update(verdict="closed", gate_closed=True)
        result["reasons"].append(f"nothing is filed under a code the filter cannot ask for in {len(evidence)} exact cells")
    return result


def recorded_verdict(path: Path) -> str:
    """The verdict of a recorded result file, RECOMPUTED from its raw counts: ``absent``, ``invalid`` (not a result
    file), ``forged`` (the file states a verdict its own counts do not give), or the verdict."""
    path = Path(path)
    if not path.exists():
        return "absent"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "invalid"
    if not isinstance(data, dict) or not isinstance(data.get("cells"), list):
        return "invalid"
    computed = verdict(data["cells"])["verdict"]
    stored = data.get("verdict")
    return computed if isinstance(stored, dict) and stored.get("verdict") == computed else "forged"


# ── the command ──────────────────────────────────────────────────────────────────────────────────────────────────

def render(records: list[dict[str, Any]], result: dict[str, Any]) -> str:
    lines = [f"{'NAF':7} {'band':4} {'dep':4} {'all':>7} {'table':>7} {'rest':>6} {'outside':>8} {'unlisted':>8} "
             f"{'share':>7}  status"]
    cells = [measure(r) for r in records]
    for c in cells:
        share = "" if c["share"] is None else f"{c['share']:.2%}"
        lines.append(f"{c['naf']:7} {c['band']:4} {c['departement'] or 'all':4} {_show(c['all'])} {_show(c['table'])} "
                     f"{_show(c['rest'], 6)} {_show(c['outside_table'], 8)} {_show(c['unlisted'], 8)} {share:>7}  "
                     f"{c['status']}{'' if c['all'] is None or c['all'] >= MIN_CELL else ' (small: not used)'}")
    for band in dict.fromkeys(c["band"] for c in cells):
        ok = [c for c in cells if c["band"] == band and c["status"] == "ok" and c["all"] >= MIN_CELL]
        if ok:
            lines.append(f"band {band}: {sum(c['unlisted'] for c in ok)} of {sum(c['all'] for c in ok)} companies "
                         f"unlisted in {len(ok)} exact cells")
    lines += ["", f"verdict: {result['verdict']}  (gate G1 {'closed' if result['gate_closed'] else 'OPEN'})",
              *[f"  - {reason}" for reason in result["reasons"]], "", ACTIONS[result["verdict"]]]
    return "\n".join(lines)


def _show(value: int | None, width: int = 7) -> str:
    return f"{'-' if value is None else value:>{width}}"


def _pick(parser: argparse.ArgumentParser, flag: str, text: str, valid: Any, *, pattern: re.Pattern[str] | None = None,
          none_ok: bool = False) -> tuple[str, ...]:
    """A comma list, each item checked against what the API accepts: nothing else can reach a request."""
    items = tuple(dict.fromkeys(i.strip().upper() for i in text.split(",")))
    if none_ok and items == ("NONE",):
        return ("",)
    for item in items:
        if not (pattern.fullmatch(item) if pattern else item in valid):
            parser.error(f"{flag}: {item!r} is not a value the API accepts here")
    return items


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="probe_legal_forms.py", description="Gate G1: exact legal-form counts.")
    parser.add_argument("--nafs", default=",".join(NAFS), help="NAF rév. 2 subclasses, e.g. 62.01Z,70.22Z")
    parser.add_argument("--bands", default=",".join(BANDS), help="INSEE head-count bands: NN,00,01,02 …")
    parser.add_argument("--departement", default=",".join(DEPARTEMENTS),
                        help="départements to count in, or 'none' for the whole country (over the API's 10 000 "
                             "ceiling for a popular NAF: such a cell is reported as capped, never as a zero)")
    parser.add_argument("--out", help="write the raw counts and the verdict here (JSON)")
    parser.add_argument("--dry-run", action="store_true", help="print the URLs and make no request")
    return parser


def main(argv: list[str] | None = None, *, transport: httpx.AsyncBaseTransport | None = None,
         interval_s: float = MIN_INTERVAL_S) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    nafs = _pick(parser, "--nafs", args.nafs, fr.codes().naf)
    bands = _pick(parser, "--bands", args.bands, fr.codes().tranches)
    departements = _pick(parser, "--departement", args.departement, None, pattern=_DEPARTEMENT, none_ok=True)
    cells = plan(nafs, bands, departements)
    need = requests_needed(cells)
    if need > MAX_REQUESTS:
        parser.error(f"{len(cells)} cells need {need} requests, over the request cap of {MAX_REQUESTS}")
    out = Path(args.out) if args.out else None
    if out is not None and not out.parent.is_dir():
        parser.error(f"--out: {out.parent} is not a directory")
    if args.dry_run:
        reg = RechercheEntreprises(None)                                       # type: ignore[arg-type] # _params only
        for naf, band, departement in cells:
            for params in cell_requests(reg, naf, band, departement).values():
                print(httpx.URL(fr.SEARCH_URL, params=params))
        print(f"\n{need} requests ({len(cells)} cell{'s' if len(cells) != 1 else ''} x {2 + len(rest_chunks())}); "
              "none made (--dry-run)")
        return 0

    async def go() -> tuple[list[dict[str, Any]], int]:
        api = ApiClient({SEARCH_HOST}, user_agent=PROBE_UA, min_interval_s=interval_s, transport=transport)
        try:
            return await run(api, cells, pause=RETRY_PAUSE_S if transport is None else 0.0), api.calls
        finally:
            await api.aclose()

    records, calls = asyncio.run(go())
    result = verdict(records)
    print(render(records, result))
    if out is not None:
        out.write_text(json.dumps({"probed": datetime.now(timezone.utc).date().isoformat(), "user_agent": PROBE_UA,
                                   "requests": calls, "cells": records, "verdict": result}, indent=1) + "\n",
                       encoding="utf-8")
        print(f"\ncounts written to {out}")
    return 0 if result["gate_closed"] else 1


if __name__ == "__main__":
    sys.exit(main())
