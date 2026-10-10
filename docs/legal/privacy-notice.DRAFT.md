# Privacy notice

> **DRAFT — NOT LEGAL ADVICE — not reviewed by a qualified professional. identity/08 (E6) requires that review before the first run for any external client.**

| | |
|---|---|
| **Version** | `0.6-draft` · 2026-09-23 — 0.6 corrects two statements 0.5 made that the code does not support: B.4 said the opt-in thorough search was stored at OpenAI "for roughly 10 minutes", which is OpenAI's sentence for a background request sent *without* storage — the code sends it with `store=True` so it can fetch the answer back, so the 30-day period applies, in the client's own account; and B.7's right of access is now marked as having no tool behind it (there is no route and no operator command that finds one person across workspaces). Earlier: 0.1 corrected on 2026-09-21 after an internal accuracy check against the code (0.2), and again that afternoon after a second one (0.3: what OpenAI keeps, the rate-limit row, the open-data sources, `docs/adr/0012`). 0.4 re-checks every statement against the finished, adversarially reviewed code: the audit actions, the rate limits and the safety identifier as wired; what the sweep and an erasure now reach; the playbook quotes; the colleagues a result can list. 0.5, later the same day, narrows what 0.4 said more widely than the code does: what the suppression list stops (B.5, B.6), the colleagues listed (B.1), the register file (B.2), the key in the browser (A.2), what the export leaves out (A.5), backups of account data (A.1), the search queries that can carry a name (B.4) |
| **Drafted by** | An AI coding agent, from the design spec and the code: written on 2026-09-21, re-checked against `backend/phiuto/` and `backend/tests/` on 2026-09-22. Not a lawyer. |
| **Reviewer** | `[TO FILL: name, firm, date read]` — nobody yet |
| **Intended home** | A public URL, which also goes into `PHIUTO_CONTACT_URL` so the crawler's User-Agent points at it |

