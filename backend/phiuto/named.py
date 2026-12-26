"""Whether a text names somebody who asked to be erased, and the text without them.

An erasure is asked about twice. What is stored when it is made is searched for a name that is known; what a run writes
afterwards can only be asked of an index of hashes (``Store._held``). One rule serves both, so that nothing which goes out
of a stored result comes back with the next one:

* a text OFFERS every name it could spell (:func:`offered`), in its words and in the addresses it holds;
* each offered name is read in the few ways an entry may have been made from it (:func:`forms`), and it is the erased
  person when one of them is what their entry IS made from (:func:`entry`);
* who is found that way is cut out where they stand, spelled as they are there (:func:`without`).

A person is their name's letters, whatever the marks on them, the hyphens between them and, in a longer name, which name
comes first: "Åsa Öberg", "Asa Oberg", "Öberg, Åsa", "asa.oberg@" and "/in/aasa-oeberg-1a2b" are one. Not "Anna Berg", who
is not Anna Åberg, and not a longer surname. A record of a person may give more names than they go by (:func:`recorded`); in
a running text a middle name or an initial makes another name, and is filed as well.

Pure functions over strings: no store, no network, no model.
"""

from __future__ import annotations

import functools
import html
import re
import unicodedata
from bisect import bisect_left, bisect_right
from typing import Any, Iterable, Iterator, Sequence
from urllib.parse import unquote_plus

from . import namesafe
from .htmltext import _INVISIBLE

ERASED_TEXT = "[erased on request]"
# Before the letters an address runs together ("@karinlindqvist"), which are offered as a name; and, once such a name is
# known, before what its entry is made from (:func:`known`). A short part of a web address, that can only be one name
# ("/li"), has its own
IN_ADDRESS, _IN_PART = "@", "/"
_NAME_WORDS = 8             # the longest name looked for, in words ("Anna-Karin von Ek Öberg" is five)

# ── one reading of a text ────────────────────────────────────────────────────
#
# An apostrophe and a hyphen are each written with several characters, and pages, phones and request forms pick
# differently: they are one character each wherever names are compared. A long dash is as often punctuation
_APOSTROPHES = re.compile("[\u2018\u2019\u201a\u201b\u2032\u02b9\u02bc\u00b4\uff07]")
_DASHES = re.compile("[\u2010-\u2012\u2212\ufe63\uff0d]")
_LONG_DASHES = re.compile("[\u2013-\u2015\ufe58]")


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


def fold(text: str) -> str:
    """Same person, different bytes: ``_one_form``, and runs of whitespace (a no-break space included) as one space."""
    return " ".join(_one_form(text).split())


def folds(text: str) -> tuple[str, ...]:
    """``fold`` of ``text``, and where it differs how a name was folded before apostrophes, dashes and unseen characters
    were: an index entry made then still holds."""
    older = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())
    return tuple(dict.fromkeys((fold(text), " ".join(older.split()))))


def person_name(name: str) -> str:
    """A person's name as it is compared: folded, and said the usual way round. A register or a contact list writes
    "Lindqvist, Karin", and a title behind the name ("Karin Lindqvist, VD") is no part of it."""
    folded = fold(name)
    if "," not in folded or "@" in folded or "/" in folded:
        return folded
    parts = [part for part in map(str.strip, folded.split(",")) if part]
    while len(parts) > 1 and (len(parts) > 2 or " " in parts[0]) \
            and all(namesafe.fold(word) in namesafe.NO_NAME_ALONE for word in parts[-1].split()):
        parts.pop()
    if len(parts) > 1:
        parts[:2] = parts[1], parts[0]
    return " ".join(parts)


_LETTERS_APART = re.compile(r"[^\W\d_][\W\d_]*[^\W\d_]")


def can_erase(name: str) -> bool:
    """Whether ``name`` can be told from the text around it. A single letter, a full stop, a legal form ("AB") or a title
    ("VD") on its own is in almost everything, and erasing "it" would take the seller's own work apart."""
    folded = person_name(name)
    return _LETTERS_APART.search(folded) is not None \
        and (" " in folded or namesafe.fold(folded) not in namesafe.NO_NAME_ALONE)


