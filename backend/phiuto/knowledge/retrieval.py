"""Pure-Python BM25 over a small corpus (knowledge spec section 5): no ``sqlite3`` FTS5, no dependency.

The deploy image's SQLite build is unchecked, so the index is built in memory at start: the handbook is 28
entries and the craft pack (K1) about 150 documents, which is milliseconds. One scoring function serves the
handbook (this phase), the craft pack (K1) and the NACE-label match in ``market_size`` (K2).

Tokens: NFKC, case-fold, ``htmltext.fold_letters`` (å ä ö to a a o: a few English collisions are accepted),
``\\w+``, a stop list, and a conservative suffix stripper that never leaves a stem under four characters. Compound
words are not split; a document's ``keywords`` carry the common ones.

``Index.search`` returns, besides the raw BM25 score, a **coverage** in [0, 1): the score divided by the best a
document could score for these query terms (an unseen term counts at the highest idf, so a question padded with
words the corpus has never met scores low). A raw BM25 score grows with the number of query terms, so one
threshold on it would mean a different thing for a 4-word and a 20-word question; coverage does not.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from ..htmltext import fold_letters

K1 = 1.2
B = 0.75
TITLE_WEIGHT = 3
KEYWORD_WEIGHT = 3
MIN_STEM = 4
QUERY_MAX_CHARS = 4_000      # [S] twice the backend's 2,000-character message cap; a longer query is cut, never scanned
QUERY_MAX_TERMS = 64          # [S] distinct index terms one search weighs; a 25-word question never reaches it

_WORD = re.compile(r"\w+")
# English and Swedish function words, already folded (för is "for", på is "pa", är is "ar")
STOP = frozenset("""
a an and are as at be been but by can could do does did for from had has have how i if in is it its me my of on or
our so than that the their them then there these they this to was we were what when where which who whom why will
with would you your
och att det den detta en ett som av pa ar har kan jag du vi ni de dem inte med om till hur vad vilken vilka eller
men ska skulle sig var vara
""".split())
_SUFFIXES = ("ing", "ar", "or", "er", "en", "et", "na", "ne", "de", "ed", "es", "s")


def fold(text: str) -> str:
    """NFKC, case-folded, Nordic letters plain: the one fold both the index and the question go through."""
    return fold_letters(unicodedata.normalize("NFKC", text))


def raw_tokens(text: str) -> list[str]:
    """Every word of ``text`` after :func:`fold`, stop words and all (what ``is_action_request`` and the 25-token
    length rule count)."""
    return _WORD.findall(fold(text))


def stem(word: str) -> str:
    """Strip a plural or an ending, repeatedly, never below :data:`MIN_STEM` characters, then one final silent "e", "y" or
    "i" ("filters", "filter" and "filtering" meet; so do "delete" and "deleting", "company" and "companies"). Linear: the
    end moves, the word is never copied."""
    end = len(word)
    while True:
        for suffix in _SUFFIXES:
            if end - len(suffix) >= MIN_STEM and word.endswith(suffix, 0, end):
                end -= len(suffix)
                break
        else:
            break
    if end > MIN_STEM and word[end - 1] in "eyi":
        end -= 1
    return word[:end]


def tokens(text: str) -> list[str]:
    """The index terms of ``text``: stop words dropped, one-letter words dropped, the rest stemmed."""
    return [stem(w) for w in raw_tokens(text) if w not in STOP and len(w) > 1]


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    keywords: tuple[str, ...]
    body: str


@dataclass(frozen=True)
class Hit:
    id: str
    score: float        # raw BM25
    coverage: float     # score / the best these query terms could score: 0.0 to under 1.0
    matched: int = 0    # how many distinct query terms the document holds
    in_title: bool = False   # whether one of them is in the document's title


class Index:
    """An immutable BM25 index. Build it once; ``search`` is read-only and safe to call from any thread."""

    def __init__(self, docs: list[Doc]) -> None:
        ids = [d.id for d in docs]
        if len(set(ids)) != len(ids):
            raise ValueError("retrieval: duplicate document id")
        self._ids = ids
        self._tf: list[Counter[str]] = []
        self._title = [frozenset(tokens(d.title)) for d in docs]
        for d in docs:
            tf: Counter[str] = Counter()
            for t in tokens(d.title):
                tf[t] += TITLE_WEIGHT
            for phrase in d.keywords:
                for t in tokens(phrase):
                    tf[t] += KEYWORD_WEIGHT
            for t in tokens(d.body):
                tf[t] += 1
            self._tf.append(tf)
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if sum(self._len) else 1.0     # an all-empty corpus never divides by zero
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(docs)
        self._idf = {t: math.log(1.0 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self._idf_unseen = math.log(1.0 + (n + 0.5) / 0.5)

    def __len__(self) -> int:
        return len(self._ids)

    def search(self, query: str, limit: int = 3) -> list[Hit]:
        """The best ``limit`` documents for ``query``, best first, ties by corpus order; ``[]`` when the query has
        no index term or no document shares one. Bounded: the query is cut at :data:`QUERY_MAX_CHARS` and weighs at most
        :data:`QUERY_MAX_TERMS` distinct terms, so one call is linear in the documents (about 0.1 ms for 500)."""
        terms = sorted(list(dict.fromkeys(tokens(query[:QUERY_MAX_CHARS])))[:QUERY_MAX_TERMS])
        if not terms or not self._ids:
            return []
        ceiling = sum(self._idf.get(t, self._idf_unseen) * (K1 + 1.0) for t in terms)
        hits: list[Hit] = []
        for i, tf in enumerate(self._tf):
            norm = K1 * (1.0 - B + B * self._len[i] / self._avg)
            score, held = 0.0, []
            for t in terms:
                f = tf.get(t, 0)
                if f:
                    held.append(t)
                    score += self._idf[t] * f * (K1 + 1.0) / (f + norm)
            if score > 0.0:
                hits.append(Hit(self._ids[i], score, score / ceiling, len(held), any(t in self._title[i] for t in held)))
        hits.sort(key=lambda h: -h.score)
        return hits[:limit]
