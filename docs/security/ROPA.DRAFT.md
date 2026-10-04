# Record of processing activities (Art. 30) — DRAFT

> **DRAFT.** Controller details `[TO FILL]`. Written 2026-09-29 for the product as decided that day: **clients never sign in; the public scout is the only product**. Retention figures are enforced by the sweeps and pinned by `backend/tests/test_security_claims.py`.

**Controller:** `[TO FILL: legal entity, address, contact, DPO if any]`. **Joint controllers:** none. **Supervisory authority:** IMY (Sweden). **Processor role:** none (Phiuto processes nothing on a client's behalf).

| # | Purpose | Data subjects | Categories | Recipients | Transfers | Retention | Security (Art. 32) |
|---|---|---|---|---|---|---|---|
| 1 | Running a scout a visitor asked for | Visitors | Website typed, optional place names | OpenAI, hosting | OpenAI US `[TO FILL]` | 30 days or visitor deletes | `SECURITY-OVERVIEW.md` §2–§4 |
| 2 | Abuse limits and cost control | Visitors | IP address (memory only); keyed pseudonym sent to OpenAI | OpenAI (pseudonym only) | OpenAI US | IP: until restart or limiter clean-up, never written | same |
| 3 | Reading public sources for a scout | People who appear incidentally on fetched pages | Page text (may contain names) | OpenAI | OpenAI US | Page cache 2 days; names removed from results *(being built)* | same |
| 4 | Erasure and objection handling | Requesters | Keyed hash of name and domain (never the name) | — | — | Until withdrawn | same |
| 5 | Security logs | — | Error type and stack frames; no IP, path or credential | Hosting | per host | `[TO FILL: age limit]` | same |
| 6 | Booking links: the visitor adds the seller's scheduling link to a finished scout, each lead gets a page the prospect may open from an outreach message, the visitor may have reported bookings checked with Calendly *(backend built 2026-09-30; the prospect's page and the frame are not live)* | Visitors (sellers); **prospects** — people at the scouted companies who open a page (they never signed up and have not been told yet: notice Part C must say so) | The seller's link (host and path; query and fragment dropped); per page: a random reference, the SHA-256 of a derived token, status, open and report times; for a reported booking the provider's two identifiers (pseudonymous; never a name, e-mail, answer or booking time); the visitor's own Calendly token: memory for one call, never stored or logged; IP address (memory only, rate limits) | Calendly: the prospect's browser if the framed page is used; Calendly's API when the visitor verifies (their token and the two identifiers) | Calendly US `[TO FILL]` | With the scout (30 days) or until the visitor revokes the link; nothing of a prospect beyond the two identifiers | Tokens derived and kept as SHA-256; every miss is one answer; `SECURITY-OVERVIEW.md` §2; booking security review 2026-10-01 in `internal/AUDIT-2026-09-28.md` |

Not in production: account mode (accounts, uploads, named contacts) and its processor role. If it is ever deployed, add its rows and the processor record (Art. 30(2)) first.
