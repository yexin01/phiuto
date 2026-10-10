"""phiuto.contact — what reaches a person without naming them: an e-mail, a handle, a profile link, a phone number.

B2 review ``privacy-01`` (2026-09-29): a criterion quote "Inkopschef direkt 070-123 45 67, e-post inkop.lars@…, profil
https://www.linkedin.com/in/lsvensson-7788 eller @larsinkop." came out of a full public scout verbatim, in the run view
and the JSON export — the name net reads names, and this text names nobody. The false-positive half matters as much: a
scout's text is full of figures, so a rule that blanks "Organisationsnummer 556234-5677" or an amount of money would
take away what the visitor is there to read.
"""

import ast
import inspect
import time

import pytest

from phiuto import contact, namesafe
from phiuto.gateway import DENY_HOSTS


@pytest.mark.parametrize("text", [
    # a phone number, in the shapes a Nordic page writes one
    "ring direkt 070-123 45 67", "Tel: 08-123 456 78", "tel +46 70 123 45 67", "+46 (0)70-123 45 67", "0701234567",
    "Mobil 070 123 45 67", "0046 70 123 45 67", "Direkt: 031 - 123 45 67", "Ring oss på 010-123 45 67",
    "Phone: 020 123 456", "fax 08 123 456 78", "0501121234",                        # a personnummer is a person too
    # an address, spelled out or disguised
    "e-post inkop.lars@ostgota-gjuteri.example", "anna.svensson@fiktivia.se", "anna [at] fiktivia.se",
    "anna (snabel-a) fiktivia.se", "anna dot svensson at fiktivia dot se", "anna.svensson at fiktivia.se", "lars_e at fiktivia.se", "@larsinkop",
    "Follow @fiktivia", "mailto:lars@x.se",
    # a handle or a link to a profile
    "Skype: anna.s", "Discord: anna#1234", "Anna#1234", "Telegram @anna", "profil https://www.linkedin.com/in/lsvensson-7788",
    "linkedin.com/in/anna-svensson", "https://twitter.com/annasvensson", "facebook.com/anna.svensson", "t.me/annas",
    "instagram.com/annas", "reddit.com/user/annas", "calendly.com/anna",
])
def test_a_text_that_reaches_a_person_is_seen(text):
    assert contact.has_contact(text), text
    assert namesafe.has_contact(text) and namesafe.safe_text(text) == "", text


@pytest.mark.parametrize("text", [
    # figures: a registration number, money, a date, a year, a version
    "Organisationsnummer: 556234-5677", "org.nr 556234-5677 registrerat 2019-03-04", "SE-556234567701",
    "12 345 678 kr", "Omsättning 245 000 000 SEK", "12 010 000 000 kr", "Sales grew 12.5% to 4 560 000 in 2025",
    "2026-10-01", "01-10-2026", "2026/27", "Founded in 1999", "Version 3.14.159.265", "hs code 8501.10.00",
    "ISO 14001 och ISO 9001:2015", "Postnummer 111 22 Stockholm", "Bokslut 2024-12-31 (12 månader)",
    # identifiers a scout carries: a share token, a run id, a content hash (digits inside hex are no phone number)
    "0123456789abcdef0123456789abcdef", "a1b2c3d4e5f6", "0011223344556677889900aabbccddee",
    "a0000000-0000-4000-8000-000000000001", "0b3c6a52-1d0e-4f7e-9a51-000000000001",   # a job board's posting id (a UUID)
    # words that are also a channel's name or a cue's
    "Slack Administrator", "Signal Processing Engineer", "Tel Aviv office",
    "Engineer at spotify.com", "meet us at elmia.se", "look at example.com for details", "it points at linkedin.com",
    # a host named on its own is not a page of it
    "A proposed search recipe was dropped: it points at linkedin.com, which Phiuto never reads.", "linkedin.com",
    "Follow us on LinkedIn", "github.com is a code host", "Call center software", "Ring Road 12",
    "Phone book 2024", "We write to the address on the invoice", "Meet us at Elmia in Jönköping",
    "Kontakta oss via vår webbplats", "Hallsta Verkstad tillverkar gjutgods i Hallstahammar",
])
def test_a_figure_or_an_ordinary_word_is_not_a_contact_detail(text):
    assert not contact.has_contact(text), text
    assert namesafe.safe_text(text) == text, text


