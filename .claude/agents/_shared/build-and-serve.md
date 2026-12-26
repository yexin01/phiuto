# Shared: build, serve, tear down

**Status — canonical copy, adoption pending.** `phiuto-reviewer` (Gate 2), `copy-auditor` (Setup)
and `render-auditor` (Step 1) each still carry their own version of this procedure. This file is
the one to change; folding the three agent files onto it is a separate, reviewed edit. Where an
agent file and this file disagree today, this file is right — but the agents are what actually runs.

## Why it is one file

Three copies drifted, and the drift is not cosmetic. Only `copy-auditor` checks whether the build
is older than `src/`; the other two never look. So `phiuto-reviewer` and `render-auditor` can
measure a *previous* build and report on code that was never compiled — the same failure mode as
the unterminated `/*`, one level up. There is no test suite, so the build output IS the evidence, and
the evidence has to be provably current.

## 0 — absolute path, always `frontend/`

```bash
cd "$(git rev-parse --show-toplevel)/frontend"    # your cwd resets between Bash calls
```

## 1 — install only if `node_modules` is missing

```bash
[ -d node_modules ] || npm ci --ignore-scripts --no-audit --no-fund
```

`npm ci`, never `npm install`. Two standing reasons:

- `npm install` re-resolves the `^` ranges in the manifest and rewrites the lockfile. Both are
  protected — check [`hard-stop-paths.md`](hard-stop-paths.md), which points at the only enforced
  copy — and the dependency freeze has held since 2026-09-09. A read-only review agent must not
  move either file.
- `--ignore-scripts` is the deploy's own install policy (`installCommand` in
  `frontend/vercel.json`) and CI's. An agent that installs *with* lifecycle scripts is executing
  code the rest of the pipeline deliberately refuses to execute; a `preinstall` hook is exactly the
  2026-09-09 incident's vector. Skill: `pipeline-dependency-freeze`.

Never reach for `npx` to get a tool you do not already have — it silently downloads, which is the
hole the freeze exists to close. `hooks/safety-guard.sh` flags `npx <pkg>` unless the binary is
already in `frontend/node_modules/.bin` (or is `next` / `tsc` / `eslint` / `typescript`), and flags
`-y` / `--package` outright. Use `npm run <script>`.

## 2 — build, then prove it is current

```bash
npm run build                                                   # next build, ~30s
find src -newer .next/server/app/index.html -type f | head -5   # non-empty ⇒ stale, rebuild
```

Run the `find` **whenever you are about to read `.next/`** — including the case where you skipped
the build because `.next/` already existed. Non-empty output means every number you are about to
read describes different source than the diff under review. Rebuild; do not reason about it.

What a build leaves behind, and which check reads which:

- `.next/server/app/index.html`, `product.html` — prerendered HTML: the words, the `href`s.
- `.next/static/css/*.css` — compiled CSS: the rule that *shipped*, as opposed to the rule that
  exists in `globals.css`.

Red build → 🛑, quote the first real error with `file:line`, stop. Nothing downstream can run:
every later check reads `.next/`, which is now either absent or the previous build. Do not fall
back to `npm run dev` for a page — dev serves unminified CSS in a different order and hides
exactly the compile-time losses step 2 exists to catch.

## 3 — serve, and poll rather than sleep

Only when a check needs a live page. Grepping `.next/` needs no server at all.

```bash
npm run start > /tmp/phiuto-next-start.log 2>&1 &      # next start, port 3000 (package.json)
for i in $(seq 1 20); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 http://localhost:3000/ || true)
  [ "$code" = "200" ] && { echo "up on try $i"; break; }
  sleep 0.5
done
```

Background it — a foreground `next start` never returns and the run hangs. Poll instead of a fixed
`sleep 4`: measured on this machine the server answered on try 2 (~1s), so a fixed sleep is either
wasted time or a false "the site is down" on a cold one. If the loop ends without a `200`, read
`/tmp/phiuto-next-start.log` before concluding anything.

## 4 — port 3000 already in use

```bash
PID=$(lsof -ti tcp:3000 | head -1)
[ -z "$PID" ] && echo free
[ -n "$PID" ] && ps -o command= -p "$PID"    # → "next-server (v15.5.31)" | "next dev" | other
```

**Never kill a listener you did not start.** Identify it first:

- `next dev` — the user is working. Stop and say so. Dev output is not auditable (see step 2).
- `next-server` you did not start — a previous run leaked it. Say that, then killing is safe.
- anything else — not yours. Stop.

There is no fallback port. `npm run start` is `next start` with no `-p`, and passing one would make
every hardcoded `localhost:3000` in the agent files wrong.

## 5 — teardown, on every exit path

The step most often skipped, and the one that breaks the *next* run.

```bash
kill $(lsof -ti tcp:3000) 2>/dev/null; rm -f /tmp/phiuto-next-start.log
```

Run it on the early exits too — red build, a 🛑 found in step 2, a check that threw. If you drove a
browser, also `browser_close` and delete any `.playwright-mcp/` directory the MCP server dropped in
the repo. These agents leave no process and no file behind.

## What this does not cover

It does not prove your build matches the one Vercel will produce. `siteUrl` in
`frontend/src/lib/site.ts` falls back to `http://localhost:3000` when both `NEXT_PUBLIC_SITE_URL`
and `VERCEL_PROJECT_PRODUCTION_URL` are unset, and `sitemap.ts` / `robots.ts` bake that value into
prerendered output — so a *local* build's `sitemap.xml` listing localhost is correct and a Vercel
build's would be a live bug, and typecheck, lint and build are green either way. Only an assertion
against the deployed artefact settles it, and this repo makes none.

Concurrency is also out of scope: one `.next/` and one port 3000 mean two agents cannot build at
the same time. Ordering the run is `/review`'s job, not this file's.
