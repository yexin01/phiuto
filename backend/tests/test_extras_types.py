"""The shared second screen of the extras (``phiuto.extras_types``: ``screen_text``, ``name_shaped``, ``contact_shaped``).

Final review 2026-09-30, C1 and C2: ``namesafe.safe_text`` and ``contact.has_contact`` read a text as its bytes stand and
hand back the ORIGINAL, so a full name passed as ``Anders-Karlsson``, ``AndersKarlsson``, ``A n d e r s`` or with an invisible
character where a space belongs, and a contact detail passed as ``anders . karlsson @ gmail . com``, ``(555) 123-4567`` or
``070 - 123 45 67``. The second screen reads every twin of a text and returns the cleaned text, never the original.

What is proved here, and why each half matters:

* every evasion of the two reports and of the reviewer's scripts (``evasion.py``, ``evasion2.py``, ``contact_evasion.py``)
  is withheld, on its own and inside a job title;
* an ordinary corpus (job titles, departments, places, headlines, company names, dates and figures in Swedish, Norwegian,
  Danish, Finnish, German, French and English) comes back unchanged, or with only its hidden characters removed: a screen
  that blanks "Full-Stack Developer" or "Organisationsnummer 556234-5677" takes away what the visitor is there to read;
* it is idempotent, pure, and bounded in time (a 200 000-character string, and the inputs that sent ``contact.AT`` into
  cubic backtracking, finish in milliseconds).

Every name, number and address below is invented. Hidden characters are written as ``\\U0000XXXX`` escapes so this file
reads as what it holds."""

from __future__ import annotations

import asyncio
import random
import subprocess
import sys
import time
from pathlib import Path

import pytest

from phiuto import extras_types, namesafe
from phiuto.extras_types import (LANES, SCREEN_MAX_CHARS, URL_MAX_CHARS, URL_MAX_SEGMENTS, SourceRow, contact_shaped, name_shaped,
                                 quietly, screen_text, slug_names_someone)
from phiuto.llm import BudgetExceeded

ALLOW = namesafe.allow_set("Fiktivia Mjukvara AB", "Nordlys AB", "HubSpot", "Sweden")
BACKEND = Path(__file__).resolve().parents[1]


def withheld(text: str, allow: frozenset[str] = ALLOW, known: frozenset[str] = frozenset()) -> bool:
    return screen_text(text, allow, known) == ""


# ── the hidden characters ────────────────────────────────────────────────────────────────────────────────────────────

HIDDEN = {
    "zwsp": "\U0000200b", "wj": "\U00002060", "bom": "\U0000feff", "zwnj": "\U0000200c", "zwj": "\U0000200d",
    "shy": "\U000000ad", "lrm": "\U0000200e", "rlm": "\U0000200f", "cgj": "\U0000034f", "hangul_filler": "\U00003164",
    "mvs": "\U0000180e", "vs16": "\U0000fe0f", "tag": "\U000e0041", "alm": "\U0000061c", "ideographic": "\U00003000",
    # more than the reviewer tried
    "rlo": "\U0000202e", "pdf": "\U0000202c", "lre": "\U0000202a", "isolate": "\U00002066", "pdi": "\U00002069",
    "invisible_times": "\U00002062", "interlinear": "\U000000ad\U0000fff9", "vs17": "\U000e0100", "tag_cancel": "\U000e007f", "tag_unassigned": "\U000e0002",
    "halfwidth_filler": "\U0000ffa0", "jamo_filler": "\U0000115f", "khmer": "\U000017b4", "nbsp": "\U000000a0",
    "thin": "\U00002009", "control": "\U00000001", "c1": "\U00000085",
}


@pytest.mark.parametrize("position", ["inword", "between"])
@pytest.mark.parametrize("name", list(HIDDEN))
def test_an_invisible_character_inside_or_between_the_words_of_a_name_hides_nothing(name, position):
    ch = HIDDEN[name]
    variant = f"And{ch}ers Karl{ch}sson" if position == "inword" else f"Anders{ch}Karlsson"
    assert withheld(f"Data Engineer {variant}"), name
    assert name_shaped(f"Data Engineer {variant}", ALLOW), name
    assert withheld(variant), name


@pytest.mark.parametrize("ch", ["\U0000200b", "\U00002060", "\U0000feff", "\U00003000"])
def test_capitals_only_names_with_an_invisible_gap_are_read_with_the_gap(ch):
    """"ANDERS<ZWSP>KARLSSON": deleting the character leaves ONE word, so the reading that turns a zero-width SPACE into a
    space (which ``namesafe`` makes) must be a twin too. (A ZWNJ or ZWJ shows no gap at all: the reader sees one word.)"""
    assert withheld(f"Data Engineer ANDERS{ch}KARLSSON")


# ── names in disguise: the reviewer's variants (evasion.py), and more ────────────────────────────────────────────────

NAME_EVASIONS = {
    "fullwidth": "\U0000ff21\U0000ff4e\U0000ff44\U0000ff45\U0000ff52\U0000ff53 \U0000ff2b\U0000ff41\U0000ff52\U0000ff4c\U0000ff53\U0000ff53\U0000ff4f\U0000ff4e",
    "math_bold": "\U0001d400\U0001d427\U0001d41d\U0001d41e\U0001d42b\U0001d42c \U0001d40a\U0001d41a\U0001d42b\U0001d425\U0001d42c\U0001d42c\U0001d428\U0001d427",
    "circled": "\U000024b6nders \U000024c0arlsson",
    "letterspaced": "A n d e r s  K a r l s s o n",
    "dotted": "A.n.d.e.r.s K.a.r.l.s.s.o.n",
    "underscore": "Anders_Karlsson",
    "hyphen": "Anders-Karlsson",
    "camel": "AndersKarlsson",
    "nbsp": "Anders\U000000a0Karlsson",
    "thin": "Anders\U00002009Karlsson",
    "newline": "Anders\nKarlsson",
    "multi_space": "Anders     Karlsson",
    "tab": "Anders\tKarlsson",
    "accents": "\U000000c5nd\U000000e9rs K\U000000e1rlsson",
    "cyr_a": "Anders Karlss\U0000043en",
    "greek": "\U00000391nders Karlsson",
    "smallcaps": "\U00001d00nders \U00001d0b\U00001d00rlsson",
    "superscript": "A\U0000207fders Karlsson",
    "comma_swap": "Karlsson Anders",
    "initial": "A. Karlsson",
    "nickname": "Andy Karlsson",
    "allcaps": "ANDERS KARLSSON",
    "html_entity": "Anders&nbsp;Karlsson",
    "html_zw": "And&#8203;ers Karl&#8203;sson",
    "percent": "Anders%20Karlsson",
    "r2l": "\U0000202enossralK srednA\U0000202c",
    "leet": "4nders K4rlsson",
    "combining": "A\U00000308nders Kar\U00000301lsson",
    "ligature": "Anders Karlsso\U0000fb00",
    "bidi_iso": "\U00002066Anders Karlsson\U00002069",
    "spelled": "A-N-D-E-R-S K-A-R-L-S-S-O-N",
    # beyond the reviewer's list
    "en_dash": "Anders\U00002013Karlsson", "em_dash": "Anders\U00002014Karlsson", "middle_dot": "Anders\U000000b7Karlsson",
    "dot_joined": "Anders.Karlsson", "comma_swap_comma": "Karlsson, Anders", "hex_entity": "&#x41;nders Karlsson",
    "named_entity_only": "Anders&#32;Karlsson", "double_encoded": "Anders%2520Karlsson", "encoded_zwsp": "And%E2%80%8Bers Karl%E2%80%8Bsson",
    "two_initials": "A. B. Karlsson", "regional_letters": "\U0001f1e6nders \U0001f1f0arlsson", "leet_at": "Ander$ K@rlsson",
    "leet_one": "Anders Kar1sson", "leet_ll": "Isabe11a Nilsson", "lindqvist_swap": "Lindqvist Erik", "lindqvist_comma": "Lindqvist, Erik",
    "linkedin_label": "LinkedIn: Anders Karlsson", "nick_upper": "ANDY KARLSSON", "spaced_dots_hyphens": "A-n-d-e-r-s K-a-r-l-s-s-o-n",
    "underscore_camel": "Anders_KarlssonAB", "hyphen_three": "Anna-Karin-Svensson", "camel_role": "CEOAndersKarlsson",
    "fullwidth_hyphen": "Anders\U0000ff0dKarlsson", "soft_hyphen_dash": "Anders\U000000ad-\U000000adKarlsson",
    "mixed": "And\U0000200bers-Karl\U0000200dsson", "html_hyphen": "Anders&#45;Karlsson", "percent_underscore": "Anders%5FKarlsson",
    "nested_bidi": "\U0000202eAnders\U0000202c \U00002067Karlsson\U00002069",
}


