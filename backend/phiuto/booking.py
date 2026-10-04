"""Booking links — a seller's scheduling page offered to each prospect a scout found (K1; ledger Ruling 77; the
research record's §B-§C, read 2026-09-29 and unverified end to end in a browser).

A leaf: the standard library when it is imported — ``publicplane`` and ``publicview`` import it, and whatever imports
them must not load an HTTP client (``tests/test_extras_types.py``) — and ``httpx``, through ``ApiClient``, only when
the one call it makes is made. What lives here:

* **The provider table** (:data:`PROVIDERS`). Calendly is first-class: its booking page is framed and a booking in it
  is detected (its ``calendly.event_scheduled`` message, from :data:`FRAME_ORIGIN` — the origin the page checks).
  Cal.com, HubSpot Meetings and Google appointment schedules open in a new tab and nothing is detected: Cal.com's
  frame handshake is undocumented, HubSpot's event carries the prospect's own data, and Google sends none.
* **The seller's link, rebuilt** (:func:`parse_booking_link`): https, a host of the table exactly, no user, no port,
  each provider's path grammar (§C.3 — our policy: no provider publishes one), and never the seller's own query or
  fragment. A refusal is one of five codes with a fixed sentence (:data:`LINK_REFUSALS`) that repeats nothing typed.
* **What a page opens** (:func:`opens`: :func:`embed_url` or :func:`linkout_url`): our parameters only, around the
  ``ref`` — never a name or an address of the prospect's, and never ``hide_gdpr_banner`` (with the embed pair set it
  grants every consent category, §A.2). A Calendly page is framed only when Calendly can be told the site's host
  (:func:`embed_domain_of`); otherwise it opens in a new tab like the others.
* **What a page reports** (:func:`validate_report`): Calendly's two resource URIs, nothing else — no name, no address.
* **The page's token** (:func:`page_token`): derived, not drawn — HMAC-SHA256 keyed by the scout's DELETE token, the
  owner's secret, over the page's ``ref`` (K1g M1; audit BK-M1: keyed by the share token — read-only, meant to be
  forwarded — every holder of the link could open every page and report forged bookings on it). So the service keeps
  no token at all (the control plane and the workspace keep its SHA-256, :func:`token_hash`), yet the owner can be
  handed each page's address again and nobody else can; and a page minted after a revocation has a new ``ref``, so no
  revoked page ever opens again.
* **The one question asked of Calendly** (:func:`check_invitee`): ``GET https://api.calendly.com/scheduled_events/
  <uuid>/invitees/<uuid>`` with the seller's personal access token, which lives in memory for that call and is never
  stored or logged (``redact`` masks one that reaches free text) — the answer read for two fields, then dropped. What
  it proves is a booking in SOME Calendly account carrying the page's ref, and every label says no more than that
  (K1g M1.4).

Every link, ref and report is checked here and nowhere else, so the routes (``api/booking.py``) and the plane
(``publicplane``) hold nothing but what these functions let through."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlsplit

if TYPE_CHECKING:
    import httpx

    from .apiclient import ApiClient

BOOK_PAGE_PATH = "/scout/book"            # the site's booking page; its token rides in the fragment (#t=)
FRAME_ORIGIN = "https://calendly.com"     # where a framed Calendly page's messages come from (exact equality)
# The one host the verification call reaches. backend/deploy keeps no host allow-list — its firewall only drops the
# private ranges — so this client's own allow-list (calendly_client) is what holds it; D1 names the host in DEPLOY.md.
CALENDLY_API_HOST = "api.calendly.com"
MAX_LINK_CHARS = 512
MAX_REPORT_BYTES = 1024
MAX_REPORTED_INVITEES = 3                 # distinct invitees a page keeps from reports (K1g M1.3)
MAX_VERIFY = 20                           # calls to Calendly one verification makes, at most
VERIFY_AT_ONCE = 2                        # verifications talking to Calendly at once, process-wide (K1g M3)
MAX_CALENDLY_TOKEN_CHARS = 2048

STATUSES = ("issued", "opened", "reported_unverified", "verified", "verify_failed")
REPORTED = "Reported by the prospect's browser — not verified."
# what every surface says beside a page's status; a reported booking says, every time, that nobody checked it — and a
# confirmed one no more than a check proves (K1g M1.4; audit BK-M1: a booking in SOME Calendly account that carries
# this page's ref, not who booked nor through which page's frame)
STATUS_LABELS: dict[str, str] = {
    "issued": "Not opened yet.",
    "opened": "The booking page was opened.",
    "reported_unverified": REPORTED,
    "verified": "Confirmed with Calendly: a booking carrying this page's reference.",
    "verify_failed": f"{REPORTED} Calendly did not confirm it.",
}
# the five ways a pasted link is refused — fixed sentences that never repeat what was typed
LINK_REFUSALS: dict[str, str] = {
    "booking_link_scheme": "A booking link starts with https://.",
    "booking_link_host": "That is not a booking link we can use. Paste a link from Calendly, Cal.com, HubSpot "
                         "Meetings or Google Calendar.",
    "booking_link_path": "That does not look like a booking page. Copy the link from your booking tool and paste it "
                         "here.",
    "booking_link_landing": "That is your Calendly profile page. Paste the link of one event instead, like "
                            "calendly.com/your-name/30min.",
    "booking_link_length": "That booking link is too long.",
}
# every other refusal the booking routes answer (api/booking.py), in the public vocabulary beside the five above
REFUSALS: dict[str, str] = {
    **LINK_REFUSALS,
    "booking_scout_live": "Add a booking link once the scout has finished.",
    "booking_report_invalid": "That booking report could not be read.",
    "booking_verify_off": "Checking bookings with Calendly is not offered here.",
    "booking_verify_provider": "Only bookings made through a Calendly link can be checked.",
    "booking_verify_busy": "The bookings of this scout are being checked already. Try again when that check has "
                           "finished.",
    "calendly_token_invalid": "That does not look like a Calendly personal access token.",
    "calendly_token_refused": "Calendly did not accept that token.",
    "calendly_unavailable": "Calendly could not be reached. Try again in a minute.",
    "bad_body": "The request could not be read.",
    # K1f (K1 review M-4): ONE sentence for this code, whoever refuses — the booking bodies' own caps
    # (api/bodies.json_object) and Guards' 1 MB cap on every body — so the public vocabulary holds the one the site is
    # sent. Guards' words verbatim: ``api/middleware.py`` reads this one (``_BODY_TOO_LARGE``), so there is one home.
    "body_too_large": "That request is larger than Phiuto accepts (1 MB). Documents are uploaded on their own route.",
}

_REF = re.compile(r"[A-Za-z0-9_-]{16}")
LEAD_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")         # a lead id a page may be minted for (the engine's are 12 hex)
_OWNER_TOKEN = re.compile(r"[a-f0-9]{32}")           # a scout's delete token: what a page's token is keyed by
_EMBED_DOMAIN = re.compile(r"[a-z0-9.-]{1,253}(?::[0-9]{1,5})?")
_CALENDLY_TOKEN = re.compile(r"[A-Za-z0-9._-]{20,%d}" % MAX_CALENDLY_TOKEN_CHARS)
# scheme :// authority, then path, query and fragment — either of the last two alone, or both (K1 review M-1: a
# fragment with no query in front was read as "not https"); re.S so a stray newline is kept where it stands and refused
# there
_SPLIT = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?P<authority>[^/?#]*)(?P<path>[^?#]*)(?:\?[^#]*)?(?:#.*)?",
                    re.S)
# A Cal.com organisation's own subdomain (C.3): a DNS label of two characters or more that neither starts nor ends
# with "-", and none of Cal.com's own subdomains, which are no seller's organisation (K1g LOW e; audit L1-02)
_ORG_LABEL = re.compile(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]")
_CALCOM_OWN = frozenset({"api", "app", "docs", "status", "www", "console", "i", "go", "help", "blog", "cdn", "assets",
                         "auth"})
_DOTS = re.compile(r"(?:^|/)\.{1,2}(?:/|$)")         # a "." or ".." segment: a browser would rewrite the path
# Calendly's two id shapes (K1g LOW g; audit L1-06 — "[A-Za-z0-9-]{8,64}" took "Anna-Svensson-Karlsson"): an RFC 4122
# UUID as its API writes it, lowercase hex, or the sixteen uppercase letters and digits of its reference's examples and
# its older resources
_UUID = r"(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[A-Z0-9]{16})"
_EVENT_URI = re.compile(rf"https://api\.calendly\.com/scheduled_events/(?P<event>{_UUID})")
_INVITEE_URI = re.compile(rf"https://api\.calendly\.com/(?:api/v2/)?scheduled_events/(?P<event>{_UUID})"
                          rf"/invitees/(?P<invitee>{_UUID})")

# §C.3's path grammars. Calendly's first segment may not be one of its own paths — in any case; ``/<user>`` alone
# is its landing page, refused apart (:func:`parse_booking_link`).
_CALENDLY = re.compile(r"/(?:d/[A-Za-z0-9-]{3,64}/[A-Za-z0-9_-]{1,128}|(?!(?i:api|app|login|signup|integrations|"
                       r"event_types|d)(?:/|$))[A-Za-z0-9_-]{1,64}(?:/[A-Za-z0-9_-]{1,128})?)/?")
_CALCOM = re.compile(r"/(?:team/[a-z0-9_.-]{1,64}/[A-Za-z0-9_-]{1,128}|(?!(?:auth|api|settings|apps|bookings|"
                     r"event-types|availability|workflows|signup|login|embed|_next)/)[A-Za-z0-9_.+-]{1,64}/"
                     r"[A-Za-z0-9_-]{1,128})/?")
_HUBSPOT = re.compile(r"/[A-Za-z0-9._-]{1,128}(?:/[A-Za-z0-9._-]{1,128})?/?")
_GOOGLE = re.compile(r"/calendar/appointments/schedules/[A-Za-z0-9_-]{16,200}")
_GOOGLE_SHORT = re.compile(r"/[A-Za-z0-9_-]{6,64}")


@dataclass(frozen=True)
class Provider:
    """One booking tool: its code (what is stored), its name in a sentence, each allowlisted host with the path
    grammar a link on it must have, and whether its page is framed and its bookings detected."""

    name: str
    label: str
    paths: Mapping[str, re.Pattern[str]]
    org_domain: str = ""            # Cal.com: "<org>.cal.com" as well, on the grammar of "cal.com"
    embed: bool = False             # Calendly only (Ruling 77); every other provider opens in a new tab
    frame_origin: str = ""          # where an embedded page's messages come from

    def grammar(self, host: str) -> re.Pattern[str] | None:
        """The path grammar of ``host`` (lower-case), or ``None`` when it is not one of this provider's."""
        if host in self.paths:
            return self.paths[host]
        suffix = f".{self.org_domain}"
        label = host[:-len(suffix)] if self.org_domain and host.endswith(suffix) else ""
        if _ORG_LABEL.fullmatch(label) and label not in _CALCOM_OWN:
            return self.paths[self.org_domain]
        return None


