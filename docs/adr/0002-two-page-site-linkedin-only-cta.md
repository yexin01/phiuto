# ADR-0002 — Two pages, one CTA — LinkedIn — and no forms

**Status:** Accepted, amended 2026-09-30 (see *Amendment*)
**Date:** 2026-09-10 (documents a decision taken 2026-09-09)

## Context

The site did not start this way. `ab5f7b7` (2026-09-07) is titled *"Initial commit: Next.js 15
frontend, 9 static routes"*: `/`, `/product`, `/company`, `/investors`, `/identity`, `/waitlist`,
plus the error pages and file-convention routes. `/waitlist` carried a design-partner application
form whose submit handler called `e.preventDefault()` and then `setSent(true)` unconditionally —
it showed the applicant *"Thank you. We read every application… we'll reply within a few days"*
and sent the application nowhere. Every application submitted while that was live is gone.

That was diagnosed and fixed properly. The approved design is still in the tree at
[`../superpowers/specs/2026-09-07-waitlist-capture-design.md`](../superpowers/specs/2026-09-07-waitlist-capture-design.md),
and `310ffa6` (2026-09-07) implemented it: a 193-line route handler at `app/api/waitlist/route.ts`
that emailed the founder first and unconditionally via Resend, then attempted a Supabase insert in
its own `try`/`catch`; a rewritten `components/WaitlistForm.tsx` with a honeypot field, per-field
length limits and a `mailto:` fallback; five new variables documented in `.env.example`, three of
them credentials.

Two days later, `fdc873e` (2026-09-09) deleted all of it — the route handler, the form, and the
`/company`, `/investors`, `/identity` and `/waitlist` pages. The pivot to sales scouting
(`identity/01` and `identity/02`, v2.x, 2026-09-08) had made those pages' copy **false rather than
merely stale**: they asserted the pre-pivot procurement product. Five pages of positioning that
must all stay coherent is a maintenance promise; three positioning pivots in ~30 commits is the
observed rate. The site's job is to be true.

## Decision

1. **Two public pages.** `/` is the pitch, `/product` is the detail for whoever wants it. Plus the
   Next file-convention routes (`opengraph-image`, `robots`, `sitemap`) and three error pages
   (`not-found`, `error`, `global-error`). New material goes **into** one of the two pages, not
   into a third.
2. **The four retired routes are permanent redirects to `/`**, declared once in
   [`../../frontend/next.config.ts`](../../frontend/next.config.ts) (`removedRoutes`). They were
   public and indexable; a 404 throws away an inbound link. Permanent, because the pages are not
   coming back. Their content is in git history if it is ever wanted.
3. **LinkedIn is the only call to action.** `LINKEDIN_URL` in
   [`../../frontend/src/lib/site.ts`](../../frontend/src/lib/site.ts) — the founder's profile —
   appears in the nav, the mobile menu, both red poster fields, the footer and the 404. One
   constant, one destination.
4. **No forms and no API routes.** `frontend/src/app` contains no route handler; every route
   prerenders. The site collects nothing from anyone.

## Alternatives considered

**Keep the waitlist form (the strongest alternative — it existed, and it worked).** Rejected on
what it costs to keep a promise. A form that must not lie needs: a route handler, hence a server
surface on a site that is otherwise a static artifact; two third-party accounts (Resend, Supabase)
and five deployment variables, three of them credentials; a database region decision (`eu-north-1`,
fixed at project creation); personal data at rest — name, company, email and a free-text problem description — under
a published promise to reply. Against that, at pre-seed with a handful of prospects, a LinkedIn
message starts the same conversation and needs none of it. The spec is worth reading for its
reasoning about sink ordering, but note its status line: it still says *"approved, not yet
implemented"*, which was already untrue when the same commit that added the spec shipped the
implementation, and is doubly untrue now that both are deleted. **Read that file as history, not
as a plan.**

**A contact page.** Rejected — its entire content would be a link that already appears in five
places on both pages, and it would need its own metadata, its own `openGraph` card and its own row
in the sitemap to say nothing new.

**A blog or changelog.** Rejected. It needs a cadence nobody has committed to, and either MDX or a
CMS — a dependency, which ADR-0001 refuses. The honest long-form material is `identity/09`,
`identity/10` and `identity/11`, all of which are currently withdrawn stubs precisely because their
market figures are unverified. An abandoned blog dates a company more visibly than no blog.

**Keep `/company` and `/investors`, corrected for the pivot.** Rejected. The pitch belongs in the
deck (`identity/07-pitch-deck.md`), which is a document sent to a named person, not a public page
that must be re-argued at every change of positioning. Five surfaces means five places for the next
pivot to leave a stale claim — and copy drift here has already shipped twice past a green build and
a careful human read.