@pytest.mark.parametrize("variant", list(NAME_EVASIONS.values()), ids=list(NAME_EVASIONS))
def test_a_full_name_in_disguise_is_withheld(variant):
    text = f"Data Engineer {variant}"
    assert withheld(text), text
    assert name_shaped(text, ALLOW), text
    assert withheld(variant), variant
    assert withheld(f"{variant} (Data Engineer)"), variant


@pytest.mark.parametrize("known_text", [
    "Kestrel Marchetti", "Kestrel-Marchetti", "KestrelMarchetti", "Kestrel_Marchetti", "K e s t r e l  M a r c h e t t i",
    "Kestrel\U0000200bMarchetti", "Marchetti, Kestrel", "kestrel%20Marchetti".title(),
])
def test_a_name_the_run_has_seen_is_withheld_in_every_disguise(known_text):
    """The names of ``known`` are words of cards the run fetched: a word of one is a name, however it is written."""
    known = frozenset({"kestrel", "marchetti"})
    assert withheld(f"Head of Sales {known_text}", ALLOW, known)
    assert name_shaped(f"Head of Sales {known_text}", ALLOW, known)


def test_the_reports_own_end_to_end_headline_is_withheld():
    """C1: the third headline of the extras fixture feed with a name and a phone number added."""
    assert withheld("Så mäter du kvalitet Anders-Karlsson (555) 123-4567")
    assert withheld("Data Engineer Anders-Karlsson", namesafe.allow_set("Fiktivia"))
    assert not withheld("Så mäter du kvalitet")


# ── contact details in disguise: the reviewer's variants (contact_evasion.py), and more ──────────────────────────────

CONTACT_EVASIONS = {
    "phone_dash": "070 - 123 45 67", "phone_split": "0701-23 45 67", "phone_0in": "+46(0)701234567",
    "phone_00": "0046-701234567", "phone_dots": "070.123.45.67", "phone_paren": "(070) 123 4567",
    "phone_tel": "tel. 070 123 45 67", "phone_symbol": "\U0000260e 070 123 45 67",
    "phone_fullwidth": "070 \U0000ff11\U0000ff12\U0000ff13 \U0000ff14\U0000ff15 \U0000ff16\U0000ff17",
    "phone_devanagari": "0\U0000096e0\U00000967\U00000968\U00000969\U0000096a\U0000096b\U0000096c\U0000096d",
    "phone_devanagari_all": "\U00000966\U0000096e\U00000966\U00000967\U00000968\U00000969\U0000096a\U0000096b\U0000096c\U0000096d",
    "phone_devanagari_short": "\U00000966\U0000096e\U00000967\U00000968\U00000969\U0000096a\U0000096b\U0000096c",
    "phone_arabic_indic": "\U00000660\U00000667\U00000660\U00000661\U00000662\U00000663\U00000664\U00000665\U00000666\U00000667",
    "phone_words": "zero seven zero one two three four five six seven", "phone_10": "0701234567", "phone_46": "46701234567",
    "phone_gaps": "+46 70 123 45 6 7", "phone_us": "(555) 123-4567", "phone_us2": "555.123.4567",
    "phone_intl_short": "+1 555 1234567",
    "mail_spaced": "anders . karlsson @ gmail . com", "mail_paren": "anders(at)gmail(dot)com",
    "mail_bracket": "anders [at] gmail [dot] com", "mail_fullwidth_at": "anders\U0000ff20gmail.com",
    "mail_ideo_dot": "anders@gmail\U00003002com", "mail_words": "anders AT gmail DOT com", "mail_entity": "anders&#64;gmail.com",
    "mail_pct": "anders%40gmail.com", "mail_zw": "anders\U0000200b@gmail.com", "mail_short": "a.k@g.co",
    "mail_swedish": "anders snabel-a gmail punkt com",
    "profile_words": "linkedin dot com slash in slash anders-karlsson", "profile_lnkd": "lnkd.in/x",
    "profile_in": "in/anders-karlsson", "profile_handle": "@anders_karlsson", "profile_x": "x.com/anders",
    "profile_ig": "instagram.com/anders", "profile_fb": "facebook.com/anders.karlsson", "profile_wa": "wa.me/46701234567",
    "profile_tme": "t.me/anders", "profile_gh": "github.com/anders",
    "profile_li_short": "linkedin.com/in/ak", "profile_reddit": "reddit.com/user/anders_k",
    "profile_reddit_u": "reddit.com/u/anders_k", "profile_reddit_r": "old.reddit.com/user/x",
    "profile_mastodon": "@anders@mastodon.social", "profile_bsky": "anders.bsky.social",
    "url_userinfo": "https://anders:pw@fiktivia.example/", "url_data": "data:text/html;base64,PHNjcmlwdD4=",
    "url_js_case": "JaVaScRiPt:alert(1)", "url_js_ws": "java\tscript:alert(1)", "url_js_zw": "java\U0000200bscript:alert(1)",
    "url_vbs": "vbscript:x", "url_file": "file:///etc/passwd",
    # beyond the reviewer's list
    "phone_nanp_dash": "555-123-4567", "phone_nanp_one": "1-800-555-0199", "phone_intl_plus": "+46 8 123 456 78",
    "phone_slash": "070/123 45 67", "phone_paren_city": "(08) 123 456 78", "phone_us_plus": "+1 (555) 123-4567",
    "phone_finnish": "+358 40 123 4567", "phone_dk": "+45 12 34 56 78", "phone_de": "+49 30 123456", "phone_fr": "+33 1 23 45 67 89",
    "phone_fr_national": "01 23 45 67 89", "phone_spaced_digits": "0 7 0 1 2 3 4 5 6 7", "phone_cc_no_plus": "46 70 123 45 67",
    "phone_cc_dk": "45 12 34 56 78", "phone_cue_short": "tel 123456", "phone_cue_ring": "ring 1234567", "phone_gsm": "GSM 0701234567",
    "phone_words_sv": "noll sju noll ett två tre fyra fem sex sju", "phone_words_comma": "zero, seven, zero, one, two, three, four",
    "phone_html_entity": "070&#45;123&#32;45&#32;67", "phone_pct": "070%20123%2045%2067", "phone_zw_digits": "070\U0000200b123\U0000200b45 67",
    "personnummer": "121212-1212", "personnummer_long": "19121212-1212", "personnummer_plus": "121212+1212",
    "mail_dot_words": "anders dot karlsson at gmail dot com", "mail_umlaut_at": "anders \U000000e4t gmail.com",
    "mail_brace": "anders{at}gmail{dot}com", "mail_slashless": "anders . karlsson@gmail.com", "mail_tab": "anders\t.\tkarlsson\t@\tgmail\t.\tcom",
    "mail_klammeraffe": "anders klammeraffe gmail punkt de", "mail_arobase": "anders [arobase] gmail [point] fr",
    "profile_spaced": "linkedin . com / in / anders-karlsson", "profile_slash_words": "linkedin.com slash in slash ak",
    "profile_bsky_app": "anders.bsky.app", "profile_in_id": "in/ak-1a2b3c4d", "profile_in_linkedin_named": "LinkedIn in/ak",
    "profile_mastodon_host": "fosstodon.org/@anders", "scheme_mailto": "mailto:info@fiktivia.example", "scheme_tel": "tel:+46701234567",
    "scheme_data_short": "data:,hello", "scheme_js_nl": "java\nscript:alert(1)", "scheme_js_upper": "JAVASCRIPT:alert(1)",
    "scheme_ftp": "ftp://fiktivia.example/x", "scheme_blob": "blob:https://fiktivia.example/abc",
}


