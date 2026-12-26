# ADR-0013 — A licensed people-data provider is a lead source for the person rung, below the company's own pages and above the exploration agent

**Status:** Accepted in principle (founder, 2026-10-04) — **built, and inert by default: no run changes unless an operator names a provider *and* holds its token** (`PHIUTO_PEOPLE_PROVIDER=treg` and `TREG_TOKEN`). The treg adapter was written from treg's own published catalog (`GET /catalog/endpoints/treg.people.search`, `/llms.txt`, read 2026-10-04) and has **never made a live call** — there is no token in this repository. Before the first live run: `identity/01` is amended (see "Amendment this needs"), the mapping of treg's rows is checked against a real answer, and the documents listed under "Documents that say otherwise" are brought into line.
**Decided:** 2026-10-04

> **Update 2026-12-26:** decision 8: a lookup that failed after it may have been served (no answer, a 5xx, an answer
> that cannot be read) and states no charge is booked at what was held for it (`PHIUTO_TREG_MAX_COST_USD`, or five
> hits where that is more), not at one hit and not at nothing. A charge the provider states is read on an error answer
> too. A request that was never sent, or that a 4xx refused, books nothing.
**Review trigger:** the first live run with a provider wired. Everything below about *cost* and *yield* is the provider's published price list (about $0.009 per verified lead, and a miss is free on most providers but billed by some — a vendor and third-party claim, not read from the provider's own terms), not a measurement.

## Context

The person rung (`people.py`) finds who owns the problem from what the employer published: team, management and contact pages; then a bounded exploration of the site; then dated press. Its gate 3 is *observed, never derived* — a work address is kept only if a page we fetched prints it. That is honest and cheap, and it leaves a gap: many small companies publish no team page, and the exploration is the most expensive thing the rung does (a strong-model tool loop per company).

A licensed people-data provider already holds the answer for many of those companies — name, title and, often, a verified work address — for cents per hit — a miss is free on most providers and billed by some. The founder's ask (2026-10-04): use such a provider, because the pipeline has to find as many leads as it can for as little as it can; the data concerns people's working roles and is public in the professional sense.

## Decision

