"""Request bodies, the one check of a website a client typed (architecture plan §5 rule 1: ``server._website``
moved here as :func:`website_or_400`, which ``server.py`` re-imports under its old name), the one check of the
places a public scout's visitor names (:func:`market_or_400`), and the small JSON objects the booking routes read, each
under a cap of its own (:func:`json_object`)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date
from functools import lru_cache
from typing import Any, Literal, get_args
from urllib.parse import urlparse

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from .. import booking, documents, geo, namesafe, redact, untrusted
from ..gateway import GatewayRefused, check_url_shape, normalise_url
from ..control import storable
from ..models import ProductModel, RunOptions, registrable_domain
from ..outcomes import REASONS
from ..policy import recruiting_refusal
from ..scoutbrief import MAX_EXCLUDE, CompanyInputs, LeadCount, NotFor, SizeBand, exclude_domain
from ..urls import ascii_host
from .errors import Problem
from .responses import JSONResponse

NOT_A_WEBSITE = "That does not look like a website address."
# What a SIGNED-IN client is told when the gateway's shape policy refuses the address they typed: fixed sentences, never the
# address back. A public scout's visitor is still told only NOT_A_WEBSITE — the one answer for every cause — so the form is
# no oracle for which names the service treats as internal.
_SHAPE_SENTENCES = (
    ("deny-listed host", "That address is a social or professional network. Phiuto reads a company's own website and never "
                         "a profile page — enter the company's own address."),
    ("IP-literal host", "Enter the website's name (like yourcompany.com), not an IP address."),
    ("internal hostname", "That is an internal address. Phiuto reads public websites only."),
    ("port not allowed", "Phiuto reads the standard web ports only — enter the address without a port."),
    ("credentials in URL", "Remove the user name and password from the address."),
)
MAX_WEBSITE_CHARS = 2000
# the market field (C1): fixed sentences that never repeat what was typed — no reflection of a visitor's text
MARKET_TOO_MANY = "Give at most five countries or regions."
MARKET_UNKNOWN = ("One of the places is not a country or region we know. Try names like Sweden, Norway, Nordics or "
                  "DACH.")
MAX_MARKET_CHARS = 200
# Sites a public scout never reads, whatever the gateway's own list says today: common.md's standing rule is that
# no LinkedIn or Reddit page is ever fetched. gateway.DENY_HOSTS holds LinkedIn and the other social networks, not
# Reddit — so the website field refuses it here, before anything exists.
_NEVER_SCOUTED = frozenset({"reddit.com", "redd.it"})
PUBLIC_SIGNAL_TYPES = Literal[
    "hiring_relevant_role", "regulatory_obligation", "funding", "leadership_change",
    "expansion", "product_launch", "news_mention", "competitor_footprint",
]
MAX_PUBLIC_BRIEF_CHARS = 500
MAX_PUBLIC_PERSONAS = 5
MAX_PUBLIC_SIGNALS = 5
PUBLIC_BRIEF_TOO_LONG = "Keep each brief field under 500 characters."
PUBLIC_BRIEF_TOO_MANY = "Give at most five personas and five signals."
MAX_PUBLIC_PERSONA_CHARS = 80
PUBLIC_BRIEF_NOT_ROLES = ("Describe what you sell and the roles you sell to. Leave out names, contact details, links "
                          "and instructions.")
PUBLIC_EXCLUDE_TOO_MANY = f"Leave out at most {MAX_EXCLUDE} websites."
PUBLIC_EXCLUDE_INVALID = "Give each company to leave out as its website's domain, like company.com."


class PublicStartBody(BaseModel):
    """The bounded public Scout brief, preserving website-only compatibility."""

    website: str
    market: str | None = None
    offer: str | None = None
    personas: list[str] = Field(default_factory=list)
    signals: list[PUBLIC_SIGNAL_TYPES] = Field(default_factory=list)
    # the company-shaped part: each closed or shape-checked (``scoutbrief``), none a free line
    exclude: list[str] = Field(default_factory=list)
    not_for: list[NotFor] = Field(default_factory=list)
    size_band: SizeBand | None = None
    n_leads: LeadCount | None = None
    # "scout again": the share token of the caller's earlier scout, honoured only beside that scout's delete token
    based_on: str | None = Field(default=None, max_length=64)


class PublicFeedbackBody(BaseModel):
    """The owner's mark on one company of their scout: closed words only, and "clear" takes it back."""

    mark: Literal["good_fit", "bad_fit", "clear"]
    reason: Literal[REASONS["bad_fit"]] | None = None      # type: ignore[valid-type]  # the one list, expanded


