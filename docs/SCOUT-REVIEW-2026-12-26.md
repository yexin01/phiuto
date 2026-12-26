# Scout review — 2026-12-26

A second look at everything the scout does: the work recorded in
[`SCOUT-REVIEW-2026-12-25.md`](SCOUT-REVIEW-2026-12-25.md) and what earlier sessions had built. For each session and each
feature it answers: is the idea right, was it built correctly, is it needed, and what was done about it. How the scout
runs and what each part is for is in the older record; where the two disagree, this one holds.

Later the same day the whole history was put into one straight line under the owner's account. The files did not change, the
commit numbers did: this record and the other documents give the new ones.

**Nothing in this record has been run live.** No keyed service was called, the product read no live site and no real
model was used. "Fixed" means that the fix is in the code and its test fails without it, not that it was seen working on
real companies.

**In short**

- Most ideas were right. Many were built with faults that the tests of the time did not show.
- Six rounds of review found 299 things: 24 critical, 125 major, 150 minor. All are fixed except those named in
  section 5.
- Five things were wrong, double or without effect, and are gone (section 4).
- What is left for you is in section 6: six parts that work but that nobody needs today, and three changes to protected
  files.

## 1. Session by session

| When, and by whom | What it brought | Right? | Needed? |
|---|---|---|---|
| September, no session named (`ab5f7b7` to `8a6ed59`) | The site, the safety tool, the design documents, the first demo of the engine | Yes | Yes |
| 4 October, no session named (`90742d8` to `959f687`) | The scout's pages, the example pages, a separate crawler for your own site, the memory of page layouts, a pipeline check | Partly | The scout's pages, yes. The crawler, the layout memory and the check were wrong or without effect and are gone. Some examples show things the engine does not do |
| 4 October, `f33b21a` | The core: understand the seller, plan, find, re-plan, deliver | Yes | Yes: this is the scout |
| 5 October, `396f900` | Wikipedia page search (PixelRAG) | No | No. Gone |
| 5 October, `6eb1309` | Jev as a second checker, planning each round from the last, a place for bought people data | Yes | Planning each round, yes. The other two are nice to have and off without a key |
| 10 October, no session named (`51dc498` to `cc15d3c`) | Stricter safety tool and automatic build, server set-up, the site's routes and design checks, "Ask Phiuto" | Mostly | All but "Ask Phiuto", which no page reaches. Some of its documents contradict the code |
| 12 October, `a12e9e0` to `a15f7e1` | Reading your whole page, Swedish annual reports, official size classes, OpenStreetMap, two job boards | Yes | Annual reports and job boards, yes. Size classes are nice to have. OpenStreetMap does the same job as Overture |
| 25 December, this session (111 commits) | Standing searches, memory of companies and marks, learned rules, continuing a run, Overture, the Google Maps check, paid search, the quality check, and much repair | Ideas mostly yes; many faults in the building | Mostly. Pricing from unit costs was wrong and is gone. This was the largest and newest part, and most of the faults below were in it |
| 26 December, this session (124 commits) | The fixes in this record | Each set was attacked by reviewers who had not written it; what the last of them found is in section 3 | Yes |

## 2. Feature by feature

"Needed" is about today's product: one seller, or a few clients, looking for companies in the Nordics and Europe.

### Running a search

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Two approvals (what you sell, then the plan) | Yes | Yes | Yes | Kept. Approving twice, late or after an edit behaved. |
| Rounds of searching, and planning the next round from the last | Yes | Partly | Yes | A round whose searches all failed was read as "the market is empty"; the first fix then took a round that needed no search for a failed one. It could pay for the same question twice. Fixed. |
| Researching the best candidates first | Yes | Yes | Yes | Correct in 24,000 random orders. Half of the code was never run and is gone. |
| Time and money limits | Yes | Mostly | Yes | People-data lookups could pass the money limit, one per company in progress, and so could the optional thorough search. A model that refused or went silent could end a search that another model would have finished. Fixed. |
| One lead per company group | Yes | No | Yes | Sister companies were counted toward the goal and then merged, so "the goal was met" was untrue. Fixed. |
| Second reading after a passing failure; second look for a missing fact | Yes | Partly | Nice to have | Companies read twice were counted twice; a rejected company got a paid second look. Fixed. |
| Continue a stopped run | Yes | Partly | Yes | It repeated paid questions, forgot marks, used today's limits, its counts did not add up, and a company you had named could go unanswered. Fixed. |
| Standing searches | Yes | No | Yes | They stopped at the first search that brought only known companies, so they soon found nothing new for ever. Fixed. |

