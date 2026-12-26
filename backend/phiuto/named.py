"""Whether a text names somebody who asked to be erased, and the text without them.

An erasure is asked about twice. What is stored when it is made is searched for a name that is known; what a run writes
afterwards can only be asked of an index of hashes (``Store._held``). One rule serves both, so that nothing which goes out
of a stored result comes back with the next one:

* a text OFFERS every name it could spell (:func:`offered`), in its words and in the addresses it holds;
* each offered name is read in the few ways an entry may have been made from it (:func:`forms`), and it is the erased
  person when one of them is what their entry IS made from (:func:`entry`);
* who is found that way is cut out where they stand (:func:`without`).

A person is their given names, run together, and their surname. The marks on the letters, what stands between the given
names and, in a longer name, which comes first make no difference: "Åsa Öberg", "Asa Oberg", "Öberg, Åsa", "asa.oberg@" and
"/in/aasa-oeberg-1a2b" are one, and "Anna-Karin Berg" is "Annakarin Berg". Not "Anna Berg", who is not Anna Åberg; not
"Erika Berg", who has the letters of Erik Åberg; and not a surname written on into a longer word ("Anna Berglund"). A surname
that goes on after a space or a hyphen ("Anna Berg-Lind") does count as Anna Berg: it is often the same person after a
marriage. A trailing "s" cannot be told from a genitive, so "Marco Ferraris" counts as Marco Ferrari. Only an address that
runs a name together does not say where it is parted: "erikaberg@" may be either's, and counts for both. A record of a person
may give more names than they go by (:func:`recorded`); in a running text a middle name or an initial makes another name, and
is filed as well.

Pure functions over strings: no store, no network, no model.
"""

from __future__ import annotations

import functools
import html
import itertools
import json
import re
import types
import unicodedata
from bisect import bisect_left, bisect_right
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence
from urllib.parse import unquote, unquote_plus

from . import namesafe
from .htmltext import _INVISIBLE

ERASED_TEXT = "[erased on request]"
# Before a part of an address that is one name and nothing else ("li@"), when it is offered; and, once that name is known,
# before what its entry is made from (:func:`known`): the address does not say whether "par" is Pär
IN_ADDRESS = "@"
_NAME_WORDS = 8             # the longest name there is, in words ("Anna-Karin von Ek Öberg" is five),
_WORD_MAX = 40              # and in the letters of one of them

# ── one reading of a text ────────────────────────────────────────────────────
#
# An apostrophe and a hyphen are each written with several characters, and pages, phones and request forms pick
# differently: they are one character each wherever names are compared. A long dash is as often punctuation
_APOSTROPHES = re.compile("[\u2018\u2019\u201a\u201b\u2032\u02b9\u02bc\u00b4\u055a\u05f3\uff07]")
_DASHES = re.compile("[\u058a\u05be\u2010-\u2012\u2212\u30a0\ufe63\uff0d\uff1d]")        # and "ジャン＝ポール"
_LONG_DASHES = re.compile("[\u2013-\u2015\ufe58]")
_NOT_ONE_FORM = re.compile("|".join(one.pattern for one in (_APOSTROPHES, _DASHES, _INVISIBLE)))


def _one_form(text: str, long_dash: str = "-") -> str:
    """``text`` as names are compared: case and Unicode form folded, one apostrophe, one dash, and none of the characters
    nobody can see (a soft hyphen, a zero-width space: ``htmltext``'s). NFKC runs twice because casefolding can leave a
    string denormalised. A text that names are looked for in keeps a long dash apart (``long_dash``): "vd—Karin" is two
    words where "Anna-Karin" is one."""
    if text.isascii():
        return text.casefold()

    def plain(value: str) -> str:
        return _LONG_DASHES.sub(long_dash, _DASHES.sub("-", _APOSTROPHES.sub("'", value)))

    text = plain(_INVISIBLE.sub("", text))
    return plain(unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold()))


_read = functools.partial(_one_form, long_dash="\u2013")       # a text that names are looked for in

# Words can meet with nothing between them: at a footnote's number ("Karin Lindqvist¹"), where the elements of a page ran
# together ("VDKarin Lindqvist"), at a space nobody sees. Case and figures show where, and folding loses both, so such a
# text is read a second time, with a seam there. An inner capital can also stand in one name: "MaryAnn Smith" is not Ann
# Smith, nor "Sarah LeBlanc" Sarah Le. At such a seam a name may go on, and none begins there (:func:`_names_from`)
_SEAM, _INNER = "\x1f", "\x1e"
_TWIN = _SEAM * 2           # a small letter before a capital that begins no new name: the two may yet be one surname
_LAST_LETTERS = re.compile(r"[^\W\d_]+\Z")
# First halves of double names that are neither short nor on the list of given names: "RoseAnn", "AbdelKader"
_FIRST_HALVES = frozenset("abdel abdur billy bobby bonnie brook brooke brookl carrie connie debbie dolly donnie eddie fitz holly "
                          "jocel johnny kathy kimber laurie lynn patty penny polly ronnie rose saint sherry shelley tammy teddy "
                          "trish".split())


class _Kinds(dict[int, str]):
    """For ``str.translate``: "A" for a capital, "a" for a small letter, "c" for a letter of a script without case, "o" for
    any other, "1" for a figure and the like, "m" for a mark on a letter."""

    def __missing__(self, code: int) -> str:
        char = chr(code)
        kind = "A" if char.isupper() else "a" if char.islower() else "1" if char.isdigit() or char in "\u2122\u2120\u200b" \
            else "o" if char.isalpha() else "m" if unicodedata.category(char)[0] == "M" else " "
        # a letter from Hebrew on, not the second or third part of a Korean syllable; and Japan's signs for a long sound
        if kind == "o" and code >= 0x590 and not 0x1160 <= code < 0x1200 \
                and (unicodedata.category(char) == "Lo" or 0x3000 <= code < 0x3100 or char == "\uff70"):
            kind = "c"
        if code < 0x3000:               # not each of the ideographs a page may have
            self[code] = kind
        return kind


_KINDS = _Kinds()
# The last two: a Latin name written on to a script without case ("担当者Karin Lindqvist氏")
_WORDS_MEET = re.compile("(?<=[Aa]a)(?=A)|(?<=A)(?=Aa)|(?<=[Aaoc]{2})(?=1)|(?<=1)(?=A)|(?<=[Aa])(?=c)|(?<=c)(?=[Aa])")
# A line ends what stands on it, and so does a seam (:func:`_names_from`); an inner capital does not
_BREAKS = f"\n\r\v\f\x1c\x1d{_SEAM}\x85\u2028\u2029"
_BROKEN = re.compile(f"[{_BREAKS}]")


def _begins_a_name(written: str) -> bool:
    """Whether the letters that ``written`` ends in, before an inner capital, are the first of one name or word: a given name
    ("MaryAnn"), or a syllable or two ("DeAndre", "MacKenzie", "LiDAR")."""
    word = _LAST_LETTERS.search(written)
    return word is not None and word[0][0].isupper() and word[0].casefold() not in _BEFORE_A_NAME \
        and (len(word[0]) <= 3 or word[0].casefold() in _FIRST_HALVES or namesafe.is_given_name(word[0]))


