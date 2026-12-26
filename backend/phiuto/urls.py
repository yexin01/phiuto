"""URL and host identity — the one home of "which page, which host, which site is this?".

Stdlib only and no import from the rest of the package, so anything may import it (a leaf: it can never be part of a
cycle). Each of these used to be written two to four times in different modules with slightly different edges:

* :func:`normalise_url` — a URL as the gateway fetches it (moved from ``gateway``);
* :func:`hostname` — the host a fetch of a URL would connect to, however the URL is dressed (userinfo, port, query,
  brackets, a bare host with no scheme). Parsed, never sliced: ``https://x.example?d=.acme.example`` is ``x.example``,
  and ``https://good.example@evil.example/`` is ``evil.example``;
* :func:`host_key` — the host two places are COMPARED by: ASCII (punycode), lower case, no port, no ``www.``;
* :func:`registrable_domain` — a cheap eTLD+1, what the deny list and "one registered name" are read from
  (moved from ``models``; it used to slice the string, and read the ``?d=`` case above as ``acme.example``);
* :func:`isolated_site` / :func:`on_company_site` — the same, except that a customer of a hosting platform is its
  own: what one company is known by, and whether an address is its;
* :func:`page_key` — one page however it is spelled: scheme, host case, ``www.``, a fragment and a trailing slash do
  not make a different page, a query does;
* :func:`same_site` / :func:`is_or_under` — two URLs on one registrable domain, and ``js.hs.com`` under ``hs.com``
  where ``evil-hs.com`` and ``hs.com.evil.example`` are not.

The sanitisers (``strategy._safe_url``, ``llm._strip_tracking``, ``namesafe.safe_url``) stay where they are: they
decide what may be *shown*, not what a URL *is*.
"""

from __future__ import annotations

import ipaddress
import re
import stringprep
import unicodedata
from pathlib import Path
from urllib.parse import urlparse, urlsplit

# Public suffixes of two labels, under which companies register their names. Without them "evil.co.in" and
# "acme.co.in" are one site ("co.in"), and every same-site test and the deny list read them as one. Not the Public
# Suffix List (a data file nobody here updates, or a dependency): the commercial, academic and government second
# levels of the countries a scout meets. For the ccTLDs that register under second levels, any two-letter second
# level is a suffix too ("ab.uk" like "co.uk") — which splits a site registered directly as two letters under one of
# them ("shop.hp.in" is its own site): the safe side of the two ways to be wrong here.
_TWO_LABEL_SUFFIXES = frozenset({
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk", "nhs.uk", "sch.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au", "asn.au", "id.au",
    "co.nz", "org.nz", "net.nz", "ac.nz", "govt.nz", "school.nz",
    "co.za", "org.za", "gov.za", "ac.za", "net.za", "web.za",
    "co.in", "net.in", "org.in", "gov.in", "ac.in", "edu.in", "firm.in", "gen.in", "ind.in", "res.in",
    "co.jp", "ne.jp", "or.jp", "ac.jp", "go.jp", "ad.jp", "ed.jp", "gr.jp", "lg.jp",
    "com.br", "net.br", "org.br", "gov.br", "edu.br",
    "com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn", "ac.cn",
    "com.tr", "net.tr", "org.tr", "gov.tr", "edu.tr", "gen.tr", "biz.tr", "web.tr",
    "com.mx", "com.ar", "com.sg", "com.hk", "com.tw", "co.kr", "co.il", "co.th", "com.my", "com.ph", "com.pk",
    "com.ng", "com.eg", "com.sa", "com.ua", "com.pl", "com.es", "com.pt",
    # the EU and EEA countries a scout can be pointed at (``geo.ISO``), checked against the list's ICANN section. Not
    # every zone of a registry: "asso.fr", "pp.se" or "gv.at" are refused elsewhere (``dnsfacts``) and stay out, and so
    # does "gouv.fr", which the French register screens out as one site of the state's
    "com.gr", "net.gr", "org.gr", "edu.gr", "gov.gr", "com.cy", "net.cy", "org.cy", "ac.cy", "gov.cy", "ltd.cy",
    "biz.cy", "com.mt", "net.mt", "org.mt", "edu.mt", "com.ro", "org.ro", "firm.ro", "store.ro", "info.ro", "nom.ro",
    "nt.ro", "tm.ro", "com.hr", "co.hu", "org.hu", "info.hu", "priv.hu", "shop.hu", "tm.hu", "co.at", "or.at",
    "ac.at", "com.lv", "net.lv", "org.lv", "edu.lv", "gov.lv", "com.ee", "org.ee", "edu.ee", "gov.ee", "med.ee",
    "pri.ee", "fie.ee", "net.pl", "org.pl", "biz.pl", "edu.pl", "gov.pl", "org.es", "nom.es", "edu.es", "gob.es",
    "net.pt", "org.pt", "edu.pt", "gov.pt", "com.fr", "org.se", "org.sk", "ac.be", "gov.cz", "gov.ie",
    "gov.lt",
    # Poland's functional and regional zones (dns.pl, as the list's ICANN section has them): a firm registers under
    # "waw.pl" or "sklep.pl" as under "com.pl". Those the list keeps as private are in data/tenant_platforms.txt
    *(f"{zone}.pl" for zone in (
        "agro aid atm auto gmina gsm info mail media miasta mil nieruchomosci nom pc powiat priv realestate rel sex "
        "shop sklep sos szkola targi tm tourism travel turystyka "
        "augustow babia-gora bedzin beskidy bialowieza bialystok bielawa bieszczady boleslawiec bydgoszcz bytom "
        "cieszyn czeladz czest dlugoleka elblag elk glogow gniezno gorlice grajewo ilawa jaworzno jelenia-gora jgora "
        "kalisz karpacz kartuzy kaszuby katowice kazimierz-dolny kepno ketrzyn klodzko kobierzyce kolobrzeg konin "
        "konskowola kutno lapy lebork legnica lezajsk limanowa lomza lowicz lubin lukow malbork malopolska mazowsze "
        "mazury mielec mielno mragowo naklo nowaruda nysa olawa olecko olkusz olsztyn opoczno opole ostroda ostroleka "
        "ostrowiec ostrowwlkp pila pisz podhale podlasie polkowice pomorskie pomorze prochowice pruszkow przeworsk "
        "pulawy radom rawa-maz rybnik rzeszow sanok sejny skoczow slask slupsk sosnowiec stalowa-wola starachowice "
        "stargard suwalki swidnica swiebodzin swinoujscie szczecin szczytno tarnobrzeg tgory turek tychy ustka "
        "walbrzych warmia warszawa waw wegrow wielun wlocl wloclawek wodzislaw wolomin wroclaw zachpomor zagan zarow "
        "zgora zgorzelec").split()),
})
_TWO_LETTER_SECOND_LEVEL = frozenset({"uk", "au", "nz", "za", "in", "jp", "br", "cn", "tr"})
_HAS_SCHEME = re.compile(r"^[a-z][a-z0-9+.\-]*://")


