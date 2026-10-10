"""Secret redaction — the last line, not the first.

The client's OpenAI key is never stored (``docs/adr/0011``): it arrives in a request header, lives
in memory for one run and is gone. This module exists for the paths nobody designed: a provider
error message that echoes part of a credential, an exception ``repr`` that includes a header, a
``Settings`` object that ends up in a log line. Everything that is persisted or logged as free
text — ``runs.error``, ledger messages, HTTP error details derived from a provider error — passes
through :func:`scrub` first.

The Bearer and header patterns are deliberately broad: whatever follows ``Bearer`` or
``X-OpenAI-Key`` is a credential by position. The bare ``sk-`` pattern cannot be that broad,
because this function also guards the ledger, and a ledger that mangles a company's name or
domain is a different kind of wrong.
"""

from __future__ import annotations

import logging
import re

# OpenAI-style secrets (sk-…, sk-proj-…, sk-svcacct-…) and anything carried as a Bearer token.
# The ledger and the run record pass through here too, so the pattern must NOT eat ordinary text:
# without the left boundary "risk-management policy" and "desk-solutions.example" were redacted, and
# a company slug such as "sk-byggentreprenad-i-norrland" is long enough to look like a key. A real
# key is 40+ characters of base62; twenty characters with at least one digit or capital is a floor
# no real key misses and no Swedish company name reaches.
_KEY = re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-]{20,}")
_BEARER = re.compile(r"(?i)(bearer(?:\s|%20)+)[A-Za-z0-9._~+/\-]{8,}=*")
_HEADER = re.compile(r"(?i)((?:x-openai-key|calendly_token|x-treg-token|treg_token|typesafe_api_key|brave_api_key|"
                     r"reddit_client_secret|client_secret|access_token|refresh_token|x-subscription-token|ocp-apim-subscription-key|api[_-]?key)['\"]?\s*[:=]\s*['\"]?)"
                     r"[^\s'\",}]+")
# a credential carried by position in a header the vendors of 2026-10 use (Basic, Token, a Bearer written after
# "authorization:" with other punctuation) and a cookie header, whose whole value is a session (review int-02)
_AUTH = re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?(?:basic|token|bearer|digest)\s+)[A-Za-z0-9._~+/=\-]{6,}")
# a password in a URL's userinfo ("http://user:pass@proxy:8080", a PHIUTO_PROXIES entry echoed in a client error) and a
# secret carried as a query or form value ("?token=…", "password=…"): eight characters is a floor no real one misses
_USERINFO = re.compile(r"(://[^/\s:@]{1,128}:)[^@\s/]{1,256}(?=@)")
_QUERY_SECRET = re.compile(r"(?i)\b((?:password|passwd|secret|token)=)[^&\s\"']{8,}")
_COOKIE = re.compile(r"(?i)((?:set-)?cookie['\"]?\s*:\s*)[^\r\n]{4,}")
# A JWT — what a Calendly personal access token is (booking.py's verification call, K1): two base64url JSON objects
# ("eyJ" is '{"') and a signature, dot-separated. Kept in memory for one call only; this is the net if one ever meets
# free text. No company name or domain has that shape.
_JWT = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
REDACTED = "sk-…redacted"
# A Swedish personal identity number — personnummer, or the samordningsnummer a person without one is given (the day
# plus 60) — written [CC]YYMMDD[-+]NNNC, C a Luhn check digit over the ten. A sole trader's number IS their personnummer
# and their site prints it as the business's; a search can bring such a page into a run, and a quote from it would sit
# in the stored result, the ledger, a log (Q1 item 17). A company's organisationsnummer has a third digit of 2 or more
# — a "month" nobody is born in — so the month test alone keeps every one of those as it is.
_PERSONNUMMER = re.compile(r"(?<![0-9])(?:(?:18|19|20)[0-9]{2}|[0-9]{2})(0[1-9]|1[0-2])([0-9]{2})[-+\u2013\u00a0 ]?"
                           r"[0-9]{4}(?![0-9])")
# A number the page labels as a phone is one (review M-8): the ten digits of a Swedish mobile number written without
# spaces ("0701123457") pass the month, day and Luhn tests about once in eighty. An UNLABELLED one is still masked, the
# safe side and an accepted residual: a stored company route or a URL's ten-digit id can read "[personnummer]". A
# number is never let through for starting "07" alone: that is also the personnummer of everyone born in 1907 or 2007.
_PHONE_LABEL = re.compile(r"\b(?:mobil(?:tel(?:efon)?)?|mob|tel(?:efon|ephone)?|phone|fax)[.:]?\s*$", re.I)
PERSONNUMMER_MASK = "[personnummer]"


