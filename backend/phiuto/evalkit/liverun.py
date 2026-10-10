"""The first live run's kit (docs/NEXT-STEPS-PLAN-2026-10-06.md, track A): what to label, what a run cost and how long it
took, and how good the delivered leads were — each stated with its n and an interval, never as a bare percentage.

Read-only and operator-only, like the rest of evalkit: it reads stored runs and writes only the sheet the operator asks
for. A label sheet names companies and the people found (it is the thing a human labels), so it is written with the
owner-only mode to a path the operator chooses; nothing here sends it anywhere.

What the numbers are, plainly:
* Spend is the meter's estimate from list prices (``config.PRICES_USD``), not the provider's bill; ``report`` compares it
  with the figure the operator reads off the provider's dashboard and says when they drift by more than :data:`DRIFT_LIMIT`.
* A precision is ``yes / (yes + no)`` over the rows a human labelled; ``n/a`` and blank rows are left out and counted.
* A gate is decided only over at least :data:`MIN_LABELLED` judged rows of its dial; below that it reads not met, with
  how many more rows it needs.
* Two labellers: a row counts only where they agree, the disagreements are counted apart, and Cohen's kappa, Gwet's AC1
  and the raw agreement are reported over the rows both labelled. The labels are trusted to measure anything when kappa
  is at least :data:`MIN_KAPPA`, or when AC1 is at least :data:`MIN_AC1` and they agree on at least
  :data:`MIN_AGREEMENT` of those rows: where nearly every answer is the same one, kappa collapses however well two
  people agree (the kappa paradox), and AC1 does not."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import os
import sys
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from ..config import USD_TO_EUR
from ..store import TERMINAL, Store
from .stats import cohen_kappa, wilson

# One column per dial the plan measures. For a REJECTED row ``company_fit`` is "this company does fit": a "y" there is a
# false reject (the recall proxy of the plan, since a full list of the market does not exist).
DIALS = ("company_fit", "person_correct", "route_on_page", "evidence_supports")
FIELDS = ["kind", "run_id", "lead_id", "company", "domain", "orgnr", "status", "person", "title", "person_evidence_url",
          "route_kind", "route_evidence_url", "why", *DIALS, "labeller", "notes"]
# the gates the plan sets for the golden audit: the LOWER bound of the interval, not the point estimate
GATES = {"company_fit": 0.70, "person_correct": 0.60}
# Two labellers are trusted when kappa says so, or when AC1 and the raw agreement both do. Kappa's chance term is the
# product of the two labellers' own shares, so when one answer dominates it nears 1 and kappa nears 0 whatever the
# agreement: 50 of 50 "fits" against 49 of 50 is 98 % agreement and a kappa of 0.0, while a worse pair passed.
MIN_KAPPA = 0.60
MIN_AC1 = 0.80
MIN_AGREEMENT = 0.90
# Below this many judged rows a dial's gate is not decided at all: 10 of 10 has a Wilson lower bound of 0.72 and "met" the
# 0.70 gate, while the plan sizes the audit at about 100 leads (review 2026-10-07). Per dial, counted as the gate counts.
MIN_LABELLED = 50
DRIFT_LIMIT = 0.05
_YES, _NO = {"y", "yes", "1", "true"}, {"n", "no", "0", "false"}


class UnknownRuns(ValueError):
    """Run ids asked for that the store does not hold, or holds unfinished. Said, never dropped: a mistyped id answered
    "wrote 0 row(s)" and ``"runs": 0`` with exit 0 (review 2026-10-07)."""


def _runs(store: Store, run_ids: Sequence[str] | None, *, need_result: bool = True) -> Iterator[dict[str, Any]]:
    """The finished runs asked for, newest first — all of them, read one at a time: a report over 50,001 runs held every
    parsed result at once (2.5 GB) for figures that need a few numbers of each (review 2026-10-07). ``need_result=False``
    keeps the ones that ended before their first snapshot (they left no cost record, but they did spend: the report counts
    them and says its figure is then a lower bound).

    A run asked for by id is read by its id, and with no ids every run the store holds is listed: this read the newest
    1000 only, so a kit over a bigger store dropped the oldest runs from its figures without a word, and an older run asked
    for by id came back as no run at all (review 2026-10-06). An id the store does not hold, or holds unfinished, raises
    :class:`UnknownRuns` naming each — before any run is read."""
    if run_ids:
        asked = {run_id: store.get_run(run_id) for run_id in dict.fromkeys(run_ids)}
        missing = [run_id for run_id, run in asked.items() if run is None]
        unfinished = [f"{run_id} ({run.get('status')})" for run_id, run in asked.items()
                      if run is not None and run.get("status") not in TERMINAL]
        if missing or unfinished:
            said = [f"not in this store: {', '.join(missing)}"] if missing else []
            said += [f"not finished: {', '.join(unfinished)}"] if unfinished else []
            raise UnknownRuns(f"--run-id names runs that cannot be read — {'; '.join(said)}. Nothing was read: check the "
                              "ids, and wait for a run to finish before it is labelled or reported.")
        found: Iterable[dict[str, Any] | None] = sorted(asked.values(), key=lambda run: str(run.get("created_at") or ""),
                                                         reverse=True)
    else:
        # list_runs takes a row count and has no "all": a count no store reaches is that. Its rows are a few short
        # columns each; a run's result is parsed only when the run is reached, and an unfinished one never
        found = (store.get_run(row["id"]) for row in store.list_runs(sys.maxsize) if row.get("status") in TERMINAL)
    return (run for run in found
            if run and run.get("status") in TERMINAL and (run.get("result") or not need_result))


def _first_url(evidence: Any) -> str:
    for e in evidence or []:
        if isinstance(e, dict) and e.get("url"):
            return str(e["url"])
    return ""


def label_rows(store: Store, run_ids: Sequence[str] | None = None, rejected: int = 0) -> list[dict[str, str]]:
    """One row per delivered lead of the chosen finished runs (all of them by default), blank where a human fills in,
    and up to ``rejected`` rows of the rejected set — a fixed, hash-ordered sample, so two people asked for the same
    sheet get the same companies and the order of the engine's own list cannot choose what is audited."""
    rows: list[dict[str, str]] = []
    pool: list[tuple[str, dict[str, str]]] = []
    for run in _runs(store, run_ids):
        result = run["result"]
        for lead in result.get("leads") or []:
            company, person = lead.get("company") or {}, lead.get("person") or {}
            route = person.get("contact_route") or {}
            rows.append({
                "kind": "lead", "run_id": run["id"], "lead_id": str(lead.get("id") or ""), "company": str(company.get("name") or ""),
                "domain": str(company.get("domain") or ""), "orgnr": str(company.get("orgnr") or ""),
                "status": str(lead.get("status") or ""), "person": str(person.get("name") or ""),
                "title": str(person.get("title") or ""), "person_evidence_url": _first_url(person.get("evidence")),
                "route_kind": str(route.get("kind") or ""), "route_evidence_url": _first_url([route.get("evidence")]),
                "why": " | ".join(str(w) for w in (lead.get("why") or [])[:3])[:600]})
        for gone in result.get("rejected") or []:
            if gone.get("reason_code") == "not_attempted":
                continue          # the budget, the clock or a refused key stopped the engine: a gap in coverage, not a judgement
            digest = hashlib.sha256(f"{run['id']}|{gone.get('domain') or gone.get('company_name')}".encode()).hexdigest()
            pool.append((digest, {"kind": "rejected", "run_id": run["id"], "lead_id": "", "company": str(gone.get("company_name") or ""),
                                  "domain": str(gone.get("domain") or ""), "status": str(gone.get("reason_code") or ""),
                                  "why": str(gone.get("reason") or "")[:600]}))
    rows.extend(row for _digest, row in sorted(pool, key=lambda item: item[0])[:max(0, rejected)])
    return [{field: row.get(field, "") for field in FIELDS} for row in rows]


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: str) -> str:
    """A cell a spreadsheet would run as a formula (``=HYPERLINK(...)``) is written with a leading apostrophe: company names,
    people and reasons come from web pages a stranger wrote."""
    return "'" + value if value.startswith(_FORMULA_START) else value


