# SITE-CRAFT.md — what makes a GTM marketing site convert

**v1.0 — 2026-09-12.** Observed from nine competitor sites read on that date.

This doc holds one thing: the craft findings from the competitive pass, for use when building the
marketing site. It exists because those findings are neither product authority nor investor
content, and had nowhere to live — `identity/11-memo-competitive-landscape.md` §8.5 records why.

**What it is not.** Not a style guide (`README.md`'s *The design system*), not a stack or layout
reference (`.claude/skills/phiuto-site-patterns`), not positioning (`identity/01-identity.md`),
and not permission to add a surface. Every pattern below still has to pass the two-page rule, the
    10|LinkedIn-only CTA, the no-forms rule and the no-first-party-numbers rule. A pattern being
effective elsewhere is not an argument for shipping it here; three of the eight below are ruled
out on exactly that basis.

**Source discipline.** Everything here is an observation of what a competitor published, not
evidence that it works. Nobody publishes their conversion rate. Treat "why it works" as a
hypothesis about the reader, argued from the mechanism, and weigh it accordingly.

## The eight patterns

### 1. Numbered scroll, one mock screen per step

    20|A-Leads runs five steps, Pancake three. Each step gets one sentence, a mock of the actual screen,
and **a customer quote pinned to that step** rather than pooled in a testimonial band at the
bottom. A-Leads walks filter chips → result rows → an email resolving → the export targets.

**The mechanism** is the pinning. Social proof lands while the reader is looking at the exact
feature it refers to, so the quote reads as corroboration instead of decoration.

**For us:** transferable, and the cheapest of the eight. We have no customers, so the pinned slot
takes a source note or an *illustrative* label instead of a quote — which is what
`identity/01-identity.md`'s voice rules require anyway.

    30|### 2. Live-looking table with the values locked

Rebel OS ships a results grid of named Nordic executives at named employers, with *Reveal email* /
*Reveal phone* buttons and half-masked mobile numbers, footed "1–25 of 2.4M".

**The mechanism:** it proves coverage and demonstrates the pricing model in one component. The
mask is the product pitch — you can see that the number exists and that it is being withheld.

**Ruled out.** It is the most persuasive single component across all nine sites and we cannot ship
it. Not for build cost: it depends on real identifiable people, which `identity/03-architecture.md`
constraint 8 and `identity/07-pitch-deck.md` A6 forbid. See *The invented-record constraint* below
    40|— this is the pattern that generates it.

### 3. A panel that feels live

Rebel OS runs a feed labelled "CFOs · Sweden · this week · streaming" with rows like "Hiring surge
· 2 days ago", "New in role · 2 hours ago".

**The mechanism:** relative timestamps on a static page. Nothing is actually streaming; the
reader infers freshness from the phrasing and the ordering.

**For us:** transferable, and it fills a real hole — watch goals and time series are in
`identity/14-search-engine-design.md` and have no visual presence on the site at all. The relative
    50|timestamps have to come from something the build can compute, or the page ages badly in public.

### 4. Named agents instead of an architecture diagram

Alta gives each agent a name, a job and a card — Katie for outbound, Alex for inbound
qualification, Luna for growth intelligence — then shows one in-product *decision*: "LinkedIn is
better for VPs — Katie switched to LinkedIn → Call. +28% meetings."

**The mechanism:** the visible decision, not the names. The claim is that the system changed its
mind and was right, which is the only part a reader cannot get from a box diagram.

**For us:** the decision half transfers and we already have the better version of it —
    60|`PlanModeDemo.tsx` shows an evaluator refusing its own first attempt and re-planning inside the
same budget. Naming the agents is a separate call and cuts against the voice; `SystemArchitecture.tsx`
is the current answer and it is more honest, if colder.

### 5. A calculator the visitor drives

SalesCloser has two, Scalesprint one: drag reps, loaded cost, ramp months, show-up rate, close
rate, deal size. SalesCloser states the mechanism outright — "this is your own arithmetic, not
ours."

**The mechanism:** it converts a vendor claim into the reader's own conclusion. The numbers are
    70|theirs, so the output is not something they have to believe us about.

**For us:** transferable, and the largest single gap in our site. It is also the one pattern that
routes around the no-first-party-numbers rule without breaking it: the inputs are the visitor's,
the arithmetic is visible, and we publish no number of our own. Our axis is not cost-per-rep but
**hours per week spent not selling**, against a stated cost per qualified lead delivered
(`identity/08-north-star.md`). Any rate we supply as a default is a claim and needs a source or an
*illustrative* label.

### 6. A comparison table that concedes the first half

SalesCloser splits its table into two labelled bands: "Their whole product — we do this too", then
    80|"Where the road ends for them — where we start". Competitors are named: Apollo, 11x.

**The mechanism:** conceding parity on everything cheap buys credibility for the one claim that
matters. A table where the vendor wins every row is read as marketing and discarded.

**For us:** transferable, and the content already exists — the filter-versus-goal table in
`identity/01-identity.md` is sharper than SalesCloser's and is not on the site. Naming competitors
is a separate decision with its own risks; the band structure works without names.

### 7. The demo is the call to action

SalesCloser: "let the product demo itself to you." Rebel: "Start revealing free", no card.
    90|Pancake puts a copyable install line in the hero for the reader's own agent to run.

**The mechanism:** all three replace a form with proof, which is also why none of them needs a
form. That is worth noticing — the no-forms rule is not a handicap here, it is where the category
is heading.

**For us:** there is no product to hand over, so the prerendered run carries the entire job. That
raises the bar on `PlanModeDemo.tsx` and `LeadInspector.tsx` rather than lowering it.

### 8. Numbers, not adjectives — with the source line

SalesCloser runs a band literally headed "Numbers, not adjectives", with "customer call logs,
   100|Q1–Q2 2026" underneath it.

**The mechanism:** the source line. It is what separates the pattern from every other stat band.

**For us:** this is already our voice rule, executed by someone else first. It raises the bar
rather than lowering it, and it is the reason the no-first-party-numbers rule should be treated as
a positioning asset rather than a restriction — right up until we have a number and a source.

## The invented-record constraint

Pattern 2 generates the hardest requirement on the demo surface, and it is better stated up front
than discovered mid-build:

   110|> **The demo has to be as convincing on invented records as Rebel OS is on real ones.**

A competitor can put a real executive's real employer and a half-masked real mobile on the page.
We cannot — the personal-data posture forbids it, and that posture is a differentiator we are not
trading away for a marketing component. So everything the real data would have done for free
has to be earned by construction: plausible Swedish company names and role titles, internally
consistent numbers, and the honesty machinery (provenance counts, three-component confidence,
why/why-not, the visible rejected set) carrying the credibility that identifiability would
otherwise carry.

`LeadInspector.tsx` is the existing answer and it is the right shape — including the lead that
   120|resolves to a company with no establishable person, delivered as a gap rather than dropped or
guessed at. No competitor shows anything like it.

## Where the site stands against the field

The existing components are conceptually **ahead**, not behind. No competitor animates a plan
being priced and approved before anything is spent, and none shows a run refusing its own first
attempt. `PlanModeDemo.tsx`, `LeadInspector.tsx` and `SourceGraph.tsx` have no equivalent in the
nine.

**The gap is commercial legibility, not sophistication.** The site explains the machine well and
the purchase poorly. In priority order, the three missing pieces are pattern 5 (a calculator the
   130|visitor drives), pattern 6 (the conceded-parity band, whose content is already written), and
pattern 3 (something that feels live, where watch goals currently have no surface).

All three are new sections on existing pages, which keeps them inside the two-page rule. None
needs a dependency, a route or a server surface. Pattern 5 needs `"use client"` and therefore a
reduced-motion settle state like every other interactive component here.

## Also observed: what not to copy

**Fabricated social proof is the category norm.** Pancake's homepage quotes are invented — agents
shipping 38 PRs, eleven deals closed over a weekend. A-Leads repeats the same seven testimonials
four times on one page and ships stat counters reading "0 M contacts" and "0% email accuracy".
   140|Alta's headline numbers are all self-reported with no source line. Only SalesCloser dates its
claims and names where they came from.

**Profile interaction as a growth tactic.** Pancake likes posts and sends connection requests
before messaging. Ruled out on the same basis as pattern 2 — and worth remembering that a
competitor doing it is not evidence it is permitted.

**Broken counters and repeated bands.** Both A-Leads tells: the stat counters never animate, so
they read "0", and the testimonial block is pasted four times to fill the page. Low-effort
padding is visible to the reader and costs more trust than the padding buys attention.

## Changelog
   150|
| Date | Version | Change |
|---|---|---|
| 2026-09-12 | 1.0 | Created from pass 1 of the competitive review (`identity/11` §8.5, open action 7). Eight patterns, the invented-record constraint, the three missing pieces, and the anti-patterns. |
| 2026-09-28 | 1.1 | Patterns 5 and 6 shipped, plus the demo-as-CTA half of 7: `SellingTimeCalculator` (home `#calculator`), `ParityBand` (home `#difference`), `BriefBuilder` (product `#brief`), and a `Faq` (product `#faq`) that answers the objections `identity/04` lists. All inside the two-page rule; no dependency, route or server surface. Pattern 3 (a panel that feels live, for watch goals) is still open. No selling-time statistic is published: the one widely quoted figure could not be traced to a primary source from this environment, and `content.ts` says a figure ships with its source or not at all. |