NAME_TOO_SHORT = ("Give the person's name as it is written, in full: at least two letters, and not only a company form "
                  "like \"AB\" or a title like \"VD\". Those are in almost every text, so they do not tell one person.")


def was_erased_from(text: str) -> bool:
    """Whether an erasure has taken a name out of ``text``: the index can no longer tell from what is left."""
    return ERASED_TEXT in text


# ── the letters of a name ────────────────────────────────────────────────────

# How a letter with a mark is written without it: left out ("Asa Oberg"), or as two letters ("Soeren Moeller"). These have no
# decomposed form, or take two letters
_NO_MARK = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "đ": "d", "ł": "l", "þ": "th", "ð": "d", "ı": "i"})
_TWO_LETTERS = str.maketrans({"å": "aa", "ä": "ae", "æ": "ae", "ö": "oe", "ø": "oe", "ü": "ue"})
_MARKED = re.compile("[åäæöøü]")
_PAIR = re.compile("aa|ae|oe|ue")
_PAIRS_MAX = 4                      # pairs read both ways in one name: sixteen readings
_WORDS = re.compile("[^\\W_]+(?:[\u0300-\u036f]+[^\\W_]*)*")       # "İlker" folds to an "i" with a loose dot over it
_ALNUM = re.compile(r"[^\W_]+")
_TURNS, _LONGEST = 8, 120           # letters a name must have for its order not to count: "do an" is not An Do; and may have


def _plain(folded: str) -> str:
    """``folded`` without the marks on its letters: "åsa öberg" is "asa oberg"."""
    if folded.isascii():
        return folded
    return "".join(c for c in unicodedata.normalize("NFKD", folded.translate(_NO_MARK)) if not unicodedata.combining(c))


def _letters(folded: str) -> str:
    """The letters and digits of ``folded`` run together, without their marks: as an address writes a name."""
    if not folded.isascii():        # a mark that is taken off its letter is no letter itself
        folded = unicodedata.normalize("NFKD", folded.translate(_NO_MARK))
    return "".join(_ALNUM.findall(folded))


def _any_order(letters: str) -> str:
    """The same for every order of a name's words that keeps them beside each other: of all the places its ``letters`` could
    begin, the first in the alphabet. A short name keeps its order, or ordinary words would be somebody."""
    if not _TURNS <= len(letters) <= _LONGEST:
        return letters
    first = min(letters)
    return min(letters[i:] + letters[:i] for i, c in enumerate(letters) if c == first)


def _paired(letters: str) -> Iterator[str]:
    """``letters`` with one or more of its "aa", "ae", "oe" and "ue" read as the one letter with a mark they can stand for."""
    at = [pair.start() + 1 for pair in _PAIR.finditer(letters)][:_PAIRS_MAX]
    for chosen in range(1, 1 << len(at)):
        left_out = {place for bit, place in enumerate(at) if chosen >> bit & 1}
        yield "".join(c for i, c in enumerate(letters) if i not in left_out)


def entry(name: str) -> str:
    """What the index entry about a person is made from, one a person; ``name`` is as ``person_name`` reads it. For a name of
    several words its letters, and whether å, ä, ö, ø, æ or ü is among them: only such a person is also looked for as two
    letters, or Rafael would be the erased Rafał. One word counts as written, as in a stored text: the entry says whether it
    has a mark or a hyphen at all, or every "par" would be the erased Pär."""
    letters, marked = _letters(name), "~" if _MARKED.search(name) else ""
    if " " in name:
        return f"2{marked}:{_any_order(letters)}"
    return f"1{marked or ('' if name.isascii() and name.isalnum() else '+')}:{letters}"