def _plain_cell(value: str) -> str:
    return value[1:] if len(value) > 1 and value[0] == "'" and value[1] in "=+-@\t\r" else value


def write_sheet(rows: Iterable[dict[str, str]], path: Path) -> int:
    """The sheet as UTF-8 CSV with a BOM (a spreadsheet then reads Å, ä and ö), mode 0600, never over an existing file."""
    path = Path(path).expanduser()
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for row in rows:
        writer.writerow({field: _safe_cell(str(value)) for field, value in row.items()})
        count += 1
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
            handle.write(buffer.getvalue())
    except BaseException:
        # a full disk or a kill half-way: the half sheet is removed, or the command that refuses to overwrite a sheet would
        # refuse the retry for a file nobody has labelled (it was ours, created a moment ago: O_EXCL)
        path.unlink(missing_ok=True)
        raise
    return count


# ── what a run cost and how long it took ─────────────────────────────────────

def _quantile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (position - low), 4)


def _spread(values: Sequence[float]) -> dict[str, Any]:
    return {"n": len(values), "median": _quantile(values, 0.5), "p90": _quantile(values, 0.9),
            "max": round(max(values), 4) if values else None}


def _call_stats(calls: dict[str, dict[str, Any]], runs: int) -> dict[str, Any]:
    """Per-attempt wall time and outcome over the runs whose result carries a call record (``RunResult.call_stats``): every
    attempt, so a retry counts again. Mean and slowest only — a seam's calls are timed in total, not one by one, so there
    is no median or p90 to quote. Time at the provider, whole-answer: the engine does not stream, so there is no
    time-to-first-token. A share is of ALL attempts, those that got no answer included."""
    attempts = sum(c["attempts"] for c in calls.values())
    totals: dict[str, int] = {}
    for cell in calls.values():
        for outcome, n in cell["outcomes"].items():
            totals[outcome] = totals.get(outcome, 0) + n
    seconds = sum(c["seconds"] for c in calls.values())
    return {
        "runs": runs, "attempts": attempts,
        "mean_s": round(seconds / attempts, 3) if attempts else None,
        "slowest_s": round(max((c["slowest_s"] for c in calls.values()), default=0.0), 3) if attempts else None,
        "outcomes": {o: {"n": n, "share": round(n / attempts, 4)} for o, n in sorted(totals.items(), key=lambda kv: -kv[1])},
        "seams": {seam: {"attempts": c["attempts"], "mean_s": round(c["seconds"] / c["attempts"], 3) if c["attempts"] else None,
                         "slowest_s": round(c["slowest_s"], 3), "outcomes": dict(sorted(c["outcomes"].items()))}
                  for seam, c in sorted(calls.items(), key=lambda kv: -kv[1]["seconds"])}}