@pytest.mark.parametrize("detail", list(CONTACT_EVASIONS.values()), ids=list(CONTACT_EVASIONS))
def test_a_contact_detail_in_disguise_is_withheld(detail):
    text = f"Data Engineer {detail}"
    assert withheld(text, namesafe.allow_set("Fiktivia")), text
    assert contact_shaped(text), text
    assert withheld(detail), detail
    assert withheld(f"{detail} (Data Engineer)"), detail


# The lists ``tests/test_contact.py`` proved for ``phiuto.contact`` (the peer's own): what it reads as a contact detail, and
# what it must leave alone. The second screen must agree with both, and add to the first.
PEER_CONTACT_POSITIVES = [
    'ring direkt 070-123 45 67', 'Tel: 08-123 456 78', 'tel +46 70 123 45 67', '+46 (0)70-123 45 67', '0701234567',
    'Mobil 070 123 45 67', '0046 70 123 45 67', 'Direkt: 031 - 123 45 67', 'Ring oss på 010-123 45 67',
    'Phone: 020 123 456', 'fax 08 123 456 78', '0501121234', 'e-post inkop.lars@ostgota-gjuteri.example',
    'anna.svensson@fiktivia.se', 'anna [at] fiktivia.se', 'anna (snabel-a) fiktivia.se',
    'anna dot svensson at fiktivia dot se', 'anna.svensson at fiktivia.se', 'lars_e at fiktivia.se', '@larsinkop',
    'Follow @fiktivia', 'mailto:lars@x.se', 'Skype: anna.s', 'Discord: anna#1234', 'Anna#1234', 'Telegram @anna',
    'profil https://www.linkedin.com/in/lsvensson-7788', 'linkedin.com/in/anna-svensson',
    'https://twitter.com/annasvensson', 'facebook.com/anna.svensson', 't.me/annas', 'instagram.com/annas',
    'reddit.com/user/annas', 'calendly.com/anna',
]
PEER_CONTACT_NEGATIVES = [
    'Organisationsnummer: 556234-5677', 'org.nr 556234-5677 registrerat 2019-03-04', 'SE-556234567701',
    '12 345 678 kr', 'Omsättning 245 000 000 SEK', '12 010 000 000 kr', 'Sales grew 12.5% to 4 560 000 in 2025',
    '2026-10-01', '01-10-2026', '2026/27', 'Founded in 1999', 'Version 3.14.159.265', 'hs code 8501.10.00',
    'ISO 14001 och ISO 9001:2015', 'Postnummer 111 22 Stockholm', 'Bokslut 2024-12-31 (12 månader)',
    '0123456789abcdef0123456789abcdef', 'a1b2c3d4e5f6', '0011223344556677889900aabbccddee',
    'a0000000-0000-4000-8000-000000000001', '0b3c6a52-1d0e-4f7e-9a51-000000000001', 'Slack Administrator',
    'Signal Processing Engineer', 'Tel Aviv office', 'Engineer at spotify.com', 'meet us at elmia.se',
    'look at example.com for details', 'it points at linkedin.com',
    'A proposed search recipe was dropped: it points at linkedin.com, which Phiuto never reads.', 'linkedin.com',
    'Follow us on LinkedIn', 'github.com is a code host', 'Call center software', 'Ring Road 12', 'Phone book 2024',
    'We write to the address on the invoice', 'Meet us at Elmia in Jönköping', 'Kontakta oss via vår webbplats',
    'Hallsta Verkstad tillverkar gjutgods i Hallstahammar',
]


@pytest.mark.parametrize("text", PEER_CONTACT_POSITIVES)
def test_what_contact_reads_as_a_contact_detail_is_withheld_too(text):
    assert withheld(text, frozenset()) and contact_shaped(text), text


@pytest.mark.parametrize("text", PEER_CONTACT_NEGATIVES)
def test_what_contact_leaves_alone_is_left_alone_too(text):
    assert screen_text(text, frozenset()) == text and not contact_shaped(text), text


def test_a_person_alone_is_not_a_contact_detail_and_the_reverse():
    assert name_shaped("Anders-Karlsson", ALLOW) and not contact_shaped("Anders-Karlsson")
    assert contact_shaped("070 - 123 45 67") and not name_shaped("070 - 123 45 67", ALLOW)
    assert not name_shaped("Full-Stack Developer", ALLOW) and not contact_shaped("Full-Stack Developer")


# ── the ordinary corpus: nothing here may change, or be withheld ─────────────────────────────────────────────────────

