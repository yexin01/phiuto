# 11 — Competitive Landscape Memorandum (investor-facing)

**v1.1 — 2026-09-12. PASS 1 OF THE REBUILD. Still withdrawn — not sendable.**

Pass 1 read nine sites at source and is recorded below. It is **not yet the memo**: eight of the vendors named in `04-market-and-business-model.md` and deck slide 09 are still there from general knowledge and remain unverified (§1), and the funding map has holes that matter (§6). Until §10's open actions close, this doc is working evidence, not a diligence artifact. The rule from `00-README.md` stands: no market figure from here goes on a slide, because market figures trace to `09-market-research.md` and `09` is still a stub.

## 0. Evidence tiers

`09` defines `[VERIFIED AT SOURCE]` / `[DERIVED]` / `[ASSUMPTION]` for market figures. Vendor evidence has a different character — most of it is a company describing itself — so this doc uses:

    10|- **`[SOURCE]`** — read on the vendor's own page on the stated date. Establishes *what they say*, not that it is true.
- **`[VENDOR]`** — a performance or scale number the vendor publishes about itself. No independent confirmation. Never repeat without the tier.
- **`[THIRD PARTY]`** — press, filings, or an independent writeup, named inline.
- **`[UNVERIFIED]`** — believed but not confirmed this pass. Treated as a gap, not a finding.

Reconciling this vocabulary with `09`'s is an open action (§10.6) — two tier lists must not be allowed to drift.

All pages in this pass were read **2026-09-12**. Marketing sites change without notice; a claim older than a quarter is stale by default (§9).

## 1. Coverage — what pass 1 did and did not verify

    20|The seven categories from the v1.0 research brief, with honest status:

| # | Category | Status after pass 1 |
|---|---|---|
| 1 | Contact databases / sales intelligence | **Partial.** Apollo verified. Rebel OS, A-Leads and GetLeads verified and *added* — none were on the roster. ZoomInfo, Cognism, Lusha still `[UNVERIFIED]`. |
| 2 | Enrichment / workflow builders | **Not started.** Clay unverified. |
| 3 | AI SDR agents | **Superseded, not covered.** See §3: the category as named in `04` (11x, Artisan, AiSDR) is the wrong frame for what is now shipping. Alta and Pancake verified in its place; the three named vendors remain `[UNVERIFIED]`. |
| 4 | Nordic company-data providers | **Not started** — and now urgent. Vainu, Goava, Dun & Bradstreet all unverified, while a new Nordic entrant (§2) occupies the position. |
| 5 | CRMs with prospecting | **Not started.** HubSpot, Pipedrive unverified. |
| 6 | Platforms holding the person graph | **Not started.** The `04`/`07` answer here is the one an investor will press hardest on (`05`) and it is still unevidenced. |
| 7 | Foundation-lab agents | **Reframed, not covered.** §3.4: the threat is not a lab agent alone, it is a lab agent plus a cheap Nordic data server. No lab product assessed. |
    30|
Two of the nine sites read were not in this market at all. They are recorded in §5 so the next pass does not repeat the work.

## 2. The finding that matters: Rebel OS

**A Swedish company is already selling the Nordic half of our credibility claim.**

Rebel OS (`getrebelos.com`) sells Nordic decision-maker data built on Bolagsverket records — org number, SNI code, revenue, margin, headcount — explicitly positioned as official records rather than scraped profiles. Sweden, Norway, Finland, Denmark and Germany. It claims 2.4M people `[VENDOR]`. Pricing is $50–100 per seat per month with a token meter: an email costs 1, a mobile 10, AI research 12, and **search and misses cost nothing** `[SOURCE]`. Every paid seat gets an MCP server and an API; its most prominent customer quote is about pointing Claude at it `[SOURCE]`.

That is our wedge country, our buyer, our sourcing argument and our pricing instinct, shipping today.

    40|**Why it does not close our door.** It sells a verified *row*, not a satisfied goal. There is no goal, no completion criteria, no plan to approve, no reason the lead is worth calling, no per-claim provenance, no confidence, no rejected set, and nothing that learns from what happened after the export — the asset `05` identifies as structurally unavailable to a database vendor. It stops precisely where `01`'s distinction begins.

**Why it is still the most serious name on the list.** It removes "nobody serves Nordic SMEs properly" as a differentiator we can state unqualified — and `04` and slide 09 currently state it unqualified (§8.1). It also normalises pay-on-hit pricing in our market before we have priced anything.

