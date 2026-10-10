"""Contact data in a text: an e-mail address, a handle, a link to a person's profile, a phone number.

The founder's rule for a scout an anonymous visitor reads is "companies and roles only — no names, no profile links, no
personal quotes" (progress Rulings 15, 47, 62). ``namesafe`` reads names. This module reads what identifies or reaches a
person WITHOUT a name in it: a quote that says "ring direkt 070-123 45 67", "e-post inkop.lars@…", "profil
linkedin.com/in/…" or "@larsinkop" names nobody, so a name net passes it — measured on 2026-09-29: 186 of the 256 text
fields of the public projection let an e-mail through, 209 a phone number or a profile link (B2 review, ``privacy-01``).

Stdlib only and no import from the rest of the package, so every screen may use it (a leaf: it can never be part of a
cycle). The detectors are those the job-board reader (``ats``) proved against its own review, lifted out so one
definition serves both; the phone rule is narrower than ``ats``'s (it wants the SHAPE of a phone number, not any seven
digits), because a scout's text is full of figures: "Organisationsnummer 556234-5677", "12 345 678 kr".

A text with a contact detail is withheld whole, never cut around it — as ``namesafe.safe_text`` does for a name — and
that includes a generic mailbox: a footer quote "info@acme.se" is blanked, and the company's generic route still reaches
the visitor through ``company_route``, which is not a text field.

A detail is read the way its reader reads it, not the way it is stored (final review 2026-09-30, ``C2``): a text is read
as it stands, with markup and percent-escapes decoded ("anders&#64;gmail.com", "anders%40gmail.com"), and with the
words a person writes an address in — "snabel-a", "punkt", "dot", "slash" — turned back into the signs. Every regular
expression here has a bounded reach: a text is a stranger's, and "a_a_a_…" of a hundred thousand characters once held the
event loop for minutes (the same review, ``safe_url`` took 48 s on a 100 000-character URL). ``tests/test_contact.py``
times each shape.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Callable
from urllib.parse import unquote

_L = r"(?<![^\W_])"        # not right after a letter or a digit (an underscore is no part of a word here)
_R = r"(?![^\W_])"

# A spelled-out "at", "dot": the words a person writes an address with to keep a robot off it. The sign's own names
# ("snabel-a", the Norwegian "krøllalfa" and "alfakrøll") are no other word, so they are read as the sign wherever they
# stand; "punktum" is the Norwegian and Danish dot, read only between the words of an address (``_SPELLED_OUT``), never
# a few words from an "at", which is an ordinary Norwegian and Danish word.
_AT_NAME = r"(?:snabel[- ]?a|kr[øo]ll-?alfa|alfa-?kr[øo]ll)"
_AT_WORD = rf"(?:at|ät|{_AT_NAME})"
_DOT_WORD = r"(?:dot|punkt|prick)"

# "anna [at] …", "anna dot svensson at …": a bracketed at, or "dot" and "at" a few words apart. ("Look at the dot" is
# withheld too: the safe side of a text nobody reads for its prose.)
_AT_WORDS = re.compile(
    r"[\[({<]\s{0,3}(?:at|ät|snabel-?a|kr[øo]ll-?alfa|alfa-?kr[øo]ll)\s{0,3}[\])}>]"
    rf"|{_L}{_DOT_WORD}{_R}.{{0,80}}{_L}{_AT_WORD}{_R}"
    rf"|{_L}{_AT_WORD}{_R}.{{0,80}}{_L}{_DOT_WORD}{_R}", re.I)

# A spelled-out "at" beside a domain is an address only after something shaped like a mailbox (a dot, digit, underscore
# or plus in it): "it points at linkedin.com" and "meet us at elmia.se" are prose. A plain first-name mailbox ("anna at
# acme.se") is the documented residual — the same words as a sentence. The domain is bounded (DNS: 63 characters a
# label, 253 in all), so a text of "at.at.at.…" costs a few hundred steps a word and no more.
_AT_WORD_RE = re.compile(rf"{_L}{_AT_WORD}{_R}", re.I)
_DOMAIN_AFTER_AT = re.compile(
    r"\s{0,3}[\[\](){}<>]?\s{0,3}[a-z0-9][a-z0-9-]{0,62}(?:\.[a-z0-9-]{1,63}){0,6}\.[a-z]{2,24}(?![a-z0-9])", re.I)
_MAILBOX_CHARS = "._+-"
_MAILBOX_MAX = 64          # RFC 5321: a local part is at most 64 characters

# A domain as a person writes it after an "@", with or without spaces round the dots ("gmail . com"): the top-level
# label is letters, so "meet me @ 10.30" is no address.
_DOMAIN_TAIL = re.compile(
    r"\s{0,3}[\w-]{1,63}(?:\s{0,3}\.\s{0,3}[\w-]{1,63}){0,5}\s{0,3}\.\s{0,3}[^\W\d_]{2,24}(?![^\W_])")

# A messenger or a network named as a label ("Skype: anna.svensson", "Discord: anna#1234"), or a Discord tag. The bare
# word is a product or a skill in a title ("Slack Administrator", "Signal Processing Engineer"). "signal" and "slack" are
# also ordinary words with a colon after them ("a fresh signal: work this account this week"), so they count as a label
# only before something shaped like a handle (a digit, dot, underscore, "@", "+" or "#" in it).
_HANDLE_WORD = r"(?:id|handle|user(?:name)?|nick(?:name)?)(?![^\W_])"
HANDLE = re.compile(
    r"(?<![^\W_])(?:skype|telegram|discord|xing|bsky|bluesky|mastodon|whatsapp|wechat|kakao|snapchat|threema)"
    rf"\s*(?:[:=@#]|{_HANDLE_WORD})"
    r"|(?<![^\W_])(?:signal|slack)\s*(?:[@#]|[:=]\s*[@+]?(?=[\w.\-@+#]{0,64}[\d._@+#-])[\w.\-@+#]{4,64}(?![\w.\-@+#])"
    rf"|{_HANDLE_WORD})"
    r"|(?<![^\W_])[^\W\d_][\w.]{1,31}#\d{4}(?!\d)", re.I)

# Hosts where a person's own page lives. ``tests/test_contact.py`` checks it covers ``gateway.DENY_HOSTS`` (the social
# platforms Phiuto never fetches), which this leaf cannot import.
PROFILE_HOSTS = frozenset({
    "linkedin.com", "lnkd.in", "facebook.com", "fb.com", "instagram.com", "x.com", "twitter.com", "tiktok.com",
    "threads.net", "snapchat.com", "pinterest.com", "reddit.com", "redd.it", "xing.com", "bsky.app", "bsky.social",
    "mastodon.social", "github.com", "gitlab.com", "t.me", "wa.me", "signal.me", "signal.group", "discord.gg",
    "skype.com", "linktr.ee", "calendly.com", "bit.ly", "youtu.be",
    # the short forms and the platforms the extras screen (``extras_types._MORE_PROFILE_HOSTS``) already reads as a person's
    # page, which the public view, the last net before a visitor, did not: "about.me/anna" and "fb.me/anna" passed it
    "fb.me", "m.me", "telegram.me", "telegram.dog", "linked.in", "keybase.io", "about.me", "mastodon.online", "mstdn.social",
    "fosstodon.org", "hachyderm.io", "threads.com", "orcid.org", "gravatar.com", "vk.com", "weibo.com", "line.me",
    "behance.net", "dribbble.com", "zoom.us"})
# A page of such a host — the host and a path (``linkedin.com/in/…``, ``t.me/annas``) — not the host named on its own
# ("this recipe points at linkedin.com, which Phiuto never reads" is the engine explaining a refusal, and "linkedin.com" is
# the independence group of a page: neither reaches a person).
PROFILE_LINK = re.compile(r"(?<![^\W_])(?:" + "|".join(re.escape(h) for h in sorted(PROFILE_HOSTS)) + r")/[^\s/]", re.I)
# A profile written without its host ("in/anders-karlsson": LinkedIn's short form, a hyphenated slug after it) and a
# Bluesky handle, which is a subdomain ("anders.bsky.social"). "check-in/out" is no slug: not after a hyphen or a letter.
_IN_SLUG = re.compile(r"(?<![\w-])in/[^\W\d_]{3,30}(?:-[^\W_]{1,30}){1,4}(?![^\W_])", re.I)
_BLUESKY = re.compile(r"[\w-]\.bsky\.social(?![^\W_])", re.I)
# A Reddit account written the way Reddit writes one: "u/erik_b", "/u/erik_b", and the profile community "r/u_erik_b". Not after a
# letter or a slash, so "you/your" and a URL's own ".../u/…" path are no handle (a page on reddit.com is ``PROFILE_LINK``'s).
_REDDIT = re.compile(r"(?<![\w/])(?:/?u/[A-Za-z0-9_-]{3,20}|/?r/u_[A-Za-z0-9_-]{3,20})(?![\w-])", re.I)

_SEP = r"[ ().\-‐‑‒–—/]"
# +46 70 123 45 67, +46 (0)70-123 45 67, 0046 70 123 45 67
_INTERNATIONAL = re.compile(rf"(?<![\w+.])\+\s?\d{{1,3}}{_SEP}{{0,3}}\d(?:{_SEP}{{0,3}}\d){{5,}}(?!\w)")
# The national form with a trunk zero: 070-123 45 67, (070) 123 4567, 070 - 123 45 67, 08-123 456 78, 0701234567. Not after a
# digit (so the "010 000" inside "12 010 000 000 kr" is no phone number).
_NATIONAL = re.compile(rf"(?<![\w.+,-])(?<!\d )(?<!\d )0\d{{1,3}}{_SEP}{{0,3}}\(?\d(?:{_SEP}?\d){{4,}}(?!\w)")
# North American shapes, which have no trunk zero: (555) 123-4567, 555.123.4567, 555 123 4567.
_NANP = re.compile(r"(?<![\w.+,-])(?<!\d[  ])(?:\(\d{3}\)\s?\d{3}[- .]\d{4}|\d{3}[. -]\d{3}[. -]\d{4})(?![\w])")
# Any seven digits after a word that says it is a phone number. A Norwegian or Danish number has no trunk zero
# ("Tlf: 22 12 34 56"), so there the word is all that marks it: their words and the Swedish "tfn" are read too, with the
# "nr" or "nummer" a label adds ("Tlf.nr.:", "Telefon nr.", "Mobil nr.:", "Direkte linje:") and the switchboard's
# ("Sentralbord:"). The ``soft`` words are also ordinary words before an amount ("Vi investerte direkte 2 500 000 kroner",
# "Direkte 1 250 000 visninger"): after one of them, with no colon, equals sign or dash to make it a label, a number grouped
# in thousands is an amount (``_an_amount``) — a Nordic number is grouped 22 12 34 56, 412 34 567 or 3312 3456, never so.
_CUED = re.compile(
    rf"(?<![^\W_])(?:(?P<soft>tlf|tfn|direkte?|mobil(?:nr|telefon|tlf))|tel(?:efon|\.)?|phone|ring|mobil(?:e|nummer)?"
    rf"|mob\.?|fax|call|cell|whatsapp|sentralbord)(?P<nr>[ .-]{{0,2}}(?:nr|nummer|linje)(?![^\W\d_])\.?)?"
    rf"(?P<label>[\s:.=)-]{{0,4}})\+?\(?\d(?:{_SEP}{{0,3}}\d){{5,}}(?!\w)", re.I)
# The one-letter labels of a business card or a footer ("T: 22 12 34 56", "M: 412 34 567"): a capital and a colon, and
# then only a number grouped as a Norwegian or Danish one is (eight digits: 22 12 34 56, 412 34 567, 3312 3456) — a
# letter and a colon before other figures is a list's or a table's.
_LETTER_CUED = re.compile(
    r"(?<![^\W_])[TMP] ?: {0,3}(?:\d{2}([  ])\d{2}\1\d{2}\1\d{2}|\d{3}([  ])\d{2}\2\d{3}|\d{4}[  ]\d{4})(?![\w.,])")
_DIGITS = re.compile(r"\d+")
# A number with no gaps in it, standing on its own, that starts with the calling code of a country a scout works in and is as
# long as a number there is: 46701234567 (Sweden), 4791234567 (Norway), 358401234567 (Finland). NOT any long number: a
# company's SIRET, a Norwegian org.nr, a timestamp or a float's decimals are digits too, and the scout is there to show them;
# and not the North American "1" and ten digits, which is as often an amount ("12345678901 SEK") as a number (its punctuated
# forms, "(555) 123-4567", are read by ``_NANP``).
# A number that is part of a longer token ("…-426614174000" ends a UUID, "job_12345678901" is an id) or a decimal is none.
_BARE_E164 = re.compile(
    r"(?<![\w.,+-])(?:46\d{8,10}|47\d{8}|45\d{8}|358\d{7,10}|354\d{7}|49\d{10,11}|44\d{10}|31\d{9}|33\d{9}|34\d{9}|39\d{9,10}"
    r"|41\d{9}|43\d{10,12}|32\d{8,9}|353\d{9}|48\d{9}|372\d{7,8}|371\d{8}|370\d{8}|351\d{9})(?![\w.,-])")
# A number spread over single digits ("0 7 0 1 2 3 4 5 6 7") and one spelled in words ("zero seven zero one …").
_DIGIT_CHAIN = re.compile(r"(?<![\w.,+-])\d(?:[ .\-]\d){6,}(?!\w)")
_NUMBER_WORD = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|noll|nolla|ett|en|tv[åa]|tre|fyra|fem|sex|sju|[åa]tta|nio)"
_SPELLED_NUMBER = re.compile(rf"{_L}(?:{_NUMBER_WORD}{_R}[\s,.\-]{{1,3}}){{6,}}{_NUMBER_WORD}{_R}", re.I)

# The first path segment of a page that is a PERSON's on a platform that also holds companies' pages
# (``linkedin.com/company/…`` is a company's and stays). Where a platform has no such segment (``x.com/<handle>``) the URL
# cannot be judged from its shape and is left to the caller's own rules.
_PERSONAL_SEGMENTS = {"linkedin.com": frozenset({"in", "pub", "sales", "talent"}),
                      "reddit.com": frozenset({"user", "u"}), "xing.com": frozenset({"profile"})}
_UNJUDGED_HOSTS = PROFILE_HOSTS - frozenset(_PERSONAL_SEGMENTS)
# The subdomains where such a platform keeps its own pages — documentation, API, help, status ("docs.github.com",
# "api.calendly.com") — never an account's. Any other ("www.", "m.", "sv-se.facebook.com") is the platform's front door.
_PLATFORM_LABELS = frozenset({"docs", "developer", "developers", "api", "help", "support", "status", "blog", "about",
                              "engineering", "newsroom", "investor", "investors", "transparency"})
# Code hosts, where a page under an account is a project's ("github.com/caddyserver/caddy/releases"): its owner is as
# often a project or a firm as a person, and a person's slug in it is the name net's (``namesafe.safe_url``).
_CODE_HOSTS = frozenset({"github.com", "gitlab.com"})


def account_page(host: str, path: str) -> bool:
    """Is ``host`` + ``path`` an account's page — the account's own page or one under it, which carries its handle or
    number (``x.com/<handle>``, ``wa.me/<number>``, ``calendly.com/<name>/30min``, ``facebook.com/profile.php?id=…``) —
    on a platform whose addresses cannot say whether the account is a person's or a company's: every one of
    :data:`PROFILE_HOSTS` but those :func:`personal_profile` reads by the path. Not the host on its own, not the
    platform's own pages on a subdomain of :data:`_PLATFORM_LABELS`, and on a code host only the account's page itself,
    not a project under it (review 2026-10-07: the host test alone read every ``github.com`` and ``docs.github.com`` link
    in the repository's own documents as a person's page)."""
    host = (host or "").casefold().rstrip(".")
    platform = next((h for h in _UNJUDGED_HOSTS if host == h or host.endswith("." + h)), None)
    if platform is None or host[:-len(platform)].rstrip(".").rpartition(".")[2] in _PLATFORM_LABELS:
        return False
    segments = [s for s in path.split("/", 3) if s][:2]
    return bool(segments) and (platform not in _CODE_HOSTS or len(segments) == 1)


def personal_profile(host: str, path: str) -> bool:
    """Is ``host`` + ``path`` a page that is one person's own (``linkedin.com/in/…``, ``reddit.com/user/…``, the
    profile subreddit ``reddit.com/r/u_annas/…`` every Reddit account has)?"""
    host = (host or "").casefold().rstrip(".").removeprefix("www.")
    segments = [s.casefold() for s in path.split("/", 4) if s][:2]
    if not segments:
        return False
    if segments[0] == "r" and len(segments) > 1 and segments[1].startswith("u_"):
        return host == "reddit.com" or host.endswith(".reddit.com")
    return any(segments[0] in names and (host == h or host.endswith("." + h))
               for h, names in _PERSONAL_SEGMENTS.items())


def _a_date(groups: list[str]) -> bool:
    """"2026-10-01", "01-10-2026", "2026/27": a year with at most day and month numbers beside it."""
    return any(len(g) == 4 and g[:2] in ("19", "20") for g in groups) and all(
        (len(g) == 4 and g[:2] in ("19", "20")) or len(g) <= 2 for g in groups)


def _opening_hours(groups: list[str]) -> bool:
    """"08.00-17.00": two times of day are no phone number."""
    return (len(groups) == 4 and all(len(g) == 2 for g in groups) and int(groups[0]) <= 24 and int(groups[2]) <= 24
            and int(groups[1]) <= 59 and int(groups[3]) <= 59)


def _an_amount(m: re.Match[str], groups: list[str]) -> bool:
    """"direkte 2 500 000": a ``soft`` cue word of :data:`_CUED`, written as a word and not as a label (no "nr", no colon,
    equals sign or dash after it), before a number grouped in thousands — up to three digits, then groups of three."""
    return (m.re is _CUED and bool(m.group("soft")) and not m.group("nr") and not any(c in ":=-" for c in m.group("label"))
            and len(groups) >= 2 and len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:]))


def phone(text: str, *, bare: bool = True) -> bool:
    """A phone number: written with a country code (+46 …), with a trunk zero (070-123 45 67, 08-123 456 78), in a North
    American shape ((555) 123-4567), or after a word that calls it one (tel, ring, mobil, direkt). Seven digits or more,
    and not a date or a time of day. NOT a company's registration number (never starts with a zero or a plus), an amount
    of money, or a year.

    ``bare`` also reads a number with no shape at all — a country's calling code and its digits with nothing between them,
    single digits with gaps, digits in words — as a text field carries them. A URL's path is full of ids
    ("/jobs/4691234567"): its caller leaves ``bare`` off."""
    return (_shaped(text, (_INTERNATIONAL, _NATIONAL, _CUED, _NANP, _LETTER_CUED))
            or bare and bool(_BARE_E164.search(text) or _DIGIT_CHAIN.search(text) or _SPELLED_NUMBER.search(text)))


def cued_phone(text: str) -> bool:
    """The part of :func:`phone` that reads a number by the word or the one-letter label before it ("Tlf.nr.: 22 12 34
    56", "M: 412 34 567") — all that marks a Norwegian or Danish number — for a screen that keeps its own rules for the
    other shapes (``extras_types``), so both read these forms alike."""
    return _shaped(text, (_CUED, _LETTER_CUED))


def _shaped(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    """A match of one of ``patterns`` with seven digits or more that is not a date, a time of day or an amount."""
    for pattern in patterns:
        for m in pattern.finditer(text):
            groups = _DIGITS.findall(m.group(0))
            if (sum(len(g) for g in groups) >= 7 and not _a_date(groups) and not _opening_hours(groups)
                    and not _an_amount(m, groups)):
                return True
    return False


_ADDRESS = re.compile(r"(?<=[\w.+-])@[\w-]+(?:\.[\w-]+)+")


def in_address(path: str) -> bool:
    """Does the path, query or fragment of a URL carry an e-mail address or a phone number (``/staff/lars@acme.se``,
    ``?tel=070-123-45-67``)? A name in a URL is ``namesafe.safe_url``'s business; this is the rest of what identifies a person
    there: a mailbox at a domain, or a phone number as :func:`phone` reads one. NOT a bare "@handle" in a path
    (``youtube.com/@fiktivia`` is a company's channel as often as a person's: the caller's own rules judge it)."""
    return bool(_ADDRESS.search(path)) or phone(path, bare=False)


# ── the readings of a text ───────────────────────────────────────────────────

# Hangul and half-width fillers: a letter that draws nothing.
_FILLERS = frozenset("ᅟᅠㅤﾠ")
_NON_ASCII_DIGIT = re.compile(r"(?![0-9])\d")


def _fold(text: str) -> str:
    """The text as a reader sees it: compatibility forms folded (full-width digits and "＠"), formatting characters
    out (a zero-width space in an address, a soft hyphen in a number), every script's digits as ASCII digits."""
    if text.isascii():
        return text
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if c not in _FILLERS and unicodedata.category(c) != "Cf")
    return _NON_ASCII_DIGIT.sub(lambda m: str(unicodedata.decimal(m.group(0))), text)


def decoded(text: str) -> str:
    """Markup and percent-escapes decoded, as far as they nest ("anders&#64;gmail.com", "anders%40gmail.com")."""
    for _ in range(3):
        step = text
        if "&" in step:
            step = html.unescape(step)
        if "%" in step:
            step = unquote(step)
        if step == text:
            break
        text = step
    return text


# A domain after a bracketed "a", with or without spaces round its dots; the last label and the top level are kept.
_DOMAIN_AFTER_A = re.compile(r"\s{0,3}(?:[a-z0-9][a-z0-9-]{0,62}\s{0,3}\.\s{0,3}){0,6}([a-z0-9][a-z0-9-]{0,62})\s{0,3}\.\s{0,3}"
                             r"([a-z]{2,24})(?![a-z0-9])", re.I)
# The top levels of the scout's countries and the common generic ones: a domain under one of these needs no two-letter
# label before it ("x.ai", "k.se").
_TOP_LEVELS = frozenset("se no dk fi is de nl be fr es it ch at pl ee lv lt pt ie uk eu com net org io co ai app dev info "
                        "biz me tech".split())


def _bracketed_a(m: re.Match[str]) -> str:
    """"matti.meikalainen(a)yritys.fi", the Finnish way: the bracketed "a" (also "{a}", "<a>", a Cyrillic "а") is an "@"
    between a mailbox and a domain. An "a" in brackets is also a list's or a clause's ("Section 2(a) Amazon.com", "Krav:
    3(a) Node.js", "(a) acme.se"), so the mailbox must start with a letter and hold two characters at least — never a bare
    number — and the domain must have a label of two letters before its top level, or a top level of :data:`_TOP_LEVELS`.
    Read last, once a spelled-out dot has become one."""
    text = m.string
    j = m.start()
    while j > 0 and m.start() - j < 3 and text[j - 1].isspace():
        j -= 1
    k = j
    while k > 0 and j - k <= _MAILBOX_MAX and (text[k - 1].isalnum() or text[k - 1] in _MAILBOX_CHARS):
        k -= 1
    if j - k < 2 or j - k > _MAILBOX_MAX or not text[k].isalpha():
        return m.group(0)
    domain = _DOMAIN_AFTER_A.match(text, m.end())
    if domain is None or not (sum(c.isalpha() for c in domain.group(1)) >= 2 or domain.group(2).casefold() in _TOP_LEVELS):
        return m.group(0)
    return "@"


# "punktum" (Norwegian, Danish) is a dot only here, between two words (see ``_AT_NAME``).
_DOT_SPELLED = r"(?:dot|punkt|prick|punktum)"
_SPELLED_OUT: tuple[tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]], ...] = (
    (re.compile(rf"{_L}{_AT_NAME}{_R}", re.I), "@"),
    (re.compile(r"[\[({<]\s{0,3}(?:at|ät)\s{0,3}[\])}>]", re.I), "@"),
    (re.compile(r"[\[({<]\s{0,3}@\s{0,3}[\])}>]"), "@"),
    # "acme(dot)se", "acme[.]se", "acme . se": a dot in brackets, spelled out, or with spaces round it
    (re.compile(rf"\s{{0,3}}[\[({{<]\s{{0,3}}(?:{_DOT_SPELLED}|\.)\s{{0,3}}[\])}}>]\s{{0,3}}", re.I), "."),
    (re.compile(rf"(?<=\w)\s{{1,3}}(?:{_DOT_SPELLED}|\.)\s{{1,3}}(?=\w)", re.I), "."),
    (re.compile(r"(?<=\w)\s{1,3}(?:slash|snedstreck)\s{1,3}(?=\w)", re.I), "/"),
    (re.compile(r"[\[({<]\s{0,3}[aа]\s{0,3}[\])}>]", re.I), _bracketed_a),
)