def _seams(text: str) -> dict[int, str]:
    """Where in ``text`` as written two words meet with nothing between them, or may, and the seam to set there."""
    kinds, seams, begun = text.translate(_KINDS), {}, 0
    # a mark is part of its letter and hides no seam ("वर्मा¹", a decomposed "Lindé¹")
    places: Sequence[int] = range(len(kinds))
    if "m" in kinds:
        places, kinds = [at for at, kind in enumerate(kinds) if kind != "m"], kinds.replace("m", "")
    for i in (seam.start() for seam in _WORDS_MEET.finditer(kinds)):
        at, capital = places[i], kinds[i - 1] == "a" and kinds[i] == "A"
        inner = capital and _begins_a_name(unicodedata.normalize("NFC", text[max(begun, at - _WORD_MAX):at]))
        seams[at], begun = _INNER if inner else _TWIN if capital else _SEAM, at
    return seams


def _readings(text: str) -> Iterator[str]:
    """``text`` as names are looked for in it, and once more parted where words of it meet."""
    text = text.replace(_INNER, _SEAM)
    yield _read(text)
    if seams := _seams(text):
        yield _read("".join(seams.get(start, "") + text[start:end] for start, end in itertools.pairwise((0, *seams, len(text)))))


def fold(text: str) -> str:
    """Same person, different bytes: ``_one_form``, and runs of whitespace (a no-break space included) as one space."""
    return " ".join(_one_form(text).split())


def _folded_before(text: str) -> str:
    """How a name was folded before apostrophes, dashes and unseen characters were: an index entry made then still holds."""
    return " ".join(unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold()).split())


# Scripts that set no words apart, so that a name can begin and end inside what is written together: Thai, Lao, Burmese,
# Khmer, Japanese and Chinese
_NO_SPACES = "\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3005-\u30ff\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"
_RUN_ON = re.compile(f"[{_NO_SPACES}]")
_RUN_ON_MAX = 6             # and the letters of a name in one of them
# A form asks for one between the two names all the same, and so it is in Korean: "山田 太郎" is "山田太郎"
_ASKED_FOR = re.compile(f"(?<=[{_NO_SPACES}\uac00-\ud7a3]) (?=[{_NO_SPACES}\uac00-\ud7a3])")


# Titles that stand with a name and are nobody's own: before it, and the offices and degrees behind it as well
_OFFICES = frozenset("vd vvd ceo cfo coo cto cmo cio cpo cso chro phd msc".split())       # not "MBA": some are called Mba
_TITLES = _OFFICES | frozenset("dr prof professor docent doktor mr mrs ms herr frau fru".split())
_BEFORE_A_NAME = _TITLES | frozenset("av af by von vom van par tel mob".split())      # short words that may have run into it


def _comma_parts(folded: str) -> list[str]:
    """What the commas of a folded name set apart, less the titles at its end ("Karin Lindqvist, VD")."""
    parts = [part for part in map(str.strip, folded.split(",")) if part]
    while len(parts) > 1 and (len(parts) > 2 or " " in parts[0]) \
            and all(namesafe.fold(word) in namesafe.NO_NAME_ALONE for word in parts[-1].split()):
        parts.pop()
    return parts


def person_name(name: str) -> str:
    """A person's name as it is compared: folded, and said the usual way round. A register or a contact list writes
    "Lindqvist, Karin"; a title before the name or behind it is no part of it ("Dr. Karin Lindqvist, VD")."""
    folded = fold(name)
    if "," in folded:
        parts = _comma_parts(folded)
        if len(parts) > 1:
            parts[:2] = parts[1], parts[0]
        folded = " ".join(parts)
    words = folded.split(" ")
    while len(words) > 2 and words[0].rstrip(".") in _TITLES:
        del words[0]
    while len(words) > 2 and words[-1].rstrip(".") in _OFFICES:
        del words[-1]
    return _ASKED_FOR.sub("", " ".join(words))


_LETTERS_APART = re.compile(r"[^\W\d_][\W\d_]*[^\W\d_]")


def can_erase(name: str) -> bool:
    """Whether ``name`` can be told from the text around it. A single letter, a full stop, a legal form ("AB") or a title
    ("VD") on its own is in almost everything, and erasing "it" would take the seller's own work apart."""
    folded = person_name(name)
    return _LETTERS_APART.search(folded) is not None \
        and (" " in folded or namesafe.fold(folded) not in namesafe.NO_NAME_ALONE)


NAME_TOO_SHORT = ("Give the person's name as it is written, in full: at least two letters, and not only a company form "
                  "like \"AB\" or a title like \"VD\". Those are in almost every text, so they do not tell one person.")
NAME_NOT_ALONE = ("Give the person's name alone, first name first, for example \"Karin Lindqvist\": without a title, a "
                  "company, a telephone number or an address beside it. With them nothing stored would be found.")
# On folded text: what is in no name, and a dash with spaces around it
_BESIDE = re.compile("[()<>\\[\\]{}_/\\\\;@|&+*=#\"\u201c-\u201f\u00ab\u00bb\\d]|\\s-\\s|(?<!\\b\\w):|:(?!\\w)")


def refusal(name: str) -> str:
    """Why nobody can be erased by ``name``, as the person who asks is told; empty when they can. More than the name would
    erase nobody and say so in zeros: "Karin Lindqvist, inköpschef" is on no page, and "Berg Lund, Anna" cannot be told
    from it."""
    if not can_erase(name):
        return NAME_TOO_SHORT
    folded = fold(name)
    surname, *rest = _comma_parts(folded)
    several = " " in surname and surname.split()[0] not in _PARTICLES
    more = _BESIDE.search(folded) or len(rest) > 1 or (rest and several) or len(_name_words(folded)) > _NAME_WORDS
    return NAME_NOT_ALONE if more or not mentions(name, [person_name(name)]) else ""


def was_erased_from(text: str) -> bool:
    """Whether an erasure has taken a name out of ``text``: the index can no longer tell from what is left."""
    return ERASED_TEXT in text


# ── the words of a name ──────────────────────────────────────────────────────

# A mark belongs to the letter it is written on, and "\w" matches none: a Hindi name would end at each of its vowels. Only
# the blocks where a script has marks are read, since all of Unicode would cost every process 50 ms
_MARK_BLOCKS = ((0x300, 0x3100), (0xA000, 0xAC00), (0xFB00, 0xFE30), (0x10000, 0x12000), (0x16A00, 0x17000), (0x1E000, 0x1F000),
                (0xE0100, 0xE01F0))


def _marks() -> str:
    """The marks (Unicode category M), as a character class lists them."""
    codes = [code for low, high in _MARK_BLOCKS for code in range(low, high) if unicodedata.category(chr(code))[0] == "M"]
    runs = itertools.groupby(enumerate(codes), lambda at: at[1] - at[0])              # those that follow each other
    return "".join(f"{chr(run[0][1])}-{chr(run[-1][1])}" for run in (list(run) for _apart, run in runs))


_MARKS = _marks()
_WORD = f"[^\\W_]+(?:[{_MARKS}]+[^\\W_]*)*"
_WORDS = re.compile(_WORD)
# What a page may leave out, and the name stays: accents on Latin, Greek and Cyrillic letters, the vowels of Hebrew, Arabic
# and Syriac, the dot under a Devanagari letter, and what only picks a glyph or draws a word out. Any other mark is a vowel
# or half a letter: राम is not रमा, nor はな ばな
_LEFT_OUT = re.compile("[\u0300-\u036f\u0483-\u0489\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7\u0610-\u061a\u0640\u064b-\u065f\u0670"
                       "\u06d6-\u06ed\u0711\u0730-\u074a\u08ca-\u08ff\u093c\u180b-\u180f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20f0\ufb1e\ufe00-\ufe0f"
                       "\ufe20-\ufe2f\U000e0100-\U000e01ef]")