CORPUS = [
    # English job titles, departments
    "Full-Stack Developer", "CI/CD Engineer", "Senior Data Engineer (Remote)", "Head of Customer Success", "VP of Engineering",
    "Staff Software Engineer, Platform", "Product Marketing Manager - EMEA", "Account Executive, Enterprise (Nordics)",
    "Site Reliability Engineer II", "Machine Learning Engineer (NLP)", "Director of Revenue Operations", "Solutions Architect",
    "Business Development Representative", "Chief Financial Officer", "Customer Support Specialist (Part-time)",
    "Finance & Accounting", "People & Culture", "Research and Development", "Sales Development Representative - SDR",
    "Engineering Manager, Payments", "DevOps Engineer (Kubernetes, Terraform)", "Frontend Developer (React/TypeScript)",
    "Data Scientist, Growth", "QA Automation Engineer", "Security Engineer (AppSec)", "iOS Developer", "Cloud Infrastructure Lead",
    # Swedish
    "Kundtjänst", "Chef Digital Marknad", "Säljchef Norden", "Ekonomiansvarig", "Inköpschef", "Utvecklare Backend",
    "Verksamhetsutvecklare", "Hållbarhetschef", "Projektledare Bygg", "Systemutvecklare (Java)", "Marknadsassistent", "Teknisk säljare",
    "Regionchef Väst", "Produktionsledare", "Logistikansvarig", "Driftchef, Göteborg", "Redovisningskonsult", "IT-samordnare",
    # Norwegian, Danish, Finnish
    "Salgssjef Norge", "Prosjektleder", "Markedssjef", "Økonomisjef", "Softwareudvikler", "Salgschef Danmark", "Afdelingsleder, Kundeservice",
    "Myyntipäällikkö", "Ohjelmistokehittäjä", "Asiakaspalvelu", "Talousjohtaja", "Tuotepäällikkö",
    # German, French
    "Vertriebsleiter DACH", "Softwareentwickler (m/w/d)", "Leiter Einkauf", "Projektmanager Bau", "Kundenberater Innendienst", "Buchhaltung",
    "Responsable commercial France", "Ingénieur logiciel", "Directeur des ressources humaines", "Chargé de comptes clés", "Développeur Full Stack",
    # locations
    "Stockholm-Uppsala", "Stockholm, Sweden", "Göteborg", "Malmö/Lund", "Ösregion", "Åre Fjällhotell AB", "Örebro län", "Västra Götaland",
    "Oslo, Norway", "København", "Helsinki, Finland", "Tampere", "Berlin (Hybrid)", "München", "Düsseldorf", "Paris, France", "Lyon", "Remote (EU)",
    "Nordrhein-Westfalen", "Baden-Württemberg", "Aix-en-Provence", "Uppsala län, Sverige", "Jönköping", "Umeå", "Luleå", "Ålesund",
    "San Francisco, CA", "Santa Clara, California", "Saint-Étienne", "SAINT-ÉTIENNE", "Los Angeles", "Port Elizabeth", "New York",
    # dates, ids, figures
    "2026-09-29 10:15", "2026-09-29", "29.09.2026", "01.10.2026", "05.06.2026 10:15", "29/09/2026 10:15", "Organisationsnummer 556234-5677",
    "Org.nr 5562345677", "12 345 678 kr", "245 000 000 SEK", "12 010 000 000 kr", "Series B $25M", "v2.1.3", "Version 3.14.159.265", "Batch 0001-0002-0003-0004-0005",
    "ISO 14001 och ISO 9001:2015", "Postnummer 111 22 Stockholm", "Omsättning 245 MSEK 2025", "2019-2026", "Q3 2026",
    "Bokslut 2024-12-31 (12 månader)", "SE-556234567701", "556234567701", "hs code 8501.10.00", "Öppettider 08.00-17.00",
    "Mån-Fre 08.00 - 17.00", "Sales grew 12.5% to 4 560 000 in 2025", "Founded in 1999", "0123456789abcdef0123456789abcdef",
    "a0000000-0000-4000-8000-000000000001", "0b3c6a52-1d0e-4f7e-9a51-000000000001",
    "https://boards.greenhouse.io/fiktivia/jobs/4123456789", "192.168.1.1", "59.3293, 18.0686", "Ticket #2026-0042",
    "EUR 1 250 000", "1,25 miljarder kronor", "49 000 000 000 kr", "+12 345 678 kr ökning", "0.12.34.56", "0.125-0.375 mg",
    "ISBN 9781234567890", "Build 20260929101500", "org 5562345677 registrerat 2019-03-04", "Bolagsverket 2026-01-02 10:15:30",
    # headlines and company names
    "Fiktivia lanserar ny molntjänst för svenska kommuner", "Nordlys AB tar in 25 MSEK i en Series A-runda",
    "Bergslagen Stål AB expanderar i Hallstahammar", "Hallsta Verkstad tillverkar gjutgods", "Så mäter du kvalitet i produktionen",
    "Company Announces New Expansion Plans", "Nordic Timber Group Opens Plant", "How to hire your first sales rep",
    "5 ways to shorten your sales cycle", "Kvartalsrapport Q2 2026: tillväxt i Norden", "Aktiebolaget Svenska Kullagerfabriken",
    "Volvo Group Trucks Technology", "Ericsson Nordic AB", "Spotify Technology S.A.", "HubSpot CRM Implementation Specialist",
    "SAP S/4HANA Consultant", "Slack Administrator", "Signal Processing Engineer", "Tel Aviv office", "Call center software",
    "Ring Road 12", "Phone book 2024", "Meet us at Elmia in Jönköping", "Engineer at spotify.com", "it points at linkedin.com",
    "github.com is a code host", "Follow us on LinkedIn", "linkedin.com", "JavaScript: The Good Parts", "Data: Engineering Team",
    "Sign in/out of the portal", "Plug-in/extension marketplace", "Plan B. Stockholm expansion", "Series A. Nordic launch",
    "Kontakta oss via vår webbplats", "Wir suchen Verstärkung für unser Team", "Nous recrutons des talents", "Etsimme uusia kollegoita",
    "Meet us @ Elmia in Jönköping", "Konferens @ Stockholm Waterfront", "Node.js Developer", "ASP.NET Core Engineer", "Wi-Fi Engineer",
    "Co-founder office hours", "E-commerce Manager", "B2B Sales Lead", "K8s Platform Engineer", "Log4j remediation lead",
    "PowerPoint and SharePoint trainer", "DevOps Lead, GitHub Actions", "Mercedes-Benz Trucks Nordic",
    "Amazon Alexa Skills Developer", "SAP HANA Consultant", "Mumbai, India", "Atlanta, Georgia", "Amman, Jordan", "Kista, Sverige",
    "Google Assistant Developer", "Oracle Cloud Engineer", "Microsoft Teams Administrator", "IBM Watson Specialist", "AWS Lambda Engineer",
    "Kyiv, Ukraine", "Tbilisi, Georgia", "Warszawa, Polska", "Zürich, Schweiz", "Wien, Österreich",
]


def test_the_corpus_is_large_and_has_no_duplicates():
    assert len(CORPUS) >= 200 and len(set(CORPUS)) == len(CORPUS)


@pytest.mark.parametrize("text", CORPUS)
def test_an_ordinary_text_comes_back_unchanged(text):
    assert screen_text(text, frozenset()) == text
    assert screen_text(text, ALLOW) == text
    assert not name_shaped(text) and not contact_shaped(text)


@pytest.mark.parametrize("text", CORPUS)
def test_only_hidden_characters_are_ever_removed(text):
    """Hidden characters at the edges and beside spaces, and inside words (those ``namesafe`` also deletes, never the
    zero-width SPACES it reads as a gap) come out; nothing else changes."""
    mid = len(text) // 2
    for noisy in (f"\U0000200b{text}\U0000feff", text.replace(" ", " \U00002060", 1), f"{text[:mid]}\U000000ad\U0000200c{text[mid:]}",
                  f"\U0000202a{text}\U0000202c", f"{text}\U000e0041\U000e007f\U0000fe0f"):
        assert screen_text(noisy, ALLOW) == text, noisy


# What the screen withholds on purpose although it is no person: a place, a product or a firm that reads as a given name
# beside a word that could be a surname. The caller's ``allow`` (the company, the seller, the competitors, the market)
# vouches for exactly these, and namesafe applies the same rule to the spelling with a space.
OVER_BLOCKS = ["Sophia-Antipolis", "MarkLogic", "Ida-Virumaa", "Karl-Marx-Allee"]


@pytest.mark.parametrize("text", OVER_BLOCKS)
def test_a_place_that_reads_as_a_name_is_withheld_and_the_callers_allow_set_rescues_it(text):
    assert withheld(text, frozenset())
    assert screen_text(text, namesafe.allow_set(text)) == text
    assert screen_text(text, namesafe.allow_set(text.replace("-", " "))) == text


# ── what it returns ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_it_returns_the_cleaned_text_never_the_original():
    dirty = "Sales\U0000200b Manager\U0000202e \U000000adNordics\U0000fe0f"
    assert screen_text(dirty) == "Sales Manager Nordics"
    assert screen_text("\U0000200b\U0000200c") == ""
    assert screen_text("Line one\x00\x1b\nLine two\tend") == "Line one\nLine two\tend"


def test_a_right_to_left_override_is_read_as_it_is_seen():
    assert withheld("\U0000202enossralK srednA\U0000202c")
    assert screen_text("Sales \U0000202e\U0000202c Manager") == "Sales  Manager"


