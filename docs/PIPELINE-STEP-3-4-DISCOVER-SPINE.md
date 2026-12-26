# Implementation spec — Step 3 (Seed / discovery) and Step 4 (per-company spine)

| | |
|---|---|
| Status | **v3 — implemented in the working tree, uncommitted** (2026-10-04); §13 is the implementation record |
| Audience | the AI developer team that will implement it; read §0 first |
| Scope | `backend/phiuto/` only — `engine.py`, `discover.py`, `seed.py`, `qualify.py`, `signals.py`, `people.py`, `llm.py`, `store.py`, `config.py`, + new modules named below |
| Companion | `docs/PIPELINE-STEP-1-2-UNDERSTAND-PLAN.md` (already implemented, uncommitted) |
| Out of scope | the Next.js site, `frontend/`, any new dependency, golden/labelled quality sets, UI work |

Keywords **MUST / MUST NOT / SHOULD / MAY** are used as in RFC 2119. Legend: ✅ verified in code or in an offline run · ⚠️ read, not run live · ❓ needs a human decision (§10).

---

## 0. How to use this document (rules for implementers)

1. **One work item = one reviewable change set**, in the order of §7. Do not combine items. Do not start an item whose dependencies (§7) are not merged.
2. **Never commit, stage, push or create a branch.** Leave changes in the working tree; the human commits (`CLAUDE.md` standing constraints 2–3). Never print or store keys, tokens, page text, person names or company names in logs, ledger events, test output or this document.
3. **Hard stops.** Do not edit `backend/pyproject.toml`, `backend/uv.lock`, `tools/guard/**`, `.githooks/**`, `.github/workflows/**`. Register pytest markers in `tests/conftest.py` (`pytest_configure`), never in `pyproject.toml`. No new dependency, ever; bandit/priority-queue/fuzz helpers are written locally with the standard library (`heapq`, `random.Random(seed)`, `statistics`).
4. **Surgical edits.** Touch only what an item names. Extract-method refactors are separate steps (§7) and MUST be behaviour-preserving, proven by the unchanged existing suite.
5. **Every item ships with**: (a) its feature flag (§3, AD-3), (b) its tests (§6 matrix), (c) its ledger counters (§8), (d) an update to this document's §11 log. A change without tests is not done.
6. **Definition of Done (per item)** — all must hold:
   - [ ] `cd backend && uv run pytest -q -p no:warnings` shows **no failure beyond the known pre-existing set** (§9.3), compared against a baseline taken *before* the first edit.
   - [ ] New tests fail on the pre-change code and pass after (write them first; show the red run in the PR description).
   - [ ] `uv run ruff check <touched files>` and `uv run mypy <touched new modules>` add **no** new findings vs. the baseline (existing files have known pre-existing findings; do not "fix" unrelated ones).
   - [ ] Flag OFF ⇒ behaviour **byte-identical** to before (§6.4 equivalence test).
   - [ ] Economics test (§6.3) meets the item's target.
   - [ ] No new personal data path: ledger/event/log strings hold counts and enums only (§2.4).
   - [ ] Docstrings state the *why* and the invariant, in the repo's existing style (long-form, ruling references where one applies).
7. **If anything here is ambiguous or contradicted by the code, stop and ask** (§10); do not guess.

---

## 1. Context, goals, measured baseline

### 1.1 What the two steps are
- **Step 3 — Seed.** `Discovery.wave()` fills `need = (n − counted) × candidate_multiplier − len(queue)` candidates, cheapest tier first (register → free search + mined list pages → provider `web_search`). ≤ `max_waves` (3). Each re-plan uses `seed_angles`/playbook angles and the names of good matches.
- **Step 4 — Spine.** `Engine._process_wave` runs each candidate through `_process_company` under `company_concurrency=6`, 180 s cap each: own-business check (visitor) → dedupe → `assess_company` → claim → `find_people` (+ `explore_for_person`) → `find_signals` → LinkedIn company page → stack → scrub → confidence → route. The only stop test is **at company start**: `counted ≥ n + 2` (`engine.py` ~647).

### 1.2 Baseline (✅ observed; reproduce with §9.2 before any edit)
Offline run, `nordlys.example`, goal **n = 3**:

| Seam | calls | provider searches | est. € | share |
|---|---|---|---|---|
| `signals.research` | 7 | 14 | 0.156 | **48 %** |
| `seed.search` | 4 | 8 | 0.089 | 28 % |
| `people.explore` | 2 | 2 | 0.028 | 9 % |
| `approach.draft` | 6 | 0 | 0.021 | 6 % |
| `company.assess` | 8 | 0 | 0.001 | 0.4 % |
| other | | | 0.026 | 8 % |

9 candidates → 8 assessed → **7 fully processed for a goal of 3**; total ≈ €0.32; 43 fetches. Per-unit constants in `plan._EST` agree (signals ≈ 12 × assess). Absolute € are fixture estimates; **ratios and call counts are the contract**.

### 1.3 Findings → items (traceability)

| Finding | Evidence | Item |
|---|---|---|
| F1 Overshoot: goal checked only at company start; with 6 concurrent, 6 companies are past the gate when it is met | run above | **D1** |
| F2 Spend order inverted: the 0.4 % step decides, the 48 % step runs for everyone | `_process_company` always calls `find_signals` when `fit != undecidable` | **D1, D2** |
| F3 Queue order = origin only; consensus, register match, home screen unused | `_process_wave` | **D3** |
| F4 Over-supply is the constant 4 | `engine.py` `need = …` | **D4** |
| F5 Re-plan ignores why candidates were rejected | `seed_angles(…, found=)` only | **D5** |
| F6 People and company-level signals run sequentially | `_process_company` | **D6** |
| F7 `assess` reads home + one about page; hard criteria often `undecidable` | `about = smap.get("about")[:1]` | **D7** |
| F8 No cross-run reuse of assessments | none exists | **D8** |
| F9 No prompt-cache hygiene/measurement | `llm.py` books `cached_tokens`, sets no cache key | **D9** |
| F10 Source allocation is a fixed ladder; `source_yield` is reported, never fed back | `deliver.py` ~889 | **D10** |

