"""Plan Mode (``identity/02``, ``14`` §4–§5): a plan the seller can read as a sentence,
with what will be searched, what will *not* be attempted, which personal data is
collected on what basis — and a preview with real numbers before money is spent.

Planning is deterministic code. Where the universe comes from is decided by the
discovery ladder (``docs/adr/0010``) — open registers, then free search, then the
provider's paid search — and the plan names exactly the sources this run has, because a
register that is not reachable for the seller's market must not be implied.

Two switches shape the plan (founder decision 2026-09-28, progress Rulings 15 and 20): ``people`` off —
a public scout collects no names, so there is no person rung, no person step in the estimate and no
personal data to disclose — and ``visitor`` — an anonymous reader, so no money and no provider name.
"""

from __future__ import annotations

import re

from .models import GoalSpec, Plan, PlanPreview, ProductModel, Rung

# per-unit estimates in EUR; replaced by measured cost in the run's own ledger. The studies' two are unmeasured (B5):
# one fast call over post titles, and one low-effort provider search restricted to one platform
_EST = {"seed_query": 0.06, "assess": 0.006, "people": 0.012, "signals": 0.07, "approach": 0.035,
        "study_themes": 0.003, "study_search": 0.03}
_PROVIDER = re.compile(r"\s*\(OpenAI\)")      # how discover.describe_sources and this module name the paid search


def seed_angles(goal: GoalSpec, model: ProductModel, wave: int = 1, found: list[str] | None = None) -> list[str]:
    """``search.pattern`` — templated angles from the sector/persona vocabulary. Each
    wave looks somewhere new instead of asking the same question louder (loop
    detection, ``02`` re-planning guardrails)."""
    geo = " / ".join(goal.geographies)
    sectors = model.icp.sectors or [model.category.value]
    owner = goal.persona[0]
    title = owner.titles[0] if owner.titles else owner.function
    size = ""
    if model.icp.size_min or model.icp.size_max:
        size = f" with roughly {model.icp.size_min or 1}–{model.icp.size_max or 'many'} employees"
    angles: list[str] = []
    if wave == 1:
        for sector in sectors[:2]:
            angles.append(f"Operating companies in {geo} in the sector: {sector}{size}.")
        if model.named_customers:
            angles.append(
                f"Companies in {geo} that closely resemble these existing customers of the seller "
                f"(same kind of business, similar size): {', '.join(model.named_customers[:6])}. "
                "Do NOT return those customers themselves."
            )
        angles.append(
            f"Companies in {geo} that are right now hiring for, or recently appointed, a '{title}' "
            f"or a similar {owner.function} role — evidence the problem is live."
        )
    elif wave == 2:
        for sector in sectors[2:4] or sectors[:1]:
            angles.append(f"Member lists, award lists, exhibitor lists or industry-association directories of "
                          f"{sector} companies in {geo} — return the member companies, not the directory.")
        if found:
            angles.append(f"Companies in {geo} similar to these good matches already found: {', '.join(found[:6])}. "
                          "Do not return them again.")
        for attr in model.qualifying_attributes[:1]:
            angles.append(f"Companies in {geo} for which this is clearly true: {attr.value}")
    else:
        for signal in goal.signal_focus[:2]:
            angles.append(f"Companies in {geo} where this recently happened: {signal}")
        angles.append(f"Less well-known, smaller or regional companies in {geo} in: {', '.join(sectors[:4])}{size}.")
    return list(dict.fromkeys(angles))[:4]


