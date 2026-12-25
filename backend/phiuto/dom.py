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

A grid of "name, title" cards is not always the company's own people: a testimonial or customer
grid looks the same. So the page is also read for WHOSE VOICE a piece of it is
(:func:`page_voices`): containers a site marks as testimonials, quotes, reviews, customers or
references — by element, class, id, microdata or the heading over them — and each card says
whether it stands in one. Which cards are believed is ``people``'s decision.

Nor is such a grid always people at all: products, services, partners and offices are built the same way. The
caller says which headings give a sign of a person's name, and a box of cards that mostly gives none is left to the
model (:func:`_of_people`).

Schema.org ``Person`` markup (:func:`schema_people`) is read here too: the employer's own
statement of who holds which title, with no model and no guess about layout.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import Any, Pattern

from lxml import etree
from scrapling.parser import Selector

from .htmltext import mailto_addresses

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
# Relocation compares the saved fingerprint with every element, and each comparison lists that element's siblings:
# quadratic in a page a stranger wrote (a minute at 29,000 siblings), and the caller's time limit stops only the
# waiting, not the thread. A page with more elements than this is read afresh instead.
_MAX_RELOCATE_ELEMENTS = 4_000
_NAME =re.compile(r"^[^\W\d_a-zåäöæøü][^\W\d_]*(?:[-'’][^\W\d_]+)*"
                   r"(?:\s+(?:[a-zåäöæøü]{2,3}\s+)?[^\W\d_a-zåäöæøü][^\W\d_]*(?:[-'’][^\W\d_]+)*){1,3}$")
_NOT_A_NAME = re.compile(r"\b(ab|aktiebolag|as|oy|gmbh|ltd|inc|kontakt|contact|team|ledning|om oss|about)\b", re.I)
# Scrapling's adaptive store is one SQLite file opened by a new connection per page, and pages are parsed in worker
# threads (``people``): its connections are opened, read and written one at a time. Parsing and matching are not held.
_STORAGE_LOCK = threading.Lock()


@dataclass
class Card:
    name: str
    title: str
    email: str = ""                 # the first of ``emails``
    emails: tuple[str, ...] = ()    # every address a ``mailto:`` inside this card writes to
    lines: tuple[str, ...] = ()     # the card's other fragments: a testimonial's company often stands on its own line
    quoted: bool = False            # the card stands in a testimonial, quote, review or customer container
    has_quote: bool = False         # the card holds a quotation of its own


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
    emails = tuple(dict.fromkeys(address.lower() for link in _node(element).iter("a")
                                 for address in mailto_addresses(link.get("href") or "")))
    return Card(name=name, title=title, email=emails[0] if emails else "", emails=emails,
                lines=tuple(f for f in fragments if f not in (name, title)))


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


def _collect(similar: Iterable[Any], title_re: Pattern[str], voices: dict[Any, str] | None = None,
             nodes: dict[str, Any] | None = None) -> list[Card]:
    """One card per name among ``similar``. With ``voices`` (:func:`_voice_containers`) each card says whether it is
    somebody else's voice; a name read both inside such a container and outside it is the one outside. ``nodes`` is
    filled with where each name's card stands."""
    out: dict[str, Card] = {}
    for element in similar:
        parsed = _parse(element, title_re)
        if not parsed:
            continue
        if voices is not None:
            node = _node(element)
            parsed.quoted = node in voices or any(a in voices for a in node.iterancestors())
            parsed.has_quote = next(node.iter("blockquote", "q"), None) is not None
        kept = out.get(parsed.name.casefold())
        if kept is None or (kept.quoted and not parsed.quoted):
            out[parsed.name.casefold()] = parsed
            if nodes is not None:
                nodes[parsed.name.casefold()] = _node(element)
    return list(out.values())


def _node(element: Any) -> Any:
    """The lxml node under a Scrapling wrapper: one object per node for as long as anything holds it (lxml
    hands back the live proxy), so a set of them is a set of nodes. Not ``getpath``: that counts preceding
    siblings on every call, which is quadratic inside one large grid (5.9 s for 38,000 cards)."""
    return element._root


def _undeclared(markup: str) -> str:
    """``markup`` without its XML declaration: lxml refuses a ``str`` that carries its own encoding declaration, and
    the text is decoded already."""
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", markup, count=1)


