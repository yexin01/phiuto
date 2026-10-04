# Pipeline review — Step 1 (Understand) and Step 2 (Plan)

Status: **draft v1, 2026-10-04** · iterate in place; log changes in §8.
Scope: `backend/phiuto/understand.py`, `plan.py`, the probe in `engine.py:425-470`. Nothing here is implemented.

Legend: ✅ verified in code/tests · ⚠️ read from code, not run live · ❓ open question · 💡 proposal.

## 1. What we have

**Step 1 — Understand** (`understand.py`)
1. `crawl_seller`: homepage via gateway → Scrapling spider, 2 clicks deep, robots obeyed → fallback to sitemap categories (`product, customers, about, pricing, news, team`). Cap `_MAX_PAGES=9` (+6 spider), ranked by `link_priority`. ✅
2. Optional seller documents (decks, customer lists, lost-deals) joined as `upload://` pages. ✅
3. `derive_product_model`: ONE strong-tier call over a **26 000-char corpus** (`_CORPUS_CHARS`), each page floored at 2 500 chars. Every field `stated` (verbatim quote + URL) / `inferred` / `unknown`; quotes are re-grounded mechanically (`_ground`). ✅
4. Playbook/strategy enrichment, cached by content key. ✅
5. `gate()`: deterministic stop for "nothing to sell" / "b2c". `_flag_gaps()` names missing disqualifiers, competitors, customers. ✅
6. `compile_goal()`: model → hard/soft criteria (geo, sector, ≤2 attributes, ≤2 disqualifiers, size), persona, exclusions. Pure code. ✅

**Step 2 — Plan** (`plan.py`)
1. `build_plan`: deterministic rungs A–D, archetypes, wont-attempt, stop conditions. ✅
2. `seed_angles`: templated queries per wave (sector, lookalike of ≤6 customers, hiring signal; wave 2 directories; wave 3 signals/small firms). ✅
3. Probe (`engine.py`): first angle only → sample **6** companies → fetch homes → `preview_from_probe` extrapolates universe, leads, cost, "binding constraint". ✅

## 2. Does it actually work?

| Question | Answer |
|---|---|
| Do the unit/golden tests pass? | ✅ `test_understand_gate`, `test_lanes`, `test_strategy`, `test_understand_documents` all green (offline). |
| Is the *extraction quality* measured? | ❌ No. Offline runs replay canned LLM output (`tests/fixtures/llm/product_model*.json`). Tests prove plumbing, grounding and safety — not that a real model reads a real site correctly. |
| Live run possible here? | ❌ No OpenAI key in this container. Every "works" claim below about live behaviour is ⚠️. |
| Is there an eval harness? | Partial. `evalkit` has stats/snapshot/economics, but no labelled set of seller sites → expected ICP. |

### Weak points found in code

| # | Finding | Evidence | Impact |
|---|---|---|---|
| W1 | **No ground truth for Step 1.** We cannot say "ICP precision is X%". | fixtures only | Every prompt/model change is blind. |
| W2 | **26k-char single-shot corpus** can truncate customer pages, case studies, pricing — the richest ICP signals. | `_CORPUS_CHARS`, `_budgets` | Missed customers → weaker exclusions and lookalike seed. |
| W3 | **Site customers capped at 25**; customer *logos* (image-only walls) likely invisible to text extraction. | `_SITE_CUSTOMERS` | ✅ `htmltext.py` has no `alt`/JSON-LD handling → logo-only walls are invisible. |
| W4 | **Disqualifiers are "inferred"**, sellers rarely state them; only 2 become criteria. | `compile_goal` | Cheapest big win is user input, not model cleverness (our own flag says so). |
| W5 | **Probe measures site readability, not ICP fit.** `fit_rate = 0.55` is a hard-coded prior; "binding constraint" is derived from `site_rate`/`people_rate` only. | `plan.py:209`, `preview_from_probe` | The preview's headline numbers (leads, cost, minutes) are mostly constants. Misleading to the client. |
| W6 | **Probe n = 6** from one angle → extrapolated to a universe of hundreds. | `_PROBE_SAMPLE`, `engine.py:441` | Huge variance; no confidence interval shown. |
| W7 | **Cost/time constants unmeasured** (`_EST`, `est_minutes = 3 + 0.12·universe`). | `plan.py:23,247` | Run ledger already has real costs → not fed back. |
| W8 | **Seed angles are pure templates** from sector strings; no use of disqualifiers, language-specific phrasing, or the seller's best-fit evidence. Wave 3 "less well-known companies" is generic. | `seed_angles` | Recall/precision of discovery unmeasured. |
| W9 | **Gate is coarse** (offer ∨ sector ∨ role). A vague site passes with one inferred role. | `gate()` | Weak ICP → wasted spend downstream. ❓ measure pass-rate on junk sites. |
| W10 | **Single model call, no self-check/second pass** for model consistency (e.g. sector vs. customers named). | `_read_model` | Contradictions undetected. |

## 3. Research (online, 2026-10-04)

