"""Name-shaped text, in a scout an anonymous visitor reads (progress Rulings 47 and 62: the founder's "no person
names, profile links or personal quotes", 2026-09-28), and which candidate may be one person's own business
(Ruling 61).

Roles-only (Ruling 15) took away the structured ``Person`` fields. What page and model TEXT can still carry is
this module's business: a criterion quote "Grundare Anna Svensson leder bolaget", a signal summary "Erik Berg
appointed CFO", a press URL ``/erik-berg-utsedd-till-ny-cfo``. Pure functions over strings — no model, no network;
one data file of our own is read at import — so the engine applies them at the source, before a visitor's result
is stored, and the public serialiser can run the same net a second time.

A text names someone (Ruling 62) when it holds
  (a) a given name from Phiuto's own list (``data/given_names.json``) beside a capitalised word that could be a
      surname — "Anna Svensson", "Ebba von Sydow", "ERIK BERG" — unless the caller vouches for both words;
  (b) two or more capitalised words the caller does not vouch for, within two words of a person-role cue
      (grundare, vd, CEO, CFO, founder, chef, direktör, ordförande, ansvarig, head, manager, partner, said …):
      "CEO Satya Nadella", "Anna Svensson, VD"; or
  (c) any word of a name the run already knows (``known``: the card grids of the pages it fetched — never a word
      this filter left out, so one blanked headline cannot poison another company's quotes and URLs).
A legal form and up to two words before it name a company ("Resembles Bergslagen Stål AB"), and the words either
side of it are weighed on their own. What the caller vouches for (``allow_set``: the company, the seller, the
competitors, the market and the role to reach), and what is never a name here — legal forms, months, weekdays,
countries, role words, the business and study vocabulary below, and, for (b), places — never make a name.
Title Case business text ("Company Announces New Expansion Plans", "Nordic Timber Group Opens Plant") passes.

The documented residual in text: a name absent from the list with no role word beside it, one capitalised given
name on its own ("Anna leder bolaget"), a surname before its given name with no role word beside it ("Svensson
Anna leder bolaget"), a name in lower case, a person whose name IS the vouched company's name, and a URL path that
carries a name the run never saw that is not a given-surname slug. In the Ruling 61 check: a candidate whose name
and domain carry no given name is never checked ("Lindqvist Konsult" at karinlindqvist.se); and outside Sweden a
sole trader's own VAT or register number — a Norwegian ENK's org.nr, a Danish CVR, a Finnish Y-tunnus, a German
USt-IdNr — reads as a company's, because only a Swedish number is checked for a personnummer, so a person-named
sole trader that prints one is listed under that name.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

from . import contact
from .htmltext import find_orgnr, valid_orgnr

# Characters that hide a word boundary or reorder what a reader sees: bidirectional controls, joiners, the soft
# hyphen — deleted. Zero-width SPACES stand where a space was meant, so they become one.
_HIDDEN = re.compile("[­͏؜ᅟᅠ឴឵᠎‌‍‎‏"
                     "‪-‮⁦-⁩ㅤﾠ]")
_ZERO_WIDTH_SPACE = re.compile("[​⁠﻿]")
# Latin look-alikes from Cyrillic and Greek: "Svensson" spelt with a Cyrillic "e" (U+0435) is the same name to a
# reader. Written as escapes, so the table reads as what it maps.
_CONFUSABLE = str.maketrans(
    "аеорсухіјѕһ"
    "АВЕКМНОРСТУХІЈЅ"
    "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧονι",
    "aeopcyxijsh" "ABEKMHOPCTYXIJS" "ABEZHIKMNOPTYXovi")
_LETTERS = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ł": "l", "þ": "th", "ð": "d", "ı": "i"})
_WORD = re.compile("[^\\W\\d_]+(?:['’\\-‐][^\\W\\d_]+)*")      # a hyphen or apostrophe joins one name
_PART = re.compile("['’\\-‐]")
_SPACE = re.compile("[ \t    ]+")      # what may stand between two words of ONE name
_LINE_BREAKS = re.compile(r"\s+")      # what a page's markup turns <br>, <td>, <p> and a card into: a name split over them
_URL_TOKEN = re.compile(r"[^0-9a-z]+")


def clean(text: str) -> str:
    """The text as a reader sees it: compatibility forms folded (mathematical bold letters are letters), hidden
    characters out."""
    return _HIDDEN.sub("", _ZERO_WIDTH_SPACE.sub(" ", unicodedata.normalize("NFKC", text)))


# ── the readings of a text ───────────────────────────────────────────────────
#
# A name is written the way a reader will read it, not the way a regular expression can: "Anders-Karlsson", "AndersKarlsson",
# "Anders_Karlsson", "A n d e r s  K a r l s s o n", "A.n.d.e.r.s K.a.r.l.s.s.o.n", a zero-width character where the space
# belongs, "Anders&nbsp;Karlsson", the same name under a right-to-left override (final review 2026-09-30, ``C1``). One
# reading of a text cannot serve them all — a hidden character is a space where it stands between two words and nothing where
# it stands inside one — so a text is read in several ways (:func:`_readings`) and withheld when ANY of them holds a name:
# a name a reader can see is a name whichever way the bytes were written.

# Small capitals are capital letters to a reader: "ᴀnders ᴋᴀrlsson" reads "Anders Karlsson".
_SMALL_CAPS = str.maketrans("\u1d00\u0299\u1d04\u1d05\u1d07\ua730\u0262\u029c\u026a\u1d0a\u1d0b\u029f\u1d0d\u0274\u1d0f"
                            "\u1d18\u0280\ua731\u1d1b\u1d1c\u1d20\u1d21\u028f\u1d22", "ABCDEFGHIJKLMNOPRSTUVWYZ")
# What a reader does not see: formatting characters (zero-width, bidirectional, tag, soft hyphen), combining marks that
# no letter carries after normalisation, controls, and the fillers that draw nothing.
_WHITESPACE_CONTROLS = frozenset("\t\n\r\x0b\x0c\x1c\x1d\x1e\x1f\x85")
_FILLERS = "\u115f\u1160\u3164\uffa0"


def _unseen_class() -> str:
    """The regular-expression class of every character a reader does not see, from the Unicode tables: the basic plane,
    the musical formatting characters and the tags and variation selectors of plane 14."""
    hidden = [cp for cp in (*range(0x10000), *range(0x1D100, 0x1D200), *range(0xE0000, 0xE0200))
              if (unicodedata.category(chr(cp)) in ("Cf", "Mn", "Me", "Cc") and chr(cp) not in _WHITESPACE_CONTROLS)
              or chr(cp) in _FILLERS]
    spans: list[tuple[int, int]] = []
    for cp in hidden:
        if spans and spans[-1][1] == cp - 1:
            spans[-1] = (spans[-1][0], cp)
        else:
            spans.append((cp, cp))
    return "[" + "".join(f"\\U{a:08x}" if a == b else f"\\U{a:08x}-\\U{b:08x}" for a, b in spans) + "]"


_UNSEEN = re.compile(_unseen_class())
_RTL_OPENERS = frozenset("\u202b\u202e\u2067")          # RLE, RLO, RLI: what follows is drawn back to front
_RTL_CLOSERS = frozenset("\u202c\u2069")                  # PDF, PDI


def _drawn(text: str) -> str:
    """``text`` as a right-to-left override draws it: the run after U+202E is shown back to front, so "‮nossralK srednA" reads
    "Anders Karlsson"."""
    out: list[str] = []
    run: list[str] | None = None
    for c in text:
        if c in _RTL_OPENERS:
            if run is not None:
                out.extend(reversed(run))
            run = []
        elif c in _RTL_CLOSERS:
            if run is not None:
                out.extend(reversed(run))
            run = None
        elif run is not None:
            run.append(c)
        else:
            out.append(c)
    if run is not None:
        out.extend(reversed(run))
    return "".join(out)


# Letters written out one by one: "A n d e r s", "A.n.d.e.r.s", "A-N-D-E-R-S" (the same separator all along, so two words
# spaced out with a wider gap between them stay two).
_SPELLED_RUN = re.compile("(?<![^\\W\\d_])[^\\W\\d_]([ .\\-_·•*/\u00a0])(?:[^\\W\\d_]\\1)+[^\\W\\d_](?![^\\W\\d_])")
# A run of punctuation, digits or underscores between a letter and a CAPITALISED word (a capital and a lower-case letter), no
# space in it: "Anders-Karlsson", "Anders_Karlsson", "Anders.Karlsson", "Anders2Karlsson". A lower-case word after a hyphen
# ("Mark-up", "Co-founder") is no second name, nor is an acronym ("OpenAI", "MARK_SIZE", "RUNS_PER_DAY"): an all-capitals name
# written with separators ("ANDERS-KARLSSON") is the documented residual, the price of not reading every constant as a person.
_LOWER = "".join(c for c in map(chr, range(0x61, 0x250)) if unicodedata.category(c) == "Ll")
_UPPER = "".join(c for c in map(chr, range(0x41, 0x250)) if unicodedata.category(c) == "Lu")
_JOINED = re.compile(f"(?<=[^\\W\\d_])(?:(?!\\s)[\\W\\d_])+(?=[{_UPPER}][{_LOWER}])")
_CAMEL = re.compile(f"(?<=[{_LOWER}])(?=[{_UPPER}][{_LOWER}])")


def _spread(text: str) -> str:
    """``text`` with the words a reader sees in it put back apart: spelled-out letters joined, a separator between two
    capitalised words a space, a lower-to-upper case change inside a word a space. Only for reading a text for names: a
    word that is one in the text ("HubSpot") is two here."""
    text = _SPELLED_RUN.sub(lambda m: m.group(0)[::2], text)
    text = _JOINED.sub(" ", text)
    return _CAMEL.sub(" ", text)


def _readings(text: str) -> list[tuple[str, bool]]:
    """Every way a reader may read ``text`` for a name, the one the net always read (:func:`clean`) first, each with whether
    it is SPREAD. A reading is the text with markup and percent-escapes decoded or not, drawn back to front or not, and its
    unseen characters deleted or spaces; and each of those again with the words put back apart (:func:`_spread`)."""
    base = unicodedata.normalize("NFKC", text)
    seeds = [base]
    decoded = contact.decoded(base)
    if decoded != base:
        seeds.append(decoded)
    seeds += [_drawn(seed) for seed in seeds if not _RTL_OPENERS.isdisjoint(seed)]      # an override may itself be an escape
    reads: dict[str, bool] = {_HIDDEN.sub("", _ZERO_WIDTH_SPACE.sub(" ", base)): False}      # what ``clean`` reads
    for seed in seeds:
        variants = (seed,) if _UNSEEN.search(seed) is None else (_UNSEEN.sub("", seed), _UNSEEN.sub(" ", seed))
        for variant in variants:
            reads.setdefault(variant if variant.isascii() else variant.translate(_SMALL_CAPS), False)
    for read in list(reads):
        reads.setdefault(_spread(read), True)
    return list(reads.items())


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word.translate(_CONFUSABLE))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().translate(_LETTERS)


_fold_short = lru_cache(maxsize=1 << 15)(_fold)
_FOLD_CACHED_MAX = 48        # a name's word; the cache never holds a stranger's long token, whatever a text is made of


def fold(word: str) -> str:
    """One spelling per name: look-alikes, accents and case folded ("Åström", "ÅSTRÖM", "Astrom" → "astrom"). A short word
    is cached: a scout folds the same few thousand words over and over, and a text is read in several ways
    (:func:`_readings`); a long one (a URL path, a token of a hostile page) is folded and forgotten, so the cache is bounded
    in bytes as well as in entries."""
    return _fold_short(word) if len(word) <= _FOLD_CACHED_MAX else _fold(word)


_APART = re.compile("(['’\\-‐])")


# Given names that, folded, are another word: "Åsa" is Norway's company form "ASA", "Pär" the word "par".
_KEPT_APART = frozenset({"åsa", "pär"})


def _token(word: str) -> str:
    """:func:`fold` for a word weighed as part of a name, but a name of ``_KEPT_APART`` keeps its own letters: folded,
    Åsa Lindqvist would read as a registered company rather than a person."""
    written = unicodedata.normalize("NFC", word).casefold()
    if not any(name in written for name in _KEPT_APART):
        return fold(word)
    return "".join(piece if piece in _KEPT_APART else fold(piece) for piece in _APART.split(written))


def _words(*groups: str) -> frozenset[str]:
    """A word list as ``fold`` spells it: the lists are compared with folded words."""
    return frozenset(fold(w) for group in groups for w in group.split())


# Function words, capitalised only because a sentence or a heading starts with them: they END a run, so
# "Kontakta Anna Svensson" still holds the run "Anna Svensson" and "The About page" holds none.
_STOP = _words(
    "the a an and or but nor so our we us you your it its this that these those their they them he she his her "
    "in on at for from to of by with since after before during when while if is are was were be been has have "
    "had do does did all any each every new more most read see about contact home welcome why what how who where "
    "which not no yes here there also then than now just only very according",
    "vi vår våra vårt det den dem en ett och eller men om på med för till från av som är var har hade hos sedan nu "
    "här där alla nya vill kan ska läs mer se mot under över efter före utan inom genom kontakta välkommen enligt",
    "og til fra er",
    "die der das dem des und oder wir unser unsere unseren ein eine einen mit für bei im am zum zur ist sind war "
    "auf aus nach vor über seit kontakt willkommen",
    "me ja")
# Lower-case particles inside one name: "Ebba von Sydow", "Carl af Ugglas", "Anna de la Cruz".
_PARTICLES = _words("von van der den de af av da di du la le zu ten ter del dos das vom zum zur y bin ibn al")
_LEGAL_FORMS = _words(
    "ab aktiebolag aktiebolaget hb handelsbolag kb kommanditbolag ltd limited plc llc llp lp inc incorporated corp "
    "corporation oy oyj as asa a/s aps i/s ivs gmbh ag kg ohg ug bv nv sa sas sarl sl srl spa sro se ou uab sia ehf hf")
# Word pairs, folded and without dots, that make a form of their own: "Ek. för.", "Sp. z o.o.".
_LEGAL_FORM_PHRASES = frozenset({"ek for", "sp z oo"})
LEGAL_FORMS = _LEGAL_FORMS      # the one list of legal-form words, for the modules that key a company by name (Q1)
_LISTED = "publ"                # Swedish "(publ)": a listed AB's marker, part of the registered name, not of the company


def company_key(name: str) -> str:
    """A company's name as two spellings of one registration compare: its words folded (case, accents, look-alikes),
    the legal form and the "(publ)" marker left out — "Hallsta Verkstad AB (publ)", "Aktiebolaget Hallsta Verkstad"
    and "HALLSTA VERKSTAD AB" are one key, "hallsta verkstad"; "" when nothing but a form is left. For telling a run's
    companies apart (Q1 item 15); never the store's fold, which keys stored erasure digests (Q1 REVISION 3)."""
    words = (fold(w) for w in re.findall(r"[^\W_]+(?:/[^\W_]+)*", name or ""))
    return " ".join(w for w in words if w not in LEGAL_FORMS and w != _LISTED)


