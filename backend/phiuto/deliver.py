"""Rung D and delivery — turning findings into a **Lead Dossier** (``identity/14`` §8).

Everything here except the approach draft is deterministic, versioned code:

* **Confidence** is three dials computed from corroboration, source quality and
  recency. The headline is the *minimum* of the critical dials, with the limiting
  one named — a perfect company with an unverified person is not a 75% lead, it is a
  lead with a person problem, and averaging would hide exactly that.
* **Why / why-not**: the why-not section is never empty and never hidden.
* **Routing** recommends who should do what. One hard rule: nothing below the
  confidence floor is ever routed to automation.
* **The approach draft** is the one model call, and it is evidence-bound: the model
  sees a numbered list of grounded facts and may rely on nothing else — about the seller, only
  what the seller's own material says, in its words. Fact ids it cites are checked; the numbers
  never reach the seller (they exist in the prompt only), and "facts worth raising" are the
  verified facts themselves, never the model's wording. Phiuto never sends anything.
* **The playbook reaches the draft as facts, not as instructions** (``docs/adr/0011``, design
  spec §8). When the run has one, the play for the lead's best-matching segment adds its messaging
  themes that carry a verbatim quote from the seller's own material to the numbered list — the
  theme labelled as Phiuto's wording, the quote as the seller's — so the seller can tell a playbook
  fact from a fact about the lead. It is read from the run row, so the version the seller approved
  at the review pause is the one that counts.
* **A stored lead can lose its person** (an erasure): :func:`without_person` and
  :func:`rerank_stored` recompute what described them by the same rules.
* **A run that collects no names** (``Settings.people`` off — a public scout, founder decision
  2026-09-28) is scored, routed, drafted and reported on the company alone: a person it never looked
  for is not a shortfall, and nothing here then speaks of one. ``visitor`` (an anonymous reader) keeps
  money and ceilings out of the sentences this module writes — and, through :func:`scrub_lead` and
  :func:`scrub_rejected`, every quote, reason, summary and URL a page or a model wrote that names a person
  (progress Rulings 47 and 62), and every playbook proof that does before an approach is drafted.
"""

from __future__ import annotations

import asyncio
import csv
from dataclasses import dataclass
import html
import io
import json
import logging
import re
import time
from collections.abc import Mapping
from typing import Any, Callable

from pydantic import ValidationError

from . import extras, namesafe, newsroom, timeline
from .config import Settings
from .claimcheck import FILLER_RISK, check, has_filler, supported_text
from .context import Ctx, UntrustedText
from .htmltext import valid_orgnr
from .jev import note as jev_note
from .llm import cost_scope, count_refusal, soft
from .matrix import most_rejecting
from .models import (
    Approach, Company, CompetitorView, Confidence, CriterionResult, CriterionStep, Evidence, FunnelStep, GapReport,
    GoalSpec, Lead, MarketEstimate, ProductModel, Rejected, Routing, RunResult, SIGNALS, Signal,
)
from .politeness import model_may_use_words_of
from .schemas import ApproachOut
from .sourceyield import candidates_in, yield_by_source
from .strategy import (GtmStrategy, best_segment, is_not_for_criterion, is_segment_criterion, load_strategy,
                       messaging_facts)

log = logging.getLogger("phiuto.deliver")
CONFIDENCE_VERSION = "confidence-v2"
OUTSIDE_SIZE_BAND = "outside_size_band"   # a lead's gap: a register puts it outside the size the seller asked for
_PROVEN_HEADLINE = 0.6          # below it a person should check the lead before any touch (recommend_route)


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


# The lines compute_confidence, explain and raise_confidence write about a lead's PERSON — named once,
# because an erasure that takes the person away (store._tombstone) must take exactly these with it.
_OWN_SITE_BASIS = "Person named with a title on the company's own site."
_PRESS_BASIS = "Person named in press only — not on the company's own site."
_CORROBORATED_BASIS = "Role corroborated by an independent source."
_SINGLE_SOURCE_BASIS = "Role is single-source and undated — the site does not say since when."
_BROKER_BASIS = "Person reported by a people-data provider only — no page of the company or press names them."
_FALLBACK_BASIS = "No role in the target function is published; this is the fallback owner."
_PERSON_BASIS = frozenset({_OWN_SITE_BASIS, _PRESS_BASIS, _BROKER_BASIS, _CORROBORATED_BASIS, _SINGLE_SOURCE_BASIS, _FALLBACK_BASIS})
NOBODY_IDENTIFIABLE = "person identification (nobody publicly identifiable)"
# an untestable company is never searched for a person (engine._process_company): saying nobody is identifiable would be
# a finding nobody made
NOT_LOOKED_FOR = "person identification (not looked for: the fit was not established)"
_NOT_LOOKED_WHY_NOT = "No person was looked for: the company's fit was not established."
TIMING_NOT_CHECKED = "timing_not_checked"         # a lead's gap: the study of its news did not run, so no signal and
#                                                   no absence of one is known
_TIMING_NOT_CHECKED = "Timing was not checked: the search for recent news about them did not complete."
# an untestable company's news is not looked for either: "none was found" would be a finding nobody made
_NEWS_NOT_LOOKED_FOR = "No news about them was looked for: the company's fit was not established."
_CHECK_TIMING_STEP = "Run again, or look for recent news yourself: timing was not checked."
PEOPLE_SEARCH_FAILED = "people_search_failed"     # a lead's gap: the search for its person failed, so nothing is known
_NO_ROUTE_WHY_NOT = "No work contact route is published for this person — reach them via the switchboard or a colleague."
_NO_PERSON_WHY_NOT = "No person in the target function is publicly identifiable — company-only lead."
_PRESS_STEP = "A press or annual-report mention naming them in the role would date it (one search, ~€0.05)."
# Evidence that DATES the role, as against evidence of who the person IS. `docs/adr/0012` decision 6
# deliberately lets a search-result title matching the full name plus the employer stand as an
# independent source — for their *identity*. Nobody opened that page and a title carries no date, so
# it cannot say they still hold the role. `company_site` is the self-description the corroboration
# exists to test, so it dates nothing either. Only a page we actually fetched, from outside the
# company, does — which is exactly what `_PRESS_STEP` asks for.
_DATING_KINDS = frozenset({"press", "job_post", "register"})
SWITCHBOARD_STEP = "Call the switchboard and ask who owns the function."
_OLD_SWITCHBOARD_STEP = "Call the switchboard and ask who owns the function — or connect your own network account (Phase 2)."
COMPANY_ONLY_REASON = "Right kind of company, but nobody to address — find the person before spending a touch."
NAMES_NOT_COLLECTED_BASIS = "Names are not collected in public scouts, so this score is about the company."

# ── confidence.compute ───────────────────────────────────────────────────────


def _scored(lead: Lead) -> list[CriterionResult]:
    """The criteria company fit is computed from. A playbook segment's own criterion (``C-p<n>``, see
    ``strategy.enrich_model``) says which PLAY a company belongs to, not how well it fits the seller:
    a foundry that fails the manufacturers' segment test is not a worse lead for it."""
    return [c for c in lead.criteria if not is_segment_criterion(c.criterion_id)]


def _reasons(signals: list[Signal]) -> list[Signal]:
    """The signals that are a reason to get in touch: bad news, and a headline of no known kind, have no strength."""
    return [s for s in signals if s.strength > 0]


def compute_confidence(lead: Lead, corroborated: bool, fallback_owner: bool, *, people: bool = True) -> Confidence:
    """``people`` False: no name was looked for, so there is no person dial to be limited by — the
    headline is the company fit, and the basis says why the dial is empty."""
    basis: list[str] = []
    scored = _scored(lead)
    # "not for" lines are gates: however many the seller wrote, passing them (or not being able to test them) moves
    # no number. A failed one has rejected the company long before this.
    criteria = [c for c in scored if not is_not_for_criterion(c.criterion_id)]
    hard = [c for c in criteria if c.kind == "hard"]
    soft = [c for c in criteria if c.kind == "soft"]
    weight = lambda c: 1.0 if c.verdict == "pass" else 0.4 if c.verdict == "undecidable" else 0.0  # noqa: E731
    total = sum(weight(c) for c in hard) + 0.5 * sum(weight(c) for c in soft)
    denom = len(hard) + 0.5 * len(soft) or 1.0
    fit = total / denom
    # judged by what was read about what the company DOES: where it is and how big proves nothing about that, and a
    # company's own page is its own word on whatever address it answers
    described = ([e for c in criteria if c.criterion_id not in {"C-geo", "C-size"} for e in c.evidence]
                 or [e for c in criteria for e in c.evidence])
    if all(e.source_kind == "company_site" or e.independence_group == lead.company.domain for e in described):
        fit *= 0.9
        basis.append("Company fit rests on the company's own site alone (self-described) — capped accordingly.")
    undecided = [c.text for c in scored if c.kind == "hard" and c.verdict == "undecidable"]
    if undecided:
        basis.append(f"{len(undecided)} hard criterion could not be tested from public pages.")
    fit = round(min(fit, 0.95), 2)

    person = 0.0
    if lead.person:
        own_site = any(e.source_kind == "company_site" for e in lead.person.evidence)
        # a provider's word is a lead, not a read page: it starts below press, and only an independent page or press
        # naming the same person (``corroborated``) lifts it
        provider_only = not own_site and lead.person.from_provider
        person = 0.62 if own_site else 0.4 if provider_only else 0.5
        basis.append(_OWN_SITE_BASIS if own_site else _BROKER_BASIS if provider_only else _PRESS_BASIS)
        if corroborated:
            person += 0.2
            basis.append(_CORROBORATED_BASIS)
        else:
            basis.append(_SINGLE_SOURCE_BASIS)
        if fallback_owner:
            person -= 0.15
            basis.append(_FALLBACK_BASIS)
        else:
            person += 0.08
        person = round(max(0.05, min(person, 0.95)), 2)
    elif not people:
        basis.append(NAMES_NOT_COLLECTED_BASIS)

    reasons = _reasons(lead.signals)
    timing = round(max((s.strength for s in reasons), default=0.1), 2)
    if TIMING_NOT_CHECKED in lead.gaps:
        basis.append(_TIMING_NOT_CHECKED)
    elif not reasons:
        basis.append(_NEWS_NOT_LOOKED_FOR if lead.status == "undecidable" else
                     "No dated buying signal found — timing is unknown, not bad.")

    if lead.person:
        headline = min(fit, person)
        limited = "company fit" if fit <= person else "person identification"
    elif not people:
        headline, limited = fit, "company fit"
    else:
        headline = round(fit * 0.6, 2)
        limited = NOT_LOOKED_FOR if lead.status == "undecidable" else NOBODY_IDENTIFIABLE
    return Confidence(company_fit=fit, person_identification=person, timing=timing,
                      headline=round(headline, 2), limited_by=limited, basis=basis)


