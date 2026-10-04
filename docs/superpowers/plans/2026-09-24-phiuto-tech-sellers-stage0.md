# Tech sellers, Sweden: Stage 0 implementation plan

> **For agentic workers:** executed natively in the session that wrote it (founder-approved). Steps use
> checkbox syntax. **Never commit**: the founder lands history.

**Goal:** land Stage 0 of `docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md` (§5.1).
Stage 0 is offline code that makes every euro attributable, fixes the verified Swedish precision
defects, stops a spent free-search cap from buying metered search, makes the CSV CRM-ready, moves
JobTech's privacy rule to the source, and adds three standalone modules (technographics, evalkit
core, annual-report parser).

**Architecture:** additive changes on files outside plan A's map, plus new modules. The limit on
metered search is carried on `SearchOptions.max_tool_calls`, so the LLM protocol and every test
double keep their signatures. Counters and cost scopes live on the run's `Meter`, the one per-run
accounting object every gate site can already reach (`ctx.llm.meter`).

**Tech stack:** Python stdlib, plus the existing `httpx` and `lxml`. No new dependency.

**Spec:** `docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md`

## Global Constraints

- **No new dependency.** `backend/pyproject.toml` and `uv.lock` are HARD STOP files.
- **Never touch plan A's files:** `hosting`, `keycheck`, `tenancy`, `server`, `control`, `auth`, `engine`, `understand`, `store`, `discover`, `config`, `models`, `context`, `ui/*`, `docs/legal`, `docs/adr/0013`, `tests/test_discover.py`.
- **`llm.py` limits (peer's conditions):**
  - Never touch `OpenAILLM.__init__`'s signature.
  - Never touch `base_url=base_url or OPENAI_BASE_URL`.
  - Never touch `DefaultAsyncHttpxClient(trust_env=False, ...)`.
- **Build in a mirror, land atomically.** Work happens in the scratchpad mirror (a `git checkout-index` export). Each finished task is copied into the repo in one step, only inside a window phiuto-e1 grants, and the full suite is run to green in the same step.
- **Tests must bite.** Every new test must fail with its fix switched off.
- **No personal data.** Nothing personal goes into counters, fixtures or logs. Fixtures invent their companies and people.

## Review Focus

1. **Cost scopes under concurrency.** Six companies in flight must still attribute each euro exactly once. Per-scope spend plus unscoped spend must equal `total_eur`.
2. **Spent cap vs. circuit breaker.** A spent free cap must not buy metered search, but a broken free tier (the circuit breaker open) still may, under ADR-0010. Both cases need tests.
3. **Anchor recall.** The Swedish same-company anchor must not start refusing pages that name the company normally ("Hallsta Verkstad AB" on a press page).
4. **CSV compatibility.** The existing column order is unchanged; new columns are appended only.
5. **Hostile zips.** The annual-report parser must never read signatory or auditor names, and must refuse oversized or malformed zips without raising past its boundary.

## Tasks

### Task 1: Measure every euro (spec S0.1)

- **Files:** `phiuto/llm.py` (Meter), `phiuto/qualify.py`, `phiuto/deliver.py`, `phiuto/people.py`, `phiuto/signals.py`. Test: `tests/test_meter_scope.py`.
- **Produces:**
  - `llm.cost_scope: ContextVar[str]`.
  - `Meter.by_scope: dict[str, dict[str, float]]` (EUR by scope, then by seam).
  - `Meter.refusals: dict[str, int]` and `Meter.refused(gate, n=1)`.
- **Where scopes are set:** `qualify.assess_company` sets the scope to `company.domain`, and the company's own task keeps it. `deliver.draft_approach` sets and resets it around its call.
- **Counted gates:**
  - `people.name_title`
  - `people.erased`
  - `criteria.ungrounded_verdict`
  - `signals.refuted`
  - `signals.unchecked`
  - `approach.uncited`
  - `search.free_cap_spent` (Task 3)
- **Steps:**
  - [ ] Failing tests:
    - a `Meter` with concurrent tasks under different scopes keeps the scopes apart, and the scopes plus unscoped spend sum to `total_eur`;
    - an offline engine run at `company_concurrency=6` attributes every lead's domain and still sums to the total;
    - the refusal counters hold gate names and integers only.
  - [ ] Implement.
  - [ ] Run the tests, then the full suite in the mirror.

### Task 2: Swedish precision fixes (spec S0.2)

- **Files:** `htmltext.py`, `research.py`, `signals.py`, `people.py`, `qualify.py`, `deliver.py`, `registers_se.py`, `seed.py`. Test: `tests/test_swedish_precision.py`.
- **Produces:**
  - `htmltext.valid_orgnr(s) -> bool`: 10 digits, third digit at least 2, Luhn check digit.
  - `htmltext.company_anchor(name) -> str`: the first word of at least 3 characters that is not a legal-form or filler word.
  - `htmltext.names_company(name, domain, text) -> bool`: the anchor as a whole word, or the registrable domain, appears on the page.
- **Where they are used:**
  - `research.py:113`, `signals.py:325`, `signals.py:362` and `people.py:434` switch from `company.name.split()[0]` to `names_company`.
  - `research.profile_from_hits` requires every distinctive employer word (ADR-0012 decision 6).
- **Other fixes:**
  - `qualify`: a head-count figure must appear in its own quote. A site-read head-count is written only *after* `register_verdicts`, so a register verdict never labels it.
  - `people._people_on_page`: the persona-title prefilter uses `_title_on_page`.
  - `deliver.gap_report`: the "Fit the criteria" count no longer includes undecidable leads; that number goes in the step's note.
  - `registers_se._where`: a range predicate replaces `LIKE`.
  - `seed.Exclusions`: accepts valid organisation numbers.
- **Held until phiuto-e1 grants its fixture window:** wiring `valid_orgnr` into `htmltext.find_orgnr`. At the same time, 12 invented organisation numbers in the fixtures and tests are swapped for Luhn-valid ones (list in the coordination message of 2026-09-24).
- **Steps:**
  - [ ] Failing tests for each item.
  - [ ] Implement.
  - [ ] Run the full suite.

### Task 3: A spent free-search cap buys nothing (spec S0.3, founder decision 3)

- **Files:** `websearch.py`, `research.py`, `people.py`, `signals.py`, `seed.py`, `llm.py`, `offline.py`. Test: `tests/test_free_cap.py`.
- **Produces:**
  - `RunSearch.capped` (the cap is used up) and `research.free_cap_spent(ctx) -> bool`.
  - `SearchOptions.max_tool_calls: int | None`, and a `max_tool_calls` parameter on `seed.search_options(...)`.
  - `OfflineLLM.search_calls: list[tuple[str, SearchOptions | None]]`.
- **Behaviour:**
  - Once the cap is spent, `free_research` answers empty. It does not return `None`.
  - Explore gets `paid=False` when the cap is spent, and a budget of 3 `search_web` calls per company.
  - Metered calls carry these caps: `seed.search` 6, `signals.research` 4, paid explore 2 per round.
  - `OpenAILLM.search` and `_agent_loop` forward `options.max_tool_calls`.
- **Steps:**
  - [ ] Failing tests:
    - with the cap spent (`cap=0`), a whole offline run records no `signals.research` line and passes no paid options to `people.explore`;
    - with the circuit breaker open, paid search still happens;
    - every offline `search` call carries `max_tool_calls`;
    - a wire test shows `max_tool_calls` in the request body.
  - [ ] Implement.
  - [ ] Run the full suite.

### Task 4: CRM-ready output (spec S0.4)

- **Files:** `deliver.py`, `seed.py`, `qualify.py`. Test: `tests/test_crm_export.py`.
- **Produces:**
  - `to_csv` gains `orgnr` and `domain` as its last two columns.
  - `deliver.to_crm_csv(result, preset)`, with presets `hubspot`, `pipedrive` and `nordic`.
  - `Exclusions.hit(name, domain, orgnr="")`.
  - `assess_company` refuses an excluded organisation number before its first fetch.
- **Steps:**
  - [ ] Failing tests:
    - the old header is an exact prefix of the new one;
    - each preset has its header and escapes formula-leading cells;
    - an excluded organisation number is rejected with zero fetches.
  - [ ] Implement.
  - [ ] Run the full suite.

### Task 5: JobTech at the source (spec S0.5)

- **Files:** `jobs.py`. Test: `tests/test_jobs_mask.py`.
- **Produces:** `JobAds._search` sends `X-Fields: hits{removed,headline,occupation{label},employer{name,organization_number},publication_date,webpage_url}`.
- **Steps:**
  - [ ] Failing test: the header is on every request, and a response carrying `description` and `application_contacts` yields `JobAd`s without them.
  - [ ] Implement.
  - [ ] Run the full suite.

### Task 6: Technographics module (spec S0.6)

- **Files:** `phiuto/techdetect.py`, `phiuto/data/vendors.json`. Test: `tests/test_techdetect.py`.
- **Produces:**
  - `techdetect.detect(pages) -> list[Detection(vendor, category, kind, basis, url)]`.
  - Rule kinds: script host (a domain or a subdomain of it), script path token, generator prefix, link host (recruiting systems, newsrooms).
- **Not wired anywhere yet.**
- **Steps:**
  - [ ] Failing tests:
    - HubSpot detected from `js.hs-scripts.com`;
    - Teamtailor detected from a careers link;
    - WordPress detected from the generator tag;
    - `evil-hs-scripts.com` is NOT HubSpot;
    - one vendor seen twice is reported once;
    - every rule loads and has a category.
  - [ ] Implement.

### Task 7: evalkit core (spec S0.7)

- **Files:** `phiuto/evalkit/{__init__,__main__,stats,snapshot,versions,economics}.py`. Test: `tests/test_evalkit.py`.
- **Produces:**
  - `stats`: `wilson(k, n)`, `clopper_pearson(k, n)`, `cohen_kappa(a, b)`, `ppi_mean(...)`, `n_required(p, margin)`, `mcnemar_exact(b, c)`.
  - `snapshot`: `RecordingTransport(inner, root)` and `snapshot_transport(root)`, keyed by the full URL; a replay miss is a 599 answer, never a network call.
  - `versions.manifest()`.
  - `economics.summarise(store)`.
  - CLI: `python -m phiuto.evalkit economics|interval`.
- **Recording is synthetic only.** A `RecordingTransport` accepts only an in-process inner transport.
- **Steps:**
  - [ ] Failing tests:
    - 25/25 gives [0.867, 1.0]; 23/25 gives [0.750, 0.978];
    - a synthetic capture replays with an identical result and zero misses;
    - economics states its denominator and n.
  - [ ] Implement.

### Task 8: Annual-report parser (spec S0.8)

- **Files:** `phiuto/filings_se.py`, `phiuto/apiclient.py` (adds `get_bytes`). Test: `tests/test_filings_se.py`.
- **Produces:**
  - `ApiClient.get_bytes(url, *, start=None, end=None, suffix=None) -> tuple[bytes, int | None]`.
  - `filings_se.central_directory(tail, size)`.
  - `filings_se.read_entry(api, url, entry)`.
  - `filings_se.facts_from_ixbrl(xhtml) -> AnnualFacts`.
- **The parser only reads whitelisted numeric tags.**
- **Steps:**
  - [ ] Failing tests over a synthetic nested zip served with Range support:
    - the facts parse;
    - signatory names never appear in the output;
    - an oversize entry is refused;
    - a report with no employee tag yields `employees=None`, not 0.
  - [ ] Implement.

## Landing protocol (each task)

1. The full mirror suite is green.
2. Wait for phiuto-e1's window.
3. Copy the task's files into the repo in one step.
4. Run `uv run pytest -p no:warnings` in `backend/` to green.
5. Run the secret scan over the new files.
6. Message phiuto-e1 the new baseline count.
7. Run `~/.local/bin/graphify update .` at the end.

## Review outcome (2026-09-24)

**How it was reviewed:**
- Five lenses read the Stage 0 patch: correctness, security/privacy, production path, test quality, constraints.
- They produced 39 raw findings; 16 remained after deduplication.
- Every finding went to an adversarial verifier: 13 were confirmed and 3 partly confirmed. 17 low-severity findings were returned unverified, and are listed below either as fixed or as open.

### Fixed in the mirror before landing

- **Free research and the shared failure counter.** `free_research` compared the run-wide `web.failures`, so another company's timeout turned a clean "nothing found" into metered search.
  - Fix: `RunSearch.search_ok` now reports each query's own outcome.
  - A spent cap is now checked before any failure.
- **Filings parser boundary.** Corrupt or encrypted entries, deflate64, and non-finite figures escaped `FilingFormatError`.
  - A bzip2 or LZMA inner member with a forged size could inflate without limit. Now only stored or deflate members are read.
  - Number formats are matched by exact name, and a zero-dash counts as a stated 0.
- **Company anchor.** A short or punctuated first word ("IT-Konsult", "HR Partner") anchored on a generic second word.
  - Every word must now appear.
  - The domain matches as a host only.
- **Economics.** `economics` dropped what failed and cancelled runs spent. It now counts every finished run, and reports statuses, window, truncation and the reading version.
- **CRM export.**
  - HubSpot "Lead Status" auto-mapped to HubSpot's own enumerated property; the column is now "Phiuto status".
  - E-mail is exported only for a personal work route.
- **Vendor rules.**
  - GTM is keyed on `/gtm.js`, not its host (which also serves gtag.js).
  - Meta Pixel is keyed on `fbevents.js`.
  - LinkedIn Insight is keyed on `insight.min.js`.
  - AdSense is split from Google Ads.
- **Snapshot.** Blob names must be digests, and the bytes are checked against the digest on replay.
- **`_figure_in`.** It now accepts an English thousands comma.
- **Test fixtures.** They used AB Volvo's real organisation number, and a Luhn-valid personnummer shape. Both are replaced with invented numbers: a leading 4, and 30 February.
- **Missing tests added.**
  - Draft scope, the explore cap per round, and the agent loop sending the cap.
  - The post-fetch printed-orgnr exclusion.
  - Context selection independent of page order.
  - A real-sized part read as two range requests.
  - Full-URL replay keying.
  - Both techdetect orders.
  - A structural guard against any remaining `name.split()[0]`.

### Folded in: the organisation-number window

This was agreed with phiuto-e1 for its first clean window.
- `find_orgnr` and `jobs.orgnr_digits` use `valid_orgnr`.
- Six invented fixture numbers were swapped for valid ones, using `orgnr_swap.py` as a transform, so the peer's own `test_discover.py` is patched in place, not overwritten.
- All 7 golden companies keep a valid organisation number.

### Handed to plan A (its files)

- **Organisation-number exclusion before website resolution** in `Discovery._tier_register`.
  - Reproduced: an excluded register row still cost 6 fetches and 1 free query before `assess_company` refused it.

### Open, not fixed (low)

- **Strategy specialists** treat a spent cap as "no free tier" (`strategy._specialist_tools`). They run at the start of a run, when the cap is fresh, so the exposure is small. The file is outside Stage 0.
- **The JobTech mask test** cannot prove the upstream honours the mask. It was verified live instead (2026-09-24).