def _selector(html: str, url: str, storage_file: Path | None) -> Selector:
    html = _undeclared(html)
    if storage_file is None:
        return Selector(html, url=url)
    storage_file.parent.mkdir(parents=True, exist_ok=True)
    with _STORAGE_LOCK:                 # the constructor opens the store and creates its table
        return Selector(html, url=url, adaptive=True, storage_args={"storage_file": str(storage_file), "url": url})


def _grid_cards(grid: Any, title_re: Pattern[str], voices: dict[Any, str] | None = None,
                nodes: dict[str, Any] | None = None) -> list[Card]:
    cards = _collect(grid.children, title_re, voices, nodes)
    return cards if len(cards) >= 2 else []


def _of_people(cards: list[Card], nodes: dict[str, Any],
               person: Callable[[Card], bool]) -> tuple[list[Card], list[Card]]:
    """``cards`` split into those that stand among people and the rest. A grid of products, services, partners or
    offices is built like a staff grid ("Smart Flow — Energy Controller"), so each box of cards is judged by its
    headings: where at least two in three give a sign of a person's name (``person``) the box is people and is kept
    whole, an unusual name among them too; otherwise none of it is. A card's box is the nearest element around it
    that holds another card: two grids built alike are one set to ``find_similar``, and the people in one must not
    vouch for the products in the other."""
    held: dict[Any, int] = {}                           # cards under each element, counted no further than three
    for card in cards:
        for a in nodes[card.name.casefold()].iterancestors():
            held[a] = held.get(a, 0) + 1
            if held[a] > 2:     # shared before this card, so is all above it: without this, depth times cards
                break
    boxes: dict[Any, list[Card]] = {}
    for card in cards:
        box = next((a for a in nodes[card.name.casefold()].iterancestors() if held[a] > 1), None)
        boxes.setdefault(box, []).append(card)
    people = {id(card) for box in boxes.values() if 3 * sum(map(person, box)) >= 2 * len(box) for card in box}
    return [c for c in cards if id(c) in people], [c for c in cards if id(c) not in people]


def people_cards(html: str, url: str, title_re: Pattern[str], *, storage_file: Path | None = None,
                 identifier: str = "", keep: Callable[[Card], bool] | None = None,
                 person: Callable[[Card], bool] | None = None, passed_over: list[Card] | None = None) -> list[Card]:
    """People from a card grid (``[]`` if the page has none). A lone card is not trusted — one name
    beside one title is as likely a testimonial or a byline, and telling those apart is the model
    path's job.

    ``keep`` chooses which cards are wanted: a grid is still recognised by all its cards, but the grid returned is
    the one with the most wanted cards, and only those — so a larger testimonial grid cannot hide the team below
    it. Without ``keep`` every card of the largest grid is returned (the name filter wants them all).

    ``person`` says whether a card's heading reads as a person's name; only cards that stand among such headings are
    returned (:func:`_of_people`), and the wanted ones left out for lack of them are added to ``passed_over``."""
    page = _selector(html, url, storage_file)
    voices = None if keep is None else _voice_containers(page._root)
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
        nodes: dict[str, Any] = {}
        cards = _collect(similar, title_re, voices, nodes)
        if len(cards) < 2:
            continue
        wanted = cards if keep is None else [c for c in cards if keep(c)]
        if person is not None:
            wanted, rest = _of_people(wanted, nodes, person)
            if passed_over is not None:
                passed_over.extend(rest)
        if len(wanted) > len(best):
            best, best_card = wanted, card
    if best_card is None:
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
        with _STORAGE_LOCK:
            page.save(grid._root, identifier)
    return best


def _has_own_text(element: Any) -> bool:
    """The text an element holds directly (before its first child) — what adaptive storage keeps."""
    return bool(str(element.text or "").strip())