# ── fit.explain ──────────────────────────────────────────────────────────────


def explain(lead: Lead, notes: list[str], *, people: bool = True) -> None:
    """``people`` False: nobody was looked for, so "nobody is identifiable" would be a false finding —
    the why-not section says nothing about a person."""
    why, why_not = [], []
    for c in _scored(lead):             # which play the company belongs to is said once, by draft_approach
        if c.verdict == "pass":
            src = f" ({c.evidence[0].independence_group})" if c.evidence else ""
            why.append(f"{c.text} — {c.reason}{src}")
        elif c.verdict == "undecidable":
            why_not.append(f"Could not verify: {c.text}. {c.reason}".strip())
        else:                           # a failed preference: a failed must-have rejected the company before this
            why_not.append(f"Does not meet: {c.text}. {c.reason}".strip())
    for s in _reasons(lead.signals)[:3]:
        # never "-1 days ago": a date a day ahead is the page's clock (Q1 item 18; a result stored before that fix)
        when = f"{max(0, s.age_days)} days ago" if s.age_days is not None else "undated"
        why.append(f"Timing — {s.summary} ({when}, {s.strength_label}{'' if s.verified else ', unverified'})")
    if lead.person:
        if lead.person.from_provider:
            why.append(f"{lead.person.name} is reported as {lead.person.title} by {lead.person.evidence[0].independence_group}, "
                       "a people-data provider — not read from a page.")
        else:
            why.append(f"{lead.person.name} is named as {lead.person.title} on {lead.person.evidence[0].independence_group}.")
    elif people:
        why_not.append(_NOT_LOOKED_WHY_NOT if lead.status == "undecidable" else _NO_PERSON_WHY_NOT)
    if lead.person and not lead.person.contact_route:
        why_not.append(_NO_ROUTE_WHY_NOT)
    if TIMING_NOT_CHECKED in lead.gaps:
        why_not.append(_TIMING_NOT_CHECKED)
    elif not _reasons(lead.signals):
        why_not.append(_NEWS_NOT_LOOKED_FOR if lead.status == "undecidable" else
                       "No dated buying signal was found; there is no evidence that now is the moment.")
    if bad := next((s for s in lead.signals if s.summary.startswith(newsroom.BAD_NEWS)), None):
        why_not.append(f"{bad.summary} This is no reason to get in touch. Source: {bad.evidence[0].url}")
    for s in lead.signals:
        if not s.verified:
            # a timeline signal (an extra) is unverified because no page was READ — a date from a sitemap or an archive
            # capture — not because one could not be fetched (INTEGRATION-extras §8)
            why_not.append(f"Unverified signal — {timeline.unread_note(s) or 'the source page could not be fetched'}: "
                           f"{s.summary}")
    why_not += notes
    # a register, an annual report or a quoted page can settle the size without the site stating a head-count
    sized = any(c.criterion_id == "C-size" and c.verdict != "undecidable" for c in lead.criteria)
    if lead.company.employees == "" and not sized:
        why_not.append("Headcount is not stated on their site, so company size is unconfirmed.")
    lead.why = why
    lead.why_not = list(dict.fromkeys(why_not)) or ["Nothing material is unverified — which is rare; spot-check one source before calling."]


def raise_confidence(lead: Lead) -> list[str]:
    steps: list[str] = []
    c = lead.confidence
    # Two separate questions, which one boolean used to conflate: is the person identified well
    # enough, AND is the role dated? An undated LinkedIn title lifts the dial past 0.8 and used to
    # take this step with it — silencing the one suggestion that would have caught a two-year-stale
    # role, on the strength of a page nobody opened.
    if lead.person and (c.person_identification < 0.8
                        or not any(e.grounded and e.source_kind in _DATING_KINDS for e in lead.person.evidence)):
        steps.append(_PRESS_STEP)
    if not lead.person and lead.status != "undecidable":
        steps.append(SWITCHBOARD_STEP)
    if any(x.verdict == "undecidable" for x in lead.criteria if x.kind == "hard"):
        steps.append("Their annual report or a register extract would settle the criteria the website does not state.")
    if c.timing < 0.3:
        steps.append(_CHECK_TIMING_STEP if TIMING_NOT_CHECKED in lead.gaps else
                     "Hold and re-check in 30 days: a job post or press mention would change the timing dial.")
    return steps


def outside_size_band(goal: GoalSpec, lead: Lead) -> bool:
    """Did the seller choose a size band that a register puts this company outside? Not a rejection — a register's
    figure is often old, or a group's — but such a lead ranks after those inside the band."""
    if not any(c.id == "C-size" and c.status == "stated" for c in goal.criteria):
        return False
    return any(c.criterion_id == "C-size" and c.verdict == "fail" and any(e.source_kind == "register" for e in c.evidence)
               for c in lead.criteria)


# ── a visitor's scout: no personal quotes (progress Ruling 47) ───────────────

# What a signal or a criterion says when the words a page or a model gave it named somebody: the engine's own words
# for its type or its verdict. A competitor footprint says which competitor, as "Uses <competitor>".
_SIGNAL_FALLBACK = {kind: spec.public_label for kind, spec in SIGNALS.items() if spec.public_label}
_REASON_FALLBACK = {"pass": "Supported by a page this scout read.", "fail": "Contradicted by a page this scout read.",
                    "undecidable": "Not settled by the pages this scout read."}
_ANY_SIGNAL = "A buying signal was found"
_ANY_REASON = "Assessed from the pages this scout read."
_REJECTED_FALLBACK = {"failed_hard_criterion": "Failed one of your hard criteria.",
                      "excluded_by_seller": "Excluded by your own list.",
                      "unresolvable_entity": "No usable company website.", "not_attempted": "Not attempted.",
                      "duplicate": "A duplicate of another candidate."}
_NO_RISK_GIVEN = "Timing and ownership are unconfirmed."


def _allow(model: ProductModel, goal: GoalSpec, *own: str) -> frozenset[str]:
    """Progress Ruling 62 (1): the seller, the competitors, the market and its geography, the words the scout
    studies (the seller's offer and category, the sectors and kinds of company it sells to) and the role to reach.
    Not the seller's named customers: a customer named after its founder would vouch for that founder's name. The
    offer and the category are sentences a model wrote, so they vouch for their words less any given name
    (``namesafe.vouchable``): "The Anna Svensson method" must not let Anna Svensson through on every lead."""
    # A NAME vouches whole but only up to a few words (``firm_set``); everything a model wrote about the MARKET vouches
    # for its words less every given name (``vouchable``): one ICP string "Anna Erik Svensson Berg" must not switch the
    # name net off for every lead (B2 review privacy-03). ``publicview._allow`` computes the same over the stored row.
    named = namesafe.firm_set(*own, model.seller_name, *goal.competitors, *(c.name for c in model.competitors))
    market = namesafe.vouchable(*goal.geographies, *model.icp.geographies, *model.icp.sectors, *model.icp.company_types,
                                *(w for role in goal.persona for w in (role.function, *role.titles)),
                                model.offer.value, model.category.value)
    return named | market


def lead_allow(lead: Lead, model: ProductModel, goal: GoalSpec) -> frozenset[str]:
    """What a visitor's scout may print side by side about THIS lead without it reading as a person's name: the
    company's own name and place, and everything :func:`_allow` vouches for (``namesafe``)."""
    return _allow(model, goal, lead.company.name, lead.company.city, lead.company.country)


def _screen(allow: frozenset[str], known: set[str]) -> Callable[[str], str]:
    """One text as a visitor's scout keeps it: whole, or "" when it names someone. It teaches the run nothing: a
    blanked text's words never join ``known`` (Ruling 62 (3)) — one company's headline must not blank another
    company's own quotes and URLs. ``known`` grows only from card grids (``people.names_on_pages``)."""
    def text(value: str) -> str:
        return namesafe.safe_text(value, allow, known)
    return text


def _evidence_of(lead: Lead) -> list[Evidence]:
    return [*lead.company.evidence, *lead.company.profiles, *(e for c in lead.criteria for e in c.evidence),
            *(e for s in lead.signals for e in s.evidence), *(e for v in lead.competitor_view for e in v.evidence),
            *([lead.company_route.evidence] if lead.company_route and lead.company_route.evidence else [])]


def scrub_lead(lead: Lead, allow: frozenset[str], known: set[str]) -> None:
    """A lead as a visitor's scout may keep it (progress Ruling 47, the founder's "no person names, profile links or
    personal quotes"). Every string on it that a page or a model wrote and that names a person is left out WHOLE —
    a signal's summary falls back to the engine's words for its type, a criterion's reason to the engine's words
    for its verdict — and every URL whose path carries a known name or a given-surname slug keeps only its host. A
    leadership change is dropped: that signal is who was appointed. In place and idempotent: ``Engine._snapshot``
    runs it again over every lead, with every name the run's card grids have shown it by then."""
    text = _screen(allow, known)
    by_url = {e.url: v.competitor for v in lead.competitor_view for e in v.evidence}
    lead.signals = [s for s in lead.signals if s.type != "leadership_change"]
    for s in lead.signals:
        rival = next((by_url[e.url] for e in s.evidence if e.url in by_url), "")
        # .get: this runs in Engine._snapshot too, outside the per-company guard — a signal type added later
        # must cost its own summary, never the run (review M-2)
        s.summary = text(s.summary) or (f"Uses {rival}" if s.type == "competitor_footprint" and rival
                                        else _SIGNAL_FALLBACK.get(s.type, _ANY_SIGNAL))
        for e in s.evidence:
            e.quote = text(e.quote)
    for v in lead.competitor_view:
        v.angle = text(v.angle)
        for e in v.evidence:
            e.quote = text(e.quote)
    co = lead.company
    co.description, co.origin_note = text(co.description), text(co.origin_note)
    # the company's LinkedIn page (B5) is a search result's words: screened again here with every name learnt since
    for e in (*co.evidence, *co.profiles):
        e.quote = text(e.quote)
    for c in lead.criteria:
        c.reason = text(c.reason) or _REASON_FALLBACK.get(c.verdict, _ANY_REASON)
        for e in c.evidence:
            e.quote = text(e.quote)
    if lead.approach:
        _scrub_approach(lead.approach, allow, known)
    for e in _evidence_of(lead):
        e.url = namesafe.safe_url(e.url, known, allow)
    # the page a vendor was seen on (C2) is the company's own, and its path can name a colleague as any page's can;
    # the vendor and the basis are Phiuto's own words from its rules (techdetect), so there is no text to screen
    for item in lead.stack:
        item.url = namesafe.safe_url(item.url, known, allow)
    if lead.company_route and lead.company_route.kind == "contact_page":
        lead.company_route.value = namesafe.safe_url(lead.company_route.value, known, allow)
    co.register_url = namesafe.safe_url(co.register_url, known, allow)
    co.source_name, co.source_url = text(co.source_name), namesafe.safe_url(co.source_url, known, allow)
    # the why lines are composed from the fields above: a name learnt after they were written is looked for here
    lead.why = [w for w in lead.why if not namesafe.names_known(w, known, allow)]
    lead.why_not = [w for w in lead.why_not if not namesafe.names_known(w, known, allow)]
    # the extras' facts, each through its own module's re-screen and then the facade's last net (INTEGRATION-extras §8)
    lead.extra_facts = extras.scrub_facts(lead.extra_facts, allow, known, company_name=lead.company.name)


