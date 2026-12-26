# E6 — Legitimate-interest assessment for the controller flow

> **DRAFT — NOT LEGAL ADVICE — not reviewed by a qualified professional. identity/08 (E6) requires that review before the first run for any external client.**

> **SCOPE 2026-09-29 — what remains to assess.** Scouts return companies and roles only and no person is looked up (founder decision). The controller flow for named contacts (§3.1 and most of §4–§8) is therefore not in the product at launch. What the reviewer must still assess: incidental processing of names in public pages Phiuto fetches (a 2-day cache; names removed from results), and the visitor's own data (Part C of the notice).

> **ERRATA 2026-09-29 — the operator's OpenAI key.** §13.1 and question 2 analyse a **bring-your-own-key** design. Since ADR-0013 (2026-09-23) every run uses **Phiuto's own** OpenAI account: OpenAI is Phiuto's sub-processor, stored responses sit in **Phiuto's** project, and the controller question those sections ask is closed by the design. §11's and §16's statements that hosted mode "refuses an operator key" are the opposite of the code and are **superseded**. What remains open is the contract (OpenAI DPA, region, retention) — see `docs/security/SUBPROCESSORS.md`. Also new and not modelled here: the **anonymous public scout**, where the recipient of results is any link holder (Phiuto's decision 2026-09-28: companies and roles only, no named people). A third-flow section is still required before launch.

| | |
|---|---|
| **Assessment version** | `E6-0.7-draft` (the id `lawful_basis_ref` would point at — `identity/12` §6.4(2)). 0.2 was 0.1 corrected on the same day after an internal accuracy check against the code. 0.3 was 0.2 corrected that afternoon after a second check (`docs/adr/0012`, the upload-original decision, OpenAI's data-residency conditions, the EDPB's Guidelines 1/2024). **0.4 (2026-09-22)** is 0.3 re-checked against the code after it was finished and adversarially reviewed (spec §15, "Amendments from the adversarial reviews"): every "moving target" and "not yet built" note is replaced by what the code does, or by the gap stated plainly; the per-field table covers both flows (§3.1, §3.2); the questions ADR-0011 leaves open are added (28–31). **0.5 (2026-09-22, later)** is 0.4 corrected after a verification pass against the same code found statements wider than it: what global suppression blocks and what it does not (§10, new limit 11); that cached page bodies are reused for 24 hours only (row 12, §5); the buying group's three cases (row 18); which variables hosted mode refuses (§6, §13.1); what reaches search engines and OpenAI's web-search prompts (rows 23–24, §3.2 P5–P6, §13.2); the Wikidata tier, the raw register file, the fingerprint store, the event ledger, the erasure rate limit and the Fly.io alternative. **0.6 (2026-09-22, evening)** records what the last round of fixes changed, so five statements that were true when written are no longer understatements: `OPENAI_LOG` and the six HTTP proxy variables are now refused at boot (§6, §9, §13.1); a failed run records the exception's type only, not its text (§3.1 row 22, §9, §10 limit 10); an erasure now matches a name written with HTML entities or split by markup (§10 limit 9); a cached page body is kept 2 days, not 14 (row 12, §5); and the plan a seller reads before every run no longer claims local-only storage (§6). **0.7 (2026-09-23)** corrects three statements this document made that the code does not support, found by an audit of the documentation against the code: §9's retention table put **cached register answers in the 2-day class**, a period the sweep has never applied to them — they keep 7 days (`store._REGISTER_CACHE_DAYS`) whatever `PHIUTO_PAYLOAD_RETENTION_DAYS` is set to, so §9 now carries a third retention class; §13.1's second exception to `store=False` said the thorough search was kept "roughly 10 minutes", which is OpenAI's sentence for a background request sent **without** storage — the code sends it with `store=True` on purpose, so the 30-day application-state period applies, in the client's own project; and §3.1 P4 said the headerless-list warning reached "a list of two or more columns", a width test that has been removed because a single column of people's names is the shape the warning exists for. Nobody outside the build has read any version. |
| **Date** | 2026-09-21 · revised 2026-09-22 |
| **Drafted by** | An AI coding agent, from the design spec and the code: written on 2026-09-21, re-checked line by line against `backend/phiuto/` and `backend/tests/` on 2026-09-22. Not a lawyer. |
| **Reviewer** | `[TO FILL: name, firm, date read]` — nobody yet |
| **Controller** | `[TO FILL: legal entity operating the hosted service, registered address, organisation number]` |
| **Decision** | None. This draft proposes positions for a reviewer to confirm, change or reject. |

**How to read this.** Sections 2–3 and 9–13 are statements of fact about the product. They follow
the code as read on 2026-09-22 (`backend/phiuto/`, and the tests in `backend/tests/` that pin each
behaviour), and `docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md` ("the spec")
including its §15 amendments. Where the spec and the code differ, this draft describes the code.
Section 17 says where each claim can be checked. Nothing here has been run against the live
internet or a real key (ADR-0011, "What this does not settle"): what is described is what the code
does against fixtures and mocked HTTP, not a measurement. Sections 4–6
are the three tests of a legitimate-interest assessment. The structure is the EDPB's. Its
Guidelines 1/2024 say *"three cumulative conditions must be fulfilled"* — a legitimate interest
pursued by the controller or a third party, the need to process personal data for it, and that the
data subjects' interests or fundamental rights and freedoms do not take precedence — and that
controllers *"should carefully assess and document whether these three cumulative conditions are
met. This assessment should be done before carrying out the relevant processing operations."*
(version 1.0, adopted 8 October 2024, marked "version for public consultation"; read 2026-09-21 —
§18). The UK ICO names the same three parts purpose, necessity and balancing, and its headings are
used here; the ICO is not the authority for Sweden or the EU. **This draft takes its structure from
the guidelines. It does not claim to have applied their content**: §18 lists the passages a reviewer
will want first. The positions in §4–6 are **ours, not a finding**. Where we do not know
something, the text says so.

`identity/08` says the contact route is "the field most likely to be challenged" and "the field to
assess first, not last". It is first in every table here.

---

## 1. Scope

**In scope — the controller flow.** `identity/08` ("Personal data") and `identity/03` constraint 8:
Phiuto as controller of *public professional information only*, collected from public pages during
a client's run, on legitimate interest.

**Summarised here, detailed elsewhere — the processor flow.** Material a client uploads from its
own records. `identity/13` goal G5 requires E6 to cover both flows, so §12 summarises it; the
terms are `processor-terms.DRAFT.md`.

**Out of scope, because the product does not do them:** sending anything to anyone; consumer data;
anything from behind a login; connected CRM, inbox or network accounts (`identity/08`: Phase 2);
purchased or licensed contact data (Phase 3).

**Not intended, and refused only by a phrase list: recruiting-shaped goals.** `identity/12`
§6.4(9) requires that they are refused at goal compilation. The code refuses them earlier and more
narrowly: it answers 400 (`acceptable_use`) when what the client typed matches
a short list of phrases that ask for people *to hire* — in English "candidate(s) to/for hire",
"find/source candidates", "people to hire", "job seeker(s)", "recruit(ing) for us", "hire for
us", "headhunt"; in Swedish "kandidater att anställa/rekrytera", "hitta/söka
kandidater", "arbetssökande", "jobbsökande", "rekrytera åt/till/för oss", "kandidatsökning",
"headhunta" (`policy.recruiting_refusal`; `test_api_hosted.py`). It is conservative by design:
"we sell recruiting software to HR managers" passes, as it should.
*Narrowed on 2026-12-26:* "talent sourcing" left the list, and an offer (what a client says they sell) is matched only
against "candidate(s) to/for hire", "people to hire", "recruit(ing) for us", "hire for us", "kandidater att
anställa/rekrytera" and "rekrytera åt/till/för oss".
*What it reads was widened on 2026-12-25; before that it was the brief in the start request alone.*
It now reads the brief and the persona titles at run start, the saved ones included; what the client
types at either review pause — the brief, the persona titles, and what they changed in the offer or
the personas; a public scout's offer and personas; and a standing search's brief and persona titles
before each of its runs, which pauses it. The command line checks the brief, the only one of these it
takes. **What it does not cover:** the website and the documents, and what the engine itself read on
the site; search questions and criteria a client writes at a review pause; and a client that
describes a hiring goal in other words. A staffing firm that avoided those
phrases would still get the person-finding that §4 says is not the purpose. Question 25.

**Not covered and needing its own decision:** target geographies beyond the Nordics (§14).

## 2. What the processing is

A client — a company that sells to other companies — signs in, gives its website, optionally
uploads documents and lists, and supplies its own OpenAI API key. A **run** then:

1. reads the client's own site and documents and derives a model of what it sells and to whom;
2. builds a list of candidate companies, cheapest source first (`docs/adr/0010`, `docs/adr/0012`):
   open company data — for Sweden a local index built from the free SCB/Bolagsverket bulk file and
   refreshed every 7 days by the deployment's `register-sync` service (`backend/deploy/docker-compose.yml`,
   `backend/DEPLOY.md` "Scheduled jobs"), for Norway and Finland the national registers' open APIs (Brreg,
   PRH), elsewhere Wikidata — then the operator's self-hosted metasearch, then the model provider's
   web search. Swedish candidates are ordered by whether Arbetsförmedlingen's open job-ads API
   (JobTech JobSearch) shows a live ad for the buyer's role;
3. for each company, fetches pages **the company itself published** — team, management, contact,
   press — and, where the site is silent, dated press that names the role holder;
4. extracts the people those pages name *with a job title*, picks the one whose role matches the
   client's buying group, and records a work contact route **only if the employer printed one**;
5. looks for a second, independent public source naming the same person in the same role — and
   keeps the link to the person's LinkedIn profile where a search result shows one, without
   opening it (§3.1 row 16; on by default, hosted mode included);
6. collects dated public signals about the company — for a Swedish company also from the open
   job-ads API, asked by organisation number;
7. delivers a ranked list of lead dossiers, a visible rejected set, and exports (CSV, JSON, HTML);
8. lets the client mark what happened next (contact, skip, replied, meeting, opportunity, won, lost).

Nothing is sent to the people found. The product drafts an opener; the client rewrites it and
sends it, or does not, from its own systems.

**Data subjects.** People named, with a job title, on a public page of a company in a client's
target market — in practice managers, heads of function and executives. Also, incidentally,
everyone else named on a page the run fetched (§3.1 row 12), and anyone named in a quote,
a signal or a search result the run kept (rows 8, 15, 16, 17).

**Who sees the data.** The client's signed-in users, for their own workspace only. The operator,
through the server's files and the admin CLI. The model provider, through the client's key —
including OpenAI's web search when the free search tier is unavailable (§13.1). The operator's
metasearch service and the search engines behind it, for search queries, some of which name a
person (§13.2). The
hosting provider, which holds everything at rest (§13.4; still a blank). Nobody else: there is no
cross-client sharing of person data, no analytics, no third-party script in the app (spec §5.2,
§10; the content-security policy in `auth.security_headers`).

## 3. Per-field table

"Basis claimed" is what this draft proposes. It is not a finding. "Retention" is what the code does
with its defaults (§9): **"180 days"** means the run's result is emptied by the first sweep after
the run is 180 days old, counted from when it was created, once it has ended; **"2 days"** means a
cached page is deleted by the first sweep after it is 2 days old, counted from when it was
fetched. Sweeps run at boot and every 24 hours in hosted mode, so both are minimums plus up to a
day, plus any time the server was stopped. An operator can change both numbers. "Erasure" says what
`POST /api/erase` and `admin erase` do to the field (§10).

§3.1 is the controller flow — what a run collects about people in public sources. §3.2 is the
processor flow — what a client supplies — summarised here because `identity/13` G5 requires E6 to
cover both; `processor-terms.DRAFT.md` governs it.

### 3.1 Controller flow — people found in public sources

Rows 1–16 keep the numbers earlier versions and the other drafts cite; rows 17–26 were added in
0.4 to make the table complete.

