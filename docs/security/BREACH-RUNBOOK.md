# Personal-data breach runbook (GDPR Art. 33–34)

> **DRAFT — have counsel read §3 before the first external client.** `docs/INCIDENT-RESPONSE.md` covers supply-chain compromise of the repo and the site; it does **not** cover a breach of the backend's personal data, which is what this file is for. Use both if a compromise touches both.

A **personal-data breach** is any security incident that destroys, loses, alters, discloses or gives access to personal data by accident or unlawfully. Examples specific to Phiuto: a run link leaked with its results; a workspace readable by another tenant; a backup or volume snapshot copied out; the operator OpenAI project exposed; a container log holding paths or ids shared.

## 1. Clock

**Awareness starts when anyone on the team has a reasonable degree of certainty that a breach happened**, not when the analysis ends. Write the time down (`register` below). Notify the Swedish supervisory authority (**IMY**, via its e-service) **without undue delay and within 72 hours of awareness** unless the breach is unlikely to result in a risk to people. If you cannot finish in 72 hours, notify in phases (Art. 33(4)).

Hosted client data (Phiuto as processor): tell **each affected client without undue delay** — they hold the 72 hours (`docs/legal/processor-terms.DRAFT.md` §10, `[TO FILL: our promised notice time]`).

## 2. First 60 minutes (contain, preserve, decide)

1. **Name an incident lead** `[TO FILL]` and open the register (§5). One writer.
2. **Preserve before you fix**: copy `docker compose logs` (they hold types and frames only, no paths or IPs), `docker inspect`, the `control.sqlite3` audit table, and `ls -la var/ws/`. Do not restart the container until you have copied its logs; do not delete workspaces.
3. **Contain** (pick what fits; each has a cost):
   - suspected session theft or code execution: stop the app container (all runs end `interrupted`), rotate `PHIUTO_SECRET` (signs everyone out; keep the old value in `PHIUTO_SECRET_PREVIOUS` only if you must keep invites/reset links valid — usually do not);
   - OpenAI key exposed: revoke it in the OpenAI dashboard first, then issue and deploy a new one (the app refuses to boot without a valid key);
   - a public run link leaked: delete that scout (`DELETE` with its secret, or delete its workspace directory and `public_runs` row by hand) — do **not** expect the link to die by itself before 30 days;
   - infrastructure access lost: follow `docs/INCIDENT-RESPONSE.md` Phase 1–2 for host and registry credentials.
4. **Scope**: which stores could have been read or changed? (inventory below). Whose data? How many people? What kinds?

**What holds personal data:** `var/ws/<id>/phiuto.sqlite3` (results, cached pages ≤ 2 days, sources), `var/ws/<id>/adaptive.sqlite3`, `control.sqlite3` (client e-mails, sessions as HMACs, audit log, keyed-hash suppression list), backups (outside the sweep), container logs (types and frames), the OpenAI project's abuse-monitoring logs (up to 30 days) and any stored response, Vercel edge logs (site visitors' IP and request line — **not** a run link if it is a fragment).

## 3. Risk assessment (write the answers down)

| Question | Notes |
|---|---|
| What data, how sensitive? | Business contact data (name, role, work e-mail/phone, evidence quote) is low-to-medium. **No special-category data is collected by design; personnummer are dropped at parse time.** If either turns up in the store, treat as higher risk and find out how. |
| How many people, who? | Count from the affected workspaces; distinguish clients' own staff (account data) from people found in results. |
| Can they be identified from what leaked? | Yes for named contacts; no for public-scout roles-only results. |
| Likely consequences (spam, phishing, harm to reputation, loss of confidentiality of a seller's customer list) | A seller's uploaded customer list and lost deals are commercially sensitive to the client. |
| Mitigations already in place | Encrypted at rest? (`[TO FILL]`), keyed-hash design, retention already deleted old data? |
| Notify IMY? | Yes unless unlikely to result in a risk. Record the reasoning either way. |
| Tell the individuals (Art. 34)? | Required if **high** risk to them. Consider that the people concerned are not our users and we may have no channel to them: a public notice on the privacy page may be the only route (Art. 34(3)(c)). |

## 4. Notifying IMY (Art. 33(3)) — what to write

Nature of the breach and, where possible, categories and approximate number of people and records · contact point `[TO FILL]` · likely consequences · measures taken or proposed. Also record affected clients notified, and the date/time of each notice.

## 5. Register (keep even when you do not notify — Art. 33(5))

`| id | awareness time | who found | what happened | data/people affected | risk assessment | IMY notified (time) | clients notified (time) | individuals told | measures | closed |` — one row per incident in `docs/security/internal/breach-register.md` (create on the first entry; internal, never published).

## 6. After

Fix the root cause with a failing test first (this repo's rule); re-run erasure and the retention sweep after any restore; update `docs/security/internal/AUDIT-*.md` and this runbook with what the incident showed.