# How a letter with a mark is written without it: left out ("Asa Oberg"), or as two letters ("Soeren Moeller"). These have no
# decomposed form, or take two letters
_NO_MARK = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ł": "l", "þ": "th", "ð": "d", "ı": "i"})
_TWO_LETTERS = str.maketrans({"å": "aa", "ä": "ae", "æ": "ae", "ö": "oe", "ø": "oe", "ü": "ue"})
_MARKED = re.compile("[åäæöøü]")
_PAIR = re.compile("aa|ae|oe|ue")
_PAIRS_MAX = 4                      # pairs read both ways in one name: sixteen readings
# Letters that make a name long enough to be known however it stands: its order does not count then ("do an" is not An Do),
# and it is found inside a longer address
_LONG = 8
_TURNED_WORDS = 4           # the most words a name may have to be read from each of them on
# What a surname may begin with, written apart from the rest or not: "von Ek", "McDonald", "Al-Hassan", "van 't Hof"
_PARTICLES = frozenset("aan abd abu af al av ben bin da dal de del della den der des di dos du el het ibn in int la le mac mc "
                       "op opt t te ten ter uit van vant vom von zu zum zur".split())


def _plain(folded: str) -> str:
    """``folded`` without the marks on its letters: "åsa öberg" is "asa oberg"."""
    if folded.isascii():
        return folded
    return _LEFT_OUT.sub("", unicodedata.normalize("NFKD", folded.translate(_NO_MARK)))


_DOTS = "\u00b7\u2027\u30fb\u0f0b"      # "Gal·la", between the words of a foreign name in Japanese, the syllables of a Tibetan
_NOT_INSIDE = str.maketrans("", "", f"'`{_DOTS}")          # what stands between two letters of one word: "O'Brien"


@functools.lru_cache(maxsize=16_384)
def _parts(word: str, in_two: bool) -> tuple[str, ...]:
    """``_name_words`` of one word."""
    return tuple(_WORDS.findall(_plain(word.translate(_TWO_LETTERS) if in_two else word).translate(_NOT_INSIDE)))


_LEANS = re.compile(r"(?<![^\W_])([^\W\d_]') (?=[^\W\d_])")          # "O' Brien"


def _name_words(folded: str, in_two: bool = False) -> list[str]:
    """The words of a folded name, without their marks (``in_two``: a marked letter as two). A hyphen and a full stop part
    them too ("J.R."). Word by word: what a text offers is the same words again and again."""
    if "' " in folded:
        folded = _LEANS.sub(r"\1", folded)
    return [part for word in folded.split(" ") for part in _parts(word, in_two)] or [""]


def _letters(folded: str) -> str:
    """The letters and digits of ``folded`` run together, without their marks."""
    return "".join(_name_words(folded))


def _orders(words: list[str]) -> Iterator[str]:
    """A name as its entry holds it, the given names run together and the surname apart. First as its ``words`` stand; then,
    as a register may write a longer name, from each of the others on. A short name keeps its order, or ordinary words would
    be somebody."""
    turns = len(words) if len(words) <= _TURNED_WORDS and sum(map(len, words)) >= _LONG else 1
    for i in range(turns):
        *given, surname = words[i:] + words[:i]
        while len(given) > 1 and given[-1] in _PARTICLES:
            surname = given.pop() + surname
        yield f"{''.join(given)}|{surname}"


def _paired(plain: str) -> Iterator[str]:
    """``plain`` with one or more of its "aa", "ae", "oe" and "ue" read as the one letter with a mark they can stand for."""
    at = [pair.start() + 1 for pair in _PAIR.finditer(plain)][:_PAIRS_MAX]
    for chosen in range(1, 1 << len(at)):
        left_out = {place for bit, place in enumerate(at) if chosen >> bit & 1}
        yield "".join(c for i, c in enumerate(plain) if i not in left_out)


@functools.lru_cache(maxsize=4096)
def entry(name: str) -> str:
    """What the index entry about a person is made from, one a person; ``name`` is as ``person_name`` reads it. For a name of
    several words that is ``_orders``' first, and whether å, ä, ö, ø, æ or ü is in it: only such a person is looked for as two
    letters too, or Rafael would be the erased Rafał. One word counts as written, as in a stored text: the entry says whether
    it has a mark or a hyphen at all, or every "par" would be the erased Pär."""
    if name.startswith(IN_ADDRESS):
        return name[1:]                 # from an address, which could not say the name itself (:func:`known`)
    marked = "~" if _MARKED.search(name) else ""
    if " " in name:
        return f"2{marked}:{next(_orders(_name_words(name)))}"
    return f"1{marked or ('' if name.isascii() and name.isalnum() else '+')}:{_letters(name)}"


def forms(name: str, turns: int | None = None) -> tuple[str, ...]:
    """What an entry (:func:`entry`) about somebody a text writes as ``name`` may have been made from, and then how earlier
    versions folded a name, whose entries still hold. ``turns``: in how many of the orders it may be written in; one for a
    name that runs over a line's end. Most of what is offered was cut from folded text, which is seen without folding it
    again."""
    if name.startswith(IN_ADDRESS):
        letters = _letters(fold(name[1:]))
        alone = [f"1{marks}:{letters}" for marks in ("", "+", "~")] + [f"1~:{one}" for one in _paired(letters)]
        return tuple(dict.fromkeys((*alone, letters)))
    if name.casefold() == name and unicodedata.is_normalized("NFKC", name) \
            and (name.isascii() or not _NOT_ONE_FORM.search(name)):
        folded, older = " ".join(name.split()), []
    else:
        folded, older = fold(name), [_folded_before(name), " ".join(name.casefold().split())]
    whole = folded if folded.isascii() else _ASKED_FOR.sub("", folded)
    if " " not in whole:
        return tuple(dict.fromkeys((entry(whole), folded, *older)))
    words = _name_words(whole)
    if _BROKEN.search(name) or (_INNER in name and " " not in name):        # "MaryAnne" is no Anne Mary
        turns = 1
    read = [f"2{marked}:{one}" for marked in ("", "~") for one in itertools.islice(_orders(words), turns)]
    if _MARKED.search(whole):           # the entry may have been made from the two-letter way of writing it
        read += [f"2:{one}" for one in itertools.islice(_orders(_name_words(whole, in_two=True)), turns)]
    else:
        read += [f"2~:{one}" for other in _paired(" ".join(words)) for one in itertools.islice(_orders(other.split(" ")), turns)]
    return tuple(dict.fromkeys((*read, folded, *older)))


def turned(name: str) -> tuple[str, ...]:
    """``name`` in every order that keeps its words beside each other: a register writes the surname first, of a short name
    too, whose order counts in a running text."""
    words = person_name(name).split()
    orders = [" ".join(words[i:] + words[:i]) for i in range(len(words))] if len(words) <= _NAME_WORDS else []
    return tuple(dict.fromkeys((person_name(name), *orders)))


def recorded(name: str) -> tuple[str, ...]:
    """Every name the one a record calls ``name`` may go by. A register gives all given names and a page puts a title before
    them, so of more than two words any that stand beside each other are the person, and any one with the last: "Eva Karin
    Maria Lindqvist" is Karin Lindqvist, at the company where she was erased."""
    words = person_name(name).split()
    if not 2 < len(words) <= _NAME_WORDS:
        return turned(name)
    some = [words[i:j] for i in range(len(words) - 1) for j in range(i + 2, len(words) + 1)]
    some += [[word, words[-1]] for word in words[:-2]]
    return tuple(dict.fromkeys(one for part in some for one in turned(" ".join(part))))


