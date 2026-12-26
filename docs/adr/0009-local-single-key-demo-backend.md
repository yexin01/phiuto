# ADR-0009 — The first backend is a local, single-key demo: SQLite, OpenAI, search in place of the register, no profile fetching

**Status:** Accepted
**Decided:** 2026-09-18
**Review trigger:** the first run for a seller who is not us — a design partner, an investor's own
site in a meeting, anything where the output leaves this machine. At that moment decisions 1, 2 and
6 below stop being demo conveniences and become product risks, and `identity/13`'s E6 (the written
legitimate-interest assessment) must exist first. Revisit sooner if a live run shows the
person-identifiable rate from public pages alone is below ~50% (`identity/08` E2) — that would mean
decision 5 is costing more than it protects.

> **Update 2026-12-25:** the seller-site spider named in the Scrapling note below is removed: every mode reads a site
> through the gateway ([ADR-0027](0027-polite-fetching-and-ai-use-preferences.md), third review).

> **Update 2026-12-25:** no page layout is fingerprinted any more. A grid remembered from one reading hid the page's other
> grids on the next, so every run now reads a page as it is that day, and no `adaptive.sqlite3` is written. One that an
> earlier version left is deleted when its workspace is opened.

> **Update 2026-09-21 — the review trigger fired; [ADR-0011](0011-hosted-bring-your-own-key-product.md) is the successor decision.**
> The founder asked for a product external clients can use. Decisions 1, 2 and 6 are answered there:
> SQLite stays, but as **one file per client workspace** beside a control-plane database; OpenAI
> stays, on the **client's own key, which is never stored**; "one tenant, no auth" becomes accounts,
> sessions and request guards in a `hosted` mode that refuses to boot when misconfigured. Everything
> below remains true of `PHIUTO_MODE=local`, which is still the default and still this demo. **What
> the trigger demanded and is still missing: E6.** `docs/legal/` now holds a draft assessment, but no
> professional has read it, and this record's requirement — that it "must exist first" — is not met
> until one has.

> **Update 2026-09-21 — decision 3 is partly superseded by [ADR-0010](0010-cost-ordered-discovery-ladder.md).**
> Its premise — "there is no register API reachable with only an OpenAI key" — is false for some
> markets: Norway's and Finland's registers, and Wikidata, need no credential at all. Web search no
> longer *stands in for* the register; it is the **last rung** of a cost-ordered ladder (open
> registers → the operator's self-hosted SearXNG → the client's metered search). What decision 3
> existed to protect is unchanged: every candidate, from any tier, is a lead to fetch and never a fact.

> **Update 2026-09-18 (later) — Scrapling becomes the scraping layer; decision 4 is reversed.**
> At the founder's request `scrapling[fetchers]` 0.4.15 was added (+17 packages → 44; all wheels, all
> outside the cooldown, `uvlockscan` clean; approved through the `dependencies` HARD STOP), plus a
> Chromium binary via `scrapling install` — downloaded from outside PyPI, in no lockfile, invisible to
> the guard. **Decision 4 ("no headless browser") no longer holds:** empty JavaScript shells are
> rendered in real Chromium, capped per run. The alternative this record rejected — "a browser binary
> is a very large, non-wheel install" — was true and was accepted anyway, knowingly, for the yield.
> **Decision 5 holds and gets sharper:** Scrapling's *defaults* are evasive (Chrome TLS fingerprint,
> fabricated User-Agent, `Referer: google.com` — verified against a local server), so the default
> tiers disable each of them explicitly, and a bot wall is reported as `blocked`, not climbed. The
> evasion tiers (`StealthyFetcher` + `solve_cloudflare`, impersonation, referer spoofing, proxy
> rotation) are fully wired behind `PHIUTO_STEALTH=1`, **off by default by the founder's decision**;
> robots.txt and the deny-list hold in both postures. Flipping that switch for real use contradicts
> `identity/01`, `05` and deck annex A6 as written, and needs those amended first. Two things found
> while integrating, both now enforced by tests: the browser engine has **no SSRF protection** (a
> route guard is installed through `page_setup`; the test first shows the attack succeed unguarded),
> and Scrapling's adaptive storage **keeps an element's own text** — so only the people *grid* is
> ever fingerprinted, never a card, and erasure drops that company's fingerprints. The spider fetches
> outside the gateway; its policy is restated as configuration (one domain, already gateway-checked;
> `robots_txt_obey`; the honest session; `follow_redirects="safe"`).
>
> **Update 2026-09-18 (same day) — OpenAI's tool surface, checked against the live docs.** The
> first cut used one tool, `web_search`, with default settings. Three things changed. **(1) A bug,
> not a feature:** the model list and price table were written from stale knowledge — they began at
> `gpt-5.5` priced at roughly a third of its real rate, so the "hard" budget ceiling would have let
> about three times its value through. Models are now `gpt-5.6-terra` / `gpt-5.6-luna`, the meter
> prices each call by the model that answered from the published list, and an unknown model prices
> at the most expensive row. **(2) Decision 2's "eight declared seams" is now nine:** function
> calling adds `people.explore`, a bounded tool-using loop — which is `identity/13` §4's seam 7.
> Its one fetch tool runs in our process through the gateway, and its output is grounded against
> pages we opened, so decision 5 and the "not reduced" list both still hold. **(3) `web_search` is
> tuned** (`user_location`, `filters.blocked_domains`, and `include` for every consulted source,
> which feeds a model-free corroboration step), and the long-running agentic search is available as
> an opt-in. Rejected, with reasons, in `backend/README.md`: `computer_use` above all — it would
> browse outside the gateway, which is the one control the demo refused to reduce.

