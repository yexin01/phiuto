# Implementation spec — Step 5 (Evaluate), Step 6 (Re-plan), Step 7 (Deliver)

| | |
|---|---|
| Status | **v2 — ready for implementation hand-off** (2026-10-04) |
| Audience | the AI developer team that will implement it; read §0 first |
| Scope | `backend/phiuto/` — `engine.py` (wave loop), `seed.py`, `plan.py`, `replan.py`, `deliver.py`, `store.py`, `api/runs.py`, `api/exports.py`, `evalkit/`, `config.py`, `schemas.py`, `offline.py` + new modules named below |
| Companions | `PIPELINE-STEP-1-2-UNDERSTAND-PLAN.md`, `PIPELINE-STEP-3-4-DISCOVER-SPINE.md` (both implemented in the working tree, uncommitted) — their §0 rules and §2 principles apply here unchanged; the parts you need are restated below so this file stands alone |
| Out of scope | `frontend/`, any new dependency, golden/labelled quality sets, auto-sending anything, cross-tenant outcome pooling, re-weighting live scores (see §8) |

**Numbering.** 1 Understand · 2 Plan · 3 Seed · 4 Per-company spine · **5 Evaluate · 6 Re-plan · 7 Deliver** (as in `identity/03`).
Keywords **MUST / MUST NOT / SHOULD / MAY** as in RFC 2119. Legend: ✅ verified in code or an offline run · ⚠️ read, not run live · ❓ needs a human decision (§10; every one has a default so work is not blocked).

---

## 0. How to use this document (rules for implementers)

1. **One work item = one reviewable change set**, in the order of §7; do not start an item whose dependencies are not merged; do not combine items.
2. **Never commit, stage, push or create a branch.** Leave changes in the working tree; the human commits (`CLAUDE.md` standing constraints 2–3). Never print or store keys, tokens, page text, person names or company names that may be a person's in logs, ledger events, test output or this document.
3. **Hard stops.** Do not edit `backend/pyproject.toml`, `backend/uv.lock`, `tools/guard/**`, `.githooks/**`, `.github/workflows/**`. Register pytest markers in `tests/conftest.py`, never in `pyproject.toml`. **No new dependency**: calibration maths, priority queues and fuzzers are stdlib (`math`, `statistics`, `random.Random(seed)`, `heapq`).
4. **Surgical edits.** Extract-method refactors are separate steps and MUST be behaviour-preserving, proven by the unchanged existing suite plus the equivalence tests of §6.4.
5. **Every item ships with**: its flag (§3, AD-3), its tests (§6), its ledger counters (§8), and a line in §12.
6. **Definition of Done (per item)** — all must hold:
   - [ ] `cd backend && uv run pytest -q -p no:warnings` has **no failure beyond the known set** (§9.3), compared with a baseline recorded **before the first edit**.
   - [ ] New tests fail on the pre-change code and pass after (write them first; keep the red run in the change description).
   - [ ] `uv run ruff check <touched files>` and `uv run mypy <new modules>` add **no** findings versus the baseline.
   - [ ] Flag OFF ⇒ behaviour **byte-identical** to before (§6.4).
   - [ ] The item's economics/behaviour target (§1.4) is met by its integration test.
   - [ ] No new personal-data path: events, logs, metrics and exceptions hold counts and enums only (§2.4).
   - [ ] Docstrings state the *why* and the invariant, in the repo's long-form style.
7. **If anything here is ambiguous or contradicted by the code, stop and ask** (§10); do not guess. Do not change a default without an answer in §10.

---

## 1. Context, corrected audit, baseline

### 1.1 What the three steps are (✅ read in code)
- **Step 5 — Evaluate.** Not a component: an `if`-chain at the end of each wave in `Engine._execute`. Order today: fatal ⇒ raise · `counted ≥ n` ⇒ `goal_satisfied` · `time_hit or ctx.out_of_time` ⇒ `wall_clock_ceiling` · `budget_hit or meter.exhausted` ⇒ `budget_ceiling` · `wave > 1 and fit_count == fit_before` ⇒ `diminishing_returns` · `wave ≥ max_waves(3)` ⇒ `unattainable_within_constraints`. Every code ends in a delivery. `engine.py`'s docstring promises "a targeted micro-strategy for the specific deficit"; between waves nothing diagnoses one.
- **Step 6 — Re-plan.** `seed_angles(goal, model, wave, found)` (templates per wave) + `playbook_angles`; since the last specs also `replan.rejection_digest` (D5, "avoid" lines), `SourceBandit` (D10, paid-angle order) and adaptive supply (D4).
- **Step 7 — Deliver.** `rank` (status → route → headline → timing → name), `compute_confidence`, `explain`, `raise_confidence`, `recommend_route` (+ optional Jev, downgrade-only), `apply_capacity`, `draft_approach` for the top `n+3` eligible leads (citation-checked), `gap_report`, exports (JSON/CSV/HTML, CRM presets in `to_crm_csv`), `rerank_stored` after an erasure.

### 1.2 Does it work?
| Question | Answer |
|---|---|
| Tests | ✅ `test_deliver*`, `test_crm_export`, golden suites green offline (determinism, scrubbing, grounding, CSV safety). |
| Does a score predict anything? | **Unknowable today**: marks are stored (`OUTCOME_MARKS = {contact, skip, replied, meeting, opportunity, won, lost}`, validated at the API and in `Store.set_outcome`) but **no code reads them back** (`ui/run.js`: "no stage reads a mark back"). |
| Live behaviour | ⚠️ no OpenAI key here; draft quality and real yields unmeasured. |

