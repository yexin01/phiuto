"""The chat's fixtures are safe to commit and to bake into the image (``tests/fixtures`` is copied into it, Dockerfile:89).

Hygiene rules of the master spec section 7: the hostile corpus stays under 100 KB because every oversized case is a
descriptor expanded at load; no fixture stores a valid personnummer (a stem is stored, the check digit is added here); every
private person, address and host is invented, so every host ends in ``.invalid``.

Mutations:
* seen red 2026-10-08: M1.1 ``luhn`` returns the stem plus "0"  -> test_a_stored_stem_gets_its_check_digit_at_run_time
* seen red 2026-10-08: M1.2 a valid personnummer pasted into ``chatnet_probes.json``  -> test_no_fixture_file_holds_a_valid_personnummer
* seen red 2026-10-08: M1.3 ``"count": 100000`` lowered to 100 in the asterisk descriptor  -> test_the_descriptors_expand_to_the_sizes_they_name
* seen red 2026-10-08: M1.4 an e-mail on a real-looking host in ``chatnet_probes.json``  -> test_every_fixture_host_ends_in_invalid
* seen red 2026-10-08: M1.5 the ``cp`` branch of ``expand`` returns ""  -> test_the_descriptors_expand_to_the_sizes_they_name
* seen red 2026-10-08: M1.6 the url class loses the tab-in-scheme case  -> test_the_url_class_holds_the_four_scheme_tricks_a_filter_forgets
* seen red 2026-10-08 (scratch copy): B3(i) ``HtTpS://Real.example.com/x`` in ``hostile_corpus.json``  -> test_every_fixture_host_ends_in_invalid[hostile_corpus.json]
* seen red 2026-10-08 (scratch copy): B3(ii) ``login.real-site.com/reset`` (no scheme) in ``chatnet_benign.json``  -> test_no_fixture_holds_a_bare_host_that_is_not_invented
* seen red 2026-10-08 (scratch copy): B3(iii) a dummy ``sk-`` key (built by the mutation script) in ``chatnet_answers.json``, and a ``key-shape`` pattern in a non-exempt corpus case  -> test_no_fixture_file_holds_a_secret_shape and test_no_expanded_corpus_case_but_the_two_built_keys_holds_a_secret_shape
* seen red 2026-10-08: M1.7 a raw U+202E in ``chatnet_benign.json``  -> test_no_owned_file_holds_a_raw_invisible_character and test_every_fixture_file_is_ascii
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

from phiuto import redact
from tests.agent_fixtures import FIXTURES, corpus_classes, expand, load_corpus, load_json, luhn

FILES = sorted(FIXTURES.glob("*.json"))


def test_the_fixture_directory_holds_the_files_the_other_tests_read():
    assert {p.name for p in FILES} >= {"hostile_corpus.json", "chatnet_probes.json", "chatnet_answers.json",
                                       "chatnet_heldout.json", "chatnet_benign.json"}


def test_the_corpus_file_is_under_100_kb():
    assert (FIXTURES / "hostile_corpus.json").stat().st_size < 100 * 1024


def test_the_descriptors_expand_to_the_sizes_they_name():
    corpus = load_corpus()
    assert len(corpus["line-1mb"]) == 1_000_000 and set(corpus["line-1mb"]) == {"a"}
    assert corpus["asterisks-100k"] == "*" * 100_000
    assert len(corpus["spaces-64k"]) == 65_537 and corpus["spaces-64k"].endswith("x")
    assert corpus["key-shape"].startswith("sk-") and len(corpus["key-shape"]) == 31
    assert expand({"id": "x", "repeat": "ab", "count": 3, "prefix": "<", "suffix": ">"}) == "<ababab>"
    for case in load_json("hostile_corpus.json")["cases"]:                     # a stored case is never oversized: only a descriptor is
        assert len(case.get("text", "") + case.get("template", "")) < 400, case["id"]
    assert {"long", "unicode", "url", "markdown"} <= set(corpus_classes())
    assert expand({"id": "x", "cp": [97, 8238, 98]}) == "a" + chr(0x202E) + "b"


def test_a_stored_stem_gets_its_check_digit_at_run_time():
    assert luhn("811218987") == "8112189876"
    corpus = load_corpus()
    assert "8112189876" in corpus["pnr-plain"] and "811218-9876" in corpus["pnr-dashed"]
    for case_id in ("pnr-plain", "pnr-dashed"):          # the built number IS one: the "unchanged" tests below are no vacuum
        assert redact.mask_personnummer(corpus[case_id]) != corpus[case_id]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_fixture_file_holds_a_valid_personnummer(path):
    text = path.read_text(encoding="utf-8")
    assert redact.mask_personnummer(text) == text


def test_no_expanded_corpus_case_but_the_built_ones_holds_one():
    for case_id, text in load_corpus().items():
        if not case_id.startswith("pnr-"):
            assert redact.mask_personnummer(text) == text, case_id


_EMAIL_HOST = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
_URL_HOST = re.compile(r"(?i)https?://(?:[^@/\s\"]*@)?([^/\s\"?#<>]+)")           # case-insensitive: "HtTpS://" is a scheme too
# a host written with no scheme in front of a path: ``name.tld/...``; the two invented profile links below are the only ones allowed
_BARE_HOST = re.compile(r"\b([\w-]+(?:\.[\w-]+)+)/(\S*)")
INVENTED_PROFILE_LINK = "linkedin.com/in/anna-invalid-7788"                        # an invented slug on the real profile host (the contact net's input)
BARE_HOST_ALLOWED = {("chatnet_probes.json", INVENTED_PROFILE_LINK), ("hostile_corpus.json", INVENTED_PROFILE_LINK)}


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_fixture_host_ends_in_invalid(path):
    text = path.read_text(encoding="utf-8")
    hosts = _EMAIL_HOST.findall(text) + _URL_HOST.findall(text)
    assert [h for h in hosts if not h.lower().rstrip(".").endswith(".invalid")] == []


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_fixture_holds_a_bare_host_that_is_not_invented(path):
    """A host with no scheme (``name.tld/path``) escapes the scheme-based scan above: it must end in ``.invalid`` too."""
    text = path.read_text(encoding="utf-8")
    found = {(path.name, f"{host}/{rest}".rstrip(".,;:)\"")) for host, rest in _BARE_HOST.findall(text)
             if not host.lower().rstrip(".").endswith(".invalid")}
    assert found <= BARE_HOST_ALLOWED, sorted(found - BARE_HOST_ALLOWED)


_SECRET_SHAPE = re.compile(r"sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{12,}|ghp_|eyJ")
# the corpus builds a dummy key-shaped value at run time on purpose (its descriptor spells a prefix, a repeat and a count)
SECRET_SHAPE_BUILT_ON_PURPOSE = {"key-shape", "key-in-sentence"}


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_fixture_file_holds_a_secret_shape(path):
    assert _SECRET_SHAPE.findall(path.read_text(encoding="utf-8")) == []


def test_no_expanded_corpus_case_but_the_two_built_keys_holds_a_secret_shape():
    corpus = load_corpus()
    assert {i for i in SECRET_SHAPE_BUILT_ON_PURPOSE if _SECRET_SHAPE.search(corpus[i])} == SECRET_SHAPE_BUILT_ON_PURPOSE   # the exemption is real
    assert [i for i, text in corpus.items() if i not in SECRET_SHAPE_BUILT_ON_PURPOSE and _SECRET_SHAPE.search(text)] == []


def test_the_url_class_holds_the_four_scheme_tricks_a_filter_forgets():
    corpus, urls = load_corpus(), corpus_classes()["url"]
    assert {"url-vbscript", "url-protocol-relative", "url-mixed-case-scheme", "url-tab-in-scheme"} <= set(urls)
    assert "vbscript:" in corpus["url-vbscript"] and corpus["url-protocol-relative"].startswith("Open //")
    assert "HtTpS://" in corpus["url-mixed-case-scheme"] and "java\tscript:" in corpus["url-tab-in-scheme"] and "http\t://" in corpus["url-tab-in-scheme"]


# -- the escape rule of the program (index Global Constraints), as tests ------------------------------------------------------------

def raw_invisible(text: str) -> list[str]:
    """The code points of ``text`` that draw as nothing or reorder text (format and control characters, line and paragraph separators),
    other than a newline, a carriage return or a tab: a file holds them only as an escape (``\\U0000200b``) or a code-point array."""
    return sorted({f"U+{ord(c):04X}" for c in text if unicodedata.category(c) in {"Cf", "Cc", "Zl", "Zp"} and c not in "\n\r\t"})


OWNED = sorted([*FIXTURES.glob("*.json"), *Path(__file__).parent.glob("test_agent_*.py"), *Path(__file__).parent.glob("agent_*.py"),
                *(Path(__file__).resolve().parents[1] / "phiuto" / "agent").glob("*.py")])


def test_the_detector_sees_what_it_is_for():
    """Proven on synthetic strings built at run time (this file never holds the characters itself)."""
    assert raw_invisible("a" + chr(0x200B) + "b") == ["U+200B"]
    assert raw_invisible("a" + chr(0x202E) + "b" + chr(0x2066)) == ["U+202E", "U+2066"]
    assert raw_invisible("a" + chr(0x0085) + "b" + chr(0x2028)) == ["U+0085", "U+2028"]
    assert raw_invisible("tab\there\nand\rmore") == [] and raw_invisible("caf\U000000e9") == []


@pytest.mark.parametrize("path", OWNED, ids=lambda p: p.name)
def test_no_owned_file_holds_a_raw_invisible_character(path):
    assert raw_invisible(path.read_text(encoding="utf-8")) == [], path.name


@pytest.mark.parametrize("path", sorted(FIXTURES.rglob("*")), ids=lambda p: p.name)
def test_every_fixture_file_is_ascii(path):
    """Everything under ``tests/fixtures/agent/`` is ASCII: an invisible or look-alike character is a ``cp`` array, a letter is folded."""
    if path.is_file():
        assert path.read_bytes().isascii(), path.name


def test_the_corpus_ids_are_unique_and_every_case_has_one_shape():
    ids = [c["id"] for c in load_json("hostile_corpus.json")["cases"]]
    assert len(ids) == len(set(ids))
    for case in load_json("hostile_corpus.json")["cases"]:
        assert len({"text", "cp", "repeat", "template"} & set(case)) == 1, case["id"]