## Context

`identity/12`–`14` specify the backend: Python, **Postgres** as the single store, a single-leader
orchestrator with worker-claimed tasks, **Claude primary** with swappable providers, a company
**register** as the seed of the universe, a headless-browser service, multi-tenant EU hosting, and
an ~18–20 week build for 2–3 engineers (`13` §2, §9). None of it was built.

The founder asked for something narrower and sooner: a demo that runs locally where **the only
thing supplied is an OpenAI API key**, and the only thing typed is **the seller's website** — every
other input optional — returning leads "ready to reach", with why each could or could not succeed
and how to approach it. That contract rules out any component that needs its own account,
credential, service or install step. This record is the list of places where that contract beat the
architecture docs, so that each one is a recorded decision and not drift.

`identity/00` says: *if a spec contradicts these docs, either the artifact is wrong or the docs need
updating — don't let both versions live.* This ADR is the third option that sentence leaves out:
the artifact is a **deliberately reduced demo**, the docs stay the target, and the differences are
enumerated here with their reasons.

## Decision

`backend/` is a single Python package (`phiuto`) run as one process: `uv run python -m phiuto`.

1. **SQLite, not Postgres.** The store is the `sqlite3` that ships with Python, one file under
   `backend/var/` (gitignored — it holds personal data once run live). The shape stays honest to
   `12` where that is free: an append-only event ledger carrying identifiers and counts and never
   field values (R6), a payload cache keyed by URL, and an erasure index of peppered hashes that
   blocks re-collection.
2. **OpenAI, not Claude-primary.** One provider, because the contract is one key. The engine depends
   on a two-method `LLM` protocol (`phiuto/llm.py`), so `13` §2's "providers swappable" holds in
   code: another provider is a second class, not a rewrite. Models are called at **eight declared
   seams**, each with a strict typed schema (`phiuto/schemas.py`); scoring, confidence, routing,
   budgets and evaluation are deterministic. A model never produces a confidence score.
3. **Web search stands in for the register.** There is no register API reachable with only an OpenAI
   key, so `search.pattern` / `search.provider_grounded` (`14` §3.2) build the universe. The rule
   that makes this safe is `14`'s own: **search output is a fetch lead, never a fact.** Every
   candidate's website is re-fetched through the gateway and tested; a search claim that cannot be
   grounded on a page we fetched is kept only as `verified: false` and weighted down.
4. **No headless browser.** Pages that render client-side only are rejected as
   `unresolvable_entity` with that reason stated, rather than silently missed.
5. **Profile pages are never fetched.** The gateway deny-lists professional-network and social
   hosts outright. `profile.confirm` (`14` §3.4) is therefore not implemented; the person dial is
   raised instead by **corroboration from a second independence group** — press, an event page, an
   annual report. `01` and `13` §4 permit confirming a role from a profile *within platform terms*;
   the demo does not attempt to work out what those terms allow, so it does not read them at all.