def relocate_cards(html: str, url: str, title_re: Pattern[str], *, storage_file: Path, identifier: str,
                   keep: Callable[[Card], bool] | None = None, person: Callable[[Card], bool] | None = None,
                   passed_over: list[Card] | None = None) -> list[Card]:
    """Adaptive re-find: the grid fingerprinted on an earlier run, located in today's markup even
    after a redesign. Relocation is a similarity match, so its answer is *validated* — the element
    (or one just inside it, when a wrapper was added) must really be a grid of people — and an
    unconvincing match returns ``[]`` so the caller detects the grid afresh. ``keep``, ``person`` and
    ``passed_over`` as in :func:`people_cards`: a match with no wanted card among people is no match."""
    page = _selector(html, url, storage_file)
    with _STORAGE_LOCK:
        fingerprint = page.retrieve(identifier)
    if not fingerprint or next(islice(page._root.iter(etree.Element), _MAX_RELOCATE_ELEMENTS, None), None) is not None:
        return []
    voices = None if keep is None else _voice_containers(page._root)
    for candidate in list(page.relocate(fingerprint, selector_type=True) or [])[:3]:
        for grid in [candidate, *candidate.children]:
            nodes: dict[str, Any] = {}
            cards = _grid_cards(grid, title_re, voices, nodes)
            wanted = cards if keep is None else [c for c in cards if keep(c)]
            rest: list[Card] = []
            if person is not None:
                wanted, rest = _of_people(wanted, nodes, person)
            if wanted:
                if passed_over is not None:
                    passed_over.extend(rest)
                return wanted
    return []


# ── whose voice a piece of a page is ─────────────────────────────────────────

# Words in a class or id that mark a container as other people's words about the company (en, sv, no, da, de). A
# class name that also says staff is the company's own ("team-quotes").
_VOICE_WORDS = frozenset(           # a testimonial word says it on its own
    "testimonial testimonials citat citaten sitat sitater zitat zitate omdome omdomen omdöme omdömen kundcase "
    "kundcitat kundroster kundröster kundenstimmen kundestemmer kundeudtalelser".split())
# A CMS also writes these for its own plumbing ("entity-reference", "quote-button", "client-only"): each marks a block
# only where the class name says nothing else but how it is laid out, or pairs it with a second of the three kinds.
_SAID_SECTIONS = frozenset("quotes reviews references referenser referanser referencer referenzen".split())
_SAID_ONE = frozenset("quote review reference referens referanse referenz".split())
_CUSTOMER_SECTIONS = frozenset("customers clients kunder kunden".split())
_CUSTOMER_ONE = frozenset("customer client kund kunde".split())
_STORY_WORDS = frozenset("story stories case cases voices feedback say says logo logos happy nöjda".split())
_LAYOUT_WORDS = frozenset(
    "section block blocks container wrapper wrap list grid row col column item items card cards slider carousel swiper "
    "slide slides area box module widget content inner main page featured latest author text our my vara våra vare "
    "vores unsere wp elementor paragraph field name type node view views".split())
# "has-testimonials", "js-reviews", "quotes-enabled": what a page has switched on, not what this block is
_FLAG = re.compile(r"^(?:has|with|no|js)[-_]|[-_](?:enabled|disabled)$")
_STAFF_WORDS = frozenset("team teams staff medarbetare personal employee employees people management ledning ansatte "
                         "medarbejdere mitarbeiter contact kontakt".split())
_CAMEL = re.compile(r"(?<=[a-zåäöæø])(?=[A-ZÅÄÖÆØ])")
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
_PAGE_LEVEL = frozenset({"html", "body", "main", "head"})           # a theme's class on these marks nothing
_SECTIONS = frozenset({"section", "article", "main", "body"})
# A heading that says the block under it is what others say (all quantifiers bounded: a heading is a stranger's text).
_VOICE_HEADING = re.compile(
    r"testimonial|kundcitat|kundröst|kundomdöm|kundcase|\bomdömen\b|\breferenser\b|\breferences\b|\breferanser\b|"
    r"\breferencer\b|\breferenzen\b|kundenstimmen|kundestemmer|kundeudtalelser|(?:customer|client) stories|"
    r"\b(?:vad|hva|hvad|what|was)\b[^.!?]{0,40}\b(?:kund|customer|client)\w{0,8}\b[^.!?]{0,30}"
    r"\b(?:säger|tycker|sier|siger|say|says|sagen)\b|"
    r"\b(?:säger|tycker|sier|siger|sagen|say)\b[^.!?]{0,20}"
    r"\b(?:kunder|kunderna|kundene|kunderne|kunden|customers|clients)\b|"
    r"^\W{0,3}(?:våra|vores|våre|our|unsere) (?:kunder|kunden|customers|clients)\b", re.I)
_STAFF_HEADING = re.compile(
    r"\b(?:team\w{0,4}|medarbetare|personal\w{0,3}|staff|ledning\w{0,8}|management|kontakt\w{0,8}|contact|people|"
    r"anställda|employees|ansatte|medarbejdere|mitarbeiter\w{0,3}|henkilöstö|tiimi)\b", re.I)
