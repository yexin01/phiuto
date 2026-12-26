"""Rung A — build the company universe (``identity/14`` §3.2).

The provider's web search is a **fetch-lead source, never a fact source**: it
proposes a company name and a website, and nothing it says is believed until the
gateway has fetched that website and the qualification spine has tested it. A
candidate that turns out to be a directory, a dead domain or the wrong company
costs one cheap fetch and lands in the rejected set with its reason.
"""

from __future__ import annotations

import asyncio
import dataclasses
import re
import unicodedata
from collections.abc import Iterable, Sequence
from itertools import islice

from .contact import PROFILE_HOSTS
from .context import Ctx
from .geo import country_code, target_countries
from .gateway import DENY_HOSTS
from .htmltext import valid_orgnr
from .llm import SearchOptions, soft
from .models import Company, GoalSpec, ProductModel, Rejected, short_id
from .priors import consensus_prior
from .schemas import CandidatesOut
from .sourceyield import LIST_SOURCE, PAID_SOURCE
from .urls import isolated_site, normalise_url, registrable_domain

# hosts that are never a company's own site — aggregators, registers, review and news sites
_NOT_A_COMPANY_SITE = {
    "wikipedia.org", "allabolag.se", "proff.se", "ratsit.se", "hitta.se", "eniro.se", "bolagsfakta.se",
    "crunchbase.com", "g2.com", "capterra.com", "trustpilot.com", "glassdoor.com", "indeed.com",
    "bloomberg.com", "reuters.com", "medium.com", "github.com", "youtube.com", "google.com",
    "apple.com", "yelp.com", "clutch.co", "kompass.com", "europages.com", "dnb.com", "zoominfo.com",
    "rocketreach.co", "apollo.io", "owler.com", "pitchbook.com", "cbinsights.com", "f6s.com",
    "breakit.se", "di.se", "mynewsdesk.com", "cision.com", "prnewswire.com",
    # where a domain that has lapsed or is for sale forwards to
    "sedoparking.com", "sedo.com", "dan.com", "afternic.com", "hugedomains.com", "bodis.com", "parkingcrew.net",
    "parklogic.com", "above.com", "undeveloped.com", "domainmarket.com", "buydomains.com",
}


def not_a_company_site(url: str) -> bool:
    """An address on a social network, a register, an aggregator or a link page: at most a page about a company, never its
    own site. Read by registered name, and by the tenant's own name on a hosting platform."""
    return bool({isolated_site(url), registrable_domain(url)} & (_NOT_A_COMPANY_SITE | DENY_HOSTS | PROFILE_HOSTS))


_SYSTEM = """You find real B2B companies for a seller's prospecting brief by searching the web.

Rules:
- Return operating companies with their OWN website root URL. Never a directory, register, news,
  review, social or marketplace URL as the website.
- Only companies you actually found evidence of while searching. Never invent a company or a URL.
- Prefer companies that fit the geography and the angle tightly over famous ones. Small and
  mid-sized companies are welcome; household-name enterprises are rarely the right answer.
- Never return the seller, the seller's named customers, or the seller's competitors.
- Aim for 10-14 distinct companies. Fewer real ones beats more doubtful ones."""


def _norm_name(name: str) -> str:
    """A name as two spellings of it compare: compatibility and composed forms and case folded, the legal form left out,
    then the letters, digits and marks of whatever script it is written in."""
    name = re.sub(r"\b(ab|aktiebolag|as|a/s|oy|oyj|gmbh|ltd|limited|inc|llc|bv|nv|sa|sas|srl|plc|group|holding)\b\.?",
                  "", unicodedata.normalize("NFKC", name).casefold())
    return "".join(c for c in name if unicodedata.category(c)[0] in "LNM")