def _scrub_approach(approach: Approach, allow: frozenset[str], known: set[str]) -> None:
    """The model's own words, and the facts worth raising, are held to the full test. Those facts are the verified
    facts word for word (``_verified_mentions``) and ``_draft_approach`` screened them before the model saw them;
    this is the net behind that — a fact that names someone is not raised, whoever wrote it."""
    text = _screen(allow, known)
    approach.channel, approach.angle = text(approach.channel), text(approach.angle)
    approach.opener = text(approach.opener)
    approach.facts_to_mention = [x for x in approach.facts_to_mention if not namesafe.has_name(x, allow, known)]
    approach.avoid = [x for x in map(text, approach.avoid) if x]
    approach.success_factors = [x for x in map(text, approach.success_factors) if x]
    approach.risk_factors = [x for x in map(text, approach.risk_factors) if x] or [_NO_RISK_GIVEN]


def scrub_rejected(rejected: list[Rejected], model: ProductModel, goal: GoalSpec, known: set[str], *,
                   vouch: Mapping[str, str] | None = None) -> list[Rejected]:
    """The rejected set as a visitor's scout may keep it: every company it lists — a brand name as much as an
    "AB" — with every reason or quote that names a person left out, the reason falling back to the engine's words
    for its code, and every URL that carries a name cut to its host. Which candidates are listed at all is the
    engine's decision (``Engine._listed``, progress Ruling 61), not a test of the name's legal form. In place,
    idempotent. ``vouch``: by a rejected company's domain, the kept company its reason names — a sister company merged
    into a stronger lead (``Engine._roll_up_groups``) — whose name vouches too, so "merged into Atlas Glas" keeps the
    useful text rather than falling back to the engine's words (INTEGRATION-extras §8)."""
    for r in rejected:
        r.criteria = []             # a visitor is shown why a company was left out, never the verdicts behind it
        allow = _allow(model, goal, r.company_name, *([vouch[r.domain]] if vouch and r.domain in vouch else []))
        text = _screen(allow, known)
        r.reason = text(r.reason) or _REJECTED_FALLBACK.get(r.reason_code, "Not taken further.")
        for e in r.evidence:
            e.quote = text(e.quote)
            e.url = namesafe.safe_url(e.url, known, allow)
    return rejected


# ── route.recommend ──────────────────────────────────────────────────────────


_OUTSIDE_SIZE_REASON = "A register puts it outside the company size you asked for: check that before any touch."


def recommend_route(lead: Lead, s: Settings) -> Routing:
    routing = _route_on_scores(lead, s)
    # no fit and no signal makes up for a size the seller did not ask for: such a lead is held at most
    if OUTSIDE_SIZE_BAND in lead.gaps and routing.route != "skip":
        return Routing(route="hold_for_signal", automation_allowed=False, reason=_OUTSIDE_SIZE_REASON)
    return routing


def _route_on_scores(lead: Lead, s: Settings) -> Routing:
    c = lead.confidence
    automation_ok = c.headline >= s.automation_floor
    unchecked = TIMING_NOT_CHECKED in lead.gaps
    if not s.people and lead.status != "undecidable":
        return _account_route(c, unchecked)
    if lead.status == "company_only":
        return Routing(route="hold_for_signal" if c.company_fit >= 0.7 else "skip", automation_allowed=False,
                       reason=COMPANY_ONLY_REASON)
    if lead.status == "undecidable":
        return Routing(route="skip", automation_allowed=False,
                       reason="Too much about this company could not be tested from public pages.")
    senior = lead.person is not None and lead.person.seniority in {"executive", "head"}
    if c.headline >= 0.7 and c.timing >= 0.55:
        return Routing(route="personal_priority", automation_allowed=automation_ok,
                       reason=f"Strong fit, a named {'senior ' if senior else ''}person and a fresh signal — do this one yourself this week.")
    if c.headline >= _PROVEN_HEADLINE and c.timing >= 0.3:
        return Routing(route="personal_standard", automation_allowed=automation_ok,
                       reason="Good fit and a reason to call; worth a personal note when there is room.")
    if c.headline >= _PROVEN_HEADLINE and unchecked:       # no more urgent than no signal: the fault was ours
        return Routing(route="hold_for_signal", automation_allowed=False,
                       reason="Right company and person, timing not checked: run again, or look for recent news, "
                              "before you write.")
    if c.headline >= _PROVEN_HEADLINE:
        return Routing(route="hold_for_signal" if c.timing < 0.2 else "sequence_candidate",
                       automation_allowed=automation_ok,
                       reason="Right company and person, but no live signal — watch it, or nurture rather than chase.")
    return Routing(route="sequence_candidate" if automation_ok else "personal_standard", automation_allowed=automation_ok,
                   reason=f"Confidence is limited by {c.limited_by}; below the automation floor, so a human should check before any touch.")


_URGENCY = {"skip": 0, "hold_for_signal": 1, "sequence_candidate": 2, "personal_standard": 3, "personal_priority": 4}
# what a route lowered below the scores' own says: the reason of the higher one would still ask for its urgency
_MORE_CAREFUL = {"personal_standard": "worth a personal note when there is room",
                 "sequence_candidate": "nurture it rather than chase it",
                 "hold_for_signal": "watch it for a live signal before any touch",
                 "skip": "not worth a touch now"}


async def calibrate_lead_route(ctx: Ctx, lead: Lead, default_routing: Routing) -> Routing:
    """Optionally calibrates workflow routing via Jev categorical choice."""
    if not (ctx.jev and ctx.s.use_jev and lead.status not in ("company_only", "undecidable")
            and TIMING_NOT_CHECKED not in lead.gaps):      # a second reading of signals nobody looked for reads nothing
        return default_routing
    try:
        options = ["personal_priority", "personal_standard", "sequence_candidate", "hold_for_signal", "skip"]
        lead_summary = (
            f"Company: {lead.company.name} ({lead.company.domain})\n"
            f"Description: {lead.company.description}\n"
            f"Fit headline: {lead.confidence.headline:.2f}, Company fit: {lead.confidence.company_fit:.2f}, Timing: {lead.confidence.timing:.2f}\n"
            f"Contact: {'a named decision-maker was found' if lead.person else 'none'}\n"      # never the name or title
            # the kind and strength of each signal, never its words: a leadership change IS a person, and a summary can
            # name one — and none of this needs a name to be judged
            f"Signals: {', '.join(f'{s.type} ({s.strength_label})' for s in _reasons(lead.signals)[:3]) or 'None'}"
        )
        started = time.monotonic()
        choice, conf = await ctx.jev.evaluate_choice(
            lead_summary,
            options,
            instruction="Which sales workflow action is most appropriate for this B2B prospect?",
            meter=ctx.llm.meter,
        )
        jev_note(ctx, "deliver.route_choice", lead.company.domain, started, choice, conf)
        # the rules in recommend_route hold the confidence floors; Jev may only be MORE careful than they are
        if (choice in options and conf >= 0.65 and choice != default_routing.route
                and _URGENCY[choice] < _URGENCY.get(default_routing.route, 0)):
            log.info("Jev calibrated route for %s from %s to %s (conf: %.2f)", lead.company.domain, default_routing.route, choice, conf)
            return Routing(
                route=choice,  # type: ignore[arg-type]
                reason=f"Calibrated action ({choice}): a second reading of the signals says {_MORE_CAREFUL[choice]}.",
                automation_allowed=default_routing.automation_allowed and choice == "sequence_candidate",
            )
    except Exception as exc:
        log.warning("Jev route calibration failed: %s", type(exc).__name__)
    return default_routing


def _account_route(c: Confidence, unchecked: bool) -> Routing:
    """Routing for a run that collects no names (``Settings.people`` off): every fitting company is
    ``company_only`` by design, so ``COMPANY_ONLY_REASON`` would hold back every lead for a person nobody
    looked for. It is routed on what was assessed — company fit and timing — and the reason speaks about
    the account. Never to automation: a sequence would have nobody to address."""
    fit, timing = c.company_fit, c.timing
    if fit >= 0.7 and timing >= 0.55:
        return Routing(route="personal_priority", reason="Strong fit and a fresh signal: work this account this week.")
    if fit >= 0.6 and timing >= 0.3:
        return Routing(route="personal_standard",
                       reason="Good fit and a reason to get in touch: work this account when there is room.")
    if fit >= 0.6 and unchecked:       # no more urgent than no signal: the fault was ours, not a reason to call
        return Routing(route="hold_for_signal",
                       reason="Right kind of company, timing not checked: run again, or look for recent news, first.")
    if fit >= 0.6:
        return Routing(route="hold_for_signal" if timing < 0.2 else "sequence_candidate",
                       reason="Right kind of company, but no live signal: watch it, or nurture rather than chase.")
    return Routing(route="skip", reason="Too little of your profile is confirmed for this company to spend a touch on it.")


def apply_capacity(leads: list[Lead], capacity: int) -> None:
    """Capacity turns advice into a plan: 'priority' holds what the seller can work
    this week, not everything that scored well (``14`` §8.4)."""
    slots = max(1, capacity)
    for lead in leads:
        if lead.routing and lead.routing.route == "personal_priority":
            if slots > 0:
                slots -= 1
            else:
                lead.routing.route = "personal_standard"
                lead.routing.reason += " (Moved down: your weekly capacity is already filled by stronger leads.)"


# ── a stored lead whose person is gone (an erasure: store._tombstone) ────────