# One letter, a space, one letter: the spacing a person uses to keep an address from being read ("a n n a @ a c m e . s e").
_SPACED_LETTERS = re.compile(r"(?<=\b\w) (?=\w\b)")


def _close_letters(text: str) -> str:
    """The text with the spaces between single letters closed: "a n n a @ a c m e . s e" reads "anna @ acme . se". Only
    read when there is something to close it round (an at-sign or a spelled-out one), so ordinary prose with a lone
    "a" or "I" costs one scan and changes nothing the other readings would not also have seen."""
    if "@" not in text and not _AT_WORDS.search(text):
        return text
    return _SPACED_LETTERS.sub("", text)


def _spell_out(text: str) -> str:
    """The signs an address is spelled with, turned back into signs: "anders snabel-a gmail punkt com" reads
    "anders @ gmail.com", "linkedin dot com slash in slash anders" reads "linkedin.com/in/anders"."""
    for pattern, sign in _SPELLED_OUT:
        text = pattern.sub(sign, text)
    return text


def spelled_out(text: str) -> str:
    """The reading :func:`has_contact` takes with the spelled-out and bracketed signs put back ("anna(a)acme[.]se" reads
    "anna@acme.se", "ola krøllalfa firma punktum no" reads "ola @ firma.no"), for a screen that keeps its own readings
    (``extras_types``) and reads this one with :data:`AT`."""
    return _spell_out(text)


