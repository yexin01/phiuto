"""Cost per qualified lead over the runs a store holds — the economics north star (``identity/08``),
stated with its denominator, its n, its window and the versions behind it (spec 2026-09-24 §7).

Read-only, operator-only, aggregates only: nothing here names a company or a person, so the summary
can be printed on the host without copying a tenant's results anywhere.

What the numbers are, plainly:
* Spend is the meter's *estimate* from list prices, not the provider's bill, and it is a **lower
  bound**: every finished run counts — failed, cancelled and interrupted ones too, because they spent
  money — but a run that stopped before its first snapshot left no cost record at all
  (``runs_without_cost_record``).
* The denominator is the qualifying leads those same finished runs delivered.
* Live runs (queued, running, awaiting the seller) are left out: their spend is not final.
* Per-lead attribution (``Meter.by_scope``) reaches stored runs only once the run result carries it
  (after plan A); until then this divides what the runs spent by what they delivered."""

from __future__ import annotations

from typing import Any

from ..store import TERMINAL, Store
from .versions import manifest

DENOMINATOR = ("qualifying leads delivered by finished runs: a named owner of the problem with a work "
               "contact route the employer published (identity/02); unreachable and company-only leads "
               "are not counted")
MIN_N = 30          # below this many qualifying leads the ratio is reported as insufficient data


def summarise(store: Store, limit: int = 1000) -> dict[str, Any]:
    rows = store.list_runs(limit)
    finished = [r for r in (store.get_run(row["id"]) for row in rows) if r and r.get("status") in TERMINAL]
    costed = [r for r in finished if r.get("result")]
    by_status: dict[str, dict[str, float]] = {}
    for r in costed:
        cell = by_status.setdefault(r["status"], {"runs": 0, "spend_eur": 0.0})
        cell["runs"] += 1
        cell["spend_eur"] = round(cell["spend_eur"] + float(r["result"].get("total_cost_eur") or 0.0), 4)
    spent = sum(cell["spend_eur"] for cell in by_status.values())
    statuses = [lead.get("status") for r in costed for lead in (r["result"].get("leads") or [])]
    qualifying = statuses.count("qualifying")
    by_seam: dict[str, float] = {}
    for r in costed:
        for line in r["result"].get("costs") or []:
            by_seam[line["seam"]] = round(by_seam.get(line["seam"], 0.0) + float(line.get("est_eur") or 0.0), 4)
    created = sorted(str(r.get("created_at") or "") for r in finished if r.get("created_at"))
    return {
        "runs": len(finished),
        "runs_by_status": by_status,
        "runs_without_cost_record": len(finished) - len(costed),
        "estimated_spend_eur": round(spent, 4),
        "spend_is_lower_bound": True,
        "qualifying": qualifying,
        "named": qualifying + statuses.count("unreachable"),
        "company_only": statuses.count("company_only"),
        "cost_per_qualifying_eur": round(spent / qualifying, 4) if qualifying else None,
        "denominator": DENOMINATOR,
        "insufficient_data": qualifying < MIN_N,
        "min_n": MIN_N,
        "window": {"from": created[0] if created else None, "to": created[-1] if created else None},
        "truncated": len(rows) == limit,
        "by_seam_eur": dict(sorted(by_seam.items(), key=lambda kv: -kv[1])),
        "basis": "estimates from list prices (config.PRICES_USD); not reconciled against the provider's bill",
        # the code that ran those numbers is not necessarily this code: the stamp says what READ them
        "read_by": manifest(),
    }
