# Pipeline review and free-leverage map — 2026-10-11

What was reviewed, what it found, what was built from it, what was deliberately **not** built and why, and what only the
founder can decide. Written after a full read of the lead engine (`backend/phiuto/`), an offline end-to-end run, and a
web check of the vendors and datasets named below.

Legend — **[V]** verified by running or reading the code · **[S]** an official vendor or government page, fetched ·
**[T]** secondary source, unconfirmed · **[E]** an estimate, unmeasured. Paths are under `backend/phiuto/`.

**Nothing in this record has been run live.** No keyed Jev call, no live OpenAI run, no SCB key, and Overpass answered 503 to
the one request made from the build environment. Every claim about live behaviour below is a claim about the shape of a
design or a documented API, not a measurement. The fixture cost anatomy is the one measured thing.

## 1. How the pipeline runs

| # | Stage | What really happens |
|---|---|---|
| 1 | Input | Public `/scout` read-back, then start; CLI `phiuto run`. Public route checks the URL's shape (scheme, ports, credentials, IP literals, internal names); the signed-in route now does too (`api/bodies.py`). |
| 2 | Scrape the seller | Hosted/public force a one-click crawl (homepage + links found on it); local runs the spider (2 clicks, ≤15 pages). |
| 3 | Understand | One strong-tier call over the seller's text → Product Model, every field stated (+quote) / inferred / unknown; quotes re-grounded in code. |
| 4 | Plan | `compile_goal` → `Discovery.prepare` (industry classes counted in the register and dropped if empty) → template angles → probe → preview. |
| 5 | Search | Per wave: register (SE after the sync, NO, FI; Wikidata elsewhere) → SearXNG → OpenAI `web_search` for the shortfall. |
| 6 | Perform | Per company: assess → people ∥ own-site signals → admission gate (best prior first) → research → confidence → route. |
| 7 | Evaluate / deliver | Stop or re-plan; rank, route, drafts, gap report, exports. |

**Cost anatomy (offline fixture, ratios are the contract) [V]:** metered web search ≈ 92 % of spend (`seed.search` 36 %,
`signals.research` 36 %, `people.explore` 11 %, Reddit 9 %); page extraction < 1 %; the Product Model 1.4 %. So the money is
in metered search, and a free model saves cents; what saves euros is a free search tier (SearXNG) and gating the strong-tier
seams.

## 2. Findings and what became of each

| # | Finding | Status |
|---|---|---|
| 1 | The free tier is opt-in and thin (SearXNG unset by default), so a fresh install is a paid-search pipeline | Operator action, not code: run SearXNG, `PHIUTO_PAID_SEARCH=never`, `PHIUTO_STUDY_PAID_CAP=0` |
| 2 | The cost estimators are wrong by large factors (`plan._EST`) | Not changed: needs the first live run; see the runbook's arm B |
| 3 | The seller is understood from a hollowed read (`main_text` drops header/aside/footer; no meta description; no sitemap; no *industries* or *partners* pages) | **Fixed** (`htmltext`, `understand`, `gateway`, `context`, `crawl`) |
| 4 | Website resolution for register rows tried 2 search results | Raised to 3 (`discover._RESOLVE_CANDIDATES`), not 6: each candidate costs up to four fetches |
| 5 | Coverage is three national registers; built sources unwired | `filings_se` wired; SCB API and OSM places added (both opt-in); France left unwired (§4) |
| 6 | `people.explore` is the dearest per-company seam and always ran on the strong tier | `PHIUTO_EXPLORE_TIER`; with Jev, a link pre-filter runs before the agent |
| 7 | Three "plans", one approved | Not changed: a product decision (§5) |
| 8 | Jev is wired at ten seams, unmeasured | Ledger records + the answering model version at every seam; two new uses |
| 9 | Input pre-flight is thin | Signed-in route now refuses a social profile, an IP address, an internal name, a non-standard port and credentials, each with its own fixed sentence. **Not changed:** a typo'd suffix (`acme.con`) still passes the form and fails at the first fetch |
| 10 | Small defects | `PHIUTO_PAID_SEARCH=never` now stops thorough search; an offline run builds no Jev client; customers are verified as whole words; robots `Crawl-delay` is honoured; doc drift in the README. **Not changed:** a transient robots.txt 5xx still refuses the fetch for that call (several gateway tests pin the conservative rule) |

