"""How the fetcher waits, what it remembers about a host, and what a site says about AI use (docs/adr/0027).

The half of :mod:`phiuto.gateway` that is about manners rather than safety: ``Retry-After`` and slowing down
(RFC 9110 §10.2.3, RFC 6585 §4), robots.txt answers remembered across runs for no longer than the 24 hours RFC 9309
§2.4 allows, names that do not exist, and the published signals by which a site says its pages are not to be fed to an
AI system. Nothing here makes the client look like anything but what it is, and nothing retries around a refusal.

What is remembered is keyed by host, in the workspace's own database (``tables.py``, ``host_memory``): a robots.txt's
directive lines without its comments, and the fact that a name did not resolve. No words of any page.
"""

from __future__ import annotations

import json
import logging
import re
import socket
import sqlite3
import urllib.robotparser
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Iterable, Mapping
from urllib.parse import unquote, urlparse

from .scraping import strip_hidden
from .urls import normalise_url, registrable_domain

log = logging.getLogger("phiuto.politeness")

# ── waiting ──────────────────────────────────────────────────────────────────

RETRY_STATUSES = frozenset({429, 502, 503, 504})    # "not just now": asked once more, never a refusal
SLOW_STATUSES = frozenset({429, 503})               # the host says it has too much to do
RETRY_WAIT_MAX_S = 10.0         # the longest one fetch waits to ask again; asked to wait longer, it does not ask
RETRY_DEFAULT_S = 1.0           # the pause before the one retry when the server names none
SLOW_MAX_S = 30.0               # the slowest a host is paced after it said it was too busy
REST_MAX_S = 3600.0             # the longest a host is left alone on its own say-so


def retry_after_s(value: str, now: datetime | None = None) -> float | None:
    """``Retry-After`` in seconds from now: a number of seconds or an HTTP date (RFC 9110 §10.2.3). ``None`` when the
    header is absent or unreadable; a date already past is 0."""
    value = (value or "").strip()
    seconds = re.fullmatch(r"([0-9]+)(?:\s*,\s*[0-9]+)*", value)        # a number, or one sent twice and joined
    if seconds:
        return float(seconds[1]) if len(seconds[1]) <= 9 else REST_MAX_S
    if not value:
        return None
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max((moment - (now or datetime.now(timezone.utc))).total_seconds(), 0.0)


def slower(current: float, base: float) -> float:
    """The next interval for a host that said it was too busy: double what it was (at least one second), capped."""
    return min(SLOW_MAX_S, 2 * max(current, base, 1.0))


# ── AI-use preferences ───────────────────────────────────────────────────────

_AI_LINES = {"content-signal": ("ai-input", "no"), "content-usage": ("ai-use", "n")}     # directive -> what refuses
_KEPT = frozenset({"user-agent", "allow", "disallow", "crawl-delay", "request-rate", "sitemap", *_AI_LINES})
_AI_RULES_MAX = 1000            # AI-use lines read from one robots.txt: the host chooses how many it prints
_META_SCAN = 200_000            # characters of a page searched for robots meta tags: they stand in the head
_META = re.compile(r"<meta\b[^<>]{0,2000}>", re.I)
_META_NAME = re.compile(r"""(?<![-\w])name\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>`=]+))""", re.I)
_META_CONTENT = re.compile(r"""(?<![-\w])content\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'<>`=]+))""", re.I)


def agent_token(user_agent: str) -> str:
    """The product token a site would name us by (RFC 9309 §2.2.1): "PhiutoDemo/0.1 (...)" -> "phiutodemo"."""
    return (user_agent or "").split("/")[0].split("(")[0].strip().lower()


def directive_lines(lines: Iterable[str]) -> list[str]:
    """The lines of a robots.txt that decide anything, comments removed. Empty lines are kept as they were: the
    standard library's parser reads this list exactly as it would read the whole file."""
    kept: list[str] = []
    for line in lines:
        if not line:
            kept.append("")
            continue
        bare = line.split("#", 1)[0].strip()
        name, colon, value = bare.partition(":")
        if colon and name.strip().lower() in _KEPT:
            kept.append(f"{name.strip()}: {value.strip()}")
    return kept


