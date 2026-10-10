"""The open items of the content nets' second-pass review (2026-10-07), on the entry points production calls.

The public scout shows companies and roles only, so the nets withhold on the safe side — but a net that withholds a company's
name or an amount destroys what the visitor came for, and one that lets a name, a number or an address through is a leak.
The review reproduced both kinds after the last round of fixes:

1. legitimate text withheld by the new contact forms: an amount after "direkte", a clause's "(a)" before a domain;
2. contact details that passed: a labelled Norwegian or Danish number ("Tlf.nr.:", "Sentralbord:", "M:"), an at-sign in
   braces or angle brackets, "krøllalfa", a dot in brackets, an at-sign escaped as its full-width form;
3. rules (d) and (e) of the name net: family firms with an initial and customer lists withheld, and persons let through
   by the exemptions made for them (department words, double initials after a contact verb);
4. the public projection cut every page of a code host and its documentation to the host, and one timestamp in ten in an
   address as a personnummer;
5. the extras screen read none of the forms of 2.

Each test is red without its fix (mutation-checked when it was written).
"""

from __future__ import annotations

import json
import time
from datetime import date

import pytest

from phiuto import contact, extras_types, namesafe, publicview, redact
from tests.test_publicview import TOKEN, hosted_row, source

# ── 1. company text the contact net must leave alone ─────────────────────────────────────────────────────────────

COMPANY_TEXT = [
    "Vi investerte direkte 2 500 000 kroner i ny fabrikk", "Direkte 1 250 000 visninger i 2024",
    "Selskapet har direkte 3 400 000 kunder", "Eksporten gikk direkte 4 500 000 tonn", "Direkt 1 250 000 visningar",
    "Tfn 1 234 567 samtal per år", "Mobiltelefon 2 500 000 sålda", "Mobilnr 1 200 000", "Tlf. 12 345 678 kr i omsetning",
    "Krav: 3(a) Node.js och TypeScript", "Section 2(a) Amazon.com Conditions of Use apply", "Punkt 4(a) ASP.NET Core 8",
    "Clause 12(a) acme.se applies", "Item b(a) acme.se", "See ab(a) 3.js", "T: 1 234 567 kr", "Q: 22 12 34 56 is a code",
]


@pytest.mark.parametrize("text", COMPANY_TEXT)
def test_an_amount_or_a_clause_letter_is_company_text_not_a_contact_detail(text):
    assert not contact.has_contact(text), text
    assert namesafe.safe_text(text) == text and publicview._contactless(text) == text, text


# ── 2. contact details written in the forms the net missed ───────────────────────────────────────────────────────

CONTACT_FORMS = [
    # a Norwegian or Danish number has no trunk zero: its label is all that marks it
    "Telefonnummer: 22 12 34 56", "Tlf.nr.: 22 12 34 56", "Tlf nr. 22 12 34 56", "Telefon nr. 33 12 34 56",
    "Mobil nr.: 412 34 567", "Mobiltlf.: 412 34 567", "Direkte linje: 22 12 34 56", "Sentralbord: 22 12 34 56",
    "Telefon (direkte): 22 12 34 56", "Direkte 22 12 34 56", "Tlf 412 34 567", "Direktenummer 2 500 000",
    "T: 22 12 34 56", "M: 412 34 567", "P: 3312 3456",
    # an at-sign in braces or angle brackets, as a bracketed "a", spelled the Norwegian way, or escaped
    "anna{a}acme.se", "anna<a>acme.se", "anna{@}acme.se", "anna<@>acme.se", "anna (a) acme . se", "anna(a)acme[.]se",
    "anna(а)acme.se", "anna(a)x.ai", "ola.nordmann krøllalfa firma.no", "ola.nordmann (krøllalfa) firma punktum no",
    "ola alfakrøll firma.no", "ola.nordmann krollalfa firma.no", "anna&#xFF20;acme.se", "anna&#65312;acme.se",
    # a dot with spaces round it, in a profile link and after a spelled-out "at"
    "x . com/annas", "anna.s at acme . se",
]


@pytest.mark.parametrize("text", CONTACT_FORMS)
def test_a_labelled_number_or_a_disguised_at_sign_is_a_contact_detail(text):
    assert contact.has_contact(text), text
    assert namesafe.safe_text(f"Data Engineer {text}") == "", text
    assert publicview._contactless(f"Inköp: {text}") == "", text


# ── 3. rules (d) and (e) of the name net ─────────────────────────────────────────────────────────────────────────

FIRMS = [
    "G. Nilsson Bygg AB", "P. Olsson Transport AB", "E. Andersson Måleri AB", "J. Hansen Transport AS",
    "Bröderna B. Karlsson Åkeri AB", "K. Nilsson Fastigheter AB", "A. Ahlström Oy", "C. E. Johansson AB",
    "Telefonaktiebolaget L. M. Ericsson", "Oy G. W. Sohlberg Ab", "Levererat av G. Nilsson Bygg AB",
    "Kunder: Arla, Lantmännen, Martin & Servera", "Ericsson, Martin & Servera, ICA", "Carlsberg, Victor Hasselblad AB",
    "Partners: Atlas Copco, Ericsson, Oscar Properties", "Ericsson, Linus Health",
]


