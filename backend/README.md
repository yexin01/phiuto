# Phiuto — the lead engine

A client brings **their company's website**; the model calls run on Phiuto's own OpenAI key. Everything
else is optional — decks, battle cards, a customer list, a target list. Phiuto reads their site and
documents, drafts a **go-to-market playbook** for them to approve, then returns people worth talking
to — and for each one: why they fit, why they might not, how sure we are and what limits that, a
dated reason to call now, where their competitors show up, and a fact-based opener to rewrite.

It runs in one of two modes, from the same code:

| | `PHIUTO_MODE=local` (default) | `PHIUTO_MODE=hosted` |
|---|---|---|
| Who uses it | you, on your own machine | external clients, over the internet |
| The OpenAI key | yours, in `backend/.env` | yours, a secret of the deployment; a client supplies none |
| Sign-in | none — loopback only | invite-only accounts, one workspace per client |
| Data | `backend/var/` | one directory per workspace, plus a control-plane database |
| Decision record | [`docs/adr/0009`](../docs/adr/0009-local-single-key-demo-backend.md) | [`docs/adr/0011`](../docs/adr/0011-hosted-bring-your-own-key-product.md) |
| How to run it | below | [`DEPLOY.md`](DEPLOY.md) |

This is a deliberately reduced version of the backend specified in `identity/12`–`14`. The two ADRs
above list every place it departs from them, and why. The design contract for hosted mode is
[`docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`](../docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md);
what it says about a client's own key is superseded by
[the key design](../docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md).

> **Before the first external client.** `identity/08` (E6) requires a written legitimate-interest
> assessment, read by a professional, before any run for a seller who is not us. The drafts in
> [`docs/legal/`](../docs/legal/) describe what the product does with data; **none of them has been
> reviewed.** The code being ready does not make that step optional.

## Run it locally