def has_legal_form(name: str) -> bool:
    """Is ``name`` written as a registered name — a legal form in it as a company prints one ("Hallsta Verkstad AB",
    "Aktiebolaget Hallsta Verkstad", "Nordic Steel AS", "Acme B.V.", "(publ)") — rather than a brand ("Hallsta",
    "Atlas")? Two registered names with one :func:`company_key` are one company; a brand shares its word with other
    firms (Q1 review M-2). A lower-case "as" or "se" is a word, not a form (:func:`_form_width`)."""
    raw = [m.group(0) for m in _FORM_TOKEN.finditer(clean(name or ""))]
    folded = [fold(word) for word in raw]
    widths = [_form_width(word, f) for word, f in zip(raw, folded)]
    return any(f == _LISTED or width == 1 or (width < 0 and _phrase_width(folded, j) > 0)
               for j, (f, width) in enumerate(zip(folded, widths)))


# Months and weekdays — English, Swedish, Norwegian/Danish, German, Finnish. The short forms apart: "Jan" is a
# month on a date line and the commonest given name there is, so only the full words keep a word off the name list.
_CALENDAR = _words(
    "january february march april may june july august september october november december "
    "januari februari mars maj juni juli augusti oktober januar februar marz mai desember dezember "
    "tammikuu helmikuu maaliskuu huhtikuu toukokuu kesakuu heinakuu elokuu syyskuu lokakuu marraskuu joulukuu "
    "monday tuesday wednesday thursday friday saturday sunday mandag tisdag onsdag torsdag fredag lordag sondag "
    "tirsdag montag dienstag mittwoch donnerstag freitag samstag sonntag maanantai tiistai keskiviikko torstai "
    "perjantai lauantai sunnuntai")
_MONTH_SHORT = _words("jan feb mar apr jun jul aug sep sept oct nov dec")
# Countries and regions a scout's market is named by.
_COUNTRIES = _words(
    "sweden sverige norway norge denmark danmark finland suomi iceland island germany deutschland austria osterreich "
    "switzerland schweiz netherlands nederland belgium france spain portugal italy ireland poland estonia latvia "
    "lithuania europe europa european nordic nordics norden scandinavia skandinavien united kingdom states america "
    "usa uk eu")
# Role words: a title beside a name is still a name, a title on its own is not one.
_ROLES = _words(
    "ceo cfo coo cto cmo cio cso cpo chro vd vvd chief officer executive financial operating operations technology "
    "technical marketing sales commercial sustainability hr head director manager president vice senior founder "
    "cofounder co-founder partner owner chairman chairwoman chair board ordforande styrelseordforande grundare "
    "grundaren delagare agare chef ansvarig direktor ledare verkstallande managing general geschaftsfuhrer "
    "geschaftsfuhrerin leiter leiterin toimitusjohtaja johtaja")
