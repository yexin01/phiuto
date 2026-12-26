# ADR-0010 — Candidates come from a cost-ordered ladder: open registers, then self-hosted search, then the client's metered search

**Status:** Accepted — partly supersedes ADR-0009 decision 3 ("web search stands in for the register"); **corrected on Sweden, and on tier 0's shape, by [ADR-0012](0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md)** (see the update below before relying on anything in this record about Sweden)
**Decided:** 2026-09-21
**Review trigger:** the first live run with the free tiers on. Everything below about *cost* is an
estimate from the plan's own unmeasured per-unit table; that run is the first measurement and should
be read as one. Revisit sooner if (a) the founder decides the engine-profile question in
"Open decision" below, (b) a register changes its API or licence, or (c) a second country becomes a
real market — that is one more adapter, and the point at which a credentialed register (Sweden, UK,
Denmark) is worth an operator-held key.

> **Update 2026-12-25:** the ladder is no longer ordered by cost alone, and it no longer loses what a failure
> interrupts. When the register's last candidates came to (almost) no fit, half of the next wave is left for the
> search tiers and the register makes up what they cannot supply; a run does not stop on diminishing returns before
> any search has been asked, while one could be. The targets a seller names are resolved one by one (registers and
> free search first, then paid search ten to a call, until the run has spent half its budget), and each one nothing
> resolves is listed with the reason. In the free search, an answer with no results and unanswered engines counts as
> a failure, and an open circuit is probed with one query after a minute.

> **Update 2026-09-23 — this record is materially out of date on Sweden and on the shape of tier 0;
> [ADR-0012](0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md) is the correction.**
> Four statements below were true when written and are not true now. **(1) The premise.** This
> record repeated ADR-0009's "no register reachable without a credential" for Sweden, and its
> "Alternatives considered" therefore has Sweden *losing* to an operator account and a licence read,
> with the seller told in words that it "falls back to Wikidata + search". That was right about
> Bolagsverket's *API* and wrong about the *data*: the same base data has been a free weekly bulk
> file, no agreement and no key, since 3 February 2025. **(2) Tier 0 is no longer only "an HTTP
> adapter with no credential".** Sweden's rung is a local SQLite index built from that file by an
> operator command (`registers_se.py`), and it is **first** in the register list — so the tier now
> has two shapes, a live API and a synced file, and the file one carries an ingestion boundary and
> a weekly sync that an adapter does not. **(3) Decision 4's "a website is not resolved unless the
> page prints that company's registration number" is relaxed**, on measurement, by ADR-0012
> decision 5: a front page carrying every distinctive word of the registered name *and* the
> registered town is accepted as a second, weaker confirmation, recorded and shown as weaker. The
> number stays the preferred confirmation and the only one described as certain. **(4) A free
> signal source joined that is not in the table below:** Sweden's open job-ads API (`jobs.py`),
> which orders the register queue by hiring and yields a dated `hiring_relevant_role` signal at no
> model and no search cost. The `Register` seam, the "a lead to fetch, never a fact" rule, the
> fencing of each free tier and the cost ordering are unchanged — that is what ADR-0012 plugs into.
> The open engine-profile decision below now matters more, not less: whether LinkedIn appears in a
> search tier's results is what decides whether ADR-0012 decision 6 does anything at all.

> **Update 2026-09-22 — the playbook's recipes enter the ladder at the free tier.** ADR-0011's
> go-to-market playbook produces search recipes the seller approves. They were handed to the ladder
> only as *angles* for the paid rung — which this record made the rung of last resort, run only for
> a shortfall. With a register configured there rarely is one, so an approved recipe never ran
> (a whole-system review reproduced it: "register 6/10 · free search 0 · list pages 0 · paid 0").
> Now each wave feeds the same wave's recipes to the free tier first: their *verified* list pages
> are mined (`Discovery.mine_many`) and their queries queued ahead of the plan's own
> (`Discovery.add_queries`); the paid angle stays last. Also from that review: a free source's
> exception is logged by type and frames only, never its message — an exception's text can quote a
> person's name, and a container log is outside erasure.

> **Update 2026-12-26:** Wikidata is filed as a lead list, not a register: it decides no criterion and its item id is not a
> registration number, and a company it states two head-counts for has none. The plan's sentence claims a size band only
> where every register behind its total filters by size, and names the countries counted at every size.

