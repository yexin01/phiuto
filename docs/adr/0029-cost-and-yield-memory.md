# ADR-0029 — What a run cost and yielded is remembered per seam and per source, and orders the next run

**Status:** Accepted (2026-12-25) — built and tested offline. Never run against a live model, search engine or register: every constant below is a choice, not a measurement.
**Decided:** 2026-12-25

> **Update 2026-12-25:** decisions 2, 3 and 4 no longer apply: the estimate is not priced from unit costs, and the
> preview says nothing about runs on record. There is one correction, the whole-run ratio of
> `Store.estimate_calibration`. Pulled half way to the shipped constants, unit costs stayed further from what runs cost
> than that ratio did for as many as twenty runs. `seam_costs` is still written, for the report, and `run_records`
> for the version of the engine that made each run, which the evaluation kit reads. What a plan had counted on, and
> which runs were comparable, are no longer kept.

> **Update 2026-12-25:** decision 5 and "What a row can hold": an address that only its query names (a root, a
> language or an `index`-like script with a query) is not stored at all, as without the query it is another page. A
> list whose companies are all remembered already is not counted as one that gave nothing.

> **Update 2026-12-25:** item 7: a failed lookup is also not recorded when a page that could have told could not be read
> just then (a timeout, a dropped connection, a server error, a request to wait). That says nothing about the company,
> and the next run looks again.

> **Update 2026-12-25:** decisions 2 and 3: the thorough search (`seed.deep`) is part of no unit cost and of no
> whole-run cost ratio, and a thorough run corrects no time estimate. A seller ticks it for one run and no plan counts
> it; the preview of a thorough run says that its figure leaves it out.

> **Update 2026-12-26:** decision 5: a run reads the yields of earlier runs for the same website only. A list page or an
> origin that paid for one seller says nothing about where another one's buyers are found. The website of a register row
> (decision 7) is a fact about that company and stays shared.

**Review trigger:** the first twenty live runs of one workspace. Compare what the preview said with what the runs cost, and look at which list pages were mined again, before changing any constant here.

> **Update 2026-12-25:** A run is comparable only if it also assessed at least one company (decision 2), and one that
> judged none corrects no estimate either: the whole-run ratio leaves it out (decision 3). A run whose
> places the geo table cannot read takes list pages and yields only from runs that had the same difficulty, never
> from a known market (decision 5).

## Context

The preview the seller approves is priced from constants in `plan.py` that nobody measured. One correction existed (`Store.estimate_calibration`): a single ratio for the whole run, and it left out every run that paused for review — the hosted default, so a hosted workspace's estimate never learned anything.

Discovery forgot everything when a run ended. ADR-0019 adapts the search within one run and names memory across runs as not built. Each run started from the same prior (one candidate in four counts), asked the angles in the same order, never returned to a list page that had paid, and guessed and searched again for the website of the same register rows.

The data will be small: a workspace has a handful of runs, not thousands. So this is counting with shrinkage, not a learned model.

## Decision

1. **Four tables, declared in the registry (ADR-0030):** `seam_costs`, `run_records`, `yield_obs`, `resolved_sites`, written and read by `backend/phiuto/history.py`. Kept 400 days, in the owner's download, one workspace's own. A public scout neither reads nor writes them. Fixture runs and live runs never inform each other. `PHIUTO_HISTORY=0` keeps none.
2. **The estimate is priced from the workspace's own runs.** For each constant of `plan._EST`, a run's figure is what the seams under it cost divided by the count the approved plan had relied on. The unit cost is `(n·median + 3·shipped) / (n + 3)` over the newest 20 comparable runs, held between a quarter and four times the shipped constant. Nothing is used before three comparable runs exist. A run is comparable when it ended because it met the goal or stopped finding more, and either was not reviewed or kept its lead count at the plan pause. The shipped constant is worth three runs, the same number asked for before anything is said, so the first learned estimate is half measured; at the full window the measured figure carries 20 parts in 23.
3. **Priced from history, the whole-run cost correction is not applied on top,** and such a run does not feed it: that ratio corrects the shipped constants, which were not used. The time estimate keeps the whole-run correction. The whole-run correction now also takes cost (never time) from a reviewed run whose lead count was left alone.
4. **The preview says what it rests on:** "(from your last N runs)", or "(default estimate)" while some runs are on record but fewer than three. A workspace with no run on record reads exactly as before.
5. **Sources.** Per run and per source — origin, list host, register, query — the counts asked, candidates, fit, miss and delivered. A past company weighs half of one read now, and half again every 90 days; no source's history is ever worth more than 40 companies. The next run takes from it:
   * the supply estimator's prior (it then applies from the first wave, within its own bounds of 2 to 8 candidates per lead still wanted);
   * the starting counts of the angle bandit, whose exploration floor stays;
   * up to three list pages that paid, mined before the first wave searches. A page that was opened, judged and gave nothing the last time is left alone until a search finds it paying again; one that did not load or that the model could not be asked about has shown nothing.