# Acronyms a B2B page puts side by side.
_ACRONYMS = _words("esg csrd esrs gri csr iso it ai b2b saas crm erp api kpi sbti ghg sfdr seo sem ppc")
_NEVER_A_NAME = _LEGAL_FORMS | _CALENDAR | _MONTH_SHORT | _COUNTRIES | _ROLES | _ACRONYMS
# What names nobody when it stands alone. A month or a country can: Jan, April and India are people too
NO_NAME_ALONE = _LEGAL_FORMS | _ROLES | _ACRONYMS
# The business and study vocabulary a scout's pages, headlines, job ads and summaries are written in (Ruling 62's
# "study vocabulary"): a given name beside one of these is a company or a product ("Martin Engineering", "Oscar
# Properties"), and a run of them beside a role word is a job title ("Head of Customer Success"). So is the
# ordinary word after a given name that is also an ordinary word, in a URL, on a button or in a price
# (``per-user-per-month``, ``rut-avdrag``, ``grace-period``, "Edit Profile", "Pris Per Månad", "Per Capita"): "per"
# and "rut" stay on the list, and ``per-ekstrom`` is still a name. Words that are also common surnames (Park,
# Stone, Power, Case, Berg, Lund, Holm, Strand …) are deliberately NOT here.
_VOCABULARY = _words(
    "account accounts accounting acquisition acquires acquired ads advisory affairs agency agile air alliance "
    "analytics announces announced annual app apps architecture area assets associate assistant association audit "
    "automation automotive award awards bank banking benefits beta bio boost brand branding browser build builds "
    "business buyer buyers campaign capita capital care career careers center centre certified chain change channel "
    "chemicals circular city clean client clients climate cloud coach code commerce communications community company "
    "companies compliance computing conference construction consult consultant consultants consulting content "
    "contract control corporate council country customer customers cyber data deal deals delivery department deputy "
    "design designer developer development devices digital direct distribution division earnings ecommerce "
    "economics edition education electric electrical electronics emissions energy engine engineer engineering "
    "enterprise environment environmental equipment equity event events excellence expands expansion experience "
    "expert experts export facility factory finance fintech fleet food foods forum foundation fund funding future "
    "gas global goods governance grid group growth guide hardware health healthcare hires hiring holding holdings "
    "hub human hydrogen impact import industrial industries industry infrastructure innovation insights institute "
    "insurance integration intelligence interim international investment investments investor investors joins "
    "lab labs launch launches leader leaders leadership learning legal lending logistics machine machines "
    "maintenance management manufacturing market markets materials media medical member members metal metals mobile "
    "mobility month motors network networks news office offices online operations opens opportunity optimization "
    "order orders packaging partners partnership partnerships payments people performance period pharma planning "
    "plans plant plants plastics platform plus policy portfolio premium press pro process procurement product "
    "production products professional professionals profile program programme project projects properties property "
    "public purchasing quality raises recruitment recycling regional relations release renewable renewables report "
    "reporting reports research resources retail revenue review risk robotics round safety science sciences search "
    "seat seats sector security series service services shares shipping shop site smart social software solar "
    "solution solutions sourcing space specialist sports staff standard startup steel storage strategy studio "
    "studios success suite summit supply support sustainable system systems talent talks target targets tax team "
    "teams tech technologies telecom tools total trade trading training transformation transport transportation "
    "travel trends trust union unit update updates user users value ventures vision water web webinar week wind "
    "wireless work works workshop world year zero",
    "affarsutveckling avdrag bolag bolaget bygg byggnad byra ekonomi elektronik energi fastighet fastigheter finans "
    "forbund forening foretag forsakring forsaljning forvaltning gjuteri glas gruppen handel hallbarhet "
    "hallbarhetsrapport industri industrier inkop koncern koncernen konsult konsulter konsulting kund kunder "
    "kvalitet lager livsmedel logistik lakemedel manad marknad marknadsforing maskin maskiner mekan mekanik mekaniska "
    "miljo nyheter personal plast produktion rapport redovisning region regionen reklam revision service stal "
    "svets system teknik tillverkning tjanster tra utveckling vecka verkstad verkstader",
    "gesellschaft gruppe industrie technik vertrieb")
# Places, for (b) only: "Försäljningschef för Västra Götaland" is a job, not a person. Not a bar to (a) — Lund,
# Berg and Falun are surnames too, and "Anna Lund" is a name.
_PLACES = _words(
    "skane blekinge halland vastra ostra norra sodra gotaland varmland orebro vastmanland uppsala stockholm "
    "sodermanland ostergotland jonkoping kronoberg kalmar gotland dalarna gavleborg vasternorrland jamtland "
    "vasterbotten norrbotten smaland bohuslan dalsland vastergotland narke uppland halsingland medelpad "
    "angermanland lappland harjedalen norrland svealand malardalen bergslagen oresund goteborg gothenburg malmo "
    "vasteras linkoping helsingborg norrkoping umea gavle boras eskilstuna sodertalje karlstad vaxjo halmstad "
    "sundsvall lulea ostersund kristianstad skovde kopenhamn koping oslo bergen trondheim stavanger kobenhavn "
    "copenhagen aarhus odense aalborg helsinki helsingfors espoo tampere turku oulu reykjavik berlin hamburg "
    "munchen munich frankfurt london manchester amsterdam rotterdam brussels bruxelles madrid barcelona milan "
    "milano rome roma vienna wien zurich warsaw tallinn riga vilnius dublin west east north south northern "
    "southern western eastern central greater county lan kommun")
# Person-role cues (Ruling 62 (b)): a capitalised run this close to one is a person, not a heading.
_CUES = _words(
    "grundare grundaren medgrundare founder founders cofounder co-founder vd vvd ceo cfo coo cto cmo cio cso cpo "
    "chro cro president chairman chairwoman chairperson chair ordforande styrelseordforande direktor director head "
    "manager chef ansvarig partner owner agare delagare officer geschaftsfuhrer geschaftsfuhrerin toimitusjohtaja "
    "johtaja sjef said says sade sager utsedd utses appointed tilltrader")
# Nordic titles are compounds: hållbarhetschef, försäljningsdirektör, kvalitetsansvarig.
_CUE_ENDINGS = ("chef", "direktor", "ansvarig", "ordforande", "grundare", "sjef", "johtaja")
# English nouns that also end a product's or a programme's name: "Google Tag Manager", "Partner Program". Written
# right after a run, joined by a space, they are part of that name and not a title beside a person.
_WEAK_CUES = _words("manager director partner head officer owner chef chair")
_NOT_A_SURNAME = _STOP | _NEVER_A_NAME | _VOCABULARY
# The parts of a URL that are the web's own words, not a slug's: "/karin.html" names nobody after "karin".
_URL_NOISE = _words("html htm php asp aspx jsp pdf www com org net se no dk fi de en sv amp utm index")

GIVEN_NAMES_PATH = Path(__file__).parent / "data" / "given_names.json"


def is_place(word: str) -> bool:
    """Is ``word`` a region, a city or a country this module knows? "Platschef på Gotland" names where the job is, not
    another organisation (``people``)."""
    folded = fold(word)
    return folded in _PLACES or folded in _COUNTRIES


def _load_given(path: Path) -> frozenset[str]:
    """The given names, folded — less every word this module already reads as something else, so a list entry can
    never turn a month, a country, a role or a business word into a name."""
    data = json.loads(path.read_text(encoding="utf-8"))
    names = {fold(name) for group in data["names"].values() for name in group}
    return frozenset(names - _STOP - _VOCABULARY - _LEGAL_FORMS - _CALENDAR - _COUNTRIES - _ROLES - _ACRONYMS)


_GIVEN = _load_given(GIVEN_NAMES_PATH) | _KEPT_APART


def _parts(folded: str) -> list[str]:
    return [p for p in _PART.split(folded) if p]


def _vouched(folded: str, allow: frozenset[str]) -> bool:
    """Vouched for by the caller or never a name here: a known name's word written here is then not that name."""
    return (folded in allow or folded in _NEVER_A_NAME
            or all(p in allow or p in _NEVER_A_NAME for p in _parts(folded)))


def _common(folded: str, allow: frozenset[str]) -> bool:
    """A word a role word may stand beside without naming anyone: vouched, vocabulary or a place."""
    def one(word: str) -> bool:
        return word in allow or word in _NEVER_A_NAME or word in _VOCABULARY or word in _PLACES
    return one(folded) or all(one(p) for p in _parts(folded))


def _given(folded: str) -> bool:
    """A given name on Phiuto's list ("Anna", "Anna-Lena")."""
    parts = _parts(folded)
    return folded in _GIVEN or (len(parts) > 1 and all(p in _GIVEN for p in parts))


def is_given_name(word: str) -> bool:
    """Is ``word`` a given name this module knows?"""
    return _given(fold(word))


def _surname_like(folded: str) -> bool:
    return folded not in _NOT_A_SURNAME and not all(p in _NOT_A_SURNAME for p in _parts(folded))


def _in(folded: str, allow: frozenset[str]) -> bool:
    return folded in allow or all(p in allow for p in _parts(folded))


def _a_name(first: str, second: str, allow: frozenset[str]) -> bool:
    """Rule (a) on two folded words: a given name, then a word that could be a surname — unless the caller vouches
    for BOTH ("Martin Servera" of Martin & Servera). One vouched word is not enough either way: the place Victoria
    does not make "Victoria Lind" a place, and the family firm Svensson Bygg does not make "Anna Svensson" a firm."""
    return _given(first) and _surname_like(second) and not (_in(first, allow) and _in(second, allow))


_INITIAL_DOT = re.compile(r"\.[ \t]{0,2}")
# Words before an initial that say a person follows: a contact verb ("Kontakta", "Ring", "Skriv till"), a sign-off ("Mvh",
# "Hälsningar"), and the role cues (:func:`_is_cue`: "Grundaren", "VD"). After one, an initial and a surname are a person's
# even beside a legal form or a second initial ("Ring H. Svensson AS", "Grundaren L. M. Ericsson").
_PERSON_BEFORE = _words("kontakta kontakt kontaktperson ring ringa call contact ask fraga mejla maila skriv write email "
                        "mvh halsningar hilsen regards attn")
# Words that open a registered name before its founder's initials ("Telefonaktiebolaget L. M. Ericsson", "Bröderna A. B.
# Svensson"), besides a legal form ("Oy G. W. Sohlberg").
_FIRM_OPENERS = _words("bröderna brødrene gebrüder firma")


