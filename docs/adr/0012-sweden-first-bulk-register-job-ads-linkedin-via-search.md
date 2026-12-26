# ADR-0012 — Sweden first: the register is a free weekly bulk file, hiring signals come from the open job-ads API, and LinkedIn is read from search results — never fetched

**Status:** Accepted — corrects ADR-0009 and ADR-0010, which both said Sweden has no register reachable without a credential
**Decided:** 2026-09-21
**Review trigger:** the first live Swedish run (every yield figure below is a small sample, and none
is a cost); a change to the bulk file's layout, licence or the advertising-block field; LinkedIn or a
search provider changing what a result shows; or legal review (`identity/08` E6) reaching the
profile-link field — it is new personal data and that assessment does not cover it yet.

> **Update 2026-09-22 — three corrections from the whole-system and legal-draft reviews.**
> (1) The profile link can come from **either** search tier under the one rule: when an OpenAI
> account lacks domain filters (`filters` rejected, or the legacy `web_search_preview`), the paid
> search's own citations can include LinkedIn results, and `profile_from_hits` applies the same
> name-plus-employer test to them — the legal assessment should say the field's source is either
> tier, not SearXNG alone. (2) A corroborating page must name the **employer** as well as the person
> (`signals.check_mention`); a namesake at another company had been able to confirm a role.
> (3) Erasure now reaches the page cache at the moment a run learns a name is erased — the team page
> (`people._erased_here`), and a press page the model proposes *because* it names the person, which
> is now not fetched at all. Residual, stated plainly: a page fetched for the *company* with no name
> in hand can still be cached even if it names an erased person, because the erasure index holds
> peppered hashes and a page's text cannot be scanned against it. (4) The Swedish register's queries
> run in a worker thread with ordering and paging in SQL; the weekly sync identifies itself with
> the hosted product string, caps the *inflated* size of the bulk file and never leaves a half-built
> index on the shared volume.

> **Update 2026-12-26:** a sync that keeps nothing, or fewer than half the companies the index in place holds, is refused:
> the old index stays, dated as it was, and the command says to delete it where the drop is real.

## Context

The founder's direction: *focus on Sweden first; exploit scraping of public websites and free
integrations; LinkedIn is a data source.* ADR-0010 had shipped a ladder whose free register tier
covered Norway and Finland and told the seller, for Sweden, that "no open register is reachable" —
repeating ADR-0009's premise. That premise was checked against Bolagsverket's own pages on
2026-09-21 and is **wrong about the data**, though right about the APIs:

* Since **3 February 2025** Bolagsverket and Statistics Sweden (SCB) publish their company base data
  as EU *high-value datasets*: free, no agreement, no key, commercial reuse allowed, **as a weekly
  bulk file** (the API beside it needs client registration). SCB's file — 71 MB zipped, 1,819,996
  rows — carries SNI 2025 industry codes (up to five per company), legal form, whether the company
  is trading, and whether it has **opted out of advertising**. It carries **no head-count and no
  website**.
* The Public Employment Service's **JobSearch API** is open with no key and puts the employer's
  **organisation number** on every ad.
* The big Swedish company aggregators (allabolag, bolagsfakta) answer an honest client with
  **HTTP 403** — even for `robots.txt`. They are not a source, and are not circumvented.
* **LinkedIn's `robots.txt` is `Disallow: /`** for every client that is not a named search engine.
  The gateway obeys robots.txt in every posture (ADR-0009), and the host is deny-listed besides. So
  "LinkedIn as a data source" cannot mean fetching LinkedIn without both ignoring robots.txt and
  defeating its bot wall — which `identity/01` rules out and which, for a product holding EU personal
  data, is a practice EU data-protection regulators have sanctioned (recalled, not re-verified here:
  the French CNIL's 2024 decision against a LinkedIn contact scraper — check before citing it outside
  this repo).

## Decision

1. **Sweden's register is a local index of the SCB bulk file** (`registers_se.py`), synced by an
   operator command (`uv run python -m phiuto.registers_se`, weekly) into the data directory. It is
   first in the register list. Measured on the real file of 2026-09-21, and stated in the module's
   own docstring: 1,819,996 rows read, **657,505 trading limited companies**, 4,139 of them opted
   out of advertising and therefore never written — a ~71 MB download and **well under a minute**
   to index (`backend/phiuto/registers_se.py`; `backend/DEPLOY.md`,
   `backend/searxng/README.md`). *Corrected 2026-09-23:*
   this line first read "653,787 trading limited companies indexed in under five seconds", which
   agreed with neither the module's own measured count nor the "under a minute" every other
   document and the module's usage line give. Nothing reproduces the old figures, so they are
   replaced by the ones the code records rather than reconciled.
