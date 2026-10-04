# The free discovery tiers — operator guide

Why this exists and what was weighed against it: [`docs/adr/0010`](../../docs/adr/0010-cost-ordered-discovery-ladder.md).
In one line: the engine asks **free sources first** and spends the client's OpenAI key on web
search only for what those could not supply.

```
tier 0   open company registers + Wikidata      on by default, nothing to install
tier 1   your own SearXNG (this folder)         off until you start it and set one variable
tier 2   OpenAI web_search on the client's key  the fallback; the only tier there used to be
```

The **client** configures none of this. They bring their API key; these are deployment settings.

## Tier 0 — registers (already on)

**Sweden — one command, then weekly** ([`docs/adr/0012`](../../docs/adr/0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md)):

```bash
uv run python -m phiuto.registers_se      # free, no key: ~71 MB download → ~100 MB index in the data dir, <1 min
```

That indexes every trading Swedish limited company with its SNI 2025 industry codes from the free
Bolagsverket / SCB bulk file. Sole traders, address lines and **companies that opted out of
advertising** are never written; the raw download is deleted. **Schedule it weekly** (cron, or your
host's scheduler): a stale index misses new companies and — worse — new opt-outs. Until it has run,
the Swedish tier reports itself unavailable, names this command in the run log, and the ladder moves
on. The Swedish file has no websites and no head-count: websites are resolved and confirmed (by the
organisation number on the site, else by full name + registered town, labelled as such), and size
is tested on the company's own site. Hiring signals for Swedish companies come free from the open
job-ads API, by organisation number — nothing to configure.

Nothing to do for **Norway** or **Finland**: the company universe comes from the national
register's open API — complete, reproducible, with a total the plan can quote. Everywhere else
Wikidata stands in — free, but biased toward well-known companies, and its public query service is
best-effort (it is capped at 12 s and skipped when it does not answer).

Set `PHIUTO_CONTACT` to a URL or address you are happy to publish: it goes in the `User-Agent`
sent to the open-data APIs. Wikimedia's API policy asks for one, and it is how a register's
operator reaches you before they block you.

Adding a country is one class in [`phiuto/registers.py`](../phiuto/registers.py) implementing
`count()` and `enumerate()`. Registers that need an account (the UK, Denmark) are not wired: the
product's contract is that nothing beyond the client's key is required, so such a key would have to
be the operator's — a decision, not a patch.

## Tier 1 — SearXNG

```bash
export SEARXNG_SECRET="$(openssl rand -hex 32)"
docker compose -f backend/searxng/docker-compose.yml up -d
curl 'http://127.0.0.1:8888/search?q=test&format=json' | head -c 300     # a 403 = json not enabled
```

then in the backend's environment:

```
PHIUTO_SEARXNG_URL=http://127.0.0.1:8888
```

**Never expose this instance.** It runs without a limiter or bot protection because its only
client is Phiuto; the compose file binds it to loopback. In a multi-container deployment put it on
a private network and point `PHIUTO_SEARXNG_URL` at the service name.

**Read the top of [`settings.yml`](settings.yml) before going live.** It ships with the engines
that are reached through an API or are open indexes. That profile is consistent with
`identity/01` and is *thin* — booted on 2026-09-21, a test query came back with 7 results from one
small index and a news query with none. The engines that make SearXNG strong are in the same file,
commented out, with the reason. Two ways to strengthen tier 1 without touching that question: a
free Marginalia key, and an operator-held Brave Search API key (both are stubbed in the file).

When an upstream engine rate-limits or CAPTCHAs, SearXNG suspends it and reports it as
*unresponsive*; Phiuto records that, and after three failed queries in a row stops asking for the
rest of the run. Nothing fails — the run drops to tier 2.

## Configuration

| Variable | Default | |
|---|---|---|
| `PHIUTO_REGISTERS` | `1` | Tier 0. `0` switches the registers and Wikidata off |
| `PHIUTO_SEARXNG_URL` | — | Tier 1. Unset = no free search tier |
| `PHIUTO_SEARCH_QUERY_CAP` | `60` | Free-search queries one run may spend |
| `PHIUTO_PAID_SEARCH` | `fallback` | `fallback` = OpenAI `web_search` only for the shortfall · `always` = the metered search runs everywhere it did before the ladder (every seed angle, signal research, exploration) and the free tiers only add candidates on top — for comparing the two · `never` = the run finishes on free sources alone and says what it could not find |
| `PHIUTO_CONTACT` | — | Operator contact for the open-data APIs' `User-Agent` |
| `PHIUTO_USER_AGENT` | `PhiutoDemo/0.1 (…)` | **Set this in production.** The honest `User-Agent` every fetch, register call and the weekly sync sends — your product's name and a URL describing the bot. The default says "demo" |
| `PHIUTO_REGISTER_DIR` | the base data dir | Where the shared register index lives (`register_se.sqlite3`, ~100 MB). It is **not** tenant data — limited companies' names, towns and industry codes only — so a hosted deployment keeps **one** copy here however many workspaces it has. The weekly sync writes to it and must run as a user that can |
| `PHIUTO_LINKEDIN_LOOKUP` | `1` | For a person already found on their employer's site, read their public LinkedIn profile **link** from a search result that shows their name and employer. LinkedIn itself is never fetched (its robots.txt forbids it and the gateway refuses the host). `0` = collect no profile links |

With `PHIUTO_OFFLINE=1` every free tier is off: the fixture run needs no network.

## What you will see in a run

- The plan's first rung names the sources actually in play, cheapest first, and the preview opens
  with the register's own count when there is one — the only number in that paragraph that is a
  fact rather than an extrapolation.
- One progress line per wave: `register: 38 · free search: 2 · list pages: 5 · paid search: 0`.
- The cost table carries `register.enumerate`, `search.pattern` and `signals.search` rows marked
  *free source* at €0.000, beside whatever `seed.search` / `signals.research` still cost.
- A lead that came from a register shows country and head-count decided *by the register*, with
  the record's public URL as provenance.
