"""LLM-facing schemas — one per declared seam (``identity/12`` R5).

Deliberately separate from :mod:`phiuto.models`. What a model returns is untrusted
input: it is validated against these shapes, its quotes are grounded against text
we fetched ourselves, and only then is it converted into a domain object.

Written for OpenAI's strict structured-output mode: every field is required, there
are no defaults, and "absent" is an empty string or list rather than ``null``.
Descriptions are part of the prompt — they are where each seam's rules are stated.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .models import Audience, SignalType

Status = Literal["stated", "inferred", "unknown"]


# ── seam 1 · product.model ───────────────────────────────────────────────────


class FieldOut(BaseModel):
    value: str
    status: Status = Field(description="stated = the site says it; inferred = you concluded it; unknown = cannot tell")
    quote: str = Field(description="Verbatim sentence from the site supporting it, or '' if inferred/unknown")
    source_url: str = Field(description="URL of the page the quote is from, or ''")


class ValuePropOut(BaseModel):
    claim: str
    proof: str = Field(description="The proof point behind it: a customer name, a number, a case study. '' if none")
    status: Status
    quote: str
    source_url: str


class BuyingRoleOut(BaseModel):
    function: str = Field(description="The business function, e.g. 'Sustainability', 'Finance', 'IT operations'")
    relation: Literal["decision_maker", "influencer", "blocker", "sponsor"]
    titles: list[str] = Field(description="6-12 real job titles for this function, in the target market's language AND English")
    status: Status


class CompetitorOut(BaseModel):
    name: str
    angle: str = Field(description="How the seller wins against them, if the site says or implies it; else ''")
    status: Status


class ProductModelOut(BaseModel):
    seller_name: str
    seller_country: str = Field(description="Country the seller operates from, English name, or ''")
    language: str = Field(description="ISO 639-1 code of the language the seller's site is written in")
    offer: FieldOut = Field(description="What the product does, in ONE sentence, in the seller's own words")
    category: FieldOut = Field(description="The product category a buyer would recognise")
    audience: Audience = Field(description="Who buys it, as the site shows it — never assume businesses do. b2b = "
                                           "businesses, public bodies or other organisations buy it (also when "
                                           "consumers can too); b2c = only consumers or households buy it; unclear = "
                                           "the site does not show who buys")
    value_props: list[ValuePropOut]
    qualifying_attributes: list[FieldOut] = Field(description="What must be true of a company for the product to be relevant AT ALL. Observable, testable facts.")
    disqualifiers: list[FieldOut] = Field(description="The negative ICP: kinds of company this is NOT for")
    icp_sectors: list[str] = Field(description="Target industries/sectors")
    icp_size_min: int = Field(description="Minimum employees of a target company; 0 if unknown")
    icp_size_max: int = Field(description="Maximum employees of a target company; 0 if unknown")
    icp_geographies: list[str] = Field(description="Countries/regions the seller targets, English names. Empty if the site does not say")
    icp_company_types: list[str]
    icp_status: Status
    buying_group: list[BuyingRoleOut] = Field(description="Ordered: the person most likely to own the problem FIRST")
    competitors: list[CompetitorOut]
    timing_signals: list[FieldOut] = Field(description="Observable public events that make NOW the right time for a target to buy")
    price_band: FieldOut
    named_customers: list[str] = Field(description="Customer company names that appear on the site (logos, case studies, testimonials)")
    tone: str = Field(description="How the seller writes, in one line, plus anything they would never say")
    gaps_flagged: list[str] = Field(description="What you could NOT determine and the seller should confirm")


# ── seam 2 · seed search ─────────────────────────────────────────────────────


class CandidateOut(BaseModel):
    name: str = Field(description="The company's name")
    website: str = Field(description="The company's OWN website root URL — not a directory, news or social page")
    why_candidate: str = Field(description="One line: which part of the brief it appears to match")
    source_url: str = Field(description="The page where you found it")


class CandidatesOut(BaseModel):
    candidates: list[CandidateOut]


# ── seam 2b · plan.discovery — what the FREE tiers need to be asked ──────────
# One cheap call per run. Nothing here is believed: every industry class is counted against the
# register before it is used, and every query's results are fetched and grounded like any other.


class IndustryClassOut(BaseModel):
    code: str = Field(description="A NACE class as four digits with a dot, e.g. '25.62'. Never a division or a section.")
    label: str = Field(description="The class's official English title")


class SearchQueryOut(BaseModel):
    query: str = Field(description="A short keyword query as typed into a search engine, in the target market's "
                                   "business language. No quotes, no operators, no full sentences.")
    kind: Literal["companies", "list"] = Field(
        description="companies = the results should be company websites; list = the results should be member "
                    "lists, exhibitor lists, award lists or association directories that LINK to companies")


class FollowupOut(BaseModel):
    queries: list[SearchQueryOut] = Field(
        description="2-3 NEW queries that would find more companies like the ones given — what they have in common, not "
                    "a repeat of any query already asked. Same rules as before: short, in the market's business language, "
                    "no quotes, no operators; at least one of kind 'list' when the companies look like members of something.")


class LocalTermsOut(BaseModel):
    language: str = Field(description="ISO 639-1 code, e.g. 'sv', 'no', 'fi', 'de'")
    terms: list[str] = Field(description="1-2 short nouns: what firms of the target trade call their trade in this "
                                         "language, e.g. 'verkstadsindustri', 'Maschinenbau'")


class DiscoveryPlanOut(BaseModel):
    industry_classes: list[IndustryClassOut] = Field(
        description="At most 8 NACE classes for the TARGET companies' own main activity — who the seller sells "
                    "TO, never the seller's own industry. European registers moved from NACE Rev. 2 to Rev. 2.1 "
                    "in 2025 and several classes were renumbered: where a class differs between the two, give "
                    "BOTH codes as separate entries. Fewer and right beats more and doubtful.")
    industry_terms: list[str] = Field(description="1-4 plain English industry names, e.g. 'software industry', 'plastics industry'")
    language: str = Field(description="ISO 639-1 code of the target market's main business language, e.g. 'sv', 'no', 'de', 'en'")
    queries: list[SearchQueryOut] = Field(description="6-9 queries, at least 3 of kind 'list'. Each must look somewhere different.")
    local_terms: list[LocalTermsOut] = Field(default_factory=list, description="One entry per business language of the "
                                                                              "target countries")


# ── seam 3 · company.assess ──────────────────────────────────────────────────


class CriterionVerdictOut(BaseModel):
    criterion_id: str
    verdict: Literal["pass", "fail", "undecidable"] = Field(description="undecidable when the pages do not say. Never guess.")
    reason: str = Field(description="One plain sentence")
    quote: str = Field(description="VERBATIM text copied from the pages that supports the verdict; '' if undecidable")
    source_url: str


class CompanyAssessmentOut(BaseModel):
    is_operating_company: bool = Field(description="False for directories, news sites, marketplaces, agencies' listicles, parked domains")
    name: str = Field(description="Company name exactly as the site writes it")
    description: str = Field(description="What they do, in one sentence, in THEIR words")
    description_quote: str = Field(description="Verbatim sentence from the site behind the description")
    sector: str
    country: str = Field(description="HQ country, English name, or ''")
    city: str
    employees: str = Field(description="Headcount or band ONLY if the pages state it, else ''")
    employees_quote: str
    verdicts: list[CriterionVerdictOut] = Field(description="One entry per criterion id given, no more, no fewer")


# ── seam 4 · page.find_people ────────────────────────────────────────────────


class PersonOut(BaseModel):
    name: str = Field(description="Full name EXACTLY as written on the page")
    title: str = Field(description="Job title EXACTLY as written on the page")
    function: str = Field(description="Which of the listed target functions this title belongs to, or 'other'")
    seniority: Literal["executive", "head", "manager", "individual", "unknown"]
    work_email: str = Field(description="Only if the page itself prints this person's work email; else ''. NEVER construct or guess one.")
    source_url: str


class PeopleOut(BaseModel):
    people: list[PersonOut]


# ── seam 5 · signals ─────────────────────────────────────────────────────────


class SignalOut(BaseModel):
    type: SignalType
    summary: str = Field(description="One factual line. No speculation.")
    date: str = Field(description="ISO date (YYYY-MM-DD) the event happened or was published; '' if undated")
    url: str = Field(description="The exact page that shows it")
    quote: str = Field(description="Verbatim text from that page supporting the signal")
    competitor: str = Field(description="For competitor_footprint: which named competitor; else ''")


class SignalsOut(BaseModel):
    signals: list[SignalOut]


class PersonMentionOut(BaseModel):
    name: str
    title: str
    url: str = Field(description="Page that names this person in this role at this company")
    quote: str = Field(description="Verbatim text from that page naming the person and role")
    date: str = Field(description="ISO date of the page if known, else ''")


class PersonMentionsOut(BaseModel):
    mentions: list[PersonMentionOut]


class ResearchOut(BaseModel):
    """One search call per company: timing signals and, where one exists, an
    independent page corroborating who holds the role."""

    signals: list[SignalOut] = Field(description="At most 5, most recent first. Empty if nothing real was found.")
    person_mentions: list[PersonMentionOut] = Field(description="Pages OUTSIDE the company's own site naming the given person in their role. Empty if none.")


class QuoteCheckOut(BaseModel):
    supported: bool = Field(description="True only if the page text explicitly supports the claim")
    quote: str = Field(description="The VERBATIM sentence from the page text that supports it; '' if not supported")
    date: str = Field(description="ISO date found on the page for this item, else ''")


# ── seam 6 · approach.draft ──────────────────────────────────────────────────


class ApproachOut(BaseModel):
    channel: str = Field(description="The best first channel for THIS lead and why, in one line")
    angle: str = Field(description="The single angle to lead with, tied to a specific fact id")
    opener: str = Field(description="A 2-4 sentence fact-based opening message in the seller's tone. The seller will rewrite it. No hype, no flattery, no invented facts.")
    fact_ids_used: list[str] = Field(description="Ids of the facts the opener and angle rely on. ONLY ids from the FACTS list.")
    facts_to_mention: list[str] = Field(description="2-3 facts worth raising, each traceable to a fact id")
    avoid: list[str] = Field(description="What NOT to say or assume with this lead, and why")
    success_factors: list[str] = Field(description="Why this lead could convert — each grounded in a fact id")
    risk_factors: list[str] = Field(description="Why it might not — missing evidence, weak timing, a competitor, wrong person. Never empty.")


# ── seam 7 · replan.angles ───────────────────────────────────────────────────


class ProposedAnglesOut(BaseModel):
    angles: list[str] = Field(description="Up to 4 new search angles, each one sentence describing a KIND of company to find")