PROVIDERS: dict[str, Provider] = {
    "calendly": Provider("calendly", "Calendly", {"calendly.com": _CALENDLY}, embed=True, frame_origin=FRAME_ORIGIN),
    "calcom": Provider("calcom", "Cal.com", {"cal.com": _CALCOM, "app.cal.com": _CALCOM}, org_domain="cal.com"),
    "hubspot": Provider("hubspot", "HubSpot Meetings", {"meetings.hubspot.com": _HUBSPOT,
                                                        "meetings-eu1.hubspot.com": _HUBSPOT}),
    # the long form is frameable, the short link is not (§A.4): both open in a new tab in v1
    "google": Provider("google", "Google Calendar", {"calendar.google.com": _GOOGLE,
                                                     "calendar.app.google": _GOOGLE_SHORT}),
}
# what each provider is told about the page: the ref, in the one field it hands back (§C.5); Google keeps nothing
_TRACKING: dict[str, tuple[tuple[str, str], ...]] = {
    "calendly": (("utm_source", "phiuto"), ("utm_medium", "scout")),
    "calcom": (),
    "hubspot": (("utm_source", "phiuto"),),
    "google": (),
}
_REF_FIELD = {"calendly": "utm_content", "calcom": "metadata[phiuto_ref]", "hubspot": "utm_content"}


