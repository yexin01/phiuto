"""Booking links, the leaf (K1; ledger Ruling 77; research record §B.6 §3, §C.3-C.5): the seller's link parsed and
rebuilt from its parts, the provider table, the URLs a booking page opens, the reported ids, the page tokens, and the
one call that asks Calendly whether a reported booking is real — through ``ApiClient`` on a ``MockTransport``.

No network, no real token: a Calendly personal access token is a JWT, built here at runtime from harmless parts."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import re
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from phiuto import booking, redact
from phiuto.apiclient import ApiUnavailable
from phiuto.booking import BookingLink, BookingLinkError, parse_booking_link

BACKSLASH, NEWLINE, TAB, NUL = chr(92), chr(10), chr(9), chr(0)
CYRILLIC_U = chr(0x0443)                     # looks like "y"
EVENT = "3f1c9a2e-5b7d-4c11-9e2a-6d8f0b4a7c21"
INVITEE = "9b0e7d64-2c3a-4f5e-8a1b-0c9d8e7f6a5b"
EVENT_URI = f"https://api.calendly.com/scheduled_events/{EVENT}"
INVITEE_URI = f"https://api.calendly.com/scheduled_events/{EVENT}/invitees/{INVITEE}"
SHARE = "0123456789abcdef" * 2
OWNER = "fedcba9876543210" * 2          # a scout's delete token: the owner's secret, which page tokens are keyed by
REF = "AbCdEfGh_-123456"


def calendly_token() -> str:
    """JWT-shaped, built at runtime: never a literal the commit guard could mistake for a credential."""
    head = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps({"sub": "placeholder", "n": 7}).encode()).decode().rstrip("=")
    return f"{head}.{body}.{'s1gnature' * 5}"


# ── the seller's link: accepted, and rebuilt from its parts ──────────────────


@pytest.mark.parametrize(("raw", "provider", "url"), [
    ("https://calendly.com/anna/30min", "calendly", "https://calendly.com/anna/30min"),
    ("  https://Calendly.COM/anna/30min/  ", "calendly", "https://calendly.com/anna/30min"),
    ("HTTPS://calendly.com/anna/30min", "calendly", "https://calendly.com/anna/30min"),
    ("https://calendly.com/d/abcd-brv8/15-minute-meeting", "calendly",
     "https://calendly.com/d/abcd-brv8/15-minute-meeting"),
    # the seller's own query and fragment are dropped: ours are added when a page is opened
    ("https://calendly.com/anna/30min?embed_domain=evil.tld&embed_type=Inline&hide_gdpr_banner=1#frag", "calendly",
     "https://calendly.com/anna/30min"),
    ("https://calendly.com/anna/30min?name=Karin&email=karin@example.com", "calendly",
     "https://calendly.com/anna/30min"),
    # a fragment with no query in front of it is dropped as well (K1 review M-1: it was read as "not https")
    ("https://calendly.com/anna/30min#frag", "calendly", "https://calendly.com/anna/30min"),
    ("https://calendly.com/anna/30min/#", "calendly", "https://calendly.com/anna/30min"),
    ("https://meetings.hubspot.com/anna#x", "hubspot", "https://meetings.hubspot.com/anna"),
    ("https://cal.com/anna/30min?month=2026-10#y?z", "calcom", "https://cal.com/anna/30min"),
    ("https://cal.com/anna/30min", "calcom", "https://cal.com/anna/30min"),
    ("https://app.cal.com/anna/30min", "calcom", "https://app.cal.com/anna/30min"),
    ("https://acme.cal.com/bailey/chat", "calcom", "https://acme.cal.com/bailey/chat"),
    ("https://a1.cal.com/bailey/chat", "calcom", "https://a1.cal.com/bailey/chat"),
    ("https://acme-sales.cal.com/bailey/chat", "calcom", "https://acme-sales.cal.com/bailey/chat"),
    ("https://cal.com/team/sales/demo", "calcom", "https://cal.com/team/sales/demo"),
    ("https://meetings.hubspot.com/anna", "hubspot", "https://meetings.hubspot.com/anna"),
    ("https://meetings-eu1.hubspot.com/anna/demo/", "hubspot", "https://meetings-eu1.hubspot.com/anna/demo"),
    ("https://calendar.google.com/calendar/appointments/schedules/AcZssZ0abcdefghij123?gv=true", "google",
     "https://calendar.google.com/calendar/appointments/schedules/AcZssZ0abcdefghij123"),
    ("https://calendar.app.google/abcDEF123", "google", "https://calendar.app.google/abcDEF123"),
])
def test_a_booking_link_is_rebuilt_from_its_parts(raw, provider, url):
    assert parse_booking_link(raw) == BookingLink(provider=provider, url=url)


def _refusal(raw: str) -> BookingLinkError:
    with pytest.raises(BookingLinkError) as refused:
        parse_booking_link(raw)
    return refused.value


@pytest.mark.parametrize(("raw", "code"), [
    # the scheme
    ("http://calendly.com/anna/30min", "booking_link_scheme"),
    ("calendly.com/anna/30min", "booking_link_scheme"),
    ("ftp://calendly.com/anna/30min", "booking_link_scheme"),
    ("javascript:alert(1)//calendly.com/anna/30min", "booking_link_scheme"),
    (f"https:{BACKSLASH}{BACKSLASH}calendly.com{BACKSLASH}anna{BACKSLASH}30min", "booking_link_scheme"),
    ("//calendly.com/anna/30min", "booking_link_scheme"),
    # the host: an exact allowlist, no userinfo, no port, no trailing dot, no lookalike
    ("https://calendly.com.evil.tld/anna/30min", "booking_link_host"),
    ("https://calendly.com@evil.tld/anna/30min", "booking_link_host"),
    ("https://user:pw@calendly.com/anna/30min", "booking_link_host"),
    ("https://evil.tld/calendly.com/anna", "booking_link_host"),
    ("https://calendly.com:444/anna/30min", "booking_link_host"),
    ("https://calendly.com:443/anna/30min", "booking_link_host"),
    ("https://calendly.com./anna/30min", "booking_link_host"),
    ("https://calendIy.com/anna/30min", "booking_link_host"),
    (f"https://calendl{CYRILLIC_U}.com/anna/30min", "booking_link_host"),
    ("https://xn--calendl-4ve.com/anna/30min", "booking_link_host"),
    ("https://calendly.com%2eevil.tld/anna/30min", "booking_link_host"),
    (f"https://calen{NEWLINE}dly.com/anna/30min", "booking_link_host"),
    ("https://[::1]/anna/30min", "booking_link_host"),
    ("https://www.calendly.com/anna/30min", "booking_link_host"),
    ("https://api.calendly.com/scheduled_events", "booking_link_host"),
    ("https:///anna/30min", "booking_link_host"),
    ("https://evil.cal.com.tld/anna/30min", "booking_link_host"),
    ("https://x_y.cal.com/anna/30min", "booking_link_host"),
    ("https://a.b.cal.com/anna/30min", "booking_link_host"),
    ("https://user@i.cal.com/anna/30min", "booking_link_host"),
    ("https://i.cal.com:8443/anna/30min", "booking_link_host"),
    ("https://-.cal.com./anna/30min", "booking_link_host"),
    ("https://hubspot.com/anna", "booking_link_host"),
    ("https://calendar.google.com.evil.tld/calendar/appointments/schedules/AcZssZ0abcdefghij123",
     "booking_link_host"),
    # the path: each provider's own grammar (C.3), and nothing a browser would rewrite
    ("https://calendly.com/anna/%2e%2e/x", "booking_link_path"),
    ("https://calendly.com/%2e%2e/anna", "booking_link_path"),
    ("https://calendly.com//anna/30min", "booking_link_path"),
    ("https://calendly.com/anna%2F30min", "booking_link_path"),
    ("https://calendly.com/anna/30min/extra", "booking_link_path"),
    ("https://calendly.com/", "booking_link_path"),
    ("https://calendly.com", "booking_link_path"),
    ("https://calendly.com/api/v2", "booking_link_path"),
    ("https://calendly.com/API/v2", "booking_link_path"),
    ("https://calendly.com/app/login", "booking_link_path"),
    ("https://calendly.com/login", "booking_link_path"),
    ("https://calendly.com/signup", "booking_link_path"),
    ("https://calendly.com/integrations/zoom", "booking_link_path"),
    ("https://calendly.com/event_types/user/me", "booking_link_path"),
    ("https://calendly.com/d/x", "booking_link_path"),
    ("https://calendly.com/anna/30 min", "booking_link_path"),
    (f"https://calendly.com/anna/30min{NUL}", "booking_link_path"),
    (f"https://calendly.com/an{TAB}na/30min", "booking_link_path"),
    (f"https://calendly.com{BACKSLASH}anna/30min", "booking_link_host"),
    ("https://calendly.com/anna/<script>", "booking_link_path"),
    ("https://cal.com/../anna", "booking_link_path"),
    ("https://cal.com/anna/..", "booking_link_path"),
    ("https://cal.com/auth/login", "booking_link_path"),
    ("https://cal.com/embed/x", "booking_link_path"),
    ("https://cal.com/anna", "booking_link_path"),
    ("https://meetings.hubspot.com/..", "booking_link_path"),
    ("https://meetings.hubspot.com/./anna", "booking_link_path"),
    ("https://calendar.google.com/calendar/appointments/schedules/short", "booking_link_path"),
    ("https://calendar.google.com/calendar/u/0/r", "booking_link_path"),
    ("https://calendar.app.google/abc", "booking_link_path"),
    # Calendly's landing page lists every event type: the seller pastes one event's link (C.3's product decision)
    ("https://calendly.com/anna", "booking_link_landing"),
    ("https://calendly.com/anna/", "booking_link_landing"),
    ("https://calendly.com/anna?month=2026-10", "booking_link_landing"),
    ("https://calendly.com/anna#x", "booking_link_landing"),
    # a fragment ends the path: what follows it is never read as one
    ("https://calendly.com#/anna/30min", "booking_link_path"),
    ("https://evil.tld#@calendly.com/anna/30min", "booking_link_host"),
    # longer than any link a person pastes
    ("https://calendly.com/anna/" + "a" * 600, "booking_link_length"),
    (" " * 400 + "https://calendly.com/anna/30min" + " " * 100, "booking_link_length"),
])
def test_every_trick_in_the_record_is_refused_in_a_sentence_that_repeats_nothing(raw, code):
    refused = _refusal(raw)
    assert refused.code == code
    assert refused.sentence == booking.LINK_REFUSALS[code] == str(refused)
    for word in ("evil", "anna", "script", "alert", "user", "%2", "xn--", "444"):
        assert word not in refused.sentence.lower(), (raw, word)


# K1g LOW e (audit L1-02): Cal.com's own subdomains are no seller's organisation — a link on api.cal.com or
# status.cal.com is none of a seller's booking pages — and an organisation's label is a DNS label of two characters or
# more that neither starts nor ends with "-". ("app" is refused as an ORGANISATION too; app.cal.com is its own exact
# host in the table, accepted above.) Mutants: the reserved labels dropped; the one-character label let through.
@pytest.mark.parametrize("label", ["api", "docs", "status", "www", "console", "i", "go", "help", "blog", "cdn",
                                   "assets", "auth", "API", "x", "-acme", "acme-", "-", "a-"])
def test_a_cal_com_subdomain_that_is_not_an_organisations_is_refused(label):
    assert _refusal(f"https://{label}.cal.com/anna/30min").code == "booking_link_host"


def test_the_length_is_checked_before_anything_is_parsed(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("an over-long link was parsed")

    monkeypatch.setattr(booking, "_SPLIT", type("S", (), {"fullmatch": staticmethod(forbidden)})())
    assert _refusal("https://calendly.com/anna/" + "a" * 520).code == "booking_link_length"
    assert len("https://calendly.com/anna/" + "a" * 486) == booking.MAX_LINK_CHARS
    parse = booking.parse_booking_link
    with pytest.raises(AssertionError, match="parsed"):
        parse("https://calendly.com/anna/" + "a" * 486)     # at the bound it is read (and here the stand-in trips)


def test_the_five_refusals_are_the_codes_the_brief_names_each_with_a_fixed_sentence():
    assert set(booking.LINK_REFUSALS) == {"booking_link_scheme", "booking_link_host", "booking_link_path",
                                          "booking_link_landing", "booking_link_length"}
    assert "event" in booking.LINK_REFUSALS["booking_link_landing"], "the landing refusal says to paste the event link"
    for sentence in booking.LINK_REFUSALS.values():
        assert sentence.endswith(".") and sentence.isascii()


# ── the provider table ───────────────────────────────────────────────────────


def test_calendly_alone_is_framed_and_its_origin_is_the_one_the_page_checks():
    assert booking.FRAME_ORIGIN == "https://calendly.com" == booking.PROVIDERS["calendly"].frame_origin
    assert [name for name, p in booking.PROVIDERS.items() if p.embed] == ["calendly"]
    assert {name: p.frame_origin for name, p in booking.PROVIDERS.items() if not p.embed} == {
        "calcom": "", "hubspot": "", "google": ""}
    assert set(booking.PROVIDERS["calendly"].paths) == {"calendly.com"}
    assert set(booking.PROVIDERS["calcom"].paths) == {"cal.com", "app.cal.com"}
    assert booking.PROVIDERS["calcom"].org_domain == "cal.com"
    assert set(booking.PROVIDERS["hubspot"].paths) == {"meetings.hubspot.com", "meetings-eu1.hubspot.com"}
    assert set(booking.PROVIDERS["google"].paths) == {"calendar.google.com", "calendar.app.google"}
    assert booking.BOOK_PAGE_PATH == "/scout/book"
    assert booking.CALENDLY_API_HOST == "api.calendly.com"


# ── the URLs a booking page opens ────────────────────────────────────────────

_NO_PII = {"name", "first_name", "last_name", "email", "guests", "location", "firstname", "lastname", "notes",
           "hide_gdpr_banner", "salesforce_uuid"}


def _query(url: str) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(url).query, keep_blank_values=True)


def test_the_calendly_frame_carries_the_embed_pair_and_the_ref_and_nothing_else():
    link = parse_booking_link("https://calendly.com/anna/30min?hide_gdpr_banner=1&name=Karin")
    url = booking.embed_url(link, ref=REF, embed_domain="phiuto.example")
    assert url.split("?")[0] == "https://calendly.com/anna/30min"
    assert _query(url) == [("embed_domain", "phiuto.example"), ("embed_type", "Inline"), ("utm_source", "phiuto"),
                           ("utm_medium", "scout"), ("utm_content", REF)]
    assert "hide_gdpr_banner" not in url and "Karin" not in url
    local = booking.embed_url(link, ref=REF, embed_domain="localhost:3000")
    assert ("embed_domain", "localhost:3000") in _query(local)


# "" too: a frame Calendly is not told the site's host of sends no booking message (§A.2) — such a page opens in a new
# tab instead (booking.opens; K1 review M-3)
@pytest.mark.parametrize("domain", ["evil.tld/x", "a b", "evil.tld#x", "evil.tld?x=1", "user@evil.tld", "x" * 300, "",
                                    "[::1]:3000"])
def test_an_embed_domain_that_is_not_a_host_is_refused(domain):
    link = parse_booking_link("https://calendly.com/anna/30min")
    with pytest.raises(ValueError):
        booking.embed_url(link, ref=REF, embed_domain=domain)


@pytest.mark.parametrize(("origin", "domain"), [
    ("https://phiuto.example", "phiuto.example"),
    ("http://localhost:3000", "localhost:3000"),
    ("https://Phiuto.Example:8443", "phiuto.example:8443"),
    # an IPv6 literal, a name that is not ASCII, a user, no origin at all: nothing Calendly can be told
    ("http://[::1]:3000", ""),
    ("https://[2001:db8::1]", ""),
    ("https://phiuto.exämple", ""),
    ("https://user@phiuto.example", ""),
    ("http://[::1:3000", ""),
    ("phiuto.example", ""),
    ("", ""),
])
def test_the_frame_is_told_the_sites_host_and_nothing_when_the_host_cannot_be_named(origin, domain):
    assert booking.embed_domain_of(origin) == domain


def test_a_page_is_framed_only_when_its_provider_is_and_the_sites_host_can_be_named_else_it_opens_a_new_tab():
    """K1 review M-3: an origin Calendly cannot be told (an IPv6 literal) made every framed page a 500; such a page now
    opens Calendly in a new tab — the ref still rides in ``utm_content``, so a booking there can still be checked."""
    calendly = parse_booking_link("https://calendly.com/anna/30min")
    assert booking.opens(calendly, ref=REF, embed_domain="phiuto.example") == {
        "embed_url": booking.embed_url(calendly, ref=REF, embed_domain="phiuto.example")}
    assert booking.opens(calendly, ref=REF, embed_domain="") == {"linkout_url": booking.linkout_url(calendly, REF)}
    for raw in ("https://cal.com/anna/30min", "https://meetings.hubspot.com/anna",
                "https://calendar.app.google/abcDEF123"):
        link = parse_booking_link(raw)
        for domain in ("phiuto.example", ""):
            assert booking.opens(link, ref=REF, embed_domain=domain) == {"linkout_url": booking.linkout_url(link, REF)}


def test_calendly_in_a_new_tab_carries_its_tracking_pair_and_the_ref_and_no_embed_pair():
    url = booking.linkout_url(parse_booking_link("https://calendly.com/anna/30min?embed_domain=evil.tld"), REF)
    assert url.split("?")[0] == "https://calendly.com/anna/30min"
    assert _query(url) == [("utm_source", "phiuto"), ("utm_medium", "scout"), ("utm_content", REF)]


@pytest.mark.parametrize("ref", ["", "short", "a&b=c#dddddddddd", "A" * 17, "Ab Cd Ef Gh 1234", "Ab%20dEfGh123456"])
def test_a_ref_the_service_did_not_mint_never_reaches_a_provider(ref):
    for link, build in ((parse_booking_link("https://calendly.com/anna/30min"),
                         lambda link, ref: booking.embed_url(link, ref=ref, embed_domain="phiuto.example")),
                        (parse_booking_link("https://calendly.com/anna/30min"), booking.linkout_url),
                        (parse_booking_link("https://cal.com/anna/30min"), booking.linkout_url)):
        with pytest.raises(ValueError):
            build(link, ref)


def test_the_other_providers_open_in_a_new_tab_with_their_own_tracking_field():
    cal = booking.linkout_url(parse_booking_link("https://cal.com/anna/30min"), REF)
    assert cal.split("?")[0] == "https://cal.com/anna/30min" and _query(cal) == [("metadata[phiuto_ref]", REF)]
    hub = booking.linkout_url(parse_booking_link("https://meetings.hubspot.com/anna"), REF)
    assert _query(hub) == [("utm_source", "phiuto"), ("utm_content", REF)]
    google = parse_booking_link("https://calendar.app.google/abcDEF123")
    assert booking.linkout_url(google, REF) == "https://calendar.app.google/abcDEF123"
    for link in ("https://cal.com/anna/30min", "https://meetings.hubspot.com/anna",
                 "https://calendar.app.google/abcDEF123"):
        with pytest.raises(ValueError):
            booking.embed_url(parse_booking_link(link), ref=REF, embed_domain="phiuto.example")


def test_no_url_a_page_opens_carries_a_prefill_or_a_consent_switch():
    for raw in ("https://calendly.com/anna/30min", "https://cal.com/anna/30min", "https://meetings.hubspot.com/anna",
                "https://calendar.google.com/calendar/appointments/schedules/AcZssZ0abcdefghij123"):
        link = parse_booking_link(raw)
        for domain in ("phiuto.example", ""):
            (url,) = booking.opens(link, ref=REF, embed_domain=domain).values()
            assert not {key for key, _ in _query(url)} & _NO_PII, url


# ── what a booking page reports ──────────────────────────────────────────────


def test_a_calendly_report_is_its_two_uris_canonical():
    assert booking.validate_report("calendly", {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI}) == {
        "event": EVENT_URI, "invitee": INVITEE_URI}
    # the developer docs' example carries /api/v2/; kept to the API's own resource form (C.4)
    v2 = f"https://api.calendly.com/api/v2/scheduled_events/{EVENT}/invitees/{INVITEE}"
    assert booking.validate_report("calendly", {"event_uri": EVENT_URI, "invitee_uri": v2}) == {
        "event": EVENT_URI, "invitee": INVITEE_URI}


@pytest.mark.parametrize("ids", [
    {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI.replace(EVENT, "0" * 36)},       # another event's invitee
    {"event_uri": EVENT_URI.replace("https", "http"), "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI.replace("api.calendly.com", "api.calendly.com.evil.tld"), "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI.replace("api.calendly.com", "evil.tld")},
    {"event_uri": EVENT_URI + "/", "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI + "?x=1", "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI + NEWLINE},
    {"event_uri": "https://api.calendly.com/scheduled_events/short", "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI, "invitee_uri": f"https://api.calendly.com/scheduled_events/{EVENT}/invitees/../x"},
    {"event_uri": EVENT_URI},
    {"invitee_uri": INVITEE_URI},
    {"event_uri": [EVENT_URI], "invitee_uri": INVITEE_URI},
    {"event_uri": EVENT_URI, "invitee_uri": {"uri": INVITEE_URI}},
    {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI, "pad": "x" * 1100},
    [EVENT_URI, INVITEE_URI],
    "not ids",
    None,
    # K1g LOW g (audit L1-06): an id is one of Calendly's two shapes — never free text a person's name fits in
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/Anna-Svensson-Karlsson"},
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/12345678"},
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/{INVITEE.upper()}"},
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/{INVITEE.replace('-', '')}"},
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/AAAAAAAAAAAAAAA"},
    {"event_uri": EVENT_URI, "invitee_uri": f"{EVENT_URI}/invitees/aaaaaaaaaaaaaaaa"},
    {"event_uri": "https://api.calendly.com/scheduled_events/Anna-Svensson-Karlsson",
     "invitee_uri": "https://api.calendly.com/scheduled_events/Anna-Svensson-Karlsson/invitees/AAAAAAAAAAAAAAAA"},
])
def test_a_report_that_is_not_two_matching_calendly_uris_is_refused(ids):
    assert booking.validate_report("calendly", ids) is None


def test_a_calendly_id_is_one_of_its_two_real_shapes():
    """K1g LOW g (audit L1-06): ``[A-Za-z0-9-]{8,64}`` took "Anna-Svensson-Karlsson" as an invitee id, so a person's
    name could be stored in a page's row. Calendly's resources are named by an RFC 4122 UUID (lowercase hex) or, in
    its reference's examples and older resources, by sixteen uppercase letters and digits. Mutant: the old pattern."""
    legacy = "https://api.calendly.com/scheduled_events/GBGBDCAADAEDCRZ2"
    assert booking.validate_report("calendly", {"event_uri": legacy,
                                                "invitee_uri": f"{legacy}/invitees/AAAAAAAAAAAAAAAA"}) == {
        "event": legacy, "invitee": f"{legacy}/invitees/AAAAAAAAAAAAAAAA"}
    assert booking.validate_report("calendly", {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI}) is not None