class Exclusions:
    """The seller's own list — a lead they are already talking to destroys trust (``14`` §7)."""

    def __init__(self, goal: GoalSpec) -> None:
        # a seller pasting their customer list pastes organisation numbers too; one is matched as a
        # number, never as a "name" no company is ever called
        self.orgnrs = {re.sub(r"\D", "", e) for e in goal.exclusions if valid_orgnr(e)}
        entries = [e for e in goal.exclusions if not valid_orgnr(e)]
        self.names = {_norm_name(e) for e in entries if "." not in e or " " in e}
        self.domains = {isolated_site(e) for e in entries if "." in e and " " not in e}
        self.names.discard("")

    def hit(self, name: str, domain: str, orgnr: str = "") -> str:
        digits = re.sub(r"\D", "", orgnr or "")
        if digits and digits in self.orgnrs:
            return f"organisation number {digits[:6]}-{digits[6:]} is on the exclusion list"
        if domain and domain in self.domains:
            return f"domain {domain} is on the exclusion list"
        n = _norm_name(name)
        if n and n in self.names:
            return f"'{name}' is on the exclusion list (existing customer, competitor or the seller itself)"
        return ""


def _brief(goal: GoalSpec, model: ProductModel, avoid: tuple[str, ...] | list[str] = (),
           found: Sequence[str] = ()) -> str:
    lines = [
        f"SELLER: {model.seller_name} — {model.offer.value}",
        f"TARGET GEOGRAPHY: {' / '.join(goal.geographies)}",
        "A GOOD TARGET COMPANY: " + "; ".join(c.text for c in goal.criteria if c.kind == "hard"),
    ]
    if goal.exclusions:
        lines.append("NEVER RETURN (seller, customers, competitors): " + ", ".join(goal.exclusions[:40]))
    if found:       # names that companies' pages gave: the caller has made each one line that addresses nobody
        lines.append("NEVER RETURN (already found): " + ", ".join(found))
    if avoid:      # what the last wave got wrong (``replan.rejection_digest``): fixed sentences, never a rejection's words
        lines.append("AVOID (what the previous search got wrong): " + " ".join(avoid))
    return "\n".join(lines)


# the names of companies already found that one search is told not to return: enough to matter, never a large prompt
_FOUND_SHOWN, _FOUND_CHARS = 40, 80

# The provider's own searches allowed inside one metered call (spec 2026-09-24 S0.3). Without a cap
# one call may search as often as it likes and the meter learns the count only when it returns.
SEED_SEARCHES_PER_ANGLE = 6


def search_options(goal: GoalSpec, *, effort: str = "low", context: str = "low",
                   allowed: list[str] | None = None, max_tool_calls: int | None = None) -> SearchOptions:
    """One place decides how ``web_search`` is tuned: results localised to the target market,
    and the hosts our gateway refuses to fetch filtered out *at source* — a result we would
    have to throw away is a wasted result."""
    return SearchOptions(context=context, effort=effort, country=country_code(goal.geographies),  # type: ignore[arg-type]
                         blocked_domains=sorted(DENY_HOSTS), allowed_domains=allowed or [],
                         max_tool_calls=max_tool_calls)