_QUOTE_MARKS = frozenset("\"'“”„«»‘’")
_MAX_VOICE_HEADINGS = 20            # each walks the blocks after it: a page of a thousand such headings stays linear
_MAX_HEADING_TEXT = 200


@dataclass
class Voices:
    """A page's text by whose it is: ``marked`` (testimonial, review, customer or reference containers), ``quoted``
    (bare quotations — ``blockquote``, ``q``, a figure around one) and ``outside`` (everything else)."""

    outside: str = ""
    marked: str = ""
    quoted: str = ""


def _class_marks(value: str) -> str:
    """What a class or id says of its block: "voice" (testimonials, reviews, customers, references), "bare" (one such
    word in the singular and nothing but layout beside it, which a page's own wrapper may carry too) or ""."""
    found = ""
    for name in value[:500].split():
        lowered = _CAMEL.sub("-", name).lower()
        words = set(re.findall(r"[^\W\d_]+", lowered))
        if words & _STAFF_WORDS or _FLAG.search(lowered):
            continue
        if words & _VOICE_WORDS:
            return "voice"
        said = words & (_SAID_SECTIONS | _SAID_ONE)
        customer = words & (_CUSTOMER_SECTIONS | _CUSTOMER_ONE)
        if not said and not customer:
            continue
        if bool(said) + bool(customer) + bool(words & _STORY_WORDS) >= 2:
            return "voice"
        if any(len(w) > 1 for w in words - said - customer - _LAYOUT_WORDS):    # a single letter is a prefix ("c-quote")
            continue
        if said & _SAID_SECTIONS or customer & _CUSTOMER_SECTIONS:
            return "voice"
        found = "bare"
    return found


def _page_wrappers(root: Any, among: list[Any]) -> set[Any]:
    """Which of ``among`` hold the page's h1 or most of its text: those wrap the page, whatever their class says. One
    pass over the tree, however many are asked about."""
    h1 = next(root.iter("h1"), None)
    above_h1 = set() if h1 is None else set(h1.iterancestors())
    sizes: dict[Any, int] = {}
    for _event, element in etree.iterwalk(root, events=("end",), tag=etree.Element):
        own = 0 if element.tag in {"script", "style"} else len((element.text or "").strip())
        sizes[element] = own + sum(sizes.get(child, 0) + len((child.tail or "").strip()) for child in element)
    total = sizes.get(root, 0)
    return {e for e in among if e in above_h1 or sizes.get(e, 0) * 2 > total}


def _heading_text(element: Any) -> str:
    """A heading's words, from a bounded number of its nodes: nested headings must not be read once per level."""
    nodes = islice(element.iter(etree.Element), 40)
    parts = [t for e in nodes for t in (e.text, None if e is element else e.tail) if t]
    return " ".join(" ".join(parts).split())[:_MAX_HEADING_TEXT]


def _under_heading(heading: Any) -> Iterator[Any]:
    """The blocks a heading introduces: what follows it (or follows its wrapper, when the heading stands alone in
    one, without leaving its section) up to the next heading that opens a section of its own — a higher one, one about
    the company's staff, or an equal one that is not a card's (a person's name, a quotation)."""
    node = heading
    while node.getnext() is None and node.tag not in _SECTIONS:
        parent = node.getparent()
        if parent is None or parent.tag in _PAGE_LEVEL:
            break
        node = parent
    rank = int(heading.tag[1])
    for sibling in node.itersiblings():
        if not isinstance(sibling.tag, str):
            continue
        first = sibling if sibling.tag in _HEADINGS else next(sibling.iter(*_HEADINGS), None)
        if first is not None:
            found, words = int(first.tag[1]), _heading_text(first)
            if (found < rank or _STAFF_HEADING.search(words)
                    or (found == rank and not _NAME.match(words) and words[:1] not in _QUOTE_MARKS)):
                return
        yield sibling


