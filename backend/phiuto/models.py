"""Domain data contracts.

These are the objects the engine reasons over and the UI renders. They follow
``identity/12`` §3 and ``identity/14`` §8 where a demo can: field statuses and
lead classes are the locked vocabularies from ``identity/02``, confidence is the
three-dial shape, and every claim carries :class:`Evidence` — provenance is part
of the record, not a log (``03`` constraint 1).

LLM-facing schemas live in :mod:`phiuto.schemas`, never here: model output is
untrusted input and is validated, grounded and converted before it becomes one
of these.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, SerializerFunctionWrapHandler, field_serializer, model_serializer

# moved to phiuto.urls (2026-09-30); the name stays importable from here until 2026-10-13, for the modules another
# session is still editing
from .urls import isolated_site, registrable_domain  # noqa: F401

# ── locked vocabularies (identity/02) ────────────────────────────────────────

FieldStatus = Literal["stated", "inferred", "unknown"]
LeadStatus = Literal["qualifying", "unreachable", "company_only", "disqualified", "undecidable"]
Verdict = Literal["pass", "fail", "undecidable"]
SignalType = Literal[
    "hiring_relevant_role",
    "regulatory_obligation",
    "funding",
    "leadership_change",
    "expansion",
    "product_launch",
    "news_mention",
    "competitor_footprint",
]


@dataclass(frozen=True)
class SignalSpec:
    """Everything the engine knows about one kind of signal, in one place. ``base`` is how much a fresh one is
    worth, ``half_life_days`` how fast that decays, ``public_label`` what a scout says of one whose page or model
    named somebody ("" = no fallback wording: a leadership change IS a person)."""

    base: float
    half_life_days: int
    public_label: str = ""


SIGNALS: dict[SignalType, SignalSpec] = {
    "hiring_relevant_role": SignalSpec(0.9, 45, "Hiring for a matching role"),
    "funding": SignalSpec(0.8, 150, "Funding reported"),
    "leadership_change": SignalSpec(0.75, 120),
    "regulatory_obligation": SignalSpec(0.7, 365, "A regulatory obligation applies"),
    "expansion": SignalSpec(0.7, 120, "Expansion reported"),
    "product_launch": SignalSpec(0.6, 90, "Product launch reported"),
    "competitor_footprint": SignalSpec(0.5, 365, "Uses a competing product"),
    "news_mention": SignalSpec(0.45, 60, "Mentioned in the news"),
}
Relation = Literal["decision_maker", "influencer", "blocker", "sponsor", "other"]
Route = Literal[
    "personal_priority",
    "personal_standard",
    "sequence_candidate",
    "hold_for_signal",
    "skip",
]
SourceKind = Literal[
    "seller_site", "company_site", "press", "job_post", "directory", "search_hit", "register", "other",
    # docs/adr/0011 — the seller's own uploads, and what the playbook's specialists read. A PDF has no
    # local parser, so its quotes are matched in a machine transcript and say so; a seller's edit is
    # "stated" by the seller, not read from anywhere.
    "seller_document", "seller_document_transcript", "market_page", "seller_edit",
    # docs/adr/0013 — a licensed people-data provider's report of a person: provider-reported, never read from a page
    "broker",
]
RejectReason = Literal[
    "failed_hard_criterion",
    "excluded_by_seller",
    "person_not_publicly_identifiable",
    "unresolvable_entity",
    "not_attempted",
    "duplicate",
    # turned away because the workspace remembers the company (docs/adr/0024); never in a public scout
    "already_delivered",
    "already_known",
]
Termination = Literal[
    "goal_satisfied",
    "diminishing_returns",
    "budget_ceiling",
    "wall_clock_ceiling",
    "unattainable_within_constraints",
    "cancelled",
    "error",
]
# Who buys what the seller sells, as the Product Model reads it off the site (ledger Ruling 66(a))
Audience = Literal["b2b", "b2c", "unclear"]
# Why a visitor's scout stopped before it searched (``understand.gate``, Ruling 66(a)): the site shows nothing a
# business buys, or it sells to consumers. A finished scout's reason, not an error — the public view says one sentence
# per code.
GateStop = Literal["nothing_to_sell", "consumer_facing"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def short_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


# ── evidence ─────────────────────────────────────────────────────────────────


class Evidence(BaseModel):
    """One claim's provenance: where, what exactly, when, and whether the quote
    was found verbatim in the page we fetched ourselves."""

    url: str
    quote: str = ""
    grounded: bool = False
    fetched_at: str = Field(default_factory=now_iso)
    source_kind: SourceKind = "other"
    independence_group: str = ""

    def model_post_init(self, _ctx: object) -> None:
        if not self.independence_group and self.url:
            # two customers of one hosting platform are two sources; a company's own page on one is its own
            self.independence_group = isolated_site(self.url)


# ── loop 1: the seller ───────────────────────────────────────────────────────


class ModelField(BaseModel):
    value: str
    status: FieldStatus = "inferred"
    evidence: list[Evidence] = []


class ValueProp(BaseModel):
    claim: str
    proof: str = ""
    status: FieldStatus = "inferred"
    evidence: list[Evidence] = []


class BuyingRole(BaseModel):
    function: str
    relation: Relation = "decision_maker"
    titles: list[str] = []
    status: FieldStatus = "inferred"


class Competitor(BaseModel):
    name: str
    angle: str = ""
    status: FieldStatus = "inferred"


def size_range_problem(lo: int | None, hi: int | None) -> str:
    """Why ``lo`` to ``hi`` employees is no company-size range, as a sentence for the seller; "" when it is one (either
    end may be open). It is refused or left out, never swapped: which end was meant is the seller's to say."""
    if (lo or 0) < 0 or (hi or 0) < 0:
        return "A company cannot have a negative number of employees."
    if lo and hi and lo > hi:
        return f"The smallest size ({lo} employees) is above the largest ({hi})."
    return ""