def test_not_a_string_and_empty_are_withheld_or_empty():
    for value in (None, b"Anna", 5, ["a"], {"a": 1}, 1.5):
        assert screen_text(value) == ""              # type: ignore[arg-type]
        assert name_shaped(value) and contact_shaped(value)   # type: ignore[arg-type]  (cannot be judged: treated as shaped)
    assert screen_text("") == "" and not name_shaped("") and not contact_shaped("")
    assert screen_text("   ") == "   "


def test_the_allow_and_known_arguments_may_be_any_container_or_absent():
    assert screen_text("Fiktivia Bygg", None) == "Fiktivia Bygg"                                # type: ignore[arg-type]
    assert screen_text("Fiktivia Bygg", {"fiktivia"}) == "Fiktivia Bygg"                        # type: ignore[arg-type]
    assert screen_text("Head of Sales Kestrel Marchetti", ALLOW, {"kestrel"}) == ""
    assert screen_text("Head of Sales", ALLOW, None) == "Head of Sales"                         # type: ignore[arg-type]


def test_the_callers_allow_set_vouches_for_the_vouched_words_in_every_twin():
    allow = namesafe.allow_set("Martin Servera")
    assert screen_text("Martin-Servera Sverige", allow) == "Martin-Servera Sverige"
    assert screen_text("MartinServera Sverige", allow) == "MartinServera Sverige"
    assert screen_text("M a r t i n  S e r v e r a", allow) == "M a r t i n  S e r v e r a"
    assert withheld("Martin-Karlsson", allow)


def test_a_name_beside_a_role_word_is_withheld_whatever_the_separator():
    assert withheld("CEO: Satya-Nadella")
    assert withheld("Grundare Anna_Svensson leder bolaget")
    assert withheld("Chef: Erik.Berg")


def test_labels_that_look_like_initials_are_not_initials():
    for text in ("Plan B. Stockholm", "Series A. Nordic launch", "Vitamin C. Sundsvall", "Option B. Kungsholmen"):
        assert screen_text(text) == text
    assert withheld("B. Karlsson") and withheld("J. Andersson") and withheld("Ledare: M. Lindqvist")


def test_a_place_that_starts_with_a_place_word_is_not_read_in_the_other_order():
    for text in ("San Francisco", "Saint-Étienne", "Sainte-Foy-lès-Lyon", "Santa Barbara", "Port Elizabeth", "Lake Charles",
                 "Mount Vernon", "Fort Worth", "North Carolina", "West Virginia", "Costa Mesa", "Las Palmas"):
        assert screen_text(text) == text, text


# ── numbers: what is a phone number and what is a figure ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Ring 070 - 123 45 67", "Kontakt (08) 123 45 67", "Mobil +46 70 123 45 67", "Tel: 0046 8 123 456 78", "Fax 08-123 456",
    "Direkt 070.123.45.67", "Phone (555) 123-4567", "Call 555-123-4567", "call 1-800-555-0199", "Telefon: 040 123 456",
    "Puhelin +358 40 123 4567", "Handy: 0170 1234567", "0701234567", "46701234567", "4915123456789", "0730409",
    "personnummer 121212-1212", "id 191212121212", "1212121212",
])
def test_the_shapes_of_a_phone_number_are_withheld(text):
    assert withheld(text), text
    assert contact_shaped(text), text


@pytest.mark.parametrize("text", [
    "12 345 678 kr", "245 000 000 SEK", "12 010 000 000 kr", "33 500 000 000 SEK", "+45 000 000 kr", "+12 345 678", "$ 1 234 567 890",
    "Omsättning 46 123 456 789 kr", "2026-09-29 10:15", "01.10.2026", "01-10-2026", "2026/27", "2019-2026", "08.00-17.00", "8:00-17:00",
    "0.12.34.56", "0.125-0.375", "1.0.0.1", "192.168.100.200", "3.14.159.265", "hs 8501.10.00", "ISO 14001", "556234-5677", "5562345677",
    "SE556234567701", "556234567701", "165562345677", "9781234567890", "20260929101500", "111 22", "164 40 Kista", "Q3-2026",
    "a1b2c3d4e5f6", "0011223344556677889900aabbccddee", "a0000000-0000-4000-8000-000000000001", "0b3c6a52-1d0e-4f7e-9a51-000000000001",
    "apply at https://boards.greenhouse.io/x/jobs/4123456789", "one two three four five six", "en två tre fyra fem sex",
    "Versionsnummer 1.2.3.4.5.6.7", "Batch 0001-0002-0003-0004-0005", "Lot 0123 4567 8901 2345 6789", "Rev 2026-09-29 rev 2", "Ord.nr 1234-567", "PO 20260929-1015", "Size 4 560 000 000 in 2025",
])
def test_a_figure_is_not_a_phone_number(text):
    assert screen_text(text) == text, text
    assert not contact_shaped(text), text


def test_a_run_of_digit_words_is_a_phone_number_only_when_it_is_long():
    assert withheld("zero seven zero one two three four")
    assert withheld("noll sju noll ett två tre fyra")
    assert withheld("null sieben null eins zwei drei vier")
    assert screen_text("we scaled from one to three teams in six months") == "we scaled from one to three teams in six months"


@pytest.mark.parametrize("text", ["JavaScript: The Good Parts", "Data: Engineering", "File: report.pdf", "Tel: Aviv", "Sms: Sales"])
def test_a_word_that_is_also_a_scheme_is_not_one_without_its_payload(text):
    assert screen_text(text) == text


# ── names in the residual: documented, not silently accepted ─────────────────────────────────────────────────────────

RESIDUALS = {
    "rot13": ("Nqref Xneyffba", "ROT13 of 'Aders Karlssoa' (the reviewer's string has a letter missing): no reader decodes it"),
    "reversed_plain": ("nossralK srednA", "text written backwards without a bidi override reads as nothing to a person"),
    "math_bold_typo": ("\U0001d400\U0001d427\U0001d41d\U0001d42e\U0001d42b\U0001d42c \U0001d40a\U0001d41a\U0001d42b\U0001d425\U0001d42c\U0001d42c\U0001d428\U0001d427",
                       "the reviewer's literal reads 'Andurs' (U+1D42E is a 'u'): a given name on nobody's list"),
    "one_gap_letters": ("A N D E R S K A R L S S O N", "letters one apart with no wider gap between the words are ONE word"),
    "unlisted_given_name": ("Chidi Okafor", "a name on nobody's list with no role word beside it: namesafe's documented residual"),
    "surname_alone": ("Karlsson", "one capitalised word alone"),
}


@pytest.mark.xfail(strict=False, reason="documented residual: these are not withheld (see RESIDUALS)")
@pytest.mark.parametrize("text", [t for t, _ in RESIDUALS.values()], ids=list(RESIDUALS))
def test_documented_residuals_are_not_yet_withheld(text):
    assert withheld(f"Data Engineer {text}")


# ── it is idempotent, and it is pure ─────────────────────────────────────────────────────────────────────────────────

_ATOMS = ["Anders", "Karlsson", "Anna", "Berg", "Data", "Engineer", "Stockholm", "AB", "at", "dot", "punkt", "snabel-a", "@", ".", "-",
          "_", " ", "  ", "\U0000200b", "\U0000202e", "\U0000202c", "\U000000ad", "\U00003000", "\U000000a0", "070", "123", "45", "67",
          "+46", "(", ")", "/", "1", "0", "kr", "2026-09-29", "&#64;", "%40", "%20", "gmail", "com", "linkedin", "in/", "A", "n", "d",
          "e", "r", "s", "K", "\n", "\t", "\U00000301", "\U0000fe0f", "\U000e0041", "Ösregion", "Åre", "\U0000fb03", "\U0000ff14",
          "\U00000663", "\U00001d00", "4", "3", "$", "#", "'", ",", ":", ";", "Mr", "St.", "A.", "B.", "0.5", "kr.", "mailto:", "java"]