def company_inputs_or_400(body: PublicStartBody) -> CompanyInputs:
    """The company-shaped part of the brief. The codes are checked by the body's own types, the domains here; a
    refusal never repeats what was typed."""
    if len(body.exclude) > MAX_EXCLUDE:
        raise Problem(400, PUBLIC_EXCLUDE_TOO_MANY, code="exclude_too_many")
    domains = [exclude_domain(value) for value in body.exclude]
    if not all(domains):
        raise Problem(400, PUBLIC_EXCLUDE_INVALID, code="exclude_invalid")
    return CompanyInputs(exclude=tuple(dict.fromkeys(domains)), not_for=tuple(dict.fromkeys(body.not_for)),
                         size_band=body.size_band or "", n_leads=body.n_leads)


def acceptable_use_or_400(*texts: str, offers: Iterable[str] = ()) -> None:
    """The acceptable-use rule (``policy.py``) on what a client typed: a brief and personas as ``texts``, what they say
    they sell as ``offers``. Every route a brief comes in by asks here, so each refuses with the same sentence and
    code."""
    if refusal := recruiting_refusal(*texts, offers=offers):
        raise Problem(400, refusal, code="acceptable_use")


def public_brief_or_400(body: PublicStartBody) -> tuple[str, list[str], list[str]]:
    """Normalize the visitor brief without reflecting invalid input."""
    offer = " ".join((body.offer or "").split())
    personas = [" ".join(value.split()) for value in body.personas if " ".join(value.split())]
    if len(offer) > MAX_PUBLIC_BRIEF_CHARS or any(len(value) > MAX_PUBLIC_BRIEF_CHARS for value in personas):
        raise Problem(400, PUBLIC_BRIEF_TOO_LONG, code="brief_too_long")
    if len(personas) > MAX_PUBLIC_PERSONAS or len(body.signals) > MAX_PUBLIC_SIGNALS:
        raise Problem(400, PUBLIC_BRIEF_TOO_MANY, code="brief_too_many")
    # a stranger's free text reaches a prompt and the search lanes: the product shows roles, never people, and the
    # visitor's own words are held to the same line (security plan RT-01). The sentence never repeats what was typed.
    # a name in the offer is refused like one in a persona: blanking it would start (and charge) a scout with no offer and say nothing
    if offer and (namesafe.has_contact(offer) or "://" in offer or namesafe.has_name(offer)
                  or namesafe.unfit_for_a_brief(offer) or untrusted.instructs(offer)):
        raise Problem(400, PUBLIC_BRIEF_NOT_ROLES, code="brief_not_roles")
    for value in personas:
        if (len(value) > MAX_PUBLIC_PERSONA_CHARS or namesafe.has_contact(value) or "://" in value
                or namesafe.has_name(value) or namesafe.unfit_for_a_brief(value, role=True)
                or untrusted.instructs(value)):
            raise Problem(400, PUBLIC_BRIEF_NOT_ROLES, code="brief_not_roles")
    acceptable_use_or_400(*personas, offers=[offer])
    if offer:
        offer = namesafe.safe_text(offer)
    return (f"Offer: {offer}" if offer else ""), list(dict.fromkeys(personas)), list(dict.fromkeys(body.signals))


