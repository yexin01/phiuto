# The patch lane: how a security fix gets through the dependency freeze

> **DRAFT 2026-10-06.** Decision D5 of the security plan ("a patch lane with a written exception path"). Written from the repo's own tooling; the hard-stop files it needs are staged in `staged-hardstop/` and not applied until you run `apply.sh`. Owner: founder.

The npm tree is held still on purpose: no new dependency (frozen since 2026-09-09), and a 14-day release-age cooldown on every version (`tools/guard/lock-cooldown.mjs`). That protects against a poisoned release. It also delays a real fix by up to two weeks. This page is the rule for when the delay is not acceptable, and the check that tells you when a hold has gone on too long.

## Two lanes

| | Ordinary patch | Critical advisory |
|---|---|---|
| Trigger | a newer patch of `next`, `react` or `react-dom` in the pinned minor | an advisory with remote code execution, authentication bypass or data exposure **in a component this repo ships or runs** (Next, React, Chromium, a Python package that parses pages), or one exploited in the wild |
| Wait | the 14-day cooldown, then bump within 14 more days (28 in all) | none beyond 72 hours: decide, review, ship |
| Cooldown | passes by waiting | add the exact `name@version` to `tools/guard/cooldown-ack.txt` and regenerate `SHA256SUMS` in the same commit (the existing exception; it says why in `git log -p`; the file is hashed once the staged bundle is applied) |
| Review | the usual guard run (`guard.sh tracked`, signatures, the lock delta read in full) | the same, plus: read the upstream diff or release notes between the old and new version; if a second person exists, they read it too; write the decision and the date in `EVIDENCE.md` |
| Who | founder | founder, in writing, before the flag is raised |

Both lanes end the same way: a hard-stop edit (`frontend/package*.json`, the lock), so the approval flow in `.claude/APPROVAL-FLOW.md` applies, and a merge to `main` deploys the site.

## What tells you

1. **Dependabot security PRs** for `frontend/` and `backend/` (the `npm` and `uv` entries in `dependabot.yml`, version updates off: `open-pull-requests-limit: 0`). A fix PR for something already pinned. UNVERIFIED: whether the `uv` updater honours the `exclude-newer` freeze.
2. **`audit.yml`, Mondays**: `npm audit` (production tree, high), the Python advisories from OSV, and `patchage.mjs`. A red run emails you.
3. **`patchage.mjs`** prints one line per runtime dependency: `ok`, `wait` (a newer patch inside the cooldown: waiting is the policy), `WARNING` (a newer patch past the cooldown: a bump candidate) or `STALE` (the first newer patch has been out 28 days or more). `STALE` turns the weekly job red.

## The written exception: `patch-ack.txt` (in `tools/guard/` once the bundle is applied)

If you decide to stay on an old pin, write it down instead of letting the job stay red or silencing it:

```
react@19.1.1 2026-12-31 static export, no RSC server code shipped, reviewed 2026-10-06
```

- It names one exact pin; it stops matching the day the pin changes.
- It is valid through the date, then `STALE` returns: an accepted risk is revisited, never forgotten. Ninety days is a sensible ceiling.
- The file is in `SHA256SUMS`, so adding a line is a reviewed commit and shows in `git log -p tools/guard/patch-ack.txt`.
- There is no line today. The two for `react` and `react-dom` 19.1.1 were deleted with the update of 2026-12-26.

## State on 2026-10-06 (measured against the registry, the changelog and three scratch builds)

> **Done since:** `next` 15.5.31 on 2026-12-25, `react` and `react-dom` 19.1.10 on 2026-12-26 ([`EVIDENCE.md`](EVIDENCE.md)). What follows is the state of 2026-10-06.

