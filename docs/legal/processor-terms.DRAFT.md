# Processor terms — what you upload to Phiuto

> **DRAFT — NOT LEGAL ADVICE — not reviewed by a qualified professional. identity/08 (E6) requires that review before the first run for any external client.**

> **SCOPE 2026-09-29 — not used at launch.** Clients never sign in and upload nothing, so Phiuto processes nothing on a client's behalf and these terms have no one to govern. Kept for account mode, which is not deployed.

> **ERRATA 2026-09-29 — the operator's OpenAI key.** Since ADR-0013 (2026-09-23) every run spends **Phiuto's own** OpenAI key; a client supplies none and Phiuto holds no client key. §1.4, §5.2 and §5.3 are rewritten below; other mentions of "your API key", "your OpenAI account" or "your project" in this draft (and in Annex B and the reviewer questions) are **superseded** and are kept only so the reviewer can see what changed. `byok-disclosure.md` is retired. The terms-version line is unchanged so the version test stays green; **bump `TERMS_VERSION` in `hosting.py`, this header and `byok-disclosure.md` together before these terms are offered to anyone.**

| | |
|---|---|
| **Terms version** | `2026-09-21-draft` — equal to `TERMS_VERSION` in `backend/phiuto/hosting.py` as read on 2026-09-22, and a test holds the two equal (`test_cli.py`, `test_the_terms_version_in_the_code_is_the_one_the_legal_drafts_name`). The text was corrected on 2026-09-21 and twice on 2026-09-22 under the same version (the second time §4.6, §5.4, §8, §9.1, §9.2, §9.5 and Annex A.9, after a verification pass against the code): the hosted product has not been run for a real client (ADR-0011), so no client can have accepted an earlier wording (`docs/legal/README.md`, change log). That the two values are equal is a **release-blocking check** (Annex B row 12). |
| **Drafted by** | An AI coding agent, from the design spec and the code: written on 2026-09-21, re-checked against `backend/phiuto/` and `backend/tests/` on 2026-09-22. Not a lawyer. |
| **Reviewer** | `[TO FILL: name, firm, date read]` — nobody yet |
| **Processor ("Phiuto", "we")** | `[TO FILL: legal entity, registered address, organisation number]` |
| **Controller ("you", "the client")** | The organisation that owns the workspace, identified by the workspace name and the account e-mail at sign-up |

**What this document is for.** `identity/08` allows Phiuto two personal-data flows and only two.
In the second, Phiuto is a **processor**: it handles personal data a client supplies from its own
records, under the client's lawful basis, "under a processor agreement signed at onboarding".
This is the draft of that agreement. It is written so that each clause states what the product
**actually does**; a reviewer can then say whether that is enough. Art. 28(3) GDPR requires such
processing to be "governed by a contract or other legal act … that is binding on the processor
with regard to the controller" (wording as reproduced at https://gdpr-info.eu/art-28-gdpr/, read
2026-09-21). Whether this draft meets Art. 28(3) is for the reviewer.

Square brackets mark blanks. *Notes for the reviewer* are in italics and are not part of the terms.

---

## 1. What these terms cover — and what they do not

**1.1 Covered: your uploads.** Files you upload to your workspace:

- **Material** — decks, battle cards, one-pagers, ICP documents, case studies, pricing, lost-deal notes.
- **Lists** — customers, targets, exclusions (do-not-contact, open deals).

…and everything derived from them that stays in your workspace: the text we extract, the company
list we reduce a list to, and the quotes from your material that appear as evidence in your seller
model and your playbook.

**1.2 Not covered: people found in public sources.** When a run finds people on public web pages,
Phiuto's position in `identity/08` is that Phiuto is the *controller* of that data, on legitimate
interest. That flow is assessed in `E6-legitimate-interest-assessment.DRAFT.md`, not governed here.

*Note for the reviewer: the bring-your-own-key design puts that allocation in doubt — see E6 §13.1
and question 2. If the answer is that the client is controller of run results too, these terms
must grow to cover them, and §5 and §8 change.*

**1.3 Not covered: your account.** Your users' e-mail addresses, password hashes and sessions are
handled by Phiuto as controller, to provide the service. See `privacy-notice.DRAFT.md`.

**1.4 No client key exists.** Phiuto uses its own OpenAI key for every run. A client is never asked for, and Phiuto never stores, a client's OpenAI key. *(Replaces the earlier position that a client's key was "not personal data"; the question no longer arises.)*

## 2. Details of the processing