1. **A provider is one more source in the person ladder.** Order: the company's own pages → **the provider** → the exploration agent → press. It runs only for a company whose own pages named nobody, so a company the cheap rung answered is never paid for (tested).
2. **It is a seam, not a vendor.** `peoplesearch.PeopleSearch` is the protocol; `RunPeople` is the per-run guard (a cap of 25 lookups, a cache, a circuit breaker that opens after three failures, never raises). A provider is an adapter behind it, exactly as SearXNG sits behind `websearch.WebSearch`.
3. **What a provider says is a lead, never a fact** — the rule every source here keeps. It is held to gates in code (`people.find_via_broker`): a full name and a title, each one line and not addressed to a model; the erasure index, asked for the name as spelled and for its first and last word, failing closed (an outage is counted apart from an erasure); the same role selection as any person found on a page; a work address kept only when the provider says it verified it, it is on the company's own domain, it is not a role mailbox and it is **one plain mailbox** (a provider answers in free text); and a profile link only where `PHIUTO_LINKEDIN_LOOKUP` allows one.
4. **No phone number is ever kept.** `PersonHit` has no field for one, so an adapter has nowhere to put it.
5. **It is recorded and shown as what it is.** A new evidence kind, `broker`, always ungrounded, filed under the provider's bare host as its independence group. Press or another independent site naming the same person afterwards corroborates them. A page on the provider's own host does not, and neither does the LinkedIn profile a search finds — the provider's data most likely comes from it, so that is one source asked twice (`Engine._corroborated`). A company's own page never corroborates: corroboration is sought outside the company's domain. `compute_confidence` reads the person's **origin** (the first evidence), so a provider-reported person keeps the lowest dial after corroboration (0.40, +0.20 corroborated, +0.08 = 0.68, against 0.62 on the company's own site before the same adjustments and 0.50 for press) and the lead's basis line names the provider. The dossier, the exports, the why-line and the approach prompt say "reported by a people-data provider" and never "published by the employer"; the lead carries a note to confirm the role; a provider-only lead stays under the automation floor.
6. **The plan the seller reads says so before anything runs.** The plan's "won't attempt" list used to say *"Purchased or licensed contact data"*. With a provider wired that sentence is false, so it is withdrawn for that run, and the personal-data disclosure names the provider, says what is sent to it (the company name and the role searched for) and what is kept.
7. **Never in a public scout.** The rung is skipped whenever the run collects no names or is a visitor's scout (`Settings.people` false, `Settings.visitor` true), and the run's budget being spent also stops it.
8. **The spend is on the run's meter, misses included.** What the provider states it charged is booked as the `people.broker` line for every answered lookup — treg's catalog says it bills "the child that served AND every child tried before it that bills a miss (14 of 23 do)" — so the run's ceiling bounds it. The operator's price per hit applies only where a provider states nothing. A run's worst case is `PHIUTO_PEOPLE_LOOKUP_CAP` × `PHIUTO_TREG_MAX_COST_USD` (25 × $0.10 = $2.50 by default); in hosted mode that is per run, multiplied by however many runs a day the deployment allows.

## Scope: what "public" covers here, and what it does not

The founder's wording was "LinkedIn, any website, or public Swedish information". This ADR covers a **provider's answer**. It does not add:

* **Fetching LinkedIn.** The gateway's deny-list and robots.txt rules are unchanged; a profile link a provider returns is kept as a link for the seller and never opened.
* **Reading the Swedish register for people.** `registers_se.py` ignores officers by design (ADR-0010, "Personal data"); using them is a separate decision.
* **A basis in law.** *Publicly available* does not remove the duties that come with personal data: the lawful basis has to be documented (legitimate interest, balanced against the person's interests), the people have to be told where their data came from (GDPR Art. 14, with its exceptions), and an erasure request has to hold — the erasure index already does for everything stored. The plan text records legitimate interest for B2B roles, as it already does for names read from a team page. A written balancing test and the notice wording are the operator's to settle before the first live run; they are not decided here.

## Amendment this needs

`identity/01` currently says Phiuto is "**Not a contact database**", "**Not a scraper of private data** … nothing that breaches a platform's terms", and works from "public professional information only". A provider that aggregates profile and contact data is closer to the first than to anything else the pipeline reads, and its own upstream sources may not meet the second. **This ADR does not edit `identity/01`; the founder does.** Wording that would keep it true: *"Phiuto may, at the operator's choice, ask a licensed people-data provider for the name and work role of the person who owns a problem at a company whose own pages name nobody. What it returns is a lead to confirm, marked as provider-reported, and never a phone number or a private address."* Until that is decided, leave no provider wired.

## Not built

* **A wrong-company answer from a title-only provider.** treg falls through, after the company-scoped providers miss, to providers that take a title alone (`wiza`, `lusha`) and drops the company. Those two are excluded from the route, and a row served by any provider with no company filter is kept only if it states the company's domain itself (`treg._NOT_COMPANY_SCOPED`, a snapshot of the catalog's routing plan on 2026-10-04 — a provider treg adds later is not in it).
* **A live check of the treg adapter.** It was written from treg's published catalog and tested on synthetic rows (`tests/test_treg.py`). treg's rows are the underlying providers' own and their shapes differ; the mapping reads each field under every spelling known to be used and drops a row that carries no name and title. No token has been used, so what treg really returns for a Swedish company is unknown until the first live call. The adapter sends one title (treg matches one) and matches the persona's others locally; asks for at most five rows; and sets a per-call cost ceiling (`PHIUTO_TREG_MAX_COST_USD`, default $0.10 — treg's own default is $1). What was charged is taken from treg's `X-Treg-Cost-Micro` header or the routed answer's `_treg.charged_micro` (micro-USD), not estimated.
* **Verifying an address with treg's own verify endpoint.** treg says a found contact "is the provider's best match" and "verify before you send". A search row's address is kept only if the row itself says it was verified; an address treg could find for a named person (`treg.people.email.find`) or verify (`treg.people.email.verify`, about $0.003) is a second, paid call this build does not make.
* **Provenance rows for the lookup.** A provider's answer is recorded on the lead (its evidence) and on the cost line; it does not file `sources` rows per person, because a row would hold a person's name outside the lead and outside the erasure path's reach for the explorer's public view. Revisit if the explorer needs it.
* **Corroboration independent of the provider's whole upstream.** The LinkedIn profile and the provider's own host are excluded; any other site that copies the same provider data would still count as a second source. Rare, and the dial still names the provider.
* **A guarantee stronger than the erasure index's.** "A person erased once never comes back" is a match on the person's name and employer, exact on the folded name, with the first-and-last-word spelling also asked. A provider that spells a name differently again (a nickname, a transliteration) can return the same person; the erasure request names the person, and the index is what holds it.

## Documents that say otherwise

These state or imply "no purchased or licensed data" or "only what the employer published" and will be untrue at the first live run. They are not edited here — each is a positioning or legal statement that belongs with the `identity/01` amendment: `identity/00-README.md` (line 57), `identity/02-product.md` (147), `identity/08-north-star.md` (25); `docs/legal/E6-legitimate-interest-assessment.DRAFT.md` (55, 138, 175, 362) and `docs/legal/privacy-notice.DRAFT.md` (154) — the last two matter most, since a provider is a new source of personal data and a new recipient of company names; and `backend/README.md` (309, "Won't do" list), partly updated. The CSV column `profile_link_seen_in_search` keeps its name (renaming a schema breaks a spreadsheet built on it) but holds a provider's link for a provider-reported person.

## Alternatives considered

**Do not integrate.** Zero personal-data surface and the cleanest `identity/01`. It lost on the ask: the exploration agent is the rung's largest cost and still leaves many companies company-only.

**Use the provider's emails and phones as it returns them.** More reachable leads. Lost on phones outright (private by nature, `identity/01`) and on emails for the unverified and off-domain ones: an address the company's own domain does not own is nobody's work address.

**Run the provider first, before the company's own pages.** Simpler ordering. Lost because the company's own page is free and *grounded*; paying for a person the site already names is the waste the ladder exists to prevent.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/peoplesearch.py`](../../backend/phiuto/peoplesearch.py) | The protocol, the hit shape (no phone), the per-run guard |
| [`../../backend/phiuto/people.py`](../../backend/phiuto/people.py) | `find_via_broker` — the gates; `BROKER_NOTE` |
| [`../../backend/phiuto/engine.py`](../../backend/phiuto/engine.py) | Where the rung sits: after the company's pages, before the exploration |
| [`../../backend/phiuto/deliver.py`](../../backend/phiuto/deliver.py) | The provider-only dial and its basis line |
| [`../../backend/phiuto/plan.py`](../../backend/phiuto/plan.py) | The disclosure the seller reads first |
| [`../../backend/tests/test_peoplesearch.py`](../../backend/tests/test_peoplesearch.py) | Each gate, checked to fail with it removed |
| [`0010-cost-ordered-discovery-ladder.md`](0010-cost-ordered-discovery-ladder.md) | The ladder this extends, and the "lead, never a fact" rule |
| [`../../identity/01-identity.md`](../../identity/01-identity.md) | The positioning this needs amended |