def build_plan(goal: GoalSpec, model: ProductModel, candidate_multiplier: int,
               universe_sources: list[str] | None = None, free_first: bool = False,
               profile_lookup: bool = False, *, people: bool = True, visitor: bool = False,
               people_broker: str = "", jev: bool = False) -> Plan:
    """``universe_sources`` is what the discovery ladder has configured, cheapest first
    (``free_first`` = at least one of them costs the client nothing); without it the universe
    comes from the provider's web search alone. ``profile_lookup`` adds the one personal-data
    field it collects to the disclosure the seller reads before anything is searched.
    ``people`` off: no person rung and nothing personal collected. ``visitor``: the provider is
    not named and the stops are the scout's limits, not a budget. ``people_broker``: the name of the licensed
    people-data provider this run will ask (docs/adr/0013), "" when there is none — the seller reads it, and what
    it collects, before anything is searched. ``jev``: Jev (docs/adr/0014) reads page text in this run, and says so."""
    n = goal.n_leads
    universe = n * candidate_multiplier
    seed_sources = universe_sources or ["web search (OpenAI), localised to your market, social hosts filtered out — "
                                        "fetch leads only, never facts"]
    if visitor:
        seed_sources = [_PROVIDER.sub("", line) for line in seed_sources]
    archetypes: list[str] = []
    parts: list[str] = []
    if goal.target_list:
        archetypes.append("AR4 List → Enrich")
        parts.append(f"start from your {len(goal.target_list)} named targets")
    if model.named_customers:
        archetypes.append("AR2 Seed → Lookalike")
        parts.append("find companies that resemble your existing customers")
    archetypes.append("AR1 Enumerate → Qualify")
    parts.append(f"enumerate {' / '.join(goal.geographies)} companies in your sectors")
    if goal.signal_focus:
        archetypes.append("AR3 Signal-first (ordering weight)")
        parts.append("prioritise the ones showing a live buying signal")
    owner = goal.persona[0].function
    at_each = (f"find who owns {owner} from the company's own site and press"
               + (f", or from {people_broker}, a licensed people-data provider, " if people_broker else ", ") if people
               else f"name the role that owns {owner}, ")
    sentence = (parts[0].capitalize() + (", " + ", ".join(parts[1:]) if len(parts) > 1 else "")
                + f"; at each that fits, {at_each}then check timing and how your competitors show up there.")

    rungs = [
        Rung(id="A", title="Build the company universe",
             purpose=f"~{universe} candidate companies, deduplicated, exclusions applied",
             capabilities=(["register.enumerate", "directory.enumerate"] if free_first else [])
                          + ["search.pattern", "search.provider_grounded", "lookalike.expand", "list.resolve"],
             sources=seed_sources + ["your named customers as lookalike seed"],
             est_cost_eur=round((1 if free_first else 4) * _EST["seed_query"], 2), est_minutes=1.0),
        Rung(id="A′", title="Qualify each company",
             purpose="Website acceptance, then each criterion tested against the company's own words",
             capabilities=["web.fetch", "site.map", "doc.extract", "criterion.evaluate"],
             sources=["each company's own website"],
             est_cost_eur=round(universe * _EST["assess"], 2), est_minutes=2.0),
        Rung(id="B", title="Find the person",
             purpose=f"Who owns {owner} — from team, management and contact pages; if those name nobody, "
                     + ("a lookup at the people-data provider (metered per person returned, capped per run), then " if people_broker else "")
                     + "a bounded exploration of their site, then dated press",
             capabilities=["page.find_people", "page.find_contact", *(["people.broker"] if people_broker else []),
                           "explore (bounded, through the gateway)", "team.map"],
             sources=["company team / management / contact pages",
                      *([f"{people_broker}, a licensed people-data provider — asked only when those pages name nobody, "
                         "before the exploration; its answer is a lead, marked as provider-reported"]
                        if people_broker else []),
                      "any page the exploration opens — capped, fetched by us, grounded", "dated press"],
             est_cost_eur=round(universe * 0.5 * _EST["people"], 2), est_minutes=2.5),
        Rung(id="C", title="Signals and competitor view",
             purpose="A dated reason to call now, and where your competitors already are",
             capabilities=["jobs.search", "news.search", "tech.detect", "competitor.footprint", "signal.detect"],
             sources=["careers pages", "news and press", "the company's own markup"],
             est_cost_eur=round(n * 1.5 * _EST["signals"], 2), est_minutes=3.0),
        Rung(id="D", title="Verify, score, draft",
             purpose="Corroborate the person from an independent source; compute confidence; draft the approach",
             capabilities=["verify.corroborate", "confidence.compute", "fit.explain", "route.recommend",
                           "angle.draft", "opener.draft"],
             sources=["a second independence group where one exists"],
             est_cost_eur=round(n * _EST["approach"], 2), est_minutes=1.5),
    ]
    if not people:
        # no person is looked for, so none is found, corroborated or written to: rung D keeps what it
        # does for the company — the dials, the route and the angle — and says only that
        rungs = [r for r in rungs if r.id != "B"]
        rungs[-1] = rungs[-1].model_copy(update={
            "title": "Score, route, draft",
            "purpose": "Compute confidence and a route for each company; draft a company-level approach",
            "capabilities": ["confidence.compute", "fit.explain", "route.recommend", "angle.draft"],
            "sources": ["only what the rungs above gathered"]})
    # true in both modes: local writes backend/var/, hosted writes that workspace's own
    # directory on the operator's host. Naming the local path here was untrue when hosted,
    # and it is a sentence the seller reads before any personal data is collected.
    storage = ("Stored only in this workspace's own database, on the machine running Phiuto, and sent to "
               + ("the model provider" if visitor else "your OpenAI account")
               + (" and to TypeSafe (Jev), which answers with yes/no probabilities," if jev else "")
               + " as part of the page text a step reads; erasable per person in one call")
    return Plan(
        archetypes=archetypes, sentence=sentence, rungs=rungs,
        seed_queries=seed_angles(goal, model, wave=1),
        wont_attempt=[
            *([] if people else ["Looking anyone up — this scout names the role to reach, never a person, and leaves "
                                 "out the quotes that name one"]),
            "Anything behind a login, and any social or professional-network profile page (deny-listed at the gateway)",
            ("Guessing or deriving an email address — a work address is delivered only where the employer published "
             "it, or where the provider reports it verified and it is on the company's own domain, and then it is "
             "marked as provider-reported" if people_broker else
             "Guessing or deriving an email address — a contact route is delivered only where the employer published it"),
            "Private contact details, mobile numbers, anything about a person's private life",
            *([] if people_broker else ["Purchased or licensed contact data"]),
            "Sending anything — openers are drafts for you to rewrite" if people
            else "Sending anything — Phiuto contacts nobody; the approach notes are yours to use",
        ],
        personal_data=[] if not people else [
            "Name and job title of people the employer published in a professional capacity — basis: legitimate interest (B2B role)",
            "Work contact route, only where printed on a page already fetched — observed, never derived"
            if not people_broker else
            "Work contact route — printed on a page already fetched, or reported verified by the people-data provider "
            "and on the company's own domain (then marked provider-reported); never a phone number",
            *([f"Name and job title as reported by {people_broker}, a licensed people-data provider, for a company whose "
               "own pages name nobody — marked provider-reported, never presented as read from a page; the company's "
               "domain, its country and the main job title are sent to the provider — basis: legitimate "
               "interest (B2B role)"]
              if people_broker else []),
            *(["A link to the person's own public LinkedIn profile, where the provider returns one — never opened"]
              if people_broker and profile_lookup else []),
            *(["A link to the person's own public LinkedIn profile, only where a search result shows it beside "
               "their name and their employer — read from the search result; the profile itself is never opened"]
              if profile_lookup else []),
            storage,
        ],
        stop_conditions=[
            f"{n} delivered leads with a named person" if people else f"{n} companies that fit",
            "diminishing returns across a whole wave",
            *(["this scout's limit", "this scout's time limit"] if visitor else ["budget ceiling", "wall-clock ceiling"]),
            "unattainable within constraints — said plainly, with the cause",
        ],
    )