@pytest.mark.parametrize("text", FIRMS)
def test_a_family_firm_with_an_initial_or_a_customer_list_is_company_text(text):
    assert not namesafe.has_name(text), text
    assert namesafe.safe_text(text) == text, text


PERSONS = [
    # a department or a job after the given name is a directory's entry, not a firm's name
    "Lindqvist, Maria Inköp", "Andersson, Erik Försäljning", "Berg, Lisa Ekonomi", "Hansen, Ole Service",
    "Pettersson, Jonas Support", "Svensson, Anna Team", "Gustafsson, Sara Design", "Olsson, Emma Finance",
    "Dahl, Kari Customer Success", "Svensson, Anna & Erik",
    # initials on their own, or after a word that says a person follows
    "C. J. Andersson", "K. G. Hammar", "J.A. Lindberg", "A. B. C. Nilsson", "Kontakta P. G. Svensson",
    "Kontakta A. B. Svensson", "Grundaren L. M. Ericsson", "Ansvarig: E. M. Karlsson", "Ring H. Svensson AS",
    "Frågor? Ring H. Svensson AS", "Kontaktperson: A. Lindqvist AB", "Skriv till O. Hansen Oy", "Mvh I. Bergström SE",
    "I. Bergström SE",                                  # "SE" is Sweden as often as a legal form: no firm's mark here
    # the KEPT decision above ``namesafe._SURNAME_ENDINGS``: a place list that reads as a directory pair stays withheld
    "Stockholm, Lund, Mark", "Svensson, Anna, Berg, Erik", "Hallsberg, Nora", "Lund, Mark",
]


@pytest.mark.parametrize("text", PERSONS)
def test_a_person_in_a_directory_or_written_with_initials_is_still_a_name(text):
    assert namesafe.has_name(text), text
    assert namesafe.safe_text(text) == "", text


# ── 4. addresses in the public projection ────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("url", [
    "https://docs.github.com/en/actions/reference/security/secure-use",
    "https://github.com/caddyserver/caddy/releases/tag/v2.11.6", "https://github.com/actions/checkout",
    "https://gitlab.com/acme/widget/-/issues/1", "https://api.calendly.com/scheduled_events",
    "https://developers.facebook.com/docs/graph-api", "https://help.x.com/en/rules-and-policies",
])
def test_a_platforms_documentation_or_a_repository_keeps_its_address(url):
    assert publicview._contactless(url) == url
    assert publicview.public_source(source(lane="website", url=url))["url"] == url


@pytest.mark.parametrize("url, host", [
    ("https://wa.me/46701234567", "https://wa.me/"), ("https://t.me/asvensson", "https://t.me/"),
    ("https://x.com/asvensson", "https://x.com/"), ("https://x.com/asvensson/status/1", "https://x.com/"),
    ("https://github.com/asvensson", "https://github.com/"),
    ("https://gist.github.com/asvensson", "https://gist.github.com/"),
    ("https://www.facebook.com/profile.php?id=1", "https://www.facebook.com/"),
    ("https://sv-se.facebook.com/anna.svensson", "https://sv-se.facebook.com/"),
    ("https://calendly.com:443/anna/30min", "https://calendly.com:443/"),
    ("https://calendly.com./anna/30min", "https://calendly.com./"),
    ("https://github.com/anna-svensson/dotfiles", "https://github.com/"),          # a person's slug: the name net's cut
])
def test_an_accounts_page_on_a_platform_keeps_only_its_host(url, host):
    assert publicview._contactless(url) == host
    assert publicview.public_source(source(lane="website", url=url))["url"] == host


def _luhn_valid(digits: str) -> bool:
    return bool(redact.find_personnummer(digits))


def _first(candidates) -> str:
    return next(c for c in candidates if _luhn_valid(c))


def test_a_timestamp_in_an_address_is_not_a_personnummer_but_an_adults_number_is():
    """One timestamp in ten passes the date and check-digit tests (review 2026-10-07): "…/2026100715302.jpg" lost its path."""
    year = date.today().year
    stamps = [f"{year}{m:02d}{d:02d}{h:02d}{mi:02d}" for m in (3, 10) for d in (7, 21) for h in (9, 15) for mi in range(60)]
    long_stamp = _first(stamps)
    short_stamp = _first(s[2:] for s in stamps)
    for url in (f"https://cdn.acme.example/img/{long_stamp}.jpg", f"https://news.acme.example/a?t={short_stamp}",
                f"https://acme.example/backup-{long_stamp[:8]}-{long_stamp[8:]}"):
        assert redact.mask_personnummer(url) != url                 # what the projection read as one before
        assert publicview._contactless(url) == url, url
    adult = _first(f"811218{h:02d}{mi:02d}" for h in range(10, 24) for mi in range(60))    # born 1981, a time-shaped tail
    for url in (f"https://www.allabolag.se/{adult}/anna-konsult", f"https://register.example/p?pnr=19{adult}",
                "https://register.example/foretag/811218-9876", "https://acme.example/anna-svensson-8112189876"):
        assert publicview._contactless(url) == url.split("/", 3)[0] + "//" + url.split("/")[2] + "/", url


