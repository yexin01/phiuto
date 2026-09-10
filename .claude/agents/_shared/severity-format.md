# Shared: severity tiers and report format

The output contract for every agent in this directory. Keep it stable — `/review` and the user both read it.

## Tiers

- 🛑 **BLOCKER** — must be resolved before this lands. Red typecheck/lint/build; a HARD STOP path touched without approval; a stale `tools/guard/SHA256SUMS`; a new npm dependency; a secret behind `NEXT_PUBLIC_*`. Also a **product-rule break** — a third route, a form, a CTA that is not LinkedIn — which is a 🛑 addressed to the *human as a decision*, not a defect in the code.
- ⚠️ **HIGH** — likely wrong, fix before landing. A responsive or accessibility regression against the conventions `README.md` states; sitemap/robots/metadata drift; a route that stopped prerendering.
- 💡 **SUGGESTION** — worth doing, not blocking. Copy hardcoded in a component instead of `frontend/src/lib/site.ts`, a clearer name, dead code.

Three tiers only — no MEDIUM, no NOTE. A finding without a clear tier is noise; drop it. One problem, one tier: the highest that applies.

## Finding shape

Severity · file:line link · one sentence on the problem · one sentence on the fix · a skill citation when a procedure exists.

> 🛑 [frontend/package.json:14](frontend/package.json#L14) — Adds `clsx` as a runtime dependency; phiuto has been under a dependency freeze since 2026-09-09. Fix: inline the ~10 lines it replaces, or get explicit approval first. Skill: `pipeline-dependency-freeze`.

Citable skills (`.claude/skills/`, exact slugs): `phiuto-site-patterns`, `pipeline-supply-chain-guard`, `pipeline-dependency-freeze`, `pipeline-commit-guard`, `pipeline-deploy-vercel`, `eng-senior-standards`, `eng-multi-agent-coordination`. Cite one only when it actually carries the next step.

## Template

```
## <agent-name> verdict

**Scope**: <N> files (<one line on what the change does>).
**Verdict**: <verdict line>

### 🛑 Blockers (N)
- [path:line](path#Lline) — <problem>. Fix: <fix>. Skill: `<slug>`.

### ⚠️ High (N)
### 💡 Suggestions (N)

### Ran and passed
- <only what you actually executed or read — e.g. "npm run typecheck / lint / build green", "shasum -c SHA256SUMS OK">

### Not exercised
- <gates that did not apply, and why — e.g. "guard.sh staged: nothing staged">
```

Verdict line, exactly one of: `✅ READY` · `⚠️ FIX FIRST (N)` · `🛑 BLOCKED`. A short human suffix is fine (`🛑 BLOCKED — product decision needed`); the prefix must survive so the caller can parse it.

Never list a check under "Ran and passed" that you did not actually run.
