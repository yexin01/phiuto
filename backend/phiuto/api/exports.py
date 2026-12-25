"""A run's export as json, csv or html — one builder for the signed-in route and the public one (architecture plan
§5 rule 10). It takes the run as the route has ALREADY projected it: the stored row for its owner, the public view
(``publicview.public_view``) for a visitor, so the writers can only print what that projection kept — and a scout's
booking pages as ``publicview.booking_export`` projected them (K1), once it has some: each lead's status and label,
never a page's address (K1g M1: an export is the share link's, which is meant to be forwarded)."""

from __future__ import annotations

import csv
import html
import io
from typing import Any, Callable

from fastapi import Response
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from ..deliver import CRM_PRESETS, CSV_BOM, csv_safe, to_crm_csv, to_csv, to_html
from ..models import RunResult
from .errors import Problem
from .responses import JSONResponse, attachment, text_bytes

FORMATS = ("json", "csv", "html")
_JSON_KEYS = ("website", "model", "goal", "plan", "result", "outcomes", "outcome_reasons", "strategy")
# A public export is a file anyone holding a link can open — from our origin, if a browser renders it inline anyway.
# The HTML one is page text and model text from strangers' sites: no script, no subresource, no form, no origin
# (sandbox), and never sniffed into something else.
PUBLIC_HTML_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
                       "X-Content-Type-Options": "nosniff"}
# appended after every column the CSV already has, so a spreadsheet built on the old order keeps working
BOOKING_COLUMNS = ("booking_status", "booking_label")


def laid_out(run: dict[str, Any]) -> RunResult:
    """``run``'s result as the CSV and HTML writers take it, or 409 for a result stored in a shape this version cannot
    lay out — not a 500: its log line would carry pydantic's input_value, a prospect's name, to stdout."""
    try:
        return RunResult.model_validate(run["result"])
    except ValidationError:
        raise Problem(409, "This run was stored in a shape this version of Phiuto cannot lay out as CSV or HTML. The "
                           "JSON export still has everything it found.", code="stored_shape") from None


def run_export(run: dict[str, Any], fmt: str, *, stem: str, public: bool,
               lay_out: Callable[[], RunResult] | None = None, booking: dict[str, Any] | None = None) -> Response:
    """``run`` as ``fmt``, downloaded as ``<stem>.<fmt>``. 404 for a format there is none of, 409 while there is no
    result yet, 409 for a result stored in a shape this version cannot lay out as CSV or HTML (JSON still exports
    it). ``public``: the CSV has no person or opener columns, the HTML no model cost and no dump of the seller's
    model, and the JSON only the keys the projection kept. ``lay_out``: where the laid-out result comes from when the
    caller keeps one (``api.projections.Projection.result``); :func:`laid_out` of ``run`` otherwise. ``booking``: a
    scout's booking pages (``publicview.booking_export``) — the JSON gains them as ``booking``, the CSV two columns
    (:data:`BOOKING_COLUMNS`) and the HTML a list: each lead's status and its label, no page's address."""
    if fmt not in FORMATS:
        raise Problem(404, "The export format is json, csv or html.", code="not_found")
    if not run.get("result"):
        raise Problem(409, "There is nothing to export yet.", code="nothing_yet")
    name = f"{stem}.{fmt}"
    if fmt == "json":
        # the row as it is: JSON needs no shape, so a result from an older version still exports
        payload = {key: run.get(key) for key in _JSON_KEYS if not public or key in run}
        return JSONResponse({**payload, **({"booking": booking} if booking else {})}, headers=attachment(name))
    result = laid_out(run) if lay_out is None else lay_out()
    if fmt == "csv":
        table = to_csv(result, public=public)
        return PlainTextResponse(text_bytes(_with_booking(table, result, booking) if booking else table),
                                 media_type="text/csv; charset=utf-8", headers=attachment(name))
    page = to_html(run.get("website") or "", run.get("model") or {}, run.get("goal") or {}, result,
                   show_cost=not public, show_model=not public)
    return Response(text_bytes(page + _booking_list(result, booking) if booking else page),
                    media_type="text/html; charset=utf-8",
                    headers={**attachment(name), **(PUBLIC_HTML_HEADERS if public else {})})


def crm_export(run: dict[str, Any], preset: str, *, stem: str, triage: bool) -> Response:
    """The owner's leads as one CRM's import file (``deliver.to_crm_csv``). Never part of a public export: it carries the
    person columns a CRM matches contacts on. 404 for a preset there is none of, 409 while there is no result or for a
    result stored in a shape this version cannot lay out."""
    if preset not in CRM_PRESETS:
        raise Problem(404, f"The CRM layout is one of: {', '.join(CRM_PRESETS)}.", code="not_found")
    if not run.get("result"):
        raise Problem(409, "There is nothing to export yet.", code="nothing_yet")
    table = to_crm_csv(laid_out(run), preset, triage=triage)
    return PlainTextResponse(text_bytes(table), media_type="text/csv; charset=utf-8",
                             headers=attachment(f"{stem}-{preset}.csv"))


def _cells(booking: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {page["lead_id"]: (page["status"], page["label"]) for page in booking["pages"]}


def _with_booking(table: str, result: RunResult, booking: dict[str, Any]) -> str:
    """``deliver.to_csv``'s table with :data:`BOOKING_COLUMNS` appended: a header, then one row per lead in the
    result's order, as that writer lays them out — read back as CSV (a cell can hold a line break), each row given its
    lead's page status and label, re-written in the same dialect, every new cell through ``csv_safe``."""
    rows = list(csv.reader(io.StringIO(table.removeprefix(CSV_BOM))))
    if len(rows) != len(result.leads) + 1:
        raise RuntimeError("the CSV writer no longer lays out one row per lead")
    cells, out = _cells(booking), io.StringIO()
    out.write(CSV_BOM)
    writer = csv.writer(out)
    writer.writerow([*rows[0], *BOOKING_COLUMNS])
    for row, lead in zip(rows[1:], result.leads):
        writer.writerow([*row, *(csv_safe(cell) for cell in cells.get(lead.id, ("", "")))])
    return out.getvalue()


def _booking_list(result: RunResult, booking: dict[str, Any]) -> str:
    """The HTML report's list of booking pages: the company and the label of its page's status."""
    e, names = html.escape, {lead.id: lead.company.name for lead in result.leads}
    items = "".join(f"<li><b>{e(names.get(page['lead_id'], ''))}</b> — {e(page['label'])}</li>"
                    for page in booking["pages"])
    return f"<section><h3>Booking pages</h3><ul>{items}</ul></section>"