def test_extra_keys_are_ignored_and_the_other_providers_have_no_report_in_v1():
    ids = {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI, "__proto__": {"admin": True}, "constructor": "x",
           "name": "Karin Lindqvist", "email": "karin@example.com"}
    assert booking.validate_report("calendly", ids) == {"event": EVENT_URI, "invitee": INVITEE_URI}
    for provider in ("calcom", "hubspot", "google", "", "CALENDLY"):
        assert booking.validate_report(provider, {"event_uri": EVENT_URI, "invitee_uri": INVITEE_URI}) is None
    assert booking.MAX_REPORT_BYTES == 1024


# ── refs and page tokens ─────────────────────────────────────────────────────


def test_a_ref_is_96_random_bits_url_safe():
    refs = {booking.mint_ref() for _ in range(2000)}
    assert len(refs) == 2000
    for ref in list(refs)[:50]:
        assert re.fullmatch(r"[A-Za-z0-9_-]{16}", ref)
        assert len(base64.urlsafe_b64decode(ref)) == 12


def test_a_page_token_is_derived_from_the_owners_delete_token_and_the_ref_and_only_its_hash_is_kept():
    """K1g M1: keyed by the scout's DELETE token — the owner's secret, which nobody the share link is forwarded to
    holds — so only the owner can be handed a page's address again (the route's test: test_booking_hardening)."""
    token = booking.page_token(OWNER, REF)
    assert re.fullmatch(r"[a-f0-9]{32}", token)
    expected = hmac.new(OWNER.encode(), b"phiuto-booking-page:" + REF.encode(), hashlib.sha256).hexdigest()[:32]
    assert token == expected == booking.page_token(OWNER, REF)
    assert booking.page_token(OWNER, "B" + REF[1:]) != token
    assert booking.page_token(SHARE, REF) != token
    assert booking.token_hash(token) == hashlib.sha256(token.encode()).hexdigest()
    assert booking.page_path(token) == f"/scout/book#t={token}"
    for key, ref in (("A" * 32, REF), (OWNER, "bad ref"), (OWNER + NEWLINE, REF)):
        with pytest.raises(ValueError):
            booking.page_token(key, ref)


