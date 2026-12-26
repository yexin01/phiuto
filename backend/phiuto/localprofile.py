"""The local workspace's name, website and profile: one small file beside the database (``workspace.json``), written
atomically and owner-only. Hosted workspaces keep theirs in the control plane; local mode has none and needs none to run.
Moved verbatim from ``server.py`` (WP23); ``write_private`` is also how the upload route keeps a PDF that waits to be read."""

from __future__ import annotations

import json
import os
import secrets
from contextlib import suppress
from pathlib import Path
from typing import Any

from . import auth, tenancy
from .config import Settings

# -- the local workspace's name, website and profile: one small file beside the database. Hosted
#    workspaces keep theirs in the control plane; local mode has none, and needs none to run.
DEFAULT = {"id": tenancy.LOCAL, "name": auth.LOCAL_PRINCIPAL.workspace_name, "website": "", "profile": {}}


def workspace_file(settings: Settings) -> Path:
    return settings.data_dir / "workspace.json"


def read(settings: Settings) -> dict[str, Any]:
    try:
        saved = json.loads(workspace_file(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    merged = {**DEFAULT, **{k: v for k, v in (saved if isinstance(saved, dict) else {}).items()
                            if k in {"name", "website", "profile"}}}
    if not isinstance(merged["profile"], dict):
        merged["profile"] = {}
    return merged


def save(settings: Settings, workspace: dict[str, Any]) -> None:
    """Writes the local workspace's file from ``workspace``: the three keys ``read`` takes back."""
    blob = json.dumps({k: workspace[k] for k in ("name", "website", "profile")}, ensure_ascii=False, allow_nan=False)
    write_private(workspace_file(settings), blob.encode("utf-8"))


def write_private(path: Path, data: bytes) -> None:
    """Atomically, owner-only from the first byte: the parent 0700, the file created 0600 under a
    temporary name and renamed into place. A reader never sees half a file, and nobody else one at all."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.{secrets.token_hex(4)}.part")
    fd = os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(partial, path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    with suppress(OSError):
        os.chmod(path, 0o600)