@dataclass(frozen=True)
class BookingLink:
    """A seller's booking link as the service keeps it: the provider's code and the URL rebuilt from its parts."""

    provider: str
    url: str


class BookingLinkError(ValueError):
    """A pasted link refused: ``code`` for the site, ``sentence`` for the seller — never the link itself."""

    def __init__(self, code: str) -> None:
        self.code, self.sentence = code, LINK_REFUSALS[code]
        super().__init__(self.sentence)


def parse_booking_link(raw: str) -> BookingLink:
    """The link a seller pasted, as ``https://<host><path>`` of one provider — or :class:`BookingLinkError`.

    In order: longer than :data:`MAX_LINK_CHARS` is never read; surrounding blanks go; the scheme must be https; the
    host must be one of a provider's exactly (lower-cased — no user, no port, no trailing dot, no lookalike, which an
    exact table of ASCII names refuses without a list of tricks); the path must match that host's grammar and hold
    no "." or ".." segment; Calendly's ``/<user>`` alone is its landing page (``booking_link_landing``). The seller's
    query and fragment are dropped — ours are added when a page opens — and a trailing slash with them."""
    if len(raw) > MAX_LINK_CHARS:
        raise BookingLinkError("booking_link_length")
    parts = _SPLIT.fullmatch(raw.strip())
    if parts is None or parts["scheme"].lower() != "https":
        raise BookingLinkError("booking_link_scheme")
    host = parts["authority"].lower()
    provider = next((p for p in PROVIDERS.values() if p.grammar(host)), None)
    if provider is None:
        raise BookingLinkError("booking_link_host")
    path = parts["path"]
    grammar = provider.grammar(host)
    if grammar is None or not grammar.fullmatch(path) or _DOTS.search(path):
        raise BookingLinkError("booking_link_path")
    path = path.rstrip("/")
    if provider.name == "calendly" and path.count("/") == 1:
        raise BookingLinkError("booking_link_landing")
    return BookingLink(provider=provider.name, url=f"https://{host}{path}")