| # | Field | What exactly | Source | Purpose | Basis claimed | Retention as built |
|---|---|---|---|---|---|---|
| 1 | **Work contact route** | An e-mail address on the **employer's own domain** that a fetched page prints. How it is tied to *this* person differs by path, and code checks the tie on only two of the three (`backend/phiuto/people.py`, re-read 2026-09-22): **(a)** the address sits inside the person's own card in the employer's markup — checked by code; **(b)** used only for a person the exploration loop finds on the employer's own site (`people.explore_for_person` → `_observed_email_for`): the address is printed on the page and a part of the person's own name, three letters or longer, occurs in its local part — checked by code, as a substring test; **(c)** on a page with no card grid, a model is asked for the address printed "next to" the person, and code checks only that the returned address is printed *somewhere on that page* and is on the employer's domain — **that it belongs to this person is the model's judgement**. On path (c) a colleague's address, or a generic one (`info@…`), returned by the model would be stored as this person's personal work route: paths (a) and (b) filter generic local parts, (c) does not. People read from the mapped team, about and contact pages get a route by (a) or (c) only; a buying-group member (row 18) always comes from those pages, so its route is from (a) or (c), never (b). Where no personal route is observed, the lead carries the company's generic route instead (row 21) or the delivered fact *not published*. Never guessed, never built from a pattern, never bought, never a private address. The data model has a `phone` kind; no code path read on 2026-09-22 produces one, and the extraction prompt forbids returning phone numbers. | A page the employer published, already fetched in this run | Let the client reach the person through the channel the employer itself opened, instead of guessing an address or buying one | Art. 6(1)(f) — **to be confirmed; assess first** | In the run result: 180 days. The page it was read from: 2 days. Erasure: removed with the person record. |
| 2 | Name | Copied exactly as written on the page | Employer's page; or dated press where the site names nobody | Identify who holds the role | Art. 6(1)(f) — to be confirmed | 180 days |
| 3 | Job title | Copied exactly as written, in the page's language | Same | Decide whether this person owns the problem the client's product solves | Same | 180 days |
| 4 | Employer | Company name and web domain; the link person → employer | Same | A B2B lead is a person *at a company* | Same | 180 days |
| 5 | Role classification | `function` (which of the client's target functions the title belongs to), `seniority` (executive / head / manager / individual / unknown), `relation` (decision-maker, influencer, blocker, sponsor, other). Inferred from the title by code and by a model. | Derived from field 3 | Rank people within a company; choose one | Same. **It is an inference about a person** — see question 6 | 180 days |
| 6 | Evidence record | For every value above: source URL, the verbatim quote, retrieval time, source kind | Generated at fetch | Provenance: the client, the person and the operator can each see where a value came from | Same | 180 days |
| 7 | Corroboration | A flag, plus the evidence record of a second, independent public page (press, event page, annual report) naming the same person. What code checks on that page depends on how it was found (`signals.py`, `research.py`): a page picked from the URLs a search consulted must print both the person's name and the company's (`_corroborate_from_sources`); a page the model names as a mention is re-fetched and checked for the **person's name only** (`check_mention`) — on the free path the model was shown only pages that print the company's name, but on the paid path the page is whatever OpenAI's search proposed, and nothing checks that the company appears on it. The flag is set when the person's evidence spans two "independence groups" (registrable domains; `engine.py`). A **search result for the person's LinkedIn profile** (row 16) is its own group (`linkedin.com`), so it counts as the second source and sets the flag on its own, although the profile is never opened and the record is marked `grounded=False`. | Public pages other than the employer's; a search result (row 16) | Accuracy: do not deliver a stale or wrong role | Same | 180 days. Erasure: removed with the person record. |
| 8 | Dated public signals | Company-level events with a date and a source: hiring for a relevant role, regulatory obligation, funding, leadership change, expansion, product launch, news mention, competitor footprint. Each has a summary and an evidence record whose quote is verbatim page text, re-fetched and grounded, or kept as `verified=False` with no quote. **A signal's summary or quote can name a person** — a leadership change usually does. The Swedish job-ads signal is row 17. | Press, job posts, the company's site | A reason to make contact now | Same, where a person is named | 180 days. Erasure: on a lead of the erased person's employer (same registrable domain) every string that spells the name loses it; on any other company's lead it stays (§10 limit 8). Suppression does not reach signals: a later run can store the name in one again (§10 limit 11). |
| 9 | Person-identification confidence | A number computed in code from corroboration, source quality and recency. A model never produces it. | Derived | Tell the client how sure the identification is, and what limits it | Same | 180 days |
| 10 | Recommended approach and opener draft | Model-written text built only from numbered, verified facts; a proposal the client rewrites | Derived from fields 1–9 and the client's own material | Help the client write something specific and true | Same | 180 days. Erasure: removed whole when the erased person is the lead's person; when they are only in its buying group, every line that spells their name loses it. |
| 11 | Outcome marks | The client's own marks per lead: contact, skip, replied, meeting, opportunity, won, lost — a run id, a lead id, the mark and its time. No name. | Entered by the client | The client's pipeline; feedback into its own seller model | **Unclear which flow this is** — question 7 | **Not swept**: kept when the run's result is emptied (`test_store_hosted.py`), until the workspace is deleted. Exported. |
| 12 | Cached page bodies | The body of every page fetched — its HTML, not only the visible text (`gateway.py` stores `result.html`). **The gateway reuses a stored body for 24 hours after it was fetched** (`Settings.cache_ttl_hours = 24`, which no environment variable sets; `gateway._fresh`); after that, a request for the page fetches it again and replaces the row. Nothing else in the code reads a stored page body — no code reproduces a result from it — so from the end of the first day until the sweep a body is only held, until it is swept, erased or replaced. It is **whatever the page printed**, and whatever else its markup holds: a team page names **everyone on it**, not only the person selected, and if it prints a mobile number beside each name, the numbers are in the cache too. Nothing filters it. The same text, trimmed, is what is sent to OpenAI (§13.1). The same table also caches the *reduced* answers of the Norwegian, Finnish and Wikidata registers (company-level fields only), reused for 7 days — **and kept for 7, not 2** (§9). | The fetched page | Avoid fetching the same page twice within 24 hours (inside one run, or a re-run the same day). The code states no purpose for the second day | Art. 6(1)(f), relying on **short retention** — `identity/12` §6.4(6) says E6 must document this reliance; the 24-hour reuse window bears on it (question 18) | 2 days in the live database; see §9 for the sweep's timing and for backups. Erasure: every cached page of the employer's domain, and every other cached page whose stored HTML contains the full name. A later run by any client fetches and caches the employer's pages again, the erased name included (§10 limit 11). Never exported. |
| 13 | Layout fingerprints | **Removed on 2026-12-26.** Nothing about a page's layout is kept any more: every run reads a page as it is that day (`docs/adr/0009`). A file an earlier version left (`adaptive.sqlite3`) is deleted when its workspace is opened. | — | — | — | Not kept |
| 14 | Erasure hash | SHA-256 over the pepper, the normalised name and the company domain, joined with "\|" (`store._person_hash`). It is a peppered hash, not an HMAC; only the pepper itself is derived from `PHIUTO_SECRET` by HMAC-SHA256 (`control.erasure_pepper_for`). Kept in two places with its creation time: the shared control database's `erasure_global` (no workspace column), and the `erasure_index` of each workspace the erasure was applied in — only the requesting workspace for `POST /api/erase`, every workspace for `admin erase`. §10 says what that and the audit log reveal about who asked. | Created on an erasure request | Make sure no client's run records the erased (name, domain) again as a lead's person or a buying-group member. It does not stop the person's pages being fetched, cached and sent to OpenAI again, or their name being stored again in free text (§10, "Global suppression" and limit 11) | Question 12 | Indefinite. No code path removes a hash. |
| 15 | Playbook and seller-model evidence quotes | Verbatim text, up to 300 characters per quote, from public pages the strategy specialists opened — press, competitor and association pages — stored as evidence in the client's playbook and seller-model versions, and in each run's own copy. **Code refuses a quote from a page that is not the seller's own when it attributes words to a named person** in the two shapes press uses: a capitalised name of two or three words followed by a comma and a job-title word ("Karin Lindqvist, head of…"), or a job-title word directly before such a name ("vd Anna Svensson") (`strategy._PERSON_QUOTE`, applied in `_gate`; the run's playbook then says how many quotes were refused). It is a pattern, and best-effort by its own comment: a name with no title beside it, or beside a title word it does not list, passes. Buying-role evidence stores the job title itself, never the surrounding text (`_add_roles`). | Public pages opened by the strategy stage | Show the client where a playbook claim comes from | Not assessed — questions 9 and 18 | Versions older than 180 days are deleted by the sweep, **except, for each of the seller's sites, the newest seller model and the newest playbook the client approved**, which are kept until the workspace is deleted or a document they were read from is deleted (`Store._forget_document` deletes every version read from that document, the approved ones included); a run's own copy goes with its result. Erasure: every quote and claim that spells the name is removed from every version and every run's copy that exists at the time, matching the name alone (§10); a version saved later is checked only where §10 limit 11 says, and can quote the name again. |
| 16 | Profile link read from a search result | Where the corroboration search (§13.2) returns a `linkedin.com/in/…` result whose displayed text — its title and snippet, case- and accent-folded — contains every part of the person's name (each run of two or more letters) and the first word of three or more letters of the employer's name (`research.profile_from_hits`; a bare URL whose slug looks right is refused): the profile URL, query string cut off (`Person.profile_url`), and the first 240 characters of that displayed text as an evidence record (`source_kind="search_hit"`, `grounded=False`). That text is what the person wrote about themselves on the network, as a search engine shows it. **The profile page is never requested.** On by default (`PHIUTO_LINKEDIN_LOOKUP`, default on); hosted mode does not switch it off. The results come from the operator's metasearch, the one search whose LinkedIn results are kept on purpose — **and, on the paid path, from OpenAI's web search**. That search is told to block the host, but the block is best-effort: it is sent only with the `web_search` tool and only while OpenAI accepts the domain filter. An account that rejects the filter loses it for the rest of the run (`llm._degrade`), and an account that has only `web_search_preview` gets no filter at all (`llm._search_tool_spec`). On the paid path `profile_from_hits` reads OpenAI's citations, with their titles (`llm._hits`, `signals.find_signals`), so a LinkedIn citation whose title holds the name and the employer is stored, and sets the flag of row 7, exactly like a metasearch result. The link is delivered with the lead and is a column of the CSV and HTML exports (`deliver.py`). **The design rationale is `docs/adr/0012`, decision 6**, which presents it as `identity/14` §3.4's `profile.confirm`. That ADR says the link is "**not** a contact route and does not change a lead's class", that it is "disclosed in the plan's personal-data list, erasable with the person, never written to the event ledger, and switchable off (`PHIUTO_LINKEDIN_LOOKUP=0`)" — and its review trigger names this document: "legal review (`identity/08` E6) reaching the profile-link field — it is new personal data and that assessment does not cover it yet". That is still so on 2026-09-22. ADR-0011 ("What this does not settle") records whether hosted mode should default it off until this review as an open founder decision (question 31). The same ADR-0012 says "the default SearXNG profile (ADR-0010) rarely indexes LinkedIn, so in practice the link appears when the operator enables a broader engine profile — ADR-0010's open decision — or through a search provider that returns such results": whether this row collects anything depends on the engines the operator enables (§13.2), which is still open, and on the paid path on whether OpenAI's search applies the block. | A search engine's result page, via the operator's metasearch or, on the paid path, OpenAI's web search — not the employer, not the press | Confirm the role from a second source; give the client the link it would otherwise look up | **Not assessed.** It is outside "pages the employer or the press published", on which the rest of this table rests, and it contradicts the sentence this draft carried in 0.1 ("never any social or professional-network profile"). Question 24. | 180 days, inside the run result. Erasure: removed with the person record. Never written to the event ledger. |
| 17 | **Job-ads signal (Sweden)** | For a company with a Swedish organisation number, the run asks Arbetsförmedlingen's JobSearch API for that employer's live ads about the buyer's job title (`jobs.for_employer`: the ten-digit number and the title, nothing else). If an ad's headline or occupation label matches the buyer's function, the lead gets a `hiring_relevant_role` signal: the ad's headline as the evidence quote, the ad's public Platsbanken URL, its publication date, and the summary "Advertising “<headline>” on Platsbanken — the function you sell to is being staffed" (`signals._job_ad_signal`). **Never read:** the ad's recruiter contacts (`application_contacts`) and its free-text body; an ad whose employer has no ten-digit organisation number (a private person, an unnumbered employer) is skipped (`jobs.JobAds._search`; `test_sweden.py`). A headline is written by the employer and can, rarely, carry a name. The same API is also asked, by job title alone, which employers are hiring (`jobs.hiring_for`) to order the Swedish register's candidates — in memory only. | The Public Employment Service's open API | A dated reason to contact the company now; which companies to look at first | Company-level; Art. 6(1)(f) — to be confirmed — only if a headline names someone | 180 days, inside the run result. Erasure: as row 8. |
| 18 | **Buying group** | Other people at the same company whom a mapped page (team, about, contact) names with a job title, each with the fields of rows 2–6 and, where observed by path (a) or (c) of row 1, a work route. Three cases (`people._select`, `Engine._process_company`): **(i)** a person is selected from the mapped pages — up to five others whose title matches a target role or is a fallback owner's (CEO, founder and the like); **(ii)** the mapped pages select nobody — up to six of the people they named, **whatever their role**, and the lead is `company_only` but still lists them; **(iii)** the mapped pages select nobody and the exploration loop then finds a person, on the site or in press — the same up-to-six group of any role is kept beside that person (only that person is taken out of it, if listed), and the lead is `qualifying` or `unreachable` | The employer's pages | Show the client who else is involved in a purchase | Same as rows 1–7 — **not assessed separately**: these people are collected although the client did not ask for them by role, and in cases (ii) and (iii) whatever their role | 180 days. Erasure: the member is removed from the group; lines of explanation naming them are deleted and other strings of that lead lose the name. |
| 19 | Company record | Per lead and per rejected company: name, domain, website, organisation number, country, town, sector, head-count text, description, where it came from (register, search, the client's list), register name and record URL | Open registers, the company's own site, search | A B2B lead is a company | Company data. **A company named after its owner** is a person's name. The Swedish index, Brreg and PRH skip sole traders; the Wikidata fallback does not filter by legal form (§5); the search tiers cannot tell | 180 days |
| 20 | Rejected set | Every company that was dropped: name, domain, a reason code, the reason in words, the stage, and evidence records (URL, quote) | Derived | Show the client what was dropped and why ("person not publicly identifiable" included) | Company data; the reason or a quote can name a person | 180 days. Erasure: entries of the erased person's employer's domain lose the name. |
| 21 | Company's generic route | The lead-level fallback: a generic address on the company's domain (`info@`, `kontakt@` and the like, from a fixed list) or a contact-page URL (`people._generic_route`) | The employer's pages | Tell the client where the company itself takes enquiries | Not personal as intended; the reviewer may note that a small company's `info@` is one person's inbox | 180 days |
| 22 | The run's event ledger | Per event: kind, a message, counts. Messages are meant to carry company names, statuses and counts, not person values; the text is free and scrubbed for key-shaped strings only (`redact.scrub`). **Corrected 2026-09-22:** a run that stops on an unexpected error used to copy the exception's text verbatim into the run's `error` column, into an `error` event and, with the full traceback, into the app log. An exception's text can quote a value — `server.py`'s own comments note that a validation error quotes the value it refused, "a prospect's name from a stored row, say". `Engine._guarded` now records the exception's **type** only in all three places, and reduces the traceback to its frames, because the event ledger is not erasable. **Where code still writes more:** a seed-search warning carries the first 80 characters of its search angle, which can name customers (`seed.seed_wave`); a `rejected` event names the company, including one excluded by the client (`engine.py`). An erasure adds an `erasure_applied` event with counts to each run it rewrote, and one to a workspace-level ledger | Generated by the run | Show progress; a record of what the run did | n/a if no person value is written; nothing enforces that | Deleted by the sweep with the run's result (180 days). The workspace-level ledger (erasure counts only) is not swept. Erasure rewrites the `error` column but **not** the `error` event, which since 2026-09-22 names the exception's type only, and does not rewrite messages. |
| 23 | Search queries that name a person | To the operator's SearXNG: the corroboration query `"<person name>" "<company name>"` (`research.free_research`); the query that resolves a register company's website, `<company name> <town>` (`discover.py`), which for a company named after its owner is a person's name beside the company's postal town; and the queries a model writes itself through the `search_web` tool of the exploration loop (`people.explore_for_person`) and of the playbook specialists (`strategy.py`), which can name a person. On the paid path, a prompt to OpenAI naming the person and title with its web search attached (`signals.find_signals`), whose queries OpenAI composes (§13.2) | Derived from rows 2–4 and 19 | Find a second source | See §13.2 | Not stored by Phiuto beyond one run's in-memory cache (`websearch.RunSearch`). What SearXNG's own container log holds, and what each upstream engine and OpenAI keep, is outside the application (§13.1–13.2). |
| 24 | Text sent to the model | Page text trimmed per step (§3, "What that list does not cover") — including, after an erasure, the erased person's name on their employer's pages, which is dropped only once the model has answered (§10 limit 11) — the facts an opener is drafted from, the person's name and title as "PERSON TO CORROBORATE", the client's own material, document file names and the "NEVER RETURN" list of §3.2 P5–P6 | Rows 1–23 and the client's material | Extraction, research, drafting | Under the client's key — question 2 | **Not stored by Phiuto** as model input or output: only the extracted values above are. On OpenAI's side, §13.1. |
| 25 | Erasure requests themselves | For `POST /api/erase`: the name and domain are in the request only; the audit row (`person.erased`) carries the workspace id, the user id, the time and counts — never the name (`test_isolation.py`). For a request from the person themselves, whatever the operator keeps outside Phiuto: `backend/DEPLOY.md` tells the operator to keep an erasure log (date, name, domain) so erasures can be re-applied after a restore | The person, or the client | Honour the request; re-apply it after a restore | Question 13 | Audit rows: no code deletes them (`[TO FILL]`, privacy notice A.1). The operator's log: `DEPLOY.md` says to delete entries older than the oldest backup. |
| 26 | Register index (Sweden) | Shared by every workspace, not per client: organisation number, name, postal town, registration date and industry codes of every trading limited company that has not opted out of advertising (§5) | The SCB/Bolagsverket bulk file | The company universe | Company data; the owner-named-company caveat of row 19 | Rebuilt every 7 days; not per workspace, not swept, not in `admin backup` (DEPLOY.md), not reached by erasure (it holds no person as such) |

**Never requested, and never kept as a field.** `backend/phiuto/plan.py` shows the client a list
like this before every run, under the heading of what the run "won't attempt". Read it as limits on
what the product **requests** and on what it **extracts, stores as a field, delivers or exports**.
It is not a statement about what a fetched page contains.

- Nothing behind a login is requested.
- No page on the nine deny-listed hosts (below) is requested.
- No e-mail address is guessed or derived.
- Private e-mail addresses, private or mobile phone numbers, home addresses and anything about a
  person's private life are never extracted, stored as a field, delivered or exported.
- No purchased or licensed contact data.

**What that list does not cover.** The cached page body (row 12, 2 days) and the page text sent
to OpenAI (§13.1) contain **whatever the employer's page printed**. A team page that prints a
mobile number beside each name is cached with those numbers, and is sent to OpenAI with them,
trimmed per step as read on 2026-09-22: 9,000 characters of a page for people extraction
(`people._people_on_page`), 5,000 of each page the exploration loop opens, 2,600 of each of up to
six pages for signal research (`research._PAGE_CHARS`), 7,000 for a quote check
(`signals._verify`). Nothing filters page text before it is cached or put into a prompt. Evidence quotes on signals are
verbatim page text too. Version 0.1 of this draft said these items were "never collected"; that
was wider than what the code enforces. Question 22.

**How the limits are enforced — and how they are not.** The gateway refuses exactly nine hosts —
`linkedin.com`, `facebook.com`, `instagram.com`, `x.com`, `twitter.com`, `tiktok.com`,
`threads.net`, `snapchat.com` and `pinterest.com` — on every hop of every fetch, and the model's
web search is told to block the same nine, best-effort (row 16 says when that filter is not sent).
**No other network is on the list.** A profile page on
a network that is not listed (for example `xing.com`) would be fetched like any other public page,
and a person named on it with a job title could be extracted. That matters as soon as targets lie
outside the Nordics (§14; `identity/08` names DACH on the expansion path). The category "any social
or professional-network profile" is therefore wider than the control. Question 23. Separately,
the code takes one thing *from* a profile without requesting it: row 16. The person schema
(`models.Person`) has no field for anything but name, title, function, seniority, relation, the
evidence records, the corroboration flag, one contact route and that profile link. An e-mail is kept only if it is printed on the fetched page **and** is on the
company's own domain — see row 1 for what that does and does not prove. Every name and title must be found verbatim in the page text or it is
dropped. What does **not** exist, in the spec or the code, is the separate "negative schema after
every extractor" that `identity/12` §6.4(1) describes, and nothing inspects free text (a signal summary,
an opener draft, a cached page) for special-category data. If an employer's page says something
about a person's health, that sentence sits in the page cache like any other.