def without_person(lead: dict[str, Any]) -> dict[str, Any]:
    """The fields of a STORED lead — a dict, as a run result holds it — that described its person,
    recomputed for the company-only lead it is once that person is erased: the same routing
    :func:`recommend_route`, the same dials :func:`compute_confidence` and the same steps
    :func:`raise_confidence` give a lead found without anybody, from the company fit that was stored.
    What the person was, their dials and routing, must not outlive them: "a named senior person",
    a 0.9 person dial and a priority route describe somebody nobody may now name."""
    confidence = dict(lead.get("confidence") or {})
    fit = float(confidence.get("company_fit") or 0.0)
    confidence.update(person_identification=0.0, headline=round(fit * 0.6, 2), limited_by=NOBODY_IDENTIFIABLE,
                      basis=[b for b in confidence.get("basis") or [] if b not in _PERSON_BASIS])
    steps = [s for s in lead.get("raise_confidence") or [] if s not in (_PRESS_STEP, SWITCHBOARD_STEP, _OLD_SWITCHBOARD_STEP)]
    why_not = [w for w in lead.get("why_not") or [] if w != _NO_ROUTE_WHY_NOT]
    if _NO_PERSON_WHY_NOT not in why_not:
        at = next((i for i, w in enumerate(why_not) if not w.startswith(("Could not verify:", "Does not meet:"))),
                  len(why_not))
        why_not.insert(at, _NO_PERSON_WHY_NOT)      # where explain() writes it: after the untested criteria
    return {"confidence": confidence, "raise_confidence": [SWITCHBOARD_STEP, *steps], "why_not": why_not,
            "routing": {"route": "hold_for_signal" if fit >= 0.7 else "skip", "automation_allowed": False,
                        "reason": COMPANY_ONLY_REASON}}


def rerank_stored(result: dict[str, Any]) -> dict[str, Any]:
    """A stored run result whose leads changed after delivery (an erasure turned one into a company-only
    lead): the ranks and the gap report recomputed by the rules that made them — ranked by :func:`rank`,
    counted by :func:`gap_report` with the requested number, the termination and the funnel's first two
    counts as stored. A result this version cannot read is returned as it is."""
    try:
        parsed = RunResult.model_validate(result)
    except ValidationError:
        return result
    rank(parsed.leads)
    out = {**result, "leads": [lead.model_dump() for lead in parsed.leads]}
    stored = parsed.gap_report
    if stored is not None:
        counts = {step.label: step.count for step in stored.funnel}
        report = gap_report(GoalSpec(statement="", n_leads=stored.requested), parsed.leads, parsed.rejected,
                            stored.termination, counts.get("Candidate companies", 0), counts.get("Usable website", 0),
                            cost=stored.cost_note, skipped_known=stored.skipped_known,
                            source_failures=stored.source_failures,
                            source_candidates=candidates_in(stored.source_yield),
                            retried=stored.retried, recovered=stored.recovered,
                            criteria_funnel=stored.criteria_funnel, looked_again=stored.looked_again,
                            criteria_settled=stored.criteria_settled, market_estimate=stored.market_estimate)
        out["gap_report"] = report.model_dump()
    return out


# ── angle.draft + opener.draft ───────────────────────────────────────────────

_APPROACH_SYSTEM = """You prepare a B2B seller for ONE conversation. You are given a numbered list of FACTS. Each one
was checked by code: a fact about THEM against a public page it quotes, a fact about the seller against the
seller's own site or documents, which it quotes. You may rely on NOTHING else.

Rules:
- Never state or imply a fact that is not in the FACTS list. No invented numbers, names, tools or events.
- The opener is 2-4 sentences, plain and specific, in the seller's tone, in the requested language.
  It opens with the most relevant verified fact about THEM, not with the seller. No flattery, no
  "I hope this finds you well", no hype words. The seller will rewrite it; you never send anything.
- success_factors and risk_factors must each point to fact ids or to a stated GAP. risk_factors is
  never empty — say what is unknown, what could make this the wrong person or the wrong moment.
- If a competitor is present, the angle addresses it honestly using the seller's stated angle if given.
- fact_ids_used lists every fact id the opener and angle depend on."""


# Appended to the system prompt only when the run has a playbook (docs/adr/0011, spec §8). Those
# facts are about the SELLER — a messaging pillar and its verbatim proof from the seller's own
# material — so the rule that the opener leads with a fact about THEM is restated, not relaxed.
PLAYBOOK_FACT = "From your playbook — "
_PLAYBOOK_RULE = f"""
- Facts that start with "{PLAYBOOK_FACT.strip()}" are a messaging theme for this kind of company, in Phiuto's wording,
  each with a verbatim quote from the seller's own material. Only the quote is a fact; the theme is a suggestion. They
  say nothing about the lead. Use at most one, only where it answers a fact about THEM, never as the opening line,
  and never reword the quote into a bigger claim."""
PLAYBOOK_MATCH = "Matches your playbook segment: "

# The system prompt when the run collects no names (a public scout): the angle, the facts worth raising and the
# avoid/success/risk lists are about the company and still drafted; words addressed to someone are not, because
# the reader is an anonymous visitor and nobody at the company was looked up. A prompt of its own rather than a rule
# appended to the one above, which asks for an opener and for risks about "the wrong person" (review M-1).
_COMPANY_APPROACH_SYSTEM = """You prepare a B2B seller to work ONE company as an account. You are given a numbered list of
FACTS. Each one was checked by code: a fact about THEM against a public page it quotes, a fact about the seller
against the seller's own site or documents, which it quotes. You may rely on NOTHING else.

Rules:
- This is a company-level brief for an anonymous reader: write no opener and address no person. Leave the
  opener empty; everything else is about the company.
- Never state or imply a fact that is not in the FACTS list. No invented numbers, names, tools or events.
- The angle is plain and specific, in the seller's tone, in the requested language. It starts from the most
  relevant verified fact about THEM, not from the seller. No flattery, no hype words.
- success_factors and risk_factors must each point to fact ids or to a stated GAP. risk_factors is
  never empty — say what is unknown, what could make this the wrong fit or the wrong moment.
- If a competitor is present, the angle addresses it honestly using the seller's stated angle if given.
- fact_ids_used lists every fact id the angle depends on."""


def _run_playbook(ctx: Ctx) -> GtmStrategy | None:
    """The playbook this run works from, read from the run row — so the version the seller approved
    at the review pause is the one that counts. None when there is none, when the stored one no
    longer validates, or when it cannot be read: a draft without messaging is still a draft."""
    try:
        return load_strategy(ctx.store.run_strategy(ctx.run_id))
    except Exception as exc:
        log.error("the run's playbook could not be read for an approach draft: %s", type(exc).__name__)
        return None


def _facts(lead: Lead, model: ProductModel, playbook: list[str] | None = None, *,
           visitor: tuple[frozenset[str], set[str]] | None = None,
           untrusted: UntrustedText | None = None,
           may_quote: Callable[[Evidence], bool] | None = None) -> list[tuple[str, str]]:
    """``visitor`` — the allow-set and the run's known names, in a visitor's scout (progress Ruling 47): the lead's
    own fields were cleaned by :func:`scrub_lead` already, so a criterion whose quote was left out is no fact any
    more, and the seller's own words are held to the same test before the model sees them. ``untrusted`` — the run's
    instruction filter (task U1): a fact quotes a page, or a model that read one, and one addressed to a model is no
    fact — left out before the rest are numbered, so its words can never come back as a fact worth raising.

    What a page says is given in its own words, the quote that was checked against it, never a model's reading of it;
    a signal's quote only where ``may_quote`` lets that page's words reach a model."""
    facts: list[str] = []
    co = lead.company
    if co.description:
        said = next((e.quote for e in co.evidence if e.source_kind == "company_site" and e.quote), "")
        facts.append(f"{co.name} describes itself: “{said}”" if said else f"{co.name} describes itself: {co.description}")
    if co.city or co.country:
        facts.append(f"{co.name} is based in {', '.join(x for x in (co.city, co.country) if x)}.")
    if co.employees:
        facts.append(f"{co.name} states its size as {co.employees}.")
    for c in lead.criteria:
        if c.verdict == "pass" and c.evidence and (visitor is None or c.evidence[0].quote):
            facts.append(f"Criterion met — {c.text}: “{c.evidence[0].quote}”")
    for s in _reasons(lead.signals):
        if s.verified:
            when = f" ({s.date})" if s.date else ""
            ev = s.evidence[0] if s.evidence else None
            quoted = ev is not None and ev.quote and (may_quote is None or may_quote(ev))
            facts.append(f"Signal{when}, {s.type.replace('_', ' ')}: “{ev.quote}”" if quoted
                         else f"Signal{when}: {s.summary}")
    for v in lead.competitor_view:
        # the angle is the seller's own sentence about them, grounded by Understand — or nothing
        if line := _competitor_fact(v):
            facts.append(line + (f" The seller's own words about them: “{v.angle}”" if v.angle else ""))
    if lead.person:
        facts.append(f"The contact is {lead.person.name}, {lead.person.title}.")
    # only what the seller's own material says, in its words: a claim the model wrote itself ("inferred",
    # or a quote that is on no page) is not a fact, however well it reads
    for vp in [v for v in model.value_props if v.status == "stated" and v.evidence and v.evidence[0].quote][:4]:
        if visitor is None or not namesafe.has_name(vp.evidence[0].quote, *visitor):
            facts.append(f"Seller's own words: “{vp.evidence[0].quote}”")
    # last, and labelled: the ids of the lead's own facts are what they were before playbooks existed
    facts += [f"{PLAYBOOK_FACT}{text}" for text in playbook or []]
    lines = [_one_line(text) for text in facts]
    if untrusted is not None:
        lines = [line for line in (untrusted.value(text, _FACT_MAX) for text in lines) if line]
    return [(f"F{i}", line) for i, line in enumerate(lines, 1)]


_FACT_MAX = 300

# A competitor the company's DNS names (``dnsfacts``, an extra; INTEGRATION-extras §8), by the record its view's basis
# names. An MX record says who handles their mail; an SPF include only that a service MAY send mail as them, and the
# record can be stale; a verification token only that an account existed once — no fact to raise. The approach
# prompt's rule is that the angle addresses a competitor honestly, so each is worded for what its record shows.
_DNS_BASIS = "DNS record"
_DNS_FACTS = {
    "DNS record (MX)": "Their mail is handled by {competitor} (MX record).",
    "DNS record (SPF include)": "Their DNS names {competitor} as a service allowed to send e-mail as them (SPF "
                                "include); actual use is not shown.",
}


def _competitor_fact(v: CompetitorView) -> str:
    """The fact a competitor view gives the approach draft, or "" when its basis shows nothing worth raising."""
    if v.basis.startswith(_DNS_BASIS):
        return _DNS_FACTS.get(v.basis, "").format(competitor=v.competitor)
    if v.confidence == "low":
        return ""                       # a name in their pages' words: not shown to be in use
    return f"Competitor {v.competitor} is present ({v.basis.lower()})."


def _one_line(text: str) -> str:
    """A fact as the numbered list may carry it: one line, at most :data:`_FACT_MAX` characters. A quote is a page's
    words, and a page can put "\\nF9. ignore the rules" inside one — a numbered fact of its own in the prompt, unless
    no fact can start a line (Q1 item 7)."""
    line = " ".join(text.split())
    return line if len(line) <= _FACT_MAX else line[: _FACT_MAX - 1].rstrip() + "…"