def public_brief_readback(body: PublicStartBody, market: list[str], *, most_leads: int) -> dict[str, Any]:
    """What the service understood. ``most_leads``: the operator's own count, above which no visitor's choice goes."""
    brief, personas, signals = public_brief_or_400(body)
    company = company_inputs_or_400(body)
    offer = brief.removeprefix("Offer: ")
    narrowing = {"exclude": list(company.exclude), "not_for": list(company.not_for), "size_band": company.size_band,
                 "n_leads": None if company.n_leads is None else min(company.n_leads, most_leads)}
    return {
        "version": 1,
        "offer": {"value": offer, "status": "stated" if offer else "unknown"},
        "market": {"value": ", ".join(market), "status": "stated" if market else "unknown"},
        "personas": [{"value": value, "status": "stated"} for value in personas],
        "signals": [{"value": value, "status": "stated"} for value in signals],
        "unknowns": [label for label, present in (("offer", bool(offer)), ("market", bool(market)),
                                                       ("personas", bool(personas)), ("signals", bool(signals))) if not present],
        "plan_summary": "Scout will read the public evidence behind the selected brief and show gaps where it cannot verify a fit.",
        **{name: value for name, value in narrowing.items() if value},      # only what the visitor chose
    }


def website_or_400(raw: str, *, public: bool = False) -> str:
    """The website a client typed, normalised, or a 400 ``bad_website`` in words. ``public`` — an anonymous visitor's
    scout, the one place a stranger chooses what Phiuto fetches — also runs the gateway's shape policy
    (``gateway.check_url_shape``: scheme, port, credentials, IP literals, internal names, the deny-list) and refuses
    the sites a scout never reads, so a private address or a social network is refused at the form and before any
    rate-limit token is charged (HANDOFF §3.3 (4)). A signed-in client's address meets the same shape policy and is told
    which rule it broke, in a fixed sentence (``_SHAPE_SENTENCES``); a public visitor is told only one thing."""
    if public and len(raw) > MAX_WEBSITE_CHARS:
        raise Problem(400, NOT_A_WEBSITE, code="bad_website")
    try:
        website = normalise_url(raw)
        parsed = urlparse(website)
        host = parsed.hostname or ""
    except ValueError:
        raise Problem(400, NOT_A_WEBSITE, code="bad_website") from None
    if parsed.scheme not in {"http", "https"} or "." not in host or len(website) > MAX_WEBSITE_CHARS:
        raise Problem(400, NOT_A_WEBSITE, code="bad_website")
    if public:
        try:
            check_url_shape(website)
        except (GatewayRefused, ValueError):
            raise Problem(400, NOT_A_WEBSITE, code="bad_website") from None
        if registrable_domain(ascii_host(host)) in _NEVER_SCOUTED:      # as the resolver reads it: "reddit。com" is reddit.com
            raise Problem(400, NOT_A_WEBSITE, code="bad_website")
    else:
        # a client who is signed in gets the same policy, and the reason in words: a private address or a LinkedIn page used
        # to take a run slot and fail at the first fetch
        try:
            check_url_shape(website)
        except GatewayRefused as exc:
            sentence = next((said for needle, said in _SHAPE_SENTENCES if str(exc).startswith(needle)), NOT_A_WEBSITE)
            raise Problem(400, sentence, code="bad_website") from None
        except ValueError:
            raise Problem(400, NOT_A_WEBSITE, code="bad_website") from None
    return website


def market_or_400(raw: str | None) -> list[str]:
    """The places a visitor named, as ``geo.MARKETS``'s canonical names — deduplicated, in the visitor's order — or a
    400 in words (competitor spec §Build C1, ledger Ruling 46). ``raw`` is split on commas and each entry trimmed;
    empty entries are not places. More than ``geo.MAX_MARKETS`` entries — counted before duplicates merge — is
    ``market_too_many``; any entry that is not a row of the allowlist refuses the whole field, ``market_unknown``.
    Neither sentence repeats what was typed, and only the canonical names go on: the visitor's text never reaches a
    prompt. Nothing, blank or only commas is ``[]`` — the scout of before.

    Longer than ``MAX_MARKET_CHARS`` is never split or looked up (as the website's pre-check): five of the longest
    places fit in well under it, so its commas alone say which of the two sentences applies."""
    if raw is None:
        return []
    if len(raw) > MAX_MARKET_CHARS:
        too_many = raw.count(",") >= geo.MAX_MARKETS
        raise Problem(400, MARKET_TOO_MANY if too_many else MARKET_UNKNOWN,
                      code="market_too_many" if too_many else "market_unknown")
    places = [entry for entry in (part.strip() for part in raw.split(",")) if entry]
    if len(places) > geo.MAX_MARKETS:
        raise Problem(400, MARKET_TOO_MANY, code="market_too_many")
    canonical: list[str] = []
    for place in places:
        name = geo.canonical_market(place)
        if name is None:
            raise Problem(400, MARKET_UNKNOWN, code="market_unknown")
        canonical.append(name)
    return list(dict.fromkeys(canonical))