def _ref_or_error(ref: str) -> str:
    if not isinstance(ref, str) or not _REF.fullmatch(ref):
        raise ValueError("a ref is 16 URL-safe characters the service minted (mint_ref)")
    return ref


def embed_domain_of(origin: str) -> str:
    """The host a framed Calendly page is told it is shown on (``embed_domain``): the site origin's ``host[:port]``,
    lower-cased — or ``""`` when it cannot be told one (an IPv6 literal, a name that is not plain ASCII, a user, no
    origin at all), and then no page is framed (:func:`opens`). K1 review M-3: an IPv6-literal
    ``PHIUTO_CLIENT_ORIGIN`` boots, and made every framed page a 500."""
    try:
        netloc = urlsplit(origin).netloc.lower()
    except ValueError:                  # an unclosed "[": no host at all
        return ""
    return netloc if _EMBED_DOMAIN.fullmatch(netloc) else ""


def opens(link: BookingLink, *, ref: str, embed_domain: str) -> dict[str, str]:
    """What a booking page opens, under the one key the site reads it by: ``{"embed_url": …}`` — the page framed — for
    a provider that is framed, when Calendly can be told the site's host (``embed_domain``, :func:`embed_domain_of`;
    a frame that is not told it sends no booking message, §A.2); else ``{"linkout_url": …}``, a new tab — every other
    provider always, and Calendly when its host is ``""``: the page still books, it only cannot detect the booking."""
    if PROVIDERS[link.provider].embed and embed_domain:
        return {"embed_url": embed_url(link, ref=ref, embed_domain=embed_domain)}
    return {"linkout_url": linkout_url(link, ref)}


