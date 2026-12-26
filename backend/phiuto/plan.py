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

import math
import re
from collections.abc import Mapping

from .models import GoalSpec, Plan, PlanPreview, ProductModel, Rung

# per-unit estimates in EUR; replaced by measured cost in the run's own ledger. The studies' two are unmeasured (B5):
# one fast call over post titles, and one low-effort provider search restricted to one platform
_EST = {"seed_query": 0.06, "assess": 0.006, "people": 0.012, "signals": 0.07, "approach": 0.035,
        "study_themes": 0.003, "study_search": 0.03, "angles": 0.003}
_FIT_PRIOR, _FIT_PRIOR_WEIGHT = 0.55, 4     # the fit share assumed before it is screened, worth this many sampled homes
_FIT_LOW, _FIT_HIGH = 0.3, 0.8              # the band the unscreened prior is allowed in the preview range
_PROVIDER = re.compile(r"\s*\(OpenAI\)")      # how discover.describe_sources and this module name the paid search


# The families of search angle. Each is one way of asking "who are the companies", written once; a wave is a choice of
# families (the old per-wave map, :func:`seed_angles` without ``kinds``, or what ``replan.plan_next`` picks from a
# diagnosis). The wording of every family is exactly what the per-wave templates always said.
ANGLE_KINDS = ("sector", "lookalike", "hiring", "directory", "attribute", "signals", "regional")


def _ctx(goal: GoalSpec, model: ProductModel) -> tuple[str, list[str], str, str, str]:
    geo = " / ".join(goal.geographies)
    sectors = model.icp.sectors or [model.category.value]
    owner = goal.persona[0]
    title = owner.titles[0] if owner.titles else owner.function
    size = ""
    if model.icp.size_min or model.icp.size_max:
        size = f" with roughly {model.icp.size_min or 1}–{model.icp.size_max or 'many'} employees"
    return geo, sectors, title, owner.function, size