def _preferences(value: str) -> dict[str, str]:
    """``search=yes, ai-input=no`` (Content Signals) or ``train-ai=n, ai-use=n`` (a structured-field dictionary, whose
    parameters after ";" are dropped) as ``{label: value}``."""
    said: dict[str, str] = {}
    for item in value.lower().split(","):
        label, equals, answer = item.partition("=")
        if equals:
            said[label.strip()] = answer.split(";")[0].strip()
    return said


def _path_matches(pattern: str, path: str) -> bool:
    """A robots path pattern (RFC 9309 §2.2.3: a prefix, "*" any run of characters, "$" the end) against ``path``. By
    scanning, not by a regular expression: the pattern is the host's."""
    anchored = pattern.endswith("$")
    parts = (pattern[:-1] if anchored else pattern).split("*")
    if not path.startswith(parts[0]):
        return False
    position = len(parts[0])
    for index, part in enumerate(parts[1:], 1):
        if anchored and index == len(parts) - 1:
            return path.endswith(part) and len(path) - len(part) >= position
        found = path.find(part, position)
        if found < 0:
            return False
        position = found + len(part)
    return position == len(path) if anchored else True


class HostRules(urllib.robotparser.RobotFileParser):
    """``robotparser`` for allow and disallow, plus what it drops: the AI-use lines (``Content-Signal``,
    ``Content-Usage``), the lines worth remembering across runs, and, for a disallow-all, why the rules were not read."""

    def __init__(self, unread: str = "", *, transient: bool = False) -> None:
        super().__init__()
        self.kept: list[str] = []
        self.unread = unread              # why we have no rules to read; "" when these ARE the host's rules
        self.transient = transient        # ...and whether asking again later may well answer differently
        self._ai: list[tuple[str, str, str]] = []      # (agent, path, "line=yes|no") of every AI-use statement
        self._named: set[str] = set()                  # every crawler the file names, lower-cased

    def parse(self, lines: Iterable[str]) -> None:
        lines = list(lines)
        super().parse(lines)
        self.kept = directive_lines(lines)
        self._ai, self._named = [], set()
        agents: list[str] = []
        in_rules = False
        for line in self.kept:
            name, colon, value = line.partition(":")
            if not colon:
                continue
            name, value = name.strip().lower(), value.strip()
            if name == "user-agent":
                if in_rules:
                    agents, in_rules = [], False
                agents.append(value.lower())
                self._named.add(value.lower())
            elif name != "sitemap" and agents:          # a member line of the group; a sitemap belongs to no group
                in_rules = True
                if name in _AI_LINES and len(self._ai) < _AI_RULES_MAX:
                    path = "/"
                    if value.startswith("/"):
                        path, _space, value = value.partition(" ")
                    label, refusal = _AI_LINES[name]
                    said = _preferences(value)
                    if label in said:
                        # every statement is kept, a permission too: a longer permitted path overrides a refused one
                        self._ai += [(agent, unquote(path), f"{name}={'no' if said[label] == refusal else 'yes'}")
                                     for agent in agents]

    def ai_refused(self, agent: str, url: str) -> bool:
        """Do these rules say the page at ``url`` is not to be input to an AI system? A group applies to ``agent`` as
        its crawl rules do (``urllib.robotparser``: the group's name stands in the token, so "Phiuto" speaks to
        "phiutodemo"); the most specific name that applies speaks, else the "*" group (RFC 9309 §2.2.1). Within one
        kind of line the longest matching path decides, and a refusal wins a tie."""
        if not self._ai:
            return False
        parsed = urlparse(url)
        path = unquote(parsed.path or "/") + (f"?{unquote(parsed.query)}" if parsed.query else "")
        named = [name for name in self._named if name not in ("", "*") and name in agent]
        longest = max(map(len, named), default=0)
        groups = {name for name in named if len(name) == longest} or {"*"}     # two as specific: both are heard
        best: dict[str, tuple[int, bool]] = {}
        for who, pattern, said in self._ai:
            if who not in groups or not _path_matches(pattern, path):
                continue
            line, _equals, answer = said.partition("=")
            found = (len(pattern), answer == "no")
            best[line] = max(best.get(line, found), found)      # longest path first, then "no" over "yes"
        return any(refused for _length, refused in best.values())


