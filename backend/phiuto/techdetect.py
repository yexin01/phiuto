"""``tech.detect`` (``identity/14`` §3, cost class F): which vendors a company's own pages load.

A tech seller's first question about an account is "what do they run?" — the incumbent tool they
would displace, or the platform their product plugs into. The pages the engine already fetched
answer part of it for free: the ``<script src>`` hosts, the ``<meta name="generator">`` tag and the
outbound links (a careers link to a recruiting system, a newsroom on a PR platform). No model, no
extra request, no personal data — a vendor's hostname names a company's supplier, not a person.

What this is and is not (docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md,
S0.6): a detection is evidence that the fetched page *loads* the vendor, dated by the fetch — never
proof of a current contract, and blind to back-office systems a website never shows. It is kept out
of the signal vocabulary and the approach draft on purpose: ``competitor_view`` stays the seller's
*named* competitors, and a detection never moves a confidence dial.

Wired into a run by :func:`company_stack` (competitor spec C2, "What they run"): it reads the pages
each company's assessment already fetched, and any of its team, contact and careers pages the run has
opened since, and it files ``Lead.stack``, the ``tech`` lane's rows and the company's ``study`` event. What a detection says of itself (``basis``) is Phiuto's own
words, from the rule that matched — never the page's text: a generator tag and a script's or a link's
host are the page's to write, and a basis leaves in every export and on the public page.

The rules (``data/vendors.json``) are Phiuto's own, written from each vendor's public domains —
not derived from Wappalyzer or its GPL-3.0 forks.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from .context import Ctx, failure_frames, lane
from .gateway import FetchResult
from .models import StackItem, StackKind
from .provenance import say_study
from .signals import held_pages
from .urls import isolated_site

if TYPE_CHECKING:
    from .qualify import Assessed

log = logging.getLogger("phiuto.techdetect")

RULES_PATH = Path(__file__).parent / "data" / "vendors.json"
# a detection's kind, strongest first: a script the page loads from the vendor beats a link to it (models.StackKind)
_KIND_ORDER = {"script_host": 0, "generator": 1, "script_path": 2, "link_host": 3}
# the engine a detection's provenance row and its study event name — the sources explorer's "a technology check of the
# site" (frontend HonestyLabel.tsx)
ENGINE = "techdetect"


@dataclass(frozen=True)
class Rule:
    vendor: str
    category: str
    script_hosts: tuple[str, ...] = ()
    link_hosts: tuple[str, ...] = ()
    script_path_tokens: tuple[str, ...] = ()
    generator_prefixes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Detection:
    vendor: str
    category: str
    kind: StackKind    # script_host | generator | script_path | link_host
    basis: str         # what was seen, in the rule's words: "script from hs-scripts.com"
    url: str           # the page it was seen on
    seen_at: str = ""  # when that page was fetched


@lru_cache(maxsize=4)
def load_rules(path: Path = RULES_PATH) -> tuple[Rule, ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rules: list[Rule] = []
    for raw in data["vendors"]:
        rule = Rule(vendor=str(raw["vendor"]), category=str(raw["category"]),
                    script_hosts=tuple(h.lower() for h in raw.get("script_hosts", [])),
                    link_hosts=tuple(h.lower() for h in raw.get("link_hosts", [])),
                    script_path_tokens=tuple(t.lower() for t in raw.get("script_path_tokens", [])),
                    generator_prefixes=tuple(g.casefold() for g in raw.get("generator_prefixes", [])))
        if not (rule.script_hosts or rule.link_hosts or rule.script_path_tokens or rule.generator_prefixes):
            raise ValueError(f"vendor rule {rule.vendor!r} matches nothing")
        rules.append(rule)
    return tuple(rules)


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def _is_or_under(host: str, domain: str) -> bool:
    """``js.hs-scripts.com`` is under ``hs-scripts.com``; ``evil-hs-scripts.com`` and
    ``hs-scripts.com.evil.example`` are not."""
    return host == domain or host.endswith("." + domain)


def _matched(hosts: Iterable[str], domains: tuple[str, ...]) -> str:
    """The first of the rule's ``domains`` one of ``hosts`` is or is under — "" for none."""
    return next((d for host in hosts if host for d in domains if _is_or_under(host, d)), "")