Needs [`uv`](https://docs.astral.sh/uv/). `uv` installs Python 3.13 for you if it is missing.

```bash
cd backend
cp .env.example .env            # then put your key on the OPENAI_API_KEY= line
uv sync --no-build              # wheels only — nothing is compiled or executed on install
uv run scrapling install        # once: Chromium for JavaScript rendering (~hundreds of MB).
                                # Optional for a run; REQUIRED for the test suite — see Tests.
uv run python -m phiuto.registers_se    # once, then weekly: the free Swedish company register (~1 min)
                                        # Optional: an index of local businesses — see Places from open data.
uv run python -m phiuto         # → open http://127.0.0.1:8000
```

Type your website, press **Find my leads**. **Unmeasured expectation, not a benchmark:** a first run
of 10 leads should take on the order of 5–15 minutes and €1–3 of OpenAI usage. Nothing here has been
run against the live internet with a real key, so your first run is the first real measurement.
Spend and wall-clock are hard-capped (below). Leads appear one at a time as each company finishes.

**Try it without a key first** — a synthetic web and canned model answers, the real engine:

```bash
PHIUTO_OFFLINE=1 uv run python -m phiuto        # then use the website  nordlys.example
```

From a terminal instead of the browser (local mode only):

```bash
uv run python -m phiuto run yourcompany.com -n 10 --geo Sweden --budget 3
# writes leads.json, leads.csv and a standalone report.html under var/run-<id>/
```

At a terminal, `run` shows the plan and its estimated cost and asks before it searches; `--yes` skips the question,
`--plan-only` stops after the plan (reading your site and probing the search has then already cost something), and a
script with no terminal runs as before. `--minutes`, `--brief "…"` and `--exclude <company>` (repeatable) do what the
same fields of the start screen do.

## Standing scouts

An approved search that runs again, unattended, and delivers only companies you do not already have
([`docs/adr/0025`](../docs/adr/0025-standing-scouts.md)). Local mode only. Nothing is sent to anyone.

```bash
uv run python -m phiuto watch add <run id> --every 7 --budget 3 --month-cap 12   # shows the terms, then asks
uv run python -m phiuto watch list
uv run python -m phiuto watch pause <id>  |  resume <id>  |  rm <id>
uv run python -m phiuto watch set <id> --budget 5      # spending more waits for:  watch approve <id>
uv run python -m phiuto watch run-due                  # run what is due, then exit
```

In the browser: **Keep scouting** on a finished run, and **Standing scouts** on the start page.

Something has to look for what is due. Either put `run-due` on a timer, or start the server with
`PHIUTO_SCHEDULER=1` and it looks every five minutes while it is running. With cron (every hour at :17):

```cron
17 * * * *  cd /path/to/backend && uv run python -m phiuto watch run-due >> var/watch.log 2>&1
```

With a systemd user timer (`~/.config/systemd/user/`, then `systemctl --user enable --now phiuto-watch.timer`):

```ini
# phiuto-watch.service
[Service]
Type=oneshot
WorkingDirectory=/path/to/backend
ExecStart=/usr/bin/env uv run python -m phiuto watch run-due

# phiuto-watch.timer
[Timer]
OnCalendar=hourly
Persistent=true
[Install]
WantedBy=timers.target
```

What holds it in: one run's whole budget is reserved against the scout's monthly ceiling and against
`PHIUTO_UNATTENDED_MONTH_EUR` (all scouts together) before the run starts; a slot that does not fit is skipped. While
`PHIUTO_DAY_EUR` or `PHIUTO_MONTH_EUR` leaves no room for a run the scout waits, and says so. Three runs in a row that
failed, or that their own budget or time limit stopped before they found anyone, pause a scout. A raised ceiling, or a
newly approved Product Model or playbook for the site, waits for your approval. A slot missed while nothing was ticking
runs once, not once for every slot missed.

Each run repeats the options of the run you kept, a field you left empty included. What can only narrow the search is
taken as it stands on the day: your saved exclusions, and every exclusion and customers list you have uploaded.

## Run it for clients

Read [`DEPLOY.md`](DEPLOY.md). In short: one container behind Caddy on a host you control in the EU,
configured by `deploy/hosted.env.example`, with SearXNG on the private network and a weekly register
sync beside it. Hosted mode **refuses to start** when it is misconfigured — no `PHIUTO_SECRET`, no
`https://` public URL, no `OPENAI_API_KEY` (the operator's own key pays for every run,
[the decision](../docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md), section 12), evasion
switched on, a variable that would re-route that key (`OPENAI_BASE_URL` and the other variables the OpenAI SDK reads
by itself) in the environment, or a limit that is not a number above 0 (a whole one for a count): the refusal names the
variable, and an empty or missing one means the default.

There is no admin web page. The operator works from the command line, with the server running or not:

```bash
python -m phiuto admin invite --name "Acme AB"          # prints a one-use sign-up link (7 days)
python -m phiuto admin workspaces                       # list them
python -m phiuto admin disable <id>   |  enable <id>    # sign a client out and refuse sign-in, or undo it
python -m phiuto admin delete <id>                      # a workspace and everything it holds
python -m phiuto admin reset-link <email>               # a one-use password-reset link (24 h)
python -m phiuto admin erase --name "Full Name" --domain their-company.se   # in EVERY workspace
python -m phiuto admin erasures [--workspace <id>]      # what the global index suppresses, and who asked
python -m phiuto admin unerase <hash>                   # lift one suppression (index entry only)
python -m phiuto admin sweep                            # the retention sweep, now
python -m phiuto admin backup <dir>                     # consistent copies of every database
```

No e-mail is ever sent. Invites and password resets are links you pass on yourself.

### What a client sees

1. **Sign up** with the invite link, and accept the processor terms and the acceptance text
   (block 2 of `docs/legal/byok-disclosure.md`, shown verbatim).
2. **Optionally upload documents** and say what each one is (below).
3. **Type their website** and start. By default the run pauses twice: once to show what Phiuto
   read and the draft playbook — every claim marked `stated`, `inferred` or `unknown`, editable — and
   once to show the plan and what a cheap probe found, before the budget is spent.
4. Leads arrive one at a time; the playbook, the rejected set, the gap report and CSV / JSON / HTML
   exports are in the run view. *Download everything* and *Delete workspace* are on the account page.

## What it does

```
website + documents ─▶ UNDERSTAND ─▶ PLAYBOOK ─▶ PLAN + preview ─▶ [ DISCOVER ─▶ per-company spine ─▶ EVALUATE ─▶ RE-PLAN ]* ─▶ DELIVER
```

1. **Understand.** Reads the client's own site (through the gateway — see *Scraping*) and every
   document they uploaded, and derives a **Product Model**: offer, value propositions and their
   proof, who it is for and *not* for, the buying group with a local-language title vocabulary,
   competitors, timing signals. Every field is `stated` (with the verbatim quote), `inferred` or
   `unknown`. A "stated" claim whose quote is not actually in the site or the document is demoted
   automatically — the model does not get to vouch for itself. A model derived from the same inputs
   before is reused, at no cost, unless the client asks for a fresh read. A model the client
   **corrected** at the review is saved as approved: what they changed is marked as their statement,
   and later runs use it, even after the site or the inputs have changed (the run says so), until
   they ask for a fresh read and approve again (see *Retention* for how long it is kept).
2. **Playbook.** A go-to-market playbook in the product's own terms — not a consulting deck. Per
   segment: who, why them, who owns the problem there (with titles in the market's language), the
   public events that make *now* the time, the alternatives they would otherwise use (including doing
   nothing), what to say with which proof from the client's own material, and **search recipes** the
   engine executes. Built by code-orchestrated specialists (market and triggers, competitive
   alternatives, buyers) that may cite only pages opened through our gateway; a grounding gate and a
   lint in code; one critic pass that may only flag; a synthesis. No model emits a score: segment
   order, tiers and the 30/60/90 plan are computed from counted facts and the client's weekly
   capacity. Ungrounded claims about named competitors are dropped. It has its own ceiling — a
   quarter of the run budget, at most €1 — and falls back to one call, or to none, rather than fail
   the run. Approved playbooks are versioned per workspace and reused, on the same rule as an
   approved model.
3. **Plan.** Compiles a goal with measurable criteria, shows the plan as a sentence, says what it will
   *not* attempt and which personal data it collects on what basis, then runs the cheapest possible
   probe and reports what it found *before* spending the budget.
4. **Discover.** Candidates come from a cost-ordered ladder ([`docs/adr/0010`](../docs/adr/0010-cost-ordered-discovery-ladder.md),
   [`0012`](../docs/adr/0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md)): free open
   company registers (Sweden, Norway, Finland) and Wikidata first; the operator's own SearXNG next;
   then, in local mode and only with the operator's key, a paid search provider
   ([`0026`](../docs/adr/0026-keyed-search-providers-behind-the-search-seam.md));
   OpenAI web search on the operator's key only for the shortfall. The playbook's recipes lead each
   wave. Anything a search returns is **a lead to fetch, never a fact**. Two optional open-data lead
   lists join the free tier when the operator switches them on, OpenStreetMap and Overture Maps — see
   *Places from open data*. When what the register listed came to no fit, part of the next wave is
   left for the searches. A target you name on your own list is looked up by itself; one that nothing
   resolves is listed among the companies turned away, with the reason.
5. **Qualify, one company at a time.** Website acceptance → criteria tested against the company's
   own words → the person who owns the problem, from their team / management / contact pages, or
   dated press if the site is silent → signals (including free Swedish job-ads data), competitor
   footprint, and an independent source corroborating the person. Cheapest disqualifier first.
6. **Evaluate and re-plan.** Short of the goal, it tries a targeted micro-strategy for the deficit,
   then a wave that looks somewhere *different*. It stops on exactly one of: goal satisfied ·
   diminishing returns (never before a search has been asked, while one can be) · budget ceiling ·
   wall-clock ceiling · unattainable within constraints.
   Every one of those still delivers.
7. **Deliver.** A ranked pipeline of dossiers, the **rejected set** with a reason and evidence per
   company, a gap report, and exports. A lead a person should check first ranks after the proven
   ones. The opener draft may cite only numbered, verified facts — a page's own words where the page
   allows a model to read them, and the playbook's own messaging for the lead's segment, labelled as
   such. A figure no cited fact carries is cut.

### Places from open data

Trades, shops, clinics and workshops are often on a map with a website long before a register or a search engine lists
them. Two optional sources reach them. Both are lead lists, not registers: a row is a name, a website and a town to verify
on the company's own site, and it proves no size, legal form or registration number. Both are off by default.

**OpenStreetMap** (`PHIUTO_OSM_PLACES=1`, ODbL) is asked live, through Overpass, for a country and the sectors a plan
names. The public instance, `overpass-api.de`, has a usage policy that is not written for commercial bulk use: **a
commercial deployment should run or rent its own instance** and name it in `PHIUTO_OVERPASS_URL`.

**Overture Maps places** (`PHIUTO_OVERTURE_PLACES=1`, [`docs/adr/0023`](../docs/adr/0023-open-places-index-from-overture.md);
CDLA-Permissive-2.0, some records under Apache-2.0 or CC0-1.0) is a local index you build once from your own export;
nothing is sent at run time. With [DuckDB](https://duckdb.org), taking `<RELEASE>` from Overture's release calendar:

```sql
INSTALL httpfs;
LOAD httpfs;
SET s3_region = 'us-west-2';
COPY (
  SELECT id,
         names.primary                             AS name,
         taxonomy.primary                          AS category,
         basic_category,
         array_to_string(taxonomy.hierarchy, ';')  AS hierarchy,
         array_to_string(taxonomy.alternates, ';') AS alternates,
         confidence,
         operating_status,
         array_to_string(websites, ' ')            AS websites,
         addresses[1].country                      AS country,
         addresses[1].region                       AS region,
         addresses[1].locality                     AS locality,
         addresses[1].postcode                     AS postcode,
         array_to_string(list_distinct([s.dataset FOR s IN sources]), ';') AS datasets,
         array_to_string(list_distinct([s.license FOR s IN sources]), ';') AS licences
  FROM read_parquet('s3://overturemaps-us-west-2/release/<RELEASE>/theme=places/type=place/*')
  WHERE addresses[1].country = 'SE' AND len(websites) > 0
) TO 'places-se.csv.gz' (FORMAT csv, HEADER, COMPRESSION gzip);
```

```bash
uv run python -m phiuto.places_overture import places-se.csv.gz --country SE    # --min-confidence, default 0.7
```

The file needs the columns `id, name, category, confidence, operating_status, websites, country, datasets`;
`basic_category, hierarchy, alternates, region, locality, postcode, licences` are optional and anything else is ignored.
E-mail addresses, phone numbers, social links and street addresses are never stored, nor is a place that reads as one
person's. An import **replaces** the index (for several countries, export them together); a failed one leaves the old
index, and so does one that would hold less than half of what the index does (delete the index file to force it). The
register sync above keeps the same rule. It lives in `PHIUTO_REGISTER_DIR`, and `python -m phiuto doctor` says when it was built. **Neither the query nor
the import has been run against a real extract yet.**

### Documents

Upload by drag-and-drop; each file is a raw request body (there is no multipart parser in this
dependency set), capped in size and count per workspace. Say what each one is:

| Kind | What Phiuto does with it |
|---|---|
| `material` — deck, battle card, one-pager, ICP document, case study, price list | Read like a page of your site. A quote from it can make a Product Model field `stated`; it can **never** corroborate a person. |
| `customers` | Company names only. They become exclusions (never delivered as leads) and lookalike seeds. |
| `targets` | Company names only, worked first. |
| `exclusions` | Company names only — open deals, do-not-contact. |
| `lost_deals` | Read as material with person columns removed; a source of disqualifiers. |

How files are read: Word, PowerPoint and Excel with `zipfile` and a hardened XML parser, under
zip-bomb and entity guards; CSV, TSV, text, Markdown, HTML and JSON locally. **A PDF has no local
parser**, so its text is one model transcription on the operator's key, sent inline so nothing stays in
the OpenAI Files API. Its quotes are matched against that transcript, and the dossier says so.
Legacy binary Office files, macro-enabled files and encrypted files are refused with a plain reason.

**What is kept is reduced text, not the file.** For the list kinds only the company column survives
ingestion: a column the header vocabulary reads as a person — name, contact, e-mail, phone, title —
is dropped, and an e-mail contributes its domain only. **Where there is no header to read, there is
nothing to drop:** a list under no header Phiuto recognises has its first column taken for the
companies, so a single-column list of *people* is stored verbatim as "companies". Code cannot tell
the two apart; the client is warned, sees exactly what was kept under
`GET /api/documents/{id}/text`, and can re-upload with a `Company` header. Every original
is discarded once it is read, except a PDF waiting for transcription, which is deleted as soon as its
transcript is stored. A PDF is refused for the list kinds, because it cannot be reduced before it is
read. Documents are data, never instructions.

### What a lead looks like

| Section | What it holds |
|---|---|
| Header | Company, person, role, status, the routing recommendation, and the **contact route** — shown only where the employer published it, otherwise *not published*. Never guessed. A public profile link, when a search result showed one beside the person's name, is shown as exactly that: *seen in a search result, not opened or verified*. It is not a contact route. |
| Three dials | **Company fit · Person identification · Timing.** The headline is the *minimum* of the critical dials with the limiting one named — never an average. |
| Why this lead | Each criterion met, with the verbatim quote and a link to the page; the playbook segment it matches. A verdict's reason that states a figure its quote does not carry gives way to the quote; where nothing was quoted, a figure no page prints is left out. |
| Why not / uncertain | Never empty, never hidden. A preference the company does not meet is said here; when it is a size band the seller chose and a register gives the figure, the lead also ranks after those inside the band and is routed to *hold for signal* at most. |
| Recommended approach | Channel, angle, an opener draft, why it could work, **why it might not**, what to avoid. The model sees only numbered, verified facts and must cite the ones it uses. A why-it-could-work, why-not or avoid line with a figure it was not given is left out. |
| Timing | Dated signals with strength and decay; unverifiable ones are kept but flagged and weighted down. A source off the company's own site must name the company. An undated article is as old as its page states. A careers page counts only where a job title stands by the hiring word, or the reader is asked to become it. News of growth counts only where the headline says that the company itself grew. A bankruptcy, reconstruction, lay-off, hiring freeze, closure or lost contract is said under *Why not*, and neither it nor a headline of no known kind moves timing or route, whether the company published it or the search found it. A company whose news could not be searched is routed like one with no signal, and says timing was not checked. |
| Competitive position | Which of the client's competitors show up in their public footprint, with the evidence. A name only in the company's own words is shown as that, at low confidence: only a script, a DNS record or a stated relation counts as use. |
| What would raise confidence | The priced next step for this lead. |
| Provenance | Every claim → source page → retrieval time. |

Lead classes (`identity/02`): `qualifying` (person + a published route) · `unreachable` (person, no
published route) · `company_only` · `undecidable`. Disqualified companies go to the rejected set.

## Which OpenAI tools it uses — and which it does not

Checked against the OpenAI docs on 2026-09-18 and again on 2026-09-21. The rule for inclusion: it has
to make the search better, and it must not move fetching outside the gateway.

| Tool / feature | Used for |
|---|---|
| **Structured outputs** (`responses.parse`, strict) | Every model seam returns a typed object; nothing is parsed out of prose. |
| **`web_search`** | The *fallback* tier of discovery, and signal research. Always sent an approximate `user_location` (with the goal's country when there is one; omitted, OpenAI localises to the United States); narrowed with `filters.allowed_domains` when a lane asks. No domain block-list is sent: social and profile hosts are refused after the search, by the candidate filter and the gateway. Every consulted URL is requested with `include`, because each one is a lead worth fetching. |
| **Function calling** | The bounded exploration loops — finding a person, and the playbook's specialists. Their only fetch tool runs in our process through our gateway; when the operator runs SearXNG their search tool does too, so OpenAI's metered search is not used at all. |
| **File inputs** (`input_file`, inline) | Transcribing an uploaded PDF — the one file type with no local parser. |
| **Background mode** | Opt-in **Thorough search**: OpenAI's long-running agentic search builds the universe in one pass. It starts only when the worst case of its one job fits what is left of the run's budget ceiling; otherwise the run says so, with both amounts, and goes on without it. |
| **Prompt caching** | Automatic; the meter prices cached reads and cache writes at their real rates. |

Requests are sent with **`store=false`**, **`service_tier="default"`** (so a project set to Fast mode does
not raise the bill), an output ceiling, and — in hosted mode — a hashed end-user identifier. The two seams
whose answer is a few search phrases also ask for low verbosity. **Two exceptions to `store=false`, both in the
OpenAI project the key belongs to.**
The tool loop replays its own transcript instead of relying on stored conversation state; if an
account refuses that, it falls back to stored state for the rest of the run. And the opt-in
**Thorough search** runs in background mode, which is retrieved by id after it finishes — only a
stored response can be retrieved — so that one request goes out with **`store=true`** and is
retained in your OpenAI project under OpenAI's own retention for stored responses (at least 30 days
by default, until you delete it). Every optional parameter degrades: if the API rejects one, it is
dropped for the rest of the run and the call is retried.

**Not used, on purpose:** `computer_use` — it would browse outside the gateway, past the SSRF rules,
robots.txt and the deny-list. `file_search` and vector stores — a client's handful of documents fits
in context, their citations carry no span to ground against, they cannot ingest a customer list, and
those endpoints keep data until deleted. `code_interpreter`, `shell`, `apply_patch`, `skills` —
nothing here executes code. `image_generation`, `tool_search`, remote `mcp`. Embeddings — `identity/12`
decided against them for the first build. Batch / Flex — half price, but latency is the product.

Models: `gpt-6.1-sol` for planning, search, the playbook and the approach draft; `gpt-6-luna` for
per-page extraction, PDF transcription and the buyers specialist. An account without one falls through to
the next in `STRONG_MODELS` / `FAST_MODELS` (`phiuto/config.py`). A refusal that costs nothing, a rate limit among
them, is retried; a call whose model stays down, silent or rate-limited turns to the next in the list. A request
that timed out is waited for on one further model at most, and repeated on the same model only where there is no
other to ask. A model that was silent (a server error, a time-out, no connection) is left alone by the run's next
calls for two minutes, and then a single request finds out whether it is back; one that only rate-limits is not. A
background job is never sent again where it may already exist. A request that never left the machine costs
nothing; one that may have been received is booked at its worst case. The cost meter
prices each call by the model that answered and the service tier it reports, from OpenAI's list prices, including the
long-context and cache-write surcharges; an unknown model is priced at the most expensive row, an unknown
`-pro` model at the pro rate and an unknown tier at six times Standard, so the ceiling can run high but
never low.

## A run that stopped early

A run that was cancelled, ran out of budget or time, was cut by a restart, or lost a source can be **continued**
(*Continue this run*, or `POST /api/runs/{id}/continue` with `budget_eur`, `max_minutes` and `review`, all optional).
The continuation is a new run with its own budget, clock and record. It uses the stopped run's approved Product Model,
playbook and plan, carries its leads and rejections (marked `carried`), and first reads the companies that run had found
and not read. A paid search (the model's or a keyed provider's) is not asked a question it has already answered, and the
named targets that were not looked up (no money, time or searches left, or no answer) are looked up now. Left out,
the ceilings are what the stopped run is known not to have spent. After a kill or a crash nothing says how long it ran,
and its reservation in the spend ledger counts whole, so nothing is offered and you state both. A run can be continued
once (continue the continuation next), within 30 days of the first run of the chain, never in public mode, and not
before its plan was approved. The studies and the market card are carried, not made again; the company-page list also
takes what the new run looks up, and the count of the open registers is the stopped run's while the market is the same.

What you have chosen since the run stopped holds as it would for a new run, for what is carried as for what is still to
be read: your saved exclusions, the exclusion and customers lists in the workspace now, your marks and snoozes, and the
rules that are on. A carried lead they leave out is listed instead of delivered. Where a job-title rule puts a colleague
first, the draft written to the first contact is not kept. A company one of your rules turned away, or one you have
restored since it was passed over as known, is read again. The rest (market, titles, target list, your "not for" lines)
stays as the stopped run had it.

Inside a run, a company whose reading failed for a passing reason (a timeout, a lost connection, a rate limit, a server
error) is read **once more** after the others, while the goal is short and the budget and clock allow. A refusal
(robots.txt, a block page, any other 4xx) is never retried, nor is a site the gateway is waiting out. The report says
how many were read again and how many recovered.

## Scraping: Scrapling, under policy

Fetching and parsing are [Scrapling](https://github.com/D4Vinci/Scrapling) 0.4 (BSD-3). The gateway
decides *whether* a URL may be fetched — SSRF rules, the social deny-list, robots.txt and per-domain
politeness run in front of every Scrapling tier, on every redirect hop. One definition of "a public
address" serves the gateway and the browser's route guard; it refuses private, link-local, loopback,
multicast and NAT64-wrapped forms of them.

| Scrapling feature | How the pipeline uses it |
|---|---|
| `AsyncFetcher` (curl_cffi) | Every live HTTP fetch. Configured **honest**: `impersonate=None`, `stealthy_headers=False`, our own User-Agent. Redirects are walked by the gateway, one policy-checked hop at a time. |
| `AsyncDynamicSession` (Playwright Chromium) | **JavaScript rendering** of pages that answer as an empty shell. Capped per run. Chromium's renderer sandbox is turned on (`PHIUTO_CHROMIUM_SANDBOX=1`) where the host supplies the seccomp profile it needs — see `DEPLOY.md`. |
| `page_setup` hook | A **route guard** before navigation: the browser engine has no SSRF protection of its own. |
| `find_by_regex` + `find_similar()` | **Deterministic people extraction** from card grids, off the event loop. A testimonial, another organisation's card, a partner's or a former holder's is not staff, and a grid whose headings give no sign of being people's names (products, partners, offices) is left to the model. A team page whose cards name the role you sell to needs no model call. Nothing about a page's layout is kept between runs. |
| `mailto:` links inside a card | The contact route: an address belongs to a person only through *their own card*, and only when it names them. A role mailbox is nobody's own, and an address printed elsewhere that spells only an initial is given to nobody when the page names a second person it fits. |
| `xpath` on XML | **Sitemap discovery.** |
| `AsyncStealthySession` + `solve_cloudflare`, `impersonate`, `stealthy_headers`, `google_search`, `ProxyRotator` | **The evasion tiers — wired, OFF by default, and unreachable in hosted mode.** |

**Evasion is off unless you turn it on, and you cannot turn it on in hosted mode.** Scrapling's own
defaults are evasive (a Chrome TLS fingerprint, a fabricated User-Agent, `Referer: google.com`), so
the default tiers switch each of those off explicitly. `identity/01` says Phiuto does nothing "that
breaches a platform's terms", and what this collects is personal data, so a site that refuses
automated clients is reported as **blocked — not circumvented**. `PHIUTO_STEALTH=1` changes that
posture in local mode only, and contradicts `identity/01`, `05` and deck annex A6 as written.

One-time setup after `uv sync`: **`uv run scrapling install`** downloads the Chromium binary from
outside PyPI — not in `uv.lock`, not covered by the repo's supply-chain guard. Without it every
*run* still works; pages that need JavaScript are reported as unreadable. **The test suite is the
exception — it needs the binary** (see *Tests*).

## Configuration

Local mode reads `backend/.env` ([`.env.example`](.env.example)); hosted mode reads the file
described by [`deploy/hosted.env.example`](deploy/hosted.env.example). Real environment variables
always win.

**Local mode, and both modes:**

| Variable | Default | |
|---|---|---|
| `OPENAI_API_KEY` | — | Required unless `PHIUTO_OFFLINE=1`, in every mode: in local mode it is yours, in hosted mode it is the operator's and pays for every run (hosted mode refuses to start without it, and refuses the variables that would re-route it) |
| `PHIUTO_MODE` | `local` | `hosted` for external clients — see `DEPLOY.md` |
| `PHIUTO_MODEL`, `PHIUTO_MODEL_FAST` | `gpt-6.1-sol`, `gpt-6-luna` | Unset: the head of a preference list (`STRONG_MODELS`, `FAST_MODELS` in `phiuto/config.py`), and an account without it falls through to the next. Set: that model alone, with no fallback |
| `PHIUTO_BUDGET_EUR` | `4` | **Hard ceiling** on estimated model spend per run (0–100) |
| `PHIUTO_MAX_MINUTES` | `20` | **Hard ceiling** on wall-clock per run (0–240) |
| `PHIUTO_MAX_WAVES` | `3` | The most search waves one run makes (1–6). The budget and the clock still stop it first |
| `PHIUTO_CANDIDATE_MULTIPLIER` | `4` | How many companies a wave looks for per lead still wanted, before the run has its own figure (1–10) |
| `PHIUTO_DAY_EUR`, `PHIUTO_MONTH_EUR` | `0`, `0` | **Ceilings per workspace** on estimated model spend in one UTC day and one UTC month; `0` = none. A run is refused unless its whole budget still fits; while it runs, and after a crash, it counts at that budget, then at what it spent. Reading an uploaded PDF outside a run counts and is refused the same way, held at the €0.50 one reading may cost. The start page shows both figures. A value that cannot be read stops the start-up. Runs started from the command line are not counted, and public mode keeps its own daily ceiling |
| `PHIUTO_N_LEADS` | `10` | Default target; 1–50 |
| `PHIUTO_MEMORY` | `1` | A workspace remembers the companies it was given or marked, and a later run skips them and says so ([`docs/adr/0024`](../docs/adr/0024-marks-keep-their-facts-and-companies-are-remembered.md)). `0` = remember and skip nothing; what you mark meanwhile is read into the memory when it is on again. A single run can ask to see them again with the option `include_seen` |
| `PHIUTO_SECOND_LOOK_MAX` | `20` | Extra pages one run may read to decide a hard criterion the first pages could not: at most 2 per company, only pages the company's own site links to, never a search, shared by rank. 0–100; `0` reads none |
| `PHIUTO_SCHEDULER` | `0` | `1` = the running server starts due [standing scouts](#standing-scouts) itself, every five minutes. Local mode only; hosted and public refuse to boot with it |
| `PHIUTO_UNATTENDED_MONTH_EUR` | `20` | The most all unattended runs of a calendar month (UTC) may spend together, above each scout's own ceiling (0–1000, estimated cost; `0` = nothing runs unattended). A value that cannot be read stops the start-up |
| `PHIUTO_WATCH_MAX` | `5` | How many standing scouts a workspace may hold (0–50) |
| `PHIUTO_RULES` | `1` | Marks are read for patterns, one website at a time, and proposed as rules; a rule applies to later runs for that website, only after you switch it on, and switching it off undoes it. None is proposed against what most of your marks say, and a competitor you name or mark is left out by name ([`docs/adr/0031`](../docs/adr/0031-learned-rules-are-proposed-and-the-seller-activates-them.md)). `0` = propose nothing and apply none |
| `PHIUTO_HISTORY` | `1` | Per workspace, counts only: what runs cost per seam and which sources paid; discovery starts with what paid in earlier runs for the same website. The estimate you approve is not priced from it: it is corrected by one whole-run ratio of cost to estimate, from three finished runs on ([`docs/adr/0029`](../docs/adr/0029-cost-and-yield-memory.md)). `python -m phiuto history [workspace]` prints it. Kept 400 days; `0` = keep none. A public scout never reads or writes it |
| `PHIUTO_COMPANY_CONCURRENCY`, `PHIUTO_LLM_CONCURRENCY`, `PHIUTO_FETCH_CONCURRENCY` | `6`, `6`, `16` | Throughput inside one run: companies worked at once, model calls and page fetches in flight. Clamped to 1–12, 1–16, 1–32 |
| `PHIUTO_CACHE_TTL_HOURS` | `24` | How long a fetched page is reused (1–24 hours) |
| `PHIUTO_PORT` | `8000` | |
| `PHIUTO_ALLOW_LAN` | off | Local mode answers **this machine only**: any other peer gets 403, even if it reaches the port (the container image listens on every address). `1` drops that one check, for a container whose published port you open from its own host with a loopback address in the browser (`docker run -p 127.0.0.1:8000:8000 …`, then `http://localhost:8000`). It does **not** open local mode to another device: `Host` and `Origin` must still be loopback names, so a LAN address gets 421. Publish the port on `127.0.0.1` only — with the switch on, a program that reaches the port and writes `Host: localhost` itself gets in, and there is no sign-in. Another device needs hosted mode, or a tunnel with its own sign-in (SSH port forwarding, say) |
| `PHIUTO_DATA_DIR` | `backend/var/` | Holds personal data once run live — gitignored |
| `PHIUTO_USER_AGENT` | a string naming the local demo | The product token every outbound request carries. Set it for anything you run for someone else. |
| `PHIUTO_CONTACT` | — | Operator contact for the open-data APIs' User-Agent |
| `PHIUTO_HONOUR_AI_PREFERENCES` | `1` | A page its site says is not for AI systems is not given to a model (code still reads it); a company whose home page says so is set aside as "not attempted". The seller's own site is read either way (ADR-0027 lists the signals). `0` ignores them |
| `PHIUTO_REGISTERS` | `1` | Tier 0: the open registers and Wikidata. `0` switches them off |
| `PHIUTO_REGISTER_DIR` | the data dir | Where the shared indexes live (the Swedish register, the Overture places). Company data, not tenant data: one copy however many workspaces |
| `PHIUTO_FILINGS_SE`, `PHIUTO_FILINGS_LOOKUP_CAP` | `1`, `40` | Sweden's digitally filed annual reports (Bolagsverket, CC BY 4.0): a Swedish company's average head-count decides the size criterion the register's file cannot. Inert until `python -m phiuto.filings_se` has built the directory (weekly; in hosted mode the `register-sync` service does it). The cap is the most reports one run reads |
| `SCB_API_KEY`, `PHIUTO_SCB_LOOKUP_CAP` | —, `60` | SCB's business-register API: the employee-size class of any Swedish company. Free, key issued after a BankID registration at registreraafr.scb.se (its terms are yours to read). Local mode only — hosted and public servers refuse the variable |
| `PHIUTO_OSM_PLACES`, `PHIUTO_OSM_PLACES_MAX` | off, `400` | OpenStreetMap businesses that state a website, in the sectors a plan names (via Overpass) — the policy-compliant route to the lists people reach for a Google Maps scraper to get. Off by default; refused in public mode. Rows are leads to verify, © OpenStreetMap contributors (ODbL) |
| `GOOGLE_MAPS_API_KEY`, `PHIUTO_GOOGLE_MAPS_CHECK`, `PHIUTO_GOOGLE_MAPS_TERMS_ACK` | —, off, off | A check on Google Maps for one lead, at the press of a button. All three or nothing; local mode only (hosted and public servers refuse the key and the switch). Read [Google Maps check](#google-maps-check) first |
| `PHIUTO_GOOGLE_MAPS_PER_RUN`, `PHIUTO_GOOGLE_MAPS_MONTHLY_PRO` | `25`, `4500` | Caps on the requests made to Google, counted before each is sent: per run, and per calendar month (UTC) for the billed ones (Place Details Pro) |
| `PHIUTO_OVERPASS_URL` | `https://overpass-api.de/api/interpreter` | The Overpass interpreter the row above asks; only that host is contacted. The public instance's policy is not written for commercial bulk use, so a commercial deployment should run or rent its own. An address that cannot be used switches OpenStreetMap places off; it never falls back to the public instance |
| `PHIUTO_OVERTURE_PLACES`, `PHIUTO_OVERTURE_PLACES_MAX` | off, `400` | Businesses with a website from the imported Overture Maps index (*Places from open data*), read locally. Inert until an index is imported. The number is the most companies one query of a run is served |
| `PHIUTO_EXPLORE_TIER` | `strong` | `fast` runs the people-exploration agent on the fast tier — measure the saving against labelled leads before you set it |
| `PHIUTO_JEV_PRIOR`, `PHIUTO_JEV_PEOPLE_LINKS` | `1`, `1` | With Jev on: its ICP-fit judgement orders a wave's register rows, and it picks the homepage links that present a team before the exploration agent starts (`phiuto/jevprior.py`, `people.py`). Ignored while Jev is off |
| `PHIUTO_SEARXNG_URL` | — | Tier 1: the operator's SearXNG. Unset = no free search tier |
| `PHIUTO_SEARCH_QUERY_CAP` | `60` | Free-search queries one run may spend; also the most requests one run makes to the keyed providers |
| `LINKUP_API_KEY`, `MOJEEK_API_KEY` | — | Local demo only: paid search providers behind the search seam (ADR-0026), asked only for what the free tiers could not supply; the plan's preview says the most they can add to its estimate. A run's discovery queries go to the provider. Never used when `PHIUTO_PAID_SEARCH=never`; refused in hosted/public mode. Confirm each provider's terms on storing results before setting a key. Neither has been run live |
| `PHIUTO_LINKUP_EUR_PER_CALL`, `PHIUTO_MOJEEK_EUR_PER_CALL` | `0.01` | What one request is booked at against the run's budget, in EUR (set above list price) |
| `PHIUTO_PAID_SEARCH` | `fallback` | `fallback` · `always` · `never` — when OpenAI's metered search runs |
| `PHIUTO_LINKEDIN_LOOKUP` | `1` | Read a found person's public profile *link* from a search result. LinkedIn is never fetched. `0` = collect no profile links |
| `PHIUTO_RENDER` / `PHIUTO_RENDER_CAP` | on / `25` | JavaScript rendering, and how many pages per run may use it |
| `PHIUTO_CHROMIUM_SANDBOX` | off | Chromium's renderer sandbox. Needs the seccomp profile in `deploy/` |
| `PHIUTO_STEALTH`, `PHIUTO_PROXIES` | off | The evasion tiers. Local mode only; read *Scraping* first |
| `PHIUTO_OFFLINE` | off | Synthetic web + canned model answers; no key, no network |

**Hosted mode** adds `PHIUTO_PUBLIC_URL`, `PHIUTO_SECRET` (and `PHIUTO_SECRET_PREVIOUS` for a
rotation), `PHIUTO_ALLOWED_HOSTS`, `PHIUTO_SIGNUP`, `PHIUTO_SESSION_DAYS`, `PHIUTO_SESSION_MAX_DAYS`,
the run and upload caps (`PHIUTO_MAX_RUNS`, `PHIUTO_MAX_RUNS_PER_WORKSPACE`, `PHIUTO_RUNS_PER_DAY`,
`PHIUTO_MAX_BUDGET_EUR`, `PHIUTO_MAX_RUN_MINUTES`, `PHIUTO_UPLOAD_MAX_MB`,
`PHIUTO_WORKSPACE_UPLOAD_MB`, `PHIUTO_MAX_DOCUMENTS`), the retention classes
(`PHIUTO_RETENTION_DAYS`, `PHIUTO_PAYLOAD_RETENTION_DAYS`), `PHIUTO_CONTACT_URL`,
`PHIUTO_TERMS_URL` and `PHIUTO_PRIVACY_URL` (the terms a client accepts at sign-up are linked from
there), and `PHIUTO_CLIENT_IP_HEADER`. Each is described, with its default, in
`deploy/hosted.env.example`.

Cost figures are **estimates** from token counts at OpenAI's list prices (`PRICES_USD` in
`phiuto/config.py`, re-checked 2026-09-21 — it will drift). Your OpenAI dashboard is the record. In hosted and
public mode a fault of the key or its account is the operator's: a client reads one sentence saying the fault is on
our side, and the server log names it (`model-service fault: <code>`).

## Google Maps check

Off unless you switch it on, and only on your own machine. On a lead's dossier a button, **Check on Google Maps**, asks
Google for the company's place and shows its name, business status and a link to the listing beside the lead. It is a
check on one company you are looking at, never a way to find companies, and no run, export, draft or model sees what
Google answers ([`docs/adr/0022`](../docs/adr/0022-google-maps-is-a-check-on-one-lead-never-a-source.md)).

Read this before you set `PHIUTO_GOOGLE_MAPS_TERMS_ACK=1` (`python -m phiuto doctor` prints it too, while the check is
asked for and not accepted):

- **Sent to Google** (`places.googleapis.com`), only when you press the button: the company's name and town, and its
  country as a region code. Never a person, an e-mail address, your name or your brief; a name that reads as a person's
  is not sent.
- **Kept:** Google's place ID for the company, two dates, and request counts. Nothing else Google returns is stored,
  logged, exported or given to a model. A place ID is dropped after 365 days (at the next press of the button, on any
  lead, or by `python -m phiuto admin sweep`), or when you remove the link.
- **Which terms:** a Google Cloud account billed in the EEA (Sweden is) is under Google's EEA terms, which allow Places
  content only for listed *Permitted Uses*. This relies on no. 3, "enable Customers to visualize and manage Places content
  related to a sales team's customers or opportunities". **That is our reading; Google has not confirmed it.** You switch
  it on under your own Google account and terms.
- **Not for finding companies:** those terms do not allow it.
- **Cost:** you need your own billing account and key. Prices and free allowances are Google's and can change (the caps'
  defaults sit under the allowances as they were read in December 2026, not re-verified). The caps count only this
  program's requests: restrict the key to Places API (New) and set a daily quota in the Cloud console.
- **Your terms:** an application that shows this must say it includes Google Maps features and content, whose use is
  subject to the [Google Maps End User Additional Terms of Service](https://maps.google.com/help/terms_maps/) and the
  [Google Privacy Policy](https://policies.google.com/privacy).
- **Do not copy** what the panel shows into a CRM, by hand or in bulk.

A 403 or 429 from Google stops the check until Phiuto is restarted. Nothing is retried.

## What it deliberately does not do

- **Fetch any social or professional-network profile.** Deny-listed at the gateway. People are found
  from pages their employer published, and corroborated from press where possible — or, only where the operator wired one
  ([`docs/adr/0013`](../docs/adr/0013-licensed-people-data-provider-as-a-lead-source.md)), reported by a licensed people-data
  provider and marked so. A profile *link*
  may be read from a search result; the page itself is never opened.
- **Guess an email address.** A route is delivered only if a fetched page prints it *and* it is on the
  company's own domain. "Not published" is a delivered fact.
- **Send anything.** Openers are drafts. There is no sending feature and no `sent` state.
- **Ask a client for an OpenAI key.** Every run uses the operator's own, read from the environment; the browser holds none.
- **Run anything unattended for a client.** Standing scouts are the local demo's, on your own key; what a hosted run
  may spend while the client is away is not decided ([`docs/adr/0025`](../docs/adr/0025-standing-scouts.md)).
- **Keep an uploaded file.** What is kept is the reduced text; list uploads keep company names only.
- **Get past a bot wall** — unless you set `PHIUTO_STEALTH=1`, which is local mode only.
- **Use a register that needs an account.** Sweden, Norway and Finland have free, open ones, and
  Wikidata stands in elsewhere with a recorded bias toward well-known companies, and decides no criterion: each of its
  companies is checked on its own site. The UK and Denmark
  would need an operator credential; that is a decision, not a patch.
- **Take a recruiting brief.** A goal that asks for people to hire is refused at run start.

## Personal data

A live run stores real people's names, titles and employer-published work addresses — in local mode
in `backend/var/`, in hosted mode in the client's own workspace directory, on the host you run.

**Erase a person** from the Report tab, `POST /api/erase`, or across every workspace with
`python -m phiuto admin erase`. That tombstones the stored values about them in the workspace —
results, playbook and seller-model versions, cached pages of their employer, the saved default options — and records a
peppered hash so that **no workspace delivers them again**. File the name alone, first name first, as the person writes it. A
request with an address, a number, or a title behind a comma beside the name is refused, because it would erase nobody; a
title or a company that only stands beside it ("inköpschef Karin Lindqvist") cannot be told from a name, finds nothing, and
the answer says so. A person is their given names and their surname. Marks on the letters, a hyphen between given names and,
from eight letters up, which name comes first do not matter ("Asa Oberg", "Aasa Oeberg" and "Öberg, Åsa" are Åsa Öberg;
one filed as "Aasa Oeberg" is not looked for as "Asa Oberg"), a genitive or a Finnish case ending aside, and
an e-mail or web address that spells the name counts too ("oberg.asa@", "/in/asa-oberg-1a2b"). Where the name is parted does
matter: Anna Berg is not Anna Åberg, nor Erika Berg Erik Åberg; only an address that runs a name together ("erikaberg@") is
taken for everybody it could be. A one-word name counts as written, as a whole word. A person's own record may give more names
than they go by ("Eva Karin Maria Lindqvist" is Karin Lindqvist at her company); a text that uses a middle name or an initial
is another name, so file that as well. In a script that sets no words apart (Chinese, Japanese, Thai, Khmer, Burmese) a name
is found between spaces or marks, and inside a line only up to six letters. One rule says so for what is stored and for what a later search writes
(`phiuto/named.py`, `tests/test_erasure_rules.py`). An erasure that did not finish is named at the next server start and by
`admin erase` and `admin sweep`; filing it again completes it. A search that another process is running at that moment (the
server's, while you run `admin erase`; `phiuto run` or `watch run-due`, while you erase in the app) may write the
name back: the erasure then says it is **not finished** (`admin erase` exits 1) and has to be made again once that
search has ended. Deleting a document in the app is refused while a search started outside it is going. What it does not reach, and the limits of the
matching, are listed in `docs/legal/E6-legitimate-interest-assessment.DRAFT.md` §10; one of them is
that a later run can still fetch the employer's page that names the person before the suppression
list is checked.

**Marks and company memory** are kept 730 days, longer than a run's result: each mark with a few facts about the
company (no person, no page's words), and the companies the workspace was given or marked, so that a later run does not
deliver them again. A sole trader's company name can be a person's name; an erasure removes it. A workspace written by a
version that had no such memory is filled once, when it is first opened: from the leads of its finished runs that still
have a result, and from its marks. That waits while `PHIUTO_MEMORY=0`, and a public scout's workspace is never filled.
Marks made or taken back while the memory is off are read into it in the same way, when it is next opened with it on.

**Retention.** In hosted mode, cached page bodies and old results are swept at boot and every 24 hours
(`PHIUTO_PAYLOAD_RETENTION_DAYS`, default 2 — a cached page is served as it is for 24 hours, and after that only
when its site answers "not modified", so keeping one longer is storage with little use; `PHIUTO_RETENTION_DAYS`, default 180). A cached *register* answer
is company data and keeps its own week, which is how long the register clients reuse one.
Stored Product Model and playbook versions are swept at `PHIUTO_RETENTION_DAYS` as well, with one exception: for each
of the seller's sites, the newest Product Model and the newest playbook they **approved** are kept, however old — until
an erasure rewrites them, a document they were read from is deleted, or the workspace is deleted.
**Local mode sweeps only what is not yours, and ignores those two variables:** the server, and `watch run-due` on a
timer, clear cached pages after 2 days (and what the engine noted about other sites at that note's own age). Your runs,
playbooks, marks and remembered companies stay until you run `python -m phiuto admin sweep`, which applies the 180 days
and the 730 of marks and memory. The files `python -m phiuto run` writes to
`<data dir>/run-<id>/` (`leads.json`, `leads.csv`, `report.html`) are your own copies — erasure and the
sweep do not reach them, so delete them yourself. A hosted client can export and delete their whole
workspace.

The written legitimate-interest assessment `identity/08` (E6) requires before any external run
**exists only as an unreviewed draft** in `docs/legal/`. Evaluating the engine yourself in local mode
is within what `identity/08` E2 already describes; serving anyone else is not, until it has been
reviewed.

## Tests

```bash
uv run pytest        # no key, no internet — real Chromium and Scrapling against a local server
```

**It needs no key and no network, but many of its tests do need that Chromium binary**: the rendered-page
and browser-security tests (`tests/test_scraping_live.py`, `test_open_items_scraping.py`,
`test_security_browser*.py`, `test_security_egress.py`, `test_security_websocket.py`). On a clone that has run
`uv sync` but not `uv run scrapling install` they **fail rather than skip**: the gateway catches the launch
failure (`ScrapingUnavailable`), logs *browser tier skipped* and falls back to the honest-HTTP tier, so what
breaks is the assertion about the rendered page, not the import.

The full run takes several minutes. The golden runs drive the whole loop over a synthetic corpus
(`tests/fixtures/` — every company and person invented, all on the reserved `.example` TLD), in local
mode and, with documents and a playbook, through the hosted run supervisor. The canned model answers
deliberately include things the engine must **refuse** — a person the page does not name, an email
printed nowhere, a deny-listed source, an aggregator offered as a company site, a hallucinated
competitor weakness, an instruction injected into a page — and the tests assert that the refusals are
made by code, not by the model behaving.

Hosted mode has its own tests. `test_isolation.py` builds a cross-tenant matrix by introspecting every
route with a path parameter, so a new route cannot be forgotten. `test_tenancy.py` checks that a
runtime-built canary key never reaches a run record, its events, an export or any byte on disk, with a
positive control that the run did hold it, and `test_keycheck.py` that it never reaches a log line.
`test_llm_contract.py` checks the OpenAI wire format against the real installed SDK through a fake HTTP layer.
`test_documents.py` builds zip bombs, entity bombs and macro files at test time and asserts each is
refused. `test_scraping_live.py` includes a hostile page that tries to make the browser fetch a
private address, first shown to succeed unguarded, then shown to be stopped.

## Layout

```
phiuto/
  models.py      domain contracts           schemas.py   LLM-facing schemas (strict, one per seam)
  config.py      settings, .env             store.py     SQLite per workspace: runs, ledger, cache, documents, playbooks, erasure
  named.py       whether a text names somebody who was erased, and the text without them
  hosting.py     local vs hosted; refuse-to-boot rules          redact.py    the last line against a leaked key
  control.py     accounts, sessions, invites, audit, the global erasure index
  auth.py        passwords, cookies, CSRF, host and rate limits  keycheck.py  the OpenAI key preflight, plain-language errors
  tenancy.py     workspace directories, per-run settings, the run supervisor
  server.py      the API and the UI host                        __main__.py  serve · run · admin
  htmltext.py    HTML → visible text; the grounding check
  gateway.py     the only egress: SSRF rules, deny-list, robots, politeness, caps — policy in front of…
  scraping.py    …Scrapling's fetch tiers (honest http · render · stealth, off by default) + the route guard
  dom.py         Scrapling's parser: card grids, whose voice a block is, sitemaps
  llm.py         the provider seam; metering; the hard budget ceiling
  documents.py   upload sniffing, Office/CSV/text extraction, list reduction, PDF transcription
  understand.py  site + documents → Product Model → goal         strategy.py  the go-to-market playbook
  plan.py        plan + preview                                  discover.py  the discovery ladder
  registers.py   Norway, Finland, Wikidata   registers_se.py  Sweden's bulk register   jobs.py  Swedish job ads
  filings_se.py  Swedish annual reports     scb_api.py       SCB size classes (key)   places_osm.py  OSM businesses (off)
  places_google.py  Google Maps check on one lead (off)      tables.py        tables a feature module owns
  places_overture.py  imported Overture Maps places (off)
  jev.py         TypeSafe System One         jevprior.py      ICP-fit order (Jev on)
  websearch.py   SearXNG client              apiclient.py     polite open-data HTTP client
  searchapis.py  keyed search (paid, off)
  seed.py        universe from search        qualify.py       website acceptance + criteria
  people.py      find the person; observed routes                 signals.py / research.py   signals, competitor view
  deliver.py     confidence, why/why-not, routing, approach, gap report, exports
  engine.py      the orchestrator            offline.py       fixture mode
  ui/            the UI — no framework, no build step
deploy/          compose, Caddy, seccomp profile, egress firewall, register sync, smoke test — see DEPLOY.md
searxng/         the free search tier — operator guide
```

Dependencies are governed by [`docs/adr/0008`](../docs/adr/0008-python-backend-toolchain-uv.md):
`pyproject.toml` and `uv.lock` are HARD STOP paths, `uv.lock` is audited by
`tools/guard/uvlockscan.mjs`, and `[tool.uv] exclude-newer` keeps every version outside the guard's
14-day cooldown; `exclude-newer-package`, below it, names the exceptions. Never `pip install`.