def study_searches(fits: float, *, free_web: bool, company_pages: bool, visitor: bool, cap: int,
                   reddit_api: bool = False) -> int:
    """The provider searches the studies are expected to buy (progress Ruling 63): with no free search tier, the Reddit
    study's one — none when the operator's Reddit API answers the study (``reddit_api``: configured, and the run is not
    offline; B5 re-review minor, Q1 REVISION 7) — and, in a visitor's scout with ``Settings.linkedin_company_lookup``,
    one LinkedIn lookup per company that fits; all within the run's study cap (``cap``: 0 when paid search is off).
    With a free tier nothing is expected: a lookup the tier answers with nothing buys one too, but how often it will
    is not knowable here."""
    if free_web:
        return 0
    return min(cap, (0 if reddit_api else 1) + (round(fits) if visitor and company_pages else 0))


def preview_from_probe(goal: GoalSpec, candidates: int, sampled: int, usable: int, people_pages: int,
                       candidate_multiplier: int, queries: int, *, universe_note: str = "",
                       free_seed: bool = False, people: bool = True, visitor: bool = False,
                       free_web: bool = True, company_pages: bool = False, study_cap: int = 0,
                       reddit_api: bool = False) -> PlanPreview:
    """``14`` §5.2 — the cheapest possible probe, extrapolated honestly. ``universe_note`` is the
    register's own count of matching companies, when there is one: the only number in this
    paragraph that is a fact rather than an extrapolation. ``people`` off: every company that fits is
    delivered as one and nobody is looked for. ``visitor``: the cost is estimated and kept in the
    preview, but the sentence does not say it. The studies of the market (B5) add their themes call and
    what :func:`study_searches` expects them to buy (``free_web``: the run has a free search tier for
    per-company work; ``company_pages``: the LinkedIn company-page lookup is on; ``study_cap``: the run's
    study cap, 0 when paid search is off; ``reddit_api``: the operator's Reddit API answers the Reddit study)."""
    n = goal.n_leads
    site_rate = usable / sampled if sampled else 0.0
    people_rate = people_pages / usable if usable else 0.0
    universe = max(candidates, 1) * max(1, round(n * candidate_multiplier / max(candidates, 1)))
    fit_rate = 0.55  # prior until measured; the run replaces it with its own funnel
    est_fit = universe * site_rate * fit_rate
    if people:
        est_qual = min(n, round(est_fit * people_rate))
        est_co = max(0, round(est_fit * (1 - people_rate)))
    else:
        est_qual, est_co = 0, min(n, round(est_fit))
    fits = min(est_fit, n * 1.5)            # the companies that reach signals — and the LinkedIn lookup
    studies = study_searches(fits, free_web=free_web, company_pages=company_pages, visitor=visitor, cap=study_cap,
                             reddit_api=reddit_api)
    cost = ((1 if free_seed else 4) * _EST["seed_query"] + universe * _EST["assess"]
            + (est_fit * _EST["people"] if people else 0.0)
            + fits * _EST["signals"] + n * _EST["approach"]
            + _EST["study_themes"] + studies * _EST["study_search"])
    if sampled == 0:
        constraint = "the seed search returned nothing to sample — the criteria may be too narrow"
    elif site_rate < 0.5:
        constraint = "finding companies with a usable website"
    elif not people:
        constraint = "neither — companies with a usable website look findable"
    elif people_rate < 0.5:
        constraint = "finding the person, not finding the company"
    else:
        constraint = "neither — both companies and people look findable"
    first = (f"A first pass over the free sources returned {candidates} candidate companies." if free_seed
             else f"A first search angle returned {candidates} candidate companies.")
    if people:
        found = (f"{usable} had a usable website and {people_pages} of those publish a team, management or contact "
                 f"page where a person could be named. Extrapolated to ~{universe} candidates: about {est_qual} leads "
                 f"with a named person and ~{est_co} company-only")
    else:
        found = (f"{usable} had a usable website. Extrapolated to ~{universe} candidates: about {est_co} "
                 f"{'company' if est_co == 1 else 'companies'} that fit")
    narrative = (f"{universe_note}{first} Of the {sampled} I sampled, {found}"
                 + ("" if visitor else f", for roughly €{cost:.2f}")
                 + f". The binding constraint is {constraint}.")
    return PlanPreview(sampled=sampled, usable_site=usable, people_page=people_pages, est_universe=universe,
                       est_qualifying=est_qual, est_company_only=est_co, est_cost_eur=round(cost, 2),
                       est_minutes=round(3 + universe * 0.12, 1), binding_constraint=constraint,
                       narrative=narrative)