### Finding companies

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Cheapest source first (registers, free search, paid search) | Yes | Partly | Yes | When a register could fill a round, nothing else was ever searched. Fixed. |
| Registers and Swedish company file | Yes | Partly | Yes | Ordinary spellings of a market opened no register; a bad weekly file could replace a good one; the size filter was claimed where it was not applied. Fixed. |
| Wikidata | Partly | No | Nice to have | Its old head counts decided a hard criterion. It is now a list of leads only. |
| More questions per country | Yes | Not in Sweden | Nice to have | Website look-ups used up their allowance there. Fixed. |
| Companies you name yourself | Yes | No | Yes | Dropped silently after the 25th, and all of them with paid search off; called "no website found" when our own search had failed or no search was left for them. Fixed. |
| Exclusions | Yes | Partly | Yes | Names in other alphabets, and one spelling of a domain, got through. Fixed. |
| OpenStreetMap and Overture places | Yes | Partly | One of the two | "Industry" anywhere in the plan searched for factories. Fixed. They do the same job: keep one after a real import. |
| Google Maps check on one lead | Doubtful | Yes | No | A plain link to a Google Maps search answers the same question without a key. Kept, switched off: yours to decide. |
| Swedish annual reports; SCB size classes | Yes | Mostly | Yes; nice to have | A half-finished import counted as complete. Fixed. |
| French register | Unproven | Never runs by default | Not today | About 1,480 lines, off. Yours to decide. |
| PixelRAG (Wikipedia page search) | No | No | No | Every result it could return was thrown away later. **Removed.** |
| Paid search (Linkup, Mojeek); people data (Treg) | Yes | Mostly | Nice to have | A lookup that failed after it may have been billed was not booked, and an address the provider called invalid was shown as verified. Fixed. |

### Reading sites

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| One door for every request, robots rules, waiting | Yes | Mostly | Yes | One text encoding turned a site's rules off; a site that redirects its rules to https was given up on. Fixed. |
| Browser rendering | Yes | Partly | Yes | An error page could replace a good page, and a page that reloads itself for ever was sometimes not read. Fixed. |
| Trying other addresses of a site | Yes | Too broad | Yes | It went round refusals. Fixed. |
| Remembering a page's layout | No | No | No | The second visit read only one of a page's staff grids. **Removed**, with what it had stored. |
| A separate crawler for your own site | No | Partly | No | A second way to fetch, with no size limit. **Removed**: the normal door does it. |

### Judging and explaining

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Quote-backed verdicts, "cannot tell" | Yes | Partly | Yes | A model's own sentence counted as a checked fact, and its reasons could state figures no page has; a company known only to be Swedish was a "probable fit". Fixed. |
| Ranking | Yes | No (when names are collected) | Yes | Weak leads could stand above strong ones. Fixed. |
| Company size you choose | Yes | No | Yes | It filtered nothing and said nothing, and a company far outside it could still be marked "work this week". Fixed. |
| Whom to contact | Yes | No | Yes | Titles matched by letters ("Factory Manager" for "CTO"), former staff, assistants, partners' staff, a namesake's e-mail. Fixed. |
| Reasons to get in touch | Yes | Partly | Yes | News about another company, old articles, bad news and news of no known kind counted, while most ordinary news of growth (a new office, a firm bought) went unseen. Fixed: growth counts only where the headline says that the company itself grew. About half of the freely worded headlines are still missed (section 5). |
| Draft messages and their fact check | Yes | Partly | Yes | It cut true sentences and passed some false figures. Fixed; it still checks figures only. |
| Rough market size | Doubtful | Counted "cannot tell" as a fit | Nice to have | Fixed. |
| Market studies (Reddit, Hacker News, statistics) | For the public page | Yes | Only there | Signed-in searches paid for studies no page showed. Now bought for public scouts only. |
| Jev as a second checker | Plausible | Yes | Not shown yet | Local only and never calibrated. Kept, off without a key. |
| Timeline of a company | No | Yes | No | It cannot change any decision. Off. Yours to decide. |

