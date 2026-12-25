"""``dns.facts`` — a company's e-mail platform and SaaS stack, read from its public DNS (lane ``tech``).

A tech seller's first question about an account is "what do they run?". A website that is a JavaScript shell
answers little of it; the company's DNS answers more, for free: who receives its mail (MX), which services may
send mail as it (the SPF record's ``include:`` hosts: HubSpot, Salesforce, Zendesk, …), and which SaaS accounts
verified the domain (TXT tokens: Atlassian, Stripe, DocuSign, …). No model, no key, no personal data asked for.

Source: **Google Public DNS, JSON API** — ``GET https://dns.google/resolve?name=…&type=MX|TXT``. Keyless. Per the
2026-09-29 research bundle (Google's pages not re-read for this module): use binds the caller to the Google APIs
Terms of Service, and the default limit is 1,500 queries a second per client address; ``dns.google/robots.txt`` is
a 404. One fixed host (:data:`DNSFACTS_HOSTS`) through the caller's :class:`~phiuto.apiclient.ApiClient`; this
module resolves nothing itself and never talks to the company's own servers. Every query also sends
``edns_client_subnet=0.0.0.0/0``, so the resolver passes no part of our address on to the company's name servers.
Why Google and not Cloudflare's resolver (the bundle verified both): a finding's source link must open in a
visitor's browser, and Cloudflare's JSON answer needs an ``Accept`` header a link cannot carry. The recipient —
Google receives each company's registrable domain and the SPF sub-records under that domain its record names — is
listed in the integration note for the privacy text. The lane stops for the rest of the run on a 429 (asked to slow
down), a 403 (this address is blocked) or :data:`RUN_FAILURE_LIMIT` lookups in a row that got no usable answer.

Shapes verified against the live endpoint on 2026-09-29: ``Status``/``Question``/``Answer[{name,type,TTL,data}]``;
MX ``data`` is ``"pref host."``; TXT ``data`` is the record text, unquoted, and a record over 255 characters (so
several DNS character-strings; a 414-character SPF sub-record was seen) arrives joined in one string with no seam;
``TC`` was ``false`` in every answer seen; NXDOMAIN is ``Status`` 3 with an ``Authority`` SOA and no ``Answer``; a
malformed name is HTTP 400 with an HTML body. NOT verified live: the quoted-strings TXT form (``"part" "part"``,
Cloudflare's documented shape; parsed anyway), a ``TC`` that is true (honoured: the answer is then partial),
SERVFAIL (``Status`` 2), and a CNAME in the answer (type 5, then the target's records under the TARGET's name).

What is read, per company, at most :data:`MAX_REQUESTS_PER_COMPANY` (12) lookups:

* **MX** at the registrable domain — the mail platform, strongest: it is where their mail goes today.
* **TXT** at the registrable domain — (a) the SPF record. Its ``include:`` hosts with a passing qualifier (``+`` or
  none: ``-include:`` says those servers must NOT send as them, ``~``/``?`` say nothing better) are the services
  allowed to send as the company; mechanisms after an ``all`` are never evaluated (RFC 7208 §5.1) and count for
  nothing. ``redirect=`` and passing includes that name a sub-record UNDER THE COMPANY'S OWN DOMAIN whose labels are
  the fixed vocabulary (``_spf.x.example``, ``spf1.x.example``, ``_hspf.x.example``, ``mail.x.example``: see
  ``_OWN_LABEL`` — every other label was chosen by the zone owner) are read further, breadth first, with loop
  detection and at most :data:`SPF_MAX_LOOKUPS` (10) lookups. Three kinds of host are never looked up: one the rule
  table already names (its own includes are the vendor's plumbing), any other third party's (a web host's or
  reseller's record names ITS providers, not the company's — and its name may be a person's), and an own name outside
  the vocabulary (recorded as ``withheld``, named nowhere). (b) Domain verification tokens —
  proof only that an account with that vendor verified the domain at SOME time. Anyone who controls the zone can
  publish any token and tokens outlive cancelled accounts, so they are labelled so, ranked last, and never make a
  competitor hit.
* Only records owned by the name asked. A name that is an alias (a CNAME in the answer) is someone else's record —
  typically a web host's — and is read as nothing, like a third party's include (outcome ``cname``).
* Nothing else: never the DMARC name (its report addresses are mailboxes), never DKIM selectors, never A, AAAA or
  PTR, and never a name with an underscore label other than an SPF-style one (``_spf``, ``_hspf``, …).

``complete`` is True only when everything this module would read was read whole: both apex lookups answered, no
cap clipped an answer and the resolver marked none truncated (``TC``), nothing of the asked type was unreadable (a TXT
with a control character, a malformed quoted form, an MX host that is no host name, an item this parser does not
understand; an answer none of whose items is understood is a bad shape, never an empty check), and the company's own
SPF chain read to its end (no sub-record lookup failed, was withheld, rate-limited or cut by a cap, no passing
``include:`` names a host that cannot be read — a macro, ``_netblocks``, an invalid name — and no ``redirect=`` handed
the whole policy to a third party). Only then may a reader say what is absent.

The mail platform (``email_provider``) is read from the MX only. SPF says who may SEND as the domain, not where its
mail goes, so a mail platform an SPF record names is an ordinary "sends e-mail through" vendor line.

A company on a shared platform (``acme.wixsite.com``, ``acme.github.io``, ``sites.google.com/view/acme`` — see
:data:`SHARED_HOSTING_SUFFIXES`) or under a second-level public suffix the cheap ``registrable_domain`` does not know
(``acme.net.au``) is not looked up at all: the registrable part is the platform's or the registry's, and its DNS is
not the company's stack. A platform's own domain (``squarespace.com``) is looked up only when the company's website
shows the platform's own site, because a tenant's website collapses to the same registrable domain. Nor is an
internationalised name that Python's IDNA 2003 codec would turn into a different domain (``straße.de`` →
``strasse.de``; under IDNA 2008 it is ``xn--strae-oqa.de``). A registry's own zone (``pp.se``, ``tm.se``,
``asso.fr``, ``k12.ca.us``: :data:`_REGISTRY_SUFFIXES`, a curated subset of the Public Suffix List) is not a
company's either.

The mapping from record to vendor is Phiuto's own table (``data/dnsfacts_rules.json``): a host that IS the table's
host or a subdomain of it (label boundary — ``hubspotemail.net.evil.example`` is not HubSpot), or a TXT record that
starts with the table's prefix and continues with one plain token. Each entry says whether a vendor document
confirms it (``vendor-doc``) or it was only seen in live DNS (``observed``).

Personal data. What is SENT: the company's registrable domain, and sub-records under it whose labels are the fixed
vocabulary (``_spf``, ``spf1``, …). A name the module's own name net reads as a person's is never sent — the company's
domain when ``namesafe.looks_personal`` reads it as given-surname (``karin-lindqvist.se``) or ``namesafe.safe_url``
would cut its query URL (a word of a name the run knows) — judged as a reader sees the name (punycode decoded:
``björn-lindqvist.se`` is not hidden by its ``xn--`` form) and with digits out (``anna-svensson2.se``). A label the
zone owner chose (``call-anna-svensson-on-0700.x.example``) is never sent either, whatever it says: only the fixed
vocabulary is asked for, so no company-chosen text reaches the resolver, a row, a link or a finding. A third party's
include host (``_spf.karinlindqvist.se``) is never sent, because no name filter can be relied on to see a person in
one concatenated or punycode label. What is RETURNED: nothing third-party leaves this module as text — every vendor,
category, basis and hint comes from the rule table; a TXT record is kept only when it matches a verification prefix
AND continues with a plain token, and anything carrying ``@`` is dropped before matching; the ``Authority`` section
(an SOA mailbox) is never read; DMARC is never asked for. The row URLs name only the company's domain and its
fixed-vocabulary sub-records, and pass ``namesafe.safe_url`` again (:func:`rescrub`). The public helpers
:func:`resolve` and :func:`spf_includes` return only what the table spells or the vocabulary allows (never record
text). What a LINK SHOWS: each source URL opens Google's own, unfiltered JSON answer for that name and
type — every TXT record of the name (free text, e-mail addresses, a third party's include host) and, for an empty or
NXDOMAIN answer, the SOA mailbox. The module does not show that text, but one click on the link does.

Every parse of a response body is linear in its size: the body is synchronous work on the shared event loop, which
no ``asyncio`` timeout can pre-empt, and the zone owner chooses the TXT text.

Final review round (2026-09-30). The strings a zone owner writes reach this module as TXT tokens, SPF and MX hosts, and
the company's own domain; the ones that leave are the table's words (vendor, category, basis, hint: screened when the table
loads, :func:`load_rules`), the company's registrable domain and its fixed-vocabulary sub-records (in URLs, a query
text and ``facts.domain``), and the seller's own competitor name when it names a vendor. Each is screened in addition to
``namesafe``: a TXT record is matched only when ``extras_types.screen_text`` leaves it whole (a token that reads as a name or an
address is no verification token; :func:`_txt_matcher`); a domain is read as a person's when its labels, capitalised word by
word, name someone (``andy-karlsson.example``, ``4nders-k4rlsson.example``: :func:`_domain_words`); a URL is refused when it
hides whitespace, a control or an invisible character once decoded (``%20``, ``%09``, ``%0a``, ``&#32;``) or carries a
contact detail (:func:`_withheld`); a competitor name is echoed only when it passes :func:`~phiuto.extras_types.screen_text`
(:func:`_competitor_hits`).
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import time
import unicodedata
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import unquote_plus, urlencode, urlsplit

from . import namesafe
from .apiclient import ApiClient, ApiUnavailable, expected_shape
from .extras_types import SourceRow, contact_shaped, name_shaped, screen_text
from .llm import BudgetExceeded
from .models import CompetitorView, Evidence, now_iso, registrable_domain
from .urls import ascii_host, isolated_site

log = logging.getLogger("phiuto.dnsfacts")

DOH_HOST = "dns.google"
DOH_URL = f"https://{DOH_HOST}/resolve"
DOH_ROOT = f"https://{DOH_HOST}/"           # what a withheld row's URL is cut to
DNSFACTS_HOSTS = frozenset({DOH_HOST})
RULES_PATH = Path(__file__).parent / "data" / "dnsfacts_rules.json"

LANE = "tech"
ENGINE = "dns_over_https"
RTYPES = {"MX": 15, "TXT": 16}                 # the only record types this module ever asks for
_CNAME = 5
BASES = ("MX", "SPF include", "TXT verification")    # strongest first

# ── caps (every one is exercised by a test) ──────────────────────────────────
MAX_REQUESTS_PER_COMPANY = 12      # MX + apex TXT + up to 10 SPF lookups
MAX_REQUESTS_PER_RUN = 600         # RunBudget's default: 50 companies at the per-company cap
SPF_MAX_LOOKUPS = 10               # RFC 7208 §4.6.4
DOH_TIMEOUT_S = 6.0                # per lookup
COMPANY_DEADLINE_S = 20.0          # no new lookup starts after this, per company (+ one DOH_TIMEOUT_S < 30 s)
MAX_BODY_BYTES = 131_072           # a large apex TXT set (52 records, seen live) is ~6 KB
MAX_JSON_DEPTH = 8                 # the answer is 3 deep
MAX_ANSWERS = 128                  # records kept per answer (SPF records aside: they are kept wherever they are)
MAX_RECORD_CHARS = 4096
MAX_SPF_RECORDS = 2                # two SPF records is an RFC permerror; both are still read, no more
MAX_SPF_TERMS = 128
MAX_SPF_HOSTS = 64
MAX_VENDORS = 40
MAX_COMPETITORS = 20
MAX_NAME_INPUT = 1024              # a domain, or the part of a website URL its host is read from
MAX_LABEL_CHARS = 80               # a competitor name as echoed back
MAX_UNICODE_LABEL = 59             # 63 less "xn--": a longer Unicode label can never be a name (and IDNA on it is quadratic)
MAX_OWN_DEPTH = 3                  # labels below the company's domain in a sub-record name
RUN_FAILURE_LIMIT = 3              # different companies in a row with no usable answer (timeout, 5xx, garbage): run stops

_STATUS = {1: "formerr", 2: "servfail", 3: "nxdomain", 5: "refused"}
_ANSWERED = frozenset({"ok", "empty", "nxdomain"})       # the resolver said what is there (or that nothing is)
_CONFIDENCE = {"MX": "high", "SPF include": "moderate", "TXT verification": "low"}
_CONFIDENCE_RANK = {"low": 0, "moderate": 1, "high": 2}
_BASIS_TEXT = {"MX": "DNS record (MX)", "SPF include": "DNS record (SPF include)",
               "TXT verification": "DNS record (TXT verification: an account existed at some point)"}

# Platforms whose customers live on a subdomain of the platform's own registrable domain: for them the registrable
# part is the platform's, and its MX/SPF/tokens are the platform's. Not exhaustive — a small, well-known list.
SHARED_HOSTING_SUFFIXES = frozenset({
    "wixsite.com", "editorx.io", "wixstudio.io", "github.io", "gitlab.io", "myshopify.com", "webflow.io",
    "squarespace.com", "herokuapp.com", "azurewebsites.net", "azurestaticapps.net", "cloudapp.net", "blogspot.com",
    "wordpress.com", "wpcomstaging.com", "wpengine.com", "netlify.app", "vercel.app", "pages.dev", "workers.dev",
    "web.app", "firebaseapp.com", "appspot.com", "cloudfront.net", "amazonaws.com", "sites.google.com",
    "business.site", "weebly.com", "jimdosite.com", "jimdofree.com", "godaddysites.com", "carrd.co", "notion.site",
    "framer.website", "framer.app", "strikingly.com", "mystrikingly.com", "hs-sites.com", "hs-sites-eu1.com",
    "hubspotpagebuilder.com", "tumblr.com", "substack.com", "readthedocs.io", "onrender.com", "fly.dev",
    "square.site", "zohosites.com", "site123.me",
})
# Platforms whose tenants live in the PATH (``sites.google.com/view/acme``): the host itself is the tenant's.
_PATH_TENANCY = frozenset({"sites.google.com"})
# The first label of a two-label public suffix under a country code (``com.cn``, ``net.au``, ``co.in``, ``me.uk``):
# ``registrable_domain`` knows only eight such suffixes and returns the bare suffix for the others. Judged on a host
# LONGER than its registrable part (``acme.net.au`` → ``net.au``) …
_SECOND_LEVEL = frozenset({"ac", "co", "com", "edu", "go", "gob", "gouv", "gov", "govt", "ltd", "me", "mil", "ne",
                           "net", "nhs", "nom", "or", "org", "plc", "sch"})
# … and, on the two labels alone, only the generic ones: ``net.au`` is a registry's, ``ne.se``, ``go.se`` and
# ``me.se`` are companies' domains.
_SECOND_LEVEL_GENERIC = _SECOND_LEVEL - {"go", "me", "ne", "nom", "or"}
# Two-label suffixes that are a REGISTRY's zone (its delegations are other people's), which the cheap
# ``registrable_domain`` collapses ``acme.pp.se`` to. A curated subset of the Public Suffix List — the Nordic and the
# common national ones — not the list itself: an unlisted suffix is still looked up (residual risk).
_REGISTRY_SUFFIXES = frozenset(
    {f"{first}.se" for first in ("pp tm parti press brand bd fh fhsk fhv komforb kommunalforbund komvux lanbib "
                                 "naturbruksgymn a b c d e f g h i k l m n o p r s t u w x y z").split()}
    | {f"{first}.no" for first in "priv herad kommune stat fhs vgs mil idrett".split()}
    | {f"{first}.fr" for first in "asso tm com gouv nom prd presse".split()}
    | {f"{first}.au" for first in "asn id edu".split()}
    | {f"{first}.in" for first in "firm gen ind res nic edu mil".split()}
    | {f"{first}.at" for first in "gv".split()}
    | {f"{first}.pl" for first in "info biz priv waw net".split()}
    | {f"{first}.ua" for first in "in kiev net biz info edu gov".split()}
    | {f"{first}.id" for first in "web my biz ac go mil desa".split()}
    | {"me.uk", "ne.jp", "or.jp", "go.jp", "or.at", "or.id", "ne.kr", "or.kr", "go.kr"})
# ``acme.k12.ca.us`` collapses to ``ca.us``: a US state's zone.
_US_STATES = frozenset(("al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj "
                        "nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy").split())

_LDH = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_SPF_LABEL = re.compile(r"_[a-z0-9-]*spf[a-z0-9-]*")
_TLD = re.compile(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}")
_REFUSED_TLDS = frozenset({"arpa", "local", "localhost", "internal", "invalid", "onion", "lan", "home", "corp"})
_TOKEN = re.compile(r"[A-Za-z0-9_.:/+=-]{4,512}")
_TXT_PREFIX = re.compile(r"[A-Za-z0-9_.:=-]{2,64}")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://")
_AUTHORITY_END = re.compile(r"[/?#\\]")
_LABEL_DOTS = re.compile("[.\u3002\uff0e\uff61]")           # the four label separators Python's idna codec splits on
_PUNY_LABEL = re.compile(r"(?<![a-z0-9-])xn--[a-z0-9-]{1,59}(?![a-z0-9-])", re.IGNORECASE)
_DIGITS = re.compile(r"\d+")

# The labels of a sub-record under the company's own domain that this module will ask for. The zone owner chooses
# every other label, so any other one — a person's name, a sentence — would be sent to the resolver and echoed into
# a row, a link and a finding: a fixed vocabulary is all that is read. At most three labels below the domain, at most
# three parts to a label, and at most two digits to a part — after a word, never on their own.
_OWN_WORDS = ("spf", "hspf", "netblocks", "mail", "include", "smtp", "eu", "us", "emea", "apac", "out", "relay", "ip",
              "mta")
_OWN_PART = "(?:(?:" + "|".join(sorted(_OWN_WORDS, key=len, reverse=True)) + r")\d{0,2}|[a-d])"
_OWN_LABEL = re.compile(rf"_?{_OWN_PART}(?:-{_OWN_PART}){{0,2}}")


# ── the rule table ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Matcher:
    vendor: str
    category: str
    basis: str        # MX | SPF include | TXT verification
    match: str        # a host (MX, SPF) or a TXT prefix
    mapping: str      # vendor-doc | observed
    ref: str = ""


@dataclass(frozen=True)
class Rules:
    matchers: tuple[Matcher, ...]
    names: dict[str, frozenset[str]]      # vendor → the normalised names a seller may type for it

    def of(self, basis: str) -> tuple[Matcher, ...]:
        # most specific first, so a longer host or prefix wins over a shorter one it contains
        return tuple(sorted((m for m in self.matchers if m.basis == basis), key=lambda m: -len(m.match)))

    def names_vendor_host(self, host: str) -> bool:
        return any(_is_or_under(host, m.match) for m in self.matchers if m.basis != "TXT verification")

    def vendor_match(self, host: str) -> str:
        """The table's OWN host for a vendor's host (the longest that matches at a label boundary), or ""."""
        best = ""
        for m in self.matchers:
            if m.basis != "TXT verification" and len(m.match) > len(best) and _is_or_under(host, m.match):
                best = m.match
        return best

    def names_for(self, vendor: str) -> frozenset[str]:
        return self.names.get(vendor, frozenset({_norm(vendor)}))


@lru_cache(maxsize=4)
def load_rules(path: Path = RULES_PATH) -> Rules:
    """The table, checked: a broken entry is a defect and fails loudly here, not silently at match time."""
    data = json.loads(path.read_text(encoding="utf-8"))
    matchers: list[Matcher] = []
    for raw in data["matchers"]:
        m = Matcher(vendor=str(raw["vendor"]), category=str(raw["category"]), basis=str(raw["basis"]),
                    match=str(raw["match"]), mapping=str(raw["mapping"]), ref=str(raw.get("ref", "")))
        if not (m.vendor and m.category) or m.basis not in BASES or m.mapping not in ("vendor-doc", "observed"):
            raise ValueError(f"dns rule {m.vendor!r}/{m.match!r} is malformed")
        if m.basis == "TXT verification":
            if not _TXT_PREFIX.fullmatch(m.match) or m.match[-1] not in "=-_:":
                raise ValueError(f"dns rule {m.vendor!r}: {m.match!r} is not a verification prefix")
        elif query_name(m.match, "TXT", idna=False) != m.match:
            raise ValueError(f"dns rule {m.vendor!r}: {m.match!r} is not a lower-case host name")
        if m.mapping == "vendor-doc" and not m.ref.startswith("https://"):
            raise ValueError(f"dns rule {m.vendor!r}/{m.match!r} claims a vendor document but names none")
        matchers.append(m)
    # Phiuto's own words, screened once when the table is loaded (vendor and category as written, a host or prefix as a hint),
    # with nothing vouched for: a name in an entry must not vouch for itself
    for m in matchers:
        for word in (m.vendor, m.category, m.match):
            if screen_text(word) != word:
                raise ValueError(f"dns rule {m.vendor!r}: {word!r} does not pass the name and contact screen")
    names: dict[str, frozenset[str]] = {}
    for vendor in {m.vendor for m in matchers}:
        aliases = data.get("aliases", {}).get(vendor, [])
        names[vendor] = frozenset(k for k in (_norm(vendor), *(_norm(str(a)) for a in aliases)) if k)
    return Rules(matchers=tuple(matchers), names=names)


# ── names ────────────────────────────────────────────────────────────────────


def _idna_encode(name: str) -> str:
    return name.encode("idna").decode("ascii")


def query_name(name: Any, rtype: str = "TXT", *, idna: bool = True) -> str:
    """``name`` as this module may put it to the resolver — lower-case ASCII, no trailing dot — or ``""``.

    A host name only: at least two labels, letters/digits/hyphens (an internationalised name is converted with
    IDNA when ``idna``; names read FROM a record never are, so a look-alike spelling stays refused), no IP
    literal, no numeric or internal top-level domain. For TXT, one kind of underscore label is allowed — an
    SPF-style one (``_spf``, ``_hspf``) below the registrable part; every other (``_dmarc``, ``_domainkey``,
    ``_acme-challenge``) is refused, and an MX name has none.

    Python's ``idna`` codec is IDNA 2003: it maps ``ß`` to ``ss`` and ``ς`` to ``σ`` and drops zero-width joiners,
    so ``straße.de`` would be asked as ``strasse.de`` — under IDNA 2008 (what registries use) a different domain,
    usually someone else's. A name that does not decode back to itself is refused rather than guessed at."""
    if not isinstance(name, str) or not name or len(name) > MAX_NAME_INPUT:
        return ""
    n = name.strip().lower().rstrip(".")
    if not n.isascii():
        if not idna:
            return ""
        n = unicodedata.normalize("NFC", n)
        # the codec punycode-encodes a label BEFORE it checks the 63-character limit, and that step is quadratic: a
        # Unicode label that cannot fit is refused first (it costs ~0.3 s of the shared event loop at 1,000 characters)
        if any(len(label) > MAX_UNICODE_LABEL for label in _LABEL_DOTS.split(n)):
            return ""
        try:
            converted = _idna_encode(n)
            if converted.encode("ascii").decode("idna") != n:
                return ""
        except (UnicodeError, ValueError):
            return ""
        n = converted
    if not n or len(n) > 253:
        return ""
    labels = n.split(".")
    if len(labels) < 2 or labels[-1] in _REFUSED_TLDS or not _TLD.fullmatch(labels[-1]):
        return ""
    for i, label in enumerate(labels):
        if _LDH.fullmatch(label):
            continue
        if rtype == "TXT" and i < len(labels) - 2 and len(label) <= 63 and _SPF_LABEL.fullmatch(label):
            continue
        return ""
    return n


