"""The workspace's documents (spec §7): ``/api/documents*`` — list, upload, read back, change the kind, delete, transcribe.
Moved verbatim from ``server.py`` (WP23), with no restructuring of the upload or the transcription: both are timed by
tests that patch the module constants below. An upload is streamed by its own route under its own cap and its own clock
(``middleware.Guards`` lets ``PUT /api/documents`` through its JSON body cap)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Query, Request

from .. import documents, keycheck, localprofile, tenancy
from ..auth import Principal
from ..hosting import Hosting
from ..store import Store
from .bodies import KindBody
from .deps import audit, document_or_404, enforce, require_principal, store_of
from .errors import Problem, from_refusal
from .registry import Routes
from .responses import JSONResponse

log = logging.getLogger("phiuto.server")     # as it was: the transcription's warning is logged under the server's name
routes = Routes()         # registered directly on every app built (api/registry.py)


def install(app: FastAPI) -> None:
    routes.install(app)


TEXT_PREVIEW_CHARS = 20_000             # GET /api/documents/{id}/text (spec §6)
TRANSCRIBE_BUDGET_EUR = 0.50            # the ceiling of ONE on-demand PDF transcription, on the operator's key
_LIST_KINDS_NO_PDF = documents.LIST_KINDS | {"lost_deals"}
# Uploads. At most UPLOADS_PER_WORKSPACE of one workspace are being received at once; every upload
# being received counts against one process-wide buffer (UPLOAD_BUFFER_BYTES, or four times the
# largest upload and at least 64 MiB), of which one workspace may hold at most a quarter (and never
# less than one whole upload) — so two or three tenants cannot fill it for everyone else; a body that
# sends nothing for UPLOAD_IDLE_S, has not finished after UPLOAD_DEADLINE_S, or delivers less than
# UPLOAD_MIN_BYTES_PER_S over any UPLOAD_RATE_WINDOW_S after the first, is refused. A burst followed
# by a byte every half minute used to hold its share of the buffer for the whole deadline. Nothing
# else in the chain times a body out.
UPLOADS_PER_WORKSPACE = 2
UPLOAD_BUFFER_BYTES: int | None = None
UPLOAD_IDLE_S = 30.0
UPLOAD_DEADLINE_S = 300.0
UPLOAD_RATE_WINDOW_S = 30.0
UPLOAD_MIN_BYTES_PER_S = 32 * 1024          # 256 kbit/s: below any mobile uplink a client would upload a deck from

_PDF_LIST_REFUSAL = ("Upload a list as CSV or XLSX — a PDF list cannot have its person columns removed before "
                     "it is read.")
# Word for word documents.LOST_DEALS_NOT_A_TABLE, which storable_text raises for the same file: the
# route refuses first (before a thread is spent on the reduction), and the client reads one sentence.
_LOST_DEALS_NOT_A_TABLE = ("Upload lost deals as a table — CSV, TSV or XLSX. Only a table can have its person columns "
                           "removed before Phiuto keeps it, and this file is not one.")
_UPLOAD_TOO_SLOW = ("The file stopped arriving before it was complete, so nothing was kept. Check the connection and "
                    "upload it again.")


# ── documents (spec §7) ──────────────────────────────────────────────────────


def _original_path(request: Request, principal: Principal, sha256: str) -> Path:
    """Where a PDF waits to be read — ``documents.original_path`` is the single definition, shared
    with Understand, which reads and deletes there. The 0700 directory is made here."""
    workspaces = request.app.state.workspaces
    workspaces.uploads_dir(principal.workspace_id)
    return documents.original_path(workspaces.dir_for(principal.workspace_id), sha256)


def _drop_original(store: Store, path: Path, sha256: str) -> None:
    """The original goes the moment no row made from that file still waits for its transcript — two
    documents can be the same file."""
    if not any(twin["status"] == "needs_transcription" for twin in store.documents_with_sha(sha256)):
        path.unlink(missing_ok=True)


def _too_large(cap: int) -> Problem:
    return Problem(413, f"That file is larger than {cap / 2**20:.0f} MB, which is the most Phiuto reads in one "
                        "document. Split it, or export the part that matters.", code="upload_too_large")


def _too_many_documents(hosting: Hosting) -> Problem:
    return Problem(409, f"This workspace already holds {hosting.max_documents} documents, which is the limit. "
                        "Delete one, then upload again.", code="too_many_documents")


def _workspace_full(hosting: Hosting) -> Problem:
    return Problem(409, f"This workspace's documents would pass {hosting.workspace_upload_bytes / 2**20:.0f} MB, "
                        "which is the limit. Delete a document, then upload again.", code="workspace_full")


def _kind_class(kind: str) -> str:
    # what an upload is reduced to depends on its kind; the three list kinds are reduced alike
    return "list" if kind in documents.LIST_KINDS else kind


def _duplicate_of(store: Store, sha256: str, kind: str) -> dict[str, Any] | None:
    """The document these bytes already are — only if it was kept the way ``kind`` would keep it. The
    same file sent again as another kind is read again for that kind: a CSV kept as material is not
    its own company list, and a PDF kept as material is still refused as a list."""
    return next((twin for twin in store.documents_with_sha(sha256) if _kind_class(twin["kind"]) == _kind_class(kind)),
                None)


def _upload_buffer_cap(hosting: Hosting) -> int:
    return UPLOAD_BUFFER_BYTES if UPLOAD_BUFFER_BYTES is not None else max(4 * hosting.upload_max_bytes, 64 * 2**20)


def _workspace_buffer_share(hosting: Hosting) -> int:
    """What one workspace's uploads in flight may hold of the process-wide buffer together: a quarter
    of it, and never less than one whole upload — so a single tenant (or two) cannot fill it for everyone."""
    return max(hosting.upload_max_bytes, _upload_buffer_cap(hosting) // 4)


def _workspace_lock(state: Any, ws_id: str) -> asyncio.Lock:
    locks: dict[str, asyncio.Lock] = state.upload_locks
    return locks.setdefault(ws_id, asyncio.Lock())


@routes.get("/api/documents")
def list_documents(request: Request, principal: Principal = Depends(require_principal)) -> list[dict[str, Any]]:
    return store_of(request, principal).list_documents()


@routes.put("/api/documents")
async def upload_document(request: Request, name: str = Query(max_length=400),
                          kind: documents.DocKind = Query(default="material"),
                          principal: Principal = Depends(require_principal)) -> JSONResponse:
    """The body IS the file (``application/octet-stream``) — no multipart parser exists here and none
    may be added. It is read with a running cap: the moment the cap is passed the answer is 413 and
    not one more byte is kept. The type comes from the bytes, never from ``Content-Type``.

    Bounded in time and in memory as well as in size: at most ``UPLOADS_PER_WORKSPACE`` uploads of a
    workspace are received at once (429 before a byte is read), every upload being received counts
    against one process-wide buffer (429) of which one workspace holds at most its share (429), and a
    body that stops arriving or crawls is refused (408). The
    quotas are checked early, as fast refusals, and again under a per-workspace lock right before
    the document is written — uploads that arrive together cannot all pass one count."""
    state = request.app.state
    hosting: Hosting = state.hosting
    ws_id = principal.workspace_id
    enforce(request, "upload.workspace", ws_id)
    store = store_of(request, principal)
    if len(store.list_documents()) >= hosting.max_documents:
        raise _too_many_documents(hosting)
    cap = hosting.upload_max_bytes
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > cap:
        raise _too_large(cap)
    slots: Counter[str] = state.upload_slots
    if slots[ws_id] >= UPLOADS_PER_WORKSPACE:
        raise Problem(429, "Another upload to this workspace is still arriving. Wait for it to finish, then upload "
                           "this one.", code="upload_busy", headers={"Retry-After": "5"})
    slots[ws_id] += 1
    held_by: Counter[str] = state.upload_held       # workspace → bytes its uploads in flight hold
    held = 0
    try:
        data = bytearray()
        buffer_cap, loop = _upload_buffer_cap(hosting), asyncio.get_running_loop()
        share = _workspace_buffer_share(hosting)
        give_up = loop.time() + UPLOAD_DEADLINE_S
        window_start, window_bytes = loop.time(), 0
        body = request.stream().__aiter__()
        while True:
            wait = min(UPLOAD_IDLE_S, give_up - loop.time())
            try:
                if wait <= 0:
                    raise asyncio.TimeoutError
                chunk = await asyncio.wait_for(anext(body), wait)
            except StopAsyncIteration:
                break
            except asyncio.TimeoutError:
                raise Problem(408, _UPLOAD_TOO_SLOW, code="upload_too_slow") from None
            if not chunk:
                continue
            # a body that crawls: less than the floor over a whole window. Checked as chunks arrive (the
            # idle timer covers none arriving), so a burst followed by a byte every half minute holds
            # its bytes for about two windows, not for the whole deadline.
            now = loop.time()
            if now - window_start >= UPLOAD_RATE_WINDOW_S:
                if window_bytes < UPLOAD_MIN_BYTES_PER_S * (now - window_start):
                    raise Problem(408, _UPLOAD_TOO_SLOW, code="upload_too_slow")
                window_start, window_bytes = now, 0
            window_bytes += len(chunk)
            if len(data) + len(chunk) > cap:
                raise _too_large(cap)
            if held_by[ws_id] + len(chunk) > share:
                raise Problem(429, "This workspace's other upload is still arriving and holds its share of what Phiuto "
                                   "receives at once. Wait for it to finish, then upload this one.",
                              code="upload_busy", headers={"Retry-After": "10"})
            if state.upload_bytes + len(chunk) > buffer_cap:
                raise Problem(429, "Phiuto is receiving a lot of uploads at the moment. Try again in a minute.",
                              code="uploads_busy", headers={"Retry-After": "30"})
            state.upload_bytes += len(chunk)
            held_by[ws_id] += len(chunk)
            held += len(chunk)
            data += chunk
        blob = bytes(data)
        data.clear()
        return await _keep_upload(request, principal, store, name, kind, blob)
    finally:
        state.upload_bytes -= held
        held_by[ws_id] -= held
        if held_by[ws_id] <= 0:
            del held_by[ws_id]
        slots[ws_id] -= 1
        if slots[ws_id] <= 0:
            del slots[ws_id]


async def _keep_upload(request: Request, principal: Principal, store: Store, name: str, kind: str,
                       blob: bytes) -> JSONResponse:
    """From the bytes to the row: de-duplicate, read, reduce to what may be kept, write."""
    state = request.app.state
    hosting: Hosting = state.hosting
    if not blob:
        raise Problem(400, "That file is empty.", code="empty_upload")
    sha256 = hashlib.sha256(blob).hexdigest()
    existing = _duplicate_of(store, sha256, kind)
    if existing:
        return JSONResponse({**existing, "duplicate": True})      # the same bytes are read, and paid for, once
    if store.documents_bytes() + len(blob) > hosting.workspace_upload_bytes:
        raise _workspace_full(hosting)
    label = documents.safe_name(name)
    try:
        extracted = await documents.extract_async(label, blob)
        if extracted.doc_type == "pdf" and kind in _LIST_KINDS_NO_PDF:
            raise documents.DocumentRefused(_PDF_LIST_REFUSAL)
        if kind == "lost_deals" and not extracted.rows:
            # the reduction works on table columns: a lost-deals list in prose, a deck or JSON would
            # be stored — and read by the model — whole, names, e-mail addresses and phone numbers included
            raise documents.DocumentRefused(_LOST_DEALS_NOT_A_TABLE)
        # A table kept as material is reduced like a lost-deals table: material is the default kind,
        # and a contact list dropped without choosing one must not be kept with its people (§5.6).
        reduce_as = "lost_deals" if kind == "material" and extracted.rows else kind
        # what may be KEPT, never extracted.text: a list is stored as its companies and nothing else
        text = await documents.storable_text_async(reduce_as, extracted)       # type: ignore[arg-type]
        warnings = [*extracted.warnings, *documents.list_warnings(kind, extracted)]     # type: ignore[arg-type]
        if reduce_as == "lost_deals":
            # what the reduction REALLY did: "person columns were dropped" only when one was, and a
            # table under no header Phiuto recognises is said to have been kept as it is
            warnings += await asyncio.to_thread(documents.table_warnings, extracted.rows,
                                                as_material=reduce_as != kind)
    except documents.DocumentRefused as exc:        # before any ValueError: it is one, and its words are for the client
        raise Problem(415, str(exc), code="document_refused") from None
    async with _workspace_lock(state, principal.workspace_id):
        # authoritative: another upload may have been kept while this one was read and extracted
        existing = _duplicate_of(store, sha256, kind)
        if existing:
            return JSONResponse({**existing, "duplicate": True})
        if len(store.list_documents()) >= hosting.max_documents:
            raise _too_many_documents(hosting)
        if store.documents_bytes() + len(blob) > hosting.workspace_upload_bytes:
            raise _workspace_full(hosting)
        original = _original_path(request, principal, sha256) if extracted.needs_transcription else None
        if original is not None:
            # the one original that is kept: a PDF that still has to be read, until its transcript is stored
            await asyncio.to_thread(localprofile.write_private, original, blob)
        try:
            doc = store.add_document(name=label, kind=kind, doc_type=extracted.doc_type, sha256=sha256,
                                     size=len(blob), status="needs_transcription" if original is not None else "ready",
                                     provenance="" if original is not None else "parsed", text=text, warnings=warnings)
        except BaseException:
            if original is not None:
                original.unlink(missing_ok=True)
            raise
    audit(request, principal.workspace_id, principal.user_id, "document.uploaded",
           {"document_id": doc["id"], "kind": kind, "doc_type": extracted.doc_type, "bytes": len(blob)})
    return JSONResponse({**doc, "duplicate": False}, status_code=201)


@routes.get("/api/documents/{doc_id}/text")
def document_text(request: Request, doc_id: str, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """What Phiuto KEPT of the document — for a list that is the company list, not what was uploaded."""
    doc = document_or_404(store_of(request, principal), doc_id, with_text=True)
    text = doc.pop("text", "") or ""
    return {**doc, "text": text[:TEXT_PREVIEW_CHARS], "truncated": len(text) > TEXT_PREVIEW_CHARS}


@routes.patch("/api/documents/{doc_id}")
def patch_document(request: Request, doc_id: str, body: KindBody,
                   principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    store = store_of(request, principal)
    doc = document_or_404(store, doc_id)
    if body.kind != doc["kind"]:
        if doc.get("doc_type") == "pdf" and body.kind in _LIST_KINDS_NO_PDF:
            # "upload it again as a list" would only be refused next: say the rule that applies
            raise Problem(409, _PDF_LIST_REFUSAL, code="kind_locked")
        if doc["kind"] not in documents.LIST_KINDS or body.kind not in documents.LIST_KINDS:
            # what was stored was reduced for the kind it was uploaded as, and cannot be un-reduced
            raise Problem(409, f"Delete it and upload it again as {body.kind.replace('_', ' ')}: what Phiuto kept of "
                               "this document was reduced for the kind it was uploaded as.", code="kind_locked")
        store.set_document_kind(doc_id, body.kind)
    return document_or_404(store, doc_id)


@routes.delete("/api/documents/{doc_id}")
def delete_document(request: Request, doc_id: str, principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    store = store_of(request, principal)
    doc = document_or_404(store, doc_id)
    if tenancy.searched_elsewhere(store):
        # it may have read this document, and nothing here reaches what it holds: it could write it back
        raise Problem(409, "Not deleted: a search started outside this server (the command line or a timer) is still "
                           "going. Delete the document when it has ended.", code="search_going")
    store.delete_document(doc_id)
    _drop_original(store, _original_path(request, principal, doc["sha256"]), doc["sha256"])
    audit(request, principal.workspace_id, principal.user_id, "document.deleted", {"document_id": doc_id})
    return {"ok": True}


@routes.post("/api/documents/{doc_id}/transcribe")
async def transcribe_document(request: Request, doc_id: str,
                              principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """A PDF becomes text through ONE model call on the operator's key, metered under a small fixed
    ceiling that counts against the workspace's day and month ceilings. The transcript is stored as
    ``model_transcript`` and the original is deleted."""
    state = request.app.state
    store = store_of(request, principal)
    doc = document_or_404(store, doc_id)
    enforce(request, "key_check.workspace", principal.workspace_id)     # a key-bearing call that spends money
    if doc["status"] == "failed":
        # a refusal recorded below: the same bytes would be refused the same way, on the operator's money
        raise Problem(409, "This document could not be read — the reason is on the document. Delete it, and upload "
                           "a version the model can read.", code="not_readable")
    if doc["status"] != "needs_transcription":
        raise Problem(409, "This document has already been read; there is nothing to transcribe.", code="already_read")
    original = _original_path(request, principal, doc["sha256"])
    if not original.is_file():
        raise Problem(409, "The original file is no longer here. Delete this document and upload it again.",
                      code="original_missing")
    in_flight: set[str] = state.transcribing
    marker = f"{principal.workspace_id}/{doc_id}"
    if marker in in_flight:
        raise Problem(409, "This document is being read right now.", code="already_reading")
    # One transcription holds the PDF, its base64 copy and the answer in memory at once, and every
    # workspace shares this process — the same memory decision that caps concurrent runs, applied to
    # the one shared model route that had no bound of its own.
    if len(in_flight) >= state.hosting.max_runs_global:
        raise Problem(429, "Phiuto is reading other documents right now. Try again in a minute.",
                      code="transcribing_busy", headers={"Retry-After": "30"})
    in_flight.add(marker)
    llm: Any = None
    held = ""       # the ledger row of this call, once the ceilings have room for it
    try:
        from ..llm import BudgetExceeded, LLMUnavailable, aclose_llm  # imported here, as the engine is: the CLI never loads it

        ws_dir = state.workspaces.dir_for(principal.workspace_id)
        safety_id = tenancy.safety_identifier(principal.workspace_id, principal.user_id) if state.hosting.hosted else ""
        per_call = tenancy.run_settings(state.settings, state.hosting, ws_dir, safety_id=safety_id)
        if not per_call.has_key:
            raise Problem(400, "OPENAI_API_KEY is not set. Put it in backend/.env and restart — or start with "
                               "PHIUTO_OFFLINE=1.", code="no_key")
        llm = state.llm_factory(per_call, TRANSCRIBE_BUDGET_EUR)
        blob = await asyncio.to_thread(original.read_bytes)
        # a run may have read it while we got here: re-check right before paying for the call
        if (store.get_document(doc_id) or {}).get("status") != "needs_transcription":
            return document_or_404(store, doc_id)
        call_id = f"doc:{doc_id}:{secrets.token_hex(8)}"
        try:
            state.runs.hold_call(store, call_id, TRANSCRIBE_BUDGET_EUR)
        except tenancy.RunRefused as exc:
            raise from_refusal(exc) from None
        held = call_id
        try:
            transcript, warnings = await documents.transcribe_pdf(llm, doc["name"], blob)
        except documents.DocumentRefused as exc:
            # Deterministic — the same bytes are refused the same way every time — so the row must not
            # be left waiting: the client would pay for the identical doomed call as often as the rate
            # limiter allows. This is what a run does with such a refusal (``understand._set_aside``):
            # the reason on the document, and the original gone, since nothing can be read from it.
            if store.set_document_text(doc_id, "", "", "failed",
                                       warnings=list(dict.fromkeys([*doc["warnings"], str(exc)])),
                                       only_if_status="needs_transcription"):
                _drop_original(store, original, doc["sha256"])
            raise Problem(415, str(exc), code="document_refused") from None
        except BudgetExceeded:
            raise Problem(409, f"Reading this PDF would cost more than €{TRANSCRIBE_BUDGET_EUR:.2f}, the ceiling "
                               "for reading one document outside a run. Split it, or let a run read it inside its "
                               "own budget.", code="budget_ceiling") from None
        except Exception as exc:  # noqa: BLE001 — the provider's error becomes our sentence; its text is never quoted
            code, message = keycheck.explain_openai_error(exc)
            if not code and not isinstance(exc, LLMUnavailable):
                log.warning("transcription failed with %s", type(exc).__name__)
            elif code and state.hosting.internet_facing:        # the operator's key: theirs to read and to fix
                log.warning("transcription stopped on a model-service fault: %s", code)
                code, message = keycheck.for_operators_key(code)
            raise Problem(502, message or "The PDF could not be read just now. Nothing was stored. Try again in a "
                                          "minute.", code=code or "transcription_failed") from None
        # what may be KEPT for this kind, exactly as a run stores it — never the transcript by another route
        read = documents.Extracted(doc_type="pdf", text=transcript, units=[("transcript", transcript)])
        try:
            text = await documents.storable_text_async(doc["kind"], read)
        except documents.DocumentRefused as exc:
            raise Problem(415, str(exc), code="document_refused") from None
        # a compare-and-set: if a run stored its own transcript while this call ran, that one stands —
        # and so does the original's fate, which is then the run's to decide
        if not store.set_document_text(doc_id, text, "model_transcript", "ready",
                                       warnings=list(dict.fromkeys([*doc["warnings"], *warnings])),
                                       only_if_status="needs_transcription"):
            return document_or_404(store, doc_id)
        _drop_original(store, original, doc["sha256"])
        audit(request, principal.workspace_id, principal.user_id, "document.transcribed",
               {"document_id": doc_id, "chars": len(text), "cost_eur": round(llm.meter.total_eur, 4)})
        return document_or_404(store, doc_id)
    finally:
        in_flight.discard(marker)
        if held:    # the meter has booked whatever the call may have cost, also one that failed or was cut off
            state.runs.settle_call(store, held, getattr(getattr(llm, "meter", None), "total_eur", None))
        # the operator's key lives inside that provider client, as it does inside a run's engine: the
        # one call it was handed over for is done, so its sockets go with it
        if llm is not None:
            await aclose_llm(llm)
