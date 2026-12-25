"""The ONLY way anything leaves a public server (ledger Rulings 15, 20-22, 25, 30, 45, 47, 59, 62; B2 REVISIONS 3-10):
the run view, every event frame, every export and every sources row an anonymous visitor can read passes through a
function of this module. Pure functions over what the store returned — no I/O, no engine import beyond ``models``,
the two text classifiers (``namesafe``, ``keycheck``), company identity (``urls``), the provenance record's lanes and
what each may show (``store``, ``lanes``) and the booking links' own rules (``booking``, K1): a booking answer is a projection like any
other (:func:`public_booking`, :func:`public_book`, :func:`booking_export`). The extras' own projections
(``extras.public_lead``, ``public_group``, ``public_market``, ``public_moderation``: whitelists of the site's wire
types, X1) are imported where they are called: the facade reaches the engine's clients, which a module every route
imports must not load.

Three layers, each standing on its own:

1. **An allow-list projection.** Each object a visitor reads — run, lead, company, signal, evidence, study, gap
   report, plan, goal, the seller's model, the playbook — is built by a function that copies NAMED safe fields
   only. A field a later change adds to a model is dropped until someone projects it here, and a malformed
   element (``null`` in a list, a string where an object was) is skipped rather than raised on. The same holds for
   the enumerations a visitor reads (B2 review privacy-07): an event kind, a study or a signal type this module
   does not name is left out, and a lane it does not know is read as a neutral one (:data:`NEUTRAL_LANE`).
2. **What each string may say.** Engine-authored sentences (plan, stop conditions, gap report, confidence and
   routing text, ticker messages) are withheld WHOLE on :data:`STRICT` — money, budget and provider words, the
   service's own variable names — because the service wrote them for an operator. Text a model derived (criteria
   reasons, why lines, signal summaries, competitor notes, the playbook, study themes) is withheld whole on
   :data:`HARD` only — an amount, the provider, a key — and, with every quote and the titles of the lanes that
   carry other people's words, goes through ``namesafe``: the SECOND net behind the engine's own at-source filter
   (Ruling 47; the first is ``deliver.scrub_lead``), with the same vouching (:func:`_allow`, as ``deliver._allow``
   computes it). URLs keep only their host when their path carries a name. Company names, page titles of company
   data and scraped text are never cut by the word lists: a withheld string is ``""`` — never a sentence with its
   amount cut out.
3. **A key net over the result** (:func:`_scrubbed`): the money keys (:data:`MONEY_KEYS`, an exact list — a
   substring rule would take ``cost_of_default`` too), the person keys, a contact route of ``scope ==
   "personal_work"`` wherever it sits, and — on EVERY string — a euro amount (:data:`EURO`).

Errors are a closed vocabulary (:data:`PUBLIC_VOCAB`, :func:`_public_error`): a visitor never reads a key holder's
sentence or a provider's body (Rulings 25, 30)."""

from __future__ import annotations

import math
import re
from datetime import date
from typing import TYPE_CHECKING, Any, Callable, get_args
from urllib.parse import urlsplit

from . import booking, contact, geo, keycheck, namesafe, redact
from .booking import BookingLink, BookingLinkError
from .lanes import LANE_POLICY
from .models import SIGNALS, GateStop, StackKind
from .store import SOURCE_LANES
from .urls import isolated_site

if TYPE_CHECKING:
    from .publicplane import Booking, OpenedPage

# ── what may never leave ─────────────────────────────────────────────────────

# Every key that holds money, from models.py (Lead.cost_eur, RunResult.costs/total_cost_eur, CostLine.est_eur,
# Rung/PlanPreview.est_cost_eur, RunOptions.budget_eur), strategy.py (GtmStrategy.cost_eur), the ledger's event data
# (the plan's est_cost_eur, the playbook's and the run's cost_eur), and the control plane's and hosting's figures.
MONEY_KEYS = frozenset({"cost_eur", "total_cost_eur", "est_cost_eur", "est_eur", "costs", "budget_eur",
                        "max_budget_eur", "spent_eur", "reserved_eur", "settled_eur", "max_daily_spend_eur"})
# the named people a hosted run collects, and what would say who they are (Ruling 15: companies and roles only)
PERSON_KEYS = frozenset({"person", "buying_group", "profile_url", "opener", "personal_data", "people_names"})
# ``extra_facts``: a lead's extras as the facade stored them — the operator's record; a visitor reads only their
# projections (:func:`_extras_of_lead`), so the raw facts leave from nowhere, whatever carries them
DROP_KEYS = MONEY_KEYS | PERSON_KEYS | frozenset({"extras", "extra_facts", "outcomes", "review_token"})

# Ruling 20 REFINED + Revision 5 + Ruling 62 (4): the euro is word-bounded, so "Europe" and "European" pass.
STRICT = re.compile(r"€|\bEUR\b|\beuros?\b|budget|ceiling|\bcost|\bprice|\bspend|cheaper|authoris|openai|api key|"
                    r"your key|\bpaid\b|metered|\busd\b|\$\d|PHIUTO_", re.IGNORECASE)
HARD = re.compile(r"€|\bEUR\b|\beuros?\b|openai|api key", re.IGNORECASE)
# The last net (layer 3) runs on EVERY string, names and addresses included, so it looks for an AMOUNT, not the word:
# the € sign, a figure then EUR/euro(s), or EUR/euro(s), a space and a figure. "Euro Accident AB", euro-bygg.se and
# Euro6 are names (Ruling 20 REFINED: the word lists never cut a company name — B2 review I-2); every amount the
# service writes carries the € sign, and the word itself in engine and model text is STRICT's and HARD's to catch.
EURO = re.compile(r"€|\d\s*(?:EUR|euros?)\b|\b(?:EUR|euros?)\s+\d", re.IGNORECASE)

# Why a scout stopped short, in the visitor's words — the ONLY sentences a public error says (Ruling 30). The codes
# are what the site maps to its own copy (``error_help.code``); a provider's own code never reaches a visitor.
_STOP_CODES = frozenset({"site_unreadable", "interrupted", "time_limit", "internal"})
# Why a scout FINISHED before it searched (``understand.gate``, ledger Ruling 66(a)): ``result.stop_reason``, and the
# message of the event that ends its stream (the engine writes this table's sentence). Not an error: its run is done.
_GATE_STOPS = frozenset(get_args(GateStop))
# The whole public vocabulary, exported for the site's contract test: the four stops above, the gate's two reasons,
# every word ``/api/health`` can answer as its ``reason`` (``publicplane.AdmissionReason`` but "ok"; REVISION 11), so
# a word the site does not know can never read as "ok" there — and the booking links' (K1): each page status with the
# label every surface prints beside it, and each code a booking route refuses with (``booking.STATUS_LABELS``,
# ``booking.REFUSALS``, the one copy of those sentences). A refused start says the same sentence for its reason
# (``tenancy._PUBLIC_REFUSALS``).
PUBLIC_VOCAB: dict[str, str] = {
    "site_unreadable": "We couldn't read that website.",
    "interrupted": "The scout was restarted before it finished.",
    "time_limit": "This scout ran past its time limit and was stopped.",
    "internal": "The scout stopped on a problem on our side.",
    "nothing_to_sell": "We could not find what this site sells to other businesses, so we stopped before searching.",
    "consumer_facing": "This site sells to consumers; the scout looks for business buyers.",
    "closing": "Phiuto is not starting new scouts right now. Try again in a few minutes.",
    "concurrency": "The service is at capacity — every run slot is in use. Try again in a few minutes.",
    "daily_cap": "Phiuto has reached today's limit for new scouts. It opens again tomorrow.",
    "visitor_busy": "You already have a scout running. It will finish in a few minutes.",
    "visitor_share": "You have used your share of today's scouts. Try again tomorrow.",
    "misconfigured": "This service is not taking new scouts right now.",
    "storage": "The service is full for now and is not taking new scouts. Try again later.",
    **booking.STATUS_LABELS,
    **booking.REFUSALS,
}
# The statuses of a run that stopped short. A public server has no cancel route, so a cancelled scout is one the
# watchdog stopped (tenancy.Runs._watchdog); a shutdown marks its scouts interrupted.
_BY_STATUS = {"interrupted": "interrupted", "cancelled": "time_limit", "failed": "internal"}

