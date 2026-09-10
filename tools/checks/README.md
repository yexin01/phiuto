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
  contents decide a CI gate's verdict. Appending a hostname to the unhashed
  `build-output-hosts.txt` defeats the shipped-bundle check with a green CI.

**Why not `tools/guard/`.** That is a HARD STOP path and it is about one thing: the supply chain.
Filing a prose-link checker there would make every edit to it need an approval flow it does not
deserve. These are freely editable and unhashed; `check-guard-manifest.mjs` only *reads* the
manifest, so a finding is proposed, never fixed in place.

```bash
node tools/checks/check-doc-links.mjs      # --quiet drops the per-file OK lines
node tools/checks/check-guard-manifest.mjs
```

Repo root, both — from anywhere else each one fails loudly rather than passing on an empty scan.
Each finding prints as `file:line  ->  target  (kind)`; exit 1 on any, 0 clean.
`check-guard-manifest.mjs` is **expected to exit 1 today** — it names the unhashed files, and that
non-zero is the evidence it works. Neither runs in CI: adding them is one
`run:` step in `.github/workflows/ci.yml`'s verify job, which is itself a HARD STOP edit, and the
manifest checker must go green first or every run would be red on a known finding.