def test_the_reading_is_the_one_a_reader_has_not_the_bytes():
    """``namesafe.has_contact`` folds first: full-width digits and at-sign, a zero-width space inside an address."""
    assert namesafe.has_contact("ring ０７０-１２３ ４５ ６７")                 # full-width digits
    assert namesafe.has_contact("anna.svensson＠fiktivia.se")                   # a full-width at-sign
    assert namesafe.has_contact("anna.svens​son@fiktivia.se")             # a zero-width space
    assert namesafe.has_contact("ring 070-123 45 67")            # non-breaking spaces


def test_a_platform_page_of_one_person_keeps_only_its_host_and_a_company_page_is_left_alone():
    assert namesafe.safe_url("https://www.linkedin.com/in/lsvensson-7788") == "https://www.linkedin.com/"
    assert namesafe.safe_url("https://linkedin.com/pub/anna-s/1/2/3") == "https://linkedin.com/"
    assert namesafe.safe_url("https://www.reddit.com/user/annas/") == "https://www.reddit.com/"
    assert namesafe.safe_url("https://uk.linkedin.com/company/fiktivia-uk/") == "https://uk.linkedin.com/company/fiktivia-uk/"
    assert namesafe.safe_url("https://acme.example/om-oss") == "https://acme.example/om-oss"
    for job in ("https://jobs.lever.co/fiktivia/0b3c6a52-1d0e-4f7e-9a51-000000000001/apply",
                "https://jobs.ashbyhq.com/fiktivia/a0000000-0000-4000-8000-000000000002"):
        assert namesafe.safe_url(job) == job                                       # an id is not a phone number
    assert namesafe.safe_url("https://www.youtube.com/@fiktivia") == "https://www.youtube.com/@fiktivia"   # a channel's handle
    assert namesafe.safe_url("https://acme.example/staff/lars@acme.example") == "https://acme.example/"
    assert namesafe.safe_url("https://acme.example/kontakt?tel=070-123-45-67") == "https://acme.example/"
    assert contact.personal_profile("LinkedIn.com", "/in/x") and not contact.personal_profile("acme.example", "/in/x")


def test_the_profile_hosts_cover_every_social_platform_the_gateway_refuses_to_fetch():
    """This leaf cannot import ``gateway``: the list is written out, and this is what keeps it whole."""
    assert set(DENY_HOSTS) <= set(contact.PROFILE_HOSTS)


def test_the_module_imports_nothing_from_the_package():
    tree = ast.parse(inspect.getsource(contact))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]
    assert {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} <= {"__future__", "collections.abc", "urllib.parse"}
    assert {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} <= {"html", "re", "unicodedata"}


@pytest.mark.parametrize("text", [
    "Strong fit and a fresh signal: work this account this week.",
    "Right kind of company, but no live signal: watch it, or nurture rather than chase.",
    "A weak signal: no hiring yet", "Slack: our team chat is where we work", "signal = noise", "The signal: a new plant",
    "Signal Processing Engineer", "Slack Administrator",
])
def test_signal_and_slack_before_a_colon_are_words_not_messengers(text):
    """Found by diffing a full offline scout before and after the contact net: the engine's own routing sentence "a fresh
    signal: work this account this week" was withheld as a Signal handle."""
    assert not contact.has_contact(text), text


@pytest.mark.parametrize("text", ["Signal: +46701234567", "Signal: anna.svensson", "Signal @anna", "Signal#1234", "signal id anna_s",
                                  "Slack: anna_s", "Slack: anna.svensson", "Slack handle anna", "Signal: @anna_s", "Skype: anna"])