**How early it is.** The `/about` page is a coming-soon placeholder and `/product` returns 404 `[SOURCE]`. No founders and no funding found `[UNVERIFIED]` — the pass turned up unrelated Swedish entities of similar name and one unrelated Indian food-tech company, and resolved none of them. Its privacy page returned no substantive text, so its lawful basis is unknown while it publishes named individuals' mobile numbers `[UNVERIFIED]`.

**Posture.** Watch monthly, not quarterly. Per `04`'s standing position on Nordic data providers — sources and partners first, competitors second — Rebel OS is a candidate source. Its registry layer is company data, which `05` calls slow-decaying and shared; buying it would not weaken any of the seven assets. That evaluation is §10.2.

## 3. The strategic frame: everyone sells a different unit

The nine sites sort cleanly by what the customer is actually buying, and the sort explains the competitive structure better than any feature comparison. Read down; thinking moves from the buyer to the tool.

    50|| Unit of sale | Who sells it | Who does the thinking |
|---|---|---|
| A verified record | Apollo, A-Leads, Rebel OS, GetLeads | Buyer picks the filters, qualifies, decides |
| A list, composed by an agent | GetLeads, Rebel OS (both via MCP) | The buyer's own AI queries someone else's index |
| A booked meeting | Alta, Pancake | The tool decides message, channel and moment |
| **A completed goal** | **Phiuto — no one else on the list** | The tool decides who and whether, and declares what it could not verify |
| The meeting, run live | SalesCloser | The tool presents the product and handles objections |
| Outbound as a service | Scalesprint (humans) | Humans, at ~$2,000+/month |

Four consequences, each of which changes something we say:

**3.1 Pay-on-hit is the category's shared commercial move, not our idea.** Rebel ("a miss costs you nothing"), A-Leads ("pay only for validated data") and GetLeads (counting queries are free) converged independently on making the meter follow delivered value `[SOURCE]`. `08`'s north star — cost per qualified lead delivered — is the same instinct one rung up. Convergence is evidence the axis is right; it is not evidence we own it.
    60|
**3.2 The "Brain" has already been built, pointed the other way.** Alta sells a *Company Brain*; Pancake sells a *GTM Brain*; both mean ingest the customer's own material, derive who buys and how to speak to them, steer everything downstream `[SOURCE]`. That is loop 1 of `14`, under nearly the same name, and Alta raised $25M on it. The difference that survives inspection: both aim the brain at **messaging**, and `14` aims it at **search and qualification**. The concept is validated and no longer differentiating; the application still is. `05` should stop implying the seller model is an unexplored idea.

**3.3 Apollo is the mental model, not the competitor.** Every small vendor in the pass positions against it by name; A-Leads prints seven testimonials that do so, repeated four times on one page `[SOURCE]`. Apollo is $0/$49/$79/$119 per seat per month on annual billing with credits that do not roll over, mobile reveals at 8 credits, overage $0.20, 240M contacts and 30M companies `[SOURCE]`/`[VENDOR]`. Its Organization tier carries a three-seat minimum, so the real floor is ~$4,284/year `[DERIVED]`. The strategic point is that it makes *filters over a pre-built list* the default mental model, which is our education cost — a line item, not a rival.

**3.4 Agent-callable data is a distribution channel now, and it is the real pressure.** GetLeads has no interface at all: $497/month for unlimited pulls from 402M contacts through an MCP server, with counting queries free so a user can size forty markets before paying for a row `[SOURCE]`/`[VENDOR]`. Rebel ships MCP on every seat. The threat this creates is not a foundation lab on its own — it is a seller pointing Claude at a Nordic data server for $50/month and getting a crude approximation of Phiuto. `04`'s "the foundation labs will do this" row does not describe this and needs to (§8.3). The answer is not to compete on data access; it is to be the thing the crude version cannot do — measure itself against a goal and report what it missed.

## 4. Profiles

Positioning lines are quoted as published `[SOURCE]`, 2026-09-12.

