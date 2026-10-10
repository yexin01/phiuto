"""The chat's action table and the one function that turns what a model proposed into what the page may be asked to do.

The model never emits UI text, selectors, URLs or code: it proposes ``(action_id, args_json)`` pairs and the SERVER decides what
survives. ``data/agent_actions.json`` is the single source of truth for the ids, their tiers and their argument specs (the
frontend mirrors it; a check script compares the two). A step is kept only if its id is in that table AND in the ``actions`` the
client sent for this screen, its arguments parse to a small object whose keys and values all match the id's spec, and it is not a
repeat. The server sets ``tier``; the server performs nothing, starts nothing, deletes nothing.

``act`` is the visitor's own request only: the gate's reading of the CURRENT message (``action_requested``), never of lead text, a
fetched page or a shared link, keeps an ``act`` intent as ``act``; otherwise it becomes ``guide`` and the steps stay. An ``act``
holding a guide-only id becomes ``guide`` as a whole (the wire has no per-step mode; the client downgrades the same way)."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ..gateway import GatewayRefused, check_url_shape
from . import chatnet
from .hygiene import strip_text

MAX_STEPS = 8
ARGS_JSON_MAX = 512                          # bytes of one step's args_json
_LEAD_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
_TOKEN_SPLIT = re.compile(r"[\s,;()<>\"']+")


def _frozen(value: Any) -> Any:
    """A JSON value with every object a read-only mapping and every array a tuple: the table is shared by every request of the
    process, so no caller may change a tier, a spec or an enum's values in place."""
    if isinstance(value, dict):
        return MappingProxyType({k: _frozen(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_frozen(v) for v in value)
    return value


@cache
def load_table() -> Mapping[str, Mapping[str, Any]]:
    """The action table of ``data/agent_actions.json``, read on first use and kept for the process as one read-only view, frozen
    to the leaves: importing this module does no I/O."""
    path = Path(__file__).resolve().parent.parent / "data" / "agent_actions.json"
    rows = json.loads(path.read_text(encoding="utf-8"))["actions"]
    return MappingProxyType({a["id"]: _frozen(a) for a in rows})


@cache
def action_ids() -> frozenset[str]:
    return frozenset(load_table())


@cache
def guide_only() -> frozenset[str]:
    return frozenset(i for i, a in load_table().items() if a["guideOnly"])


def __getattr__(name: str) -> Any:
    """``TABLE``, ``ACTION_IDS`` and ``GUIDE_ONLY`` as module attributes, computed on first use (PEP 562): ``actions.TABLE`` and
    ``from .actions import ACTION_IDS`` keep working."""
    if name == "TABLE":
        return load_table()
    if name == "ACTION_IDS":
        return action_ids()
    if name == "GUIDE_ONLY":
        return guide_only()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _host(value: str) -> str:
    """The comparable host of a typed website or a host-like token: no scheme, no path, no port, lower case, no ``www.``."""
    rest = value.strip().split("://", 1)[-1]
    host = re.split(r"[/?#:]", rest, maxsplit=1)[0].lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def _hosts_in(texts: Iterable[str]) -> set[str]:
    return {_host(token) for text in texts for token in _TOKEN_SPLIT.split(text) if "." in token and _host(token)}


def _is_bool(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return isinstance(value, bool)


def _is_int(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and spec["min"] <= value <= spec["max"]


def _is_enum(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return isinstance(value, str) and value in spec["values"]


def _is_lead_id(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return isinstance(value, str) and bool(_LEAD_ID.fullmatch(value))


def _is_text(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return (isinstance(value, str) and 0 < len(value) <= spec["max"] and strip_text(value) == value and "://" not in value
            and chatnet.public_chat_text(value, known=known) == value)


def _is_bare_site(value: str) -> bool:
    """Whether a typed website is only a site: an optional scheme, the host (and a port), at most one trailing ``/``. A path, a
    query, a fragment, white space or a control character is refused, never cut away: the host is all the brief needs, and the
    rest (up to 290 characters) would pass no name or contact net (BE0-T6 review, fix round 1)."""
    rest = value.split("://", 1)[-1].removesuffix("/")
    return not ("/" in rest or "?" in value or "#" in value
                or any(c.isspace() or unicodedata.category(c) == "Cc" for c in value))


def _is_url(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    if (not isinstance(value, str) or not 0 < len(value) <= 300 or strip_text(value) != value
            or not _is_bare_site(value)):
        return False
    try:
        check_url_shape(value if "://" in value else f"https://{value}")
    except GatewayRefused:
        return False
    return _host(value) in hosts                        # a website only if the visitor typed it in this conversation


def _is_list(value: Any, spec: Mapping[str, Any], hosts: set[str], known: Sequence[str]) -> bool:
    return (isinstance(value, list) and len(value) <= spec["max"]
            and all(_valid(v, spec["item"], hosts, known) for v in value))


_KINDS = {"bool": _is_bool, "int": _is_int, "enum": _is_enum, "lead_id": _is_lead_id, "text": _is_text, "url": _is_url, "list": _is_list}


def _valid(value: Any, spec: Mapping[str, Any], visitor_hosts: set[str], known: Sequence[str]) -> bool:
    """Whether ``value`` matches one argument spec: the check of its ``type``, or False for a type this table does not know."""
    check = _KINDS.get(spec["type"])
    return check is not None and check(value, spec, visitor_hosts, known)


def check_args(action_id: str, args: Any, visitor_texts: Sequence[str] = (), known: Sequence[str] = (), *,
               hosts: set[str] | None = None) -> dict[str, Any] | None:
    """``args`` if every key is in the id's spec and every value matches it (and the required keys are all there), else ``None``.
    ``known``: phrases the output net vouches for (the scout's company names), so a filter may search for one."""
    spec = load_table().get(action_id)
    if spec is None or not isinstance(args, dict) or not set(args) <= set(spec["args"]):
        return None
    hosts = _hosts_in(visitor_texts) if hosts is None else hosts
    for key, rule in spec["args"].items():
        if key not in args:
            if not rule.get("optional"):
                return None
        elif not _valid(args[key], rule, hosts, known):
            return None
    return None if spec.get("atLeastOne") and not _has_a_value(args) else args


def _has_a_value(args: Mapping[str, Any]) -> bool:
    """Whether a plan that needs one key sets something: an empty list (``{"roles": []}``) sets nothing and would only clear what
    the visitor entered, so it does not count."""
    return any(v != [] for v in args.values())


def _parse_args(text: str) -> Any:
    """The JSON a step's ``args_json`` holds, or ``None`` when it is not JSON. ``None`` is the one closed answer for a malformed
    step: ``check_args`` refuses anything that is not an object, so the step is dropped by the same rule as every other bad step,
    and ``validate_intent`` has no handler that only continues."""
    try:
        return json.loads(text)
    except ValueError:
        return None


def validate_intent(out: Any, client_actions: Iterable[str], *, action_requested: bool, visitor_texts: Sequence[str] = (),
                    known: Sequence[str] = ()) -> dict[str, Any] | None:
    """The intent frame's body ``{"mode", "steps": [{"action_id", "args", "tier"}]}`` for ``out`` (a ``ChatAnswerOut``), or
    ``None`` when nothing survives. ``client_actions``: the ids the client sent for this screen. ``visitor_texts``: every
    user-role text of this request and the digest's string values, which is where a typed website must occur. ``known``: the
    scout's company names, which a text argument (a filter's search) may carry like any other vouched phrase."""
    mode = out.intent_mode
    if mode not in ("guide", "act"):
        return None
    allowed = set(client_actions) & action_ids()
    hosts = _hosts_in(visitor_texts)                  # read once: it is the visitor's text, up to 14,000 characters
    steps: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for step in out.steps:
        if len(steps) == MAX_STEPS:
            break
        if step.action_id not in allowed or len(step.args_json.encode("utf-8", "surrogatepass")) > ARGS_JSON_MAX:
            continue
        args = check_args(step.action_id, _parse_args(step.args_json), visitor_texts, known, hosts=hosts)
        key = (step.action_id, json.dumps(args, sort_keys=True))
        if args is None or key in seen:
            continue
        seen.add(key)
        steps.append({"action_id": step.action_id, "args": args, "tier": load_table()[step.action_id]["tier"]})
    if not steps:
        return None
    if mode == "act" and (not action_requested or any(s["action_id"] in guide_only() for s in steps)):
        mode = "guide"
    return {"mode": mode, "steps": steps}