def normalise_url(raw: str) -> str:
    """The address a fetch of ``raw`` would use, or ``""`` for what is no address. Never raises: it is handed the text of
    registers, search providers, models and pages."""
    raw = raw.strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
        parsed.port                     # "acme.se:abc", a port past 65535: urlparse leaves that to whoever asks
    except ValueError:                  # "[company website]", "www.acme.se]": a bracket that holds no IP address
        return ""
    netloc = parsed.netloc.lower()
    if not netloc or any(c.isspace() for c in netloc):
        return ""
    return parsed._replace(fragment="", path=parsed.path or "/", netloc=netloc).geturl()


def hostname(url_or_host: str) -> str:
    """The host a fetch of ``url_or_host`` would connect to: lower case, no trailing dot, ``""`` when there is none
    (or the string is not a URL at all). A bare host (no ``://``) reads as a host."""
    text = (url_or_host or "").strip()
    try:
        host = urlsplit(text if "://" in text else "//" + text).hostname or ""
    except ValueError:
        return ""
    return host.rstrip(".")


_LABEL_MAX = 63          # a DNS label's longest (RFC 1035)


def ascii_host(host: str) -> str:
    """Lower-case and, for an internationalised name, in its ASCII (punycode) form — so 'évil.example' in a model's
    answer and the same host in a URL compare equal, and neither hides from a lint."""
    host = unicodedata.normalize("NFKC", host).replace("。", ".").casefold().strip(".")
    if host.isascii():
        return host
    if any(len(label) > _LABEL_MAX for label in host.split(".")):
        # no punycode of a label this long fits a DNS label (it is longer than the label it came from, plus "xn--"), so
        # the codec could only refuse it — after work that grows with the square of the label (2,000 CJK characters:
        # 0.2 to 0.8 s of the event loop, on a form that is read before any rate limit is charged)
        return host
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


def host_key(url_or_host: str) -> str:
    """The host two places are compared by: ASCII, lower-case, no port, no ``www.``. ``""`` for a document
    (``upload://…``) and for anything with no host."""
    text = (url_or_host or "").strip()
    if text.startswith("upload://"):
        return ""
    return ascii_host(hostname(text)).removeprefix("www.")


