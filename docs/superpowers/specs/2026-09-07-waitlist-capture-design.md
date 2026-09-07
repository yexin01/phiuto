# Waitlist capture — design

**Date:** 2026-09-07
**Status:** approved, not yet implemented
**Scope:** the `/waitlist` design-partner form only. Not the product backend.

## The problem

`frontend/src/components/WaitlistForm.tsx` calls `e.preventDefault()` and then
`setSent(true)` unconditionally. The applicant is shown:

> Thank you. We read every application. If your problem fits the wedge — recurring,
> expensive, and verification genuinely matters — we'll reply within a few days to
> scope one goal together.

Nothing is sent anywhere. Every application submitted since the site went live is
gone, and the promise in that confirmation is outstanding to people whose names we
do not have. The form is worse than no form: it converts interest into a broken
promise, aimed at the two or three people whose trust is the scarcest asset the
company has.

Fixing this is not a database project. It is one route handler and one form
rewrite.

## Decisions

### Email is the sink that must succeed. The database is best-effort.

The route handler emails the founder **first and unconditionally**, then attempts a
database insert inside its own `try`/`catch`. A failed insert does not fail the
request.

This ordering is the load-bearing decision. Supabase's Free plan pauses a project
after ~7 days of low activity. A pre-launch site with zero users hits that by
definition, not by bad luck. A database-first design would therefore reproduce the
exact bug being fixed — except the next failure would be silent, and we would
believe it was fixed.

### Supabase, in Stockholm — added second, not first

Chosen over Neon because it is the only managed Postgres with a Stockholm region
(`eu-north-1`) on a free tier, and because it carries Auth and Storage attached to
the same database for the quarter when design partners want logins and supplier-
document upload. That is worth more to a solo founder than Neon's marginally purer
Postgres.

It is a close call and not worth revisiting: it is stock Postgres, and leaving is a
`pg_dump` and an afternoon. The discipline that keeps it that way — product tables
live in `public` with plain foreign keys, and nothing Supabase-specific (`auth.users`,
`storage.objects`) ever becomes a foreign-key target.

**Region is fixed at project creation.** Pick North EU (Stockholm) `eu-north-1`
explicitly — the generic "Europe" option resolves to Frankfurt.

### No Python this week

A form-capture endpoint is not the product backend. Putting it in a Next.js route
handler does not violate "the backend must be Python" — the Python side will read
the same Postgres table. Standing up a service to own four form fields delays the
thing that is actually broken and buys nothing.

The browser contract `POST /api/waitlist {name, company, email, problem}` is the
seam. When Python exists it either proxies to `NEXT_PUBLIC_API_URL` (already
reserved in `.env.example`) or connects to the same table. Either way the frontend
does not change. There is nothing here to undo.

### Resend via the shared sender — no DNS work

Notifications go to `yexin@outlook.it`. Resend's shared sender
`onboarding@resend.dev` delivers **only to the Resend account owner's address**, so
signing up as `yexin@outlook.it` means no domain verification, no DKIM/SPF records
in Cloudflare, and no deliverability risk. That is precisely and only what a founder
notification needs.

Adding `phiuto.com` as a sending domain is deferred until there is a reason to email
an *applicant*. When that happens: the records go into Cloudflare as **DNS-only
(grey cloud)**, and any existing SPF TXT record must be *merged*, never duplicated —
two SPF records silently fail.

Resend free is 100 emails/day (3,000/month) with 30-day dashboard retention. The
inbox is the archive; Resend is not.

### No privacy note (accepted risk)

Decided by the founder on 2026-09-07. There is no legal entity, so the controller
would be Xin Ye personally; GDPR's "purely personal activity" exemption does not
cover commercial activity, so operating pre-incorporation does not remove the
obligation.

Shipping bare is a deliberate, informed choice. The exposure is not primarily
regulatory at this scale — it is that a procurement manager evaluating a
data-provenance company is exactly the reader who checks. Revisit at incorporation.
The cheap version, if wanted later, is one sentence under the submit button rather
than a `/privacy` page.

## Architecture

