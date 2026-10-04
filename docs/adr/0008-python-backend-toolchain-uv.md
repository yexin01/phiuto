# ADR-0008 — The Python backend uses `uv`; the interpreter is pinned at 3.13 and `uv.lock` is committed

**Status:** Accepted
**Decided:** 2026-09-10
**Review trigger:** the first `uv add` that lands a *runtime* dependency (Slice 1 / M0 per
[`../../identity/12-engineering-architecture.md`](../../identity/12-engineering-architecture.md)
§14). At that moment the guard gap in *Consequences* must be either closed or accepted in writing
— it is the whole reason this record exists. Revisit sooner if `uv` changes `uv.lock`'s format
incompatibly, and again when Python 3.13 leaves security support (Oct 2029).

> **Update 2026-09-18 — the review trigger fired.** `backend/pyproject.toml` and `backend/uv.lock`
> landed with the first runtime dependencies — `openai`, `httpx`, `pydantic`, `fastapi`, `uvicorn`
> and `scrapling[fetchers]`, plus `pytest` for dev — all approved by the user on that date through
> the `dependencies` HARD STOP. **The lockfile holds 45 `[[package]]` entries: 44 third-party
> packages and this virtual project itself.** The scraping layer is most of that tail — `patchright`,
> `playwright`, `curl-cffi`, `browserforge`, `apify-fingerprint-datapoints`, `lxml`, `msgspec`,
> `orjson`, `cssselect`, `protego`, `tld`, `w3lib`, `pyee`, `greenlet` and their own transitives —
> so the five HTTP/LLM deps are the minority of what was accepted here. Checked at that moment, as
> this record demands: all 44 are registry-sourced from pypi.org, ship a wheel and are sha256-pinned;
> `uvlockscan.mjs` passes the pair clean; `[tool.uv] exclude-newer` keeps every version outside the
> 14-day cooldown instead of acking past it; installs use `uv sync --no-build`. Decision 5 ("nothing
> is created yet") is therefore spent. Still open, by the decision recorded below: PyPI signature
> verification and a blocking Python advisory audit. One addition this record did not anticipate —
> the project is a *virtual* uv project (no `[build-system]`), so `--no-build` holds for the project
> itself too.
>
> **What the wheels-only posture does not cover.** `uv run scrapling install` downloads a Chromium
> binary from outside PyPI: it is in no lockfile, so `uvlockscan.mjs` and the rest of
> `tools/guard/` never see it, and decision 4 says nothing about it. That is accepted residual risk
> recorded in [ADR-0009](0009-local-single-key-demo-backend.md) — read it there rather than
> re-arguing it here.
>
> **Update 2026-09-10 (same day):** the guard gap described under *Consequences* is **closed**.
> `tools/guard/uvlockscan.mjs` now audits `uv.lock` from inside `guard.sh`, so it runs on every
> commit, every push and in CI without a workflow change. Decisions 3 and 4 above are no longer
> comments. What closed it: registry-source enforcement, sha256 pinning on every artifact,
> `SDIST_ONLY` as the install-script analogue, an **offline** 14-day cooldown read from the
> lockfile's own `upload-time`, same-version-different-hash detection, new-direct-dep and
> lockfile-delta review. What did **not** close, by decision: signature verification (no PyPI
> equivalent exists — see *Consequences*) and a blocking advisory audit. Both remain open and
> are recorded as residual risk in [`../SUPPLY-CHAIN.md`](../SUPPLY-CHAIN.md).
>
> The gap was not theoretical. A `uv lock` of this project's own intended stack (FastAPI,
> psycopg, uvicorn, pydantic-settings, structlog — 51 packages) resolved **11 packages inside
> the 14-day cooldown window, one published five hours earlier**. Had the guard landed after the
> backend rather than before it, those eleven would already have been pinned, and a cooldown
> that only examines newly-introduced versions would never have looked at them again.

## Context