async def seed_wave(ctx: Ctx, goal: GoalSpec, model: ProductModel, angles: list[str],
                    known_domains: set[str], rejected: list[Rejected], wave: int,
                    avoid: tuple[str, ...] | list[str] = (), answered: list[str] | None = None,
                    found: Iterable[str] = ()) -> list[Company]:
    """Run each angle as one grounded search; merge, dedupe and apply exclusions. ``answered`` is given the angles a
    search answered; ``found`` are names of companies the run already has, the ones that matter most first."""
    shown = [name for name in (ctx.untrusted.value(n, _FOUND_CHARS) for n in islice(found, _FOUND_SHOWN)) if name]
    brief = _brief(goal, model, avoid, shown)
    # medium effort: the model searches agentically here — several queries, opening pages — and
    # universe recall is the one place that is worth paying for
    options = search_options(goal, effort="medium", context="medium", max_tool_calls=SEED_SEARCHES_PER_ANGLE)
    markets = target_countries(goal.geographies)

    async def one(turn: int, angle: str) -> list[tuple[str, str, str, str]] | None:
        # one paid search is localised to one country: a goal that names several has its angles take them in turn,
        # starting one further on each wave, or the first country named would be the only one searched from
        localised = (dataclasses.replace(options, country=markets[(wave + turn) % len(markets)])
                     if len(markets) > 1 else options)
        # one failed angle must not sink the wave; on the budget the engine reads the meter and terminates
        # on budget_ceiling
        reply = await soft(ctx, "A seed search failed and was skipped: {kind}", lambda: ctx.llm.search(
            "seed.search", _SYSTEM, f"{brief}\n\nSEARCH ANGLE FOR THIS CALL: {angle}", CandidatesOut,
            options=localised), None, on_budget="default", angle=angle[:80])
        if reply is None:
            return None
        out, _hits = reply
        return [(c.name.strip(), c.website.strip(), c.why_candidate.strip(), c.source_url.strip())
                for c in out.candidates if c.name.strip() and c.website.strip()]

    replies = await asyncio.gather(*(one(i, a) for i, a in enumerate(angles)))
    if answered is not None:
        answered += [angle for angle, reply in zip(angles, replies) if reply is not None]
    batches = [reply or [] for reply in replies]
    votes = consensus(batches)
    companies: list[Company] = []
    for angle, batch in zip(angles, batches):
        origin = angle_origin(angle)
        companies += _accept(goal, batch, origin, known_domains, rejected)
    for company in companies:
        company._prior = consensus_prior(votes.get(company.domain, 0.0), len(batches), _RRF_K)
        company.source_name = PAID_SOURCE
    companies.sort(key=lambda c: -votes.get(c.domain, 0.0))      # stable: ties keep the angles' order
    ctx.emit("info", f"Wave {wave}: {len(companies)} new candidate companies from {len(angles)} search angles",
             wave=wave, candidates=len(companies))
    return companies


_DEEP_SYSTEM = _SYSTEM.replace("Aim for 10-14 distinct companies.", "Be exhaustive: aim for 40-60 distinct companies, "
                               "working through industry associations, member and exhibitor lists, award lists, "
                               "regional business press and supplier directories.")


_DEEP_SEARCHES = 40         # the provider's own searches the one job may run


def _deep_question(goal: GoalSpec, model: ProductModel) -> str:
    return _brief(goal, model) + "\n\nFind as many genuinely fitting companies as you can."


def deep_seed_worst_eur(ctx: Ctx, goal: GoalSpec, model: ProductModel) -> float:
    """The most the thorough search could cost, as the meter would hold it; 0 for a model that states no figure (the
    offline fixtures)."""
    worst = getattr(ctx.llm, "deep_search_worst_eur", None)
    return worst(_DEEP_SYSTEM, _deep_question(goal, model), max_tool_calls=_DEEP_SEARCHES) if worst else 0.0


async def deep_seed(ctx: Ctx, goal: GoalSpec, model: ProductModel, known_domains: set[str],
                    rejected: list[Rejected]) -> list[Company]:
    """Opt-in: OpenAI's long-running agentic search builds the universe in one pass — minutes and
    more money, for much higher recall than four single-shot angles. Any failure falls back to the
    standard waves; a tuning option must never cost the run."""
    found = await soft(ctx, "Thorough search was unavailable ({kind}) — continuing with the standard search.",
                       lambda: ctx.llm.deep_search(
                           "seed.deep", _DEEP_SYSTEM, _deep_question(goal, model), CandidatesOut,
                           options=search_options(goal), max_tool_calls=_DEEP_SEARCHES, max_wait_s=540),
                       None, on_budget="default")
    if found is None:
        return []
    out, _hits = found
    batch = [(c.name.strip(), c.website.strip(), c.why_candidate.strip(), c.source_url.strip())
             for c in out.candidates if c.name.strip() and c.website.strip()]
    companies = _accept(goal, batch, "search", known_domains, rejected)
    for company in companies:
        company.source_name = PAID_SOURCE
    ctx.emit("info", f"Thorough search: {len(companies)} candidate companies in one pass", candidates=len(companies))
    return companies


