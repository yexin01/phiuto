"""What the visitor's own text goes through before any model sees it (backend spec section 4, "Input hygiene").

In order: the Unicode strip (``knowledge.hygiene.normalise_text``: the ONE Python implementation, which the frontend's
``normalizeText`` twins), lone surrogates dropped, a pasted 32-hex share link replaced, a personnummer masked, a pasted key or
credential REFUSED, then an e-mail address, a phone number and a personal-profile link masked with linear patterns and the
result re-checked with ``contact.has_contact`` (still true: refused). Names are accepted (F11 b) but never vouched: the output
net blanks an echo, and the prompt says to speak of roles. ``untrusted.instructs`` is NEVER applied to the visitor's own text (its
module warning): it would refuse a plain question that says "ignore the second option".

A refusal is ``ChatRefused("chat_input_refused")``: a fixed sentence that does not echo the input and does not say which detector
fired. Linear throughout: every pattern is bounded, and the caps (2,000 and 12,000 characters) are the wire's."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .. import contact, redact
from ..knowledge.hygiene import drop_surrogates, normalise_text
from .vocab import ChatRefused

INPUT_TOTAL_MAX = 14_000          # 2,000 (message) + 12,000 (history), after cleaning
LINK_REMOVED = "[link removed]"
CONTACT_REMOVED = "[contact removed]"

_HEX32 = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?![0-9A-Fa-f])")
_EMAIL = re.compile(r"(?<![\w.+%-])[\w.+%-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,5}")
# a phone-shaped run: a plus or a trunk zero, then 5 to 12 more digits with the usual separators between. ``contact.phone``
# decides whether it is one (a date or opening hours are not), so this pattern only LOCATES the candidate
_PHONE = re.compile(r"(?<![\w+.,-])(?:\+\d{1,3}|0\d{1,3})(?:[ ().\-]?\d){5,12}(?!\w)")
_PROFILE = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:www\.)?(?:" + "|".join(re.escape(h) for h in sorted(contact.PROFILE_HOSTS)) + r")/\S{1,120}",
    re.I)


def strip_text(text: str) -> str:
    """The text as the length rules and the masks read it: lone surrogates out FIRST (one between a letter and its accent would
    otherwise keep them apart through NFC and make the cleaning not idempotent), then control, bidi, tag and zero-width characters
    out, NFC, ends trimmed. Total: a non-string is the empty string."""
    return normalise_text(drop_surrogates(text)).strip() if isinstance(text, str) else ""


def _phone_mask(match: re.Match[str]) -> str:
    return CONTACT_REMOVED if contact.phone(match.group(0), bare=False) else match.group(0)


def clean_text(text: str) -> str:
    """``text`` ready for a model, or ``ChatRefused("chat_input_refused")``."""
    out = _HEX32.sub(LINK_REMOVED, strip_text(text))
    out = redact.mask_personnummer(out)
    if any(redact.looks_like_key(token) for token in out.split()) or redact.scrub(out) != out:
        raise ChatRefused("chat_input_refused")                  # a key, a bearer token or a credential, pasted
    out = _EMAIL.sub(CONTACT_REMOVED, out)
    out = _PROFILE.sub(CONTACT_REMOVED, out)
    out = _PHONE.sub(_phone_mask, out)
    if contact.has_contact(out):                                 # a spelled-out address, a handle, a number the masks missed
        raise ChatRefused("chat_input_refused")
    return out


def clean_input(message: str, history: Sequence[dict[str, str]]) -> tuple[str, list[dict[str, str]]]:
    """The message and the history items (``{"role", "text"}``) through :func:`clean_text`. The whole must stay within
    :data:`INPUT_TOTAL_MAX` after cleaning; the wire's own caps keep it so, and this is the check that says it."""
    cleaned = clean_text(message)
    items = [{"role": item["role"], "text": clean_text(item["text"])} for item in history]
    if len(cleaned) + sum(len(item["text"]) for item in items) > INPUT_TOTAL_MAX:
        raise ChatRefused("chat_input_refused")
    return cleaned, items