def _as_cut(name: str) -> Iterator[str]:
    """The names of two words or more that the rule reads in a record's ``name`` where something ran into it, as whole words
    of it: the rewrite would cut them out, so the record is theirs ("VDKarin Lindqvist", "Karin Lindqvist¹")."""
    if not _seams(name):
        return
    for read in _readings(name):
        words = [word.span() for word in _WORDS.finditer(read)]
        ends = {end for _start, end in words}
        for index in range(len(words)):
            yield from (said for _start, end, said in _names_from(read, words, index) if end in ends and " " in fold(said))


def record_forms(name: str) -> tuple[str, ...]:
    """``forms`` of a person's or a company's name as a record has it (:func:`recorded`, :func:`_as_cut`)."""
    return tuple(dict.fromkeys(form for one in (name, *recorded(name), *_as_cut(name)) for form in forms(one)))


def same_person(written: str, name: str) -> bool:
    """Whether the name ``written`` in a record is that of the person filed as ``name`` (folded)."""
    return entry(name) in record_forms(written)


def known(name: str, held: Iterable[str]) -> list[str]:
    """What to look for once the index holds ``held``, some of the ``forms`` of an offered ``name``: the name, in the order
    it was filed in. One word of an address could be several, so of those it is the ones that are held."""
    if name.startswith(IN_ADDRESS):
        return [IN_ADDRESS + form for form in held]
    made = set(held)
    return [next((one for one in turned(name) if not made.isdisjoint(forms(one, turns=1))), person_name(name))]


def _spells(offered_names: Iterable[str], names: Iterable[str]) -> bool:
    """Whether one of ``offered_names`` is one of ``names``."""
    made = {entry(name) for name in names}
    return bool(made) and any(not made.isdisjoint(forms(one)) for one in offered_names)


# ── what every way of writing a name keeps ───────────────────────────────────
#
# Its bones: the consonants, "i" and "y", in their order. A mark on a letter, a second letter for it, a figure, a space, a
# hyphen or a tag between two of them only ever change what is left out. Whatever lacks them does not name the person and is
# passed over unread, by SQLite (``store._may_name_sql``) and here: this is the one test made before the rule, and it lets
# through all that the rule could find, because it is made of the rule's own reading.

_BONES = re.compile(r"[^\W\d_aeou]+")


def _latin_table() -> tuple[bytes, bytes]:
    """For ``bytes.translate``, on Latin-1: what each character becomes, and those that go."""
    table, gone = bytearray(256), bytearray()
    for code in range(256):
        bone = set("".join(_BONES.findall(_plain(_one_form(chr(code))))))
        if len(bone) == 1 and max(bone) < "\x80":
            table[code] = ord(bone.pop())
        else:
            gone.append(code)
    return bytes(table), bytes(gone)


_LATIN, _GONE = _latin_table()
# What Latin-1 cannot stand for: other letters, and the thorn, which is two. Not the dashes, quotes, bullets, arrows and small
# pictures that most pages have, which are no letters at all
_BEYOND_LATIN = re.compile("[^\x00-\xdd\xdf-\xfd\xff\u2000-\u206f\u20a0-\u20bf\u2122\u2190-\u245f\u2500-\u2bff\ufe0f\ufeff"
                           "\U0001f000-\U0001ffff]")


def _bones(text: str) -> bytes:
    """The bones of ``text``. Every "s" beside another is one with it: "ß" is two of them."""
    if text.isascii() or _BEYOND_LATIN.search(text) is None:
        kept = text.encode("latin-1", "ignore").translate(_LATIN, _GONE)
    else:
        kept = "".join(_BONES.findall(_plain(_one_form(text)))).encode("utf-8", "surrogatepass")
    while b"ss" in kept:
        kept = kept.replace(b"ss", b"s")
    return kept


_word_bones = functools.lru_cache(maxsize=16_384)(_bones)


@functools.lru_cache(maxsize=1024)
def _bones_of(name: str) -> tuple[bytes, ...]:
    """The bones of a name from each of its words on, whatever its last word ends in (``_endings``)."""
    words = [name.split(":")[-1]] if name.startswith(IN_ADDRESS) else _name_words(name)
    turns = [words[i:] + words[:i] for i in range(len(words))]
    return tuple(dict.fromkeys(_bones("".join([*turn[:-1], _NEN.sub("", turn[-1])])) for turn in turns))


def bones(names: Iterable[str]) -> list[bytes]:
    """What a text must hold one of to name one of ``names``. An empty one is in every text: such a name is looked for in
    all of them."""
    return list(dict.fromkeys(one for name in names for one in _bones_of(name)))


# What JSON writes for a character: most are letters without a bone, or none ("\u00f6", "\n")
_ESCAPED_NO_BONE = re.compile(r"\\(?:u(?:00(?:[ce][0-689ab]|[df][2-689abc]|a0|ad)|20[0-9a-f]{2})|[^u])")
# a run of backslashes is read once, from its start: a page can have a million of them
_ESCAPED = re.compile(r"(?:(?<!\\)\\++(?:u[0-9a-fA-F]{4}|[bfnrt]))+")
_BACKSLASHES = re.compile(r"\\+")


def _unescaped(text: str) -> str:
    """``text`` with the letters and line ends that JSON escapes, JSON inside JSON too, as they are."""
    if "\\" not in text:
        return text
    return _ESCAPED.sub(lambda match: json.loads('"' + _BACKSLASHES.sub(r"\\", match[0]) + '"'), text)


# and what a web address does ("%C3%A5sa"). Not every percent sign: in "20 %Dan Ek" the letters after it are only letters
_PERCENTS = re.compile("%[0-9a-fA-F]{2}(?:%[0-9a-fA-F]{2})*")


def _said_in_percents(match: re.Match[str]) -> str:
    try:
        return unquote(match[0], errors="strict")
    except UnicodeDecodeError:
        return match[0]


def _has_one(text: str, wanted: Sequence[bytes]) -> bool:
    read = _bones(_PERCENTS.sub(_said_in_percents, text) if "%" in text else text)
    return any(one in read for one in wanted)


def may_hold(text: str, wanted: Sequence[bytes]) -> bool:
    """Whether ``text``, a value or its JSON, can name somebody with one of these ``bones``."""
    return _has_one(text, wanted) or ("\\" in text and _has_one(_unescaped(_ESCAPED_NO_BONE.sub("", text)), wanted))


# a page's tags, attribute names and style sheets are not words of it: "<li>" does not print anybody called Li
_TAG = re.compile(r"<[^<>]*>")
_MARKUP = re.compile(r"</?[A-Za-z][\w:-]*|\s[\w:-]+=")
_OWN_LINK = re.compile(r"(?<![\w/:.])/(?=\w)")       # where a page's link to its own site begins ("/team/karin-lindqvist-1a2b")
_STYLE = re.compile(r"<style\b.*?</style>", re.IGNORECASE | re.DOTALL)
_STYLE_END = re.compile("</style>", re.IGNORECASE)
# a tag that ends a block ends a line: the items of a list are not one name, and the cells of a table have lines to themselves
_BLOCK = re.compile(r"<(?=[/a-z])/?(?:address|article|aside|blockquote|br|caption|dd|div|dl|dt|figcaption|figure|footer|h[1-6]|header|"
                    r"hr|li|main|nav|ol|option|p|section|table|tbody|td|th|thead|tr|ul)(?=[\s/>])[^<>]*>", re.IGNORECASE)