def _several(letters: str, two_letters: bool) -> Iterator[str]:
    """What the entry about a name of several words that runs together as ``letters`` may have been made from;
    ``two_letters``: a pair of vowels in it can be one letter with a mark."""
    said = _any_order(letters)
    yield f"2:{said}"
    yield f"2~:{said}"
    if two_letters:
        yield from (f"2~:{_any_order(one)}" for one in _paired(letters))


def forms(name: str) -> tuple[str, ...]:
    """What an entry (:func:`entry`) about somebody a text writes as ``name`` may have been made from, and then how earlier
    versions folded a name, whose entries still hold. Most of what is offered was cut from folded text, which is seen
    without folding it again."""
    if name.startswith((IN_ADDRESS, _IN_PART)):
        letters = _letters(fold(name[1:]))
        alone = [f"1{marks}:{letters}" for marks in ("", "+", "~")] + [f"1~:{one}" for one in _paired(letters)]
        return tuple(dict.fromkeys((*alone, *(_several(letters, True) if name[0] == IN_ADDRESS else ()), letters)))
    if name.casefold() == name and unicodedata.is_normalized("NFKC", name) \
            and (name.isascii() or not (_APOSTROPHES.search(name) or _DASHES.search(name) or _INVISIBLE.search(name))):
        folded, older = " ".join(name.split()), []
    else:
        folded, *older = folds(name)
        older.append(" ".join(name.casefold().split()))
    if " " not in folded:
        return tuple(dict.fromkeys((entry(folded), folded, *older)))
    read = list(_several(_letters(folded), not _MARKED.search(folded)))
    if _MARKED.search(folded):          # the entry may have been made from the two-letter way of writing it
        read.append(f"2:{_any_order(_letters(folded.translate(_TWO_LETTERS)))}")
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


def record_forms(name: str) -> tuple[str, ...]:
    """``forms`` of a person's or a company's name as a record has it (:func:`recorded`)."""
    return tuple(dict.fromkeys(form for one in (name, *recorded(name)) for form in forms(one)))


def same_person(written: str, name: str) -> bool:
    """Whether the name ``written`` in a record is that of the person filed as ``name`` (folded)."""
    return entry(name) in record_forms(written)


def known(name: str, held: Iterable[str]) -> list[str]:
    """What to look for once the index holds ``held``, some of the ``forms`` of an offered ``name``: the name. Letters
    from an address could be several names, so of those it is the ones that are held."""
    if name.startswith((IN_ADDRESS, _IN_PART)):
        return [IN_ADDRESS + form for form in held]
    return [person_name(name)]


# ── a name in the words of a text ────────────────────────────────────────────

_GENITIVE = r"(?:[':]?[sn])?"       # on folded text: "s", ":s", "'s", and the Finnish "n"
_GENITIVE_ALONE = r"(?:[':]?s|[':]n)?"      # after one name alone: "Karin" is not the genitive of Kari
# The Finnish case endings, with the "i" a name that ends in a consonant takes ("Lindqvistille", "Salolla"). A list and not
# "a few letters": those made "Anna Lindberg" an inflected "Anna Lind"
_CASE = r"[':]?(?:i?(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä]|i[aä]|iin)"
_CASE_AFTER, _IN_AFTER = 4, 6       # letters the last word must have before a case, or an "in" ("Nordin" is another name)
# "Virtanen" changes before its endings: "Virtasen", "Virtaselle", "Virtasta"
_NEN = re.compile(r"(?<=\w\w)nen$")
_NEN_CASE = r"s(?:en|een|e(?:ll[eaä]|lt[aä]|ss[aä]|st[aä]|n[aä]|ksi)|t[aä])"
_VOWELS = "aeiouyåäö"
_ENDING_MAX = 5             # letters of the longest ending taken off a name ("Virtaselle")
_UNSPACED_MAX = 5           # and of a name in a script that sets no words apart
_NOWHERE = re.compile(r"(?!)")
_RUN_MIN, _RUNS_MAX = 2, 4