`identity/12-engineering-architecture.md` line 3 states the constraint and nothing more:
**"Backend language is Python; store is Postgres."** `R1` wants one Python codebase run as `api`,
`orchestrator` and N `worker` processes plus a separate `browser` service; §14 Slice 1 needs a
container image and a golden run in CI under two tenants. Across `12`, `13` and `14` — 100 KB of
authority — **no Python version and no package manager is named.** That is the gap this record
closes, and it was worth closing before any code exists rather than after.

The question that prompted it was narrower: *should the venv be created now?* No — a venv has no
lead time, and creating one early silently pins whatever interpreter the machine happens to have.
On this machine that would have been catastrophic in a quiet way: `/usr/bin/python3` is **3.9.6**,
macOS stock, out of security support since October 2025.

The repo it joins already has a considered dependency posture — ADR-0001 (three runtime deps, and
the count does not grow without a decision) and ADR-0004 (the guard, in-repo, hashing itself). A
Python backend inherits the *reasoning* of both. It inherits none of the *machinery*, which is the
uncomfortable half of this record.

Two things in the repo already anticipated Python, which is why this is less of a leap than it
looks: [`../../.gitignore`](../../.gitignore) lines 31–50 carry a `# Python (backend/, when it
lands)` block with `.venv/` and `venv/` ignored, and
[`../../tools/guard/guard.sh`](../../tools/guard/guard.sh) line 164 already exempts
`*/.python-version` from its "new dotfile entering the repo" refusal.

## Decision

1. **`uv` is the toolchain** — interpreter, virtualenv and lockfile. Already present at
   `/opt/homebrew/bin/uv` (0.11.1). `uv venv` / `uv sync` own the environment, so "create the
   venv" stops being a manual step anyone can forget or do differently.
2. **Python 3.13**, recorded in `backend/.python-version`. 3.13.12 is already on this machine.
3. **`uv.lock` is committed.** It is the backend's `package-lock.json` and is read the same way:
   the delta is reviewed before it is accepted, never after.
4. **Wheels only.** Installs pass `--no-build` (equivalently `--only-binary :all:`), verified
   present in `uv pip install --help` at 0.11.1. This is the honest analogue of the
   `--ignore-scripts` that every npm install in this repo already passes: it stops a source
   distribution's `setup.py` / PEP 517 build hooks from executing on a dev machine, a CI runner or
   Vercel's builder. A package that needs to build from source is a decision, not a default.
5. **Nothing is created yet.** No `backend/`, no venv, no `pyproject.toml` until there is code to
   put in them. This ADR records the choice; it does not act on it.

## Alternatives considered

**stdlib `venv` + pip + `requirements.txt`** — the obvious default, and the reason it lost is the
lockfile. A plain `requirements.txt` is not a lock: it pins versions if you are disciplined, but it
carries no hashes by default and no record of the transitive tree. This repo spent an entire
subsystem (`tools/guard/lock-cooldown.mjs`, `tools/guard/lock-signatures.mjs`) on the premise that
a lockfile is the artefact you police. Starting the backend on something that cannot be policed the
same way would contradict ADR-0004 on day one. `uv export --format requirements.txt` emits hashes
by default (`--no-hashes` opts out), so the pip-compatible artefact is still available where a
deploy target demands one.

**pip-tools (`pip-compile`)** — solves the lockfile objection and nothing else. It is a third tool
layered on pip and venv, where `uv` is one tool that subsumes all three and also installs the
interpreter. Rejected as strictly more moving parts for the same guarantee.

**Poetry** — a real contender with a real lockfile and a large install base. It lost on the
interpreter: Poetry manages environments but does not install Python, so the version pin still
depends on pyenv or Homebrew being right on every machine and in every image. `uv python install
3.13` makes dev, CI and the Slice 1 container provably the same interpreter. Poetry has also
historically taken liberties with PEP 621 metadata; `uv` is a plain `pyproject.toml` consumer, so
this decision is cheaper to reverse than it looks — the manifest survives a move to any
PEP 621 tool.