### Learning

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Marks as history; not delivering known companies | Yes | Partly | Yes | Taking a lead further wiped what you had said about it for every reader. Fixed. |
| Proposed rules | Yes, with your switch | Partly | Nice to have | Marks that said the opposite were ignored; for Swedish companies the "sector" was a note in the file, so one rule could skip all of them; and marks given for one of your websites made rules for another. Fixed: each website learns for itself. |
| Pricing estimates from earlier runs | Yes | Less accurate than what it replaced | No | **Removed**; the simpler correction from whole runs stays. |
| Starting with sources that paid before | Yes | Mostly | Nice to have | A list page with mostly known companies was thrown away, and one website's sources decided for another. Fixed. |
| Quality check for changes | Yes, as a tool for the operator | Partly | Nice to have | It could say "worse" about unchanged code. Fixed; a part of it that nothing read is gone. It has never judged real data. |

### Privacy, accounts, server

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Erasing a person | Yes | No | Yes | A short name destroyed other companies' data; erasing Anna Lind took Anna Lindberg too, and the first repair took Erika Berg for Erik Åberg; the name came back with the next search in another spelling; a name filed with a title erased nobody and reported success. Written again as one rule, used for what is stored and for what comes later. It took five rounds: each repair but the last had a serious fault of its own (section 3). |
| Accounts, separate workspaces, limits | Yes | Mostly | Once you have clients | One client's open pages, or downloads that nobody reads, could lock everyone out. Fixed. |
| Public scout with a link | Yes | Yes | Yes | Kept. |
| Refusing searches for people to hire | Yes | Partly | Yes | It stood at one entrance only, and it refused firms that sell recruiting tools. Fixed. |
| Local mode on your network (`PHIUTO_ALLOW_LAN`) | Doubtful | No | Nice to have | It never opened the app to a browser on another device, though the text said so. The text is right now. |
| Workspace download | Yes | Yes | Yes | It built everything in memory. Now written as it is read. |
| Booking links | Yes | No page to open | Not today | About 700 lines serve links that open nothing. Yours to decide. |
| "Ask Phiuto" (chat) | Unproven | Not connected | Not today | About 15,000 lines with tests, reached by no page. Yours to decide. |

### Site and repository

| Feature | Idea right? | Was it correct? | Needed? | What was wrong, and what was done |
|---|---|---|---|---|
| Public scout page, results, marks, "scout again" | Yes | Mostly | Yes | Companies that could not be settled were called "Strong fit"; a scout that failed said "no company fits"; the CSV lost routes and sources. Fixed. |
| Top-company box, "Opening message by role", tab-only triage | No | Yes | No | They repeat what is beside them. Yours to decide. |
| Example pages (`/demos`) | Yes | Shows things the engine does not do | Nice to have | A climate-reporting assessment and webhook settings exist only there. Yours to decide. |
| Safety tool, checks, automatic build | Yes | Mostly | Yes | One check tested only copies of the code written inside itself and could not fail. **Removed.** |

## 3. How it was reviewed

The reviewers were AI agents that had not written what they reviewed. Every finding was checked by running it before it was
fixed; the few that turned out wrong were dropped.

- **First round: by area.** Fifteen reviewers each took one part of the code, wrote programs that attack it, and
  reported only what those showed: 162 findings, of which 2 critical, 71 major, 89 minor. The two critical ones: one malformed
  text from a website could end a whole run, and erasing a short name destroyed other companies' data.
- **Second round: by flow.** After the fixes, ten reviews each followed one thing through all the code it touches: one run from
  end to end, one euro, one person's data, one claim about a company, one mark, one search, one request, one screen, and
  erasing a person twice more. They found 62 more: 12 critical, 18 major, 32 minor. Eleven of the critical ones were in erasing a
  person; the other let one request with a very long list of countries stop the whole server for as long as it was read.
- **Third round: the fixes of the second.** Four reviewers attacked only what had changed since, and a fifth pass read every
  sentence of the results page against what the engine had really found. 24 more: 1 critical (a name in an Indian script,
  or "van 't Hof", was accepted for erasure and then not found), 9 major, 14 minor.
- **Fourth round: the fixes of the third.** Two reviewers. 7 more, of which 2 critical, both in erasing: a number between
  a word and a name hid the name, and splitting words that run together took "MaryAnn Smith" for Ann Smith. The 5 major ones:
  names in Hebrew and Tibetan could no longer be filed, the news rules had lost ordinary headlines in three ways, and a
  competitor that a company's mail records name was called "not shown".
