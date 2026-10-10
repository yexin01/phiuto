# Next steps plan — 2026-10-06 (v0.1, to iterate)

**Status:** v0.2. The seven founder decisions in section 6 were answered on 2026-10-06 and acted on; the rest is still a draft. Each item has an owner column to fill, a status box, and where it needs a founder decision it says so in **Decisions**.

**How this was made.** After the 2026-10-05/06 integration audit and review pass (backend suite green, frontend typecheck, lint, token parity and build green), three researchers read the repo and the live web on 2026-10-06: data sources, market and quality evaluation, and engineering and compliance. Evidence tags: **[LIVE]** a keyless request made that day, **[DOC]** a vendor page fetched that day, **[SEARCH]** a search snippet only, **[UNVERIFIED]** not confirmed from a primary page. Treat [SEARCH] and [UNVERIFIED] as leads, not facts. Nothing below is legal advice.

**The one thing that governs the order.** No live run with a real key has ever happened, so there are no measured cost, latency, yield or quality numbers (the site rule against first-party numbers still holds). Everything that produces real evidence outranks new features.

---

## 0. Where we are

| Area | State |
|---|---|
| Integrations | 25 audited against vendor docs and live public endpoints; four defects fixed (PixelRAG bare titles, Brreg size band and paging ceiling, SearXNG `time_range`, OpenAI out-of-credit 429 via the security session). |
| Peer-session security work | Reviewed; politeness cap, `PHIUTO_CAPTURE_XHR` boot guard, backup pruning order, `safe_url` port, cookie redaction and brief length fixed. |
| Not committed | All of it. `backend/` mixes several sessions' edits; stage by file. |
| Measurement tooling | Exists (`evalkit/stats.py`: Wilson, Clopper-Pearson, kappa, PPI; `calibration.py`; `outcomes.py`). It has no data. |

### Carried over from the audit (still open)

- [ ] Rerun the Swedish register sync by hand (the index dates from 2026-09-21; it is dropped from the ladder after 2026-10-25). `uv run python -m phiuto.registers_se`.
- [ ] Set `PHIUTO_CONTACT` in `backend/.env` (Wikimedia asks for contact information in the User-Agent).
- [x] Moderation 401/403: a public scout now ends with a clear error and counts the refused key (D2, 2026-10-06). Still to do: a boot/`doctor` check so the operator learns before the first visitor.
- [ ] Circuit-breaker half-open admits every concurrent run, not one probe.
- [x] `gpt-6.1-sol` leads the strong ladder (D1, 2026-10-06).
- [x] Jev and treg: hosted and public mode refuse to boot with `TYPESAFE_API_KEY`, `PHIUTO_PEOPLE_PROVIDER` or `TREG_TOKEN` (D5). Local mode unchanged. Processor terms still unread (section 4).

---

## 1. Track A — first live run and measurement (do first)

**Status (D4 = go, cap about USD 50):** the kit is built and tested: runbook `docs/LIVE-RUN-RUNBOOK.md` and `python -m phiuto.evalkit labels | liverun | score` (`backend/phiuto/evalkit/liverun.py`). Not yet run: it needs your dedicated capped OpenAI key, five seller sites and two labellers. Per-attempt latency and outcome classes (refused, incomplete, unparsed, failed, rate-limited, timeout) are logged per seam (`RunResult.call_stats`) and in the `liverun` report; no time-to-first-token (no streaming), no per-call row.

Goal: replace "unmeasured" with numbers, honestly reported.

**Preconditions**
- A dedicated OpenAI project with a provider-side hard cap and prepaid credit, and a pause switch.
- Metadata-only logging (no prompt or page text, no personal data).
- A roles-only public scout, or a seller's own site, so no named person's data is touched before the legitimate-interest assessment is reviewed.
- A fresh Swedish register index, `PHIUTO_CONTACT` set, Chromium present.

**Per call, log:** run id, seam, model, reported service tier, reasoning effort, input / cached / output / reasoning tokens, search-call count, latency, error class, outcome class (ok / refusal / incomplete / parse failure / moderation block), retries, USD from our meter versus the OpenAI dashboard.
**Per run, log:** wall time, Chromium peak memory, pages fetched and blocked, per-source funnel (candidates, deduped, passed gates, delivered), cost per delivered lead.