# The words the angle templates themselves are written in (``plan``, the playbook's recipes). An angle also carries free
# text — a sector, an attribute, a model's query — so one word of it ("hiring", "similar to") says nothing about its kind.
_LOOKALIKE_ANGLE = re.compile(r"resemble these|similar to these good matches")
_SIGNAL_ANGLE = re.compile(r"\bcompanies hiring\b|right now hiring for|are hiring right now|where this recently happened",
                           re.IGNORECASE)


def angle_origin(angle: str) -> str:
    """Where the companies one search angle returns will say they came from — the label ``Company.origin`` carries, and
    so what the run's yield by source is kept under (``yields.SourceBandit``)."""
    if _LOOKALIKE_ANGLE.search(angle):
        return "lookalike"
    if _SIGNAL_ANGLE.search(angle):
        return "signal_first"
    return "search"


_RRF_K = 60


def consensus(batches: list[list[tuple[str, str, str, str]]]) -> dict[str, float]:
    """Reciprocal-rank fusion over the angles of one wave: a company two independent searches both returned, and high
    in each, is the likeliest to fit, so it is assessed first — and a run that stops early has spent itself on the
    strongest candidates. ``batches`` are each angle's ``(name, website, why, source)`` rows, best first."""
    score: dict[str, float] = {}
    for batch in batches:
        seen: set[str] = set()
        for rank, (_name, website, _why, _source) in enumerate(batch):
            domain = isolated_site(normalise_url(website))
            if domain and domain not in seen:
                seen.add(domain)
                score[domain] = score.get(domain, 0.0) + 1.0 / (_RRF_K + rank + 1)
    return score


def _accept(goal: GoalSpec, batch: list[tuple[str, str, str, str]], origin: str,
            known_domains: set[str], rejected: list[Rejected], via: str = "") -> list[Company]:
    """Dedupe by the company's own address (:func:`urls.isolated_site`: a customer of a hosting platform is its own
    company), drop aggregators, apply the seller's exclusions."""
    excl = Exclusions(goal)
    companies: list[Company] = []
    for name, website, why, source_url in batch:
        url = normalise_url(website)
        domain = isolated_site(url)
        if not domain or "." not in domain or domain in known_domains:
            continue
        known_domains.add(domain)
        if not_a_company_site(url):
            rejected.append(Rejected(company_name=name, domain=domain, reason_code="unresolvable_entity", stage="seed",
                                     reason=f"The search returned {domain}, which is an aggregator or social "
                                            "host, not the company's own site."))
            continue
        reason = excl.hit(name, domain)
        if reason:
            rejected.append(Rejected(company_name=name, domain=domain, reason_code="excluded_by_seller",
                                     stage="seed", reason=reason))
            continue
        note = f"{why} (found via {registrable_domain(source_url)})" if source_url else why
        # search output is a lead to fetch, not evidence — hence evidence=[]
        companies.append(Company(id=short_id(domain), name=name, domain=domain, website=url,
                                 origin=origin, origin_note=note, found_via=via, evidence=[]))  # type: ignore[arg-type]
    return companies


def companies_from_target_list(goal: GoalSpec, known_domains: set[str]) -> tuple[list[Company], list[str]]:
    """AR4 — entries that are already domains go straight in; bare names are
    returned for one resolving search."""
    companies: list[Company] = []
    names: list[str] = []
    for item in goal.target_list:
        url = normalise_url(item) if "." in item and " " not in item.strip() else ""
        domain = isolated_site(url)
        if domain:
            if domain not in known_domains:
                known_domains.add(domain)
                companies.append(Company(id=short_id(domain), name=domain, domain=domain, website=url,
                                         origin="seller_list", origin_note="From your own target list",
                                         source_name=LIST_SOURCE))
        elif item.strip():          # a name; or an "address" that is none, which is looked up and answered for as one
            names.append(item.strip())
    return companies, names
