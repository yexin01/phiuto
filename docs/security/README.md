# docs/security — what is true, what is not, and what to do next

Written 2026-09-29 after an 11-dimension adversarial audit (119 findings, independently verified; register in `internal/`). Everything here is a **draft for the founder**; nothing is certified or legal advice.

**Product as decided 2026-09-29:** clients never sign in; they type their website into the public scout and get companies, signals and roles. Phiuto holds the OpenAI key and pays for every scout. Account mode exists in the code but is not deployed.

| For | File | Status |
|---|---|---|
| **A buyer's security questionnaire** | `SECURITY-OVERVIEW.md` (claims) + `EVIDENCE.md` (where to check each) | Draft; numbers pinned by `backend/tests/test_security_claims.py`; §8 lists what is *not* true yet |
| A buyer's DPA review | `SUBPROCESSORS.md`, `DPIA.DRAFT.md`, `ROPA.DRAFT.md`, `../legal/*.DRAFT.md` | Drafts, unreviewed by any professional |
| Availability questions | `SLO.DRAFT.md` | Internal objectives; **no contractual SLA** |
| A breach | `BREACH-RUNBOOK.md` (personal data), `../INCIDENT-RESPONSE.md` (repo/site supply chain) | Draft |
| Spend or traffic out of control; before the first live run | `OPERATIONS-RUNBOOK.md` (four levers, drill, go/no-go list) | Draft |
| The domain's mail, certificate and signing records; where `security.txt` can point | `DNS-RECORDS.md` (measured state, ready-to-paste records) | Draft; only you can publish them (Cloudflare) |
| A security fix that must not wait for the 14-day cooldown; a pinned dependency that has fallen behind | `PATCH-LANE.md` (two lanes, the written exception, today's state) | Draft; needs the staged bundle applied |
| What to improve next | `internal/SECURITY-IMPROVEMENT-PLAN.md` (internal: lists unfixed weaknesses) and `internal/SECURITY-IMPROVEMENT-WORKPACKAGES.md` | Draft |
| Reporting a vulnerability | `security.txt.DRAFT` | Needs a real mailbox |
| **The founder** | `FOUNDER-ACTIONS.md`, `PROPOSALS-hard-stop.md` | Decisions and approvals waiting |
| Engineers of the v1.0 session | `HANDOFF-v1-public-mode.md`, `HANDOFF-deploy.md` | Advisory, ids into the register |
| Hosting on Vercel | `VERCEL-ARCHITECTURE.md` | Draft for decision; seven spikes before launch |
| Approved, waiting for a person | `staged-hardstop/` (run `apply.sh`) | Tested; changes `tools/guard` and `.github` |
| Internal only | `internal/AUDIT-2026-09-28.md` | **Lists unfixed vulnerabilities — never publish or mirror** |

**Rule for anything sent to a buyer:** send `SECURITY-OVERVIEW.md` whole, including §8. Do not lift §2–§7 out of it, and never send `internal/`.

**Landed by the audit session (all with tests, seen red first):** `dom.py` linear card splitter and bounded grid scans; Chromium launched with an allowlisted environment and with every WebSocket refused; `is_public_address` refuses IPv6 outside global unicast; `.gitignore` env-file and tool-cache rules; claims test pinning this folder's numbers to the code.