**Protocol**
1. Ten pilot runs across three or more distinct seller sites, then 20-30 on two or three market slices. Freeze the model, prompt version and register-index date and record them.
2. Report median, p90, max and **n**, with date and versions. Keep failures and cap-hits in the denominators. Label measured versus estimated.
3. Reconcile meter against dashboard; a drift above about 5% blocks the next step.
4. Cap the first pilot at roughly $50 and record the real figure.

**Experiments (smallest first)**

| # | Experiment | Days | Success threshold | Cost |
|---|---|---|---|---|
| E1 | **Golden audit.** One real key, five sellers' sites (ours plus four friendly), about 100 leads, two humans label each lead on company fit, person identification and route. Compute kappa. | 1-14 | Company-fit precision with Wilson lower bound at least 0.70; person-ID precision at least 0.60 on named leads. Below that: fix the pipeline before showing anyone. | 8-10 h labelling plus the capped spend |
| E2 | **Blind head-to-head** against a competitor trial (Goava or Apollo) on 25 target accounts for each of two sellers; the seller rates 50 leads without knowing the source. | 7-30 | Ties or wins on "right person" and "would call", and the seller says the evidence or rejected list changed a decision. | trial time, about 3 h |
| E3 | **Paid pilot**, two sellers, 30 days, outcome marks recorded. | 30-60 | At least one pays again or converts; 80% of delivered leads get a mark; at least one reply or meeting from a Phiuto lead. | founder time |

**Sample sizes (from `n_required`):** precision about 0.9 at plus or minus 5 points needs about 139 audited leads; 0.8 at plus or minus 10 points needs about 62. At 50 items quote plus or minus 8-10 points. An LLM judge needs 100-200 hand-labelled items and kappa of at least 0.6 before it scales anything; judge with a different model than the producer; use the PPI code in `stats.py` to combine a small human sample with many judge labels. Calibration is meaningless below 30 labelled leads and not worth fitting below 200, so outcome calibration will not exist in the first 90 days.

**Metrics (one per dial, each with n and a Wilson interval):** company-fit precision at k; person-identification precision; route-observed rate; evidence-support rate (does the cited page say the claim); false-reject rate from a sampled rejected set; freshness (share of signals under 90 days old); cost per qualified lead; outcome rates by mark.

---

## 2. Track B — engineering and cost