def _luhn_ok(ten: str) -> bool:
    total = 0
    for i, c in enumerate(ten):
        n = int(c) * (2 if i % 2 == 0 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _a_person(m: re.Match[str]) -> bool:
    if _PHONE_LABEL.search(m.string, max(0, m.start() - 16), m.start()):     # the label just before the number
        return False
    day = int(m.group(2))
    digits = re.sub(r"[^0-9]", "", m.group(0))[-10:]
    return (1 <= day <= 31 or 61 <= day <= 91) and _luhn_ok(digits)


def mask_personnummer(text: str) -> str:
    """``text`` with every valid Swedish personal identity number replaced by :data:`PERSONNUMMER_MASK`."""
    return _PERSONNUMMER.sub(lambda m: PERSONNUMMER_MASK if _a_person(m) else m.group(0), text)


def find_personnummer(text: str) -> list[str]:
    """Every valid Swedish personal identity number in ``text``, as written — what :func:`mask_personnummer` masks — for a
    caller that weighs where each one stands (``publicview``: a timestamp in an address)."""
    return [m.group(0) for m in _PERSONNUMMER.finditer(text) if _a_person(m)]


def without_personnummer(value: object) -> object:
    """``value`` — a result or a model as JSON stores it — with :func:`mask_personnummer` applied to every string in it,
    at any depth: the quote path, where a page's words are kept (Q1 item 17). A new structure; nothing given is changed."""
    if isinstance(value, str):
        return mask_personnummer(value)
    if isinstance(value, dict):
        return {key: without_personnummer(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_personnummer(item) for item in value]
    return value


def scrub(text: object) -> str:
    """Return ``text`` with anything key-shaped replaced, and every personal identity number masked. Never raises;
    ``None`` becomes ``""``."""
    if text is None:
        return ""
    out = text if isinstance(text, str) else str(text)
    out = _KEY.sub(lambda m: REDACTED if any(c.isdigit() or c.isupper() for c in m.group(0)) else m.group(0), out)
    out = _BEARER.sub(lambda m: m.group(1) + "…redacted", _JWT.sub("…redacted", out))
    out = _COOKIE.sub(lambda m: m.group(1) + "…redacted", _AUTH.sub(lambda m: m.group(1) + "…redacted", out))
    out = _QUERY_SECRET.sub(lambda m: m.group(1) + "…redacted", _USERINFO.sub(lambda m: m.group(1) + "…redacted", out))
    return mask_personnummer(_HEADER.sub(lambda m: m.group(1) + "…redacted", out))


def looks_like_key(value: str) -> bool:
    """A cheap shape check for the key header — enough to refuse obvious junk before any network call."""
    value = value.strip()
    return 20 <= len(value) <= 400 and value.startswith("sk-") and not any(c.isspace() for c in value)


def _scrub_args(args: object) -> object:
    """The string arguments, scrubbed; everything else is handed back as it is — a number, a Path or
    an object is not key-shaped, and formatting it is the formatter's business."""
    if isinstance(args, dict):          # logging's single-mapping form: "%(who)s"
        return {key: scrub(value) if isinstance(value, str) else value for key, value in args.items()}
    if isinstance(args, tuple):
        return tuple(scrub(value) if isinstance(value, str) else value for value in args)
    return args


def _scrub_record(record: logging.LogRecord) -> logging.LogRecord:
    try:
        message = record.getMessage()
    except Exception:  # a malformed record must not take logging down with it
        return record
    safe = scrub(message)
    structured = False
    if record.args:
        # Scrubbed in place, template and arguments kept apart: a handler may consume ``record.args``
        # itself rather than the finished message — uvicorn's AccessFormatter unpacks five values out
        # of it — and a record whose args were blanked makes that handler raise instead of logging.
        record.msg = scrub(record.msg) if isinstance(record.msg, str) else record.msg
        record.args = _scrub_args(record.args)
        try:
            # …but only while scrubbing the parts is as thorough as scrubbing the whole: a credential
            # that straddles the template and an argument ("Bearer %s") survives the first and not the
            # second, and then the safe, structure-less form wins. Secrets before formatters.
            structured = record.getMessage() == safe
        except Exception:
            structured = False
    if not structured:
        record.msg, record.args = safe, ()
    if record.exc_info and record.exc_info[1] is not None:
        # the traceback text is rendered later by the formatter; pre-render it scrubbed
        record.exc_text = scrub(logging.Formatter().formatException(record.exc_info))
        record.exc_info = None
    return record


def install_log_scrubbing() -> None:
    """Idempotent. Wraps the process-wide *record factory*, not a logger filter: a filter on the
    ``phiuto`` logger would not see records from ``phiuto.engine`` (logger filters do not
    propagate), and a handler filter depends on how the host configured logging. Every record —
    ours, the OpenAI SDK's, httpx's, uvicorn's — is scrubbed at creation, whatever handles it."""
    current = logging.getLogRecordFactory()
    if getattr(current, "_phiuto_scrubbing", False):
        return

    def factory(*args: object, **kwargs: object) -> logging.LogRecord:
        return _scrub_record(current(*args, **kwargs))  # type: ignore[arg-type]

    factory._phiuto_scrubbing = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)