def _angles_sector(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo, sectors, _title, _function, size = _ctx(goal, model)
    return [f"Operating companies in {geo} in the sector: {sector}{size}." for sector in sectors[:2]]


def _angles_lookalike(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    """Customers first (a seller's own are the best seed), then the good matches this run has already found."""
    geo = " / ".join(goal.geographies)
    out: list[str] = []
    if model.named_customers:
        out.append(f"Companies in {geo} that closely resemble these existing customers of the seller "
                   f"(same kind of business, similar size): {', '.join(model.named_customers[:6])}. "
                   "Do NOT return those customers themselves.")
    if found:
        out.append(f"Companies in {geo} similar to these good matches already found: {', '.join(found[:6])}. "
                   "Do not return them again.")
    return out


def _angles_hiring(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo, _sectors, title, function, _size = _ctx(goal, model)
    return [f"Companies in {geo} that are right now hiring for, or recently appointed, a '{title}' "
            f"or a similar {function} role — evidence the problem is live."]


def _angles_directory(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo, sectors, _title, _function, _size = _ctx(goal, model)
    return [f"Member lists, award lists, exhibitor lists or industry-association directories of "
            f"{sector} companies in {geo} — return the member companies, not the directory."
            for sector in sectors[2:4] or sectors[:1]]


def _angles_attribute(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo = " / ".join(goal.geographies)
    return [f"Companies in {geo} for which this is clearly true: {attr.value}" for attr in model.qualifying_attributes[:1]]


def _angles_signals(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo = " / ".join(goal.geographies)
    return [f"Companies in {geo} where this recently happened: {signal}" for signal in goal.signal_focus[:2]]


def _angles_regional(goal: GoalSpec, model: ProductModel, found: list[str] | None) -> list[str]:
    geo, sectors, _title, _function, size = _ctx(goal, model)
    return [f"Less well-known, smaller or regional companies in {geo} in: {', '.join(sectors[:4])}{size}."]


_FAMILY = {"sector": _angles_sector, "lookalike": _angles_lookalike, "hiring": _angles_hiring,
           "directory": _angles_directory, "attribute": _angles_attribute, "signals": _angles_signals,
           "regional": _angles_regional}
# what each wave asked before the families were named — the default whenever no diagnosis chooses
_WAVE_FAMILIES = {1: ("sector", "lookalike", "hiring"), 2: ("directory", "lookalike", "attribute"),
                  3: ("signals", "regional")}


def seed_angles(goal: GoalSpec, model: ProductModel, wave: int = 1, found: list[str] | None = None,
                *, kinds: tuple[str, ...] | list[str] = ()) -> list[str]:
    """``search.pattern`` — templated angles from the sector/persona vocabulary. Each
    wave looks somewhere new instead of asking the same question louder (loop
    detection, ``02`` re-planning guardrails).

    ``kinds`` (``replan.plan_next``) names the families to draw from, in that order; empty means the wave's own families,
    which is what this function always did. In wave 1 the lookalike family is the customers only (nothing has been found
    yet) and in later waves the good matches only, as before."""
    asked = tuple(k for k in kinds if k in _FAMILY)
    chosen = asked or _WAVE_FAMILIES.get(wave, _WAVE_FAMILIES[3])
    angles: list[str] = []
    for kind in chosen:
        if kind == "lookalike" and not asked:
            # the legacy waves: wave 1 resembles the customers; later waves the good matches (wave 2 only when found)
            produced = _angles_lookalike(goal, model, None if wave == 1 else found)
            produced = produced[:1] if wave == 1 else produced[-1:] if found else []
        else:
            produced = _FAMILY[kind](goal, model, found)
        angles += produced
    return list(dict.fromkeys(angles))[:4]


def build_plan(goal: GoalSpec, model: ProductModel, candidate_multiplier: int,
               universe_sources: list[str] | None = None, free_first: bool = False,
               profile_lookup: bool = False, *, people: bool = True, visitor: bool = False,
               people_broker: str = "", jev: bool = False, unit_costs: Mapping[str, float] | None = None) -> Plan:
    """``universe_sources`` is what the discovery ladder has configured, cheapest first
    (``free_first`` = at least one of them costs the client nothing); without it the universe
    comes from the provider's web search alone. ``profile_lookup`` adds the one personal-data
    field it collects to the disclosure the seller reads before anything is searched.
    ``people`` off: no person rung and nothing personal collected. ``visitor``: the provider is
    not named and the stops are the scout's limits, not a budget. ``people_broker``: the name of the licensed
    people-data provider this run will ask (docs/adr/0013), "" when there is none — the seller reads it, and what
    it collects, before anything is searched. ``jev``: Jev (docs/adr/0018) reads page text in this run, and says so."""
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

    unit = {**_EST, **(unit_costs or {})}       # what earlier runs showed, where they showed it
    rungs = [
        Rung(id="A", title="Build the company universe",
             purpose=f"~{universe} candidate companies, deduplicated, exclusions applied",
             capabilities=(["register.enumerate", "directory.enumerate"] if free_first else [])
                          + ["search.pattern", "search.provider_grounded", "lookalike.expand", "list.resolve"],
             sources=seed_sources + ["your named customers as lookalike seed"],
             est_cost_eur=round((1 if free_first else 4) * unit["seed_query"], 2), est_minutes=1.0),
        Rung(id="A′", title="Qualify each company",
             purpose="Website acceptance, then each criterion tested against the company's own words",
             capabilities=["web.fetch", "site.map", "doc.extract", "criterion.evaluate"],
             sources=["each company's own website"],
             est_cost_eur=round(universe * unit["assess"], 2), est_minutes=2.0),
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
             est_cost_eur=round(universe * 0.5 * unit["people"], 2), est_minutes=2.5),
        Rung(id="C", title="Signals and competitor view",
             purpose="A dated reason to call now, and where your competitors already are",
             capabilities=["jobs.search", "news.search", "tech.detect", "competitor.footprint", "signal.detect"],
             sources=["careers pages", "news and press", "the company's own markup"],
             est_cost_eur=round(n * 1.5 * unit["signals"], 2), est_minutes=3.0),
        Rung(id="D", title="Verify, score, draft",
             purpose="Corroborate the person from an independent source; compute confidence; draft the approach",
             capabilities=["verify.corroborate", "confidence.compute", "fit.explain", "route.recommend",
                           "angle.draft", "opener.draft"],
             sources=["a second independence group where one exists"],
             est_cost_eur=round(n * unit["approach"], 2), est_minutes=1.5),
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
    """The provider searches the studies are expected to buy (progress Ruling 63): none outside a visitor's scout, which
    alone runs them. There, with no free search tier, the Reddit study's one — none when the operator's Reddit API
    answers the study (``reddit_api``: configured, and the run is not offline; B5 re-review minor, Q1 REVISION 7) — and,
    with ``Settings.linkedin_company_lookup``, one LinkedIn lookup per company that fits; all within the run's study cap
    (``cap``: 0 when paid search is off). With a free tier nothing is expected: a lookup the tier answers with nothing
    buys one too, but how often it will is not knowable here."""
    if free_web or not visitor:
        return 0
    return min(cap, (0 if reddit_api else 1) + (round(fits) if company_pages else 0))


def unpriced_search(keyed: list[str], keyed_eur: float, thorough: bool, people_data: str = "") -> str:
    """The sentences for the paid searching an estimate's figure does not price, "" when there is none: keyed providers
    (``keyed``, their names), asked only for a shortfall nobody can foresee, up to ``keyed_eur``; the people-data
    provider (``people_data``, its name); and the thorough search."""
    said = ""
    if keyed and keyed_eur > 0:
        said += (f"Keyed web search ({', '.join(name.capitalize() for name in keyed)}), asked only where the free "
                 f"sources fall short, is paid by the request: up to €{keyed_eur:.2f} in this run, which may come on "
                 "top of that figure. ")
    if people_data:
        said += (f"The people-data lookup ({people_data.capitalize()}) is paid per answer and may come on top of that "
                 "figure. ")
    if thorough:
        said += "The thorough search you asked for is not priced in that figure. "
    return said


def _wilson(hits: int, n: int, z: float = 1.28) -> tuple[float, float]:
    """The 80 % Wilson interval of a rate seen ``hits`` times in ``n``. The probe samples a handful of companies,
    and a rate read off six is not a point: the preview says the range it can stand behind."""
    if n <= 0:
        return 0.0, 1.0
    p, denom = hits / n, 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _span(low: int, high: int) -> str:
    return f"likely {low}–{high}" if low != high else f"likely {low}"


def _paid_share(cost: float, budget_eur: float | None) -> float:
    """The share of an estimate the money left pays for, 1.0 where it pays for all of it: the run stops at its ceiling,
    so no more than that share of the leads is promised."""
    money = cost if budget_eur is None else max(0.0, budget_eur)
    return 1.0 if cost <= money else money / cost


def preview_from_probe(goal: GoalSpec, candidates: int, sampled: int, usable: int, people_pages: int,
                       candidate_multiplier: int, queries: int, *, universe_note: str = "",
                       free_seed: bool = False, people: bool = True, visitor: bool = False,
                       free_web: bool = True, company_pages: bool = False, study_cap: int = 0,
                       reddit_api: bool = False, fit_hits: int = 0, fit_screened: int = 0,
                       cost_scale: float = 1.0, time_scale: float = 1.0,
                       unit_costs: Mapping[str, float] | None = None, history_runs: int = 0,
                       basis: str = "", note: str = "", max_waves: int = 3,
                       budget_eur: float | None = None) -> PlanPreview:
    """``14`` §5.2 — the cheapest possible probe, extrapolated honestly. ``universe_note`` is the
    register's own count of matching companies, when there is one: the only number in this
    paragraph that is a fact rather than an extrapolation. ``people`` off: every company that fits is
    delivered as one and nobody is looked for. ``visitor``: the cost is estimated and kept in the
    preview, but the sentence does not say it; and only there do the studies of the market (B5) run, adding
    their themes call and what :func:`study_searches` expects them to buy (``free_web``: the run has a free search
    tier for per-company work; ``company_pages``: the LinkedIn company-page lookup is on; ``study_cap``: the run's
    study cap, 0 when paid search is off; ``reddit_api``: the operator's Reddit API answers the Reddit study).
    ``unit_costs``: EUR per unit as earlier runs showed it (``history.unit_costs``, from ``history_runs`` runs),
    in place of :data:`_EST`; ``basis``: what the sentence says the cost rests on; ``note``: what it says the figure
    leaves out (:func:`unpriced_search`); ``budget_eur``: the money left under the run's ceiling — where it does not pay
    for the whole estimate, only its share of the leads is promised and the sentence says so. The figure itself stays
    what reading everything would cost."""
    unit = {**_EST, **(unit_costs or {})}
    n = goal.n_leads
    site_rate = usable / sampled if sampled else 0.0
    people_rate = people_pages / usable if usable else 0.0
    # what the run will read: a wave's worth at least, more where more was already found, and no more than its search
    # waves read. A step rounded to whole multiples of the found count fell as one more candidate turned up
    wave = max(1, n * candidate_multiplier)
    universe = min(max(candidates, wave), wave * max(1, max_waves))
    # the share that fits: the prior until the probe screened some of its own pages (``fit_screened`` homes read for
    # geography and sector, free — ``qualify.screen_fit``), then the prior shrunk toward what the screen saw; the run
    # replaces both with its own funnel
    fit_rate = ((fit_hits + _FIT_PRIOR * _FIT_PRIOR_WEIGHT) / (fit_screened + _FIT_PRIOR_WEIGHT)
                if fit_screened else _FIT_PRIOR)
    fit_lo, fit_hi = _wilson(fit_hits, fit_screened) if fit_screened else (_FIT_LOW, _FIT_HIGH)
    est_fit = universe * site_rate * fit_rate

    def estimate(rate: float, fit: float, found: float) -> tuple[int, int]:
        fits_here = universe * rate * fit
        if people:
            return min(n, round(fits_here * found)), min(n, max(0, round(fits_here * (1 - found))))
        return 0, min(n, round(fits_here))

    est_qual, est_co = estimate(site_rate, fit_rate, people_rate)
    # the range is the sample's (an 80 % interval on each rate read off a handful) and the fit prior's: fit is not
    # measured here, so it is allowed to be well off the 0.55 it is assumed to be
    site_lo, site_hi = _wilson(usable, sampled)
    found_lo, found_hi = _wilson(people_pages, usable)
    corners = [estimate(r, f, g) for r in (site_lo, site_hi) for f in (fit_lo, fit_hi) for g in (found_lo, found_hi)]
    qual_lo, qual_hi = min(c[0] for c in corners), max(c[0] for c in corners)
    co_lo, co_hi = min(c[1] for c in corners), max(c[1] for c in corners)
    fits = min(est_fit, n * 1.5)            # the companies that reach signals — and the LinkedIn lookup
    studies = study_searches(fits, free_web=free_web, company_pages=company_pages, visitor=visitor, cap=study_cap,
                             reddit_api=reddit_api)
    themes = 1 if visitor else 0
    seeds = 1 if free_seed else 4
    cost = (seeds * unit["seed_query"] + universe * unit["assess"]
            + (est_fit * unit["people"] if people else 0.0)
            + fits * unit["signals"] + n * unit["approach"]
            + themes * unit["study_themes"] + studies * unit["study_search"])
    raw_minutes = 3 + universe * 0.12
    cost *= cost_scale              # what earlier runs of this store showed the constants above to be off by
    share = _paid_share(cost, budget_eur)
    est_qual, est_co, qual_lo, qual_hi, co_lo, co_hi = (
        int(count * share) for count in (est_qual, est_co, qual_lo, qual_hi, co_lo, co_hi))
    ceiling = "this scout's limit" if visitor else "the run's budget ceiling"
    if share < 1:
        constraint = ceiling
    elif sampled == 0:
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
    over = (f"Extrapolated to ~{universe} candidates" if universe >= candidates
            else f"Over the ~{universe} of them the run can read")
    if people:
        found = (f"{usable} had a usable website and {people_pages} of those publish a team, management or contact "
                 f"page where a person could be named. {over}: about {est_qual} leads "
                 f"with a named person ({_span(qual_lo, qual_hi)}) and ~{est_co} company-only ({_span(co_lo, co_hi)})")
    else:
        found = (f"{usable} had a usable website. {over}: about {est_co} "
                 f"{'company' if est_co == 1 else 'companies'} that fit ({_span(co_lo, co_hi)})")
    money = "" if visitor else f"roughly €{cost:.2f}{basis}"
    if share < 1:
        reach = f". That is as far as {ceiling} reaches" + (f": all of it would come to {money}" if money else "")
    else:
        reach = f", for {money}" if money else ""
    narrative = (f"{universe_note}{first} Of the {sampled} I sampled, {found}{reach}. "
                 f"{note}The binding constraint is {constraint}.")
    preview = PlanPreview(sampled=sampled, usable_site=usable, people_page=people_pages, est_universe=universe,
                          est_qualifying=est_qual, est_company_only=est_co, est_cost_eur=round(cost, 2),
                          est_minutes=round(raw_minutes * time_scale, 1), binding_constraint=constraint,
                          narrative=narrative, cost_scale=cost_scale, time_scale=time_scale,
                          history_runs=history_runs)
    preview._planned = {"seed_query": seeds, "assess": universe, "people": est_fit if people else 0.0,
                        "signals": fits, "approach": n, "study_themes": themes, "study_search": studies}
    return preview


def preview_of_remainder(goal: GoalSpec, *, carried: int, held: int, undrafted: int, candidate_multiplier: int,
                         free_seed: bool = False, people: bool = True, cost_scale: float = 1.0,
                         time_scale: float = 1.0, unit_costs: Mapping[str, float] | None = None,
                         history_runs: int = 0, basis: str = "", note: str = "",
                         budget_eur: float | None = None) -> PlanPreview:
    """The estimate of a run that continues a stopped one. Nothing is searched or sampled for it, so nothing is
    extrapolated from a probe: it prices the leads still wanted (``candidate_multiplier`` companies read for each, the
    ``held`` ones first) and the approaches that ``undrafted`` carried leads still lack. No study is bought again.
    ``budget_eur`` as in :func:`preview_from_probe`."""
    unit = {**_EST, **(unit_costs or {})}
    n = goal.n_leads
    left = max(0, n - carried)
    read = left * max(1, candidate_multiplier)
    fit = read * _FIT_PRIOR
    seeds = (1 if free_seed else 4) if read > held else 0
    cost = cost_scale * (seeds * unit["seed_query"] + read * unit["assess"] + (fit * unit["people"] if people else 0.0)
                         + min(fit, left * 1.5) * unit["signals"] + (left + undrafted) * unit["approach"])
    if not left:
        said = (f"The stopped run's {carried} {'lead meets' if carried == 1 else 'leads meet'} the {n} asked for, so "
                "nothing is left to search for or read.")
    else:
        said = (f"{carried} of the {n} {'lead' if n == 1 else 'leads'} asked for {'is' if carried == 1 else 'are'} "
                f"carried over from the stopped run, and {left} {'is' if left == 1 else 'are'} still wanted. ")
        if held:
            said += (f"{held} {'company' if held == 1 else 'companies'} it found and had not read "
                     f"{'is' if held == 1 else 'are'} held and read first"
                     + (", and more are searched for if those are not enough." if read > held else "."))
        else:
            said += "No company it found is waiting to be read, so more are searched for."
        said += f" No search was made for this estimate, which allows for reading about {read} companies."
    if undrafted:
        said += (f" It includes approaches for {undrafted} carried "
                 f"{'lead that has' if undrafted == 1 else 'leads that have'} none.")
    note = note if left else ""             # the goal met by what is carried: nothing will be searched for
    share = _paid_share(cost, budget_eur)
    reached = int(left * share)
    money = f"What is left comes to roughly €{cost:.2f}{basis}."
    if share < 1:
        money += (f" The run's budget ceiling does not reach that far: expect about {reached} of the {left} "
                  f"{'lead' if left == 1 else 'leads'} still wanted.")
    return PlanPreview(est_universe=read, est_qualifying=reached if people else 0,
                       est_company_only=0 if people else reached, est_cost_eur=round(cost, 2),
                       est_minutes=round((3 + read * 0.12) * time_scale, 1) if read else 0.0,
                       binding_constraint="the run's budget ceiling" if share < 1 else "",
                       narrative=f"{said} {money} {note}".rstrip(),
                       cost_scale=cost_scale, time_scale=time_scale, history_runs=history_runs)