# ── labels ───────────────────────────────────────────────────────────────────


def test_every_status_has_its_label_and_a_reported_booking_always_says_it_is_not_verified():
    assert booking.STATUSES == ("issued", "opened", "reported_unverified", "verified", "verify_failed")
    assert set(booking.STATUS_LABELS) == set(booking.STATUSES)
    assert booking.STATUS_LABELS["reported_unverified"] == "Reported by the prospect's browser — not verified."
    assert booking.STATUS_LABELS["verify_failed"].startswith("Reported by the prospect's browser — not verified.")
    # K1g M1.4 (audit BK-M1: L4-02): what a check proves is a booking in SOME Calendly account carrying this page's
    # ref — not who booked, nor through which page's frame — so the label says exactly that
    assert booking.STATUS_LABELS["verified"] == "Confirmed with Calendly: a booking carrying this page's reference."


def test_the_verifications_bounds():
    """K1g M1.3 and M3: up to three reported invitees a page; at most twenty calls to Calendly a verification, two
    verifications talking to Calendly at once; a second verification of a scout while one runs is refused in words."""
    assert (booking.MAX_REPORTED_INVITEES, booking.MAX_VERIFY, booking.VERIFY_AT_ONCE) == (3, 20, 2)
    assert booking.REFUSALS["booking_verify_busy"] == (
        "The bookings of this scout are being checked already. Try again when that check has finished.")


