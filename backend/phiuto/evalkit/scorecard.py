"""Scorecards: what a set of finished runs delivered, in numbers two versions of the engine can be compared on
(docs/adr/0028). Built from stored results and the seller's marks, or from a ``liverun`` report. Code only: no model,
no network, and nothing is written to the workspace.

What the numbers are:

* **Labels** come from the seller's marks (``outcomes.label``): a meeting, opportunity or win says the company fitted,
  ``bad_fit`` that it did not. A label about a company follows it into any run made for the same seller, so a run made
  after a change is judged on what the seller said about an earlier one. An unmarked company is not a good one: it is
  unknown.
* **A claim** is one criterion verdict or one signal of a delivered lead: *stated* when a verbatim quote or a register
  record carries it, *inferred* when it was decided without one, *unknown* when it could not be decided.
* **Cases** are what the ratchet pairs: per labelled company, was the behaviour right? A company that fitted is right
  when delivered. One that did not fit is right only when a criterion rejected it: a company merely absent, excluded
  by name or unreadable earns no credit. A case is a hash of the seller's and the company's domains, never a name.
  A labelled company that runs of the card turned away unjudged, as already known or as excluded by the seller, and
  that no run of the card judged, is listed as ``unjudged``: whether the engine would have found it cannot be told.
* **A card records the marks it was built with** (``labels``: hashes and yes/no). Marks arrive all the time, so two
  cards built on different days can differ although the runs do not; the ratchet then compares nothing that rests on
  a mark. Build both cards from the same database after the last mark.
* **A company the workspace already knew** (delivered by an earlier run, or marked, dismissed or snoozed: docs/adr/0024)
  is turned away before anything judges it, so it is no case of that run, and neither is one on the seller's exclusion
  list. A run made to be compared with an earlier one of the same workspace is started with ``include_seen``, or the
  companies it should be judged on are not in it."""

from __future__ import annotations

import hashlib
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..calibration import brier, ece
from ..marks import judgements
from ..outcomes import label
from .liverun import _quantile
from .stats import wilson

KIND, SCHEMA = "scorecard", 2          # 2: a card records the marks it was built with
DEFAULT_K = 10
GOOD, BAD = "good_delivered", "bad_kept_out"
# turned away before anything looked at whether it fits: the workspace already knew it, or the seller's list names it
LEFT_OUT = frozenset({"already_delivered", "already_known", "excluded_by_seller"})
# a company the engine never judged: those, one it ran out of goal, money or time for, or met again under another domain
NOT_A_JUDGEMENT = LEFT_OUT | {"not_attempted", "duplicate"}


@dataclass
class LeadMarks:
    """What a seller's marks on one lead say about its two testable dials; None where they say nothing."""

    company_fit: bool | None = None
    person: bool | None = None
    order: int = 0              # of the mark that last spoke about the company: the latest word wins


@dataclass(frozen=True)
class Labels:
    leads: Mapping[tuple[str, str], LeadMarks] = field(default_factory=dict)     # (run_id, lead_id)
    companies: Mapping[tuple[str, str], bool] = field(default_factory=dict)      # (seller, domain) -> did it fit
    unplaced: int = 0           # marked leads whose run keeps no result any more (swept) or never held them
    sellers: Mapping[tuple[str, str], str] = field(default_factory=dict)   # (run_id, lead_id) -> whose run it was


def lead_marks(rows: Iterable[tuple[str, str, str]]) -> dict[tuple[str, str], LeadMarks]:
    """The label reader: ``(run_id, lead_id, mark)`` rows in the order they were made, folded per lead as the app folds
    them (``marks.judgements``). A mark that says nothing about a dial (``lost``, ``contact``) leaves what an earlier one
    said; an empty mark, or the history's event that takes a mark back, takes the lead's marks back."""
    rows = list(rows)
    out: dict[tuple[str, str], LeadMarks] = {}
    for key, said in judgements((*row, order) for order, row in enumerate(rows)).items():
        held = out[key] = LeadMarks()
        if (at := said.get("company_fit")) is not None:
            held.company_fit, held.order = label("company_fit", rows[at][2]), at
        if (at := said.get("person_identification")) is not None:
            held.person = label("person_identification", rows[at][2])
    return out