def _printed(body: str) -> Iterator[str]:
    """The words of a page: those a reader sees, which it may write with entities, tags and style sheets between them
    ("P&aring;hittsson", "<strong>Gunnar</strong> Påhittsson"), and those inside its tags: an image's description, a link,
    a meta tag."""
    body = _unescaped(body)                 # an answer in JSON, and the data a page carries in a script
    # up to the last sheet that ends: from every one that does not, a search to the page's end would take minutes
    closed = max((end.end() for end in _STYLE_END.finditer(body)), default=0)
    body = _STYLE.sub(" ", body[:closed]) + body[closed:]
    yield html.unescape(_TAG.sub(" ", _BLOCK.sub("\n", body)))
    yield html.unescape(_OWN_LINK.sub(" https://own/", _MARKUP.sub(" ", " ".join(_TAG.findall(body)))))


def may_print(body: str, wanted: Sequence[bytes]) -> bool:
    """``may_hold`` for a cached page."""
    return any(_has_one(words, wanted) for words in _printed(body))


# ── a name in the words of a text ────────────────────────────────────────────

_KOREAN = "은|는|이|가|을|를|의|과|와|도|에게|께서|씨|님"         # what Korean writes on to a name: "김민수는"
_GENITIVE = rf"(?:[':]?[sn]|{_KOREAN})?"            # on folded text: "s", ":s", "'s", and the Finnish "n"
_GENITIVE_ALONE = rf"(?:[':]?s|[':]n|{_KOREAN})?"   # after one name alone: "Karin" is not the genitive of Kari
# The Finnish case endings, with the "i" a name that ends in a consonant takes ("Lindqvistille", "Salolla"). A list and not
# "a few letters": those made "Anna Lindberg" an inflected "Anna Lind"
_CASE = r"[':]?(?:i?(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä]|i[aä]|iin)"
_CASE_AFTER, _IN_AFTER = 4, 6       # letters the last word must have before a case, or an "in" ("Nordin" is another name)
# "Virtanen" changes before its endings: "Virtasen", "Virtaselle", "Virtasta"
_NEN = re.compile(r"(?<=\w\w)nen$")
_NEN_CASE = r"s(?:en|een|e(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä])"
_VOWELS = "aeiouyåäö"
# Given names that a case ending would make of a shorter one, and that the shared list does not hold: "Paulina" is not Paul
_ALSO_GIVEN = frozenset("adelina albertina angelina antonina augusta augustin augustina bernardin bernardina celestina "
                        "clarissa clementina constantin daniella ernestina estelle eugenia fiorella florentina gabrielle "
                        "henrietta josefina josephina justina larissa leopoldina marcella marielle noelle ornella paulina "
                        "rafaella raffaella rosella rossella severin valentin wilhelmina".split())
_ENDING_MAX = 5             # letters of the longest ending taken off a name ("Virtaselle")
_GOES_ON = re.compile(r"['.@_-]?[^\W_]")            # what makes one word a part of another: "Li-ion", "li@firm.example"
_SPACED = str.maketrans("-\u2013._", "    ")
_PAST_A_SEAM = re.compile(f"[{_SEAM}{_INNER}]+([^\\W\\d_]+)")          # the word that a seam parts from the one before it
_AFTER_A_NAME = _TITLES | {"tel", "mob"}             # what runs on behind a name and is none of it
_ENDS_A_NAME = frozenset(",;:()[]{}|/*\u2020\u2021\u00b7\u2022\u2013\u2014")          # "Karin, ledamot", "Karin (ordf)", "Karin*"
_THEN_A_WORD = re.compile(rf"{_GENITIVE}[^\S{_BREAKS}{_INNER}]+[^\W\d_]")           # "KarinVD" is not followed by a word
# What stands between two words of one name, in folded text: a space, a line's end, a hyphen, an apostrophe, one mark of an
# account's name ("karin.lindqvist"); a full stop and a space only after one or two letters or a listed short form ("Jr. Berg",
# "J.-P.", "Fred."), not where a sentence ends ("Bo Lind. Karin Berg"). A text folded as earlier versions did keeps its own
# apostrophes and dashes
_HYPHEN, _QUOTE = f"[-\u2013{_DASHES.pattern[1:]}", f"['`{_APOSTROPHES.pattern[1:]}"
_BETWEEN = re.compile(rf"\s*|{_HYPHEN}\s*|{_QUOTE}\s*|\s+{_QUOTE}|[._{_DOTS}]")
_AFTER_SHORT, _SHORT = re.compile(rf"\.(?:\s*|{_HYPHEN})"), 4
# given names cut short, and the degrees and titles that a name may have been filed with ("Dr. med. …")
_SHORT_FORMS = frozenset("abd alb alex aug benj chas chr edv edw ferd fred geo gust henr herm joh johs jos jas moh mohd muh mhd "
                         "robt thos vilh wilh "
                         "adj civ dipl doc ekon fil ing jur leg lic mag med mrs nat phil rer rev tekn teol univ".split())
# Words of the sentence that lean on the next one, in a text only before a vowel: "la nomination d'Anna Berg", "all'Anna Berg"
_ELISION = re.compile("(?:[cdjlmnst]|(?:jus|lors|puis|quoi)?qu|(?:[ds]?a|de|ne|su)ll|quest|un)'")
_ELIDED = re.compile(f"{_ELISION.pattern}(?=[aeiouyh\u00e0-\u00ff])")
# The rest of a word begins there: "Li" is not in "Marie-Li" or "O'Li", nor in "Gal·li"
_WITHIN = re.compile(rf"(?<=[\w{_MARKS}]['`-])|(?<=l[{_DOTS}])(?=l)")


def _endings(word: str) -> str:
    """What may follow ``word``, the last of a name of several words, and leave it the same name."""
    letters, genitive, more = sum(c.isalpha() for c in word), _GENITIVE_ALONE, ""      # "Wei Lin" is not Wei Li's "n"
    if letters >= _CASE_AFTER:
        genitive = _GENITIVE
        more = f"|{_CASE}" + (f"|{word[-1]}n" if word[-1] in _VOWELS else "")           # "ota yhteyttä Juha Saloon"
    return f"(?:{genitive}{more}{'|in' if letters >= _IN_AFTER else ''})"


@functools.lru_cache(maxsize=4096)
def _uninflected(word: str, alone: bool) -> tuple[str, ...]:
    """What the last word of a name may be without its ending. ``alone``: it is the whole name."""
    found = [stem for stem in (word[:cut] for cut in range(len(word) - 1, max(0, len(word) - 1 - _ENDING_MAX), -1))
             if re.fullmatch(_GENITIVE_ALONE if alone else _endings(stem), word[len(stem):])]
    changed = None if alone else re.fullmatch(rf"(\w+?[{_VOWELS}]){_NEN_CASE}", word)       # "Hansen" is no Hannen
    stems = (*found, f"{changed[1]}nen") if changed else tuple(found)
    last = word.rsplit("-", 1)[-1]
    if stems and (last in _ALSO_GIVEN or namesafe.is_given_name(last)):     # a name as it stands takes no case; "s" may be either
        return tuple(stem for stem in stems if word[len(stem):].lstrip("':") == "s")
    return stems


def _one_name(gap: str, word: str) -> bool:
    """Whether ``gap``, in folded text, can stand between two words of one name, the first of them ``word``. Swedish writes a
    colon for what it leaves out: "S:t Cyr", "S:son Berg"."""
    if _BETWEEN.fullmatch(gap) is not None:
        return True
    if _AFTER_SHORT.fullmatch(gap) is not None:      # two letters, the marks on them apart ("J.", "Jr.", "ஆர்.")
        return len(word) <= 2 or len(word) <= _SHORT and sum(map(str.isalpha, word)) <= 2 or word in _SHORT_FORMS
    return gap == ":" and len(word) == 1


