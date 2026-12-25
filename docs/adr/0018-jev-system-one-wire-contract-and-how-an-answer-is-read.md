# ADR-0018 — Jev (TypeSafe System One) is asked by its published contract, and a probability is read as yes, no or unsure

**Status:** Accepted (2026-10-04) — corrects the Jev integration that landed 2026-10-03 without a record. **Not calibrated:** the thresholds below are the vendor's own example values, not measured on Phiuto's data.
**Decided:** 2026-10-04

> **Update 2026-12-25:** `qualify.composite_company_evaluation` (under "Not decided here") and `signals.score_regulatory_urgency`, listed
> below as having no production caller, are removed: nothing called them.

**Review trigger:** the first live run with `TYPESAFE_API_KEY` set. Every Jev decision is emitted (`Ctx.emit_jev`: seam, target, verdict, probability), so the first run is also the first data to calibrate on; move `jev.YES`/`jev.NO` from it, and only then.

## Context

Jev answers typed questions — a **Noul** (the probability a statement is true), a **Choice** (one of named options) or a **Score** (a position on an ordered rubric) — for $0.042 per million input tokens with free output, in tens to hundreds of milliseconds. At that price it can stand in front of every fetch and every model call. It was wired into eight places on 2026-10-03 (`qualify`, `signals`, `research`, `discover`, `people`, `deliver`, `resolve`, `engine`) against a client written from a summary. Reading TypeSafe's published documentation on 2026-10-04 (`docs.typesafe.ai`, `llms.txt`) and the code against it found:

1. **The client sent fields the API does not know.** A Choice carries `criteria` (a map of option → description) and a Score `criteria` (an ordered list); the client sent `options` and `levels`. The API answers 422 to a malformed question, every caller fails open by design, and so every Choice and Score — person-role classification, signal urgency, route calibration — silently ran without Jev. Nothing logged it above a warning that named only the exception.
2. **A probability was read as a verdict.** Hard-coded cut-offs (0.15, 0.20, 0.25, 0.70) turned a Noul straight into reject, refute or accept. The docs read it the other way: "a value near 0.5 means the model gives yes and no similar probability", the threshold belongs in code, and a middle band goes to a stronger check.
3. **Three shortcuts changed what the pipeline believes.** A list query's results were triaged as "is this an operating business rather than a directory?", which threw away the list pages the query asked for. A criterion a model had said *failed* was turned into a *pass* by a sentence that merely shared words with it, quoted on a verdict about text it was not part of. A claim was called *refuted* on a probability read from a window of a long page, which skipped the model check and lost real signals.
4. **Smaller faults.** 529 (TypeSafe's "overloaded") was not retried; a slept backoff followed the last attempt; cost was estimated when the response states `usage.input_tokens`; a person's name went to TypeSafe inside the route-calibration state; and an outage cost every call three retries for the rest of the run.

## Decision

1. **One place writes the wire shape** — `jev.wire_question` — and it reads the old keys, so a caller written the old way still goes out correctly. `evaluate_nouls` asks several propositions of one state in one request (the docs' "speculative fan-out").
2. **A Noul is read as `decide(p)`: yes at `jev.YES` (0.80), no at `jev.NO` (0.20), otherwise unsure** — and *unsure gets the check Phiuto had before Jev*, never a guess.
Two cut-offs are deliberate exceptions to `decide`, named and not hidden: `jev.REJECT` (0.15, stricter than NO) rejects a *company* outright in `qualify.assess_company`'s operating-company screen, because a wrong reject loses a lead for good; and `research`'s news pre-screen drops a page at a clear no, but never the pages the owner search found (they are read for who holds a role, not for a business event, and ADR-0013's corroboration rests on them).

3. **Jev confirms; it does not refute.** `proposition.supported_sentence` finds the few sentences that overlap a claim (`htmltext.best_sentences`) and asks Jev about **each on its own**. Only a clear yes returns a sentence, quoted verbatim and grounded. Anything else returns nothing and the caller runs its model check. Consequences: a signal claim is never `refuted` by Jev (the model's no still refutes); a criterion is recovered **only from a `pass`** the model could not quote — a `fail` stays undecidable.
4. **A list query is never triaged** as a company search. Jev instead *orders* a wave's candidate list pages by how likely each is to be a list of companies, before the few the wave may mine are fetched (`adaptive.rank_list_pages`; ADR-0019).
5. **The client protects the run.** Retries cover 429, 5xx and 529, waiting `Retry-After` up to two seconds (a longer ask is retried at two — a deliberate bound on how long one company's task waits) and not sleeping after the last attempt; a 200 that is not JSON counts as a failed request; a 401/403 stops all further requests; five requests in a row that failed after every retry open the circuit for the run; a 422 is our fault, is raised once and never retried; cost is booked from `usage`.
6. **A person's name is not sent.** The route-calibration state names the contact's role and the *kind and strength* of each signal, never its words; a leadership change's urgency is scored as "a leadership change was reported" and not its summary (a leadership change IS a person); a drafted opener or angle is judged for its voice with the contact's name replaced by `[name]`.
7. **The seller is told.** The plan's storage line names TypeSafe as a recipient of page text when Jev is on.

## What goes to TypeSafe

Page excerpts (clipped to a few thousand characters — a company's own pages, its news and press pages), search-result titles, addresses and snippets, company names and domains, a criterion's or claim's text, a contact's **title**, a signal's summary (a leadership change is sent as its kind), a lead summary (company name, domain, description, the three dials, the contact's role, the kind and strength of up to three signals), and a drafted approach's angle and opener with the contact's name redacted. Never a person's name by design — though a company's own page, a signal summary other than a leadership change, or a search snippet can still print one inside text sent whole. Company pages can print staff names inside an excerpt; excluding them would mean parsing every page for names before sending it, which is not done. TypeSafe is therefore a sub-processor of whatever personal data a company's own pages publish. **Its terms, retention and a data-processing agreement have not been read or signed, and the sub-processor disclosure in the privacy notice has not been written** — both are the operator's to do before a client's data goes through it (`.env.example` says so beside the key).

## Not decided here

* **Calibration.** No labelled outcome exists. `YES`/`NO` are the docs' example values.
* **Route calibration overrides a deterministic route.** `deliver.calibrate_lead_route` lets a Choice at confidence ≥ 0.65 replace the route the three dials computed. That is a text classifier moving a decision the rest of the engine takes from enforced rules; it is left as built and flagged. It cannot raise `automation_allowed`.
* **Three functions have no production caller** — `qualify.composite_company_evaluation`, `resolve.resolve_corporate_entity`, `signals.score_regulatory_urgency` — only tests. They now send correct questions through `wire_question`; whether to wire or delete them is a product question.
* **`resolve_corporate_entity` fails open to certainty** (`confidence=1.0`) when Jev is off. Unused today; fix with its first caller.

## Alternatives considered

**Leave Jev out.** Everything it does, a model can do; at a hundred times the price and ten times the latency. It lost because the pre-filtering role is exactly where price and latency decide.

**Raise the thresholds instead of adding "unsure".** A single higher cut-off still turns a probability into a verdict. The cost of a wrong reject here is a lost lead and of a wrong accept a false claim; the middle band exists to send both to something that reads the page.

**Use TypeSafe's Python SDK.** One more dependency (a HARD STOP path, ADR-0001/0008) for an HTTP call httpx already makes.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/jev.py`](../../backend/phiuto/jev.py) | The wire shape, `decide`, retries, the circuit, billing from `usage` |
| [`../../backend/phiuto/proposition.py`](../../backend/phiuto/proposition.py) | One sentence, judged alone — the only way Jev's yes becomes a quote |
| [`../../backend/phiuto/qualify.py`](../../backend/phiuto/qualify.py), [`signals.py`](../../backend/phiuto/signals.py), [`research.py`](../../backend/phiuto/research.py), [`discover.py`](../../backend/phiuto/discover.py) | The callers, each reading an answer by the rules above |
| [`../../backend/tests/test_jev_contract.py`](../../backend/tests/test_jev_contract.py) | The wire shape and each rule, checked to fail with its fix removed |
| [`0010-cost-ordered-discovery-ladder.md`](0010-cost-ordered-discovery-ladder.md) | "A lead to fetch, never a fact" — the rule Jev's answers are held to |