### 1.4 Success metrics (targets are acceptance gates, §6.3)
| Metric | Baseline | Target |
|---|---|---|
| Companies reaching the deep stage (`signals.research` calls), n = 3 | 7 | **≤ n + deep_slack + (admitted that did not count)** — measured 4 |
| Delivered top-n leads (company domains) vs. baseline run | — | **identical set** |
| Offline total cost, n = 3 | 0.32 | **≥ 20 % lower** (measured: 0.2479, −22.9 %), flags all ON |
| Wall time of the offline run (median of 5) | T₀ | **≤ T₀ × 1.10** (noise margin; D6 should lower it) |
| Flag OFF | — | byte-identical `RunResult` (modulo timestamps/ids) |

---

## 2. Engineering principles (binding)

1. **Engine orchestrates; modules decide.** New decision logic lives in small, pure, individually testable modules; `engine.py` only wires them. No new logic blocks > ~25 lines inside `_process_company`/`_process_wave`.
2. **Pure core, thin shell.** Scoring, estimation, digesting, ranking are **pure functions/dataclasses** (no I/O, no clock, no globals, no `ctx`). I/O and concurrency primitives are confined to `admission.py`.
3. **Fail-open on cost optimisations, fail-closed on safety.** A bug in a *cost* heuristic (priority, yield, digest, cache) MUST degrade to the old behaviour (log a count, continue) and MUST NOT lose a candidate. Privacy, grounding, budget and clock rules are never relaxed.
4. **No personal data in observability.** Ledger events, `log.*`, metrics, exceptions: counts, enums, seam names, ids. Never a person's name, a company name that may be a person's (visitor mode, Ruling 61), a URL path, or page text. (`identity/12` R6.)
5. **Determinism.** Any randomness (bandit exploration) is `random.Random(seed)` seeded from `run_id`; the same inputs MUST give the same order. Concurrency order MAY vary, but results MUST NOT depend on it beyond the documented tie-break.
6. **Bounded resources.** Every queue/dict added has a documented bound and a test that exercises it at 10× the nominal size.
7. **Backwards compatible data.** No change to serialised models (`Company`, `Lead`, `RunResult`, `Plan*`) except additive optional fields with defaults. Prefer pydantic `PrivateAttr` or engine-local state to avoid API/schema churn.
8. **Public-scout vocabulary.** Visitor-facing strings follow Rulings 20/30 (no provider, key or money words). Reuse existing phrases (`stopped`, `_CEILINGS`, `"the goal was already satisfied"`).
9. **All network access goes through the gateway** (`ctx.gw`): robots, deny-list, egress guard and caps apply to every new fetch (D7). No direct `httpx` use in the spine.
10. **Simple before clever.** Smallest mechanism that meets the acceptance test. Constants are named, documented, and live at module top.

---

## 3. Architecture decisions (ADR-lite)

**AD-1 — One admission gate, ordered by priority (unifies D1+D2; resolves the former "streaming UX" question).**
A new `admission.DeepGate` guards the *expensive* stage of the spine. Companies finish the cheap phase (assess + people + free company-level signals) concurrently as today, then call `await gate.enter(priority)`; the gate admits at most `capacity = n + deep_slack − counted − inflight` at a time while the goal is open, **highest priority first**; a company that is not admitted *waits* (it is not dropped) and is released with `False` only when the goal is met or the run stops. Leads still stream out one by one as each admitted company finishes — no two-phase barrier, no UX regression. Alternatives rejected: (a) a hard `if` re-check before signals — still wastes concurrency and drops good waiters; (b) a separate Phase-B pass after the wave — delays every lead and changes streaming.

**AD-2 — Module layout (new files, all pure unless stated).**
`phiuto/admission.py` (asyncio, I/O-free; the only concurrency primitive) · `phiuto/priors.py` (candidate prior, deep priority) · `phiuto/yields.py` (yield estimator, bandit-lite) · `phiuto/replan.py` (rejection digest) · `phiuto/concurrency.py` (`gather_cancelling`, D6). Existing modules gain small, named seams only. No circular imports: new modules import only `models`.

**AD-3 — Feature flags, all in `Settings` (`config.py`), env-overridable via the existing `env_flag` pattern, each with a kill switch.**

| Setting | Env | Default | Item |
|---|---|---|---|
| `spine_admission: bool` | `PHIUTO_SPINE_ADMISSION` | `True` | D1, D2 |
| `deep_slack: int` (≥ 0) | `PHIUTO_DEEP_SLACK` | `1` | D1 |
| `candidate_prior: bool` | `PHIUTO_CANDIDATE_PRIOR` | `True` | D3 |
| `adaptive_supply: bool` | `PHIUTO_ADAPTIVE_SUPPLY` | `True` | D4 |
| `rejection_replan: bool` | `PHIUTO_REJECTION_REPLAN` | `True` | D5 |
| `overlap_stages: bool` | `PHIUTO_OVERLAP_STAGES` | `True` | D6 |
| `second_look: bool` | `PHIUTO_SECOND_LOOK` | `True` | D7 |
| `assess_cache: bool` | `PHIUTO_ASSESS_CACHE` | **`False`** until ❓Q2 is answered | D8 |
| `prompt_cache_key: bool` | `PHIUTO_PROMPT_CACHE_KEY` | `True` | D9 |
| `source_bandit: bool` | `PHIUTO_SOURCE_BANDIT` | `True` | D10 |

Flag OFF ⇒ the pre-change code path, verbatim (guarded by a single `if`, not scattered). Flags are read once into the run's `Settings`; never re-read mid-run.

**AD-4 — Conservation law (the master invariant).** For every wave, each candidate in `queue` ends **exactly once** as a delivered `Lead`, a `Rejected` entry, or a visitor `left_out` count — never twice, never zero. Every item MUST preserve it; §6.2 tests it under fuzz.

**AD-5 — Admission accounting is by in-flight, not by promise.** `inflight` = companies admitted and not yet finished (success, rejection or error — `leave()` is called in `finally`). `counted` is the existing `_FindState.counted`. A company that is admitted but does not produce a counted lead frees its slot automatically, so recall is not capped by the first admissions.

---

## 4. Work items (specifications)

Each item: **Problem → Design → Edge cases → Config/Obs → Tests → Acceptance → Rollback**. Test names are normative prefixes; add more as needed.

### D0 — Preparatory refactors (behaviour-preserving; no flags)
Prerequisite for D1/D2/D6/D7. Each is its own change set; the full existing suite MUST stay unchanged (not "mostly green").