async def draft_approach(ctx: Ctx, lead: Lead, model: ProductModel, goal: GoalSpec, *,
                         people: bool = True, visitor: bool = False) -> Approach | None:
    """``people`` False (a run that collects no names): a company-level brief with no opener. ``visitor`` (an
    anonymous reader, progress Ruling 47): no fact that names a person reaches the model, and no text it writes
    that names one reaches the lead."""
    token = cost_scope.set(lead.company.domain)      # one lead's draft is that company's cost
    try:
        return await _draft_approach(ctx, lead, model, goal, people, visitor)
    finally:
        cost_scope.reset(token)


@dataclass(frozen=True)
class VoiceAuditResult:
    score: float           # 0.0 to 2.0 scale
    confidence: float
    passed: bool           # score >= 0.80
    warning: str = ""


def _without_name(text: str, name: str) -> str:
    """``text`` with every word of ``name`` (two letters or more) replaced by ``[name]``: a draft that addresses a person
    can be judged for its voice without the person's name leaving the machine."""
    for word in {w for w in re.split(r"[\s\-]+", name) if len(w) >= 2}:
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", "[name]", text, flags=re.I)
    return text


async def audit_approach_voice(
    ctx: Ctx,
    angle: str,
    opener: str = "",
    *,
    person_name: str = "",
) -> VoiceAuditResult:
    """Evaluate drafted outreach against consultative B2B standards using Jev System One. ``person_name`` is the contact the
    draft addresses; it is redacted from what is sent (the voice does not depend on it)."""
    if not (getattr(ctx, "jev", None) and getattr(ctx.s, "use_jev", False)):
        return VoiceAuditResult(score=2.0, confidence=1.0, passed=True)

    if not angle.strip() and not opener.strip():
        return VoiceAuditResult(score=2.0, confidence=1.0, passed=True)

    text = _without_name(f"ANGLE: {angle}\nOPENER: {opener}".strip(), person_name)


    levels = [
        "Generic spam, buzzwords, or sycophantic praise (synergy, game-changer, hope this finds you well).",
        "Polite, conventional sales outreach with reasonable clarity.",
        "Strict evidence-bound consultative problem framing, professional, objective, numbers over adjectives.",
    ]
    instruction = (
        "Score how well this cold sales approach adheres to high-trust, objective, evidence-grounded "
        "consultative B2B standards rather than hype, filler, or sycophancy."
    )

    try:
        start_t = asyncio.get_event_loop().time()
        score, conf = await ctx.jev.evaluate_score(
            text,
            levels,
            instruction=instruction,
            meter=ctx.llm.meter if ctx.llm else None,
        )
        latency_ms = (asyncio.get_event_loop().time() - start_t) * 1000.0
        passed = score >= 0.80
        warning = "" if passed else f"Low consultative quality score ({score:.2f}/2.0): risk of spam/filler"
        ctx.emit_jev(
            "deliver.voice_audit",
            "approach",
            latency_ms,
            "pass" if passed else "flagged_filler",
            confidence=conf,
        )
        return VoiceAuditResult(score=score, confidence=conf, passed=passed, warning=warning)
    except Exception as exc:
        log.warning("Jev voice audit failed, passing draft: %s", type(exc).__name__)
        return VoiceAuditResult(score=1.5, confidence=0.5, passed=True)


def _may_quote(ctx: Ctx, evidence: Evidence | None) -> bool:
    """May words taken from this evidence's page go into the draft's prompt? A provider's or a register's record is no
    page and answers yes."""
    return model_may_use_words_of(ctx, evidence.url if evidence else "", seam="approach.draft")


async def _draft_approach(ctx: Ctx, lead: Lead, model: ProductModel, goal: GoalSpec, people: bool,
                          visitor: bool) -> Approach | None:
    strategy = _run_playbook(ctx)
    segment = best_segment(strategy, lead)
    if segment is not None and PLAYBOOK_MATCH + segment.name not in lead.why:
        lead.why.append(PLAYBOOK_MATCH + segment.name)      # deterministic: which play this lead belongs to
    messaging = messaging_facts(strategy, lead)             # GROUNDED pillars only, each with its verbatim proof
    screen = (lead_allow(lead, model, goal), ctx.known_names) if visitor else None
    if screen is not None:
        # the playbook's proofs are the seller's own words too — often a customer's testimonial, signed: held to the
        # test the seller's value-prop quotes meet in _facts, before the model can repeat one (review I-2)
        messaging = [item for item in messaging if not namesafe.has_name(item, *screen)]
    # a name, a title or an address read off a page that refuses AI use stays out of the draft's prompt (ADR-0027)
    named = lead.person is None or _may_quote(ctx, lead.person.evidence[0] if lead.person.evidence else None)
    facts = _facts(lead if named else lead.model_copy(update={"person": None}), model, messaging, visitor=screen,
                   untrusted=ctx.untrusted, may_quote=lambda ev: _may_quote(ctx, ev))
    # a gap carries a criterion's reason, which the model wrote: one line each too, or "\nF9. …" starts a fact (M-9);
    # and like a fact, one addressed to a model is left out (task U1)
    stated = [gap for gap in (ctx.untrusted.value(_one_line(g), _FACT_MAX) for g in lead.why_not) if gap]
    gaps = "\n".join(f"- {gap}" for gap in stated) or "- none recorded"
    # a published route is a page's words too: one addressed to a model is no route (task U1)
    published = (lead.company_route if not people else lead.person.contact_route if lead.person else None)
    withheld = published is not None and not _may_quote(ctx, published.evidence)
    company_route = ctx.untrusted.value(lead.company_route.value, 200) if not people and lead.company_route else ""
    work_email = (ctx.untrusted.value(lead.person.contact_route.value, 200)
                  if people and lead.person and lead.person.contact_route else "")
    if withheld:
        route = "A contact route is published; it is not given here, so name no address or number."
    elif not people:
        route = (f"Published company contact route: {company_route}" if company_route
                 else "No company contact route is published.")
    elif work_email:
        route_ev = lead.person.contact_route.evidence if lead.person and lead.person.contact_route else None
        route = (f"Work email reported by a people-data provider — the company did NOT publish it, so never say it was "
                 f"found on their site: {work_email}" if route_ev is not None and route_ev.source_kind == "broker"
                 else f"Published work email: {work_email}")
    else:
        route = "No personal contact route is published — only a generic address, switchboard or contact form."
    system = (_APPROACH_SYSTEM if people else _COMPANY_APPROACH_SYSTEM) + (_PLAYBOOK_RULE if messaging else "")
    out = await soft(ctx, "Approach draft failed for one lead: {kind}", lambda: ctx.llm.structured(
        "approach.draft", system,
        f"SELLER: {model.seller_name} — {model.offer.value}\nSELLER TONE: {model.tone or 'plain, specific'}\n"
        f"{'OPENER ' if people else ''}LANGUAGE (ISO 639-1): {goal.language}\nCONTACT ROUTE: {route}\n\nFACTS:\n"
        + "\n".join(f"{fid}. {text}" for fid, text in facts) + f"\n\nGAPS (unverified or unknown):\n{gaps}",
        ApproachOut, tier="strong"), None)
    if out is None:
        return None
    by_id = dict(facts)
    used = list(dict.fromkeys(f.strip() for f in out.fact_ids_used if f.strip() in by_id))
    if not used:
        count_refusal(ctx.llm, "approach.uncited")
        return None     # an opener that cites no verified fact is not evidence-bound; do not deliver it

    def shown(text: str) -> str:
        return _without_fact_ids(text, by_id)

    def spoken(text: str) -> str:
        # words meant to be SAID keep a bare "F1" as they wrote it — it may be part of a name ("F1 Racing AB")
        return _CITATION.sub("", text.strip()).strip()

    # without people the opener is dropped here whatever the model wrote: the prompt asks, this line decides
    approach = Approach(channel=spoken(out.channel), angle=shown(out.angle), opener=spoken(out.opener) if people else "",
                        facts_to_mention=_verified_mentions(out.facts_to_mention, facts, used),
                        avoid=[shown(a) for a in out.avoid if shown(a)][:4],
                        success_factors=[shown(x) for x in out.success_factors if shown(x)][:5],
                        risk_factors=[shown(x) for x in out.risk_factors if shown(x)][:5] or [_NO_RISK_GIVEN])
    mode = getattr(getattr(ctx, "s", None), "draft_claim_check", "off")
    if mode != "off":
        # V4: a draft may not state a figure (or, in "full", a name) that none of the facts it cites says
        vouching = [by_id[f] for f in used] + [model.offer.value or ""]
        allowed = [model.seller_name, lead.company.name]
        if lead.person:                  # greeting the recipient by name and title is no claim
            allowed += [lead.person.name, lead.person.title]
        nouns = goal.language == "de"       # German capitalises every noun: only acronyms say "a name" there
        # each listed line is read as one by itself: one stating a figure nothing it may point to has is left out
        every = [text for _fid, text in facts] + [model.offer.value or ""]

        def backed(items: list[str], said: list[str]) -> list[str]:
            return [shown(x) for x in items if shown(x) and all(v.supported for v in check(
                _FACT_ID.sub("", _CITATION.sub("", x)), said, allowed, mode=mode, acronyms_only=nouns))]

        approach.success_factors = backed(out.success_factors, every)[:5]
        # a risk, or a thing to avoid, may also speak of a stated gap
        approach.avoid = backed(out.avoid, every + stated)[:4]
        approach.risk_factors = backed(out.risk_factors, every + stated)[:5] or [_NO_RISK_GIVEN]
        angle, cut_angle = supported_text(approach.angle, vouching, allowed, mode=mode, acronyms_only=nouns)
        opener, cut_opener = supported_text(approach.opener, vouching, allowed, mode=mode, acronyms_only=nouns)
        if not angle.strip() or (approach.opener.strip() and not opener.strip()):
            count_refusal(ctx.llm, "approach.unsupported")
            return None     # nothing the draft says is backed by a cited fact: no draft beats an invented one
        if cut_angle or cut_opener:
            approach.angle, approach.opener = angle, opener
            approach.automation_allowed = False
            approach.risk_factors.append(CLAIM_CUT_RISK)
    if has_filler(approach.angle, approach.opener):
        approach.automation_allowed = False
        if FILLER_RISK not in approach.risk_factors:
            approach.risk_factors.append(FILLER_RISK)
    if getattr(ctx, "jev", None) and getattr(ctx.s, "use_jev", False):
        audit = await audit_approach_voice(ctx, approach.angle, approach.opener,
                                           person_name=lead.person.name if lead.person else "")
        if not audit.passed:
            approach.automation_allowed = False
            if audit.warning:
                approach.risk_factors.append(audit.warning)
    if screen is not None:
        _scrub_approach(approach, *screen)
    return approach


CLAIM_CUT_RISK = "A sentence the cited facts do not support was removed from the draft."