| Pin | Newer stable patches in the same minor | Reading |
|---|---|---|
| `next` 15.5.25 | 15.5.26 (22 Sep, 14 days old), 15.5.27 (30 Sep, 6 days old) | `WARNING`: 15.5.26 is past the cooldown; 15.5.27 leaves it on **2026-10-14** (published 16:19 UTC, so do it on the 15th). Bump straight to 15.5.27 then. |
| `sharp` 0.35.4 and `source-map-js` 1.2.1 (transitive) | `sharp` 0.35.5 (27 Sep, 9 days old), `source-map-js` 1.2.2 (30 Sep, 6 days old) | **CI's blocking production `npm audit` is red today** because of them, both rated high: `sharp` below 0.35.5 (GHSA-wq5f-xc86-pv6w, a use-after-free in the librsvg bundled with it) and `source-map-js` below 1.2.2 (GHSA-68fv-2mgg-jv7q, an event-loop denial of service through source-map offsets). Neither is reachable by a visitor on the evidence: `sharp` arrives only as an optional dependency of `next`'s image optimizer and the site uses no `next/image` and no `images` setting; `source-map-js` is a build-time dependency of `postcss`. By the table above both are the ordinary lane (nothing here is RCE, authentication bypass or data exposure in something the site runs), so they wait out the cooldown (clear on **2026-10-14**) and ride the same bump. The `next` bump alone does not clear them (checked). |
| `react` 19.1.1 and `react-dom` 19.1.1 | 19.1.2 to 19.1.9, the first of them out 307 days | `STALE`. **Read the changelog (React's `CHANGELOG.md`, 2026-10-06):** every entry for 19.1.2 to 19.1.8 sits under "React Server Components" (Server Actions hardening, Promise-cycle and DoS mitigations, loop protection): changes to the `react-server-dom-*` code, shipped under bumped `react` and `react-dom` version numbers. 19.1.9 (21 Jul 2026) is not in the changelog on `main`. This site is fully prerendered with no API route and no server action, but it is **not** a static export (`next.config.ts` has no `output: "export"`, so Next's server layer still answers on Vercel); what protects it is that `next` ships its own compiled, patched RSC code, which the npm `react` and `react-dom` pins do not govern. Registry: none of 19.1.1, 19.1.2 or 19.1.9 is marked deprecated. So the exposure is, on the evidence, nil, and the bump is hygiene. |

**Decision taken (you delegated it on 2026-10-06; reverse it by deleting two lines):** do not bump `react` alone. Bump all three together on 2026-10-15, one lock delta to read, one deploy, one browser look, and until then keep the weekly job honest with two time-boxed acknowledgements in the staged `patch-ack.txt` (`react@19.1.1` and `react-dom@19.1.1`, expiring 2026-10-21, with the reason above). If you would rather not wait, the commands below work today with only `react@19.1.9 react-dom@19.1.9` on the first line (and `GUARD_ALLOW_NEW="react react-dom"`): their lock delta is two lines, both versions are past the cooldown, and `lock-cooldown.mjs` says ok for them.

## The bump, as validated (three scratch copies of the repo, 2026-10-06)

Each of `react@19.1.9 react-dom@19.1.9`, `next@15.5.27`, and all three together: `npm install --package-lock-only --ignore-scripts --save-exact` (lock delta 2, 10 and 12 entries, nothing else), then `npm ci --ignore-scripts`, `typecheck`, `lint` and `build` (14 static pages) all pass, and the guard's `lock-signatures.mjs` passes. A fourth copy adds `npm audit fix --package-lock-only --ignore-scripts --omit=dev` to the three: 40 lock entries change in all (`next` and `@next/*`, `react`, `react-dom`, `sharp` with its `@img/sharp-*` and `@img/sharp-libvips-*` platform packages, `source-map-js`), the production audit says `found 0 vulnerabilities`, and the same install, typecheck, lint and build pass. `lock-cooldown.mjs` passes for `react` alone and **blocks `next` until 2026-10-14**, exactly as designed. `lockscan.js` prints its three commit-time acknowledgements (`LOCK_DELTA`, `DEP_RANGE_CHANGED` per package), which are yours to give.

From the repo root, on or after 2026-10-15:

```bash
cd frontend && npm install --package-lock-only --ignore-scripts --save-exact next@15.5.27 react@19.1.9 react-dom@19.1.9
npm audit fix --package-lock-only --ignore-scripts --omit=dev     # sharp 0.35.5 and source-map-js 1.2.2: clears the two high advisories
cd ..
git show HEAD:frontend/package-lock.json > /tmp/old-lock.json
node tools/guard/lock-cooldown.mjs /tmp/old-lock.json frontend/package-lock.json 14 tools/guard/cooldown-ack.txt   # must say ok: do not ack your way through
node tools/guard/lock-signatures.mjs frontend/package-lock.json
(cd frontend && npm ci --ignore-scripts && npm run typecheck && npm run lint && npm run build)                      # then a look in a browser
# delete the two react lines from tools/guard/patch-ack.txt and regenerate SHA256SUMS in the same commit, then:
GUARD_ALLOW_LOCK=1 GUARD_ALLOW_NEW="next react react-dom" git commit ...
```

Reading the printed lock delta line by line is the control (`pipeline-dependency-freeze`). A merge to `main` deploys the site.

## What the lane does not cover

- **Chromium** (the backend renders pages strangers choose): it comes from a digest-pinned image and a frozen `playwright` pin, so it never patches itself. The checks are manual and monthly: Playwright's Chromium revision against stable, and the base-image digests, per `backend/DEPLOY.md` "Residual risk" and `HANDOFF-deploy.md` §1. Nothing here automates that, and nothing in this repo can see a Chromium advisory.
- **A new dependency**: still frozen. A Dependabot PR that adds a package is closed, whatever it claims to fix.
- **Whether a fix is needed at all**: `patchage.mjs` measures age, not exposure. Reading the advisory is still your job.
