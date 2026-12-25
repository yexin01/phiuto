# Phiuto — security and data-protection overview

> **DRAFT for founder review. Not legal advice. Not a certification.** Describes the code as of **2026-09-29**. Statements in §2–§6 are traced to code (`EVIDENCE.md` gives the place and the test for each); anything specified but not built yet is marked *(being built)* and listed in §8, in plain words. `[TO FILL]` marks a fact only the operator can supply.

## 1. What Phiuto is and does with data

**One product: the scout.** A client types their company's website; Phiuto finds companies that fit what they sell, the signals that make now a good time, and **the role to contact** ("Head of Operations"). **There are no accounts, no sign-up, no passwords, no uploads and no API key to provide** (founder decisions 2026-09-28/29). Phiuto runs every search on **its own OpenAI key and pays for it**; the key never leaves the server.

| | |
|---|---|
| Controller | Phiuto `[TO FILL: legal entity]` |
| What a client gives | Their website, optionally where to look, and optionally a short offer and up to five roles to sell to (free text, roles and offers only: the service refuses names, contact details, links and instructions) |
| What a client gets | Companies, dated signals, the role to contact, sources for every claim — **no person names, profile links or personal quotes** |
| What Phiuto reads | Public company websites, official registers, job adverts, public search results. It does not log in anywhere, does not fetch LinkedIn and does not buy data |
| Where results live | Behind an unguessable link, for 30 days or until the client deletes them |

Account mode (sign-in, workspaces, uploads, named contacts) exists in the code base but **is not deployed** and must not be switched on without its own review (§8.5).

## 2. Access to a scout

- **No accounts, no cookies**: there is no password to steal or stuff and no session to hijack; the scout sets no cookie and uses no browser storage for tracking. (The booking page's Calendly frame, once built, is Calendly's own document and may set its own cookies; see §6.)
- **The link is the key, and it is strong**: a 128-bit random token. Only its SHA-256 is stored, so a copy of the database or a backup opens nothing. A malformed, unknown or deleted link gets the same answer.
- **The link stays out of the website's logs**: the token sits after `#` in the address, which browsers never send to a server, and the results page sets `Referrer-Policy: no-referrer`. The scout then presents the token to Phiuto's API; the reference deployment keeps no access log there, and keeping it out of the hosting platform's request logs is a requirement of the Vercel design (§8.9).
- **Only the browser that started a scout can delete it**: deletion needs a second 128-bit secret, compared in constant time. Every scout is deleted after 30 days regardless, and each deletion is recorded (ids only). *(being built)* A command that re-applies those deletions after a backup restore.
- **Operator surfaces are command-line only.** There is no HTTP admin endpoint.
- *(being built)* The public routes that serve these links (§8.4).

## 3. How data is protected