def _a_firm_word(folded: str) -> bool:
    return folded in _LEGAL_FORMS or folded in _FIRM_OPENERS or folded.endswith(("aktiebolag", "aktiebolaget"))


def _with_an_initial(text: str, toks: list[re.Match[str]], folded: list[str], allow: frozenset[str]) -> bool:
    """Rule (e), "Anna S." and "A. Svensson": a given name then ONE capital letter and a full stop (a surname shortened),
    or one capital letter and a full stop then a word that ends like a Nordic family name (security plan name-01). Both
    need the full stop and, for the second, the surname ending, so a list marker ("A. Berg" aside), a heading ("Plan A.
    Intro") or an enumeration does not read as a person. Never when the caller vouches for both words, nor when the
    initial is part of a company's registered name (:func:`_initials_of_a_firm`)."""
    def initial(m: re.Match[str]) -> bool:
        return len(m.group(0)) == 1 and m.group(0).isupper()

    for k in range(len(toks) - 1):
        a, b = toks[k], toks[k + 1]
        gap = text[a.end():b.start()]
        if initial(a) and _INITIAL_DOT.fullmatch(gap):
            if (len(b.group(0)) >= 3 and _capitalised(b.group(0), folded[k + 1]) and folded[k + 1].endswith(_SURNAME_ENDINGS)
                    and not _in(folded[k + 1], allow) and not _initials_of_a_firm(text, toks, folded, k)):
                return True
        elif (len(b.group(0)) == 1 and b.group(0).isupper() and _capitalised(a.group(0), folded[k])
              and _SPACE.fullmatch(gap) and text[b.end():b.end() + 1] == "." and _given(folded[k])
              and not _in(folded[k], allow)):
            return True
    return False


def _initials_of_a_firm(text: str, toks: list[re.Match[str]], folded: list[str], k: int) -> bool:
    """Is the initial ``toks[k]``, with the surname after it, part of a company's registered name? It is when a legal form
    stands within the two words after the surname ("A. Ahlström Oy", "G. Nilsson Bygg AB": a form and up to two words
    before it name a company, as :func:`_segments` reads one — not "SE", which is Sweden as often), or when it is a
    second initial after a word that opens a firm's name ("Telefonaktiebolaget L. M. Ericsson"). Initials on their own
    ("C. J. Andersson") are a person's, and neither holds after a word that says a person follows
    (:data:`_PERSON_BEFORE`, a role cue, one function word between allowed: "Skriv till O. Hansen Oy") — review
    2026-10-07: "Kontakta P. G. Svensson" and "Ring H. Svensson AS" were let through."""
    first = k
    while (first and len(toks[first - 1].group(0)) == 1 and toks[first - 1].group(0).isupper()
           and _INITIAL_DOT.fullmatch(text[toks[first - 1].end():toks[first].start()])):
        first -= 1
    before = first - 1
    if before >= 0 and not (folded[before] in _PERSON_BEFORE or _is_cue(folded[before])) and folded[before] in _STOP:
        before -= 1                                          # "Skriv till O. Hansen Oy": the cue one word further back
    if before >= 0 and (folded[before] in _PERSON_BEFORE or _is_cue(folded[before])):
        return False

    def side(j: int) -> bool:
        return j < len(toks) and _SPACE.fullmatch(text[toks[j - 1].end():toks[j].start()]) is not None

    def form(j: int) -> bool:
        return _form_width(toks[j].group(0), folded[j]) == 1 and folded[j] != "se"

    s = k + 1                                                # the surname
    if side(s + 1) and (form(s + 1) or (_capitalised(toks[s + 1].group(0), folded[s + 1]) and side(s + 2) and form(s + 2))):
        return True
    return first < k and first > 0 and _a_firm_word(folded[first - 1]) and side(first)


_COMMA_ONLY = re.compile(r"\s{0,2},\s{0,2}")
# What a Nordic family name ends in. Rule (d) reads the directory form only after a word that ends like one: a product or
# a place before a comma ("Fly, Claude via Bedrock"; "Galley, Mark") is not a surname, and a differential run over 47,000
# comma-lines of this repository's own prose found exactly those false positives when any capitalised word was accepted.
#
# KNOWN, KEPT: a list of Swedish municipalities in which one ends like a family name and the next is a given name too —
# "Hallsberg, Nora", "Lund, Mark" — reads as the directory form and is withheld. That is the safe side, and telling
# them apart takes a list of every Nordic municipality. A place before such a pair is not an exemption either: it would
# be a way to carry "Lund, Mark" (a person) past this net behind one place name.
_SURNAME_ENDINGS = ("son", "sen", "berg", "gren", "strom", "lund", "qvist", "kvist", "dahl", "blom", "lind", "nen",
                    "ius", "hammar", "stedt")


def _surname_comma_given(text: str, toks: list[re.Match[str]], folded: list[str], allow: frozenset[str]) -> bool:
    """Rule (d), "Svensson, Anna": a capitalised word that could be a surname, a comma, and a given name — the directory
    form (security plan name-01). Read only across a comma and one capitalised given name, and never when the caller
    vouches for both words, so a list of places or products ("Paris, Louis Vuitton" aside) is not a person. Nor when the
    given name opens a company's name (:func:`_opens_a_company_name`): a customer wall "Atlas Copco, Ericsson, Oscar
    Properties" lost its whole text (review 2026-10-06). Only what follows the given name decides that, never what comes
    before the pair (above)."""
    for k in range(len(toks) - 1):
        a, b = toks[k], toks[k + 1]
        if (_COMMA_ONLY.fullmatch(text[a.end():b.start()]) and _capitalised(a.group(0), folded[k])
                and _capitalised(b.group(0), folded[k + 1]) and folded[k].endswith(_SURNAME_ENDINGS)
                and _a_name(folded[k + 1], folded[k], allow) and not _opens_a_company_name(text, toks, folded, k + 1)):
            return True
    return False


# The business words that name a part of a firm or a person's work in it — a department, a function, a job — and not a
# firm: after a given name they are a directory's entry ("Lindqvist, Maria Inköp", "Hansen, Ole Service", "Berg, Lisa
# Ekonomi"), not a company's name the way "Oscar Properties" or "Linus Health" is one (review 2026-10-07).
_DEPARTMENTS = _words(
    "account accounts accounting advisory affairs analytics assistant associate audit branding business buyer buyers "
    "campaign care career careers client clients coach communications compliance consultant consultants content "
    "control customer customers cyber data delivery department deputy design designer developer development digital "
    "distribution division ecommerce economics education engineer engineering environment environmental events expert "
    "experts export facility finance fleet governance growth hiring human import infrastructure innovation insights "
    "integration intelligence interim investor investors leader leaders leadership learning legal logistics maintenance "
    "management manufacturing media member members office offices operations order orders payments people performance "
    "planning press procurement product production products professional professionals program programme project "
    "projects purchasing quality recruitment relations reporting research resources retail revenue review risk safety "
    "security service services sourcing specialist staff strategy success supply support talent tax team teams "
    "training transformation transport travel unit user users",
    "affärsutveckling ekonomi finans försäljning förvaltning hållbarhet inköp kund kunder kvalitet lager logistik marknad "
    "marknadsföring personal produktion redovisning revision tillverkning utveckling",
    "vertrieb")
_AMPERSAND = re.compile(r"\s{0,2}&\s{0,2}")


def _opens_a_company_name(text: str, toks: list[re.Match[str]], folded: list[str], i: int) -> bool:
    """Is the given name ``toks[i]`` the first word of a company's name? It is when a legal form stands within two words
    after it ("Victor Hasselblad AB", "Anna Bygg AB": a form and up to two words before it name a company, as
    :func:`_segments` reads one — not "SE"), when "&" and a word that is no given name follow it ("Martin & Servera":
    a firm's two names, as no directory entry is written), or when business words follow it side by side and then nothing
    else capitalised ("Oscar Properties och Scania"). A department or a job after it (:data:`_DEPARTMENTS`), a role
    ("Maria Group CFO") or a surname is a person's."""
    def side(j: int) -> bool:
        return j < len(toks) and _SPACE.fullmatch(text[toks[j - 1].end():toks[j].start()]) is not None

    def form(j: int) -> bool:
        return _form_width(toks[j].group(0), folded[j]) == 1 and folded[j] != "se"

    if side(i + 1) and (form(i + 1) or (_capitalised(toks[i + 1].group(0), folded[i + 1]) and side(i + 2) and form(i + 2))):
        return True
    if (i + 1 < len(toks) and _AMPERSAND.fullmatch(text[toks[i].end():toks[i + 1].start()])
            and _capitalised(toks[i + 1].group(0), folded[i + 1]) and not _given(folded[i + 1])):
        return True
    j = i + 1
    while side(j) and _capitalised(toks[j].group(0), folded[j]):
        if folded[j] in _DEPARTMENTS or (folded[j] not in _VOCABULARY and folded[j] not in _LEGAL_FORMS):
            return False
        j += 1
    return j > i + 1


def _is_cue(folded: str) -> bool:
    return folded in _CUES or folded.endswith(_CUE_ENDINGS) or (_parts(folded) or [""])[-1] in _CUES


def _capitalised(word: str, folded: str) -> bool:
    return len(word) >= 2 and word[0].isupper() and folded not in _STOP