2. **The personal-data boundary is at ingestion, so it never reaches disk.** Sole traders (legal
   form 10 — the identity number is a *personnummer*, the name a person's) are skipped; only limited
   companies are kept; only name, postal town, registration date and SNI codes are stored — never
   the `c/o` or street lines, which can name a person. The raw download is deleted after indexing. A
   test asserts this against the **bytes of the index file**, not against a query.
3. **Advertising opt-outs are honoured.** `Reklamsparrtyp = 2` ("has declined advertising") rows
   are never indexed. A lead list is direct marketing; this is a condition of using SCB's register
   for it. If the column ever disappears the sync **refuses** rather than proceed unable to honour it.
4. **Hiring is the ordering weight and a free signal** (`jobs.py`). Employers with a live ad for the
   seller's buyer go to the front of the register's queue (archetype AR3 as a weight, `14` §4.3) —
   with no head-count in the file, "is hiring for this role" is also the best free evidence a
   company is large and alive enough to be worth a fetch. Per company, an ad looked up **by
   organisation number** is a dated, linkable `hiring_relevant_role` signal at no model or search
   cost. The ad's recruiter contacts and free-text body are never read.
5. **Websites are resolved, never assumed.** Candidates: the domains a company of that name would
   plausibly own, then the search tier. A candidate is accepted only if (a) the site prints the
   company's **registration number** — front page, or the pages that state a legal identity
   (privacy policy, contact, about, terms) — or, failing that, (b) its front page carries **every
   distinctive word of the registered name and the registered town**, which is recorded and shown as
   the weaker confirmation it is. *This relaxes ADR-0010's "number or nothing", on evidence:* a live
   sample showed number-only confirmation resolving 1 in 24 — and that first-word guesses land on
   **municipality sites** (`gnosjo.se`, `alvesta.se`), which is precisely what rule (b)'s full-name
   requirement exists to refuse.
6. **LinkedIn is read from search results, never fetched** (`research.profile_from_hits`) — this is
   `identity/14` §3.4's `profile.confirm`, which ADR-0009 decision 5 left unbuilt. For a person
   *already found* on the employer's site, a search result whose own title carries **every part of
   the person's name and the employer's name** yields (i) an independent second source for the role
   and (ii) the profile link the seller will actually use. A bare URL whose slug looks right is
   refused — that is a namesake. The evidence is marked `grounded=False`: we hold a search result,
   not the page. It is disclosed in the plan's personal-data list, erasable with the person, never
   written to the event ledger, and switchable off (`PHIUTO_LINKEDIN_LOOKUP=0`). It is **not** a
   contact route and does not change a lead's class — promoting it to one is a product decision.
   LinkedIn is not used to *discover* people (archetype AR6 stays off, `14` §13.1).

## Alternatives considered

**Fetching LinkedIn directly (public profiles, logged out, or through an account).** What "LinkedIn as
a data source" usually means, and what most lead tools do. It lost on four independent grounds, any
one sufficient: robots.txt forbids it and the gateway's obedience to robots.txt is the control
ADR-0009 refused to reduce; it requires the evasion tiers the founder decided stay off; it breaches
LinkedIn's terms, against `identity/01`; and scraping personal data from LinkedIn is what EU
regulators have sanctioned. An account-based scraper additionally risks the founder's own account.
Reading what a search engine shows gets the two things actually wanted — confirmation and the link.

**Scraping allabolag / bolagsfakta / ratsit.** The obvious "free" Swedish source, with head-count and
board members. It lost because they refuse automated clients outright (403), their terms forbid it,
their officer data is personal data resold under licence — and the same base data is now free from
the source.

**Bolagsverket's free API instead of the bulk file.** Cleaner than a 71 MB file. It lost because it
needs client registration (so: an operator credential) and looks companies up by number — it cannot
*enumerate* an industry, which is the whole job of this tier. Worth adding later for
`status.recheck` before delivery.

**Number-only website confirmation (ADR-0010 as written).** The strict rule. It lost to measurement,
see decision 5 — but survives as the *preferred* confirmation, and the only one described as certain.

**Digitally filed annual reports for head-count.** They are in the same free dataset and would
restore the size filter Sweden lacks. Deferred: one iXBRL document per company, not every company
files digitally, and it is a second ingestion pipeline. The honest interim is to say the file has no
head-count and test size on the company's own site.

## Consequences

**What this buys.** For a Swedish seller the universe is every trading limited company in their
industry classes, free, reproducible, with a total for the preview — and the strongest signal type
costs nothing. The model-proposed industry codes are again corrected by the register: Sweden is
already on SNI 2025, where machining is `25.53` (4,668 companies), not the `25.62` everyone
remembers (118).

**Measured, small samples, 2026-09-21 — not benchmarks.** Website resolution on the 32
longest-established companies of one class (25.53), rendering off: **12 resolved (38 %)** — 4 by
registration number, 8 by name + town — in 24 s and 84 fetches, none blocked, no municipality
accepted. The other 62 % need the search tiers. No run has been made with a model; **there is still
no measured cost or lead yield**.

**What it costs.** About a 100 MB index in the data directory and a weekly sync to schedule — a stale
index silently misses new companies and, worse, new advertising opt-outs. Without the sync the tier
reports itself unavailable, names the command, and the ladder moves on. Size cannot be filtered
before the fetch in Sweden, so more candidates are fetched per lead than in Norway.

**LinkedIn, stated plainly.** Which results a search tier returns decides whether this does anything:
the default SearXNG profile (ADR-0010) rarely indexes LinkedIn, so in practice the link appears when
the operator enables a broader engine profile — ADR-0010's open decision — or through a search
provider that returns such results. The code path is identical and tested either way.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/registers_se.py`](../../backend/phiuto/registers_se.py) | The sync, the ingestion boundary, the ordering |
| [`../../backend/phiuto/jobs.py`](../../backend/phiuto/jobs.py) | The job-ads client; what is never read from an ad |
| [`../../backend/phiuto/discover.py`](../../backend/phiuto/discover.py) | `domain_guesses`, `_confirmed` (the two confirmation levels), hiring-first ordering |
| [`../../backend/phiuto/research.py`](../../backend/phiuto/research.py) | `profile_from_hits` — the whole of "LinkedIn as a source" |
| [`../../backend/tests/test_sweden.py`](../../backend/tests/test_sweden.py) | The byte-level personal-data assertion; the namesake and municipality refusals |
| [`0010-cost-ordered-discovery-ladder.md`](0010-cost-ordered-discovery-ladder.md) | The ladder this slots into; its open engine-profile decision now matters more |