def _sets_words_apart(char: str) -> bool:
    """Whether the script of ``char`` separates words, so that a name can be asked to start and end at a word's edge
    (Chinese and Japanese run a name into what follows it)."""
    return ord(char) < 0x530 or unicodedata.name(char, "").startswith(("LATIN", "GREEK", "CYRILLIC"))


def _starts(word: str) -> str:
    # not inside a word, nor after the hyphen or apostrophe that joins one: "Li" is not in "Marie-Li" or "O'Li"
    return r"(?<![^\W_])(?<![^\W_]['-])" if _sets_words_apart(word[0]) else ""


def _endings(word: str) -> str:
    """What may follow ``word``, the last of a name of several words, and leave it the same name."""
    letters, more = sum(c.isalpha() for c in word), ""
    if letters >= _CASE_AFTER:
        more = f"|{_CASE}" + (f"|{word[-1]}n" if word[-1] in _VOWELS else "")           # "ota yhteyttä Juha Saloon"
    return f"(?:{_GENITIVE}{more}{'|in' if letters >= _IN_AFTER else ''})"


@functools.lru_cache(maxsize=1024)
def stretches(folded_name: str) -> tuple[str, ...]:
    """The runs of ASCII letters and digits in a folded name, longest first: a text that lacks one does not hold the name as
    it is written. No run spans an "ss", which is what "ß" casefolds to, and what an inflected "Virtanen" does not keep
    ("Virtasen") is not in one. Empty when the name has no run of two characters."""
    if folded_name.startswith(IN_ADDRESS):          # not a name as anybody writes it
        return ()
    plain = _NEN.sub("", folded_name) if " " in folded_name else folded_name
    runs = {run for run in re.findall(r"[a-z0-9]+", plain.replace("ss", " ")) if len(run) >= _RUN_MIN}
    return tuple(sorted(runs, key=lambda run: (-len(run), run))[:_RUNS_MAX])


@functools.lru_cache(maxsize=1024)
def _name_pattern(folded_name: str) -> re.Pattern[str]:
    """Where folded text names ``folded_name``. It starts at a word's beginning. After its last word comes a genitive or,
    in a name of two words or more, a Finnish case (``_endings``). Such a name is also read without the marks on its
    letters ("Asa Oberg"), with its hyphen left out and with its full stop missing. A one-word name has to be the whole
    word as written, a hyphenated compound counting as one, and so is not in "lighting", "Li-ion" or "li@firm.example".
    "Last, First" names the person as well."""
    if folded_name.startswith(IN_ADDRESS):
        return _NOWHERE
    words = folded_name.split()
    single = len(words) == 1

    def letter(char: str) -> str:
        if char == "-":
            return "[-\u2013]" if single else r"(?:[-\u2013]|\s+)?"
        if single or (char.isascii() and char not in "'."):
            return re.escape(char)
        ways = dict.fromkeys((char, _plain(char), char.translate(_TWO_LETTERS)))
        return f"(?:{'|'.join(map(re.escape, ways))})" + ("?" if char in "'." else "")

    def spelled(parts: list[str]) -> str:
        # between two given names a hyphen may stand; never before the surname, where a domain has one ("asa-oberg.se")
        written = ["".join(map(letter, part)) for part in parts]
        return r"(?:\s+|[-\u2013])".join(written[:-1]) + (r"\s+" if written[1:] else "") + written[-1]

    def ends(word: str) -> str:
        if not _sets_words_apart(word[-1]):
            return ""
        return r"(?!['.@_-]?[^\W_])" if single else r"(?![^\W_])"

    last = ends(words[-1])
    # what follows the name is looked at and not matched: a cut takes the name and leaves "Karins" its "s"
    ways = [_starts(words[0]) + spelled(words) + f"(?={_GENITIVE_ALONE if single else _endings(words[-1])}{last})"]
    if not single and _NEN.search(words[-1]):       # its stem changes, so the whole word goes
        ways.append(_starts(words[0]) + spelled([*words[:-1], _NEN.sub("", words[-1])]) + _NEN_CASE + last)
    for i in range(1, len(words)):
        last_first = _starts(words[i]) + spelled(words[i:]) + r"\s*,\s*" + spelled(words[:i])
        last_first += f"(?={_GENITIVE}{ends(words[i - 1])})"
        # not where words stand on both sides: in "Anna Lindqvist, Karin Berg" that is two other people
        ways += [r"(?<![^\W_] )" + last_first, last_first + rf"(?!{_GENITIVE}\s+[^\W\d_])"]
    return re.compile("|".join(ways))


