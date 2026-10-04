"""Structure-aware extraction on Scrapling's parser — deterministic first, model second.

``identity/13`` §5: *"Deterministic extraction first, LLM only on flagged people/press pages."*
A team page is usually a grid of identical cards, and a grid is something a parser can read
without a model. Three Scrapling features do the work:

* ``find_by_regex`` finds one element that carries a job title;
* ``find_similar`` returns the elements built like its card — the *other* people — and, because
  it matches on structure, it leaves out the customer testimonial three sections down that also
  happens to say "VD";
* ``css(..., auto_save=True)`` / ``css(..., adaptive=True)`` remember the *grid's* fingerprint and
  re-find it after the site is redesigned, so a re-check next month does not start from zero.

What comes out is still only a *proposal*: every name and title goes through the same grounding
gate as a model's output. The one thing structure buys over prose is the contact route — a
``mailto:`` **inside a person's own card** is tied to that person by the employer's markup, not
by a guess about address patterns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Pattern

from scrapling.parser import Selector

# A split point: a dash, bar or bullet between two runs of whitespace, or a line break. It runs over
# text a stranger's page wrote, on the one event loop every client shares, so it must be linear. The
# look-behind lets a match start only where a run of whitespace starts, and the possessive quantifiers
# never give characters back; the plain form (`\s+[—–|•]\s+|\s+-\s+`) re-scanned the rest of a run from
# every position inside it — 32,000 spaces cost ~10 s, and the page cap (2.5 MB) lets a whole page of them in.
_SPLIT = re.compile(r"(?<!\s)\s++[—–|•-]\s++|\n")
# A person's card is a name, a title and a line or two; text longer than this is a section, not read.
_MAX_CARD_TEXT = 4_000
# Titles looked at per page, and whole-document similarity scans per page (one per distinct grid). A team
# page has one grid, two or three with a board and a testimonial strip; the model path reads the rest.
_MAX_TITLE_HITS = 40
_MAX_GRID_SCANS = 4
_NAME =re.compile(r"^[^\W\d_a-zåäöæøü][^\W\d_]*(?:[-'’][^\W\d_]+)*"
                   r"(?:\s+(?:[a-zåäöæøü]{2,3}\s+)?[^\W\d_a-zåäöæøü][^\W\d_]*(?:[-'’][^\W\d_]+)*){1,3}$")
_NOT_A_NAME = re.compile(r"\b(ab|aktiebolag|as|oy|gmbh|ltd|inc|kontakt|contact|team|ledning|om oss|about)\b", re.I)


@dataclass
class Card:
    name: str
    title: str
    email: str = ""


def _fragments(element: Any) -> list[str]:
    text = str(element.get_all_text(separator="\n", strip=True) or "")
    if len(text) > _MAX_CARD_TEXT:
        return []
    return [f.strip(" ,;:") for f in _SPLIT.split(text) if f.strip(" ,;:")]


def _is_name(fragment: str, title_re: Pattern[str]) -> bool:
    return (5 <= len(fragment) <= 60 and bool(_NAME.match(fragment)) and not title_re.search(fragment)
            and not _NOT_A_NAME.search(fragment) and "@" not in fragment)


def _parse(element: Any, title_re: Pattern[str]) -> Card | None:
    fragments = _fragments(element)
    if not fragments or len(fragments) > 9:              # a whole section, not one person's card
        return None
    names = [f for f in fragments if _is_name(f, title_re)]
    if len(names) != 1:                                  # several names = a grid, not one person's card
        return None
    name = names[0]
    title = next((f for f in fragments if f != name and title_re.search(f) and len(f) <= 90), "")
    if not name or not title:
        return None
    href = element.css('a[href^="mailto:"]::attr(href)').get() or ""
    return Card(name=name, title=title, email=str(href)[7:].split("?")[0].strip().lower())


def _card_for(hit: Any, title_re: Pattern[str]) -> Any | None:
    """The smallest element around a title that also holds a name: the person's card."""
    node = hit
    for _ in range(4):
        if node is None or node.tag in {"body", "html", "main"}:
            return None
        if _parse(node, title_re):
            return node
        node = node.parent
    return None


def _collect(similar: list[Any], title_re: Pattern[str]) -> list[Card]:
    out: dict[str, Card] = {}
    for element in similar:
        parsed = _parse(element, title_re)
        if parsed:
            out.setdefault(parsed.name.casefold(), parsed)
    return list(out.values())


def _node(element: Any) -> Any:
    """The lxml node under a Scrapling wrapper: one object per node for as long as anything holds it (lxml
    hands back the live proxy), so a set of them is a set of nodes. Not ``getpath``: that counts preceding
    siblings on every call, which is quadratic inside one large grid (5.9 s for 38,000 cards)."""
    return element._root