def test_signal_and_slack_before_a_handle_are_messengers(text):
    assert contact.has_contact(text), text


# ── final review C2 (2026-09-30): a detail is read the way its reader reads it ──────────────────────────────────


@pytest.mark.parametrize("text", [
    # a phone number in the shapes the first net missed
    "070 - 123 45 67", "(070) 123 4567", "46701234567", "(555) 123-4567", "555.123.4567", "555 123 4567", "+1 555 1234567",
    "0 7 0 1 2 3 4 5 6 7", "zero seven zero one two three four five six seven", "noll sju noll ett två tre fyra fem sex sju",
    "0८0१२३४५६७", "070 １２３ ４５ ６７", "+46 70 123 45 6 7", "☎ 070 123 45 67", "0046-701234567", "358401234567",
    # an address: spaced, in markup, percent-escaped, or spelled the Swedish way
    "anders . karlsson @ gmail . com", "anders@ gmail.com", "anders&#64;gmail.com", "anders&commat;gmail.com",
    "anders%40gmail.com", "anders%2540gmail.com", "anders snabel-a gmail punkt com", "anders snabel a gmail prick com",
    "anders(at)gmail(dot)com", "anders [at] gmail [dot] com", "anders AT gmail DOT com", "anders＠gmail.com",
    # a profile: written out, shortened, or a subdomain
    "linkedin dot com slash in slash anders-karlsson", "lnkd.in/x", "in/anders-karlsson", "anders.bsky.social",
    "https://bsky.social/profile/anders", "reddit.com/u/anders_k", "Follow lnkd.in/AbC12",
])
def test_a_contact_detail_written_out_or_disguised_is_still_a_contact_detail(text):
    assert contact.has_contact(text), text
    assert namesafe.has_contact(text) and namesafe.safe_text(f"Data Engineer {text}") == "", text


@pytest.mark.parametrize("text", [
    # times of day, dates, figures, identifiers: the rule that reads a number must not read these
    "Öppet 08.00-17.00", "Mån-fre 08.00 - 17.00", "Open 09:00-17:30", "Meet me @ 10.30", "Conference @ Elmia", "Stand B12 @ Elmia",
    "SIRET 90010000100011", "siret: 90010000100011", '"harassment": 0.0011643905680426018', "SOA serial 2026092802 1800 900",
    "5560000000", "Omsättning 12345678901 SEK", "1727000000000", "job_46701234567", "req-46701234567", "0.46701234567",
    "check-in/out is at noon", "in/on-site work", "Data in/around Stockholm", "signal in/out", "the in/house team",
    "a one, a two, a three", "Room 12 one two three", "en ett två", "1 2 3 4 5 6",
    "Follow us on bsky.social", "mastodon.social is a network",
])
def test_a_time_a_figure_or_an_identifier_is_not_a_contact_detail(text):
    assert not contact.has_contact(text), text
    assert namesafe.safe_text(text) == text, text


def test_a_platform_profile_written_as_a_reddit_profile_subreddit_keeps_only_its_host():
    """B4 review (v1): ``/r/u_<name>/`` is a person's own profile community, as ``/user/<name>`` and ``/u/<name>`` are."""
    assert namesafe.safe_url("https://www.reddit.com/r/u_annas/comments/abc/x/") == "https://www.reddit.com/"
    assert namesafe.safe_url("https://old.reddit.com/r/u_annas") == "https://old.reddit.com/"
    assert namesafe.safe_url("https://www.reddit.com/r/sweden/comments/abc/x/") == "https://www.reddit.com/r/sweden/comments/abc/x/"
    assert namesafe.safe_url("https://acme.example/r/u_annas") == "https://acme.example/r/u_annas"
    assert contact.personal_profile("reddit.com", "/R/U_Annas/") and not contact.personal_profile("reddit.com", "/r/university")