def labels_of(rows: Iterable[tuple[str, str, str]], runs: Iterable[Mapping[str, Any]]) -> Labels:
    """The marks, and what they say about companies. ``runs`` are the ones the marked leads came from: a mark names a
    lead, and only its run's result says which company that was."""
    marked = lead_marks(rows)
    placed: dict[tuple[str, str], tuple[str, str]] = {}         # marked lead -> (seller, domain)
    sellers: dict[tuple[str, str], str] = {}
    for run in runs:
        for lead in _dicts(_dict(run.get("result")).get("leads")):
            key = (str(run.get("id")), str(lead.get("id")))
            if key in marked:
                sellers[key] = _seller(run)
                if domain := _domain(_dict(lead.get("company")).get("domain")):
                    placed[key] = (_seller(run), domain)
    companies = {placed[key]: held.company_fit
                 for key, held in sorted(marked.items(), key=lambda item: item[1].order)
                 if key in placed and held.company_fit is not None}
    return Labels(marked, companies, unplaced=sum(1 for key in marked if key not in placed), sellers=sellers)


def case_id(seller: str, domain: str) -> str:
    """A company's name in a scorecard file: stable across runs, and not a list of who was looked at."""
    return hashlib.sha256(f"{seller} {domain}".encode()).hexdigest()[:16]


def _marks_of(labels: Labels, sellers: set[str]) -> dict[str, Any]:
    """Everything the marks say for ``sellers``, in hashes, whether or not a run of the card met the company: the card's
    numbers can be compared with another's on what rests on a mark only where the two are equal."""
    return {
        "companies": {case_id(seller, domain): fit for (seller, domain), fit in sorted(labels.companies.items())
                      if seller in sellers},
        "leads": {case_id(*key): [held.company_fit, held.person] for key, held in sorted(labels.leads.items())
                  if labels.sellers.get(key) in sellers and (held.company_fit, held.person) != (None, None)},
    }


def _seller(run: Mapping[str, Any]) -> str:
    return str(run.get("seller") or "")


def outcome_classes(result: Mapping[str, Any]) -> dict[str, str]:
    """Per company of one result: ``delivered``, or ``rejected:<reason code>``."""
    out: dict[str, str] = {}
    for lead in _dicts(result.get("leads")):
        company = _dict(lead.get("company"))
        out[_domain(company.get("domain")) or str(company.get("name"))] = "delivered"
    for gone in _dicts(result.get("rejected")):
        key = _domain(gone.get("domain")) or str(gone.get("company_name"))
        code = str(gone.get("reason_code"))
        if key not in out or out[key] == "rejected:duplicate":
            out[key] = f"rejected:{code}"
    return out