@functools.lru_cache(maxsize=4096)
def _closed_too(said: str) -> tuple[str, ...]:
    """``said``, which has a seam at an inner capital, and with those closed up again: the last one, and all of them. A surname
    with one may have run into what stands beside it: "erik fitz\x1egerald" may be "erik fitzgerald"."""
    at = max(said.rfind(_TWIN), said.rfind(_INNER))
    after = at + (1 if said[at] == _INNER else 2)
    if not said[after + 1:after + 2].isalpha():         # one letter is no half of a surname ("AAaAAa")
        return (said,)
    return tuple(dict.fromkeys((said, said[:at] + said[after:], said.replace(_TWIN, "").replace(_INNER, ""))))


def _own_lines(text: str, before: int, start: int, end: int, after: int, broken: bool) -> bool:
    """Whether only spaces and tabs stand beside ``text[start:end]`` on its lines, as beside an indented cell, or a title that
    ran on behind it ("KarinVD"). ``before`` and ``after``: where the word before it ends and the next one begins. ``broken``
    over a line's end, it may be followed by what is no word of a name: "Karin (ordf)" in the cell beside "Lindqvist"."""
    left = text[before:start].rstrip(" \t")
    if not (left[-1] in _BREAKS if left else before == 0):
        return False
    right = text[end:after].lstrip(" \t")
    if right[0] in _BREAKS if right else after == len(text):
        return True
    if broken and (right[0] in _ENDS_A_NAME or right.startswith("- ") if right else text[after].isdigit()):
        return True
    title = _PAST_A_SEAM.match(text, end)
    return title is not None and title[1] in _AFTER_A_NAME


def _names_from(text: str, words: Sequence[tuple[int, int]], index: int) -> Iterator[tuple[int, int, str]]:
    """Every name that folded ``text`` could say from its word at ``index`` on, and where: each run of ``words`` that one
    name can hold, as written and without an ending, and "Last, First" read the other way round. Where nothing sets
    words apart, every few letters. A name that runs over a line's end keeps it, and is read as it stands (:func:`forms`):
    "Anna Lindqvist⏎Karin Berg" are two other people. Not where it has those lines to itself, as in the cells of a table.
    A name with an inner capital beside a seam is given closed up as well (:func:`_closed_too`)."""
    start, stop = words[index]
    for i in (letter.start() for letter in _RUN_ON.finditer(text, start, stop)):
        yield from ((i, j, text[i:j]) for j in range(i + 2, min(i + _RUN_ON_MAX, stop) + 1))
    if text[start - 1:start] == _INNER:
        return
    leaned_on = False                       # the rest of "d'Amico" is nobody, that of "d'Anna Berg" is
    if _WITHIN.match(text, start):
        elided = _ELIDED.match(text, words[index - 1][0]) if index else None
        if elided is None or elided.end() != start:
            return
        leaned_on = True
    last_word, end, broken = start, start, False       # where the last word begins, a hyphen in it or not
    for i, (begins, ends) in enumerate(words[index:index + _NAME_WORDS], index):
        if ends - begins > _WORD_MAX:
            break
        if i > index:
            gap = text[end:begins]
            if gap == " ":
                last_word = begins
            elif not _one_name(gap, text[words[i - 1][0]:end]):
                break
            elif gap[0].isspace() or gap[-1].isspace():
                last_word, broken = begins, broken or _BROKEN.search(gap) is not None
        end = ends
        said = text[start:end]
        ways = _closed_too(said) if _INNER in said or _TWIN in said else (said,)
        # alone on its lines, over a line's end or written together ("LindqvistKarin" in a cell): read without the break
        if (broken or _INNER in said) and (
                text[start - 1:start] in _BREAKS and text[end:end + 1] in _BREAKS        # mostly so, and quickly seen
                or _own_lines(text, words[index - 1][1] if index else 0, start, end,
                              words[i + 1][0] if i + 1 < len(words) else len(text), broken)):
            ways = [" ".join(said.split()) for said in ways]
        alone = last_word == start
        if alone and i > index and end - start > _LONG:            # "karin-lindqvist.jpg"
            for said in ways:
                yield start, end, said.translate(_SPACED)
        if alone and (leaned_on or _GOES_ON.match(text, end)):
            continue
        seam = text[end:end + 1]                                    # "LiDAR" is not Li, nor "Sarah LeBlanc" Sarah Le
        if seam == _SEAM or seam == _INNER:
            # a particle before a title or a figure is a surname ("Minh Le¹")
            onward = _PAST_A_SEAM.match(text, end) if text[begins:end] in _PARTICLES else None
            if (alone and seam == _INNER) or (onward and onward[1][0].islower() and onward[1] not in _AFTER_A_NAME):
                continue
        for said in ways:
            yield start, end, said
            if end - begins <= 3 and text.startswith(".", end):     # an earlier version filed "Jr." with its full stop
                yield start, end, f"{said}."
        for stem in _uninflected(text[last_word:end], alone):
            cut = last_word + len(stem) if text.startswith(stem, last_word) else end        # what follows a name stays
            for said in ways:
                yield start, cut, said[:len(said) - (end - last_word)] + stem
    # Not where words stand on both sides: in "Anna Lindqvist, Karin Berg" that is two other people
    led_up_to = start > 1 and text[start - 1].isspace() and text[start - 1] not in _BREAKS and text[start - 2].isalnum()

    def together(place: int) -> bool:
        gap = text[words[place - 1][1]:words[place][0]]
        return gap == " " or (_one_name(gap, text[words[place - 1][0]:words[place - 1][1]]) and not _BROKEN.search(gap))

    for i in range(index, min(index + 3, len(words) - 1)):
        if i > index and not together(i):
            break
        if text[words[i][1]:words[i + 1][0]].strip().lstrip(".") != ",":            # "Berg Jr., Erik"
            continue
        for j in range(i + 1, min(i + 4, len(words))):
            if j > i + 1 and not together(j):
                break
            if not (led_up_to and _THEN_A_WORD.match(text, words[j][1])):
                said = f"{text[words[i + 1][0]:words[j][1]]} {text[start:words[i][1]]}"
                for way in _closed_too(said) if _INNER in said or _TWIN in said else (said,):
                    yield start, words[j][1], way


def _begins(read: str, words: Sequence[tuple[int, int]], wanted: Iterable[bytes]) -> set[int]:
    """The words of folded text, by their place, on or in which one of these ``bones`` begins."""
    joined, starts = bytearray(), []
    for start, end in words:
        word = read[start:end]
        bone = _word_bones(word) if end - start <= _WORD_MAX else _bones(word)
        meets = bone[:1] == b"s" == joined[-1:]             # two of them are one (``_bones``)
        starts.append(len(joined) - meets)
        joined += bone[meets:]
    # a word without a bone ("12") before one whose "s" is shared begins no later than that does, or no place could be looked up
    starts = list(itertools.accumulate(reversed(starts), min))[::-1]
    found: set[int] = set()
    for one in wanted:
        at = joined.find(one)
        while at >= 0:
            after = bisect_right(starts, at)
            found.update(range(max(0, min(bisect_left(starts, at), after - 1)), after))
            at = joined.find(one, at + 1)
    return found


def _in_words(read: str, names: Sequence[str]) -> Iterator[tuple[int, int]]:
    """Where folded text says one of ``names``. Read only from where such a name's bones begin: a page takes much longer to
    offer all that it could spell."""
    made = {entry(name) for name in names}
    words = [word.span() for word in _WORDS.finditer(read)]
    known_as: dict[str, bool] = {}
    for index in sorted(_begins(read, words, bones(names))):
        for start, end, said in _names_from(read, words, index):
            if said not in known_as:
                known_as[said] = not made.isdisjoint(forms(said))
            if known_as[said]:
                yield start, end