# ── the Calendly token and the one call it makes ─────────────────────────────


@pytest.mark.parametrize(("value", "ok"), [
    (calendly_token(), True),
    ("x" * 19, False),
    ("a.b.c", False),
    (calendly_token() + " ", False),
    (calendly_token().replace(".", NEWLINE, 1), False),
    ("y" * 2049, False),
    (calendly_token() + CYRILLIC_U, False),
    ("", False),
    (None, False),
    (12345678901234567890, False),
])
def test_a_calendly_token_is_one_line_of_token_characters(value, ok):
    assert booking.calendly_token_ok(value) is ok


def _calendly(handler) -> tuple:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return booking.calendly_client(user_agent="Phiuto/test", transport=httpx.MockTransport(record)), seen


def _invitee(utm_content: object) -> dict:
    return {"resource": {"uri": INVITEE_URI, "name": "Karin Lindqvist", "email": "karin@example.com",
                         "tracking": {"utm_source": "phiuto", "utm_content": utm_content}, "status": "active"}}


def test_a_booking_is_verified_when_calendly_carries_the_pages_ref(caplog):
    caplog.set_level(logging.DEBUG)
    token = calendly_token()
    client, seen = _calendly(lambda request: httpx.Response(200, json=_invitee(REF)))

    async def go() -> tuple[bool, bool]:
        try:
            match = await booking.check_invitee(client, token, INVITEE_URI, REF)
            other = await booking.check_invitee(client, token, INVITEE_URI, "Z" + REF[1:])
            return match, other
        finally:
            await client.aclose()

    assert asyncio.run(go()) == (True, False)
    assert [str(r.url) for r in seen] == [INVITEE_URI, INVITEE_URI]
    assert seen[0].headers["authorization"] == f"Bearer {token}"
    assert token not in caplog.text and "Karin" not in caplog.text