> **SCOPE 2026-09-29 — scout only.** The founder decided clients never sign in: no accounts, no uploads, and scouts show companies and roles, never named people. At launch **only Part C** is published (as the `/privacy` page) together with "Who we are". Part A (account users) and Part B (people named in a client's results) describe account mode, which is not deployed; People who appear incidentally in pages Phiuto reads are covered by Part C.7.

> **ERRATA 2026-09-29 — the operator's OpenAI key.** Since ADR-0013 (2026-09-23) every run uses **Phiuto's own** OpenAI account; a client supplies no key. A.4 and B.4 are corrected below; the older reviewer notes that discuss "our client's OpenAI account" (in B.4's history, and E6 §13.1 and question 2) describe a design that no longer exists. **Part C (public scout) is new and unreviewed.** The version line is unchanged so the terms-version test stays green; bump both when this is offered to anyone.

*Everything in italics is a note for the reviewer and is not part of the notice. Square brackets
are blanks. Every statement of what the product does follows the code as read on 2026-09-22 and
the design spec (`docs/superpowers/specs/2026-09-21-hosted-byok-product-design.md`, including its
§15 amendments); where the two differ, the code. Annex A says where each can be checked. Nothing
has been run for a real client yet (ADR-0011). Statements of law are deliberately few: we have not
verified which articles the reviewer will want cited, so the legal bases below are marked as
claims.*

---

## Who we are

Phiuto is operated by `[TO FILL: legal entity, registered address, organisation number]` ("we").
Contact for anything in this notice: **`[TO FILL: contact address]`**.
`[TO FILL: data protection officer, if one is appointed — or a statement that none is.]`

Phiuto is a research tool for companies that sell to other companies. A client gives it its own
website; Phiuto reads public web pages to find companies that fit and, at each, the person whose
published job title suggests they own the problem the client's product solves. **Phiuto sends
nothing to anyone.** It does not send e-mail, not even to its own users.

This notice has two parts, because two different groups of people are affected:

- **Part A** — you use the Phiuto app (you have an account).
- **Part B** — you do not use Phiuto, but your name may appear in a client's results.

---

## Part A — If you use the Phiuto app

### A.1 What we hold about you

| Data | Why | How long |
|---|---|---|
| Your **e-mail address** (stored lower-cased), when your account was created, and when you last signed in | It is your sign-in name. We never send e-mail to it: there is no welcome message, no newsletter, no password-reset mail. A password reset is a link our operator gives you directly. Our operator can list the accounts of each workspace, with their addresses and last sign-in dates. | Until your workspace is deleted |
| A **hash of your password** (scrypt, salted). Never the password. | To check your sign-in | Until you change it or your workspace is deleted |
| **Session records**: a keyed hash of your session token, when it was created, last used and when it expires. Never the token itself. No IP address, no browser details. | To keep you signed in | 14 days after your last use by default, and never more than 90 days after the session began; deleted when you sign out. Changing your password ends every session you have — the one you used is replaced with a new one; a reset link ends all of them. Expired sessions are removed by a daily clean-up |
| **Invitation and reset links**: a keyed hash of the link, when it was made, when it expires and when it was used. Never the link itself. | To let you join, or set a new password | Invitations expire after 7 days by default, reset links after 24 hours; removed by the daily clean-up once expired, and with the workspace |
| Your **workspace**: its name, your website, your default run options (they can include a brief and lists you typed), which version of the terms was accepted and when | To provide the service | Until your workspace is deleted. An erasure request (Part B) does not search your default run options |
| **Audit entries**: time, the workspace id, your user id (never your e-mail address) or "operator", the action, and identifiers or counts. The actions recorded are: signed up (with the terms version); signed in; signed out; password changed; password reset; reset link issued; invitation created; key checked (with the result code only); workspace updated (which fields, not their values); workspace exported (counts); workspace disabled, enabled or deleted; document uploaded, transcribed or deleted (document id, kind, type, size — never its name or text); run started; playbook approved; a person erased (counts only — never the name) | Security, and a record that acceptances, deletions and erasures happened | Kept after your workspace is deleted. They contain no e-mail address and no content. No code deletes them: `[TO FILL: a retention period, and the job that enforces it]` |
| Your **IP address** (an IPv6 address is cut to its /64 network), and the **e-mail address typed at sign-in** | Rate limiting only — five sign-in attempts a minute and five sign-ups an hour per IP address; ten failed sign-ins an hour per e-mail address from one network, and a hundred failed sign-ins an hour per e-mail address from anywhere; five uses of a reset link an hour per IP address; three hundred requests a minute per IP address for everything else. A wrong password entered to change your password or to delete your workspace counts as a failed sign-in. The typed e-mail address is counted whether or not it belongs to an account, so it can be the address of someone who does not use Phiuto. Held in memory; not written to our database; the app server and the proxy in front of it run with access logs switched off. | Until the counter has refilled — about a minute for the per-minute limits, **up to about an hour** for the hourly ones — and then until the limiter's next clean-up, which runs after every thousand rate-limit checks across the whole service, or when a table is full. On a quiet server that can be much later than an hour. In memory only; lost on restart |
| A **hashed identifier of your user account** — 64 characters of a SHA-256 hash of your workspace id and user id — sent to OpenAI with every model request made for your runs and for a PDF you have read on demand; not with the key check | So that OpenAI can act on abuse by one user instead of on your whole key | Not stored by us: it is computed when needed. OpenAI's retention applies. |

**Backups.** "Until your workspace is deleted" is about our live system. Our backups copy the
database that holds your e-mail address, your password hash, the hashes of your sessions,
invitations and reset links, your workspace's details and defaults, and the audit entries. A backup
keeps them after your account or your workspace is deleted, until the backup itself is deleted:
`[TO FILL: backup retention]`.

*Note: these rows describe `backend/phiuto/control.py`, `auth.py`, `server.py`, `tenancy.py` and
`__main__.py` as read on 2026-09-22 (Annex A); `admin backup` copies the control database
(`__main__._admin_backup`). The rate limits are wired and tested
(`test_api_hosted.py`), but no duration has been seen in a service running for a real client. The
stated purpose of the identifier is OpenAI's: safety identifiers "reduce the chance that one user's
misuse disrupts access for your broader organization"
(https://developers.openai.com/api/docs/guides/safety-best-practices, read 2026-09-21). The
identifier is not salted: anyone who holds your two ids can compute it. The hosting provider may
keep its own network logs; that is for the `[TO FILL]` in A.4.*

*Note for the reviewer (ADR-0011, E6 question 29): signing up with an address that already has an
account answers "That e-mail address already has an account", so whoever holds an invitation —
or anyone, if the operator opens sign-up — can learn that an address is a Phiuto user. Decide
whether the notice must say so, or the answer must change.*

**What you put into Phiuto, and what your runs produce** — your website address, your brief,
your uploaded documents and lists, the results of your runs, your outcome marks — is kept in your
workspace and shown to no other client. You can download it from your account page as JSON
(`GET /api/workspace/export`: your workspace's details and defaults, your own e-mail address, every
run with its log, your documents as the text we kept of them — not the original files — your
seller descriptions and playbooks, and your outcome marks; not the cached copies of other
companies' pages) and delete all of it (`DELETE /api/workspace`, which asks for your password
again). Deleting removes the workspace's directory and its accounts, sessions, invitations and
reset links; what stays is described in the processor terms §9.2. For uploads we act as your
organisation's processor under the processor terms.

*Note for the reviewer: version 0.1 said this material "belongs to your organisation". Run results
are data about third parties for which E6 claims Phiuto is the controller (E6 question 2), and
whose data the outcome marks are is E6 question 7. Both are open, so this notice states the
mechanics only. Write the ownership sentence when those two questions are answered.*

**Your OpenAI API key** is not held by us. It stays in your browser, travels with a run, a key
check or a PDF transcription, and is held in our server's memory only while that run or request is
in progress. The app shows the full statement before you enter a key.

### A.2 Cookies and browser storage

**One cookie.** `__Host-phiuto_session` keeps you signed in. It is `Secure`, `HttpOnly` and
`SameSite=Lax`, it is set when you sign in or sign up, and it is removed when you sign out. It is
strictly necessary for the service you asked for. *Whether that exempts it from consent under the
applicable cookie rules is a question for the reviewer; we have not verified those rules.*

**Nothing else.** No analytics. No advertising. No third-party scripts, fonts, pixels or embeds:
the app's content-security policy only allows resources from the app's own address.

**Browser storage.** If you enter an OpenAI API key, the app keeps it in this browser's session
storage — gone when you close the tab or sign out — or, if you tick *Remember on this device*, in
local storage until you press *Forget key*. It is stored with your workspace's id and used for that
workspace only: if an account of **another workspace** signs in on this browser, the key is
removed. Another user of **your** workspace who signs in on the same browser can use it. The result of the
last key check (whether it worked, which models, the rate-limit hint — never the key) is kept
beside it. That is on your device, at your request; we cannot read it except when your browser
sends it with a run, a key check or a PDF transcription.

### A.3 Why we may do this

*Claimed, for the reviewer to confirm or correct — not verified by us:* account and session data
are needed to provide the service you signed up for; audit entries and rate limiting serve our
interest, and yours, in a secure service.

### A.4 Who else receives it

- Our hosting provider: `[TO FILL: provider, region, the agreement in place]`.
- OpenAI: only the hashed identifier in A.1, sent with each model request from **our own** OpenAI account.
- Nobody else. We do not sell or share account data.

### A.5 Your rights

You can see and change your workspace details in the app, export your workspace (A.1), and delete
it. The export does not include the audit entries about you, your account's creation and last
sign-in times, your session records, or the other accounts of your workspace; deleting the
workspace does not delete the audit entries (A.1). For those, and for anything else — access,
correction, objection, a complaint — write to `[TO FILL: contact address]`. You can also complain to `[TO FILL: supervisory authority]`.

---

## Part B — If your name appears in a client's results

You are probably reading this because a company contacted you and said it found you with Phiuto,
or because you saw our crawler's name in your website's logs.

### B.1 What we collect about you

**Professional information that your employer, or the press, has published** — with one
exception, the profile link, which is marked below:

- your **name** and **job title**, exactly as written on the page;
- your **employer**;
- a **work contact route** — a work e-mail address — **only if your employer printed it** on a
  page we read, on your employer's own web domain. If your employer published none, we record
  "not published". We never guess an address, never build one from a pattern, and never buy one;
- **where we read it**: the page address, the exact words, and when we fetched them;
- whether a **second public source** (a press article, an event page, an annual report) names you
  in the same role;
- a **classification of your role** that we infer from your title: your function, your seniority
  (executive, head, manager, individual), and whether you are likely to decide, influence, sponsor
  or block a purchase of the kind our client sells;
- **dated public news about your employer** — hiring, funding, expansion, a leadership change,
  and for a Swedish employer the headline and link of a job ad it published on the Public
  Employment Service's site. If such news names you, your name is in it;
- a **draft opening message** our client may rewrite and send. We do not send it;
- a **link to your LinkedIn profile**, and up to 240 characters of what a web search engine
  displayed about it, **only if** the text a search engine shows for that profile contains every
  part of your name and your employer's name (its first word). We read the search result. We do not open the profile: our fetcher
  refuses LinkedIn. The link is not a contact route — nothing is sent to it, by us or through it
  — and it is shown to our client next to your name and included in its exports. An erasure
  (B.6) removes it with the rest. *Note for the reviewer: this is what the code does on 2026-09-22
  (E6 §3.1 row 16, questions 24 and 31). The decision behind it is `docs/adr/0012`, which says
  itself that E6 "does not cover it yet"; ADR-0011 leaves open whether hosted mode should default
  it off. It is on by default, hosted mode included; the operator switches it off with
  `PHIUTO_LINKEDIN_LOOKUP=0`. If it is switched off for the hosted service, delete this bullet and
  the matching sentence in B.2. Such a search result also counts as the "second public source"
  above. Whether any link is found depends on which search engines the operator enables (B.4),
  and — when our OpenAI web search is used instead — on whether OpenAI applies the block
  on LinkedIn we ask for: the code drops that block when an OpenAI account rejects it or offers
  only the older search tool, and then reads OpenAI's LinkedIn results the same way (E6 row 16).*
- if our client's search is looking for someone else at your employer, you may still be listed
  **beside them, as a colleague** — your name, title, the role we infer and where we read it,
  and a work address only if your employer printed it. How many, from your employer's team, about
  and contact pages: up to five colleagues whose title fits a role our client sells to (or is a
  chief executive's, a founder's or an owner's) beside the person selected from those pages; up to
  six people, **whatever their role**, when those pages name nobody who fits; and when those pages
  name nobody who fits but we then find someone elsewhere on the site or in the press, that person
  with the same up to six people beside them;
- for up to 2 days, a **copy of the page we read** — its HTML, as we received it. It names
  everyone on that page — including colleagues who never appear in any result — and it includes
  whatever else the page printed beside them, such as a phone number. We do not filter it (B.2).
  We reuse the copy for 24 hours, so as not to fetch the same page twice; after that the product
  does not read it again, and it is kept until the clean-up removes it (B.5).

### B.2 What we do not look for — and what can still reach us

**Pages we do not request.** Anything behind a login. Any page on LinkedIn, Facebook, Instagram,
X/Twitter, TikTok, Threads, Snapchat or Pinterest: those sites are blocked in our fetcher. That
list is the whole control. A profile on a network that is not on it would be read like any other
public page. The one thing we take from LinkedIn, without opening it, is the search-result link
described in B.1.

**Details we never extract, keep as a field, deliver or export.** Private e-mail addresses,
private or mobile phone numbers, home addresses, anything about your private life. The record we
keep about you has room only for the items in B.1.

**What can still reach us.** The copy of the page we keep for up to 2 days (B.1), and the page
text sent to OpenAI (B.4), contain whatever your employer's page printed. If that page prints your
mobile number beside your name, the number is in our copy of the page and in the request to
OpenAI. Nothing filters it. It is not extracted, not shown to our client as a field, and not
exported.

**Open data about companies, not about you.** To find companies we also use free public company
data: Sweden's company register file from Statistics Sweden and Bolagsverket, Norway's and
Finland's company registers (Brønnøysund, PRH), Wikidata, and the Swedish Public Employment
Service's open job-ads service. We read company-level facts from them: name, organisation number,
town, industry code, a job ad's headline and date. From the Swedish register file we keep limited
companies only: **sole traders are never written to our company index**, and neither are
companies that have declined advertising in that register, nor any street or `c/o` address line.
The file itself, which holds all of them, is downloaded to our server's disk once a week for the
index to be built from it, and deleted when that is done. Norway's and Finland's registers are
asked for limited companies only; Wikidata, which we use elsewhere, is not asked by legal form.
From a register record we do not read officers, contact e-mail or phone. From a job ad we never read the
recruiter's contact details or the ad's text. One thing this does not remove: a limited company
can carry its owner's name, and the company's name is kept. *Reviewer: `docs/adr/0010`,
`docs/adr/0012`; E6 §5, §6 and §13.3; question 26.*

We do not track you over time, and we do not get past a website that refuses automated visitors:
we record it as blocked and move on. We obey `robots.txt`, and our crawler gives its name as
Phiuto. *Note: the crawler's User-Agent links to this notice only once the operator has set
`PHIUTO_CONTACT_URL`; the service starts without it (`docs/legal/README.md` step 9).*

*Note for the reviewer: version 0.1 headed this section "What we never collect". That was wider
than what the code enforces — E6 §3, questions 22 and 23.*

### B.3 Why, and on what basis

So that a business can find the right person to talk to about a product made for that person's
job, without buying a contact database. **The basis we claim is legitimate interest** — our
client's and ours. *This claim is the subject of `E6-legitimate-interest-assessment.DRAFT.md`. It
has not been reviewed. If the review does not support it for a field, that field will stop being
collected before any external client uses the service.*

### B.4 Who receives it

- **The client that ran the search** — a business looking for customers. It sees your details in
  its own workspace and can export them. Your details are **not shared between our clients**; if
  two clients find you, each found you separately.
- **OpenAI** (a company in the United States), which processes page text and drafts through
  **our own OpenAI account**; it is our sub-processor. We send requests so that OpenAI keeps no
  application state, with two exceptions: if the account rejects that mode, the rest of that run is
  sent with stored state; and an opt-in thorough search (hosted clients only, never the public
  scout) runs in a background mode whose answer we have to fetch back, which only works if it is
  stored. OpenAI keeps stored responses for at least 30 days; they sit in **our** project, and we
  `[TO FILL: delete them after use — code change pending; state the period once built]`.
  Separately, OpenAI states that its abuse-monitoring logs, which can include prompts and
  responses, are "retained for up to 30 days, unless longer retention is required by law, or is
  reasonably necessary to protect our services or any third party from harm"
  (https://developers.openai.com/api/docs/guides/your-data, read 2026-09-21). We cannot shorten that
  ourselves. `[TO FILL: data residency and zero-data-retention settings of our OpenAI project, and
  the transfer mechanism in OpenAI's data-processing agreement.]`
- **Web search engines**, which may receive a query containing your name and your employer's name
  when we look for a second public source: the ones our own search service is configured to ask
  (as configured by default: Wikipedia, Wikidata, Wikinews and Mwmbl) — `[TO FILL: the engines
  this deployment actually enables]` — and, when our own search is unavailable, OpenAI's web
  search, through our OpenAI account. Other queries can carry your name too: if your
  company is named after you, the query we use to find its website (the company's name and town);
  and the queries that the AI model — run on our OpenAI account — writes itself while it
  looks for who holds a role at a company, or researches a market for our client's playbook.
- **Our hosting provider**: `[TO FILL]`.

*Note for the reviewer (2026-09-29): the bring-your-own-key question is closed by design — Phiuto
chooses OpenAI, holds the account and writes every request, so OpenAI is Phiuto's sub-processor
for hosted clients (processor flow, Art. 28(2) and (4)) and Phiuto's processor for its own
controller flow. What remains open is the contract: the DPA, region and retention settings above.*

### B.5 How long

| What | Kept for (default) |
|---|---|
| Copies of the pages we fetched | 2 days after we fetched them. We reuse a copy only during its first 24 hours; after that it is kept, unused, until the clean-up removes it. The clean-up runs when the service starts and once a day after that, so an entry can stay up to a day longer — and longer if the service was stopped. |
| A client's results, including your details | 180 days after the search that found you (plus up to a day, as above), or until the client deletes its workspace, or until you ask us to erase you — whichever comes first. B.6 says what an erasure does not reach. |
| A short quote from a public page, kept as evidence in a client's playbook, if that quote happens to print your name | We do not keep a quote from another company's page that attributes words to a named person in the usual press form ("Karin Lindqvist, head of…", "CEO Karin Lindqvist"). A quote that prints a name in some other way can slip through, and a quote from our client's own website or documents is kept as it is. Older playbooks are deleted after 180 days, except the newest one the client approved, which stays until the client deletes its workspace or a document it was read from. An erasure you ask us for (B.6) removes your name from every client's playbooks that exist at that time; a playbook made later can quote you again (B.6). *Reviewer: E6 §3.1 row 15, questions 9 and 18.* |
| Our backups of all of the above | `[TO FILL: backup retention]`. A backup holds the same data as the live system until the backup itself is deleted. The daily clean-up does not reach backups. *Reviewer: on the Fly.io alternative, the hosting provider's scheduled snapshots of the whole data volume, kept 30 days, are backups too, and they also hold cached pages and uploads (E6 §9).* |
| A one-way hash of your name and your employer's web domain, mixed with a secret we hold, so that after you object no client's search lists you again as the person found, or as a colleague, at that employer (B.6 says what it does not stop) | Indefinitely, with the date and time it was made. It contains no name and cannot be turned back into one. Someone who holds our secret can test whether a given name and domain are on the list. |

*The operator can change both defaults. If they are changed, this table must change.*

### B.6 How to object, or to be erased

Write to **`[TO FILL: contact address]`** with your **name as it appears on your employer's site**
and your **employer's web domain**. You do not need to give a reason.

What we then do, `[TO FILL: within … — identity/12 sets a target of one working day]`, in **every**
client's workspace:

1. add the hash described in B.5 to a suppression list that **every** client's searches check,
   so that no client's search records you again as the person found, or as a colleague, at that
   employer (what this does not stop is listed below);
2. remove you **as a named person** from every stored result — where you were the person found,
   the lead stays as a company with no person, and your contact route, your profile link and the
   draft message are deleted; where you were listed as a colleague, you are taken off the list;
3. delete every line of explanation about your employer that names you, and replace your name
   with "[erased on request]" in everything else a result holds about your employer — a news item,
   a job ad, a quote, a note on a rejected company;
4. remove every quote and statement that spells your name from our clients' saved descriptions of
   what they sell and from their playbooks, wherever the quote was read;
5. delete the cached pages of your employer's site, and any other cached page that prints your
   full name as the page's code spells it. A page that splits your name with formatting, writes it
   with character codes, or prints it in another form (initials, a middle name) is not found unless
   it is on your employer's site; it is deleted at 2 days anyway (B.5).

What we cannot do, and say so now rather than later:

- keep your name out of what a client's **later** search reads and stores. The suppression list
  (step 1) stops you being recorded as a person; it does not filter text. When any client's search
  later looks at your employer, it fetches your employer's pages again — with your name on them —
  and, unless our code can read the page's list of people by itself, sends the text to OpenAI; you
  are left out only once the answer comes back. **A page we recognise you on is then deleted from
  our cache at once** (added 2026-09-22), and so is a page a search reports as naming you. But a
  page fetched about a **company**, with no name in hand — a search-results page, a page a search
  said it consulted, a careers page — can still be kept for up to two days even if it happens to
  name you: our suppression list holds one-way hashes, not names, so a page's text cannot be
  scanned for the people on it. Your name can also be stored again in a news item, a quote, a line
  of explanation or a note about a company, and in a playbook quote. A search that was already
  running when you asked can do the same. If your name reappears, write to us again;
- recall an export a client already downloaded. `[TO FILL with the reviewer: whether we tell you
  which clients held your details, and whether we tell those clients you objected.]`
- rewrite every place a client's results may print your name. Step 3 covers what is stored about
  **your employer**. A news item or quote stored about **another** company that names you — your
  former employer, a customer's press release — keeps your name until that client's results
  expire (B.5). So do the words a client typed into its own search (a brief, a target list), and
  the defaults it saved for later searches;
- search a client's own uploaded documents for your name. That is the client's own material; we
  have no tool that does, on purpose. Ask the client;
- reach our server's logs, which can hold the address of a page we failed to read, or the text of
  an error that quotes a value; they are rotated and deleted with the service's containers, not by
  an erasure. The same holds for the progress log of a search that stopped on such an error;
- delete anything in a client's OpenAI account, or shorten or check what OpenAI keeps. OpenAI
  states up to 30 days by default for its abuse-monitoring logs, and reserves longer (B.4);
- recognise you under a different spelling of your name, or at a different employer. If you move,
  or if your name is published in more than one form, tell us each form;
- remove you from backups immediately. `[TO FILL: backup retention, and that erasures are
  re-applied after any restore.]`

We do not ask for proof of identity for an erasure. A false request has two effects: clients
lose a lead, and that name at that employer's domain goes onto the suppression list for good — we
have no tool that takes an entry off. *Reviewer: acceptable? A client can also erase a person
itself, at most 50 a day — a count kept in memory, which starts again whenever the service
restarts; its erasure removes the person from its own results only, but blocks every client from
recording them again (E6 §10 limits 1 and 11, questions 12 and 28).*

### B.7 Your other rights

You can ask what we hold about you, where we got it, and who received it, and you can ask us to
correct it. *Today neither is a product feature. There is no route in the application and no
operator command that finds one person across clients' workspaces — the only per-person tool is
the erasure itself, and answering an access request would mean searching every workspace database
by hand. A correction is therefore handled as an erasure: we have no tool to edit a stored value
(E6 §8; re-checked against `backend/phiuto/server.py` on 2026-09-23). The reviewer should say
whether that must change before launch.* You can complain to
`[TO FILL: supervisory authority]`.

### B.8 How you would come to read this

*Not part of the notice. Today a person in the results is told nothing by Phiuto. This notice
would be public, and the crawler's User-Agent would point to it. Whether that is enough, whether
the client's first message must carry a notice, or whether Phiuto must notify people itself, is
the first question in E6 §16. Until it is answered this notice cannot be called sufficient.*

---

## Part C — If you use the public scout (no account) — NEW, unreviewed

*Not part of the notice: written 2026-09-29 for v1.0 (`docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md`) under the founder's decision of 2026-09-28 that public scouts return **companies and roles only**. Every statement below is a claim about the design; the code that makes it true (roles-only serializer, share-link design, per-visitor limits) is being built, so re-check each line against the release before publishing. This is the notice that `/scout` links, so it must be complete before launch (E6 launch blocker).*

### C.1 What we collect when you scout

- **The website address you type**, and, if you use it, the **place names** you type into "where to look" (a short list of countries or regions, checked before use). Both are kept with your scout's results.
- **What you tell the plan**: the form's own fields "What do you sell?", "Roles to reach", "Where should it look?" and the signals you choose, including any edit you make to them before you confirm. They are sent to the engine (and, as model input, to OpenAI) and kept with your scout's results. Do not type personal data into them. `[COUNSEL: added 2026-10-07 from the review's B5; the form sends these fields (backend/phiuto/api/bodies.py, PublicStartBody), the draft listed only the first two.]`
- **Your IP address**, only in the server's memory, to limit how many scouts one address may start (`[TO FILL: final numbers; design default 5 an hour and 20 a day]`). An IPv6 address is cut to its /64 network. It is never written to disk and is lost when the service restarts.
- **A pseudonym derived from that address** (a keyed hash, so nobody can recover the address from it) is sent to OpenAI with each model request your scouts make, so OpenAI can act on abuse without learning who you are. Your scouts share one pseudonym.
- We set **no cookie**; there is no analytics and no third-party script on these pages. The only thing kept in your browser is **one local-storage entry per scout you start**: the secret that lets this browser delete that scout later, stored under a hashed key together with the time it was saved. It is not sent anywhere except to the engine when you delete the scout, is removed when you delete the scout, and is pruned once the scout has been swept after its retention period. Clear your site data and this browser can no longer delete the scout (the link and the 30-day deletion still work). `[COUNSEL: replaces "no local or session storage", which the code contradicts (frontend/src/app/scout/engineClient.ts, DELETE_TOKEN_KEY). A storage entry strictly needed for a function you asked for is normally outside cookie consent, but that is a legal call.]`

### C.2 What you get

Companies that fit the company you named, signals that may make now a good time, and **the role** to approach (for example "Head of Operations"). **No names of people**, no profile links, no personal quotes: those are shown only to signed-in clients under processor terms.

### C.3 The link to your scout

The link to your results is the only way back to them; there is no account. **Anyone you give the link to can read the scout** `[TO FILL — founder decision pending: and delete it]`. Anonymous scouts are deleted, whole, **30 days** after they start, or earlier when you delete yours. Our backups are not reached by that deletion `[TO FILL: backup retention]`.

### C.4 Who receives it

OpenAI (model calls and web search; United States; see B.4 for what it keeps), public search services that receive the category and competitor terms derived from your website and never anything about you — Reddit and Hacker News's search interface (Algolia), when those studies run — our hosting provider `[TO FILL]`, and **Vercel**, which serves this website and therefore sees your IP address and the address of the page you request. The link to your scout sits in the part of the address after `#`, which browsers never send to any server.

### C.5 Why we may do this

*Claimed, for the reviewer:* our legitimate interest in giving you the demo you asked for and keeping it secure and affordable (the rate limits). No consent is asked because nothing is stored on your device.

### C.6 Your rights

Contact `[TO FILL: address]`. You can delete your scout yourself. We cannot look you up by name or address: the only thing we hold about you is the scout, found by its link. Complain to IMY (Integritetsskyddsmyndigheten) if you think we handled your data unlawfully.


### C.7 If your name is on a page we read

To answer a scout we read public company pages. If your name is on one of them (a team page, a press release), a copy of that page is kept for up to **2 days** so a scout does not fetch it twice, and names are removed from what a scout shows *(being built — re-check before publishing)*. We never look anyone up by name and never contact anyone. To have a cached page with your name deleted, or to object, write to `[TO FILL: address]`.
---

## Annex A — Where each statement can be checked

| Statement | Check |
|---|---|
| E-mail lower-cased; scrypt; session token stored as HMAC; cookie attributes; 14-day sliding sessions with a 90-day absolute lifetime; every session ended on password change or reset; expired rows purged daily | `backend/phiuto/auth.py`, `backend/phiuto/control.py` (`create_session`, `delete_other_sessions`, `purge_expired`), `change_password` and `reset_password` in `backend/phiuto/server.py`; `backend/tests/test_auth.py`, `test_api_hosted.py` |
| No e-mail is ever sent; reset is an operator-issued link | `ControlPlane.create_reset`; `admin reset-link` in `backend/phiuto/__main__.py`; no mail library is imported anywhere in `backend/phiuto/` |
| Audit rows carry a user id or "operator", never an e-mail address, and survive workspace deletion; the list of actions in A.1 | `ControlPlane.audit`, `ControlPlane.delete_workspace`; every call: `grep -n "audit(" backend/phiuto/*.py` (2026-09-22: `server.py`, `control.py`, `__main__.py`) |
| Rate limits are in memory, keyed by IP address (IPv6: the /64), by the e-mail address typed at sign-in (with and without the caller's network), or by workspace; a counter is dropped once it has refilled; a full scope refuses new keys | `RateLimiter`, `RATE_LIMITS`, `AMENDED_RATE_LIMITS`, `ip_bucket`, `login_email_key`, `_bucket_key` in `backend/phiuto/auth.py`; wired in `backend/phiuto/server.py` (`Guards`, `_limit`, `login`, `_check_password`); `backend/tests/test_api_hosted.py` |
| The hashed identifier sent to OpenAI | `safety_identifier`, `run_settings`, `Runs.start` in `backend/phiuto/tenancy.py`; `transcribe_document` in `backend/phiuto/server.py`; `OpenAILLM._request` in `backend/phiuto/llm.py`; `backend/tests/test_llm_contract.py` |
| Sign-up answers that an address has an account | `EmailTaken` in `backend/phiuto/control.py`; `signup` in `backend/phiuto/server.py` (`409 email_taken`) |
| No access logs | `access_log=False` in `_serve`, `backend/phiuto/__main__.py` (re-read 2026-09-22); spec §9, §13. ✓ `backend/deploy/Caddyfile` (last changed 2026-09-21): no site-level `log`, and a filter deletes client IP, port, URI and headers from Caddy's runtime log. The host firewall rules remain operator instructions. `backend/DEPLOY.md` ("Logs and personal data") notes that the app's own warning-level log can still carry the URL of a page it failed to fetch, and a team-page URL can contain a name |
| What OpenAI keeps: `store=False` on every request, and the two exceptions in B.4 | `backend/phiuto/llm.py` (re-read 2026-09-22): `self._store = False`; the fallback in `agent()` that sets `self._store = True` for every later request of that run when the stateless tool loop is rejected; `deep_search()`, which runs in background mode and is therefore sent with `store=True` (`_create`: `store = True if background else self._store`, re-read 2026-09-23); `store=False` on the key check in `keycheck.py`; `backend/tests/test_llm_contract.py`. OpenAI's statements: https://developers.openai.com/api/docs/guides/your-data (read 2026-09-21) |
| Open company data; what is never written or read (B.2) | `backend/phiuto/registers_se.py` (`build_index`), `backend/phiuto/registers.py`, `backend/phiuto/jobs.py`; `docs/adr/0010`, `docs/adr/0012` |
| One cookie; no third-party resources | `backend/phiuto/ui/index.html`; `CONTENT_SECURITY_POLICY` and `security_headers` in `backend/phiuto/auth.py`, applied to every response by `Guards` in `backend/phiuto/server.py` |
| Key in session storage / local storage, scoped to the workspace, not the user; *Forget key*; removed on sign-out (tab copy) and when an account of another workspace signs in (`keyEntry` removes only an entry whose workspace id differs) | `keyScope`, `keySet`, `keyEntry`, `keyForget`, `signOut` in `backend/phiuto/ui/app.js`; the key panel in `backend/phiuto/ui/start.js` |
| Rate-limiter clean-up every 1,000 checks or when a table is full | `RateLimiter.allow`, `_sweep` (`sweep_every=1_000`) in `backend/phiuto/auth.py` |
| Backups copy the control database with the account rows | `_admin_backup` in `backend/phiuto/__main__.py`; `ControlPlane.backup` |
| Export and delete workspace; what the export leaves out (audit rows, account times, sessions, other members) | `export_workspace`, `_workspace_view`, `delete_workspace` in `backend/phiuto/server.py`; `Store.export_all`; `Workspaces.delete`, `Runs.delete_workspace` in `backend/phiuto/tenancy.py`; `ControlPlane.delete_workspace`; `backend/tests/test_store_hosted.py`, `test_api_hosted.py` |
| Part B collection rules | E6 draft §3 and §17 |
| Blocked hosts — nine, and no others | `DENY_HOSTS` in `backend/phiuto/gateway.py` |
| Profile link from a search result (B.1) | `profile_from_hits` in `backend/phiuto/research.py`; `linkedin_lookup` in `backend/phiuto/config.py` (`PHIUTO_LINKEDIN_LOOKUP`); the export columns in `backend/phiuto/deliver.py`; `docs/adr/0012` decision 6; E6 §3 row 16 |
| Page text is cached and sent to OpenAI unfiltered (B.2); a copy is reused for 24 hours only (B.1, B.5) | `payloads.body` in `backend/phiuto/store.py`; `clip(page.page.main_text, 9000)` in `backend/phiuto/people.py`; `cache_ttl_hours` in `backend/phiuto/config.py`, `_fresh` in `backend/phiuto/gateway.py` |
| Search queries that can carry a name (B.4) | `free_research` in `backend/phiuto/research.py`; the website-resolution query in `backend/phiuto/discover.py`; `search_web` in `explore_for_person` (`people.py`) and in `backend/phiuto/strategy.py`; E6 §13.2 |
| The Swedish register file on disk during the weekly sync (B.2) | `sync` in `backend/phiuto/registers_se.py`; `backend/deploy/register-sync.py`; Wikidata's query in `backend/phiuto/registers.py` |
| The User-Agent carries a contact URL only when one is set | `production_user_agent` in `backend/phiuto/tenancy.py` |
| Retention defaults; the clean-up at start and every 24 hours; backups are not swept | `backend/phiuto/hosting.py`; `Store.sweep`; `_lifespan`, `_sweep_daily` in `backend/phiuto/server.py`; `backend/tests/test_lifecycle.py`; `backend/DEPLOY.md` ("Backups") |
| Playbook quotes that attribute words to a named person are not kept; older playbooks are swept, the newest approved one is not | `_PERSON_QUOTE`, `_gate` in `backend/phiuto/strategy.py`; `Store.sweep` in `backend/phiuto/store.py`; E6 §3.1 row 15 |
| Colleagues listed beside the person found — the three cases | `_select` in `backend/phiuto/people.py`; `_process_company` in `backend/phiuto/engine.py`; E6 §3.1 row 18 |
| What an erasure does not rewrite, and what suppression does not stop (B.6) | `_tombstone` (scoped to the employer's domain; lines of explanation dropped, other strings rewritten), `_ERASABLE`, `_without_erased`, `put_payload` in `backend/phiuto/store.py`; `is_erased` called only in `backend/phiuto/people.py`; `profile_json` in `backend/phiuto/control.py`; E6 §10 limits 7–11 |
| The suppression hash: SHA-256 over a secret-derived pepper, the name and the domain; stored with its time; nothing removes an entry | `Store._person_hash`; `ControlPlane.erasure_pepper`, `add_erasure_hash` |
| Erasure steps 1–5, in every workspace | `_admin_erase` in `backend/phiuto/__main__.py`; `Store.erase_person_report`, `_erase_from_run`, `_erase_from_versions`, `_purge_payloads`, `_tombstone` in `backend/phiuto/store.py`; `ControlPlane.add_erasure_hash` and `is_erased_hash` in `backend/phiuto/control.py`; `backend/tests/test_cli.py`, `test_store_hosted.py` |