- **D0a `signals.find_signals` split.** Extract
  - `async def find_company_signals(ctx, goal, model, assessed, extra_pages=None) -> SignalResult` — the owner-independent part: competitor footprint, `_careers_signal`, `_job_ad_signal`, `_extras`.
  - `async def finish_signals(ctx, goal, model, assessed, owner, partial: SignalResult) -> SignalResult` — `with lane("news"): return await _research(…)`.
  - `find_signals(...)` stays as the public wrapper = both, in order (existing callers/tests untouched).
- **D0b `qualify.assess_company` extract-method** (needed by D7/D8): `_ask_model(ctx, criteria, pages, hints) -> CompanyAssessmentOut`, `_gate_verdicts(...) -> list[CriterionResult]` (the grounded gating loop), keeping the function's signature, outputs and emitted events unchanged.
- **D0c `_FindState` counters**: add `assessed: int = 0`, `deep_inflight: int = 0` (the gate owns the truth; the state only exposes read access), plus per-origin tallies `origin_assessed: dict[str,int]`, `origin_counted: dict[str,int]` (needed by D4/D10). Bounded by the number of origins (6).
- **Acceptance (all D0):** existing suite identical to baseline; `git diff --stat` shows only moves + new names; new signature tests (`test_find_signals_wrapper_equals_split`) prove `find_signals == finish(find_company)` on fixtures.

### D1 + D2 — Admission gate with priority (F1, F2)

**Problem.** The goal is tested once per company at its start; concurrency (6) × slack (2) lets ~7 companies reach the 48 %-of-spend stage for a goal of 3.

**Design.**
```python
# phiuto/admission.py  — asyncio only, no phiuto imports except typing
class DeepGate:
    def __init__(self, *, goal_met: Callable[[], bool], open_slots: Callable[[], int]) -> None: ...
        # goal_met()   = counted >= n                       (evaluated lazily, on every wake-up)
        # open_slots() = n + deep_slack - counted - inflight (clamped >= 0)
    async def enter(self, priority: float) -> bool: ...
        # True = admitted (caller MUST call leave() exactly once, in finally)
        # False = no longer wanted (goal met / gate closed): caller records not_attempted
    def leave(self) -> None: ...           # idempotent per admission; wakes waiters
    def notify(self) -> None: ...          # state changed (a lead was counted): re-evaluate
    def close(self) -> None: ...           # run stopping: all waiters -> False; later enter() -> False
    @property inflight / waiting -> int    # for ledger counters and tests
```
- Waiters in a `heapq` keyed `(-priority, seq)`; `seq` = arrival counter (stable FIFO tie-break). Admission is O(log w). Each waiter holds an `asyncio.Future[bool]`.
- **Exact rule.** `goal_met = counted ≥ n`. If `goal_met` or the gate is closed, every waiter (and any later `enter`) resolves `False`. Otherwise a waiter is admitted while `counted + inflight < n + deep_slack`, highest priority first; if the slots are merely busy it keeps waiting. (So `deep_slack` only bounds in-flight over-admission while the goal is still open; once `counted ≥ n` nothing new starts.)
- **Cancellation safety:** `enter()` MUST remove its waiter on `CancelledError` and, if it had been admitted but not yet resumed, release the slot (no leaked slot, no deadlock). `leave()` after `close()` is a no-op.
- **Engine wiring (`_process_company`).** In D1 the order is `find_people` → (explore) → `find_company_signals` → **gate** → `finish_signals` (sequential, as today); D6 later overlaps the first and third. The gate goes after people + company-level signals and before `finish_signals`:
  ```python
  admitted = await gate.enter(deep_priority(...)) if gate else True
  if not admitted:
      return Rejected(..., reason_code="not_attempted", stage="queue",
                      reason="Not researched further — the goal was already satisfied.")   # reuse existing wording
  try: research = await finish_signals(...); ...LinkedIn...
  finally: gate and gate.leave()
  ```
  After a lead is appended in `_process_wave.one`, call `gate.notify()`. The gate is created per wave in `_process_wave` (`goal_met`/`open_slots` close over `state`) and `close()`d in a `finally` when the wave ends.
- **Priority (D2)** — `priors.deep_priority(fit, owner_found, prior, *, people) -> float` ∈ [0, 1]: `fit_w * person_w * (0.5 + 0.5*prior)` with `fit_w = {"fit":1.0, "uncertain":0.6}`, `person_w = 1.0 if owner_found else 0.5` (people mode) / `1.0` (people off). Weights are module constants; tests pin the **ordering** (fit+owner > fit+no owner > uncertain+owner > uncertain+no owner at equal prior; higher prior wins ties), never the numbers.
- **No-owner candidates** (people mode) carry the lower `person_w`, so they are admitted only when no named candidate is waiting and a slot is free; they still can never raise `counted` (accepted: they are researched only with spare capacity).
- **What is gated.** Only the expensive, optional tail: `finish_signals` (provider/free news search + person corroboration) and the LinkedIn lookup. `assess`, `find_people`, `explore_for_person`, free company-level signals stay ungated in v1 (explore gating is an explicit non-goal; revisit with data).
- **Slack.** `deep_slack` (default 1, ≥ 0): the run may over-admit by this many beyond `n` so ranking has a choice at the margin. The existing start-of-company gate (`counted ≥ n + 2`) is kept unchanged.

**Edge cases (each needs a test).** `n=1`; `deep_slack=0`; `company_concurrency=1`; `goal_met()`/`open_slots()` raising (log a count and **admit**: fail-open, see below); all companies fail people (nobody counted) ⇒ waiters still all get processed in priority order as slots free (**no starvation, no deadlock, recall not capped**); `close()` while admitted tasks run; cancel while waiting; cancel right after admission; duplicate `leave()`; budget/clock hit while waiting (state.budget_hit ⇒ `close()` ⇒ `False` ⇒ `not_attempted` with the existing budget/clock wording); visitor mode (`stopped`/`_CEILINGS` strings); `people=False`.
**Known, accepted behaviour change.** Companies that fit but have no named owner (`company_only`) used to be delivered as extras; they now wait behind named candidates and, once the goal is met, are recorded `not_attempted` ("Not researched further — the goal was already satisfied."). The gap-report narrative's "1 more fits the company profile…" count therefore shrinks, and `approach.draft` runs for fewer leads (a further saving). `people=False` runs are unaffected (their fitting companies *are* the counted leads). Tests MUST pin both.
**Fail-open rule.** If the gate itself raises (bug), `enter()` is bypassed with a logged count and the company proceeds ungated (old behaviour). A gate bug MUST NOT lose candidates.

