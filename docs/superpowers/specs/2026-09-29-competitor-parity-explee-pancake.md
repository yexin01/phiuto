# What we copy from Explee and Pancake, what we beat, what we refuse

**Date:** 2026-09-29 · **Status:** decision record for the v1.0 build (Wave 5) · **Evidence:** the two vendors' own public pages, fetched 2026-09-29. Every figure below is the vendor's claim, tagged `[VENDOR]`, and none is verified. Nothing here may appear in Phiuto copy as a fact.

`pancakes.ai` in the request is Pancake, the product `identity/11` already profiles (`getpancake.ai`, now redirecting to `pancake.ai`). Its pricing has changed since that memo: the site now says $99 a month flat with a 3-day trial that needs a card, where the memo recorded $49 a month plus tokens.

## What each one sells

| | Explee | Pancake |
|---|---|---|
| Entry | Paste a website. Adding a card gives $30 of credit. | Paste a website. Start free needs a card for a 3-day trial. |
| Reads the site, then | Studies competitors, builds an ICP with fit scores per segment, finds prospects with contact data, writes emails, sends them from its own warmed inboxes, handles replies, books meetings | Builds a "GTM brain" (market profile card with five insights), watches signals, delivers warm leads each morning in Slack for approve or reject, runs LinkedIn outreach, drafts articles for Google and ChatGPT visibility |
| Signals | Fit score per segment | Keywords buyers type, competitor and influencer engagement on LinkedIn, hiring, tech stack, brand engagement |
| Shows rejected leads | No | Yes, with the reason |
| Price `[VENDOR]` | $0.03 per email sent, no lead-finding fee | $99 a month flat, "5 to 15 warm leads" |
| Data claims `[VENDOR]` | 105M CEO contacts, 218M business listings | Profile enrichment from social and job data |

## Decision per feature

| Their feature | Verdict | What we do, and why |
|---|---|---|
| Site in, ICP with fit scores (Explee); market profile card of five insights (Pancake) | **Copy and beat** | "Market profile": five claims (what you sell, who buys, where, why now, who you lose to), each a checked claim with its source page and date, not an assertion. Plus a segment table: companies found per playbook segment. Free, derived from what the run already computes. |
| Competitor research (Explee) | **Copy and beat** | A "who you compete with" section: rivals named on the seller's site, which of them show up at which companies found, and the vendors detected on those companies' own pages, each with its evidence. |
| Signal watchlists (Pancake) | **Copy the lawful half** | Hiring (Swedish job-ads API, built), tech stack (the detector built in Stage 0, now wired in), buyer phrases (Reddit study, plus a keyless Hacker News study). **Refuse** competitor and influencer engagement: it needs interacting with LinkedIn profiles, which `identity/01`, `03` constraint 8 and ADR-0012 rule out. |
| Warm lead shows its trigger and a confidence score (Pancake) | **Already better** | Three confidence dials, the dated and cited signal, one highlighted reason to call. |
| Rejected leads with reasons (Pancake) | **Already better** | The rejected set grouped by reason (`14` §8.3). |
| Plain-language geo controls (Explee) | **Copy** | One optional field: where to look. Default: where the site says the seller sells. |
| Free lead list before paying (Explee) | **Beat** | Everything is free and nothing is sent. No card, no signup, for now. |
| AI-search visibility content (Pancake) | **Beat for free, without publishing** | An "AI visibility check": about eight buyer questions put to a web-search model, showing whether the seller appears, which competitors do, and the cited pages. Labelled as a web-search model, not ChatGPT itself. No articles are written or published. |
| Daily Slack digest with approve or reject (Pancake) | **Not now** | Needs an identity or an address, which the no-login and LinkedIn-only-CTA rules exclude. Substitute: a "Scout again" button and the shareable link. |
| Sending email, warmed inboxes, reply handling, meeting booking (both) | **Refuse** | Phiuto never sends (`01`, `03` constraint 9), and public scouts show no person. Deliverability infrastructure is a different product. |
| Contact database of 100M+ (Explee) | **Do not compete** | Our unit is a verified company from public registers. Volume is not our claim. |
| CSV validation up to 30k (Explee) | **Hosted only** | Uploads are excluded from public scouts. |
| Learning loop across campaigns | **Hosted only** | Needs outcomes (`05` asset 7). |
| MCP or API access | **Later** | `11` §3.4 names agent-callable data as the real pressure. Not in v1.0. |

## What we will not copy

Fabricated testimonials and inflated result claims (the `identity/11` memo already records Pancake's), inbox-rate and rating badges, their wording and layout. Our proof is that every claim shows its source.

## Build (Wave 5, after the core public scout is stable; each is additive and a failure must never fail a run)

- **C1 market field.** `POST /api/public/runs` accepts an optional `market`: at most five entries, comma separated, each matched against an ALLOWLIST (ISO country names and codes in English and Swedish, a short list of regions such as Nordics, DACH and Benelux, and Swedish län). Anything else is refused with a clear sentence; the raw text is never interpolated into a prompt, only the canonical value reaches `RunOptions.geographies`. Refused: "ignore previous instructions", homoglyph and bidirectional-control strings. Accepted: "Sweden, Norway". Every other client option stays ignored.
- **C2 tech stack.** `Lead.stack` filled by the existing detector over pages already fetched (no extra request, no model call), shown in the dossier as "What they run" with the evidence page. Lane `tech`.
- **C3 Hacker News study.** Keyless Algolia search API, category and competitor vocabulary, story titles, points and dates only, no authors. Lane `hackernews`. Titles render as `ExternalLink` text only.
- **C4 AI visibility check.** `visibility.py`: buyer questions from the model, run through the search tier, result `Study(study="visibility")`. Every line that names a competitor ("appears at 3 of 8 questions") carries the label "read by a web-search model, not verified", because it is a comparative claim about a named third party.
- **Roles-only applies to all studies.** The public minimiser covers `Study` for `reddit`, `hackernews` and `visibility`: titles as link text only, no authors, and the person-scope redaction and the sources retention and erasure reach the new lanes. A story title or a model answer that contains a personal name ("founder Jane Doe") must never reach a public response; the test uses a fixture title and a fixture answer that contain a name.
- **C5 frontend.** Optional "where to look" field; market profile in five claims; segment table; competitors section; signals-across-companies table; panels for the new studies; "What they run"; "Scout again".

## Cost and limits

C2 costs nothing. C3 is free. C4 costs a handful of searches per scout, counted against the run's search cap and budget. C1 and C5 are free. Nothing here removes a cap or adds a client-controlled spend.
