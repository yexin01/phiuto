# Scout review — 2026-12-25

> **Update 2026-12-26:** everything below was reviewed again, and much of it corrected:
> [`SCOUT-REVIEW-2026-12-26.md`](SCOUT-REVIEW-2026-12-26.md). Where the two disagree, the newer one holds. No longer true
> below:
>
> - Section 1, step 4, and "Cost and yield memory" in section 4: an estimate is no longer priced from earlier runs' unit
>   costs. After three finished runs it is corrected by what they cost in all.
> - Section 2.1: two rows called open are right as they are. A 7-digit registration number does not confirm a website,
>   because seven digits in a row also stand in telephone numbers. The search for a person comes before the last admission
>   check, because whether somebody was found decides which company is admitted.
> - Section 2.3: an erasure now finds the name without its accents and run together in an address, before and after it is
>   made. After it, the first save of a large result is slow; later ones are not.
> - Section 6: the quality ratchet lets a change through when it breaks one tested case and fixes another: it counts the
>   net. Market studies are bought only for public scouts and take nothing from a search's budget anywhere else.
> - Section 7: the fixes made after the second review have now been reviewed.

The record of one round of work on the scout: how it runs now, what was found and what became of it, what was built,
what was not built, and what only you can decide. The work is `a15f7e1..ddb7dff`, plus this record and, afterwards,
the protected-file fixes in section 6. The old code was read first, then built on, then two adversarial reviews tried to
break what was built.

**Nothing in this record has been run live.** No keyed service was called, the product read no live site and no real
model was used. "Fixed" means the fix is in the code at `ddb7dff` and the tests pass on a development machine. It does
not mean it was seen working on real companies.

**In short**

- The first reading found 82 things in the old code: 60 are fixed, 8 partly, 9 open, and 5 were removed, changed, left
  as they are or only given a test.
- The first adversarial review found 93 things in the new code, 2 of them critical. All have a fix. Section 2.3 says
  where a fix stops.
- The second adversarial review found 19 more, 1 critical and 5 major. All are fixed, except that one is only reduced
  and one only stated on screen (section 3).
- Two of those 9 open ones were fixed afterwards, with your approval: the safety tool's checksum list, and the security
  advisories against `next`, one of them critical (section 6).
- Still open: the automatic build on `main` is not green. Its engine job fails 3 tests that read files it does not copy,
  as before this work, and its Python advisory check now reports problems the checksum failure had hidden (section 6).
- The decisions waiting for you are in section 6.

## 1. How the scout runs now

| # | Step | What happens |
|---|---|---|
| 1 | Input | From the public `/scout` page, the signed-in page or the command line: a website, options and spending limits. A daily or monthly money limit, if set, is checked first. |
| 2 | Your site | The scout reads your own site, through the same fetcher as any other site. |
| 3 | Understand | One call to a strong model writes down what you sell (the "Product Model"). A version you approved is reused. |
| 4 | Plan | A goal, your playbook with your own criteria first, and which sources to use. After three earlier runs the cost estimate comes from them. |
| 5 | Memory | Companies you were already given or have marked are set aside before anyone pays to judge them. Rules you switched on apply. |
| 6 | Search | In rounds: public company registers (at most 8 countries), other open sources and list pages, free web search, then a paid search provider if you gave it a key, then OpenAI's web search for what is still missing. |
| 7 | Fetch | Obeys robots rules, waits between requests to one site, retries once, and respects a site's "not for AI" statement. |
| 8 | Judge, find people | Each company is judged against the criteria ("not for" lines can only reject). Plain code reads people from the pages first, then the model, then a search. Places in the result go by rank, not by who finished first. Where a must-have cannot be decided, up to two more of the company's pages are read. |
| 9 | Signals, contact | Careers page, job boards, news, competitor traces, and how to make contact. |
| 10 | Time, failures | Search and model work stops at the time limit. A passing failure is retried once. Our own failures are named as ours. |
| 11 | Deliver | Rank, one lead per company group, draft messages, a report of what turned companies away with a rough market size, a content check. |
| 12 | Afterwards | You mark leads; a stopped run can be continued; a search can be repeated on a schedule; new rules are proposed; one lead can be checked on Google Maps. |

The cost breakdown in `docs/PIPELINE-REVIEW-2026-10-11.md` was not measured again.

