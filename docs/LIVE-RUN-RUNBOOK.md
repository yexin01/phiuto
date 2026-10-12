# First live run — runbook (v0.1)

Purpose: replace "unmeasured" with numbers, honestly reported (plan: `docs/NEXT-STEPS-PLAN-2026-10-06.md`, track A, experiment E1). Founder decision D4 (2026-10-06): go, with a spend cap of about USD 50.

Until this has been done, no cost, time, yield or quality figure may be quoted about Phiuto. After it, quote only what this produced, with n, date and versions.

## 0. Before anything is spent

- [ ] **A dedicated OpenAI project for this run**, with a provider-side hard monthly limit (set it to the cap, USD 50) and prepaid credit. The key is yours; the engine holds it in memory for the process.
- [ ] `backend/.env` holds only `OPENAI_API_KEY=` (no quotes, no inline comment, no spaces around `=`; a trailing comment or a BOM breaks it silently) and `PHIUTO_CONTACT=` (a URL or address you are happy to publish; goes in the User-Agent of open-data requests).
- [ ] Swedish register index refreshed: `cd backend && cp var/register_se.sqlite3 ~/register_se.backup.sqlite3 && uv run python -m phiuto.registers_se`. Without it Sweden's free tier is off and the run buys paid search instead, which would distort every number.
- [ ] Chromium present: `uv run scrapling install` (rendering is on by default). Check `PHIUTO_RENDER` is what you want to measure.
- [ ] Decide what stays off for this run and write it down: SearXNG (unset = no free search tier), Jev (`TYPESAFE_API_KEY` unset), treg (unset), Reddit (unset), PixelRAG (unset). The run then measures the default local path with only the OpenAI key.
- [ ] **Personal data.** The delivered leads name people. Before a run on anyone's behalf but your own, the legitimate-interest assessment must be reviewed (plan track D). For this audit use sellers who know and agree, or your own site, and keep the label sheets local.
- [ ] A pause switch: you can stop the process (Ctrl-C) and the provider-side limit is the backstop.
- [ ] Record the code state: `git rev-parse HEAD`, `uv run python -m phiuto.evalkit versions` (prompt, formula and model versions), the register-index build date.

## 1. The runs

Five seller sites: yours plus four that agreed. Run each with the same envelope so the numbers compare. Ten runs at EUR 4 is at most EUR 40, inside the USD 50 cap (the budget is a hard ceiling per run; check the dashboard after the first two before continuing):

```bash
cd backend
uv run python -m phiuto run <seller-site> -n 20 --geo Sweden --budget 4
```

Ten pilot runs first (at least three distinct sites), then more only if the first ten look sane. Do not retry a failed run to make a number look better: failures and cap-hits stay in the figures. After each run note anything odd in a log of your own (a blocked site, a crash, a surprising bill).

Stop and investigate, do not carry on, when: a run spends more than twice its budget, the dashboard and the meter disagree by more than 5% after the first three runs, or most leads are `unreachable` or `company_only` (it would mean the person rung is not working, which is a finding, not noise).

### 1b. Arm B — the free levers on (added 2026-10-11)

`docs/PIPELINE-REVIEW-2026-10-11.md` found that a fresh install is a paid-search pipeline (metered search ≈ 92 % of fixture spend)
and that the plan's cost estimates are off by large factors. Arm A above is the product as shipped. Arm B reruns the **first
three sites** (same `-n`, `--geo` and `--budget`) with every free lever the operator controls switched on, so the estimate
becomes a measurement and the saving is a number, not a claim:

```bash
# once: sync the Swedish register, then the annual-report directory
uv run python -m phiuto.registers_se && uv run python -m phiuto.filings_se
# the levers: your own SearXNG (backend/searxng/README.md), no metered search where a free tier answers, an honest contact
PHIUTO_SEARXNG_URL=http://localhost:8080 PHIUTO_PAID_SEARCH=never PHIUTO_STUDY_PAID_CAP=0 PHIUTO_CONTACT=<your address> \
PHIUTO_EXTRA_TIMELINE=1 \
  uv run python -m phiuto run <seller-site> -n 20 --geo Sweden --budget 4
```

Record, for each site, arm A beside arm B: cost by seam (`result.costs`), searches bought vs searches answered free
(`sources` lanes), leads delivered, and the share of leads with a named person. `PHIUTO_PAID_SEARCH=never` can leave a run short
of its goal — that is a finding about the free tier's reach, not a failure of the run. Keep Jev **off** in both arms (the first
live run measures the engine, not the classifier). A separate, later arm with `TYPESAFE_API_KEY` set reads every
`system_one.decision` event in the ledger (seam, verdict, confidence, **the model version that answered**) to calibrate the
thresholds — including on Swedish pages, which TypeSafe's documentation does not mention.

