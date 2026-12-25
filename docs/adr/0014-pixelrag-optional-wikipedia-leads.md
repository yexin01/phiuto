# ADR-0014 — PixelRAG adds Wikipedia article leads to the free search tier, in the local demo only

**Status:** Accepted — extends ADR-0010 tier 1; does not change the ladder
**Decided:** 2026-10-04

> **Update 2026-12-25:** Withdrawn, and the adapter and `PHIUTO_PIXELRAG_URL` are removed: every result it can return is
> on the list discovery drops, while the seller's search terms go to a third party.

**Review trigger:** the first live run with it on. Whether it yields any lead the register, Wikidata and SearXNG did not is **unmeasured**.

## Context

[PixelRAG](https://github.com/StarTrail-org/PixelRAG) serves `POST /search` over screenshots of 8.28M Wikipedia pages. Each hit carries the article's URL. Its index is Wikipedia only, so it will rarely know a small or mid-size company.

## Decision

1. **One use: article addresses as leads.** `phiuto/pixelrag.py` sends a text query (`articles_only`, no images) and keeps hits whose URL is an `https` Wikipedia `/wiki/` address. They are appended after SearXNG's results. Same rule as ADR-0010 decision 4: *a lead to fetch, never a fact* — the gateway still fetches and every claim is still grounded on the page. No tile is read, so no vision-model cost.
2. **Operator opt-in, off by default:** `PHIUTO_PIXELRAG_URL`. It needs `PHIUTO_SEARXNG_URL`: alone it would make a Wikipedia-only index "the free tier" and switch off the paid fallback. It is ignored with a warning otherwise.
3. **Local mode only.** The query leaves the machine for a third party. `load_hosting` refuses the variable in hosted and public mode.
4. **Never sent a person or a news query.** A corroboration query carries a name and an employer. `RunSearch` tells a backend that declares `accepts_person_scope` which queries are person-scoped; news and time-ranged queries are skipped too.
5. **Fails soft.** PixelRAG failing returns SearXNG's answer; SearXNG failing still raises, so the circuit breaker sees the tier that matters. No new dependency: `httpx` through `ApiClient`, with a new `post_json`.

## Consequences

Seller targeting terms (company-level queries) reach `api.pixelrag.ai`, a service this project does not run. Using it in the hosted product needs a processor review first. Not chosen: running PixelRAG's index ourselves (GPU, Qwen3-VL embeddings), or reading tiles with a vision model.