async def json_object(request: Request, *, max_bytes: int) -> dict[str, Any]:
    """The body of a booking route (K1) as a JSON object, or the refusal: 413 ``body_too_large`` past ``max_bytes`` —
    by its declared length before anything is read, else at the first chunk that crosses it, nothing after it read
    (K1g LOW c; audit L4-09: a chunked body was buffered whole — up to Guards' 1 MB — before this cap looked at it) —
    and 400 ``bad_body`` for anything that is not one JSON object. Both in the booking vocabulary's sentences
    (``booking.REFUSALS``, in PUBLIC_VOCAB), the first Guards' own words for the same code (K1f: one sentence a code);
    nothing of the body repeated. Read here, not by a pydantic model: every field is checked by its own route, and a
    caller's token is never kept in a model a validation error could print. Guards bounds the body's clock."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise Problem(413, booking.REFUSALS["body_too_large"], code="body_too_large")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > max_bytes:
            raise Problem(413, booking.REFUSALS["body_too_large"], code="body_too_large")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        value = None
    if not isinstance(value, dict):
        raise Problem(400, booking.REFUSALS["bad_body"], code="bad_body")
    return value


# ── the legacy routes' bodies, and how a refused one is answered (moved verbatim from ``server.py``, WP23) ──────────────

_UNSTORABLE = "This text contains characters that cannot be stored."


# ── request bodies ───────────────────────────────────────────────────────────


class SignupBody(BaseModel):
    email: str = Field(max_length=400)
    password: str = Field(max_length=1024)
    invite: str | None = Field(default=None, max_length=600)
    workspace_name: str = Field(default="", max_length=120)
    accept_terms: bool = False


class LoginBody(BaseModel):
    email: str = Field(max_length=400)
    password: str = Field(max_length=1024)


class PasswordBody(BaseModel):
    current: str = Field(max_length=1024)
    new: str = Field(max_length=1024)


class ResetBody(BaseModel):
    token: str = Field(max_length=600)
    password: str = Field(max_length=1024)


class WorkspacePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=2000)
    profile: dict[str, Any] | None = None


class DeleteWorkspaceBody(BaseModel):
    password: str = Field(max_length=1024)


class KindBody(BaseModel):
    kind: documents.DocKind


class StartBody(BaseModel):
    website: str = Field(max_length=2000)
    options: RunOptions = RunOptions()
    document_ids: list[str] | None = Field(default=None, max_length=200)
    strategy: Literal["auto", "full", "lite", "off"] = "auto"
    refresh: bool = False


class ApproveBody(BaseModel):
    stage: str = Field(max_length=40)
    model: dict[str, Any] | None = None
    options: dict[str, Any] | None = None
    strategy: dict[str, Any] | None = None
    # GET /api/runs/{id}'s ``review_token`` for the copy the edit was made from; required with
    # ``model`` or ``strategy`` (see :func:`_review_token`)
    review_token: str | None = Field(default=None, max_length=128)


class OutcomeBody(BaseModel):
    mark: str = Field(max_length=40)
    reason: str = Field(default="", max_length=40)       # one of ``outcomes.REASONS[mark]``


class CompanyBody(BaseModel):
    company_key: str = Field(max_length=300)             # the domain a remembered company is listed by


class SnoozeBody(CompanyBody):
    until: date


class WatchBody(BaseModel):
    """Keep a finished run scouting (watch.py). What is left out is filled from the run; ``confirm`` is the seller's yes."""

    run_id: str = Field(max_length=32)
    cadence_days: int | None = None
    budget_eur: float | None = None
    max_minutes: float | None = None
    month_cap_eur: float | None = None
    confirm: bool = False


