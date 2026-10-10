"""Characters that draw as nothing, taken out of text on its way to a model or a screen.

``normalise_text`` is the ONE Python implementation of the unseen-character rule (RC23): the backend's input hygiene
and its tool-result framing call it, and the frontend's ``normalizeText`` is its TypeScript twin. Both read the same
hostile-corpus fixture, so the code points below are written once, here, as numbers.

Stand-alone on purpose (``re`` and ``unicodedata`` only): it must not call ``htmltext.normalise`` (NFKC, case-fold,
whitespace collapse: the datamark and the model's reading both depend on case and line breaks) nor
``untrusted._NEVER_SHOWN`` (bidi and tag characters only). Pure: no file, no network, no clock.
"""

from __future__ import annotations

import re
import unicodedata

# Inclusive code-point ranges that are removed. C0 and C1 controls except tab (0x09) and newline (0x0A); the
# zero-width and direction marks U+200B..U+200F; the word joiner; the byte-order mark; the bidi embeddings and
# isolates; and the whole Unicode tag block, which draws as nothing and which a model reads as ASCII. U+034F (the
# combining grapheme joiner) is deliberately not here, and neither are U+007F, U+00AD or U+2028/U+2029.
STRIPPED_RANGES: tuple[tuple[int, int], ...] = (
    (0x0000, 0x0008), (0x000B, 0x001F), (0x0080, 0x009F),
    (0x200B, 0x200F), (0x2060, 0x2060), (0xFEFF, 0xFEFF),
    (0x202A, 0x202E), (0x2066, 0x2069), (0xE0000, 0xE007F),
)
_STRIPPED = re.compile("[" + "".join(f"\\U{low:08x}-\\U{high:08x}" for low, high in STRIPPED_RANGES) + "]")
_SURROGATES = re.compile("[\U0000d800-\U0000dfff]")


def drop_surrogates(text: str) -> str:
    """``text`` without lone surrogates (a JSON ``"\\ud800"``, or an emoji a search engine cut in half): the one thing
    ``normalise_text`` keeps that UTF-8 cannot carry, so a tool result or a wire field holding one would raise
    ``UnicodeEncodeError`` when the request or the frame is encoded. A value that is not a string is empty."""
    return _SURROGATES.sub("", text) if isinstance(text, str) else ""


def normalise_text(text: str) -> str:
    """``text`` without its unseen characters, then in Unicode normal form C. The order is the rule: strip FIRST, so
    "e", U+200B, U+0301 becomes the one code point U+00E9 (composing first would leave the zero-width space between
    them and the accent unattached). Case, tabs and line breaks are kept. A value that is not a string is empty."""
    if not isinstance(text, str):
        return ""
    return unicodedata.normalize("NFC", _STRIPPED.sub("", text))