## Consequences

**Good:**

- **No form means no personal-data processing, and that is the entire reason this repo has no
  compliance surface.** No privacy notice, no DPA, no retention period, no erasure path, no cookie
  banner, no lawful-basis question — not because they were skipped, but because nothing is
  collected. State the link explicitly whenever someone proposes a form: reinstating one
  reintroduces every item on that list.
- **No secrets in the tree.** `.env.example` went from seven variables — a Resend API key, two
  notification addresses, a Supabase URL and its secret key, plus the two that remain — to two
  commented, non-secret ones. That is also what makes residual risk 1 in
  [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md) — "no free fix except making the repo public" — even
  thinkable as an option.
- **No server surface.** No route handler means no request parsing, no rate limiting, no bot
  handling, no third-party API in the runtime path. The deploy is a static artifact.
- Two pages is small enough that a copy pass can be exhaustive rather than sampled.

**Bad / watch out for:**

- **Anyone who is not on LinkedIn has no way to reach us, and we cannot count the loss.** There is
  no analytics either, so "how many people read `/product` and left" is unanswerable by
  construction. This is the real price of the decision and it should be revisited on evidence — the
  first time a prospect says they could not get in touch, not on a schedule.
- **A single third-party dependency for the only CTA.** If that profile URL changes or the account
  is restricted, the site has no call to action at all. Cheap to fix (one constant in `site.ts`),
  but nothing detects it: no check in this repo verifies that an external URL still resolves.
- All the copy for the whole company now lives in two pages plus
  [`../../frontend/src/lib/content.ts`](../../frontend/src/lib/content.ts) and `site.ts`, which
  makes `site.ts` the most churned file in the repo. The mechanical counting pass against
  `identity/01` and `identity/02` is the `copy-auditor` agent, dispatched by `/review` — both
  machine-local (ADR-0005).
- **Reinstating a form is not a small commit.** It is a route handler, secrets, a data-processing
  decision and a compliance surface, and it would need an ADR superseding this one rather than a
  quiet PR.

## Key files

- [`../../frontend/src/app/page.tsx`](../../frontend/src/app/page.tsx) and [`../../frontend/src/app/product/page.tsx`](../../frontend/src/app/product/page.tsx) — the entire product surface
- [`../../frontend/next.config.ts`](../../frontend/next.config.ts) — `removedRoutes`, the evidence of the retired pages
- [`../../frontend/src/lib/site.ts`](../../frontend/src/lib/site.ts) — `routes`, `LINKEDIN_URL`, `footerColumns`, per-page metadata
- [`../superpowers/specs/2026-09-07-waitlist-capture-design.md`](../superpowers/specs/2026-09-07-waitlist-capture-design.md) — the withdrawn waitlist design (history)
- `identity/01-identity.md`, `identity/02-product.md` — what the two pages are allowed to claim

> **Superseded for decisions 1 and 3 by [ADR-0020](0020-public-route-table-and-call-to-action-pair.md) (2026-10-05).** The amendment below said `/scout` was in the nav and footer; the code did not do that until ADR-0020.

## Amendment 2026-09-30 — a third public route, `/scout`

The founder asked for the public scout (a no-login beta, ADR-0013's design) to be reachable from
the site: a nav link, a footer link, and buttons on both pages. That changes decisions 1 and 3
above, and this section records it instead of leaving the ADR silently false.

- **Decision 1 becomes three public pages:** `/`, `/product` and `/scout` (plus `/scout/run`, the
  run view). `/scout` is in `routes`, the nav and the footer. It is in the sitemap, and indexable,
  **only when `SCOUT_LIVE`** (`frontend/src/app/scout/live.ts`): a build without an engine
  URL keeps it `noindex` and out of the sitemap.
- **Decision 3 becomes two calls to action:** LinkedIn (talk to the founder) and the scout (try it).
  Every scout button and label reads `SCOUT_OPEN` (engine URL **and** privacy URL set), so the site
  says "opening soon" until a visitor can really run one.
- **Decision 4 is unchanged for the site** (no forms, no site route handlers): the scout's one
  input lives on `/scout` and calls the engine on its own origin. **The "no compliance surface"
  consequence no longer holds for `/scout`:** it needs a published privacy notice
  (`docs/legal/privacy-notice.DRAFT.md`, Part C) before it opens, and that review is still open.
- `/internal/lead-engine-demo` stays unlisted and unlinked.
