# 01 — Identity

**v2.2 — 2026-09-09.** Rewritten 2026-09-08 for the sales pivot; coherence pass same day (v2.1). v2.2: the seller-supplied (processor) data flow named in "what we are not". Locked as the v2 baseline.** Every worked lead count in this doc is *illustrative*.

## What Phiuto is

**Phiuto is a goal-driven multi-agent system for B2B sales — from finding the right leads to closing the loop on them.**

You tell it what you sell, who you sell to, and what "a good lead" looks like for you. A scouting agent interviews you until it actually understands that — surfacing its assumptions instead of guessing — and proposes a search plan you can edit. Then a swarm of agents executes the plan across public data: company registers, websites, news, hiring pages, filings, and publicly visible professional profiles to confirm who holds which role. It measures what it found against your goal, changes approach when it falls short, and keeps going until the goal is reached or it can honestly say why it can't be. It returns leads with the context needed to act on them — the person, their team, what they seem to be working on, how your competitors show up for them — with provenance on every claim. And it stays with you afterwards: follow-up, tracking, and learning which kinds of leads actually turn into meetings for *you*.

**Current focus (decided 2026-09-08):** the engine is general; the company is not. The wedge is **small B2B sales teams in Sweden, in any sector — software, services, industrial, materials.** Every ambiguous product or go-to-market decision resolves in favour of this wedge until it is won. See `08-north-star.md`.

## Positioning statements

Use these in order of formality. Do not invent new variants.

**One line (default):**
> Phiuto turns a sales goal into qualified leads — and the context to close them. You describe what you sell and who you sell to; our agents work out how to find them.

**One line (investor shorthand):**
> A scouting team for every seller.

**Two lines (tagline, all surfaces):**
> You focus on the conversation.
> We focus on finding the right people to have it with.

**The sentence to leave behind (decks, memos, the README):**
> A database executes a filter. Phiuto pursues a goal.

**Mission (one sentence, used in `05`, `07` and `08` verbatim):**
> Give every seller a scout that understands their business, knows where to look, finds the right person, checks the facts, and remembers what worked.

**Elevator (30 seconds):**
> Every B2B seller spends most of the week not selling: building lists, guessing at who the right person is, reading company pages, checking whether a lead is even relevant. The tools that exist are databases with filters — you still do the thinking. Phiuto starts from the other end. You tell it what you sell and who buys it; it asks the questions a good sales researcher would ask, proposes a plan, and then its agents go and find the leads across public data, checking their own work against the goal and changing approach when a strategy runs dry. You get a pipeline of people worth talking to, with the reasons why and the sources behind each one — and Phiuto keeps tracking what happens next, so the next search is better than the last.

### A note on "a scouting team for every seller"

It lands in a room because sellers know what a good SDR or researcher costs and how rarely they have one. It is also a claim to be careful with: we are replacing the *research* a scout does, not the relationship a seller builds. Use it as a framing device on the title and vision slides; pair it with the concrete one-liner in writing.

## The core distinction

This is the single idea Phiuto is built on, unchanged by the pivot:

| Filter-driven prospecting | Goal-driven scouting (Phiuto) |
|---|---|
| You pick filters on a pre-built database | You state a goal; the system works out what evidence would satisfy it |
| The list is whatever matched the filters | The list is measured against explicit completion criteria |
| Stops when the export is done | Stops when the goal is satisfied — or is shown to be unattainable at a stated cost |
| Failure = an empty or noisy export | Failure = an unmet criterion, which triggers a new strategy |
| Unit of work: the record | Unit of work: the completed goal |
| The seller does the qualification | The system qualifies, with evidence, and says what it could not verify |

> Goal completion — not the number of records, searches or agents — is the fundamental unit of execution.

## What Phiuto is *not*

Being precise here prevents the most common misreadings.

- **Not a contact database.** We don't sell a pre-built list with a search box. We find, for your goal, the people who fit — and show our work.
- **Not an "AI SDR" or outreach cannon.** Phiuto does not blast sequences. It prepares the conversation; the seller decides to have it. Anything that sends on the seller's behalf is opt-in, reviewed, and rate-limited by design.
- **Not a workflow builder.** No canvas of nodes for the user to wire up. The plan is proposed by the system and edited by the user, not authored from scratch.
- **Not a scraper of private data.** Nothing from behind Phiuto's own logins, nothing a person has not made publicly and professionally visible, nothing that breaches a platform's terms. What the seller uploads from their own records is a separate flow: Phiuto handles it as their processor, under their basis, isolated to their tenant. The seller's own accounts are used only as explicitly consented, scoped connections. Compliance is a positioning asset, not a constraint we resent.
- **Not a general-purpose agent.** Phiuto does one job: find, qualify and keep track of the people a seller should be talking to.
- **Not a model company.** The model is a component. The intelligence is in understanding the seller, source knowledge, strategy selection and evaluation.
- **Not a replacement for the seller.** Phiuto assembles and verifies the context; the human has the conversation.

## Operating principles

These should be visible in the product, not just in the deck.

1. **The objective is the contract.** Every search is translated into measurable completion criteria before work begins — how many leads, fitting which profile, with what evidence. If we can't state what "done" means, we don't start.
2. **Ask, don't assume.** The scouting agent surfaces every assumption it is making about the seller's offer, target, persona and competitors, and asks when the answer changes the plan. Silent guessing is the failure mode we exist to remove.
3. **The plan is the seller's.** Phiuto proposes; the seller edits and approves. What will be searched, where, at what cost, and what won't be attempted is visible before anything runs.
4. **Cheapest reliable path first.** Knowledge we already hold → open registers and public web → search → the seller's own connected tools (CRM, inbox, network account with consent) → paid data. Escalate only when the goal requires it.
5. **Uncertainty is a first-class output.** We report confidence, coverage and freshness, and we say which claims about a person or company remain unverified.
6. **Provenance always.** Every material claim about a lead traces to a source and a retrieval time. A seller should never be embarrassed on a call by something we said.
7. **Failing honestly beats succeeding vaguely.** "Found 34 of 50; 16 fit the company profile but no decision-maker is publicly identifiable; here's what it would take" (illustrative) is a better product than a padded list.
8. **Respect for the person on the other end.** Data minimisation, lawful basis, public professional information only, erasure on request. The lead is a person, not a row.
9. **Every run teaches the system — and the seller.** What worked, what didn't, which leads became meetings. A run that produces no reusable knowledge is a run we ran badly.

## Voice and tone

- Plain, declarative, specific. Short sentences. Concrete nouns.
- Numbers over adjectives. "41 leads, 38 verified decision-makers, 3 flagged" (illustrative) beats "high-quality, enriched leads."
- No AI hype vocabulary — avoid "revolutionary," "seamless," "unleash," "supercharge," "10×."
- No sales-bro vocabulary either — no "crush your quota," no "pipeline on autopilot."
- Say what the system does *not* know. It is the most credible thing we can say to a seller who has been burned by bad data.
- Never imply access we don't have, data we haven't verified, or consent we haven't obtained.
- Every worked number in an example is labelled *illustrative* until it is measured.

## Naming and legal hygiene

- **Phiuto** — always capitalised, never "phiuto" or "PHIUTO" in body text (all-caps is acceptable in deck headers only).
- Refer to third-party platforms (LinkedIn, etc.) descriptively and only as sources of publicly visible professional information; never imply partnership or API access we do not have.
- Personal-data handling is part of the identity, not a footnote. See `03-architecture.md` (constraints) and `06-roadmap-and-open-questions.md` (legal).