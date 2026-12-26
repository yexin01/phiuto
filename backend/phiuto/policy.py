"""The acceptable-use policy a brief is held to (identity/12 §6.4(9); spec §7): what ``POST /api/runs`` refuses before
anything is spent. Moved verbatim from ``server.py`` (WP23), which re-exports :func:`recruiting_refusal`."""

from __future__ import annotations

import re
from collections.abc import Iterable

# ── acceptable use (identity/12 §6.4(9); spec §7) ────────────────────────────

# Conservative on purpose: phrases that ask Phiuto for people TO HIRE, never a judgement about the
# seller's sector. "We sell recruiting software to HR managers" and "our buyers are headhunting
# firms" are ordinary goals and pass; "headhunt" is matched as the bare verb only.
#
# Two lists, by what a text is. An offer says what somebody SELLS ("software that helps teams find candidates"), so it is
# held only to the phrases that ask for people for oneself.
_ASKS_FOR_HIRES = (r"candidates? (?:to|for) hire|people to hire|recruit(?:ing)? for us|hire for us|"
                   r"kandidater att (?:anställa|rekrytera)|rekrytera (?:åt|till|för) oss")
# A brief or a role to reach says who is WANTED, and there these ask for the same.
_ALSO_WANTED = (r"(?:find|source|sourcing) candidates|job ?seekers?|headhunt|(?:hitta|söka?) kandidater|"
                r"arbetssökande|jobbsökande|kandidatsökning|headhunta")
_IN_AN_OFFER = re.compile(rf"\b(?:{_ASKS_FOR_HIRES})\b")
_IN_A_BRIEF = re.compile(rf"\b(?:{_ASKS_FOR_HIRES}|{_ALSO_WANTED})\b")
_RECRUITING_REFUSAL = ("Phiuto finds companies and the people who buy from you. It does not look for people to hire, "
                       "so a brief that asks for candidates, job seekers or recruiting on your behalf is refused. "
                       "Selling to HR or recruiting teams is fine — describe them as your buyers.")


def recruiting_refusal(*texts: str, offers: Iterable[str] = ()) -> str | None:
    """The refusal sentence when a brief or a role in ``texts``, or what is sold in ``offers``, asks for people to hire,
    else ``None``."""
    for asked, held in ((_IN_A_BRIEF, texts), (_IN_AN_OFFER, offers)):
        for text in held:
            folded = " ".join(re.sub(r"[-_/]+", " ", text.casefold()).split())
            if asked.search(folded):
                return _RECRUITING_REFUSAL
    return None