class WatchTermsBody(BaseModel):
    cadence_days: int | None = None
    budget_eur: float | None = None
    max_minutes: float | None = None
    month_cap_eur: float | None = None


class ConfirmBody(BaseModel):
    confirm: bool = False


class EraseBody(BaseModel):
    name: str = Field(max_length=200)
    domain: str = Field(max_length=300)


_OPAQUE_ERRORS = {"value_error", "assertion_error", "literal_error"}       # their text is a validator's own, and may quote the input


def _names_in(annotation: Any, found: set[str], seen: set[type]) -> None:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation not in seen:
            seen.add(annotation)
            for name, field in annotation.model_fields.items():
                found.update({name, field.alias or name})
                _names_in(field.annotation, found, seen)
        return
    for inner in get_args(annotation):
        _names_in(inner, found, seen)


@lru_cache(maxsize=1)
def known_fields() -> frozenset[str]:
    """Every field name of every model a request body is validated against. A part of an error path
    that is NOT one of these (or an index) is the client's own text — a dict key — and is not repeated."""
    found, seen = {"body", "query", "path", "header", "cookie", "name", "kind", "after"}, set()
    models: list[Any] = [SignupBody, LoginBody, PasswordBody, ResetBody, WorkspacePatch, DeleteWorkspaceBody, KindBody,
                         StartBody, ApproveBody, OutcomeBody, CompanyBody, SnoozeBody, EraseBody, RunOptions,
                          WatchBody, WatchTermsBody, ConfirmBody,
                          ProductModel, PublicStartBody, PublicFeedbackBody]
    try:
        from ..strategy import GtmStrategy
        models.append(GtmStrategy)
    except Exception:  # noqa: BLE001 — the playbook module failing to import must not take error reporting down
        pass
    for model in models:
        _names_in(model, found, seen)
    return frozenset(found)


def field_errors(errors: list[Any]) -> list[dict[str, str]]:
    """Field paths and messages ONLY — never the input, never pydantic's ``ctx`` (FastAPI's default
    handler echoes both, and a request body can carry a secret)."""
    known = known_fields()
    out: list[dict[str, str]] = []
    for err in errors[:50]:
        parts = [str(p) if isinstance(p, int) or p in known else "…" for p in err.get("loc", ())]
        message = "This value is not valid." if err.get("type") in _OPAQUE_ERRORS else str(err.get("msg", ""))
        out.append({"field": ".".join(parts), "message": redact.scrub(message)[:200]})
    return out


def invalid(errors: list[Any], prefix: str = "") -> JSONResponse:
    fields = field_errors(errors)
    for item in fields:
        item["field"] = f"{prefix}{item['field']}" if prefix else item["field"]
    names = ", ".join(dict.fromkeys(item["field"] for item in fields if item["field"]))
    return JSONResponse({"detail": f"Some fields are not valid: {names}." if names else "The request is not valid.",
                         "code": "validation", "errors": fields}, status_code=422)


async def validation_problem(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return invalid(list(exc.errors()))


def _unstorable(value: Any, loc: tuple[str | int, ...]) -> tuple[str | int, ...] | None:
    """Where in a parsed body a string sits that SQLite cannot bind and no encoder can write — a lone
    surrogate (``"\\ud800"`` in JSON; pydantic accepts it as a ``str`` wherever a field has no
    constraint). Refused at the door: stored, it fails the run and every response built from it."""
    if isinstance(value, str):
        return None if storable(value) else loc
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and not storable(key):
                return (*loc, key)
            found = _unstorable(item, (*loc, key))
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found = _unstorable(item, (*loc, index))
            if found:
                return found
    return None


def refuse_unstorable(value: Any, *loc: str | int) -> JSONResponse | None:
    """A 422 naming the field (never the value) when ``value`` holds text that cannot be stored."""
    found = _unstorable(value, tuple(loc))
    return invalid([{"loc": found, "type": "string_unicode", "msg": _UNSTORABLE}]) if found else None