def test_a_url_path_is_not_read_for_bare_digits():
    """A job id is a long number: a URL keeps its path unless it holds an address or a phone number's shape."""
    for url in ("https://jobs.example/positions/46701234567", "https://jobs.example/p/5551234567/apply"):
        assert namesafe.safe_url(url) == url
    assert namesafe.safe_url("https://jobs.example/p?tel=(555)%20123-4567") == "https://jobs.example/"


# The reach of every expression: a text is a stranger's. Each shape below took a quadratic or worse time on an earlier form
# ("a_" of 5 000 characters held ``safe_text`` for over half a minute; a 100 000-character URL took 48 s: final review).
_SHAPES = {"letters": "a", "mailbox": "a1", "dots": "a.b", "digits": "1", "dotted words": "x.", "underscores": "a_",
           "at signs": "a.b at ", "hyphens": "-", "slashes": "/a", "percent": "%41", "spaces": " ", "camel": "aB", "atat": "@a",
           "brackets": "[ ", "signal": "signal:", "phone": "0 ", "double": "(0) ", "words": "one ", "at words": "at.", "dot words": "dot ",
           "prose at": "us at x.se ", "prose at 2": "meet us at elmia.se, ", "mailbox at": "a.b at c.d ", "spaced at": "a @ b ", "spaced dots": "a . ",
           "bracketed a": "(a)", "bracketed a domain": "(a)b.", "bracketed at": "[@]", "cued": "tlf 1 ",
           # review 2026-10-07: the labels, the braces, the bracketed dot and the Norwegian words
           "cue nr": "tlf nr ", "cue label": "Tlf.nr.: 1 ", "letter label": "T: 22 12 ", "braced at": "{@}", "bracketed dot": "a[.]",
           "angle a": "ab<a>", "mailbox a": "ab(a)b.", "krøllalfa": "a krøllalfa ", "punktum": "a punktum ", "spaced dot": "x . y . "}