## Context

The founder's ask: *clients bring their own API key and nothing else; find the best open-source
tooling to run in our backend so their cost is as low as it can be; and make the search
systematically good, not demo good.*

**What a go-to-market lead search needs, and where the demo stood.**

| Need | Status before this ADR |
|---|---|
| A **systematic universe** — every company that fits, reproducibly, with a total | ✗ Four LLM web-search angles, 10–14 companies each. Non-deterministic, biased toward companies that rank well, no total. ADR-0009 said so itself: "lower recall, and biased toward companies that are already visible" |
| **Cheap structured filters** before any spend (`14` §4.2, step 1) | ✗ None — country and head-count were guessed from the website by a model; size was usually `undecidable` |
| **Entity resolution** — the right legal entity behind a name | ◐ Dedupe by registrable domain only |
| Qualification against the company's own words | ✓ Built, grounded |
| The person who owns the problem, and an **observed** contact route | ✓ Built (`14` §3.4) |
| **Timing signals**, dated and verified | ◐ Built, but one *strong-model + metered search* call **per surviving company** |
| Independent corroboration of the person | ◐ Same call |
| Confidence, routing, the rejected set, budgets, explicit termination | ✓ Built |
| Suppression of existing customers / competitors | ✓ Built |
| A warm universe across runs; watch goals; outcome learning (`14` §9) | ✗ Not built, not in scope here |

**Where the client's money went.** Every discovery step ran through one tool: OpenAI's `web_search`,
attached to the *strong* model — four times to build the universe, once per company for signals, and
again inside the exploration agent. By the plan's own per-unit estimates (`plan.py: _EST` —
**unmeasured**, the demo has never been run live) those search-dependent lines are roughly 60 % of a
ten-lead run. `identity/14` §3.2 had already designed the cheaper layer — `register.enumerate` (cost
class **F**), `directory.enumerate`, `search.pattern` — and ADR-0009 dropped it for one reason: "no
register API reachable with only an OpenAI key". That premise turned out to be false for some
markets, which is what this record acts on.

## Decision

Candidate discovery is a **ladder, cheapest source first**; each tier is asked only for what the
tier above could not supply. It is the spine's own rule — *cheapest disqualifier first* — applied
one level up.

| Tier | Capability (`14` §3.2) | Source | Cost to the client |
|---|---|---|---|
| 0 | `register.enumerate` | Open company registers reachable with **no credential**: Norway (Brønnøysund, NLOD 2.0), Finland (PRH/YTJ, CC BY 4.0); Wikidata (CC0) as the fallback everywhere else | nothing |
| 1 | `search.pattern` + `directory.enumerate` | The **operator's** self-hosted [SearXNG](https://github.com/searxng/searxng) (AGPL-3.0, run unmodified as a separate service). List pages it finds are fetched through the gateway; the cheap model only *chooses among the links the page actually has* | one fast-model call per list page |
| 2 | `search.provider_grounded` | OpenAI `web_search` on the client's key — the only tier until now | the most expensive thing in a run |

1. **SearXNG is the open-source search tool.** It is what the open-source AI-search stacks
   standardise on, it has a plain JSON API, it costs nothing per query, and the client needs no
   account. It replaces the *searching*; reading is done by the cheap model over text **we** fetched.
2. **The same ladder serves signals and corroboration** (`research.py`), which was the largest line:
   free search → gateway fetch → one *fast*-model extraction. It falls back to the paid search only
   when the free tier is **unavailable** — never to double-check that it found nothing. Paying to
   confirm an absence is how a free tier ends up costing what the paid one did.
3. **The exploration agent searches through our tool.** With a free tier present it gets a
   `search_web` function backed by SearXNG and the provider's metered search is not attached at all.
4. **Nothing a free source says is believed** — the rule ADR-0009 kept is kept: *a lead to fetch,
   never a fact*. Register rows and search results become a `Company` whose website is re-fetched
   and tested like any other. Refusals are made in code, and tested: a company the list page does
   not link to; a signal whose URL the model was never shown; a website "resolved" for a register
   row unless the page prints **that company's registration number**.
