# ADR-0025 — Standing scouts: an approved search that runs again, under a ceiling

**Status:** Accepted (2026-12-25) — built and tested offline on the synthetic corpus. No scheduled run has been made against the real web or a real model, so what a repeat run costs in money is not measured. Local mode only.
**Decided:** 2026-12-25

> **Update 2026-12-25:** what a scheduled run takes and leaves out is narrower and firmer than the text below says. It repeats the approved run's options as they were stored: a field left empty for that run stays empty, and saved defaults changed later do not reach it. What can only narrow a search is taken as it stands at each run: the saved exclusions and every exclusion and customers list in the workspace (target lists, which widen it, stay the ones the kept run read). A search made without a playbook is repeated without one. A list entry that an erasure changes is dropped from the scout's options. "Run now" that starts nothing leaves the schedule as it was. Besides what it turned away, a scout does not take up the leads of its own runs that stopped before delivering, and runs that continued any of its runs count with them. It holds no rule's rejection (ADR-0031), and approving new versions forgets what was turned away under the old ones.

> **Update 2026-12-25 (third review):** seven rules below were wrong or missing.
> * A scout no longer stops when its *first* search finds nobody new. It asks the same first questions at every run, so after a few weeks that is the ordinary case, and the same search started by hand went on and found companies. It now goes on to the re-planned search as any run does, inside its own budget, and says "nothing new" only when that finds nobody either.
> * A run that its own budget or time limit stopped before it found anyone is recorded as that, not as "nothing new", and counts towards the pause. A run cut off by a restart counts neither way.
> * One run's budget must fit the workspace's own ceilings (`PHIUTO_DAY_EUR`, `PHIUTO_MONTH_EUR`); a scout that waits because they are used up says so.
> * A longer cadence moves the next run too. A scout scheduled while the machine's clock was wrong is brought back to within one cadence.
> * One search is kept once: a run the scout started, or a continuation of one, does not make a second scout. A continuation is offered the ceilings of the search's first run, not what was left of them.
> * The terms say so when the versions approved for the site are not the ones the kept run searched with.
> * The list links the scout's earlier runs that found someone, since each company is delivered once.

**Review trigger:** the decision on whose key pays for an unattended hosted run; a channel that could tell the seller a run found something; or a month in which the recorded spend and the provider's bill differ by more than a tenth.

## Context

A run is a thing the seller starts and watches. Using it again next week meant remembering to, filling in the form and approving it. "Autonomous" here means something narrow: the seller approves a search once — what it looks for, what one run may cost, how often, and what a month may cost — and the engine repeats it without them, hands them only companies that are new, never spends more than was approved, and stops itself when something is wrong. Nothing is ever sent to a prospect.

Company memory (ADR-0024) already lets a later run skip what was delivered or marked, the seller's approved Product Model and playbook are already kept per website, and every run already has a hard budget and a hard clock. What was missing is something that starts runs, and a ceiling over runs that nobody is watching.

## Decision

**Approval.** A standing scout is made only from a finished run, and only after its terms were shown in words and confirmed: one run's budget and minutes, the cadence (1, 7, 14 or 30 days), the month's ceiling for this scout and the ceiling for all scouts. The scout records which approved Product Model and playbook it was approved with. Where the seller had approved none for the site (a run from the command line, or one without the review pause), the versions that run searched with are saved as approved: keeping the run scouting is that approval. A later run starts from them without a new model call, whatever the site says by then.

A scout goes to **needs approval**, and spends nothing, when a ceiling is raised or the cadence shortened, or when the approved versions for its site are no longer the ones it was approved with (the seller approved new ones, or one is gone). Approving again records today's. A changed website alone does not stop it: what the seller approved has not changed, and the run says in its log that the site reads differently.

**Ceilings.** Before a run starts, its whole budget is reserved against the scout's month and against `PHIUTO_UNATTENDED_MONTH_EUR` (20 by default), in the same transaction that claims the slot. A slot that does not fit is recorded and skipped. When the run ends, the reservation is replaced by what the run's meter counted. A run that was interrupted, or a slot whose run was never recorded, keeps its whole reservation: what cannot be accounted for counts as spent. The meter is an estimate from token usage and can pass a run's budget by about the last call, so a month can pass its ceiling by that much.

