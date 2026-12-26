# ADR-0031 — Rules the seller states and lessons a run learns are kept apart, and a lesson is a proposal until the seller accepts it

**Status:** Accepted (2026-12-25) — built and tested offline. No rule has been proposed from a real seller's marks, and none has been run against a live model or live search.
**Decided:** 2026-12-25
**Review trigger:** a rule that would have to hold a person or free text; a wish to switch rules on by itself; or a workspace with thirty judged companies, when the previews start to mean something and the thresholds can be checked against them.

> **Update 2026-12-25:** Three rules below are narrower than written. A country rule counts only marks made in a run
> whose goal is still on file, names only places the geo table reads, looked outside that country and did not ask for
> a part of it alone; a swept or unreadable search proposes nothing. The preview counts "already a customer" among
> the companies marked well. A title the seller asks for on a run is still approached on that run. A head count
> written in thousands and a region written as a country are read as unknown, so no rule acts on them.

> **Update 2026-12-25:** A sector or size rule, like a country rule, counts only marks made in a run whose goal is still
> on file, and does not take away what that run asked for: no rule skips a sector the run searched for, and no size rule
> takes every size of a band the seller chose or their site states (a band the run only inferred can be corrected by
> marks). A rule that is already on still applies to a run that asks for it, and the plan says so. A company is never
> counted as its own competitor. A continuation puts the rules that are on to the leads it carries, as a new run would.

> **Update 2026-12-25:** What was said the other way now counts. A skip or title rule is proposed only while the marks
> against that value outnumber the marks for it (the companies, or contacts, it would turn away that the seller judged
> fitting, "already a customer" included), and a search angle only while the good matches of a sector outnumber its
> "wrong sector" marks. No size or country rule is offered that, with the rules already on, would leave no size band or
> no searched country, and no search angle for companies a skip rule turns away; a run leaves such an angle out and says so.
> A later "contacted" or "lost" on the same lead takes no judgement back, here, in a run's lessons, in the source history
> and in the evaluation kit (`marks.judgements`). A rule shows as its evidence only the marks that still stand, a rule
> that is on has its preview counted again, and the rules page brings the proposals up to date when it is opened.
> A competitor, typed or switched on, is now also left out of the run by name, as one read from the site is, so the
> `competitor` rule no longer turns nobody away. A register file's note ("SNI … class match (file of …)") was once kept
> as a Swedish company's sector: it is a note now, and a rule already made from one matches nothing and can be switched
> off. A proposal is worked out outside the write transaction and written only if no mark, erasure or decision arrived
> meanwhile, else worked out again inside it. "Not built" below is wrong about priors: which sources found companies that
> were later marked a bad fit does lower those sources for later runs (ADR-0029, `history.source_history`).

> **Update 2026-12-26:** a rule belongs to one website. Marks were read for the workspace as a whole, so in a workspace
> that scouts for two websites the rules learned from the first also turned away what the second looks for (in a
> simulation of 15 runs each, 171 of its own good companies, against 9 with a workspace of its own). Marks, previews and
> rules are now read one website at a time (`Store.run_sites`), a run works under the rules of its own website, and the
> Learned tab shows those of the run's. The website is kept in the rule's stored value and identity, so no column was
> added. A rule made before this names no website: it stays as it was approved, for every run. A search for more
> companies of a kind (`lookalike_seed`) is offered only while the good ones of that kind outnumber all the bad ones,
> no longer only those marked "wrong sector".

## Context

A seller marks leads (ADR-0024), and apart from skipping the companies already known, the marks changed nothing about the next search. A seller who said "too big" three times was offered a fourth company of the same size. Changing the search behind their back would be worse: they could not tell why a result differed, or put it back.

## Decision

1. **Code proposes, from the marks alone.** No model is asked. A proposal is recomputed when a mark is made or taken back and when a run ends. Each company counts once, by the newest mark that says whether it fits: a later "contacted" says nothing about that. Wrong-person marks count by their job title.

   | Kind | Proposed from | Needs | What it does once on |
   |---|---|---|---|
   | `disqualifier` | `bad_fit` with `wrong_sector`, `too_small`, `too_big` or `wrong_geo`, sharing a sector, a size band or a country | 3 companies | a "not for" line in the goal, and a check in code on the facts on file |
   | `persona_title` | `wrong_person` on contacts with the same job title | 3 companies | the title leaves the titles searched for; a colleague who suits is put first |
   | `lookalike_seed` | `meeting`, `opportunity` or `won` sharing a sector | 3 companies | one search angle for companies like them, at most 2 in a run |
   | `competitor` | `bad_fit` because a competitor | 1 mark: it is the seller's own statement about that company | the name joins the goal's competitors |

   A size bound comes from the band (too small at 10-49 means fewer than 50; too big there means 10 or more). The band that gives no bound proposes nothing. No country rule is proposed when the runs behind the marks searched that country only.

