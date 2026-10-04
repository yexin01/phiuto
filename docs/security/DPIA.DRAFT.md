# Data protection impact assessment (Art. 35) — DRAFT

> **DRAFT. Not legal advice; nobody qualified has read it.** Written 2026-09-29 from the code and `docs/legal/`, after the founder's decisions that clients never sign in and that scouts return companies and roles only. It does not replace the legitimate-interest assessment (`docs/legal/E6-…DRAFT.md`), whose named-contact flow is no longer in the product. **Decision for the founder: commission a review of this, E6 and privacy-notice Part C together before the scout goes live** (`FOUNDER-ACTIONS.md`).

## 1. Is a DPIA required? (our reading — counsel to confirm)

With named contacts gone, the case is weaker than before, but two EDPB/IMY indicators still point to one: **combining datasets** (registers, job ads, company sites, search results) and **new technology** (language models reading those sources). The people affected are not the visitors but people who appear incidentally on the pages Phiuto reads. Doing the assessment costs little; skipping it is the riskier call.

## 2. Processing described (one flow: the public scout)

| | |
|---|---|
| Purpose | Show a company which other companies fit what it sells, why now, and which role to contact |
| Controller | Phiuto `[TO FILL]` |
| Data subjects | (a) Visitors. (b) People who appear incidentally on public pages Phiuto fetches (a team page, a press release). Nobody is looked up |
| Data | (a) The website typed, optional place names; IP address in memory only; a keyed pseudonym of it sent to OpenAI. (b) Page text held in a 2-day cache; names inside quoted text are removed from results *(being built)* |
| Sources | Company websites, official registers (sole traders dropped), job-ad API (non-personal fields), public search results |
| Recipients | OpenAI (processor, US), hosting (Vercel, planned), anyone holding a scout link (roles-only results) |
| Retention | Scout 30 days or earlier deletion; page cache 2 days; register cache 7 days; IP never stored |
| Transfers | OpenAI US `[TO FILL: DPA, DPF/SCCs, EU residency, zero retention]`; Vercel `[TO FILL]` |

Account mode (sign-in, uploads, named contacts) exists in the code but is **not deployed**; it would need its own assessment.

## 3. Necessity and proportionality

- **Lawful basis:** legitimate interest (Art. 6(1)(f)) for incidental processing of public page text; the visitor's own data to provide the scout they asked for and to keep it affordable and safe (rate limits).
- **Minimisation built in:** no person is researched; LinkedIn is never fetched; sole traders and personal identity numbers are dropped at parse time; job-ad requests exclude personal fields; filings are read for numbers only; the visitor's IP never reaches disk.
- **Transparency:** privacy notice Part C, linked before the visitor presses the button *(being built)*.
- **Rights:** a visitor deletes their own scout; anyone can ask for erasure at `[TO FILL]`; `admin erase` purges cached pages by name and domain.

## 4. Risks and measures

| Risk | Our view | Measure | Gap |
|---|---|---|---|
| A name slips into a public result through a quote, a signal summary or a sole trader's company name | Medium / low | Roles-only serializer, name filter at source and at output, sole traders dropped | Being built; a lone name or a lowercase mention can pass (documented residual) |
| A scout link is shared or leaked | Medium / low | Results carry no named people; link is a 128-bit token stored hashed; 30-day deletion; delete needs a second secret | Public routes being built |
| Visitor tracking | Low / low | No cookies or storage; IP in memory; keyed pseudonym only | Notice Part C to be published |
| Data held too long by OpenAI | Low / medium | `store=False` | A provider-error fallback can switch a run to stored state; fix planned. Zero data retention to request |
| A prospect — who never signed up — is shown a booking page about their company, and the seller learns that the page was opened and that a booking was reported | Low / low | No name, e-mail or answer is stored or shown; only two provider identifiers and a status; the seller's view says "reported by the prospect's browser — not verified"; pages go with the scout (30 days) or on revocation; every wrong token gets one answer | The page and the Calendly frame are not built: the prospect must be told, before the frame loads, that Calendly will see them. Reported identifiers can be forged by anyone holding the share link (review M1). Notice Part C to name prospects |
| Breach of stored scouts | Low / low (roles only) | Hashed tokens, no logs of paths or IPs | Encryption at rest and backups depend on the Vercel design |

## 5. Residual risk and next step

Acceptable once the roles-only output, the name filter and the public routes are built and tested, and Part C is published. `[TO FILL: reviewer, date, decision]`.