**Running once.** A due slot is claimed by one conditional `UPDATE` with a lease; `watch_runs` is keyed by scout and slot, so no second tick can start it. A tick that dies leaves a lease that ends. One standing run goes at a time, through the same admission a run started by hand takes, and a busy workspace means the slot is tried at the next tick. Slots missed while nothing was ticking are not made up one by one.

**Only new companies, cheaply.** The run skips what company memory holds, and also what this scout's earlier runs assessed and turned away in the last 90 days — without that, a weekly run would pay every week to reject the same companies. It buys no market study. Where neither its first search nor the re-planned one turns up anybody to assess, no company is assessed, and what is paid for is the search. "Nothing new" is a result.

**Stopping itself.** Three runs in a row that failed, or that their own ceiling stopped before they found anyone, pause the scout with the reason. Company memory switched off pauses it, and so does a saved brief that has become a recruiting brief.

**Ticking.** `python -m phiuto watch run-due` for cron or a systemd timer, or `PHIUTO_SCHEDULER=1` for a loop inside the running server. Both are off until the seller sets one up.

**Saved defaults.** The workspace's saved profile is now merged into a run's options on the server, for the fields the request does not mention, so an unattended run uses the seller's defaults as the form does.

**Erasure.** What a scout keeps that somebody typed is its options; `watches` has an erasure hook for them, and `watch_runs` holds only ids, dates, amounts and counts. Copies are read where they are written: keeping a run scouting reads the run and saves its versions in one transaction, a tick reads the scout again after reserving its slot, and the names of companies turned away earlier are read again when a result is written. An erasure rewrites the stored versions before it rewrites the runs, so a run kept scouting between those two steps would be copied as it still was; the erasure therefore goes over the stored versions a second time after the runs.

**Local mode only.** Hosted and public mode answer the routes 404 and refuse to boot with `PHIUTO_SCHEDULER`. Hosted runs spend the operator's key, and whether a client may make it spend while they are away, and against whose ceiling, is an open decision for the owner. A public scout never has a standing scout.

## Not built

* **Hosted or public standing scouts**, for the reason above.
* **E-mail or any other notification.** Phiuto captures no address to send to and has no sending feature; the seller sees new companies the next time they open it, or in the log of the timer.
* **Changed companies.** Re-reading companies already delivered to report a new dated signal was considered and left out: it is a second pipeline with its own grounding and cost rules, and a half-tested one would report change that is not there.
* **A queue of missed slots**, parallel standing runs, and time-of-day scheduling. The timer decides when it looks.

## Alternatives considered

**An external workflow engine.** It would schedule well, and would need the key, the ceilings and the approval expressed a second time outside the code that enforces them.

**A job-queue dependency.** No new dependencies; one SQLite table with a conditional update is enough for one machine and a handful of scouts.

**Cron only, no records.** A crontab line with `run` in it repeats a search with no monthly ceiling, no approval to fall back to and no memory of failures. The command line exists for cron; the rules stay in the engine.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/watch.py`](../../backend/phiuto/watch.py) | Approval, ceilings, claim, settle, reconcile |
| [`../../backend/phiuto/tables.py`](../../backend/phiuto/tables.py) | `watches` and `watch_runs`: retention, export, erasure |
| [`../../backend/phiuto/engine.py`](../../backend/phiuto/engine.py) | What a standing run does differently, and where its spend is settled |
| [`../../backend/phiuto/api/watches.py`](../../backend/phiuto/api/watches.py) | The local routes |
| [`../../backend/tests/test_watch.py`](../../backend/tests/test_watch.py) | Each rule above |
| [`0024-marks-keep-their-facts-and-companies-are-remembered.md`](0024-marks-keep-their-facts-and-companies-are-remembered.md) | Company memory, which "new" rests on |