# ── the detectors, each over one reading ─────────────────────────────────────


def _address(text: str) -> bool:
    """An "@" right beside a letter or a digit (an address, or a handle: "@larsinkop"), or a mailbox and a domain with
    space round the "@" ("anders . karlsson @ gmail . com")."""
    i = text.find("@")
    while i != -1:
        if text[i + 1:i + 2].isalnum():
            return True
        j = i
        while j > 0 and i - j < 3 and text[j - 1].isspace():
            j -= 1
        if j > 0 and (text[j - 1].isalnum() or text[j - 1] in _MAILBOX_CHARS) and _DOMAIN_TAIL.match(text, i + 1):
            return True
        i = text.find("@", i + 1)
    return False


def _mailbox_before(text: str, start: int) -> bool:
    """Is the word before ``start`` — whitespace between — shaped like a mailbox: it holds a dot, a digit, an underscore, a
    plus or a hyphen? A word of letters only ("us", "Engineer") is a sentence's."""
    j = start
    while j > 0 and text[j - 1].isspace():
        j -= 1
    if j == start:
        return False
    k = j
    while k > 0 and j - k < _MAILBOX_MAX and (text[k - 1].isalnum() or text[k - 1] in "_.+-"):
        k -= 1
    return any(c in _MAILBOX_CHARS or c.isdigit() for c in text[k:j])