## 2. Findings and what became of each

Every status in 2.1 and 2.2 was checked against the code at `8ab8424`, by reading it or by re-running a reviewer's test
case. Section 3 is what changed after that.

### 2.1 The first reading of the old code (82 findings)

**Fixed (60).**

- *Run loop.* Your corrections and approved playbook now survive to the next run. A changed option recalculates the
  estimate. One refused draft or failed model call no longer spoils the rest or writes a company off for the wrong
  reason. Failures show in the report. The time limit holds, and companies cut off by it are listed. A second run does
  not pay for the same companies again. The command line can set a time limit and exclusions, show the plan only, and
  asks before it searches.
- *Finding companies.* Firms sharing a hosting platform or an ending like `co.at` are no longer merged. Website
  confirmation matches whole words. Source credit is kept. Each country gets a share of a search, and "EU", "Europe"
  and town names work. Results already paid for are reused. List pages are followed. There are more search questions
  per country, and website look-ups and your customers' industry codes are reused.
- *Reading pages.* Customer quotes are no longer read as staff. Normal pages are no longer taken for bot walls.
  Ordinary careers text is no longer a hiring signal. Printed general addresses are picked up; shared mailboxes no
  longer pass as a person's. An outage or rate limit is no longer stated as a fact about a company.
- *Learning from you.* Your playbook criteria and "not for" lines reach the search and only reject. Marks keep their
  history and can be removed. The playbook no longer promises things no code does. Marks now lead to proposed rules.
- *Pages and operations.* Facts that were computed but never shown are shown. Stopping at the first approval no longer
  looks like "nothing found". Unverified text is not highlighted as the reason to call. Smaller interface and setup
  errors are fixed.

**Removed (1):** a function nothing used. **Changed (1):** the open database Wikidata now also returns companies with no
English name; never tried against it.

**Not fully fixed (20).**

| What | Status |
|---|---|
| A failed save of the live result can still end the run | Partly |
| Documents disagree on whose OpenAI key pays: `AGENTS.md`, `.claude/CLAUDE.md`, a decision record's title and a legal draft still say the client's | Partly: hosted pages and terms are fixed |
| The search for a person runs before the last admission check, so some paid work is thrown away | Open |
| The optional "thorough" search still runs before the first company | Partly |
| Each new lead still rewrites the whole live result while other work waits | Partly: done less often |
| Companies do not appear while the search is still finding them (standing searches, daily limits, continuing and retrying are now built) | Partly |
| Website confirmation wants 8 digits where a 7-digit registration number is accepted elsewhere | Open |
| A script-built site with a large header and footer is never rendered in a browser | Open |
| A site that loops on a consent redirect cannot be read, because no cookies are kept | Left |
| Robots rule matching depends on the Python version | Test added; not run on the deployed image |
| One data file still lists nine signal types | Partly |
| Booking links point to `/scout/book`, a page that does not exist | Open |
| The chat panel has no server behind it | Left: switched off |
| The public scout now takes marks and company inputs; unchanged live results are still redrawn | Partly |
| The safety tool's checksum list no longer matches one of its files (`tools/guard/allowlist.txt`) | Fixed afterwards (section 6) |
| `npm audit` flags the pinned `next` and others. Run again today: `next` is listed as critical | Fixed afterwards for what ships (section 6) |
| The automatic build image for the engine lacks files that its tests read | Open: protected file |
| Accepted-risk notes have expired or expire on 2026-12-31; the commit hooks are not switched on | Open: yours |
| The checksum-list check compares file names, not contents; the automatic build runs none of `tools/checks/` | Open |
| A new vendor key is caught only once someone lists it | Partly |

### 2.2 The first adversarial review (93 findings)

Reviewers attacked the new work twice: once after the first set of features (45 findings) and once after the second
(48). Together: **2 critical, 38 major, 53 minor**. All have a fix in the code. Grouped:

| Area | What was wrong | Status |
|---|---|---|
| Erasure (both critical ones) | Erasing a person, or deleting a document, while a run was paused or still reading your site was undone: the erased words were saved again and reused. | Fixed |
| Other privacy | Erased names returned through company memory, lists and map links; an erased sole trader was delivered again by later runs. | Fixed |
| Your approvals | A removed playbook line kept rejecting companies; a line removed once was ignored for ever; hidden "not for" lines; the cleanup deleted your approved description. | Fixed |
| Run handling | A run could end with nothing when time ran out during research; the count of our own failures was wrong; finished market studies were thrown away. | Fixed |
| Money and time | Reading PDFs ignored the spending limits; a paid retry was not counted; a continued run showed verdicts for other criteria, delivered an existing customer again and lost parts of the report. | Fixed |
| Finding companies | Web addresses were rebuilt wrongly; one bad link dropped a whole round; your customer names went to every country's register; a namesake there changed the search; customer sizes silently filtered it. | Fixed |
| Reading pages and people | Normal page layouts made staff look like customer quotes; Swedish department titles were refused; another firm's team page was read as the company's; old dates counted; a page refusing AI still reached a model. | Fixed |
| Standing searches | They did not use the approvals or lists you had since changed, and brought back defaults you had cleared. | Fixed |
| Learned rules and estimates | A "skip this country" rule for your only country; your customers counted as "wrong"; a switched-off rule still applied; a continued run showed a search it had not made. | Fixed |
| Public page and your own | Refusals and faults shown as "limit reached"; only four of a visitor's "not for" choices used; "scout again" could pick another website; missing source credit; screen reader gaps. | Fixed |
| Tools and documents | The quality check could pass a change it should not; a settings template missed two keys; two statements in documents were untrue. | Fixed |

### 2.3 Where the fixes stop

- A grid of products, partners, offices or services is no longer read as people. What can still pass: products that are
  all named like people ("Nora Flex"), or name-like office names in pairs. A staff card that gives no sign of a name now
  needs the model; on a site that refuses AI use it is not read.
- On an about page, a card with only a name and "IT-chef på" followed by another company's name can still be taken for
  one of the company's own staff.
- Erasure matches names as written. A Finnish name whose stem changes in a case form is missed.
- An erasure does not edit the files you uploaded. A later run still reads a list that names the erased person.
- An erasure made while another process is searching is not reported finished: the command says "NOT finished" and must
  be run again when that search has ended (a search waiting for your review can wait 45 minutes). A search already
  prepared can still send the name once. Matching errs towards removing too much.
- After several erasures, large writes are slower: about two seconds in a test with six erased companies.
- With the optional assessment cache on (it is off), another workspace's stored answers are not re-checked after an
  erasure.
- A Google place ID older than 365 days stays until the next press of the button or a manual cleanup.
- A continued run's cost estimate can still be far too high: in an offline test it was about five times what the
  stand-in model was charged.
- A continued run takes up today's exclusions, lists, marks and rules. Its market, titles, targets and number of leads
  stay as the stopped run had them.
- `docs/legal/processor-terms.DRAFT.md` §5.4 does not say that customer names printed on your site are looked up in the
  Norwegian and Finnish registers (`docs/security/SUBPROCESSORS.md` does).

## 3. Second adversarial review (19 findings)

Six reviewers attacked the whole change again at `8ab8424`: privacy and erasure, money and time, security, the public
site in a browser, the product end to end without a network, and the claims made for it with the upgrade from the old
version. Together: **1 critical, 5 major, 13 minor**.

| What was wrong | Severity | Outcome |
|---|---|---|
| The operator's erase command did not reach searches running in the server, which wrote the name back | Critical | Fixed: the erasure is not called finished while a search is going |
| Erasing a short name deleted switched-on rules and emptied standing searches' exclusion lists | Major | Fixed |
| A continued run ignored exclusions and customer lists added since it stopped | Major | Fixed |
| A "skip this sector" rule was proposed for your only target sector; switching it on emptied later searches | Major | Fixed |
| After upgrading, companies already delivered or marked were delivered again | Major | Fixed; limits below |
| An empty "scout again" result was explained falsely | Major | Fixed |
| Privacy: a run starting during an erasure, or a later saved description, could keep the name; drafts understated what is kept | 3 minor | Fixed |
| Privacy: one erasure made every later write much slower | Minor | Reduced |
| Money: a crashed run offered its whole budget again; thorough runs inflated later estimates | 2 minor | Fixed |
| Money: the estimate left out the paid search providers | Minor | The estimate now says so; they are still not priced |
| Security: missing site builders let two firms read as one | Minor | Fixed |
| Public page: a first name passed as the role; "change the brief" searched a shortened address; offers naming a brand were refused | 3 minor | Fixed |
| A competitor could be delivered as a lead that "uses" itself | Minor | Fixed |
| Legal drafts missed a new entry in the audit log | Minor | Fixed |