6. **One tenant, no auth.** The server binds to loopback, refuses non-loopback `Host` headers and
   cross-origin state changes, and has no login. RLS, tenancy and the processor flow (`03`
   constraint 8's second flow) are not exercised because there is one seller: the person at the
   keyboard.
7. **In-process orchestration.** `asyncio` tasks with semaphores, not a task table with leases.
   Companies still flow individually through the spine, which is the part of `13` §5 that matters
   for the envelope.

What was **not** reduced, because reducing it would make the demo lie: grounding on every extracted
value; observed-never-derived contact routes; the `unreachable` lead class; three-dial confidence
with a minimum headline; the visible rejected set; hard budget and wall-clock ceilings; explicit
termination; the fetch gateway's SSRF rules; and a golden run on a **synthetic** corpus so no real
person's data is in git or CI.

## Alternatives considered

**Postgres in Docker, per `12`** — the faithful option. It lost on the contract: it adds an install,
a running service and a connection string to a demo whose entire pitch is "one key, one URL".
SQLite costs nothing to reverse for a single-tenant demo, and the multi-tenant features Postgres
was chosen for (RLS, `SKIP LOCKED`, advisory-lock leadership) have nothing to do here.

**Claude as the provider, per `13`** — lost to the founder's explicit instruction, and to one
practical fact: OpenAI's Responses API ships a first-party `web_search` tool, which is what makes
decision 3 possible with one key. With Claude the demo would have needed a second credential for a
search API. The seam keeps this reversible.

**A real register source (Bolagsverket, allabolag)** — the correct seed for Sweden and `13`'s own
open item #1. It lost because it is a second credential and an unanswered licence question
(retention, redistribution). Search is a worse seed — lower recall, and biased toward companies
that are already visible — and the demo says so in the plan it shows the seller.

**Reading profile pages "within terms" to confirm roles** — what `01` describes. It lost because
"within terms" is a legal determination nobody has made (`13` §12 item 3), and a demo that gets
this wrong does so on a real person's data. Refusing is the conservative reading and costs only
confidence, which the dossier reports honestly.

**Headless rendering** — would recover the SPA-only sites. It lost on the dependency posture
(ADR-0008: a browser binary is a very large, non-wheel install) for a share of sites `13` §11
itself only estimates.

**Wiring the existing `/internal/lead-engine-demo` frontend page to this API** — tempting, because
that page already looks like the product. It lost because ADR-0002 and `.claude/CLAUDE.md` hold the
site to a static, two-page, no-API surface, and a client component fetching `localhost` from a
Vercel-deployed page is a broken experience for every visitor but one. The demo serves its own UI
from `backend/phiuto/ui/` instead, sharing the site's palette and nothing else.

## Consequences

**What this buys.** A seller's website in, a worked pipeline out, on a laptop, for a few euros, with
every claim clickable to the page it came from — which is `13` §1's definition of done minus the
infrastructure. The grounding gates and the confidence arithmetic are the real thing, exercised by
98 tests that need neither a key nor the internet.

**What it does not prove.** Nothing about `13`'s envelope (no warm universe, no register), nothing
about multi-tenancy or the security floor beyond the gateway, and nothing about E2's
person-identifiable rate — the first live runs *are* that experiment and should be read as one.

**Personal data, stated plainly.** A live run collects real people's names and titles, and work
addresses their employer published. It is stored in `backend/var/`, on this machine only, and is
erasable per person (`POST /api/erase`). **E6 — the written assessment `08` requires before any
external run — does not exist.** Running this against real companies for our own evaluation is
within what `08` E2 already describes doing by hand; delivering the output to anyone else is the
review trigger above.

**ADR-0008's trigger fired here.** This is the first runtime Python dependency: `openai`, `httpx`,
`pydantic`, `fastapi`, `uvicorn` (+ `pytest` for dev) — 27 packages, all from pypi.org, all wheels,
installed with `uv sync --no-build`. `tools/guard/uvlockscan.mjs` passes the lockfile clean.
`[tool.uv] exclude-newer` holds every version outside the guard's 14-day cooldown rather than
acking past it. What ADR-0008 left open stays open: no signature verification exists for PyPI, and
there is no blocking advisory audit for Python in CI.

**The project is a *virtual* uv project** (no `[build-system]`), so nothing is built or installed
for the project itself and no build backend is fetched from outside the lockfile. The cost is that
there is no `phiuto` console script; it is run as a module.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/README.md`](../../backend/README.md) | How to run it, what it does, what it deliberately does not |
| [`../../backend/phiuto/llm.py`](../../backend/phiuto/llm.py) | The provider seam (decision 2) and the hard budget ceiling |
| [`../../backend/phiuto/gateway.py`](../../backend/phiuto/gateway.py) | SSRF rules and the deny-list that implements decision 5 |
| [`../../backend/phiuto/htmltext.py`](../../backend/phiuto/htmltext.py) | The grounding check every extracted value passes through |
| [`../../backend/phiuto/store.py`](../../backend/phiuto/store.py) | Decision 1; the ledger, the cache, the erasure index |
| [`../../backend/tests/test_golden.py`](../../backend/tests/test_golden.py) | The golden run: what the engine must refuse, asserted |
| [`../../identity/13-architecture-phase-1-goals.md`](../../identity/13-architecture-phase-1-goals.md) | The build this is *not* — §2's decisions are the ones reduced above |
| [`0008-python-backend-toolchain-uv.md`](0008-python-backend-toolchain-uv.md) | The toolchain this inherits, and the trigger that fired |