**Conda / mamba** — built for binary scientific stacks. Nothing in `12` §4 needs it; the tail here
is Postgres drivers, HTTP and an LLM SDK, all of which ship wheels. Rejected as a second package
universe to secure for no benefit.

**Python 3.14** — available (`uv python list` offers 3.14.3) and it will be right eventually. It
loses today on wheels: a wheels-only policy (decision 4) is only as good as wheel availability, and
C-extension publishers lag a new minor by months. The repo has already made exactly this trade in
the other direction: [`../../frontend/package.json`](../../frontend/package.json) pins
`engines.node` at `24.x` while this machine runs Node 25. Pin the settled line, not the newest.

**Python 3.12** — safe, and already on the machine under `uv`'s directory (a leftover from the dead
stack, ADR-0006). Rejected because it offers nothing 3.13 does not and expires a year sooner.

**System Python 3.9.6** — recorded only because doing nothing would have selected it by default.
End of life, and `12`'s data model leans on typing that 3.9 renders painful.

## Consequences

**What improves.** The environment becomes reproducible from two committed files
(`.python-version`, `uv.lock`) rather than from instructions someone follows correctly. Dev, CI and
the Slice 1 image resolve the same interpreter and the same hashes. Nobody has to remember to
activate anything, because `uv run` does not need a venv activated.

**What this does not fix — read this before the first install.** The supply-chain guard is
npm-shaped end to end, and this ADR does not change that:

- `tools/guard/guard.sh` line 192 begins the whole dependency block with
  `git ls-files -z -- '*package-lock.json'`. A `uv.lock` is invisible to it.
- The `dependencies` category in
  [`../../.claude/hard-stop-paths.json`](../../.claude/hard-stop-paths.json) lists exactly two
  paths, both npm: `frontend/package.json` and `frontend/package-lock.json`.
- So a Python dependency today gets **none** of: the new-direct-dep refusal, the lockfile-delta
  acknowledgement, the install-script allowlist, the 14-day release-age cooldown, the registry
  signature check, or CI's blocking production audit.

The asymmetry is stark: the frontend is held at three runtime dependencies under six mechanisms,
while the backend could pull FastAPI, a Postgres driver and an LLM SDK with their full transitive
tails and no mechanism would notice. `identity/13` §13 is unambiguous about what that means — *"a
constraint with no enforcing mechanism is a comment"*. **Decisions 3 and 4 above are, as of this
date, comments.** Closing that is an edit to `tools/guard/**`, a HARD STOP under
`.claude/hard-stop-paths.json`, and it needs the user's explicit approval; it is deliberately not
bundled into this record.

**Also true.** ADR-0001's freeze is npm-scoped by its own wording, so it does not bind Python; this
record is what stops that being an accident. `uv` itself is a new tool on the machine, installed
from Homebrew outside any of this repo's controls.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../identity/12-engineering-architecture.md`](../../identity/12-engineering-architecture.md) | Line 3 fixes Python + Postgres; `R1` the process shape; §14 the build order this pins the toolchain for |
| [`../../.gitignore`](../../.gitignore) | Lines 31–50 already ignore `.venv/` and `venv/` — the venv is never staged |
| [`../../tools/guard/guard.sh`](../../tools/guard/guard.sh) | Line 164 already exempts `*/.python-version`; line 192 is where Python coverage is absent |
| [`../../.claude/hard-stop-paths.json`](../../.claude/hard-stop-paths.json) | The `dependencies` category that a `uv.lock` is not yet in |
| [`0001-no-new-npm-dependencies.md`](0001-no-new-npm-dependencies.md) | The reasoning this inherits; npm-scoped, so it does not bind Python |
| [`0004-supply-chain-guard-in-the-repo.md`](0004-supply-chain-guard-in-the-repo.md) | The machinery this does not yet inherit |
