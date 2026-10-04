# Staged hard-stop changes (approved 2026-09-29, not yet applied)

Contents: the tested replacement files for `tools/guard/*` and `.github/*` plus two new guard files. Applying them touches HARD STOP paths, which Claude Code may not write without an approval flag it is not allowed to create for itself. **A person runs one command:**

```bash
bash docs/security/staged-hardstop/apply.sh
```

It refuses to run if any target changed since staging (`BASE.sha256`), copies the files, regenerates `tools/guard/SHA256SUMS`, then runs what CI runs (manifest check, advisory self-test, action-pin check, `guard.sh tracked`). It never stages, commits or deletes. Delete this folder afterwards.

What changed, and how it was tested, is in `docs/security/PROPOSALS-hard-stop.md` #1–#3 and the final report of 2026-09-29: 35 guard edge cases with the old and new guard side by side, the advisory checker's 17-check self-test plus a real OSV run over `backend/uv.lock` (two acknowledged dev-only `pytest` advisories), and the backend CI job executed in Linux Docker (1303 passed).
