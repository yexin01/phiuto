"""Settings. One required value: ``OPENAI_API_KEY``. Everything else has a default.

``.env`` is read from ``backend/.env`` first, then the repo root — a twelve-line
parser rather than a dependency (``docs/adr/0008``: the count does not grow
without a decision). Real environment variables always win over the file.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def load_env() -> dict[str, str]:
    merged: dict[str, str] = {}
    for candidate in (REPO_ROOT / ".env", BACKEND_DIR / ".env"):
        merged.update(_parse_env_file(candidate))
    merged.update(os.environ)
    return merged


# ── reading the environment: the ONE set of parsers (architecture plan WP11) ─────────────────────────────────────────
# ``config`` (local settings), ``hosting`` (the hosted and public envelope) and the sidecar all read the same variables;
# each used to spell "is this on?" and "is this a number?" itself, and the spellings had drifted (a truthy set with
# "on", one without; a deployment sidecar that read a flag more loosely than the server).

FLAG_YES = frozenset({"1", "true", "yes", "on"})
# ``PHIUTO_OFFLINE`` keeps the narrower set it has always had: "offline" swaps every network call for fixtures, so a
# spelling nobody documented ("on") must not switch it on by accident. ``deploy/register-sync.py`` repeats both sets
# (it is stdlib-only and cannot import this module); ``tests/test_config.py`` pins them equal.
OFFLINE_YES = frozenset({"1", "true", "yes"})


def env_text(env: Mapping[str, str], key: str, default: str = "") -> str:
    """The value, stripped; ``default`` when it is unset or blank."""
    return (env.get(key) or "").strip() or default


def env_flag(env: Mapping[str, str], key: str, default: bool = False, *, yes: frozenset[str] = FLAG_YES) -> bool:
    """A yes/no: the ``default`` when the variable is UNSET, otherwise whether its value (stripped, any case) is in
    ``yes``. A variable set to the empty string is an answer, and it is "no" — as it always was."""
    if key not in env:
        return default
    return env[key].strip().lower() in yes


def env_list(env: Mapping[str, str], key: str, sep: str = ",") -> list[str]:
    """The non-blank, stripped items of a ``sep``-separated value."""
    return [item.strip() for item in env.get(key, "").split(sep) if item.strip()]


def env_float(env: Mapping[str, str], key: str, default: float, *, low: float = -math.inf,
              high: float = math.inf) -> float:
    """A number from the environment, or the default, clamped to ``[low, high]``. Finite only: ``nan`` and ``inf``
    parse as floats and then quietly disable whatever they were meant to bound — ``min(nan, 25)`` is ``nan``, so a
    ``nan`` budget passes every ceiling, and ``int(nan)`` stopped the boot (B1c REVISION 3). A public boot refuses a
    number it cannot read instead (``hosting._positive``); this parser is for what has a sensible default."""
    try:
        value = float(env.get(key, "") or default)
    except (ValueError, OverflowError):
        value = default
    if not math.isfinite(value):
        value = default
    return min(high, max(low, value))


def env_int(env: Mapping[str, str], key: str, default: int, *, low: int | None = None, high: int | None = None) -> int:
    """``int`` of :func:`env_float`, which is always finite — so this cannot raise either (``PHIUTO_PORT=nan`` did)."""
    return int(env_float(env, key, default, low=-math.inf if low is None else low,
                         high=math.inf if high is None else high))


def _ceiling_eur(env: Mapping[str, str], key: str) -> float:
    """A spending ceiling; unset or 0 is none. Unlike the other numbers, one that cannot be read stops the boot: the
    default here is NO ceiling, so ``10,5`` falling back to it would drop the protection the operator wrote down."""
    raw = env.get(key, "").strip()
    try:
        value = float(raw) if raw else 0.0
    except (ValueError, OverflowError):
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} must be a number of euros, 0 (no ceiling) or more, with a decimal point.")
    return value


# Tried in order until the account accepts one. A name the account does not
# have costs one failed call, never a failed run. Verified against
# developers.openai.com/api/docs/models on 2026-09-18:
#   strong = the "balanced intelligence/cost" tier — planning, search, the approach draft
#   fast   = the cost-optimised tier — per-page extraction, where volume is
# The flagship (gpt-6-astra, 5x the price) is opt-in via PHIUTO_MODEL, not a default:
# nothing in this pipeline is bottlenecked on raw model capability.
# gpt-6.1-sol (OpenAI's current Sol; same list price as gpt-6-sol, cheaper cached input — founder decision D1, 2026-10-06), gpt-6-sol and gpt-6-luna (released 2026-09-22) lead each ladder: cheaper than the gpt-5.6 pair they
# precede, and an account without them falls through at the cost of one failed call (L1 REVISION 5).
# A retired or retiring model is never a rung (a failed call today, a broken run once every rung above it is
# refused): o4-mini and gpt-4.1-nano shut down on 2026-10-23, gpt-5 and gpt-5-mini on 2026-12-11; gpt-4.1 and
# gpt-4.1-mini follow on 2027-01-14 and gpt-5.1 on 2027-04-01. Their price rows stay below, for a pinned model
# and for a run already on record.
STRONG_MODELS = ["gpt-6.1-sol", "gpt-6-sol", "gpt-5.6-terra", "gpt-5.4", "gpt-5.2"]
FAST_MODELS = ["gpt-6-luna", "gpt-5.6-luna", "gpt-5.4-mini"]

# USD per 1M tokens: (input, cached input, output). developers.openai.com/api/docs/pricing,
# 2026-09-18. The budget ceiling is only as honest as this table, so an UNKNOWN model is
# priced at the most expensive non-"pro" row — an estimate may run high, never low.
PRICES_USD: dict[str, tuple[float, float, float]] = {
    # re-read on the pricing page 2026-09-29 (L1 REVISION 5): each of these was unknown here (gpt-6-*: priced 5x and
    # 100x too high) or matched a dearer family by prefix (gpt-4o-mini as gpt-4o, gpt-4.1-nano as gpt-4.1). An
    # embedding model bills input only, so its cached rate is its input rate and its output rate is zero.
    "gpt-6-sol": (2.0, 0.2, 10.0), "gpt-6.1-sol": (2.0, 0.1, 10.0), "gpt-6-luna": (0.1, 0.01, 0.5), "gpt-4o-mini": (0.15, 0.075, 0.6),
    "gpt-4.1-nano": (0.1, 0.025, 0.4), "o3": (2.0, 0.5, 8.0), "o4-mini": (1.1, 0.275, 4.4),
    "text-embedding-3-small": (0.02, 0.02, 0.0),
    "gpt-6-astra": (10.0, 1.0, 50.0), "gpt-5.6-sol": (4.0, 0.4, 20.0), "gpt-5.6-terra": (2.0, 0.2, 12.0),
    "gpt-5.6-luna": (0.2, 0.02, 1.2), "gpt-5.5": (5.0, 0.5, 30.0), "gpt-5.4-mini": (0.75, 0.075, 4.5),
    "gpt-5.4-nano": (0.2, 0.02, 1.25), "gpt-5.4": (2.5, 0.25, 15.0), "gpt-5.2": (1.75, 0.175, 14.0),
    "gpt-5.1": (1.25, 0.125, 10.0), "gpt-5-mini": (0.25, 0.025, 2.0), "gpt-5-nano": (0.05, 0.005, 0.4),
    "gpt-5": (1.25, 0.125, 10.0), "gpt-4.1-mini": (0.4, 0.1, 1.6), "gpt-4.1": (2.0, 0.5, 8.0),
    "gpt-4o": (2.5, 1.25, 10.0),
    # Re-checked against the pricing page on 2026-09-21, when a client's own money moved behind this
    # table. Longest-prefix matching had two holes: the bare "gpt-5.6" alias (= sol) fell through to
    # the "gpt-5" row at a third of its price, and every "-pro" model priced as its base family at a
    # sixth to a twelfth of its real rate. No cached-input discount is listed for the pro rows, so
    # cached tokens are priced as fresh ones there.
    "gpt-5.6": (4.0, 0.4, 20.0), "gpt-5.5-pro": (30.0, 30.0, 180.0), "gpt-5.4-pro": (30.0, 30.0, 180.0),
    "gpt-5-pro": (15.0, 15.0, 120.0),
}
UNKNOWN_MODEL_PRICE_USD = (10.0, 1.0, 50.0)
UNKNOWN_PRO_PRICE_USD = (30.0, 30.0, 180.0)   # a "-pro" model this table has never heard of
USD_PER_WEB_SEARCH_CALL = 0.010          # $10 / 1k calls; search content tokens are billed as input
# the older preview tool on a NON-reasoning model: $25 / 1k calls, its search content tokens free (on a reasoning model
# it is $10 / 1k, as web_search). Read on developers.openai.com/api/docs/pricing 2026-09-29 (security handoff llm-09).
USD_PER_WEB_SEARCH_PREVIEW_CALL = 0.025
USD_TO_EUR = 0.92
_SNAPSHOT = re.compile(r"-\d{4}-\d{2}-\d{2}")


def price_for(model: str) -> tuple[float, float, float]:
    """A known model's row, or a DATED snapshot of one ('gpt-5.6-terra-2026-08-01' prices as gpt-5.6-terra). Anything
    else is unknown and priced high: a prefix match priced 'gpt-5.7' as the bare 'gpt-5' row and 'gpt-4o-mini' as
    'gpt-4o' (L1 REVISION 3). An unknown pro model never inherits a base family's row."""
    name = model.strip()
    family = name[:-11] if _SNAPSHOT.fullmatch(name[-11:]) else name
    if family in PRICES_USD:
        return PRICES_USD[family]
    return UNKNOWN_PRO_PRICE_USD if "-pro" in name else UNKNOWN_MODEL_PRICE_USD