- **Fifth round: the fixes of the fourth.** Two reviewers again. 22 more: 2 critical (names such as "Minh Le" beside a
  footnote's number were lost again; erasing Paul Berg could take Paulina Berg along), 12 major, 8 minor.
- **Sixth round: the news rules once more.** One reviewer with 864 headlines of their own. 20 more: 4 critical (job losses were
  read as growth; "our new factory" was a reason whatever had happened to it; savings and lay-offs were read as a new
  product; one headline could keep the server busy for ever), 10 major, 6 minor. The last count, below, brought two more.
- **The last repair of erasing** had no new reviewer. The fifth round's own attacks were run again on it and on the version
  before it, and what it finds in stored text was compared with what it finds in text written later, on about 725,000
  pairs of a name and a text.
- **Found by comparing versions and by the last test runs, not by a reviewer.** The new way of finding a name had lost some
  that the old one found: beside a footnote's number, after "d'", or where a page runs two words together. A page with a
  million backslashes in it would have kept the server busy for minutes. And a page that reloads itself for ever was
  sometimes not read when the machine was busy. All repaired.
- **Repairs that were fitted to their own tests.** It happened with the news rules, three times. The first repair looked very
  good on headlines I had made up myself, and was worse than before on headlines from somebody who had not seen the rules.
  So 760 headlines in seven languages were written and labelled by agents that had not seen them, and half were only ever
  counted, never read. The second repair did well on those, and then took a customer's new factory or a shop's Sunday
  opening for the company's own growth: 151 of the 182 headlines a reviewer wrote to mislead it. The third is the one the
  sixth round took apart.
- **How good the news rules are now** was counted once on 420 new headlines, again from agents that had not seen the rules.
  Of the 98 that tell of growth they find 46, and nothing else is called growth; before this work they found 10. Of the 90
  they took for a reason of any kind, 2 were wrong: a contract that was lost, and a trade fair taken for a new product.
  Both are repaired.
- **What was tried.** Hundreds of made-up markets with random delays and failures; a failure put into every model call
  and every database write in turn; runs stopped at every step and continued; two servers on one database; a full disk;
  a database from before this work; clocks that jump; hostile page texts; names in a dozen languages.

## 4. What was removed

All of it can be brought back from the repository's history.

| What | Why |
|---|---|
| Wikipedia page search (PixelRAG) | Every result it could return was thrown away later in the run. |
| The memory of page layouts | A second visit read only one of a page's staff lists. |
| A separate crawler for your own site | A second way to fetch, without the size limits of the first. |
| Pricing estimates from earlier runs' unit costs | Less accurate than the simple correction it replaced, which stays. |
| One check script (`check-deep-pipeline-stress.mjs`) | It tested only copies of the code written inside itself, so it could not fail. |

## 5. What remains

**Do this once, after the upgrade:** file every erasure in your own log again (`backend/DEPLOY.md`, "Upgrades"). The rule for
recognising a name is new, and only the person who asked knows the name.

**Known limits**

- *Erasing a person.* A middle name, a nickname, an initial for a first name, and half of a double surname are other names:
  file each. A name with a slash or a spaced dash inside it ("Karin/Lindqvist") is not found. An address that runs a name
  together ("erikaberg@") does not say whose it is and goes for everybody it could be. Where a language writes "and" on to a
  name (Arabic, Hebrew), or writes no spaces at all (Chinese, Japanese) and the text around it is long, the name is not found.
- *Reasons to get in touch.* A date that stands only in the text of a page is not read, so such news stays undated and
  counts for less.
- *Standing searches* read again, each time, the companies that your rules or criteria turned away before.
- *Limits per day and month* do not count searches started from the command line (each has its own budget) or by visitors
  of the public page (they share a daily limit of their own).
- *Two rules about countries* can together leave no country to search. The plan says so before you approve it.
- *What the scout remembers about companies* is shared by all websites of one workspace; learned rules and sources are not.
- *A database that fails in the middle of a search* ends it. What was found by then is kept, and the search can be
  continued.
- *News* is sorted into kinds (funding, a new manager, a new factory, bad news) by words, in Swedish, Norwegian, Danish,
  Finnish, German, French and English. A headline counts as growth only when it says plainly that the company itself, or
  "we", grew, so about half of them are missed: in English 10 of 14, in Swedish 5 of 14. News without a kind, and news in
  another language, is shown but is never a reason to get in touch. Letting the model that reads each company's pages sort
  the headlines too would find more. That needs a test with a real key first.
- *Money.* A request that the network breaks off after it was sent is counted as spent, so the count can be a little too high.
- *Continuing a search.* Companies that were being read when it stopped are read, and paid for, again. When the last round of
  a search fails on our side, the search ends as an error, with the leads it had delivered kept.
- *The quality check* says "cannot tell", not "worse", about a change that wrongly turns good companies away.
- *With this upgrade.* Put the site online no later than the server: an older site tells visitors of a full server about a
  rate limit instead. The public page's CSV has other columns than before ("Role To Reach", "What To Do", "Evidence Page",
  "Your Note").

