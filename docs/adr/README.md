# Architecture decision records

**Started 2026-09-10.** Until this directory existed, phiuto's genuinely contested decisions
lived only as prose imperatives inside `.claude/CLAUDE.md` — *no new npm dependencies*, *there
is no test suite*, *never cite that plan*. That file was gitignored in full until ADR-0007, so those
decisions were **uncommitted, undated and uncitable**, and every alternative that was weighed
and rejected was lost. A rule with no recorded reasoning gets re-litigated by the next reader,
or — worse — quietly dropped by someone who could not tell a decision from a leftover.

Records 0001–0007 are the site-level decisions that were already in force when this log started;
nothing in them was new policy. **0008 is the exception on that same day** — until it, no Python
version and no package manager was named anywhere in the repo or in `identity/`, so it is new
policy, and it opens the backend sequence rather than closing the site one. From 0009 on, records
are written when the decision is taken.

| # | Title | Status | Date |
|---|---|---|---|
| [0001](0001-no-new-npm-dependencies.md) | No new npm dependencies; the runtime tree is frozen at `next`, `react`, `react-dom` | Accepted | 2026-09-10 (decided 2026-09-09) |
| [0002](0002-two-page-site-linkedin-only-cta.md) | Two pages, one CTA — LinkedIn — and no forms | Accepted, amended 2026-09-30 (adds `/scout`); decisions 1 and 3 superseded by 0020 | 2026-09-10 (decided 2026-09-09) |
| [0003](0003-no-test-suite-the-build-is-the-gate.md) | No test suite: the green production build is the gate, and it has been wrong three times | Accepted | 2026-09-10 (decided pre-dating this ADR) |
| [0004](0004-supply-chain-guard-in-the-repo.md) | The supply-chain guard lives in this repo, runs in three places, and hashes itself | Accepted | 2026-09-10 (decided 2026-09-09) |
| [0005](0005-claude-harness-gitignored.md) | `.claude/` is gitignored in full; the agent harness is machine-local | **Superseded by 0007** | 2026-09-10 (decided pre-dating this ADR) |
| [0006](0006-withdrawn-backend-implementation-plan.md) | The v1.0 backend implementation plan is withdrawn; `identity/12`–`14` is the authority | Accepted — records a withdrawal | 2026-09-10 (withdrawn 2026-09-09) |
| [0007](0007-claude-harness-partly-committed.md) | The `.claude/` harness is partly committed; runtime state stays machine-local | Accepted — supersedes 0005 | 2026-09-10 |
| [0008](0008-python-backend-toolchain-uv.md) | The Python backend uses `uv`; the interpreter is pinned at 3.13 and `uv.lock` is committed | Accepted | 2026-09-10 |
| [0009](0009-local-single-key-demo-backend.md) | The first backend is a local, single-key demo: SQLite, OpenAI, search in place of the register, no profile fetching | Accepted — decisions 1, 2 and 6 answered by 0011; decision 3 partly superseded by 0010 and corrected by 0012; decision 4 reversed | 2026-09-18 |
| [0010](0010-cost-ordered-discovery-ladder.md) | Candidates come from a cost-ordered ladder: open registers, then self-hosted search (SearXNG), then the client's metered search | Accepted — **materially corrected on Sweden and on tier 0 by 0012**; one founder decision open (search-engine profile) | 2026-09-21 |
| [0011](0011-hosted-bring-your-own-key-product.md) | The hosted product: one workspace per client in its own SQLite file, the client's own OpenAI key held in memory for one run and never stored, documents read locally, a grounded go-to-market playbook | Accepted — built, not yet run for a real client; E6 review still blocks the first one | 2026-09-21 |
| [0012](0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md) | Sweden first: the register is a free weekly bulk file, hiring signals come from the open job-ads API, and LinkedIn is read from search results — never fetched | Accepted — corrects 0009 and 0010 on Sweden | 2026-09-21 |
| [0013](0013-licensed-people-data-provider-as-a-lead-source.md) | A licensed people-data provider is a lead source for the person rung, below the company's own pages and above the exploration agent | Accepted in principle — built and inert by default; the treg adapter was written from its published catalog and has never made a live call; needs an `identity/01` amendment before a live run | 2026-10-04 |
| [0018](0018-jev-system-one-wire-contract-and-how-an-answer-is-read.md) | Jev (TypeSafe System One) is asked by its published contract, and a probability is read as yes, no or unsure — Jev confirms, it does not refute | Accepted — corrects the 2026-10-03 integration; thresholds not yet calibrated | 2026-10-04 |
| [0019](0019-discovery-learns-from-what-it-finds.md) | Discovery learns from what it finds: deepen what pays, drop what cannot, follow what fit | Accepted — built on fixtures, never run live | 2026-10-04 |
| [0014](0014-pixelrag-optional-wikipedia-leads.md) | PixelRAG adds Wikipedia article leads to the free search tier — operator opt-in, local demo only, never a person or news query | **Withdrawn 2026-12-25**, the adapter is removed: every result it can return is an address discovery discards | 2026-10-04 |
| [0020](0020-public-route-table-and-call-to-action-pair.md) | The public route table, and the scout as the primary call to action | Accepted for implementation — supersedes 0002 decisions 1 and 3 | 2026-10-05 |
| 0021 | *Reserved, not written:* Ask Phiuto, a scoped assistant inside the live scout (`docs/superpowers/plans/2026-10-06-phiuto-superagent-w0-decisions-and-documents.md` names this number throughout) | Reserved 2026-10-06 | — |
| [0022](0022-google-maps-is-a-check-on-one-lead-never-a-source.md) | Google Maps is a check on one lead, never a source: a place ID is the only thing kept | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record; never run live | 2026-12-25 |
| [0023](0023-open-places-index-from-overture.md) | An open places index (Overture Maps) is imported by the operator and read locally | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record; never run on real Overture data | 2026-12-25 |
| [0024](0024-marks-keep-their-facts-and-companies-are-remembered.md) | A mark is kept with the facts it was about, and a workspace remembers its companies | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record | 2026-12-25 |
| [0025](0025-standing-scouts.md) | Standing scouts: an approved search that runs again on a schedule, under a ceiling, reporting only what is new | Accepted — built and tested offline 2026-12-25; no scheduled run has been made against the real web or a real model; local mode only | 2026-12-25 |
| [0026](0026-keyed-search-providers-behind-the-search-seam.md) | Search providers with a key sit behind the search seam, off by default | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record; neither provider called live | 2026-12-25 |
| [0027](0027-polite-fetching-and-ai-use-preferences.md) | Polite fetching: revalidate before re-reading, wait when asked, and honour a site's AI-use preference | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record; never run against live sites | 2026-12-25 |
| [0028](0028-evaluation-ratchet.md) | A change to behaviour ships through an evaluation ratchet: no gate metric may regress | Accepted for implementation — built 2026-12-25, with the owner's open decisions listed in the record; never judged a run made with a live model or a real workspace's marks | 2026-12-25 |
| [0029](0029-cost-and-yield-memory.md) | What a run cost and yielded is remembered per seam and per source, and orders the next run | Accepted — built and tested offline 2026-12-25; every constant in it is a choice, not a measurement | 2026-12-25 |
| [0030](0030-feature-tables-declared-once.md) | A table a feature adds is declared once: the schema, the sweep, the export and the erasure read one registry | Accepted (first written as 0021 on 2026-12-25 and renumbered the same day: 0021 was already reserved) | 2026-12-25 |
| [0031](0031-learned-rules-are-proposed-and-the-seller-activates-them.md) | Rules the seller states and lessons a run learns are kept apart, and a lesson is a proposal until the seller accepts it | Accepted — built and tested offline 2026-12-25; no rule has been proposed from a real seller's marks | 2026-12-25 |

