# ADR-0024 — A mark is kept with the facts it was about, and a workspace remembers its companies

**Status:** Accepted (2026-12-25) — built and tested offline. The retention of 730 days is a proposal the owner is asked to confirm.
**Decided:** 2026-12-25
**Review trigger:** a row that has to name a person; memory or marks leaving their workspace; or a company that has to be told apart by something other than its domain (two firms on one domain, one firm on several).

> **Update 2026-12-25:** which company is an erased person is narrower. A name is looked for in whole words of a company's
> name, never in the start of a longer one, and an erased name of one word ("Berg") makes a company that person only when
> it is all of the company's name but its legal form ("Berg AB", not "Berg Industri AB").

> **Update 2026-12-26:** the two writers named below now also recognise an erased person in a domain that drops accents or runs any number of words together, whatever the company's name says.

> **Update 2026-12-25:** the limit under "Retention and personal data" is narrower, and an erasure now holds for what is written after it.
> An erasure also recognises a domain that writes the whole name run together, without its accents or surname first ("ylvaqvarnstrom.example" for Ylva Qvarnström), so a company restored before the erasure loses its name-domain from the mark history too. Letters inside a longer word still do not count ("karinlindqvistbygg.example"): the same rule would take "boekonomi.example" for a Bo Ek. A company restored beforehand on such a domain keeps it in its history.
> For a company that is an erased person, a run that was already going writes no memory row, and a mark made later is kept without its domain and facts and writes none either. The erasure index holds only hashes, so those two writers ask it about each name the company could be spelling. They therefore act only for a company on the domain the erasure named, and miss one whose domain drops accents or runs three or more words together when neither its name nor a person on the lead spells the name.

> **Update 2026-12-25:** a workspace written before `company_memory` existed no longer starts with an empty memory.
> When such a file is first opened, the table is filled once (`memory.fill_from_history`): a `delivered` row for each company among the leads of its finished runs that still have a result, then what its marks in `outcomes` say (they carry no reason, so `bad_fit` gives `dismissed`). The rules of any other write hold: an erased person's company is not added and a row already there stays. Nothing is written while `PHIUTO_MEMORY=0` (it waits for the first opening with it on) or in public mode, and a file opened read-only is left alone.
> A run whose result was already swept, and a mark on one of its leads, name no company and are not recovered. Taking such an old mark back restores the company, as for a later mark.

> **Update 2026-12-25:** Taking a mark back no longer resets the company to `delivered` while another mark on it still
> stands: it takes what the newest standing one says. What is marked or taken back while `PHIUTO_MEMORY=0` is read into
> the memory when the workspace is next opened with it on (off still writes nothing to it; a snooze made after such a
> mark stays). A company is keyed in exactly the spelling discovery uses, so a domain with "ß" is recognised.

> **Update 2026-12-26:** the memory stays one for the workspace, also where it scouts for several websites, unlike the
> rules (ADR-0031) and the source yields (ADR-0029): those say what fits a website's offer, this says whom the same
> people have already been given or have contacted. The Known companies tab says so. Whoever wants a company again for
> another website restores it there or runs with `include_seen`; clients whose searches must not touch each other belong
> in workspaces of their own.

## Context

A seller's mark on a lead was one row in `outcomes`, replaced by the next one, with nothing about the lead. The run's result, which said what the mark was about, is swept after 180 days, and a mark could name a lead that was in no run. Nothing carried from one run to the next either: the same search delivered, and billed for, the same companies again.

## Decision

1. **Marks are history.** `mark_events` is appended to: a mark, a later mark and taking one back are each a row, and the newest row of a lead is its current mark. A mark needs a lead of the run, or an earlier mark on it (a deal won after the result was swept). `bad_fit` may carry one reason from a closed set (`outcomes.REASONS`). There is no free text. A public scout is the exception to the history: it keeps the newest row of each lead only, since nothing there reads further back and a visitor's presses must not grow its database.
2. **Each row carries company-level facts** taken when the mark was made: the three confidence dials and the formula's version, origin, playbook segment id, sector, head-count class, country and the ids of the criteria that failed. No name, title or address of a person, no organisation number, and no sentence a page or a model wrote. The sector is the one value that may come from a model's reading; it is kept only as a short label that names nobody. The formula's version and the engine's manifest hash are those of the server that took the mark, which may be newer than the run.
3. **`outcomes` stays, written in the same transaction.** Calibration joins it to stored results, the run view and the export read it, and marks made before the history exist only there. Serving those reads from the history would have meant changing each reader and migrating old rows.
4. **Companies are remembered** in `company_memory`, one row per registrable domain: `delivered`, `customer`, `dismissed` or `snoozed`. It is written from a run's final leads and by marks. What a mark means is one table in code (`memory.MARK_STATE`): `won`, or `bad_fit` because already a customer, gives `customer`; `bad_fit` or `skip` gives `dismissed`; anything else leaves the company `delivered`. The newest statement wins, a delivery never overrides what the seller said, and a snooze that has run out ends.
5. **A remembered company is skipped before anything is paid to assess it.** The run's set of taken-up domains answers for the memory too (`memory.KnownDomains`), so search, registers, list pages and the seller's target list all pass through one check, and a skipped company does not count towards what discovery still has to find. It is listed in the rejected set as `already_delivered` or `already_known` with why, and counted in the gap report. It is not counted in what re-planning and discovery learn from, because it says nothing about the criteria or the search. The run option `include_seen` searches them again.
6. **One workspace, never a visitor.** A public scout neither reads nor writes the memory, and no route of it is under `/api/public/`. `PHIUTO_MEMORY=0` switches the memory off; marks are still recorded.

## Retention and personal data

Both tables are kept **730 days** (`days` in the registry, ADR-0030), and both are in the owner's download. A result is kept 180 days because it names people. These rows name companies, and they are only useful if they outlast it: a sales cycle can be longer than half a year, and "do not show me this again" should not lapse with the result. Two years bounds it. In local mode these rows go only when asked (`python -m phiuto admin sweep`); what a local server clears by itself is cached pages.

A company can be a person (a sole trader). An erasure takes the name out of remembered company names and stored facts. A company on the erased person's own domain, named after them, is forgotten whole, and its history loses the domain and the facts. **Limit:** this is recognised from the stored company name, or from a domain that spells the name as separate words. A domain that runs the words together, or drops accents, under a company name that does not hold the person's name, is not recognised. As before, the erasure index still keeps the person from being collected again.

## Limits

* The domain is the company. A firm found again under another domain, or through a redirect to a remembered one, is assessed again; firms that share a domain are skipped together.
* Only delivery remembers. What a cancelled, failed or interrupted run had found can be delivered by the next one.
* Restoring a company removes its memory row; its mark history stays.
* The command-line `run` has no option for `include_seen`; `PHIUTO_MEMORY=0` does the same for a whole process.

## Not built

Rules proposed from marks, priors, lookalike seeding from won customers, standing scouts and memory of yield or cost. The engine's page lists and restores companies; snoozing one is in the API only.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/marks.py`](../../backend/phiuto/marks.py) | The history, the facts and the `outcomes` row beside them |
| [`../../backend/phiuto/memory.py`](../../backend/phiuto/memory.py) | The states, the mark mapping, the skip and the delivery write |
| [`../../backend/phiuto/api/memory.py`](../../backend/phiuto/api/memory.py) | Taking a mark back; listing, restoring and snoozing companies |
| [`../../backend/phiuto/tables.py`](../../backend/phiuto/tables.py) | Retention, export and erasure of both tables |
| [`0030-feature-tables-declared-once.md`](0030-feature-tables-declared-once.md) | The registry both tables are declared in |