| | |
|---|---|
| **Subject matter** | Reading your uploaded material so that Phiuto's description of what you sell, your playbook and your lead search reflect it |
| **Duration** | From upload until you delete the document or the workspace, or we delete the workspace under §9.4. Uploads have no automatic expiry (§4.8) |
| **Nature** | Storage; type detection; text extraction; for PDFs, transcription by a model on your OpenAI key; reduction of lists to company names and domains, and of tables to their columns without people; inclusion of extracted text in prompts sent to OpenAI on your key; display back to you; export; deletion |
| **Purpose** | Yours: prospecting for your own business. We have no purpose of our own for your uploads |
| **Types of personal data** | Whatever your material contains. Typically: names, job titles and employers of your customers' staff in case studies and testimonials; names of your own staff; a person's name in a file name. From **lists**: none is kept — see §4.3, and its limits. From **tables** (lost deals, or a table uploaded as material): what is left once labelled person columns, e-mail local parts and phone numbers are removed — a name written inside a sentence stays. **A PDF is refused as a list or as lost deals** (§4.3) |
| **Data subjects** | People named in your material: your customers' and prospects' employees, your own employees |
| **Special categories** | Not intended. You agree not to upload them (§7.3) |

## 3. Your instructions

3.1 We process your uploads only on your documented instructions. Your instructions are: these
terms; what you do in the app (upload, set a document's kind, start a run with chosen documents,
delete, export); and any written instruction we accept.

3.2 We use your uploads **only in your workspace and only for your runs**. We do not use them for
any other client. We do not use them for shared learning (`identity/08`). We train no models.

3.3 If we think an instruction breaks data-protection law, we will tell you `[TO FILL: how]`.
*The spec describes no channel for this: the hosted app sends no e-mail (spec §5.1), and the
account e-mail address is the only contact we hold. Today "tell you" means a person writing to that
address by hand. The same gap is in §5.5 and §10.*

3.4 Your documents are treated as **data, not instructions**: text inside a document cannot direct
the system (spec §7).

## 4. What happens to an upload

*This section is a factual description of `backend/phiuto/documents.py`, the document routes in
`backend/phiuto/server.py` and the reading of documents in `backend/phiuto/understand.py`, as read
on 2026-09-22 (spec §5.6, §7 and §15 describe the same). "Where to check" is Annex B.*

**4.1 Receipt.** The file arrives as a raw request body over TLS, streamed against a running byte
cap: the moment the cap is passed the upload is refused and nothing is kept. Default limits, set by
the operator: 25 MiB per file, 200 MiB per workspace, 40 documents; at most two uploads of one
workspace arriving at once, and 30 a minute; a file that stops arriving for 30 seconds, or has not
arrived after five minutes, is refused and nothing is kept.

**4.2 Type check.** The type is decided from the file's bytes — and, for Office files, from the
part names inside the archive — never from what your browser says it is. Accepted: PDF, DOCX,
PPTX, XLSX, CSV, TSV, TXT, MD, HTML, JSON. Refused with a plain message: legacy binary Office
(`.doc`, `.xls`, `.ppt` — which is also what a password-protected Office file looks like),
macro-enabled files, archives, programs, images, anything else. **A file is never executed and
never rendered.**

**4.3 Lists are reduced to companies; tables lose their people.** For a document whose kind is
*customers*, *targets* or *exclusions*, the only text we persist is the list of company names and
web domains, one per line, at most 5,000. The company and domain columns are found by their header
(English, Swedish, German, Norwegian, Danish, Finnish); columns headed as a person's name, first or
last name, contact, e-mail, phone or title are never read: the file is parsed in memory, and what
those columns hold is never stored. An e-mail address contributes its domain only; free-mail
domains (gmail and the like) are dropped. An entry that reads as an instruction to an AI model is
kept in the list but not used; for a customers list, the run tells you how many were left out.

A *lost-deals* document must be a table — CSV, TSV or XLSX; any other format is refused. It is kept
without its labelled person columns and without the columns a CRM names after the person a deal
was with ("Champion", "Decision maker", "Signed by"); an e-mail anywhere in it becomes its domain
and a phone number anywhere is removed. **A CSV, TSV or XLSX uploaded as *material*** is reduced
the same way, and a warning on the document says so.

**A PDF is refused as a list and as lost deals**, with the words: "Upload a list as CSV or XLSX — a
PDF list cannot have its person columns removed before it is read." We have no local PDF parser
(§4.5): a PDF could only be reduced after a model had read all of it.

**Two limits you should know.** (a) A list with **no header row Phiuto recognises** is read as "the
first column is the company". If your first column holds people's names, they are stored as if they
were company names. The document then carries the warning: "No column header was recognised, so the
first column was read as the company names. If it holds people, delete this document, give the
company column the header "Company" and upload it again." Deleting it takes those entries out of
everything derived from it (§9.1). (b) In *material* and in the free text of a table, an unlabelled
name inside a sentence ("Reason: Sven said no") is not detected or removed.

*Note for the reviewer: earlier versions of this section described a third limit — a list uploaded
as a PDF held whole on disk and sent whole to OpenAI. On 2026-09-22 the code refuses it
(`server._keep_upload`; `test_api_hosted.py`, `test_a_pdf_is_refused_for_every_list_kind`), so the
limit is gone. A change of kind cannot bring it back: a document's kind can be changed only among
the three list kinds (§4.7), and a PDF can never have been one of them.*