def _voice_containers(root: Any) -> dict[Any, str]:
    """The containers of a parsed page that hold somebody else's words: node -> "marked" or "quote"."""
    out: dict[Any, str] = {}
    headings: list[Any] = []
    bare: list[Any] = []
    for element in root.iter(etree.Element):
        tag = element.tag
        if tag in _HEADINGS and len(headings) < _MAX_VOICE_HEADINGS:
            text = _heading_text(element)
            if _VOICE_HEADING.search(text) and not _STAFF_HEADING.search(text):
                headings.append(element)
        if tag in _PAGE_LEVEL:
            continue
        marks = f"{element.get('class', '')} {element.get('id', '')}"
        kind = (element.get("itemtype") or "") + " " + (element.get("itemprop") or "")
        if tag in {"blockquote", "q"}:
            # its own classes ("wp-block-quote") say only that it is a quotation; "testimonial" says more
            marks = re.sub(r"(?i)block|quote[sd]?", " ", marks)
            out[element] = "marked" if _class_marks(marks) else "quote"
            if tag == "blockquote":
                for parent in islice(element.iterancestors(), 3):  # <figure><blockquote/><figcaption>who said it
                    if parent.tag == "figure":
                        out.setdefault(parent, "quote")
                        break
        elif "schema.org/Review" in kind or kind.strip().endswith("review"):
            out[element] = "marked"
        elif (said := _class_marks(marks)) == "voice":
            out[element] = "marked"
        elif said:
            bare.append(element)
    if bare:
        wrappers = _page_wrappers(root, bare)
        out.update((element, "marked") for element in bare if element not in wrappers)
    for heading in headings:
        for block in _under_heading(heading):
            out[block] = "marked"
    return out


def page_voices(html: str, url: str) -> Voices:
    """The page's text split by voice (:class:`Voices`), in one pass over its own parse."""
    root = Selector(_undeclared(html), url=url)._root
    etree.strip_elements(root, "script", "style", "noscript", "template", "svg", with_tail=False)
    containers = _voice_containers(root)
    said: dict[str, list[str]] = {"": [], "quote": [], "marked": []}
    inside = [""]                       # the voice of every open element: a testimonial stays one all the way down
    for event, element in etree.iterwalk(root, events=("start", "end"), tag=etree.Element):
        if event == "start":
            voice = inside[-1] if inside[-1] == "marked" else containers.get(element) or inside[-1]
            inside.append(voice)
            said[voice].append(element.text or "")
        else:
            inside.pop()
            said[inside[-1]].append(element.tail or "")
    return Voices(outside=" ".join(filter(None, said[""])), marked=" ".join(filter(None, said["marked"])),
                  quoted=" ".join(filter(None, said["quote"])))


# ── schema.org Person ────────────────────────────────────────────────────────

# Properties under which a Person is somebody ABOUT the page or the company — a writer, a reviewer, a customer — and
# types whose people are the same. Read case-folded.
_NOT_STAFF_PROPERTIES = frozenset(
    "author creator contributor editor reviewedby review reviews translator performer speaker attendee sponsor funder "
    "mentions comment publisher customer client composer actor alumni itemreviewed about".split())
_NOT_STAFF_TYPES = frozenset("review article blogposting newsarticle comment quotation event creativework".split())
_MAX_JSONLD_SCRIPTS = 20
_MAX_JSONLD_CHARS = 200_000
_MAX_JSONLD_VALUES = 5_000
_MAX_SCHEMA_PEOPLE = 100


@dataclass
class SchemaPerson:
    name: str
    title: str
    email: str = ""
    works_for: str = ""         # the organisation the markup names, "" when it names none


def _text_of(value: Any) -> str:
    """A JSON-LD text value: a string, ``{"@value"|"name": …}``, or the first of a list of those."""
    if isinstance(value, list):
        value = next((v for v in value if isinstance(v, (str, dict))), None)
    if isinstance(value, dict):
        value = value.get("@value") or value.get("name")
    return " ".join(value.split())[:200] if isinstance(value, str) else ""


def _mail_of(value: str) -> str:
    value = value.strip()
    found = mailto_addresses(value if value[:7].lower() == "mailto:" else f"mailto:{value}")
    return found[0].lower() if len(found) == 1 else ""


def _person(props: dict[str, Any]) -> SchemaPerson | None:
    name = _text_of(props.get("name")) or " ".join(
        part for part in (_text_of(props.get("givenName")), _text_of(props.get("familyName"))) if part)
    title = _text_of(props.get("jobTitle"))
    if not name or not title:
        return None
    return SchemaPerson(name=name, title=title, email=_mail_of(_text_of(props.get("email"))),
                        works_for=_text_of(props.get("worksFor")))