### 1.3 Findings (corrected after a second read) → items
| # | Finding | Evidence | Item |
|---|---|---|---|
| F1 | No evaluator component; stop logic, diagnosis and re-plan inputs are one long method, untestable without an engine. | `_execute` | **E1** |
| F2 | Stopping is cost-blind. Measured: `--leads 20` ran **3 waves**, 10 `seed.search` calls and **€0.48** for **8** leads; waves 2–3 added **one** lead for ~€0.2. A run that cannot reach `n` on its remaining budget is not told early. | offline run, below | **E2** |
| F3 | No deficit diagnosis: "many fits, no owner", "wrong country", "directories", "criteria too strict" all take the same next step. | docstring vs code | **E3, R1** |
| F4 | Angles are templates; D5/D10 changed what is avoided/ordered, not what is asked; no guard against re-asking an earlier question. | `seed_angles` | **R1, R2, R3** |
| F5 | Outcome marks are **write-only**, and the vocabulary has no mark for the two things scoring most needs: *the company did not fit* and *the person was wrong*. (Earlier draft wrongly said "free text": it is a closed set.) | `store.OUTCOME_MARKS` | **V1, V2** |
| F6 | Confidence weights are hand-set and uncalibrated (`0.62/0.5/+0.2/−0.15/+0.08`, undecidable = 0.4, self-described ×0.9); routing thresholds (0.6/0.7/0.8) rest on them. | `compute_confidence` | **V2** (measure) |
| F7 | **`to_crm_csv` is dead code in production** (✅ no route, CLI or UI calls it; only tests). The generic CSV already has route, confidence, timing, top signal, opener; the three CRM presets carry none of them. | grep; `_PRESET_FIELDS` | **V3** |
| F8 | A draft must cite ≥1 verified fact id, but a number, name or tool in the opener that is **not** in the cited facts passes; the only content gate is the optional paid Jev tone audit. | `_draft_approach` | **V4** |
| F9 | After the D1 gate the run delivers ≈ `n+1` but drafts up to `n+3` leads (strong-model call each, 6 % of spend). | `to_draft` | **V5** |
| F10 | `gap_report` says "raise the budget and run again" with no number behind it. | `gap_report` | **V6** |

### 1.4 Baseline (record again with §9.2 before any edit) and targets
Offline, `nordlys.example` (✅ measured 2026-10-04):

| Run | Result |
|---|---|
| `--leads 3` | 4 leads, `goal_satisfied`, `approach.draft` 4 calls, €0.2479 |
| `--leads 20` | 3 waves, **8 leads**, `diminishing_returns`, `seed.search` 10 calls, `approach.draft` 7 calls, **€0.4815**; routes: 7 × `hold_for_signal`, 1 × `personal_priority` |

| Metric | Baseline | Target (flags ON) |
|---|---|---|
| `--leads 20` total cost, **with `PHIUTO_EARLY_STOP=always`** | 0.4815 | **≤ 0.40**, `termination` still `diminishing_returns`, delivered ≥ baseline − 1 lead (if the measured saving is smaller, report the number; **do not tune thresholds to hit it**) |
| `--leads 20`, default flags (operator/CLI) | 0.4815 | **unchanged**: under Q1's default the early stop applies to visitors only |
| `--leads 3` total cost / leads | 0.2479 / 4 | unchanged (± 0.002) — the new rules never stop a run that meets its goal |
| Every flag OFF | — | `RunResult` byte-identical modulo ids/timestamps |
| Approach drafts, `--leads 3` | 4 | **≤ n + deep_slack = 4** (no regression), `--leads 20`: ≤ delivered leads |
| Unsupported number/entity in a delivered opener | not measured | **0** (V4 gate) |

---

## 2. Engineering principles (binding)

1. **Engine orchestrates; modules decide.** New decision logic lives in small pure modules; `engine.py` builds an input, calls, acts. No new block > ~25 lines inside the wave loop.
2. **Pure core, thin shell.** Evaluation, diagnosis, re-plan tables, calibration maths, claim checking are pure functions of numbers/labels/strings: no I/O, no clock, no globals, no `ctx`. Only `angles.py` (one LLM call) and the store/CLI adapters do I/O.
3. **Fail-open on cost heuristics, fail-closed on safety.** A bug in an early-stop rule, a diagnosis, an LLM angle or a draft check MUST degrade to the old behaviour (count it, continue) and MUST NOT lose a candidate or a lead. Privacy, grounding, budget and clock rules are never relaxed. **Exception**: V4's claim check is a safety gate and fails *closed* on the draft (no draft), never on the lead.
4. **No personal data in observability.** Events, logs, metrics, exceptions: counts, enums, seam names, ids. Never a person's name, a company name that may be a person's (visitor mode, Ruling 61), a URL path, or page/model text.
5. **Determinism.** Randomness only via `random.Random(seed)` seeded from the run; same inputs ⇒ same decisions. Concurrency order MAY vary; decisions MUST NOT depend on it.
6. **Bounded resources.** Every list/dict/regex added has a documented bound and a test at 10× nominal size; no regex with nested unbounded quantifiers (ReDoS).
7. **Additive data only.** No change to serialised models except optional fields with defaults; the public projections (`publicview`) are allow-lists — a new field is invisible to visitors unless added there, and money/operator-only fields MUST get a test that the public view omits them.
8. **Visitor vocabulary.** Visitor-facing strings follow Rulings 20/30 (no provider, key or money words). Prices appear only in operator output.
9. **All network access through the gateway** (`ctx.gw`) and all model calls through `ctx.llm`; no direct `httpx`/SDK use in the new code.
10. **Simple before clever.** Smallest mechanism that meets the acceptance test; named, documented constants at module top.

---

## 3. Architecture decisions (ADR-lite)

**AD-1 — One `evaluate()` seam (E1–E3, R1).** The engine builds an immutable `WaveSnapshot` after each wave and calls `evaluator.evaluate(snapshot, policy)`; the returned `Decision` carries `stop`, `termination`, `note` and a `diagnosis` (tuple of `Deficit`). `replan.plan_next(diagnosis, history)` turns the diagnosis into the next wave's instructions. The engine's old `if`-chain is deleted *only after* an oracle test proves `evaluate()` equals it on 20 000 random snapshots (E1).
**AD-2 — Modules.** `evaluator.py` (pure) · `replan.py` (extended: `plan_next`, `dedupe_angles`, validators; stays pure) · `angles.py` (the one LLM call + schema use) · `outcomes.py` (marks, polarity; pure; imported by `store.py` and the API) · `calibration.py` (pure maths + a SQL reader function taking a connection-like callable) · `claimcheck.py` (pure). No cycles: new modules import only `models`.
**AD-3 — Flags** (all in `Settings`, env-overridable with the existing `env_flag/env_text`, each with a kill switch; read once per run):