**Config/Obs.** `spine_admission`, `deep_slack`. Ledger (counts only): `admission.admitted`, `admission.refused_goal`, `admission.max_waiting`, `admission.max_inflight` in the run's final `info` event and in `RunResult` totals only if already exposed (do not add public fields).

**Tests.** Unit (`test_admission_gate.py`): capacity arithmetic; priority order; FIFO tie-break; `leave`/`notify` wakeups; `close`; cancellation matrix (cancel waiting / cancel admitted-unresumed / double leave); property tests with `random.Random(seed)` over 1 000 random sequences of `enter/leave/notify/close/cancel` asserting: `inflight ≤ n + deep_slack − counted` at every admission, no slot leak (`inflight == 0` and `waiting == 0` at quiescence), each `enter` resolves exactly once. Integration (`test_spine_admission.py`): offline run n=3 ⇒ `signals.research` calls ≤ 4 and delivered domains == baseline domains; n=1; people off; flag OFF ⇒ equivalence (§6.4). Stress: §6.5 scenarios S1–S4.
**Acceptance.** §1.4 targets for deep-stage count and identical delivered set; no regression in the existing suite; stress S1–S4 green 20 × in a row (flake gate §6.6).
**Rollback.** `PHIUTO_SPINE_ADMISSION=0`.

### D3 — Candidate prior and queue order (F3)

**Problem.** `_process_wave` sorts by `_ORIGIN_PRIORITY` only; with early stop the order decides who is `not_attempted`.
**Design.**
- `Company` gains a **pydantic `PrivateAttr`** `_prior: float = 0.5` (not serialised; no schema/API change; survives `model_copy`).
- `seed.seed_wave`: after `consensus(batches)` (already implemented), set `company._prior = 0.5 + 0.5 * score/(len(batches)/(RRF_K+1))` clipped to [0,1] (normalised so "first in every angle" = 1.0). Register-confirmed companies: 0.9 (a registry row is a real, registered company). Mined list-page members: 0.5. Target-list (`seller_list`): 1.0.
- `priors.queue_key(company) -> tuple` = `(_ORIGIN_PRIORITY[origin], -prior)`; `_process_wave` sorts with it (stable). The home-page screen (`qualify.screen_fit`) is **not** used here (pages are not yet fetched); it stays in the probe.
**Edge cases.** Missing `_prior` (old pickles/tests) ⇒ default 0.5; NaN/inf ⇒ treated as 0.5; 5 000-candidate queue sorts in < 50 ms.
**Tests.** Unit: ordering by origin then prior; stability; NaN. Property: `sorted` result is a permutation (conservation). Integration: a wave where the high-prior candidate would otherwise be last is assessed first (use `company_concurrency=1` to make order observable).
**Acceptance.** Ordering tests green; no change to *which* candidates exist; flag OFF ⇒ origin-only order. **Rollback** `PHIUTO_CANDIDATE_PRIOR=0`.

### D4 — Adaptive supply (F4)

**Problem.** `need` uses a constant multiplier regardless of measured yield.
**Design.** `yields.YieldEstimator(prior_rate=0.25, prior_weight=8)`: `observe(counted: bool)`; `rate = (counted_n + prior_rate*prior_weight)/(seen + prior_weight)`; `multiplier(lo=2, hi=8) = clamp(ceil(1/rate), lo, hi)`. `_FindState` owns one; `_process_company` calls `observe` once per company that reached `assess` and finished (counted = produced a counted lead). `engine` computes `need = max(0, ceil((n − counted) × multiplier) − len(queue))`; with the flag off or `seen == 0` the multiplier is `Settings.candidate_multiplier` (so the prior 0.25 ⇔ 4 is consistent by construction). The bound `need ≤ (n − counted) × hi` follows from the clamp; no extra cap is needed.
**Edge cases.** `rate=0` early (all rejected): multiplier saturates at `hi=8`, never divides by zero; `counted ≥ n` ⇒ `need=0`; yield surges; observed in people-off mode (counted = fitting company delivered).
**Tests.** Unit: prior-dominated at `seen=0`; convergence; clamps; monotonic (higher yield ⇒ not-larger multiplier). Property: for any observation sequence `lo ≤ multiplier ≤ hi`. Integration: low-yield fixture ⇒ wave 2 requests more than baseline; high-yield ⇒ fewer; **total spend stays ≤ budget**.
**Acceptance.** Unit/property green; with prior-equal yield the run is identical to baseline (equivalence at multiplier 4). **Rollback** `PHIUTO_ADAPTIVE_SUPPLY=0`.

### D5 — Rejection-aware re-planning (F5)

**Problem.** Wave 2/3 never learn from why wave 1 failed.
**Design.** `replan.rejection_digest(rejected: Sequence[Rejected], goal: GoalSpec, *, min_count=3, min_share=0.25, limit=3) -> list[str]` — **pure, deterministic, no names/domains/URLs in output**. It buckets *this wave's* new rejections into fixed categories and emits a fixed sentence per qualifying bucket (constants in the module):
| Bucket (derived from `reason_code`/`stage`/leading criterion text) | Sentence |
|---|---|
| `unresolvable_entity` at `seed`/`website` with directory/aggregator wording | "Return companies' own websites — not directories, marketplaces, listing pages or media." |
| `failed_hard_criterion` whose reason starts with the `C-geo` criterion text | "Stay inside the target geography; several candidates were outside it." |
| …starts with a `C-d*` text | "Avoid the kinds of company named in the not-for criteria." |
| …starts with `C-sector`/`C-q*` text | "Match the target sector and attributes more closely." |
| `duplicate` / `excluded_by_seller` ≥ threshold | "Skip companies already found or already the seller's customers/competitors." |
`seed._brief(goal, model, avoid=())` appends `"AVOID (what the last wave got wrong): …"` when `avoid` is non-empty; `seed_wave(..., avoid=)` and `Discovery.wave(..., avoid=)` thread it; the engine computes it between waves from rejections added since the wave began. Output ≤ 3 lines × ≤ 160 chars. **Output is constants only** — no page text, so no prompt-injection surface; still pass through nothing user-supplied.
**Edge cases.** Zero rejections; one bucket dominating; criterion texts that are prefixes of each other (longest-match wins); visitor mode (text goes to the model, not to the user); rejected list of 10 000.
**Tests.** Unit per bucket and threshold; determinism; no-name guarantee (feed names containing "Karin Lindqvist" and assert absence); prefix ambiguity. Integration: a fixture wave of directory rejects ⇒ wave-2 brief contains the directory sentence (spy on `seed_wave`).
**Acceptance.** As above; flag OFF ⇒ brief byte-identical. **Rollback** `PHIUTO_REJECTION_REPLAN=0`.