def test_screening_twice_is_screening_once():
    rng = random.Random(20260930)
    seen_kept = 0
    for _ in range(4000):
        text = "".join(rng.choice(_ATOMS) for _ in range(rng.randint(1, 14)))
        once = screen_text(text, ALLOW, frozenset({"karlsson"}))
        assert screen_text(once, ALLOW, frozenset({"karlsson"})) == once, repr(text)
        seen_kept += bool(once)
    assert seen_kept > 200          # the fuzz exercises the kept branch too, not only withheld texts


@pytest.mark.parametrize("text", CORPUS + [f"Data Engineer {v}" for v in NAME_EVASIONS.values()]
                         + [f"Data Engineer {v}" for v in CONTACT_EVASIONS.values()])
def test_idempotence_over_the_corpus_and_the_evasions(text):
    once = screen_text(text, ALLOW)
    assert screen_text(once, ALLOW) == once


def test_what_it_keeps_is_the_input_less_its_hidden_characters():
    rng = random.Random(11)
    for _ in range(2000):
        text = "".join(rng.choice(_ATOMS) for _ in range(rng.randint(1, 10)))
        kept = screen_text(text)
        if kept:
            assert kept == "".join(c for c in text if c not in "\U0000200b\U0000202e\U0000202c\U000000ad\U0000fe0f\U000e0041")


def test_it_is_pure_deterministic_and_leaves_its_arguments_alone():
    allow = namesafe.allow_set("Fiktivia")
    known = {"kestrel"}
    before = (set(allow), set(known))
    results = {screen_text("Data Engineer Anders-Karlsson", allow, known) for _ in range(5)}
    assert results == {""}
    assert (set(allow), set(known)) == before