def _host(text: str) -> str | None:
    """The host of a URL or a bare host name, lower-case — read from the first :data:`MAX_NAME_INPUT` characters,
    since the host comes first — or ``None`` when the host runs past them and so cannot be read."""
    stripped = text.strip()
    head = _SCHEME.sub("", stripped[:MAX_NAME_INPUT].lower(), count=1)
    end = _AUTHORITY_END.search(head)
    if end is None and len(stripped) > MAX_NAME_INPUT:
        return None
    authority = head[:end.start()] if end else head
    return authority.rsplit("@", 1)[-1].split(":")[0].rstrip(".")


def on_shared_host(text: Any) -> bool:
    """Is this URL or host a tenant of a shared platform — a subdomain of one in :data:`SHARED_HOSTING_SUFFIXES`,
    or a path-based platform's host (``sites.google.com``) — or under a two-label public suffix
    ``registrable_domain`` does not know (``acme.net.au`` → ``net.au``; ``com.cn`` itself)? Either way its
    registrable part is not the company's own domain. The platform's own site (``www.squarespace.com``) is not a
    tenant. A host that cannot be read counts as shared: this check never fails open."""
    if not isinstance(text, str) or not text.strip():
        return False
    host = _host(text)
    if host is None:
        return True
    bare = host.removeprefix("www.")
    for suffix in SHARED_HOSTING_SUFFIXES:
        if bare.endswith("." + suffix) or (bare == suffix and suffix in _PATH_TENANCY):
            return True
    reg = registrable_domain(bare)
    labels = reg.split(".")
    if len(labels) != 2 or len(labels[1]) != 2:
        return False
    if reg in _REGISTRY_SUFFIXES or (labels[1] == "us" and labels[0] in _US_STATES):
        return True                      # acme.pp.se, acme.asso.fr, acme.k12.ca.us: the registry's zone, not the company's
    return labels[0] in (_SECOND_LEVEL if bare != reg else _SECOND_LEVEL_GENERIC)


