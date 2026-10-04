"""Freeze a run's web, then replay it with no network (spec 2026-09-24 §5.1 S0.7).

A quality claim has to be re-checkable against the bytes that were graded, and a change to the
engine has to be comparable on the same pages — the live web moves under both. So the pages a run
read are stored content-addressed (``blobs/<sha256>``) with a ``manifest.jsonl`` line per response,
and a replay transport answers from them by the FULL URL, query string included (the fixture
transport maps paths only). A URL that is not in the snapshot answers 599 and is counted as a
miss — a replay never reaches the network.

Recording is **synthetic-only** for now: ``RecordingTransport`` accepts only an in-process
``httpx.MockTransport`` such as the fixture web. Recording real Swedish pages — which name real
people — waits until the E6 assessment covers evaluation as a purpose (spec §5.2 A13); until then the
store would hold personal data for a purpose nobody has assessed.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import httpx

MANIFEST = "manifest.jsonl"
MISS_STATUS = 599
_DIGEST = re.compile(r"[0-9a-f]{64}")


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport, root: Path) -> None:
        if not isinstance(inner, httpx.MockTransport):
            raise TypeError("recording is limited to an in-process transport (the synthetic fixture web) "
                            "until E6 covers evaluation — see phiuto/evalkit/snapshot.py")
        self.inner, self.root = inner, root
        (root / "blobs").mkdir(parents=True, exist_ok=True)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self.inner.handle_async_request(request)
        body = await response.aread()
        digest = hashlib.sha256(body).hexdigest()
        blob = self.root / "blobs" / digest
        if not blob.exists():
            blob.write_bytes(body)
        line = {"url": str(request.url), "status": response.status_code, "sha256": digest,
                "content_type": response.headers.get("content-type", ""),
                "location": response.headers.get("location", "")}
        with (self.root / MANIFEST).open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        return httpx.Response(response.status_code, headers=response.headers, content=body, request=request)


class Snapshot:
    """A frozen web. ``transport`` answers from it; ``misses`` lists every URL it could not."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.index: dict[str, dict[str, object]] = {}
        manifest = root / MANIFEST
        if manifest.exists():
            for raw in manifest.read_text(encoding="utf-8").splitlines():
                if raw.strip():
                    entry = json.loads(raw)
                    if not _DIGEST.fullmatch(str(entry.get("sha256", ""))):
                        continue                                  # a blob name is a digest, never a path
                    self.index[str(entry["url"])] = entry       # the latest capture of a URL wins
        self.misses: list[str] = []
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        entry = self.index.get(str(request.url))
        if entry is None:
            self.misses.append(str(request.url))
            return httpx.Response(MISS_STATUS, text="not in the snapshot", request=request)
        headers = {k: str(entry[v]) for k, v in (("content-type", "content_type"), ("location", "location"))
                   if entry.get(v)}
        blob = self.root / "blobs" / str(entry["sha256"])
        body = blob.read_bytes() if blob.is_file() else b""
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            self.misses.append(str(request.url))            # a changed or missing blob is not the graded page
            return httpx.Response(MISS_STATUS, text="blob does not match the snapshot", request=request)
        return httpx.Response(int(entry["status"]), headers=headers, content=body, request=request)
