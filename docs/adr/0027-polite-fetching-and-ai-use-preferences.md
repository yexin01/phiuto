# ADR-0027 — Polite fetching: revalidate before re-reading, wait when asked, and honour a site's AI-use preference

**Status:** Accepted (2026-12-25) — built and tested against mock transports and a server on loopback. Never run against live sites.
**Decided:** 2026-12-25
**Review trigger:** an RFC from the IETF AIPREF working group, or a change to any signal listed under *Decision* 6; a site owner who says Phiuto read what they asked it not to; a model seam added that reads a candidate's pages.

> **Update 2026-12-25: the preference is now asked wherever a fetched page's words would reach a model.** This replaces the first item under *Not built* and what *Decision* 6 says about where the consequence lives.
> One question, `politeness.may_be_read_by_a_model`, answers it everywhere. It covers the company assessment and its second look, the people search and its exploration agent, signal extraction and the quote check, the playbook's study pages and discovery's list pages. A name, a title or a published address that code took from such a page is also left out of the prompts that would carry it: the role judgement, the signal research and the approach draft. A page or its words kept back is a row in the run's source ledger (`gateway_refused`, `meta.stage` `ai_preference`, `meta.seam` the step), not counted as one more page. The seller's own site is still read, and `PHIUTO_HONOUR_AI_PREFERENCES=0` keeps nothing back.
> Out of scope, because they are not pages this system fetched: search-result snippets, the model provider's own web search, and register and API records.
> Code reads every page as before: technology detection, postings a careers page declares for machines, e-mail and contact routes, the card and mark-up people parsers, a company's name from its own page, the newsroom, timeline, site-facts and job-board readers, and organisation numbers. A number read that way is a checked public register number, and the assessment's hints still state it.

> **Update 2026-12-25, third review: one way to fetch.** The seller spider (`crawl.py`) is removed. It ran in local mode
> only, a second way to fetch pages beside the gateway: no size limit, its own reading of robots.txt, its own pacing, and
> no word on AI use. Every mode now reads the seller's site as hosted clients always did, through the gateway: the
> homepage, the useful pages it links or its sitemap names, and up to three case studies below a customers page. What this
> record says about the spider, below, is history.
>
> The browser's own visit is an answer like any other: "too many requests" there slows the site down or rests it, an error
> it is given never takes the place of the page the plain request got, and its AI-use headers are read (they were not, see
> *Not built*). A robots.txt that starts with a byte-order mark is read; its first group used to be lost, and with it every
> rule of most such files.

> **Update 2026-12-25:** *Decision* 6, `noai` in a header. Two `X-Robots-Tag` lines arrive joined by a comma, so
> `googlebot: noindex` then `noai` cannot be told from one line that addresses both to Googlebot. The cautious reading is
> taken: a `noai` with no name of its own counts for every crawler, wherever it stands. `googlebot: noai` still does not.
>
> **Update 2026-12-25:** *Decision* 6, which robots.txt group speaks. "Naming our product token" is meant as the crawl
> rules match a name: it applies when it stands in the token, so a group for `Phiuto` speaks to `PhiutoDemo`. Of several
> names that apply the longest speaks for AI use (two as long: a refusal in either counts), else `*`.
>
> **Update 2026-12-25:** *Decision* 2, "the site is not asked again until then (at most an hour)". The server process
> remembers it, not only the run that heard it: site and time, in memory, so the next run of any workspace waits too and
> learns nothing of who asked. Nothing is written down, so a restart forgets it and a second process does not know it.
> The browser does not open a waiting site either; the seller spider keeps its own pacing and does not wait on it.
>
> **Update 2026-12-25:** *Decision* 4, "capped at 64 MiB". The cap counts each held page's body and what was parsed
> from it, several times the body. The count is an estimate (measured at most about an eighth under what is really held,
> on pages full of links), the cap is per run, and a long run now reads more of its older pages from the payload cache.

## Context

The gateway (`backend/phiuto/gateway.py`) is the only way a page enters a run. It enforced the safety rules well and the manners poorly:

* An ordinary page that loaded a vendor's challenge script, or said "are you a robot-integrator?", was reported as a bot wall. So were a plain 429 and 503, and a company behind one was rejected as having no usable website.
* A robots.txt that answered 5xx was worded "disallowed by robots.txt".
* Every page older than a day was downloaded again. Two stages asking for one URL at once fetched it twice.
* A fetch held one of the run's slots while it waited for a site's turn, and the wait counted against its deadline.
* robots.txt was read again in every run, and a name that does not exist was looked up again.
* The statements sites now publish about AI use of their pages were not read at all, and the pages went to a model.

Evasion stays off (ADR-0009). Nothing here makes the client look like something else, rotates an identity, or retries around a refusal.

## Decision