**Rebel OS** — see §2.

    70|**Alta** (`altahq.com`) — *"The AI System of Actions for go-to-market."* A Company Brain plus three named agents: Katie for outbound, Alex for inbound qualification, Luna for growth intelligence; 50+ data sources, 60+ integrations, sequencing across email, LinkedIn, SMS, WhatsApp and calls `[SOURCE]`. $7M seed plus a $25M Series A, $32M total `[THIRD PARTY: PR Newswire, Calcalist, Jul 2026]`; $15M run rate, 800% growth, 300+ customers including Snowflake, Deel and Atlassian `[VENDOR]`. Pricing not published; sales-led. **Why it works:** it sells consolidation, not capability — replace eleven tools with one system that compounds. **Where it is thin:** the brain steers messaging, not discovery; 50+ sources means the who-exists problem is bought in, not solved; its own FAQ concedes the agents augment rather than replace sellers `[SOURCE]`. **Posture:** the category definer. It will set the vocabulary investors use for all of this, so our answer must be stated in its terms, not against a 2025 "AI SDR" strawman.

**GetLeads** (`getleads.io`) — *"Connect your AI agent to 402M+ verified B2B contacts. No exports, no dashboards — just ask."* Free tier at 1,000 credits, $249/month Partner, $497/month Unlimited `[SOURCE]`. **Why it works:** removing the interface removes the learning curve, and free counting turns market sizing into a habit that retains. **Where it is thin:** 402M global contacts is profile-shaped data, thin and stale exactly where our wedge is deep; it is a pipe with no opinion about whether a lead is any good. Founder-led affiliate distribution.

**A-Leads** (`a-leads.co`) — a contact database positioning directly against Apollo on accuracy and credit burn. $60/$99/$199 monthly, $50/$82/$165 on annual `[THIRD PARTY]` — **these prices are not on its own pricing page** `[UNVERIFIED]`; they come from its education article and third parties, which is itself a finding. 1 credit per email, 15 per mobile; 50 free leads `[SOURCE]`. **Where it is thin:** the homepage repeats seven testimonials four times and ships stat counters reading "0 M contacts" and "0% email accuracy" `[SOURCE]`. Low threat; useful as the low end of the price band.

**Pancake** (`getpancake.ai`) — *"You run your company. We bring you customers."* Stockholm-founded (Basalt), ~$156.5K raised `[THIRD PARTY]`. A Slack-native agent pod at $49/month flat with model tokens billed at lab cost; reads the customer's website to build a GTM Brain, watches chosen keywords, competitors, influencers and hiring activity, then runs warm-first outreach `[SOURCE]`. Self-reports $30K MRR, $80 CAC, 0.4% conversion, zero sales hires `[VENDOR]`. Installed by pasting one line for the reader's own agent to execute. **Where it is thin:** homepage testimonials are visibly fabricated (agents shipping 38 PRs, eleven deals closed over a weekend), and it interacts with profiles — likes, connects — before messaging, which is the behaviour `03` constraint 8 and `07` A6 rule out. Low threat, same city, same vocabulary.

**SalesCloser** (`salescloser.ai`) — *"Every other AI agent books the demo. Ours shows up and runs it."* An agent that joins the call, shares its screen, navigates the product live and branches to questions, in 32 languages. $600/month on a six-month minimum `[SOURCE]`. C$0.3M to C$2.0M+ ARR in roughly a year; C$7M raised; listed TSXV:SCAI by reverse takeover, Mar 2026 `[THIRD PARTY: filings]`. **Not a competitor** — it starts after a meeting exists. Included because its positioning craft is the best of the nine and is worth copying structurally (§8.5): it concedes parity on everything upstream, then claims one thing nobody else ships, and lets two slider calculators bring the buyer to the conclusion. Note the going-public route and disclosed investor-relations retainers before citing its growth as market evidence.

    80|## 5. Not competitors — recorded so the next pass skips them

**Scalesprint** (`scalesprint.io`) is a done-for-you cold outreach retainer: they build the system, write the copy, run the inbox and book 20–60 calls or waive the service fee. Clients are B2B companies at $20K+/month, mostly agencies; "a couple thousand dollars" to start; 10M+ emails sent `[SOURCE]`/`[VENDOR]`. Three things make it worth a paragraph rather than a deletion:

1. **It is the only entry on the list that actually pursues a goal** — with humans, at ~$2,000+/month. That is a reference price for goal-driven outbound and belongs in `09` §1's price anchor (§10.5), tiered and non-Swedish.
2. **Its guarantee is fenced intelligently:** the call guarantee applies only to companies that have already closed five deals from cold outreach — so the offer is proven and only the targeting is in question. That is a clean risk fence for a paid pilot (E4 in `08`).
3. **Its clients are a customer archetype we have not modelled** — an agency needing a fresh scouting brief per client per month, which is the overlap condition `05` says the flywheel depends on.