def _selector(html: str, url: str, storage_file: Path | None) -> Selector:
    if storage_file is None:
        return Selector(html, url=url)
    storage_file.parent.mkdir(parents=True, exist_ok=True)
    return Selector(html, url=url, adaptive=True, storage_args={"storage_file": str(storage_file), "url": url})


def _grid_cards(grid: Any, title_re: Pattern[str]) -> list[Card]:
    cards: dict[str, Card] = {}
    for child in grid.children:
        parsed = _parse(child, title_re)
        if parsed:
            cards.setdefault(parsed.name.casefold(), parsed)
    return list(cards.values()) if len(cards) >= 2 else []


def people_cards(html: str, url: str, title_re: Pattern[str], *, storage_file: Path | None = None,
                 identifier: str = "") -> list[Card]:
    """People from a card grid (``[]`` if the page has none). A lone card is not trusted — one name
    beside one title is as likely a testimonial or a byline, and telling those apart is the model
    path's job."""
    page = _selector(html, url, storage_file)
    best: list[Card] = []
    best_card: Any = None
    covered: set[Any] = set()      # nodes already read as part of a grid an earlier title led to
    scans = 0
    for hit in list(page.find_by_regex(title_re, first_match=False) or [])[:_MAX_TITLE_HITS]:
        card = _card_for(hit, title_re)
        if card is None or _node(card) in covered:
            continue
        # `find_similar` walks the whole document, and the page is somebody else's: it runs once per grid,
        # and at most _MAX_GRID_SCANS times a page. Once per title it cost 40 scans of a large page
        # (4.7 s for 0.5 MB, on the event loop every client shares).
        if scans == _MAX_GRID_SCANS:
            break
        scans += 1
        similar = [card, *card.find_similar()]
        covered.update(_node(e) for e in similar)
        cards = _collect(similar, title_re)
        if len(cards) > len(best):
            best, best_card = cards, card
    if len(best) < 2 or best_card is None:
        return []
    # Fingerprint the GRID, never a card. Scrapling's adaptive storage keeps an element's own
    # text: for a card that is "Karin Lindqvist — Hållbarhetschef" — a person's data in a second
    # SQLite file the erasure primitive does not know about. A grid container's fingerprint is
    # structure only (tag, classes, child tags) — except that it also stores the PARENT's own text
    # (``parent_text``, scrapling.core.utils._StorageTools.element_to_dict), which on a team page is
    # "Kontakta vår VD Olle Parentsson direkt." as often as not. A grid with text of its own, or
    # under a parent with text of its own, is not saved.
    grid = best_card.parent
    if storage_file is not None and identifier and grid is not None and not _has_own_text(grid) \
            and (grid.parent is None or not _has_own_text(grid.parent)):
        page.save(grid._root, identifier)
    return best


def _has_own_text(element: Any) -> bool:
    """The text an element holds directly (before its first child) — what adaptive storage keeps."""
    return bool(str(element.text or "").strip())


def relocate_cards(html: str, url: str, title_re: Pattern[str], *, storage_file: Path, identifier: str) -> list[Card]:
    """Adaptive re-find: the grid fingerprinted on an earlier run, located in today's markup even
    after a redesign. Relocation is a similarity match, so its answer is *validated* — the element
    (or one just inside it, when a wrapper was added) must really be a grid of people — and an
    unconvincing match returns ``[]`` so the caller detects the grid afresh."""
    page = _selector(html, url, storage_file)
    fingerprint = page.retrieve(identifier)
    if not fingerprint:
        return []
    for candidate in list(page.relocate(fingerprint, selector_type=True) or [])[:3]:
        for grid in [candidate, *candidate.children]:
            cards = _grid_cards(grid, title_re)
            if cards:
                return cards
    return []


def sitemap_urls(xml: str, limit: int = 2000) -> list[str]:
    """``<loc>`` values from a sitemap or sitemap index — a site's own list of its pages, which
    finds the team page that no homepage link and no keyword would."""
    # lxml refuses a str that carries its own encoding declaration — and nearly every real sitemap
    # opens with <?xml version="1.0" encoding="UTF-8"?>. Drop the declaration; the text is decoded already.
    xml = re.sub(r"^\s*<\?xml[^>]*\?>", "", xml, count=1)
    try:
        page = Selector(xml)
        locs = page.xpath("//*[local-name()='loc']/text()").getall()
    except Exception:
        return []
    return [str(u).strip() for u in locs[:limit] if str(u).strip().startswith("http")]