### D6 — Overlap independent stages (F6)

**Problem.** People finding and owner-independent signals run back to back.
**Design.** After D0a, in `_process_company`: `people, partial = await asyncio.gather(find_people_branch(), find_company_signals(...))`. Use a small helper `concurrency.gather_cancelling(*aws)` (stdlib only): on the first exception it cancels and **awaits** the siblings, then re-raises the **original** exception object. Do **not** use `asyncio.TaskGroup` — it wraps failures in `ExceptionGroup`, which would break the per-company handler that classifies `BudgetExceeded/OutOfTime/LLMUnavailable` by type. Unit-test the helper on its own (first-exception wins, siblings cancelled and awaited, results ordered, cancellation propagates). Context variables (`lane`, `cost_scope`, `person_scope`) are copied per task: **verify** with a test that each branch's fetches/searches carry the right lane and cost scope. `explore_for_person` stays sequential after `find_people` (it depends on it) and still runs inside `person_scope_on()`.
**Edge cases.** One branch raises `BudgetExceeded` while the other holds budget reservations (the meter's `held` MUST be released — assert `meter.held_eur == 0` after); cancel of the company cap (`asyncio.timeout`) mid-gather; `people` off (single branch); visitor mode; ledger event order may differ ⇒ tests must not depend on interleaving.
**Tests.** Unit with fakes (delay A < B and B < A ⇒ same result); exception matrix (each branch raising each of `BudgetExceeded`, `OutOfTime`, `LLMUnavailable(fatal)`, `Exception`, cancel); lane/cost-scope assertions; provenance suites untouched and green. Timing test (fake clock/`asyncio.sleep` stubs): wall time ≈ max(a, b), not a+b.
**Acceptance.** Result equality with flag off on all fixtures (same leads, evidence, signals); wall-time gain on the delayed-fixture benchmark ≥ 30 %. **Rollback** `PHIUTO_OVERLAP_STAGES=0`.

### D7 — Second look on `undecidable` hard criteria (F7)

**Problem.** Only home + one about page are read; a criterion visible on a product page returns `undecidable`.
**Design (needs D0b).** After the first gated verdicts, if ≥ 1 *hard* criterion is `undecidable` and the site map has an unread page of kind `product` (else `solutions`/`customers`) — fetch **one** page through the gateway (same lane, same robots/egress rules), call `_ask_model` **only for the undecidable criteria** with that page (+ the original hints), run the same `_gate_verdicts` (verbatim grounding on the new page), and replace a verdict only if the new one is `pass`/`fail` **with grounded evidence**. At most 1 extra fetch and 1 extra fast-model call per company; skipped when the budget/clock is near (`ctx.llm.meter.exhausted`, `_time_left` < 30 s). Counted under seam `company.assess` (same cost line) so the ledger needs no new seam.
**Edge cases.** No unread product page; the page fails/blocked/too large; model returns a verdict for a criterion not asked (ignore); new page contradicts an earlier grounded verdict (keep the earlier — the second look only fills `undecidable`); injection text on the page (goes through `ctx.untrusted`); a `fail` found on the second look ⇒ `Rejected(failed_hard_criterion)` with its evidence.
**Tests.** Unit on selection (`_pick_second_page`); verdict-merge table; integration with a fixture whose criterion is only on `/products` (add fixture pages under `tests/fixtures/web/…`); budget-near skip; fixture with injection on the product page ⇒ withheld and counted. Economics: extra calls ≤ 1 per company.
**Acceptance.** Undecidable→decided on the new fixture; no extra fetch when nothing is undecidable; cost per undecided company ≤ 1 fetch + 1 call. **Rollback** `PHIUTO_SECOND_LOOK=0`.

### D8 — Assessment cache (F8)  — **default OFF until ❓Q2 is answered**

**Problem.** Same page text + same criteria is paid again on every run.
**Design.** New table in `store.py` `_SCHEMA`: `assessments(key TEXT PRIMARY KEY, domain TEXT NOT NULL, created_at TEXT NOT NULL, json TEXT NOT NULL)` with an index on `domain`. `key = sha256(CACHE_VERSION ‖ criteria (id, kind, text, test_hint) ‖ hints ‖ normalised page texts, in order)`. Value = the model's **raw** `CompanyAssessmentOut` JSON (company facts only — verified: the schema holds no person fields). Grounding/gating (`_gate_verdicts`) **re-runs deterministically on every hit** against the current pages, so a hit can never smuggle ungrounded claims. `Store.get_assessment(key, max_age_days)` / `put_assessment(key, json)`; TTL = the pages' own retention: a row is deleted by `sweep()` at `payload_days` (never longer than the page it was derived from). A page that names a person can yield a description that does too, so the table is treated exactly like cached page payloads: `erase_person_report` MUST also delete `assessments` rows for the erased person's `company_domain` (new `_purge_assessments`, called next to `_purge_payloads`), the stored JSON passes `redact.without_personnummer`, and tests MUST cover: erase ⇒ rows for that domain gone; sweep ⇒ expired rows gone; a person string in `description` is gone after erasure. Per-tenant isolation: the store is already per workspace (verify with `test_store_hosted`; the new method MUST be added to the "all public methods exercised under the lock" list in that test, as `estimate_calibration` was).
**Edge cases.** Criteria edited ⇒ new key; page changed by a single byte ⇒ miss; corrupted JSON row ⇒ treated as miss and deleted; concurrent writers (same key) ⇒ `INSERT OR IGNORE`; DB locked ⇒ miss, never an error; `CACHE_VERSION` bump invalidates all; cache hit still emits the normal `company.assess` events (marked `cached=true` in the data) and books **no** model cost.
**Tests.** Unit: key stability/sensitivity; TTL; corruption; no-person-data; store-lock test. Integration: run the same fixture twice ⇒ second run's `company.assess` calls == 0 and delivered result identical; criteria change ⇒ calls resume.
**Acceptance.** 2nd identical run: `company.assess` cost 0; results identical; privacy test green; flag OFF ⇒ table never read/written. **Rollback** flag off; `DROP`-free (table is inert).

### D9 — Prompt-cache hygiene (F9)

**Problem.** Static prefix is first, but nothing routes or measures caching.
**Design.** In `llm._request` (single choke point, ~line 830) pass `prompt_cache_key=f"phiuto:{seam}:{PROMPT_VERSION}"` (SDK 2.54 `Responses.create` accepts it — ✅ verified). It MUST go through the existing "unsupported parameter ⇒ drop and remember" mechanism (like `_no_reasoning`/`include` features) so a provider/model that rejects it degrades silently. The key holds **no tenant, run, company or person data**. Add a module constant `llm.PROMPT_VERSION` (bump on prompt edits; no new module). Enforce prefix stability: every seam prompt builder keeps *static text first, variable text last* — add a test per high-volume seam (`company.assess`, `seed.search`, `signals.research`) asserting two different inputs share a byte-identical prefix up to the first variable marker. Report `cached_tokens / input_tokens` per seam in the existing cost summary (counts only).
**Edge cases.** Param rejected (400) ⇒ dropped once, run continues; offline fakes ignore it; key length limits (≤ 64 chars).
**Tests.** Unit with a fake client that rejects the param ⇒ dropped once and remembered; prefix tests; no-PII-in-key test. **Acceptance.** Flag OFF ⇒ request kwargs byte-identical; ON ⇒ key present, run unaffected. **Rollback** `PHIUTO_PROMPT_CACHE_KEY=0`.

### D10 — Source yield feedback (F10)

**Problem.** Paid angles are spent in template order; yield is reported, never used.
**Design.** `yields.SourceBandit(rng: random.Random, floor=0.2)` over arms = `origin` (`search|lookalike|signal_first|directory|register|seller_list`) with posterior mean of `counted/assessed` per arm (Beta(1,1) prior) divided by mean €/company (guard ε). `rank(angles_with_origin) -> list[str]` orders the paid angles for the next wave: with probability `floor` (seeded) one random lower-ranked arm is promoted (exploration); otherwise best ratio first. Wave 1 uses template order (no data). Origin of an angle is already derived in `seed_wave` (`"resemble"/"similar to"` ⇒ lookalike, `"hiring"/"recently happened"` ⇒ signal_first, else search) — **extract that mapping into `seed.angle_origin(angle)`** (D0-style refactor inside this item) so ranking and acceptance share it. `Discovery.wave` applies `rank` to `angles` before `use = angles[:ceil(deficit/_PER_PAID_ANGLE)]`.
**Edge cases.** No history ⇒ identity; one arm; all zero yield; ties ⇒ template order; `floor=0` ⇒ pure exploit (still deterministic); angles list empty.
**Tests.** Unit: seeded determinism; exploitation picks the better arm; exploration frequency ≈ floor over 10 000 draws (±3 σ); ties stable; empty. Integration: wave-2 paid angle order follows wave-1 yields on a fixture.
**Acceptance.** Deterministic given `run_id`; no change at wave 1; flag OFF ⇒ template order. **Rollback** `PHIUTO_SOURCE_BANDIT=0`.

---

## 5. Data-flow summary (after all items)

```
Discovery.wave(angles ranked by D10, brief + AVOID from D5, need from D4)
  → candidates (+ private prior from D3) → queue sorted by (origin, −prior)
    → per company [concurrency 6, 180 s]:
        assess (D8 cache → D7 second look) ─┐
        people ∥ company-level signals (D6) ┘
        ── DeepGate.enter(priority D2)  ← capacity = n + slack − counted − inflight (D1)
        finish_signals (+ LinkedIn) → score → route → Lead / Rejected
        ledger counters, yield observe (D4/D10), gate.notify()
```

---

## 6. Test strategy (applies to every item)

### 6.1 Layers
1. **Unit** — pure modules, no asyncio loop where avoidable; deterministic; < 50 ms each.
2. **Property/fuzz** — `random.Random(seed)` with seeds printed on failure (`pytest` param `seed` ∈ `range(50)`); invariants listed per item.
3. **Integration (offline)** — `run_engine` fixture + fixture web; no network, no key.
4. **Stress/chaos** — §6.5, marked `@pytest.mark.stress` (registered in `conftest.py`; run by default but each ≤ 20 s; a `-m "not stress"` fast path exists).
5. **Equivalence** — §6.4.

### 6.2 Global invariants (checked by a shared helper `assert_run_invariants(result, state)` in `tests/stress_harness.py`)
- **I1 conservation** (AD-4): every candidate accounted exactly once.
- **I2 budget**: `total_cost_eur ≤ budget_eur` (+ the meter's documented hold semantics) in every scenario.
- **I3 no leak**: `meter.held_eur == 0`, gate `inflight == waiting == 0`, no pending asyncio task at run end.
- **I4 goal**: if `termination == "goal_satisfied"` then `counted ≥ n`; delivered ≤ `n + deep_slack + (already-in-flight at the start-gate)`; never `> n + company_concurrency`.
- **I5 privacy**: scan ledger events, logs (`caplog`) and the DB for a list of canary person/company strings (the existing tests already use `KARIN`-style canaries); none present.
- **I6 determinism**: same seed + same fixtures + `company_concurrency=1` ⇒ identical delivered ids and order.
- **I7 monotonic streaming**: `lead` events are emitted only for leads present in the final result.

### 6.3 Economics test (`tests/test_spine_economics.py`)
Runs the offline engine (n = 3, flags ON) and asserts: `signals.research` calls ≤ n + `deep_slack`; delivered **company domains** == the recorded baseline domains (ids embed the run id and differ per run); total est. € ≤ 0.24; `company.assess` calls ≤ assessed candidates + second-look budget. A second parametrisation with all flags OFF asserts the **baseline numbers exactly** (this is the regression anchor; it MUST be recorded from the unmodified tree *first*).

### 6.4 Equivalence (flag OFF ≡ baseline)
For each flag, run the golden-style fixture with that flag OFF and all others at their default; assert `RunResult` equals the baseline snapshot after normalising ids/timestamps/costs-by-seam order. One parametrised test file `test_flags_equivalence.py`.

### 6.5 Stress & chaos scenarios (`tests/test_spine_stress.py`; harness in `tests/stress_harness.py`)
Harness (stdlib only): `Choreographer` (stubbed awaits park on `asyncio.Event`s that the test releases in a chosen order — deterministic interleavings **without sleeping**; no real sleep > 10 ms anywhere), `ScriptedWeb` (fixture pages + injectable failure per domain), `ScriptedLLM` (deterministic outputs per seam, injectable `BudgetExceeded`/`OutOfTime`/`LLMUnavailable`/429/timeouts), `Fuzzer(seed)`. Wall-clock limits (S6) use `asyncio.timeout` with tiny real values.
| ID | Scenario | Asserts |
|---|---|---|
| S1 | 200 candidates, `company_concurrency ∈ {1,2,6,16,32}`, n ∈ {1,3,10} | I1–I4, deep-stage count ≤ n + slack + epsilon, completion order controlled by the `Choreographer` (no timing assertions) |
| S2 | Waiter storm: 1 000 simulated companies calling `enter` with random priorities and random `leave`/cancel | gate invariants, O(log n) (time for 1 000 ≤ 10× time for 100), no leak |
| S3 | Fault injection: 20 % of fetches time out, 10 % of LLM calls 429, one `BudgetExceeded` mid-wave, one `LLMUnavailable(fatal)` | I1–I3, correct termination reason, fatal propagates, no deadlock |
| S4 | Cancel the whole run at random points (50 seeds) | no leaked tasks/slots/held budget, `status` consistent |
| S5 | Adversarial inputs: duplicate domains, twins on two domains, 10 000 rejected rows in the digest, 5 000-candidate queue | I1, bounded memory (`tracemalloc` delta < 50 MB), sort/digest < 100 ms |
| S6 | Clock hit while 30 companies wait at the gate; visitor mode | all waiters released, visitor wording, I1–I3 |
| S7 | Yield extremes (0 % and 100 %) for D4/D10 | multiplier bounds, need cap, deterministic order |
| S8 | Cache: concurrent identical runs write the same key; corrupted row; locked DB | no error, no duplicate cost, results identical |

### 6.6 Flake & performance gates
Each stress test MUST pass **20 consecutive runs** with different seeds before the item is called done (script: a `for seed in range(20)` loop in the test, not a shell loop). No `sleep`-based timing: use the `Choreographer`. Performance budgets are asserted as ratios (never absolute ms on shared CI).

### 6.7 Manual local verification (human, ≤ 15 min, listed per item in §9.4)

---

## 7. Sequencing, dependencies and change-set plan

```
D0a ─┬─ D1/D2 (gate+priority) ── D6 (overlap)
D0b ─┴─ D7 ── D8
D0c ─┬─ D4
     └─ D10 (needs angle_origin)
D3 (independent) · D5 (independent) · D9 (independent)
```
Recommended merge order (each = 1 reviewable change set, ≤ ~400 changed lines excluding tests): **D0c → D0a → D1/D2 → D3 → D4 → D5 → D6 → D0b → D7 → D8 → D9 → D10**. D1/D2 first among behavioural items (largest, measured win). After each: run the whole suite, append §11.

Per-change-set checklist (paste into the hand-off note): flag name · files touched · tests added (names) · baseline vs after suite counts · economics numbers · invariants run · manual steps · rollback.

---

## 8. Observability (counts only — I4)
Add to the run's final `info` ledger event (same pattern as `_emit_coverage`): `admission.{admitted,refused_goal,max_waiting,max_inflight}`, `supply.{multiplier_final,seen}`, `replan.{buckets}`, `second_look.{used,decided}`, `assess_cache.{hit,miss}`, `prompt_cache.{cached_share_pct}`, `bandit.{explored}`. No new public API fields; operator-only visibility via the existing ledger. Visitor stream: unchanged wording, no new event kinds.

---

## 9. Verification procedures

### 9.1 Before the first edit
Record the baseline: full-suite result list (names of failing tests) and the economics numbers (9.2). Save them in the PR description (not in the repo).
### 9.2 Reproduce the baseline run
```bash
cd backend && D=$(mktemp -d) && PHIUTO_OFFLINE=1 PHIUTO_DATA_DIR=$D uv run python -m phiuto run nordlys.example --leads 3
# cost lines + funnel:
python3 - "$D" <<'EOF'
import sys,sqlite3,json
d=json.loads(sqlite3.connect(sys.argv[1]+'/phiuto.sqlite3').execute("select result_json from runs").fetchone()[0])
for l in d['costs']: print(l['seam'],l['calls'],l['searches'],l['est_eur'])
print(d['total_cost_eur'], d['fetches'])
EOF
```
### 9.3 Known pre-existing failures (ignore; do not "fix")
`test_security_browser*`, `test_security_egress*`, `test_security_websocket*`, `test_scraping_live*` (browser sandbox); `test_deploy::test_register_sync_child_can_load_a_hosted_configuration`; `test_sweden::test_the_sync_still_names_itself_where_a_hosted_configuration_cannot_be_read`; `test_extras_seam::…[visitor]`. Ruff: pre-existing `E741`, unused imports, `qualify.py` undefined `Any`.
### 9.4 Manual checks for the human (after all items)
1. Run §9.2 with n=3: `signals.research` calls ≤ 4; the top-3 leads match the pre-change run; rejected set shows "Not researched further — the goal was already satisfied." for the waiting ones.
2. Run n=1 and `--people off` (public-scout config): same shape, no errors.
3. Re-run the same site twice with `PHIUTO_ASSESS_CACHE=1`: second run's `company.assess` cost is 0.
4. Set each `PHIUTO_*` flag to 0 in turn: output equals the baseline run.
5. Watch a run's event stream: leads still appear one by one, not in a burst at the end.

---

## 10. Decisions needed from the human (defaults chosen so work is not blocked)
| # | Question | Default used in this spec | Affects |
|---|---|---|---|
| Q1 | Streaming/UX: may leads appear later? | **Not needed** — AD-1 keeps one-by-one streaming | D1/D2 |
| Q2 | May assessment verdicts' raw model output (company facts, no people) be cached across runs of the same hosted workspace? | **OFF by default**; implement behind `assess_cache` | D8 |
| Q3 | Should operator/local mode keep over-delivery (n + 2 leads) or deliver ≈ n? | `deep_slack=1`; set `PHIUTO_DEEP_SLACK=2` to restore | D1 |
| Q4 | Is gating `explore_for_person` (9 % of spend) in scope? | **No** (non-goal for v1) | D1 |
Implementers: do not change a default without an answer here.

## 10b. Risk register
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Gate deadlock/starvation | Low | High (run hangs) | AD-1 exact rule; cancellation matrix; property tests over 1 000 sequences; fail-open bypass; 180 s company cap still applies |
| Lost candidate (conservation broken) | Medium | High | invariant I1 in every integration/stress test |
| Overlap (D6) loses lane/cost-scope attribution | Medium | Medium (ledger wrong) | explicit contextvar tests; provenance suites stay green |
| Cache (D8) stores personal data | Low | High | default OFF; erasure + sweep + redact tests; Q2 sign-off |
| Heuristic mis-ranks candidates (D3/D10) | Medium | Low–Medium (cost only) | fail-open; flags; order-only (never filters) |
| Behaviour change in `company_only` extras | Certain | Low | documented in D1; tests pin it; `deep_slack` / flag to restore |
| Flaky concurrency tests | Medium | Medium | Choreographer, no sleeps, 20-seed gate |

## 13. Implementation record (v3) — what was built, and where it differs from the text above
> **Update 2026-12-25:** `admission.RankedGate` is now the only gate class. It admits by the candidates' rank alone: the `DeepGate`, `hold_below` and `expecting` named here are gone.

All ten items and the D0 refactors are implemented, flag-guarded, tested and measured. **Differences from the spec text, each deliberate:**
1. **`DeepGate.enter` returns a `Ticket` (or `None`)**, not a bool; `ticket.release()` is idempotent. `goal_met` also covers the budget, the clock and a refused key (`state.budget_hit / time_hit / fatal`, `ctx.out_of_time`).
2. **Weak candidates wait for stronger ones to arrive** (`hold_below=priors.STRONG`, `expecting=len(queue)`). Without this the first four to finish the cheap phase won the slots and a later, better lead (a named owner *with* a published route) was refused — measured: one of the best three leads was lost. A company that waits at the gate **gives its concurrency slot back** (`_Held.park/resume`), so unstarted companies can arrive; otherwise the hold-back would deadlock.
3. **The slot is released only after the lead is counted** (after `state.leads.append` and `gate.notify()`), found by the measurement: releasing earlier let one extra company in (people-off mode counts delivered leads).
4. **A waiting company's cap is paused, not credited afterwards** (`_Held.stretch`/`restore`, never past the run's deadline), and an **admitted company does not queue for a concurrency slot again** (found in review: the FIFO semaphore put it behind every unstarted company while it held a gate slot). The gate bounds that stage (goal + slack), so it needs no second limit; total concurrency is at most `company_concurrency + goal + slack`.
5. **`_process_company` keeps its signature**; the per-company holder travels in a `ContextVar` (`_CURRENT_HELD`), because tests wrap that method.
6. **D6 uses `concurrency.Background`**, not `gather_cancelling`: start now, `result()` later (the failure comes out as itself), `cancel()` in `held.drain()` if never consumed. In a people-running run the early-started company signals are started **under the person scope** (Ruling 33: the owner is not known yet; safe side = rows keep addresses only).
7. **D8** `assess_cache` default OFF (Q2); `assessments(key, domain, created_at, json)`; erasure deletes by domain and by name; the sweep deletes at the pages' age; `PHIUTO_ASSESS_CACHE_DAYS` (default 7).
8. **D10** arms are the origins; the reward is yield only (`(counted+1)/(assessed+2)`), not yield ÷ cost — all paid angles cost the same kind of call. Exploration floor 0.2, seeded from `run_id`/wave.
9. **D7** reads one page of kind `product`, else `customers`; counted under the `company.assess` line.
10. **Tests that need every candidate researched** carry `@pytest.mark.full_spine` (gate, prior and overlap off via `tests/conftest.py`); the gate has its own tests.

**Measured (offline, n=3, 5 runs, identical each time):** `signals.research` 7 → **4**, `approach.draft` 6 → 4, cost **0.3215 → 0.2479 (−22.9 %)**, delivered top three unchanged (hallsta, värmland, östgöta); all flags off ⇒ the old numbers exactly. **Tests added:** `test_admission_gate`, `test_spine_state`, `test_spine_admission`, `test_yields`, `test_replan`, `test_concurrency`, `test_second_look`, `test_assess_cache`, `test_prompt_cache_key`, `test_flags_equivalence`, `test_spine_stress` (S1–S8, ≈290 seeded scenarios, repeated green) + `tests/stress_harness.py`. **Known pre-existing flake:** `test_extras::…ordinary_fixtures…` compares wall-clock seconds in rows and fails about one run in three, with or without these changes.

## 11. Iteration log
- 2026-10-04 v1 — audit, offline baseline run, research, backlog D1–D10.
- 2026-10-04 v4 — adversarial review (3 independent reviewers + own): fixed cap/semaphore starvation at the gate, notify after the count moves, refusals no longer count as misses; erasure of accented names and domain filing of cached assessments; expired rows replaced; second look cannot lose a decided company; calibration hardened; logo evidence limited to customer pages and screened as a whole; Jev triage inputs screened.
- 2026-10-04 v3 — implemented D0–D10 (§13); measured −22.9 % cost, 7→4 deep-stage calls, same top-3 leads.
- 2026-10-04 v2 — rewritten as an implementation spec: ADRs, module layout, flags, per-item specs with edge cases, global invariants, test matrix incl. stress/chaos, sequencing, Definition of Done, rollback. D1+D2 unified into one priority gate (AD-1). Nothing implemented.

## 12. References (research)
Cheapest-first cascades / stop-on-hit: [Unify GTM](https://www.unifygtm.com/explore/waterfall-enrichment-b2b-contact-data), [DEV Community](https://dev.to/nikita_st/whats-the-best-way-to-enrich-lead-data-in-2026-a-technical-look-at-waterfall-enrichment-30m4) · Successive halving / early stopping: [Hyperband](https://medium.com/@heyamit10/hyperband-hyperparameter-optimization-d7bd66faa8e8), [ASHA](https://parameter-sherpa.readthedocs.io/en/latest/algorithms/keras_mnist_mlp_successive_halving.html) · Budgeted bandits: [Thompson Sampling for Budgeted MAB](https://arxiv.org/abs/1505.00146) · Prompt caching / batch: [OpenAI prompt caching](https://dev.to/rikuq/openai-prompt-caching-explained-automatic-free-to-enable-90-off-cached-input-tokens-7bn), [cost guide](https://www.cloudzero.com/blog/openai-cost-optimization/).
