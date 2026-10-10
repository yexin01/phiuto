# ADR-0020: The public route table, and the scout as the primary call to action

**Status:** accepted for implementation 2026-10-05 (the route model and the CTA pair were built the same day under the plan in `docs/superpowers/specs/2026-10-05-onboarding-navigation-design.md`). Supersedes ADR-0002 decisions 1 and 3 and its 2026-09-30 amendment. ADR-0002 decision 4 (no forms, no site route handlers) is unchanged.

## Context

ADR-0002 said two public pages and a LinkedIn-only call to action. Its amendment added `/scout` and said it was in the nav and footer; the code never did that, so a visitor could only reach the live scout through bands low on `/` and `/product`. "Scout" named five different things, sample and live results were separated by small print, and README, AGENTS.md, PRODUCT.md and `.claude/CLAUDE.md` still describe a two-page, LinkedIn-only site. The scout itself is a no-login public beta (the public-mode design the code cites as "ADR-0013"; that number is the people-data ADR, and no ADR recorded public mode until now).

## Decisions

1. **Public routes.** `/` (pitch), `/product` (detail, now also holding the scout and workspace sections), `/demos` (labelled **Examples**), `/scout` (the live scout) and `/scout/run` (a run, reachable only by its link). Sample pages under `/demos/*` are `noindex`, absent from the sitemap, and carry a "Sample data" strip. The live run page carries a "Live run" strip.
2. **One source of truth.** `routeTable` in `frontend/src/lib/site.ts` (path, one visitor-facing label, 404 gloss, mode `marketing | sample | live`) drives the sitemap and the 404; `navItems` and `footerColumns` sit beside it. A route cannot be in one place and forgotten in another.
3. **Call to action.** The primary action everywhere is the scout ("Try the scout"; "See how the scout works" until the scout is open). LinkedIn stays as a quiet "Talk to the founder" text link in the header, the phone menu, the 404, the footer and the closing block of a finished run. It is a secondary path, not removed, so ADR-0002 decision 3's placements still hold.
4. **Indexing follows `SCOUT_OPEN`**, not the engine URL alone: `/scout` is indexable and in the sitemap only when the engine URL and the privacy URL are both set. The root description derives from the same constant.
5. **Folded routes.** `/product/scout`, `/product/lead-engine` and `/internal/lead-engine-demo` are folded into `/product#scout`, `/product#workspace` and `/demos/lead-engine`. They redirect with 307 first; switch to permanent only after a pass over the live site, because browsers cache permanent redirects.
6. **No change** to: no forms, no accounts, no email capture, no pricing page, no first-party numbers, roles-only public scouts, the logo rule.

## Consequences

- The "two pages, LinkedIn-only" text in README, AGENTS.md, PRODUCT.md, `.claude/CLAUDE.md`, the site-patterns skill and two agents is out of date and must be swept; PRODUCT.md needs the founder's approval.
- `/scout` still cannot open without a published privacy notice at `NEXT_PUBLIC_PRIVACY_URL`; no `/privacy` route exists yet and its text is the founder's and legal's.
- ADR-0002's compliance consequence ("no compliance surface") no longer holds for `/scout`, as the amendment already said.