**Roakon** (`roakon.eu`) is a six-person web, app and video agency in Maribor, Slovenia — websites, e-commerce, SEO/PPC, photo and video — with roughly 385 monthly visits and a portfolio of cafés and wine houses `[SOURCE]`/`[THIRD PARTY]`. No lead-generation product. It is not in this market and should not appear on a competitor list again.

## 6. Funding map

    90|| Vendor | Raised | Traction | Tier |
|---|---|---|---|
| Alta | $32M ($7M seed + $25M Series A) | $15M run rate, 300+ customers | `[THIRD PARTY]` / `[VENDOR]` |
| SalesCloser | C$7M; TSXV:SCAI via RTO Mar 2026 | C$2.0M+ ARR | `[THIRD PARTY: filings]` |
| Pancake | ~$156.5K | $30K MRR | `[THIRD PARTY]` / `[VENDOR]` |
| Apollo | Not verified this pass | 240M contacts | `[UNVERIFIED]` / `[VENDOR]` |
| Rebel OS | Nothing on public record | 2.4M people | `[UNVERIFIED]` / `[VENDOR]` |
| A-Leads | Nothing on public record | — | `[UNVERIFIED]` |
| GetLeads | Nothing on public record | 402M contacts | `[UNVERIFIED]` / `[VENDOR]` |

**The hole that matters:** Rebel OS. Whether it is two people on savings or a funded team changes its posture from "watch monthly" to "assume it reaches our buyer first". §10.1.

## 7. Capability gap matrix

    100|The seven axes from the v1.0 brief. `—` none visible, `~` partial, `●` genuine capability. Assessed from published material only; absence of evidence on a marketing site is not evidence of absence, and is scored `?` where it would be unfair to score at all.

| | Goal-driven planning | Seller understanding | Person-finding from public evidence | Verification & provenance | Learning from outcomes | Personal-data posture | Nordic SME coverage |
|---|---|---|---|---|---|---|---|
| **Phiuto (designed)** | ● | ● | ● | ● | ● | ● | ● |
| Rebel OS | — | — | ~ | ~ | — | ? | ● |
| Alta | ~ | ● | — | — | ~ | ? | — |
| Apollo | — | ~ | — | ~ | ~ | ? | — |
| GetLeads | — | — | — | ~ | — | ? | — |
| A-Leads | — | — | — | ~ | — | ? | — |
| Pancake | — | ~ | ~ | — | — | — | ? |
| SalesCloser | n/a — different rung | n/a | n/a | n/a | ~ | ? | n/a |
| Scalesprint | ● (human) | ● (human) | ~ (human) | — | ~ | ? | — |

    110|Phiuto's row is **designed, not built** — `00-README.md` status applies: hypotheses until Phase 0 runs.

**Read of the matrix.** Only two columns are uncontested. *Verification and provenance* has no ● anywhere: across all nine sites there is not one confidence score, one provenance trail, one could-not-verify field, or one visible rejected set. Rebel's "a miss costs you nothing" is the nearest thing and it is a billing promise, not an epistemic one — the category is optimised to look certain. *Learning from outcomes* has no ● either, which is `05` asset 7 holding up. Everything else — registry sourcing, pay-on-hit, a brain from the seller's own material, agent-callable access, Nordic depth — is now contested by at least one shipping or funded product.

**So the honesty posture is the differentiator that no one is attacking.** That is a stronger finding than it looks, and also a more fragile one: declared uncertainty is a design choice a competitor could copy in a quarter if it ever proved to sell. It is defended by being unattractive to sell against, not by being hard to build.

## 8. Deltas to other docs — listed, not applied

Following `14` §12's discipline: recorded here, applied deliberately, not silently.

**8.1 `04` line 113 and slide 09 line 179 overstate the Nordic gap.** Both group Apollo with ZoomInfo/Cognism/Lusha as "strongest on US enterprise, weakest on the Nordic SME market" and promise "strongest where they're weakest: Nordic SMEs". True of those four; false as a blanket claim now that Rebel OS exists. The rebuttal needs to name a competitor that *is* strong there and distinguish on unit of sale (§3) instead of on coverage.

**8.2 The "AI SDR" row is aimed at the wrong generation.** `04` line 115 and slide 09 line 181 answer 11x/Artisan/AiSDR with "they automate the sending". Alta also models the seller, qualifies inbound and reports channel learning — the row mischaracterises it, and an investor who knows Alta will notice. The core rebuttal survives ("we compete on whether the list was right") and should be stated against a named current product.
    120|