def _jsonld_people(data: Any, budget: list[int]) -> Iterator[SchemaPerson]:
    stack = [data]
    while stack and budget[0] > 0:
        node = stack.pop()
        budget[0] -= 1
        if isinstance(node, list):
            stack.extend(reversed(node[:budget[0]]))
            continue
        if not isinstance(node, dict):
            continue
        kinds = node.get("@type")
        types = {str(k).rsplit("/", 1)[-1].casefold() for k in (kinds if isinstance(kinds, list) else [kinds])}
        if types & _NOT_STAFF_TYPES:
            continue
        if "person" in types:
            person = _person(node)
            if person:
                yield person
            continue
        stack.extend(reversed([v for k, v in node.items() if str(k).casefold() not in _NOT_STAFF_PROPERTIES]))


def _item_types(element: Any) -> str:
    return (element.get("itemtype") or "").rstrip("/").rsplit("/", 1)[-1].casefold()


def _microdata_value(element: Any, prop: str) -> str:
    """The property's value, from a bounded part of its element: items may be nested hundreds deep."""
    for attribute in (["content"] + (["href"] if prop == "email" else [])):
        if element.get(attribute):
            return str(element.get(attribute))[:300]
    return " ".join(" ".join(part[:300] for part in islice(element.itertext(), 40)).split())[:300]


def _microdata_person(scope: Any) -> SchemaPerson | None:
    """The properties of ONE item: a nested item's (the employer's own ``name``) are its own, except that
    ``worksFor``'s name is read for who employs the person."""
    props: dict[str, str] = {}
    stack = list(scope)[::-1]
    while stack:
        element = stack.pop()
        if not isinstance(element.tag, str):
            continue
        prop = element.get("itemprop") or ""
        nested = element.get("itemscope") is not None
        if prop in {"name", "givenName", "familyName", "jobTitle", "email"} and not nested and prop not in props:
            props[prop] = _microdata_value(element, prop)
        if prop == "worksFor" and prop not in props:
            named = next((e for e in element.iter(etree.Element) if e.get("itemprop") == "name"), None)
            props[prop] = _microdata_value(named if named is not None else element, "name")
        if not nested:
            stack.extend(list(element)[::-1])
    return _person(props)


def schema_people(html: str, url: str) -> list[SchemaPerson]:
    """Every schema.org ``Person`` with a job title in the page's JSON-LD and microdata, less those the markup puts
    forward as writers, reviewers or customers. What the markup says, unchecked: ``people`` gates it."""
    root = Selector(_undeclared(html), url=url)._root
    found: list[SchemaPerson] = []
    budget = [_MAX_JSONLD_VALUES]
    scripts = [e for e in root.iter("script") if (e.get("type") or "").strip().lower() == "application/ld+json"]
    for script in scripts[:_MAX_JSONLD_SCRIPTS]:
        raw = (script.text or "").strip()
        if not raw or len(raw) > _MAX_JSONLD_CHARS:
            continue
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):        # a broken or absurdly nested block costs itself only
            continue
        for person in _jsonld_people(data, budget):
            found.append(person)
            if len(found) >= _MAX_SCHEMA_PEOPLE:
                return found
    scopes = (e for e in root.iter(etree.Element) if e.get("itemscope") is not None and _item_types(e) == "person")
    for scope in islice(scopes, _MAX_SCHEMA_PEOPLE):
        if any((a.get("itemprop") or "").casefold() in _NOT_STAFF_PROPERTIES or _item_types(a) in _NOT_STAFF_TYPES
               for a in (scope, *scope.iterancestors())):
            continue
        person = _microdata_person(scope)
        if person:
            found.append(person)
    return found[:_MAX_SCHEMA_PEOPLE]


def is_name(fragment: str, title_re: Pattern[str]) -> bool:
    """Is ``fragment`` shaped like one person's name — the test a card's name meets."""
    return _is_name(fragment, title_re)


def sitemap_urls(xml: str, limit: int = 2000) -> list[str]:
    """``<loc>`` values from a sitemap or sitemap index — a site's own list of its pages, which
    finds the team page that no homepage link and no keyword would."""
    # nearly every real sitemap opens with <?xml version="1.0" encoding="UTF-8"?>
    try:
        page = Selector(_undeclared(xml))
        locs = page.xpath("//*[local-name()='loc']/text()").getall()
    except Exception:
        return []
    return [str(u).strip() for u in locs[:limit] if str(u).strip().startswith("http")]