**Next free number: 0032** (0016 and 0017 are reserved by a withdrawn plan and are never reused; 0021 is reserved by the Ask Phiuto plan and is not free — see "Two things still to get right" below). Allocate it here, in the table, before writing the file.

## When an ADR is warranted

Write one when a decision is **contested, consequential and has a real rejected alternative** —
when a competent person could have chosen otherwise and the choice would be expensive to
reverse. If the interesting content is *how* to do something, it is a skill in `.claude/skills/`
(procedure). If it is *how a mechanism works*, it is a doc in `docs/` (mechanism, like
[`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md)). If it is *what the product is*, it belongs in
`identity/` (authority) and nowhere else. An ADR is none of those: it is the decision, its date,
and the alternatives that lost — with **why** each lost, which is the section that carries the
value and the one that is missing from every register that decays into a changelog.

Do not write one for a preference with no loser ("we wrap at 90 columns"), and do not write one
to restate an enforced control — `.claude/hard-stop-paths.json` is the only enforced HARD STOP
list, and a second copy in prose drifts silently.

## Status, and how corrections work

`Accepted` → `Superseded by ADR-NNNN`. **A superseded ADR is never deleted and never rewritten**:
the point of the log is that the reasoning behind a decision survives the decision. Corrections
and later facts go in a dated block at the top of the file, immediately under the date line:

```
> **Update 2026-09-10:** ADR-0004's manifest was found to omit three files. …
```

That way the original reasoning stays legible as what was believed at the time, and the record
shows what changed and when. Editing the body to make a past decision look better-informed than
it was is the one thing this format exists to prevent.

## Where this sits

| Directory | Holds | Authority |
|---|---|---|
| `identity/00`–`14` | product, positioning, architecture, the build brief | **the source of truth**; a page, deck or spec that contradicts it is the thing that is wrong |
| `docs/` | mechanism — guard design, threat model, residual risk | describes what the machinery does and does not stop |
| `docs/adr/` | the decision, its date, its rejected alternatives | why the repo is shaped the way it is |
| `.claude/skills/` | procedure — how to carry a change out safely | committed; see ADR-0007 |

## The backend build's records live here too

`identity/13-architecture-phase-1-goals.md` §13 already mandates this directory: *"Decisions live
in the repository as `docs/adr/NNNN-*.md`, one file per entry, each carrying **Status / Decided /
Review trigger**. Numbers are allocated in `docs/adr/README.md` before a file is written."* It also
records that the inline registers in `13` §2 and `12` §13.1 migrate here at M0. **That migration
has still not happened.** What has: of the fifteen records above, **0001–0007 are site-level and
0008–0015 are the backend's** — the Python toolchain, the reduced demo, the discovery ladder, the
hosted bring-your-own-key product, Sweden-first, the licensed people-data provider, Jev's wire
contract and the discovery that learns. **0008 is the first backend record**, not a
site one: it names Python 3.13, `uv` and a committed `uv.lock`, and its own review trigger — the
first `uv add` that lands a runtime dependency — is the one that fired when the backend of 0009
itself landed. Each of those eight carries the **Status / Decided / Review trigger** header `13` §13 requires,
and three of the eight triggers have already fired (0008's on 2026-09-18, when
`backend/pyproject.toml` and `backend/uv.lock` landed; 0009's into 0011; 0010's premise into 0012).

Two things still to get right. First, the review trigger is not optional — the rule `13` §13 states
is that *"a decision without a review trigger is not recorded, it is merely asserted"*. Records
0001–0007 carry `Status` and `Date` — 0007 also a `Supersedes` line — but **no `Decided` and no
`Review trigger`**, and the reason is **not** that the convention is younger than they
are: `13` §13 pre-dates this whole log, and 0008 — written the same day as all seven — follows it
in full. They are back-filled records of site decisions already in force before this directory
existed, so there was no trigger to back-fill; every record written *to* the convention has carried
one from the start. Second, the withdrawn
pre-pivot plan preserved at `docs/backend/archive/` numbered its own decisions ADR-001…ADR-015 for
a stack that is dead (ADR-0006), and its own decision register
(`IMPLEMENTATION-PLAN-v1.0-procurement.md:70`) reserves **two more numbers by name** —
`0016-pooler-settings.md` (§10.3) and `0017-source-lead-times.md` (§13.1) — in this directory, in
this four-digit format. **Those numbers must never be
reused or carried into this sequence** — allocate fresh ones from the table above, or `ADR-003` will
mean two different things in one repository, 0016 will name a decision about a connection pooler
this repo does not run and 0017 a decision about lead times for sources it does not buy.

## What this log does not do

It records; it enforces nothing. No hook reads it, no CI step fails when a decision is violated,
and nothing detects an ADR that has gone stale against the code it describes — the freeze in 0001
is enforced by `tools/guard/`, not by 0001. Treat a date on a record as the day someone believed
it, and check the cited paths before acting on one.