## 6. For you to decide

**Works, but nobody needs it today.** Keep, finish or remove?

| What | Size | Why it is a question |
|---|---|---|
| "Ask Phiuto", the chat | About 15,000 lines with its tests and screen | No page or route reaches it. |
| Booking links | About 700 lines | They point to `/scout/book`, a page that does not exist. |
| French company register | About 1,480 lines | Off by default; never shown to find better companies than the web search. |
| Company timeline | About 2,070 lines | Off by default, and nothing in a decision reads it. |
| Google Maps check | One button | A plain link to a Google Maps search answers the same question without a key or terms to accept. |
| OpenStreetMap and Overture | Two sources | They do the same job. Import Overture once for real, then keep the better one. |

**Changes to protected files.** Your rules ask for your yes first, so none of these is made.

| What | Why |
|---|---|
| Renew or act on the notes for `react` and `react-dom` in `tools/guard/patch-ack.txt` | They ran out on 21 October, so the weekly check reports them. |
| Close two gaps in `.claude/hooks/safety-guard.sh` | It lets `git worktree add <path>` and `rm -rf ./` through. |
| Correct `AGENTS.md` and `.claude/CLAUDE.md` | Both still say that the site never calls the engine and has no form. The scout page does and has. |

*Made with your yes, later the same day,* because the automatic build was red for reasons outside the code: `certifi`
2026.11.20 and `pytest` 9.1.1 instead of versions with a published fault; the four notices about `orjson` accepted until
31 January 2027, as no version without them exists; the files three tests need copied into the engine's build job; and
newer versions of the two tools the build itself uses. What was checked is in [`security/EVIDENCE.md`](security/EVIDENCE.md).

**The older record's section 6 still holds** for Google Maps terms, paid search, open map data, who pays when hosted, the
legal drafts, and what is kept for how long.

## 7. Checked, and not checked

**Checked on the final code**

- The engine's whole test suite on a clean copy. One test cannot run on this machine: it starts the browser in its own
  sandbox, which the machine does not allow. Everything else passes.
- The site: types, lint, production build, and every check in `tools/checks` with its tests. The safety tool on every
  change. Protected files were changed only as section 6 says.
- One workspace's life from the first search to an erasure: searches, marks, rules, a cut and its continuation, a standing
  search. The counts on the page, in the files and in the spending add up.
- The server killed at 60 random moments and started again: nothing lost, nothing delivered twice, all spending booked.
- The upgrade from the versions of 12 and 25 December with their own databases, and the way back. Two servers and the
  command line at work on one database.

**Checked a few hours earlier, before the last repairs of the news rules, of erasing and of the browser**

- A visitor's way through the public scout in a browser, in 25 states, on a wide and a narrow screen; eight pages from 320
  to 1,920 pixels wide, without errors or sideways scrolling.
- A full disk; a disk that cannot be written; a stop after every single write to the database.
- 300 searches in one server, one after the other: memory stayed level.

**Not checked**

- Nothing ran live: no model, search service, register, map service or company website. What they answer was made up from
  their documentation.
- The headlines were written and labelled by AI agents, not by people who speak the seven languages.
- No run on real pages shows how much memory and time a full server needs. No screen reader and no real phone was used.
- Whether any of this finds more or better leads, or costs less, is still not shown. The first real step is one search
  with your own key in a market you know, and your marks on what it brings.
