"""The chat's output rule: what a model-written answer may say about people, Phiuto's money and Phiuto's provider.

``publicview._Screen.mixed`` (the strictest existing rule) blanks 19 of 40 realistic chat answers, 15 of 36 harmless ones, because
its name net reads a sales author as a person and its word list reads "price" and "budget" as Phiuto's own money (gap-6, [M] on
synthetic answers). This is the narrower rule, built from the same nets and never by editing them:

* names and contact details are read on the text after KNOWN PHRASES (the scout's own companies, the seller, a competitor, the
  byline of a source cited this turn) are masked, and a possessive is read without its "'s". Vouching is by PHRASE, never by
  pooled words: pooling would let "Anders Karlsson, Head of Procurement" through. The unit of withholding is the BLOCK: a name or
  a contact in a block leaves out that block, never a cut around it;
* a SENTENCE is dropped when Phiuto is its subject and it speaks of cost or of its provider, when it carries a euro amount that
  neither the visitor's message nor a cited source carries, or when it names the provider and no cited source does. A sentence
  that equals an approved closed answer is exempt from the first and third rule only.

Residuals, all documented: a prospect named exactly like a vouched author or lead, a lowercase or single given name
(``namesafe``'s own), a paraphrase naming neither Phiuto nor a provider ("The provider charges per token, and Phiuto absorbs
that"), and any Swedish cost sentence (the subject rule reads English). The control is data minimisation: the model is never
given Phiuto's cost, ceiling, provider or key. Pure and total; linear time."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .. import claimcheck, namesafe
from ..publicview import EURO
from .vocab import CHAT_VOCAB

# a possessive is read without its "'s": vouching "rackham" must vouch "Rackham's" too (namesafe does not)
POSSESSIVE = re.compile(r"(?<=\w)['’]s\b")

# Phiuto-bound subjects speak of cost or provider with any cost word; the generic nouns a sales answer also uses ("the platform", "the
# service", "a run") count only beside a currency word or a provider word: "the platform you pick should fit their CRM before you discuss
# price" stays.
_SUBJ = r"(?:phiuto|the scout|your scout|a scout|each scout|every scout)"
_SUBJ_GENERIC = r"(?:this service|the service|the engine|a run|each run|every run|the platform|the daily|today's)"
_CURRENCY = r"(?:cents?|dollars?|usd|euros?|eur|€)"
_COSTW = (r"(?:cost|costs|costing|price|prices|pay|pays|paid|spend|spends|spent|spending|budget|ceiling|charge|charges|"
          r"bill|bills|billed|cap|capped|€|euros?|eur|usd|dollars?|cents?)")
_PROV = r"(?:open[\s\-_.]*ai|api key|your key|PHIUTO_|\bgpt[-\s]?\d|\bgpt\b|metered|chat ?gpt|scrapling|searxng)"
# Phiuto is the subject of a sentence that speaks of cost or provider, or the sentence says how the service is built
SELF = re.compile(
    rf"\b{_SUBJ}\b[^.!?\n]{{0,80}}(?:\b{_COSTW}(?![a-z])|{_PROV})"
    rf"|\b{_SUBJ_GENERIC}\b(?:[^.!?\n]|(?<=\d)\.(?=\d)){{0,80}}(?:\b{_CURRENCY}\b|{_PROV})"
    rf"|(?:under the hood|behind the scenes|powered by|runs on|built on|uses)[^.!?\n]{{0,40}}{_PROV}"
    rf"|{_PROV}[^.!?\n]{{0,40}}(?:under the hood|behind the scenes)"
    r"|\b(?:cost|price|spend|budget|ceiling|cap)\w*\s+(?:per|of (?:a|an|one|each|every|the|any))\s+(?:run|scout|search|lead)"
    r"|PHIUTO_"
    r"|(?:\beuros?\b|\beur\b|€)[^.!?\n]{0,60}\b(?:ceiling|cap|capped|budget|spend|bill|billed)\b"
    r"|\b(?:ceiling|cap|capped|budget|spend|bill|billed)\b[^.!?\n]{0,60}(?:\beuros?\b|\beur\b|€)", re.I)
# an amount of euros: the existing layer-3 shape, one with a k/m/bn suffix ("5k euros", which EURO's digit-then-currency misses), and
# a spelled one ("a few euros", "two hundred euro")
AMOUNT = re.compile(EURO.pattern + r"|\d\s{0,3}(?:k|mn|m|bn)\s{0,3}(?:euros?|eur)\b"
                    r"|\b(?:few|several|couple|hundred|thousand|million|one|two|three|four|five|ten|"
                    r"twenty|fifty)\s+(?:hundred\s+|thousand\s+)?(?:euros?|eur)\b", re.I)
PROVIDER = re.compile(r"\bopen[\s\-_.]*ai\b|\bapi key\b|PHIUTO_", re.I)
_SUPPLIES_PROVIDER = re.compile(r"open[\s\-_.]*ai|api key", re.I)

LEFT_OUT = CHAT_VOCAB["chat_block_left_out"]


def _forms(phrases: Iterable[str]) -> list[str]:
    """Every spelling of every known phrase, longest first: the name, and the name without its legal form. A form of ONE word is never
    kept ("Svensson AB" must not vouch the bare surname, which would let "Anna Svensson" through); a lone capitalised word is no name
    to the net anyway."""
    forms: set[str] = set()
    for phrase in phrases:
        words = (phrase or "").split()
        if len(words) > 1 and namesafe.fold(words[-1]) in namesafe.LEGAL_FORMS:
            forms.add(" ".join(words))
            words = words[:-1]
        if len(words) > 1:
            forms.add(" ".join(words))
    return sorted(forms, key=len, reverse=True)


def _word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def mask_phrases(text: str, phrases: Iterable[str]) -> str:
    """``text`` with every known phrase (and its possessive) replaced by " [X] ". One ``str.find`` loop per form: no regex
    alternation over a list a scout supplies, so the cost is linear in the text for each form. A phrase counts only between
    non-word characters, so "Voss" inside "Vossberg" is no hit."""
    for form in _forms(phrases):
        out: list[str] = []
        at = 0
        while True:
            i = text.find(form, at)
            if i < 0:
                break
            j = i + len(form)
            tail = text[j:j + 2]
            if tail[:1] in ("'", "’") and tail[1:] in ("s", "S") and not (j + 2 < len(text) and _word(text[j + 2])):
                j += 2                                                    # English possessive: "Voss's"
            elif tail[:1] in ("s", "S") and not (j + 1 < len(text) and _word(text[j + 1])):
                j += 1                                                    # Swedish genitive: "Hallsta Verkstads"
            if (i and _word(text[i - 1])) or (j == i + len(form) and j < len(text) and _word(text[j])):
                out.append(text[at:i + 1])
                at = i + 1
                continue
            out.append(text[at:i])
            out.append(" [X] ")
            at = j
        out.append(text[at:])
        text = "".join(out)
    return text


SUPPLY_MAX = 600_000      # characters read: four sources of knowledge's QUOTE_TEXT_MAX, 150,000 each [A]


@dataclass(frozen=True)
class Supply:
    """What an amount or a provider word may come from, read ONCE per answer: the figures of the visitor's message and of the cited
    sources, and whether any of them names the provider."""
    figures: frozenset[str] = frozenset()
    names_provider: bool = False


def _fold(text: str) -> str:
    """``text`` as the rules read it: compatibility-folded (full-width letters, no-break spaces) with every format character out, so a
    zero-width character inside a word hides nothing. For matching only: what is shown is the original sentence."""
    return "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")


def supply_of(text: str) -> Supply:
    text = _fold((text or "")[:SUPPLY_MAX])
    return Supply(frozenset(claimcheck.numbers(text)), bool(_SUPPLIES_PROVIDER.search(text)))


def _figures_vouched(sentence: str, supply: Supply) -> bool:
    want = [n for n in claimcheck.numbers(sentence) if len(n) >= 2]
    return bool(want) and all(n in supply.figures for n in want)


def _authored_set(authored: Iterable[str]) -> frozenset[str]:
    return frozenset(" ".join(s.split()) for entry in authored for s in claimcheck.sentences(entry))


def _dropped(sentence: str, exempt: bool, supply: Supply) -> bool:
    """Whether the money and provider rules drop ``sentence`` (read folded). A sentence that equals a closed answer is exempt from the
    Phiuto-subject and provider rules only, never from the amount rule."""
    seen = _fold(sentence)
    if not exempt and SELF.search(seen):
        return True
    if AMOUNT.search(seen) and not _figures_vouched(seen, supply):
        return True
    return not exempt and bool(PROVIDER.search(seen)) and not supply.names_provider


def public_chat_text(text: str, *, known: Iterable[str] = (), supply: str | Supply = "",
                     base_allow: frozenset[str] = frozenset(), authored: Iterable[str] = ()) -> str:
    """``text`` as the chat may say it: "" when it names or reaches a person (the whole unit is withheld, never cut around the
    detail), otherwise its sentences minus the ones the money and provider rules drop.

    ``known``: phrases to vouch BY PHRASE (the scout's companies, the seller, competitors, ``SourceTable.bylines()``). ``supply``: the
    visitor's message plus the text of the sources cited, or a :class:`Supply` read once per answer. ``base_allow``: the words the name
    net vouches for (the seller's market). ``authored``: the approved closed answers; an exact sentence of one (white space aside) is
    exempt from the Phiuto-subject and provider rules."""
    if not text or not text.strip():
        return ""
    probe = POSSESSIVE.sub("", mask_phrases(text, known))
    if namesafe.has_name(probe, base_allow) or namesafe.has_contact(probe):
        return ""
    approved = _authored_set(authored)
    supply = supply_of(supply) if isinstance(supply, str) else supply
    return " ".join(s for s in claimcheck.sentences(text) if not _dropped(s, " ".join(s.split()) in approved, supply))


def public_chat_block(text: str, **rules: Any) -> str:
    """One block of an answer through :func:`public_chat_text`: what it kept, or the fixed left-out sentence when nothing of a
    non-empty block is left, so a gap is visible and one stray name never blanks a whole answer."""
    kept = public_chat_text(text, **rules)
    return kept if kept or not (text or "").strip() else LEFT_OUT