# The kinds of a scout's ledger a visitor's stream carries — what the engine and the supervisor write for a run, and
# the site's reducer reads. An allow-list (B2 review privacy-07): a kind a later change adds is not sent until it is
# named here, whatever it carries.
_SENT_KINDS = frozenset({"stage", "info", "warn", "model", "plan", "strategy", "replan", "lead", "rejected", "search",
                         "fetch", "study", "done", "error"})
# Ruling 45: the ticker composes its line from kind + data; these kinds' messages quote a page or the seller's own
# words, so a hostile site could otherwise speak in Phiuto's voice ("your account is suspended"). A study's message
# names the company it read and the role it asked a job board about.
_QUOTING_KINDS = frozenset({"model", "lead", "rejected", "info", "warn", "replan", "study"})
# REVISION 6: the aggregate and study events are identifiers and counts, and nothing else leaves in them — each is
# rebuilt from its named keys, so an address or a query a later change put in one is dropped, not screened.
_EVENT_KEYS = {"search": ("lane", "engine", "tier", "n_hits"), "study": ("study", "engine", "n_hits", "company")}
_FETCH_BUCKETS = ("ok", "blocked", "refused", "cache_hit", "failed")      # context.FETCH_BUCKETS, the fetch totals

# Which lanes of the sources explorer serve a snippet — the ones that read company data (Ruling 22, REVISION 6) — and
# whose titles pass the name net (REVISION 7) is the lane table's to say (``lanes.LANE_POLICY``), read row by row in
# :func:`public_source`. Every snippet served passes the name and contact nets, whatever its lane.
# What a lane the record's vocabulary (``store.SOURCE_LANES``) does not name is read as: the open web's, which serves
# no snippet (privacy-07). The store refuses such a row; a plane that is not the local one might not.
NEUTRAL_LANE = "web_search"
# The signal types a visitor reads: those a scout has its own words for (``SignalSpec.public_label``). A type without
# them IS a person — a leadership change (Ruling 47 (a)) — or one this module has never heard of (privacy-07).
_PUBLIC_SIGNALS = frozenset(kind for kind, spec in SIGNALS.items() if spec.public_label)
# what the explorer shows of a row's meta (REVISION 6), and the Reddit study's own keys (B5, frontend-contract.md;
# ledger Ruling 95) — but never a user's own community: a post on a profile is filed in ``u_<username>`` (Ruling 9)
_SOURCE_META = ("seam", "role", "spider", "repeat", "dom_bomb", "http_status", "opened", "cited", "published",
                "redacted", "final_url", "subreddit", "score", "num_comments", "created_utc")
# a user's own Reddit profile (:func:`_users_own`): its community's name — written as a path or not, the leading slash
# before any of its forms ("/u/<name>", "/user/<name>", "/r/u_<name>"; B4-review-3 M-1) — and the path of a post on it
_USERS_COMMUNITY = re.compile(r"/?(?:r/)?(?:u[_/]|user/)", re.I)
_USERS_PAGE = re.compile(r"/r/u_", re.I)
# How a page showed a vendor (``models.StackKind``, C2): a stack item of any other kind is not one the engine wrote.
_STACK_KINDS = frozenset(get_args(StackKind))
# When a page was fetched, as the gateway dates it: an ISO date or date-time and nothing else.
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?")


def withhold(text: Any, words: re.Pattern[str] = STRICT) -> str:
    """``text`` as it is, or ``""`` when it matches ``words`` — whole, never cut around the match. Anything that
    is not a string is ``""``."""
    if not isinstance(text, str):
        return ""
    return "" if words.search(text) else text


def _stop_code(text: str, status: str) -> str:
    """The code of a stop, one of :data:`_STOP_CODES`. The stored text is classified by
    ``keycheck.explain_error_text`` — the one classifier, the legacy ``error_help``'s too — and any other code (every
    provider code: a visitor has no key to fix; an admission word of the vocabulary) falls back to what the status
    says."""
    found = keycheck.explain_error_text(text)
    return found[0] if found and found[0] in _STOP_CODES else _BY_STATUS.get(status, "internal")


def _public_error(text: Any, status: str) -> tuple[str, str] | None:
    """``(code, sentence)`` of :data:`PUBLIC_VOCAB` for a run that stopped short, or ``None`` for one that did not."""
    text = text if isinstance(text, str) else ""
    if not text and status not in _BY_STATUS:
        return None
    code = _stop_code(text, status)
    return code, PUBLIC_VOCAB[code]


# ── reading hostile rows ─────────────────────────────────────────────────────


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _opt_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _num(value: Any) -> float:
    """A finite number or 0: NaN in a stored row would make the whole answer unwritable (``allow_nan=False``)."""
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else 0


