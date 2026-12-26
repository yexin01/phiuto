"""How the API writes an answer: JSON as text, exports as bytes, and a download's name (architecture plan §5 rule 1,
moved from ``server.py``, which re-imports each under its old name)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Awaitable, Callable, Iterable, Iterator, Mapping

from fastapi.responses import JSONResponse as _StarletteJSONResponse
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

_PIECE = 64 * 1024              # small enough to hold, large enough that a thread is not started for every row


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


def json_pieces(parts: Iterable[tuple[str, Any]]) -> Iterator[bytes]:
    """One JSON object as it is written, for an answer too large to hold: a value that is an iterator becomes a list
    whose items are read and rendered (:func:`json_text`) one after the other. A long item is cut as well: the client has
    ``middleware.SEND_IDLE_S`` to take each piece, and one that reads slowly is still reading."""
    held: list[str] = []
    size = 0
    for text in _json_texts(parts):
        held.append(text)
        size += len(text)
        if size >= _PIECE:
            yield from _cut(held)
            held, size = [], 0
    yield from _cut(held)


def _cut(texts: list[str]) -> Iterator[bytes]:
    body = "".join(texts).encode("utf-8")
    yield from (body[at:at + _PIECE] for at in range(0, len(body), _PIECE))


def _json_texts(parts: Iterable[tuple[str, Any]]) -> Iterator[str]:
    yield "{"
    for n, (name, value) in enumerate(parts):
        yield ("," if n else "") + json_text(name) + ":"
        if not isinstance(value, Iterator):
            yield json_text(value)
            continue
        yield "["
        for i, item in enumerate(value):
            yield ("," if i else "") + json_text(item)
        yield "]"
    yield "}"


class HeldStream(StreamingResponse):
    """A stream that gives back what it holds when the RESPONSE ends — ``on_close`` runs in a ``finally`` around the
    whole ``__call__``, not in the generator's own ``finally``: Starlette cancels the body when the client goes away,
    and can do so before the generator's first step, in which case the generator's ``finally`` never runs.

    With a ``deadline_s``, the response is also ended from outside once that long has passed (B2 review streams-03):
    a generator reads its own clock only between writes, and a write to a client that does not read can wait for
    good. The server then closes the connection, as it does for any response left unfinished, once the client has taken
    what was already written: a browser reconnects to an event stream as after any other end, and reports a download as
    failed."""

    def __init__(self, content: AsyncIterator[str] | Iterator[bytes], *,
                 on_close: Callable[[], Awaitable[None]] | None, deadline_s: float | None, media_type: str,
                 headers: Mapping[str, str]) -> None:
        super().__init__(content, media_type=media_type, headers=headers)
        self._on_close, self._deadline_s = on_close, deadline_s

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        deadline = asyncio.timeout(self._deadline_s)
        try:
            async with deadline:
                await super().__call__(scope, receive, send)
        except TimeoutError:
            if not deadline.expired():
                raise
        finally:
            if self._on_close is not None:
                await self._on_close()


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