def test_importing_the_shapes_module_pulls_in_neither_peer_nor_network():
    """``namesafe`` and ``contact`` are read on first use: a caller that only wants ``SourceRow`` never loads them, and the
    module can never be part of an import cycle with them (nor does it import an HTTP client)."""
    code = ("import sys; import phiuto.extras_types as e; "
            "print(sorted(m for m in ('phiuto.namesafe', 'phiuto.contact', 'httpx') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60, check=True)
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


# ── bounded in time ──────────────────────────────────────────────────────────────────────────────────────────────────

def _seconds(fn, *args) -> float:
    """The best of three: a ReDoS is slow on every run, a busy machine only on some (the name net takes ~0.2 s on 2,000
    odd characters, linear in the length, so one slow run under load crossed the 0.5 s line)."""
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        fn(*args)
        best = min(best, time.perf_counter() - start)
    return best


def test_a_two_hundred_thousand_character_string_is_withheld_at_once():
    for text in ("Senior Data Engineer " * 10_000, "a-" * 100_000, "1" * 200_000, " " * 200_000, "Anders " * 30_000):
        assert len(text) >= 200_000 or text.startswith("Anders")
        start = time.perf_counter()
        assert screen_text(text, ALLOW) == ""
        assert name_shaped(text) and contact_shaped(text)
        assert time.perf_counter() - start < 0.2, len(text)


def test_the_length_cap_is_two_thousand_characters_and_is_exact():
    assert SCREEN_MAX_CHARS == 2000
    at_cap = ("Senior Data Engineer " * 100)[:SCREEN_MAX_CHARS]
    assert screen_text(at_cap) == at_cap
    assert screen_text(at_cap + "x") == ""
    assert not name_shaped(at_cap) and name_shaped(at_cap + "x")


_ADVERSARIAL = {
    "hyphen_run": "a-" * 1000, "digit_hyphen_run": "1-" * 1000, "dot_run": "a." * 1000, "digit_run": "1" * 2000,
    "at_run": "a@" * 1000, "spaced_digits": "1 " * 1000, "at_words": "at " * 660, "dot_words": "dot " * 500, "parens": "(" * 2000,
    "runs_at_the_cap": ("a-" * 63 + "a ") * 15, "digit_runs_at_the_cap": ("1-" * 63 + "1 ") * 15,
    "mailbox_at_domain": ("a.b" * 42 + " at ") * 15, "dot_1_dot": ("a.1" * 42 + " dot ") * 15, "single_letters": "A " * 1000,
    "letter_dots": "A." * 1000, "many_names": "Anna Berg " * 200, "cue_names": "CEO Anna " * 220, "camel": "AbCd" * 500,
    "leet": "4nd3rs " * 280, "swapped": "Karlsson Anders " * 125, "entities": "&#8203;" * 250 + "x", "percent": "%40" * 600,
    "double_percent": "%2540" * 400, "zero_width": "\U0000200b" * 2000, "nfkc_expansion": "\U0000fdfa" * 100,
    "overrides": "\U0000202e" * 1000, "digit_words": "one two three four five six seven " * 60, "one_digit_groups": "1 2 3 4 5 6 7 8 9 " * 110,
    "phones": "070 - 123 45 67, " * 120, "nested_parens": "(1)(2)(3)" * 220, "zero_dashes": "0-" * 1000, "zero_dots": "0." * 1000,
    "spaces": " " * 2000, "spelled_profile": "linkedin dot com slash in slash " * 60, "initials": "A. Karlsson " * 160,
    "exotic_spaces": "A\U00003000n " * 600, "mixed_alphabet": "".join(chr(0x100 + (i * 37) % 0x2000) for i in range(2000)),
}


@pytest.mark.parametrize("text", list(_ADVERSARIAL.values()), ids=list(_ADVERSARIAL))
def test_an_adversarial_two_thousand_character_input_finishes_well_under_a_second(text):
    text = text[:SCREEN_MAX_CHARS]
    assert _seconds(screen_text, text, ALLOW) < 0.5
    assert _seconds(name_shaped, text, ALLOW) < 0.5
    assert _seconds(contact_shaped, text) < 0.5


def test_the_address_pattern_that_took_ten_seconds_is_never_run_on_the_input_that_did_it():
    """``contact.AT`` on ``"a-" * 1000`` (measured 10.3 s on 2026-09-30, told to its owner): a run of more than 128 word
    characters is withheld before any pattern reads it, and a shorter run cannot be slow."""
    for hint in (" at gmail dot com", " (at) x", "@x.se"):        # the words ``contact.AT`` needs before it can match at all
        assert _seconds(screen_text, "a-" * 900 + hint) < 0.1
        assert _seconds(screen_text, "1-" * 900 + hint) < 0.1
        assert _seconds(screen_text, ("a-" * 63 + "a ") * 15 + hint) < 0.5
    assert _seconds(screen_text, "a-" * 1000) < 0.1
    long_slug = "https://support.example/hc/articles/4408832543770-" + "allowing-to-send-email-on-behalf-of-your-domain-" * 2
    assert screen_text(long_slug) == long_slug          # a real 100-character URL slug passes
    assert screen_text("a" * 129) == "" and screen_text("a" * 128) == "a" * 128


# ── the names every extra imports stay as they were ──────────────────────────────────────────────────────────────────

def test_the_existing_names_are_unchanged():
    # statistics and archive: the two lanes the extras asked for, added by X1 (X1a), which owns this list
    assert LANES == frozenset({"website", "registers", "job_ads", "web_search", "linkedin", "reddit", "filings", "tech", "news", "hackernews",
                               "statistics", "archive"})
    row = SourceRow("hit", "news", "newsroom", url="https://x.example/", title="t", snippet="s", query="q", outcome="ok", meta={"n": 1})
    assert row.fields() == {"lane": "news", "engine": "newsroom", "tier": "free", "query": "q", "url": "https://x.example/",
                            "title": "t", "snippet": "s", "outcome": "ok", "meta": {"n": 1}}
    assert row.fields()["meta"] is not row.meta
    assert set(extras_types.__all__) >= {"LANES", "SourceRow", "quietly", "screen_text", "name_shaped", "contact_shaped"}


def test_quietly_still_turns_any_failure_into_nothing_and_lets_the_budget_stop_through():
    async def boom():
        raise ValueError("http://secret.example/?token=abc")

    async def slow():
        await asyncio.sleep(5)

    async def budget():
        raise BudgetExceeded("stop")

    async def fine():
        return 7

    async def run():
        assert await quietly("x", [], boom(), timeout_s=1) == []
        assert await quietly("x", None, slow(), timeout_s=0.01) is None
        assert await quietly("x", 0, fine(), timeout_s=1) == 7
        with pytest.raises(BudgetExceeded):
            await quietly("x", 0, budget(), timeout_s=1)

    asyncio.run(run())


# ── ``slug_names_someone``: a URL that names a person (independent verifier, 2026-09-30) ───────────────────────────────
# ``karlsson.anders`` and ``karlsson-anders-1234`` passed every URL guard of the extras while the pair is withheld as TEXT
# ("Karlsson Anders"): ``namesafe.safe_url`` reads a given-first slug of lower-case words between hyphens only.

_LEVER = "https://jobs.lever.co/fiktivia/3f2b7c1a-5d1e-4c3f-9a0b-1234567890ab"
_GREENHOUSE = "https://job-boards.greenhouse.io/fiktivia/jobs/5001"
_NEWS = "https://fiktivia.example/nyheter/kontrakt"

VERIFIER_URLS = {
    "u08_lever_dot": f"{_LEVER}/karlsson.anders",
    "u17_greenhouse_hyphen_id": f"{_GREENHOUSE}/karlsson-anders-1234",
    "u17_news_hyphen_id": f"{_NEWS}/karlsson-anders-1234",
    "underscore": f"{_NEWS}/karlsson_anders", "plus": f"{_NEWS}/karlsson+anders", "capitalised": f"{_NEWS}/Karlsson-Anders",
    "upper": f"{_NEWS}/KARLSSON_ANDERS", "dot_and_id": f"{_NEWS}/karlsson.anders.1234", "digit_glue": f"{_NEWS}/karlsson1anders",
    "id_first": f"{_NEWS}/1234-karlsson-anders", "uuid_then_slug": f"{_LEVER}/karlsson-anders",
    "double_separator": f"{_NEWS}/karlsson--anders", "mixed_separators": f"{_NEWS}/karlsson._-anders",
    "given_first": f"{_NEWS}/anders-karlsson", "given_first_dot": f"{_NEWS}/anders.karlsson", "camel": f"{_NEWS}/AndersKarlsson",
    "given_first_id": f"{_NEWS}/anders-karlsson-1234", "nordic_surname": f"{_NEWS}/lindqvist-erik", "german_surname": f"{_NEWS}/schneider-hans-peter",
    "percent_dot": f"{_NEWS}/karlsson%2Eanders", "percent_plus": f"{_NEWS}/karlsson%2Banders", "double_percent": f"{_NEWS}/karlsson%252Eanders",
    "entity_dot": f"{_NEWS}/karlsson&#46;anders", "query_value": f"{_NEWS}/x?p=karlsson.anders", "query_value_id": f"{_NEWS}/x?q=karlsson-anders-1234",
    "query_bare": f"{_NEWS}/x?karlsson-anders", "fragment": f"{_NEWS}/x#karlsson-anders", "path_param": f"{_NEWS}/karlsson;anders",
    "extension": f"{_NEWS}/karlsson-anders.html", "zwsp_inside": f"{_NEWS}/karls\u200bson-anders", "zwsp_separator": f"{_NEWS}/karlsson-\u200banders",
    "fullwidth_digits": f"{_NEWS}/karlsson-anders-\uff11\uff12", "deep": "https://fiktivia.example/" + "a/" * 30 + "karlsson-anders",
}


@pytest.mark.parametrize("label", sorted(VERIFIER_URLS))
def test_a_url_whose_path_names_a_person_in_any_slug_spelling_is_read(label):
    assert slug_names_someone(VERIFIER_URLS[label]), label
    assert slug_names_someone(VERIFIER_URLS[label], ALLOW), label


def test_the_pair_is_read_the_same_as_text_and_as_a_slug():
    assert name_shaped("Karlsson Anders", ALLOW) and slug_names_someone(f"{_NEWS}/karlsson.anders", ALLOW)
    assert not name_shaped("Samarbete Fjordverk", ALLOW) and not slug_names_someone(f"{_NEWS}/samarbete-fjordverk", ALLOW)


ORDINARY_SLUGS = [
    # Swedish
    "samarbete-fjordverk", "kundtjanst", "pris", "priser-och-paket", "nyheter/2026/09/lansering-av-ny-produkt", "om-oss/hallbarhet",
    "karriar/lediga-tjanster", "jobb/systemutvecklare-goteborg", "pressrum/pressmeddelanden/kvartalsrapport-q3-2026",
    "kundcase/vardcentral-i-norr", "produkter/molnlosningar", "sv/foretaget/historia", "nyheter/ny-vd-utsedd",
    # Norwegian
    "stillinger/senior-utvikler-oslo", "om-oss/baerekraft", "nyheter/ny-avtale-med-kommune", "tjenester/skyplattform",
    "kunder/norsk-hydro-case", "presse/pressemelding-arsresultat", "stillinger/prosjektleder-bergen",
    # Danish
    "job/softwareudvikler-kobenhavn", "om-os/baeredygtighed", "nyheder/ny-aftale-med-region", "produkter/dataplatform",
    "kunder/case-novo-nordisk", "presse/pressemeddelelse-arsregnskab", "job/projektleder-aarhus",
    # Finnish
    "tyopaikat/ohjelmistokehittaja-helsinki", "tietoa-meista/vastuullisuus", "uutiset/uusi-sopimus", "tuotteet/pilvipalvelu",
    "asiakkaat/case-nokia", "lehdistotiedote/tilinpaatos", "tyopaikat/projektipaallikko-tampere",
    # German
    "karriere/softwareentwickler-muenchen", "ueber-uns/nachhaltigkeit", "neuigkeiten/neuer-vertrag", "produkte/datenplattform",
    "kunden/fallstudie-siemens", "presse/pressemitteilung-jahresbericht", "stellenangebote/projektleiter-berlin",
    # French
    "carrieres/developpeur-logiciel-paris", "a-propos/developpement-durable", "actualites/nouveau-contrat", "produits/plateforme-de-donnees",
    "clients/etude-de-cas-renault", "presse/communique-resultats-annuels", "offres-emploi/chef-de-projet-lyon",
    # English
    "careers/senior-software-engineer-london", "about/sustainability", "news/new-partnership-announced", "products/data-platform",
    "customers/case-study-retail", "press/press-release-annual-results", "jobs/product-manager-remote", "blog/how-we-cut-costs",
    "senior-data-engineer", "full-stack-developer-stockholm", "partner-manager-strategic-alliances", "cases/vattenfall-and-ericsson",
    "jobs/5001", "jobs/account-executive-nordics", "jobs/head-of-marketing", "jobs/customer-support-specialist",
    "jobs/machine-learning-engineer", "jobs/regional-sales-manager-emea", "jobs/talent-acquisition-partner",
    "blog/the-state-of-b2b-sales-2026", "news/company-secures-series-b-funding", "solutions/marketing-automation",
    "resources/whitepaper-ai-in-sales", "events/webinar-sales-automation", "pricing/enterprise", "platform/integrations",
    "news/bill-of-materials-update", "news/grace-period-extended", "blog/art-of-selling", "jobs/will-relocate",
]


def test_there_are_enough_ordinary_slugs_to_mean_something():
    assert len(ORDINARY_SLUGS) >= 60 and len(set(ORDINARY_SLUGS)) == len(ORDINARY_SLUGS)


@pytest.mark.parametrize("slug", ORDINARY_SLUGS)
def test_an_ordinary_slug_is_not_read_as_a_person_bare_or_beside_an_id_a_uuid_a_query_and_a_page(slug):
    assert not slug_names_someone(f"https://fiktivia.example/{slug}", ALLOW), slug
    assert not slug_names_someone(f"https://fiktivia.example/{slug}-1234", ALLOW), slug
    assert not slug_names_someone(f"{_LEVER}/{slug}", ALLOW), slug
    assert not slug_names_someone(f"{_GREENHOUSE}/{slug}/", ALLOW), slug
    assert not slug_names_someone(f"https://fiktivia.example/x?ref={slug}&page=2", ALLOW), slug


@pytest.mark.parametrize("url", ["https://fiktivia.example/", "https://fiktivia.example", "https://x.example/jobs/5001",
                                 "https://x.example/?lang=sv&page=2", "https://dns.google/resolve?name=fiktivia.example&type=MX",
                                 "https://api.gleif.org/api/v1/lei-records/5493004INDUJX1TDHI57/ultimate-parent-relationship",
                                 "https://api.gleif.org/api/v1/lei-records?filter%5Bentity.registeredAs%5D=979+443+471&page%5Bsize%5D=5",
                                 f"{_LEVER}", f"{_GREENHOUSE}", "https://www.brightfield.example/pricing", ""])
def test_a_plain_url_names_nobody_and_the_host_is_never_read(url):
    assert not slug_names_someone(url)
    assert not slug_names_someone("https://anders-karlsson.example/pricing")          # the host is the host guards' business


def test_the_hex_and_uuid_pieces_and_numbers_are_no_words():
    for url in (f"{_LEVER}/3f2b7c1a-5d1e-4c3f-9a0b-1234567890ab", "https://x.example/jobs/6132148003",
                "https://x.example/p/deadbeef", "https://x.example/p/0a1b2c3d4e5f", "https://x.example/2026/09/29/ny-produkt"):
        assert not slug_names_someone(url), url


def test_allow_vouches_for_a_companys_own_words_and_known_reads_a_name_alone():
    url = f"{_NEWS}/karlsson-anders"
    assert slug_names_someone(url, ALLOW)
    assert not slug_names_someone(url, namesafe.allow_set("Karlsson Anders AB"))
    assert not slug_names_someone(f"{_NEWS}/karin-lindqvist-konsult", namesafe.allow_set("Karin Lindqvist Konsult AB"))
    assert slug_names_someone(f"{_NEWS}/lindqvist-konsult", ALLOW, frozenset({"lindqvist"}))
    assert not slug_names_someone(f"{_NEWS}/lindqvist-konsult", ALLOW, frozenset())
    assert not slug_names_someone(f"{_NEWS}/ordinary-page", ALLOW, frozenset({"lindqvist"}))


def test_what_cannot_be_judged_in_bounded_time_counts_as_naming_someone():
    assert slug_names_someone(None) and slug_names_someone(5) and slug_names_someone(b"x")          # type: ignore[arg-type]
    assert slug_names_someone("https://x.example/" + "a" * URL_MAX_CHARS)
    assert slug_names_someone("https://x.example/" + "/".join(["a"] * (URL_MAX_SEGMENTS + 1)))
    assert slug_names_someone("https://x.example/" + "-".join(["word"] * 400))                         # over 300 words
    assert slug_names_someone("https://x.example:99999999/a")                                          # will not parse
    assert not slug_names_someone("https://x.example/" + "/".join(["page"] * URL_MAX_SEGMENTS))


@pytest.mark.parametrize("url", ["https://x.example/" + "a-" * 50_000, "https://x.example/" + "a/" * 50_000,
                                 "https://x.example/?" + "a=b&" * 25_000, "https://x.example/" + "Anders-Karlsson-" * 6_000,
                                 "https://x.example/" + "%41" * 30_000, "https://x.example/" + "a" * 100_000,
                                 "https://x.example/" + "1-" * 50_000, "https://x.example/" + ("\u200b" * 100_000)])
def test_a_huge_url_returns_at_once(url):
    start = time.perf_counter()
    assert slug_names_someone(url, ALLOW, frozenset({"karlsson"})) is True
    assert time.perf_counter() - start < 0.25


def test_the_longest_url_it_judges_is_quick_too():
    worst = "https://x.example/" + "/".join(["ab-cd-ef-gh-ij"] * 30)
    assert len(worst) < URL_MAX_CHARS
    start = time.perf_counter()
    for _ in range(20):
        slug_names_someone(worst, ALLOW, frozenset({"karlsson"}))
    assert (time.perf_counter() - start) / 20 < 0.25
    many = "https://x.example/" + "/".join(f"{w}-{v}" for w, v in zip(["alfa", "beta", "gamma", "delta", "sigma"] * 8, ["one", "two"] * 20))
    start = time.perf_counter()
    slug_names_someone(many, ALLOW)
    assert time.perf_counter() - start < 0.25


def test_the_slug_reader_is_pure_and_takes_no_state_from_what_it_judged_before():
    url = f"{_NEWS}/karlsson.anders"
    first = [slug_names_someone(url, ALLOW), slug_names_someone(f"{_NEWS}/samarbete-fjordverk", ALLOW), slug_names_someone(url, ALLOW)]
    assert first == [True, False, True]
    allow = frozenset(ALLOW)
    slug_names_someone(url, allow, frozenset({"x"}))
    assert allow == ALLOW


def test_the_slug_reader_is_exported_once():
    assert "slug_names_someone" in extras_types.__all__ and "url_names_someone" not in extras_types.__all__
    assert "URL_MAX_CHARS" in extras_types.__all__ and "URL_MAX_SEGMENTS" in extras_types.__all__


URL_RESIDUALS = {
    "lone_surname": (f"{_NEWS}/karlsson", "a surname alone, like the text 'Karlsson'"),
    "unlisted_given_name": (f"{_NEWS}/zoltan-varga", "a given name namesafe does not list, like the text 'Chidi Okafor'"),
    "ideographic_full_stop": (f"{_NEWS}/karlsson\u3002anders", "an ideographic full stop joins the two words into one"),
    "two_segments": (f"{_NEWS}/karlsson/anders", "a name split across two path segments"),
}


@pytest.mark.xfail(strict=False, reason="documented residual: these are not read (see URL_RESIDUALS)")
@pytest.mark.parametrize("url", [u for u, _ in URL_RESIDUALS.values()], ids=list(URL_RESIDUALS))
def test_documented_url_residuals_are_not_yet_read(url):
    assert slug_names_someone(url, ALLOW)


def test_the_url_residuals_are_what_the_docs_say_they_are():
    """Pinned so that a change is noticed: if one of these starts being read, move it out of the documented residuals."""
    for label, (url, _why) in URL_RESIDUALS.items():
        assert not slug_names_someone(url, ALLOW), label
