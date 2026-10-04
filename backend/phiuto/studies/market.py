"""What every study of the seller's market shares (ledger Rulings 9, 13, 46; B5 REVISION 3; C3 brief): the words it may
ask in, the ONE theme step, and the study it builds. Reddit wrote them (B5); Hacker News is the second study through
them (C3: "the SAME theme step as Reddit"), so they live here, once, and a study adds only how it reads its platform.

* **The questions** (:func:`market_queries`): the market's words, never a person's — the product category, two named
  competitors, the seller's value claims, each clipped to a few words; a phrase that names someone or carries a contact
  detail is left out, whoever wrote it.
* **The themes** (:func:`ask_themes`, :func:`build_study`): one fast-tier call shown the numbered titles and nothing
  else. A theme must cite titles that exist (Ruling 13), and one that names a website or an account, addresses a model
  or points at a deny-listed platform is dropped (REVISION 3, :func:`clean_theme`). The client only ever receives
  ``Study.top``, so the kept themes' indexes point there.
* **A visitor's scout** (Rulings 15, 47, at the source): an item whose title names someone is not kept
  (:func:`screened`), and neither is a theme that does — before the themes call, and before the study is stored.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from .. import namesafe
from ..context import Ctx
from ..llm import soft
from ..models import GoalSpec, ProductModel, Study, StudyItem, StudyName, StudyTheme
# The theme lint's host and deny-list tests are the playbook's own rules (REVISION 3: import, never copy — one rule for
# what a model may point at), imported so there is one definition.
from ..strategy import deny_hit, hosts_in
from ..untrusted import reads_as_instruction

QUERY_WORDS = 8
TITLE_CHARS = 300
TOP = 12                    # what the client receives (Ruling 13)
MAX_THEMES = 6
THEME_CHARS = 120
# RULING 2026-09-30 19:05 (2), Ruling 9 (no usernames): an account named in a title or a theme — the way Reddit writes
# one ("u/erik_b", "/u/erik_b", the profile community "r/u_erik_b"), or an "@erik_b" handle. The first half is
# contact._REDDIT (private there, so copied rather than imported); contact.py's net over everything a visitor reads is
# the second net, and this one keeps hosted and local results free of usernames too. Not after a letter or a slash
# ("you/your", a URL's own path), and an "@" inside an e-mail address is no handle. The third half is an account written
# as its address — "reddit.com/u/erik_b", "www.reddit.com/user/erik_b", with or without a scheme (B5 re-review minor,
# Q1 REVISION 7): after a slash or a dot, where the first half never looks. A test holds contact._REDDIT inside this.
_ACCOUNT = re.compile(r"(?<![\w/])(?:/?u/[A-Za-z0-9_-]{3,20}|/?r/u_[A-Za-z0-9_-]{3,20})(?![\w-])"
                      r"|(?<![\w@])@[A-Za-z0-9_]{2,}|reddit\.com/(?:u|user)/[A-Za-z0-9_-]{3,20}", re.I)


def names_account(text: str) -> bool:
    """Does ``text`` name an account or a handle (:data:`_ACCOUNT`)? An item whose title does is not kept, and a theme
    that does is dropped: a study keeps no username (Ruling 9)."""
    return bool(_ACCOUNT.search(text or ""))


# ── the questions ────────────────────────────────────────────────────────────


def study_allow(model: ProductModel, goal: GoalSpec) -> frozenset[str]:
    """What a study's own words vouch for — the seller, its competitors, its offer and category — so the name net does
    not read "Reportly Cloud" as a person. A subset of ``deliver._allow``: the market words a study asks about."""
    return (namesafe.firm_set(model.seller_name, *goal.competitors, *(c.name for c in model.competitors))
            | namesafe.vouchable(model.offer.value, model.category.value))


def market_queries(model: ProductModel, goal: GoalSpec, most: int) -> list[str]:
    """Up to ``most`` things to ask a platform about the seller's market, in the market's words only (B5 brief §2): the
    product category (the offer when there is none), two named competitors, three of the seller's value claims — each
    clipped to a few words. Never a person: a phrase that names someone or carries a contact detail is left out,
    whoever wrote it."""
    rivals: list[str] = []
    for name in (*goal.competitors, *(c.name for c in model.competitors)):
        if name.strip() and name.strip().casefold() not in {r.casefold() for r in rivals}:
            rivals.append(name.strip())
    wanted = [model.category.value or model.offer.value, *rivals[:2], *(vp.claim for vp in model.value_props[:3])]
    allow = study_allow(model, goal)
    queries: list[str] = []
    for text in wanted:
        query = " ".join(text.split()[:QUERY_WORDS])
        if (query and query.casefold() not in {q.casefold() for q in queries}
                and not namesafe.has_name(query, allow) and not namesafe.has_contact(query)):
            queries.append(query)
    return queries[:most]


# ── the themes ───────────────────────────────────────────────────────────────


class ThemeOut(BaseModel):
    theme: str = Field(description="What several of the posts say, in one short plain sentence of your own")
    post_indexes: list[int] = Field(description="The numbers of the posts that say it, as numbered in the list")


class ThemesOut(BaseModel):
    themes: list[ThemeOut] = Field(description="3 to 6 themes; fewer when the posts do not support more")


def clean_theme(text: str) -> str:
    """A theme as a study keeps it, or "" (REVISION 3): a model's words over titles strangers wrote, so it names no
    website and no account, reads as no instruction and points at no deny-listed platform; at most
    :data:`THEME_CHARS` characters, clipped between words, never inside one."""
    line = " ".join((text or "").split())
    if not line or reads_as_instruction(line) or hosts_in(line) or deny_hit(line) or names_account(line):
        return ""
    if len(line) <= THEME_CHARS:
        return line
    head = line[:THEME_CHARS + 1]
    return (head.rsplit(" ", 1)[0] if " " in head else head[:THEME_CHARS]).rstrip(" ,;:-–—")


def build_study(study: StudyName, source: Literal["api", "search"], n_queries: int, n_hits: int,
                items: list[StudyItem], themes: list[ThemeOut]) -> Study:
    """The study from the items the themes call was shown (numbered from 1) and what it answered. A theme keeps the
    items it cites that exist, and goes when none does or when its words fail :func:`clean_theme`; at most six stay.
    ``top`` — all a client ever receives — is every item a kept theme cites (by score), then the highest-scored others,
    at most twelve; each theme's indexes are remapped into it, and a theme left pointing at nothing there goes."""
    grounded: list[tuple[str, list[int]]] = []
    for out in themes:
        text = clean_theme(out.theme)
        cited = sorted({i - 1 for i in out.post_indexes if 1 <= i <= len(items)})
        if text and cited:
            grounded.append((text, cited))
        if len(grounded) == MAX_THEMES:
            break
    order = sorted(range(len(items)), key=lambda i: (-items[i].score, i))
    cited_ids = {i for _text, cited in grounded for i in cited}
    top_ids = ([i for i in order if i in cited_ids] + [i for i in order if i not in cited_ids])[:TOP]
    where = {old: new for new, old in enumerate(top_ids)}
    kept = [StudyTheme(theme=text, posts=sorted(where[i] for i in cited if i in where)) for text, cited in grounded]
    return Study(study=study, source=source, n_queries=n_queries, n_hits=n_hits,
                 themes=[theme for theme in kept if theme.posts], top=[items[i] for i in top_ids])