The security reviewer found no injection, forged-request, cross-workspace or leaked-key problem. It worked mostly by
reading, only skimmed several large changes, and did not test prompt injection against a model.

**Found while fixing, and fixed:**

- A product or partner grid could be read as a list of people (in a test a product became the person to contact).
- Erasing a short name could also delete an unrelated company from company memory ("An Li" took "Roman Lindberg AB").
- "Åsa", "Pär", "Dan" and "Örjan" were not read as names, so such a person could stay in a public scout's text.
- A passing fault in a name lookup was reported as "the domain does not exist".

**What an upgrade cannot recover:** results that retention had already removed are not remembered; the new daily and
monthly money ledger starts at zero; rule proposals use only marks made from now on.

## 4. What was built

Checked at `ddb7dff`: the engine's whole test suite ran with 18,389 passed, 1 failed (it needs a browser sandbox this
machine does not have), 57 skipped and 17 marked as expected to fail. Before the work: 16,356 passed and the same
failure (not run again). The website type-checks, lints and builds, and no page address was added. The repo's own
checks pass except the document-link check, which reports the same 203 broken links as before the work. The agent
tests pass (238). The automatic build then ran on `main`: the engine job failed only 3 tests that read files it does
not copy, which failed there before this work too, so its next step, building the production image, did not run. The
other two jobs stopped at the checksum list (section 6).

ADR numbers are decision records, listed in `docs/adr/README.md`.

| What | What it does for you | Switched on? |
|---|---|---|
| Safer run loop | Paid work is kept; failures are named honestly. | Yes |
| Your approvals last | An edited description and playbook are reused until you ask for a fresh reading. | Yes |
| Marks and company memory (ADR-0024) | Marks are kept as history; known companies are not delivered twice. | Yes; `PHIUTO_MEMORY=0` off. Not on public scouts |
| Continue a stopped run | Once per run, within 30 days of the first one. Optional money limits per day and month (`PHIUTO_DAY_EUR`, `PHIUTO_MONTH_EUR`). | Limits unset. Not on public scouts |
| Standing searches (ADR-0025) | An approved search runs again every 1, 7, 14 or 30 days under a monthly limit and reports only new companies. | Off until you create one and set the timer or `PHIUTO_SCHEDULER=1`. Your own machine only |
| Why companies were turned away | Which criterion did it, a company-by-criterion grid, a rough market size, questions at the first approval. | Yes |
| Learned rules (ADR-0031) | The scout proposes rules from your marks. Nothing changes until you switch one on. | Yes (proposals); `PHIUTO_RULES=0` off |
| Cost and yield memory (ADR-0029) | Estimates come from your runs; search starts where leads came from before. | Yes; `PHIUTO_HISTORY=0` off |
| Finding more companies | More questions per country and language, industry codes from your customers, large map areas split. | Yes |
| Second look | Reads up to two more of a company's own pages for a missing fact, at most 20 a run. | Yes; `PHIUTO_SECOND_LOOK=0` off |
| Paid search (ADR-0026) | Linkup and Mojeek, for what free sources leave. | Off without a key. Your own machine only |
| Open places map (ADR-0023) | A list of businesses from Overture Maps that you load and the scout reads locally. | Off; `PHIUTO_OVERTURE_PLACES=1` |
| Google Maps check (ADR-0022) | A button on one lead. Only the place ID, dates and request counts are kept. | Off: needs a key and two switches. Your own machine only |
| Polite fetching (ADR-0027) | Waits when asked; does not give a model another company's page that says no to AI use. | Yes; `PHIUTO_HONOUR_AI_PREFERENCES=0` off |
| People and dated signals | Reads structured staff and job data, job dates and one job-feed service; ignores cookie banners. | Yes |
| Model upkeep | Retiring models removed; run limits bounded; speed settings. | Yes |
| Quality ratchet (ADR-0028) | Scores stored results against your marks and says whether a change made any measure worse. "Too few to tell" is an answer. | Run by hand |
| Public scout feedback | A visitor marks leads, scouts again for new companies and narrows the search by company. | Yes |
| Scout pages | Clearer results, filled-in form on "scout again", what the scout learned. | Yes |
| One registry for stored data (ADR-0030) | Every new kind of stored data is cleaned up, exported and erased the same way. | Yes |
| Hosted sign-up and start | No longer asks a client for an OpenAI key; before, no run could be started there. Terms version `2026-12-25-draft`. | Yes |