def _platform_customer(url_or_host: str) -> bool:
    """One customer's name on a hosting platform :mod:`phiuto.urls` knows and the list above may not: the records at
    the registrable domain are the platform's own."""
    return isolated_site(url_or_host) != registrable_domain(url_or_host)


def company_domain(domain: Any, website: Any = "") -> str:
    """The registrable domain this module asks about for a company (``https://www.x.example/a`` → ``x.example``),
    or ``""`` when it may not: the input is not a usable domain; it or the company's ``website`` (when given) is a
    tenant of a shared platform (:func:`on_shared_host`); the website's host cannot be read or is no host name; or
    the domain IS a platform's (``squarespace.com``) and nothing shows the platform's own site — a tenant's website
    (``acme.squarespace.com``) collapses to that same registrable domain, so only a ``website`` (or a ``domain``
    given as a URL or ``www.`` host) that is the platform's own site settles it."""
    if not isinstance(domain, str) or not domain.strip() or len(domain) > MAX_NAME_INPUT or on_shared_host(domain) \
            or _platform_customer(domain):
        return ""
    name = query_name(registrable_domain(domain.strip()), "MX")
    if not name or ascii_host(registrable_domain(name)) != name:      # the queried name is punycode
        return ""
    site = website.strip() if isinstance(website, str) else ""
    if site:
        host = _host(site)
        if host is None or not query_name(host, "MX") or on_shared_host(site) or _platform_customer(site):
            return ""
    if name in SHARED_HOSTING_SUFFIXES:
        given = domain.strip().lower()
        own = site or (given if "://" in given or given.startswith("www.") else "")
        host = _host(own) if own else None
        if host is None or host.removeprefix("www.") != name:
            return ""
    return name


def doh_url(name: str, rtype: str) -> str:
    """The public query URL — exactly what is requested, and what a visitor can open as the source."""
    return f"{DOH_URL}?{urlencode({'name': name, 'type': rtype, 'edns_client_subnet': '0.0.0.0/0'}, safe='/')}"


def _decode_label(match: re.Match[str]) -> str:
    """One ``xn--`` label as a person reads it. IDNA first; a label IDNA will not round-trip is read as raw punycode;
    one that is neither stays as it stands."""
    label = match.group(0).lower()
    for decode in (lambda text: text.encode("ascii").decode("idna"), lambda text: text[4:].encode("ascii").decode("punycode")):
        try:
            return decode(label)
        except (UnicodeError, ValueError, OverflowError):
            continue
    return match.group(0)