def screened(item: StudyItem, allow: frozenset[str], known: set[str]) -> StudyItem | None:
    """An item as a visitor's scout keeps it (progress Ruling 47, at the source): its title whole or not at all, its
    address cut to the host when its path spells a name — and no item whose title names someone."""
    title = namesafe.safe_text(item.title, allow, known)
    if not title:
        return None
    return item.model_copy(update={"title": title, "url": namesafe.safe_url(item.url, known, allow)})


async def ask_themes(ctx: Ctx, seam: str, system: str, lines: list[str], *, study: str,
                     allow: frozenset[str]) -> list[ThemeOut]:
    """The one themes call: a fast-tier model shown ``lines`` — one per item, each already through
    ``untrusted.shown`` — numbered from 1, and nothing else. A failure is one warn naming ``study`` and no themes; a
    ``BudgetExceeded`` propagates, as at every metered seam. In a visitor's scout a theme that names someone is
    blanked here, so :func:`build_study` drops it."""
    if not lines:
        return []
    listing = "\n".join(f"{n}. {line}" for n, line in enumerate(lines, 1))
    out = await soft(ctx, f"The {study} study's themes could not be read: {{kind}}", lambda: ctx.llm.structured(
        seam, system, f"POSTS:\n{listing}", ThemesOut, tier="fast"), None)
    themes = out.themes if out is not None else []
    if ctx.s.visitor:
        themes = [ThemeOut(theme=namesafe.safe_text(t.theme, allow, ctx.known_names), post_indexes=t.post_indexes)
                  for t in themes]
    return themes