## 5. Considered and not built

Taken from other products: leaving out what you already have (company memory); asking why a lead was dismissed (fixed
reasons); keeping marks and letting them gate changes (history and ratchet); open place data; independent search
indexes. **[S]** below means an official page was read; **[T]** a secondary source, unconfirmed.

| Item | Why not |
|---|---|
| Sending messages for you | Product rule: drafts only. |
| Guessed or pattern-built e-mail addresses | Product rule: an address is published or it is absent. |
| One opaque lead score | Code computes; the weakest measure and the written reason stay visible. |
| Google Maps scrapers, search-result scrapers | Their terms. |
| Google Places to find companies | Not a permitted use under the European terms [S]. |
| Google's "grounding with Maps" tools | Their output may only be shown, not used [S]. |
| A map or Google's widgets on the page | Would load Google's script into a page that allows only its own. |
| Brave, Parallel, Perplexity search | Limits on storing or owning results [S]; paid. |
| Exa, Tavily | Storage terms unclear [T]; paid. |
| Google Custom Search | Closed to new customers, ends 2027-01-01 [S]. |
| Product Hunt, Google News feeds, OpenCorporates | Limits on commercial use or re-use [T]. |
| Disguised browsers, CAPTCHA solvers | Product rule: a site that refuses is reported, not evaded. |
| Identifying website visitors; pooling data between customers | Privacy and separation rules. |
| Embeddings, graph memory, self-rewriting prompts, fine-tuning | Cost or new software; a learned change needs your approval. |
| A model grading results; vendor toolkits and connectors | Code grades; no new software; nothing may bypass the fetch rules. |
| Look-alike clusters, custom columns, a pause in mid-run before paid spend | Larger work. |
| More open sources (Vinnova, CORDIS, certificate logs, Companies House, Belgian register); WordPress feeds | Not built. |
| Company facts from a page's hidden data | Self-declared and not visible; needs its own evidence rules. |
| Signed bot identification (Web Bot Auth) | Still a draft standard. |

## 6. For you to decide

**Done with your approval (protected files)**

- The safety tool's checksum list: one line, for `allowlist.txt`.
- `next` 15.5.25 to 15.5.31, in two steps. 15.5.29 cleared all seven `next` advisories `npm audit` listed. 15.5.31 adds
  the security release of 15 December, which the audit does not list yet. You had it taken before the repository's 14-day
  rule allowed: its ten package versions are written into `cooldown-ack.txt`, and `docs/security/EVIDENCE.md` records
  what was checked.
- In the lockfile, `sharp` 0.35.4 to 0.35.6, `source-map-js` 1.2.1 to 1.2.2 and `semver` 7.8.5 to 7.8.6, for two more
  high advisories and a moderate one. The audit of what ships finds nothing; the audit of the development tools still
  lists findings, which the automatic build reports without failing.
- The guard in the automatic build stops when a dependency in `package.json` changes version, so each upgrade push is
  red there. The next push without such a change runs the site checks again.

**Still needs your approval** (since 26 December only the commit hooks do; the rest is done)

- **Python advisories in `backend/uv.lock`.** Update `certifi`, which still trusts a root certificate with compromised
  keys under it? The four against `orjson` (it comes in through `scrapling`) have no fixed release: record them as
  accepted risks?
- **A socket test** in `test_security_egress.py` failed one automatic run because its own setup was too slow to take
  hold. Fix its timing?
- **`react` and `react-dom`.** Their accepted-risk notes expired on 21 October, which fails the weekly audit. `next` moved
  without them, though your patch plan meant to bump all three together. Bump them, or renew the notes?
- Let the engine's automatic build copy `PRODUCT.md`, `identity/`, `.claude/`, `AGENTS.md`, `DESIGN.md` and `README.md`,
  which its tests read; renew two Python risk notes that lapse after 31 December; switch on the commit hooks?

**Product and legal**

