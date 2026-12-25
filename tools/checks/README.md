# tools/checks/

Correctness checks about this repo's own prose and wiring. Node builtins only — the freeze of
2026-09-09 covers tooling too. Each exists for a bug that already shipped here.

- **`check-doc-links.mjs`** — `identify/` was renamed to `identity/` and 19 references across
  `.claude/**` and `docs/` kept the old spelling. A repo-wide grep missed them: the search tools
  honour `.gitignore`, and `.claude/` was gitignored in full at the time (ADR-0005; the runtime
  directories still are). So this walks `.claude/` by name, and
  reads bare backticked paths in prose as well as markdown links — the form all 19 were written in.
- **`check-guard-manifest.mjs`** — `tools/guard/SHA256SUMS` hashed every guard *script* but only
  some of the *policy data* those scripts read, and the files it missed include the two whose
  contents decide a CI gate's verdict. Before 2026-10-07, appending a hostname to the then-unhashed
  `build-output-hosts.txt` defeats the shipped-bundle check with a green CI.
- **`check-engine-door.mjs`** — `engineClient.ts` was the scout's one door to the lead engine; Ask Phiuto
  needs a POST and a stream, so the door is now two files. This fails when `fetch(`, `EventSource`,
  `XMLHttpRequest`, `WebSocket` or `sendBeacon` appears under `frontend/src/app/scout/` anywhere but
  `engineClient.ts` and `agent/chatClient.ts`, when any other module imports the door's primitives
  (`call`, `writeInit`, `failure`, `isRecord`), or when a string with a scheme (`://`) or a quoted
  `mailto:`, `tel:`, `sms:`, `javascript:`, `data:` or `vbscript:` appears under `agent/`
  (`verify-build-output.sh` reads hosts out of the bundle). It is a lexical check; its header lists what
  it does not see.
- **`check-agent-registry.mjs`** — keeps the agent from starting a scout (`requestSubmit` anywhere, or a
  `useAgentAction` handler that reaches `startRun`, `scoutAgain`, `deleteRun` or a form submit) and keeps the starter
  strings in `agent/copy.ts` equal to `backend/tests/fixtures/knowledge/starters.json`, page by page. It
  prints which anchor, action and digest comparisons it does not make yet; FE2 adds them.
- **`check-scout-feedback.mjs`** — loads the scout's pure modules: what the owner's mark and "scout again"
  requests send (and that nothing is sent without the delete token), and the words for companies set aside,
  stopped scouts and open-data attribution.
- **`agent/*.test.ts`** — the pure modules of Ask Phiuto and both scripts above, run with
  `node --test "tools/checks/agent/*.test.ts"` (quote the glob: Node 25 reads a bare directory as a
  module and fails). `agent/tsconfig.json` typechecks them (and the agent sources) from the repo root:
  `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json`.

- **`check-design-rules.mjs`**: the design law as a failing check on `frontend/src` (plan §7.6): no uppercase text
  outside the rubber stamp, no `backdrop-filter`, no gradient, no arrow glyph appended to a label. The workspace
  preview carried 15 uppercase labels and four blurred overlays before it existed.
- **`check-colour-vision.mjs`**: simulates deuteranopia and protanopia (Machado 2009) on the three mark colours read
  from `globals.css` and fails if "checked" and "cut" are under CIE76 distance 60 apart. A rough guide; the marks are
  also shape-coded.

**Why not `tools/guard/`.** That is a HARD STOP path and it is about one thing: the supply chain.
Filing a prose-link checker there would make every edit to it need an approval flow it does not
deserve. These are freely editable and unhashed; `check-guard-manifest.mjs` only *reads* the
manifest, so a finding is proposed, never fixed in place.

```bash
node tools/checks/check-doc-links.mjs      # --quiet drops the per-file OK lines
node tools/checks/check-guard-manifest.mjs
node tools/checks/check-design-rules.mjs
node tools/checks/check-colour-vision.mjs
node tools/checks/check-engine-door.mjs
node tools/checks/check-agent-registry.mjs
node tools/checks/check-scout-feedback.mjs
node --test "tools/checks/agent/*.test.ts"
```

Repo root, every one — from anywhere else each one fails loudly rather than passing on an empty scan (the two agent checks exit 2 for that and take `--root <repo>`, which their tests use).
Each finding prints as `file:line  ->  target  (kind)` (the two agent checks print `file:line  ->  reason`); exit 1 on any, 0 clean.
`check-guard-manifest.mjs` exits 0 since the staged bundle was applied (2026-10-07: all guard files are hashed).
`check-doc-links.mjs` exits 1 today: most of its findings are paths that the not-yet-built superagent plans and
security work-packages name on purpose (`docs/superpowers/plans/2026-10-06-*`, `docs/security/internal/*`); read them
as a to-build list, not as rot. None of these runs in CI: adding one is a `run:` step in
.github/workflows/ci.yml's verify job, which is itself a HARD STOP edit, and `check-doc-links.mjs` must go green first or
every run would be red on a known finding.