def _in_words(read: str, name: str) -> bool:
    """Whether the words of ``read`` name ``name`` as it is written: by far the most texts lack one of its stretches, and
    are not asked for the pattern."""
    return bool(name) and all(run in read for run in stretches(name)) and _name_pattern(name).search(read) is not None


@functools.lru_cache(maxsize=4096)
def _uninflected(word: str, alone: bool) -> tuple[str, ...]:
    """What the last word of a name may be without its ending: ``_endings``, read the other way round. ``alone``: it is the
    whole name."""
    found = [stem for stem in (word[:cut] for cut in range(len(word) - 1, max(0, len(word) - 1 - _ENDING_MAX), -1))
             if re.fullmatch(_GENITIVE_ALONE if alone else _endings(stem), word[len(stem):])]
    changed = None if alone else re.fullmatch(rf"(\w\w+?){_NEN_CASE}", word)
    return (*found, f"{changed[1]}nen") if changed else tuple(found)


def _one_name(gap: str, before: str) -> bool:
    """Whether ``gap``, in folded text, can stand between two words of one name, the first of them ``before``: a space, a
    hyphen, an apostrophe; a full stop only after an initial or a short form ("Jr. Berg"), not where a sentence ends."""
    gap = _DASHES.sub("-", _APOSTROPHES.sub("'", gap))         # a text folded as earlier versions did keeps its own
    return gap in (" ", "-", "'") or (gap in (".", ". ") and len(before) <= 3)


def _from_words(text: str) -> Iterator[str]:
    """Every name the words of folded ``text`` could be: each run of them that one name can hold, as written and without an
    ending, and "Last, First" read the other way round. Where nothing sets words apart, every few letters."""
    words = [match.span() for match in _WORDS.finditer(text)]
    for start, end in words if not text.isascii() else ():
        if not _sets_words_apart(text[start]):
            yield from (text[i:j] for i in range(start, end) for j in range(i + 2, min(i + _UNSPACED_MAX, end) + 1))
    for index in range(len(words) - 1):
        if text[words[index][1]:words[index + 1][0]].strip().lstrip(".") != ",":         # "Berg Jr., Erik"
            continue
        for before in range(max(0, index - 2), index + 1):
            for _, end in words[index + 1:index + 4]:
                yield f"{text[words[index + 1][0]:end]} {text[words[before][0]:words[index][1]]}"
    for index, (start, _) in enumerate(words):
        previous = words[index]
        for last, end in words[index:index + _NAME_WORDS]:
            if last > previous[1] and not _one_name(text[previous[1]:last], text[previous[0]:previous[1]]):
                break
            previous = (last, end)
            yield text[start:end]
            edge = text.rfind(" ", start, end) + 1 or start         # where its last word begins
            yield from (text[start:edge] + stem for stem in _uninflected(text[edge:end], edge == start))
            if end - last <= 3 and text.startswith(".", end):       # "Jr." ends in its full stop
                yield text[start:end + 1]


# ── a name in an address ─────────────────────────────────────────────────────
#
# An address has no marks, no case and no fixed way to set words apart: "asa.oberg@", "karinlindqvist@", "/in/lindqvist-
# karin-1a2b". So what it could spell is offered as letters run together.