# ── a name in an address ─────────────────────────────────────────────────────
#
# An address has no marks, no case and no fixed way to set words apart: "asa.oberg@", "karinlindqvist@", "/in/lindqvist-
# karin-1a2b". Where it sets them apart they are read as words are; where it does not, a name can end at each letter.

# from a run's start, else a long run is quadratic; an apostrophe only between letters ("sean.o'brien@")
_EMAIL = re.compile(r"(?<![\w.+-])(?<![\w.+-]['\u2019])[\w.+-]+(?:['\u2019][\w.+-]+)*@[\w-]+(?:\.[\w-]+)+")
# one written without "http" begins "www." or is a host and a path ("linkedin.com/in/…"): "och/eller" and "24/7" have no dot
_URL = re.compile(r"(?:https?://|(?<![\w.@+-])(?=www\.\w|(?:[\w-]+\.)+[a-z]{2,}/))"
                  r"""(?:[^\s<>"'\[\]]|'(?=\w))*[^\s<>"'\[\].,;:!?)]""", re.IGNORECASE)
_HANDLE = re.compile(r"(?<![\w.@+-])@[\w.-]*\w")           # an account's name, "@karinlindqvist"; not the end of an address
_HOST = re.compile(r"^(?:[a-z]+://|(?=www\.|(?:[\w-]+\.)+[a-z]{2,}/))[^/?#]*")
_PATH_PARTS = re.compile(r"[/?&=#]+")
_FILE_ENDING = re.compile(r"\.[a-z]{2,5}$")
_NUMBER = re.compile(r"\d.*")          # what a word of an address has from its first digit on ("karinlindqvist2")
_LETTER_APART = re.compile(r"\b([od]) (?=\w)")          # "/sean-o-brien", which no text would write
_SLUG_MIN = 6               # letters a part of a web address must have to be a name run together: "/bo" or "/ek" is nobody
_DOUBLE = 3                 # and the shorter half of a double surname run together: "erik.aberg@" is no Erika Berg


def run_together(letters: str) -> Iterator[str]:
    """What letters with nothing between them could spell: one name, and two that part after any of them."""
    yield IN_ADDRESS + letters
    yield from (f"{letters[:i]} {letters[i:]}" for i in range(1, len(letters)))


def _among(words: list[str], joined: Iterable[int] = ()) -> Iterator[str]:
    """What some of the ``words`` of an address could spell: each run of two or more that one name can hold, and each word
    that is long enough to be a name run together ("cv-karinlindqvist.pdf"). No run begins at one of the ``joined``."""
    for start in range(len(words) - 1):
        for end in range(start + 2, min(start + _NAME_WORDS, len(words)) + 1) if start not in joined else ():
            said = " ".join(words[start:end])
            yield from dict.fromkeys((said, _LETTER_APART.sub(r"\1", said)))
    for word in (_NUMBER.sub("", word) for word in words):
        if _LONG <= len(word) <= _WORD_MAX:
            yield from run_together(word)


def _whole(words: list[str], shortest: int = 0) -> Iterator[str]:
    """What ``words`` spell when they are a name and nothing else: a mailbox, a part of a path. One word shorter than
    ``shortest`` can only be one name."""
    if len(words) == 1 and len(words[0]) <= _WORD_MAX:
        yield from run_together(words[0]) if len(words[0]) >= shortest else (IN_ADDRESS + words[0],)
    elif 1 < len(words) <= _NAME_WORDS:
        said = " ".join(words)                  # the order of a short name counts in a text, and not here
        yield from turned(said) if sum(map(len, words)) < _LONG else (said,)


def _from_email(address: str, shortest: int = 0) -> Iterator[str]:
    """The names an e-mail address could spell: before the "@", less a "+tag" and digits. A handle is read the same way,
    less its "@"; one word of it shorter than ``shortest`` can only be one name."""
    box = fold(address.split("@")[0]).split("+")[0]
    elided = _ELISION.match(box)            # a word of the sentence that ran into it: "d'anna.berg@"
    for said in dict.fromkeys((box, box[elided.end():] if elided else box)):
        found = list(re.finditer(r"[^\W\d_]+", said.translate(_NOT_INSIDE)))
        words, dotted = [word[0] for word in found], "." in said
        # where full stops set the parts apart, a hyphen joins two of them: "anna-karin.lind@" is not Karin Lind
        joined = {i for i, word in enumerate(found) if dotted and word.start() and word.string[word.start() - 1] == "-"}
        yield from _whole(words, shortest)
        yield from _among(words, joined)
        if 1 < len(words) <= _NAME_WORDS and len(words[-1]) <= _WORD_MAX:
            *given, last = words        # a double surname is often one word here: "anna.berglind@", but not "erik.aberg@"
            yield from (" ".join((*given, last[:i], last[i:])) for i in range(_DOUBLE, len(last) - _DOUBLE + 1))


def _from_url(url: str) -> Iterator[str]:
    """The names a web address could spell: words of it (a press article, ``/ny-vd-karin-lindqvist``), and each part of its
    path or query whole, less an ending (".html") and the number a profile's address ends in ("karin-lindqvist-1a2b",
    "karin-lindqvist2"). One short word only as such a part, or "/li-ion-batteries" would name everybody called Li."""
    folded = fold(unquote_plus(url)).translate(_NOT_INSIDE)
    yield from _among(_WORDS.findall(folded))
    for part in _PATH_PARTS.split(_HOST.sub("", folded)):
        words = _WORDS.findall(_FILE_ENDING.sub("", part))
        ids = next((i for i, word in enumerate(words) if any(c.isdigit() for c in word)), len(words))
        yield from _whole(words[:ids], _SLUG_MIN)
        begun = _NUMBER.sub("", "".join(words[ids:ids + 1]))
        if begun:
            yield from _whole([*words[:ids], begun], _SLUG_MIN)


def url_names(url: str, names: Sequence[str]) -> bool:
    """Whether a web address spells one of the folded ``names`` out."""
    return bool(url) and may_hold(url, bones(names)) and _spells(_from_url(url), names)


@functools.lru_cache(maxsize=1024)
def _short_forms(name: str) -> frozenset[str]:
    """An initial and the surname, either name alone, or a longer name's first and last: the same person only where a
    sentence has just named them."""
    words = _name_words(name)
    if len(words) < 2:
        return frozenset()
    first, last = words[0], words[-1]
    return frozenset((first, last, first[0] + last, last + first[0], first + last[0], first + last, last + first))


def _email_shortens(address: str, names: Iterable[str]) -> bool:
    """Whether an e-mail address is a short form of one of ``names``."""
    letters = _letters("".join(c for c in fold(address.split("@")[0]).split("+")[0] if c.isalpha()))
    return any(not _short_forms(name).isdisjoint((letters, *_paired(letters))) for name in names)


def _spelt_in(text: str) -> Iterator[tuple[re.Match[str], Iterator[str]]]:
    """Each web address, e-mail address and handle in ``text``, and what it could spell (read only when asked for)."""
    if "/" in text or "www." in text.lower():
        yield from ((found, _from_url(found[0])) for found in _URL.finditer(text))
    if "@" in text:
        yield from ((found, _from_email(found[0])) for found in _EMAIL.finditer(text))
        yield from ((found, _from_email(found[0][1:], _SLUG_MIN)) for found in _HANDLE.finditer(text))


def _in_addresses(text: str, names: Sequence[str]) -> Iterator[tuple[int, int]]:
    """Where an address or a handle in ``text`` spells one of ``names``."""
    yield from (found.span() for found, spelt in _spelt_in(text) if may_hold(found[0], bones(names)) and _spells(spelt, names))