def _spelled_address(text: str) -> bool:
    """"anna.svensson at fiktivia.se": a spelled-out "at" and a domain after a mailbox-shaped word."""
    return any(_DOMAIN_AFTER_AT.match(text, m.end()) and _mailbox_before(text, m.start())
               for m in _AT_WORD_RE.finditer(text))


def _at(text: str) -> bool:
    """Every way of writing an at-sign into an address or a handle."""
    return bool("@" in text and _address(text) or _AT_WORDS.search(text) or _spelled_address(text))


class _Reader:
    """A detector that answers ``search`` the way a compiled expression does (truthy on a hit). ``AT`` was one expression
    until its spelled-out forms needed code, and ``extras_types`` reads it by that name."""

    __slots__ = ("_test",)

    def __init__(self, test: Callable[[str], bool]) -> None:
        self._test = test

    def search(self, text: str) -> bool:
        return self._test(text)


AT = _Reader(_at)


def _reaches(text: str) -> bool:
    return bool(_at(text) or HANDLE.search(text) or PROFILE_LINK.search(text) or _IN_SLUG.search(text)
                or _BLUESKY.search(text) or _REDDIT.search(text) or phone(text))


def has_contact(text: str) -> bool:
    """Does ``text`` hold an e-mail address, a handle, a link to (or the name of) a profile host, or a phone number — in
    the form a reader would recognise it in? Read as it stands, decoded (markup, percent-escapes) and with the spelled-out
    signs put back."""
    if not text:
        return False
    # the decoded reading is folded again: "anna&#xFF20;acme.se" is a full-width at-sign only once it is decoded
    readings = (base := _fold(text), decoded_ := _fold(decoded(base)), spelled := _spell_out(decoded_),
                _close_letters(spelled))
    return any(_reaches(reading) for reading in dict.fromkeys(readings))