_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")     # from a run's start: else a long run is quadratic
_URL = re.compile(r"""https?://[^\s<>"'\[\]]*[^\s<>"'\[\].,;:!?)]""", re.IGNORECASE)
_HOST = re.compile(r"^[a-z]+://[^/?#]*")
_PATH_PARTS = re.compile(r"[/?&=#]+")
_FILE_ENDING = re.compile(r"\.[a-z]{2,5}$")
_NUMBER = re.compile(r"\d.*")          # what a word of an address has from its first digit on ("karinlindqvist2")
# letters a part of a web address must have to be a name run together, "/bo" or "/ek" names nobody; and may have
_SLUG_MIN, _SLUG_MAX = 6, 40


def _among(words: list[str]) -> Iterator[str]:
    """What some of the ``words`` of an address could spell: each run of two or more that one name can hold, and each word
    that is long enough to be a name run together ("cv-karinlindqvist.pdf")."""
    for start in range(len(words) - 1):
        for end in range(start + 2, min(start + _NAME_WORDS, len(words)) + 1):
            yield " ".join(words[start:end])
    yield from (IN_ADDRESS + word for word in (_NUMBER.sub("", word) for word in words) if _TURNS <= len(word) <= _SLUG_MAX)


def _run_together(words: list[str], shortest: int = 0) -> Iterator[str]:
    """What ``words`` spell when they are a name and nothing else: a mailbox, a part of a path. One word shorter than
    ``shortest`` can only be one name."""
    letters = "".join(words)
    if not 0 < len(letters) <= _SLUG_MAX:
        return
    if len(words) == 1 and len(letters) < shortest:
        yield _IN_PART + letters
    elif len(letters) < _TURNS:             # a short name's order counts (``_any_order``): each is offered
        yield from (IN_ADDRESS + "".join(words[i:] + words[:i]) for i in range(len(words)))
    else:
        yield IN_ADDRESS + letters


def _from_email(address: str) -> Iterator[str]:
    """The names an e-mail address could spell: before the "@", less a "+tag" and digits."""
    words = re.findall(r"[^\W\d_]+", fold(address.split("@")[0]).split("+")[0])
    yield from _run_together(words)
    yield from _among(words)


def _from_url(url: str) -> Iterator[str]:
    """The names a web address could spell: words of it (a press article, ``/ny-vd-karin-lindqvist``), and each part of its
    path or query whole, less an ending (".html") and the number a profile's address ends in ("karin-lindqvist-1a2b",
    "karin-lindqvist2"). One short word only as such a part, or "/li-ion-batteries" would name everybody called Li."""
    folded = fold(unquote_plus(url))
    yield from _among(_WORDS.findall(folded))
    for part in _PATH_PARTS.split(_HOST.sub("", folded)):
        words = _WORDS.findall(_FILE_ENDING.sub("", part))
        ids = next((i for i, word in enumerate(words) if any(c.isdigit() for c in word)), len(words))
        yield from _run_together(words[:ids], _SLUG_MIN)
        begun = _NUMBER.sub("", "".join(words[ids:ids + 1]))
        if begun:
            yield from _run_together([*words[:ids], begun], _SLUG_MIN)


@functools.lru_cache(maxsize=1024)
def _kept(name: str) -> tuple[str, ...]:
    """The runs of letters every way of writing ``name`` keeps, as ``_letters`` reads a text: one that lacks any of them does
    not name the person, and is not taken apart into names."""
    if name.startswith(IN_ADDRESS):
        return ()
    whole = _NEN.sub("", name) if " " in name else name
    letters = [_PAIR.sub(" ", _plain(_MARKED.sub(" ", word))) for word in _WORDS.findall(whole)]
    return tuple(run for run in " ".join(letters).split() if len(run) >= _RUN_MIN)


def _near(folded: str, names: Iterable[str]) -> list[str]:
    """Those of ``names`` that ``folded`` can hold in some spelling (``_kept``)."""
    letters = _letters(folded)
    return [name for name in names if name and all(run in letters for run in _kept(name))]


def _made_from(names: Iterable[str]) -> set[str]:
    """What the entries of ``names`` are made from: one that was found in an address says so itself (:func:`known`)."""
    return {name[1:] if name.startswith(IN_ADDRESS) else entry(name) for name in names}