def report(store: Store, run_ids: Sequence[str] | None = None, dashboard_usd: float | None = None) -> dict[str, Any]:
    """Cost, wall time, fetches and yield over the chosen finished runs: median, p90 and max with n — failed and capped
    runs stay in, because they spent money. ``dashboard_usd`` is what the provider's usage page shows for the same runs."""
    cost, seconds, fetches, delivered, qualifying, blocked = [], [], [], [], [], []
    per_seam: dict[str, dict[str, float]] = {}
    calls: dict[str, dict[str, Any]] = {}
    with_calls = runs = 0
    by_status: dict[str, int] = {}
    without_result: list[str] = []
    for run in _runs(store, run_ids, need_result=False):      # one parsed run at a time; only its numbers are kept
        runs += 1
        result = run.get("result") or {}
        by_status[run["status"]] = by_status.get(run["status"], 0) + 1
        if not result:
            without_result.append(run["id"])
            continue
        cost.append(float(result.get("total_cost_eur") or 0.0))
        seconds.append(float(result.get("elapsed_seconds") or 0.0))
        fetches.append(float(result.get("fetches") or 0))
        blocked.append(float(result.get("blocked") or 0))
        leads = result.get("leads") or []
        delivered.append(float(len(leads)))
        qualifying.append(float(sum(1 for lead in leads if lead.get("status") == "qualifying")))
        for line in result.get("costs") or []:
            cell = per_seam.setdefault(f"{line.get('seam')} [{line.get('model')}]",
                                       {"calls": 0, "searches": 0, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "est_eur": 0.0})
            for key in ("calls", "searches", "input_tokens", "cached_tokens", "output_tokens"):
                cell[key] += int(line.get(key) or 0)
            cell["est_eur"] = round(cell["est_eur"] + float(line.get("est_eur") or 0.0), 5)
        stats = [stat for stat in result.get("call_stats") or [] if isinstance(stat, dict)]
        with_calls += bool(stats)
        for stat in stats:
            cell = calls.setdefault(str(stat.get("seam")), {"attempts": 0, "seconds": 0.0, "slowest_s": 0.0, "outcomes": {}})
            cell["attempts"] += int(stat.get("attempts") or 0)
            cell["seconds"] += float(stat.get("seconds") or 0.0)
            cell["slowest_s"] = max(cell["slowest_s"], float(stat.get("slowest_s") or 0.0))
            for outcome, n in (stat.get("outcomes") or {}).items():
                cell["outcomes"][str(outcome)] = cell["outcomes"].get(str(outcome), 0) + int(n or 0)
    total_eur, total_qualifying = sum(cost), sum(qualifying)
    out: dict[str, Any] = {
        "runs": runs, "by_status": by_status, "cost_eur": _spread(cost), "seconds": _spread(seconds),
        "fetches": _spread(fetches), "blocked": _spread(blocked), "delivered_leads": _spread(delivered),
        "qualifying_leads": _spread(qualifying), "total_cost_eur": round(total_eur, 4),
        "runs_without_result": without_result,
        "cost_is_lower_bound": bool(without_result),      # a run that ended before its first snapshot left no cost record
        "cost_per_qualifying_lead_eur": round(total_eur / total_qualifying, 4) if total_qualifying else None,
        "qualifying_leads_total": int(total_qualifying),
        "seams": dict(sorted(per_seam.items(), key=lambda kv: -kv[1]["est_eur"])),
        "call_stats": _call_stats(calls, with_calls),
        "note": "Estimates from list prices, not the provider's bill. Failed and capped runs are included. Quote n with every figure."}
    if dashboard_usd is not None:
        meter_usd = total_eur / USD_TO_EUR
        usable = math.isfinite(dashboard_usd) and dashboard_usd > 0
        drift = (meter_usd - dashboard_usd) / dashboard_usd if usable else None
        out["meter_vs_dashboard"] = {
            "meter_usd": round(meter_usd, 4), "dashboard_usd": dashboard_usd,
            "drift": None if drift is None else round(drift, 4),
            "blocks_next_step": drift is None or abs(drift) > DRIFT_LIMIT}
    return out