def test_the_public_projection_reads_these_forms_end_to_end():
    """``public_source`` and ``public_view``: a labelled number goes whole, an amount stays, a firm with an initial stays."""
    for text in ("Telefonnummer: 22 12 34 56", "anna{@}acme.se", "Kontakta P. G. Svensson", "Lindqvist, Maria Inköp"):
        out = publicview.public_source(source(lane="website", title=text, snippet=text, url="https://acme.example/om"))
        assert out["title"] == "" and out["snippet"] == "", text
    for text in ("Vi investerte direkte 2 500 000 kroner", "Kunder: Arla, Lantmännen, Martin & Servera", "G. Nilsson Bygg AB"):
        out = publicview.public_source(source(lane="website", title=text, snippet=text, url="https://acme.example/om"))
        assert out["title"] == text and out["snippet"] == text, text
    row = hosted_row()
    row["result"]["leads"][0]["criteria"][1]["reason"] = "Vi investerte direkte 2 500 000 kroner i ny fabrikk"
    row["result"]["leads"][0]["why_not"] = ["Ring vår sentral: Sentralbord: 22 12 34 56"]
    lead = publicview.public_view(row, token=TOKEN)["result"]["leads"][0]
    assert lead["criteria"][1]["reason"] == "Vi investerte direkte 2 500 000 kroner i ny fabrikk"
    assert "22 12 34 56" not in json.dumps(lead, ensure_ascii=False)


# ── 5. the extras screen reads what the public projection reads ──────────────────────────────────────────────────


@pytest.mark.parametrize("text", CONTACT_FORMS)
def test_the_extras_screen_withholds_every_form_the_public_projection_withholds(text):
    assert extras_types.contact_shaped(text), text
    assert extras_types.screen_text(f"Inköp {text}") == "", text


# Its own cue rule reads any six digits after "direkt" or "tlf", an amount too (the next test).
_EXTRAS_STRICTER = ("Direkt 1 250 000 visningar", "Tlf. 12 345 678 kr i omsetning")


@pytest.mark.parametrize("text", [t for t in COMPANY_TEXT if t not in _EXTRAS_STRICTER])
def test_the_extras_screen_still_keeps_the_company_text(text):
    assert not extras_types.contact_shaped(text), text


@pytest.mark.parametrize("text", _EXTRAS_STRICTER)
def test_what_the_extras_screen_reads_more_strictly_than_the_projection_is_documented(text):
    assert extras_types.contact_shaped(text) and publicview._contactless(text) == text


# ── the reach of every rule changed here: linear in a stranger's text ────────────────────────────────────────────


def _scales(fn, unit: str, prefix: str = "") -> tuple[float, float]:
    def run(n: int) -> float:
        text = prefix + unit * (n // len(unit))
        best = float("inf")
        for _ in range(3):                                          # the best of three: a busy machine only adds time
            started = time.perf_counter()
            fn(text)
            best = min(best, time.perf_counter() - started)
        return best
    run(5_000)                                                      # warm the caches and the compiled patterns
    return run(25_000), run(100_000)


@pytest.mark.parametrize("fn, unit, prefix", [
    (contact.has_contact, "tlf nr ", ""), (contact.has_contact, "Tlf.nr.: 1 ", ""),
    (contact.has_contact, "direkte 1 250 000 ", ""),
    (contact.has_contact, "T: 22 12 ", ""), (contact.has_contact, "ab(a)", ""), (contact.has_contact, "ab (a) ab . ", ""),
    (contact.has_contact, "{@}", ""), (contact.has_contact, "a[.]", ""), (contact.has_contact, "x . y . ", ""),
    (contact.has_contact, "a krøllalfa ", ""), (contact.has_contact, "a punktum ", ""), (contact.has_contact, "ab(a)b.", ""),
    (namesafe.has_name, "A. B. Svensson ", ""), (namesafe.has_name, "Ring H. Svensson AS ", ""),
    (namesafe.has_name, "till A. Svensson Oy ", ""), (namesafe.has_name, "Bygg ", "Svensson, Anna "),
    (namesafe.has_name, "Berg, Anna & ", ""), (namesafe.has_name, "A. ", ""),
    (publicview._contactless, "8001011234/", "https://acme.example/"), (publicview._contactless, "a/", "https://github.com/"),
])
def test_every_changed_rule_is_linear_in_the_length_of_the_text(fn, unit, prefix):
    """Four times the text costs about four times the time (a quadratic rule costs sixteen); the absolute bound is ten
    times the measured worst, so it never flakes on a slow machine."""
    short, long = _scales(fn, unit, prefix)
    assert long < 3.0 and long < 10 * short + 0.05, (unit, short, long)