def _spells(offered_names: Iterable[str], names: Iterable[str]) -> bool:
    made = _made_from(names)
    return bool(made) and any(not made.isdisjoint(forms(one)) for one in offered_names)


def url_names(url: str, names: Iterable[str]) -> bool:
    """Whether a web address spells one of the folded ``names`` out."""
    near = _near(fold(unquote_plus(url)), names) if url else []
    return bool(near) and _spells(_from_url(url), near)


@functools.lru_cache(maxsize=1024)
def _short_forms(name: str) -> frozenset[str]:
    """An initial and the surname, either name alone, or a longer name's first and last: the same person only where a
    sentence has just named them."""
    words = [_letters(word) for word in _WORDS.findall(name)]
    if len(words) < 2:
        return frozenset()
    first, last = words[0], words[-1]
    return frozenset((first, last, first[0] + last, last + first[0], first + last[0], first + last, last + first))


def _email_names(address: str, names: Iterable[str], abbreviated: bool = False) -> bool:
    """Whether an e-mail address spells one of the folded ``names``. In a sentence that lost the name (``abbreviated``) an
    initial and the surname, or either name alone, is the same person."""
    names = list(names)
    if abbreviated:
        letters = _letters("".join(c for c in fold(address.split("@")[0]).split("+")[0] if c.isalpha()))
        if any(not _short_forms(name).isdisjoint((letters, *_paired(letters))) for name in names):
            return True
    near = _near(fold(address), names)
    return bool(near) and _spells(_from_email(address), near)


def _addressed(folded: str, names: Iterable[str]) -> bool:
    """Whether an e-mail address or a web address in ``folded`` spells one of ``names``."""
    if "@" not in folded and "://" not in folded:
        return False
    near = _near(fold(unquote_plus(folded)) if "%" in folded else folded, names)
    return bool(near) and (any(_email_names(found, near) for found in _EMAIL.findall(folded))
                           or any(url_names(found, near) for found in _URL.findall(folded)))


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
        if "://" in text:
            for url in _URL.findall(text):
                names.add(fold(url))                # somebody may have filed the address itself
                names.update(_from_url(url))
        if "@" in text:
            for address in _EMAIL.findall(text):
                names.add(fold(address))
                names.update(_from_email(address))
        for read in folds(text):
            names.update(_from_words(read))
    return names


def otherwise(text: str, names: Sequence[str]) -> list[str]:
    """The other ways ``text`` writes one of ``names`` in its words: those the index would find by their entries. One name
    alone has no other way: it counts as written."""
    near = _near(_one_form(text), [name for name in names if " " in name])
    if not near:
        return []
    made = _made_from(near)
    return [one for one in offered(text) if " " in one and one not in names and not made.isdisjoint(forms(one))]


def mentions(line: Any, names: Sequence[str]) -> bool:
    """Whether ``line`` names one of the folded ``names``: in words or in an address."""
    text = str(line)
    read = _read(text)              # spaces stay as they are: the pattern takes any run of them
    return any(_in_words(read, name) for name in names) or _addressed(read, names) \
        or any(_in_words(read, other) for other in otherwise(text, names))


# a page's tags, attribute names and style sheets are not words of it: "<li>" does not print anybody called Li
_TAG = re.compile(r"<[^<>]*>")
_STYLE = re.compile(r"<style\b.*?</style>", re.IGNORECASE | re.DOTALL)
_STYLE_END = re.compile("</style>", re.IGNORECASE)
_MARKUP = re.compile(r"</?[A-Za-z][\w:-]*|\s[\w:-]+=")