def unreadable(why: str, *, transient: bool) -> HostRules:
    """The answer to "we could not read this host's rules" (RFC 9309 §2.3.1.4): everything disallowed. A parser rather
    than a sentinel, so the caching and the ``can_fetch`` call stay one shape."""
    rules = HostRules(unread=why, transient=transient)
    rules.parse(["User-agent: *", "Disallow: /"])
    return rules


def header_refuses_ai(headers: Mapping[str, str], agent: str) -> bool:
    """Response headers that reserve the page from AI input: ``tdm-reservation: 1`` (W3C TDM Reservation Protocol),
    ``Content-Usage: ai-use=n`` (IETF AIPREF) and ``X-Robots-Tag: noai`` for every crawler or for ``agent`` (a
    convention, not a standard). ``headers`` are lower-cased names."""
    if "1" in [part.strip() for part in headers.get("tdm-reservation", "").split(",")]:
        return True
    if _preferences(headers.get("content-usage", "")).get("ai-use") == "n":
        return True
    # Two header lines arrive joined by a comma, so "googlebot: noindex" then "noai" reads exactly like one line that
    # addresses both to googlebot. The cautious reading: a "noai" with no name of its own is said to every crawler
    for token in headers.get("x-robots-tag", "").lower().split(","):
        head, colon, rest = token.partition(":")
        name, said = (head.strip(), rest.strip()) if colon else ("", head.strip())      # "otherbot: noai" names otherbot
        if said == "noai" and name in ("", agent):
            return True
    return False


def meta_refuses_ai(html: str, agent: str) -> bool:
    """The same two statements made in the page: ``<meta name="robots" content="noai">`` (or addressed to ``agent``)
    and ``<meta name="tdm-reservation" content="1">`` (TDM Reservation Protocol, HTML metadata)."""
    head = html[:_META_SCAN]
    low = head.lower()
    if "noai" not in low and "tdm-reservation" not in low:
        return False
    for tag in _META.findall(strip_hidden(head)):
        name, content = _META_NAME.search(tag), _META_CONTENT.search(tag)
        if not name or not content:
            continue
        said = next(g for g in name.groups() if g is not None).strip().lower()
        value = next(g for g in content.groups() if g is not None).strip().lower()
        if said in ("robots", agent) and "noai" in [part.strip() for part in value.split(",")]:
            return True
        if said == "tdm-reservation" and value == "1":
            return True
    return False


# ── what a refusal keeps back (every place a page's words would reach a model) ──


def may_be_read_by_a_model(settings: Any, fetched: Any) -> bool:
    """May this fetched page's words be put into a prompt? No when its site refuses AI use of it and the operator
    honours that (``PHIUTO_HONOUR_AI_PREFERENCES``). Code may read any page: this is only about a model."""
    return not (getattr(settings, "honour_ai_preferences", True) and getattr(fetched, "ai_use", "") == "refused")


def model_may_read(ctx: Any, fetched: Any, *, seam: str) -> bool:
    """:func:`may_be_read_by_a_model` for a step of a run. A page kept back is written to the run's source ledger
    (``meta.stage`` = ``ai_preference``, ``meta.seam`` the step it was kept from), so it is never skipped silently."""
    if may_be_read_by_a_model(ctx.s, fetched):
        return True
    _kept_back(ctx, str(getattr(fetched, "final_url", "") or getattr(fetched, "url", "")), seam)
    return False