# ── how good the delivered leads were ────────────────────────────────────────

def _verdict(cell: str) -> bool | None:
    word = (cell or "").strip().lower()
    return True if word in _YES else False if word in _NO else None


def _gwet_ac1(a: Sequence[str], b: Sequence[str]) -> float:
    """Gwet's AC1 (2008) between two labellers answering ``y`` or ``n``: agreement beyond chance, with chance taken as
    ``2·π·(1 − π)`` where π is the share of ``y`` over both labellers' answers. That term is at most 0.5 and small when one
    answer dominates — kappa's is then near 1 — so a near-unanimous pair is not scored as agreeing by chance."""
    if len(a) != len(b) or not a:
        raise ValueError("two equally long, non-empty label lists are needed")
    observed = sum(x == y for x, y in zip(a, b)) / len(a)
    share = (list(a).count("y") + list(b).count("y")) / (2 * len(a))
    chance = 2 * share * (1 - share)
    return (observed - chance) / (1 - chance)


def score(sheets: Sequence[Sequence[dict[str, str]]]) -> dict[str, Any]:
    """Precision per dial with its Wilson interval, over the rows the labellers agree on; kappa, AC1 and the raw agreement
    between two labellers, and whether their labels are trusted; the false-reject rate of the rejected sample; and whether
    the plan's gates are met on the lower bound — never on fewer than :data:`MIN_LABELLED` judged rows."""
    if not sheets:
        raise ValueError("at least one labelled sheet is needed")
    out: dict[str, Any] = {"labellers": len(sheets), "dials": {}}
    keyed: list[dict[tuple[str, str, str, str], dict[str, str]]] = []
    for sheet in sheets:
        keyed.append({(r.get("kind", ""), r.get("run_id", ""), r.get("lead_id", ""), r.get("domain") or r.get("company", "")): r
                      for r in sheet})
    keys = sorted(set().union(*keyed))
    for dial in DIALS:
        for kind in ("lead", "rejected"):
            if kind == "rejected" and dial != "company_fit":
                continue
            yes = no = disputed = unlabelled = 0
            a_votes: list[str] = []
            b_votes: list[str] = []
            for key in (k for k in keys if k[0] == kind):
                votes = [_verdict(sheet[key].get(dial, "")) for sheet in keyed if key in sheet]
                counted = [v for v in votes if v is not None]
                if not counted or len(votes) < len(keyed) or len(counted) < len(votes):
                    unlabelled += 1           # nobody labelled it, or one labeller did and the other left it blank or n/a
                elif len(set(counted)) > 1:
                    disputed += 1
                elif counted[0]:
                    yes += 1
                else:
                    no += 1
                if len(keyed) >= 2 and key in keyed[0] and key in keyed[1]:
                    va, vb = _verdict(keyed[0][key].get(dial, "")), _verdict(keyed[1][key].get(dial, ""))
                    if va is not None and vb is not None:
                        a_votes.append("y" if va else "n")
                        b_votes.append("y" if vb else "n")
            n = yes + no
            cell: dict[str, Any] = {"yes": yes, "no": no, "n": n, "disputed": disputed, "unlabelled": unlabelled}
            if n:
                low, high = wilson(yes, n)
                cell.update({"rate": round(yes / n, 4), "wilson_95": [round(low, 4), round(high, 4)]})
            if a_votes:
                try:
                    cell["kappa"] = round(cohen_kappa(a_votes, b_votes), 4)
                    cell["kappa_n"] = len(a_votes)
                    cell["kappa_trusted"] = cell["kappa"] >= MIN_KAPPA
                    cell["agreement"] = round(sum(x == y for x, y in zip(a_votes, b_votes)) / len(a_votes), 4)
                    cell["ac1"] = round(_gwet_ac1(a_votes, b_votes), 4)
                    cell["labels_trusted"] = cell["kappa_trusted"] or (cell["ac1"] >= MIN_AC1
                                                                       and cell["agreement"] >= MIN_AGREEMENT)
                except ValueError:
                    pass
            name = dial if kind == "lead" else "false_reject_rate (rejected sample, company_fit = y)"
            if kind == "lead" and dial in GATES:
                # the lower bound of the rate over EVERY row both labellers judged — a disputed row counts against it — and,
                # with two labellers, only when their agreement is good enough to measure anything (kappa, or AC1 with the
                # raw agreement where one answer dominates). A dial nobody has judged yet says so too: "gate_met: false",
                # as the runbook promises, and not a cell with no verdict in it (review 2026-10-07)
                judged = yes + no + disputed
                cell["gate_lower_bound"] = GATES[dial]
                if judged:
                    low_all, _high = wilson(yes, judged)
                    cell["wilson_95_with_disputed"] = round(low_all, 4)
                trusted = len(keyed) < 2 or bool(cell.get("labels_trusted"))
                if judged < MIN_LABELLED:
                    # too few rows to decide the gate either way, whatever the bound says: said, with how many more it needs
                    cell.update(gate_met=False, reason=f"n below {MIN_LABELLED}", rows_needed=MIN_LABELLED - judged)
                else:
                    cell["gate_met"] = bool(trusted and low_all >= GATES[dial])
            out["dials"][name] = cell
    return out