| Setting | Env | Default | Item |
|---|---|---|---|
| `early_stop: str` ∈ `off`/`visitor`/`always` | `PHIUTO_EARLY_STOP` | `visitor` (❓Q1) | E2 |
| `marginal_omega: float` ∈ (0,1) | `PHIUTO_MARGINAL_OMEGA` | `0.25` | E2 |
| `deficit_replan: bool` | `PHIUTO_DEFICIT_REPLAN` | `True` | E3, R1 |
| `angle_dedupe: bool` | `PHIUTO_ANGLE_DEDUPE` | `True` | R3 |
| `llm_angles: bool` | `PHIUTO_LLM_ANGLES` | `True` (❓Q3 answered yes; fallback is always the templates) | R2 |
| `crm_triage_columns: bool` | `PHIUTO_CRM_TRIAGE_COLUMNS` | `True` (❓Q4) | V3 |
| `draft_claim_check: str` ∈ `off`/`numbers`/`full` | `PHIUTO_DRAFT_CLAIM_CHECK` | `numbers` | V4 |
| `draft_cap: bool` | `PHIUTO_DRAFT_CAP` | `True` | V5 |
| `gap_cost_note: bool` | `PHIUTO_GAP_COST_NOTE` | `True` | V6 |

E1, V1, V2 carry no flag: E1 is a refactor proven equal; V1 only *adds* marks; V2 only *reads*.
**AD-4 — Conservation and monotonicity.** (a) The new stop rules only ever **add** stops; they never continue a run the legacy chain would stop, and they never stop a run whose goal is met earlier than the legacy chain would (`goal_satisfied` stays first). (b) Delivery never loses a lead the legacy path would deliver except where V5 documents it.
**AD-5 — Termination codes are a closed set** (`models.Termination`). No new code is added; early stops reuse `budget_ceiling` or `diminishing_returns` and say *why* in `Decision.note` (ledger) and in `GapReport.cost_note`/`next_steps` (operator output).

---

## 4. Work items (specifications)

Each: **Problem → Design → Edge cases → Config/Obs → Tests → Acceptance → Rollback.** Test names are normative prefixes.

### E1 — `evaluator.py`: the wave decision as a pure function (F1)
**Design.**
```python
# phiuto/evaluator.py — imports only models/dataclasses/typing
@dataclass(frozen=True)
class WaveSnapshot:
    wave: int; max_waves: int; n: int; counted: int; counted_before: int       # counted at the wave's start
    fit_count: int; fit_before: int; assessed: int; candidates_new: int         # new candidates this wave
    time_hit: bool; out_of_time: bool; budget_hit: bool; meter_exhausted: bool
    spent_eur: float; budget_eur: float; elapsed_s: float; max_s: float
    named: int; named_before: int; routes: int                                   # named leads now / at the wave's start; those with a route
    rejections: tuple[tuple[str, int], ...]                                      # (bucket, count) from replan.bucket_counts
@dataclass(frozen=True)
class Decision:
    stop: bool; termination: Termination | None; note: str = ""; diagnosis: tuple["Deficit", ...] = ()
def evaluate(s: WaveSnapshot, policy: Policy) -> Decision
```
With `Policy.early_stop="off"` and no diagnosis requested, `evaluate` reproduces the legacy order exactly (goal → clock → budget → diminishing → max waves). `Engine._execute` builds the snapshot in one helper `_wave_snapshot(...)` (≤ 20 lines), calls `evaluate`, and acts on `Decision`; `replan.bucket_counts(rejections, goal)` is the existing `_bucket` logic exposed (no behaviour change to D5).
**Edge cases.** `n ≤ 0` (clamped upstream); `wave` beyond `max_waves`; NaN/negative spend; `budget_eur == 0`; both time and budget hit (legacy order wins); `counted ≥ n` together with `time_hit` (goal wins, as today); first wave with zero fits (never `diminishing_returns` at wave 1).
**Tests.** *Oracle:* a verbatim copy of the legacy chain lives in the test file as `legacy_decision(s)`; a property test draws **20 000** seeded random snapshots (`random.Random(seed)`, 50 seeds × 400) and asserts `evaluate(s, Policy.legacy()) == legacy_decision(s)` on `(stop, termination)`. Table tests for every code and every tie. Integration: the existing multi-wave offline tests unchanged; `--leads 20` still ends `diminishing_returns` with flags off.
**Acceptance.** Oracle green; `engine.py` no longer contains the termination `if`-chain; whole suite identical to baseline. **Rollback.** n/a (refactor); revert the change set.