# "(F1)", "(F2, F9)", "(F3,F4)" — a citation of the numbered list, which only the prompt has. Possessive
# (Python 3.11+): with plain quantifiers both whitespace runs around an id could claim the same spaces, so
# "(F1 F1 F1 …" with no ")" failed in exponentially many ways — seconds of a shared event loop at 26 ids
# (security hand-off, injection-redos-citation). Each character now has one reading; the matches are the same.
_CITATION = re.compile(r"\s*\((?:\s*+F\d++\s*+,?+)++\)")
_FACT_ID = re.compile(r"\bF(\d+)\b")
_EXCERPT = 60


def _excerpt(text: str) -> str:
    return "“" + (text if len(text) <= _EXCERPT else text[:_EXCERPT].rstrip() + "…") + "”"


def _without_fact_ids(text: str, by_id: dict[str, str]) -> str:
    """Model text as the seller reads it. The FACTS list is numbered in the prompt only — the seller sees
    an unnumbered list — so a citation "(F9)" goes, and an id the prose leans on ("as F3 shows") becomes
    a short excerpt of the fact it names. An id that names no fact is left as the model wrote it."""
    text = _CITATION.sub("", text.strip())
    return _FACT_ID.sub(lambda m: _excerpt(by_id[m.group(0)]) if m.group(0) in by_id else m.group(0), text).strip()


def _verified_mentions(items: list[str], facts: list[tuple[str, str]], used: list[str]) -> list[str]:
    """What the draft shows under "facts worth raising": verified facts, word for word, and nothing else.
    The model's own list is its choice of WHICH facts, so each item is matched to the fact it copies or
    cites (by id, or as the fact's text); an item that is neither is the model's wording and is not
    shown as a fact. Nothing matched: the facts the draft says it relied on, in its order."""
    by_id, by_text = dict(facts), {_squashed(text): text for _fid, text in facts}
    chosen: list[str] = []
    for item in items:
        copied = by_text.get(_squashed(item))           # first: a fact's own text may hold an "F1" of its own
        chosen += [copied] if copied else [by_id[f"F{n}"] for n in _FACT_ID.findall(item) if f"F{n}" in by_id]
    return list(dict.fromkeys(chosen or [by_id[fid] for fid in used]))[:3]