def _opt_num(value: Any) -> float | None:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def _bool(value: Any, default: bool = False) -> bool:
    return value if isinstance(value, bool) else default


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _strs(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _users_own(subreddit: Any, url: Any) -> bool:
    """Is this Reddit row or post on a user's own profile (Ruling 9, no usernames; REVISION 8(b))? Such a profile is a
    community named ``u_<username>`` — also written ``u/<username>`` or ``user/<username>`` — at
    ``/r/u_<username>/``; what was posted there
    is the user's own words, and its community and address name them. ``namesafe.safe_url`` cuts ``/user/`` and
    ``/u/`` pages, not ``/r/u_`` ones (review B4-2 M-5, the contact net's owner's)."""
    if _USERS_COMMUNITY.match(_str(subreddit).strip()):
        return True
    try:
        parts = urlsplit(_str(url))
    except ValueError:
        return False
    host = (parts.hostname or "").rstrip(".")
    return (host == "reddit.com" or host.endswith(".reddit.com")) and bool(_USERS_PAGE.match(parts.path))


def _host_only(url: Any) -> str:
    """``url``'s scheme and host, as ``namesafe.safe_url`` cuts a person's page; ``""`` when it has neither."""
    try:
        parts = urlsplit(_str(url))
    except ValueError:
        return ""
    host = parts.netloc.rpartition("@")[2]              # never a user name before the host either
    return f"{parts.scheme}://{host}/" if parts.scheme and host else ""


def _allow(model: dict[str, Any], goal: dict[str, Any], *own: str) -> frozenset[str]:
    """What the name net vouches for in this run — the seller, the competitors, the market, the sectors and kinds of
    company it sells to, the role to reach, and the words of the offer and the category less any given name — the
    vouching ``deliver._allow`` gives the engine's own filter (Ruling 62 (1)), over the stored row. ``own``: the
    company's own name and place, for text about that company."""
    icp = _dict(model.get("icp"))
    roles = [(_str(role.get("function")), *_strs(role.get("titles"))) for role in _dicts(goal.get("persona"))]
    # A NAME — the company's own, the seller's, a competitor's — vouches whole, but only up to a few words
    # (``firm_set``). Everything a model wrote about the MARKET — sectors, kinds of company, geographies, the role to
    # reach, the offer, the category — vouches for its words less every given name (``vouchable``): one string
    # "Anna Erik Svensson Berg" in an ICP list must not switch the name net off for every lead (B2 review privacy-03).
    named = namesafe.firm_set(*own, _str(model.get("seller_name")), *_strs(goal.get("competitors")),
                              *(_str(c.get("name")) for c in _dicts(model.get("competitors"))))
    market = namesafe.vouchable(
        *_strs(goal.get("geographies")), *_strs(icp.get("geographies")), *_strs(icp.get("sectors")),
        *_strs(icp.get("company_types")), *(word for role in roles for word in role),
        _str(_dict(model.get("offer")).get("value")), _str(_dict(model.get("category")).get("value")))
    return named | market


class _Screen:
    """The text rules for one scope of the answer — a lead, the seller's model, the playbook — closed over what that
    scope vouches for (:func:`_allow`)."""

    def __init__(self, allow: frozenset[str]) -> None:
        self.allow = allow

    def engine(self, value: Any) -> str:
        return withhold(value, STRICT)

    def model(self, value: Any) -> str:
        return namesafe.safe_text(withhold(value, HARD), self.allow)

    def quote(self, value: Any) -> str:
        return namesafe.safe_text(_str(value), self.allow)

    def url(self, value: Any) -> str:
        return namesafe.safe_url(_str(value), allow=self.allow)

    def engine_lines(self, value: Any) -> list[str]:
        return [line for line in map(self.engine, _strs(value)) if line]

    def model_lines(self, value: Any) -> list[str]:
        return [line for line in map(self.model, _strs(value)) if line]

    def mixed(self, value: Any) -> str:
        """A line the ENGINE composed around what a MODEL wrote (a playbook flag quoting a segment and a criterion, a
        goal statement built from the persona and the sectors, a gap "confirm with anna@…"): the engine's money and
        provider words AND the name net. STRICT is a superset of HARD, so neither is lost; ``engine`` alone let the model's
        half through unread, and ``model`` alone would have dropped the engine's half (B2 review privacy-04)."""
        return namesafe.safe_text(withhold(value, STRICT), self.allow)

    def mixed_lines(self, value: Any) -> list[str]:
        return [line for line in map(self.mixed, _strs(value)) if line]

    def names(self, value: Any) -> list[str]:
        """Company names a model read off a page (a seller's customers): through the name net — a sole trader named
        after its owner is a person — and never a word list, which would take "Euro Finans AB"."""
        return [name for name in map(self.quote, _strs(value)) if name]


# ── the projections ──────────────────────────────────────────────────────────


def _evidence(e: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"url": s.url(e.get("url")), "quote": s.quote(e.get("quote")), "grounded": _bool(e.get("grounded")),
            "fetched_at": _str(e.get("fetched_at")), "source_kind": _str(e.get("source_kind")),
            "independence_group": _str(e.get("independence_group"))}


def _evidences(value: Any, s: _Screen) -> list[dict[str, Any]]:
    return [_evidence(e, s) for e in _dicts(value)]


def _company(co: dict[str, Any], s: _Screen) -> dict[str, Any]:
    # a company from an open dataset is shown with the dataset's name, link and the licence note its adapter set
    # (OpenStreetMap and Overture require it). A search or a list page sets no licence, and is not named here.
    licence = _str(co.get("licence"))
    return {"id": _str(co.get("id")), "name": _str(co.get("name")), "domain": _str(co.get("domain")),
            "website": s.url(co.get("website")), "orgnr": _str(co.get("orgnr")), "country": _str(co.get("country")),
            "city": _str(co.get("city")), "sector": s.model(co.get("sector")),
            "employees": _str(co.get("employees")), "description": s.model(co.get("description")),
            "origin": _str(co.get("origin")), "origin_note": s.model(co.get("origin_note")),
            "register_name": _str(co.get("register_name")), "register_url": s.url(co.get("register_url")),
            "register_country": _str(co.get("register_country")), "evidence": _evidences(co.get("evidence"), s),
            "source_name": _str(co.get("source_name")) if licence else "",
            "source_url": s.url(co.get("source_url")) if licence else "", "licence": licence}


_MAILBOX_SEPARATORS = re.compile(r"[._+\-]+")


def _company_route(route: Any, s: _Screen) -> dict[str, Any] | None:
    """The company's own GENERIC route (a role mailbox, its contact page) — never a person's work route, and never a
    mailbox named like one ("anna.svensson@…" labelled generic by mistake is left out whole)."""
    route = _dict(route)
    if route.get("scope") != "generic":
        return None
    kind, value, evidence = _str(route.get("kind")), _str(route.get("value")), route.get("evidence")
    if kind == "email" and namesafe.looks_personal(_MAILBOX_SEPARATORS.sub(" ", value.partition("@")[0])):
        return None
    return {"kind": kind, "value": s.url(value) if kind == "contact_page" else value, "scope": "generic",
            "evidence": _evidence(evidence, s) if isinstance(evidence, dict) else None}


def _signal(sig: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """One signal of a type in :data:`_PUBLIC_SIGNALS` (the caller's filter): a summary the name net withheld is the
    type's own words."""
    kind = _str(sig.get("type"))
    fallback = SIGNALS[kind].public_label                   # type: ignore[index]  # one of _PUBLIC_SIGNALS
    return {"type": kind, "summary": s.model(sig.get("summary")) or fallback, "date": _str(sig.get("date")),
            "age_days": _opt_int(sig.get("age_days")), "strength": _num(sig.get("strength")),
            "strength_label": _str(sig.get("strength_label")), "verified": _bool(sig.get("verified")),
            "evidence": _evidences(sig.get("evidence"), s)}


def _criterion_result(c: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"criterion_id": _str(c.get("criterion_id")), "text": s.model(c.get("text")), "kind": _str(c.get("kind")),
            "verdict": _str(c.get("verdict")), "reason": s.model(c.get("reason")),
            "evidence": _evidences(c.get("evidence"), s)}


def _competitor_view(v: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"competitor": _str(v.get("competitor")), "present": _bool(v.get("present")),
            "confidence": _str(v.get("confidence")), "basis": s.model(v.get("basis")), "angle": s.model(v.get("angle")),
            "evidence": _evidences(v.get("evidence"), s)}


def _stack_item(item: dict[str, Any], s: _Screen) -> dict[str, Any] | None:
    """A vendor a company's own page loads (C2): Phiuto's words from its rules about a company page, dated by the fetch.
    The words pass the model rules all the same (HARD and the name net: a stored row is read as hostile), the page its
    URL rules, the date its shape. ``None`` — left out — for an item with no vendor left or of a kind the engine never
    writes: the export lays the projection out as ``models.StackItem``."""
    vendor, kind = s.model(item.get("vendor")), _str(item.get("kind"))
    if not vendor or kind not in _STACK_KINDS:
        return None
    seen_at = _str(item.get("seen_at"))
    return {"vendor": vendor, "category": s.model(item.get("category")), "kind": kind,
            "basis": s.model(item.get("basis")), "url": s.url(item.get("url")),
            "seen_at": seen_at if _TIMESTAMP.fullmatch(seen_at) else ""}


def _stack(value: Any, s: _Screen) -> list[dict[str, Any]]:
    return [shown for item in _dicts(value) if (shown := _stack_item(item, s)) is not None]


def _stack_summary(value: Any, s: _Screen) -> list[dict[str, Any]]:
    """C2's signals-across-companies line: each vendor and how many companies of the result load it."""
    rows = ({"vendor": s.model(row.get("vendor")), "category": s.model(row.get("category")),
             "n_companies": _int(row.get("n_companies"))} for row in _dicts(value))
    return [row for row in rows if row["vendor"]]


def _confidence(c: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """The company's and the timing's dials — never the person-identification one (Ruling 15)."""
    return {"company_fit": _num(c.get("company_fit")), "timing": _num(c.get("timing")),
            "headline": _num(c.get("headline")), "limited_by": s.engine(c.get("limited_by")),
            "basis": s.engine_lines(c.get("basis"))}


def _routing(r: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"route": _str(r.get("route")), "reason": s.engine(r.get("reason")),
            "automation_allowed": _bool(r.get("automation_allowed"))}


def _approach(a: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """How to work the account — never an opener addressed to a person (Ruling 15)."""
    return {"channel": s.model(a.get("channel")), "angle": s.model(a.get("angle")),
            **{name: s.model_lines(a.get(name)) for name in ("facts_to_mention", "avoid", "success_factors",
                                                              "risk_factors")}}


def _extras_of_lead(lead: dict[str, Any], s: _Screen,
                    company_name: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """A lead's extras as a visitor reads them (X1; INTEGRATION-extras §10): the lead's own keys (``hiring``, ``site``,
    ``dns``, ``newsroom``, ``site_timeline``) and its company's ``group`` — each a whitelist projection of the site's
    wire types, re-screened with the lead's vouching and no known names: publicview is pure over stored rows, and
    ``deliver.scrub_lead`` held the stored facts to the run's names. Neither raises: a stored lead of a shape nobody
    expected shows no extras."""
    from . import extras                    # here, not at the top: see the module docstring
    facts = lead.get("extra_facts")
    return (extras.public_lead(facts, s.allow, frozenset(), company_name=company_name),
            extras.public_group(facts, s.allow, frozenset(), company_name=company_name))


def _lead(lead: dict[str, Any], model: dict[str, Any], goal: dict[str, Any]) -> dict[str, Any]:
    co = _dict(lead.get("company"))
    name = _str(co.get("name"))
    s = _Screen(_allow(model, goal, name, _str(co.get("city")), _str(co.get("country"))))
    shown, group = _extras_of_lead(lead, s, name)
    company = _company(co, s)
    if group:
        company["group"] = group
    return {
        "id": _str(lead.get("id")), "status": _str(lead.get("status")), "company": company,
        "company_route": _company_route(lead.get("company_route"), s),
        "criteria": [_criterion_result(c, s) for c in _dicts(lead.get("criteria"))],
        # only the types a scout has words for: a leadership change IS a person (Ruling 47 (a)), and a type this
        # module does not know is dropped too, whatever the engine kept (privacy-07)
        "signals": [_signal(sig, s) for sig in _dicts(lead.get("signals")) if isinstance(sig.get("type"), str) and sig["type"] in _PUBLIC_SIGNALS],
        "competitor_view": [_competitor_view(v, s) for v in _dicts(lead.get("competitor_view"))],
        "stack": _stack(lead.get("stack"), s),
        "why": s.model_lines(lead.get("why")), "why_not": s.model_lines(lead.get("why_not")),
        "confidence": _confidence(_dict(lead.get("confidence")), s),
        "routing": _projected(lead.get("routing"), _routing, s),
        "approach": _projected(lead.get("approach"), _approach, s),
        "raise_confidence": s.engine_lines(lead.get("raise_confidence")),
        "gaps": _strs(lead.get("gaps")), "rank": _int(lead.get("rank")),
        **shown,
    }


def _rejected(r: dict[str, Any], model: dict[str, Any], goal: dict[str, Any]) -> dict[str, Any]:
    s = _Screen(_allow(model, goal, _str(r.get("company_name"))))
    return {"company_name": _str(r.get("company_name")), "domain": _str(r.get("domain")),
            "reason_code": _str(r.get("reason_code")), "reason": s.model(r.get("reason")),
            "stage": _str(r.get("stage")), "evidence": _evidences(r.get("evidence"), s)}


def _step(step: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"label": s.engine(step.get("label")), "count": _int(step.get("count")),
            "note": s.engine(step.get("note"))}


def _gap_report(gap: dict[str, Any], s: _Screen) -> dict[str, Any]:
    counts = ("requested", "qualifying", "unreachable", "company_only", "disqualified", "undecidable")
    return {**{name: _int(gap.get(name)) for name in counts}, "termination": _str(gap.get("termination")),
            "narrative": s.engine(gap.get("narrative")), "next_steps": s.engine_lines(gap.get("next_steps")),
            "funnel": [_step(step, s) for step in _dicts(gap.get("funnel"))],
            "source_yield": [_step(step, s) for step in _dicts(gap.get("source_yield"))]}


def _post(post: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """One of a study's top posts. A post on a user's own profile (:func:`_users_own`) stays in its place — the themes'
    indexes point into this list (Ruling 13) — with its counts and nothing that leads to the user (review B4-2 M-4)."""
    own = _users_own(post.get("subreddit"), post.get("url"))
    return {"title": "" if own else s.quote(post.get("title")),
            "url": _host_only(post.get("url")) if own else s.url(post.get("url")),
            "subreddit": "" if own else _str(post.get("subreddit")), "score": _int(post.get("score")),
            "num_comments": _int(post.get("num_comments")), "created_utc": _num(post.get("created_utc")),
            "snippet": "" if own else s.quote(post.get("snippet"))}


def _study(study: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """A Reddit or LinkedIn study (Rulings 9 and 13): counts, themes and the posts they point at — every text a
    model or a stranger wrote goes through the name net; titles are link text only, and no author or body is kept."""
    themes = []
    raw_themes = study.get("themes")
    for theme in raw_themes if isinstance(raw_themes, list) else []:
        if isinstance(theme, str):
            themes.append({"theme": s.model(theme), "posts": []})
        elif isinstance(theme, dict):
            posts = theme.get("posts")
            themes.append({"theme": s.model(theme.get("theme")),
                           "posts": [p for p in posts if _opt_int(p) is not None] if isinstance(posts, list) else []})
    top = [_post(post, s) for post in _dicts(study.get("top"))]
    return {"study": _str(study.get("study")), "source": _str(study.get("source")),
            "n_queries": _int(study.get("n_queries")), "n_hits": _int(study.get("n_hits")),
            "themes": [theme for theme in themes if theme["theme"]], "top": top}


def _left_out_by_visitor(rejected: dict[str, Any], theirs: frozenset[str]) -> bool:
    return (_str(rejected.get("reason_code")) == "excluded_by_seller"
            and isolated_site(_str(rejected.get("domain"))) in theirs)


def _result(result: dict[str, Any], model: dict[str, Any], goal: dict[str, Any],
            theirs: frozenset[str] = frozenset()) -> dict[str, Any]:
    s = _Screen(_allow(model, goal))
    gap = result.get("gap_report")
    rejected = _dicts(result.get("rejected"))
    listed = [r for r in rejected if not _left_out_by_visitor(r, theirs)]
    out: dict[str, Any] = {
        "leads": [_lead(lead, model, goal) for lead in _dicts(result.get("leads"))],
        "rejected": [_rejected(r, model, goal) for r in listed],
        "gap_report": _gap_report(gap, s) if isinstance(gap, dict) else None,
        "elapsed_seconds": _num(result.get("elapsed_seconds")),
        **{name: _int(result.get(name)) for name in ("fetches", "cache_hits", "renders", "blocked", "stealth_used")},
        "people": _bool(result.get("people"), True),
        # a code of the gate's or "": the site words it from the vocabulary (a result stored before the field was, too)
        "stop_reason": stop if (stop := _str(result.get("stop_reason"))) in _GATE_STOPS else "",
        "stack_summary": _stack_summary(result.get("stack_summary"), s),
    }
    # how many rows are not listed, never which: the page must not word the listed ones as all the scout set aside
    if len(rejected) > len(listed):
        out["hidden_rejected"] = len(rejected) - len(listed)
    if isinstance(result.get("studies"), dict):
        out["studies"] = {str(name): _study(study, s) for name, study in result["studies"].items()
                          if isinstance(study, dict)}
    # the extras' market card and how many lines a content check held back (X1; INTEGRATION-extras §10) — each only
    # when there is one, so a result without them reads as it always did
    from . import extras                    # here, not at the top: see the module docstring
    card = extras.public_market(_dict(result.get("market")), frozenset())
    if any(card.values()):
        out.update(card)
    held = extras.public_moderation(_dict(result.get("moderation")))
    if held["withheld"]:
        out["moderation"] = held
    return out


def _role(role: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """A role to reach: a function and titles a model wrote. ``s`` must NOT vouch for the persona's own words (see
    :func:`_persona_screen`), or "Anna Svensson, CEO" would vouch for itself; and a title that is an address or a
    link is not a title."""
    def clean(value: Any) -> str:
        text = s.model(value)
        return "" if "://" in text else text
    return {"function": clean(role.get("function")), "relation": _str(role.get("relation")),
            "titles": [t for t in map(clean, _strs(role.get("titles"))) if t], "status": _str(role.get("status"))}


def _persona_screen(model: dict[str, Any], goal: dict[str, Any]) -> _Screen:
    """The screen for the persona's own strings: the run's vouching WITHOUT the persona's words."""
    return _Screen(_allow(model, {**goal, "persona": []}))


def _criterion(c: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """A criterion as the goal and a playbook segment state it (the segment's also carry their evidence)."""
    out = {"id": _str(c.get("id")), "text": s.model(c.get("text")), "kind": _str(c.get("kind")),
           "test_hint": s.model(c.get("test_hint")), "status": _str(c.get("status"))}
    return {**out, "evidence": _evidences(c.get("evidence"), s)} if "evidence" in c else out


def _goal(goal: dict[str, Any], s: _Screen, persona: _Screen,
          theirs: frozenset[str] = frozenset()) -> dict[str, Any]:
    return {"statement": s.mixed(goal.get("statement")), "n_leads": _int(goal.get("n_leads")),
            "geographies": s.model_lines(goal.get("geographies")),
            "criteria": [_criterion(c, s) for c in _dicts(goal.get("criteria"))],
            "persona": [_role(role, persona) for role in _dicts(goal.get("persona"))],
            "exclusions": s.names([e for e in _strs(goal.get("exclusions")) if isolated_site(e) not in theirs]),
            "competitors": _strs(goal.get("competitors")),
            "signal_focus": s.model_lines(goal.get("signal_focus")),
            "capacity_per_week": _int(goal.get("capacity_per_week")), "language": _str(goal.get("language")),
            "target_list": _strs(goal.get("target_list")), "assumptions": s.mixed_lines(goal.get("assumptions"))}


def _rung(r: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"id": _str(r.get("id")), "title": s.engine(r.get("title")), "purpose": s.engine(r.get("purpose")),
            "capabilities": _strs(r.get("capabilities")), "sources": s.engine_lines(r.get("sources")),
            "est_minutes": _num(r.get("est_minutes"))}


def _preview(p: dict[str, Any], s: _Screen) -> dict[str, Any]:
    counts = ("sampled", "usable_site", "people_page", "est_universe", "est_qualifying", "est_company_only")
    return {**{name: _int(p.get(name)) for name in counts}, "est_minutes": _num(p.get("est_minutes")),
            "binding_constraint": s.engine(p.get("binding_constraint")), "narrative": s.engine(p.get("narrative"))}


def _plan(plan: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"archetypes": _strs(plan.get("archetypes")), "sentence": s.engine(plan.get("sentence")),
            "rungs": [_rung(r, s) for r in _dicts(plan.get("rungs"))],
            "wont_attempt": s.engine_lines(plan.get("wont_attempt")),
            "stop_conditions": s.engine_lines(plan.get("stop_conditions")),
            "seed_queries": s.model_lines(plan.get("seed_queries")),
            "preview": _projected(plan.get("preview"), _preview, s)}


def _model_field(field: Any, s: _Screen) -> dict[str, Any]:
    field = _dict(field)
    return {"value": s.model(field.get("value")), "status": _str(field.get("status")),
            "evidence": _evidences(field.get("evidence"), s)}


def _seller_model(model: dict[str, Any], s: _Screen) -> dict[str, Any]:
    """What Phiuto read from the visitor's own site — without the buying group, and with the name net over every
    sentence and quote: the seller's own pages can name a founder too."""
    icp = _dict(model.get("icp"))
    price = model.get("price_band")
    return {"seller_name": _str(model.get("seller_name")), "seller_domain": _str(model.get("seller_domain")),
            "seller_country": _str(model.get("seller_country")), "language": _str(model.get("language")),
            "offer": _model_field(model.get("offer"), s), "category": _model_field(model.get("category"), s),
            "value_props": [{"claim": s.model(v.get("claim")), "proof": s.model(v.get("proof")),
                             "status": _str(v.get("status")), "evidence": _evidences(v.get("evidence"), s)}
                            for v in _dicts(model.get("value_props"))],
            "qualifying_attributes": [_model_field(f, s) for f in _dicts(model.get("qualifying_attributes"))],
            "disqualifiers": [_model_field(f, s) for f in _dicts(model.get("disqualifiers"))],
            "icp": {"sectors": s.model_lines(icp.get("sectors")), "size_min": _opt_int(icp.get("size_min")),
                    "size_max": _opt_int(icp.get("size_max")), "geographies": s.model_lines(icp.get("geographies")),
                    "company_types": s.model_lines(icp.get("company_types")), "status": _str(icp.get("status"))},
            "competitors": [{"name": _str(c.get("name")), "angle": s.model(c.get("angle")),
                             "status": _str(c.get("status"))} for c in _dicts(model.get("competitors"))],
            "timing_signals": [_model_field(f, s) for f in _dicts(model.get("timing_signals"))],
            "price_band": _model_field(price, s) if isinstance(price, dict) else None,
            "named_customers": s.names(model.get("named_customers")), "tone": s.model(model.get("tone")),
            "pages_read": [s.url(url) for url in _strs(model.get("pages_read"))],
            "gaps_flagged": s.mixed_lines(model.get("gaps_flagged"))}


def _stated(item: dict[str, Any], s: _Screen, *texts: str, names: tuple[str, ...] = ()) -> dict[str, Any]:
    """A playbook item: its ``texts`` through the model rules, its ``names`` as they are, and its status and
    evidence — the shape every claim, trigger, alternative and message of a segment has."""
    return {**{name: _str(item.get(name)) for name in names}, **{text: s.model(item.get(text)) for text in texts},
            "status": _str(item.get("status")), "evidence": _evidences(item.get("evidence"), s)}


def _recipe(r: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {"id": _str(r.get("id")), "archetype": _str(r.get("archetype")), "source_type": _str(r.get("source_type")),
            "query": s.model(r.get("query")), "qualify_with": _strs(r.get("qualify_with")),
            "rationale": s.model(r.get("rationale")), "source_url": s.url(r.get("source_url")),
            "verified": _bool(r.get("verified")), "origin": _str(r.get("origin"))}


def _segment(seg: dict[str, Any], s: _Screen) -> dict[str, Any]:
    return {
        "id": _str(seg.get("id")), **_stated(seg, s, "name", "rationale"),
        "tier_rule": s.model(seg.get("tier_rule")), "sectors": s.model_lines(seg.get("sectors")),
        "seed_customers": s.names(seg.get("seed_customers")),
        "criteria": [_criterion(c, s) for c in _dicts(seg.get("criteria"))],
        "disqualifiers": [_stated(c, s, "text") for c in _dicts(seg.get("disqualifiers"))],
        "triggers": [_stated(t, s, "description", "where_observable", names=("signal_type",))
                     for t in _dicts(seg.get("triggers"))],
        "alternatives": [_stated(a, s, "angle", names=("name", "kind")) for a in _dicts(seg.get("alternatives"))],
        "messaging": [_stated(m, s, "pillar", "proof") for m in _dicts(seg.get("messaging"))],
        "recipes": [_recipe(r, s) for r in _dicts(seg.get("recipes"))],
        "evidence_count": _int(seg.get("evidence_count")), "order_facts": s.model_lines(seg.get("order_facts")),
    }


def _playbook(playbook: dict[str, Any], model: dict[str, Any], goal: dict[str, Any]) -> dict[str, Any]:
    """The playbook a public scout runs (Ruling 59), field by field (REVISION 9): the run's vouching plus the
    playbook's own competitors and sectors — never its seed customers, a customer named after its founder would
    vouch for that founder."""
    segments = _dicts(playbook.get("segments"))
    s = _Screen(_allow(model, goal)
                 | namesafe.firm_set(*(_str(a.get("name")) for seg in segments for a in _dicts(seg.get("alternatives"))))
                 | namesafe.vouchable(*(sector for seg in segments for sector in _strs(seg.get("sectors")))))
    return {
        "version": _int(playbook.get("version")), "mode": _str(playbook.get("mode")),
        "created_at": _str(playbook.get("created_at")), "content_key": _str(playbook.get("content_key")),
        "summary": s.model(playbook.get("summary")), "segments": [_segment(seg, s) for seg in segments],
        "assumptions": [{"text": s.model(a.get("text")), "falsifier": s.model(a.get("falsifier")),
                         "status": _str(a.get("status"))} for a in _dicts(playbook.get("assumptions"))],
        "open_questions": [{"question": s.model(q.get("question")), "default": s.model(q.get("default")),
                            "cost_of_default": s.model(q.get("cost_of_default"))}
                           for q in _dicts(playbook.get("open_questions"))],
        "plan_30_60_90": [{"day": _int(p.get("day")), "segment_id": _str(p.get("segment_id")),
                           "action": s.model(p.get("action")), "target": s.model(p.get("target")),
                           "basis": s.model(p.get("basis"))} for p in _dicts(playbook.get("plan_30_60_90"))],
        "flags": s.mixed_lines(playbook.get("flags")),
        "sources_read": [s.url(url) for url in _strs(playbook.get("sources_read"))],
        "skipped": _strs(playbook.get("skipped")),
    }


_OPTION_LISTS = ("exclusions", "competitors", "persona_titles", "target_list")


def _options(options: Any, market: list[str]) -> dict[str, Any]:
    """The run's options as the service set them (Ruling 12) — the envelope's size, never its money. Their
    ``geographies`` are :func:`_market`'s list, ``market``: the view names one set of places (C1 review M-2)."""
    options = _dict(options)
    return {"n_leads": _opt_int(options.get("n_leads")), "geographies": list(market),
            # what a visitor left out is theirs, and the link is shared: never echoed
            **{name: [] if name == "exclusions" else _strs(options.get(name)) for name in _OPTION_LISTS},
            "capacity_per_week": _opt_int(options.get("capacity_per_week")),
            "brief": withhold(options.get("brief"), HARD), "language": _str(options.get("language")),
            "review": _bool(options.get("review")), "thorough": _bool(options.get("thorough")),
            "max_minutes": _opt_num(options.get("max_minutes"))}


def _market(options: Any) -> list[str]:
    """Where the visitor asked the scout to look (C1), so the page can say "Looking in Sweden, Norway": the run's
    geographies that are canonical names of ``geo.MARKETS`` — the only kind a public start writes there
    (``tenancy._market_places``) — once each, at most ``geo.MAX_MARKETS``. A row written any other way names no place
    here, nor in the view's ``options.geographies``, which is this list too. ``[]``: the visitor named none, and the
    model read where the site sells (``goal.geographies`` says what it read)."""
    places = [place for place in _strs(_dict(options).get("geographies")) if geo.canonical_market(place) == place]
    return list(dict.fromkeys(places))[:geo.MAX_MARKETS]


def _projected(value: Any, project: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any] | None:
    return project(value, *args) if isinstance(value, dict) else None


# ── the second layer: keys and euros, over whatever the first one built ──────


def _personal(value: Any) -> bool:
    return isinstance(value, dict) and value.get("scope") == "personal_work"


# An engine id is twelve hex characters (``models.short_id``), and one of twelve digits is also the shape of a phone number
# with a calling code in front (~0.4% of ids): in a field that IS an id (``id``, ``lead_id``, ``criterion_id`` …) the phone
# rule does not read it. Only there, and only that shape — a bare phone number in any other field is still withheld.
_ID_VALUE = re.compile(r"[0-9a-f]{12}")


def _id_key(key: str) -> bool:
    return key == "id" or key.endswith("_id")


def _scrubbed(value: Any, key: str = "") -> Any:
    """The key net (layer 3): every key of :data:`DROP_KEYS` at any depth, a contact route of ``scope ==
    "personal_work"`` wherever it sits, a string with a euro amount (whole; a list drops it), and a number JSON
    cannot carry (NaN, infinity: ``None``). A new dict and new lists — nothing it is given is changed. ``key`` is the
    field the value sits in: an engine id in an id field is no phone number (:data:`_ID_VALUE`)."""
    if isinstance(value, dict):
        if _personal(value):
            return {}
        kept = {k: _scrubbed(item, k) for k, item in value.items()
                if isinstance(k, str) and k not in DROP_KEYS and not _personal(item)}
        if value.get("scope") == "generic" and "kind" in value and isinstance(value.get("value"), str):
            kept["value"] = value["value"]          # ``_company_route`` chose it: the company's own role mailbox
        return kept
    if isinstance(value, list):
        return [_scrubbed(item, key) for item in value
                if not _personal(item) and not (isinstance(item, str) and EURO.search(item))]
    if isinstance(value, str):
        if _id_key(key) and _ID_VALUE.fullmatch(value):
            return value
        return "" if EURO.search(value) else _contactless(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _contactless(text: str) -> str:
    """The contact net (layer 3, B2 review privacy-01), on EVERY string whatever wrote it: an e-mail address, a handle, a
    profile link or a phone number is a person's whoever's words it sits in, so unlike the name net it needs no vouching
    and no provenance — 186 of the 256 text fields of the projection let one through before. A URL keeps only its host
    when its path carries one (``namesafe.safe_url``) — or when it is an account's page on a platform whose addresses
    cannot say whether the account is a person's (``wa.me/<number>``, ``t.me/<handle>``: ``contact.account_page``; the
    platform's documentation and a repository on a code host are not one); any other string is withheld whole. A
    company's GENERIC route is exempt (:func:`_scrubbed`): it is the one place an address is the answer.

    A Swedish personnummer is masked wherever it stands (``redact.mask_personnummer``: a sole trader's org.nr IS its
    owner's, and the engine masks only the stored result — a model, a plan, an event or a source row quotes the page as
    read), and an address that carries one keeps its host (:func:`_personnummer_in_url`)."""
    if text.startswith(("http://", "https://")):
        url = namesafe.safe_url(text)
        if url:
            parts = urlsplit(url)
            if contact.account_page(parts.hostname or "", parts.path) or _personnummer_in_url(url):
                return _host_only(url)
        return url
    return "" if namesafe.has_contact(text) else redact.mask_personnummer(text)


# How far back a date in an address reads as a timestamp's rather than a birth date (:func:`_personnummer_in_url`).
_TIMESTAMP_YEARS = 15


def _personnummer_in_url(url: str) -> bool:
    """Does ``url`` carry a personnummer (``redact.find_personnummer``) that is not a timestamp? An address is full of
    them — "/backup-20261007-1530", "?t=2610071530" — and about one in ten whose date and time pass the check digit reads
    as a personnummer (review 2026-10-07). Twelve digits, or ten, whose date is of the last :data:`_TIMESTAMP_YEARS`
    years (or next year) and whose last four read as a time of day are a timestamp: the personnummer they could also be
    is a child's, and a sole trader's org.nr — the one a scout's pages print — is an adult's. Any other is a person's
    wherever it stands, a path segment, a query value or a slug token: a random ten-digit id that passes the checks
    (about one in 140) costs its path, the safe side."""
    this_year = date.today().year
    for found in redact.find_personnummer(url):
        digits = re.sub(r"[^0-9]", "", found)
        year = int(digits[:4]) if len(digits) == 12 else 2000 + int(digits[:2])
        day, hour, minute = int(digits[-6:-4]), int(digits[-4:-2]), int(digits[-2:])
        if not (this_year - _TIMESTAMP_YEARS <= year <= this_year + 1 and day <= 31 and hour <= 23 and minute <= 59):
            return True
    return False


_LABELLED = frozenset({"engine", "tier"})


def _event_data(value: Any, key: str = "") -> Any:
    """Free-form data (an event's), which no projection shapes: counts, codes and domains today, a model's search
    angle (seed.py), and whatever a later event adds — so every string is held to :data:`HARD` AND the name net by
    default (B2 review M-3), and an engine or a tier is named as the sources explorer names it (:func:`_visitor_label`,
    review M-2). A list keeps its length: a string withheld in it is ``""``."""
    if isinstance(value, dict):
        return {k: _event_data(item, k if isinstance(k, str) else "") for k, item in value.items()}
    if isinstance(value, list):
        return [_event_data(item) for item in value]
    if isinstance(value, str):
        if _id_key(key) and _ID_VALUE.fullmatch(value):
            return value                                # an engine id, not a phone number (:data:`_ID_VALUE`)
        return namesafe.safe_text(withhold(_visitor_label(value) if key in _LABELLED else value, HARD))
    return value


# ── the three doors ──────────────────────────────────────────────────────────


def public_view(run: dict[str, Any], *, token: str) -> dict[str, Any]:
    """A stored run (``Store.get_run``'s row) as an anonymous visitor may read it — a NEW object; ``run`` is never
    changed. ``id`` is the share ``token``: the engine's run id never leaves. ``error`` is one sentence of
    :data:`PUBLIC_VOCAB` and ``error_help`` its code only (Ruling 25)."""
    run = _dict(run)
    model, goal = _dict(run.get("model")), _dict(run.get("goal"))
    s = _Screen(_allow(model, goal))
    stopped = _public_error(run.get("error"), _str(run.get("status")))
    market = _market(run.get("options"))
    # the domains the visitor left out, typed or carried over from their earlier scout: the link's readers are not told
    theirs = frozenset(isolated_site(e) for e in _strs(_dict(run.get("options")).get("exclusions"))) - {""}
    view = _scrubbed({
        "id": token, "created_at": _str(run.get("created_at")), "updated_at": _str(run.get("updated_at")),
        "status": _str(run.get("status")), "stage": _str(run.get("stage")), "website": _str(run.get("website")),
        "error": stopped[1] if stopped else None, "error_help": {"code": stopped[0]} if stopped else None,
        "options": _options(run.get("options"), market), "market": market,
        "model": _projected(run.get("model"), _seller_model, s),
        "goal": _projected(run.get("goal"), _goal, s, _persona_screen(model, goal), theirs),
        "plan": _projected(run.get("plan"), _plan, s),
        "strategy": _projected(run.get("strategy"), _playbook, model, goal),
        "result": _projected(run.get("result"), _result, model, goal, theirs),
    })
    # an address whose path reads as a name is cut to its host: said, so that "scout again" does not send the cut one
    # back as the seller's website
    if view["website"] != _str(run.get("website")):
        view["website_cut"] = True
    return view


def _lane(value: Any) -> str:
    """A lane of the provenance record, or :data:`NEUTRAL_LANE` for anything its vocabulary does not name."""
    return value if isinstance(value, str) and value in SOURCE_LANES else NEUTRAL_LANE


def _counted(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """The data of an aggregate or study event, rebuilt from its named keys (:data:`_EVENT_KEYS`; a fetch event's
    per-lane totals, bucket by bucket), scalars only, a lane as :func:`_lane` reads it — the totals of lanes it does
    not know added into the neutral one's; any other kind's data as it came."""
    if kind == "fetch":
        lanes: dict[str, dict[str, int]] = {}
        for name, totals in _dict(data.get("lanes")).items():
            if isinstance(name, str):
                into = lanes.setdefault(_lane(name), dict.fromkeys(_FETCH_BUCKETS, 0))
                for bucket in _FETCH_BUCKETS:
                    into[bucket] += _int(_dict(totals).get(bucket))
        return {"lanes": lanes}
    keys = _EVENT_KEYS.get(kind)
    if keys is None:
        return data
    kept = {key: data[key] for key in keys
            if isinstance(data.get(key), (str, int)) and not isinstance(data.get(key), bool)}
    return {**kept, "lane": _lane(kept["lane"])} if "lane" in kept else kept


def public_event(event: dict[str, Any]) -> dict[str, Any] | None:
    """One ledger entry as a visitor's stream carries it — or ``None``, not sent, for a kind that is not one of
    :data:`_SENT_KINDS` and a study the record's vocabulary does not name (privacy-07). ``seq``, ``ts`` and ``kind``
    as they are; the message withheld for the kinds that quote a page or the seller (Ruling 45), one sentence of the
    vocabulary for an error, and STRICT for the rest; ``data`` — only the named counts and identifiers for the
    aggregate and study kinds (:func:`_counted`) — held to HARD, the name net and the key net (:func:`_event_data`)."""
    event = _dict(event)
    kind, message = _str(event.get("kind")), event.get("message")
    if kind not in _SENT_KINDS or (kind == "study" and _str(_dict(event.get("data")).get("study")) not in SOURCE_LANES):
        return None
    if kind == "error":
        said = PUBLIC_VOCAB[_stop_code(_str(message), "failed")]
    elif kind in _QUOTING_KINDS:
        said = ""
    else:
        said = withhold(message, STRICT)
    data = _dict(event.get("data"))
    if kind == "rejected" and data.get("reason") == "excluded_by_seller":
        data = {**data, "domain": ""}       # it can be one the visitor left out: the stream says only that one was
    return _scrubbed({"seq": _int(event.get("seq")), "ts": _str(event.get("ts")), "kind": kind, "message": said,
                      "data": _event_data(_counted(kind, data))})


def _visitor_label(value: Any) -> str:
    """An engine's name as a visitor reads it: never the provider's (Ruling 22)."""
    label = _str(value)
    return "provider_search" if "openai" in label.casefold() else label


def public_source(item: dict[str, Any], *, allow: frozenset[str] = frozenset()) -> dict[str, Any]:
    """One row of the sources explorer (Ruling 22, REVISIONS 6 and 7), as the lane table says (``lanes.LANE_POLICY``):
    the snippet only for the lanes that read company data (``snippet_public``), a lane the record does not name read
    as :data:`NEUTRAL_LANE` (privacy-07); every snippet served, and the title of every lane the table name-filters —
    every lane but the official statistics (Phiuto's own publisher-and-dataset labels): a register can list a sole
    trader and a job ad can name who to write to — through the name and contact nets (``namesafe.safe_text``) and
    withheld whole when it still reads as someone's; URLs whose path names
    someone cut to their host; the engine's name a visitor's label; ``meta`` reduced to what the explorer shows.
    ``allow``: what the caller vouches for (``namesafe.allow_set``). The public route vouches for nothing: a visitor's
    rows were written through the same net with no vouching (``context.Ctx._write``), so vouching here could never
    show more of them. A row on a user's own Reddit profile (:func:`_users_own`), whatever lane filed it, keeps its
    counts and nothing that leads to them: no community, no title, no snippet, and only the host of its address."""
    item = _dict(item)
    lane, meta = _lane(item.get("lane")), _dict(item.get("meta"))
    policy = LANE_POLICY[lane]      # a lane of the record, or the neutral one: both in the table
    s = _Screen(allow)
    title = s.quote(item.get("title")) if policy.title_name_filtered else _str(item.get("title"))
    users_own = _users_own(meta.get("subreddit"), item.get("url"))
    url = _host_only if users_own else s.url
    kept_meta = {key: (url(meta[key]) if key == "final_url" else meta[key]) for key in _SOURCE_META
                 if key in meta and (meta[key] is None or isinstance(meta[key], (str, int, float, bool)))
                 and not (key == "subreddit" and users_own)}
    return _scrubbed({
        "seq": _int(item.get("seq")), "ts": _str(item.get("ts")), "kind": _str(item.get("kind")), "lane": lane,
        "engine": _visitor_label(item.get("engine")), "tier": _visitor_label(item.get("tier")),
        "query": s.model(item.get("query")), "url": url(item.get("url")),
        "title": "" if users_own else title,
        "snippet": s.quote(item.get("snippet")) if policy.snippet_public and not users_own else "",
        "outcome": _str(item.get("outcome")), "bytes": _int(item.get("bytes")), "meta": kept_meta,
    })


# ── booking links (K1, ledger Ruling 77) ─────────────────────────────────────

# The site's bar for a live signal (LeadDossier.tsx LIVE_SIGNAL; deliver.py's "With a live signal").
_LIVE_SIGNAL = 0.3
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _booking_link(provider: str, url: str) -> BookingLink | None:
    """The stored link, read again through the provider table: the one URL a public answer carries that is not cut by
    the name net — a Calendly link is the seller's own name (calendly.com/anna-svensson/30min), which the seller chose
    to hand to prospects — so only a URL that ``booking.parse_booking_link`` rebuilds to itself, for its provider,
    leaves; anything else is no link."""
    try:
        link = booking.parse_booking_link(url)
    except BookingLinkError:
        return None
    return link if (link.provider, link.url) == (provider, url) else None


def _pages(kept: Booking) -> list[Any]:
    """The pages a visitor may be told of: a status of ``booking.STATUSES`` and a lead id of the engine's shape."""
    return [page for page in kept.pages
            if page.status in booking.STATUS_LABELS and booking.LEAD_ID.fullmatch(page.lead_id)]


def public_booking(kept: Booking, *, delete_token: str = "") -> dict[str, Any]:
    """A scout's booking link as the share link reads it (``GET /api/public/runs/{token}/booking``): ``{provider, url,
    links: [{lead_id, status, label}], counts: {<status>: n}}`` — the label beside every status, and how many pages
    stand at each. For its OWNER — ``delete_token`` given, which the route has checked (the ``PUT`` and the ``GET``
    with ``X-Phiuto-Delete``) — each link also carries its page's address, ``page_url_path``, derived again from that
    token (``booking.page_token``: nothing stored could say it). Never for the share link: it is meant to be forwarded,
    and a page's address opens the page and takes its reports (K1g M1). No link: ``provider`` and ``url`` empty, no
    page."""
    link, pages = _booking_link(kept.provider, kept.url), _pages(kept)
    counts = dict.fromkeys(booking.STATUSES, 0)
    if link is None:
        return {"provider": "", "url": "", "links": [], "counts": counts}
    for page in pages:
        counts[page.status] += 1
    return {"provider": link.provider, "url": link.url, "counts": counts,
            "links": [{"lead_id": page.lead_id,
                       **({"page_url_path": booking.page_path(booking.page_token(delete_token, page.ref))}
                          if delete_token else {}),
                       "status": page.status, "label": booking.STATUS_LABELS[page.status]} for page in pages]}


def booking_export(kept: Booking) -> dict[str, Any] | None:
    """What an export adds once a scout has booking pages: ``{provider, url, pages: [{lead_id, status, label}]}`` —
    never a page's address: an export is the share link's file (K1g M1). ``None`` while there is no page."""
    answer = public_booking(kept)
    if not answer["links"]:
        return None
    return {"provider": answer["provider"], "url": answer["url"], "pages": answer["links"]}


def _reason_to_call(lead: dict[str, Any]) -> dict[str, Any]:
    """The lead's one reason to get in touch now — the signal the site highlights (LeadDossier.tsx ``reasonToCall``):
    the strongest live signal the scout CONFIRMED, then the most recent; the first of equals. ``{}`` for none."""
    best: dict[str, Any] = {}
    best_key: tuple[float, float] | None = None
    for signal in _dicts(lead.get("signals")):
        strength = _num(signal.get("strength"))
        if strength < _LIVE_SIGNAL or not _bool(signal.get("verified")):
            continue
        age = _opt_int(signal.get("age_days"))
        key = (float(strength), -float(age) if age is not None else -math.inf)
        if best_key is None or key > best_key:
            best, best_key = signal, key
    return best


def public_book(view: dict[str, Any], opened: OpenedPage, *, embed_domain: str) -> dict[str, Any]:
    """A booking page as its prospect reads it (``GET /api/public/book/{token}``), from the scout's PROJECTION
    (``public_view``: every text already through the name, contact and money nets, and through them again here): the
    seller's name and offer, the prospect's company and the one reason to call now — its words (the type's own when the
    net withheld them), its source and its date — beside the link, the ref the provider is told, what the page opens
    (``booking.opens``: ``embed_url`` for a framed provider whose frame can be told ``embed_domain``, ``linkout_url``
    for the rest), the day it closes — when its scout does; the day, never the second, which would say to the second
    when the scout ran (K1g LOW g) — and its status and label."""
    page, link = opened.page, _booking_link(opened.provider, opened.url)
    model, result = _dict(view.get("model")), _dict(view.get("result"))
    lead = next((item for item in _dicts(result.get("leads")) if item.get("id") == page.lead_id), {})
    reason = _reason_to_call(lead)
    evidence = _dicts(reason.get("evidence"))
    opens = booking.opens(link, ref=page.ref, embed_domain=embed_domain) if link is not None else {}
    closes = _str(opened.expires_at)[:10]
    said = _scrubbed({
        "expires_on": closes if _DAY.fullmatch(closes) else "",
        "seller": {"name": _str(model.get("seller_name")), "offer": _str(_dict(model.get("offer")).get("value"))},
        "prospect": {"company": _str(_dict(lead.get("company")).get("name")), "why_now": _str(reason.get("summary")),
                     "source_url": _str(evidence[0].get("url")) if evidence else "",
                     "source_date": _str(reason.get("date"))},
        "status": page.status, "label": booking.STATUS_LABELS.get(page.status, "")})
    return {"provider": link.provider if link else "", "url": link.url if link else "", "ref": page.ref, **opens,
            **said}