def _read_label(label: str) -> str:
    """One ``xn--`` label as it is written in its own script, or as it stands. Only a label that writes back to exactly
    the same punycode is read, so no two names become one: "ß", a compatibility form or a symbol stays as it was."""
    if not label.startswith("xn--") or len(label) > _LABEL_MAX:
        return label
    try:
        text = label[4:].encode("ascii").decode("punycode")
    except (ValueError, IndexError, OverflowError):
        return label
    plain = (not text.isascii() and text == unicodedata.normalize("NFKC", text).lower()
             and all(c == "-" or unicodedata.category(c)[0] in "LMN" for c in text))
    return text if plain and ascii_host(text) == label else label


def _in_unicode(host: str) -> str:
    """``host`` with its punycode labels read: "xn--kerihuset-42a.se" and "åkerihuset.se" are one company, written the
    second way, which is what the stored keys and a seller's lists hold."""
    return ".".join(map(_read_label, host.split("."))) if "xn--" in host else host


def _host(host_or_url: str) -> str:
    """The HOST of a URL, a bare host or an e-mail address — read by ``urlsplit``, so a query or a fragment that holds
    an "@" (``https://company.se?x=@third.example``) or credentials (``user:pw@company.se``) never stands in for it."""
    raw = host_or_url.strip().lower()
    if not _HAS_SCHEME.match(raw):
        raw = "//" + raw                    # a bare host, a host and a path, or an e-mail address
    try:
        host = urlsplit(raw).hostname or ""
    except ValueError:                      # an address urlsplit cannot read ("[" never closed): the part before any
        rest = re.split(r"[/?#]", raw.split("//", 1)[-1])[0]    # path, query or fragment, after any credentials
        host = rest.rpartition("@")[2].split(":")[0]
    return _in_unicode(_as_resolved(host).rstrip(".").removeprefix("www."))


def _as_resolved(host: str) -> str:
    """``host`` with what every IDNA resolver maps before it looks a name up: the code points it deletes (RFC 3454 table
    B.1 — a soft hyphen, a zero-width space), compatibility forms (full-width ``ｌｉｎｋｅｄｉｎ``) and the ideographic
    full stops — so "linkedin。com", which the fetch reaches as linkedin.com, is not another site to the deny list.
    Unlike :func:`ascii_host`, no punycode and no case-folding: an internationalised name stays in its own script (it is
    shown, and kept as a key), and the IDNA 2003/2008 deviations — ß, ς and the two zero-width joiners, two different names
    under the two standards — are left for the modules that refuse them (dnsfacts, timeline; the gateway's own check
    reads them as the resolver does). No punycode also means no codec work on a label a stranger made long."""
    if host.isascii():
        return host
    host = "".join(c for c in host if c in "\u200c\u200d" or not stringprep.in_table_b1(c))
    return unicodedata.normalize("NFKC", host).replace("。", ".").lower()


def registrable_domain(host_or_url: str) -> str:
    """A cheap eTLD+1: good enough to group sources by independence and to dedupe companies, and — through
    ``gateway.check_url_shape`` and the same-site tests — part of the deny list and of what counts as one site. Not a
    public-suffix implementation: the two-label suffixes above are known, the rest fall back to the last two labels.
    An IP literal or a single-label host is its own answer. A punycode name is answered in its own script
    (:func:`_in_unicode`)."""
    host = _host(host_or_url)
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    labels = [p for p in host.split(".") if p]
    if len(labels) <= 2:
        return ".".join(labels)
    if ".".join(labels[-2:]) in _TWO_LABEL_SUFFIXES or (labels[-1] in _TWO_LETTER_SECOND_LEVEL
                                                         and len(labels[-2]) == 2):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


# Platforms that give every customer a name under ONE registered one: "attacker.herokuapp.com" and "victim.herokuapp.com"
# are two sites that share nothing but a landlord. The Public Suffix List's PRIVATE section (a data file with its source,
# version and the way to regenerate it in its header), because a hand-kept list of the platforms a scout meets stayed
# incomplete through two reviews (amplifyapp.com, up.railway.app, *.run.app, s3.amazonaws.com, web.core.windows.net ...
# each one site). An internationalised rule is kept in both spellings: Chromium hands the route guard punycode.
TENANT_PLATFORMS_PATH = Path(__file__).parent / "data" / "tenant_platforms.txt"


def _load_platforms(path: Path) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    """The rules of ``path`` by kind, in the list's own semantics: a suffix ("vercel.app"), the parent of a wildcard
    ("*.run.app": every name directly under run.app is a suffix) and an exception to one ("!name")."""
    plain: set[str] = set()
    wildcard: set[str] = set()
    exception: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        rule = line.split()[0] if line.strip() else "//"
        if rule.startswith("//"):
            continue
        kind = wildcard if rule.startswith("*.") else exception if rule.startswith("!") else plain
        name = rule.removeprefix("*.").removeprefix("!").lower()
        kind.update({name, ascii_host(name)})
    return frozenset(plain), frozenset(wildcard), frozenset(exception)