@pytest.mark.parametrize(("utm", "verdict"), [(None, False), (123, False), ("", False), ([REF], False)])
def test_a_booking_without_the_ref_is_not_confirmed(utm, verdict):
    client, _seen = _calendly(lambda request: httpx.Response(200, json=_invitee(utm)))

    async def go() -> bool:
        try:
            return await booking.check_invitee(client, calendly_token(), INVITEE_URI, REF)
        finally:
            await client.aclose()

    assert asyncio.run(go()) is verdict


@pytest.mark.parametrize(("status", "verdict"), [("active", True), ("canceled", False), ("ACTIVE", False), ("", False),
                                                  (None, False), ("missing", False)])
def test_a_booking_is_confirmed_only_while_calendly_says_it_is_active(status, verdict):
    """K1 review M-5 (research record §B.4): the ref alone is not enough — a booking the prospect cancelled since is
    not "Confirmed with Calendly: a booking carrying this page's reference.", so its page reads as not confirmed."""
    answer = _invitee(REF)
    if status == "missing":
        del answer["resource"]["status"]
    else:
        answer["resource"]["status"] = status
    client, _seen = _calendly(lambda request: httpx.Response(200, json=answer))

    async def go() -> bool:
        try:
            return await booking.check_invitee(client, calendly_token(), INVITEE_URI, REF)
        finally:
            await client.aclose()

    assert asyncio.run(go()) is verdict