# ── the rule ─────────────────────────────────────────────────────────────────


def strings(value: Any) -> Iterator[str]:
    """The strings under ``value``, one by one."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


def offered(value: Any) -> set[str]:
    """Every name the strings under ``value`` could spell, for an index that holds hashes and can only be asked: in their
    words, and in the e-mail and web addresses they hold."""
    names: set[str] = set()
    for text in strings(value):
        names.update(name for _found, spelt in _spelt_in(text) for name in spelt)
        for read in dict.fromkeys((*_readings(text), _folded_before(text))):
            words = [word.span() for word in _WORDS.finditer(read)]
            names.update(name for index in range(len(words)) for _start, _end, name in _names_from(read, words, index))
    return names


def _says(text: str, names: Sequence[str]) -> bool:
    """Whether ``text`` names one of ``names``, in words or in an address."""
    return any(True for read in _readings(text) for _ in _in_words(read, names)) \
        or any(True for _ in _in_addresses(text, names))


def mentions(line: Any, names: Sequence[str]) -> bool:
    """Whether ``line`` names one of the folded ``names``."""
    text = str(line)
    return may_hold(text, bones(names)) and _says(text, names)


def is_name(text: str, names: Sequence[str]) -> bool:
    """Whether ``text`` is one of the folded ``names`` and nothing else, however it writes it."""
    return _spells([person_name(text)], names)


def prints_name(body: str, names: Sequence[str]) -> bool:
    """Whether a cached page prints one of ``names`` (``_printed``)."""
    wanted = bones(names)
    return any(_has_one(words, wanted) and _says(words, names) for words in _printed(body))


# ── the text without them ────────────────────────────────────────────────────

# a telephone number as pages write one: from "+" or a leading 0, then digits with spaces and the usual marks; not a
# date ("01.03.2024") or opening hours ("08.00-17.00")
_PHONE = re.compile(r"(?<![\w+/=.:])(?!\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?!\d))(?!\d{1,2}[.:]\d{2}\s?[\u2013-])"
                    r"(?:\+|\(?0)\d(?:[ \u00a0./()\u2013-]{0,2}\d){5,14}(?!\w)")
_SENTENCE_END = re.compile(r"[\n\r]+|(?<=[.!?])\s+(?=[A-ZÅÄÖÆØÜÉ])")


# What folds together: a letter with its marks, or with the rest of its syllable (Hangul), and what nobody sees behind it;
# a zero-width space apart, where a seam may be
_PIECE = re.compile(f"(?s:.)(?:[{_MARKS}\u1160-\u11ff\uff9e\uff9f]|(?!\u200b){_INVISIBLE.pattern})*")


def _traced(text: str, seams: Mapping[int, str]) -> tuple[str, list[tuple[int, int]] | None]:
    """``text`` folded, with these ``seams`` in it, and where each character of that came from: a name is cut out of the text
    as it is written. None: from the same place."""
    text = text.replace(_INNER, _SEAM)
    if text.isascii() and not seams:
        return text.casefold(), None
    folded: list[str] = []
    origin: list[tuple[int, int]] = []
    for piece in _PIECE.finditer(text):
        read = seams.get(piece.start(), "") + _read(piece[0])
        folded.append(read)
        origin += [piece.span()] * len(read)
    return "".join(folded), origin


def spans(text: str, find: Callable[[str], Iterable[tuple[int, int]]],
          seams: Mapping[int, str] = types.MappingProxyType({})) -> list[tuple[int, int]]:
    """Where in ``text`` as written stands what ``find`` finds in it folded."""
    folded, origin = _traced(text, seams)
    found = [span for span in find(folded) if span[1] > span[0]]
    return found if origin is None else [(origin[start][0], origin[end - 1][1]) for start, end in found]


def replaced(text: str, found: list[tuple[int, int]], with_text: str) -> str:
    """``text`` with every span replaced, spans that overlap as one."""
    out, at = [], 0
    for start, end in sorted(found):
        if start >= at:
            out += [text[at:start], with_text]
        at = max(at, end)
    return "".join(out) + text[at:]


def _cut(text: str, names: Sequence[str]) -> str:
    """``text`` without what spells one of ``names``, and without the telephone numbers and shortened addresses of the
    sentences that did."""
    found = [*spans(text, lambda read: _in_words(read, names)), *_in_addresses(text, names)]
    if seams := _seams(text):
        found += spans(text, lambda read: _in_words(read, names), seams)
    edges = [0, *(m.end() for m in _SENTENCE_END.finditer(text)), len(text)]
    named = {i for first, last in found for i in range(bisect_right(edges, first) - 1, bisect_left(edges, last))}
    for i in sorted(named):
        start, sentence = edges[i], text[edges[i]:edges[i + 1]]
        found += [(start + m.start(), start + m.end()) for m in _PHONE.finditer(sentence)]
        found += [(start + m.start(), start + m.end()) for m in _EMAIL.finditer(sentence) if _email_shortens(m.group(), names)]
    return replaced(text, found, ERASED_TEXT)


def without(value: Any, names: Sequence[str]) -> Any:
    """Every string under ``value`` that names one of ``names`` (``mentions``) loses it — an evidence quote, a signal
    summary, an error text — and a string that is such a person's web address is blanked. When the name cannot be cut out
    cleanly the whole string goes. A string that names nobody is returned as it was."""
    if isinstance(value, str):
        if not mentions(value, names):
            return value
        if _URL.fullmatch(value) and url_names(value, names):
            return ""
        text = _cut(value, names)
        return ERASED_TEXT if mentions(text, names) else text
    if isinstance(value, dict):
        return {key: without(item, names) for key, item in value.items()}
    if isinstance(value, list):
        return [without(item, names) for item in value]
    return value


# ── a company that is the person ─────────────────────────────────────────────

_COMPANY_WORDS = re.compile(f"{_WORD}(?:/{_WORD})*")          # "A/S" is one form


@functools.lru_cache(maxsize=4096)
def _bare(company: str) -> str:
    """A company's name without its legal form (``namesafe``'s list, and "(publ)"), folded as erased names are."""
    return " ".join(word for word in _COMPANY_WORDS.findall(fold(company))
                    if namesafe.fold(word) not in namesafe.LEGAL_FORMS and namesafe.fold(word) != "publ")


def is_their_company(company: str, name: str) -> bool:
    """Whether a company called ``company`` is the person ``name`` (folded). A sole trader's firm goes by their full name,
    and more ("Karin Lindqvist Redovisning"). A single word is in many companies' names ("Berg Industri"), so one has to
    be all of the name but its legal form."""
    if " " in name:
        return mentions(company, turned(name))
    word = _bare(name)
    return bool(word) and re.fullmatch(re.escape(word) + "(?: ?s)?", _bare(company)) is not None


def domain_names(label: str, names: Sequence[str]) -> bool:
    """Whether a domain's ``label`` ("karin-lindqvist-bygg", "ylvaqvarnstrom") is one of ``names``, the way ``is_their_company``
    reads a company's name, or is their letters run together in any order. The whole of it only: the name inside a longer
    word ("boekonomi" for a Bo Ek) is other words that share its letters."""
    words = [word for word in re.split(r"[-_]+", fold(label)) if word]
    return any(is_their_company(" ".join(words), name) for name in names if not name.startswith(IN_ADDRESS)) \
        or _spells(label_names("".join(words)), names)


def label_names(letters: str) -> Iterator[str]:
    """``run_together`` for a company's domain, which names a short name in either order."""
    for one in run_together(letters):
        yield from (one,) if one.startswith(IN_ADDRESS) else turned(one)