1. **A bot wall is a page that shows only the challenge.** 401 and 403 are judged as before. 429, 502, 503 and 504 are walls only with a challenge marker; otherwise they are `http_error`. Any other answer is a wall only when it has under 600 characters of visible text and a marker stands in the title or that text, or the markup is a challenge page's own.
2. **Ask again once, when asked to.** A 429, 502, 503 or 504 without a marker is retried once after `Retry-After` (seconds or an HTTP date; 1 s when none is named), up to 10 s. Asked to wait longer, the site is not asked again until then (at most an hour), and fetches meanwhile answer "asked to wait". A `Retry-After` on any other answer moves the site's next turn. After a 429 or 503 the site is paced at double its interval (never under 2 s, never over 30 s) for the rest of the run. A 429, a 5xx, a robots.txt that could not be read this time and a site being waited for make a company "not attempted", never "no website".
3. **Revalidate.** `payloads` keeps `etag` and `last_modified`. A stale page is asked for with `If-None-Match` / `If-Modified-Since` (RFC 9110 §13), only at the address that gave them; a 304 refreshes its age. Rendered pages keep no validator.
4. **Read once, wait outside.** Concurrent fetches of one URL are one request. A page is also found under the address that answered. A site's turn is waited for before a fetch slot is taken, and neither wait counts against the fetch deadline. The run's in-memory pages are capped at 64 MiB.
5. **Remember hosts across runs** (`host_memory`, per workspace): a robots.txt's directive lines, or that there is none, for 24 hours (RFC 9309 §2.4); a name that does not exist, for an hour. A robots.txt that could not be read and a passing DNS failure are not remembered. The table is swept after a day, is not in the owner's download, and is emptied by any erasure, because a robots path can spell a name. The offline fixture web writes nothing to it.
6. **A site's refusal of AI input is honoured** (`PHIUTO_HONOUR_AI_PREFERENCES`, default on). These, and only these, are a refusal:

   | Signal | Where | Published as |
   |---|---|---|
   | `Content-Signal: ai-input=no` | robots.txt group | Cloudflare, *Content Signals Policy* (contentsignals.org) |
   | `Content-Usage: [/path] ai-use=n` | robots.txt group | IETF Internet-Drafts `draft-ietf-aipref-vocab` and `draft-ietf-aipref-attach` |
   | `Content-Usage: ai-use=n` | response header | the same drafts |
   | `tdm-reservation: 1` | response header or `<meta>` | W3C Community Group Final Report, *TDM Reservation Protocol (TDMRep)* |
   | `noai` | `X-Robots-Tag` or `<meta name="robots">`, unaddressed or addressed to our product token | no specification: a convention, honoured because it can mean nothing else |

   A robots.txt group naming our product token speaks for us, else `*` (RFC 9309 §2.2.1); the longest matching path decides, and a refusal wins a tie. A line outside any group says nothing. The documents above could not be re-read while this was built (no network); the two AIPREF ones are drafts and may change.

   For a company the consequence is in `qualify.assess_company`: a candidate whose home page is refused is set aside before any model, the Jev screen included, with reason code `not_attempted`, stage `ai_preference`, "Their site asks not to be read by AI systems, so it was not given to a model." A refused about page or second-look page is kept from the model too. Code still reads organisation numbers from them. The seller's own site is exempt: the seller asked for it to be read.
7. **Smaller repairs.** Only HTML is rendered. A candidate's sitemap is read by the same function as the seller's, `Sitemap:` lines included. The seller spider follows no redirect itself: each target is queued like a link, after the gateway's policy and robots.txt have allowed it.

No new reason code or public key: the public view carries `not_attempted`, the sentence and the stage as it does for any rejection.

## Not built

* *Superseded by the update above:* the other readers of pages now ask the same question before a model sees a page.
* Not treated as a refusal: `ai-train=no` and `train-ai=n` (Phiuto trains nothing), `search`, `use=`, `noimageai`, `noarchive`, `none`, a `Content-Signal` response header, a `Disallow` aimed at another company's crawler, `llms.txt` and `ai.txt`.
* `/.well-known/tdmrep.json` is not fetched: one more request to every host.
* The headers of a browser's own navigation are not read; the plain HTTP answer's stand, and the rendered page's `<meta>` tags are read.
* A refused page is still cached like any page; it is read in full again when stale.
* The seller spider keeps Scrapling's own pacing, not the gateway's.

## Alternatives considered

**Do not fetch a refusing site at all.** The signals restrict a use, not access; robots `Disallow` is how a site restricts access, and it is obeyed.

**A new rejection reason.** Every consumer of the reason codes and the public vocabulary would change for a row that already means "not looked at, and not a finding about them".

**Trust Scrapling's robots handling in the spider.** It reads a redirected or failing robots.txt as "everything is allowed".

## Key files

| Path | Why it matters here |
|---|---|
| `backend/phiuto/politeness.py` | `Retry-After`, pacing, the AI-use signals and what they keep from a model, `host_memory` |
| `backend/phiuto/gateway.py` | retry, revalidation, coalescing, slots |
| `backend/phiuto/scraping.py` | `looks_blocked` |
| `backend/phiuto/qualify.py` | a company set aside for its preference; "not attempted" for 429 and 5xx |
| `backend/phiuto/tables.py` | the `host_memory` entry (ADR-0030) |
| `backend/tests/test_politeness.py` | every rule above |