class Icp(BaseModel):
    sectors: list[str] = []
    size_min: int | None = None
    size_max: int | None = None
    geographies: list[str] = []
    company_types: list[str] = []
    status: FieldStatus = "inferred"
    # the parts ("geographies", "size") the seller stated at a review while the rest stayed as read: ``status`` is one
    # for the whole block, and a size the seller gave must not make the sectors they never touched "stated"
    seller_stated: list[str] = []

    @model_serializer(mode="wrap")
    def _leave_out_nothing_stated(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if not data.get("seller_stated"):
            data.pop("seller_stated", None)
        return data


class ProductModel(BaseModel):
    """``14`` §2.2 — what Phiuto read from the seller's own material. Shown back
    for correction before anything is searched: the reflection step."""

    seller_name: str
    seller_domain: str
    seller_country: str = ""
    language: str = "en"
    offer: ModelField
    category: ModelField
    # "unclear" for a model stored before the field existed: it never stops a scout (``understand.gate``)
    audience: Audience = "unclear"
    value_props: list[ValueProp] = []
    qualifying_attributes: list[ModelField] = []
    disqualifiers: list[ModelField] = []
    # "not for" lines the playbook gives every segment, or the seller wrote into one (``strategy.enrich_model``):
    # each is a gate beside ``disqualifiers``. Empty in a model as it was read.
    playbook_not_for: list[ModelField] = []
    icp: Icp = Icp()
    buying_group: list[BuyingRole] = []
    competitors: list[Competitor] = []
    timing_signals: list[ModelField] = []
    price_band: ModelField | None = None
    named_customers: list[str] = []
    tone: str = ""
    pages_read: list[str] = []
    gaps_flagged: list[str] = []


class Criterion(BaseModel):
    id: str
    text: str
    kind: Literal["hard", "soft"] = "hard"
    test_hint: str = ""
    status: FieldStatus = "inferred"


class GoalSpec(BaseModel):
    """The compiled objective: measurable completion criteria (``01`` principle 1)."""

    statement: str
    n_leads: int = 10
    geographies: list[str] = []
    criteria: list[Criterion] = []
    persona: list[BuyingRole] = []
    exclusions: list[str] = []
    competitors: list[str] = []
    signal_focus: list[str] = []
    capacity_per_week: int = 20
    language: str = "en"
    target_list: list[str] = []
    assumptions: list[str] = []


# ── the plan ─────────────────────────────────────────────────────────────────


class Rung(BaseModel):
    id: str
    title: str
    purpose: str
    capabilities: list[str] = []
    sources: list[str] = []
    est_cost_eur: float = 0.0
    est_minutes: float = 0.0


class PlanPreview(BaseModel):
    sampled: int = 0
    usable_site: int = 0
    people_page: int = 0
    est_universe: int = 0
    est_qualifying: int = 0
    est_company_only: int = 0
    est_cost_eur: float = 0.0
    est_minutes: float = 0.0
    binding_constraint: str = ""
    narrative: str = ""
    # what the estimate was multiplied by, from earlier runs of this store (``Store.estimate_calibration``); 1.0 =
    # none. Kept so the next calibration divides it out and measures the raw estimate, not an already-corrected one
    cost_scale: float = 1.0
    time_scale: float = 1.0
    # set on a reviewed run whose lead count was not changed at the plan pause: its spend can be held against this
    same_count_at_review: bool = False
    # what the cost arithmetic counted on, by the keys of ``plan._EST``; kept by the run's history, never serialised
    _planned: dict[str, float] = PrivateAttr(default_factory=dict)

    @model_serializer(mode="wrap")
    def _leave_out_what_does_not_apply(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if not data.get("same_count_at_review"):
            data.pop("same_count_at_review", None)
        return data


class Plan(BaseModel):
    archetypes: list[str] = []
    sentence: str = ""
    rungs: list[Rung] = []
    wont_attempt: list[str] = []
    personal_data: list[str] = []
    stop_conditions: list[str] = []
    seed_queries: list[str] = []
    preview: PlanPreview | None = None
    # what a run that continues this one needs to know it did (``continuation``): the questions a paid search has
    # answered, and the seller's named targets not looked up yet. Here and not beside the run, so that an erasure
    # reaches them
    asked: list[str] = []
    targets_left: list[str] = []


# ── loop 2: what was found ───────────────────────────────────────────────────


class Company(BaseModel):
    id: str
    name: str
    domain: str
    website: str
    orgnr: str = ""
    country: str = ""
    city: str = ""
    sector: str = ""
    employees: str = ""
    description: str = ""
    origin: Literal["search", "lookalike", "signal_first", "seller_list", "register", "directory"] = "search"
    origin_note: str = ""
    # which source of the search produced it, as the search tells itself: "q:<query>" for a query's own result, "l:<host>"
    # for a list page mined (docs/adr/0019). What lets the search learn which of its queries pay; empty for anything else.
    found_via: str = ""
    # set only when an open register supplied this company (register.enumerate): the source's
    # name, the record's public URL, and the ISO country it is registered in
    register_name: str = ""
    register_url: str = ""
    register_country: str = ""
    # where discovery took this company from, when it was not the model's own search: the source's name, the address of
    # the record or page it was read on, and the licence that asks to be named beside it (ODbL for a map object)
    source_name: str = ""
    source_url: str = ""
    licence: str = ""
    evidence: list[Evidence] = []
    # the company's own page on a platform, as a SEARCH RESULT showed it (its LinkedIn company page, docs/adr/0012):
    # a link for the seller, recorded as a search hit — the page itself is never fetched
    profiles: list[Evidence] = []
    # how likely discovery thought this candidate to fit (``priors``): an ordering hint for the queue, never serialised
    # — it is not part of what the company IS, and no stored result or API answer carries it
    _prior: float = PrivateAttr(default=0.5)
    # its own site was read and judged to be a company's: what the funnel counts, whatever the verdict
    _site_read: bool = PrivateAttr(default=False)


class CriterionResult(BaseModel):
    criterion_id: str
    text: str
    kind: Literal["hard", "soft"]
    verdict: Verdict
    reason: str = ""
    evidence: list[Evidence] = []


class ContactRoute(BaseModel):
    """Observed, never derived (``14`` §3.4): a route the employer published on a page this run already fetched — or,
    when its evidence is ``broker``, a work address a people-data provider reported verified on the company's own domain
    (docs/adr/0013), which no page of ours prints."""

    kind: Literal["email", "phone", "contact_page"]
    value: str
    scope: Literal["personal_work", "generic"] = "generic"
    evidence: Evidence | None = None


class Person(BaseModel):
    id: str
    name: str
    title: str
    function: str = ""
    seniority: Literal["executive", "head", "manager", "individual", "unknown"] = "unknown"
    relation: Relation = "other"
    evidence: list[Evidence] = []
    corroborated: bool = False
    contact_route: ContactRoute | None = None
    # the person's own public profile, as a SEARCH RESULT showed it beside their name and employer — or, for a person a
    # people-data provider reported, as the provider gave it (docs/adr/0013). Never fetched either way. A link for the
    # seller, not a contact route.
    profile_url: str = ""

    @property
    def from_provider(self) -> bool:
        """Whether a people-data provider first reported this person rather than a page of ours naming them: the FIRST
        evidence is where they came from — corroboration is appended after it, and must not change the answer."""
        return bool(self.evidence) and self.evidence[0].source_kind == "broker"


class Signal(BaseModel):
    type: SignalType
    summary: str
    date: str = ""
    age_days: int | None = None
    strength: float = 0.0
    strength_label: Literal["strong", "moderate", "weak"] = "weak"
    verified: bool = False
    evidence: list[Evidence] = []


class CompetitorView(BaseModel):
    competitor: str
    present: bool
    confidence: Literal["high", "moderate", "low"] = "low"
    basis: str = ""
    angle: str = ""
    evidence: list[Evidence] = []


# How a company's own page showed a vendor (``techdetect``), strongest first: it loads a script from the vendor's host,
# its generator tag names it, a script's path carries the vendor's token, it links to the vendor's host.
StackKind = Literal["script_host", "generator", "script_path", "link_host"]


class StackItem(BaseModel):
    """A vendor a company's own page LOADS (competitor spec C2, "What they run"; ``techdetect``): evidence of that page,
    dated by its fetch — never proof of a contract. It never moves a confidence dial and never enters the signal
    vocabulary. ``basis`` is Phiuto's own words from its rules file ("script from hs-scripts.com"), never page text."""

    vendor: str
    category: str
    kind: StackKind
    basis: str = ""
    url: str                    # the page it was seen on
    seen_at: str = ""           # when that page was fetched


class StackSummary(BaseModel):
    """One vendor across a result's leads — the results page's signals-across-companies table (C2, C5): how many of
    the companies the result shows load it."""

    vendor: str
    category: str
    n_companies: int = 0


class Confidence(BaseModel):
    """``14`` §8.2 — three dials, never one blended number. Every value is
    computed from corroboration, source quality and recency; a model never
    produces one (``12`` R5)."""

    company_fit: float = 0.0
    person_identification: float = 0.0
    timing: float = 0.0
    headline: float = 0.0
    limited_by: str = ""
    basis: list[str] = []


class Routing(BaseModel):
    route: Route
    reason: str
    automation_allowed: bool = False


class Approach(BaseModel):
    channel: str = ""
    angle: str = ""
    opener: str = ""
    facts_to_mention: list[str] = []
    avoid: list[str] = []
    success_factors: list[str] = []
    risk_factors: list[str] = []
    automation_allowed: bool = True



def _only_when_carried(data: dict[str, Any]) -> dict[str, Any]:
    """``carried`` is left out unless set, so a result of a run that continues nothing reads as it always did."""
    if not data.get("carried"):
        data.pop("carried", None)
    return data


class Lead(BaseModel):
    id: str
    status: LeadStatus
    company: Company
    person: Person | None = None
    # the company's generic published route (info@, contact page) — a fallback, shown as such;
    # it does NOT make a lead `qualifying`: that needs the person's own published work route (02)
    company_route: ContactRoute | None = None
    buying_group: list[Person] = []
    criteria: list[CriterionResult] = []
    signals: list[Signal] = []
    competitor_view: list[CompetitorView] = []
    # what the company's own pages load (C2); empty on a lead stored before the field existed
    stack: list[StackItem] = []
    # the per-company extras (``extras.FACT_KEYS``: hiring, the site's own facts, DNS, the newsroom, the site's
    # timeline, the corporate group) as the facade made them, JSON-plain; empty on a lead stored before the field
    # existed. NEVER served as it is: ``publicview`` projects it (``extras.public_lead`` / ``public_group``). Not
    # called ``extras``: the public key net drops that name (the run row's ``extras_json``; INTEGRATION-extras §9)
    extra_facts: dict[str, Any] = {}
    why: list[str] = []
    why_not: list[str] = []
    confidence: Confidence = Confidence()
    routing: Routing | None = None
    approach: Approach | None = None
    raise_confidence: list[str] = []
    gaps: list[str] = []
    rank: int = 0
    cost_eur: float = 0.0
    carried: bool = False       # delivered by the stopped run this one continues (continuation.py); nothing spent here

    @model_serializer(mode="wrap")
    def _leave_out_carried(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        return _only_when_carried(handler(self))


class Rejected(BaseModel):
    company_name: str
    domain: str = ""
    reason_code: RejectReason
    reason: str
    stage: str = ""
    evidence: list[Evidence] = []
    carried: bool = False       # turned away by the stopped run this one continues (continuation.py)
    # the hard criterion that turned the company away, where one did; "" otherwise
    criterion_id: str = ""
    # the verdicts of a company whose criteria were judged, so the funnel and the grid can count it; empty for one
    # turned away before that
    criteria: list[CriterionResult] = []

    @model_serializer(mode="wrap")
    def _leave_out_what_was_not_judged(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = _only_when_carried(handler(self))
        for name in ("criterion_id", "criteria"):
            if not data.get(name):
                data.pop(name, None)
        return data


class FunnelStep(BaseModel):
    label: str
    count: int
    note: str = ""


class CriterionStep(FunnelStep):
    """One criterion of the goal over the companies assessed: ``label`` is its text as the goal words it, ``count`` how
    many failed it."""

    criterion_id: str
    kind: Literal["hard", "soft"] = "hard"
    passed: int = 0
    failed: int = 0
    untestable: int = 0


class MarketEstimate(BaseModel):
    """What the open registers counted in the market, beside how many of the companies assessed fit."""

    register_count: int
    countries: list[str] = []
    assessed: int = 0
    matched: int = 0
    summary: str = ""
    caveat: str = ""


class GapReport(BaseModel):
    requested: int
    qualifying: int = 0
    unreachable: int = 0
    company_only: int = 0
    disqualified: int = 0
    undecidable: int = 0
    termination: Termination = "goal_satisfied"
    narrative: str = ""
    next_steps: list[str] = []
    funnel: list[FunnelStep] = []
    source_yield: list[FunnelStep] = []
    cost_note: str = ""     # operator-only (V6): what a counted lead cost this run; the public view never carries it
    skipped_known: int = 0  # remembered companies this run turned away (docs/adr/0024)
    # searches and checks that failed on our side, by seam; left out of the stored report when there were none, so a
    # clean run's report reads as it always did. The public view never carries it
    source_failures: dict[str, int] = {}
    # companies read a second time after a failure that passes, and how many of them then got their verdict; left out
    # when none was. The public view never carries them
    retried: int = 0
    recovered: int = 0
    # per criterion, what the assessed companies came to (``matrix.criteria_funnel``)
    criteria_funnel: list[CriterionStep] = []
    market_estimate: MarketEstimate | None = None
    looked_again: int = 0           # companies read one or two pages further for an undecided hard criterion
    criteria_settled: int = 0       # hard criteria those pages decided
    skipped_rules: int = 0  # companies a rule the seller switched on turned away (docs/adr/0031); left out when none

    @model_serializer(mode="wrap")
    def _leave_out_a_clean_record(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        for name in ("source_failures", "retried", "recovered", "criteria_funnel", "market_estimate", "looked_again",
                     "criteria_settled", "skipped_rules"):
            if not data.get(name):
                data.pop(name, None)
        return data


class CostLine(BaseModel):
    seam: str
    model: str = ""
    calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    est_eur: float = 0.0
    # the service tier the provider reported answering in (Fast/priority bills tokens at 2x, Flex at 0.5x); "" when no
    # answer named one (L1 REVISION 5)
    service_tier: str = ""

    @field_serializer("est_eur")
    def _shown(self, eur: float) -> float:
        """Held unrounded so small charges add up; rounded where it is stored and shown, so the order calls ended in
        leaves no trace in a result."""
        return round(eur, 5)


class CallStat(BaseModel):
    """The operator's record of how one seam's attempts at the provider went: how many, how long they took, how each
    ended. Kept apart from :class:`CostLine`, which exists only where something was (or may have been) billed — a call
    refused before any work (a 429) is an attempt with no cost. Never in a visitor's view (the public projection names
    the fields it carries, and this is not one of them)."""

    seam: str
    model: str = ""
    attempts: int = 0                   # answered, refused, failed — each try; a retry is another attempt
    seconds: float = 0.0                # their wall time at the provider (not the wait for a slot or for the meter)
    slowest_s: float = 0.0
    # attempts by how they ended: ``ok``, ``refused``, ``incomplete:<reason>``, ``unparsed``, ``failed``, ``timeout``,
    # ``connection``, ``rate_limited``, ``server_error``, ``rejected``, ``abandoned`` (a background job left unfinished:
    # :func:`phiuto.llm.answer_outcome`, :func:`phiuto.llm.failure_outcome`)
    outcomes: dict[str, int] = {}


class StudyTheme(BaseModel):
    """What several posts say, in a model's words — grounded: ``posts`` are indexes into the study's ``top``, the only
    list a client receives (progress Ruling 13)."""

    theme: str
    posts: list[int] = []


class StudyItem(BaseModel):
    """One post or page a study read, as a search or an API LISTED it: link text and counts, never an author or a
    body (progress Ruling 9). A search result carries a snippet and no community or score."""

    title: str
    url: str
    subreddit: str = ""
    score: int = 0
    num_comments: int = 0
    created_utc: float = 0.0
    snippet: str = ""


# the studies a result can carry (``RunResult.studies``), each named by the lane it reads (``phiuto.lanes``)
StudyName = Literal["reddit", "linkedin", "hackernews"]


class Study(BaseModel):
    """A study of the seller's market beside the lead search (plan workstream E; progress Ruling 9): what Reddit and
    Hacker News say about the category, the company pages LinkedIn's search results show. ``source`` says how it was
    read: a platform's own API, or search results about it."""

    study: StudyName
    source: Literal["api", "search"]
    n_queries: int = 0
    n_hits: int = 0
    themes: list[StudyTheme] = []
    top: list[StudyItem] = []


class RunResult(BaseModel):
    leads: list[Lead] = []
    rejected: list[Rejected] = []
    gap_report: GapReport | None = None
    costs: list[CostLine] = []
    # per seam: attempts, wall time, how each ended — empty on a result stored before the field existed
    call_stats: list[CallStat] = []
    total_cost_eur: float = 0.0
    elapsed_seconds: float = 0.0
    fetches: int = 0
    cache_hits: int = 0
    renders: int = 0            # pages that needed JavaScript run in Chromium (Scrapling DynamicFetcher)
    blocked: int = 0            # sites that refused an automated client
    stealth_used: int = 0       # …and how many of those the stealth tiers were turned on
    # False: this run collected no names by design (Settings.people off — a public scout, docs/adr/0013), so
    # every fitting company is `company_only` and that is not a finding about the company. The default keeps
    # every result stored before this field existed reading as what it was: a run that looked for people.
    people: bool = True
    # by study name; empty on a result stored before studies existed, and for a study that did not run
    studies: dict[str, Study] = {}
    # each vendor the leads' own pages load, most shared first (C2), counted over the leads this result holds;
    # empty on a result stored before the field existed
    stack_summary: list[StackSummary] = []
    # the market card (``extras.RunExtras.market_with_scout``): official statistics about the seller's market — never
    # a fact about one company; empty on a result stored before the field existed, and when the study did not run
    market: dict[str, Any] = {}
    # the operator's record of a public scout's content check (``moderation``: counts, reasons, exception types; the
    # final snapshot only). A visitor reads how many lines were held back and nothing else (``extras.public_moderation``)
    moderation: dict[str, Any] | None = None
    # a :data:`GateStop` when a visitor's scout stopped at the understanding gate — then it has no lead and no gap
    # report — else "". A plain string, so a result a later version stored with a code of its own still reads here.
    stop_reason: str = ""


class RunOptions(BaseModel):
    """Everything here is optional. The only required input is the website."""

    n_leads: int | None = None
    geographies: list[str] = []
    exclusions: list[str] = []
    competitors: list[str] = []
    # who this seller does NOT sell to, in the seller's own words: each becomes a hard "Is NOT this kind of company"
    # criterion ahead of any the site let the model infer (``understand.compile_goal``)
    disqualifiers: list[str] = []
    persona_titles: list[str] = []
    target_list: list[str] = []
    capacity_per_week: int | None = None
    brief: str = ""
    language: str = ""
    review: bool = False
    thorough: bool = False      # opt-in: OpenAI's long-running agentic search for the universe
    include_seen: bool = False  # search remembered companies again instead of skipping them (ADR-0024)
    budget_eur: float | None = None
    max_minutes: float | None = None
    size_band: str = ""      # the company size the seller chose (``scoutbrief.SIZE_BANDS``); "": as read from the site