def read_sheet(path: Path) -> list[dict[str, str]]:
    """A labelled sheet as rows. A spreadsheet in a Swedish locale saves with ``;`` or a tab: the delimiter is read from the
    header line, and a header that lacks ``kind`` or every dial column is refused rather than scored as nothing.

    Parsed strictly: a stray ``"`` typed at the start of a cell opens a quoted cell, and a lenient parser lets that cell
    run on through every row below it — 59 rows read as 1, scored without a word (review 2026-10-06). Such a sheet, and a
    cell past the parser's size limit, is refused as a ``ValueError`` naming the line, which the command prints."""
    with Path(path).expanduser().open(encoding="utf-8-sig", newline="") as handle:
        header = handle.readline()
        handle.seek(0)
        delimiter = max((",", ";", "\t"), key=header.count)
        reader = csv.DictReader(handle, delimiter=delimiter, strict=True)
        try:
            rows = [{k: _plain_cell(v or "") for k, v in row.items() if k is not None} for row in reader]
        except csv.Error as exc:
            # DictReader.line_num still counts the lines up to the last row it read whole: the bad one starts after them
            raise ValueError(f"{path} could not be read as a label sheet: the row that starts on line "
                             f"{reader.line_num + 1} is not well-formed CSV ({exc}). A quote mark at the start of a cell "
                             "opens a quoted cell that runs on into the rows below it: remove the quote mark or write it "
                             "twice (\"\"), then score again.") from None
    columns = set(rows[0]) if rows else {c.strip() for c in header.split(delimiter)}
    if "kind" not in columns or not columns & set(DIALS):
        raise ValueError(f"{path} is not a Phiuto label sheet: its header has no 'kind' column and none of {', '.join(DIALS)}")
    return rows