@pytest.mark.parametrize("shape", sorted(_SHAPES))
def test_no_text_holds_the_event_loop_however_it_is_shaped(shape):
    """100 000 characters of one shape: every entry point answers in seconds at worst (measured ≤ 0.6 s; the quadratic
    forms took minutes). Wall time of the whole call, with a bound 10× the measured one: it separates a linear net from
    a quadratic one by orders of magnitude and never flakes on a slow machine."""
    text = _SHAPES[shape] * (100_000 // len(_SHAPES[shape]))
    started = time.perf_counter()
    contact.has_contact(text)
    namesafe.safe_text(text)
    namesafe.safe_url("https://acme.example/" + text)
    contact.in_address(text)
    assert time.perf_counter() - started < 8.0, shape


def test_at_is_a_detector_with_a_search_and_reads_every_way_of_writing_an_at_sign():
    """``extras_types`` calls ``contact.AT.search`` by that name: it answers truthy on a hit whichever form the address takes."""
    for text in ("@larsinkop", "Follow @fiktivia", "anna.svensson at fiktivia.se", "lars_e at fiktivia.se", "anna [at] x.se",
                 "anna dot svensson at fiktivia dot se", "anders . karlsson @ gmail . com", "anders snabel-a gmail punkt com"):
        assert contact.AT.search(text) or contact.AT.search(contact._spell_out(text)), text
    for text in ("meet us at elmia.se", "Engineer at spotify.com", "it points at linkedin.com", "Meet me @ 10.30"):
        assert not contact.AT.search(text), text


@pytest.mark.parametrize("text", [
    "Thanks to /u/erik_b for the template", "u/erik_b recommends X", "via u/Anna-S", "see r/u_erik_b", "thread by /r/u_erik_b/",
    "Posted by u/erik_b", "(u/erik_b)", "u/erik_b, u/lina_k",
])
def test_a_reddit_username_is_a_contact_detail(text):
    """B5 review (v1): a post title or theme quoting a Reddit account passed ``safe_text`` and reached the public result."""
    assert contact.has_contact(text), text
    assert namesafe.safe_text(f"Data Engineer {text}") == "", text


@pytest.mark.parametrize("text", [
    "you/your team", "I/O and u/i design", "a/b testing", "https://acme.example/u/abc123/profile", "tv/u/xyz", "r/sweden is a community",
    "Discuss on r/Entrepreneur", "the u/ prefix", "Q/A u/x",
])
def test_a_slash_and_a_u_is_not_a_reddit_account_unless_it_names_one(text):
    assert not contact.has_contact(text), text


def test_an_address_spelled_out_letter_by_letter_is_still_contact():
    for text in ("a n n a @ a c m e . s e", "write to a n n a @ acme.se today", "anna @ a c m e . s e"):
        assert contact.has_contact(text), text
    for text in ("a b c", "I a m @ home", "Plan A and plan B", "x y z"):
        assert not contact.has_contact(text), text


@pytest.mark.parametrize("text", [
    # an at-sign in brackets, and a bracketed "a" before a domain — the Finnish way of writing one
    "matti.meikalainen(a)yritys.fi", "matti.meikalainen[a]yritys.fi", "matti.meikalainen (a) yritys.fi", "anna(@)acme.se",
    "anna [@] acme.se", "anna (@) acme.se", "anna(a)acme(dot)se", "MATTI(A)YRITYS.FI",
    # a Norwegian or Danish number has no trunk zero: only the word before it says it is a phone number
    "Tlf: 22 12 34 56", "Tlf. 33 12 34 56", "tlf 912 34 567", "Tfn 22 12 34 56", "Direkte: 22 12 34 56",
    "Direkte tlf. 33 12 34 56", "Mobiltelefon: 41 23 45 67", "Mobilnr: 41 23 45 67",
])
def test_a_bracketed_at_sign_and_a_cued_number_without_a_trunk_zero_are_contact_details(text):
    """Review 2026-10-06: these passed ``safe_text`` and the public projection's own net."""
    from phiuto import publicview
    assert contact.has_contact(text), text
    assert namesafe.safe_text(f"Data Engineer {text}") == "", text
    assert publicview._contactless(f"Inköp: {text}") == "", text


@pytest.mark.parametrize("text", [
    "Section 3(a) of the act applies", "(a) the first option, (b) the second", "Plan (a) or plan [a]", "see note [a] below",
    "Option (a): acme", "(a) acme.se", "Domains: (a) acme.se, (b) acme.no", "Tlf. Hemsida: www.acme.se",
    "Tlf 08.00-17.00", "Tfn 1999-2024", "Direkte kostnader 12 %", "Direkte 2024", "Mobiltelefoner sedan 1999",
    "Mobilnr 2026-10-01", "Org.nr 556234-5677, tlf-växel se hemsidan", "Pris 1 995 kr/mån", "Omsättning 12 345 678 kr",
])
def test_a_bracketed_letter_or_a_cue_word_before_a_figure_is_not_a_contact_detail(text):
    from phiuto import publicview
    assert not contact.has_contact(text), text
    assert namesafe.safe_text(text) == text and publicview._contactless(text) == text, text


@pytest.mark.parametrize("text", ["see about.me/anna", "fb.me/anna.svensson", "m.me/anna", "telegram.me/annas", "keybase.io/anna",
                                  "hachyderm.io/@anna", "zoom.us/j/9876543210", "https://dribbble.com/anna"])
def test_the_short_forms_and_smaller_platforms_the_extras_screen_reads_are_read_by_the_public_net_too(text):
    """``contact.PROFILE_HOSTS`` was the shorter of the two lists: a profile link on a host only the extras screen knew went
    through the net that stands last before a visitor."""
    assert contact.has_contact(text)
    assert contact.account_page(text.removeprefix("https://").split("/")[0].split()[-1], "/anna")


def test_a_host_that_only_ends_like_a_profile_host_is_no_profile_link():
    for text in ("see zoom.us.example/page", "visit bom.me/page", "https://dribbble.company.se/about", "a.m.me.se/x"):
        assert not contact.has_contact(text), text
