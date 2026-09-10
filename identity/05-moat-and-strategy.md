# 05 — Moat & Strategy

**v2.1 — rewritten 2026-09-08 for the sales pivot; coherence pass same day.** "The wedge" throughout this doc means small B2B sales teams in Sweden (decided — see `04` and `08-north-star.md`).

> The moat isn't the model. It's the intelligence around finding the right people — and the seller's own accumulated knowledge of what works.

## The seven assets

None of these is available off the shelf. Each is produced by running goals and working pipelines.

**1. Seller models**
What each customer sells, to whom, against whom, what a won deal looked like, what they exclude, which signals mattered. Built by interview, sharpened by connected tools (Phase 2) and outcomes. Per-customer, and the reason a customer's second search is better than the first — and the reason switching to a competitor means starting from a blank brief.

**2. Source intelligence**
Where B2B information lives in Sweden and the Nordics, what each source actually contains, how it can be accessed, on what legal basis, what it costs, when it breaks. Not scrapeable — it is observed.

**3. Search knowledge**
Which strategies and source combinations find the *decision-maker* for which kinds of target, at what cost. The difference between "an agent that can browse" and "a system that knows, for a given function and company size, whether the team page, the annual report or the press is the place to look first" — measured from runs (E2, E5), never assumed.

**4. Entity graph — companies shared, people per seller**
Companies with stable identifiers, shared across sellers and durable. People linked to roles at companies with dates and evidence — isolated per seller, decaying in months, and therefore built as a *cheap re-check capability* rather than a shared store. That capability is itself something database vendors don't have.

**5. Provenance**
Where every claim came from and what happened to it. Turns a lead from "plausible" into "safe to open a call with."

**6. Execution history**
What succeeded, what failed, what it cost, how long it took. The training data for strategy selection.

**7. Outcome data**
Which leads became meetings, opportunities, deals — for which seller, from which segment, signal and approach. This is the asset a database vendor structurally cannot have, because they never see what happened after the export.

## The compounding claim

```
More searches → more source observations + more outcomes
   → sharper seller models + better source intelligence → better strategies
      → lower cost per qualified lead, higher fit → more searches
```

**The claim is conditional, and the condition is overlap.** The flywheel turns only when successive goals reuse sources, companies and strategies. Two implications that should drive every early decision:

- **One market beats many, early.** Swedish sellers target Swedish and Nordic companies. Depth in that company universe produces overlap across customers even with different products. Breadth produces unrelated one-off runs and no asset.
- **Weight investment by decay rate.** Company-level and source-level knowledge decays slowly and is shared; person-level knowledge decays in months and is per seller. Build the company graph and the source graph as durable assets; build person knowledge as a re-check capability.

## The honest moat assessment

Investors will press here, and a rehearsed answer beats a defensive one.

**What is genuinely defensible:**
- The seller model plus outcome history, per customer, once a few searches and a few dozen outcomes are in it. Switching costs are real and honest — the customer would be re-teaching a competitor their business.
- The company graph and source intelligence for the Nordic market, once dense.
- Accumulated evaluation and outcome data — knowing which strategies actually produce meetings is a measurement asset a well-funded newcomer cannot instantly copy.
- The compliance posture: doing person data properly is slower to build. It matters less to a five-person sales team directly than to the companies they sell *to*, to the team tier, and to surviving the enforcement that will eventually reach the scrapers.

**What is weaker than it looks:**
- *Multi-agent orchestration* itself. It is engineering, not moat; the frameworks are commoditising fast.
- *Coverage of public data.* Public is public. Anyone can read a company website; our advantage is knowing which page to read and how to verify it.
- *The "AI SDR" feature set.* Drafts, sequences, reminders — every competitor has them. They are table stakes for retention, not differentiation.
- *Early-stage compounding.* With low volume the flywheel barely turns. The first 18 months are defended by focus and execution speed, not by accumulated data. Say this plainly.

**The real early moat is the wedge.** Being the best in the world at finding the right person at a Swedish company for a small seller — and having customers who say so — is what buys the time for the data assets to accumulate.

## Strategic risks, and the posture on each

| Risk | Posture |
|---|---|
| **Foundation models absorb this** | Models improve reasoning; they don't hold consented access, learn a seller's outcomes, carry source knowledge, or take accountability for a wrong claim on a call. Our layer is understanding, access, verification and learning. Real, but the credible answer is domain depth, not architecture. |
| **LinkedIn tightens access or terms** | Design from day one to find people from public evidence — websites, press, filings, registers, event pages — and use profiles only to confirm, within terms; from Phase 2, the seller's own consented account. Never depend on any single professional network. |
| **Personal-data enforcement** | Treat GDPR as a differentiator. Lawful basis recorded per field; public professional data only; retention and erasure enforced in code (`03`, constraint 8). A clean answer survives the enforcement that will eventually hit the scrapers and wins the team-tier customers who have a legal function. |
| **Data providers close access or price us out** | Make providers components. Prioritise the seller-connected tier (Phase 2) so the seller's own subscriptions and accounts do the work. Never build a business on a single source. |
| **Quality/trust failure** | One confidently-wrong job title on a call costs more trust than ten honest "unverified" flags earn. Bias the system toward declared uncertainty. |
| **Cost per lead doesn't fall** | Instrument from customer one. If it doesn't fall, the business is different than described — better to learn that in month six than year three. |
| **Small-team churn** | The pipeline and the seller model are the retention. If customers use the search and abandon the suite, we are a list vendor with extra steps — E4 in `08` tests this early. |
| **Scope dilution** | The engine is general; the company must not be. One wedge until it's won. |

## Seller → team → stack

The intended path, stated as three customer sentences:

**Today** — a seller: *"Find me the people I should be talking to, and help me follow up."*
**Tomorrow** — a team: *"Give us one scout that knows all of our sellers' markets, and tell us what's working."*
**Eventually** — an application or agent: *"Find and qualify B2B contacts against this goal."*

**Sequencing discipline:** each step funds and de-risks the next. The seller produces revenue and, more importantly, the seller model and outcome data. The team tier is credible once one seller's pipeline demonstrably outperforms their old process. The API is only credible once goals complete without hand-holding. Infrastructure ambitions stated too early read as a lack of focus.

## The vision, and how to hold it

Every seller should have what only the best-resourced teams have today. The mission, from `01`:

> Give every seller a scout that understands their business, knows where to look, finds the right person, checks the facts, and remembers what worked.

Hold the vision at the end, not the beginning. Open with the concrete problem and the wedge; earn the right to the big frame by the last slide. A pitch that leads with "AI sales agent" and has no customer sounds like every other deck in 2026. A pitch that leads with a specific, expensive, recurring research problem in one market — and *ends* with the frame — sounds like a company.