- **In transit**: TLS at the edge; the API adds `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, a `default-src 'self'` CSP with `frame-ancestors 'none'`, `nosniff` and HSTS on every response.
- **Secrets**: never in an image or build context; hidden from object `repr`s; log records are scrubbed process-wide; no request path, IP address or credential is logged.
- **The OpenAI key** is held in the server's environment only: never sent to a browser, and never given to the browser process that renders web pages (a test checks the real process tree).
- **Visitors are not tracked**: the IP address is used only in memory, for abuse limits, and never written to disk; OpenAI receives a keyed pseudonym of it so abuse can be stopped without identifying anyone.
- **Minimisation by construction**: people are not looked up at all; the Swedish register import drops sole traders and any non-company number at parse time; job-ad requests ask only for non-personal fields; filings are read for numeric tags only, never signatories.
- **At rest**: see §5 and §8.9.

## 4. How Phiuto is kept from being turned against itself

Phiuto fetches pages chosen by other people, so the fetch path is a security boundary.

- **Outbound gateway**: http/https only, ports 80/443, no credentials in URLs, no IP literals, a deny-list of social platforms, **every resolved address must be public** (IPv6 only inside global unicast space), and redirects are followed by hand so each hop is checked again.
- **Connections are pinned to the address that was checked** (this is what stops DNS rebinding): page fetches (those of the client's own site included), the browser that renders JavaScript pages and `robots.txt` reads all connect through a per-scout local proxy that looks the name up once, requires every answer to be public and connects to exactly that address. A name that answers differently the second time is refused and reported as refused. Name lookups have their own bounded pool, so a hostile DNS server cannot stall other visitors' scouts. Not covered: the fixed API hosts Phiuto itself calls (OpenAI, company registers) — destinations that are configuration, not visitor input.
- **robots.txt is honoured** on every tier, fail-closed on errors; a site that blocks automated clients is reported as blocked, not circumvented. Evasion features are off and refused at boot.
- **The browser that renders JavaScript pages** runs with service workers, downloads and WebRTC blocked, a per-request route guard (its own deny-list check included), an allowlisted environment, a wall-clock limit that kills a page which will not finish, a limit on the size of the page it may build, a limit on what it may write to disk (the browser is killed and restarted past it), and, where the host allows it, Chromium's own sandbox (§8).
- **Traffic cannot be redirected by configuration**: the OpenAI base URL is pinned in code; proxy variables (`NO_PROXY` included: libcurl reads it itself and would connect to the hosts it lists without the pinning proxy) and `OPENAI_LOG` are refused at boot in any letter case.
- **Hostile page text**: prompts label page content as data; a signal counts only when its quote is found verbatim on a page Phiuto re-fetched itself; instruction-shaped text is withheld, invisible characters and Unicode tag characters cannot hide it; a scout shows companies and roles, so an e-mail address, phone number, handle or profile link in any text is withheld whole, whoever wrote it, and a name split over a line break is still a name; the model may open only addresses that Phiuto's own tools showed it (or, with the provider's search, plain addresses with no query string), so injected text cannot make it carry data out in a URL; regular expressions that run over page text are linear (tests pin it). *(being built)* Names that appear inside quoted page text are removed before results are stored or shown (§8.4).
- **Spending cannot run away** (Phiuto pays for every scout): the server will not start without a daily ceiling; spend is **reserved before** a scout starts and settled after, so a crash cannot overspend; one live scout per visitor; a per-visitor share of the day; a global concurrency cap; per-call output ceilings; per-scout budget and time limits. *(being built)* Per-address rate limits, charged by the public routes. The hard stop is the OpenAI account's own prepaid limit (§8.7).
- **Exports** neutralise spreadsheet formula injection, escape all HTML and link only http(s).

## 5. Infrastructure

The founder's chosen hosting (2026-09-29) is **Vercel for the site and the API**, with one isolated microVM per scout (`VERCEL-ARCHITECTURE.md`); that design is **not built**. What exists today is a reference self-hosted deployment (docker compose): non-root containers, read-only root filesystem, all capabilities dropped but one, `no-new-privileges`, seccomp and the Chromium sandbox, memory and process limits, images pinned by digest, only the proxy exposed, an egress firewall dropping private, link-local, metadata and loopback ranges, and builds from a hash-pinned lock. None of §5's reference controls may be quoted as a property of the Vercel deployment.

## 6. Personal data: what exists, how long, how it goes

| Data | Kept | Then |
|---|---|---|
| The client's website and scout results (companies, roles, signals) | 30 days, or until the client deletes the scout | whole scout deleted |
| Cached copies of fetched pages (may incidentally contain names) | 2 days | deleted by the daily sweep |
| Cached register answers (company data) | 7 days | deleted |
| Visitor IP address | memory only, for rate limits | lost on restart; never written |
| Logs | no access logs; errors carry type and stack frames only | `[TO FILL: age limit]` |

- **Erasure**: `admin erase --name … --domain …` walks every scout, purges cached pages by domain and name, and removes parser fingerprints with `secure_delete`. Requests go to `[TO FILL: contact address]`, answered within `[TO FILL]`.
- **OpenAI**: requests are sent with `store=False`. *(being fixed)* A provider-error fallback can still switch one run to stored state (§8.6).
- **No cookies, no local storage for tracking, no analytics, no third-party script** on the site or the scout today: nothing needs a consent banner. **One planned exception, not built:** the prospect's booking page embeds Calendly's own scheduling page in a frame. Calendly may set cookies and sees the prospect's address there, so the frame must load only after the prospect opens it, the page must say so, `frame-src` must name `https://calendly.com` and nothing else, and this paragraph, `EVIDENCE.md` and the privacy notice must be re-read the day it ships (`booking.py` `embed_url`; review items in `internal/AUDIT-2026-09-28.md`, "Booking review").