6. **A mark counts.** A delivered company later marked `bad_fit` becomes a miss of the source that found it, unless the reason is "already a customer". The link is the lead's id, not the company.
7. **A register row's website is remembered,** for limited companies only: the name carries a limited company's legal form and the organisation number passes `redact.without_personnummer` (and, in Sweden, the check digit). A confirmed site is believed for 180 days. A failed lookup is not repeated for 14, and is recorded only when the search answered and no candidate was passed over because it was already taken up. A run never reads what it wrote itself.
8. **A run records what made it:** the hash and manifest of the code, prompts and models (`marks.version_stamp`). `evalkit scorecard` names that manifest when every run on the card has the same one.
9. **`python -m phiuto history [workspace]`** prints cost per seam and per unit, and what each source yielded, as counts. It opens the database read-only.

History changes **order and estimates** only. It is never shown as a score, it removes no company, and it moves no budget or time ceiling. Order decides which of more fitting companies than the run needs are delivered, so a second run over the same workspace need not choose as a first one would; a test that compares two runs switches history off.

**What a row can hold.** Run ids, seam and origin names, register names, hosts, hashes of queries and of leads, counts, euros, and a limited company's organisation number and website. A query is stored as a hash of its words, because it can name one of the seller's customers. A list page's address is stored without query or fragment, and only as its host where the path reads as a person's; an erasure blanks every one, because a path can spell a name in ways no text match finds, and removes rows on the erased person's own domains. A run that was already going holds copies read before the erasure: once anybody has been erased since it began, it writes no list host, page address or website (`history.erasure_mark`). The one gap is a request repeated from another process while a run is writing: it adds no row to the erasure index.

## Not built

* **Ordering the queries by their history.** Query hashes are recorded and reported; nothing reorders or drops a query because of them. The same holds for the register counts.
* **Choosing the next paid search by fit per euro.** Every paid angle buys one search of the same kind, and spend is metered by seam, not by angle, so the ranking would be the one the bandit already makes. Worth building when there is a second kind of paid angle or a per-angle meter.
* **A learned ranking, embeddings, or any model in the loop.**
* **Anything across workspaces.** Nothing here is pooled.
* **A reset button.** The rows age out; an operator can switch history off.

## Alternatives considered

**Cost per unit actually worked (euros per company read).** That is what the report prints. As the estimate's basis it corrects the price and keeps the preview's error in how many companies there will be, which the whole-run ratio used to absorb. Dividing by the planned count corrects both with one number.

**Keep the whole-run ratio and multiply the learned units by it.** The ratio is measured against the shipped constants, so the same error would be corrected twice.

**One row per candidate.** It would answer more questions and would be a list of every company a workspace had ever looked at. Counts per source, plus the ids of delivered leads, are what the three uses need.

**Mine the host's front page rather than store an address.** A member list is rarely the front page, so the proven source would usually be missed.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/history.py`](../../backend/phiuto/history.py) | The shrinkage, decay and caps, the writers and readers, the erasure hooks, the report |
| [`../../backend/phiuto/tables.py`](../../backend/phiuto/tables.py) | The four tables' retention, export and erasure |
| [`../../backend/phiuto/plan.py`](../../backend/phiuto/plan.py) | Where learned unit costs replace `_EST` |
| [`../../backend/phiuto/engine.py`](../../backend/phiuto/engine.py) | Read at the start of a run, written once at its end |
| [`../../backend/phiuto/discover.py`](../../backend/phiuto/discover.py) | Remembered websites; `judged`, what a run says about a source |
| [`../../backend/tests/test_history.py`](../../backend/tests/test_history.py) | Each rule, offline |
| [`0019-discovery-learns-from-what-it-finds.md`](0019-discovery-learns-from-what-it-finds.md) | The within-run learning this extends |
| [`0024-marks-keep-their-facts-and-companies-are-remembered.md`](0024-marks-keep-their-facts-and-companies-are-remembered.md) | The marks that count against a source |