def _runs(text: str, toks: list[re.Match[str]], folded: list[str]) -> list[list[int]]:
    """Every run of two or more capitalised words standing side by side — by index into ``toks`` — a particle
    allowed between them. A role cue is never part of a run: it is what (b) measures the distance from."""
    runs: list[list[int]] = []
    run: list[int] = []
    end, particle = 0, False
    for i, m in enumerate(toks):
        word = m.group(0)
        joined = bool(run) and _SPACE.fullmatch(text[end:m.start()]) is not None
        if _capitalised(word, folded[i]) and not _is_cue(folded[i]):
            if not joined:
                if len(run) >= 2:
                    runs.append(run)
                run = []
            run.append(i)
            end, particle = m.end(), False
        elif joined and not particle and word in _PARTICLES:
            end, particle = m.end(), True
        else:
            if len(run) >= 2:
                runs.append(run)
            run, particle = [], False
    if len(run) >= 2:
        runs.append(run)
    return runs


# How many capitalised words a company name may put before its legal form and still be read as that company's
# name: "Bergslagen Stål AB". Two, not more — "Anna Svensson Hallsta Verkstad AB" must keep "Anna Svensson" apart.
_COMPANY_WORDS = 2


def _segments(run: list[int], folded: list[str]) -> list[list[int]]:
    """A run judged in pieces around the company names in it: a legal form and up to two words before it name a
    company ("Resembles Bergslagen Stål AB" is a company and one word), and each side is weighed on its own."""
    pieces: list[list[int]] = []
    current: list[int] = []
    for i in run:
        if folded[i] in _LEGAL_FORMS:
            del current[-_COMPANY_WORDS:]
            if current:
                pieces.append(current)
            current = []
        else:
            current.append(i)
    if current:
        pieces.append(current)
    return pieces


def _given_beside_a_surname(pieces: list[list[int]], folded: list[str], allow: frozenset[str]) -> bool:
    """Rule (a): "Anna Svensson" — a given name, then a word that could be a surname."""
    return any(_a_name(folded[a], folded[b], allow) for piece in pieces for a, b in zip(piece, piece[1:]))


def _beside_a_role(text: str, toks: list[re.Match[str]], folded: list[str], pieces: list[list[int]],
                   allow: frozenset[str]) -> bool:
    """Rule (b): two or more words nobody vouches for, within two words of a person-role cue ("CEO Satya
    Nadella", "Anna Svensson, VD"). A weak cue written straight after the run ends a product's name instead."""
    cues = [i for i, f in enumerate(folded) if _is_cue(f)]
    if not cues:
        return False
    for piece in pieces:
        if sum(1 for i in piece if not _common(folded[i], allow)) < 2:
            continue
        first, last = piece[0], piece[-1]
        for c in cues:
            if 0 <= first - c - 1 <= 2:
                return True
            if 0 <= c - last - 1 <= 2:
                compound = (c == last + 1 and folded[c] in _WEAK_CUES
                            and _SPACE.fullmatch(text[toks[last].end():toks[c].start()]) is not None)
                if not compound:
                    return True
    return False


def allow_set(*names: str) -> frozenset[str]:
    """What a caller vouches for — a company's own name, a place, a competitor — as the folded words ``has_name``
    compares, each hyphenated word also by its parts."""
    out: set[str] = set()
    for name in names:
        for m in _WORD.finditer(clean(name or "")):
            # A name written as one word with a case change in it ("MarkLogic", "HubSpot") is read apart by ``_spread``
            # ("Mark Logic"): its pieces are vouched too, or vouching for the firm would withhold the firm.
            for piece in _CAMEL.sub(" ", m.group(0)).split():
                folded = _token(piece)
                out.add(folded)
                out.update(_parts(folded))
            out.add(_token(m.group(0)))
    return frozenset(out)


# How many words a firm's name may vouch for. A family firm is two words ("Martin Servera") or three ("Svensson & Lind
# Bygg"); a "name" of twenty is a list a model wrote — one string of common given names and surnames would otherwise
# switch the name net off for every lead (B2 review ``privacy-03``).
FIRM_WORDS_MAX = 4


def firm_set(*names: str) -> frozenset[str]:
    """What a caller vouches for by NAME — the seller, a competitor: :func:`allow_set` over each name, and only over a name
    of at most :data:`FIRM_WORDS_MAX` words. Anything longer vouches for nothing."""
    return allow_set(*(name for name in names if len(_WORD.findall(clean(name or ""))) <= FIRM_WORDS_MAX))


def vouchable(*texts: str) -> frozenset[str]:
    """What a SENTENCE a model wrote may vouch for — the seller's offer, its category: its words, less every given
    name on the list. "The Anna Svensson method: ESG reporting" vouches for "method" and "reporting", never for
    Anna, so rule (a) still reads "Grundare Anna Svensson" as a name (P1 review 2, m-3). A NAME — a company's, the
    seller's, a competitor's — goes through :func:`allow_set` whole: that is what the caller vouches for."""
    return frozenset(word for word in allow_set(*texts) if not _given(word))


def name_tokens(name: str) -> set[str]:
    """The words of a person's name as a run's ``known`` names keeps them: folded, by part, without role words."""
    return {p for m in _WORD.finditer(clean(name)) for p in _parts(_token(m.group(0)))
            if len(p) >= 2 and p not in _NEVER_A_NAME and p not in _STOP}


def names_known(text: str, known: set[str] | frozenset[str], allow: frozenset[str] = frozenset()) -> bool:
    """Rule (c): a capitalised word of ``text`` is a word of a name the run has seen (and not one the caller
    vouches for)."""
    return bool(known) and any(_known_in(read, known, allow) for read, _ in _readings(text))