_PLATFORMS, _PLATFORM_WILDCARDS, _PLATFORM_EXCEPTIONS = _load_platforms(TENANT_PLATFORMS_PATH)


def _platform_suffix(labels: list[str]) -> int:
    """How many of ``labels`` (a host's, in order) are the platform's suffix under the longest matching rule — an
    exception, when one matches, prevails — or 0 when no platform's rule matches."""
    longest = 0
    for i in range(len(labels)):
        name = ".".join(labels[i:])
        if name in _PLATFORM_EXCEPTIONS:
            return len(labels) - i - 1                   # "!www.ck": www.ck is a name, ck its suffix
        if not longest and (name in _PLATFORMS or ".".join(labels[i + 1:]) in _PLATFORM_WILDCARDS):
            longest = len(labels) - i
    return longest


def isolated_site(host_or_url: str) -> str:
    """:func:`registrable_domain`, except that on a multi-tenant hosting platform the TENANT's label stays part of it: two
    customers of one platform are two sites, and the platform's own host (``vercel.app``) is itself. For what must not
    treat them as one — the browser tier's route guard, where a hostile page on one tenant was "its own site" to every
    other and could send a state-changing request to any of them from Phiuto's address; the gateway's politeness
    slots, where one slot a second for all of a platform would queue its customers behind one another; and discovery,
    where it is what a company is keyed on (``Company.domain``): read as ``wixsite.com``, a small firm was replaced by
    the platform's own front page, and two firms under ``co.at`` were one. Not a replacement for
    :func:`registrable_domain`, which the deny list and the register filters read the platform's own name from."""
    labels = [label for label in _host(host_or_url).split(".") if label]
    suffix = _platform_suffix(labels)
    if suffix:
        return ".".join(labels[-(suffix + 1):])
    return registrable_domain(host_or_url)


def on_company_site(url_or_host: str, domain: str) -> bool:
    """Is this address on the company's own site? ``domain`` is ``Company.domain``: a registrable domain, or one
    customer's name on a hosting platform. For the first every host under it is theirs, as before; for the second only
    their own name is, never a neighbour's."""
    if not domain:
        return False
    domain = _in_unicode(domain)            # a key stored in its punycode spelling names the same site
    if isolated_site(domain) != registrable_domain(domain):
        return isolated_site(url_or_host) == domain
    return registrable_domain(url_or_host) == domain


# Where a company states who it legally is: an imprint or a privacy notice names the data controller, a terms page the
# contracting party. Not what it does.
_LEGAL_PAGE = re.compile(r"impressum|imprint|legal|privacy|integritet|personuppgift|personvern|privatliv|tietosuoja|"
                         r"gdpr|villkor|terms|juridisk|cookie", re.I)


def is_legal_page(url: str, label: str = "") -> bool:
    """Whether a link's path, or the text it is written under, says that it leads to a legal notice."""
    return bool(_LEGAL_PAGE.search(f"{urlparse(url).path} {label}"))


def page_key(url: str) -> str:
    """One page, however it is spelled: scheme, host case, ``www.``, a fragment and a trailing slash do not make a
    different page; a query does (it is a different request)."""
    parsed = urlparse(normalise_url(url))
    return parsed.netloc.removeprefix("www.") + parsed.path.rstrip("/") + (f"?{parsed.query}" if parsed.query else "")


def seller_key(website: str) -> str:
    """What a seller's approved Product Model and playbook are found again by: the whole address, path included
    (:func:`page_key`). Not :func:`isolated_site`: two sellers on one path-hosted platform (``sites.google.com/view/…``,
    ``linktr.ee/…``), or on a platform no table lists, would share an approval. A fresh read is the cheap mistake."""
    return page_key(website)


def is_or_under(host: str, domain: str) -> bool:
    """``js.hs-scripts.com`` is under ``hs-scripts.com``; ``evil-hs-scripts.com`` and ``hs-scripts.com.evil.example``
    are not. False when either is empty."""
    return bool(host and domain) and (host == domain or host.endswith("." + domain))


def same_site(a: str, b: str) -> bool:
    """Whether two URLs (or hosts) are on one registrable domain. False when either has no host."""
    if not (hostname(a) and hostname(b)):        # an address that cannot be read has no site (the fallback in ``_host`` would give
        return False                             # two identical unreadable strings the same one)
    left = registrable_domain(a)
    return bool(left) and left == registrable_domain(b)