def test_the_v2_form_is_asked_at_the_apis_own_resource_address():
    client, seen = _calendly(lambda request: httpx.Response(200, json=_invitee(REF)))
    v2 = f"https://api.calendly.com/api/v2/scheduled_events/{EVENT}/invitees/{INVITEE}"

    async def go() -> bool:
        try:
            return await booking.check_invitee(client, calendly_token(), v2, REF)
        finally:
            await client.aclose()

    assert asyncio.run(go()) is True and str(seen[0].url) == INVITEE_URI


# K1g M1.2 (audit BK-M1: L4-01): an answer about THAT invitee — one this token may not see (403), a malformed or a
# foreign id (400, 404, 410, 422) — is that page's "not confirmed", never the whole token's refusal; only a 401 is about
# the token. Mutant: 403 raising CalendlyRefused again (one forged report stopped every real check).
@pytest.mark.parametrize(("status", "outcome"), [(400, False), (403, False), (404, False), (410, False), (422, False),
                                                 (401, "refused"),
                                                 (429, "unavailable"), (500, "unavailable"), (302, "unavailable"),
                                                 (301, "unavailable")])
def test_calendlys_answer_decides_or_stops_and_a_redirect_is_never_followed(status, outcome):
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.calendly.com":
            raise AssertionError(f"a redirect was followed to {request.url.host}")
        return httpx.Response(status, headers={"Location": "https://evil.example/steal"},
                              json={"message": "Bearer " + calendly_token()})

    client, seen = _calendly(answer)

    async def go():
        try:
            return await booking.check_invitee(client, calendly_token(), INVITEE_URI, REF)
        finally:
            await client.aclose()

    if outcome is False:
        assert asyncio.run(go()) is False
    elif outcome == "refused":
        with pytest.raises(booking.CalendlyRefused) as refused:
            asyncio.run(go())
        assert calendly_token() not in str(refused.value)
    else:
        with pytest.raises(ApiUnavailable) as unavailable:
            asyncio.run(go())
        assert calendly_token() not in str(unavailable.value)
    assert len(seen) == 1, "one request, and no redirect followed"