def prints_name(body: str, names: Sequence[str]) -> bool:
    """Whether a cached page prints one of ``names`` — in its HTML as stored, or as a reader sees it: a page writes
    "P&aring;hittsson", "P&#229;hittsson", "Gunnar&nbsp;Påhittsson" or "<strong>Gunnar</strong> Påhittsson", and every one
    of them is the name on the screen. A page is long and only a copy, so it is not asked for ``otherwise``."""
    def printed(text: str) -> bool:
        read = _read(text)
        return any(_in_words(read, name) for name in names) or _addressed(read, names)

    # up to the last sheet that ends: from every one that does not, a search to the page's end would take minutes
    closed = max((end.end() for end in _STYLE_END.finditer(body)), default=0)
    body = _STYLE.sub(" ", body[:closed]) + body[closed:]
    if printed(html.unescape(_TAG.sub(" ", body))):
        return True
    # inside a tag: an image's description, a meta tag, a structured-data block
    return printed(body) and printed(_MARKUP.sub(" ", body))


# ── the text without them ────────────────────────────────────────────────────

# a telephone number as pages write one: from "+" or a leading 0, then digits with spaces and the usual marks; not a
# date ("01.03.2024") or opening hours ("08.00-17.00")
_PHONE = re.compile(r"(?<![\w+/=.:])(?!\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?!\d))(?!\d{1,2}[.:]\d{2}\s?[\u2013-])"
                    r"(?:\+|\(?0)\d(?:[ \u00a0./()\u2013-]{0,2}\d){5,14}(?!\w)")
_SENTENCE_END = re.compile(r"[\n\r]+|(?<=[.!?])\s+(?=[A-ZÅÄÖÆØÜÉ])")


def spans(text: str, pattern: re.Pattern[str]) -> list[tuple[int, int]]:
    """Where ``pattern``, written for folded text, matches ``text`` as written: each character of the folded reading is
    traced back to the one it came from, so that a name is cut out and nothing else changes."""
    if text.isascii():
        return [match.span() for match in pattern.finditer(text.casefold())]
    folded: list[str] = []
    origin: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = start + 1
        while end < len(text) and unicodedata.combining(text[end]):     # a letter and its marks fold together
            end += 1
        piece = _read(text[start:end])
        folded.append(piece)
        origin += [(start, end)] * len(piece)
        start = end
    return [(origin[m.start()][0], origin[m.end() - 1][1]) for m in pattern.finditer("".join(folded)) if m.group()]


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
    names = [*names, *otherwise(text, names)]
    found = [span for name in names for span in spans(text, _name_pattern(name))]
    found += [m.span() for m in _URL.finditer(text) if url_names(m.group(), names)]
    found += [m.span() for m in _EMAIL.finditer(text) if _email_names(m.group(), names)]
    edges = [0, *(m.end() for m in _SENTENCE_END.finditer(text)), len(text)]
    named = {i for first, last in found for i in range(bisect_right(edges, first) - 1, bisect_left(edges, last))}
    for i in sorted(named):
        start, sentence = edges[i], text[edges[i]:edges[i + 1]]
        found += [(start + m.start(), start + m.end()) for m in _PHONE.finditer(sentence)]
        found += [(start + m.start(), start + m.end()) for m in _EMAIL.finditer(sentence)
                  if _email_names(m.group(), names, abbreviated=True)]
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

_COMPANY_WORDS = re.compile(r"[^\W_]+(?:/[^\W_]+)*")          # "A/S" is one form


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


def domain_names(label: str, names: Iterable[str]) -> bool:
    """Whether a domain's ``label`` ("karin-lindqvist-bygg", "ylvaqvarnstrom") is one of ``names``, the way ``is_their_company``
    reads a company's name, or is their letters run together in any order. The whole of it only: the name inside a longer
    word ("boekonomi" for a Bo Ek) is other words that share its letters."""
    words = [word for word in re.split(r"[-_]+", fold(label)) if word]
    letters, names = "".join(words), list(names)
    orders = [letters[i:] + letters[:i] for i in range(len(letters))] if len(letters) < _TURNS else [letters]
    return any(is_their_company(" ".join(words), name) for name in names if not name.startswith(IN_ADDRESS)) \
        or _spells([IN_ADDRESS + one for one in orders if one], names)