@dataclass
class Settings:
    # repr=False: a Settings object travels into every stage of every run, and in the hosted
    # product this field holds a *client's* key for the life of that run (docs/adr/0011). One
    # stray log line or exception repr must not be able to print it.
    openai_api_key: str = field(default="", repr=False)
    model_strong: str = ""
    model_fast: str = ""
    offline: bool = False
    data_dir: Path = BACKEND_DIR / "var"
    host: str = "127.0.0.1"
    port: int = 8000
    # the envelope (identity/13 §5) — all hard ceilings (03 constraint 5)
    default_n_leads: int = 10
    max_n_leads: int = 50
    budget_eur: float = 4.0
    max_minutes: float = 20.0
    # what a workspace's runs may spend in one UTC day and one UTC month, on top of each run's own ceiling
    # (control.over_ceiling); 0 = no ceiling
    day_eur: float = 0.0
    month_eur: float = 0.0
    candidate_multiplier: int = 4
    max_waves: int = 3
    # the spine and discovery refinements of docs/PIPELINE-STEP-3-4-DISCOVER-SPINE.md — each with a switch that gives the
    # earlier behaviour back, and read once per run. ``assess_cache`` stays off until its privacy review is answered.
    spine_admission: bool = True    # D1/D2: the expensive stage waits for a slot, best candidate first
    deep_slack: int = 1             # D1: how many companies beyond the goal may be inside that stage at once
    candidate_prior: bool = True    # D3: the queue is ordered by how likely a candidate is to fit
    jev_prior: bool = True          # with Jev on: its ICP-fit judgement of a register row sets that prior (phiuto/jevprior.py)
    jev_people_links: bool = True   # with Jev on: it picks the homepage links that present a team, before the exploration agent
    adaptive_supply: bool = True    # D4: the next wave's size follows the measured yield
    rejection_replan: bool = True   # D5: a new wave is told what the last one got wrong
    rules: bool = True              # rules proposed from marks, applied once the seller switches one on (ADR-0031)
    overlap_stages: bool = True     # D6: the people search and the company's own signals run together
    second_look: bool = True        # D7: one more page for a hard criterion the first pages could not decide
    second_look_max: int = 20       # …and the extra pages one run may read that way, shared by rank; 0 = none
    memory: bool = True             # a workspace remembers its companies; a later run skips them (ADR-0024)
    assess_cache: bool = False      # D8: a company's assessment is reused across runs of the same store
    assess_cache_days: int = 7      # …and for how long (the sweep removes it at the pages' own age if that is sooner)
    prompt_cache_key: bool = True   # D9: the model provider is told which prompts share a prefix
    source_bandit: bool = True      # D10: paid search angles are ordered by what the earlier waves yielded
    history: bool = True            # docs/adr/0029: what runs cost and yielded prices and orders the next run
    # docs/PIPELINE-STEP-5-6-7: what happens between waves and at delivery
    early_stop: str = "visitor"     # E2: "off" | "visitor" | "always" — end a run whose next wave is not worth its price
    marginal_omega: float = 0.25    # E2: a wave that counts at most this share of the first wave's gain ends the run
    deficit_replan: bool = True     # E3/R1: the next wave is aimed at what the last one got wrong
    angle_dedupe: bool = True       # R3: a wave never re-asks an earlier question
    llm_angles: bool = True         # R2: one fast-model call per wave proposes angles (templates are the fallback)
    crm_triage_columns: bool = True  # V3: the CRM presets carry route, confidence, timing and angle
    draft_claim_check: str = "numbers"  # V4: "off" | "numbers" | "full" — a draft may not state what no cited fact says
    draft_cap: bool = True          # V5: approach drafts only for the leads that are delivered
    gap_cost_note: bool = True      # V6: the operator's summary says what one more lead cost
    # the fetch gateway
    fetch_timeout_s: float = 14.0
    fetch_max_bytes: int = 2_500_000
    # a page with more tags than this is not parsed (outcome too_large): the parser costs time per tag, a megabyte of
    # "<div>" is 200,000 of them, and the site is chosen by whoever types it in. Ordinary pages hold a few thousand.
    max_html_tags: int = 60_000
    per_domain_interval_s: float = 1.0
    # a candidate whose site says its pages are not for AI systems (Content-Signal ai-input=no, Content-Usage ai-use=n,
    # noai, a TDM reservation) is not given to a model; PHIUTO_HONOUR_AI_PREFERENCES=0 turns that off (ADR-0027)
    honour_ai_preferences: bool = True
    fetch_concurrency: int = 16
    company_concurrency: int = 6
    llm_concurrency: int = 6
    cache_ttl_hours: float = 24.0
    user_agent: str = "PhiutoDemo/0.1 (+local lead-engine demo; respects robots.txt)"
    # the confidence floor below which nothing is routed to automation (14 §8.4)
    automation_floor: float = 0.8
    person_floor: float = 0.5
    # ── the scraping layer (Scrapling) ──
    seller_crawl_pages: int = 18    # Scrapling Spider on the seller's own site
    seller_crawl_seconds: float = 90.0
    render: bool = True             # run JavaScript in real Chromium when a page is an empty shell
    render_cap: int = 25            # rendered fetches per run — they cost seconds each (identity/13 §5)
    render_tabs: int = 3
    render_timeout_s: float = 25.0
    # Evasion is OFF unless the seller turns it on. With it off, a site that refuses automated
    # clients is reported as `blocked`; with it on, the gateway escalates to TLS impersonation,
    # generated browser headers, a spoofed referer, and a stealth browser that solves Cloudflare
    # challenges. robots.txt and the deny-list hold either way. See docs/adr/0009.
    stealth: bool = False
    stealth_proxies: list[str] = field(default_factory=list)   # ProxyRotator — stealth tiers only
    http3: bool = False
    capture_xhr: str = ""           # regex: keep matching XHR bodies from rendered pages
    dns_over_https: bool = False
    # bounded exploration (identity/13 seam 7): caps on the model-driven fetch loop
    explore_max_rounds: int = 6
    explore_max_fetches: int = 8
    # which model tier runs the exploration loop (``people.explore``, the dearest per-company seam). "strong" is what it has
    # always been; "fast" is for an operator who wants to measure the saving against the labelled leads first
    # (docs/NEXT-STEPS-PLAN-2026-10-06.md: cheap-model routing waits for E1 labels), so the default does not move.
    explore_tier: str = "strong"
    # ── the discovery ladder (docs/adr/0010): free sources first, the client's key last ──
    registers: bool = True          # open company registers + Wikidata: free, no credential
    # Sweden's digitally filed annual reports (docs/PIPELINE-STEP-5-6-7 E-2): a company's average head-count, where its report
    # states one, decides the size criterion the register's file cannot. Inert until `python -m phiuto.filings_se` has built
    # the directory; ``filings_lookup_cap`` is the most reports one run reads (one range request each)
    filings_se: bool = True
    filings_lookup_cap: int = 40
    # SCB's business-register API (phiuto/scb_api.py): the employee-size CLASS of a Swedish company. OFF without a key, which an
    # operator gets by registering at registreraafr.scb.se; the local demo's only (hosting refuses it, like the other
    # vendors whose terms are not signed). ``scb_lookup_cap`` is the most companies one run may ask about
    scb_api_key: str = field(default="", repr=False)
    scb_lookup_cap: int = 60
    # The Google Maps check on one lead (phiuto/places_google.py, docs/adr/0022): a few live facts beside a company the
    # seller is looking at, never a source of leads. ON only with all three of key, check and ack, in local mode (hosting
    # refuses the key and the flag elsewhere): the ack is the operator's statement that they read the notice about what is
    # sent and under whose terms. The caps are requests this program counts before it sends them.
    google_maps_api_key: str = field(default="", repr=False)
    google_maps_check: bool = False
    google_maps_ack: bool = False
    google_maps_per_run: int = 25
    google_maps_monthly_pro: int = 4500
    google_maps_monthly_enterprise: int = 900
    # OpenStreetMap places as a lead source (phiuto/places_osm.py): businesses on the map that state a website, in the sectors a
    # plan names. OFF by default (a new third-party recipient: it is sent a country code and a sector tag set, nothing a client
    # wrote) and refused in public mode; ``osm_places_max`` bounds the objects one query returns.
    osm_places: bool = False
    osm_places_max: int = 400
    osm_overpass_url: str = ""      # the Overpass interpreter to ask ("" = the public overpass-api.de); only that host is contacted
    # Overture Maps places (phiuto/places_overture.py), imported by the operator into the register directory and read locally:
    # no request leaves at run time. OFF by default, and inert until `python -m phiuto.places_overture import` has built the
    # index; ``overture_places_max`` bounds the companies one query of a run is served.
    overture_places: bool = False
    overture_places_max: int = 400
    searxng_url: str = ""           # the operator's self-hosted SearXNG; "" = no free search tier
    pixelrag_url: str = ""          # PixelRAG's search API (docs/adr/0014); "" = off; needs searxng_url; local mode only
    # docs/adr/0026: search providers with a key. OFF without one, local mode only, PAID (never under PHIUTO_PAID_SEARCH=never)
    linkup_api_key: str = field(default="", repr=False)
    mojeek_api_key: str = field(default="", repr=False)
    # what one request is booked at against the run's ceiling, in EUR: set above each list price, erring high
    linkup_eur_per_call: float = 0.01
    mojeek_eur_per_call: float = 0.01
    search_query_cap: int = 60      # free-search queries one run may spend
    paid_search: str = "fallback"   # fallback | always | never — OpenAI web_search on the client's key
    contact: str = ""               # operator contact for the open-data APIs' User-Agent (Wikimedia asks for one)
    # docs/adr/0013: a licensed people-data provider for the person rung. OFF unless the operator names one AND holds its
    # token — and the founder amends identity/01 first (the ADR says why). "treg" is the one adapter there is.
    people_provider: str = ""
    treg_token: str = field(default="", repr=False)     # a secret: treg bills the holder per hit
    treg_max_cost_usd: float = 0.10     # the most one lookup may cost, whatever treg's waterfall would try (its default is $1)
    people_lookup_cap: int = 25         # lookups one run may make
    people_eur_per_hit: float = 0.0083  # applied when the provider does not state its charge: treg's "from $0.0089"
    linkedin_lookup: bool = True    # read a lead's public profile link from SEARCH RESULTS; never fetches LinkedIn
    # docs/adr/0013: the company's own LinkedIn page, read from SEARCH RESULTS only (a company, not a person —
    # so it stays on in a public scout, which switches linkedin_lookup off). Never fetches LinkedIn either.
    linkedin_company_lookup: bool = True
    # The Reddit study (plan workstream E): Reddit's official Data API through an app the OPERATOR registered — used
    # only when all three are set — and otherwise search results about reddit.com, never a reddit.com page (its
    # robots.txt is "Disallow: /" for everyone). Reddit's terms for commercial use are the operator's to accept.
    # repr=False: a secret.
    reddit_client_id: str = ""
    reddit_client_secret: str = field(default="", repr=False)
    reddit_user_agent: str = ""
    # The Hacker News study (C3): Algolia's keyless public search API for Hacker News, never a news.ycombinator.com
    # page. On unless the operator switches it off: Algolia receives the market words the study asks (the category, its
    # competitors, value phrases), and its terms for commercial use are the operator's to accept.
    hackernews: bool = True
    # progress Ruling 63: every provider search the studies buy in one run counts here — in a visitor's scout, one for a
    # study lane its free search answered with nothing (a company's LinkedIn page, the Reddit study, a company's news)
    # and a LinkedIn lookup with no working free tier; in any run, the Reddit study's one when no free search tier is
    # configured or it failed
    study_paid_cap: int = 12
    # docs/adr/0013, founder decision relayed 2026-09-28: a PUBLIC scout collects and shows companies and
    # the ROLE to reach, never a named person. tenancy.run_settings sets people=False for a public run;
    # every other mode keeps people=True and behaves exactly as before. Not read from the environment.
    people: bool = True
    # The run's output is read by an anonymous visitor, not by the operator or a signed-in client: no
    # money, no key, no provider talk in the sentences the engine writes. Set only by tenancy.run_settings.
    visitor: bool = False
    # Where the shared register indexes live (docs/adr/0012). NOT tenant data: limited companies'
    # names, towns and industry codes only. The hosted product swaps `data_dir` per workspace
    # (docs/adr/0011) and must NOT get a copy per workspace — so this is its own field, which a
    # dataclasses.replace(data_dir=…) leaves pointing at the one shared copy. None = data_dir.
    register_dir: Path | None = None
    extra: dict[str, str] = field(default_factory=dict)
    # Which of phiuto-12's extras run and what each may spend per run (``phiuto.extras.ExtrasFlags``), from the
    # PHIUTO_EXTRAS / PHIUTO_EXTRA_* family of variables (INTEGRATION-extras §5). None — a Settings built by hand —
    # reads as the defaults (``extras.flags_of``). Typed Any and built inside get_settings: config cannot import
    # extras at its top (extras → llm → config is a cycle). Not to be confused with ``extra`` above.
    extras_flags: Any = None
    typesafe_api_key: str = field(default="", repr=False)
    typesafe_base_url: str = "https://api.typesafe.ai/v1/systemone"
    typesafe_timeout_s: float = 10.0
    use_jev: bool = True
    # Standing scouts (watch.py, docs/adr/0025), local mode only: the server ticks them itself only when asked to, and
    # all unattended runs of one calendar month together stay under the ceiling, above each scout's own.
    scheduler: bool = False
    unattended_month_eur: float = 20.0
    watch_max: int = 5              # how many standing scouts a workspace may hold

    @property
    def jev_api_key(self) -> str:
        return self.typesafe_api_key

    @property
    def jev_api_url(self) -> str:
        return self.typesafe_base_url


    @property
    def registers_path(self) -> Path:
        return self.register_dir or self.data_dir

    @property
    def open_data_user_agent(self) -> str:
        return f"{self.user_agent.split(' (')[0]} (open-data client; {self.contact or 'no contact configured'})"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "phiuto.sqlite3"

    @property
    def has_key(self) -> bool:
        return bool(self.openai_api_key) or self.offline