def _unicode_name(text: str) -> str:
    """``text`` with every punycode label decoded (``xn--bjrn-lindqvist-wpb.se`` → ``björn-lindqvist.se``). The name
    net folds diacritics (``björn`` → ``bjorn``) but never sees them in punycode, where ``björn`` is the token
    ``bjrn``: every name is judged in the form a reader sees, not the form put on the wire."""
    return _PUNY_LABEL.sub(_decode_label, text)


_INVISIBLE = re.compile(
    "[\\s\x00-\x1f\x7f-\x9f\xa0\xad\u034f\u061c\u115f\u1160\u1680\u17b4\u17b5\u180e\u2000-\u200f\u2028-\u202f\u205f-\u206f"
    "\u3000\u3164\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e01ef\ud800-\udfff]")


def _decoded(text: str) -> str:
    """``text`` as a browser reads it: HTML entities and percent-escapes (``+`` a space) undone, twice at most."""
    cur = text
    for _ in range(2):
        nxt = unquote_plus(html.unescape(cur))
        if nxt == cur:
            break
        cur = nxt
    return cur


def _withheld(url: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> bool:
    """Would the name net cut this URL? It judges the decoded name (punycode read as a person reads it), and again
    with the digits out (``anna-svensson2``, ``lindqvist2-bygg``: the net splits on non-letters, so a digit inside
    a word hides it). Also cut, whatever the name: a URL that hides whitespace, a control or an invisible character once
    decoded (``%20``, ``%09``, ``%0a``, ``&#32;``) and one that carries a contact detail (``extras_types.contact_shaped``)."""
    text = _decoded(url)
    if _INVISIBLE.search(text) or contact_shaped(text):
        return True
    judged = _unicode_name(url)
    return any(namesafe.safe_url(variant, known, allow) != variant for variant in (judged, _DIGITS.sub("", judged)))


def _domain_words(shown: str) -> str:
    """The labels of a domain (below its top-level domain) as the words a reader takes from them, capitalised, a label's
    parts apart by spaces and the labels apart by a bar, so no two labels read as one name; a digit stays in its word
    (``4nders`` is "Anders" to the leet reading, which ``name_shaped`` tries)."""
    labels = shown.split(".")[:-1]
    parts = (" ".join(w.capitalize() for w in re.findall(r"[^\W_]+", label)) for label in labels)
    return " | ".join(p for p in parts if p)


def _given_hosts(domain: Any, website: Any) -> list[str]:
    """The hosts of the company's ``domain`` and ``website`` as given (without ``www.``), read by :func:`_host`."""
    hosts: list[str] = []
    for text in (domain, website):
        host = _host(text) if isinstance(text, str) and text.strip() else None
        host = host.removeprefix("www.") if host else ""
        if host and host not in hosts:
            hosts.append(host)
    return hosts


def _person_domain(apex: str, known: set[str] | frozenset[str], allow: frozenset[str]) -> bool:
    """Does the company's registrable domain read as a person's — given-surname, or a word of a name the run knows —
    as a reader sees it (punycode decoded) and with digits out? Such a domain is never sent to the resolver."""
    shown = _unicode_name(apex)
    return (namesafe.looks_personal("", shown) or namesafe.looks_personal("", _DIGITS.sub("", shown))
            or _withheld(doh_url(apex, "MX"), known, allow) or name_shaped(_domain_words(shown), allow, known))


def rescrub(url: str, query: str = "", known: set[str] | frozenset[str] = frozenset(),
            allow: frozenset[str] = frozenset()) -> tuple[str, str]:
    """The second net for a DNS row or finding, re-run with the names a run learned AFTER the lookup: the URL cut to
    ``https://dns.google/`` when ``namesafe.safe_url`` finds a known name or a given-surname slug in it (judged
    decoded from punycode and with digits out, as :func:`_withheld` does), and the query text
    (``"TXT lindqvist._spf.x.example"``) blanked WITH it. The query is the same host name in lower case, which
    ``namesafe.safe_text`` cannot see (it reads capitalised words), so the URL test is the only net for it."""
    if not _withheld(url, known, allow):
        return url, query
    try:
        parts = urlsplit(url)
    except ValueError:
        return "", ""
    return (f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""), ""


def _is_or_under(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _own_zone(host: str, apex: str, rules: Rules) -> bool:
    """A name under the company's own domain that the rule table does not name: the company's own zone. A vendor's
    host is its plumbing; any other third party's record names ITS providers, and its name may be a person's
    (review DNS-PRIV-1 / DNS-3)."""
    return bool(apex) and host != apex and _is_or_under(host, apex) and not rules.names_vendor_host(host)


def _fixed_name(host: str, apex: str) -> bool:
    """Are all the labels of ``host`` below ``apex`` from the fixed vocabulary (:data:`_OWN_LABEL`)?"""
    if not apex or not host.endswith("." + apex):
        return False
    labels = host[:-len(apex) - 1].split(".")
    return 1 <= len(labels) <= MAX_OWN_DEPTH and all(_OWN_LABEL.fullmatch(label) for label in labels)


def _own_subrecord(host: str, apex: str, rules: Rules) -> bool:
    """A sub-record of the company's own zone this module may ask for or return: its own zone AND a name the fixed
    vocabulary spells (``_spf``, ``spf1``, ``_hspf2``, ``mail``, …). Any other label was chosen by the zone owner."""
    return _own_zone(host, apex, rules) and _fixed_name(host, apex)


def _norm(text: str) -> str:
    """A name as compared: NFKC, case-folded, letters and digits only. A look-alike letter from another script
    stays itself, so "HubSpоt" with a Cyrillic "о" is not HubSpot."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def _label(text: str) -> str:
    """A seller-typed name as echoed back: control and format characters out, whitespace collapsed, clipped."""
    kept = "".join(ch for ch in text if not unicodedata.category(ch).startswith("C"))
    return " ".join(kept.split())[:MAX_LABEL_CHARS].strip()


# ── one lookup ───────────────────────────────────────────────────────────────


@dataclass
class _Answer:
    name: str
    rtype: str
    url: str
    outcome: str    # ok | empty | nxdomain | servfail | cname | http_<n> | timeout | unavailable | too_large | bad_shape | withheld
    status: int | None
    records: list[str]
    fetched_at: str
    clipped: bool = False       # a cap (answers, record length, SPF records) or the resolver's TC flag left part unread
    made: bool = True           # False: the name net withheld it, and no request was made
    tripped: str = ""           # the run-stopping reason this very answer set: throttled | blocked | unavailable


@dataclass(frozen=True)
class _Parsed:
    status: int
    records: list[str]
    clipped: bool = False
    delegated: bool = False     # a CNAME, or records owned by another name: someone else's record, read as nothing


def _prepare(name: Any, rtype: Any) -> tuple[str, str, str] | None:
    rtype = rtype.upper() if isinstance(rtype, str) else ""
    if rtype not in RTYPES:
        return None
    qname = query_name(name, rtype)
    if not qname or (rtype == "MX" and ascii_host(registrable_domain(qname)) != qname):
        return None
    return qname, rtype, doh_url(qname, rtype)


def _too_deep(text: str) -> bool:
    """Brackets outside strings nested deeper than :data:`MAX_JSON_DEPTH`, found in ONE pass. (A regex that
    matches a string from every quote is quadratic on an unterminated one full of escaped quotes: 82 s for a
    128 KB body, measured in review.)"""
    depth, in_string, escaped = 0, False, False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == "[" or ch == "{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                return True
        elif ch == "]" or ch == "}":
            depth -= 1
    return False


def _load(body: bytes) -> Any:
    """JSON with a depth cap checked BEFORE parsing (the byte cap is the client's ``max_bytes``)."""
    text = body.decode("utf-8")
    if _too_deep(text):
        raise ValueError("JSON nested deeper than a DNS answer can be")
    return json.loads(text)


def _null_mx(raw: str) -> bool:
    """RFC 7505's "0 .": the domain says it accepts no mail. A record that IS read, and names no host."""
    parts = raw.split()
    return len(parts) == 2 and parts[0].isascii() and parts[0].isdigit() and parts[1] == "."


def _mx(raw: str) -> tuple[int, str] | None:
    parts = raw.split()
    if len(parts) != 2 or not (parts[0].isascii() and parts[0].isdigit()):
        return None
    host = query_name(parts[1], "MX", idna=False)          # "0 ." (a null MX: no mail at all) is refused here
    return (int(parts[0]), host) if host else None


def _unquote(text: str) -> str | None:
    """The quoted-strings form (``"v=spf1 …" "…"``, RFC 1035 escapes ``\\X`` and ``\\DDD``) joined, in ONE pass —
    or ``None`` when it is not well formed: a string never closed, or text between the strings. The zone owner
    writes this text, so a never-closed string full of escaped quotes must cost one scan, not one per quote."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] in " \t":
            i += 1
            continue
        if text[i] != '"':
            return None
        i += 1
        while True:
            if i >= n:
                return None
            ch = text[i]
            if ch == '"':
                i += 1
                break
            if ch == "\\":
                digits = text[i + 1:i + 4]
                if len(digits) == 3 and digits.isascii() and digits.isdigit():
                    if int(digits) > 255:
                        return None
                    out.append(chr(int(digits)))
                    i += 4
                    continue
                if i + 1 >= n:
                    return None
                out.append(text[i + 1])
                i += 2
                continue
            out.append(ch)
            i += 1
    return "".join(out)


def _txt(raw: str) -> str | None:
    """TXT data as one string: the quoted-strings form joined (RFC 7208 §3.3). ``""`` is an empty record (nothing
    to read); ``None`` is one this module cannot read — control or format characters, an over-long record, a
    malformed quoted form — which the caller counts as unread. (dns.google returns the record raw and unquoted,
    verified live; the quoted form is read so a resolver-side format change does not silently empty every answer.)"""
    text = raw.strip()
    if text.startswith('"'):
        unquoted = _unquote(text)
        if unquoted is None:
            return None
        text = unquoted
    if not text:
        return ""
    if len(text) > MAX_RECORD_CHARS or any(unicodedata.category(c) in ("Cc", "Cf") for c in text):
        return None
    return text


def _parse(data: Any, qname: str, rtype: str) -> _Parsed:
    """The records of ``qname`` itself. The WHOLE answer list is scanned once (the byte cap bounds it), so an SPF
    record behind many other records is still read; every record a cap leaves out sets ``clipped``, and so does a
    ``TC`` (truncated) flag from the resolver — and so does anything of the asked type this module cannot read (a
    record with a control character, a malformed quoted form, an MX host that is no host name, an item whose ``data``
    is not text or that is no object with an integer ``type``): unread is not absent. An answer none of whose items
    is understood at all (a resolver-side format change) is a bad shape, never an empty check. A CNAME, or a record
    of the asked type owned by another name, means the name is an alias: its records are the TARGET's (typically a
    web host's), so the answer is read as nothing and marked ``delegated``."""
    if not isinstance(data, dict):
        raise TypeError("the answer is not an object")
    status = data["Status"]
    if not isinstance(status, int) or isinstance(status, bool):
        raise TypeError("Status is not an integer")
    if status != 0:
        return _Parsed(status, [])
    answers = data.get("Answer")
    if answers is None:
        answers = []
    if not isinstance(answers, list):          # a falsy non-list ({} / 0 / "") is a format change, not "no records"
        raise TypeError("Answer is not a list")
    code = RTYPES[rtype]
    mx: list[tuple[int, str]] = []
    txt: list[str] = []
    seen: set[str] = set()
    spf_count = other_count = 0
    # `TC` is the resolver's own "this answer was cut": what it holds is used, but it is not the whole answer. Any
    # value but an absent or false one counts — a fail-safe reading, since only a whole answer supports "absent".
    clipped = bool(data.get("TC"))
    recognised = 0
    for item in answers:
        kind = item.get("type") if isinstance(item, dict) else None
        if not isinstance(kind, int) or isinstance(kind, bool):
            clipped = True                       # an item this parser does not understand: something is unread
            continue
        recognised += 1
        if kind == _CNAME:
            return _Parsed(0, [], delegated=True)
        if kind != code:
            continue
        owner = item.get("name")
        if not isinstance(owner, str):
            raise TypeError("an answer record has no owner name")
        if owner.lower().rstrip(".") != qname:
            return _Parsed(0, [], delegated=True)
        raw = item.get("data")
        if not isinstance(raw, str):
            clipped = True
            continue
        if len(raw) > MAX_RECORD_CHARS:
            clipped = True
            continue
        if rtype == "MX":
            pair = _mx(raw)
            if not pair:
                if not _null_mx(raw):
                    clipped = True               # an MX this module cannot read; a null MX ("0 .") is read
                continue
            if pair[1] in seen:
                continue
            if len(mx) >= MAX_ANSWERS:
                clipped = True
                continue
            seen.add(pair[1])
            mx.append(pair)
            continue
        text = _txt(raw)
        if text is None:
            clipped = True
            continue
        if not text or text in seen:
            continue
        spf = _is_spf(text)
        if (spf and spf_count >= MAX_SPF_RECORDS) or (not spf and other_count >= MAX_ANSWERS):
            clipped = True
            continue
        seen.add(text)
        txt.append(text)
        spf_count, other_count = spf_count + spf, other_count + (not spf)
    if answers and not recognised:
        raise TypeError("no item of the answer was understood")
    records = [h for _, h in sorted(mx, key=lambda p: p[0])] if rtype == "MX" else txt
    return _Parsed(0, records, clipped=clipped)


async def _ask(api: ApiClient, qname: str, rtype: str, url: str) -> _Answer:
    """One GET, never raising: every failure is an outcome with no records. Logs exception TYPES only."""
    fetched_at = now_iso()

    def done(outcome: str, status: int | None = None, records: list[str] | None = None,
             clipped: bool = False) -> _Answer:
        return _Answer(qname, rtype, url, outcome, status, records or [], fetched_at, clipped)

    try:
        async with asyncio.timeout(DOH_TIMEOUT_S):
            body, _ = await api.get_bytes(url, max_bytes=MAX_BODY_BYTES)
    except ApiUnavailable as exc:
        log.info("dns lookup unavailable: %s", type(exc).__name__)
        if not exc.status and "response larger than" in str(exc):
            return done("too_large")         # the ZONE's doing (a huge record set), not a sick resolver: no run brake
        return done(f"http_{exc.status}" if exc.status else "unavailable")
    except TimeoutError:
        log.info("dns lookup timed out")
        return done("timeout")
    except BudgetExceeded:
        raise
    except Exception as exc:        # e.g. the client's ValueError on a Content-Range total of "²": still a lookup
        log.info("dns lookup failed: %s", type(exc).__name__)
        return done("unavailable")
    try:
        with expected_shape("DNS over HTTPS"):
            parsed = _parse(_load(body), qname, rtype)
    except ApiUnavailable:
        log.info("dns answer in an unexpected shape")
        return done("bad_shape")
    except Exception as exc:        # RecursionError and anything else expected_shape does not map
        log.info("dns answer unreadable: %s", type(exc).__name__)
        return done("bad_shape")
    if parsed.delegated:
        return done("cname", parsed.status)
    outcome = "ok" if parsed.records else ("empty" if parsed.status == 0 else _STATUS.get(parsed.status, "dns_error"))
    return done(outcome, parsed.status, parsed.records, parsed.clipped)


async def resolve(api: ApiClient, name: str, rtype: str, *, apex: str | None = None,
                  known: set[str] | frozenset[str] = frozenset(), allow: frozenset[str] = frozenset(),
                  rules: Rules | None = None) -> list[str]:
    """MX or TXT of one of a company's OWN names, through the one fixed resolver, reduced to what this module can
    pass on. ``apex`` is the company's registrable domain (as :func:`company_domain` gave it); without it the safest
    reading applies: ``name`` is answered only when it IS its own registrable domain. Also asked, for TXT with an
    ``apex``: a sub-record under it that the rule table does not name and whose labels are the fixed vocabulary
    (``_spf``, ``spf1``, …). Anything else — another domain, a vendor's host, a name the name net would cut (a word of
    a ``known`` name, a given-surname slug, punycode read as a person reads it, digits out) — is refused and costs
    no request; anything failed, aliased or odd → ``[]``.

    The result is NOT the record text. MX → vendor hosts as the rule table spells them, and the company's own
    fixed-vocabulary names. TXT → each SPF record reduced to its structure (``include:``/``redirect=`` hosts that are
    a vendor's, in the table's spelling, or the company's own fixed sub-records, and ``all``; every other term and
    every other host is dropped) and the verification records the table matches, with no ``@`` in them; everything
    else — free text, contact lines, URLs, a third party's host — is dropped. Even so it is record text: map it with
    :func:`detect_dns`; never publish it or put it in a prompt."""
    rules = rules or load_rules()
    root = query_name(name if apex is None else apex, "MX")
    prepared = _prepare(name, rtype)
    if not root or ascii_host(registrable_domain(root)) != root or company_domain(root) != root or prepared is None:
        return []
    qname, rtype, url = prepared
    if qname != root and not (rtype == "TXT" and _own_subrecord(qname, root, rules)):
        return []
    if _person_domain(root, known, allow) or _withheld(url, known, allow):
        return []
    records = (await _ask(api, qname, rtype, url)).records
    if rtype == "MX":
        return _dedupe(_public_host(host, root, rules) for host in records)
    return _dedupe(_public_txt(record, root, rules) for record in records)


def _dedupe(items: Iterable[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


def _public_host(host: str, apex: str, rules: Rules) -> str:
    """A host as a public helper may return it: a vendor's is the table's own spelling of it; the company's own is
    passed only when its labels are the fixed vocabulary; any other third party's — whose name may be a person's —
    is dropped."""
    return rules.vendor_match(host) or (host if _own_subrecord(host, apex, rules) else "")


def _public_txt(record: str, apex: str, rules: Rules) -> str:
    """One TXT record reduced to what may leave this module: an SPF record as structure only, a verification record
    the table matches verbatim (its token has plain characters and no ``@``), and ``""`` for everything else."""
    if _is_spf(record):
        out = ["v=spf1"]
        for term in record.split()[1:MAX_SPF_TERMS + 1]:
            t = term.lower()
            if t.startswith("redirect="):
                host = _public_host(_spf_host(t[len("redirect="):]), apex, rules)
                if host:
                    out.append(f"redirect={host}")
                continue
            qualifier = t[0] if t[:1] in ("+", "-", "~", "?") else ""
            t = t[len(qualifier):]
            if t == "all":
                out.append(qualifier + "all")
                break
            if t.startswith("include:"):
                host = _public_host(_spf_host(t[len("include:"):]), apex, rules)
                if host:
                    out.append(f"{qualifier}include:{host}")
        return " ".join(out)
    return record if _txt_matcher(record, rules.of("TXT verification")) else ""


# ── SPF ──────────────────────────────────────────────────────────────────────


def _is_spf(record: str) -> bool:
    return record[:6].lower() == "v=spf1" and (len(record) == 6 or record[6] == " ")


def _spf_host(spec: str) -> str:
    if "%" in spec:                   # a macro names a host only when a mail is evaluated
        return ""
    return query_name(spec, "TXT", idna=False)


@dataclass(frozen=True)
class _SpfTerms:
    includes: list[tuple[bool, str]]     # (passes, host)
    redirect: str = ""                   # the redirect= host, when it applies and can be read
    opaque_redirect: bool = False        # a redirect= that applies but names no readable host (a macro, junk)
    clipped: bool = False                # terms past MAX_SPF_TERMS were not read
    unreadable: int = 0                  # passing include: terms naming no readable host (a macro, junk, an empty name)


def _spf_terms(record: str) -> _SpfTerms:
    """The include: hosts of one SPF record, each with whether it PASSES — qualifier ``+`` or none; ``-include:``
    says the named servers must NOT send as them, ``~`` and ``?`` say nothing better (RFC 7208 §4.6.2) — and the
    redirect= host. ``redirect`` is ignored when the record has an ``all`` mechanism (RFC 7208 §6.1), and so is every
    term after ``all``: it always matches, so what follows is never evaluated (§5.1) and no vendor named there is one
    the company allows. A passing ``include:`` whose host cannot be read (a macro, ``_netblocks``, an invalid or
    empty name) is counted as ``unreadable``: unread is not absent. a, mx, ptr, exists and ip4/ip6 name addresses,
    not vendors, and are not resolved (so they do not spend a lookup here)."""
    terms = record.split()[1:]
    includes: list[tuple[bool, str]] = []
    redirect, has_all, seen_redirect, opaque, unreadable = "", False, False, False, 0
    for term in terms[:MAX_SPF_TERMS]:
        t = term.lower()
        if t.startswith("redirect="):
            if not seen_redirect:
                seen_redirect, redirect = True, _spf_host(t[len("redirect="):])
                opaque = not redirect
            continue
        passes = True
        if t and t[0] in "+-~?":
            passes, t = t[0] == "+", t[1:]
        if t == "all":
            has_all = True
            break
        if t.startswith("include:"):
            host = _spf_host(t[len("include:"):])
            if host:
                includes.append((passes, host))
            elif passes:
                unreadable += 1
    if has_all:
        redirect, opaque = "", False
    return _SpfTerms(includes, redirect, opaque, clipped=len(terms) > MAX_SPF_TERMS, unreadable=unreadable)


@dataclass
class _SpfWalk:
    hosts: list[str] = field(default_factory=list)          # every listed include/redirect host, in discovery order
    origin: dict[str, str] = field(default_factory=dict)    # host → the name whose record named it
    redirects: list[str] = field(default_factory=list)      # the hosts named by redirect=
    lookups: int = 0
    repeats: int = 0                                        # a name met again (a loop or a duplicate): not re-asked
    not_passing: int = 0                                    # "-"/"~"/"?" includes left out
    opaque_redirects: int = 0                               # a redirect= naming no readable host
    unreadable: int = 0                                     # passing include: terms naming no readable host
    truncated: bool = False                                 # a cap stopped the reading with part of the chain unread


async def _walk_spf(txt_records: Sequence[str], resolver: Callable[[str], Awaitable[list[str]]], *,
                    root: str, expand: Callable[[str], bool], max_lookups: int = SPF_MAX_LOOKUPS) -> _SpfWalk:
    """Breadth first over ``include:``/``redirect=``, so the record's own entries come before their children and a
    cap cuts the deepest names. ``max_lookups`` is clamped to RFC 7208's 10; ``expand`` decides which hosts are
    read further — there is no default, the caller states its boundary. An include whose qualifier is not ``+`` is
    left out entirely — not listed, not read — so every listed host was authorised all the way down. A resolver
    that raises is a name with no records."""
    walk = _SpfWalk()
    cap = max(0, min(int(max_lookups), SPF_MAX_LOOKUPS))
    seen = {root} if root else set()
    queue: deque[str] = deque()

    def read(records: Iterable[Any], origin: str) -> None:
        spf = [r for r in records if isinstance(r, str) and _is_spf(r)]
        if len(spf) > MAX_SPF_RECORDS:
            walk.truncated = True
        for record in spf[:MAX_SPF_RECORDS]:
            terms = _spf_terms(record)
            walk.truncated |= terms.clipped
            walk.opaque_redirects += terms.opaque_redirect
            walk.unreadable += terms.unreadable
            if terms.redirect:
                walk.redirects.append(terms.redirect)
            for passes, host in [*terms.includes, *([(True, terms.redirect)] if terms.redirect else [])]:
                if not passes:
                    walk.not_passing += 1
                    continue
                if host in seen:
                    walk.repeats += 1
                    continue
                if len(walk.hosts) >= MAX_SPF_HOSTS:
                    walk.truncated = True
                    return
                seen.add(host)
                walk.hosts.append(host)
                walk.origin[host] = origin
                if expand(host):
                    queue.append(host)

    read(txt_records if isinstance(txt_records, (list, tuple)) else [], root)
    while queue:
        if walk.lookups >= cap:
            walk.truncated = True
            break
        name = queue.popleft()
        walk.lookups += 1
        try:
            records = await resolver(name)
        except BudgetExceeded:
            raise
        except Exception as exc:
            log.info("spf lookup skipped: %s", type(exc).__name__)
            records = []
        read(records if isinstance(records, list) else [], name)
    return walk


async def spf_includes(txt_records: Sequence[str], resolver: Callable[[str], Awaitable[list[str]]],
                       max_lookups: int = SPF_MAX_LOOKUPS, *, root: str | None = None,
                       rules: Rules | None = None) -> list[str]:
    """The hosts a passing ``include:``/``redirect=`` reaches from the SPF record among ``txt_records`` — the TXT
    records of ``root``, the company's registrable domain: RFC 7208 recursion, loop detection, at most
    ``max_lookups`` (≤ 10) calls of ``resolver(name) -> TXT records``, and ONLY for the company's own sub-records
    (under ``root``, not named by the rule table, labels from the fixed vocabulary). Without a ``root`` nothing is
    expanded: the resolver is never called. A ``-``/``~``/``?`` include is neither listed nor read, nor is anything
    after ``all``.

    The result is what may leave this module: a vendor's host as the rule table spells it, and the company's own
    fixed-vocabulary sub-records; any other third party's host — which may be a person's — is dropped. Map the result
    with :func:`detect_dns`; do not publish it."""
    rules = rules or load_rules()
    apex = query_name(root, "TXT") if root else ""
    walk = await _walk_spf(txt_records, resolver, root=apex, max_lookups=max_lookups,
                           expand=lambda host: _own_subrecord(host, apex, rules))
    return _dedupe(_public_host(host, apex, rules) for host in walk.hosts)


# ── detection ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class DnsDetection:
    vendor: str
    category: str
    basis: str             # MX | SPF include | TXT verification
    record_hint: str       # the table's host or prefix that matched — never the company's record text
    mapping: str = "observed"      # vendor-doc | observed: how the record-to-vendor link is known
    source_url: str = ""           # the DoH query whose answer carried it (filled by dns_facts)


@lru_cache(maxsize=4096)
def _plain(record: str, token: bool = False) -> bool:
    """Does a TXT record — or, with ``token``, the token alone, where a number that stands after ``=`` is an identifier but on
    its own is a phone number — pass ``extras_types.screen_text`` whole: no name, no contact detail, nothing hidden? A token is
    also read as a slug: its lower-case words capitalised one by one, ``andy-karlsson`` is "Andy Karlsson" to a reader.
    A real verification token (hex, base64url, a UUID) passes."""
    if screen_text(record) != record:
        return False
    return not (token and name_shaped(" ".join(w.capitalize() for w in re.findall(r"[^\W_]+", record))))


def _txt_matcher(record: Any, matchers: tuple[Matcher, ...]) -> Matcher | None:
    if (not isinstance(record, str) or len(record) > MAX_RECORD_CHARS or not record.isascii()
            or "@" in record or _is_spf(record)):
        return None
    low = record.lower()
    for m in matchers:
        if low.startswith(m.match.lower()) and _TOKEN.fullmatch(record[len(m.match):]):
            # the second screen: a "token" that reads as a name or an address (``docusign=Anders-Karlsson``,
            # ``MS=anders.karlsson.gmail.com``) is text a person wrote, not the vendor's identifier; the token is never
            # returned by :func:`dns_facts`, but :func:`resolve` hands the record on
            return m if _plain(record) and _plain(record[len(m.match):], token=True) else None
    return None


def detect_dns(mx: Iterable[str], spf_hosts: Iterable[str], txt: Iterable[str],
               rules: Rules | None = None) -> list[DnsDetection]:
    """Vendors the records name, by the rule table, once per (vendor, basis), in input order (MX in preference
    order, SPF hosts in walk order, TXT as answered). Unmapped TXT, TXT carrying an e-mail address, look-alike
    hosts and anything that is not a plain host name are discarded."""
    rules = rules or load_rules()
    found: list[DnsDetection] = []
    keys: set[tuple[str, str]] = set()

    def add(m: Matcher | None) -> None:
        if m and (m.vendor, m.basis) not in keys and len(found) < MAX_VENDORS:
            keys.add((m.vendor, m.basis))
            found.append(DnsDetection(m.vendor, m.category, m.basis, m.match, m.mapping))

    mx_rules, spf_rules, txt_rules = rules.of("MX"), rules.of("SPF include"), rules.of("TXT verification")
    for raw in list(mx)[:MAX_ANSWERS]:
        parts = raw.split() if isinstance(raw, str) else []
        host = query_name(parts[-1], "MX", idna=False) if parts else ""
        add(next((m for m in mx_rules if host and _is_or_under(host, m.match)), None))
    for raw in list(spf_hosts)[:MAX_SPF_HOSTS]:
        host = _spf_host(raw) if isinstance(raw, str) else ""
        add(next((m for m in spf_rules if host and _is_or_under(host, m.match)), None))
    for raw in list(txt)[:MAX_ANSWERS]:
        add(_txt_matcher(raw, txt_rules))
    return found


# ── one company ──────────────────────────────────────────────────────────────


@dataclass
class DnsFacts:
    domain: str = ""               # "" when the domain was never seen (no answer, or NXDOMAIN): nothing is published
    email_provider: DnsDetection | None = None      # from the MX only (basis is always "MX"); never from SPF
    vendors: list[DnsDetection] = field(default_factory=list)
    competitor_hits: list[dict[str, Any]] = field(default_factory=list)     # CompetitorView-compatible
    checked_at: str = ""
    # everything this module would read was read whole: both apex lookups answered and unclipped (nothing unreadable
    # in them either), and the company's own SPF chain read to its end (no failed, withheld, rate-limited or capped
    # sub-record, no passing include: naming an unreadable host, no redirect= to a third party). Only then may a
    # reader say what is ABSENT.
    complete: bool = False
    requests: int = 0
    spf_lookups: int = 0
    spf_truncated: bool = False    # the apex TXT WAS read, and a cap stopped reading the SPF chain before its end

    def to_public(self) -> dict[str, Any]:
        """The facts as the frontend receives them: structured fields only; every sentence is the client's. The
        competitor hits are not repeated here: the engine merges them into ``lead.competitor_view``."""
        def one(d: DnsDetection) -> dict[str, str]:
            return {"vendor": d.vendor, "category": d.category, "basis": d.basis, "record_hint": d.record_hint,
                    "mapping": d.mapping, "source_url": d.source_url}
        return {"domain": self.domain, "checked_at": self.checked_at, "complete": self.complete,
                "email_provider": one(self.email_provider) if self.email_provider else None,
                "vendors": [one(d) for d in self.vendors], "spf_truncated": self.spf_truncated}


@dataclass
class DnsResult:
    facts: DnsFacts = field(default_factory=DnsFacts)
    sources: list[SourceRow] = field(default_factory=list)


_ALIVE = frozenset({"ok", "empty", "nxdomain", "servfail", "cname"})      # the resolver answered: it is working
_DEAD = frozenset({"timeout", "unavailable", "bad_shape"})                   # no usable answer (a 5xx counts too)


class RunBudget:
    """The per-run cap on lookups, shared by every :func:`dns_facts` call of one run: create one per run. It also
    stops the lane when the resolver will not answer: a 429 (asked to slow down) or a 403 (this address is blocked)
    trips it at once, and so do :data:`RUN_FAILURE_LIMIT` DIFFERENT companies in a row that got no usable answer — a
    timeout, a 5xx or an answer no one can read — with none answered in between (a black-holed resolver would
    otherwise cost every company two full timeouts for the whole run). Counted by company so that one dead domain
    (two failed lookups) or one hostile zone cannot stop the run by itself; a response too large is the zone's doing
    and counts for nothing. Once tripped no further lookup is made in this run: a hosted deployment shares one address
    for every tenant."""

    def __init__(self, max_requests: int = MAX_REQUESTS_PER_RUN) -> None:
        self.remaining = max(0, int(max_requests))
        self.tripped = False
        self.reason = ""                # throttled | blocked | unavailable ("" until tripped)
        self._failed: set[str] = set()  # the companies that failed since the last answer
        self._anonymous = 0

    def take(self) -> bool:
        if self.tripped or self.remaining <= 0:
            return False
        self.remaining -= 1
        return True

    def trip(self, reason: str = "throttled") -> None:
        self.tripped = True
        self.reason = self.reason or reason

    def note(self, outcome: str, who: str = "") -> str:
        """Feed one lookup's outcome in (``who``: the company it was for); returns the reason THIS lookup tripped the
        run, or ``""``."""
        if outcome in _ALIVE:
            self._failed.clear()
            return ""
        reason = {"http_429": "throttled", "http_403": "blocked"}.get(outcome, "")
        if not reason and (outcome in _DEAD or outcome.startswith("http_5")):
            if not who:
                self._anonymous += 1
                who = f"#{self._anonymous}"
            self._failed.add(who)
            reason = "unavailable" if len(self._failed) >= RUN_FAILURE_LIMIT else ""
        if not reason or self.tripped:
            return ""
        self.trip(reason)
        return reason


def _rank(d: DnsDetection) -> int:
    return BASES.index(d.basis)


@lru_cache(maxsize=8)
def _vouch(vendors: tuple[str, ...]) -> frozenset[str]:
    """The words of the table's vendor names, which are Phiuto's own and are never a person's."""
    return namesafe.allow_set(*vendors)


def _competitor_hits(vendors: list[DnsDetection], competitors: Any, rules: Rules,
                     fetched: dict[str, str]) -> list[dict[str, Any]]:
    """A competitor the seller named that the records show IN USE, as a ``CompetitorView`` dict: an MX host or a
    passing SPF include of the company's own record. A verification token is not one — it says only that an
    account existed at some time, and a ``CompetitorView`` can only say "present"; it stays a vendor line. Exact
    names only (the vendor's or an alias from the table): "Zoom" is not "ZoomInfo", a look-alike spelling is not
    the vendor. One hit per vendor, under the first name the seller typed for it."""
    if isinstance(competitors, str):
        competitors = [competitors]
    in_use = [d for d in vendors if d.basis != "TXT verification"]
    hits: list[dict[str, Any]] = []
    done: set[str] = set()
    done_vendors: set[str] = set()
    for raw in list(competitors or [])[:MAX_COMPETITORS]:
        if not isinstance(raw, str):
            continue
        # the seller's own text, echoed: screened all the same (a hidden character goes, a name or a contact detail withholds it)
        label = screen_text(_label(raw), _vouch(tuple(sorted(rules.names))))
        key = _norm(label)
        if len(key) < 2 or key in done:
            continue
        matches = sorted((d for d in in_use if key in rules.names_for(d.vendor)), key=_rank)
        if not matches:
            continue
        done.add(key)
        best = matches[0]
        if best.vendor in done_vendors:
            continue
        done_vendors.add(best.vendor)
        view = CompetitorView(
            competitor=label, present=True, confidence=_CONFIDENCE[best.basis], basis=_BASIS_TEXT[best.basis],
            evidence=[Evidence(url=d.source_url, quote=d.record_hint, grounded=True,
                               fetched_at=fetched.get(d.source_url, ""), source_kind="other")
                      for d in matches if d.vendor == best.vendor][:3])
        hits.append(view.model_dump())
    return hits


def _vendor_of(hit: CompetitorView, rules: Rules) -> str:
    """The table vendor a DNS hit stands for: by its evidence quote (the table's own host), else by its name."""
    for e in hit.evidence:
        for m in rules.matchers:
            if m.basis != "TXT verification" and m.match == e.quote:
                return m.vendor
    key = _norm(hit.competitor)
    return next((vendor for vendor, names in sorted(rules.names.items()) if key in names), "")


def merge_competitor_views(views: Sequence[CompetitorView], hits: Sequence[dict[str, Any]],
                           rules: Rules | None = None) -> list[CompetitorView]:
    """``views`` (the site-based competitor views) with :func:`dns_facts`' ``competitor_hits`` merged in, as a new
    list; the inputs are not changed. A hit for a vendor that already has a view — the same name, or any name the
    rule table knows for that vendor ("Office 365" and "Microsoft 365" are one) — is merged in only when its
    confidence is HIGHER than the view's: it then adds its evidence and lifts the view's confidence and basis to the
    hit's. A view has one confidence for all its evidence, so a hit that is not stronger is left out — attaching it
    would let a site script's "high" stand as the confidence of a DNS line. A hit for a vendor with no view is
    appended. Nothing is removed or lowered, one vendor never gets two views, and merging the same hits twice adds
    nothing."""
    rules = rules or load_rules()
    out = [v.model_copy(deep=True) for v in views]
    for raw in hits:
        hit = CompetitorView.model_validate(raw)
        vendor = _vendor_of(hit, rules)
        names = (rules.names_for(vendor) if vendor else frozenset()) | {_norm(hit.competitor)}
        match = next((v for v in out if _norm(v.competitor) in names), None)
        if match is None:
            out.append(hit)
            continue
        if _CONFIDENCE_RANK[hit.confidence] <= _CONFIDENCE_RANK[match.confidence]:
            continue
        have = {(e.url, e.quote) for e in match.evidence}
        match.evidence = [*match.evidence, *(e for e in hit.evidence if (e.url, e.quote) not in have)]
        match.confidence, match.basis = hit.confidence, hit.basis
    return out


async def dns_facts(api: ApiClient, domain: str, competitors: Sequence[str] = (),
                    allow: frozenset[str] = frozenset(), known: set[str] | frozenset[str] = frozenset(), *,
                    website: str = "", rules: Rules | None = None, max_requests: int = MAX_REQUESTS_PER_COMPANY,
                    run_budget: RunBudget | None = None, deadline_s: float = COMPANY_DEADLINE_S) -> DnsResult:
    """One company's mail platform, vendor stack and competitor hits from its public DNS, with a provenance row
    for every lookup (and every name withheld) and every finding. ``website`` (the company's own URL) is checked as
    well as ``domain`` (:func:`company_domain`): a company's registrable domain may already have been collapsed to a
    platform's (``sites.google.com/view/acme`` → ``google.com``). A domain the name net reads as a person's is not
    looked up at all. At most ``max_requests`` (≤ 12) lookups, fewer when ``run_budget`` runs dry or trips,
    ``deadline_s`` passes, or the resolver stops the run (429, 403, or repeated failures: :class:`RunBudget`); a
    partial answer is returned as far as it got, with ``complete`` False, and when the company's domain was never
    seen — no lookup of it answered, or it does not exist (NXDOMAIN) — the facts are empty (only the rows remain).
    Nothing the network or a record does makes it raise; a defect (a broken rule table, a wrong ``api`` object)
    does, and the facade's ``quietly`` turns that into "nothing found"."""
    rules = rules or load_rules()
    apex = company_domain(domain, website)
    # what is sent is judged, not only what is shown: a sole trader's own domain (karin-lindqvist.se) or a domain
    # carrying a word of a name the run knows is never put to the resolver — judged as a reader sees it (punycode
    # decoded, digits out), not as it goes on the wire (review DNS-C4 / DNS-PRIV-A / DNS-PRIV-R2, R3). The hosts the company
    # was GIVEN are judged too, not only the registrable domain they collapse to: ``anders.karlsson.example`` is a person's
    # own site on a family domain, and asking for ``karlsson.example`` is asking about it (final review, persondomain.py)
    if not apex or _person_domain(apex, known, allow) or any(_person_domain(h, known, allow) for h in _given_hosts(domain, website)):
        return DnsResult()
    checked_at = now_iso()
    cap = max(0, min(int(max_requests), MAX_REQUESTS_PER_COMPANY))
    stop_at = time.monotonic() + max(0.0, float(deadline_s))
    asked: list[_Answer] = []                 # every name the module meant to ask, in order: made or withheld
    unread: list[tuple[str, str]] = []        # (name, why) never asked: "cap" (company cap, deadline, run budget)
    # … or "throttled" (the run was stopped). The run's own budget also judges the resolver's health; a lone company
    # (no budget given) is its own run for that.
    health = run_budget if run_budget is not None else RunBudget(0)

    def withhold(rtype: str) -> list[str]:
        # Never sent, and named nowhere: the zone owner chose the label, so not even its text is kept (the row is
        # the fixed https://dns.google/ with no query). Review DNS-PRIV-A / DNS-PRIV-R1.
        asked.append(_Answer("", rtype, DOH_ROOT, "withheld", None, [], now_iso(), made=False))
        return []

    async def ask(name: str, rtype: str) -> list[str]:
        prepared = _prepare(name, rtype)
        if prepared is None:
            return []
        qname, rtype, url = prepared
        if qname != apex and not _fixed_name(qname, apex):
            return withhold(rtype)            # a label the zone owner chose: not one of the fixed vocabulary
        if _withheld(url, known, allow):
            return withhold(rtype)            # the name net reads a person in it (review DNS-PRIV-A)
        if health.tripped:
            unread.append((qname, "throttled"))
            return []
        if (sum(a.made for a in asked) >= cap or time.monotonic() >= stop_at
                or (run_budget is not None and not run_budget.take())):
            unread.append((qname, "cap"))
            return []
        answer = await _ask(api, qname, rtype, url)
        answer.tripped = health.note(answer.outcome, apex)   # the resolver asked us to stop, or is not answering: no more
        asked.append(answer)
        return answer.records

    async def ask_txt(name: str) -> list[str]:
        return await ask(name, "TXT")

    mx = await ask(apex, "MX")
    txt = await ask(apex, "TXT")
    walk = await _walk_spf(txt, ask_txt, root=apex, expand=lambda host: _own_zone(host, apex, rules))

    found: list[DnsDetection] = []
    found += [replace(d, source_url=doh_url(apex, "MX")) for d in detect_dns(mx, (), (), rules)]
    by_origin: dict[str, list[str]] = {}
    for host in walk.hosts:
        by_origin.setdefault(walk.origin[host], []).append(host)
    for origin, hosts in by_origin.items():
        found += [replace(d, source_url=doh_url(origin, "TXT")) for d in detect_dns((), hosts, (), rules)]
    found += [replace(d, source_url=doh_url(apex, "TXT")) for d in detect_dns((), (), txt, rules)]

    unique: list[DnsDetection] = []
    for d in found:
        if not any((u.vendor, u.basis) == (d.vendor, d.basis) for u in unique):
            unique.append(replace(d, source_url=rescrub(d.source_url, "", known, allow)[0]))
    # the mail platform: the most preferred MX the table knows, and nothing else. SPF says who may SEND as the domain,
    # not where its mail goes (a Zoho or own MX beside `include:_spf.google.com`; a null MX beside any SPF): a mail
    # platform an SPF record names stays an ordinary "sends e-mail through" vendor line. A verification token is
    # never read as the mail platform either. (Review DNSR-1.)
    email = next((d for d in unique if d.basis == "MX" and d.category == "email"), None)
    vendors = sorted(unique, key=_rank)[:MAX_VENDORS]
    made = [a for a in asked if a.made]
    fetched = {rescrub(a.url, "", known, allow)[0]: a.fetched_at for a in made}

    sources: list[SourceRow] = []
    for a in asked:
        # every name asked is the company's domain or a sub-record under it whose labels are the fixed vocabulary
        # (a withheld one is not kept at all); the second net (with the names known by now) cuts a URL that names a
        # person and blanks its query text WITH it — safe_text cannot see a lower-case host name, so the URL test is
        # what protects the query
        url, query = rescrub(a.url, f"{a.rtype} {a.name}", known, allow) if a.made else (DOH_ROOT, "")
        sources.append(SourceRow(
            kind="query", lane=LANE, engine=ENGINE, url=url, title=f"DNS {a.rtype} lookup", query=query,
            outcome=a.outcome,
            meta={"rtype": a.rtype, "status": a.status, "records": len(a.records), "spf": a.name != apex,
                  "withheld": not a.made or url != a.url, "clipped": a.clipped,
                  "throttled": a.outcome == "http_429", "unavailable_run": a.tripped in ("blocked", "unavailable")}))
    answered = {(a.name, a.rtype) for a in made if a.outcome in _ANSWERED}
    # The company's domain was SEEN when a lookup of it answered ok or empty (NODATA). NXDOMAIN says nothing at or
    # below the name exists — a typo, a dead domain, a stale register entry — so it is no check of the company either.
    seen_domain = any(a.name == apex and a.outcome in ("ok", "empty") for a in made)
    if not seen_domain:
        # every lookup failed, none was made, or the domain does not exist: nothing was checked, so no "checked"
        # facts — the rows stay
        return DnsResult(facts=DnsFacts(requests=len(made)), sources=sources)
    for d in vendors:
        sources.append(SourceRow(
            kind="hit", lane=LANE, engine=ENGINE, url=d.source_url, title=f"{d.vendor} ({d.basis})",
            snippet=d.record_hint, outcome="ok", meta={"basis": d.basis, "category": d.category, "mapping": d.mapping}))

    def whole(a: _Answer) -> bool:
        return a.made and a.outcome in _ANSWERED and not a.clipped

    chain = [a for a in asked if a.name != apex]
    apex_whole = all(any(a.name == apex and a.rtype == t and whole(a) for a in asked) for t in RTYPES)
    handed_off = walk.opaque_redirects > 0 or any(
        not _is_or_under(host, apex) and not rules.names_vendor_host(host) for host in walk.redirects)
    spf_whole = (not walk.truncated and not handed_off and not walk.unreadable and all(whole(a) for a in chain)
                 and not any(name != apex for name, _ in unread))
    facts = DnsFacts(domain=apex, email_provider=email, vendors=vendors,
                     competitor_hits=_competitor_hits(vendors, competitors, rules, fetched), checked_at=checked_at,
                     complete=apex_whole and spf_whole,
                     requests=len(made), spf_lookups=sum(1 for a in made if a.name != apex),
                     # only a cap on the SPF chain counts: an unread apex TXT leaves the walk empty, never "truncated"
                     spf_truncated=(apex, "TXT") in answered and (
                         walk.truncated or any(a.clipped for a in chain)
                         or any(name != apex and why == "cap" for name, why in unread)))
    return DnsResult(facts=facts, sources=sources)


__all__ = [
    "BASES", "COMPANY_DEADLINE_S", "DNSFACTS_HOSTS", "DOH_TIMEOUT_S", "DOH_URL", "DnsDetection", "DnsFacts",
    "DnsResult", "MAX_REQUESTS_PER_COMPANY", "MAX_REQUESTS_PER_RUN", "Matcher", "RUN_FAILURE_LIMIT", "Rules",
    "RunBudget",
    "SHARED_HOSTING_SUFFIXES", "SPF_MAX_LOOKUPS", "company_domain", "detect_dns", "dns_facts", "doh_url",
    "load_rules", "merge_competitor_views", "on_shared_host", "query_name", "rescrub", "resolve", "spf_includes",
]