def test_the_client_reaches_calendlys_api_host_and_nothing_else():
    client, seen = _calendly(lambda request: httpx.Response(200, json=_invitee(REF)))

    async def go() -> None:
        try:
            for url in ("https://evil.example/scheduled_events/x", "https://calendly.com/anna/30min",
                        "https://api.calendly.com.evil.tld/scheduled_events/x"):
                with pytest.raises(ApiUnavailable, match="allow-list"):
                    await client.get_json(url)
            with pytest.raises(ValueError):
                await booking.check_invitee(client, calendly_token(),
                                            INVITEE_URI.replace("api.calendly.com", "evil.example"), REF)
        finally:
            await client.aclose()

    asyncio.run(go())
    assert seen == []


def test_the_calendly_client_waits_ten_seconds_for_an_answer_and_eight_to_connect():
    """BK-T: the client's timeout was not pinned — a mutant that raised it survived. Twenty calls of ten seconds
    fit no verification's deadline (``api/booking.VERIFY_DEADLINE_S``), which ends the call first."""
    client, _seen = _calendly(lambda request: httpx.Response(200, json=_invitee(REF)))
    try:
        assert client._client.timeout == httpx.Timeout(10.0, connect=8.0)
        assert client._client.follow_redirects is False and client._client.trust_env is False
    finally:
        asyncio.run(client.aclose())