5. **Industry codes are validated against the register itself.** One cheap call proposes NACE
   classes; each is *counted* in the register (a free request) and dropped if it matches no active
   company. This was not theoretical: checked live on 2026-09-21, both Nordic registers have moved
   to the 2025 classification (NACE Rev. 2.1) — the software class everyone remembers, `62.01`,
   returned **0** companies in Norway and only **dissolved** ones in Finland, while `62.10`
   returned 105 (Norway, 50–250 employees).
6. **What a register adds beyond cost:** a total ("the register lists 105 companies — the whole
   universe, not a sample") for `14` §5.2's preview; a page 2 that is genuinely somewhere new; and
   country and head-count as **deterministic verdicts** with the register record as provenance —
   which turns the run's most commonly `undecidable` criterion (size) into a decided one.
7. **Operator configuration, never client configuration.** `PHIUTO_REGISTERS` (on),
   `PHIUTO_SEARXNG_URL` (off until set), `PHIUTO_PAID_SEARCH=fallback|always|never`,
   `PHIUTO_SEARCH_QUERY_CAP`, `PHIUTO_CONTACT`. With no free tier configured the ladder has one
   rung and the engine behaves exactly as before — the golden run is unchanged.
8. **These calls do not go through the fetch gateway, deliberately.** The gateway exists for
   untrusted URLs and must refuse loopback — where a self-hosted SearXNG lives. `apiclient.py` is
   the opposite case, the same category as the OpenAI endpoint: a host allow-list fixed at
   construction, redirects never followed, politeness kept **process-wide** (every tenant shares
   the same free upstream), an honest User-Agent.

**Personal data.** Register rows can be people: sole proprietorships are named after their owner. Every
adapter requests limited companies only; only company-level fields are read; officers, contact
e-mail and phone on the record are ignored; the raw response is never cached — only the reduced
rows. The corroboration query sends a person's name and employer to the operator's own SearXNG and
onward to its engines; the paid path sent the same to OpenAI.

## Open decision — founder

**Which engines SearXNG may query** (`backend/searxng/settings.yml`). Some engines are reached through
an official API or are open indexes built to be queried (Wikipedia, Wikidata, Wikinews, Mwmbl;
Marginalia and Brave's API with an operator-held key). The engines that make a metasearch engine
*strong* — Google, Bing, DuckDuckGo, Startpage, Qwant — are reached by reading their result pages,
which is against their terms and gets a datacentre IP rate-limited under load. `identity/01` says
Phiuto does "nothing that breaches a platform's terms".

This ships with the **API/open-index profile active and the result-page engines commented out** —
the same posture as `PHIUTO_STEALTH`, for the same reason. It is honest to say what that costs:
booting this configuration on 2026-09-21, one test query returned **7 results from a single small
index, and a news query returned none**. On that profile the free *search* tier will often yield
little, and the ladder then leans on tier 0 above it and tier 2 below it. Turning the other profile
on makes tier 1 strong and is a founder decision that needs `identity/01` amended first. A
middle path that stays inside `identity/01`: an operator-held Brave Search API key — not open
source, but one key for the whole deployment and still nothing for the client to bring.

## Alternatives considered

**Keep OpenAI `web_search` as the only source.** Zero infrastructure, already works. It lost on both
halves of the ask: it is the client's largest cost, and it cannot be *systematic* — it returns the
companies that are good at being found, differently each time, with no total.

**A paid search API held by us (Tavily, Exa, SerpAPI, Brave paid).** Better results than any
self-hosted option, clean terms. It lost because it is not open source, it moves the cost from the
client to us per query, and it makes our margin depend on a vendor's price list. Brave's free API
tier survives as an *optional engine inside SearXNG*, not as a dependency.

**`duckduckgo-search` / `ddgs` or another scraping library in-process.** One less service. It lost
three ways: a new Python dependency (a HARD STOP path, ADR-0008) for a single-engine scraper; the
same terms-of-service problem with no operator-visible switch; and no engine failover, which is the
one thing a metasearch layer is for.

**Common Crawl as the index.** Free and open. It lost because its index answers "which URLs exist
under this domain", not "which companies make plastic parts in Värmland" — it is a `site.map`
accelerator, not a discovery source. Worth revisiting for that.

**Credentialed registers now (Sweden/Bolagsverket, UK Companies House, Denmark CVR).** Sweden is the
wedge market in `identity/`. They lost *for this step* only because each needs an operator account
and a licence read — the reason ADR-0009 gave, which still holds. The adapter seam (`Register`) is
what makes each a ~70-line addition; Sweden falls back to Wikidata + search until then, and the plan
says so to the seller in words.

**Embeddings / a vector index over a crawled corpus.** `identity/12` already decided against it for
the first build; nothing here needs it.

## Consequences

**What this buys.** For a Norwegian or Finnish market the universe comes from a complete, free,
reproducible source and the seed search is often not run at all (tested: `seed.search` absent from
the cost ledger). Signals stop costing a strong-model search per company wherever a free search tier
answers. The cost table shows the free tiers as lines at €0.00, so the saving is visible rather than
asserted.

**What it does not prove.** No live run has happened; there is **no measured cost, latency or yield**
for any of this. Verified live on 2026-09-21: the two register adapters against the real endpoints
(Norway: 105 matches, 33 of the first 50 with a website on file; Finland: 14 of the first 50, and
**no head-count field at all**, so size is still tested on the company's site), the Wikidata adapter
(134 German software companies when it answered — and **it timed out on 2 of 3 attempts**, so it is
capped at 12 s and treated as best-effort), and the SearXNG client against a real instance booted
from the shipped configuration.

**New operational surface.** One more service to run (SearXNG, loopback-only, no limiter — it must
never be public). Its container image comes from Docker Hub: outside PyPI and npm, **invisible to
`tools/guard`**, pinned to a dated tag in `docker-compose.yml` and moved deliberately. No new Python
dependency was added — everything rides on `httpx`.

**Dependence on third parties' goodwill.** Open-data APIs change without notice (both Nordic
registers re-coded their industry classification within the last year). Every adapter therefore
fails *soft* — unavailable means "this tier yielded nothing", the ladder moves down, the run
continues — and the shapes are pinned by tests written from the live responses. "Soft" is enforced
twice, because the first version got it wrong: an independent review reproduced a register
answering *valid JSON in an unexpected shape*, which raised an `AttributeError` past every
`except ApiUnavailable` and failed the whole run — breaking the engine's own promise that no run
ends with nothing. Now (1) everything that reads a response body runs inside a parsing boundary
(`apiclient.expected_shape`) that turns a wrong shape into *unavailable*, and (2) the ladder fences
each free tier, so even a defect nobody has found yet costs a tier and never the run. The tests for
both were checked to fail with the fixes switched off.

**Licence attribution.** PRH data is CC BY 4.0 and NLOD requires naming the source: the register's
name travels on every company it supplied (`Company.register_name`, the criterion's reason, the
plan) so attribution is structural, not a footer someone forgets.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/discover.py`](../../backend/phiuto/discover.py) | The ladder; code validation; list mining; registration-number resolution; register verdicts |
| [`../../backend/phiuto/registers.py`](../../backend/phiuto/registers.py) | The three adapters and the `Register` seam a new country plugs into |
| [`../../backend/phiuto/websearch.py`](../../backend/phiuto/websearch.py) | The SearXNG client; the per-run cap, cache and circuit breaker |
| [`../../backend/phiuto/research.py`](../../backend/phiuto/research.py) | Signals and corroboration on the free tier; "unavailable" versus "found nothing" |
| [`../../backend/phiuto/apiclient.py`](../../backend/phiuto/apiclient.py) | Why these calls bypass the gateway, and what constrains them instead |
| [`../../backend/searxng/settings.yml`](../../backend/searxng/settings.yml) | The engine profiles — where the open decision lives |
| [`../../backend/searxng/README.md`](../../backend/searxng/README.md) | Running the free tiers; every configuration variable |
| [`../../backend/tests/test_discover.py`](../../backend/tests/test_discover.py) | The refusals and the "paid search never ran" proofs |
| [`0009-local-single-key-demo-backend.md`](0009-local-single-key-demo-backend.md) | Decision 3, which this partly supersedes |
| [`../../identity/14-search-engine-design.md`](../../identity/14-search-engine-design.md) | §3.2 and §4.2 — the design this finally implements |