### 3.2 Processor flow — what a client supplies

The basis is the client's, under `processor-terms.DRAFT.md` (§12 below). "Kept" is what is written
to the workspace's database, decided by `documents.storable_text` and the upload route
(`server._keep_upload`), never the text as extracted. Refusals are answered before anything is
kept. The uploads themselves (P1–P5) are never swept and never searched by an erasure, and the saved
defaults (P9) are never swept; what a run took from them (P6–P8) goes with that run's result at 180 days, and the
seller-model and playbook quotes (P7) are reached by an erasure like any other quote.

| # | Field | What exactly is kept | Retention and deletion |
|---|---|---|---|
| P1 | **Material documents** (DOCX, PPTX, HTML, TXT, MD, JSON) | The extracted text, **whole**, up to 2,000,000 characters. A case study, a testimonial or a staff page names people; nothing removes them. It enters the "understand" stage and the playbook specialists as a page and is sent to OpenAI in their prompts (§13.1). | Until the client deletes the document or the workspace. Not swept. **Not searched by erasure** — on purpose (`store.erase_person_report`: "that is the seller's material"). |
| P2 | **Tables** — CSV, TSV, XLSX uploaded as *material* or *lost deals* | The table **without its people**: columns headed as a name, a contact, an e-mail, a phone or a title are dropped, and so are the columns a CRM names after the person a deal was with ("Champion", "Decision maker", "Signed by"); an e-mail anywhere becomes its domain; a phone number anywhere is removed. **A name inside a sentence stays** ("Reason: Sven said no"). A table kept as material says so in a warning. *Lost deals* are accepted as a table only; any other format is refused (`test_api_hosted.py`). | As P1 |
| P3 | **PDF** — material only | **Refused for every list kind and for lost deals** ("Upload a list as CSV or XLSX — a PDF list cannot have its person columns removed before it is read"). A material PDF: the original is kept at `uploads/<sha256>` (mode 0600) only until its transcript is stored, the document is deleted, or the model has failed on it twice (it is then set aside and the original deleted); it is sent **whole** to OpenAI as inline file data on the client's key; the transcript is then kept whole, as P1. | The original: no time limit while it waits — a run that has no budget left for it leaves it waiting. Not swept, **not in `admin backup`** (`__main__._admin_backup` says so). The transcript: as P1. |
| P4 | **Lists** — customers, targets, exclusions (any accepted format but PDF) | **Company names and domains only**, one per line, at most 5,000. Company and website columns are found by header vocabulary in six languages; person columns are never read; an e-mail contributes its domain only; free-mail domains are dropped. **Without a header row Phiuto recognises, the first column is taken for the companies**, so a single column of people's names is stored verbatim as "companies"; the client is warned that if it holds people they should delete the document and upload it again with a "Company" header (`documents.list_warnings`) — warned, not prevented. **Corrected 2026-09-23:** this row said the warning reached "a list of two or more columns". It no longer has a width test at all — a one-column list pasted out of a CRM is the commonest unlabelled shape there is, and the width test silenced the warning for exactly it. An entry that reads as an instruction to a model is not used (`documents.stored_companies`). | As P1 |
| P5 | Document metadata | The file name as the client gave it (a file name can name a person), kind, type, size, SHA-256, status, provenance, character count, warnings, upload time. **The file name is sent to OpenAI:** it is the title and heading of the page every prompt reads a document as (`documents.document_page`), and a PDF goes to OpenAI under its name, which is also written into the transcription instruction (`documents.transcribe_pdf`) | As P1 |
| P6 | What a run takes from a list | *Targets* and *exclusions* are merged into the run's own options (up to 500 each) and stored in the run row (P8); up to 25 named targets are put into a web-search request that resolves their websites; *customers* become the seller model's named customers — excluded from the search, and the lookalike seed: up to 6 in one search angle, up to 25 in the playbook prompts (`plan.py`, `strategy.py`). **And every seed-search request to OpenAI with web search attached** (`seed.seed_wave`, and the opt-in thorough search `seed.deep_seed`), and the discovery prompts (`discover.py`), carry a line "NEVER RETURN (seller, customers, competitors): …" with up to 40 entries of one combined list, in this order: the seller's name and domain, the named customers (from the site and the uploaded list), the competitors, then the client's exclusions, typed and uploaded (`understand.compile_goal`, `seed._brief`). With many customers the 40 are filled before the exclusions are reached; with few, do-not-contact and open-deal entries go to OpenAI. Company names, not people — unless a company carries a person's name, or a headerless exclusions list held people (P4) (processor terms §5.4). | With the run (P8) and the seller model (P7). **Deleting the document takes its entries out** of every run that chose it — its options, model, goal, plan and playbook, and its result where an entry is a whole value (`Store._forget_document`). Not its event ledger, where a warning or a `rejected` event can name an entry (§3.1 row 22). |
| P7 | Quotes from documents in the seller model and playbook | Verbatim quotes, labelled `seller_document` (`…_transcript` for a PDF); their independence group is `seller`, so **a document can never corroborate a person** (`documents.source_kind_for`, `understand.py`) | Deleting the document deletes every seller-model and playbook version read from it and removes its quotes from every run that chose it (spec §15; `test_understand_documents.py`). Otherwise as row 15 of §3.1. |
| P8 | **Run inputs typed by the client** | The brief (up to 4,000 characters), target list, exclusions, competitors, persona titles, geographies; the goal and plan compiled from them; what the server attached (document ids, the user and workspace ids); the run's error text | **Emptied by the sweep** 180 days after the run: options become `{}`, goal, plan, extras and error are removed; the row keeps its id, dates, status, stage and the client's website (`Store.sweep`; `test_store_hosted.py`). Erasure rewrites the error text only. |
| P9 | **Saved default run options** | The same fields as P8, saved by the client as the workspace's defaults (`PATCH /api/workspace`), in the shared control database (`workspaces.profile_json`) | **Not swept.** Since 2026-12-25 an erasure in that workspace (or `admin erase`) takes the name out of them. Exported with the workspace; deleted with it, zeroed in the file (`secure_delete`). |

## 4. Purpose test

**The purpose.** For a client that sells to businesses: identify, at a company that fits the
client's stated criteria, the person who publicly holds the role that owns the problem the
client's product addresses — with the evidence — so the client can decide whether and how to
approach that person **in their professional capacity**. (As stated, the purpose names one person.
The buying group of §3.1 row 18 widens it to others at the same company, up to six; the people on
a cached page, row 12, are collected incidentally. The reviewer may want the purpose to say so.)

**Whose interests.**

- The client's commercial interest in finding relevant business contacts without buying a
  contact database or doing the research by hand. On the draft position that Phiuto is the
  controller, the client would be the third party whose interest Art. 6(1)(f) refers to. If the
  reviewer answers question 2 with option (b), the client is the controller and this test is the
  client's to make, not Phiuto's.
- The operator's commercial interest in providing that service.
- We do **not** rely on a claimed benefit to the person found ("more relevant outreach"). It may
  be true; we cannot show it.

**Is the interest legitimate?** Recital 47 GDPR says: *"The processing of personal data for direct
marketing purposes may be regarded as carried out for a legitimate interest."* It also says the
existence of a legitimate interest *"would need careful assessment including whether a data subject
can reasonably expect at the time and in the context of the collection of the personal data that
processing for that purpose may take place."* Finding a business contact is preparatory to direct
marketing by the client. Whether it *is* direct marketing by Phiuto, for the purposes of Art. 21(2),
is question 4.

**What the purpose is not.** Not recruiting (`identity/12` §6.4(9) refuses recruiting-shaped goals;
the code refuses a brief or a job title that asks for people to hire, by a phrase list, and nothing
more — §1, §15, question 25). Not building a reusable database of people: person data is per client, never shared
across clients, and expires — except where §9 lists what does not. Not sending.

**Not checked.** Whether unsolicited B2B e-mail to a named employee's work address is lawful in
Sweden, or in any other state a client targets, and on what conditions. That is the client's act,
not Phiuto's, but this product exists to enable it. Question 5. What we did read, on 2026-09-21,
is the EDPB's general statement in Guidelines 1/2024 (version for public consultation), para. 114:
*"under the ePrivacy Directive, the sending of unsolicited communications for purposes of direct
marketing by email, SMS, MMS and other kinds of similar applications can only take place with the
prior consent of the individual recipient. … Therefore, in this context, the processing for direct
marketing purposes may not be based on Article 6(1)(f) GDPR."* Para. 117 adds that controllers
*"should also assess the scope of application of the national rules implementing the ePrivacy
Directive at Member State level, which may occasionally impose consent requirements that go beyond
those laid down in that Directive (e.g., with respect to direct marketing towards
professionals)."* We have not read the ePrivacy Directive or any national implementation, and we
do not know how either passage applies to a named employee's work address. They are quoted so the
reviewer starts from them, not from our summary.

## 5. Necessity test

**Does the processing achieve the purpose?** Yes, to the extent public pages name the role holder.
`identity/08` E2 treats that rate as unmeasured. No live rate is stated here because none has been
measured.

**Could the purpose be achieved without personal data?** Partly. A company with no publicly
identifiable role holder is delivered as `company_only`. But the client's next step would then be
to find the person by hand or buy the name from a contact database — more processing of the same
person's data by parties with wider datasets, not less.

**Could it be achieved less intrusively?**

| Alternative | Why it was not chosen | What the reviewer might say |
|---|---|---|
| Deliver the role, not the name | The client then looks the name up on the same page. The processing moves; it does not shrink. | Might still be preferable: Phiuto would hold no names. |
| Deliver the name, never a contact route | The client then guesses an address or buys one. The observed route is the least intrusive form of a contact route: only what the employer chose to print. | The contact route is the field most likely to be challenged (`identity/08`). If it cannot be justified, it goes — before the first external run. |
| Do not store results | The client needs the pipeline to work the leads and mark outcomes. | Shorter retention is the lever; 180 days is a default nobody has justified with data (question 9). |
| Do not cache page bodies | Within 24 hours a cached body saves a second request to the target site and the client's money: the gateway reuses it for that long and no longer (row 12). After 24 hours nothing in the code reads it, so the 2-day period is **not** a re-fetch compromise, and the code gives no reason for keeping it past the reuse window. | The cache holds people who were never selected (row 12); since 2026-09-22 for 2 days, of which only the first has a use in code. Question 18. |
| Read professional-network profiles to confirm a role | `identity/08` permits it "within platform terms". The product never *requests* a profile page (`docs/adr/0009` decision 5): nobody has determined what those terms allow. It does read what a **search result** shows about a LinkedIn profile (row 16), by default. | On fetching: stricter than the identity docs. On row 16: not stricter, and not assessed — question 24. |

**Minimisation, as built.** Only people a page names *with a job title*, as staff of that company —
the extraction prompt excludes customers quoted in testimonials, guest authors and other firms'
board members. Only the role owner and the buying group reach the result (row 18 says how large
the group can be). Uploaded lists lose their person columns at ingestion, and a PDF is refused for
every list kind, because it cannot be reduced before it is read (§3.2 P3–P4). A playbook quote that
attributes words to a named person is refused (row 15). Register lookups in Norway and Finland
request limited companies only (Brreg: AS, ASA, NUF; PRH: Oy, checked again on our side). The
Wikidata fallback is filtered by industry, country and an official website, **not by legal form**,
so it can return any item that has those properties. All three read company-level fields only;
officers, contact e-mail and phone on a register record are ignored, and the raw response is not
stored — only the reduced answer is cached, reused for 7 days and swept by the same sweep as the page
cache but on its own, longer clock (§9) (`docs/adr/0010`, `backend/phiuto/registers.py`).

**The Swedish register** is not a lookup but a local index, built from the SCB/Bolagsverket bulk
file by the deployment's weekly `register-sync` service and shared by every workspace
(`docs/adr/0012`, `backend/phiuto/registers_se.py`, re-read 2026-09-22). The personal-data boundary is at ingestion:
sole traders are skipped — legal form 10, where, in the code's words, "the identity number is a
*personnummer* and the name is a person's name" — and only limited companies (legal forms 41, 42,
43, 49) that are trading are written. What is written is the organisation number, the name, the
postal town, the registration date and the industry codes; `c/o` and street lines, which can name a
person, are not. The raw download, which holds every sole trader in Sweden — personal identity
number and name — together with the opted-out companies and every address line, is written whole
to the shared data volume (`<data dir>/scb_bulkfil.zip`) at each weekly sync and deleted when
indexing ends, whether it succeeded or not (`registers_se.sync`). The deletion is an ordinary
unlink, which does not overwrite the file's blocks on disk; if the sync is killed before it can
delete the file, `register-sync.py` removes it at its next start. The index holds no person as such. **What that does
not remove:** a limited company can be named after its owner, and the name is kept.

**The open job-ads API** (`backend/phiuto/jobs.py`; §3.1 row 17): an ad names a recruiter
(`application_contacts`), and its free-text body often names more people. Neither is read. The
code reads the headline, the occupation label, the publication date, the employer's name and
organisation number and the ad's public URL, and skips an ad whose employer has no ten-digit
organisation number. Of those, the headline, the URL and the date are stored, in the signal.

## 6. Balancing test

**Nature of the data.** Name, job title, employer and a work address — professional, not private,
and published by the employer or the press with the evident aim that outsiders can find the right
person. One field does not fit that description: the profile link and search-result text of row
16, which come from neither. No special categories are sought. No children: the data subjects hold
job titles at companies. What is *sought* is not all that is *held*: the page cache holds
whatever a fetched page printed (§3).

**Reasonable expectations.** A person whose employer lists them on a team page with a title and a
work address can expect to be contacted about their job by people outside the company. Whether they
expect a third-party service to collect that listing, classify their seniority and role in a buying
group, and hold it for 180 days for a paying client is less clear. **They are not told** (§7). We
think this is the weakest point of the assessment.

**Likely impact.** Bounded by what the product cannot do: it sends nothing, extracts and
delivers no private details (the page cache can still contain what a page printed — §3), does not
track anyone over time (`identity/08`: watch goals are Phase 1, not built), and
does not share person data between clients. The realistic harm is an unwanted but relevant sales
e-mail at work, from a client, and the person not knowing how the client found them. A second
harm is inaccuracy: a stale title delivered as current. The safeguards against it are verbatim
grounding, the corroboration dial and retention limits; there is **no rectification flow** (§8).

**Scale.** One run is capped at 50 leads (spec §5.4: `n_leads` 1–50) and a workspace at 20 runs a
day by default. Those are service limits, not privacy limits; the page cache holds more people than
the results do.

**Safeguards in the code, as read on 2026-09-22.**