- **Google Maps.** Do you accept our own reading that the check is a permitted use (no. 3) of the European terms? It
  ships switched off, and firms named like a person are never sent. If not, remove it. If so, set a daily limit at
  Google.
- **Paid search.** May anything beyond Jev and OpenAI be paid for, and do Linkup's and Mojeek's plans allow keeping
  results?
- **Open map data.** Is the free public OpenStreetMap query server acceptable for your use? May Overture be used in
  hosted or public mode (nothing stops it today), and what notice must its Foursquare records carry?
- **Whose key pays when hosted.** The code spends yours; several documents still say the client's. If the client should
  pay, the product changes, not only the wording. An older plan said hosted clients would see no euro figures or budget
  fields; they still do. Some documents cite ADR-0013 for this, which is about something else.
- **Legal drafts.** The sign-up terms, processor terms, key disclosure and privacy notice changed and need a
  professional reader. Rows 1 and 12 of §3.1 in `docs/legal/E6-legitimate-interest-assessment.DRAFT.md` and row (a) of
  `docs/legal/README.md` no longer describe the code. Erasure now files two entries where the drafts describe one.
- **Corporate groups.** The scout can drop companies in a customer's or your own corporate group, but nothing ever
  gives it those lists, so it never does (this predates the work). Doing so sends customers' registration numbers to the
  company register GLEIF. Do you want it?
- **What is kept.** Marks and company memory: 730 days, on by default. Your latest approved description and playbook:
  until erased or deleted. Google request counts: never removed. The draft privacy notice does not mention company
  memory, and says the public pages keep one thing in the browser; they now also keep the brief for the open tab.
- **"Not for AI" statements.** Obeyed by default, including `noai`, which no standard defines. Keep that?
- **Unattended runs.** Who pays for a scheduled run when hosted? Today standing searches work on your own machine only.
  Money limits per day and month do not count command-line runs or public scouts. Is that acceptable?

**Behaviour to confirm**

- Turning a finished run into a standing search saves its description and playbook as approved.
- A standing search repeats the approved run's options and ignores later saved defaults, except exclusions. It reads
  every current exclusion and customer list, and skips companies turned away in the last 90 days.
- A company that a learned rule rejects from its own pages is judged, and paid for, again on each scheduled run.
- On the public scout, "good fit" marks do not steer later results, and exclusions a visitor typed are hidden from
  others who have the link.
- The approved Product Model is reused until you ask for a new reading, even if your site changes.
- "EU" and "Europe" read up to eight countries' registers. If a region should mean web search only, say so.
- Market studies now compete with the search for the run's budget. A company whose people search failed is kept, ranked
  as having no contact.
- On the public page an offer still accepts "our contact is Peter", while an ordinary role holding a first name is
  refused ("Video edit lead": Edit is a Swedish name).
- A bare job title no longer counts as an opening; one listed on a company's own careers page still counts, undated.
- The quality ratchet is strict: no tested case may get worse, and it needs at least 30 labelled cases.
- One older model is priced at 4 / 0.40 / 20 USD per million tokens (input, cached, output); search excerpts say
  5 / 0.50 / 30 [T]. If they are right, the budget limit counts too little on that model.
- Not built without you: a booking page (the site's list of pages is fixed), a phone route, and OpenAI's European data
  endpoint.

## 7. Not verified

- **No keyed service was called:** not OpenAI (new request settings, service levels and prices included), Google Places,
  Linkup, Mojeek, Jev or the Swedish statistics office. Their request shapes come from documentation, and Google's
  prices from search excerpts.
- **No live site was read** by the product. Fetching, bot-wall detection, people and signal reading and the new
  database queries are tested on made-up pages and local servers.
- The Overture export and import never touched real data. No standing search ever ran on a schedule against real
  companies. The ratchet has never judged real model output or real marks.
- The public pages were tried in a browser during the second review, before its fixes, and not again after them.
- The numbers inside the cost memory and the learned rules are choices, not measurements.
- The AI-use standards were not re-read (their sites could not be reached). Vendor terms in sections 5 and 6 come from
  research notes and were not opened again for this record.
- Fixes to the review findings were checked by tests, by reading the code and by repeating reviewers' test cases.
  The fixes made after the second review have had no independent review.
- That any of this finds more or better leads, or costs less, is what it was designed to do. It has not been shown.
