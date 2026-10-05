# ADR-0015 — Discovery learns from what it finds: deepen what pays, drop what cannot, follow what fit

**Status:** Accepted (2026-10-04) — built and tested on fixtures; **never run live**, so the rules' thresholds are starting values, not measurements.
**Decided:** 2026-10-04
**Review trigger:** the first live run with a free search tier on. The run's events say what the search did ("reading the next page of N queries", "N list queries left out", "the search is adapting"); read them against the yield per query before moving any threshold in `phiuto/adaptive.py`.

## Context

ADR-0010's ladder decides *where* candidates come from. Inside the search tier it was a script: one cheap model call wrote 6–9 queries before anything was found, and each wave asked the next three, whatever the earlier ones had produced. A query whose companies all fit and one that surfaced nothing were treated alike and never revisited; the search could not go to page two of what worked, stop asking what plainly did not, or use the companies that fit — the best description of the target the run has — to ask better questions. The founder's ask (2026-10-04): the best search it can do for any company's product, agile in strategy, spending as little as possible.

## Decision

Each candidate carries where it came from (`Company.found_via`: `q:<query>` or `l:<host>`). After every wave has been through the spine, `Discovery.adapt` credits each query with what its candidates turned out to be — fit, or rejected on the company's own merits; *not attempted, duplicate* and *excluded* say nothing about a query — and four rules read the ledger (`phiuto/adaptive.py`):

1. **Deepen what pays.** A query with at least two candidates, one or more fitting and at least a quarter of those judged fitting, has its next page of results asked, at most three pages in all and two deepenings a wave. A page is a slot of the run's own search cap like any query.
2. **Stop asking what cannot pay.** When two list pages have been opened and read and not one company mined from any of them, the rest of the plan's list queries are skipped. A query that was asked but whose page the wave never opened, a search that failed, and a page the gateway could not fetch say nothing about the kind. Companies queries are never dropped on yield alone — there is nothing cheaper to replace them with.
3. **Follow what fit.** After a wave, when two or more of its companies fit, one fast-model call reads their own descriptions (each one line, clipped, withheld if addressed to a model) and the queries already asked, and proposes up to three new queries at the front of the plan. At most two such calls a run; none after the last wave, in the wave that ends the run (goal met, a ceiling reached — what was learned is still recorded), with the budget spent, or with no free search tier to ask the answer of. A proposed query that repeats one already asked, reads as an instruction, or is under three characters is refused.
4. **Fetch the likeliest list pages first.** Jev ranks a wave's candidate pages by how likely each is to be a list of companies (title, address and snippet only); ordering only, so a wrong judgement costs a position, never a page. Without Jev the engine's own order stands (ADR-0014).

Everything is bookkeeping and ordering: it never raises (a defect in it is logged by type and frames and costs the next wave its cleverness), never widens a cap, and decides nothing about a company.

## Not built

* **Cross-run memory.** The ledger lives for one run. A per-vertical, per-market catalogue of sources that paid — associations, directories, fairs — reused by the next run is the larger version of this and needs a store and a retention rule; `found_via` is the field it would read.
* **A model of the query beyond its yield** — synonyms, other languages, `site:` operators. Follow-ups can propose them; nothing steers toward them.
* **The register tier.** It is already systematic and has a total; nothing here changes it.
* **Measurement.** No live run has happened, so what adapting buys in qualified leads per euro is unknown. Each rule's event is the instrument.

## Alternatives considered

**Plan more queries up front.** More guesses from the same blind position; the search cap, not the plan's length, is the limit.

**Let a model re-plan every wave.** A strong-model call per wave to rewrite the whole plan: dearer than the rules above and no better at the thing that matters — noticing a query paid — which a counter does exactly.

**Learn from fit only, ignoring rejections.** A query that produced forty rejected candidates and one fit would look as good as one that produced one and one. The rate matters, so both are counted.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/adaptive.py`](../../backend/phiuto/adaptive.py) | The ledger and the four rules, as pure bookkeeping |
| [`../../backend/phiuto/discover.py`](../../backend/phiuto/discover.py) | `_slate`, `_tier_search`, `adapt` — where the rules act |
| [`../../backend/phiuto/engine.py`](../../backend/phiuto/engine.py) | Calls `adapt` after each wave has been through the spine |
| [`../../backend/tests/test_adaptive.py`](../../backend/tests/test_adaptive.py) | Each rule, checked to fail with it removed |
| [`0010-cost-ordered-discovery-ladder.md`](0010-cost-ordered-discovery-ladder.md) | The ladder this works inside |
| [`0014-jev-system-one-wire-contract-and-how-an-answer-is-read.md`](0014-jev-system-one-wire-contract-and-how-an-answer-is-read.md) | Jev's part in rule 4 |
