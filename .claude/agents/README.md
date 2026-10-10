# phiuto agents

Three agents, one lane each. phiuto is a static marketing site (small route table, ADR-0020) with no test suite, so a green production build is the only automated signal — and it has been wrong three times. Each agent owns a surface the others cannot see.

| Agent | Fires when |
|---|---|
| [phiuto-reviewer](phiuto-reviewer.md) | before a commit or deploy · "review my changes" / "is this ready" / `/review` · always when a diff touches a HARD STOP path — the globs live only in `.claude/hard-stop-paths.json`, via [`_shared/hard-stop-paths.md`](_shared/hard-stop-paths.md) |
| [render-auditor](render-auditor.md) | "does the site actually work" / "check the rendered page" · before a deploy · always when a diff touches `layout.tsx`, `globals.css`, `Nav.tsx` or anything sticky / animated / overflowing |
| [copy-auditor](copy-auditor.md) | "audit the copy" / "check the positioning" · after any edit to `src/lib/site.ts`, `content.ts` or a page's copy · after every pivot |

All three are read-only — they report and stop.

- **phiuto-reviewer** reads the diff and runs `npm run typecheck && npm run lint && npm run build` for real (`tools: Read, Grep, Glob, Bash`).
- **render-auditor** measures what the build *produced*: it serves the production build on port 3000 and drives Playwright, because two of those three — a sticky masthead with zero travel, and an unterminated `/*` that swallowed four CSS rules — were invisible to every static gate and to a human reading the page; the third (28 dead interactive states, 2026-09-09) needed [`tools/guard/check-dead-css.mjs`](../../tools/guard/check-dead-css.mjs), written afterwards. It needs the browser MCP tools named in its `tools:` line; a bare `Read, Grep, Glob, Bash` list silently strips it of the only thing it does.
- **copy-auditor** greps the prerendered HTML for what the words say, against the authority in `identity/01` and `02`.

Boundaries are stated in each file's "You do not" section and must stay near-disjoint — one deliberate overlap, the product rules, is named below: types/build/supply-chain/SEO → reviewer, rendered box and keyboard → render-auditor, words → copy-auditor.

## Who owns which surface

Consolidated from the three `description` lines — the agent files remain authoritative; if this table and an agent disagree, the agent is right and this table is stale.

| Surface | Owner | Not the owner |
|---|---|---|
| The diff itself; types, lint, build | phiuto-reviewer | — |
| HARD STOP paths, `SHA256SUMS`, the dependency freeze | phiuto-reviewer | — |
| Route table / scout-first CTA / no forms | phiuto-reviewer (Gate 3) **and** copy-auditor (Check 6) | render-auditor |
| sitemap · robots · metadata · `opengraph-image` | phiuto-reviewer | — |
| Secrets, `NEXT_PUBLIC_*`, shipped-bundle hosts | phiuto-reviewer | — |
| Roles, landmarks, `minmax()` **as written in the diff** | phiuto-reviewer | render-auditor |
| The same things **as rendered** — sticky travel, measured overflow, reduced motion, real Tab order | render-auditor | phiuto-reviewer |
| Compiled `.next/static/css/*.css` — did the rule ship | render-auditor | — |
| The words in `.next/server/app/*.html`; vocabulary, one-noun-per-object, cited numbers, authority drift | copy-auditor | render-auditor |

The recurring split to keep straight: **accessibility is read out of the diff by phiuto-reviewer and driven with a keyboard by render-auditor**; a *string* is copy-auditor's, the *box it sits in* is render-auditor's.

The product rules are the one row where two agents genuinely overlap today — phiuto-reviewer greps the diff for a new route or a `<form>`, copy-auditor greps the prerendered HTML and the `href` set for the same thing. Both call it 🛑 and both address it to the human. That is duplication, not a contradiction, and a duplicate finding from a `/review` run is the expected result rather than a bug; it is also the only pair worth watching for drift, since the two greps could diverge silently.

## How `/review` selects among them

[`../commands/review.md`](../commands/review.md) is the only command that dispatches them, and it is conditional:

- `phiuto-reviewer` **always**;
- `copy-auditor` when the diff touches `src/lib/site.ts`, `lib/content.ts`, either `page.tsx`, or a copy-heavy component — or after a stated pivot;
- `render-auditor` when the diff touches `app/layout.tsx`, `app/globals.css`, `components/Nav.tsx`, or adds sticky / animation / overflow / dialog behaviour anywhere.

It prints the selection before dispatching so a wrong one can be corrected, runs `phiuto-reviewer` first (it owns the build; one `.next/` and one port 3000 forbid concurrent builds), then the selected auditors in parallel, and merges verdicts **worst-of** with each agent's own verdict left visible. Until `review.md` gained that selection table, `/review` dispatched `phiuto-reviewer` and nothing else: `copy-auditor` and `render-auditor` were referenced only in this README — no command reached them and neither appeared in `CLAUDE.md`. Two of three review agents were unreachable, and nothing in the repo noticed.

## `_shared/`

Conventions the agents reference instead of restating:

- [severity-format.md](_shared/severity-format.md) — the three severity tiers, the finding shape, the report template, the verdict line. This is the output contract; anything that reads a report parses this.
- [verify-before-report.md](_shared/verify-before-report.md) — the evidence pass before emitting: name the observation behind each finding, and where an unconfirmed one goes (demote a 🛑, keep a ⚠️, drop a 💡). `severity-format.md` forbids *claiming* a check you did not run; this forbids *filing* a finding you did not confirm.
- [build-and-serve.md](_shared/build-and-serve.md) — the one canonical build / staleness / serve / teardown procedure, including `npm ci --ignore-scripts` and why never `npm install`. **Adoption pending:** all three agents still carry their own copy, and the staleness check exists in only one of them, so today an agent can measure a previous build. Consolidating them is a separate reviewed edit.
- [hard-stop-paths.md](_shared/hard-stop-paths.md) — a pointer to `.claude/hard-stop-paths.json` (the only enforced copy) plus what its categories protect.

## Dispatch

Claude Code discovers `.claude/agents/*.md` at session start; the agent runs when its `description` matches, via `Agent({ subagent_type: "phiuto-reviewer" })`, or from `/review`. A new agent becomes available in the next session, not this one.

## Adding another

Only if it owns a lane `phiuto-reviewer` genuinely cannot — a second overlapping reviewer costs tokens and produces duplicate findings. Frontmatter: `name`, a `description` that says when it fires and that it is phiuto-specific, `tools`, `model: inherit`. Conform to `_shared/severity-format.md` and `_shared/verify-before-report.md`, reference the shared files rather than copying them, add a row to both tables above — and **give it an entry point in `../commands/review.md` in the same change**, or it joins the two agents that spent their first weeks unreachable.