Ranked by risk reduction per day (effort is the researcher's estimate).

| # | Item | Effort | Notes |
|---|---|---|---|
| B1 | **Moderation: split 401/403 from transient.** **Done** (D2: stop the run with a visible error). Remaining: the `doctor`/boot check. | 0.5 d left | |
| B2 | **Breaker half-open: exactly one probe**, the rest fail fast; add a race test. | 0.5-1 d | `llm.py` `ProviderHealth`, owned by the security session. |
| B3 | **`doctor` command + healthcheck**: Chromium launch and sandbox probe, register-index age (loud when stale), SQLite integrity, DNS/egress canary. Covers all three first-run risks. | 1-2 d | |
| B4 | **Live-run readiness drill** (Track A preconditions, meter reconciliation, metadata-only logging). | 2-3 d | Needs money and founder time. |
| B5 | **Quadratic regex** (plan C2-01): one hostile page freezes the server (7.6 s at 40k characters reproduced by a researcher). | about 1 d | Public-mode denial of service. |
| B6 | **Python supply chain in CI**: superseded. The advisory intake (`docs/security/staged-hardstop/tools/guard/pyadvisories.mjs`, which `apply.sh` installs into `tools/guard/`: OSV over `backend/uv.lock`, Node built-ins, nothing installed), a backend suite job and Dependabot entries were built, tested and approved on 2026-09-29, and are staged in `docs/security/staged-hardstop/` (`PROPOSALS-hard-stop.md` #1-#3). A person runs `bash docs/security/staged-hardstop/apply.sh` (its drift check passes today). No `pip-audit` job: it would install a tool in a pipeline whose weekly audit installs nothing. Not staged: a CycloneDX SBOM. | one command | CI workflows are a hard-stop path; the staged route needs no approval flag. |
| B7 | **Vendor registry with a boot refusal** for Jev and treg until a processor contract exists (plan C7-01). Boot refusals in hosted/public are **done** (D5); the registry itself remains. | 0.5 d left | |
| B8 | **Idempotent calls**: a per-run, per-seam call key stored before the call so a crash-resume never re-bills a completed call. | 1-2 d | OpenAI documents no idempotency header; make it ours. |

**Cost levers (verify each against the live page before relying on it)**
- Check the in-code price table and tier factors against the pricing page (done 2026-10-06 for the rows we carry, all matched). Web search is $10 per 1,000 calls plus content tokens, so the number of search calls likely dominates a run's cost: log it.
- Prompt caching: static instructions and schema first, untrusted page text last; minimum cacheable prefix is 1,024 tokens, so a seam with a shorter prefix can never hit. Log `cached_tokens` per seam.
- Flex for non-interactive seams (billed at Batch rates; a 429 "Resource Unavailable" is not charged; raise the 10-minute default timeout). **[UNVERIFIED]** whether `web_search` works under Flex: test first. Batch suits offline evals and nightly enrichment, not interactive scouts.
- Reasoning effort: `low` for tool-use and search seams (our default); reasoning tokens bill as output; record `status: incomplete` rates per seam.
- Separate outcomes: refusal (no retry), incomplete (retry once with higher cap or lower effort), parse failure.
- Route cheap model for classify and extract, strong model for synthesis, but only once an eval set exists (E1 labels become it).
- Tracing: metadata-only spans to local SQLite or JSONL; content capture off. Self-hosted Langfuse needs Postgres, ClickHouse, Redis, object storage and two containers: too heavy for a local-first product. **Recommend none for v1.**

**Packaging and operations**
- Docker: `uv sync --locked`, uv image pinned by digest, non-root, cache mount, `playwright install --with-deps chromium` with `PLAYWRIGHT_BROWSERS_PATH` set; weekly check that the pinned browser revision is not stale (plan C2-05).
- SQLite: `PRAGMA user_version` with forward-only migrations and an automatic backup before each; a restore drill and a test restoring a prior-version backup; treat the register index as a rebuildable cache with a stored build date and source checksum, rebuilt atomically.
- Upgrades: tagged image with recorded digest and a rollback that restores the pre-migration copy.

---

## 3. Track C — product, market, pricing

**Landscape (mostly second-hand; first-party pages noted)**

| Player | Position | Price signal | Overlap |
|---|---|---|---|
| Goava (SE) | Nordic sales intelligence, now claims "automated sales agents"; lists HubSpot, Salesforce, SuperOffice, Pipedrive, Dynamics, **Upsales, Lime** (goava.com, first-party fetch) | quote-only, third parties say about EUR 390-400 a month **[UNVERIFIED]** | highest |
| Spiich (SE) | AI agents for the admin around selling, human approves every send; EUR 3M seed announced 2026-09-23 | EUR 50 or 149 per user per month depending on listing **[UNVERIFIED]** | medium |
| Clay | workflow builder and waterfall enrichment | clay.com/pricing: Free, Launch from $167 a month, Growth from $446 a month (fetched) | shape only |
| Apollo, Cognism, Lusha | database, sequencing, purchased contact data | public price pages; Phiuto will not sell purchased contact data | commodity |
| AI SDRs (11x, Artisan, AiSDR) | fully autonomous outreach | blogs claim high churn; partisan sources, do not quote externally | supports "research and prepare, never send" |

Commoditised: lists, filters, emails, AI email drafting. Differentiated **only as a claim until E1/E2 prove it**: per-lead evidence, a visible rejected set with reasons, an honest "owner not publicly identifiable", freshness dates, a dated reason to call. No competitor page promising a rejected set was found; absence of evidence is not proof, so try Goava's demo.

**CRM and export priority:** (1) CSV and Sheets with the evidence URL as a column (already planned); (2) HubSpot; (3) Pipedrive; (4) **Upsales** first among Swedish CRMs (open REST API, free under 100k requests a day, key through an API order); (5) Lime Go (API and a Zapier path); (6) Salesforce and Teamleader on demand. **Decision D7: no connector until a client asks** (then Upsales for Swedish SMEs); a webhook or Zapier route covers the gap. The repo's CRM plan names only Attio and HubSpot, so Upsales and Lime are new.

**Pricing and go-to-market (unvalidated):** bring-your-own-key means the client pays OpenAI directly, so charge a platform fee only. Hypothesis to test in the paid pilots (D6): **a flat EUR 149-299 a month per team**, trying both ends with different pilots; internal only, nothing on the site; avoid per-lead pricing until cost per qualified lead is measured. Sell to 1-10 person Swedish B2B sales teams; founder-led; the free preview ("how many Swedish companies match, and for how many can I name the owner?") is the hook. BYOK friction: small teams may not have an OpenAI key, so a managed option comes later (the cost risk is ours).

**30 / 90 days:** E1 and E2, check Upsales API access with a test account, no new features. Then E3 with two or three paying pilots, a first Upsales or HubSpot connector, and a first calibration report only if 200 or more outcome marks exist (probably not by day 90).

---

## 4. Track D — compliance and legal (needs a reviewer, not code)

Do before any run touches a real person's data for someone who is not us.

- [ ] **Legitimate interest assessment** (`docs/legal/`, currently an unreviewed draft). IMY's three conditions: a legitimate interest, necessity, and that the interest outweighs the person's, taking reasonable expectations into account; document how the assessment was made.
- [ ] **Art. 14 notice:** within a reasonable period, at the latest one month, or at first contact. Exemption 14(5)(b) (disproportionate effort) is not to be relied on casually for named contacts. The roles-only public scout limits exposure.
- [ ] **Right to object / suppression:** our erasure index is the mechanism; confirm it honours an objection to direct marketing.
- [ ] **Marknadsföringslagen:** 19 section requires prior consent for e-mail to individuals; whether that excludes legal persons and employer addresses is **[UNVERIFIED]** from primary text; sole traders and personal-looking addresses are the risk. Whether NIX covers B2B calls is **[UNVERIFIED]**. We store no phone numbers (ADR-0013), which fits.
- [ ] **EU AI Act:** per secondary sources, Regulation (EU) 2026/1744 (Digital Omnibus) entered into force 2026-07-27, moving Annex III high-risk duties to 2027-12-02; Art. 50 transparency from 2026-08-02 with a grace period to 2026-12-02 for some existing systems. **[UNVERIFIED]**: the researcher's fetch of the Act text was garbled. Reading: B2B company lead scoring is likely not Annex III; remaining duties are AI literacy and transparency. Counsel to confirm.
- [ ] **Processors:** sign the OpenAI DPA and choose the data region (abuse logs kept up to 30 days; no training on API data by default); record in `docs/security/SUBPROCESSORS.md`. Jev and treg have no read contract: **read and sign, or switch off, before any outside visitor** (B7).
- [ ] **ToS exposure:** LinkedIn's user agreement bars scraping and copying through "search tools or data aggregators"; our search-snippet posture reduces but does not remove the question (counsel). Reddit commercial use needs approval and a separate agreement: keep it off until approved. Check the Algolia HN search terms before launch.

---

## 5. Track E — new data sources

Existing and excluded: Brreg, PRH, France, SCB bulk, JobTech, GLEIF, Wikidata, ATS boards, Mynewsdesk, treg.

| # | Source | Adds | Effort | Licence / risk | Verdict |
|---|---|---|---|---|---|
| E-1 | **Brreg change feed and accounts** (`oppdateringer/enheter`, `konkurs=true`, Regnskapsregisteret) [LIVE] | dated "new / changed / bankrupt" signals; revenue and equity per orgnr | S | NLOD; company data | **Do now** |
| E-2 | **Wire the Swedish iXBRL parser** (`filings_se.py`, built, not wired) | turnover and headcount for the roughly 53% of AB filing digitally; "grew X%" triggers | M | EU high-value dataset; parser avoids signatory and auditor names | **Do now** |
| E-3 | **TED Search API** (no key; POST) | buyer and winner, CPV, dates: "why now" for public-sector sellers | M | CC BY 4.0; winner contacts kept ten years: skip personal names | **Do now** |
| E-4 | **UK**: Companies House (free key; 600 requests per 5 minutes) plus the Gazette JSON feed [LIVE] | register, filings, insolvency events | M | OGL; excludes personal data: drop officers and PSC at ingestion, test the stored bytes | **Out of scope for now (D3)**; facts kept for later |
| E-5 | Estonia e-Business Register and EMTA quarterly turnover and headcount | rare free per-company turnover | M | register CC BY 4.0 [DOC]; EMTA has no formal licence | Later |
| E-6 | Vinnova funded projects | grant awards, dated | S | CC0 [DOC]; legacy API "being phased out" and over 2 MB per day-file: use the GDP key route | Later |
| E-7 | Poland KRS API [LIVE], Doffin (needs a subscription key: HTTP 401 [LIVE]), CORDIS, Find a Tender | enrichers and awards | S-M | licences mostly unverified | Later |
| E-8 | Denmark CVR | full register, ownership | L | application plus signed declaration; legacy Datafordeler services close 2027-01-15 **[SEARCH]** | Only if DK becomes real |
| E-9 | KvK open dataset (NL), German Handelsregister, PoIT, PRV, EUIPO, Mercell | | | KvK is anonymised (cannot seed leads); Germany has a 60-per-hour rule and no API; others show no open machine feed | **Skip** |
| E-10 | crt.sh, GitHub org API | tech hints | M | terms unverified; GitHub 60 requests an hour unauthenticated | Skip / later |

**Integration sketches for the top three**
1. *Brreg events:* poll with a date and keep only orgnrs already on a seller's watch list; emit dated signals with the update id as evidence; add accounts, gated on filing present.
2. *iXBRL:* the weekly register sync builds a read-only side index (orgnr, turnover, employees) as the module docstring plans; rank on growth and size band (the SCB file has no headcount); show a missing figure as missing, never zero.
3. *TED:* query buyer country plus CPV codes implied by the seller's ICP; match buyer or winner names to the register by normalised name and orgnr; the match is a lead to fetch, never a fact; strip contact persons.

---

## 6. Founder decisions (answered 2026-10-06)

| # | Decision | Answer | Done |
|---|---|---|---|
| D1 | `gpt-6.1-sol` first in `STRONG_MODELS`? | Yes | Ladder, comment and test updated |
| D2 | Moderation 401/403 in a public scout | Stop the run with a visible error | Implemented and tested; boot/doctor check still open |
| D3 | UK in scope? | No, not now | E-4 parked |
| D4 | Fund the first live run | Yes, cap about USD 50 | Kit built; the run itself waits for your key, sites and labellers |
| D5 | Jev and treg | Local mode only | Hosted/public boot refusals added; sub-processor record updated |
| D6 | Pricing hypothesis | Flat EUR 149-299 a month per team | Recorded in track C |
| D7 | First CRM export | None until a client asks (then Upsales for Swedish SMEs) | Recorded in track C |

## 7. Suggested order

1. This week: the register sync and `PHIUTO_CONTACT` (yours); B2, B3; the live-run kit is ready for B4/E1.
2. Next: B4 readiness drill, then E1 (golden audit); B5 in parallel.
3. Then: E2, E-1/E-2/E-3, B6/B7 (approvals for CI).
4. After evidence: E3 pilots, first CRM connector, pricing.

## 8. Not researched or unverified (gaps in this plan)

Teamleader; Swedish-language forum sentiment; G2 review text (blocked: 403); Spiich's own site; Bolagsverket API terms (CAPTCHA); the AI Act text itself; marketing-law applicability to legal persons; NIX scope; Innovation Norway, Business Finland and CORDIS licence text; whether `web_search` works under Flex.

## 9. Change log

- 2026-10-06 v0.1: first draft from the three research reports.
- 2026-10-06 v0.2: D1-D7 answered; D1, D2, D5 implemented; D4 kit and runbook built; D3, D6, D7 recorded.