## 3. Built

All new behaviour is covered by tests (a green production build is the site's gate; `cd backend && uv run pytest` is the
engine's). Each test was checked by breaking the code it covers and watching it fail.

**Seller read.** Header/aside/footer text and the meta description reach the model (the description is also groundable);
the homepage's sitemap and `robots.txt` `Sitemap:` lines fill in a thin link menu; *industries* and *partners* are page
kinds in the Nordic and larger European languages; up to three case studies one click below a customers page are read.
An apex that does not resolve is retried once as `www.`.

**Swedish annual reports** (`filings_se.py`, `sources.py`, `qualify._with_annual_report`, `deploy/register-sync.py`).
Bolagsverket's digitally filed reports are weekly ZIP parts of ~105 MB. A weekly sync reads only each part's central directory
(≈100 KB a part) into `filings_se.sqlite3`; a run reads **one** company's own report by byte range, keeps the whitelisted
average head-count and net turnover, and uses the head-count to decide the size criterion the register file cannot. A report
can be a year old, so a head-count fails a company only when it lies below half the range's floor or above one and a half
times its ceiling; near the edge it decides nothing. Exercised against the live host on 2026-10-11: 5 parts and 6,010 reports
indexed in 11 requests, six lookups at one range request each. About half of limited companies file digitally and many small
reports tag no head-count; those are decided from their own pages as before. The sync is a second, independently backed-off
step of the `register-sync` service.

**SCB size classes** (`scb_api.py`). The employee-size class of any Swedish limited company from SCB's business-register
API. Off without `SCB_API_KEY` (a BankID registration at registreraafr.scb.se; its terms are not public, so the key is the
operator's acceptance); local mode only — hosted and public servers refuse the variable, and the compose file blanks it for
the sidecar. Only the organisation number leaves; only the class code is read; the class table is fetched at run time and a
label the parser does not understand decides nothing. A class decides the criterion only when the whole class lies inside
the buyer's range or wholly outside it. **Not run against the live service.**

**OpenStreetMap places** (`places_osm.py`) — the policy-compliant route to the lists people reach for a Google Maps scraper to
get (§4). Off by default, refused in public mode. A country code and a sector tag set from a fixed table leave the machine —
nothing a client wrote. Rows are a name, a website and a town, one per website domain, with people's own businesses dropped —
and, in the twelve sectors where sole traders dominate (lawyers, accountants, dentists, builders, consultants, hairdressers…),
every row whose name does not carry a legal form (`Sector.needs_form`); they enter the ladder as **directory leads with no
register standing** (no registration number, no register name, so nothing downstream treats them as a legal entity). The
licence and "© OpenStreetMap contributors" travel in the lead's note. A list a seller already holds — from any tool, a CRM, a
trade-fair file — is a `targets` upload; a Google-Maps-export-shaped CSV already reads correctly (websites become targets;
phone, owner and e-mail columns are never kept — pinned by `tests/test_maps_list_import.py`).

**Jev** (`jev.py`, `jevprior.py`, `people.py`). (a) Every Jev decision is in the run's ledger — including at the five seams
that were silent — with the model version that answered (`jev.model_seen`), so the uncalibrated thresholds (YES .80 / NO .20 /
REJECT .15) can be calibrated on the first keyed run, Swedish pages included. (b) A register row's **ICP fit** is judged from
its facts (name, industry, town, head-count) and becomes its prior: *order only*, nobody is dropped, twelve rows to a request.
(c) Before the strong-tier exploration agent starts, Jev picks up to two homepage links that present a team (a clear yes
only); the page extractor that `find_people` uses reads them, and the agent runs only if nobody is found. Where those pages name nobody in the
role and the choice would fall back to the CEO as the likely decider, that is an assumption, not an answer, and the agent
still runs (`people._owner_from_chosen_pages`). Both are on while
Jev is (`PHIUTO_JEV_PRIOR`, `PHIUTO_JEV_PEOPLE_LINKS`) and inert while it is off.

**Teamtailor and Personio boards** (`ats.py`, `apiclient.py`). Read in one request each, like Greenhouse: an allow-list of a
title, a department, the places, the day published and the posting's address. A tenant's host is its token under the
vendor's domain; `ApiClient` admits `*.vendor.tld` as exactly one label. The feeds are XML parsed with nothing expanded or
fetched, a DTD or entity in the prolog refusing the whole body. Teamtailor's feed was fetched live on 2026-10-11.

**Defects fixed on the way.** `discover._registration_number` read any identifier with seven or more digits as a company
number, so a long Wikidata id (`Q1234567`) could collide with a national register row; an identifier with a letter in it is no
registration number. `describe_sources` printed the Wikidata caveat for every global register; it now names OSM separately.

## 4. Considered and not built

| Item | Why not |
|---|---|
| **Google Maps scrapers** (`gosom/google-maps-scraper`, the "kit" that wraps it) | Both are one engine and both admit they breach Google's terms; those terms forbid saving listings in a database of one's own, and the Places API caches only a `place_id`. It contradicts `identity/01`. OSM places and CSV import (§3) are the compliant substitutes. Wiring the scraper is a founder decision (§5). |
| Free-model routing (a Chat-Completions `LLM` class, a tier router) | The fast tier is < 1 % of spend; the strong tier is where quality matters and cannot be verified here; every free tier has a data caveat. It saves cents and adds a few hundred lines that cannot be tested live. `PHIUTO_EXPLORE_TIER=fast` is the one safe lever. |
| Mojeek / Brave / Gemini-grounding search adapters | Paid beyond Jev and OpenAI (the founder's stated limit); Mojeek is the cheapest ToS-clean option if that limit moves. |
| Batching the existing per-item Jev loops | The 400-request cap is not binding in any measured run, and `tests/test_jev*.py` pin the per-item semantics. The helper (`jev.noul_table`) exists for new uses. |
| Jev entity resolution for register websites; a pre-screen of search hits; a verifier cascade on the Product Model | Each would let an unmeasured classifier drop or accept evidence. Instrument first (§3); the cascade also re-adds the entailment check the repo withdrew as C7. |
| France register | Behind its own founder gates (`ExtrasFlags.register_fr`, "OFF until gates G2, G3 and G4 close"); wiring it also needs a drain of its provenance rows. Not a free switch. |
| GLEIF customer-group half | Its input is `(name, country, organisation number)`; a customers upload holds names only, so it needs a name → number resolver first. |
| TED v3 (EU tenders) | `winner-identifier` lists non-winning tenderers too, so a winner cannot be attributed reliably; below-threshold Nordic tenders are absent; the lead universe is companies, not public bodies. |
| GDELT DOC 2.0 | One request per 5 s; the sandbox IP was throttled on 8 of 9 calls; small companies rarely appear. |
| Brreg change feed / accounts; JobTech *Historical* velocity | A change feed only pays in a continuous-scout mode that does not exist; a velocity signal needs a new signal type and wording. |
| Recruitee | Its API needs a company-issued token from 2027-02-10 and its XML feed has no public address. |

## 5. For the founder

- **Google Maps scrapers:** stay out (recommended), or accept the terms position knowingly. OSM places and CSV import are in.
- **TypeSafe:** read and sign the DPA, add it to `SUBPROCESSORS.md`, then decide whether Jev may leave local mode (D3/D5). Until
  then nothing here sends a hosted or public client's text to it.
- **SCB:** register for a key, read its terms, then decide whether a hosted deployment may use it.
- **Search:** keep the API-only profile, run SearXNG, or pay an operator key (Mojeek/Brave). This is where the money is.
- **One plan, visible:** collapse the template angles, the discovery plan and the playbook's recipes into one typed plan the
  seller can see before approving. A product change, not a patch.
- **UK** (Companies House's free monthly CSV) in or out; **free-tier LLMs** local-only or never.

## 6. Not verified

Live behaviour of anything above; Jev's latency and Swedish accuracy; the SCB response shapes (taken from the published
OpenAPI document — the keyed responses were not seen); Overpass (503 when tried); every third-party price and quota (secondhand);
Personio's feed (documentation and one live list).