**8.3 There is no row for agent-callable data.** Neither `04` nor slide 09 has an answer to "why not point my own agent at a cheap Nordic data MCP" (§3.4). This is now the most likely form of the cheap-substitute objection and it needs its own row.

**8.4 `05` should adjust two entries.** Under "what is weaker than it looks", add *registry sourcing as a truth claim* — Rebel OS makes it too. Under the risk table's data-provider row, name Rebel OS as a candidate source per `04`'s Nordic-provider posture.

**8.5 Marketing-craft findings live in `docs/SITE-CRAFT.md`.** Pass 1 also produced a pattern library from the nine demo surfaces — what makes them convert, which patterns our personal-data posture forbids us to copy, and the resulting requirement that the demo be as convincing on invented records as Rebel OS is on real ones. That is site craft, not investor content, and does not belong in `identity/`; it was written to `docs/SITE-CRAFT.md` v1.0 in this pass. No site change has been made.

## 9. Quarterly review checklist

Run every quarter; **Rebel OS monthly** until §10.1 resolves. One pass should take under a day.

1. **Re-read pricing pages** for every vendor in §4 and diff against the figures recorded there. Price moves are the earliest signal of a positioning change.
    130|2. **Re-read the positioning line** — the H1 — for each. A changed H1 means a changed company.
3. **Check for a Nordic entrant or a Nordic move** by a non-Nordic vendor. This is the single highest-value question in the review.
4. **Check for MCP or agent-callable access** appearing in any vendor that did not have it (§3.4).
5. **Check whether anyone has started selling honesty** — confidence, provenance, a rejected set, a declared miss (§7). If a funded vendor ships this, the differentiation section of every doc in this set needs rewriting that week.
6. **Re-tier every number** carried forward. A `[VENDOR]` claim does not become true by being repeated for two quarters.
7. **Funding and headcount check** on the `[UNVERIFIED]` rows in §6.
8. **Retire the dead.** Anything in §5 stays in §5; anything acquired or shut down moves to the changelog rather than being quietly deleted.
9. **Close the loop on §1.** The review is not done while categories 2, 4, 5 and 6 read "not started".

## 10. Open actions

    140|1. **Resolve Rebel OS.** Founders, funding, headcount, company registration, and the lawful basis behind publishing named individuals' mobile numbers. Highest priority in this doc. → §2, §6
2. **Evaluate Rebel OS as a source**, alongside category 4 (Vainu, Goava, D&B), against `05`'s asset-2 criteria and `04`'s partner-first posture. → §2
3. **Run pass 2:** categories 2, 4, 5 and 6 from §1 — Clay, the Nordic providers, the CRMs, and the platform holding the person graph. Category 6 is the question `05` says will decide the round and it is still unevidenced.
4. **Verify or remove the eight unverified vendor names** in `04` line 113–117 and slide 09 line 179–183. Until then they are general knowledge presented as analysis.
5. **Hand the price anchors to `09` §1:** Apollo's ~$4,284/year three-seat floor `[DERIVED]`, Rebel's $50–100/seat, SalesCloser's $600/month, Scalesprint's ~$2,000+/month retainer. `09` §1 asks for what a small team pays today; four tiered data points now exist, none of them Swedish.
6. **Reconcile the evidence-tier vocabulary** in §0 with `09`'s. One list, one place.
7. **Decide on the three site gaps** named in `docs/SITE-CRAFT.md` — a visitor-driven calculator, the conceded-parity band, and a live-feeling watch-goal surface. Product decisions, not coding tasks.
8. **Apply or reject the §8 deltas** explicitly. They are not applied.

## Changelog

| Date | Version | Change |
   150||---|---|---|
| 2026-08-12 | 0.x | Procurement-wedge competitive memo (removed 2026-09-08; recover from project history if ever needed). |
| 2026-09-08 | 1.0 | Superseded by the pivot. Replaced with a research brief. |
| 2026-09-12 | 1.1 | **Pass 1 of the rebuild.** Nine vendors read at source. Added: evidence tiers (§0); coverage status against the v1.0 brief (§1); Rebel OS as the material finding (§2); the unit-of-sale frame and its four consequences (§3); profiles (§4); two non-competitors recorded (§5); funding map (§6); the capability gap matrix the brief specified (§7); five deltas to `04`, `05` and `07`, listed and not applied (§8); the quarterly review checklist (§9); eight open actions (§10). Still withdrawn: four of seven categories not started, eight roster vendors unverified. |
