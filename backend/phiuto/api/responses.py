"""How the API writes an answer: JSON as text, exports as bytes, and a download's name (architecture plan §5 rule 1,
moved from ``server.py``, which re-imports each under its old name)."""

from __future__ import annotations

import json
from typing import Any

from fastapi.responses import JSONResponse as _StarletteJSONResponse


def json_text(value: Any, *, compact: bool = True) -> str:
    """JSON as the API writes it: UTF-8 text as it is — unless a string in it is one no encoder can
    write (a lone surrogate, which ``json.loads`` makes of ``"\\ud800"`` from a stored row or a
    third-party answer). Then everything is escaped: one such string must not make a run, its
    stream or the workspace export unreadable for good. ``compact=False`` is the event stream's
    shape, which is what it has always been (``", "`` and ``": "``, NaN written as it is)."""
    shape: dict[str, Any] = {"allow_nan": False, "separators": (",", ":")} if compact else {}
    text = json.dumps(value, ensure_ascii=False, **shape)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(value, ensure_ascii=True, **shape)
    return text


class JSONResponse(_StarletteJSONResponse):
    """Every JSON answer, the default response class included: renders with :func:`json_text`."""

    def render(self, content: Any) -> bytes:
        return json_text(content).encode("utf-8")


def text_bytes(text: str) -> bytes:
    """A CSV, HTML or Markdown export as UTF-8. A string no encoder can write (see :func:`json_text`)
    becomes "?" rather than a 500 that would make the export unreadable for good."""
    return text.encode("utf-8", "replace")


def attachment(filename: str) -> dict[str, str]:
    """The header that makes an answer a file. A cross-origin ``<a download>`` is ignored by browsers, so for the
    scout's site this header — not the link — is what saves the export. ``filename`` is ours, never a client's."""
    return {"Content-Disposition": f'attachment; filename="{filename}"'}