**4.4 Text extraction.** Office files are unpacked in memory with caps on member count, declared
size and compression ratio checked before anything is inflated; a part containing a document type
declaration or an entity declaration is refused; no part is written to disk; no external link is
followed. Extraction runs off the request thread with a 20-second limit.

**4.5 PDFs go to OpenAI on your key.** We have no local PDF parser, and a PDF is accepted as
*material* only (§4.3). Its text comes from one model transcription of the **whole file**, sent as
inline file data with your OpenAI API key — so nothing is left in your OpenAI file store — at the
start of the first run that uses the document (inside that run's budget, at most 30 % of it) or
when you press *transcribe* (at most €0.50 for that one call). The limit is 20 MB. The transcript
is stored whole, labelled as a machine transcript; the same file uploaded twice is read once. If a
run's budget cannot cover the transcription, the PDF waits for a later run. If the model fails on
the same PDF in two runs, the document is set aside and its original deleted; the document says
what to do.

**4.6 Use in a run.** Extracted text enters the "understand" stage as if it were a page of your
site. A claim counts as *stated* only if its quote is verbatim in the text. Evidence from a
document is labelled as yours, and **can never corroborate a person** found in public sources.
Your *customers* list becomes exclusions and a lookalike seed; *targets* are worked first;
*exclusions* are excluded from the search. To exclude them, their names are **written into the
prompts** that ask OpenAI for new companies: up to 40 entries of one combined list — your company's
name and domain, your named customers, your competitors, then your exclusions — go into every such
search request, web search attached (§5.4). The companies in your *targets* and *exclusions* lists
are copied into the options of each run that uses them (up to 500 each), and stored with that run
until its retention period ends (E6 §9). The file name you gave a document is sent to OpenAI with
it: it heads the page every prompt reads the document as, and a PDF goes to OpenAI under its name. Phiuto contacts nobody, so it cannot promise that a
company is "never contacted": whom you contact is up to you.

**4.7 Storage.** What we keep of an upload is its kept text — for a list, the reduced company list;
for a table, the table without its people (§4.3) — and its metadata (file name as you gave it,
kind, type, size, hash, status, warnings, time), as rows in your workspace's own SQLite database.
**The original file is discarded as soon as extraction returns.** There is one exception: a PDF
waiting for transcription. It is kept under your workspace's own directory at `uploads/<sha256>`,
readable by the service's own user only (mode 0600), and deleted the moment its transcript is
stored, when the document is set aside (§4.5), or when you delete the document. A document's kind
can be changed only among the three list kinds; any other change is refused (409) and you are asked
to delete the document and upload it again, because reduced text cannot be un-reduced. The same
file uploaded again as a kind that keeps it the same way is not read again; uploaded as a kind that
keeps it differently, it is read again for that kind. *Seen in code and tests on 2026-09-22 —
Annex B row 3.*

**4.8 No automatic expiry.** The retention sweep (E6 §9) does not touch documents — neither their
stored text nor a PDF original still waiting for transcription (§4.7). They stay until you delete
them. What a *run* took from them — the companies copied into its options, the quotes in its
seller model and playbook — is swept with that run, 180 days after it (E6 §9).

**4.9 Your typed inputs.** The brief, lists and other options you type for a run, and the defaults
you save for your workspace, are yours too. They are not uploads and these terms do not name them
elsewhere. What happens to them: a run's options are emptied by the sweep with the run; the saved
defaults are kept until you change them or delete the workspace. Neither is searched by an erasure
(E6 §3.2 P8–P9). *Note for the reviewer: whether typed inputs belong under these terms, or are
the client's own account data, is not settled — the same question E6 question 7 asks about
outcome marks.*

## 5. Sub-processors

**5.1 Hosting.** `[TO FILL: hosting provider, legal entity, region, link to its data-processing
terms]`. It stores everything at rest. You authorise it. *Note: `identity/12` requires EU hosting
for data at rest. The spec recommends an EU host and does not enforce one in code.*

**5.2 OpenAI is our sub-processor.** Text from your uploads, and your PDFs, are sent to OpenAI by Phiuto, **from Phiuto's own OpenAI account and key**, to read and analyse them. You authorise that by uploading. OpenAI acts as Phiuto's processor under `[TO FILL: OpenAI's data-processing addendum, signed by Phiuto's organisation, with its transfer mechanism — DPF and/or SCCs]`; Phiuto flows down to OpenAI the obligations of Art. 28(3) that the addendum provides `[TO FILL: reviewer to confirm the flow-down]`. Region and retention settings of Phiuto's OpenAI project: `[TO FILL: EU data residency and zero data retention, if approved by OpenAI]`.

*Notes for the reviewer.* (a) This replaces the earlier draft position (OpenAI as a processor the client engaged with its own key), which the operator-key change made untenable: Phiuto chooses OpenAI, holds the account and writes every request. (b) OpenAI's addendum warrants that the customer — now Phiuto — "has provided all necessary notices, and has and shall maintain … all necessary rights, consents and authorizations" to provide the data (§3.1 of the version read on 2026-09-21). Phiuto gives that warranty for everything it sends, including the names and titles it selects from public pages (E6 §7). (c) The client's own warranty to Phiuto for what it uploads is §7 of these terms.

**5.3 What we do to limit what OpenAI keeps.** Requests are sent with `store=False`, so nothing is kept as application state, with two exceptions: a fallback to stored state if the account rejects the stateless tool loop, and the opt-in thorough search, which runs in background mode and is therefore sent with `store=True` (a background answer is fetched back by id and only a stored one can be). Stored responses are retained by OpenAI for at least 30 days **in Phiuto's project** until deleted. `[TO FILL: Phiuto deletes them after retrieval — code change pending (audit `llm-02`); until it ships, they age out with OpenAI's period and Phiuto cannot honour an earlier erasure for those copies.]` OpenAI's abuse-monitoring logs, which can include prompts and responses, are "retained for up to 30 days, unless longer retention is required by law, or is reasonably necessary to protect our services or any third party from harm" (https://developers.openai.com/api/docs/guides/your-data, read 2026-09-21); a zero-data-retention approval for Phiuto's organisation, if granted, would change that `[TO FILL]`. The public scout never uses the stored path.

**5.4 Search.** Company names from your *targets*, *customers* and *exclusions* lists may appear in
requests sent to OpenAI with its web search attached, on your key, and in queries sent through the
operator's self-hosted metasearch and the engines behind it (`docs/adr/0010`):

- **Every** request that asks OpenAI's web search for new companies (`seed.search`, and the opt-in
  thorough search), and the prompts that plan the free search tiers and read list pages, carry a
  line "NEVER RETURN (seller, customers, competitors): …" with up to 40 entries of one combined
  list, in this order: your company's name and domain, your named customers (from your site and
  your *customers* list), your competitors, then your *exclusions*, typed and uploaded
  (`understand.compile_goal`, `seed._brief`, `discover.py`). With many customers the 40 places
  are filled before your exclusions are reached; with few, your do-not-contact and open-deal
  entries go to OpenAI on every search wave.
- Up to six customer names are written into the search angle that asks for companies resembling
  them, and up to 25 into the playbook prompts sent to OpenAI (`backend/phiuto/plan.py`,
  `backend/phiuto/strategy.py`).
- Up to 25 named *targets* are put into one search request that resolves their websites
  (`backend/phiuto/engine.py`).

Our draft position is that a company name is not personal data.
*Note for the reviewer: a sole trader's business name, or a company named after its owner, is an
obvious counter-case, and a targets, customers or exclusions list can contain both. Nothing in
the product tells them apart. And a list uploaded with no header row Phiuto recognises is read as
"the first column is the company" (§4.3): if that column held people, their names are among the
entries sent. Re-read on 2026-09-22.* Engines: as configured by default in `backend/searxng/settings.yml`, Wikipedia,
Wikidata, Wikinews and Mwmbl; `[TO FILL: the engines this deployment enables — the founder's open
decision in ADR-0010]`.

**5.5 Changes.** We will tell you `[TO FILL: how, and how far in advance]` before adding or
replacing a sub-processor, and you may object. *The spec describes no notification mechanism —
the hosted app sends no e-mail (spec §5.1).*

## 6. Confidentiality and people

`[TO FILL: who at the operator can access the server; the confidentiality commitment they are
under.]` *Fact: anyone with access to the server's volume can read every workspace's database
and uploads. There is no application-level encryption at rest (§A.9).*

## 7. Your obligations

7.1 You have a lawful basis for the personal data in what you upload, and the right to upload it.

7.2 You have told the people concerned what you need to tell them.

7.3 You do not upload special categories of personal data, data about children, or payment data.

7.4 You give lists a header row, you check what Phiuto kept of each list (the document's "what I
read" view, `GET /api/documents/{id}/text`) and delete it if people were kept as companies (§4.3),
and you do not rely on us to strip personal data from free text.

7.5 Your use of your OpenAI API key with this service is permitted by your agreement with OpenAI.
**We have not verified this for you.** OpenAI's API reference says of a key: *"Don't share it with
others or expose it in any client-side code such as browsers or apps"*
(https://developers.openai.com/api/reference/overview, read 2026-09-21), and we have had no legal
review of whether OpenAI's terms allow a customer to use its key with a hosted service. Check your
agreement before you accept.
*Note: the two sentences above are part of the terms, so that the confirmation is an informed one;
the sign-up text says the same (`byok-disclosure.md`, block 2). We could not read OpenAI's
Services Agreement (HTTP 403 to our fetcher on 2026-09-21). When `docs/legal/README.md` step 3 is
done, replace them with what the legal read found.*

7.6 You do not use the service to look for people to hire — candidates, job seekers, recruiting on
your behalf. The service refuses a brief that asks for that. Selling to HR or recruiting teams, as
your buyers, is not affected.
*Draft clause, added 2026-09-22. Spec §7 says "the terms state the same rule" as the code's
refusal (`server.recruiting_refusal`); no text a client accepts said so until now. The code
refuses only a brief that uses one of a short list of phrases (E6 §1); this clause is what reaches
the rest. It is placed here because these terms are the only text a client accepts, although they
cover uploads; where it belongs, and in what words, is for the reviewer (E6 question 25).*

## 8. Requests from the people in your material

If someone named in your uploads asks us about their data, we will pass the request to you and
will not answer it ourselves, unless the law requires otherwise. We will help you respond:

- **Find and read:** `GET /api/workspace/export` gives you your workspace's runs with their logs,
  documents, seller models, playbooks and outcome marks as JSON, including the kept text of every
  document (not the cached public pages, and not the account and audit records Phiuto holds as
  controller); `GET /api/documents/{id}/text` shows one.
- **Delete:** delete the document (§9.1). *Limit: the erase-a-person function (E6 §10) acts on run
  results, cached public pages, and your seller descriptions and playbooks. It does not search or
  rewrite your uploaded documents, on purpose: taking a name out of your material is your
  decision.*

*Note: there is no tool that searches documents for a name. At design-partner scale the export is
the tool.*

## 9. Deletion and return

9.1 **One document.** Deleting a document removes its kept text and, if one is still held, the PDF
original (§4.7). It also deletes every saved version of your seller model and playbook that was
read from it — the playbook you approved included — and takes out of every run that used it what
the run took from it: the quotes and pages from that document, and for a list its entries — in the
run's options, seller model, goal, plan and playbook, and in the run's results where an entry
stands as a whole value (a rejected company), not inside running text. The deleted values are
zeroed in the database file. **Not touched: the run's event log.** A warning about a failed search
can quote the first 80 characters of its search angle, which can name your customers, and a
company rejected because it is on your exclusions list is named in a `rejected` event; both stay
until the run's retention period ends (E6 §9).
*Seen in `Store.delete_document` and `_forget_document`, 2026-09-22; `seed.seed_wave`, `engine.py`;
spec §15.*

9.2 **Everything.** `DELETE /api/workspace`, after you re-enter your password, stops your
workspace's runs, removes your workspace directory — database, PDF originals, page cache,
fingerprints — and your users, sessions, invitations and reset links; the control database zeroes
the deleted rows in its file. The directory's files are removed, not overwritten: their blocks stay
on the server's disk until the file system reuses them. What remains:
- operator audit rows: identifiers and counts, no e-mail address, no content. They include your
  workspace's id on each action, and, if you ever erased a person, a `person.erased` row with the
  time and the counts;
- if you ever erased a person, the global suppression hash, with the time it was made. It holds no
  name and no workspace id — but its time matches the time of your `person.erased` audit row, so
  **the operator can still tell that the erasure was yours** after your workspace is gone. While
  your workspace exists, its own database also holds the hash; a backup taken before the deletion
  keeps that copy and that link (§9.5; E6 §10).

9.3 **Return.** The export in §8 is available at any time before deletion. Original files are not
included in it: we do not keep them (§4.7), and you already hold them.

9.4 **By us.** We may disable or delete a workspace `[TO FILL: on what grounds, with what notice,
with what export window]`. The operator commands are `admin disable` and `admin delete`.

9.5 **Backups.** `[TO FILL: backup schedule and retention.]` A backup taken before a deletion still
contains the deleted data until the backup expires. *`backend/DEPLOY.md` (re-read on 2026-09-22)
states this and calls 14 daily copies "a reasonable start". `admin backup` copies the databases
only, as owner-readable files, and says on every run that PDF originals still waiting to be read
and the scraping fingerprints are not included (`__main__._admin_backup`); `DEPLOY.md` tells the
operator to copy `uploads/` separately. It is advice to whoever deploys; the application neither
schedules nor prunes backups. A backup taken after a deletion or an erasure does not carry the
removed values in free pages (`secure_delete`; E6 §6). All of this describes the compose
deployment. The untested Fly.io alternative (`backend/deploy/fly.toml`) also turns on the hosting
provider's scheduled snapshots of the whole data volume, kept 30 days — PDF originals and the
fingerprint store included — which no deletion, sweep or erasure reaches (E6 §9). If it is used,
this clause must say so.*

**After a restore** (draft position): deletions you made after the backup was taken are re-applied
before the service is opened again — a deleted workspace is deleted again, and you are told of any
document you deleted in that window so you can delete it again (there is no operator command that
deletes a single document). All sessions are signed out, and a user who changed a password in that
window is asked to change it again. *As built on 2026-09-22 this is an operator procedure, not code:
`backend/DEPLOY.md` "Restore" step 5 lists the deletions from the pre-restore audit log and names the
commands; it has been tested against a real backup, but a full restore has never been rehearsed.*

9.6 **OpenAI.** Deleting data here does not delete anything in your OpenAI account (§5.3).

## 10. Personal-data breaches

`[PLACEHOLDER — to be written with the reviewer.]` Art. 33(2) GDPR: *"The processor shall notify
the controller without undue delay after becoming aware of a personal data breach"* (wording as
reproduced at https://gdpr-info.eu/art-33-gdpr/, read 2026-09-21). To settle: what "aware" means
for a service operated by `[n]` people; the hours we commit to `[TO FILL]`; the channel — the
account e-mail address is the only contact we hold, and **the app itself sends no e-mail**, so a
notification is a person writing to you; what the notice contains; who pays for what.

*Facts that bear on detection: access logging is off at the proxy and the app server by design
(spec §9, §13), to keep personal data and secrets out of logs. The control database has an audit
table (identifiers and counts only). As read on 2026-09-22 it records: sign-up (with the accepted
terms version), sign-in, sign-out, password change and reset, reset links and invitations issued
by the operator, key checks (result code only), workspace updates (field names only), exports,
disabling, enabling and deletion, document uploads, transcriptions and deletions, run starts,
playbook approvals and erasures (counts only) — Annex B, row 11. It does not record failed
sign-ins, reads of data, or requests refused by a rate limit. There is no intrusion detection, and
no monitoring ships with the deployment (`backend/DEPLOY.md`, residual risk 9).*

## 11. Audits and information

`[PLACEHOLDER — to be written with the reviewer.]` Art. 28(3)(h) concerns making available
information necessary to demonstrate compliance and allowing for audits. What we can offer
today without further work: this repository's design spec and ADRs; the test suite, including the
two-workspace isolation tests that walk every route (`backend/tests/test_isolation.py`) and the
canary-key test (`test_byok.py`); the deployment files. To settle: frequency, notice, cost,
confidentiality, and whether a written questionnaire satisfies a client of this size.

## 12. International transfers

12.1 **By us:** `[TO FILL: hosting region. If outside the EEA, the transfer mechanism.]`

12.2 **Through your OpenAI account:** governed by your agreement with OpenAI. Its DPA §4.1 says
that for EEA and Swiss data, transfers outside the EEA are made on the basis of standard
contractual clauses or an adequacy decision. Where your data is processed depends on your OpenAI
project's region. *The code has no per-workspace OpenAI endpoint setting, and hosted mode refuses
to start with `OPENAI_BASE_URL` set, so every call goes to OpenAI's default endpoint; a client with
an EU-residency project (`eu.api.openai.com`) is an untested case, and OpenAI's page says
background mode cannot be used in the EU region.*

## 13. Liability, term, law

`[TO FILL with the reviewer: liability cap; term and termination; governing law and venue;
order of precedence with any commercial agreement; supervisory authority.]`

## 14. Acceptance and changes

14.1 You accept these terms at sign-up by ticking the acceptance box. We record the terms version,
the time, and an audit entry. *Note: `identity/08` says "signed". Whether a recorded click-through
is enough is E6 question 15.*

14.2 When these terms change, the version changes (`docs/legal/README.md`). *Gap, still open on
2026-09-22: the app does not ask existing clients to accept a new version. `admin workspaces` lists
the version each workspace accepted, so the operator can see who is behind.*

---

## Annex A — Security measures

*Items marked ✓ were seen in code on 2026-09-22 (and, where named, in a test). None of this has
been penetration-tested. Nothing here has been run against the live internet or for a real
client.*

| # | Measure | Spec | Seen in code |
|---|---|---|---|
| A.1 | **One directory and one SQLite database per workspace.** Isolation is by file, not by a column in a shared table; a forgotten `WHERE` clause cannot leak another client's data. Directories are mode 0700. | §3 | ✓ `tenancy.py` |
| A.2 | **No cross-workspace reads.** The workspace comes from the session and only from the session; no route accepts a workspace id; a document or run id from another workspace returns 404. A test builds the cross-tenant matrix from the route table, so a new route cannot be forgotten. | §5.2, §14 | ✓ `server.py`; `tests/test_isolation.py` |
| A.3 | **Uploads are never executed or rendered**; type sniffed from bytes; macro-enabled and legacy binary Office refused. | §7 | ✓ `documents.py`; `tests/test_documents.py` |
| A.4 | **Archive and XML hardening**: member, size and ratio caps before inflating; DOCTYPE/ENTITY refused; hardened XML parser; nothing unpacked to disk; 20-second limit; the list reducer bounded in time and per cell. | §7 | ✓ `documents.py`; `tests/test_documents.py` |
| A.5 | **From lists, company columns only**; person columns and e-mail local parts dropped at ingestion; **a PDF refused for every list kind and for lost deals**; tables kept without their people; originals discarded after extraction, except a PDF awaiting transcription. | §5.6, §7, §15 | ✓ `documents.py` (`storable_text`, `parse_company_list`), `server.py` (`_keep_upload`); `tests/test_api_hosted.py`, `test_golden_hosted.py` |
| A.6 | **Accounts**: passwords hashed with scrypt on a bounded pool; session tokens stored only as an HMAC; cookie `Secure`, `HttpOnly`, `SameSite=Lax`, `__Host-` prefixed; 14-day sliding and 90-day absolute session lifetime; invitation-only sign-up by default. | §5.1 | ✓ `auth.py`, `control.py`; `tests/test_auth.py` |
| A.7 | **Request guards**: host allow-list, custom-header, `Origin` and `Sec-Fetch-Site` CSRF checks, security headers, per-scope rate limits that fail closed, body-size cap, validation errors that never echo input. | §5.2, §15 | ✓ `server.py` (`Guards`), `auth.py`; `tests/test_api_hosted.py` |
| A.8 | **Secrets stay out of storage and logs**: the OpenAI key is never stored; key-shaped strings are redacted from anything persisted or logged, including every log record of the process. | §5.3 | ✓ `redact.py`, `keycheck.py`; `tests/test_byok.py` (a canary key, absent from disk, responses, the event stream, exports, the audit log and debug logs) |
| A.9 | **Not present: application-level encryption at rest.** No vetted cipher is available under the dependency freeze (spec §1). Disk encryption is the hosting provider's. The control database file is created owner-readable only; deleted values are zeroed in each workspace's database and in the control database (`secure_delete`). Not in the scraping-fingerprint store, whose rows an erasure deletes over a plain connection, and not in a deleted workspace's files, which are removed, not overwritten. | §3 | ✓ `control.py` (`_owner_only`), `store.py` (`_SCHEMA`; `_forget_adaptive` without it), `tenancy.py` (`Workspaces.delete`: `shutil.rmtree`); `tests/test_store_hosted.py` |
| A.10 | **Deployment**: one app container, non-root user, read-only root filesystem, every capability dropped and one added back (`SYS_CHROOT`, which Chromium's sandbox needs), no privilege escalation, no access logs; host firewall rules drop container egress to private and metadata address ranges. These are instructions to whoever deploys. | §5.5, §13 | ✓ `backend/deploy/docker-compose.yml` (`user: "10001:10001"`, `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`) and `backend/deploy/Caddyfile` (no access log; a filter deletes client IP, port, URI and headers from Caddy's runtime log) — re-read 2026-09-22; container logs rotated at 10 MB × 5 (SearXNG 1 MB × 1). The firewall rules (`backend/deploy/egress-firewall.sh`) take effect only when the operator installs them. `backend/DEPLOY.md` notes that the app's own warning-level log can still carry the URL of a page it failed to fetch |
| A.11 | **The only path to an untrusted URL is the fetch gateway** (SSRF rules, deny-list, `robots.txt`). Three kinds of fixed, configured host are reached outside it, by design: the open company registers and the operator's metasearch, through a client with a host allow-list that follows no redirects (`apiclient.py`), and OpenAI, through its own SDK client. Evasion cannot be enabled when hosted. | §4, §5.5; `docs/adr/0010` | ✓ `hosting.py`, `gateway.py`, `apiclient.py` |
| A.12 | **Backups** through SQLite's online backup with an integrity check; each copy owner-readable only. Not included: PDF originals awaiting transcription and the scraping fingerprints. | §9 | ✓ `control.py`, `store.py` (`backup`), `__main__.py` (`admin backup`); `tests/test_cli.py`, `test_store_hosted.py` |

## Annex B — Where to check, before these terms are offered to anyone

| # | Claim | Check |
|---|---|---|
| 1 | Upload limits and defaults | `backend/phiuto/hosting.py` |
| 2 | Accepted and refused types; caps; never executed | `backend/phiuto/documents.py`; `backend/tests/test_documents.py` |
| 3 | **Originals are discarded when extraction returns. The only original kept is a PDF waiting for transcription — mode 0600 — deleted when its transcript is stored, when it is set aside, or with the document. A change of kind outside the list kinds answers 409** (spec §7) | ✓ 2026-09-22: `_keep_upload`, `transcribe_document`, `patch_document`, `delete_document`, `_drop_original` in `backend/phiuto/server.py`; `_transcribe`, `_drop_original`, `_set_aside` in `backend/phiuto/understand.py`; `Workspaces.uploads_dir` in `backend/phiuto/tenancy.py`; `documents.original_path`; `tests/test_api_hosted.py` (`test_a_pdf_waits_for_its_transcription_and_its_original_goes_when_the_text_is_stored`), `test_golden_hosted.py`, `test_understand_documents.py` |
| 4 | What text is persisted per kind | `documents.storable_text` |
| 5 | PDF transcription: inline file data, `store=False`, cached by hash | `documents.transcribe_pdf`, `backend/phiuto/llm.py` |
| 6 | Document evidence cannot corroborate a person | `documents.source_kind_for`; `independence_group="seller"` wherever document evidence is built — ✓ `understand.py` and `strategy.py` on 2026-09-22 |
| 7 | Export contents | `Store.export_all` in `backend/phiuto/store.py`; `export_workspace`, `_workspace_view` in `backend/phiuto/server.py` |
| 7a | The combined list of up to 40 names in every seed-search prompt (§4.6, §5.4) | `compile_goal` in `backend/phiuto/understand.py` (`exclusions`); `_brief`, `seed_wave`, `deep_seed` in `backend/phiuto/seed.py`; `prepare`, `_mine_list_page` in `backend/phiuto/discover.py` |
| 7b | Document file names in prompts (§4.6) | `document_page`, `transcribe_pdf` in `backend/phiuto/documents.py` |
| 8 | Workspace deletion removes the directory and the account rows; audit rows stay | `Workspaces.delete` in `tenancy.py`; `ControlPlane.delete_workspace` in `control.py` |
| 9 | 404, never 403, across workspaces | `backend/tests/test_isolation.py` |
| 10 | Terms acceptance is recorded | `ControlPlane.sign_up`, `accept_terms` in `control.py` |
| 11 | **Which events the audit table actually records** — §10 must list them, and only them | `grep -n "audit(" backend/phiuto/*.py` — on 2026-09-22: `user.signed_up` (`control.py`); `user.logged_in`, `user.logged_out`, `user.password_changed`, `user.password_reset`, `key.checked`, `workspace.updated`, `workspace.exported`, `workspace.deleted`, `document.uploaded`, `document.deleted`, `document.transcribed`, `run.started`, `strategy.approved`, `person.erased` (`server.py`); `invite.created`, `reset.issued`, `workspace.disabled`, `workspace.enabled`, `workspace.deleted`, `person.erased` (`__main__.py`). Re-check at release. |
| 12 | **Release-blocking:** `TERMS_VERSION` equals the version in this document's header and in `byok-disclosure.md`. A release that has a sign-up screen must not ship while they differ, or a recorded acceptance does not say which text was shown | `backend/phiuto/hosting.py` — on 2026-09-22: `TERMS_VERSION = "2026-09-21-draft"`, equal; held equal by `tests/test_cli.py` (`test_the_terms_version_in_the_code_is_the_one_the_legal_drafts_name`) |
| 13 | **A PDF is refused for every list kind and for lost deals** (§4.3) | ✓ 2026-09-22: `_PDF_LIST_REFUSAL`, `_LIST_KINDS_NO_PDF` in `backend/phiuto/server.py`; `tests/test_api_hosted.py` (`test_a_pdf_is_refused_for_every_list_kind`). A PDF read as material is still sent whole to OpenAI (§4.5) |
| 14 | Deleting a document deletes the versions derived from it and takes its content out of the runs that chose it (§9.1) | `Store.delete_document`, `_forget_document` in `backend/phiuto/store.py`; `tests/test_understand_documents.py`, `test_store_hosted.py` |
| 15 | What survives a workspace deletion, and what it still reveals (§9.2) | `ControlPlane.delete_workspace`, `audit`, `add_erasure_hash` in `backend/phiuto/control.py`; `tests/test_api_hosted.py` (`test_a_deleted_account_leaves_nothing_readable_in_the_control_database`) |

## Questions for the reviewer on this document

1. §5.2 — is "OpenAI is a processor the client engaged directly" tenable?
2. §14.1 — is a recorded click-through a "signed" processor agreement for these clients?
3. §4.3 — is reducing lists to companies enough to say lists carry no personal data, given the
   no-header limit (warned, not prevented)?
4. §9.1 — *overtaken by the code:* deleting a document now deletes the playbook and seller-model
   versions read from it. What remains: a deleted list's entries are removed from a run's
   *results* only where an entry is a whole value, not from running text. Is that enough?
5. §10, §11 — what breach and audit commitments are proportionate for an operator of this size?
6. §1.2 — if the client turns out to be controller of run results (E6 question 2), what must
   these terms add?
7. §5.2 note (a) — the client gives OpenAI the DPA §3.1 warranty for person data Phiuto selected.
   Must these terms say so in the body, not only in a note?
8. §1.4, §5.4 — are the two draft positions (an API key and a company name are not personal
   data) safe to state at all? §5.4 now names what reaches OpenAI's search on every wave: up to 40
   names from the client's customers and exclusions lists, beside its own name and its competitors'.
9. §4.3, §4.5 — *overtaken in part by the code:* a PDF is now refused for every list kind and for
   lost deals. What remains: a material PDF is held whole on disk until it is read and is sent
   whole to OpenAI on the client's key; a table's free text keeps a name written inside a sentence.
   Is the client's basis, accepted once, enough for that (E6 questions 15 and 27)?
10. §9.2 — after a workspace is deleted, the audit log and the timestamps still tie the client to
    any erasure it made (E6 §10, question 12). Must these terms say so before a client accepts?
11. §7.6 — the draft acceptable-use clause. Does it belong in these terms, and does it need more
    than the code refuses (E6 question 25)?