def model_may_use_words_of(ctx: Any, url: str, *, seam: str) -> bool:
    """The same question for words code has already taken from a page — a name, a title, a published address — when
    only the page's address is held. The run's own copy of the page answers, else the stored one; an address that
    is no page this run or an earlier one read (a register, a search result) is nobody's refusal."""
    if not (url and getattr(ctx.s, "honour_ai_preferences", True)):
        return True
    held = getattr(ctx.gw, "held", None)
    page = held(url) if held is not None else None
    if page is not None:
        return model_may_read(ctx, page, seam=seam)
    stored = getattr(ctx.store, "get_payload", None)
    try:
        row = stored(normalise_url(url)) if stored is not None else None
    except ValueError:                  # an address no URL parser takes is no page that was read
        row = None
    if not row or row.get("ai_use", "") != "refused":
        return True
    _kept_back(ctx, url, seam)
    return False


def _kept_back(ctx: Any, url: str, seam: str) -> None:
    record = getattr(ctx, "record_source", None)        # a stand-in context may keep no ledger
    if record is not None:
        # ``repeat``: a row of its own about a page already counted, not one more page not fetched
        record("fetch", url=url, outcome="gateway_refused",
               meta={"stage": "ai_preference", "seam": seam, "repeat": True})


# ── what is remembered about a host between runs ─────────────────────────────

ROBOTS_TTL = timedelta(hours=24)        # RFC 9309 §2.4: a cached robots.txt is not used longer than this
DNS_DEAD_TTL = timedelta(hours=1)       # a name registered or repaired this morning is asked again within the hour
_ROBOTS_KEPT_MAX = 100_000              # characters of rules worth keeping; longer ones are read afresh, never cut
_NO_SUCH_NAME = frozenset(code for code in (getattr(socket, "EAI_NONAME", None), getattr(socket, "EAI_NODATA", None))
                          if code is not None)


def no_such_name(exc: BaseException) -> bool:
    """Did the resolver say the name does not exist? A temporary failure, a timeout or a busy resolver did not."""
    return isinstance(exc, socket.gaierror) and exc.errno in _NO_SUCH_NAME


class HostMemory:
    """The ``host_memory`` table. Never a reason for a fetch to fail: a database that cannot answer is an empty memory."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def _read(self, key: str, kind: str, ttl: timedelta) -> str | None:
        try:
            row = self.store.row("SELECT ts,body FROM host_memory WHERE key=? AND kind=?", (key, kind))
        except sqlite3.Error as exc:
            log.warning("reading what is remembered about a host failed with %s", type(exc).__name__)
            return None
        if row is None:
            return None
        try:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(row["ts"])
        except (TypeError, ValueError):
            return None
        return str(row["body"]) if abs(age) < ttl else None        # abs: written while the clock ran ahead

    def _write(self, key: str, kind: str, host: str, body: str) -> None:
        try:
            self.store.write("INSERT OR REPLACE INTO host_memory(key,kind,domain,ts,body) VALUES(?,?,?,?,?)",
                             (key, kind, registrable_domain(host),
                              datetime.now(timezone.utc).isoformat(timespec="seconds"), body))
        except sqlite3.Error as exc:
            log.warning("remembering a host failed with %s", type(exc).__name__)

    def robots(self, origin: str) -> tuple[bool, HostRules | None]:
        """``(remembered, rules)``; rules ``None`` with ``remembered`` True means the host published none."""
        body = self._read(origin, "robots", ROBOTS_TTL)
        if body is None:
            return False, None
        try:
            lines = json.loads(body)
        except ValueError:
            return False, None
        if lines is None:
            return True, None
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            return False, None
        rules = HostRules()
        rules.parse(lines)
        return True, rules

    def save_robots(self, origin: str, rules: HostRules | None) -> None:
        """Keeps an answer the host itself gave: its rules, or that it has none. A disallow-all of ours is not one."""
        if rules is not None and rules.unread:
            return
        body = json.dumps(rules.kept if rules is not None else None, ensure_ascii=False)
        if len(body) <= _ROBOTS_KEPT_MAX:
            self._write(origin, "robots", origin, body)

    def dns_dead(self, host: str) -> bool:
        return self._read(host, "dns", DNS_DEAD_TTL) is not None

    def save_dns_dead(self, host: str) -> None:
        self._write(host, "dns", host, "")
