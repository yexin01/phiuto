# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**Primary: the seller at a small B2B sales team in Sweden, in any sector** (software, services, industrial, materials). Often a founder-seller, a GTM or revenue lead, or an agency. They spend most of the week building lists, guessing who the right person is and reading company pages instead of selling. They judge Phiuto on the marketing site, and the same person then runs searches in the product.

Investors may read the site. They are a side effect, not the audience (confirmed 2026-09-28: buyers first).

## Product Purpose

Phiuto turns a sales goal into qualified leads, and the context to close them. The seller says what they sell and who buys it. A scouting agent interviews them until its assumptions are resolved and proposes a search plan the seller edits and approves. A swarm of agents then searches public sources (company registers, websites, news, hiring pages, filings) for the companies that fit. Each lead comes back with the company, the role to reach, the reason to call and the evidence behind them, plus an honest account of the leads it could not complete. The public product is roles-only: never a named person, a profile link, a personal e-mail or an opener addressed to a person. The first search built with the founder can go further.

Success for the seller: a pipeline of people worth talking to that they would not be embarrassed to call from.

## Positioning

> A database executes a filter. Phiuto pursues a goal.

Filter tools hand the seller a list that matched. Phiuto measures its list against explicit completion criteria, changes strategy when a criterion is unmet, and stops when the goal is met or shown to be unattainable at a stated cost. Its unit of work is the completed goal, not the record.

The claim a neighbour cannot copy: **it shows its work.** Every material claim about a lead traces to a source and a retrieval time, every field is marked stated, inferred or unknown, and the gaps are reported rather than padded.

Canonical lines (the headline is decided here, D5 2026-10-06; the other two are identity/01; do not invent variants): "Every seller deserves a scout." · "A scouting team for every seller." · "You focus on the conversation. We focus on finding the right people to have it with."

## Operating Context

- **The marketing site** (`frontend/`, Next.js): a small public route table (`routeTable` in `frontend/src/lib/site.ts`, ADR-0020). `/` is the pitch, `/product` the detail (it also holds the scout and workspace sections), `/demos` (labelled Examples) lists the samples, `/scout` is the live scout and `/scout/run` a run, reachable only by its link. Sample pages under `/demos/*` are noindexed, absent from the sitemap and carry a "Sample data" strip. The old `/internal/lead-engine-demo`, `/product/scout` and `/product/lead-engine` redirect (ADR-0020).
- **The lead engine** (`backend/`, Python): the client only enters their company website (Phiuto runs the search on its own OpenAI key and carries the cost; the client needs nothing else), reviews a drafted go-to-market playbook, then watches a run deliver leads one at a time. It serves a vanilla HTML/JS UI (`backend/phiuto/ui/`), local single-key by default and hosted for invited clients in `PHIUTO_MODE=hosted`.
- **Planned (not built):** the v1.0 client UI moves into the Next.js site at a new route (working name `/scout`) that calls the backend as an API. When public, the vanilla engine UI is likely to be retired. A peer session owns that work.
- The seller is at a desk, on a laptop, between calls. Output leaves the product as a pipeline view, a CSV sheet, JSON or an HTML report (a connected CRM is Phase 2, not built).

## Capabilities and Constraints

- **The primary call to action is the scout** ("Try the scout"; "See how the scout works" until the scout is open, ADR-0020). LinkedIn stays as a quiet "Talk to the founder" text link in the header, phone menu, 404, footer and the closing block of a finished run. No forms, no signup, no email capture, no pricing page. Adding one is a product decision, not a design task.
- **No new npm dependencies** (frozen since 2026-09-09). The site's runtime deps are exactly `next`, `react` and `react-dom`: no Tailwind, no CSS-in-JS, no component or animation library. Web fonts come through `next/font/google`, which ships inside `next`.
- The site has no backend, database, auth, API route, i18n or test suite. A green production build is its gate.
- The engine UI is served under a strict CSP: no inline script, scripts are files.
- Styling convention: tokens in `frontend/src/app/globals.css` mirrored in `frontend/src/lib/tokens.ts` (the canvas graph, the OG image and SVG attributes cannot read `var()`), a small set of global classes for hover and press states, and inline styles elsewhere.
- Terminology: *brief, scouting interview, seller model, plan (Plan Mode), run, lead, gap report, provenance, stated / inferred / unknown, confidence, source graph, playbook*.

## Brand Commitments

- Name: **Phiuto**. Location line: Stockholm, Sweden. Stage: pre-seed.
- Voice (identity/01): plain, specific, honest about limits. "Failing honestly beats succeeding vaguely." No hype. Never "AI SDR", never an outreach cannon.
- The site publishes **no first-party performance numbers.** Figures on the page are illustrative demo data inside visual components and must read as such. A real metric ships with its source or does not ship.
- **The logo is binding and unchanged**: the pixel "gather" glyph on its deep-seaglass tile (`PhiutoMark`, `#1a5048`, the one place seaglass appears; decision D4, 2026-10-05). Scattered sources converging into one stream is the product's own story, and the intro assembles exactly this glyph. Nothing may redraw, recolour or replace it, and it is always flat: no gradient, glass or liquid effect (D1). (A tick mark was briefly used as the logo on 2026-09-28 by mistake and reverted the same day.)
- The rest of the old poster look (Archivo, poster-red as an accent, zero radius) is **not** binding: on 2026-09-28 the founder chose a new visual world across the site, the engine UI and the internal demo, keeping the logo, the name, copy and product truth, and what was then a LinkedIn-only CTA (since replaced by the scout-first pair, ADR-0020).

## Evidence on Hand

- Illustrative demo leads, sources and run data already authored in the site's visual components (`LeadInspector`, `OutputViews`, `SourceGraph`) and in `app/internal/lead-engine-demo/*Data.ts`.
- The engine's offline fixture corpus (`backend/tests/fixtures/`): invented Swedish companies such as Nordlys, Hallsta Verkstad and Östgöta Gjuteri.
- **Absent, never to be fabricated:** customers, logos, testimonials, case studies, press, benchmarks, pricing, live measured yields or costs. Nothing has run against the live internet with a real client key.

## Product Principles

1. **Show the work.** Provenance, confidence and "stated / inferred / unknown" are the product, not a footnote. Every surface should make evidence visible and checkable.
2. **Honest limits are a feature.** Gaps, unreachable people and unmet criteria are shown plainly and designed as first-class states, never hidden.
3. **The seller stays in charge.** Phiuto proposes, the seller approves. Nothing runs, sends or spends without a visible plan and a human decision.
4. **Respect the person on the other end.** Public professional information only. A lead is a person, not a row.
5. **One company, one voice.** The site, the product and the demo should feel like the same instrument.

## Accessibility & Inclusion

The current brand palette fails WCAG AA for body-size text (inherited, accepted in README). A new palette is not bound by that exception: body text must meet AA. The site already carries a skip link, visible focus rings, `prefers-reduced-motion` handling and 44px touch targets on coarse pointers. Keep all four.
