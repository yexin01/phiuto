"""What a public scout's visitor may say about COMPANIES beside the brief, and what "scout again" carries over from the
scout before.

Everything here is closed or shape-checked: bare domains to leave out, codes from fixed lists and a count from a fixed
list. A code becomes a fixed sentence written here, so no text a page, a model or a visitor wrote reaches the next
search this way, and nothing here can hold a person's name, address or a free line. A domain can spell a sole trader's
name: it stays in the scout's own workspace and is removed with it."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args

from .models import ProductModel
from .urls import ascii_host, isolated_site

NotFor = Literal["public_sector", "non_profit", "consultancies", "resellers", "consumer_businesses"]
SizeBand = Literal["1-9", "10-49", "50-249", "250+"]
LeadCount = Literal[3, 5, 10]

# the chips of "not for", and what each says to the scout (``RunOptions.disqualifiers``)
NOT_FOR: Mapping[str, str] = {
    "public_sector": "a public authority, municipality or other public-sector body",
    "non_profit": "a non-profit organisation or association",
    "consultancies": "a consultancy or agency that sells its people's time",
    "resellers": "a reseller or distributor of other companies' products",
    "consumer_businesses": "a business that sells mainly to consumers",
}
# the reasons of a "not a fit" mark (``outcomes.REASONS["bad_fit"]``) that describe a KIND of company. "already a
# customer" and "other" describe none: the company itself is left out as one already shown.
NOT_FIT_REASONS: Mapping[str, str] = {
    "wrong_sector": "a company in a sector that has no use for what the seller offers",
    "too_small": "a very small company, with only a handful of employees",
    "too_big": "a very large company or a large corporate group",
    "wrong_geo": "a company based outside the market the seller asked for",
    "competitor": "a company that sells what the seller sells, a competitor",
}
SIZE_BANDS: Mapping[str, tuple[int, int | None]] = {
    "1-9": (1, 9), "10-49": (10, 49), "50-249": (50, 249), "250+": (250, None)}
LEAD_CHOICES: tuple[int, ...] = get_args(LeadCount)
MAX_EXCLUDE = 20                    # what a visitor may type; companies already shown come on top
_MAX_DOMAIN_CHARS = 253
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_TLD = re.compile(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}")


def exclude_domain(raw: object) -> str:
    """``raw`` as discovery compares a company's domain, or "" when it is not a bare domain: nothing with an "@", a
    space, a scheme, a port, a path, a query or a fragment, and no IP address or single word."""
    if not isinstance(raw, str):
        return ""
    text = raw.strip().casefold().removesuffix(".")
    if not text or len(text) > _MAX_DOMAIN_CHARS or any(c.isspace() or c in "@/\\:?#" for c in text):
        return ""
    labels = ascii_host(text).split(".")
    if len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels) or not _TLD.fullmatch(labels[-1]):
        return ""
    return isolated_site(text)


def _unique(*groups: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for group in groups for item in group if item))


@dataclass(frozen=True)
class CompanyInputs:
    """What narrows one public scout beside its brief. ``not_fit``: reasons of the scout before's "not a fit" marks."""

    exclude: tuple[str, ...] = ()
    not_for: tuple[str, ...] = ()
    not_fit: tuple[str, ...] = ()
    size_band: str = ""
    n_leads: int | None = None

    def checked(self) -> CompanyInputs:
        """This, once more held to the closed sets — ``tenancy.start_public``'s own check, so a caller that skipped the
        route's cannot put a visitor's text in a prompt. ``ValueError`` for anything outside them."""
        domains = [exclude_domain(value) for value in self.exclude]
        if not all(domains):
            raise ValueError("an exclusion of a public scout is a bare domain")
        if set(self.not_for) - set(NOT_FOR) or set(self.not_fit) - set(NOT_FIT_REASONS):
            raise ValueError("not one of the closed codes")
        if self.size_band and self.size_band not in SIZE_BANDS:
            raise ValueError("not a size band")
        if self.n_leads is not None and self.n_leads not in LEAD_CHOICES:
            raise ValueError("not a lead count a visitor may choose")
        return CompanyInputs(_unique(domains), _unique(self.not_for), _unique(self.not_fit), self.size_band,
                             self.n_leads)

    def disqualifiers(self) -> list[str]:
        """The fixed sentences of the codes, what the visitor said by marking first. A goal tests every one of them
        (``understand.compile_goal``)."""
        return [*(NOT_FIT_REASONS[reason] for reason in self.not_fit), *(NOT_FOR[code] for code in self.not_for)]


@dataclass(frozen=True)
class PreviousScout:
    """What "scout again" reads from the caller's own earlier scout: the domains it showed, what it was already told to
    leave out, its closed choices, and the website and brief it ran with."""

    shown: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    not_for: tuple[str, ...] = ()
    not_fit: tuple[str, ...] = ()
    size_band: str = ""
    n_leads: int | None = None
    market: tuple[str, ...] = ()
    brief: str = ""
    personas: tuple[str, ...] = ()
    website: str = ""


def previous_scout(run: Mapping[str, Any], marks: Iterable[Any]) -> PreviousScout:
    """``run`` (its stored row) and its current ``marks`` (``marks.current``) as :class:`PreviousScout`. Codes are read
    back from the run's own fixed sentences, so a chain of scouts keeps what each one was told."""
    options = run.get("options") or {}
    leads = (run.get("result") or {}).get("leads") or []
    told = set(options.get("disqualifiers") or [])
    reasons = {mark.reason for mark in marks if mark.mark == "bad_fit"}
    size_band, n_leads = str(options.get("size_band") or ""), options.get("n_leads")
    return PreviousScout(
        shown=_unique(exclude_domain((lead.get("company") or {}).get("domain")) for lead in leads),
        excluded=_unique(exclude_domain(value) for value in options.get("exclusions") or []),
        not_for=tuple(code for code, sentence in NOT_FOR.items() if sentence in told),
        not_fit=tuple(reason for reason, sentence in NOT_FIT_REASONS.items() if reason in reasons or sentence in told),
        size_band=size_band if size_band in SIZE_BANDS else "",
        n_leads=n_leads if n_leads in LEAD_CHOICES else None,
        market=tuple(options.get("geographies") or ()),
        brief=str(options.get("brief") or ""),
        personas=tuple(options.get("persona_titles") or ()),
        website=str(run.get("website") or ""))


def again(asked: CompanyInputs, before: PreviousScout) -> CompanyInputs:
    """``asked`` for a scout that follows ``before``: everything ``before`` showed or left out stays out, its marks and
    its chips stay, and a size or a count not asked for again is kept."""
    return CompanyInputs(
        exclude=_unique(before.shown, before.excluded, asked.exclude),
        not_for=_unique(asked.not_for, before.not_for),
        not_fit=before.not_fit,
        size_band=asked.size_band or before.size_band,
        n_leads=asked.n_leads or before.n_leads)


def sized(model: ProductModel, band: str) -> ProductModel:
    """``model`` aiming at the size the seller chose, or as it was read when they chose none. A copy: what the page
    shows as read from the site stays as read."""
    bounds = SIZE_BANDS.get(band)
    if bounds is None:
        return model
    return model.model_copy(update={"icp": model.icp.model_copy(update={"size_min": bounds[0], "size_max": bounds[1]})})