```
browser                       Vercel (same origin)              external
───────                       ────────────────────              ────────
WaitlistForm
  submit ──────► POST /api/waitlist
                   │
                   ├─ honeypot non-empty? ──────────► 200 {ok:true}   (silent drop)
                   ├─ validate ─── invalid ─────────► 400 {error}
                   ├─ console.log(payload)                            ← Vercel logs
                   ├─ Resend send ─── fails ────────► 500 {error}  ──► founder inbox
                   └─ Supabase insert (try/catch) ──► logged, never fails the request
                                                                  ──► eu-north-1
  ◄──────────────── 200 → confirmation panel
  ◄──────────────── 4xx/5xx → error panel, form intact, mailto: escape hatch
```

Three independent chances for a signup to survive: the founder's inbox, the
database, and the Vercel runtime log. Plus a fourth in the browser when all three
fail — the `mailto:` fallback.

## Components

### `frontend/src/app/api/waitlist/route.ts` (new)

POST handler. In order:

1. Parse JSON; malformed body → 400.
2. **Honeypot** — a field no human fills. Non-empty → return `200 {ok:true}` without
   doing anything. Bots must not learn they were caught.
3. **Validate inline.** Required: `name`, `company`, `email`, `problem`. Email shape
   checked with a simple regex — deliverability is proven by replying, not by a
   parser. Length caps: name 120, company 160, email 254, problem 5000. Invalid →
   400 with a field-agnostic message.
4. `console.log` the full payload **before any I/O**, so a signup lands in the Vercel
   runtime log even if every network call fails.
5. Send the notification email via Resend. Subject carries name + company so the
   inbox is scannable. Body carries all four fields verbatim. Failure → 500.
6. Insert into Supabase inside `try`/`catch`. On failure `console.error` the full
   payload and continue. Never fails the request.
7. Return `200 {ok:true}`.

**No `zod`.** The app has exactly three runtime dependencies (`next`, `react`,
`react-dom`). Four strings do not justify a fourth.

**No `export const runtime` / `export const dynamic`.** `nodejs` is already the
default and a POST handler is never statically cached. Both lines are cargo cult.

**No in-memory rate limiting.** Vercel functions are isolated processes that
cold-start and multiply, so a module-level counter resets constantly and is a no-op
against exactly the distributed abuse it appears to stop. If spam arrives the
working fix is one Vercel WAF rate-limit rule on the path — a dashboard change, not
code.

### `frontend/src/components/WaitlistForm.tsx` (rewrite)

- Replace the `sent` boolean with `status: "idle" | "submitting" | "ok" | "error"`.
- Real `fetch` with `AbortSignal.timeout(10000)`.
- Submit button disabled while `submitting`, with visible label change.
- `status === "ok"` **only** on a 2xx response. This is the bug.
- On error: the form stays mounted with every typed value intact, and renders a
  `role="alert"` block containing a **prefilled `mailto:` to `yexin@outlook.it`**
  with all four field values `encodeURIComponent`-ed into subject and body. This
  converts a failed POST into a delivered signup and is the highest-value five lines
  in the change.
- Add the honeypot input: rendered, empty, `tabIndex={-1}`, `autoComplete="off"`,
  `aria-hidden`, positioned off-screen by CSS — never `display:none`, which some
  bots detect and skip.
- Delete the line `Prototype form — not wired to a backend yet.` in the same commit.
- The existing `if (sent)` early return stays; every hook already precedes it. The
  rule is simply never to reach it without a 2xx.

Accessibility already in place and preserved: the confirmation is `role="status"`
with `aria-live="polite"` and takes focus on success. The error block gets the same
treatment with `role="alert"`.

### Configuration

`.env.example` gains, commented in the existing style:

```
RESEND_API_KEY=
WAITLIST_NOTIFY_TO=yexin@outlook.it
SUPABASE_URL=
SUPABASE_SECRET_KEY=
```

None are `NEXT_PUBLIC_` — that prefix would ship the credential to the browser. Set
in Vercel for Production and Preview.

`frontend/package.json` gains `resend`.

## Data

One table. Created in the Supabase SQL editor by hand; no migration framework until
the Python backend has a second table.

```sql
create table public.waitlist_application (
  id         uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  name       text not null,
  company    text not null,
  email      text not null,
  problem    text not null
);

alter table public.waitlist_application enable row level security;
revoke all on table public.waitlist_application from anon, authenticated;
```

No `status`, no `notes`, no `user_agent`. The first two are inbox concerns today;
`user_agent` is personal data carrying a disclosure obligation in exchange for a
field that will never be queried.

