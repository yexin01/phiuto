"""URL and host identity — the one home of "which page, which host, which site is this?".

Stdlib only and no import from the rest of the package, so anything may import it (a leaf: it can never be part of a
cycle). Seven functions, each of which used to be written two to four times in different modules with slightly
different edges:

* :func:`normalise_url` — a URL as the gateway fetches it (moved from ``gateway``);
* :func:`hostname` — the host a fetch of a URL would connect to, however the URL is dressed (userinfo, port, query,
  brackets, a bare host with no scheme). Parsed, never sliced: ``https://x.example?d=.acme.example`` is ``x.example``,
  and ``https://good.example@evil.example/`` is ``evil.example``;
* :func:`host_key` — the host two places are COMPARED by: ASCII (punycode), lower case, no port, no ``www.``;
* :func:`registrable_domain` — a cheap eTLD+1 for grouping sources by independence and deduplicating companies
  (moved from ``models``; it used to slice the string, and read the ``?d=`` case above as ``acme.example``);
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
import unicodedata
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
})
_TWO_LETTER_SECOND_LEVEL = frozenset({"uk", "au", "nz", "za", "in", "jp", "br", "cn", "tr"})
_HAS_SCHEME = re.compile(r"^[a-z][a-z0-9+.\-]*://")


def normalise_url(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    path = parsed.path or "/"
    return parsed._replace(fragment="", path=path, netloc=parsed.netloc.lower()).geturl()


def hostname(url_or_host: str) -> str:
    """The host a fetch of ``url_or_host`` would connect to: lower case, no trailing dot, ``""`` when there is none
    (or the string is not a URL at all). A bare host (no ``://``) reads as a host."""
    text = (url_or_host or "").strip()
    try:
        host = urlsplit(text if "://" in text else "//" + text).hostname or ""
    except ValueError:
        return ""
    return host.rstrip(".")


def ascii_host(host: str) -> str:
    """Lower-case and, for an internationalised name, in its ASCII (punycode) form — so 'évil.example' in a model's
    answer and the same host in a URL compare equal, and neither hides from a lint."""
    host = unicodedata.normalize("NFKC", host).replace("。", ".").casefold().strip(".")
    if host.isascii():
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
    return host.rstrip(".").removeprefix("www.")


def registrable_domain(host_or_url: str) -> str:
    """A cheap eTLD+1: good enough to group sources by independence and to dedupe companies, and — through
    ``gateway.check_url_shape`` and the same-site tests — part of the deny list and of what counts as one site. Not a
    public-suffix implementation: the two-label suffixes above are known, the rest fall back to the last two labels.
    An IP literal or a single-label host is its own answer."""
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


def page_key(url: str) -> str:
    """One page, however it is spelled: scheme, host case, ``www.``, a fragment and a trailing slash do not make a
    different page; a query does (it is a different request)."""
    parsed = urlparse(normalise_url(url))
    return parsed.netloc.removeprefix("www.") + parsed.path.rstrip("/") + (f"?{parsed.query}" if parsed.query else "")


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
