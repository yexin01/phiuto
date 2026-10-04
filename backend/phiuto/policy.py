"""The acceptable-use policy a brief is held to (identity/12 §6.4(9); spec §7): what ``POST /api/runs`` refuses before
anything is spent. Moved verbatim from ``server.py`` (WP23), which re-exports :func:`recruiting_refusal`."""

from __future__ import annotations

import re



# ── acceptable use (identity/12 §6.4(9); spec §7) ────────────────────────────

# Conservative on purpose: phrases that ask Phiuto for people TO HIRE, never a judgement about the
# seller's sector. "We sell recruiting software to HR managers" and "our buyers are headhunting
# firms" are ordinary goals and pass; "headhunt" is matched as the bare verb only.
_RECRUITING = re.compile(
    r"\b(?:candidates? (?:to|for) hire|(?:find|source|sourcing) candidates|people to hire|job ?seekers?|"
    r"recruit(?:ing)? for us|hire for us|talent sourcing|headhunt|"
    r"kandidater att (?:anställa|rekrytera)|(?:hitta|söka?) kandidater|arbetssökande|jobbsökande|"
    r"rekrytera (?:åt|till|för) oss|kandidatsökning|headhunta)\b")
_RECRUITING_REFUSAL = ("Phiuto finds companies and the people who buy from you. It does not look for people to hire, "
                       "so a brief that asks for candidates, job seekers or recruiting on your behalf is refused. "
                       "Selling to HR or recruiting teams is fine — describe them as your buyers.")


def recruiting_refusal(*texts: str) -> str | None:
    """The refusal sentence when a brief asks for people to hire, else ``None``."""
    for text in texts:
        folded = " ".join(re.sub(r"[-_/]+", " ", text.casefold()).split())
        if _RECRUITING.search(folded):
            return _RECRUITING_REFUSAL
    return None