def test_the_answers_body_is_not_kept_anywhere_the_call_returns():
    client, _seen = _calendly(lambda request: httpx.Response(200, json=_invitee(REF)))

    async def go() -> object:
        try:
            return await booking.check_invitee(client, calendly_token(), INVITEE_URI, REF)
        finally:
            await client.aclose()

    assert asyncio.run(go()) is True            # a bool: the invitee's name and address stay in the discarded body


# ── the last net: a token that reaches free text is redacted ────────────────


def test_a_calendly_token_in_free_text_is_redacted_like_the_openai_key():
    token = calendly_token()
    for text in (f"failed with {token} in it", f'{{"calendly_token": "{token}"}}', f"calendly_token={token}",
                 f"Authorization: Bearer {token}"):
        scrubbed = redact.scrub(text)
        assert token not in scrubbed and token.split(".")[2] not in scrubbed, text
    assert redact.scrub("Acme Stål AB, eyJ-not-a-token") == "Acme Stål AB, eyJ-not-a-token"


def test_a_calendly_token_named_in_free_text_is_redacted_whatever_its_shape():
    """BK-T: the free-text form ``calendly_token: …`` was pinned only with a JWT — which the JWT net masks by itself —
    so a mutant that dropped ``calendly_token`` from the header net survived. A token of any shape
    ``booking.calendly_token_ok`` takes is masked once it is named."""
    token = "".join(chr(ord("a") + n % 26) for n in range(12)) + "0123456789-_"     # not a JWT
    assert booking.calendly_token_ok(token) and not token.startswith("eyJ")
    for text in (f"calendly_token: {token}", f"calendly_token={token}", f"CALENDLY_TOKEN : '{token}'",
                 f'{{"calendly_token": "{token}"}}'):
        assert token not in redact.scrub(text), text