def embed_url(link: BookingLink, *, ref: str, embed_domain: str) -> str:
    """The URL a framed Calendly page loads: the link, the embed pair — ``embed_domain`` (the host the page is served
    from, which Calendly compares with what it is sent; the page sets its own exact ``location.host``) and
    ``embed_type=Inline``, both needed for its booking message (§A.2) — and the ref in ``utm_content``, which
    Calendly keeps on the invitee for :func:`check_invitee`. ``ValueError`` for a provider that is not framed, a ref
    the service did not mint, or a domain that is not a host — ``""`` included: such a page opens in a new tab
    (:func:`opens`)."""
    if not PROVIDERS[link.provider].embed:
        raise ValueError(f"{link.provider} pages are not framed: use linkout_url")
    if not _EMBED_DOMAIN.fullmatch(embed_domain):
        raise ValueError("embed_domain is a host, with a port or none")
    params = [("embed_domain", embed_domain), ("embed_type", "Inline"), *_TRACKING[link.provider],
              (_REF_FIELD[link.provider], _ref_or_error(ref))]
    return f"{link.url}?{urlencode(params)}"


def linkout_url(link: BookingLink, ref: str) -> str:
    """The URL a page opens in a new tab: the ref in the field the provider hands back (Cal.com
    ``metadata[phiuto_ref]``, HubSpot and Calendly ``utm_content``, beside their tracking pair) — Google keeps none, so
    its link is left as it is. Calendly's too when its frame cannot be told the site's host (:func:`opens`) — never the
    embed pair."""
    _ref_or_error(ref)
    field_name = _REF_FIELD.get(link.provider)
    if field_name is None:
        return link.url
    return f"{link.url}?{urlencode([*_TRACKING[link.provider], (field_name, ref)])}"


def validate_report(provider: str, ids: Any) -> dict[str, str] | None:
    """What a booking page reported, as ``{"event", "invitee"}`` — Calendly's two resource URIs in the API's own form
    (the developer docs' ``/api/v2/`` variant read as it) — or ``None``. Only Calendly reports in v1 (Ruling 77): the
    other providers are not framed, so a report for one of them is forged. ``ids`` is an object of at most
    :data:`MAX_REPORT_BYTES` as JSON, whose ``event_uri`` and ``invitee_uri`` match §C.4 and name the same event; any
    other key (``__proto__``, a name, an address) is ignored, never read."""
    if provider != "calendly" or not isinstance(ids, dict):
        return None
    try:
        size = len(json.dumps(ids, ensure_ascii=False).encode("utf-8", "surrogatepass"))
    except (TypeError, ValueError):
        return None
    event, invitee = ids.get("event_uri"), ids.get("invitee_uri")
    if size > MAX_REPORT_BYTES or not isinstance(event, str) or not isinstance(invitee, str):
        return None
    said, told = _EVENT_URI.fullmatch(event), _INVITEE_URI.fullmatch(invitee)
    if said is None or told is None or said["event"] != told["event"]:
        return None
    return {"event": f"https://{CALENDLY_API_HOST}/scheduled_events/{said['event']}",
            "invitee": _invitee_resource(told)}


def _invitee_resource(told: re.Match[str]) -> str:
    return f"https://{CALENDLY_API_HOST}/scheduled_events/{told['event']}/invitees/{told['invitee']}"


def mint_ref() -> str:
    """A page's correlation key with the provider: 96 random bits, 16 URL-safe characters. Not a secret — it travels in
    the provider's URL — and not the page's token either, which never leaves our origin."""
    return secrets.token_urlsafe(12)


def page_token(delete_token: str, ref: str) -> str:
    """A booking page's token: 32 lowercase hex characters of HMAC-SHA256(the scout's delete token, the page's ref) —
    the owner's key, never the share link's (K1g M1). See the module docstring for why it is derived; ``ValueError``
    for a delete token or a ref of the wrong shape."""
    if not isinstance(delete_token, str) or not _OWNER_TOKEN.fullmatch(delete_token):
        raise ValueError("a delete token is 32 lowercase hex characters")
    mac = hmac.new(delete_token.encode("ascii"), b"phiuto-booking-page:" + _ref_or_error(ref).encode("ascii"),
                   hashlib.sha256)
    return mac.hexdigest()[:32]