## 2. What it cost, how long, what it yielded

```bash
uv run python -m phiuto.evalkit liverun --dashboard-usd <what the provider's usage page shows for these runs>
```

It reports median, p90 and max with n for cost, seconds, fetches, blocked fetches and leads, cost per qualifying lead, and cost per seam. It includes failed and capped runs. `meter_vs_dashboard.blocks_next_step: true` means the meter drifted more than 5% from the bill: fix the price table or the accounting before you trust any cost figure.

The report's `call_stats` block adds up every attempt at the provider over the runs that carry the record (it says how many): attempts, mean and slowest wall time, and how each ended (`ok`, `refused`, `incomplete:<reason>`, `unparsed`, `failed`, `abandoned`, `rate_limited`, `server_error`, `rejected`, `timeout`, `connection`), in total and per seam. A share is of all attempts, those that got no answer included, and a retry counts again. Time is the provider's wall time for the whole answer: a seam's attempts are timed in total, so there is a mean and a slowest but no median or p90, and the engine does not stream, so there is no time-to-first-token. Runs stored before this record existed carry none; moderation blocks and the reasoning-token split are not in it.

## 3. How good were the leads (two people label)

```bash
uv run python -m phiuto.evalkit labels ~/phiuto-labels/sheet.csv --rejected 25
```

One row per delivered lead plus 25 rejected companies (a fixed, hash-ordered sample, so both labellers get the same). Make two copies and give one to each labeller; they must not talk until both are done. Fill four columns with `y`, `n` or `na`:

| Column | Question |
|---|---|
| `company_fit` | Does this company really fit the seller's ideal customer? **For a rejected row, `y` means it should NOT have been rejected (a false reject).** |
| `person_correct` | Is the named person really the one who owns this problem there? Open the cited page. |
| `route_on_page` | Is the contact route printed on the cited page? |
| `evidence_supports` | Does the cited page really say what the lead claims? |

The sheet names real people and companies and is written owner-only and never overwritten; keep it off shared drives.

```bash
uv run python -m phiuto.evalkit score ~/phiuto-labels/a.csv ~/phiuto-labels/b.csv
```

It gives precision per dial with a Wilson 95% interval, counts only rows where the two agree (disagreements are counted apart), and checks the plan's gates on the **lower bound**: company fit at least 0.70, person identification at least 0.60. A gate counts only when the two labellers' answers are trusted (`labels_trusted`). For each dial it reports three numbers over the rows both of you answered: `agreement` (the share you answered the same), Cohen's `kappa` and Gwet's `ac1` (agreement beyond chance, each on its own idea of chance). The labels are trusted when kappa is at least 0.60, or when AC1 is at least 0.80 **and** agreement is at least 0.90.

Why two rules: when nearly every answer is the same one (almost every lead fits), kappa collapses however well you agree. One of you says all 50 fit, the other 49 of 50: that is 98% agreement and a kappa of 0.0. A kappa below 0.60 with high agreement and one dominant answer is this kappa paradox, not an unclear guide; AC1 does not collapse there. A kappa below 0.60 with agreement below 0.90 does mean the labelling guide is unclear: fix it and relabel before reading anything into the precision.

**At least 50 labelled rows per gated dial (company fit, person identification) before its gate is read at all.** Below 50 rows the dial says `gate_met: false`, `reason: "n below 50"` and `rows_needed` (how many more labelled rows it takes), whatever the interval says. Small samples look better than they are: 10 leads that all fit have a lower bound of 0.72, which would pass the 0.70 gate on almost no evidence. A row counts toward the 50 when both of you answered it `y` or `n`, a row where you disagree included (it still counts against the rate); `na` and blank rows do not. If a dial is short, label the leads of more runs rather than reading the gate early.

With about 100 leads the interval is roughly plus or minus 8 to 10 points. Say so.

## 4. The write-up (fill in, then publish nothing outside the team yet)

- Date, commit, prompt/formula/model versions, register-index date, flags that were off.
- n runs, n sites, n leads delivered, n qualifying; failed and capped runs listed.
- Cost: median, p90, max per run; cost per qualifying lead; per-seam breakdown; meter against dashboard.
- Quality: precision per dial with interval and n, kappa, agreement and AC1, false-reject rate, what the worst ten leads had in common.
- What surprised you, what you will change, what you will not claim.

Success is the plan's E1 threshold: company-fit lower bound at least 0.70 and person-ID lower bound at least 0.60. Below that, fix the pipeline before showing anyone.

## 5. After

Delete the label sheets when the write-up is done unless a seller asked to keep their rows (they hold named people). Update the plan's change log and the "no first-party numbers" decision only with what was measured.