def _known_in(read: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> bool:
    return any(len(w) >= 2 and w[0].isupper() and not _vouched(_token(w), allow)
               and any(p in known for p in _parts(_token(w)))
               for w in _WORD.findall(read))


def has_name(text: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> bool:
    """Does ``text`` name a person (see the module docstring)?"""
    return bool(text) and any(_names_in(read, allow, known, spread) for read, spread in _readings(text))


def _names_in(read: str, allow: frozenset[str], known: set[str] | frozenset[str], spread: bool = False) -> bool:
    """Rules (a), (b) and (c) on ONE reading of a text. A SPREAD reading (:func:`_spread`) holds words the text does not:
    it is read for a given name beside a surname and for a known name, never for a role cue beside two unknown words — a
    constant or a header ("Last-Event-ID", "hasDeleteToken") beside "partner" or "owner" is no person."""
    if known and _known_in(read, known, allow):
        return True
    # Rules (a) and (b) join two words of ONE name across spaces only (``_SPACE``), and ``htmltext`` writes a page's
    # ``<br>``, ``<td>`` and ``<p>`` as line breaks: "Anna\nSvensson\nHallbarhetschef" is a name to a reader and two
    # one-word runs to the rules. So they are read on the text as it stands AND on a copy with the breaks closed —
    # never on the copy alone: ``_SPACE`` is shared with Ruling 61's company-or-person decision, which must keep reading
    # multi-line register text as it does, and a copy can only merge runs, so what the first read caught, this one does.
    flat = _LINE_BREAKS.sub(" ", read)
    for line in (read, flat) if flat != read else (read,):
        toks = list(_WORD.finditer(line))
        folded = [_token(m.group(0)) for m in toks]
        pieces = [piece for run in _runs(line, toks, folded) for piece in _segments(run, folded)]
        if _given_beside_a_surname(pieces, folded, allow) or (not spread and _beside_a_role(line, toks, folded, pieces, allow)):
            return True
        if not spread and (_surname_comma_given(line, toks, folded, allow) or _with_an_initial(line, toks, folded, allow)):
            return True
    return False


def has_contact(text: str) -> bool:
    """Does ``text`` hold an e-mail address, a handle, a profile link or a phone number (:mod:`phiuto.contact`)? Read as
    :func:`clean` folds it: full-width digits and "＠" are what they look like, hidden characters are out."""
    return bool(text) and contact.has_contact(text)


def safe_text(text: str, allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset()) -> str:
    """``text``, or "" when it names someone or reaches someone: withheld whole, never cut around the name, the address
    or the number. A contact detail is a person's as much as a name is (Ruling 62's "no personal quotes": a quote that
    says "ring direkt 070-123 45 67" names nobody)."""
    return "" if has_name(text, allow, known) or has_contact(text) else text


def _slug_names(tokens: list[str], allow: frozenset[str]) -> bool:
    """Rule (a) on a URL's words, which carry no capitals: a given name, then a word that could be a surname
    (``erik-berg-utsedd-till-ny-cfo``)."""
    return any(len(b) >= 2 and b.isalpha() and b not in _URL_NOISE and _a_name(a, b, allow)
               for a, b in zip(tokens, tokens[1:]))


def _unquoted(text: str) -> str:
    """Percent-escapes decoded as far as they nest ("%2540" is "%40" is "@")."""
    for _ in range(3):
        step = unquote(text)
        if step == text:
            break
        text = step
    return text


def safe_url(url: str, known: set[str] | frozenset[str] = frozenset(), allow: frozenset[str] = frozenset()) -> str:
    """``url``, or only its scheme and host when its path, query or fragment carries a word of a known name or a
    given-surname slug (``/erik-berg-utsedd-till-ny-cfo`` → ``https://branschnytt.example/``). ``allow`` vouches
    for the company's own words, as in :func:`has_name`."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
        if parts.username is not None or parts.password is not None:
            # credentials in an address ("https://user:pw@acme.se/") are a login, and read as a person's: only the host
            # and port stay (security plan name-02)
            host = parts.hostname or ""
            try:
                port = parts.port
            except ValueError:                    # "acme.se:99999": the port is junk, the login still goes
                port = None
            netloc = (f"[{host}]" if ":" in host else host) + (f":{port}" if port else "")
            parts = urlsplit(urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment)))
            url = parts.geturl()
    except ValueError:                  # an address ``urlsplit`` cannot read is not read for names: withheld whole
        return ""
    if contact.personal_profile(parts.hostname or "", _unquoted(parts.path)):     # "/%69n/…" is "/in/…" to a browser
        # somebody's own page on a social platform (``linkedin.com/in/…``): only the host stays. A company's page there
        # (``/company/…``) is left to the caller's rules, as before
        return f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""
    where = _unquoted(f"{parts.path} {parts.query} {parts.fragment}")
    tokens = [t for t in _URL_TOKEN.split(fold(_CAMEL.sub(" ", where))) if t]     # "/AndersKarlsson" reads as two words
    if not any(t in known for t in tokens) and not _slug_names(tokens, allow) and not contact.in_address(clean(where)):
        return url
    return f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""


# ── what a visitor's brief may not hold (``api.bodies.public_brief_or_400``) ──
#
# The brief asks for what the seller sells and the ROLES they sell to, so it is held harder than a page's words. These
# rules are no part of :func:`has_name`: a page quotes a company's own street, and a title alone would cost a scout the
# whole quote. In an offer a lower-case full name cannot be told from ordinary words without a list of family names, so
# it is read only as a listed given name before a Nordic family name; "john smith" and "hans müller" in lower case stay
# through. A role is a job title and is held harder still (:func:`_named_in_a_role`).

# A title before a name. One written all in capitals is as often an acronym ("MR scanners", "DR planning", "FRU
# stock"), and then counts only before a listed given name or a Nordic family name.
_TITLE_BEFORE_A_NAME = _words(
    "mr mrs ms dr sir herr frau fraulein fru froken monsieur madame mademoiselle mme mlle signor signora senhor "
    "senhora senor senora sra srta dhr mevr mevrouw meneer herra rouva pani")
_DOTTED_TITLES = _words("sig dott frk m")      # a title only with its full stop: "Sig. Rossi", not "Sig Sauer"
# As often a role, a department or a plain word as a title ("near miss reporting"), so before a listed given name or a
# Nordic family name only. "Hr." is the Danish "Mr"; "HR" is a department.
_ROLE_TITLES = _words("prof professor hr miss mister mx")
_POLISH_ENDINGS = ("ski", "cki", "dzki", "ska", "cka", "dzka", "wicz", "czyk")    # "Pan Kowalski", not "Pan European"
_SUITE_WORDS = _words("dynamics azure excel access exchange windows word power sharepoint sql visio project outlook "
                      "teams intune defender entra fabric server")                 # "Ms Dynamics": Microsoft
_ARTICLES = _words("der den das")
_DEGREES = _words("tech arch phil comm")
_AFTER_TITLE = re.compile(r"\.?[ \t]{0,3}")
# What a family name ends in, for one written in lower case. Longer than :data:`_SURNAME_ENDINGS`, which is read beside
# a comma and a capital: "-son", "-sen" and "-nen" alone also end "person", "reisen" and "maschinen".
_FAMILY_ENDINGS = ("sson", "rson", "nson", "lson", "kson", "dson", "tson", "nsen", "lsen", "rsen", "dsen", "strom",
                   "qvist", "kvist", "quist", "berg", "blom", "gren", "lind", "lund", "dahl", "stedt", "holm")
_NOT_FAMILY_NAMES = _words("lesson parson arson iceberg blind maelstrom")
# Listed given names that are also a word of an offer or a team: "per person", "liv" (life), "mark" (land), "marine"
_ORDINARY_GIVEN = _words("per liv bo mark stig rut saga bas gård marina marine tine finn")
# Listed given names that are a programming language's too: "Julia developers" is a role, "VD Julia" is not
_LANGUAGE_NAMES = _words("julia ada pascal")
_LANGUAGE_WORKERS = _words("developer developers engineer engineers programmer programmers utvecklare utvikler utviklere "
                           "udvikler udviklere kehittäjä kehittäjät entwickler")
_COMPOUND_HALF = re.compile(r"[-‐](?:[ \t]*[&/,]|[ \t]+(?:och|og|and|und|eller)\b)")   # "Dag- och nattpersonal"
_ONE_LETTER_WORDS = _words("a i o e y u")       # "a", "i" (in), "å", "ö": no initials when written small and undotted
# Role words only a person bears, so a first name right after one is that person's: "our founder Anna", "VD Johan". Not
# "head", "partner" or "chef", which stand before things too ("head lamps", "chef knives")
_PERSONS_ROLES = _words("ceo cfo coo cto vd vvd founder cofounder co-founder grundare medgrundare gründer perustaja "
                        "toimitusjohtaja")
# What a brand's name stands before in an offer (:func:`_a_brand`)
_TRADE_WORDS = _words(
    "brand brands product products reseller resellers retailer retailers supplier suppliers bottler bottlers dealer "
    "dealers distributor distributors wholesaler wholesalers importer importers stockist stockists franchise "
    "franchises franchisee franchisees store stores shop shops gear equipment software boots shoes lamps cosmetics",
    "återförsäljare leverantör leverantörer produkter butiker grossist grossister skor",
    "forhandler forhandlere leverandør leverandører butikker sko",
    "jälleenmyyjä jälleenmyyjät tuotteet maahantuoja maahantuojat toimittajat myymälät")
_BRAND_GAP = re.compile(r"['’]?[ \t]{1,3}")          # "Dr. Martens' retailers"
# "Contact Alex, our AI agent": what follows says the name is a program's. "our agent", "our AI consultant" may be anyone
_A_PROGRAM_AFTER = re.compile(r"[ \t]{0,2}[,(–—-][ \t]{0,3}(?:(?:our|your|an?|the|vår|vårt|en)[ \t]+)?"
                              r"(?:AI[ \t-]+(?:agent|assistant|assistent|chatbot|bot)|chatbot|bot)\b", re.I)
# Words that say a person follows (:data:`_PERSON_BEFORE`, and these), with "for", "efter", "nach" … between
_ASKS_FOR = _PERSON_BEFORE | _words("frage fragen demandez contactez spørg spør")
_ASKED_AFTER = _words("for efter etter nach till to sie")
_ASKS_GAP = re.compile(r"[ \t]{0,2}[.:]?[ \t]{1,3}|:")
# A street and a house number. Never a year or a version ("Vägen 2030", "Arbeitsplatz 4.0").
_HOUSE = r"(?!(?:19|20)\d\d(?!\d))\d{1,4}(?!\d|[.,:/]\d|[ ]?%)"
_PROPER = r"[A-ZÀ-ÖØ-ÞŁŚŻŹ][\w'’.-]*"
_STREET_ADDRESSES = (
    # one word, the street type at its end: "Storgatan 12", "Hauptstraße 5", "Mannerheimintie 12", "Keizersgracht 3"
    re.compile(r"\b[^\W\d_]{2,30}(?<!bri)(?<!rene)(?:gatan|gata|gaten|vägen|vagen|väg|veien|vejen|vej|vei|gaden|gade|"
               r"gränd|stigen|torget|allé|allee|strasse|straße|str\.|weg|gasse|straat|laan|gracht|katu|ntie|kuja)"
               rf"[ \t]{{1,3}}{_HOUSE}", re.I),
    # two words: "Berliner Straße 5", "Karl Johans gate 5" (the genitive: not a "Stage gate 3")
    re.compile(rf"\b[A-ZÄÖÜ][\w-]{{1,30}}[ \t](?i:straße|strasse|str\.|weg|allee|gasse)[ \t]{_HOUSE}"),
    re.compile(rf"\b[A-ZÅÄÖÆØ][\w-]{{1,30}}s[ \t](?i:gate|gata|vei|vej|väg)[ \t]{_HOUSE}"),
    # "221B Baker Street", "12 Main Road, Leeds": the number first, and nothing but a stop or a postcode after
    re.compile(rf"\b(?<![Tt]op ){_HOUSE}[A-Za-z]?[ \t](?:{_PROPER}[ \t]){{1,3}}(?:Street|Road|Avenue|Lane|Boulevard|St\.|Rd\.?|Ave\.?)"
               r"(?=[ \t]*(?:[,;.)]|$)|[ \t]+[A-Z]{1,2}\d)"),
    re.compile(rf"^{_HOUSE}[a-z]?[ \t](?:[\w'’-]+[ \t]){{1,3}}(?:street|road|avenue|lane|boulevard)\.?$", re.I),
    # "12 rue de la Paix", "3 avenue des Champs"
    re.compile(rf"\b{_HOUSE}(?:[ \t]?(?:bis|ter))?,?[ \t](?:(?i:rue)[ \t]|(?:[Aa]venue|[Bb]oulevard|[Ii]mpasse|[Aa]llée|"
               r"[Cc]hemin|[Qq]uai)[ \t](?:(?:de|du|des)[ \t](?:la[ \t]|l['’])?|d['’])?(?=[A-ZÀ-ÖØ-Þ]))"),
    # "Calle Mayor 5", "Via Roma 12", "ul. Marszałkowska 5"
    re.compile(rf"(?:^|[,;:.][ \t])(?:Calle|Carrer|Rua|Avenida|Via|Viale|Piazza)[ \t](?:(?:de|del|da|do|la|las|los)[ \t])*"
               rf"{_PROPER}(?:[ \t]{_PROPER})?,?[ \t](?!36[05](?!\d)){_HOUSE}(?=[ \t]*(?:[,;.)]|$))"),   # not "Office 365"
    re.compile(rf"\b(?i:ul\.|ulica)[ \t]?{_PROPER}(?:[ \t]{_PROPER})?[ \t]{_HOUSE}"),
)
# "12 Baker Street London": the same, a town this module knows standing where the stop would
_STREET_THEN_PLACE = re.compile(
    rf"\b{_HOUSE}[A-Za-z]?[ \t](?:{_PROPER}[ \t]){{1,3}}(?:Street|Road|Avenue|Lane|Boulevard)[ \t]+([^\W\d_]+)")


def _family_name(folded: str) -> bool:
    return (len(folded) >= 4 and folded.endswith(_FAMILY_ENDINGS) and not folded.endswith("person")
            and folded not in _NOT_FAMILY_NAMES and folded not in _PLACES and _surname_like(folded))


def _first_name(folded: str) -> bool:
    return _given(folded) and folded not in _ORDINARY_GIVEN


def _titled_name(text: str, toks: list[re.Match[str]], folded: list[str], *, offer: bool = False) -> bool:
    """"Mr. Lindqvist", "fru Andersson", "M. Dupont": a title, then a word that reads as a name. Particles and initials
    between them are stepped over. In an ``offer`` a word that is no listed given name and no Nordic family name may be
    a brand's (:func:`_a_brand`); a role keeps the wider rule."""
    for i, m in enumerate(toks[:-1]):
        title, word = folded[i], m.group(0)
        dotted = text[m.end():m.end() + 1] == "."
        if not (title in _TITLE_BEFORE_A_NAME or title in _ROLE_TITLES or title == "pan"
                or (dotted and title in _DOTTED_TITLES)):
            continue
        if title == "hr" and (not dotted or word.isupper()):
            continue
        if not _AFTER_TITLE.fullmatch(text[m.end():toks[i + 1].start()]):
            continue
        j = i + 1
        while j < len(toks) - 1 and ((toks[j].group(0) in _PARTICLES and not (j == i + 1 and folded[j] in _ARTICLES))
                                     or (len(toks[j].group(0)) == 1 and toks[j].group(0).isupper())):
            j += 1
        name, said = toks[j].group(0), folded[j]
        if title == "pan":
            if name[0].isupper() and said.endswith(_POLISH_ENDINGS):
                return True
            continue
        if _first_name(said) or _family_name(said):
            return True
        if title in _ROLE_TITLES or (len(word) > 1 and word.isupper()):
            continue
        if not (_capitalised(name, said) and _surname_like(said)) or (title == "ms" and said in _SUITE_WORDS):
            continue
        # "M. Sc", "M. Tech": a degree. "L. M. …": initials, which :func:`has_name` reads with a firm's name in mind
        if title == "m" and (len(said) < 4 or said in _DEGREES or (i and len(toks[i - 1].group(0)) == 1)):
            continue
        if offer and _a_brand(text, toks, folded, i, j):
            continue
        return True
    return False


def _a_brand(text: str, toks: list[re.Match[str]], folded: list[str], i: int, j: int) -> bool:
    """"Dr Oetker suppliers", "Herr Voss barbershop software", "Dr Martens-återförsäljare": the word ``toks[j]`` after
    the title ``toks[i]`` stands before what is sold under it, so it is a brand and no person — unless a role word, or a
    word that says a person follows, stands before the title ("our founder Dr Jones software")."""
    if i and (_is_cue(folded[i - 1]) or folded[i - 1] in _PERSON_BEFORE):
        return False
    parts = _parts(folded[j])
    if len(parts) > 1 and parts[-1] in _TRADE_WORDS:
        return not any(_first_name(p) or _family_name(p) for p in parts)
    for k in range(j, min(j + 3, len(toks) - 1)):
        if not _BRAND_GAP.fullmatch(text[toks[k].end():toks[k + 1].start()]):
            break
        if folded[k + 1] in _TRADE_WORDS:
            return True
    return False


def _lower_case_name(text: str, toks: list[re.Match[str]], folded: list[str]) -> bool:
    """"anna svensson", "maria von dahl": a listed given name, then a Nordic family name, whatever the case."""
    for i in range(len(toks) - 1):
        if not _first_name(folded[i]):
            continue
        j = i + 1
        while j < len(toks) - 1 and folded[j] in _PARTICLES:
            j += 1
        if _family_name(folded[j]) and all(_SPACE.fullmatch(text[toks[k].end():toks[k + 1].start()])
                                           for k in range(i, j)):
            return True
    return False


def _asked_for(text: str, toks: list[re.Match[str]], folded: list[str]) -> bool:
    """"ask for Johan", "kontakta karin": a word that says a person follows, then a listed given name."""
    for i in range(len(toks) - 1):
        if folded[i] not in _ASKS_FOR:
            continue
        j = i + 1
        while j < len(toks) - 1 and j - i <= 2 and folded[j] in _ASKED_AFTER:
            j += 1
        if (_first_name(folded[j]) and not _A_PROGRAM_AFTER.match(text, toks[j].end())
                and all(_ASKS_GAP.fullmatch(text[toks[k].end():toks[k + 1].start()]) for k in range(i, j))):
            return True
    return False


def _named_in_a_role(text: str, toks: list[re.Match[str]], folded: list[str]) -> bool:
    """A role is a job title, so a listed given name anywhere in it is a person's, in any case: "VD Johan", "Anna på
    inköp", "SVENSSON ANNA"; so is an initial before a Nordic family name ("J Andersson", "a.svensson"). Not read as
    one: the first half of a compound ("Dag- och nattpersonal"), a programming language before the people who write it
    ("Julia developers"), and — unless a family name stands beside it ("per olsson", "SVENSSON PER") — a given name
    that is an ordinary word too ("Marine", "Per diem") or a short word in capitals ("SAM", "EVA")."""
    def family(k: int) -> bool:         # a bare ending is a word of its own: "gren" (branch), "holm", "berg"
        return 0 <= k < len(toks) and _family_name(folded[k]) and folded[k] not in _FAMILY_ENDINGS

    def beside(a: int, b: int) -> bool:
        return _SPACE.fullmatch(text[toks[a].end():toks[b].start()]) is not None

    last = len(toks) - 1
    for i, m in enumerate(toks):
        word, said = m.group(0), folded[i]
        if len(word) == 1:
            if i == last or (m.start() and text[m.start() - 1] not in " \t(,;/\"") or not _family_name(folded[i + 1]):
                continue
            if (_INITIAL_DOT.fullmatch(text[m.end():toks[i + 1].start()])
                    or (beside(i, i + 1) and (word.isupper() or said not in _ONE_LETTER_WORDS))):
                return True
            continue
        if not _given(said) or _COMPOUND_HALF.match(text, m.end()):
            continue
        if said in _LANGUAGE_NAMES and i < last and folded[i + 1] in _LANGUAGE_WORKERS:
            continue
        if said not in _ORDINARY_GIVEN and not (word.isupper() and len(word) <= 3):
            return True
        if (family(i + 1) and beside(i, i + 1)) or (i == last and family(i - 1) and beside(i - 1, i)):
            return True
    return False


def _named_after_a_role(text: str, toks: list[re.Match[str]], folded: list[str]) -> bool:
    """"our founder Anna", "VD Johan": a first name right after a word of :data:`_PERSONS_ROLES`."""
    return any(folded[i] in _PERSONS_ROLES and _first_name(folded[i + 1])
               and _SPACE.fullmatch(text[toks[i].end():toks[i + 1].start()]) for i in range(len(toks) - 1))


def _street_address(text: str) -> bool:
    if any(pattern.search(text) for pattern in _STREET_ADDRESSES):
        return True
    return any(fold(m.group(1)) in _PLACES for m in _STREET_THEN_PLACE.finditer(text))


def unfit_for_a_brief(text: str, *, role: bool = False) -> bool:
    """Does a visitor's offer or role name a person in a way :func:`has_name` lets through — a title before a name, a
    lower-case name, a name asked for — or give a street address? With ``role``, a first name anywhere in it is one too
    (:func:`_named_in_a_role`), and a title is never read as a brand's."""
    text = clean(text)
    toks = list(_WORD.finditer(text))
    folded = [_token(m.group(0)) for m in toks]
    return ((role and _named_in_a_role(text, toks, folded)) or _titled_name(text, toks, folded, offer=not role)
            or _lower_case_name(text, toks, folded) or _asked_for(text, toks, folded)
            or _named_after_a_role(text, toks, folded) or _street_address(text))


# ── Ruling 61: one person's own business ─────────────────────────────────────


def looks_personal(name: str, domain: str = "") -> bool:
    """Does a candidate's NAME or DOMAIN read as a person's (Ruling 61, the third test)? A given name beside a word
    that could be a surname — "Karin Lindqvist Konsult", whatever the case, and even with a legal form after it:
    the form in a name a search result gave is no evidence of one — or a domain of the form given-surname
    (``karin-lindqvist.se``). A brand name ("Pipedrive", "Hallsta Verkstad") never does."""
    text = clean(name or "")
    toks = list(_WORD.finditer(text))
    folded = [_token(m.group(0)) for m in toks]

    def side_by_side(a: int, b: int) -> bool:
        return all(_SPACE.fullmatch(text[toks[k].end():toks[k + 1].start()]) for k in range(a, b))

    for i in range(len(toks) - 1):
        j = i + 2 if toks[i + 1].group(0) in _PARTICLES and i + 2 < len(toks) else i + 1   # "Ebba von Sydow"
        if _a_name(folded[i], folded[j], frozenset()) and side_by_side(i, j):
            return True
    label = (domain or "").casefold().removeprefix("www.").split(".")[0]
    return _slug_names([t for t in _URL_TOKEN.split(fold(label)) if t], frozenset())


# A legal form as a company prints it: "AB", "Oy", "GmbH", "A/S", "B.V.", "S.p.A.", "Ltd." — a short one in
# capitals or dotted, so "as", "se" and "sa" in running text are not taken for one.
_FORM_TOKEN = re.compile("[^\\W\\d_]+(?:[-'’./][^\\W\\d_]+)*\\.?")
_FORM_KEYS = frozenset(f.replace("/", "") for f in _LEGAL_FORMS)
_TITLE_FORMS = frozenset({"Oy", "Oyj", "ApS", "GmbH", "Ltd", "Inc", "Plc", "Corp", "Srl", "SpA", "Sarl", "Bv", "Nv"})
# EU VAT numbers in their own formats, read with the gaps inside digit groups closed ("SE 556677-8899 01"). A
# Swedish one is a Swedish number + "01", checked like one: a sole trader's is their personnummer + "01", and a
# personnummer is a person.
_DIGIT_GAP = re.compile(r"(?<=\d)[ .\-](?=\d)")
_VAT = re.compile(r"\b(?:ATU\d{8}|BE ?[01]\d{9}|DE ?\d{9}|DK ?\d{8}|EE ?\d{9}|EL ?\d{9}|ES ?[A-Z0-9]\d{7}[A-Z0-9]|"
                  r"FI ?\d{8}|FR ?[A-Z0-9]{2}\d{9}|GB ?\d{9}|IE ?\d{7}[A-Z]{1,2}|IT ?\d{11}|LT ?\d{9}(?:\d{3})?|"
                  r"LU ?\d{8}|LV ?\d{11}|NL ?\d{9}B\d{2}|NO ?\d{9} ?MVA|PL ?\d{10}|PT ?\d{9}|SE ?(\d{10}) ?01)\b")
# A company-register number with its label. Not the Swedish "org.nr" — find_orgnr checks that one, and a sole
# trader's is their personnummer — and not a number a person has too (a Spanish NIF, a Polish NIP); the Norwegian
# nine-digit org.nr is read apart.
_REGISTER_NUMBER = re.compile(
    r"(?:\bVAT\b(?:\s*(?:no|nr|number|reg(?:istration)?))?|\bmoms(?:reg(?:istrerings)?)?\.?\s*-?\s*(?:nr|nummer)|"
    r"\bUSt-?Id(?:Nr)?|\bMVA\b|\bCVR\b|\bY-tunnus|\bFO-nummer|\bKvK\b|\bHR[AB]\b|\bHandelsregister\w*|"
    r"\bcompany\s+(?:registration\s+)?(?:number|no)|\bregistered\s+(?:in\s+[A-Za-z ]{2,30}?\s+)?(?:company\s+)?"
    r"(?:number|no)|\bSIRE[NT]\b|\bRCS\b|\bKRS\b|\bCIF\b)([^\d\n]{0,20})(\d[\d \-.]{3,16}\d)", re.I)
_MARKER_SPAN = 40_000
_NORWEGIAN_ORGNR = re.compile(r"\b(?:org\.?\s*nr|organisasjonsnummer)\b\.?[^\d\n]{0,12}(\d{3}\s?\d{3}\s?\d{3})(?!\d)",
                              re.I)


# The first words of the forms written in two or three words ("Ek. för.", "Sp. z o.o."): only these need the
# words after them read.
_PHRASE_FIRST = frozenset(phrase.split()[0] for phrase in _LEGAL_FORM_PHRASES)


def _form_width(word: str, folded: str) -> int:
    """Is ``word`` on its own a legal form as a company prints it (1), no form (0), or the first word of a form
    written in more than one (-1: :func:`_phrase_width` reads the words after it)?"""
    key = folded.replace(".", "").replace("/", "")
    if key in _PHRASE_FIRST:
        return -1
    if key not in _FORM_KEYS or not word[0].isupper():
        return 0
    printed = len(key) >= 4 or word.isupper() or "." in word or "/" in word or word.rstrip(".") in _TITLE_FORMS
    return 1 if printed else 0


def _phrase_width(folded: list[str], j: int) -> int:
    """How many words from ``j`` spell a form written in more than one ("Sp. z o.o." is three; 0: none)."""
    phrase = " ".join(f.replace(".", "") for f in folded[j:j + 3])
    if phrase in _LEGAL_FORM_PHRASES:
        return 3
    return 2 if " ".join(phrase.split()[:2]) in _LEGAL_FORM_PHRASES else 0


def _name_words(name: str, domain: str) -> set[str]:
    """The words a company's own pages would print its name with: the distinctive words of the candidate's name
    and of its domain's label — not its legal form, not a business word."""
    label = (domain or "").casefold().removeprefix("www.").split(".")[0]
    words = {p for m in _WORD.finditer(clean(f"{name} {label.replace('-', ' ')}")) for p in _parts(fold(m.group(0)))}
    return {w for w in words if len(w) >= 3 and w not in _FORM_KEYS and w not in _NOT_A_SURNAME}


def _a_name_word(folded: str, words: set[str]) -> bool:
    return any(p in words or (p.endswith("s") and p[:-1] in words) for p in _parts(folded.rstrip(".")))


def _form_beside_the_name(text: str, words: set[str]) -> bool:
    """"© 2026 Karin Lindqvist Konsult AB": a legal form printed right after the company's name — up to three words
    of it, side by side — or right before it ("AB Volvo").

    It runs on the event loop every scout shares, over text a stranger wrote: each distinct word is folded and
    judged once, and a page that never prints a word of the name is not read for forms at all. A page of
    "Oy Oy Oy …" cost 0.4 s of CPU word by word (P1 review 2, m-4); it now costs milliseconds."""
    toks = list(_FORM_TOKEN.finditer(text))
    raw = [t.group(0) for t in toks]
    folds = {word: fold(word) for word in set(raw)}
    folded = [folds[word] for word in raw]
    name_word = {f: _a_name_word(f, words) for f in set(folded)}
    named = [name_word[f] for f in folded]
    if not any(named):
        return False
    widths = {word: _form_width(word, f) for word, f in folds.items()}

    def side_by_side(k: int) -> bool:
        return _SPACE.fullmatch(text[toks[k].end():toks[k + 1].start()]) is not None

    def run_before(j: int) -> str:
        """The up to three words printed side by side before ``j``."""
        k = j
        while k > 0 and j - (k - 1) <= 3 and side_by_side(k - 1):
            k -= 1
        return " ".join(raw[k:j])

    for j, word in enumerate(raw):
        width = widths[word]
        if width < 0:
            width = _phrase_width(folded, j)
        if not width:
            continue
        if folded[j] == "se":
            # "SE" is Sweden as much as Societas Europaea ("Karin Lindqvist SE", "Karin Lindqvist SE800101123401"): a form
            # only after a name that is no person's, and never with a number fastened to it (a VAT number is read, and
            # checked, as one: :func:`_vat_number`), and never before the name
            if looks_personal(run_before(j)) or text[toks[j].end():toks[j].end() + 1].isdigit():
                continue
        k = j - 1
        while k >= 0 and j - k <= 3 and side_by_side(k):
            if named[k]:
                return True
            if not raw[k][0].isupper():
                break
            k -= 1
        after = j + width
        if folded[j] != "se" and after < len(raw) and side_by_side(after - 1) and named[after]:
            return True
    return False


def _vat_number(text: str) -> bool:
    return any(m.group(1) is None or valid_orgnr(m.group(1)) for m in _VAT.finditer(_DIGIT_GAP.sub("", text)))


def _register_number(text: str) -> bool:
    """A labelled register number of five digits or more — unless it is a Swedish one ("Momsreg.nr SE800101…01"),
    which only :func:`_vat_number` may accept, because it checks it."""
    return any(sum(c.isdigit() for c in m.group(2)) >= 5 and not m.group(1).rstrip(" :.-").upper().endswith("SE")
               for m in _REGISTER_NUMBER.finditer(text))


def legal_marker(text: str, name: str, domain: str = "") -> bool:
    """Does this page of the company's OWN site state a registered company (Ruling 61, the second test)? A legal
    form printed beside the company's name ("Karin Lindqvist Konsult AB" in the footer), a Swedish
    organisationsnummer labelled as one and valid (``htmltext.find_orgnr``: a personnummer is refused), an EU VAT
    number, or a company-register number with its label (VAT no, USt-IdNr, CVR, Y-tunnus, KvK, HRB, company
    number, a Norwegian org.nr …). Read from the page's head and its footer only — where a company states who it
    is, and an imprint is short — so a 2.5 MB page costs the event loop every scout shares milliseconds, not
    seconds."""
    text = text or ""
    if len(text) > 2 * _MARKER_SPAN:
        text = text[:_MARKER_SPAN] + "\n" + text[-_MARKER_SPAN:]
    text = clean(text)
    if not text:
        return False
    if find_orgnr(text) or _vat_number(text) or _register_number(text) or _NORWEGIAN_ORGNR.search(text):
        return True
    words = _name_words(name, domain)
    return bool(words) and _form_beside_the_name(text, words)
