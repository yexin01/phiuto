# ADR-0028 — A change to behaviour ships through an evaluation ratchet: no gate metric may regress

**Status:** Accepted (2026-12-25) — built and tested on the offline fixtures and on hand-built results. It has never judged a run made with a live model, or a real workspace's marks.
**Decided:** 2026-12-25
**Review trigger:** the first workspace with 30 companies the seller has labelled (the minimums and tolerances below are then re-read against real spread), or the first change these gates cannot see.

> **Update 2026-12-25:** a scorecard records the marks it was built with (hashes and yes/no; schema 2, an older card is refused), and `compare` judges nothing that rests on a mark unless both cards record the same ones. Before, a company marked between the two cards was a case of the second only and counted as one the newer run had won, so identical runs could pass; the shares over marked leads and the calibration errors moved the same way.
> Cost, time, yield and grounding are still judged and still block. Otherwise the answer is *too few to tell* (exit 3), with the number of labels that differ. Pairing only the companies labelled in both was not taken: the shares are computed when a card is built and would still rest on two sets of marks. So build both cards from the same database after the last mark, while the baseline runs' results are still stored.

> **Update 2026-12-25:** A company a run turned away as already known, or as on the seller's exclusion list, was not
> judged: a card lists such a labelled company as `unjudged` when none of its runs judged it, and the paired gates leave it
> out instead of counting it lost. Paired cases count net, so a pass does not say that no single case broke. Exit codes:
> 0 pass, 1 regressed, 2 nothing was judged (a usage error, or a file that could not be read), 3 not passed; a gate accepts
> 0, and a check that nothing was seen to get worse accepts 0 and 3. Marks are read in the order the app reads them (by
> row, not by clock), and `calibration` labels a lead the same way. `evalkit/snapshot.py` and two statistics nothing used
> (`ppi_mean`, `n_required`) are removed; where the text below names the snapshot, there is no frozen web at all now.

## Context

What the scout does is decided by prompts, rules, thresholds and orderings. The tests show that the code does what it says; none of them shows that a changed prompt made the scout better. The evidence that could show it is small and already stored: finished runs, with their leads, rejections, verdicts, cost and time, and the seller's marks. At the counts a new workspace has, one company can move a share by ten points, so "the number went up" on its own means nothing.

## Decision

**A new prompt, rule, threshold or ordering does not become a default without passing the ratchet on stored evidence.** `python -m phiuto.evalkit compare before.json after.json` compares two scorecards and exits 0 only on a pass.