def token_hash(token: str) -> str:
    """What is kept of a page's token: its plain SHA-256, as of a share token (``control``'s rule, and why)."""
    return hashlib.sha256(token.encode()).hexdigest()


def page_path(token: str) -> str:
    """Where a page is read: the site's booking page, the token in the fragment (never sent to a server or a
    Referer)."""
    return f"{BOOK_PAGE_PATH}#t={token}"


def calendly_token_ok(value: Any) -> bool:
    """Whether ``value`` could be a Calendly personal access token — one line of token characters (a JWT), 20 to
    :data:`MAX_CALENDLY_TOKEN_CHARS` of them — before it is ever put in a header."""
    return isinstance(value, str) and _CALENDLY_TOKEN.fullmatch(value) is not None


class CalendlyRefused(Exception):
    """Calendly answered 401: it does not accept the token at all. Carries nothing of it."""


# What Calendly answers about ONE invitee this token cannot confirm — one it may not see (403), an id that is
# malformed, unknown or gone (400, 404, 410, 422): that page's "not confirmed", never the whole token's refusal (K1g
# M1.2; audit BK-M1 — one forged report's 403 stopped every real check behind it)
_NOT_THIS_INVITEE = frozenset({400, 403, 404, 410, 422})


def calendly_client(*, user_agent: str, transport: httpx.AsyncBaseTransport | None = None) -> ApiClient:
    """A client for exactly :data:`CALENDLY_API_HOST` — no redirect followed, answers size-capped, a timeout
    (``ApiClient``'s discipline). ``transport``: a test's ``MockTransport``."""
    from .apiclient import ApiClient

    return ApiClient({CALENDLY_API_HOST}, user_agent=user_agent, min_interval_s=0.1, timeout_s=10.0,
                     transport=transport)


async def check_invitee(client: ApiClient, calendly_token: str, invitee_uri: str, ref: str) -> bool:
    """Whether Calendly's invitee at ``invitee_uri`` is an active booking carrying the page's ref ``ref``: its
    ``tracking.utm_content`` is that ref, compared in constant time, and its ``status`` is ``active`` (research record
    §B.4; K1 review M-5 — Calendly keeps the ref on a cancelled booking, which is no "Confirmed with Calendly: a
    booking carrying this page's reference."). ``False`` for another ref, none, a booking cancelled since, and for
    what Calendly answers about THIS invitee alone — one the token may not see, a malformed, unknown or gone id
    (:data:`_NOT_THIS_INVITEE`). :class:`CalendlyRefused` for a 401, the token itself refused; ``ApiUnavailable`` for
    anything else (a redirect — never followed —, a 429, a 5xx, a network failure), which decides nothing. The
    address asked is rebuilt from the URI's two ids, so it is always the API's own resource on its own host; the
    answer — the prospect's name and address among it — is read for those two fields and dropped."""
    from .apiclient import ApiUnavailable, expected_shape

    told = _INVITEE_URI.fullmatch(invitee_uri)
    if told is None:
        raise ValueError("not a Calendly invitee URI")
    try:
        answer = await client.get_json(_invitee_resource(told), headers={"Authorization": f"Bearer {calendly_token}"})
    except ApiUnavailable as exc:
        if exc.status == 401:
            raise CalendlyRefused() from None
        if exc.status in _NOT_THIS_INVITEE:
            return False
        raise
    with expected_shape("calendly"):
        resource = answer["resource"]
        active = resource.get("status") == "active"
        seen = resource.get("tracking") or {}
        kept = seen.get("utm_content") if isinstance(seen, dict) else None
    ours = isinstance(kept, str) and hmac.compare_digest(kept.encode("utf-8", "replace"), ref.encode("ascii"))
    return ours and active