| Safeguard | What it does | Where |
|---|---|---|
| Grounding | A name, title or address not found verbatim on a page *we* fetched is dropped. A model cannot introduce a person. | spec §1(6), §7; `htmltext.py` |
| Provenance | Every value carries its URL, quote and retrieval time, visible to the client and exportable. A person who asks "where did you get this" can be answered exactly. | `models.Evidence` |
| Observed, never derived | The contact-route rule in row 1. Every stored address was printed on a fetched page and is on the employer's domain; *whose* address it is, is checked by code on two of the three paths and proposed by a model on the third. | `identity/08`; `people.py` |
| Source limits | A deny-list of nine hosts at the gateway, on every redirect hop (no other network is listed — §3); `robots.txt` obeyed; nothing behind a login. The product's own User-Agent names Phiuto and says it respects `robots.txt`; it carries the operator's contact URL **only when `PHIUTO_CONTACT_URL` is set** (`docs/legal/README.md` step 9) — the variable is optional and the service starts without it. An operator who sets `PHIUTO_USER_AGENT` replaces that string with their own, and nothing checks what it says (`tenancy.hosted_user_agent`). | spec §4, §5.5; `gateway.py`, `tenancy.production_user_agent`, `hosting.load_hosting` |
| Advertising opt-outs honoured — Sweden's register only | A company that SCB's file marks as having declined advertising (`Reklamsparrtyp = 2`) is never written to the local index, so the register tier cannot propose it; if the column ever disappears from the file, the sync refuses to build an index. The ADR's reason: "A lead list is direct marketing; this is a condition of using SCB's register for it." On the file of 2026-09-21 the module records 4,139 opted-out companies among 657,505 trading limited companies. **Limits:** it is a company-level block in one country's register; nothing consults it on the other two tiers, so the same company can still arrive through the metasearch or the model provider's web search; it is as fresh as the last sync — the deployment's `register-sync` service refreshes the index every 7 days and reports itself unhealthy once the index is more than 9 days old, but the web application itself neither runs the sync nor refuses to use a stale index (`backend/DEPLOY.md` "Scheduled jobs", residual risk 11), and the Fly.io alternative has no such service at all (§9); no opt-out register for individuals, and none for any other country, is consulted. Question 26. | `docs/adr/0012` decision 3, read in code: `registers_se.build_index`; `backend/deploy/register-sync.py` |
| **Hosted mode cannot enable evasion** | The service refuses to start if `PHIUTO_STEALTH` or `PHIUTO_PROXIES` is set, and the per-run settings force stealth off. A site that refuses automated clients is reported as blocked, not circumvented. It also refuses to start with an operator `OPENAI_API_KEY` or any of the twelve other variables listed in `hosting._OPENAI_ENV` — `OPENAI_BASE_URL`, `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`, `OPENAI_ADMIN_KEY`, `OPENAI_CUSTOM_HEADERS`, `OPENAI_WEBHOOK_SECRET`, `OPENAI_API_TYPE`, `OPENAI_API_VERSION`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_AD_TOKEN`, `OPENAI_LOG` — so no run can be billed to the operator or sent to another endpoint through them. `python -m phiuto serve` runs these checks before it starts. **`OPENAI_LOG` joined the list on 2026-09-22** (0.6): the installed SDK reads it by itself (`openai/_utils/_logs.py`), and at `debug` it logs every request's options at DEBUG level — the prompt included, so page text and people's names — into the container log, which neither the sweep nor an erasure reaches (§9). **The same day, the six proxy variables the HTTP library honours by default** (`HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY` and their lower-case spellings) **became their own refusal**: httpx trusts the environment, so one of them would put an operator-chosen endpoint inside every client's OpenAI request and every page fetch. Egress is controlled at the network layer instead, which does not sit inside the TLS session. | spec §4; `hosting.load_hosting` (`_OPENAI_ENV`, `_PROXY_ENV`); `__main__._serve` |
| Recruiting-shaped briefs refused — by a phrase list | A run whose brief or persona titles ask for people to hire is refused with a 400 before anything starts, and so is such an edit at a review pause. Only what the client typed, only those phrases (§1). | `policy.recruiting_refusal`; `test_api_hosted.py`, `test_watch.py` |
| Playbook quotes that attribute words to a named person refused | A pattern, not a judgement (§3.1 row 15) | `strategy._PERSON_QUOTE`, `_gate`; `test_strategy.py` |
| Deleted means gone from the file | Each workspace's `phiuto.sqlite3` and the shared `control.sqlite3` run with `secure_delete`, and an erasure or a sweep folds the write-ahead log back afterwards, so an erased or swept value is not left in free pages — or in a backup taken afterwards (`test_store_hosted.py` checks the bytes of the files and of a backup). **Not covered:** a deleted workspace, whose directory is removed (`shutil.rmtree` in `Workspaces.delete`), not overwritten — its files' blocks stay on the disk until reused. The same holds for the raw register file (§5) | `store.py`, `control.py`, `tenancy.py` |
| Visible rejected set | Companies that were dropped, and why, are shown — including "person not publicly identifiable". The product does not pressure itself to name someone. | spec §1(6) |
| No sending | There is no send path and no "sent" state. | `identity/03` constraint 9 |
| Tenant isolation by file | One directory and one SQLite file per client workspace; no route accepts a workspace id; a foreign id is a 404. A test builds the cross-tenant matrix by walking the route table, so a new route with an id fails it until someone has said what a stranger's request to it gets. | spec §3, §5.2; `test_isolation.py` |
| Retention sweep | §9. | `Store.sweep`, `Runs.sweep_all` |
| Erasure with global suppression | §10 — suppression blocks a new person or buying-group record, and in part the name in what a run stores; not fetching (limit 11). At most 6 a minute and 50 a day per workspace through the API, counted in memory, so each restart of the service starts every workspace's count again (`auth.RateLimiter`: "gone on restart"); `admin erase` is unlimited. | `Store.erase_person_report`; `auth.AMENDED_RATE_LIMITS`, `RateLimiter` |
| Operator audit log holds identifiers and counts only | Never a person's values; the actor is a user id or `operator`, never an e-mail address (`test_isolation.py` checks that no erased name reaches it). What the identifiers still reveal about erasures is in §10. | `ControlPlane.audit` |
| Models do not score, and the gates are code — with one exception | Scores, confidence and routing are computed in code, and a name or title a model returns is dropped unless it is verbatim on the page. The exception is row 1 path (c): *which* printed address belongs to a person is a model's proposal, and code checks only that the address is on the page and on the employer's domain. | `identity/12` R5; `docs/adr/0009`; `people.py` |

**Safeguards the identity docs describe that the code does not have.** A `personal_data_notice` per lead
(`identity/12` §6.4(7)); exports that tag personal fields by basis and retention (`identity/12`
§4.11). The plan-preview statement is no longer among them: it said "Stored locally in
`backend/var/` only", untrue when hosted, and on 2026-09-22 it became "Stored only in this
workspace's own database, on the machine running Phiuto, and sent to your OpenAI account as part
of the page text a step reads" — true in both modes, and it now names the transfer to the model
provider, which the old sentence did not (`backend/phiuto/plan.py`).

**Our draft position.** For name, title, employer, evidence and corroboration, sourced as described,
the balance plausibly favours the processing **if** the transparency question (§7) gets an answer
the reviewer accepts and the objection route (§8) is staffed. For the work contact route the same
holds only because of the observed-never-derived rule; we would not defend a derived address. For
the role classification (row 5) and the cache of unselected people (row 12) we are less
sure and ask the reviewer directly. **This paragraph is an opinion by non-lawyers and decides
nothing.**

## 7. Transparency — what is open

`identity/06` lists this as an open legal question and `identity/08` requires E6 to answer it:
*whether and when the person must be informed.* The identity docs do **not** answer it. Their only
hook is a `personal_data_notice` per lead, which the code does not build.

What the product does today: **it informs nobody.** There is a privacy notice draft
(`privacy-notice.DRAFT.md`) intended for a public URL, reachable from the crawler's User-Agent
string when the operator sets `PHIUTO_CONTACT_URL`, and linked from the sign-up screen when the
operator sets `PHIUTO_PRIVACY_URL` (https only; `hosting.load_hosting`). A person who never looks
at a server log will never see it. Nothing the client exports carries a notice.

Art. 14 GDPR ("Information to be provided where personal data have not been obtained from the
data subject") sets, in paragraph 3, the time limits: *"within a reasonable period after obtaining
the personal data, but at the latest within one month"*; *"if the personal data are to be used for
communication with the data subject, at the latest at the time of the first communication to that
data subject"*; *"if a disclosure to another recipient is envisaged, at the latest when the
personal data are first disclosed."* Paragraph 5(b) has an exception where *"the provision of such
information proves impossible or would involve a disproportionate effort"*. We do not know
whether that exception is available here, and we do not assume it.

Options we can see, none chosen:

1. Phiuto notifies each person itself, at the work address it observed. The product has no
   mechanism for this — the hosted app sends no e-mail of any kind (spec §5.1) — it sits badly
   with a positioning built on never sending, and it is not possible where no route was published.
2. The client's first message carries the notice (source of the data, Phiuto's identity, the
   right to object, the contact address). The product could put that text into every opener draft
   and every export. Phiuto cannot make a client keep it there.
3. Rely on Art. 14(5)(b) plus a public notice, short retention and the suppression list.
4. Some combination, differing for people with and without an observed route.

Question 1 asks the reviewer to choose.

## 8. Data-subject rights — what exists and what does not

| Right | What exists | What does not |
|---|---|---|
| Objection / erasure | The erasure primitive (§10). A client can trigger it for its own workspace (the Report tab, `POST /api/erase`); the operator can trigger it for every workspace (`admin erase --name … --domain …`, which also writes the global hash first, so it holds even where no workspace has the person yet). | **No self-service channel for the person.** `POST /api/erase` needs a signed-in client. A person in the results has no account. Their route is the contact address in the privacy notice, then a human running `admin erase`. Nothing sets a response time; `identity/12` §6.4(6) targets one working day. |
| Access | Nothing purpose-built. The operator would have to search every workspace database by hand; no `admin` command finds a person. A client can export its own workspace (`GET /api/workspace/export`), which holds everything it has on a person except the page cache. | A search-by-person operator command. Question 10. |
| Rectification | Nothing. The practical answer today is erase-and-suppress, which also prevents a corrected re-collection. | A way to correct rather than delete. |
| Restriction, portability | Nothing. | — |
| Identity check before erasure | None. An erasure request needs only a name and a company domain. A false request has two effects: clients lose a lead, and a **permanent** entry goes into the global suppression list, so no client's run records that name at that domain again as a person or buying-group member (§10 says what suppression does not stop). No code path removes an entry. What bounds a client's misuse is a rate limit: 6 erasures a minute and 50 a day per workspace through the API (spec §15; `test_api_hosted.py`). The limiter keeps its counts in memory and loses them on restart (`auth.RateLimiter`), so each restart gives every workspace a fresh 50; the operator's `admin erase` has no limit. We think that is acceptable; the reviewer may not (question 28). | A way to undo a mistaken or malicious erasure. |

`identity/` is silent on access, objection and rectification for data subjects. Silence is not
permission.

## 9. Retention, as built

Two numbers are operator-configurable in `backend/phiuto/hosting.py`; a third is a constant in the
store and is **not** configurable:

| Class | Default | Env var | What it covers |
|---|---|---|---|
| Run results (person-bearing) | **180 days** | `PHIUTO_RETENTION_DAYS` | Everything a run stored except its row's id, dates, status, stage and website: leads, people, routes, evidence, signals, opener drafts, the rejected set, the run's seller model and playbook, its goal, plan, options, extras, error text and event ledger — and the workspace's stored seller-model and playbook versions of the same age, except the newest approved one of each for each of the seller's sites |
| Cached page bodies (may contain people) | **2 days** | `PHIUTO_PAYLOAD_RETENTION_DAYS` | The HTML of fetched pages. The code reuses one for 24 hours; for the rest of the period nothing reads it (§3.1 row 12) |
| Cached register answers (company data) | **7 days**, and never less | none — `store._REGISTER_CACHE_DAYS`, a constant | The reduced Norwegian, Finnish and Wikidata responses cached in the same table as page bodies, kept apart by their `application/json` content type. They are reused for 7 days (`registers._CACHE_DAYS`), so the sweep deletes them at `max(payload_retention_days, 7)` days — **lowering `PHIUTO_PAYLOAD_RETENTION_DAYS` does not shorten this**. *Corrected 2026-09-23: this table showed register answers inside the 2-day class, a retention the sweep has never applied to them.* |

In hosted mode the sweep runs at boot and then every 24 hours (`server._lifespan`,
`_sweep_daily`); `admin sweep` runs it on demand. *Changed 2026-12-25:* in local mode the same daily pass
clears cached pages, cached assessments and what a provenance row quoted from a page, at the periods above, and leaves
results, versions, marks and memory to `admin sweep` (`test_lifecycle.py`). **The periods are therefore not exact maxima:** a row can outlive its
period by up to a day between sweeps, and nothing is swept while the server is stopped. A
workspace whose database cannot be opened is skipped, logged by its id, and tried again at the next
sweep (spec §15). The same daily pass deletes expired sessions, invitations and reset links from
the control database (`ControlPlane.purge_expired`).

What `Store.sweep` does, as read on 2026-09-22:

- a cached page whose fetch time is older than the page-body period is deleted — but a cached
  **register** answer in the same table (content type `application/json`) only once it is older
  than `max(page-body period, 7 days)`, so it keeps its week however short the page period is set;
- a run that has **ended** (done, failed, cancelled or interrupted) and was **created** longer
  ago than the results period is emptied: `result_json`, `model_json`, `strategy_json`,
  `goal_json`, `plan_json`, `extras_json` and `error` are set to nothing and `options_json` to
  `{}` — so the client's brief, target list and exclusions go too — and its event ledger is
  deleted. A run still marked in progress is not swept; the boot reconcile closes every such row
  as `interrupted`, so it is swept at a later pass;
- stored seller-model and playbook versions older than the results period are deleted,
  **except, for each of the seller's sites, the newest seller model and the newest playbook the
  client approved** (the client's own work, per the code's comment).

**What a swept run keeps.** Its row stays, so the client's history still shows that a run
happened: id, creation and update time, status, stage, and the client's website
(`test_store_hosted.py` checks that a name planted in the brief, the error text and the result is
gone). The outcome marks against its leads also stay (§3.1 row 11).

**Backups are outside the sweep.** The periods above apply to the live databases. `admin backup`
copies the control database and every workspace database through SQLite's online backup — cached
page bodies and run results included — and checks each copy's integrity; it does **not** copy PDF
originals waiting under `uploads/` (`__main__._admin_backup` says so on every run). No sweep reaches a copy. The control database it copies holds the users' e-mail
addresses, password hashes, the hashes of session, invitation and reset tokens, the saved default
run options and the audit rows, so a backup keeps an account's data after the account or its
workspace is deleted. An operator backup holds the same data until the backup itself
is deleted: `[TO FILL: backup retention]`. `backend/DEPLOY.md` (re-read 2026-09-22) calls 14 daily
copies "a reasonable start" and tells the operator to put the number in the privacy notice. That
is advice to whoever deploys; the application neither schedules nor prunes backups. What
`secure_delete` does buy (§6): a backup taken *after* an erasure or a sweep does not carry the
removed values in free pages.

**The Fly.io alternative differs.** Everything in this draft describes the compose deployment
(`backend/deploy/docker-compose.yml`). `backend/deploy/fly.toml` — marked untested in its own
header — is the documented alternative, and it changes four things: (1) it switches on Fly's
**scheduled snapshots of the whole `/data` volume, kept 30 days** (`snapshot_retention = 30`,
`scheduled_snapshots = true`), so a provider-side copy also holds what `admin backup` leaves out —
PDF originals under `uploads/` and, if one is taken mid-sync, the raw register file of §5 — and no sweep or erasure reaches a snapshot; (2) it runs no `register-sync`,
so the Swedish index, and the advertising opt-outs it honours, go stale or the tier is unavailable
unless someone runs the sync by hand (its "UNKNOWN ON FLY 7"); (3) it runs no SearXNG, so every
search goes to OpenAI's web search on the client's key (§13.1, and row 16's best-effort block);
(4) the container's output goes to Fly's log service, whose retention we have not checked. If the
operator deploys on Fly, §6, §9 and §13 must be re-read for it.

**Not swept** — the reviewer should assume these are kept until the client deletes them or the
workspace: outcome marks (lead id and mark; no name); everything in §3.2 but P8 — the text of
uploaded documents, the original of a material PDF still waiting for transcription (no time
limit), the saved default run options; for each of the seller's sites, the newest approved seller
model and playbook, with whatever quotes they hold (§3.1 row 15; the seller model quotes the seller's
own pages, testimonials with names in them included), until the workspace or a document they were
read from is deleted; the workspace-level erasure ledger (counts only); the
erasure hashes, in the workspace and in the control database (kept indefinitely on purpose); the
operator audit log (kept after workspace deletion on purpose — identifiers and counts only; no code
deletes an audit row). While a run is younger than 180 days its event log is kept; as read on
2026-09-22 its messages carry company names, statuses and counts, not person values, but the
column is free text and nothing enforces that.

**Also outside the sweep: logs.** The app and the proxy run without access logs. The app's own
warning-level log can still carry the URL of a page it failed to fetch and that failure's text
(`gateway.py`: "browser tier failed for <url>: …"), and a team-page URL can contain a name. Two
things that used to reach it no longer do, both since 2026-09-22: a run stopping on an unexpected
error now writes the exception's **type** only — in the stored error, in the event and in the log,
whose traceback is reduced to its frames (§3.1 row 22) — and `OPENAI_LOG=debug`, which would have
written every prompt there, is refused at boot (§6). `backend/DEPLOY.md` says to treat
`docker compose logs app` as personal data. The compose file rotates container logs at 10 MB × 5
per service, and SearXNG's at 1 MB × 1 "because queries describe a client's market"
(`backend/deploy/docker-compose.yml`); they are deleted with the container. Neither the sweep nor
an erasure reaches them (question 30).

**Difference from `identity/12` §6.4(5):** three classes there — days for person pages and their
model I/O, months for person observations, *long* for company data. The code has two numbers, and
company data inside a run result expires with it. Model I/O is not stored by Phiuto at all, so
there is nothing to retain or sweep on Phiuto's side; on OpenAI's side see §13.

**Neither default has an evidence base.** 180 days was chosen as "months". A B2B sales cycle may
justify it; we have not measured one. For page bodies the code itself gives even the 2 days no use
after the first 24 hours (§3.1 row 12).

## 10. Erasure, as built

One primitive (`Store.erase_person_report`), two entry points, as read on 2026-09-22 and pinned by
`test_store_hosted.py`, `test_isolation.py`, `test_cli.py` and `test_understand_documents.py`:

- **`POST /api/erase`** (a signed-in client; name + company domain; 6 a minute and 50 a day per
  workspace, counted in memory and reset by a restart — §8). It runs on its own connection, off the event loop, in the caller's workspace:
  1. the peppered hash goes into the workspace's `erasure_index` first — from then on every
     result snapshot a live run writes is checked against it on the way in (`Store.update_run` →
     `_without_erased`): a person or buying-group entry the index names is removed, together with
     the lines and strings **of that same lead** that spell the name, so a run in progress cannot
     bring the person back as a person record. What else a run stores is checked on the way in
     too — its seller model and playbook (its own copies and new stored versions), goal, plan,
     options, error text, progress log and search record — but the index holds only hashes, so a
     name is found only where the run has written about the company the person was erased at (a
     version is also checked at the seller's site and the sites it names). A run that is going in
     the process making the erasure, or starts in it before the erasure returns, is handed the
     name itself, in memory only: what it writes from then on is cleared, and it does not put a
     page naming the person back into the cache. A search in another process is handed nothing
     (limit 11);
  2. (removed on 2026-12-26: no page layout is kept, so there is nothing to drop;)
  3. the page cache loses every page of the company's domain, **and** every other cached page — a
     press article — whose stored HTML contains the person's full name;
  4. every stored seller-model and playbook version loses each quote and claim that spells the
     name, wherever it was read — matched on the name alone, not the domain, so a same-named
     person elsewhere is over-erased, which the spec accepts as the safe side;
  5. every run: in its result, the person record goes (the lead becomes `company_only`, the
     approach and opener are removed, a gap `person_erased_on_request` is added) or the person
     leaves the buying group; a line of "why", "why not" or "what would raise confidence" on a lead
     of that company that spells the name is **deleted** from its list; and **every other string
     stored about that company** that spells the name — a signal's summary or quote, a rejected
     company's reason or evidence on that domain — has the name replaced by "[erased on request]"
     (the whole string when the name cannot be cut out cleanly). The run's error text
     loses the name too, and so do the run's own copies of the seller model and playbook, as in
     step 4. Each run rewritten gets an `erasure_applied` event with counts;
  6. a workspace-level `erasure_applied` event records the counts, including how many versions
     were rewritten, even when nothing matched;
  7. the write-ahead log is folded back, so the removed values do not linger in it;
  8. the audit log gets a `person.erased` row with the counts.

  Since 2026-12-25 the hash goes to the control database's **global** index straight after step 1, the
  workspace's saved default run options are rewritten with the rest, and the erasure is noted as started (hash and
  domain) until it has finished, so that one which died is reported and can be filed again.
- **`admin erase --name … --domain …`** (the operator): writes the global hash first, then applies
  steps 1–7 to **every** workspace — a workspace whose database cannot be read is skipped and
  named, and the command exits 1 — and writes one audit row with the totals and no workspace id.
  If a search is going in a workspace, in the running server or a terminal, it says **NOT
  finished**, names the workspace and exits 1: it has to be run again once that search has ended.
  `POST /api/erase` likewise answers with `searches_going`, and notes in the workspace's ledger,
  when a search run by another process (`phiuto run`, `watch run-due`: local mode) is going.

**Global suppression — what it blocks, and what it does not.** The global index lives in the
shared control database, holds a hash and its creation time, and has no workspace column
(`identity/12:349`; `test_control.py` pins the two columns). Every workspace consults it — and its
own index — at the three places a person record is made (`people.py`: a person read from a card
grid, one the model read from a mapped page, one the exploration loop found), and on every result
snapshot a run writes (step 1); if the lookup itself fails, the error stops the collection rather
than letting the name through (`Store.is_erased` fails closed). **So no client's run records an
erased (name, domain) again as a lead's person or a buying-group member. That is all it blocks
at collection; what a run stores is checked again as it is written, in part (step 1, limit 11).**
The check comes after the page has been fetched and after the model has read it: a later run by
any client fetches the employer's pages again and caches them for 2 days with the name in them
(`gateway.fetch` caches every page it fetches), and — unless a page is a card grid that code
reads by itself — sends its text, name included, to OpenAI in the `page.find_people` prompt; the
person is dropped only when the model's answer comes back.
Free text — a signal's summary or quote (`signals.find_signals`), a line of "why", a rejected
company's evidence, a playbook or seller-model quote the person-quote pattern lets through
(`strategy._gate`, row 15) — is checked only where step 1 says, so a later run can still store the
name again in some of it (limit 11). The pepper is derived from
`PHIUTO_SECRET` and is not stored beside the hashes, so a copy of the database alone does not let
anyone test a name against it. After a secret rotation, hashes made under a secret listed in
`PHIUTO_SECRET_PREVIOUS` are still recognised (`hosting.previous_secrets`; `test_lifecycle.py`).

**Who asked is recorded in the global table itself, and recoverable three further ways.** The
global index is `erasure_global(hash, created_at, workspace_id)` (`control.py`, schema and
`ControlPlane.add_erasure_hash`): the row names the workspace that filed the suppression, and
`workspace_id` is empty when the operator filed it themselves with `admin erase`, which belongs to
no workspace. The insert is `INSERT OR IGNORE`, so the row keeps the **first** asker — a second
workspace erasing the same person cannot take an existing suppression's attribution over. This is a
**deliberate departure from `identity/12:349`**, decided with `docs/adr/0011` and not an oversight:
an entry in this index blanks a person in every *other* workspace, so it may not be anonymous. The
operator can read it (`admin erasures [--workspace <id>] [--limit N]`) and lift it
(`admin unerase <hash>`, which deletes only the index entry and writes an `erasure.removed` audit
row against the workspace the suppression was attributed to). The hashes are peppered and the
pepper is derived from `PHIUTO_SECRET`, never stored beside them, so the column attributes a
suppression to a client without naming the person.

The column is not the only route, and it is not the durable one: a lifted row takes its
attribution with it, and hashes written before the column existed carry none (the migration in
`ControlPlane._migrate` back-fills them as empty — attributed to nobody, which is what was in fact
recorded). For those, who asked is **still recoverable three ways** — (1) and (2) after the row is
gone, all three while it is there but unattributed.
(1) A client-initiated erasure writes the same hash, with its creation time, to the
requesting workspace's own `erasure_index`, so the operator — or anyone holding a backup — can tell
which client asked by matching hashes, for as long as that workspace or a backup of it exists;
(2) the audit log records a `person.erased` row with the requesting workspace's id, the user's id,
the time to the second and the counts, and **audit rows survive the deletion of the workspace**;
(3) the global row's creation time is written in the same request, moments before that audit row,
so matching the two times ties a global hash to the workspace that asked — in the live control
database, after that workspace is gone. None of this gives anyone the *name*: that needs the pepper and a
guess. Neither the column nor these three routes is compatible with "no tenant attribution" as
`identity/12:349` means it — the column by decision, the three by consequence. Question 12.

**Limits the reviewer should know.**

1. **A client-initiated erasure removes stored values in that client's workspace only.** Other
   clients' existing results keep the person until those results expire or the operator runs
   `admin erase`. Suppression of *future person records* is global either way (limit 11 says what
   it does not cover) — which also means one client can stop every other client's runs from
   finding a person (ADR-0011, "How far one
   client's erasure reaches"; question 28). Requests from the person themselves should therefore
   always go through `admin erase`.
2. **The key is (name, company web domain).** `identity/12` specifies (name, organisation number)
   with a version-pinned normaliser. The same person at a new employer, under a different spelling,
   or at a company reached through a second domain, is not suppressed.
3. **Rotating `PHIUTO_SECRET`.** With the old secret listed in `PHIUTO_SECRET_PREVIOUS`, every
   earlier hash is still recognised; without it every hash is orphaned and nothing can re-derive a
   person from a hash, so the erasures must be re-applied from the operator's own log of requests —
   itself a record of names (`backend/DEPLOY.md` "Rotating `PHIUTO_SECRET`"). Question 13.
4. **Backups.** `admin backup` copies every workspace database. A backup from before an erasure
   still holds the person until that backup is deleted (§9). `backend/DEPLOY.md` says a restore
   "resurrects every person erased since" the backup, and tells the operator to keep its own log of
   erasure requests outside Phiuto and re-run `admin erase` for each after a restore. It also
   states a gap: an erasure a **client** made in the lost window cannot be replayed, because
   nothing records whom it concerned — the audit row says that a workspace erased someone, not
   whom. That log is a list of names — question 13.
5. **Exports already downloaded** by a client are outside Phiuto's reach.
6. **The client's OpenAI account** is outside Phiuto's reach (§13).
7. **Uploaded documents are not searched**, on purpose (the code's comment: "that is the seller's
   material, and taking a name out of it is the seller's decision"). A client's case study that
   names the person keeps naming them until the client deletes it (§3.2 P1). Seller-model and
   playbook versions *are* searched (step 4), including the quotes they took from documents.
8. **What a run stored about another company is not rewritten.** The result's strings are cut only
   on leads and rejected entries of the erased person's employer's domain. A signal or quote on a
   different company's lead that names the person — an article about their former employer, a
   customer's press release — keeps the name until the result expires. So do the result's gap
   report and the run's extras (neither of which is meant to hold a person). **Corrected 2026-12-26:** the run's
   options (brief, target list, exclusions), goal, plan, event messages and record of sources are searched and lose
   the name since 2026-12-25.
9. **Name matching is by form, not by person.** A name is compared after case, runs of whitespace,
   Unicode form, apostrophes, dashes and invisible characters are normalised; a Swedish genitive ("Karins"), a Finnish
   case ending, either name first (of a name of eight letters or more), the name with or without its accents (whichever
   way it was filed), and an e-mail or web address that spells it are caught, in what is stored and in what is written
   later (since 2026-12-26, by one rule, `named.py`). An address that runs a name together ("erikaberg@") does not say
   whether it is Erik Åberg's or Erika Berg's: it goes for both. A request that shows more than the name (a number, an
   address, brackets, a title behind a comma) is refused, because it would erase nobody; a title or a company that only
   stands beside the name ("inköpschef Karin Lindqvist") cannot be told from one, and the answer then says that nothing
   stored named the person. A person record that gives more names than were filed ("Eva Karin Maria Lindqvist" for Karin
   Lindqvist) is taken for the same person at that company, which can remove a namesake there too. **Corrected
   2026-09-22:** a cached page is now matched twice — on its stored HTML, and on the text a reader
   sees, with tags removed and HTML entities resolved — so `<strong>Gunnar</strong> Påhittsson` and
   `P&aring;hittsson` are caught. What is still missed is a page that prints the person
   *differently*: initials, a middle name, another transliteration, or the name written together with a word beside it
   (as Arabic and Hebrew write "and", and as Thai, Khmer, Burmese, Chinese and Japanese write everything: there a name
   of more than six letters is found only between spaces or marks). Such a page is not purged
   unless it is on the employer's domain, and it expires at 2 days.
10. **Not reached at all:** the container logs (§9), the `error` event of a run that failed (§3.1 row 22 — which
    since 2026-09-22 holds the exception's type and nothing it quoted),
    SearXNG's and OpenAI's own records (§13), and the page cache and results of any workspace other
    than the caller's (limit 1). ADR-0011 leaves the logs as a decision for this review
    (question 30).
11. **Suppression does not reach pages, and reaches free text only in part.** **Corrected
    2026-12-25.** After an erasure, any client's later run that looks at the employer fetches its
    pages again, keeps them in the 2-day cache and — except for a card grid that code reads by
    itself — sends their text to OpenAI, the erased name included. What the run then stores is
    checked against the index (step 1), which holds one-way hashes and so finds a name only where
    the run has written about the employer: a testimonial or news item that quotes the person can
    still be stored by a run that has written nothing about the employer, in its result, its seller
    model and playbook and new stored versions of either, and what a result says about **another**
    company is not searched for the name. Matching is by form (limit 9). A search in another
    process than the one making the erasure — the server's searches while the operator runs
    `admin erase`, or `phiuto run` and `watch run-due` while the server erases — works from copies
    read before it and can write the name back. The erasure then says it is not finished (step 1's
    entry points above) and has to be made again after that search has ended; nothing repeats it
    by itself. A further erasure request removes what steps 3–5 reach, only in the workspaces it
    is applied in (limit 8 is what they leave). Questions 12 and 28.

## 11. Security of the controller-flow data

Per-client SQLite files under one directory per workspace (mode 0700), the control database
owner-readable only; `secure_delete` on every connection to the workspace and control databases;
session cookies that are `Secure`,
`HttpOnly`, `SameSite=Lax` and `__Host-` prefixed, with a 14-day sliding expiry and a 90-day
absolute lifetime; session, invitation and reset tokens stored only as an HMAC; passwords hashed
with scrypt on a bounded thread pool; host allow-list, custom-header CSRF check with `Origin` and
`Sec-Fetch-Site`, per-scope rate limits that fail closed, and security headers on every response
(`server.Guards`, `auth.py`; spec §5.1–5.2, §15). A cross-tenant test walks every route
(`test_isolation.py`); a canary-key test checks that a client's key is absent from disk, every
response, the event stream, the exports, the audit log and debug logs (`test_byok.py`). The
deployment files specify one app container, a non-root user and a read-only root filesystem
(`backend/deploy/docker-compose.yml`), and `backend/DEPLOY.md` requires host firewall rules that
drop container egress to private and metadata ranges (`backend/deploy/egress-firewall.sh`; spec
§5.5, §13) — those are instructions to whoever deploys, not something the application can enforce.
None of this has been penetration-tested.
**Not present:** encryption at rest inside the application — no vetted cipher is available under
the dependency freeze (spec §1, §3). Disk encryption is whatever the hosting provider gives.
`identity/12` requires EU hosting for data at rest; `DEPLOY.md` tells the operator to create the
server in an EU region and nothing in code enforces it. The provider is `[TO FILL]`.

## 12. The processor flow, in brief

Clients upload documents (decks, one-pagers, case studies, pricing) and lists (customers, targets,
exclusions, lost deals), and type a brief and lists into the run options. `identity/08`: such
material "may name people, processed under the seller's basis". The code narrows this (§3.2 has
the field-by-field detail):

- from an uploaded **list**, only company names and domains are kept; person columns are never
  read, an e-mail address is reduced to its domain and free-mail domains are dropped (P4);
- a **table** — lost deals, or any CSV, TSV or XLSX uploaded as material — is kept without its
  labelled person columns, its e-mail local parts and its phone numbers (P2);
- a **PDF is refused for every list kind and for lost deals**, because nothing can be read from
  it before a model has transcribed it, so it could not be reduced first (P3; spec §7 as amended;
  `test_api_hosted.py`). This closed the exception earlier versions of this draft described — a
  list uploaded as a PDF held whole and sent whole to OpenAI;
- **documents** keep their extracted text whole; a case study can name a person (P1);
- the original file is discarded as soon as extraction returns, except a material PDF waiting for
  transcription, kept on disk (mode 0600) until its transcript is stored, the document is deleted,
  or the model has failed on it twice (P3; `test_api_hosted.py`, `test_golden_hosted.py`);
- PDFs are transcribed by a model on the client's key, inline, so nothing is left in the client's
  OpenAI file store;
- evidence from a document is labelled `seller_document` and can never corroborate a person (P7);
- deleting a document deletes what was derived from it (P6, P7).

What still carries a person's name from the processor flow into places the client may not expect:
the text of a material document or PDF, whole, in prompts to OpenAI; a name typed into a sentence
of a lost-deals table; a headerless list whose first column held people (warned, not prevented);
and the brief or target list the client typed (P8, P9); the file name of every document, in each
prompt that reads it and with each PDF sent for transcription (P5); and entries of the customers
and exclusions lists in the "NEVER RETURN" line of every seed-search prompt (P6). Question 27.

`identity/12` §3.1 has each list record its lawful basis and each person row carry
`seller_basis:<list_id>`. The code has no per-upload basis attestation; the basis is covered once,
by the terms accepted at sign-up. Question 15.

## 13. Recipients and international transfers

### 13.1 OpenAI, through the client's key — the BYOK question

Every model call in a hosted run is made with **the client's** OpenAI API key, under **the
client's** agreement with OpenAI. The operator's environment must not contain an OpenAI key at
all, nor any of the twelve other SDK variables `hosting._OPENAI_ENV` lists — `OPENAI_LOG` among
them since 2026-09-22 — nor any of the six HTTP proxy variables (§6); the service refuses to start
if it does (`hosting.load_hosting`; `test_byok.py` also checks that an operator key in hand-built
settings is never used for a client's run).

What is sent (§3.1 row 24): trimmed page text (which names people — after an erasure, the erased
person too, §10 limit 11), the person's name and title when a second source is sought, the facts
used to draft an opener, search instructions — with up to 40 names of the seller, its customers,
its competitors and the client's exclusions (§3.2 P6) — the client's own material and the file
names of its documents, and uploaded material PDFs as inline file data, each PDF whole. When the
free search tier is unavailable, the prompt that asks for a second source goes out with OpenAI's
web search attached, so the queries that tool composes — which we neither choose nor see — can
carry the person's name to OpenAI's search. A PDF list is no longer possible (§12).

What we read in OpenAI's Data Processing Addendum (v.010126, read in full on 2026-09-21): it is
"between the customer identified above ('Customer') and OpenAI OpCo, LLC … unless Customer is
based within a European Economic Area country or Switzerland, in which case it is entered into
with OpenAI Ireland Ltd." §1.1: *"OpenAI acts as a Data Processor on the Customer's behalf."*
§2.4: OpenAI redirects data-subject requests to the Customer. §3.3: the Customer "is responsible
for certain configurations … (e.g., retention periods, deletion, etc.)". §4.1: where OpenAI
Ireland transfers EEA data outside the EEA it does so under standard contractual clauses or an
adequacy decision. Under BYOK **"Customer" is Phiuto's client. Phiuto is not a party.**

Three more passages of the same DPA bear on the question below. Version 0.1 of this draft left
them out.

- **§3.1, "Notices and authorizations":** *"Customer represents, warrants and covenants that it has
  provided all necessary notices, and has and shall maintain throughout the Term all necessary
  rights, consents and authorizations, to the extent required under Data Protection Laws, to
  provide the Customer Data to OpenAI and to authorize OpenAI to process Customer Data in
  connection with the Agreement, including this DPA."* Under BYOK the Customer is the client, and
  the data is the names and titles **Phiuto** selected from public pages. §7 of this draft says of
  those people that the product "informs nobody". So the client gives OpenAI a warranty about
  notices for data it did not choose, concerning people nobody has notified. Whether the words "to
  the extent required under Data Protection Laws" save that warranty depends on the answer to
  question 1.
- **§6, definitions:** *"'Customer Data' means Personal Data processed by OpenAI on behalf of
  Customer to provide the Services."* The DPA treats everything that arrives under the client's key
  as processed on the client's behalf.
- **Schedule 1 §8.1:** *"Module Two (Controller to Processor) of the SCCs apply when Customer is a
  Data Controller and OpenAI is processing Customer Data as a Data Processor. Module Three
  (Processor to Sub-Processor) of the SCCs apply when Customer is a Data Processor and OpenAI is
  processing Customer Data as a sub-processor."* The heading of §8 limits it to "the transfer of UK
  Data under Section 4.2", so it does not govern EEA data. It is cited for what it shows: the DPA
  contemplates the Customer as a controller or as a processor, and nowhere as a bystander to
  someone else's controllership. That is what option (a) below would make the client.

> **The question, stated once and plainly (question 2).** `identity/08` says Phiuto is the
> *controller* of public professional data. The "Revisit trigger" cell of that row reads, in full:
> *"Never for the controller stance. The processor flow was added 2026-09-08 (`13` §2); widening it
> again needs a legal finding"*. The words "needs a legal finding" belong to the processor flow.
> The controller stance is locked as "Never". Under BYOK that data passes through a processor
> **engaged and contracted by the client**, under a DPA Phiuto has not signed and cannot enforce.
> For that processing, who is the controller and who is the processor?
>
> - (a) Phiuto remains controller, and OpenAI is… whose processor? Phiuto has no Art. 28 contract
>   with it. OpenAI's DPA would still treat the data as processed on the *client's* behalf, under
>   the client's §3.1 warranty, and has no role for a Customer that is neither controller nor
>   processor (Schedule 1 §8.1, above).
> - (b) The client is the controller of run person data — it defines the purpose (its own
>   prospecting), supplies the means (its key, its OpenAI project, its budget), and receives the
>   output — and Phiuto is its processor, with OpenAI a processor the controller engaged directly.
>   This would overturn a decision `identity/08` marks "Never" — not one it leaves open to a legal
>   finding — and would move the LIA to the client.
> - (c) Joint controllers, with an Art. 26 arrangement.
> - (d) Something else.
>
> The spec records this as departure (b) in its §12 and leaves it open. **Nothing in the product
> should be read as having answered it.** The answer changes who owes the Art. 14 notice, who
> answers data-subject requests, and whether this document is Phiuto's assessment or a template
> for the client's.

Retention on OpenAI's side, from the data-controls page read on 2026-09-21
(https://developers.openai.com/api/docs/guides/your-data):

- *"data sent to the OpenAI API is not used to train or improve OpenAI models (unless you
  explicitly opt in to share data with us)"* — the opt-in is the client's setting, not Phiuto's.
- Application state: *"the Responses API has a 30 day Application State retention period by
  default, or when the `store` parameter is set to `true`."* **Phiuto sends requests with
  `store=False`** — run calls, PDF transcriptions and the key check — so nothing from them is kept
  as application state in the client's project (`llm.OpenAILLM`, `keycheck.py`, re-read
  2026-09-23; `test_llm_contract.py`). **Two exceptions, and the second is deliberate, not a
  fallback** — the reviewer should read both:
  (1) if an account rejects the stateless tool loop, the run falls back to stored state
  (`store=True`) for **every request that follows in that run**, not only the tool loop; (2) the
  opt-in "Thorough search" uses background mode, and **that request is deliberately sent with
  `store=True`** — a background response is read back by id after it completes, and only a stored
  response can be retrieved. OpenAI says *"Background mode stores response data to disk for roughly
  10 minutes to enable polling"* and *"If `store` is omitted or set to `false` for a background
  request, the response is deleted after the temporary polling period."* **Corrected 2026-09-23:**
  earlier versions of this assessment, the privacy notice and the key disclosure told the reviewer
  and the client that the thorough search is kept "for roughly 10 minutes". That is the sentence
  for an *unstored* background request. Because the code sets `store=True` (`llm.OpenAILLM._create`,
  read 2026-09-23), the second quoted sentence does not apply and the ordinary 30-day application
  state retention above does: the response sits in the **client's own** OpenAI project until the
  default period elapses or the client deletes it. The reviewer should treat exception (2) as a
  30-day retention, not a 10-minute one.
- Abuse monitoring: *"By default, abuse monitoring logs are generated for all API feature usage
  and retained for up to 30 days, unless longer retention is required by law, or is reasonably
  necessary to protect our services or any third party from harm."* They *"may contain certain
  customer content, such as prompts and responses, as well as metadata derived from that customer
  content, such as classifier outputs."* `store=False` does not change this. **Thirty days is
  OpenAI's default, not a ceiling:** the sentence reserves longer retention, and Phiuto can neither
  shorten it nor verify it. Exclusion requires Zero Data Retention or
  Modified Abuse Monitoring, which *"are subject to prior approval by OpenAI"* — on the client's
  organisation, not Phiuto's. Most small clients will not have it.
- File inputs (an uploaded PDF): *"Image and file inputs are scanned for CSAM content upon
  submission"* and a flagged file is retained for review regardless of other settings.
- Region: data residency is not something a client can simply switch on. The same page says:
  *"Contact our sales team to see if you're eligible for using data residency controls."* It says:
  *"Data residency endpoints are charged a 10% uplift for models released on or after March 5,
  2026, that are eligible for data residency."* And in its table of regions the row "Europe (EEA +
  Switzerland)", `eu.api.openai.com`, has "Yes\*\*" in the column "MAM or ZDR required", with the
  footnote *"\*\* Requires Zero Data Retention, Modified Abuse Monitoring, Eyes Off, or Safety
  Retention."* — controls which, as quoted above, need OpenAI's prior approval. Where residency is
  enabled, the region is chosen per project, on the client's side. The page also says *"Cannot set
  background=True in EU region"*. The code has **no per-workspace endpoint setting**, and hosted
  mode refuses to start with `OPENAI_BASE_URL` set, so every hosted call goes to OpenAI's default
  endpoint. A client with an EU-residency project is an untested case. Question 14.

So: after a run, prompts naming people may sit in OpenAI's abuse-monitoring logs under the
client's account — by default for up to 30 days, and for longer where OpenAI considers it required
by law or necessary to protect its services or a third party — in a location determined by the
client's OpenAI project, outside Phiuto's erasure primitive. Nobody at Phiuto can see those logs
or confirm when an entry is gone. `identity/12` §6.4(4) says "every model call's I/O … is erasable".
Under BYOK that cannot be guaranteed by Phiuto.

Hosted requests also carry a `safety_identifier`, so OpenAI can act on one abusive end user rather
than the whole key (OpenAI: safety identifiers *"reduce the chance that one user's misuse disrupts
access for your broader organization"* —
https://developers.openai.com/api/docs/guides/safety-best-practices, read 2026-09-21). As built:
the first 64 hex characters of SHA-256 over the workspace id and the user id
(`tenancy.safety_identifier`), set by the run supervisor for every hosted run and by the transcribe
route for an on-demand PDF transcription; not sent with the key check; dropped for the rest of a
run if OpenAI rejects the parameter (`llm._degrade`). It is not salted — anyone holding the two ids
can compute it — and it is about the client's user, not about people in results (privacy notice
A.1).

### 13.2 The operator's metasearch and the engines behind it

`docs/adr/0010`: the corroboration query "sends a person's name and employer to the operator's own
SearXNG and onward to its engines". The query is `"<person name>" "<company name>"`
(`research.free_research`). **It is not the only query that can carry a name.** Per company, the
signal research also sends `"<company name>"` and `"<company name>" <signal focus>`; resolving the
website of a company from a register sends `<company name> <town>` (`discover.py`), which for a
company named after its owner is that person's name beside the company's postal town; and the
exploration loop (`people.explore_for_person`) and the playbook specialists (`strategy.py`) give
the model a `search_web` tool whose queries the model writes, so a query can name a person the
model is looking for or has read about. The discovery tier's own queries are sector and market
queries. Which engines receive them is set in `backend/searxng/settings.yml`,
re-read 2026-09-22: an allow-list (`keep_only`) whose active "Profile A" is Wikipedia, Wikidata,
Wikinews and Mwmbl; Marginalia and Brave's Search API are listed but stay off until the operator
adds an API key for each; "Profile B" — DuckDuckGo, Brave, Startpage, Qwant, Mojeek, Google, Bing
and their news engines, read through their result pages, which the file says "is against those
engines' terms of service" — is commented out, and turning it on is recorded there as a founder
decision like `PHIUTO_STEALTH`. Each enabled engine is a recipient of these queries;
where each is, and what it keeps, we have not checked. SearXNG's container log is capped at 1 MB
(§9); whether it writes query text, we have not checked. Question 16. The corroboration query is
the one whose LinkedIn results are kept and read (§3.1 row 16).

### 13.3 Target websites and registers

Target websites receive ordinary HTTP requests with the operator's User-Agent. No personal data is
sent to them. The open-data sources (`docs/adr/0010`, `docs/adr/0012`; code re-read 2026-09-22) are
reached outside the fetch gateway, by clients bound to fixed hosts that follow no redirects
(`apiclient.py`; `registers_se.download`), and none of them is sent anything about a person:

| Source | What is sent to it | What is read from it |
|---|---|---|
| Norway — Brønnøysund register API (`data.brreg.no`) | Industry-class and head-count filters; company forms AS, ASA, NUF only — never ENK, a sole proprietorship | Company-level fields. Officers, contact e-mail and phone on a record are ignored; the raw response is not stored |
| Finland — PRH/YTJ open-data API (`avoindata.prh.fi`) | An industry class and the company form OY | The same. The form is checked again on our side |
| Wikidata (`query.wikidata.org`, `www.wikidata.org`) — the fallback elsewhere | Industry terms and a country code, as a query | Company name, official website, head-count where Wikidata has one |
| Sweden — the SCB/Bolagsverket bulk file (`vardefulla-datamangder.bolagsverket.se`) | One fixed URL, downloaded whole by the deployment's `register-sync` service every 7 days. No query, so nothing about any client or person | Limited companies only; §5 says what is written to the local index and what never is |
| Sweden — Arbetsförmedlingen's JobSearch API (`jobsearch.api.jobtechdev.se`) | The buyer's job title (for example "Hållbarhetschef"), and per company the organisation number of a limited company taken from the register index | Headline, occupation, date, employer name and number, the ad's URL. Never the recruiter contacts or the ad body. §3.1 row 17 says what is stored |

The operator's contact (`PHIUTO_CONTACT`), when set, travels in the User-Agent sent to these
services; unset, the User-Agent says "no contact configured" (`config.open_data_user_agent`).

### 13.4 The hosting provider

`[TO FILL: provider, region, the agreement in place]`. It holds everything at rest.

## 14. Geography

`identity/08`: first market Sweden, Nordic targets; non-Swedish jurisdictions explicitly out of
scope for Phase 0. `identity/12`: `jurisdiction="SE"`, legal persons only. The hosted app accepts
any client website and any target geography — nothing in code restricts either (re-checked
2026-09-22); the playbook raises an unstated geography as an open question rather than assume
Sweden, and the spec lists "geography beyond the Nordics" as departure (i) for E6 to rule on. This
draft analyses no national law — not Sweden's, not anyone's. Question 3.

## 15. Where the spec and the code differ from the identity docs

| Topic | `identity/` says | The spec and the code do (2026-09-22) | Effect on this assessment |
|---|---|---|---|
| Model provider | Phiuto's processor under a DPA with SCCs, recorded per run (`12` §6.4(4)) | The client's key, agreement and DPA (spec §12(b)) | §13.1; question 2 |
| Provider | "Claude primary" (`13` §2) | OpenAI only | Transfers analysis is OpenAI-specific |
| Geography | Sweden / Nordics (`08`) | Any (spec §12(i)) | §14; question 3 |
| Processor agreement | "signed at onboarding" (`08`) | Click-through at sign-up; version, time and an audit row recorded (spec §5.1) | Question 15 |
| Profiles | Read "within platform terms" to confirm a role (`08`); `profile.confirm` (`14` §3.4) | Never requested (`docs/adr/0009`). A LinkedIn profile's **search result** is read and its link stored (row 16), by decision 6 of `docs/adr/0012`, whose own review trigger says this assessment "does not cover it yet"; on by default in hosted mode (ADR-0011) | Stricter on fetching; row 16 is not assessed — questions 24 and 31 |
| Company universe | `register.enumerate`: companies by SNI × size × region, from a shared register source (`14` §3.2; `12`) | Free open data: the SCB/Bolagsverket bulk file with advertising opt-outs and sole traders left out at ingestion; Brreg; PRH; Wikidata; the open job-ads API (`docs/adr/0010`, `docs/adr/0012`) | §5, §6, §13.3; question 26 |
| Erasure key | (name, organisation number), normaliser-pinned (`12` §6.4(6)) | (name, company domain) | §10 limit 2 |
| Erasure reach | Observations, roles, leads, drafts, list rows, exports, model I/O, person pages (`12` §6.4(6)) | The caller's workspace: results (person, buying group, and every string about that company), error text, the runs' and the stored seller-model and playbook versions, cached pages of the domain or naming the person, saved defaults. Not: uploaded documents, run options, other companies' leads, the ledger, logs, backups, other clients' workspaces unless `admin erase`. Suppression afterwards: new person and buying-group records, and the name in what a run stores where it has written about the employer — not re-fetching, re-caching or prompts | §10, limits 1 and 4–11 |
| Erasure target | One working day, verifiable from the ledger | `erasure_applied` events and a `person.erased` audit row, with counts; no time target | §8 |
| Erasure attribution | The global index carries no tenant attribution (`12:349`) | **Departed from, deliberately** (`docs/adr/0011`): the global table is `erasure_global(hash, created_at, workspace_id)` — empty for the operator's own `admin erase`, `INSERT OR IGNORE` so the first asker is kept — because an entry blanks a person in every other workspace and so may not be anonymous; the operator reads it with `admin erasures` and lifts it with `admin unerase`. After a row is lifted, the requesting workspace's own index, the audit row and the matching timestamps still attribute it | §10; question 12 |
| Retention classes | Days / months / long | 2 days (page bodies) / 7 days (cached register answers, company data) / 180 days (run results) | §9 |
| Lawful basis per observation | `lawful_basis_ref` → E6 version on each observation (`12` §6.4(2)) | Not described; the plan shows a basis statement per run | Question 8 |
| Per-lead notice; tagged exports | Yes (`12` §6.4(7), §4.11) | Not described | §6, §7 |
| Negative schema after extraction | Yes (`12` §6.4(1)) | Not described; the gates in §3 instead | §3 |
| Recruiting-shaped goals refused | Yes, at goal compilation (`12` §6.4(9)) | A phrase list on what the client types — brief, persona titles, edits at a review pause (spec §7 "Acceptable use"; `policy.recruiting_refusal`); not at compilation, and not a hiring goal put in other words | §1, §4; question 25 |
| Hosting | EU for data at rest (`13` §2) | Recommended in `DEPLOY.md`, not enforced | §11 |
| Ledger | No event carries a value, name, title or model text (`12` R6) | The operator audit log follows this; a run's event log has a free-text message, scrubbed for secrets only | §9 |
| Tenant secrets | None before Phase 2 (`12` §6.2) | The client's OpenAI key, never stored (spec §3, §5.3) | `byok-disclosure.md` |
| Evasion | Off by founder decision, switchable (`docs/adr/0009`) | Unreachable when hosted | Stricter |

## 16. QUESTIONS FOR THE REVIEWER

1. **Transparency (Art. 14).** Must the people in results be informed? By whom, when, and how?
   Is Art. 14(5)(b) available? Would a notice line in the client's first message, plus a public
   notice, be enough? Does the answer differ for people with no observed contact route?
2. **Roles under BYOK.** When public-professional data passes through the **client's** OpenAI
   account, who is controller and who is processor for that processing — §13.1 options (a)–(d)?
   If the client is the controller, is this LIA the client's to make? And whatever the answer:
   under BYOK the client gives OpenAI the DPA §3.1 warranty ("has provided all necessary notices
   … to the extent required under Data Protection Laws") for run person data that Phiuto selected.
   Can a client truthfully give it while no Art. 14 notice is given to anyone (question 1)? Must
   the client be told, before it accepts, that it is giving it?
3. **Geography.** Which target jurisdictions does E6 cover? Must the product restrict target
   geography until more are assessed?
4. **Direct marketing.** Is Phiuto's processing "for direct marketing purposes" under Art. 21(2)–(3),
   making the right to object absolute? We have built as if it were.
5. **The client's outreach.** What must a client be told, or contractually bound to, about
   national rules on unsolicited B2B messages to named employees? We have verified none of them.
6. **Role classification.** Is inferring seniority and buying-group role from a job title
   "profiling"? Does it change the balance?
7. **Outcome marks.** Whose data are they — the client's as controller (its own sales records,
   Phiuto as processor), or Phiuto's?
8. **Basis per field in code.** Is a per-run statement of basis enough, or must each stored value
   carry a reference to the E6 version, as `identity/12` specifies?
9. **Retention.** Are 180 days for results and 2 days for page bodies defensible? What evidence
   would justify them? Should company data and person data expire separately? What backup
   retention is acceptable, given that backups hold the same data and no sweep reaches them? Since
   0.3 the sweep also clears the brief, the lists, the goal, the plan and the error text, and ages
   out seller-model and playbook versions (§9). What it keeps with no expiry: for each of the
   seller's sites, the newest approved seller model and playbook, with any name their quotes hold
   (row 15: the person-quote pattern gates only quotes a playbook takes from others' pages);
   uploaded documents and the saved default run options (§3.2 P1–P5, P9); outcome marks; audit rows. Must
   any of those expire?
10. **Access requests.** Is the absence of a search-by-person tool acceptable at design-partner
    scale, or must it exist before launch?
11. **The work contact route.** Is the observed-never-derived rule sufficient to justify the field?
    Its three paths are not equally strong (row 1). Two are checked by code: (a) the address is in
    the person's own card in the employer's markup; (b) a part of the person's name, three letters
    or longer, occurs in the local part — a substring test, so "anna" would match `susanna@`. The
    third, (c), is a model's proposal: code checks that the address is on the page and on the
    employer's domain, not that it is this person's, and does not filter `info@`-style addresses.
    Is (c) acceptable at all? Is (b) too loose?
12. **The suppression list.** What is the basis for keeping a hash of an erased person's name
    indefinitely? Is (name, domain) an adequate key? And attribution: `identity/12:349` wants no
    record of which client asked. The global table has none, but the requesting workspace's own
    index, the `person.erased` audit row (which outlives the workspace) and the matching
    timestamps together say which client asked, and when (§10). Is that acceptable, or must the
    audit row, the timestamps or the workspace copy change? And reach: as built, suppression stops
    a new person or buying-group record, and takes the name out of what a run stores only where the
    run has written about the employer (§10, limit 11). After an objection, any client's later
    run still fetches the person's employer's pages, caches them for 2 days and, unless code reads a
    page as a card grid, sends its text, name included, to OpenAI; and it can still store the name
    where the check cannot tell it is theirs. Is that enough to honour an objection under Art. 21, or must
    suppression also filter page text before it is cached or sent, and free text before it is
    stored?
13. **Keeping erasure requests.** `PHIUTO_SECRET_PREVIOUS` now keeps hashes recognised across a
    rotation. But a restore from backup, or a rotation done without it, can only be repaired from
    the operator's own log of requests (name, domain, date), which `backend/DEPLOY.md` prescribes.
    Is a retained list of erased names acceptable, how should it be held, and for how long?
14. **OpenAI-side retention.** Abuse-monitoring logs — by OpenAI's statement up to 30 days by
    default, longer where OpenAI considers it required by law or necessary to protect its services
    or a third party — under the client's account, outside the erasure primitive and not
    verifiable by Phiuto: acceptable if disclosed in those words? Must clients be required to
    use an EU-residency project or to hold Zero Data Retention? Neither is a choice a client can
    make alone: OpenAI's page makes data residency a matter of eligibility ("Contact our sales
    team…"), marks the Europe region as requiring Zero Data Retention, Modified Abuse Monitoring,
    Eyes Off or Safety Retention, and makes those controls "subject to prior approval by OpenAI"
    (§13.1). Most small clients will have none of them. If the answer to this question is "yes",
    it rules those clients out.
15. **The processor flow.** Is a click-through acceptance "a processor agreement signed at
    onboarding"? Is one acceptance at sign-up enough, or is a lawful-basis attestation needed per
    upload, given that documents (not lists) may name people?
16. **Search engines as recipients.** Is sending name-plus-employer queries to third-party search
    engines, via the operator's metasearch, acceptable? Does it need disclosure in the notice? The
    corroboration query is not the only one: an owner-named company's name and town, and queries a
    model writes itself, can also carry a name (§13.2).
17. **Re-acceptance.** When the terms change, existing clients are not prompted to accept again
    (`docs/legal/README.md`). Must that exist before launch?
18. **The cache of unselected people.** Is reliance on short retention, as `identity/12` proposes,
    enough for people who appear on a fetched page but in no result? The code reuses a cached body
    for 24 hours only and reads it for nothing after that (row 12). The period was 14 days when this
    question was first written; on 2026-09-22 it was brought down to **2 days**, which is the reuse
    window plus the sweep's own daily interval. Is that short enough, or must a page that named
    somebody be dropped as soon as the run that fetched it ends?
    For playbook
    evidence quotes (row 15) the code now does three things: refuses a quote that attributes words
    to a named person by pattern, ages versions out at 180 days except the newest approved ones,
    and lets erasure reach every version by the name alone. Is a pattern enough as the gate, given
    that a name without a title beside it passes? And the buying group (row 18): people collected
    beside the one the client asked for — up to six of any role when the mapped pages select
    nobody, kept beside the person the exploration loop then finds, if it finds one. Does the same
    reliance on the 180-day period cover them?
19. **Special categories by accident.** A fetched page or a model-written summary may contain
    them. Is "not sought, not extracted, expires in 14/180 days" enough?
20. **DPIA.** Does this processing require a data-protection impact assessment before launch?
21. **OpenAI's terms on sharing a key.** See `docs/legal/README.md` step 3. We could not read the
    Services Agreement.
22. **Private details inside page text.** No private number or address is ever extracted or
    delivered, but the page cache and the prompts sent to OpenAI hold whatever the
    employer's page printed, mobile numbers included (§3). Must page text be stripped of
    phone-like strings (and anything else) before it is cached or put into a prompt? Is "never
    extracted, stored as a field, delivered or exported" an acceptable thing to tell a data
    subject, in place of "never collected"?
23. **Networks that are not on the deny-list.** Nine hosts are refused; no other network is
    (§3). A profile page on `xing.com`, or on any network not listed, would be fetched like any
    other public page. Must the list be extended — and to what — before any client targets
    outside the Nordics? Is a host list the right control at all, given that new networks appear?
24. **The LinkedIn link read from a search result (row 16).** The code read on 2026-09-22 stores
    a person's LinkedIn profile URL, and up to 240 characters of what a search engine displays
    about that profile, without ever requesting the profile — and lets that result alone mark the
    role as corroborated. It is on by default, including when hosted. The source is neither the
    employer nor the press; the text is the person's own description of themselves on a network
    whose terms nobody here has read. Is this within "public professional information" as
    `identity/08` means it? Within what a data subject would expect? Should hosted mode switch it
    off until this question is answered? Until it is, the privacy notice (B.1, B.2) discloses it.
    `docs/adr/0012` — the decision that added the field — says itself that this assessment "does
    not cover it yet". It also says the default metasearch engine profile "rarely indexes
    LinkedIn": on the free path the field fills in practice mainly if the founder enables the
    broader engine profile that `docs/adr/0010` leaves as an open decision, engines that ADR
    describes as reached "by reading their result pages, which is against their terms". So
    questions 16 and 24 are in part one decision seen from two sides. But the field does not depend
    on the engine profile alone: on the paid path, OpenAI's citations are read the same way, and
    the block on LinkedIn sent to OpenAI's search is dropped when an account rejects it or has only
    the preview tool (row 16). Should the engine-profile decision wait for this answer?
25. **Recruiting-shaped goals.** `identity/12` §6.4(9) requires that they are refused. The code
    refuses a brief, a persona title or an edit at a review pause that uses one of a short list of
    hiring phrases, and nothing more (§1): not a hiring goal put in other words. Is a phrase list an
    adequate control, or must a prohibition in the client terms carry the rest? The processor
    terms now carry a draft clause (processor terms §7.6), which says the same and nothing more —
    it needs the reviewer's words, and a home: those terms cover uploads.
26. **Advertising opt-outs.** The Swedish register tier leaves out companies that declined
    advertising in SCB's register (§6). Is honouring that one block sufficient, given that it is
    company-level, covers one country, and is not consulted when the same company arrives through
    a search tier? Must other opt-out registers be consulted — for companies or for individuals,
    in Sweden or in any other target country — before a lead is delivered? We have not looked for
    any and name none.
27. **Documents sent whole.** *Overtaken in part by the code:* a PDF is now refused for every list
    kind and for lost deals, so the case 0.3 asked about — a list held whole and sent whole to
    OpenAI — no longer arises (§12). What remains: a material document or PDF is kept whole and
    sent whole to OpenAI in prompts on the client's key, and a material PDF waits on disk, whole,
    with no time limit until it is read. A case study names the client's customer's staff. Is the
    client's basis, accepted once at sign-up, enough for that (question 15)?
28. **How far one client's erasure reaches** (ADR-0011, "What this does not settle"). As built, an
    erasure filed by any client suppresses the person for every client — `identity/12:349`
    requires it — bounded to 50 a day per workspace, a count held in memory that a restart resets
    (§8). The cost: one client can stop every other
    client's runs from finding a person, and nobody checks that the request came from the person.
    ADR-0011 names the alternative — write the global hash only when the erasure matched something
    in the caller's own workspace, and route every other request through the operator's
    `admin erase` — which trades that for a slower path for the person asking. ADR-0011 calls it a
    founder decision, "ideally with the E6 reviewer". Which does the reviewer prefer, and why?
29. **Sign-up reveals that an address has an account** (ADR-0011). An invitation holder — or,
    with `PHIUTO_SIGNUP=open`, anyone, at five attempts an hour per IP address — who signs up with
    an address that already has an account is told so (`409 email_taken`). That tells them the
    owner of that address uses Phiuto. A generic answer would hide it, at the cost of a client not
    knowing why sign-up failed. Does the answer have to be generic?
30. **What erasure does not reach: container logs** (ADR-0011). The container logs (§9) are not
    reached by erasure; ADR-0011 says "the E6 draft decides only documents and playbooks" and
    leaves them to this review. Must erasure reach them, or is it enough that they rotate
    (10 MB × 5)? (The saved default run options, asked about here before, are reached since
    2026-12-25.)
31. **The profile-link default in hosted mode** (ADR-0011). `PHIUTO_LINKEDIN_LOOKUP` defaults to
    on, also when hosted, while question 24 is unanswered. ADR-0011 records "whether hosted mode
    should default it off until the review" as a founder decision. Separately from the answer to
    24: may the service run for a client with the default on before 24 is answered? Keeping the
    default engine profile does not by itself keep the field empty: on the paid path it can fill
    from OpenAI's web search (row 16).

## 17. Where to check each factual claim

| Claim | Check in |
|---|---|
| Deny-listed hosts; `robots.txt`; per-hop policy | `backend/phiuto/gateway.py` (`DENY_HOSTS`) |
| Contact-route gates: path (a) `_cards_on_page`, path (b) `_observed_email_for`, path (c) the `work_email` branch of `_people_on_page` and the prompt `_SYSTEM`; `_GENERIC_LOCALPARTS` | `backend/phiuto/people.py`, `backend/phiuto/dom.py` |
| Page text goes to a model cut to length and otherwise unfiltered | `clip(page.page.main_text, 9000)` in `backend/phiuto/people.py`; `_PAGE_CHARS` in `backend/phiuto/research.py` |
| Profile link from a search result; default on; sets the corroboration flag | `profile_from_hits` in `backend/phiuto/research.py`; `keep_profiles` in `backend/phiuto/websearch.py`; `find_signals` in `backend/phiuto/signals.py`; `linkedin_lookup` in `backend/phiuto/config.py`; the `groups` test in `backend/phiuto/engine.py`; `run_settings` in `backend/phiuto/tenancy.py` (does not switch it off); the export column `profile_link_seen_in_search` in `backend/phiuto/deliver.py` |
| Playbook evidence quotes: verbatim, up to 300 characters; the person-quote pattern | `Ledger.evidence`, `_QUOTE_MAX`, `_PERSON_QUOTE`, `_gate`, `_add_roles` in `backend/phiuto/strategy.py`; `backend/tests/test_strategy.py` |
| Buying group size; who is selected; the group kept beside an explored person | `_select` in `backend/phiuto/people.py`; `_process_company` in `backend/phiuto/engine.py` (`people.buying_group = [p for p in people.buying_group if p.id != owner.id]`) |
| Path (b) only in the exploration loop | `_observed_email_for`, called only from `explore_for_person`, in `backend/phiuto/people.py` |
| Corroboration checks: person and company, or person only | `_corroborate_from_sources`, `check_mention` in `backend/phiuto/signals.py`; the page filter in `free_research`, `backend/phiuto/research.py` |
| Page bodies reused for 24 hours; nothing else reads them | `cache_ttl_hours` in `backend/phiuto/config.py`; `_fresh`, `fetch` in `backend/phiuto/gateway.py`; `grep -n "get_payload" backend/phiuto/*.py` (gateway and the register cache only) |
| Suppression checked only where a person record is made and on result snapshots | `grep -n "is_erased" backend/phiuto/*.py` (`people.py` three times, `store.py`); `update_run`, `_without_erased`, `set_run_strategy`, `put_payload`, `save_seller_model`, `save_strategy` in `backend/phiuto/store.py` |
| The "NEVER RETURN" list in seed prompts | `compile_goal` (`exclusions`) in `backend/phiuto/understand.py`; `_brief`, `seed_wave`, `deep_seed` in `backend/phiuto/seed.py`; `prepare`, `_mine_list_page` in `backend/phiuto/discover.py` |
| File names in prompts | `document_page`, `transcribe_pdf` in `backend/phiuto/documents.py` |
| The LinkedIn block on OpenAI's search is best-effort | `_search_tool_spec`, `_degrade`, `_hits` in `backend/phiuto/llm.py`; `find_signals` in `backend/phiuto/signals.py` |
| An internal error's text in the ledger and the log | `_guarded` in `backend/phiuto/engine.py`; `_ERASABLE` in `backend/phiuto/store.py` |
| The erasure rate limit lives in memory | `RateLimiter` (docstring), `AMENDED_RATE_LIMITS` in `backend/phiuto/auth.py`; `erase` in `backend/phiuto/server.py` |
| Fly.io alternative: snapshots, no register sync, no SearXNG | `backend/deploy/fly.toml` (`[mounts]`, header, `[env]`) |
| The job-ads signal: what is asked, what is stored, what is never read | `JobAds._search`, `for_employer`, `hiring_for` in `backend/phiuto/jobs.py`; `_job_ad_signal` in `backend/phiuto/signals.py`; `backend/tests/test_sweden.py` |
| The erasure hash is SHA-256 over pepper, name and domain | `Store._digest`, `_person_hash` in `backend/phiuto/store.py`; `erasure_pepper_for` in `backend/phiuto/control.py` |
| What erasure rewrites, in what order, and what it leaves | `erase_person_report`, `_erase_from_run`, `_erase_from_versions`, `_tombstone`, `_without_names`, `_purge_payloads`, `_ERASABLE`, `_NARRATIVE_FIELDS` in `backend/phiuto/store.py`; `backend/tests/test_store_hosted.py`, `test_understand_documents.py` |
| Erasure route: rate limits, off-loop, audit row with counts only | `erase` in `backend/phiuto/server.py`; `AMENDED_RATE_LIMITS` in `backend/phiuto/auth.py`; `Workspaces.erase_person` in `backend/phiuto/tenancy.py`; `backend/tests/test_isolation.py`, `test_api_hosted.py` |
| `admin erase`: global first, every workspace, one audit row | `_admin_erase` in `backend/phiuto/__main__.py`; `backend/tests/test_cli.py` |
| Attribution: the workspace copy of a hash, the audit row, the timestamps | `erasure_index` in `store._SCHEMA`; `ControlPlane.audit`, `add_erasure_hash` (both stamp `_iso(now)`) in `backend/phiuto/control.py` |
| The User-Agent carries a contact URL only when one is set; an operator string replaces it | `production_user_agent`, `hosted_user_agent` in `backend/phiuto/tenancy.py`; `load_hosting` in `backend/phiuto/hosting.py` |
| Backups: what `admin backup` copies and what not | `_admin_backup` in `backend/phiuto/__main__.py`; `Store.backup`, `ControlPlane.backup`; `backend/DEPLOY.md` ("Backups") for the operator's side |
| Person schema has no other fields | `backend/phiuto/schemas.py` (`PersonOut`), `backend/phiuto/models.py` (`Person`, `ContactRoute`) |
| "Never collected" list shown to the client, and the storage-and-transfer sentence beside it | `backend/phiuto/plan.py` (`wont_attempt`, `personal_data`) |
| Retention defaults and env vars | `backend/phiuto/hosting.py` |
| Sweep at boot and every 24 hours: everything when hosted, cached pages only in local mode; `admin sweep` | `_lifespan`, `_sweep_daily`, `_sweep_once` in `backend/phiuto/server.py`; `Runs.sweep_all` in `backend/phiuto/tenancy.py`; `_admin_sweep` in `backend/phiuto/__main__.py`; `backend/tests/test_lifecycle.py` |
| Retention sweep: what it empties (`_SWEPT`), what it keeps, the approved-playbook exception | `Store.sweep`, `_SWEPT`, `_UNSWEPT` in `backend/phiuto/store.py`; `backend/tests/test_store_hosted.py` (`test_the_sweep_…`) |
| Deleted values gone from the files | `PRAGMA secure_delete` in `store._SCHEMA` and `ControlPlane.__init__`; `Store._checkpoint`; `shutil.rmtree` in `Workspaces.delete` (`tenancy.py`); `backend/tests/test_store_hosted.py` (`test_erased_and_swept_values_are_gone_from_the_files_not_only_from_the_rows`), `test_api_hosted.py` (`test_a_deleted_account_leaves_nothing_readable_in_the_control_database`) |
| Hosted mode refuses evasion, an operator key, twelve of the SDK's own variables (`OPENAI_LOG` included) and the six HTTP proxy variables; `serve` checks first | `load_hosting`, `_OPENAI_ENV`, `_PROXY_ENV` in `backend/phiuto/hosting.py`; `_serve` in `backend/phiuto/__main__.py`; `backend/tests/test_hosting.py`; `setup_logging` in the installed `openai/_utils/_logs.py` and `_build_request` in `openai/_base_client.py` |
| `store=False`, the two exceptions, `safety_identifier` | `OpenAILLM` in `backend/phiuto/llm.py`; `safety_identifier`, `run_settings` in `backend/phiuto/tenancy.py`; `backend/tests/test_llm_contract.py` |
| Recruiting refusal: the phrases, where it is applied | `_RECRUITING`, `recruiting_refusal` in `backend/phiuto/policy.py`; `acceptable_use_or_400` in `api/bodies.py`, called by `start_run`, `approve_run` (`api/runs.py`) and the public brief; `watch._tick`'s own check; `backend/tests/test_api_hosted.py`, `test_watch.py`, `test_public_market.py` |
| The engines a corroboration query reaches | `backend/searxng/settings.yml` (`keep_only`, `engines`) |
| Register adapters read company fields only; Brreg and PRH filter by legal form, Wikidata does not | `Brreg._FORMS`, `Prh._page`, the SPARQL in `Wikidata._enumerate` in `backend/phiuto/registers.py`; `docs/adr/0010` |
| Swedish register: sole traders, non-trading organisations and advertising opt-outs never written; address lines dropped; raw file deleted; refuses to build without the opt-out column | `build_index`, `sync`, `_LIMITED_COMPANIES`, `_OPTED_OUT` in `backend/phiuto/registers_se.py`; `backend/tests/test_sweden.py`; `docs/adr/0012` decisions 2–3 |
| Job-ads client never reads recruiter contacts or the ad body; what is sent to it | `JobAds._search`, `for_employer`, `hiring_for` in `backend/phiuto/jobs.py`; callers `_job_ad_signal` in `signals.py`, `_prefer_hiring` in `discover.py` |
| A PDF is refused for every list kind and lost deals; what is kept of each kind; the original's life | `_keep_upload`, `_PDF_LIST_REFUSAL`, `_LIST_KINDS_NO_PDF`, `transcribe_document`, `_drop_original` in `backend/phiuto/server.py`; `storable_text`, `original_path`, `transcribe_pdf` in `backend/phiuto/documents.py`; `_transcribe`, `_drop_original`, `_set_aside` in `backend/phiuto/understand.py`; `backend/tests/test_api_hosted.py`, `test_documents.py`, `test_golden_hosted.py` |
| Deleting a document deletes what was derived from it | `Store.delete_document`, `_forget_document`, `_forgetting` in `backend/phiuto/store.py` |
| Deployment measures | `backend/deploy/docker-compose.yml`, `backend/deploy/Caddyfile`, `backend/deploy/egress-firewall.sh`, `backend/DEPLOY.md` |
| Audit log: which actions it records, identifiers and counts only | `ControlPlane.audit` in `backend/phiuto/control.py`; every call: `grep -n "audit(" backend/phiuto/*.py` (server, control, `__main__`) — listed in the privacy notice, A.1 |
| Isolation tests | `backend/tests/test_isolation.py` (route-table matrix; scoped erasure with global suppression) |

## 18. Sources read on 2026-09-21, and what was re-read on 2026-09-22

**For versions 0.4 and 0.5 (2026-09-22)** only repository sources were read (for 0.5 also the
installed OpenAI SDK under `backend/.venv`, for the variables it reads): the code in `backend/phiuto/`
and the tests in `backend/tests/` named in §17; the spec including §15; `docs/adr/0010`, `0011`
(including "What this does not settle") and `0012`; `backend/README.md`, `backend/DEPLOY.md`,
`backend/deploy/docker-compose.yml`, `backend/searxng/settings.yml`. **No outside source was
re-read that day**; every quotation below is as read on 2026-09-21. Other sessions were still
editing some of these files while 0.4 was written; §17 is the list to re-check against the release
(`docs/legal/README.md` step 6).

- GDPR Art. 6(1)(f), Art. 14(3) and 14(5)(b), Art. 21(1)–(4), Recital 47 — wording as reproduced
  at https://gdpr-info.eu/ (an unofficial mirror; EUR-Lex returned an empty page to our fetcher).
- EDPB, Guidelines 1/2024 on processing of personal data based on Article 6(1)(f) GDPR, version
  1.0, adopted 8 October 2024, its pages footed "Adopted - version for public consultation" —
  https://www.edpb.europa.eu/system/files/2024-10/edpb_guidelines_202401_legitimateinterest_en.pdf
  (linked from
  https://www.edpb.europa.eu/our-work-tools/documents/public-consultations/2024/guidelines-12024-processing-personal-data-based_en,
  which says the consultation closed on 20 November 2024). Read on 2026-09-21 for version 0.3.
  Version 0.2 recorded the site as unreachable (a DNS failure that morning); in the afternoon it
  answered. **Whether
  a final version has been adopted since, we did not establish** — the reviewer should check. Used
  here for the three-step structure only. Passages a reviewer will want first, quoted so nobody
  has to trust our summary: the executive summary (three cumulative conditions; assess and
  document before processing); footnote 52 — *"The fact that personal data have been manifestly
  made public does not automatically mean that they may be processed under Article 6(1)(f) GDPR …
  However, this can be a factor to be taken into account when performing a balancing test."*;
  para. 53 — *"the mere fulfilment of the information obligations set out in Articles 12, 13 and
  14 GDPR is not sufficient in itself to consider that the data subjects can reasonably expect a
  given processing"*; paras. 109–122 on direct marketing, of which paras. 114 and 117 are quoted
  in §4; and para. 122 — the right to object under Art. 21(2) *"is unconditional and irrespective
  of the legal basis relied on by the controller"* (question 4).
- UK ICO, "How do we apply legitimate interests in practice?" —
  https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/lawful-basis/legitimate-interests/how-do-we-apply-legitimate-interests-in-practice/
- OpenAI, "Data controls in the OpenAI platform" — https://developers.openai.com/api/docs/guides/your-data
  (re-read for version 0.2: the abuse-monitoring sentence is now quoted whole; re-read for version
  0.3: the data-residency eligibility sentence, the 10% uplift and the Europe row's footnote)
- OpenAI Data Processing Addendum v.010126 — https://cdn.openai.com/pdf/openai-data-processing-addendum.pdf
  (four pages, re-read in full for version 0.2: §3.1, the definition of Customer Data, Schedule 1 §8)
- OpenAI, "Safety best practices" — https://developers.openai.com/api/docs/guides/safety-best-practices
- **Not read:** the OpenAI Services Agreement (HTTP 403); the ePrivacy Directive; LinkedIn's
  terms; the licence terms of the SCB/Bolagsverket dataset, of Brreg, of PRH and of the JobTech
  API (what this draft says about them is what `docs/adr/0010` and `docs/adr/0012` say); any
  Swedish or other national source.
- Repository: `identity/03` constraint 8; `identity/06` (legal open questions); `identity/08`
  (locked decisions, E6); `identity/12` §6; `identity/13` G5; `docs/adr/0009`; `docs/adr/0010`;
  `docs/adr/0012` (for version 0.3, with `registers_se.py` and `jobs.py`); `backend/README.md`;
  `backend/DEPLOY.md`; `backend/deploy/`; the spec. For version 0.2, the code named in §17 was
  re-read on 2026-09-21; several of those files belong to a session that was still writing them.