def get_settings() -> Settings:
    env = load_env()
    s = Settings(
        openai_api_key=env.get("OPENAI_API_KEY", "").strip(),
        model_strong=env.get("PHIUTO_MODEL", "").strip(),
        model_fast=env.get("PHIUTO_MODEL_FAST", "").strip(),
        offline=env_flag(env, "PHIUTO_OFFLINE", yes=OFFLINE_YES),
        host=env.get("PHIUTO_HOST", "127.0.0.1"),
        port=env_int(env, "PHIUTO_PORT", 8000),
        # bounded, like every number a typo could turn into a runaway run: a negative budget or time is none
        default_n_leads=env_int(env, "PHIUTO_N_LEADS", 10, low=1, high=Settings.max_n_leads),
        budget_eur=env_float(env, "PHIUTO_BUDGET_EUR", 4.0, low=0.0, high=100.0),
        max_minutes=env_float(env, "PHIUTO_MAX_MINUTES", 20.0, low=0.0, high=240.0),
        # the bounds keep a typo from searching for ever; a run's budget and clock still stop it first
        max_waves=env_int(env, "PHIUTO_MAX_WAVES", 3, low=1, high=6),
        candidate_multiplier=env_int(env, "PHIUTO_CANDIDATE_MULTIPLIER", 4, low=1, high=10),
        day_eur=_ceiling_eur(env, "PHIUTO_DAY_EUR"),
        month_eur=_ceiling_eur(env, "PHIUTO_MONTH_EUR"),
    )
    # Throughput. At least one slot (zero would stop the run for ever), and few enough that one process stays polite to
    # sites and inside a new OpenAI account's rate limit
    s.company_concurrency = env_int(env, "PHIUTO_COMPANY_CONCURRENCY", s.company_concurrency, low=1, high=12)
    s.llm_concurrency = env_int(env, "PHIUTO_LLM_CONCURRENCY", s.llm_concurrency, low=1, high=16)
    s.fetch_concurrency = env_int(env, "PHIUTO_FETCH_CONCURRENCY", s.fetch_concurrency, low=1, high=32)
    # Never above the 24 hours a cached page is reused for today: what says so to people (the privacy drafts, the
    # hosted payload sweep) is written for that window
    s.cache_ttl_hours = env_float(env, "PHIUTO_CACHE_TTL_HOURS", s.cache_ttl_hours, low=1.0, high=24.0)
    s.render = env_flag(env, "PHIUTO_RENDER", True)
    s.render_cap = env_int(env, "PHIUTO_RENDER_CAP", 25)
    s.stealth = env_flag(env, "PHIUTO_STEALTH")
    s.stealth_proxies = env_list(env, "PHIUTO_PROXIES")
    s.http3 = env_flag(env, "PHIUTO_HTTP3")
    s.capture_xhr = env.get("PHIUTO_CAPTURE_XHR", "").strip()
    s.dns_over_https = env_flag(env, "PHIUTO_DOH")
    s.honour_ai_preferences = env_flag(env, "PHIUTO_HONOUR_AI_PREFERENCES", True)
    s.registers = env_flag(env, "PHIUTO_REGISTERS", True)
    s.filings_se = env_flag(env, "PHIUTO_FILINGS_SE", True)
    s.filings_lookup_cap = env_int(env, "PHIUTO_FILINGS_LOOKUP_CAP", 40, low=0, high=200)
    s.scb_api_key = env_text(env, "SCB_API_KEY")
    s.scb_lookup_cap = env_int(env, "PHIUTO_SCB_LOOKUP_CAP", 60, low=0, high=500)
    s.google_maps_api_key = env_text(env, "GOOGLE_MAPS_API_KEY")
    s.google_maps_check = env_flag(env, "PHIUTO_GOOGLE_MAPS_CHECK")
    s.google_maps_ack = env_flag(env, "PHIUTO_GOOGLE_MAPS_TERMS_ACK")
    s.google_maps_per_run = env_int(env, "PHIUTO_GOOGLE_MAPS_PER_RUN", 25, low=0, high=200)
    s.google_maps_monthly_pro = env_int(env, "PHIUTO_GOOGLE_MAPS_MONTHLY_PRO", 4500, low=0, high=100_000)
    s.google_maps_monthly_enterprise = env_int(env, "PHIUTO_GOOGLE_MAPS_MONTHLY_ENTERPRISE", 900, low=0, high=100_000)
    s.osm_places = env_flag(env, "PHIUTO_OSM_PLACES")
    s.osm_places_max = env_int(env, "PHIUTO_OSM_PLACES_MAX", 400, low=10, high=400)
    s.osm_overpass_url = env_text(env, "PHIUTO_OVERPASS_URL")
    s.overture_places = env_flag(env, "PHIUTO_OVERTURE_PLACES")
    s.overture_places_max = env_int(env, "PHIUTO_OVERTURE_PLACES_MAX", 400, low=10, high=2000)
    s.searxng_url = env.get("PHIUTO_SEARXNG_URL", "").strip()
    s.pixelrag_url = env.get("PHIUTO_PIXELRAG_URL", "").strip()
    s.linkup_api_key = env.get("LINKUP_API_KEY", "").strip()
    s.mojeek_api_key = env.get("MOJEEK_API_KEY", "").strip()
    s.linkup_eur_per_call = env_float(env, "PHIUTO_LINKUP_EUR_PER_CALL", 0.01, low=0.0, high=1.0)
    s.mojeek_eur_per_call = env_float(env, "PHIUTO_MOJEEK_EUR_PER_CALL", 0.01, low=0.0, high=1.0)
    s.search_query_cap = env_int(env, "PHIUTO_SEARCH_QUERY_CAP", 60, low=0, high=1000)   # bounded: a typo must not lift the cap off a run
    s.paid_search = env.get("PHIUTO_PAID_SEARCH", "fallback").strip().lower() or "fallback"
    s.contact = env.get("PHIUTO_CONTACT", "").strip()
    # a deployment identifies itself honestly, under its own name — the default says "demo"
    s.user_agent = env.get("PHIUTO_USER_AGENT", "").strip() or s.user_agent
    s.people_provider = env.get("PHIUTO_PEOPLE_PROVIDER", "").strip().lower()
    s.treg_token = env_text(env, "TREG_TOKEN")
    s.treg_max_cost_usd = env_float(env, "PHIUTO_TREG_MAX_COST_USD", 0.10, low=0.001, high=5.0)
    s.people_lookup_cap = env_int(env, "PHIUTO_PEOPLE_LOOKUP_CAP", 25, low=0)
    s.people_eur_per_hit = env_float(env, "PHIUTO_PEOPLE_EUR_PER_HIT", 0.0083, low=0.0, high=5.0)
    s.linkedin_lookup = env_flag(env, "PHIUTO_LINKEDIN_LOOKUP", True)
    s.linkedin_company_lookup = env_flag(env, "PHIUTO_LINKEDIN_COMPANY_LOOKUP", True)
    s.reddit_client_id = env_text(env, "REDDIT_CLIENT_ID")
    s.reddit_client_secret = env_text(env, "REDDIT_CLIENT_SECRET")
    s.reddit_user_agent = env_text(env, "REDDIT_USER_AGENT")
    s.hackernews = env_flag(env, "PHIUTO_HACKERNEWS", True)
    s.study_paid_cap = env_int(env, "PHIUTO_STUDY_PAID_CAP", 12, low=0)
    s.typesafe_api_key = env_text(env, "TYPESAFE_API_KEY")
    s.typesafe_base_url = env_text(env, "TYPESAFE_BASE_URL", "https://api.typesafe.ai/v1/systemone")
    s.typesafe_timeout_s = env_float(env, "TYPESAFE_TIMEOUT_S", 10.0, low=1.0, high=60.0)
    s.use_jev = env_flag(env, "PHIUTO_USE_JEV", True)
    s.spine_admission = env_flag(env, "PHIUTO_SPINE_ADMISSION", True)
    s.deep_slack = env_int(env, "PHIUTO_DEEP_SLACK", 1, low=0, high=10)
    s.candidate_prior = env_flag(env, "PHIUTO_CANDIDATE_PRIOR", True)
    s.jev_prior = env_flag(env, "PHIUTO_JEV_PRIOR", True)
    s.jev_people_links = env_flag(env, "PHIUTO_JEV_PEOPLE_LINKS", True)
    s.adaptive_supply = env_flag(env, "PHIUTO_ADAPTIVE_SUPPLY", True)
    s.rejection_replan = env_flag(env, "PHIUTO_REJECTION_REPLAN", True)
    s.rules = env_flag(env, "PHIUTO_RULES", True)
    s.overlap_stages = env_flag(env, "PHIUTO_OVERLAP_STAGES", True)
    s.second_look = env_flag(env, "PHIUTO_SECOND_LOOK", True)
    s.second_look_max = env_int(env, "PHIUTO_SECOND_LOOK_MAX", 20, low=0, high=100)
    s.memory = env_flag(env, "PHIUTO_MEMORY", True)
    s.assess_cache = env_flag(env, "PHIUTO_ASSESS_CACHE", False)
    s.assess_cache_days = env_int(env, "PHIUTO_ASSESS_CACHE_DAYS", 7, low=1, high=60)
    s.prompt_cache_key = env_flag(env, "PHIUTO_PROMPT_CACHE_KEY", True)
    s.source_bandit = env_flag(env, "PHIUTO_SOURCE_BANDIT", True)
    s.history = env_flag(env, "PHIUTO_HISTORY", True)
    tier = env_text(env, "PHIUTO_EXPLORE_TIER", "strong").lower()
    s.explore_tier = tier if tier in {"strong", "fast"} else "strong"
    early = env_text(env, "PHIUTO_EARLY_STOP", "visitor").lower()
    s.early_stop = early if early in {"off", "visitor", "always"} else "visitor"
    s.marginal_omega = env_float(env, "PHIUTO_MARGINAL_OMEGA", 0.25, low=0.01, high=0.99)
    s.deficit_replan = env_flag(env, "PHIUTO_DEFICIT_REPLAN", True)
    s.angle_dedupe = env_flag(env, "PHIUTO_ANGLE_DEDUPE", True)
    s.llm_angles = env_flag(env, "PHIUTO_LLM_ANGLES", True)
    s.crm_triage_columns = env_flag(env, "PHIUTO_CRM_TRIAGE_COLUMNS", True)
    claim = env_text(env, "PHIUTO_DRAFT_CLAIM_CHECK", "numbers").lower()
    s.draft_claim_check = claim if claim in {"off", "numbers", "full"} else "numbers"
    s.draft_cap = env_flag(env, "PHIUTO_DRAFT_CAP", True)
    s.gap_cost_note = env_flag(env, "PHIUTO_GAP_COST_NOTE", True)
    s.scheduler = env_flag(env, "PHIUTO_SCHEDULER", False)
    s.unattended_month_eur = env_float(env, "PHIUTO_UNATTENDED_MONTH_EUR", 20.0, low=0.0, high=1000.0)
    s.watch_max = env_int(env, "PHIUTO_WATCH_MAX", 5, low=0, high=50)
    from .extras import ExtrasFlags         # here, not at the top: extras → llm → config is a cycle
    s.extras_flags = ExtrasFlags.from_env(env)
    if env.get("PHIUTO_DATA_DIR"):
        s.data_dir = Path(env["PHIUTO_DATA_DIR"]).expanduser()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    # pinned to the BASE data dir here, so a per-workspace data_dir later cannot move it
    s.register_dir = Path(env["PHIUTO_REGISTER_DIR"]).expanduser() if env.get("PHIUTO_REGISTER_DIR") else s.data_dir
    return s
