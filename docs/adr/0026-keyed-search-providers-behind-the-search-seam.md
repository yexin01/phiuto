# ADR-0026 — Search providers with a key sit behind the search seam, off by default

**Status:** Accepted (2026-12-25) — built and tested against the request and answer shapes the providers document. **Neither provider has been called live.** No key may be configured until the owner has confirmed the two points under "Before a key is configured".
**Decided:** 2026-12-25
**Review trigger:** the first live call to either provider (compare the shapes, the codes and the booked cost with what happens); a change of a provider's price or terms; any wish to use one in hosted or public mode.

## Context

Discovery asks free sources first (ADR-0010): open registers, then the operator's own SearXNG, and only for the shortfall OpenAI's metered web search on the client's key. The free search tier's default profile is narrow (Wikipedia, Wikidata, Wikinews, Mwmbl), so a small Nordic firm is often found by none of them, and the step after it is the dearest one in a run: a search fee per call plus the tokens of a strong model reading the results.

Two search APIs run an index of their own and publish terms that allow use inside a product: **Linkup** (EU; about USD 5 per 1,000 queries) and **Mojeek** (UK; about GBP 2–3 per 1,000). `websearch.WebSearch` is already a one-method seam, so either can sit behind it.

## Decision

1. **Two backends, one new module.** `backend/phiuto/searchapis.py` holds `Linkup` and `Mojeek`, each implementing `WebSearch`. Each has an `ApiClient` pinned to its one host: no redirect is followed and no proxy is read from the environment. Mojeek takes its key in the query string, so no URL of a request is logged or stored, and a failed request is raised `from None`.
2. **Off unless the operator configures a key** (`LINKUP_API_KEY`, `MOJEEK_API_KEY`), and **local mode only**: hosted and public servers refuse to boot with either set, the `register-sync` container has both blanked, and `make_sources` builds neither for a visitor's run.
3. **A paid tier, in one place.** A keyed provider is asked only by discovery, only for the candidates the registers and the free search did not supply, and before OpenAI's search, never before a free one. It is never asked under `PHIUTO_PAID_SEARCH=never`. A run makes at most `PHIUTO_SEARCH_QUERY_CAP` requests to the two together. Each request is booked against the run's budget **before** it is sent, at `PHIUTO_LINKUP_EUR_PER_CALL` / `PHIUTO_MOJEEK_EUR_PER_CALL` (default EUR 0.01, above both list prices), and is refused if it would pass the ceiling. The booking is not undone when a request fails.
4. **One provider at a time.** Linkup first; Mojeek only for a query Linkup could not answer. A provider that refuses the key or says the credit or the day's limit is used up is not asked again in that run, nor is one that failed three times in a row.
5. **What is kept.** The run's record holds the query and each result's **address** under the provider's own name and the tier `paid` — no title and no snippet. As everywhere, a result is a lead to fetch, never a fact.

## Before a key is configured

1. **The limit on paid services.** The founder's standing limit is that nothing is paid beyond Jev and OpenAI. A key for either provider is an exception to it, and only the owner can make it.
2. **Each provider's terms on storing results.** From summaries of the providers' published pages, not legally reviewed:
   - Linkup allows use, reproduction and modification of answers for one's own and end users' internal needs inside one's own product, and forbids resale or a wrapper. Confirm in writing that result addresses and the company facts read from those addresses may be kept in a workspace database.
   - Mojeek allows AI and agent use; results may be kept beyond one hour only on a plan with storage rights, and its pages disagree on which plans those are. Confirm the plan before configuring the key: the run's record keeps result addresses.

Both are listed in `docs/security/SUBPROCESSORS.md` with their contract status marked unfilled.

## Also in this work, and not run live

The Wikidata query now asks for the company's own language's label (then English, then the label for all languages) and walks subclasses of the industry class (`wdt:P279*`), falling back to the class itself when that query fails. It was checked offline for shape only; **it has not been run against the live query service**, whose time limit the traversal may exceed.

## Not built

* **Person and news research through a keyed provider.** It stays on the free tier and OpenAI's search: a query naming a person would need its own decision on what may be sent to whom.
* **Paging.** Linkup's API has none; Mojeek's start position is sent but discovery asks one page.
* **A choice of order, per-provider caps, or a cache across runs.** One order, one cap, no cache.
* **A measured comparison.** Whether either provider finds more companies per euro than the current path is unknown; `evalkit` is where that would be measured.

## Alternatives considered

**Brave Search API.** Its terms do not allow storing results, or building a database of them, without a separate storage plan.

**Parallel.** Its terms forbid databases, data resale and most caching of output — what a lead list is.

**Perplexity Search.** The customer does not own the output, and the provider may use the search data.

**Serper and SerpApi.** Scraped Google results: not clean on terms.

**Google Custom Search JSON API.** Closed to new customers and ending in 2027.

**Exa and Tavily.** Whether results may be stored is unclear (older terms restrict it, or none was found). Re-read before either is considered.

**A keyed provider instead of SearXNG, or ahead of it.** It would spend money where a free answer exists. The order of ADR-0010 stands.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/searchapis.py`](../../backend/phiuto/searchapis.py) | The two providers and `KeyedSearch`: the cap, the budget, giving up |
| [`../../backend/phiuto/sources.py`](../../backend/phiuto/sources.py) | When they are built |
| [`../../backend/phiuto/discover.py`](../../backend/phiuto/discover.py) | `_tier_keyed`: where in the ladder they are asked |
| [`../../backend/phiuto/hosting.py`](../../backend/phiuto/hosting.py) | The refusal in hosted and public mode |
| [`../../backend/tests/test_searchapis.py`](../../backend/tests/test_searchapis.py) | Shapes, failures, the key's absence from logs and records |
| [`0010-cost-ordered-discovery-ladder.md`](0010-cost-ordered-discovery-ladder.md) | The ladder these sit inside |