- **ICP from URL is table stakes.** Clay's flow scans your domain for who you sell to, size, industries, job titles, then lists similar companies. Differentiator for us is grounding + honesty, not the feature. [Clay University](https://www.clay.com/university/lesson/find-your-icp-with-ai)
- **Wins-only ICPs are weak; disqualifiers live in the delta between won and lost.** Our lost-deals document type already matches this; make it the headline input. [lead-scorer](https://lead-scorer.com/blog/ideal-customer-profile-ai-2026)
- **Lookalikes work from embeddings of site text** (narrative, customers, use cases) and cluster ranking; B2B seed sets are small (5–50). We use an LLM-search "resemble these customers" prompt only. 💡 add an embedding/similarity re-rank of candidates against seed pages. [Instantly](https://instantly.ai/blog/lookalike-company-search/), [Landbase](https://www.landbase.com/blog/how-lookalike-modeling-works)
- **Grounding evaluation pattern:** require a verbatim `grounding_quote`, map it to character offsets mechanically, then claim-level entailment as a second lock. We have lock 1 (`_ground`); lock 2 (does the quote actually *support* the claim?) is missing. [arXiv 2603.04663](https://arxiv.org/pdf/2603.04663)
- **Golden-set discipline:** a golden set of previously seen failures; every prompt/model change re-runs it and a regression blocks merge. We have nothing equivalent for Step 1. [Galtea guide](https://galtea.ai/blog/llm-evaluation-complete-guide)
- **Multi-query expansion + rank fusion:** 3–4 query variants merged with reciprocal rank fusion beat single queries; gains vanish past ~4 and LLM expansion fails on unfamiliar/ambiguous queries. Our waves are already ≤4 angles; 💡 fuse results across angles instead of concatenating, and keep the probe angle representative. [Olostep](https://www.olostep.com/blog/search-query-expansion-ai-agents), [arXiv 2505.12694](https://arxiv.org/pdf/2505.12694)
- **JS rendering matters for customer walls / SPAs.** ❓ confirm what the Scrapling tier renders for the seller crawl. [overview](https://clawengine.ai/javascript-rendering-api)

## 4. Code backlog — status 2026-10-04

| ID | Change | Status |
|---|---|---|
| C1 | Preview states a range (80 % Wilson on probe rates × fit band) — `plan.py` | ✅ |
| C2 | Probe measures fit for free: `qualify.screen_fit` (country TLD / market name / orgnr + sector words) on the 6 home pages; prior shrunk toward it | ✅ |
| C3 | Cost/time estimates calibrated from this store's finished runs (`Store.estimate_calibration`, median actual/raw, ≥3 runs, clamp ¼–4×); scales kept on `PlanPreview` | ✅ |
| C4 | Logo-wall customers: `Page.logo_names` (img alt/title, name-like only), shown to the model as "IMAGES ON THIS PAGE", grounds *customer names only*; site customer cap 25→60 | ✅ |
| C5 | Coverage event: "N of M pages are longer than the model reads — X % read" | ✅ |
| C6 | Multi-angle consensus (RRF) orders each wave's candidates; the brief already carries disqualifiers, so no angle change | ✅ (partial: no embedding re-rank — would need a new model call path) |
| C7 | Quote-supports-claim check | ❌ **not shipped**: a lexical version demoted valid Swedish-quote / English-value fields (caught by `glasskiosken` gate test). Needs an LLM entailment call — decide on cost |
| C8 | "No target sector read" gap flag (gate itself unchanged) | ✅ |
| C9 | `RunOptions.disqualifiers`: seller's own "not for" list → stated hard criteria first, ≤4 total; inferred still ≤2 | ✅ |


## 5. Constraints to respect
- No new npm deps; Python deps via `uv` need approval (hard-stop paths cover the manifest/lockfile). Embeddings (P5) must use the existing OpenAI client — no new package.
- No commits/branches without asking. Visitor-mode wording rules (no provider/money words) apply to any new preview text.
- `backend/` change → `cd backend && uv run pytest` before done.

## 6. Open questions
1. C2: is a keyword/TLD screen of the probe homes good enough, or may the probe spend a little LLM budget on `assess_company`?
2. C4: do we want customers as a separate model call (small cost) or deterministic extraction only?
3. Is the preview a promise to hosted clients or an operator aid?

## 8. Iteration log
- 2026-10-04 v1 — initial audit and research.
- 2026-10-04 v2 — golden-set work dropped (not wanted); backlog is code-only. C1 implemented in `plan.py`; full suite shows only pre-existing failures (browser sandbox, hosted-config, `test_extras_seam[visitor]`) identical on the unmodified tree.
- 2026-10-04 v3 — C2–C6, C8, C9 implemented (uncommitted); C7 tried and withdrawn. Full suite: only the pre-existing failures. New tests: `tests/test_probe_fit.py`, `tests/test_logo_customers.py`.
- 2026-10-04 v4 — adversarial review of C1–C9 and of the Jev commit (7c83bd0): see the session summary. Fixed: screen_fit (host/port, unknown markets, local names, English-only sector), calibration (SQL, ceilings/review runs excluded, pre-plan spend excluded), per-name logo screening, seller-not-a-customer, disqualifier dedupe; Jev: no "fail"→"pass" recovery, one triage verdict per domain, no directory-page triage, thin-page pre-screen guard, domain-only ledger target, route downgrade-only, no person name sent, no Jev-alone refutation.
