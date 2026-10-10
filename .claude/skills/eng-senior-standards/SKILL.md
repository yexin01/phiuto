---
name: eng-senior-standards
description: 'phiuto''s code-quality lens, applied WHILE writing and before calling anything done. Seven gates for this repo''s real failure modes: the green production build (there is no test suite), the Next 15 server/client boundary, silent responsive and a11y regressions, the route and metadata surface, copy and claims, edits to the guard machinery, and dead code. Fires on "am I missing anything", "is this the right approach", "before I call this done", and after any non-trivial edit under frontend/src or tools/guard. Not repo orientation (phiuto-site-patterns), not the pre-commit run (pipeline-commit-guard), not the finished-diff pass (phiuto-reviewer via /review).'
---

# The phiuto quality lens

Applied **while writing**, and again **before saying done**. Three moments, three owners:

- **Before** — where things live, how this repo does it: `phiuto-site-patterns`.
- **During and before done** — this skill.
- **At commit** — scope the diff, run CI's checks in CI's order, prepare a commit and ask: `pipeline-commit-guard`.

A read-only fresh-eyes audit of a *finished* diff belongs to the `phiuto-reviewer` agent (`/review`),
not to this lens. Same failure modes, different moment: it reads a diff, this writes the code.

The gates below are seven because seven is what this repo can actually fail at. Each one exists
for a reason stated in one line — read the reason, not just the checks, and you will catch the
cases this file does not list.

---

## 1. "Verified" means a green production build

There is no test suite. `tsc --noEmit`, `eslint` and `next build` are the *entire* proof surface,
and neither end of the pipe will save you: `.github/workflows/ci.yml` says in its own header that
it **reports, it does not gate** (private repo, Free plan, no required status checks), and Vercel
deploys on push regardless of the job's colour. An unverified "should work" reaches production.

```bash
cd frontend && npm run typecheck && npm run lint && npm run build
```

- `npm run dev` never prerenders. `next build` renders every page at build time, so a page that
  looks fine in dev can fail the build — that is the difference the ladder exists to catch.
- Run it before you claim done, not at commit time. Commit-time scoping is `pipeline-commit-guard`.
- Build failure on Vercel that passes locally → `pipeline-deploy-vercel`.

## 2. The server/client boundary is a decision, not a default

Every component is a Server Component unless it says `"use client"`. Ten files say it today: eight
interactive leaves, plus the two error boundaries Next requires to be client components. Putting
the directive one level too high pulls a whole subtree into the browser bundle and gives up static
prerendering — **silently**, because nothing in this repo measures bundle size.

- Push `"use client"` to the smallest thing that needs state, effects or an event handler. Never
  onto a `page.tsx` or `layout.tsx`.
- `window`, `matchMedia`, `IntersectionObserver` belong inside an effect in a client component.
  `RevealController.tsx` is the reference — including its `useLayoutEffect` server guard.
- Props crossing server → client must be serializable. Functions do not cross.

## 3. Responsive and accessibility regress silently — nothing here checks them

No tests, no browser check in CI, and the ESLint config carries only a handful of jsx-a11y rules —
so *you* are the check. README's **Responsive behaviour** and **Accessibility** sections are the
specification; read them before adding a grid or an interactive element.

- Use the existing `data-*` breakpoint hooks (`data-cols`, `data-stack-sm`, `data-scroll-x`, …)
  rather than adding a media query. Grids `repeat(auto-fit, minmax(min(Npx,100%),1fr))`, flex items
  `minWidth: "min(Npx,100%)"` — a bare floor overflows the moment the container is narrower.
- Anything new and interactive: reachable by keyboard, visible `:focus-visible` ring. Inline styles
  cannot express focus or hover, so those rules go in `globals.css` — that is why the class list
  there exists.
- Decorative SVG gets `aria-hidden="true"`; a meaningful one gets `role="img"` + `aria-label`
  (`SourceGraph.tsx`). A CSS-grid table needs its `table`/`row`/`columnheader`/`cell` roles spelled
  out or the headers associate with nothing.
- Any new motion settles to its end state under `prefers-reduced-motion: reduce`.

## 4. A route's surface is bigger than its page file

