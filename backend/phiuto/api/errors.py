"""Errors are sentences: ``{"detail": "<what happened and what to do>", "code": "<for the UI>"}`` (architecture plan
§5 rules 1 and 7, moved from ``server.py``, which re-imports each under its old name).

One builder writes that body (:func:`problem_response`), one handler turns every ``HTTPException`` into it
(:func:`http_problem`), and one function maps a refused run to it (:func:`from_refusal`) — the refusal's status
and its ``Retry-After`` are decided there and nowhere else."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import HTTPException, Request
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import redact
from .responses import JSONResponse

if TYPE_CHECKING:
    from ..tenancy import RunRefused

# the code an HTTPException that names none of its own is answered with
STATUS_CODES = {401: "sign_in", 404: "not_found", 405: "method_not_allowed", 429: "rate_limited"}


class Problem(HTTPException):
    """An HTTP refusal whose detail is a sentence for the client, scrubbed, with a short machine
    ``code`` beside it so the UI can branch without parsing prose."""

    def __init__(self, status: int, message: str, *, code: str = "", headers: dict[str, str] | None = None) -> None:
        super().__init__(status, redact.scrub(message), headers=headers)
        self.code = code


def problem_response(status: int, detail: str, code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    """The one ``{detail, code}`` body, scrubbed — so two refusals that say the same thing are the same bytes."""
    return JSONResponse({"detail": redact.scrub(detail), "code": code}, status_code=status, headers=headers)


async def http_problem(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Every ``HTTPException`` — ours (:class:`Problem`, ``auth``'s) and the router's own 404/405 — as that body."""
    detail = exc.detail if isinstance(exc.detail, str) else "The request was refused."
    code = getattr(exc, "code", "") or STATUS_CODES.get(exc.status_code, "")
    return problem_response(exc.status_code, detail, code, getattr(exc, "headers", None))


def from_refusal(exc: RunRefused, status: int | None = None) -> Problem:
    """A refused run as the answer, in its own sentence and code: ``status`` when the route knows better (a public
    DELETE of a scout that will not stop answers 409), else the refusal's own (``RunRefused.http_status``). A 429
    carries ``Retry-After`` — the refusal's own wait (``RunRefused.retry_after_s``: the next UTC midnight for a
    paused day or a used-up share, a minute otherwise)."""
    status = exc.http_status if status is None else status
    headers = {"Retry-After": str(exc.retry_after_s)} if status == 429 else None
    return Problem(status, exc.message, code=exc.code, headers=headers)