2. **The seller switches it on or off, and nobody else.** `proposed`, `active` or `retired`. A dismissed or switched-off rule is not proposed again; it can be switched on. A proposal the marks no longer support is withdrawn.

3. **A proposal shows what it would have done.** The companies the newest 50 finished runs delivered, and the companies marked, are replayed in code: how many the rule touches, how many of those were marked as wrong, and, named one by one, how many were marked well. Below 30 judged companies it says it is too few to tell. The number mirrors the evaluation ratchet's minimum (ADR-0028); nothing at run time imports the evaluation code.

4. **A rule reaches a run through the places a run already has.** Only the compiled goal and the first wave's search angles change. The run's stored options and the playbook key made from them stay as the seller wrote them, so what they stated and what was learned stay apart. A disqualifier's line goes after the goal's own "not for" lines. A goal tests four such lines: a rule takes a free one, or the place of one the model only inferred, never of one that was stated; without room it is checked against the facts alone, and the plan says so.

5. **Every effect is said.** The goal lists the rules it ran under. A company a rule turned away is marked `rule` in the rejected set, "Skipped because of your rule", and the gap report counts it apart from the criteria (`skipped_rules`, left out when none). A finished run lists what it skipped as known, the rules it ran under, the criteria that turned away most and where its companies came from.

6. **One workspace, never a visitor.** A public scout neither proposes nor reads a rule, and no route of it is under `/api/public/`. `PHIUTO_RULES=0` proposes and applies nothing.

## Personal data

The `rules` table holds closed fields: reason codes, size bands, country codes, a screened sector label or job title, a company's domain and name, mark ids and counts. A title that carries a name, a company's name or "at …" is not proposed, nor a competitor that reads as a person trading under their own name. The table is kept until the workspace goes (`standing`), is in the owner's download, and an erasure removes a rule that would name the person or is about a company that is the person.

An erasure is followed through everything a rule wrote:

- A proposal is read and written in one transaction, so one worked out before an erasure cannot be written back after it. A competitor's name is taken from the company memory, which an erasure cleans before it reaches the stored runs.
- A competitor's name joins the goal of each run it applies to, and the pass over stored runs does not rewrite goals. The `rules` hook takes the name out of every goal a rule wrote into.
- The run's events are not rewritten by any erasure, so the goal's note about a competitor rule does not name the company.
- Rules are read again after the plan pause, which can last hours, before an edited plan is compiled. An erasure in the instant between reading the rules and storing the goal is the gap left.

## Limits

- A sector rule matches the label exactly. A register's label is stable; a model's reading of a page can word the same sector two ways, and the second slips through.
- A company's country on file is the register's, else the one its site states, else its domain's ending, which is a weak fact for a rule to act on.
- A title rule changes who is put first only where the pages named a colleague. Alone, the contact stays and the lead says why.
- A lookalike angle is a paid search. It is used only when the free sources leave a shortfall, and not at all with paid search off.
- The preview replays delivered companies, not the ones a past run rejected, so it cannot show what a rule would have saved there.

## Not built

Switching a rule on automatically. Rules in free text. Ranking or priors learned from marks, not even in shadow. Pooling across workspaces. A rule that excludes one company: the company memory already does that.

## Alternatives considered

**Let a model read the marks and write the rules.** It would find patterns closed fields cannot, and put unsourced words into a search brief and onto the screen. The evidence behind a rule would be the model's say-so.

**Apply what the marks show and report it afterwards.** Fewer presses, and a result that changed without being asked to. Three marks are too thin for that.

**Write rules into the run's options.** One path fewer, but the stored options would no longer be what the seller typed, the playbook would be derived again for each rule, and the lines could not be ordered after the goal's own.

## Key files

`backend/phiuto/rules.py`, `backend/phiuto/api/rules.py`, `backend/phiuto/tables.py` (the `rules` entry), the call sites in `engine.py`, `marks.py` and `deliver.py`, `backend/phiuto/ui/run.js` (the Learned tab), `backend/tests/test_rules.py`.