RLS on with no policies denies everything through the Data API — correct, because
writes come from the server with the secret key. The `revoke` is not redundant:
enabling RLS does not withdraw existing grants, and a table in an exposed schema
with grants intact is the classic Supabase leak.

**No unique index on `email`.** A unique-violation error tells an attacker whether a
given work email has already applied — membership disclosure about named individuals
at named companies, which is the one thing a B2B waitlist should not leak. Dedupe by
eye at this volume.

New projects issue only `sb_publishable_` / `sb_secret_` keys; there is no legacy-key
decision to make. Use the secret key server-side.

## Testing

`frontend/package.json` has no test script and no test runner — the repo has never
had one. Introducing vitest to cover four length caps and an email regex would be
the largest part of this change by effort, and it would not catch either thing that
can actually go wrong here. The two real risks are ordering (email must precede the
insert; a failed insert must not fail the request) and the form state machine (`ok`
only on a 2xx). Both are integration behaviour, and step 3 below exercises them
directly.

So: no test runner in this change. Add one when the handler grows a branch whose
behaviour is not obvious from reading it, or with the first Python code — whichever
comes first. The verification here is manual and specific:

1. `npm run typecheck` and `npm run lint` clean.
2. `npm run build` — confirm the route table still shows the 9 pages as static and
   `/api/waitlist` as the only function. This is the check that adding a POST handler
   did not cost the static prerendering the site is built around.
3. **The break-it test, on Preview, before trusting any of it:** set
   `RESEND_API_KEY` to a wrong value, submit the form, and confirm — the error panel
   appears, the typed text is still in the fields, and the `mailto:` opens prefilled.
   Then restore the key. Most plans test only the happy path; this is the path that
   matters, because it is the one that runs when something is broken.
4. Submit one real application through **production** and confirm the mail arrives in
   the Outlook inbox — not Promotions, not Junk.

## Sequencing

**Step 1 — stop the bleeding.** Resend account, route handler with the email leg
only, form rewrite. No database. This is the commit that fixes the bug.

**Step 2 — add the table.** Supabase project in `eu-north-1`, the DDL above, ~20
lines added to the existing handler after the email send. Deliberately a separate
commit so step 1 is not blocked on a vendor signup.

## Out of scope, with the signal that changes that

| Not building | Build it when |
| --- | --- |
| Turnstile / CAPTCHA | One junk submission lands, or Resend's 100/day cap is touched |
| Vercel WAF rate-limit rule | Same signal — one dashboard rule, not code |
| Applicant confirmation email | More than ~10 applications/month. Below that, a hand-written reply is better product for a 3-partner programme |
| `phiuto.com` as a Resend sending domain | The confirmation email above |
| Supabase keepalive cron | Never. It defeats a pause on twenty rows, and a GitHub Actions schedule dies quietly after 60 days without a commit — false confidence is worse than none |
| Weekly CSV export ritual | Never. The data is already in the inbox by construction |
| Supabase Pro ($25/mo) | Losing the table would genuinely hurt. The trigger is Free's absent backups, not the pausing and not a row count |
| An admin view of applications | The inbox stops being enough to track who was replied to |
| Privacy note / `/privacy` page | Incorporation, or the first prospect who asks |
| Python backend, FastAPI, `backend/` | Agent code is being written — not before |
| Any queue, worker, lease or heartbeat | A run must survive the laptop closing |

## Accepted risks

- **No privacy note.** Founder's decision, 2026-09-07. See above.
- **Vercel Hobby is contractually non-commercial.** `/product` advertises a service
  priced per completed goal and `/investors` exists, so the site is arguably already
  commercial. Pre-entity and pre-revenue it is genuinely arguable; the argument
  weakens at incorporation. Failure mode is a paused deployment taking the marketing
  site down with the form. Pro is $20/month including one seat. Not caused by this
  change and does not affect its design.
- **Resend stores message content and delivery logs in the US** regardless of sending
  region. The free-text problem description therefore leaves the EU in the
  notification email. Acceptable now; if it stops being acceptable, keep that field
  out of the email body and let the Stockholm database hold it.

## Open question, deferred but flagged

Which LLM provider will see scraped EU personal data, in which region, under what
retention terms. This is the genuinely irreversible decision in the whole product —
made the moment the first extraction runs, and far harder to unwind than any table.
It does not touch this change, but it should be settled before the first agent run
rather than after.