## 7. Sub-processors and transfers

See `SUBPROCESSORS.md`. Data goes to **OpenAI (US)** for every model call and web search, on Phiuto's own account, and, in local mode only and while its key is set, excerpts of company pages go to **TypeSafe ("Jev")** for yes/no classification, under terms the founder has not yet read (§8, item 8). Hosted and public mode refuse to boot with `TYPESAFE_API_KEY` set (`hosting.py`); `[TO FILL — founder action: OpenAI's DPA for Phiuto's organisation, EU data residency, zero data retention if offered]`.

## 8. What is **not** true yet — read this before relying on §2–§7

1. **No third-party penetration test, SOC 2 or ISO 27001.** What exists: two internal adversarial reviews in September 2026 (58 and 119 findings), each with independent verification and a test per fix. Say "internally reviewed", never "certified".
2. **The privacy notice (Part C), the legitimate-interest assessment `E6` and the DPIA are drafts nobody qualified has read.** The scout must not launch before that review.
3. **The scout is not live.**
4. **Being built:** the public routes; the serializer that returns roles only; removal of names inside quoted page text (signal summaries, evidence quotes, reasons) and of sole traders as companies; the site's full content-security policy.
5. **Account mode is in the code but not deployed.** Its sign-in UI still asks for a client OpenAI key and cannot start a run; it must not be switched on without a fix and its own review.
6. **Provider-error fallback**: one class of OpenAI error can switch the rest of a run to stored state at OpenAI (30-day retention); the fix is planned.
7. **The daily ceiling is an estimate** from token counts. Retries, timeouts and the search fee are now metered at their worst case, but nothing has run live, so the estimate has never been checked against a bill. **The only hard cap is the OpenAI account setting: prepaid credit with auto-recharge off.**
8. **TypeSafe (Jev) has no signed agreement.** It runs in local mode only (founder decision D5, 2026-10-06, superseding D3 of 2026-10-05); hosted and public mode refuse to boot with its key set. There is no signed agreement and no zero-retention confirmation, so it must be read and signed, or stay off, before any outside visitor. See `SUBPROCESSORS.md`.
9. **Chromium and Python dependencies are not patched automatically.** The Python advisory feed (OSV) and a CI run of the backend suite were applied to the working tree on 2026-10-07 (`staged-hardstop/`); they are not committed or pushed, so no CI run has proved them yet. Chromium itself still comes from a digest-pinned image and is checked by hand (`PATCH-LANE.md`).
10. **Encryption at rest, backups (encrypted, off-host, pruned) and a rehearsed restore** are not in place; they depend on the Vercel design.
11. **Availability**: no monitoring, no on-call, no SLA — best effort, business hours (CET); see `SLO.DRAFT.md`.
12. **Chromium's renderer sandbox is proven only on the reference compose.** Boot now forces an answer (`hosting._sandbox_answer`): `PHIUTO_CHROMIUM_SANDBOX=1`, or `PHIUTO_RENDER=0`; hosted mode also accepts `=0` with `PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1`, public mode does not. A host that cannot supply the profile the sandbox needs (the untested Fly alternative) can only serve without rendering. Do not claim the sandbox for a deployment that has not been checked to run it.
13. **A hostile page's own scripts keep running in the render tab until the scout ends**, and a Worker it starts can open a WebSocket to a public host. Neither can reach a private address (the pinning proxy refuses those); both are bounded by the scout's render cap, its lifetime and the connection and byte limits of the proxy.

## 9. Reporting a vulnerability

`[TO FILL: security contact address]` — see `security.txt.DRAFT`. We acknowledge within `[TO FILL: e.g. 3 working days]` and do not pursue good-faith research that avoids other people's data.
