"""``redact.scrub`` guards the ledger as well as the logs — so it must not eat ordinary text.

Found by the store work: the first pattern had no left boundary, and every event message and run
extra passes through ``scrub``, so a criterion mentioning "risk-management" or a company on
``desk-solutions.example`` was silently corrupted in the record the client reads.
"""

import logging

import pytest

from phiuto.redact import REDACTED, install_log_scrubbing, scrub

CANARY = "sk-" + "proj-" + "A1b2C3d4" * 5      # built at runtime: the repo guard matches key-shaped literals


@pytest.mark.parametrize("text", [
    "risk-management policy", "desk-solutions.example", "https://task-force-nordic.example/x",
    "Disk-utrymme och flask-hantering", "ask-me-anything-about-reporting",
    "sk-byggentreprenad-i-norrland",           # a company slug: long, but no digit and no capital
    "SK-Gruppen AB, org.nr 556000-0000", "sk-short1",
])
def test_words_and_company_names_that_merely_contain_sk_dash_survive(text):
    assert scrub(text) == text


@pytest.mark.parametrize("text", [
    CANARY, f"Incorrect API key provided: {CANARY}.", f"({CANARY})", f"key={CANARY}&x=1", f"'{CANARY}'",
    "sk-" + "a1" * 12,                           # the shortest shape still treated as a key: 24 chars with digits
])
def test_a_real_key_shape_is_still_redacted_everywhere(text):
    cleaned = scrub(text)
    assert REDACTED in cleaned and CANARY[-12:] not in cleaned and "a1a1a1a1" not in cleaned


def test_a_key_glued_to_a_word_is_still_caught_by_position():
    """The left boundary must not become a way to smuggle a key past the scrubber."""
    assert CANARY[-12:] not in scrub(f"Authorization: Bearer x{CANARY}")
    assert CANARY[-12:] not in scrub(f"X-OpenAI-Key: x{CANARY}")


# ── the record factory: scrubbed AND still a record a handler can format ─────


@pytest.fixture
def factory():
    """``install_log_scrubbing`` wraps the process-wide record factory and has no uninstall; the
    original is put back so the rest of the session logs as it did before."""
    original = logging.getLogRecordFactory()
    install_log_scrubbing()
    try:
        yield logging.getLogRecordFactory()
    finally:
        logging.setLogRecordFactory(original)


def _record(factory, msg, args):
    return factory("uvicorn.access", logging.INFO, __file__, 1, msg, args, None)


def test_an_access_record_keeps_the_arguments_its_formatter_unpacks(factory):
    """uvicorn's ``AccessFormatter`` unpacks five values out of ``record.args``: with the args
    blanked, every request under ``uvicorn phiuto.server:app`` printed a "--- Logging error ---
    ValueError: not enough values to unpack" and no access line at all."""
    record = _record(factory, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:53", "GET", "/api/runs", "1.1", 200))
    client, method, path, version, status = record.args
    assert (client, method, path, version, status) == ("127.0.0.1:53", "GET", "/api/runs", "1.1", 200)
    assert record.getMessage() == '127.0.0.1:53 - "GET /api/runs HTTP/1.1" 200'


def test_a_key_carried_as_an_argument_is_scrubbed_where_it_sits(factory):
    record = _record(factory, "the key %s was refused for %s", (CANARY, "workspace-1"))
    assert CANARY not in record.getMessage() and REDACTED in record.getMessage()
    assert record.args[1] == "workspace-1", "the other arguments are untouched"


def test_a_credential_split_between_the_template_and_an_argument_is_still_scrubbed(factory):
    """Neither half is key-shaped on its own, so the structure-preserving form cannot catch it:
    the record falls back to one scrubbed message, which is what safety costs here."""
    record = _record(factory, "Authorization: Bearer %s", ("Zm9vYmFyYmF6cXV1eHF1dXg",))
    assert "Zm9vYmFy" not in record.getMessage() and record.args == ()


# the credentials of the 2026-10 vendors: nothing but "sk-" and Bearer used to be recognised (review int-02)
@pytest.mark.parametrize("leak, secret", [
    ("X-Treg-Token: " + "t" * 32, "t" * 32),
    ("TYPESAFE_API_KEY=" + "k" * 30, "k" * 30),
    ("Authorization: Basic " + "QWxhZGRpbjpvcGVuIHNlc2FtZQ==", "QWxhZGRpbjpvcGVuIHNlc2FtZQ"),
    ("Authorization: Token " + "z" * 24, "z" * 24),
    ('{"access_token": "' + "a" * 28 + '", "expires": 3600}', "a" * 28),
    ("client_secret=" + "c" * 26, "c" * 26),
    ("Set-Cookie: session=" + "s" * 30 + "; Path=/; HttpOnly", "s" * 30),
    ("Cookie: sid=" + "d" * 30, "d" * 30),
])
def test_the_credentials_of_the_integration_vendors_are_scrubbed(leak, secret):
    out = scrub(f"request failed: {leak}")
    assert secret not in out and "request failed" in out


def test_ordinary_text_that_mentions_these_words_is_left_alone():
    for text in ("We read the cookie policy of acme.se", "an api key is needed", "authorization of the board",
                 "access to the register", "Basic Industries AB"):
        assert scrub(text) == text


def test_a_cookie_longer_than_four_hundred_characters_is_scrubbed_to_its_end():
    secret_tail = "TAILOFTHESESSION"
    out = scrub("Cookie: " + "a" * 390 + "=" + "b" * 300 + secret_tail)
    assert secret_tail not in out and "bbbbbbbbbb" not in out


@pytest.mark.parametrize("text, secret", [
    ("proxy failed: http://admin:hunter2pass@proxy.internal:8080/", "hunter2pass"),  # guard:allow-secret (a fixture, not a credential)
    ("Authorization: Bearer%20abcdefghijkl123456", "abcdefghijkl123456"),
    ("GET /search?token=abcdef0123456789abcdef", "abcdef0123456789abcdef"),
    ("body password=hunter2hunter2 sent", "hunter2hunter2"),
    ("X-Subscription-Token: abcdef12345678", "abcdef12345678"),
    ("Ocp-Apim-Subscription-Key: abcdef12345678", "abcdef12345678"),
])
def test_a_credential_in_a_url_a_query_or_a_vendor_header_is_scrubbed(text, secret):
    assert secret not in scrub(text)


def test_a_url_without_a_password_is_left_alone():
    for text in ("https://acme.se/a?x=1&y=2", "http://acme.se:8080/path", "see https://user@acme.se/ and token=short"):
        assert scrub(text) == text