def _detect_page(page: FetchResult, rules: tuple[Rule, ...]) -> list[Detection]:
    found: list[Detection] = []
    parsed = page.page
    scripts = [(_host(src), urlparse(src).path.lower()) for src in parsed.script_srcs]
    links = [_host(link.url) for link in parsed.links]
    generator = parsed.generator.casefold()
    for rule in rules:
        hit: tuple[StackKind, str] | None = None
        if domain := _matched((host for host, _path in scripts), rule.script_hosts):
            hit = ("script_host", f"script from {domain}")
        if hit is None and generator and any(generator.startswith(g) for g in rule.generator_prefixes):
            hit = ("generator", f"generator tag names {rule.vendor}")
        if hit is None:
            token = next((t for _host_, path in scripts for t in rule.script_path_tokens if t in path), "")
            if token:
                hit = ("script_path", f"script path contains {token}")
        if hit is None and (domain := _matched(links, rule.link_hosts)):
            hit = ("link_host", f"links to {domain}")
        if hit:
            found.append(Detection(vendor=rule.vendor, category=rule.category, kind=hit[0], basis=hit[1],
                                   url=page.final_url or page.url, seen_at=page.fetched_at))
    return found


def detect(pages: Iterable[FetchResult], rules: tuple[Rule, ...] | None = None) -> list[Detection]:
    """Every vendor the fetched pages show, once each, keeping the strongest sighting."""
    rules = rules if rules is not None else load_rules()
    best: dict[str, Detection] = {}
    for page in pages:
        if not page.ok:
            continue
        for d in _detect_page(page, rules):
            seen = best.get(d.vendor)
            if seen is None or _KIND_ORDER[d.kind] < _KIND_ORDER[seen.kind]:
                best[d.vendor] = d
    return sorted(best.values(), key=lambda d: (d.category, d.vendor))


def company_stack(ctx: Ctx, assessed: Assessed) -> list[StackItem]:
    """What an assessed company runs, as far as the pages the run already fetched through the gateway show it: those of
    its assessment (``Assessed.pages``: its home page and its about page), and its team, contact and careers pages when
    the people search or the careers check opened them (:func:`signals.held_pages`) — read, never asked for, so the
    check costs no request and no model call. Its own pages are on its domain or on the site its home page landed on
    (a ``.se`` that forwards to the group's ``.com``: the about page is found among the links of the page it landed
    on); a page that ended anywhere else (a redirect to a vendor's hosted page) is not the company's own and is not read. Each vendor is a
    ``hit`` in the ``tech`` lane — the page, the vendor, the basis, its category and kind — and the company gets ONE
    ``study`` event however many it runs, zero included: the check ran (ledger Ruling 8). Additive (competitor spec
    C2): a defect here costs the company its stack, never its lead — logged by type and frames, never by message."""
    domain, home = assessed.company.domain, assessed.home
    try:
        own = {domain, isolated_site(home.final_url or home.url)}         # as ``Company.domain`` is keyed
        held = held_pages(ctx, assessed, ("team", "contact", "careers"))
        found = detect(page for page in [*assessed.pages, *held]
                       if isolated_site(page.final_url or page.url) in own)
        stack = [StackItem(vendor=d.vendor, category=d.category, kind=d.kind, basis=d.basis, url=d.url,
                           seen_at=d.seen_at) for d in found]
    except Exception as exc:
        log.error("the tech check failed with %s\n%s", type(exc).__name__, failure_frames(exc))
        return []
    with lane("tech"):
        for item in stack:
            ctx.record_source("hit", engine=ENGINE, tier="free", url=item.url, title=item.vendor, snippet=item.basis,
                              meta={"category": item.category, "kind": item.kind})
    n = len(stack)
    say_study(ctx, "tech", ENGINE, n, domain, f"Tech check: {n} vendor{'' if n == 1 else 's'} seen on {domain}'s own "
                                              "pages.")
    return stack