def _dict(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _dicts(value: Any) -> list[Mapping[str, Any]]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def _domain(value: Any) -> str:
    return str(value or "").strip().lower().removeprefix("www.")


def _float(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _rate(k: int, n: int, support: int | None = None) -> dict[str, Any]:
    """``k`` of ``n``. ``support``, where given, is how many of the ``n`` anything is known about: with none, the share
    is not zero, it is unknown."""
    known = n > 0 and support != 0
    out: dict[str, Any] = {"kind": "rate", "value": round(k / n, 6) if known else None, "k": k, "n": n,
                           "interval": [round(x, 6) for x in wilson(k, n)] if known else None}
    if support is not None:
        out["support"] = support
    return out


def _mean(values: list[float]) -> dict[str, Any]:
    return {"kind": "mean", "value": round(statistics.fmean(values), 6) if values else None, "n": len(values),
            "sd": round(statistics.stdev(values), 6) if len(values) > 1 else None}


def _value(value: float | None, n: int) -> dict[str, Any]:
    """A number with no measure of its own noise (a ratio, a median, a calibration error)."""
    return {"kind": "value", "value": None if value is None else round(value, 6), "n": n}


def _claims(leads: list[Mapping[str, Any]]) -> dict[str, int]:
    counts = {"stated": 0, "inferred": 0, "unknown": 0}
    for lead in leads:
        for criterion in _dicts(lead.get("criteria")):
            if criterion.get("verdict") == "undecidable":
                counts["unknown"] += 1
            else:
                quoted = any(e.get("grounded") for e in _dicts(criterion.get("evidence")))
                counts["stated" if quoted else "inferred"] += 1
        for signal in _dicts(lead.get("signals")):
            counts["stated" if signal.get("verified") else "inferred"] += 1
    return counts


def _score_of(lead: Mapping[str, Any], dial: str) -> float | None:
    score = _dict(lead.get("confidence")).get(dial)
    return float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else None


def build(runs: Iterable[Mapping[str, Any]], labels: Labels = Labels(), *, k: int = DEFAULT_K,
          manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The scorecard of ``runs`` (``{id, status, result}`` and, where known, ``seller``; a result as ``result_json``
    stores it). Every run with a result counts, failed and capped ones included: they spent money."""
    if k < 1:
        raise ValueError("k is 1 or more")
    by_status: dict[str, int] = {}
    without_result = total_runs = 0
    cost: list[float] = []
    minutes: list[float] = []
    delivered: list[float] = []
    qualifying: list[float] = []
    claims = {"stated": 0, "inferred": 0, "unknown": 0}
    leads_seen = dated = bad = labelled = wrong = with_person = person_marked = marked = top_right = top_n = 0
    pairs: dict[str, list[tuple[float, bool]]] = {"company_fit": [], "person_identification": []}
    cases: dict[str, dict[str, bool]] = {GOOD: {}, BAD: {}}
    left_out: set[str] = set()          # labelled companies some run turned away unjudged
    models: dict[str, set[str]] = {}
    sellers: set[str] = set()

    def case(family: str, seller: str, domain: str, right: bool) -> None:
        key = case_id(seller, domain)   # right only if right in every run that judged it: "sometimes" is not right
        cases[family][key] = cases[family].get(key, True) and right

    for run in runs:
        total_runs += 1
        status = str(run.get("status"))
        by_status[status] = by_status.get(status, 0) + 1
        result = run.get("result")
        if not isinstance(result, Mapping):
            without_result += 1
            continue
        seller = _seller(run)
        sellers.add(seller)
        leads = sorted(_dicts(result.get("leads")), key=lambda lead: lead.get("rank") or 1_000_000_000)
        cost.append(_float(result.get("total_cost_eur")))
        minutes.append(_float(result.get("elapsed_seconds")) / 60)
        delivered.append(float(len(leads)))
        qualifying.append(float(sum(1 for lead in leads if lead.get("status") == "qualifying")))
        for name, count in _claims(leads).items():
            claims[name] += count
        for line in _dicts(result.get("costs")):
            if line.get("model"):
                models.setdefault(str(line.get("seam")), set()).add(str(line["model"]))
        top = 0
        for lead in leads:
            leads_seen += 1
            domain = _domain(_dict(lead.get("company")).get("domain"))
            own = labels.leads.get((str(run.get("id")), str(lead.get("id"))))
            marked += own is not None
            fit = own.company_fit if own and own.company_fit is not None else labels.companies.get((seller, domain))
            if fit is not None:
                labelled += 1
                bad += not fit
                if top < k:
                    top += 1
                    top_n += 1
                    top_right += fit
                if (score := _score_of(lead, "company_fit")) is not None:
                    pairs["company_fit"].append((score, fit))
            if (seller, domain) in labels.companies:
                wanted = labels.companies[(seller, domain)]
                case(GOOD if wanted else BAD, seller, domain, wanted)
            if lead.get("person"):
                with_person += 1
                if own is not None and own.person is not None:
                    person_marked += 1
                    wrong += not own.person
                    if (score := _score_of(lead, "person_identification")) is not None:
                        pairs["person_identification"].append((score, own.person))
            dated += any(s.get("verified") and s.get("date") for s in _dicts(lead.get("signals")))
        for gone in _dicts(result.get("rejected")):
            domain, code = _domain(gone.get("domain")), str(gone.get("reason_code"))
            fitted = labels.companies.get((seller, domain))
            if fitted is not None and code in LEFT_OUT:
                left_out.add(case_id(seller, domain))
            if fitted and code not in NOT_A_JUDGEMENT:
                case(GOOD, seller, domain, False)
            elif fitted is False and code == "failed_hard_criterion":
                case(BAD, seller, domain, True)

    spent, total_qualifying = sum(cost), int(sum(qualifying))
    n_claims = sum(claims.values())
    metrics = {
        f"precision_at_{k}": _rate(top_right, top_n),
        "bad_fit_share": _rate(bad, leads_seen, support=labelled),
        "wrong_person_share": _rate(wrong, with_person, support=person_marked),
        "stated_claim_share": _rate(claims["stated"], n_claims),
        "inferred_claim_share": _rate(claims["inferred"], n_claims),
        "unknown_claim_share": _rate(claims["unknown"], n_claims),
        "verified_dated_signal_share": _rate(dated, leads_seen),
        "leads_per_run": _mean(delivered),
        "qualifying_per_run": _mean(qualifying),
        "cost_per_run_eur": _mean(cost),
        "minutes_per_run": _mean(minutes),
        "median_leads_per_run": _value(_quantile(delivered, 0.5), len(delivered)),
        "median_cost_per_run_eur": _value(_quantile(cost, 0.5), len(cost)),
        "median_minutes_per_run": _value(_quantile(minutes, 0.5), len(minutes)),
        "cost_per_qualifying_eur": _value(spent / total_qualifying if total_qualifying else None, total_qualifying),
    }
    for dial, points in pairs.items():
        metrics[f"ece_{dial}"] = _value(ece(points), len(points))
        metrics[f"brier_{dial}"] = _value(brier(points), len(points))
    fitted = sum(labels.companies.values())
    return {
        "kind": KIND, "schema": SCHEMA,
        "source": {"from": "runs", "runs": total_runs, "by_status": by_status, "runs_without_result": without_result,
                   "leads": leads_seen, "marked_leads": marked, "k": k,
                   "labelled_companies": {"fitted": fitted, "did_not_fit": len(labels.companies) - fitted},
                   "marked_leads_without_a_stored_result": labels.unplaced},
        # the code that made the runs where it was recorded, else the code that built this card (``source.manifest``)
        "manifest": dict(manifest) if manifest else None,
        "models_billed": {seam: sorted(found) for seam, found in sorted(models.items())},
        "metrics": metrics,
        "cases": cases,
        "unjudged": sorted(left_out - set(cases[GOOD]) - set(cases[BAD])),
        "labels": _marks_of(labels, sellers),
    }


def from_liverun(report: Mapping[str, Any]) -> dict[str, Any]:
    """The numbers a ``liverun`` report can honestly give: cost, time and yield. It holds no marks, claims or companies,
    so under the default gates such a card can show a regression and can never pass."""
    cost, seconds = _dict(report.get("cost_eur")), _dict(report.get("seconds"))
    leads, qualifying = _dict(report.get("delivered_leads")), _dict(report.get("qualifying_leads"))
    n = int(cost.get("n") or 0)
    total_qualifying = int(report.get("qualifying_leads_total") or 0)
    median = seconds.get("median")

    def total_over_runs(total: Any, runs: int) -> dict[str, Any]:
        return {"kind": "mean", "value": round(_float(total) / runs, 6) if runs else None, "n": runs, "sd": None}

    metrics = {
        "cost_per_run_eur": total_over_runs(report.get("total_cost_eur"), n),
        "qualifying_per_run": total_over_runs(total_qualifying, int(qualifying.get("n") or 0)),
        "median_cost_per_run_eur": _value(cost.get("median"), n),
        "median_minutes_per_run": _value(None if median is None else median / 60, int(seconds.get("n") or 0)),
        "median_leads_per_run": _value(leads.get("median"), int(leads.get("n") or 0)),
        "cost_per_qualifying_eur": _value(report.get("cost_per_qualifying_lead_eur"), total_qualifying),
    }
    return {"kind": KIND, "schema": SCHEMA,
            "source": {"from": "liverun", "runs": report.get("runs"), "by_status": dict(_dict(report.get("by_status")))},
            "manifest": None, "models_billed": {}, "metrics": metrics, "cases": {GOOD: {}, BAD: {}}, "unjudged": [],
            "labels": {"companies": {}, "leads": {}}}


def load(data: Any) -> dict[str, Any]:
    """A scorecard from what a JSON file holds: a scorecard, a ``liverun`` report, or one stored run result."""
    if isinstance(data, dict):
        if data.get("kind") == KIND:
            marks = data.get("labels")
            if data.get("schema") != SCHEMA or not isinstance(data.get("metrics"), dict) or not (
                    isinstance(marks, dict) and all(isinstance(marks.get(k), dict) for k in ("companies", "leads"))):
                raise ValueError(f"a scorecard of another format (this code reads schema {SCHEMA}, which records the marks "
                                 "a card was built with): build both cards again with this version")
            return data
        if isinstance(data.get("cost_eur"), dict) and isinstance(data.get("seconds"), dict):
            return from_liverun(data)
        if isinstance(data.get("leads"), list) and isinstance(data.get("rejected"), list):
            return build([{"id": "", "status": "done", "result": data}])
    raise ValueError("not a scorecard, a liverun report or a run result")