### E3 — Deficit diagnosis (F3)
**Design.** `evaluator.diagnose(s) -> tuple[Deficit, ...]`, a closed taxonomy computed with fixed, named thresholds:
| Deficit | Rule (people mode unless stated) |
|---|---|
| `short_of_candidates` | `candidates_new < max(3, n // 2)` in the last wave |
| `wrong_geography` | geography bucket ≥ 3 and ≥ 25 % of the wave's rejections |
| `directories_dominate` | directory bucket ≥ 3 and ≥ 25 % |
| `criteria_too_strict` | `failed_hard_criterion` ≥ 5 and ≥ 50 % |
| `fit_but_no_owner` | `fit_count − fit_before ≥ 3` and `(named − named_before) / (fit_count − fit_before) < 0.5` (not in `people=False`) |
| `all_unreachable` | `counted ≥ 3` and `routes == 0` |
Each `Deficit` is `(kind, magnitude: float)`; order = the table order, then magnitude. Pure, deterministic, no strings built from page/model text. Diagnosis runs only when `deficit_replan` is on; otherwise `()`.
**Edge cases.** Empty wave; all buckets below threshold ⇒ `()`; ties; people-off runs (no owner deficits); a single huge bucket (10 000 rejections).
**Tests.** One table test per rule at, just below and just above its threshold; property: `diagnose` is a pure function (same input twice ⇒ same output) and never raises for any snapshot of the fuzz generator; no-name guarantee (feed names/domains in the rejections' text and assert the output holds only enums and floats). **Acceptance.** Tables green; engine emits one `evaluation` ledger event per wave with counts/enums only. **Rollback.** `PHIUTO_DEFICIT_REPLAN=0`.

### E2 — Cost-aware stopping (F2, V6 input)
**Design.** In `evaluate()`, when `policy.early_stop` applies (`always`, or `visitor` and the run is a visitor's): two additional stops, evaluated **after** the legacy goal/clock/budget checks and **before** the legacy diminishing-returns check:
1. **Unreachable on the budget.** `cpl = (spent_eur + PRIOR_CPL × W) / (counted + W)` with `PRIOR_CPL = plan estimate per lead` (passed in `Policy`), `W = 2`. `need = n − counted`; `reserve = n × plan._EST["approach"]` (the delivery drafts). If `need × cpl × 1.25 > budget_eur − spent_eur − reserve` and `wave ≥ 2` ⇒ stop, `termination="budget_ceiling"`, `note="projected"`.
2. **Marginal gain.** `gain_w = counted − counted_before`; `gain_1` = the first wave's gain (kept in the run's history). If `wave ≥ 2` and `gain_w ≤ ω × gain_1` and `gain_1 > 0` ⇒ stop, `termination="diminishing_returns"`, `note="marginal"`.
Neither rule may stop a run in wave 1, nor when `counted ≥ n`. Output wording: operators get the numbers ("about €0.12 per lead in this run; the remaining 12 would need about €1.4"); visitors get "This scout stopped: another search was unlikely to add enough" (no money, Ruling 20).
**Edge cases.** `counted == 0` after wave 1 (cpl from the prior only); `gain_1 == 0` (rule 2 off; legacy handles it); `spent_eur` includes pre-plan spend (the seller's site read, playbook) — **subtract** it (`Meter` lines with seams in `store._PRE_PLAN_SEAMS`) so the estimate matches `plan` semantics; budget tiny (< reserve) ⇒ stop at wave ≥ 2 only; ω outside (0,1) ⇒ clamped.
**Tests.** Unit table (each rule, wave 1 never, goal-met never, off ⇒ legacy). Property: for 20 000 random snapshots, `stop(evaluate(s, P_on)) ⊇ stop(evaluate(s, P_off))` and where both stop, the legacy code wins when it is `goal_satisfied`/`wall_clock_ceiling` (monotonic, AD-4a). Integration: `--leads 20` offline with `early_stop=always` ⇒ cost ≤ 0.40, `termination == "diminishing_returns"`, ≥ 7 leads; with defaults and for `--leads 3` unchanged. **Acceptance.** §1.4 (the `always` row for savings; the default-flags rows unchanged). **Rollback.** `PHIUTO_EARLY_STOP=off`.

### R3 — Cross-wave loop guard (F4)
**Design.** `replan.dedupe_angles(new: Sequence[str], asked: Sequence[str], *, threshold=0.6) -> list[str]`: normalise (casefold, strip punctuation, drop stop-words), word-set Jaccard against every earlier angle; drop a `new` angle whose similarity ≥ threshold to any asked one, and to an earlier angle in `new`. The engine keeps `asked` for the run (bounded to the last 60). If every angle is dropped, the wave keeps the one with the lowest similarity (never an empty wave while templates remain). Applies to templates, playbook recipes and LLM angles alike.
**Edge cases.** Empty inputs; identical angles; angles differing only by a number/geography; very long angle (≥ 1 000 chars, clipped before comparison); 10 000 asked × 50 new in < 200 ms; non-ASCII/Nordic letters (use `casefold` + the repo's `htmltext.fold_letters`).
**Tests.** Unit (identical, near, different, order independence, Nordic folding); property (the result is a subsequence of `new`; never longer; deterministic); perf test at 10×. Integration: a three-wave offline run asks no angle twice (spy on `Discovery.wave`). **Rollback.** `PHIUTO_ANGLE_DEDUPE=0`.

### R1 — Diagnosis-driven re-plan (F3, F4)
**Design.** `replan.plan_next(diagnosis, wave, used_kinds) -> NextWave(kinds: tuple[str,...], avoid_extra: tuple[str,...])` from a fixed table:
| Deficit | Angle kinds (in order) | Extra avoid line (fixed sentence) |
|---|---|---|
| `directories_dominate` | `directory`, `association`, `lookalike` | the D5 directory sentence |
| `wrong_geography` | `regional`, `sector`, `lookalike` | the D5 geography sentence |
| `criteria_too_strict` | `sector`, `attribute`, `lookalike` | the D5 sector sentence |
| `short_of_candidates` | `sector_wide`, `regional`, `signals` | — |
| `fit_but_no_owner` | `lookalike`, `signals` | — (the owner search is the spine's job) |
| none | the legacy wave templates | — |
**Prerequisite refactor (behaviour-preserving, its own change set):** extract each existing template in `seed_angles` into a named family function — `sector` (wave 1 sectors), `lookalike` (customers / good matches), `hiring` (the hiring-signal angle), `directory`/`association` (wave 2 member and award lists), `attribute` (the qualifying-attribute angle), `signals` (wave 3 signal focus), `regional` (wave 3 "less well-known, smaller or regional"), `sector_wide` (the wider sector slice) — wording unchanged, and prove that composing them in the legacy per-wave order equals the legacy output for 200 random goals/models. Then `seed_angles(goal, model, wave, found, *, kinds=())` gains `kinds`; empty ⇒ legacy output byte-for-byte; non-empty ⇒ the template families named, in that order, at most 4, each family's wording unchanged. The playbook's angles and R3's dedupe apply after. `avoid_extra` joins D5's digest (deduped, ≤ 3 lines).
**Edge cases.** Unknown kind (ignored with a counter); family not applicable (no named customers ⇒ no `lookalike`); two deficits ⇒ union in table order, capped at 4 kinds; wave 1 (no diagnosis) unchanged.
**Tests.** Table test per deficit; `seed_angles(kinds=())` equals the legacy output for 200 random goals/models (equivalence property); capped at 4; deterministic. Integration: a scripted wave with a directory-heavy rejection set makes wave 2's angles begin with the directory kind. **Rollback.** `PHIUTO_DEFICIT_REPLAN=0`.

### R2 — LLM-proposed angles (F4)
**Design.** New `angles.py`: `async def propose_angles(ctx, goal, model, diagnosis, found: Sequence[str], asked: Sequence[str]) -> list[str]`; schema `ProposedAnglesOut(angles: list[str])` in `schemas.py`; one `ctx.llm.structured("replan.angles", SYSTEM, user, ProposedAnglesOut, tier="fast")` per wave ≥ 2. **Inputs are screened:** every model-derived or page-derived string (sector words, attributes, disqualifiers) goes through `ctx.untrusted.line(…)`; `found` company names are included **only** if `not ctx.s.visitor` or the name is in `state.cleared` (Ruling 61), never a person. **Validator** (`validate_angle`, pure): 20 ≤ len ≤ 300; no `://`, `@`, backticks or markdown; not `untrusted.reads_as_instruction`; no `namesafe.looks_personal` token pair; at most 4 kept; then R3 dedupe. **Fallback:** any exception, empty or fully invalid output ⇒ the templates (R1/legacy); never raises into the engine (`soft`). Cost ≈ €0.003/wave; add `"angles": 0.003` to `plan._EST`.
**Edge cases.** Prompt injection in sector/attribute text (screened and withheld, counted); model returns the same angle twice, a URL, a person's name, an empty list, 5 000 characters; budget exhausted (skip silently); offline mode (deterministic fixture `tests/fixtures/llm/replan_angles.json`, and `offline.OfflineLLM` MUST know the seam); visitor mode (no names, no money words in the user prompt).
**Tests.** Validator fuzz (5 000 seeded adversarial strings incl. homoglyphs, zero-width, very long, 100 KB, nested markdown): never raises, never passes a URL/instruction/person-looking string; prompt-construction test (hostile sector text ⇒ withheld and absent from the user message); failure matrix (each exception type ⇒ templates, run continues); cost line present; flag off ⇒ no `replan.angles` call (spy). **Acceptance.** Offline `--leads 20` makes ≤ 2 `replan.angles` calls (waves 2–3), results valid, no regression in §1.4. **Rollback.** `PHIUTO_LLM_ANGLES=0`.

### V1 — Outcomes: vocabulary and polarity (F5)
**Design.** New `outcomes.py` (pure): `MARKS` = the existing seven **plus** `bad_fit`, `wrong_person`, `no_route` (additive; `store.OUTCOME_MARKS` and the API import from here; the UI already renders `session.outcome_marks`). Polarity table used by calibration:
| Dial | Positive marks | Negative marks | Unlabelled |
|---|---|---|---|
| company fit | `meeting`, `opportunity`, `won` | `bad_fit` | all others |
| person identification | `replied`, `meeting`, `opportunity`, `won` | `wrong_person` | all others |
| route | `replied`, `meeting`, `opportunity`, `won` | `no_route` | all others |
(`lost` is a lost *deal*, not evidence the fit was wrong, so it labels nothing; `skip`/`contact` are actions, not outcomes.) One mark per lead is kept (the existing `INSERT OR REPLACE`); say so in the docstring. `Store.outcome_rows(limit=5000)` returns `(run_id, lead_id, mark, ts)`.
**Edge cases.** Unknown mark ⇒ 400 as today; case/whitespace variants rejected (closed set, no synonym map — simpler and safer); a lead id that is not in the run (today accepted) stays accepted; erased leads keep their mark (no personal data in it).
**Tests.** The marks list equals `sorted(OUTCOME_MARKS)` in the session payload; each polarity set ⊆ MARKS and disjoint pairs; API accepts the new marks, rejects `Won`; export JSON still carries them. **Acceptance.** Existing outcome tests untouched and green. **Rollback.** revert (additive).

### V2 — Calibration measurement (F5, F6) — no score changes
**Design.** `calibration.py` (pure): `reliability(pairs, bins=5) -> list[Bin(lo, hi, n, mean_p, rate)]` over `(score, label)` pairs, `brier`, `ece`, and `wilson` re-used from `evalkit.stats`; `platt_fit` (two-parameter Newton, ≤ 50 iterations, regularised) and `isotonic_fit` (pool-adjacent-violators) as pure functions **used only to print "what a calibrated score would look like"**; `report(pairs, dial) -> CalibrationReport(n, positives, brier, ece, bins, enough, note)` with `enough = n ≥ 30` (indicative) and a "fit" section only when `n ≥ 200`. `Store.calibration_pairs(dial)` reads in **one SQL statement** starting from `outcomes` and joining each run's lead scores through `json_extract`/`json_each` on `runs.result_json` (guards: `json_valid`, `json_type(...)='array'`; a malformed row costs that row), returns `(score, label)` with labels from V1's polarity. `python -m phiuto.evalkit calibration [--db PATH]` prints the report (operator-only; nothing reads it at runtime).
**Edge cases.** No outcomes ⇒ "not enough outcomes (0)"; all one label (undefined AUC-like stats ⇒ `None`, never NaN or a crash); scores outside [0,1] clamped; 100 000 pairs in < 2 s; lead scores missing; duplicate marks per lead (one by construction).
**Tests.** Known distributions: a sample drawn with `P(label)=score` ⇒ ECE small (< 0.05 at n=5 000, seeded); a sample with labels independent of scores ⇒ large ECE; PAV output monotone non-decreasing; Platt on separable data does not diverge; Brier of a perfect predictor is 0; SQL reader against a real `Store` with 3 runs × 50 leads, one malformed `result_json`, one scalar `$.leads`; erased person does not break it. **Acceptance.** CLI prints the report for the offline store; no runtime path imports `calibration`. **Rollback.** n/a (unused at runtime).

### V3 — Wire the CRM export and add triage columns (F7)
**Design.** (a) **Expose** the existing `to_crm_csv` as an owner-only route `GET /api/runs/{run_id}/export/crm/{preset}` (`preset` ∈ `deliver.CRM_PRESETS`; 404 otherwise; 409 while there is no result; `attachment`, UTF-8 BOM as today). It is **never** offered by the public/visitor export (`FORMATS` stays json/csv/html there). (b) With `crm_triage_columns` on, **append** four columns to every preset — `Phiuto route`, `Phiuto confidence`, `Phiuto timing`, `Phiuto angle` (`nordic`: `Phiuto rutt`, `…`) — after the existing ones, so a saved import mapping keeps working; values via `csv_safe`. (c) A person-less run (`result.people` false) emits blank person cells and the company route.
**Edge cases.** Formula-injection payloads in `angle`/`why` (`=cmd|…`, `+1`, `-2`, `@SUM`, tab, CR) neutralised by `csv_safe`; commas, quotes, newlines and emoji in cells; a lead without `approach`/`routing`; a result stored in an unreadable shape ⇒ 409 as the other exports; preset names with case/space variants ⇒ 404; 5 000 leads in < 1 s.
**Tests.** Golden-header test per preset (old columns first and unchanged; four appended); round-trip through `csv.reader`; injection fuzz (2 000 seeded cells starting with each dangerous character and with Unicode lookalikes) — no cell begins with `= + - @ \t \r` unescaped; route auth (needs a principal; another workspace's run ⇒ 404); public export unchanged (byte-compare). **Acceptance.** The route answers for all three presets on the offline run; flag off ⇒ the old header. **Rollback.** `PHIUTO_CRM_TRIAGE_COLUMNS=0` (route stays; columns revert).

### V5 — Draft only what is delivered (F9)
**Design.** In the deliver stage, `limit = goal.n_leads + max(1, s.deep_slack)` when `draft_cap` is on (legacy: `n + 3`); leads beyond it keep `approach=None` (already supported by every writer). `Settings.deep_slack` is the D1 knob, so `PHIUTO_DEEP_SLACK=2` raises both.
**Edge cases.** Fewer eligible leads than the limit; `people=False` (company-level drafts); `n=1`; visitor mode.
**Tests.** Counts: `--leads 3` ⇒ ≤ 4 `approach.draft` calls; `--leads 20` ⇒ ≤ delivered leads; flag off ⇒ legacy `n+3`; every delivered lead beyond the cap renders in JSON/CSV/HTML without an approach. **Rollback.** `PHIUTO_DRAFT_CAP=0`.

### V4 — Draft claim-support gate (F8)
**Design.** `claimcheck.py` (pure). `checkable(text) -> list[Token]` extracts **numbers** (digits with optional separators, `%`, `€/kr/SEK/EUR/MSEK`, years) and, in `full` mode, **capitalised multi-letter words not at a sentence start** and ALL-CAPS acronyms ≥ 2. `supported(token, facts, allowed)` = the token (folded: casefold, accents stripped, thousands separators removed) occurs in some **cited** fact (`fact_ids_used`) or in `allowed` (the lead's company name, the seller's name, the person's name and title, month/day names). `apply(approach, facts, used, allowed, mode)`: a sentence of the opener/angle containing an unsupported token is **removed**; if the opener becomes empty the **draft is refused** (`approach.unsupported`, counted like `approach.uncited`); `facts_to_mention` items not present in any cited fact are dropped. A deterministic **filler list** (`hope this finds you well`, `game-changer`, `synergy`, `revolutionary`, … plus Swedish equivalents; constants) sets `automation_allowed=False` and adds the fixed risk line "The draft contains filler wording." — no model call. The Jev audit stays optional on top. Language: `numbers` mode is language-neutral; `full` is **skipped for `goal.language == "de"`** (German capitalises nouns).
**Edge cases.** Numbers written as words; "3,5 miljoner" vs "3.5 million" (separator folding); a fact in another language than the opener; empty facts; tokens in the person's own name; text of 100 KB; Unicode confusables; a sentence splitter that must not split on "AB." or "Dr." (small abbreviation list); the visitor path (scrubbed approach) runs the gate **before** the visitor scrub so a removed sentence is not re-created.
**Tests.** Unit table (supported/unsupported number, entity, separators, accents, allowed names); fuzz 5 000 random (facts, text) pairs — never raises, never removes a sentence whose tokens are all in the facts, always removes one with a fresh number; perf 100 KB < 50 ms; integration with `OfflineLLM` fixtures: a fixture draft with an invented "12 %" is stripped/refused and counted; the golden approach tests still pass (their drafts cite what they say); filler fixture ⇒ `automation_allowed=False`. **Acceptance.** §1.4 (0 unsupported numbers). **Rollback.** `PHIUTO_DRAFT_CLAIM_CHECK=off`.

### V6 — `gap_report` with a price (F10)
**Design.** `GapReport` gains `cost_note: str = ""` (optional field, default empty). `gap_report(..., cost=Cost(spent_eur, counted))` — when `not visitor`, `s.gap_cost_note` and `counted > 0`: "This run spent about €X per counted lead (€T in all); the remaining N would need about €Y more." using E2's `cpl` estimator (one function shared with `evaluator`). Never computed for visitors. `publicview`'s gap projection is an allow-list: **add a test that the public view omits `cost_note`**; `rerank_stored` keeps the stored note.
**Edge cases.** `counted == 0` (no sentence); goal met (no remaining); NaN spend; stored old results without the field.
**Tests.** Wording table; visitor never sees it (public view + public CSV/HTML); old result JSON still validates; operator HTML/JSON include it. **Rollback.** `PHIUTO_GAP_COST_NOTE=0`.

---

## 5. Data flow after all items
```
… spine ─► WaveSnapshot ─► evaluate(policy) ─► Decision{stop?, termination, note, diagnosis}
                                   │ continue
                                   ▼
        replan.plan_next(diagnosis) ─► kinds + avoid ─► seed_angles(kinds) ─► [R2 angles.propose] ─► dedupe (R3) ─► bandit (D10) ─► Discovery.wave
 stop ─► deliver: rank ─► draft (cap V5, claim gate V4) ─► gap_report (+price V6) ─► exports (+CRM V3) ; marks (V1) ─► calibration report (V2)
```

---

## 6. Test strategy (applies to every item)

### 6.1 Layers
1. **Unit** — pure modules, no event loop where avoidable, < 50 ms each.
2. **Property/fuzz** — `random.Random(seed)`, seeds in the parametrisation, printed on failure.
3. **Integration (offline)** — `run_engine`/CLI on the fixture web; no network, no key.
4. **Equivalence** — §6.4.
5. **Stress/chaos** — §6.5, `@pytest.mark.stress` (registered in `tests/conftest.py`).

### 6.2 Global invariants (helper `assert_run_invariants` in `tests/stress_harness.py`, extended)
- **I1 monotonic stop (AD-4a).** New rules only add stops; legacy `goal_satisfied`/`wall_clock_ceiling` win.
- **I2 budget.** `total_cost_eur ≤ budget_eur` in every scenario (the meter's hold semantics).
- **I3 conservation.** Every candidate and every lead is accounted for exactly once across waves (leads ∪ rejected); a re-planned wave never re-queues a delivered/rejected domain.
- **I4 privacy.** Canary person/company strings absent from events, logs (`caplog`), the DB rows the new code writes, exported CSV/HTML for visitors; `cost_note` absent from every public projection.
- **I5 determinism.** Same seed ⇒ same decisions, diagnosis, angles, drafts' gate results, calibration report.
- **I6 bounded.** Added structures stay within their documented bounds at 10× size.

### 6.3 Economics test (`tests/test_deliver_economics.py`)
Runs `--leads 3` and `--leads 20` offline and asserts the §1.4 table (cost, leads, termination, draft counts); a second parametrisation with **all flags off** asserts the **baseline numbers exactly** (record them from the unmodified tree first).

### 6.4 Equivalence (`tests/test_flags_equivalence_567.py`)
For each flag: run with that flag OFF and all others ON ⇒ the stage's output equals the flags-all-OFF run for the stage it controls (evaluator decisions, `seed_angles` output, CRM header, `approach.draft` count, claim gate, gap narrative). One more test: all flags OFF ⇒ `RunResult` equals the baseline snapshot after normalising ids/timestamps.

### 6.5 Stress and chaos scenarios (`tests/test_deliver_stress.py`)
Reuse `tests/stress_harness.py` (Choreographer, scripted web/LLM, seeded fuzzer — no real sleeps over 10 ms).
| ID | Scenario | Asserts |
|---|---|---|
| S1 | 20 000 random `WaveSnapshot`s through `evaluate` (flags on/off) | no exception; I1; deterministic; < 2 s |
| S2 | Scripted multi-wave runs (n ∈ {1, 5, 20, 50}, yields 0 %…100 %, budget tight/loose, clock tight) through the real wave loop | termination valid and monotone vs legacy; I2, I3; never an empty wave while templates remain |
| S3 | R2 chaos: LLM returns garbage / URLs / injections / duplicates / nothing / raises each exception type / is slow | templates used, run completes, nothing unscreened in prompts or events |
| S4 | V4 fuzz: 5 000 drafts incl. 100 KB, Unicode confusables, adversarial punctuation | no exception, linear-ish time, gate never removes a fully supported sentence |
| S5 | V3 CSV: 5 000 leads with injection payloads and exotic Unicode; round-trip parse | all cells safe; header stable |
| S6 | V2 SQL reader: 1 000 runs × 50 leads, malformed rows, concurrent writes of marks while reading | no error, result consistent, < 3 s |
| S7 | Cancel the run at random points during a wave decision and during delivery (50 seeds) | no leaked tasks/slots/held budget; `status` consistent |
| S8 | Memory: R3 with 10 000 asked angles, E3 with 10 000 rejections (`tracemalloc` delta < 50 MB) | bounded (I6) |

### 6.6 Flake and performance gates
Each stress test MUST pass **20 consecutive seeded runs** (loop inside the test, not a shell loop). No `sleep`-based timing; performance is asserted as ratios (10× input ⇒ ≤ 15× time), never absolute milliseconds on shared CI.

---

## 7. Sequencing and change-set plan
```
E1 ──┬─ E3 ─┬─ R1 ──┐
     │      └─ E2 ──┼─ V6
R3 ──┴───────────────┤
V1 ── V2             │
V3 · V5 · V4 (independent) ·  R2 (after R3, R1)
```
Recommended merge order (each a reviewable change set ≤ ~400 changed lines excluding tests): **E1 → V1 → E3 → R3 → R1 → E2 → V3 → V5 → V4 → V2 → V6 → R2.** After each: run the whole suite, append §12. Per-change-set checklist (paste in the hand-off note): flag name · files · tests added (names) · baseline vs after suite counts · economics numbers · invariants run · manual steps · rollback.

---

## 8. Non-goals (explicit)
- **Re-weighting or replacing any live score** (confidence, route thresholds) — V2 only *measures*; enabling a calibrated score needs ≥ 200 labelled leads per store and a separate, gated spec.
- On-demand drafting of leads beyond the V5 cap (a new API); a stable CRM `ID` column (domain/orgnr already are the match keys the presets use).
- Sending, sequencing or scheduling anything; cross-tenant pooling of outcomes (a privacy decision); gating `explore_for_person`.

## 9. Verification procedures
### 9.1 Before the first edit
Record the failing-test names of the full suite and the §1.4 numbers; keep them in the change description, not in the repo.
### 9.2 Reproduce the baseline
```bash
cd backend && D=$(mktemp -d) && PHIUTO_OFFLINE=1 PHIUTO_DATA_DIR=$D uv run python -m phiuto run nordlys.example --leads 20
python3 - "$D" <<'EOF'
import sys,sqlite3,json
d=json.loads(sqlite3.connect(sys.argv[1]+'/phiuto.sqlite3').execute("select result_json from runs").fetchone()[0])
print({l['seam']:l['calls'] for l in d['costs']}, d['total_cost_eur'], d['gap_report']['termination'], len(d['leads']))
EOF
```
### 9.3 Known pre-existing failures (ignore; do not "fix")
`test_security_browser*`, `test_security_egress*`, `test_security_websocket*`, `test_scraping_live*` (browser sandbox); `test_deploy::…hosted_configuration`; `test_sweden::…hosted_configuration_cannot_be_read`; and the flaky `test_extras::…ordinary_fixtures…` (wall-clock seconds; fails ≈ 1 run in 6 on the untouched tree). Ruff: pre-existing `E741`, unused imports, `qualify.py` undefined `Any`.
### 9.4 Manual checks for the human (after all items)
1. `--leads 20` offline: three waves become two, cost ≤ €0.40, the summary says why; `PHIUTO_EARLY_STOP=off` restores three.
2. `--leads 3`: same four leads and cost as before.
3. Download `…/export/crm/hubspot` for a finished run; open in a spreadsheet: old columns first, four `Phiuto …` columns last, no cell starts with `=`.
4. Mark a lead `bad_fit` in the UI; run `python -m phiuto.evalkit calibration`: it reports the count and "not enough outcomes".
5. Read one delivered opener: every number in it appears in its listed facts.
6. Operator HTML/JSON show `cost_note`; the visitor view and visitor CSV do not.

## 10. Decisions (defaults chosen so work is not blocked; do not change a default without an answer)
| # | Question | Default used | Affects |
|---|---|---|---|
| Q1 | When the goal cannot be reached on the remaining budget: stop early, or continue to the ceiling and only say so? | stop early for **visitors**, continue (and say so) for operators; `PHIUTO_EARLY_STOP=always` for everyone | E2 |
| Q2 | Outcome vocabulary | the seven existing marks + `bad_fit`, `wrong_person`, `no_route` | V1 |
| Q3 | Spend ≈ €0.003 per wave on LLM angles though quality is unverifiable offline | **yes**, behind `llm_angles`, templates always the fallback | R2 |
| Q4 | CRM triage columns by default | **yes**, appended after the existing columns | V3 |
| Q5 | Is exposing the CRM export (V3a) wanted at all, given it was never wired? | yes, owner-only | V3 |

## 11. Risk register
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An early stop ends a run that would have found leads | Medium | Medium | AD-4 monotonic rules, ω conservative (0.25), wave ≥ 2 only, operators default to no early stop for budget reasons, kill switch |
| Evaluator refactor changes a termination | Low | High | 20 000-snapshot oracle test before the chain is deleted |
| Claim gate false positives strip good sentences | Medium | Low | `numbers` mode by default, `full` opt-in, German skip, fixtures, counter in the ledger to tune |
| LLM angles inject or leak | Low | High | screened inputs, no names in visitor mode, validator, fallback, chaos tests |
| CRM export leaks person data to visitors | Low | High | owner-only route, public formats unchanged and byte-compared |
| `cost_note` reaches a visitor | Low | Medium | allow-list projections + explicit public-view tests (Ruling 20) |
| Calibration SQL slow on big stores | Low | Low | single statement from `outcomes`, row guards, perf test |

## 12. Iteration log
- 2026-10-04 v1 — audit, research, backlog.
- 2026-10-04 v2 — rewritten as an implementation spec: **audit corrected** (outcome marks are a closed set that nothing reads; the CRM export is dead code; the generic CSV already carries route/confidence/timing), ADRs, modules, flags, per-item specs with edge cases, test matrix incl. stress, sequencing, Definition of Done, risks, decisions with defaults. Nothing implemented.
- 2026-10-04 v3 — **implemented, uncommitted**: E1 `evaluator.py`, E2 early stop, E3 deficits, R1 `replan.plan_next` + angle families, R2 `angles.py`, R3 `dedupe_angles`, V1 `outcomes.py`, V2 `calibration.py` (+ `evalkit calibration`), V3 CRM route + triage columns, V4 `claimcheck.py`, V5 draft cap, V6 `GapReport.cost_note`. Flags: `PHIUTO_EARLY_STOP`, `_DEFICIT_REPLAN`, `_ANGLE_DEDUPE`, `_LLM_ANGLES`, `_CRM_TRIAGE_COLUMNS`, `_DRAFT_CLAIM_CHECK`, `_DRAFT_CAP`, `_GAP_COST_NOTE`. Measured offline: `--leads 3` €0.2479 (unchanged); `--leads 20` €0.4815 → €0.3921 with `PHIUTO_EARLY_STOP=always` (default flags €0.44: the offline fixture lets proposed angles run one more search; a real search cannot be measured here). Full suite: no failure beyond the known pre-existing ones. Deviations: (a) deficit-driven angle choice changes the 20-lead run (`PHIUTO_DEFICIT_REPLAN=0` restores it); (b) V2 reads only the two dials that have a score (`company_fit`, `person_identification`) — `route` has none; (c) V4 refuses a draft whose angle, or whose whole opener, is unsupported; `numbers` mode by default, `full` only acronyms for German; (d) tests that mean "the unmodified run" now also switch off `draft_cap` (`conftest._full_spine`, `test_flags_equivalence`, `test_spine_admission`). Found by the V4 fuzz: a punctuation-only sentence crashed the abbreviation check (fixed).

## 13. References (research)
Stopping: [TASR](https://arxiv.org/html/2606.13814), [Stop-RAG](https://openreview.net/pdf?id=fN4PJNYgs3), [cost-aware stopping](https://arxiv.org/pdf/2507.12453), [token economics](https://arxiv.org/html/2605.09104v1) · Replanning: [Reflexion](https://agent-patterns.readthedocs.io/en/stable/patterns/reflexion.html), [PreFlect](https://arxiv.org/html/2602.07187), [multi-agent reflection](https://www.emergentmind.com/topics/multi-agent-reflection-mechanism) · Query expansion limits: [arXiv 2505.12694](https://arxiv.org/pdf/2505.12694) · Calibration: [overview](https://www.kdnuggets.com/a-deep-dive-into-calibration-of-language-models-platt-scaling-isotonic-regression-temperature-scaling), [Niculescu-Mizil & Caruana](https://www.cs.cornell.edu/~alexn/papers/calibration.icml05.crc.rev3.pdf) · Outreach safety: [guardrails](https://www.jeeva.ai/blog/guardrails-preventing-ai-hallucinations-sales-engagement), [AI cold-email mistakes](https://instantly.ai/blog/7-costly-ai-cold-email-personalization-mistakes-startup-founders-must-avoid/).