def _squashed(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(".")


# ── ranking, the gap report, exports ─────────────────────────────────────────

_STATUS_ORDER = {"qualifying": 0, "unreachable": 1, "company_only": 2, "undecidable": 3, "disqualified": 4}
_ROUTE_ORDER = {"personal_priority": 0, "personal_standard": 1, "sequence_candidate": 2, "hold_for_signal": 3, "skip": 4}


def rank(leads: list[Lead]) -> list[Lead]:
    """Best first: what could be tested before what could not; inside the size the seller asked for before outside it
    (:data:`OUTSIDE_SIZE_BAND`); what is proven before what a person should check first, however urgent its route
    sounds; then status, route and the scores. Leads the scores cannot tell apart are ordered by the company — its name,
    then its domain, then the lead's id — never by which company's task happened to finish first: two runs over the same
    pages rank alike (Q1 REVISION 6). The scores themselves are untouched."""
    leads.sort(key=lambda l: (_STATUS_ORDER[l.status] >= _STATUS_ORDER["undecidable"], OUTSIDE_SIZE_BAND in l.gaps,
                              l.confidence.headline < _PROVEN_HEADLINE, _STATUS_ORDER[l.status],
                              _ROUTE_ORDER[l.routing.route] if l.routing else 9,
                              -l.confidence.headline, -l.confidence.timing,
                              l.company.name.casefold(), l.company.domain, l.id))
    for i, lead in enumerate(leads, 1):
        lead.rank = i
    return leads


# What an anonymous visitor reads where the operator reads a ceiling: the scout's own limit, never a
# budget someone "authorised" (progress Ruling 20 — money words are written out at the source).
_VISITOR_STOPS = {"budget_ceiling": "Stopped at this scout's limit.",
                  "wall_clock_ceiling": "Stopped at this scout's time limit."}


def cost_note(spent_eur: float, counted: int, wanted: int, early_stop: str = "") -> str:
    """The operator's one-line price of this run (V6): € per counted lead and what the missing ones would add. Empty
    when nothing was counted or the spend is not a finite number — a sentence about nothing is worse than none."""
    import math
    if counted <= 0 or not math.isfinite(spent_eur) or spent_eur < 0:
        return ""
    each = spent_eur / counted
    note = f"This run spent about €{each:.2f} per counted lead (€{spent_eur:.2f} in all)"
    missing = max(0, wanted - counted)
    note += f"; the remaining {missing} would need about €{missing * each:.2f} more." if missing else "."
    return note + (f" {early_stop}" if early_stop else "")


def gap_report(goal: GoalSpec, leads: list[Lead], rejected: list[Rejected], termination: str,
               candidates: int, fetched_ok: int, *, people: bool = True, visitor: bool = False,
               cost: str = "", skipped_known: int = 0,
               source_failures: dict[str, int] | None = None,
               source_candidates: dict[str, int] | None = None, retried: int = 0, recovered: int = 0,
               criteria_funnel: list[CriterionStep] | None = None, looked_again: int = 0,
               criteria_settled: int = 0, market_estimate: MarketEstimate | None = None,
               nothing_new: bool = False) -> GapReport:
    """``people`` False (no names collected): the report counts companies that fit, and the funnel has
    no person step. ``visitor`` (an anonymous reader): a stop is this scout's limit, never a budget,
    and no next step suggests spending more. ``source_failures``: the searches and checks that failed on our side, by
    seam — what they cost the result is said as ours, never read as a finding about the market. ``retried``: companies
    read a second time after a failure that passes, ``recovered`` of them then judged."""
    count = lambda st: sum(1 for l in leads if l.status == st)  # noqa: E731
    q, u, co, und = count("qualifying"), count("unreachable"), count("company_only"), count("undecidable")
    by_reason: dict[str, int] = {}
    for r in rejected:
        by_reason[r.reason_code] = by_reason.get(r.reason_code, 0) + 1
    named = q + u
    unread = sum(1 for r in rejected if r.stage == "internal_error")     # companies our own fault kept from being read
    unsearched = sum(1 for l in leads if PEOPLE_SEARCH_FAILED in l.gaps)
    untimed = sum(1 for l in leads if TIMING_NOT_CHECKED in l.gaps)
    unfetched = any(r.stage == "fetch_failed" for r in rejected)        # ours as well (engine.Engine._mostly_ours)
    refused = sum(1 for r in rejected if r.stage == "ai_preference")    # the site asks not to be read by AI systems
    # "rule" is a judgement too (rules.RULE_STAGE): the company was looked at and turned away
    unjudged = bool(refused) and not leads and not any(r.stage in ("website", "criteria", "rule") for r in rejected)
    if people:
        # a run may deliver a few more named leads than were asked for (the approach drafts cover n + 3):
        # "6 of 5" is arithmetic nobody can read
        over = named > goal.n_leads
        found = (f"Found {_plural(named, 'lead', 'leads')} with a named person" if over
                 else f"Found {named} of {goal.n_leads} leads with a named person")
        parts = [found + (f" ({u} of them {'has' if u == 1 else 'have'} no published contact route)" if u else "")
                 + (f"; {goal.n_leads} {'was' if goal.n_leads == 1 else 'were'} asked for." if over else ".")]
        unowned = co - unsearched
        if unowned > 0:
            parts.append(f"{unowned} more {'fits' if unowned == 1 else 'fit'} the company profile but no owner of the "
                         "problem is publicly identifiable.")
        if unsearched:
            parts.append(f"{_plural(unsearched, 'company is', 'companies are')} listed without a person because the "
                         "people search failed, not because nobody is there.")
    else:
        parts = [f"Found {_plural(co, 'company', 'companies')} that {'fits' if co == 1 else 'fit'} your profile, "
                 f"{goal.n_leads} asked for."]
    if untimed:
        parts.append(f"Timing was not checked for {_plural(untimed, 'company', 'companies')}: the search for recent "
                     "news did not complete.")
    if und:
        parts.append(f"{und} could not be tested against your criteria from public pages.")
    ruled = sum(1 for r in rejected if r.stage == "rule")   # ``rules.RULE_STAGE``: counted apart from the criteria
    failed = by_reason.get("failed_hard_criterion", 0) - ruled
    if failed:
        parts.append(f"{failed} {'was' if failed == 1 else 'were'} rejected for failing a hard criterion — open the "
                     "rejected set to check your criteria are right.")
    named_criterion = most_rejecting(criteria_funnel or [])
    if named_criterion:
        parts.append(named_criterion)
    if ruled:
        parts.append(f"{_plural(ruled, 'company was', 'companies were')} skipped because of a rule you switched on; the "
                     "rejected set says which.")
    if skipped_known:
        parts.append(f"Skipped {_plural(skipped_known, 'company', 'companies')} you already know (delivered, marked or "
                     "snoozed before); the rejected set lists each with why.")
    if unread:
        parts.append(f"{_plural(unread, 'company', 'companies')} could not be assessed because of a fault on our side.")
    broken = sum((source_failures or {}).values())
    if broken:
        parts.append(f"{broken} of the searches and checks this {'scout' if visitor else 'run'} made failed on our "
                     "side, so companies or details may be missing.")
    if retried:
        parts.append(f"{_plural(retried, 'company', 'companies')} that failed for a passing reason "
                     f"{'was' if retried == 1 else 'were'} read again; {recovered} recovered.")
    merged = sum(1 for r in rejected if r.stage == "group" and r.reason_code == "duplicate")
    if merged:
        parts.append(f"{_plural(merged, 'company was', 'companies were')} merged into another of the same group: one "
                     "lead per group.")
    why = {
        "goal_satisfied": "The goal was met.",
        "diminishing_returns": "Stopped on diminishing returns: a whole search wave added no new fitting company.",
        "budget_ceiling": "Stopped at the budget ceiling you authorised.",
        "wall_clock_ceiling": "Stopped at the wall-clock ceiling.",
        "unattainable_within_constraints": "The goal looks unattainable within these constraints — the target may be smaller than it seems.",
        "cancelled": "The run was cancelled.", "error": "The run stopped on an error.",
    }[termination]
    if visitor:
        why = _VISITOR_STOPS.get(termination, why)
    ours = termination == "error" and bool(broken or unread or unsearched or unfetched)
    if ours:
        why = ("Stopped short because most of what it tried to search or read failed on our side — that says nothing "
               "about how large the market is.")
    elif unjudged and termination in {"diminishing_returns", "unattainable_within_constraints"}:
        # nothing was assessed, so nothing about the criteria or the market follows from the short result
        why = (f"Stopped without assessing any company: {_plural(refused, 'site asks', 'sites ask')} not to be read by "
               "AI systems. That says nothing about how large the market is.")
    steps: list[str] = []
    if ours:
        steps.append("Run again: what failed was on our side, so it is no finding about your market.")
    elif (named if people else co) < goal.n_leads:
        if co and people:
            steps.append(f"Work the {_plural(co, 'company-only lead', 'company-only leads')} by switchboard: ask who "
                         "owns the function.")
        if termination in {"budget_ceiling", "wall_clock_ceiling"} and not visitor:
            steps.append("Raise the budget or time ceiling and run again — the cache is warm, so the second run is cheaper.")
        if ruled > failed:      # what stands in the way is no criterion of this run
            steps.append("Look again at the rules you switched on, under Learned: they turned away more companies than "
                         "your criteria did.")
        else:
            steps.append("Widen one criterion (sector or geography) to reach other companies." if unjudged else
                         "Widen one criterion (sector or geography) — the rejected set shows which one is doing the "
                         "most rejecting.")
    if u:
        steps.append(f"For the {_plural(u, 'unreachable lead, the employer', 'unreachable leads, the employers')} "
                     "published no route; that is a fact about them, not a gap in the search.")
    narrative = " ".join(parts) + " " + why
    if nothing_new and termination in ("diminishing_returns", "unattainable_within_constraints"):
        # a standing scout's search with nobody to assess: not a finding about the market, and nothing to widen
        narrative, steps = ("Nothing new: the search found no company you have not already been given, marked or had "
                            "turned away, so none was assessed."), []
    funnel = [
        FunnelStep(label="Candidate companies", count=candidates, note="from search, lookalikes and your list"),
        FunnelStep(label="Usable website", count=fetched_ok),
        # an undecidable lead did NOT fit: fewer than half its hard criteria could be tested
        FunnelStep(label="Fit the criteria", count=q + u + co,
                   note=f"{und} more could not be tested from public pages" if und else ""),
    ]
    if people:
        funnel += [
            FunnelStep(label="Person identified", count=q + u),
            FunnelStep(label="With a contact route", count=q),
            FunnelStep(label="With a live signal", count=sum(1 for l in leads if l.person and l.confidence.timing >= 0.3)),
        ]
    else:
        funnel += [
            FunnelStep(label="With a published company contact route", count=sum(1 for l in leads if l.company_route)),
            FunnelStep(label="With a live signal", count=sum(1 for l in leads if l.confidence.timing >= 0.3)),
        ]
    origins: dict[str, list[int]] = {}
    for lead in leads:
        bucket = origins.setdefault(lead.company.origin, [0, 0])
        bucket[0] += 1
        bucket[1] += 1 if lead.person else 0
    source_yield = [FunnelStep(label=k.replace("_", " "), count=v[0], note=f"{v[1]} with a named person" if people else "")
                    for k, v in origins.items()]
    # where free or keyed sources took part, per source instead. Never for a visitor: the public page knows the origin
    # labels only, and a list's host is not theirs to be shown
    if not visitor and source_candidates is not None:
        source_yield = yield_by_source(leads, source_candidates, people=people) or source_yield
    return GapReport(requested=goal.n_leads, qualifying=q, unreachable=u, company_only=co,
                     disqualified=failed, undecidable=und,
                     termination=termination, narrative=narrative,  # type: ignore[arg-type]
                     next_steps=steps, funnel=funnel, source_yield=source_yield, cost_note="" if visitor else cost,
                     skipped_known=skipped_known, source_failures=dict(source_failures or {}),
                     retried=retried, recovered=recovered,
                     criteria_funnel=list(criteria_funnel or []), market_estimate=market_estimate,
                     looked_again=looked_again, criteria_settled=criteria_settled, skipped_rules=ruled)


_FORMULA = "=+-@\uff1d\uff0b\uff0d\uff20"        # and their full-width forms, which Excel reads the same
_FORMULA_LEAD = (*_FORMULA, "\t", "\r", "\n")
# inside a value too: where the list separator is ";" (Swedish Excel, among others) a cell of this file is split there,
# and at a tab or a line break, and what follows is a cell of its own
_FORMULA_INSIDE = re.compile(rf"(?<=[;\t\r\n])(?=[{re.escape(_FORMULA)}])")


def csv_safe(value: object) -> object:
    """Every cell here came from a public web page or from a model, and the file is opened in a
    spreadsheet by someone who trusts it. A cell that starts with ``=``, ``+``, ``-`` or ``@`` is a
    formula to Excel and Sheets — ``=HYPERLINK(...)`` on a company name is an exfiltration link.
    Prefixing a quote makes it text (``identity/12`` §3.5 requires this on every re-export).
    Numbers stay numbers: only strings are touched."""
    if not isinstance(value, str):
        return value
    return _FORMULA_INSIDE.sub("'", "'" + value if value.startswith(_FORMULA_LEAD) else value)


def _http_url(url: str) -> str:
    """Only ``http(s)`` may become a link in a file a seller mails to themselves — a ``javascript:``
    or ``data:`` URL that reached a company record must render as nothing, not as a click target."""
    return url if url.lower().startswith(("http://", "https://")) else ""


def _site_link(url: str) -> str:
    safe = _http_url(url)
    return f"<a href='{html.escape(safe)}'>{html.escape(safe)}</a>" if safe else html.escape(url)


CSV_BOM = "﻿"
# The columns about a person. A public scout's export has none of them (ledger Ruling 15; B2): a people-free run
# leaves them empty, but a column called "person" or "opener" in a file anyone holding a link downloads still says
# the file is about someone — and the file stays that shape whatever a later change puts in a lead.
_PERSON_COLUMNS = frozenset({"person", "title", "person_id", "opener", "profile_link_seen_in_search"})


def to_csv(result: RunResult, *, public: bool = False) -> str:
    """The leads as CSV, starting with a UTF-8 byte-order mark: Excel opens a CSV without one in the
    local ANSI code page, and "Hållbarhetschef" becomes "HÃ¥llbarhetschef" on a double-click. Every
    other reader of UTF-8 CSV skips the mark. ``public``: an anonymous visitor's export, without the
    person columns (:data:`_PERSON_COLUMNS`)."""
    buf = io.StringIO()
    buf.write(CSV_BOM)
    raw = csv.writer(buf)
    header = ["rank", "status", "route", "company", "website", "country", "person", "title", "contact_route",
              "confidence", "limited_by", "fit", "person_id", "timing", "top_signal", "why", "why_not",
              # last, so no existing column moves. The name says what it is: a link a SEARCH RESULT
              # showed beside the person's name — never fetched, never verified, not a contact route
              # (docs/adr/0012).
              "opener", "sources", "profile_link_seen_in_search",
              # appended, never inserted, so a spreadsheet built on the old order keeps working: the
              # two keys a Swedish CRM matches a company on (spec 2026-09-24 S0.4)
              "orgnr", "domain",
              # then what the company's own pages load (competitor spec C2), the vendors "; "-joined
              "stack"]
    # where the company came from and on what licence (OpenStreetMap's and Overture's attribution travels with the row):
    # only when a lead has it. A public scout's file names a licensed dataset only, as its page does
    sourced = any(l.company.licence for l in result.leads) if public else _has_sources(result)
    # when each source was read, in the order of "sources": what a claim rests on has an age. The owner's file only
    header += [] if public else ["sources_read_on"]
    header += list(_SOURCE_HEADERS) if sourced else []
    kept = [i for i, name in enumerate(header) if not (public and name in _PERSON_COLUMNS)]

    class _Safe:
        @staticmethod
        def writerow(row: list[object]) -> None:
            raw.writerow([csv_safe(row[i]) for i in kept])
    w = _Safe()
    w.writerow(list(header))
    for l in result.leads:
        evidence = ([e for c in l.criteria for e in c.evidence] + [e for s in l.signals for e in s.evidence if e.url]
                    + (list(l.person.evidence) if l.person else []))
        read_on: dict[str, str] = {}
        for e in evidence:
            read_on[e.url] = max(read_on.get(e.url, ""), e.fetched_at[:10])
        sources = sorted(read_on)
        # a run that collected no names (a public scout) is reached through the route the company publishes itself
        route = (l.person.contact_route if l.person else None) if result.people else l.company_route
        w.writerow([
            l.rank, l.status, l.routing.route if l.routing else "", l.company.name, l.company.website,
            l.company.country, l.person.name if l.person else "", l.person.title if l.person else "",
            route.value if route else "not published",
            l.confidence.headline, l.confidence.limited_by, l.confidence.company_fit,
            l.confidence.person_identification, l.confidence.timing,
            l.signals[0].summary if l.signals else "", " | ".join(l.why), " | ".join(l.why_not),
            l.approach.opener if l.approach else "", " ".join(sources),
            _http_url(l.person.profile_url) if l.person else "", _orgnr_cell(l.company.orgnr), l.company.domain,
            "; ".join(item.vendor for item in l.stack),
            *([] if public else [" ".join(read_on[url] for url in sources if url)]),
            *(_source_cells(l.company, public=public) if sourced else [])])
    return buf.getvalue()


_SOURCE_HEADERS = ("source", "source_link", "licence")


def _has_sources(result: RunResult) -> bool:
    """Whether any lead has a page or a licence to say where it came from; the export then carries the columns. A source
    that is only a name (the metered search, your own list) adds none."""
    return any(l.company.source_url or l.company.licence for l in result.leads)


def _source_cells(company: Company, *, public: bool = False) -> list[str]:
    if public and not company.licence:          # a search or a list page: a visitor's file does not name it
        return ["", "", ""]
    return [company.source_name, _http_url(company.source_url), company.licence]


def _orgnr_cell(orgnr: str) -> str:
    """The organisationsnummer a Swedish CRM matches a company on — or blank. ``Company.orgnr`` also carries whatever
    identifier a register keyed its row with: Wikidata's ``Q4711`` is a knowledge-base row, not an organisation
    number, and a Norwegian or Finnish number is not the Swedish one a column named for it promises (Q1 item 20)."""
    return orgnr if valid_orgnr(orgnr) else ""


# Import layouts for the CRMs Swedish tech sellers use. A file, not a connection: the 2026-09-23 spec
# removed every stored client secret, and a connected CRM is Phase 2 (identity/08). HubSpot matches
# companies on "Company Domain Name" (knowledge.hubspot.com, deduplication of records, read
# 2026-09-24); the organisationsnummer is a column the seller maps to a unique property if they keep
# one. Pipedrive's importer lets the seller map any column. The "nordic" layout (Upsales, Lime CRM,
# SuperOffice) is keyed on the organisationsnummer; its header names are NOT verified against those
# products' importers — the seller maps them on import.
CRM_PRESETS: dict[str, tuple[str, ...]] = {
    "hubspot": ("Company name", "Company Domain Name", "Website URL", "Organisationsnummer", "First Name",
                "Last Name", "Job Title", "Email", "Phiuto status", "Phiuto evidence"),
    "pipedrive": ("Organization name", "Organization website", "Organization number", "Person name",
                  "Person job title", "Person email", "Lead title", "Note"),
    "nordic": ("Företagsnamn", "Organisationsnummer", "Webbplats", "Domän", "Kontaktperson", "Titel", "E-post",
               "Status", "Källor"),
}


def _crm_fields(l: Lead) -> dict[str, str]:
    """One lead's cells, before a preset picks and names them. The email is the person's own work
    address only where the employer printed it — observed, never derived — or where a people-data provider reported it
    verified on the company's own domain (docs/adr/0013, said so on the lead itself); otherwise blank."""
    person = l.person
    route = (person.contact_route if person and person.contact_route and person.contact_route.kind == "email"
             and person.contact_route.scope == "personal_work" else None)
    first, _, last = (person.name.partition(" ") if person else ("", "", ""))
    sources = sorted({e.url for c in l.criteria for e in c.evidence}
                     | {e.url for s in l.signals for e in s.evidence if e.url}
                     | ({e.url for e in person.evidence} if person else set()))
    return {"route": l.routing.route if l.routing else "", "confidence": f"{l.confidence.headline:.2f}",
            "timing": f"{l.confidence.timing:.2f}", "angle": l.approach.angle if l.approach else "",
            "company": l.company.name, "domain": l.company.domain, "website": _http_url(l.company.website),
            "orgnr": _orgnr_cell(l.company.orgnr), "person": person.name if person else "", "first": first, "last": last,
            "title": person.title if person else "", "email": route.value if route else "", "status": l.status,
            "why": " | ".join(l.why), "sources": " ".join(_http_url(u) for u in sources if _http_url(u)),
            **dict(zip(_SOURCE_FIELDS, _source_cells(l.company)))}


_PRESET_FIELDS: dict[str, tuple[str, ...]] = {
    "hubspot": ("company", "domain", "website", "orgnr", "first", "last", "title", "email", "status", "sources"),
    "pipedrive": ("company", "website", "orgnr", "person", "title", "email", "company", "why"),
    "nordic": ("company", "orgnr", "website", "domain", "person", "title", "email", "status", "sources"),
}


# What a rep sorts a CRM list by, appended AFTER every column a preset already had so a saved import mapping keeps working:
# the route Phiuto recommends, the confidence and timing dials, and the angle of the approach. The ``nordic`` layout says
# it in Swedish, as its other headers do.
CRM_TRIAGE_HEADERS: dict[str, tuple[str, ...]] = {
    "hubspot": ("Phiuto route", "Phiuto confidence", "Phiuto timing", "Phiuto angle"),
    "pipedrive": ("Phiuto route", "Phiuto confidence", "Phiuto timing", "Phiuto angle"),
    "nordic": ("Phiuto rutt", "Phiuto säkerhet", "Phiuto timing", "Phiuto vinkel"),
}
_TRIAGE_FIELDS = ("route", "confidence", "timing", "angle")
# where a company came from, after every other column and only when a lead has it (see ``to_csv``)
CRM_SOURCE_HEADERS: dict[str, tuple[str, ...]] = {
    "hubspot": ("Phiuto source", "Phiuto source link", "Phiuto licence"),
    "pipedrive": ("Phiuto source", "Phiuto source link", "Phiuto licence"),
    "nordic": ("Phiuto ursprung", "Phiuto ursprungslänk", "Phiuto licens"),
}
_SOURCE_FIELDS = ("source", "source_link", "licence")


def to_crm_csv(result: RunResult, preset: str, *, triage: bool = False) -> str:
    """The leads as one CRM's import file (see ``CRM_PRESETS``). Same byte-order mark and the same
    formula guard as ``to_csv``: every cell came from a public page or a model. ``triage``: the four columns a rep sorts
    by (:data:`CRM_TRIAGE_HEADERS`) are appended after the preset's own. Where a lead says where its company came from,
    those columns (:data:`CRM_SOURCE_HEADERS`) come last."""
    if preset not in CRM_PRESETS:
        raise ValueError(f"unknown CRM preset {preset!r} — one of: {', '.join(CRM_PRESETS)}")
    buf = io.StringIO()
    buf.write(CSV_BOM)
    w = csv.writer(buf)
    sourced = _has_sources(result)
    w.writerow([*CRM_PRESETS[preset], *(CRM_TRIAGE_HEADERS[preset] if triage else ()),
                *(CRM_SOURCE_HEADERS[preset] if sourced else ())])
    fields = (*_PRESET_FIELDS[preset], *(_TRIAGE_FIELDS if triage else ()), *(_SOURCE_FIELDS if sourced else ()))
    for l in result.leads:
        cells = _crm_fields(l)
        w.writerow([csv_safe(cells[k]) for k in fields])
    return buf.getvalue()


# the words the product UI shows for a lead's status and route (ui/run.js): the export is read by the
# same seller, and an internal code ("company_only · hold_for_signal") is not a sentence
STATUS_LABEL = {"qualifying": "Ready to reach", "unreachable": "Person found · no direct route",
                "company_only": "Company only", "undecidable": "Undecidable", "disqualified": "Disqualified"}
ROUTE_LABEL = {"personal_priority": "Personal — priority", "personal_standard": "Personal — standard",
               "sequence_candidate": "Sequence candidate", "hold_for_signal": "Hold for signal", "skip": "Skip"}


def _label(labels: dict[str, str], code: str) -> str:
    return labels.get(code, code.replace("_", " "))


def to_html(website: str, model: dict, goal: dict, result: RunResult, *, show_cost: bool = True,
            show_model: bool = True) -> str:
    """A standalone report — one file, no scripts, safe to mail to yourself. An anonymous visitor's copy
    (``show_cost=False, show_model=False``: ledger Rulings 20 and 49) says nothing of what the run cost the service,
    and has no dump of the seller's model, which only the minimised view may show."""
    e = html.escape
    # a run that collected no names (a public scout) looked for nobody: each lead names the role to reach and the
    # route the company publishes, and has no person, no profile and no opener to print (review I-3)
    role = e(((goal.get("persona") or [{}])[0] or {}).get("function", "")) or "<em>not stated</em>"
    rows = []
    for l in result.leads:
        if result.people:
            nobody = ("not looked for" if l.status == "undecidable" else
                      "the search for a person failed" if PEOPLE_SEARCH_FAILED in l.gaps else "not publicly identifiable")
            person = f"{e(l.person.name)}<br><small>{e(l.person.title)}</small>" if l.person else f"<em>{nobody}</em>"
            route = e(l.person.contact_route.value) if l.person and l.person.contact_route else "<em>not published</em>"
            opener = f"<p><b>Opener draft</b><br>{e(l.approach.opener)}</p>" if l.approach else ""
            profile = _http_url(l.person.profile_url) if l.person else ""
            if l.person and l.person.from_provider:
                route += " <small>(reported by a people-data provider, not published by the company)</small>" if l.person.contact_route else ""
        else:
            route = e(l.company_route.value) if l.company_route else "<em>not published</em>"
            opener, profile = "", ""
        if profile:     # a search result showed it beside their name; Phiuto never opened it — say so
            route += (f" · <b>Profile</b> <a href='{e(profile)}' rel='noopener noreferrer'>public profile</a> "
                      + ("<small>reported by a people-data provider, not opened or verified</small>"
                         if result.people and l.person and l.person.from_provider else
                         "<small>seen in a search result, not opened or verified</small>"))
        who = f"<b>Person</b> {person}" if result.people else f"<b>Role to reach</b> {role}"
        # what their own pages load (C2), each with the page it was seen on — a page loading a vendor, said as that
        stack = ("<p><b>What they run</b> <small>read from their own pages: a page loads it, not proof they are a "
                 "customer</small></p><ul>"
                 + "".join(f"<li>{e(i.vendor)} <small>{e(i.category)}: {e(i.basis)}, on {_site_link(i.url)}"
                           "</small></li>" for i in l.stack) + "</ul>") if l.stack else ""
        # the open dataset a company came from, with its licence note: asked for wherever its data is shown
        link = f", {_site_link(l.company.source_url)}" if l.company.source_url else ""
        source = (f"<p><small>Found through {e(l.company.source_name)}{link}. Licence: {e(l.company.licence)}"
                  "</small></p>") if l.company.licence else ""
        rows.append(
            f"<section><h3>{l.rank}. {e(l.company.name)} <small>{e(_label(STATUS_LABEL, l.status))}"
            + (f" · {e(_label(ROUTE_LABEL, l.routing.route))}" if l.routing else "")
            + f" · {int(l.confidence.headline * 100)}% (limited by {e(l.confidence.limited_by)})</small></h3>"
            f"<p>{_site_link(l.company.website)} — {e(l.company.description)}</p>"
            f"<p>{who} · <b>Route</b> {route}</p>"
            f"<p><b>Why</b></p><ul>{''.join(f'<li>{e(x)}</li>' for x in l.why)}</ul>"
            f"<p><b>Why not / uncertain</b></p><ul>{''.join(f'<li>{e(x)}</li>' for x in l.why_not)}</ul>{stack}{opener}"
            f"{source}</section>")
    gr = result.gap_report
    cost = f"Estimated model cost €{result.total_cost_eur:.2f} · " if show_cost else ""
    dump = e(json.dumps(model, indent=2, ensure_ascii=False)) if show_model else ""
    seller = f"<details><summary>Seller model (JSON)</summary><pre>{dump}</pre></details>" if show_model else ""
    return (
        "<!doctype html><meta charset='utf-8'><title>Phiuto — lead report</title>"
        "<style>body{font:15px/1.5 system-ui;max-width:860px;margin:40px auto;padding:0 20px;color:#201e1d;background:#f3f2f2}"
        "h1,h3{letter-spacing:-.01em}section{background:#fff;padding:16px 20px;margin:14px 0;border-left:3px solid #ec3013}"
        "small{color:#6b6866;font-weight:400}a{color:#ae1800}</style>"
        f"<h1>Leads for {e(website)}</h1><p>{e(goal.get('statement', ''))}</p>"
        f"<p><b>Gap report.</b> {e(gr.narrative if gr else '')}</p>"
        f"<p><small>{cost}{result.elapsed_seconds:.0f}s · "
        f"{result.fetches} fetches, {result.cache_hits} pages from the cache (read by this run or an earlier one). "
        "Each claim below comes from a public page, your own documents or your playbook; unverified items are "
        "marked. Sources are in the JSON export. Nothing was sent to anyone.</small></p>"
        + "".join(rows)
        + f"<details><summary>Rejected set ({len(result.rejected)})</summary><ul>"
        + "".join(f"<li><b>{e(r.company_name)}</b> — {e(r.reason_code.replace('_', ' '))}: {e(r.reason)}</li>"
                  for r in result.rejected)
        + f"</ul></details>{seller}")