Routing here is a **table**, not a filesystem scan. `frontend/src/lib/site.ts` `routeTable` (built on
`routes`) feeds the nav, the footer, the 404 and `sitemap.ts`. And Next inherits `openGraph` from the root layout wholesale
rather than deriving it from a child's title — which is exactly why `pageMetadata()` exists. A page
that skips it ships the home page's card and `og:url` for itself.

- New or renamed route → `routes` and `routeTable`, then `navItems` / `footerColumns` if it belongs there, then
  `export const metadata = pageMetadata({ title, description, path })`.
- Removed route → a permanent redirect in `next.config.ts` next to the existing four. Old links
  and the index still point at it.
- The public route table (ADR-0020) is a product decision. A new route is a question for the user, not
  a diff.

## 5. On a marketing site the words are the product

A wrong claim here is a defect in the same way a wrong return value is elsewhere, and it ships to
every reader instantly.

- **No first-party performance number without a source.** phiuto is pre-launch with no customers;
  the header comment in `lib/content.ts` records why the cited figures were removed and the rule
  that replaced them. Illustrative figures must read as illustrative.
- The scout is the primary call to action; LinkedIn (`LINKEDIN_URL`) is a quiet text link (ADR-0020). No forms, no email capture, no waitlist.
- Copy lives in the component or in `lib/site.ts`. Changing what the site *claims* is a product
  decision — surface it, don't smooth it over while doing something else.

## 6. Editing the machinery is editing the thing that protects the repo

`tools/guard/**`, `.githooks/**`, `.github/workflows/**`, `frontend/package.json`,
`frontend/package-lock.json`. A one-character edit to `guard.sh` disables both the local hook and
CI while every check stays green — which is precisely why CI checksums the guard before trusting it.

- Touched `tools/guard/**` or `.githooks/**` → regenerate `tools/guard/SHA256SUMS` **before
  staging**, or CI's "The guard has not been tampered with" step goes red. Command and diagnosis:
  `pipeline-supply-chain-guard`.
- New or bumped workflow action → SHA-pinned, with the `# vX` comment Dependabot parses
  (`tools/guard/check-action-pins.sh`).
- `package.json` never moves without its lockfile. Whether a dependency may exist **at all** is not
  a judgement call inside a diff — it is `pipeline-dependency-freeze`. The standing answer is no.
- A new hostname in the built output fails `tools/guard/verify-build-output.sh`. If it is yours,
  re-baseline deliberately and read the diff; if it is not, stop.

## 7. Leave nothing dead

Fourteen component files and two `lib/` files. One orphan is a measurable fraction of the repo, and
ESLint flags unused *locals* — never an unused export, never an orphaned file.

- Removed a section? `grep -rn ComponentName frontend/src`, then delete the file if nothing imports
  it. Same for exports in `site.ts` / `content.ts`.
- No commented-out code as a "maybe later". Git has it.
- Replaced an approach → delete the old one in the same change. Never ship both.

---

## Three habits behind the gates

1. **Cover the failure space, then name what you left out.** Silent non-handling is junior;
   "not handling X because Y" in a comment is senior.
2. **Put the invariant where it can be enforced.** A convention in prose is not enforcement. Here
   that layer is the type system, `globals.css` tokens, or the guard — not a note in a PR.
3. **Prefer reversible and observable.** This site has no error monitoring; `error.tsx` and
   `global-error.tsx` are the whole net. Favour changes you can see in one build and undo in one
   revert.

## Accepted decisions — do not "fix" these

Each has a reason recorded in the repo. Reopen with the user; never quietly change.

- 320px is the supported floor, and the overflow below it is known (README, *Responsive behaviour*).
- The brand palette misses WCAG AA for normal-size text — inherited from the design, deliberate
  (README, *Accessibility*).
- No Content-Security-Policy: a real one needs per-request nonces for the inline reveal bootstrap,
  which makes every page dynamic (`next.config.ts` explains it in situ).
- Route table per ADR-0020, scout-first CTA, no forms.

## Output, and when not to fire

For a non-trivial change: one line per **applicable** gate — pass / N/A / fail, with `file:line` for
anything that moved. A fail gets fixed, not documented around.

Do not fire on a typo, a single-string copy tweak, an explain-how-X-works question, or mid-debug
exploration. If your report is seven lines of N/A, the skill should not have loaded.