1. **What passes.** No gate is worse than its tolerance, and at least one is better by more than noise explains: McNemar's exact test for paired cases, Newcombe's interval for two rates, Welch's for two per-run means. A number that carries no measure of its own noise (a ratio, a median, a calibration error) can block a change and can never carry one.
2. **Stages.** `off` → `shadow` (computed and logged, the current behaviour is what is shown) → `canary` (the operator's own workspace) → `default`. A change that regresses nothing may enter shadow; each later step needs a pass of its own; a regression puts it `off`. A person moves it. Nothing in the runtime reads a verdict.
3. **Minimum samples.** 30 labelled cases or delivered leads (the point `calibration.py` already calls indicative: at 8 of 10 right, the 95 % interval still runs from 49 % to 94 %), 50 claims (the claims of one lead move together), 5 runs for a per-run mean. Below them the answer is *too few to tell*, which is never a pass. It is easier to block than to promote, on purpose: losing more paired cases than are gained blocks at any sample size, and a clear drop between rates blocks before the minimum is reached.
4. **Scorecards are code only.** Built from stored results and marks, or from a `liverun` report: no model judges anything, nothing is fetched, the database is opened read-only, and the file names no company (a case is a hash).
5. **What counts as a label.** The seller's marks, through `outcomes.label`, carried between runs for the same seller only; a mark the seller took back is no label. An unmarked company is unknown, not good. A company a run turned away because the workspace already knew it (ADR-0024) was not judged by that run and is no case of it: a run made to be compared with an earlier one of the same workspace is started with `include_seen`. Keeping a bad-fit company out earns credit only when a criterion rejected it, never for an exclusion by name or a site that was down. A share over delivered leads is compared among the marked ones, so a run nobody has reviewed does not look cleaner for it.
6. **The fixture web is a regression set.** `tests/test_fixture_scorecard.py` pins what the offline run does with each fixture company; a change that flips one says which.
7. **Every prompt is in the version manifest.** `versions` hashes each system prompt under the seam that sends it, and a test reads the seams and the prompt constants off the source.
8. **Learned models stay in shadow** until they pass like any other change, and no part of the engine rewrites its own prompts or thresholds.

The default gates (`ratchet.DEFAULT_GATES`; `--gates` replaces them). A required gate that cannot be judged stops a pass; any gate that regresses blocks one.

| Gate | Better | Tolerance | Minimum | Required |
|---|---|---|---|---|
| `good_delivered` (paired: companies marked as fitting) | more | none | 30 | yes |
| `bad_kept_out` (paired: companies marked `bad_fit`) | more | none | 30 | no |
| `precision_at_10` over labelled leads | higher | 0.02 | 30 | yes |
| `bad_fit_share` of delivered leads | lower | 0.02 | 30 marked | yes |
| `wrong_person_share` | lower | 0.02 | 30 marked | no |
| `stated_claim_share` | higher | 0.02 | 50 | yes |
| `verified_dated_signal_share` | higher | 0.05 | 30 | yes |
| `leads_per_run` | more | 10 % | 5 runs | yes |
| `cost_per_run_eur` / `minutes_per_run` | lower | 5 % / 10 % | 5 runs | yes |
| `cost_per_qualifying_eur` | lower | 5 % | 30 | no |
| `ece_company_fit` / `ece_person_identification` | lower | 0.02 | 30 | no |

How a change is judged, from `backend/`:

```bash
uv run python -m phiuto.evalkit versions > before.versions.json      # beside the baseline runs; again after the change
uv run python -m phiuto.evalkit scorecard <db> --run-id <id> ... --manifest before.versions.json --out before.json
uv run python -m phiuto.evalkit compare before.json after.json --stage shadow    # 0 pass · 1 regressed · 3 not passed
```

The two sets of runs must be for the same sellers, goals and lead counts; the tool cannot check that they are. `criteria <db>` reports which criteria rejected, which could not be decided and how often a passed lead was later `bad_fit`; `jev <db>` reports Jev's verdicts per seam and model version (ADR-0018). Both print counts and closed codes.

## Not built

* **No shadow or canary machinery.** The stage is advice to a person; running a change beside the current behaviour is the work of whoever makes the change.
* **No frozen web for real runs.** `snapshot.py` records synthetic pages only, so two live runs of the same code can differ. With no tolerance on paired cases, one company missed by chance reads as a regression; the operator repeats the runs or widens the tolerance in a gates file.
* **No held-out set.** The cases are whatever the seller marked, so a change tuned against them can fit them.
* **No credit for new companies nobody has marked.** Precision is over labelled leads; what a change newly surfaces is unknown until the seller marks it.
* **A run does not record what made it.** `--manifest` carries what the operator wrote down; without it a card names the code that built it.
* **Verdicts of rejected companies are not stored**, so `criteria` knows only the criterion that rejected each one.
* **Only system prompts are hashed.** A change to a user prompt, a schema or a rule in code shows only as another commit.
* **No measure of the wording** of an approach or a summary: none exists here that is not a model grading a model.

## Alternatives considered

**A model grading the output.** Cheap to start and needs no marks. Its grades move when the grader's version moves, it favours writing that resembles its own, every comparison costs money, and a model's opinion would become a score, which the product does not allow.

**A hosted evaluation service.** It means sending a client's results to another processor, and it can go away: the model vendor's own hosted evaluation API was deprecated with its shutdown set for 2026-11-30, and gates built on it would have gone with it. The statistics needed are a page of standard-library code.

**Prompts that rewrite themselves from feedback.** With tens of marks an optimiser fits noise, and nobody can say why the behaviour changed. A rewrite somebody proposes is a change like any other and takes the same gate.

**Point estimates alone.** Passing on any rise would promote most changes on luck. Requiring significance for a regression as well would wave a broken change through on a small sample. Hence the asymmetry.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/evalkit/ratchet.py`](../../backend/phiuto/evalkit/ratchet.py) | The gates, the judgement and the stages |
| [`../../backend/phiuto/evalkit/scorecard.py`](../../backend/phiuto/evalkit/scorecard.py) | The metrics, the label reader, the paired cases |
| [`../../backend/phiuto/evalkit/dbread.py`](../../backend/phiuto/evalkit/dbread.py) | Read-only access to runs, marks and events |
| [`../../backend/phiuto/evalkit/versions.py`](../../backend/phiuto/evalkit/versions.py) | The version manifest |
| [`../../backend/tests/test_fixture_scorecard.py`](../../backend/tests/test_fixture_scorecard.py) | The pinned outcomes and the path from two runs to a verdict |
| [`0009-local-single-key-demo-backend.md`](0009-local-single-key-demo-backend.md) | The offline fixtures the regression set runs on |
