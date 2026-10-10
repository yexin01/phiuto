# Ask Phiuto, X3: Frontend Stress, Fuzz, Resilience and Browser Soak Implementation Plan

> **For agentic workers:** REQUIRED: read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first, then use superpowers:subagent-driven-development as the protocol adapts it. Steps use checkbox (`- [ ]`) syntax. There are NO commit steps: the repo forbids unprompted `git add`, commit, push and branches, so every task ends with a Checkpoint (report; never stage or commit).

**Goal:** Prove that the frontend W1 code of plans FE0a (w1d) and FE0b (w1e) holds under input nobody wrote down: seeded property and fuzz tests over every pure parser, the stream policy and the reducer; a run-time proof that no pure module touches the network, a subprocess, the clock, randomness or a timer; and a browser soak of the dock (300 messages, 200 open and close cycles, a resize storm, 50 stops in a slow stream, hostile and very long text, reduced motion, 400% zoom, layout shift). Every property and every soak has a named mutant that turns it red.

**Architecture:** Two halves. The node half lives in `tools/checks/agent/stress/` (its own folder and glob, so the W1 gate's `node --test "tools/checks/agent/*.test.ts"` stays as fast as FE0a made it): one seeded kit (`prng.ts`: mulberry32, the `PHIUTO_STRESS_SEED` and `PHIUTO_STRESS_SCALE` knobs, hostile generators, the failure line, a CPU-time ratio) and one property file per module, plus a no-network test. The browser half is one pytest file, `backend/tests/test_agent_browser_stress.py`, that imports w1e's browser harness (stub engine, session, helpers) instead of copying it. Mutants of files other plans own are never applied in the shared tree: two scripts outside the repository (`${TMPDIR:-/tmp}/x3-harness/`) apply each exact-string mutant to an overlay copy, run only the named test, restore, and rerun.

**Tech Stack:** Node's built-in `node --test` with type stripping (Node 24 pinned, verified on 25.8.2), TypeScript strict through the installed compiler (`frontend/node_modules/typescript`), Python 3.13 with pytest and the Playwright already in `backend/uv.lock`. No new dependency, no network, no model call.

**Spec:** engineering standards ST-01 to ST-10, TS-02, TS-04, TS-05, TEST-03, TEST-05, TEST-06, A11Y-02, A11Y-06; frontend part sections 9, 11, 12, 16 and 17; master section 7 (mutation procedure, hostile corpus). Inputs (not orders): reviewer A4's stress gaps for FE0a and A5's for FE0b.

**Depends on:** FE0a and FE0b landed (their files and tests green), BE0's `backend/tests/fixtures/agent/hostile_corpus.json` and K0a's `backend/tests/fixtures/knowledge/strip_corpus.json` (read only), and for Task 8 w1e's run script `${TMPDIR:-/tmp}/phiuto-e2e.sh` (w1e Task 0). It feeds the W1 exit gate (index, "Verification") and nothing imports it.

## Global Constraints

The index's Global Constraints and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) apply (see the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md)). The ones that bite here:

- **Owned paths:** `tools/checks/agent/stress/**` and `backend/tests/test_agent_browser_stress.py` in the repository; `${TMPDIR:-/tmp}/x3-harness/**` outside it. No other repository file is created or edited. The tests read FE0a's and FE0b's files and BE0's and K0a's fixtures; they never write them.
- **Mutants of another plan's file** (everything under `frontend/src/app/scout/`) are applied only in an overlay copy by `node_mutants.py` (node rows) or `overlay.sh` with `mutate.py` (browser rows), each an exact string that must occur exactly once, restored by copying the repository's file back (never `git checkout` or `git stash`). This plan's own `prng.ts` rows run in the same overlay.
- **Seeded and bounded:** every random draw comes from `rng(seed)`; the default seed is fixed (20261007); `PHIUTO_STRESS_SEED` and `PHIUTO_STRESS_SCALE` override it; every failure line prints the run's seed, the iteration and the first 200 characters of the input, escaped. Time is measured only as CPU time (`process.cpuUsage()`) ratios; no wall-clock assertion and no fixed sleep anywhere.
- **Sensitive data:** no key-shaped string anywhere; BE0's corpus cases whose id starts with `key`, `hex`, `secret` or `token` are skipped by the one test that reads them, so none can reach a failure line. Hosts are `example.invalid`.
- **Defects found are not fixed here:** a test that shows a defect of FE0a or FE0b asserts the CORRECT behaviour and carries `{ todo: "<finding id>" }`, so the suite stays green and the defect stays visible; the owner fixes the code and removes the `todo`. X3-01 and X3-02 (below) were found this way and FE0a's author fixed both in the FE0a plan on 2026-10-07, so their two tests are plain assertions now, each with a mutation row (C11, C12).
- **Nothing is deleted** by a step of this plan. The one exception is the harness's own workspace, `${TMPDIR:-/tmp}/x3-harness/` (outside the repository; the workspace exception of protocol section 6.2 item 4): there, and only there, `overlay.sh` replaces its overlay copy `front/` with `rsync --delete`, and `node_mutants.py` overwrites its copy `node/` and restores each mutated file in it. Nothing in the repository is ever deleted, replaced or written by either script. The overlay is a COPY of `frontend/` (sources only), never a symlink to a repository source; the one link is `front/node_modules`, pointing at the installed `frontend/node_modules` for reading packages, which `rsync` excludes and nothing writes through. A half-built repository file is quarantined with `mv x x.wip`.
- **Never** run `npm run build` in `frontend/` (w1e's run script builds in its own private copy), never start a server on a port you did not choose, never install a browser (`playwright install` is not run; an engine that cannot launch is reported UNRUN).
- Every Python command runs with `PYTHONDONTWRITEBYTECODE=1` (the dispatch preamble sets it); `backend/.venv/bin/python -B` is the interpreter for the two harness scripts (standard library only).

## Review Focus

1. **A parser meets an input nobody wrote down** (a hostile key, a 9,000-character slot, a `seq` past the cap, a lone surrogate) and throws, lets an unknown value through, or cuts a slot past its cap. Expect a closed, capped, idempotent frame or `null`. Pinned by `parseFrame and parseEnd are total: ...` and `a parsed frame re-parses to itself (idempotence) ...` (Task 3; mutants C1, C2, C3).
2. **A half-delivered frame or a replay reaches the dock.** The client has no byte parser (the browser's EventSource splits the stream), so the SSE "split at every byte" property is a prefix property: every prefix of every frame parses to `null`. Pinned by `a frame cut at any offset is never delivered ...` (Task 3, mutant C5) and the replay half of `event-order fuzz: ...` (Task 4, mutant T4).
3. **A stream outlives Stop, its end or its deadline** (a timer left armed, a second source alive, a callback after the end, reopens without bound). Pinned by `event-order fuzz: ...` and `an error storm of 10,000 consecutive errors ...` (Task 4, mutants T1, T2, T3, T5, T6) and, in a real browser, `test_fifty_stops_mid_stream_deliver_nothing_late` (Task 8, mutant B4).
4. **A long conversation grows without bound**: the transcript, the DOM or the event listeners. Pinned by `long walks: ...` (Task 5, mutants M1 to M3), `test_three_hundred_messages_keep_the_transcript_and_the_dom_bounded` and `test_two_hundred_open_close_cycles_leave_nothing_behind` (Task 8, mutants B1 and B2).
5. **A pure module reaches the network, a subprocess, the clock or a random source at import or at run time.** Pinned by `every pure module imports and runs with no network, ...` (Task 7, mutants X1 and X2), with its negative control.
6. **A stress test that is seed-lucky or machine-dependent.** Pinned by the kit's own tests (Task 2: determinism, the knobs, the quadratic negative control of `cpuRatio`) and the gate's runs under a second seed and at scale 20 (Task 7).
7. **The layout breaks under a resize storm, 400% zoom, a 400-character word or hostile text, or moves under the reader.** Pinned by the resize, zoom, hostile and layout-shift soak tests (Task 8, mutants B3, B6, B7, B8).

## File map

| File | Responsibility | Undo (nothing is deleted: `mv x x.wip` quarantines a new file) |
|---|---|---|
| `${TMPDIR:-/tmp}/x3-harness/node_mutants.py` (outside the repo) | The 33 node mutation rows; runs each in an overlay copy; `--anchors` checks every anchor against the repository | not in the repo |
| `tools/checks/agent/stress/prng.ts` | The kit: `rng`, `knobs`, `runKnobs`, `soup`, `json`, `failure`, `cpuRatio` and their constants | quarantine |
| `tools/checks/agent/stress/prng.test.ts` | The kit's own tests, with negative controls | quarantine |
| `tools/checks/agent/stress/tsconfig.json` | Strict typecheck of the stress files and the agent sources they import | quarantine |
| `tools/checks/agent/stress/chatwire.fuzz.test.ts` | `parseFrame`, `parseEnd`, `parseAccepted`, `assembleBody`, `buildHistory`, `classifyFailure` properties, including the two regression tests of X3-01 and X3-02 | quarantine |
| `tools/checks/agent/stress/turnstream.fuzz.test.ts` | Event-order fuzz and the error storm on a fake clock and fake sources | quarantine |
| `tools/checks/agent/stress/machine.fuzz.test.ts` | Long frozen walks of the reducer; the draft rule | quarantine |
| `tools/checks/agent/stress/normalize.fuzz.test.ts` | `normalizeString`/`normalizeText` properties; parity with K0a's Python rows and BE0's corpus | quarantine |
| `tools/checks/agent/stress/inline.fuzz.test.ts` | 100,000-input property of `parseBody` and the long-input family | quarantine |
| `tools/checks/agent/stress/nonetwork.test.ts` | The run-time offline proof of every pure module | quarantine |
| `backend/tests/test_agent_browser_stress.py` | The browser soak (10 tests on Chromium; 22 with Firefox and WebKit) | quarantine |
| `${TMPDIR:-/tmp}/x3-harness/{bundle.mjs,host.tsx,navigation.ts,index.html,overlay.sh,mutate.py,x3_harness.py}` (outside the repo) | The overlay harness for the 8 browser mutation rows: the dock bundled from an overlay copy, served with the real `globals.css` and a CSP header, no Next server | not in the repo |

### Task 1: The node mutation runner (outside the repository)

**Why this task exists:** every property of Tasks 2 to 7 is mutation-checked (ST-10), and the files it mutates belong to FE0a, FE0b or this plan. One script applies each exact-string mutant in an overlay copy, runs only the named test, restores and reruns, so no mutant ever touches the shared tree and every row reports RED then GREEN in one line. Its `--anchors` mode is also this plan's existing-code preflight: it says, before any test is written, whether every anchor in FE0a's and FE0b's code still occurs exactly once.

**Files:**
- Create: `${TMPDIR:-/tmp}/x3-harness/node_mutants.py` (outside the repository)

**Interfaces:**
- Consumes: the repository root (`git rev-parse --show-toplevel`, or `X3_ROOT`); FE0a's `chatWire.ts`, `turnStream.ts`, `machine.ts`, `answer/normalize.ts`, `answer/inline.ts`, `copy.ts` as they are after FE0a and FE0b.
- Produces: `node_mutants.py [ROW ...]` (33 rows; prints one `RED` or `NOT-RED` line per row and `not red: N`, exits 1 when N > 0) and `node_mutants.py --anchors`.

- [ ] **Step 1: Create the runner.** `mkdir -p "${TMPDIR:-/tmp}/x3-harness"`, then create `${TMPDIR:-/tmp}/x3-harness/node_mutants.py` with exactly:

```python
"""X3: the node mutation rows, run in an overlay copy and never in the repository. For each row: copy the files the stress
tests read (tools/checks, frontend/src/app/scout, the two fixture folders) into node/ beside this script, apply the
exact-string mutant (it must occur exactly once), run ONLY the named test (--test-name-pattern), expect RED; restore the
file from the repository, run it again, expect GREEN. Usage: node_mutants.py [ROW ...] (no row: all of them);
node_mutants.py --anchors reads the repository only and says, per row, whether its anchor occurs exactly once."""
from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(os.environ.get("X3_ROOT") or subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())
O = HERE / "node"
COPIED = ("tools/checks", "frontend/src/app/scout", "backend/tests/fixtures/agent", "backend/tests/fixtures/knowledge")
S = "tools/checks/agent/stress/"
ROWS: list[tuple[str, str, str, str, str, str]] = [
    ('P1', 'tools/checks/agent/stress/prng.ts',
     'seed: wholeIn(env.PHIUTO_STRESS_SEED, 0, 0xffffffff) ?? DEFAULT_SEED,',
     'seed: wholeIn(env.PHIUTO_STRESS_SEED, 0, 0xffffffffff) ?? DEFAULT_SEED,',
     'prng.test.ts', 'the knobs take a whole number in range and fall back to the defaults on anything else'),
    ('P2', 'tools/checks/agent/stress/prng.ts',
     'const shown = JSON.stringify(text.slice(0, SHOWN_CHARS));',
     'const shown = JSON.stringify(text);',
     'prng.test.ts', 'the failure line names the seed and iteration and shows at most 200 escaped units'),
    ('P3', 'tools/checks/agent/stress/prng.ts',
     'const measure = (): number => bestCpuMs(5, large) / Math.max(CPU_FLOOR_MS, bestCpuMs(5, small));',
     'const measure = (): number => bestCpuMs(5, small) / Math.max(CPU_FLOOR_MS, bestCpuMs(5, large));',
     'prng.test.ts', 'the CPU-time ratio tells linear work from quadratic work (negative control)'),
    ('T1', 'frontend/src/app/scout/agent/turnStream.ts',
     'function onEnd(st: Stream, data: string): void {\n  if (st.stopped) return;\n',
     'function onEnd(st: Stream, data: string): void {\n',
     'turnstream.fuzz.test.ts', 'event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared'),
    ('T2', 'frontend/src/app/scout/agent/turnStream.ts',
     '  st.env.clearTimer(st.deadline);\n',
     '',
     'turnstream.fuzz.test.ts', 'event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared'),
    ('T3', 'frontend/src/app/scout/agent/turnStream.ts',
     'if (st.abandoned > MAX_REOPENS) giveUp(st, "reopens");',
     'if (st.abandoned > MAX_REOPENS * 100) giveUp(st, "reopens");',
     'turnstream.fuzz.test.ts', 'an error storm of 10,000 consecutive errors opens at most MAX_REOPENS + 1 sources and gives up once'),
    ('T4', 'frontend/src/app/scout/agent/turnStream.ts',
     'if (frame === null || frame.seq <= st.lastSeq) return;',
     'if (frame === null || frame.seq < st.lastSeq) return;',
     'turnstream.fuzz.test.ts', 'event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared'),
    ('T5', 'frontend/src/app/scout/agent/turnStream.ts',
     '  es.close();\n  st.source = null;\n',
     '  st.source = null;\n',
     'turnstream.fuzz.test.ts', 'event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared'),
    ('T6', 'frontend/src/app/scout/agent/turnStream.ts',
     'st.deadline = env.setTimer(() => giveUp(st, "deadline"), TURN_DEADLINE_MS);',
     'st.deadline = env.setTimer(() => giveUp(st, "deadline"), TURN_DEADLINE_MS * 10);',
     'turnstream.fuzz.test.ts', 'event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared'),
    ('C1', 'frontend/src/app/scout/agent/chatWire.ts',
     'status: pick(v.status, ["stated", "inferred", "unknown"] as const) ?? "unknown",',
     'status: (typeof v.status === "string" ? v.status : "unknown") as "unknown",',
     'chatwire.fuzz.test.ts', 'parseFrame and parseEnd are total: closed vocabularies, caps, no unseen code point, no surrogate split by a cut'),
    ('C2', 'frontend/src/app/scout/agent/chatWire.ts',
     'title: str(v.title, 300)',
     'title: typeof v.title === "string" ? v.title : ""',
     'chatwire.fuzz.test.ts', 'parseFrame and parseEnd are total: closed vocabularies, caps, no unseen code point, no surrogate split by a cut'),
    ('C3', 'frontend/src/app/scout/agent/chatWire.ts',
     'lang: v.lang === "sv" ? "sv" : "en"',
     'lang: v.lang === "en" ? "sv" : "en"',
     'chatwire.fuzz.test.ts', 'a parsed frame re-parses to itself (idempotence), and pretty-printed JSON, as multi-line data joins it, parses the same'),
    ('C4', 'frontend/src/app/scout/agent/answer/normalize.ts',
     '    if (clean === "__proto__") continue;\n',
     '',
     'chatwire.fuzz.test.ts', 'hostile keys never reach a prototype: nothing lands on Object.prototype and every args object is a plain object'),
    ('C5', 'frontend/src/app/scout/agent/chatWire.ts',
     '    value = JSON.parse(raw);\n  } catch {\n    return null;',
     '    value = JSON.parse(raw.endsWith("}") ? raw : raw + "}");\n  } catch {\n    return null;',
     'chatwire.fuzz.test.ts', 'a frame cut at any offset is never delivered; the end event cut at any offset is failed (the chunk-boundary property)'),
    ('C6', 'frontend/src/app/scout/agent/chatWire.ts',
     '  if (mode === undefined) return null;\n  const left = body.left_today;',
     '  const left = body.left_today;',
     'chatwire.fuzz.test.ts', 'parseAccepted is total and fails a 202 only for its turn or its mode'),
    ('C7', 'frontend/src/app/scout/agent/chatWire.ts',
     'while (body.history.length > 0 && bytesOf(body) > BODY_MAX_BYTES) body.history.shift();',
     'if (body.history.length > 0 && bytesOf(body) > BODY_MAX_BYTES) body.history.shift();',
     'chatwire.fuzz.test.ts', 'assembleBody: inside 16 KiB unless no history is left, never a refused part, history oldest-first, refusals for the right reason'),
    ('C8', 'frontend/src/app/scout/agent/chatWire.ts',
     '.filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "")',
     '.filter((m, i, all) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "" && all.indexOf(m) === i)',
     'chatwire.fuzz.test.ts', 'buildHistory: at most 8 items, exactly the filtered newest, each cut without a split pair, linear at 10,000 messages'),
    ('C9', 'frontend/src/app/scout/agent/chatWire.ts',
     'const detail = cutText(normalizeString(f.message), DETAIL_MAX);',
     'const detail = normalizeString(f.message);',
     'chatwire.fuzz.test.ts', "classifyFailure on hostile messages: a closed kind, our sentence or the server's cleaned and cut, never the raw code"),
    ('C10', 'frontend/src/app/scout/agent/answer/normalize.ts',
     'if (Array.isArray(value)) return value.map((item) => normalizeText(item, depth + 1));',
     'if (Array.isArray(value)) return value.reduce<unknown[]>((acc, item) => [...acc, normalizeText(item, depth + 1)], []);',
     'chatwire.fuzz.test.ts', 'parseFrame is linear up to its cap: 4x the frame costs well under 16x the CPU time'),
    ('C11', 'frontend/src/app/scout/agent/chatWire.ts',
     '  try {\n    return new TextEncoder().encode(JSON.stringify(value)).length;\n  } catch {\n    return Number.POSITIVE_INFINITY;\n  }',
     '  return new TextEncoder().encode(JSON.stringify(value)).length;',
     'chatwire.fuzz.test.ts', 'assembleBody: a digest holding a BigInt or a cycle is dropped, never thrown (X3-01)'),
    ('C12', 'frontend/src/app/scout/agent/chatWire.ts',
     'const message = normalizeString(input.message).trim();',
     'const message = input.message.trim();',
     'chatwire.fuzz.test.ts', 'assembleBody: a message of only unseen characters is empty, as the server will read it (X3-02)'),
    ('M1', 'frontend/src/app/scout/agent/machine.ts',
     'return { ...live, steps: [...live.steps, { tool: frame.tool, label: frame.label, ok: frame.ok }].slice(-STEP_ROWS_MAX) };',
     'return (live.steps.push({ tool: frame.tool, label: frame.label, ok: frame.ok }), { ...live, steps: live.steps.slice(-STEP_ROWS_MAX) });',
     'machine.fuzz.test.ts', 'long walks: the reducer never mutates its frozen arguments; the transcript stays bounded, newest last, ids unique'),
    ('M2', 'frontend/src/app/scout/agent/machine.ts',
     '[...messages, message].slice(-TRANSCRIPT_MAX)',
     '[...messages, message].slice(-TRANSCRIPT_MAX - 1)',
     'machine.fuzz.test.ts', 'long walks: the reducer never mutates its frozen arguments; the transcript stays bounded, newest last, ids unique'),
    ('M3', 'frontend/src/app/scout/agent/machine.ts',
     'id: `${s.pending?.id ?? "x"}:a`',
     'id: "assistant"',
     'machine.fuzz.test.ts', 'long walks: the reducer never mutates its frozen arguments; the transcript stays bounded, newest last, ids unique'),
    ('M4', 'frontend/src/app/scout/agent/machine.ts',
     'if (s.phase === "empty" && e.text !== "") return { ...s, draft: e.text, phase: "composing" };',
     'if (s.phase === "empty" && e.text !== "") return { ...s, draft: e.text.slice(0, 2_000), phase: "composing" };',
     'machine.fuzz.test.ts', 'the draft is kept exactly as typed, a 10 MB draft included, and typing never adds to the transcript'),
    ('N1', 'frontend/src/app/scout/agent/answer/normalize.ts',
     'return text.replace(UNSEEN, "").normalize("NFC");',
     'return text.normalize("NFC").replace(UNSEEN, "");',
     'normalize.fuzz.test.ts', 'normalizeString over 20,000 seeded strings: idempotent, nothing unseen survives, at most 3x longer, NFC'),
    ('N2', 'frontend/src/app/scout/agent/answer/normalize.ts',
     '    out[clean] = normalizeText(item, depth + 1);',
     '    if (Object.keys(out).length >= 0) out[clean] = normalizeText(item, depth + 1);',
     'normalize.fuzz.test.ts', 'normalizeText is linear in the number of keys: 4x the keys well under 16x the CPU time, and 100,000 keys are all kept'),
    ('N3', 'frontend/src/app/scout/agent/answer/normalize.ts',
     '    out[clean] = normalizeText(item, depth + 1);',
     '    if (!Object.hasOwn(out, clean)) out[clean] = normalizeText(item, depth + 1);',
     'normalize.fuzz.test.ts', "two keys that normalise to one: the later key wins, as JSON.parse's own duplicate rule does"),
    ('N4', 'frontend/src/app/scout/agent/answer/normalize.ts',
     '\\u{2066}-\\u{2069}',
     '\\u{2066}-\\u{2068}',
     'normalize.fuzz.test.ts', "parity with the Python rows: K0a's stripped code points vanish and its kept ones stay, wherever they are inserted"),
    ('I1', 'frontend/src/app/scout/agent/answer/inline.ts',
     'const head = inlineNodes(line.slice(hashes + 1).trim(), p.b);',
     'const head = inlineNodes(line.slice(hashes + 2).trim(), p.b);',
     'inline.fuzz.test.ts', '100,000 seeded inputs: a closed AST, bounded depth and nodes, deterministic, no letter lost or invented'),
    ('I2', 'frontend/src/app/scout/agent/answer/inline.ts',
     '  if (b.nodes <= 0) {\n    b.nodes = -1;',
     '  if (b.nodes < 0) {\n    b.nodes = -1;',
     'inline.fuzz.test.ts', 'long inputs past the 16 KiB cut: the same properties, and the cut is reported'),
    ('X1', 'frontend/src/app/scout/agent/copy.ts',
     'export const AI_LABEL = "Phiuto\'s AI assistant";',
     'export const AI_LABEL = "Phiuto\'s AI assistant"; void globalThis.fetch("about:blank");',
     'nonetwork.test.ts', 'every pure module imports and runs with no network, no subprocess, no clock, no randomness and no timer'),
    ('X2', 'frontend/src/app/scout/agent/machine.ts',
     'open: (s) => (s.visibility === "open" ? s : { ...s, visibility: "open", unseen: "none" }),',
     'open: (s) => (s.visibility === "open" || Date.now() < 0 ? s : { ...s, visibility: "open", unseen: "none" }),',
     'nonetwork.test.ts', 'every pure module imports and runs with no network, no subprocess, no clock, no randomness and no timer'),
]


def copy_in() -> None:
    for rel in COPIED:
        shutil.copytree(ROOT / rel, O / rel, dirs_exist_ok=True)


def run(test: str, name: str) -> tuple[int, int, str]:
    out = subprocess.run(["node", "--test", f"--test-name-pattern=^{re.escape(name)}$", S + test], cwd=O, capture_output=True, text=True, timeout=900)
    text = out.stdout + out.stderr
    count = lambda word: int(m.group(1)) if (m := re.search(rf"^ℹ {word} (\d+)", text, re.M)) else -1
    why = re.search(r"((?:AssertionError|TypeError|Error)[^\n]*)", text)
    return count("pass"), count("fail"), why.group(1)[:120] if why else ""


def anchors() -> int:
    bad = 0
    for rid, rel, old, _new, _test, _name in ROWS:
        path = ROOT / rel
        n = path.read_text(encoding="utf8").count(old) if path.exists() else -1
        bad += n == 0 or n > 1
        print(f"{rid}: {'ok' if n == 1 else 'not written yet' if n == -1 else f'ANCHOR x{n}'} ({rel})")
    return 1 if bad else 0


def main(wanted: list[str]) -> int:
    if wanted == ["--anchors"]:
        return anchors()
    copy_in()
    bad = 0
    for rid, rel, old, new, test, name in ROWS:
        if wanted and rid not in wanted:
            continue
        path = O / rel
        text = path.read_text(encoding="utf8")
        if text.count(old) != 1:
            print(f"NOMATCH {rid}: the anchor occurs {text.count(old)} times in {rel}; stop and report")
            bad += 1
            continue
        path.write_text(text.replace(old, new), encoding="utf8")
        try:
            passed, failed, why = run(test, name)
        finally:
            shutil.copyfile(ROOT / rel, path)
        passed2, failed2, _ = run(test, name)
        red = failed == 1 and passed == 0 and passed2 == 1 and failed2 == 0
        bad += not red
        print(f"{'RED ' if red else 'NOT-RED'} {rid} {test}: mutant pass={passed} fail={failed} | restored pass={passed2} fail={failed2} | {why}", flush=True)
    print("not red:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

- [ ] **Step 2: Run the anchor preflight.** From the repo root: `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" --anchors`. Expected: 33 lines; `P1`, `P2`, `P3` say `not written yet (tools/checks/agent/stress/prng.ts)` and the other 30 say `ok`; exit 0. Any `ANCHOR x0` or `ANCHOR x2` means FE0a's or FE0b's code moved since this plan was written: stop and report NEEDS_CONTEXT with the row (do not edit the row).
- [ ] **Step 3: Checkpoint.** Report the anchor lines. Nothing in the repository changed (`git status --short tools/checks/agent/stress backend/tests/test_agent_browser_stress.py` prints nothing). Never stage or commit.

### Task 2: The stress kit, `prng.ts`

**Files:**
- Create: `tools/checks/agent/stress/prng.ts`, `tools/checks/agent/stress/prng.test.ts`, `tools/checks/agent/stress/tsconfig.json`

**Interfaces:**
- Consumes: nothing (Node built-ins only).
- Produces: `DEFAULT_SEED = 20261007`, `SCALE_MAX = 1000`, `SHOWN_CHARS = 200`, `CPU_FLOOR_MS = 0.5`; `type Knobs = { seed, scale }`; `knobs(env): Knobs`; `runKnobs(): Knobs` (the one read of `process.env` in the stress folder); `rng(seed): () => number`; `intIn(r, lo, hi)`; `pick(r, list)`; `SOUP`, `soup(r, maxUnits)`; `HOSTILE_KEYS`; `type Json`; `json(r, depth, width)`; `failure(seed, iteration, input): string`; `bestCpuMs(runs, fn)`; `cpuRatio(prepare, n, factor = 4, limit = factor * 3): number`.

- [ ] **Step 1: Create the stub.** The names of the Interfaces block with wrong values, so the test fails on an assertion or a "not implemented" throw, never on an import. Create `tools/checks/agent/stress/prng.ts` with exactly:

```ts
// STUB (X3 Task 1 Step 1): the names of the Interfaces block with wrong values, so prng.test.ts fails on assertions, never on an import.
export type Knobs = { readonly seed: number; readonly scale: number };
export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
const no = (..._args: unknown[]): never => {
  throw new Error("not implemented");
};
export const DEFAULT_SEED = 0;
export const SCALE_MAX = 0;
export const SHOWN_CHARS = 0;
export const CPU_FLOOR_MS = 0;
export const SOUP: readonly string[] = [];
export const HOSTILE_KEYS: readonly string[] = [];
export const knobs = (env: unknown): Knobs => no(env);
export const runKnobs = (): Knobs => no();
export const rng = (seed: unknown): (() => number) => no(seed);
export const intIn = (r: unknown, lo: unknown, hi: unknown): number => no(r, lo, hi);
export const pick = <T,>(r: unknown, list: readonly T[]): T => no(r, list);
export const soup = (r: unknown, maxUnits: unknown): string => no(r, maxUnits);
export const json = (r: unknown, depth: unknown, width: unknown): Json => no(r, depth, width);
export const failure = (seed: unknown, iteration: unknown, input: unknown): string => no(seed, iteration, input);
export const bestCpuMs = (runs: unknown, fn: unknown): number => no(runs, fn);
export const cpuRatio = (prepare: unknown, n: unknown, factor?: unknown, limit?: unknown): number => no(prepare, n, factor, limit);
```

- [ ] **Step 2: Write the failing test.** Create `tools/checks/agent/stress/prng.test.ts` with exactly:

```ts
// The stress kit's own tests: a generator that is not deterministic, knobs that accept junk, a soup without lone
// surrogates or a ratio that cannot tell linear from quadratic would make every other stress file a hope (TEST-06).
// Mutation record:
//   seen red 2026-10-07: knobs() accepts a seed above 2^32 - 1 ("4294967296")
//   seen red 2026-10-07: failure() shows the whole input instead of SHOWN_CHARS units
//   seen red 2026-10-07: cpuRatio() divides by the large run (the quadratic negative control reads about 0.06)
import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_SEED, HOSTILE_KEYS, SHOWN_CHARS, cpuRatio, failure, json, knobs, rng, soup } from "./prng.ts";
import type { Json } from "./prng.ts";

test("the generator is deterministic per seed and differs between seeds", () => {
  const a = rng(7), b = rng(7), c = rng(8);
  const xs = Array.from({ length: 1_000 }, () => a());
  assert.deepEqual(Array.from({ length: 1_000 }, () => b()), xs);
  assert.notDeepEqual(Array.from({ length: 1_000 }, () => c()), xs);
  assert.ok(xs.every((x) => x >= 0 && x < 1));
  const mean = xs.reduce((s, x) => s + x, 0) / xs.length;
  assert.ok(Math.abs(mean - 0.5) < 0.05, `mean ${mean}`);
});

test("the knobs take a whole number in range and fall back to the defaults on anything else", () => {
  assert.deepEqual(knobs({}), { seed: DEFAULT_SEED, scale: 1 });
  assert.deepEqual(knobs({ PHIUTO_STRESS_SEED: "42", PHIUTO_STRESS_SCALE: "20" }), { seed: 42, scale: 20 });
  for (const junk of ["-1", "1.5", "1e3", "0x10", "", " ", "4294967296", "seed"]) {
    assert.equal(knobs({ PHIUTO_STRESS_SEED: junk }).seed, DEFAULT_SEED, `seed ${JSON.stringify(junk)}`);
  }
  for (const junk of ["0", "-3", "1001", "2.0", "x"]) assert.equal(knobs({ PHIUTO_STRESS_SCALE: junk }).scale, 1, `scale ${JSON.stringify(junk)}`);
});

test("the soup reaches lone surrogates, strip-set characters and the maximum length", () => {
  const r = rng(1);
  const all = Array.from({ length: 2_000 }, () => soup(r, 64)).join("");
  assert.ok(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(all), "a lone surrogate");
  assert.ok(all.includes(String.fromCodePoint(0x202e)) && all.includes(String.fromCharCode(0)), "bidi and NUL");
  const r2 = rng(2);
  assert.ok(Array.from({ length: 500 }, () => soup(r2, 10)).every((s) => s.length <= 10));
});

test("json values respect depth and width and carry hostile keys as own properties", () => {
  const depthOf = (v: Json): number => (v !== null && typeof v === "object" ? 1 + Math.max(0, ...Object.values(v).map(depthOf)) : 0);
  const r = rng(3);
  const seen = new Set<string>();
  for (let i = 0; i < 2_000; i++) {
    const v = json(r, 4, 5);
    assert.ok(depthOf(v) <= 4, `depth ${depthOf(v)}`);
    const walk = (x: Json): void => {
      if (x === null || typeof x !== "object") return;
      const keys = Object.keys(x);
      assert.ok(keys.length <= 5);
      for (const k of keys) seen.add(k);
      Object.values(x).forEach(walk);
    };
    walk(v);
  }
  for (const k of ["__proto__", "constructor", "toString"]) assert.ok(seen.has(k), k);
  assert.ok(HOSTILE_KEYS.includes("__proto__"));
  assert.equal(Object.getPrototypeOf({}), Object.prototype, "generating never touched Object.prototype");
});

test("the failure line names the seed and iteration and shows at most 200 escaped units", () => {
  const line = failure(9, 41, "x".repeat(1_000) + String.fromCharCode(0xd800));
  assert.match(line, /^seed=9 iteration=41 input="x{200}" \(\+801 more\) \(rerun: PHIUTO_STRESS_SEED=9\)$/);
  assert.ok(line.length < SHOWN_CHARS + 120);
  assert.match(failure(1, 2, String.fromCharCode(0xd800, 0x202e)), /\\ud800/, "a lone surrogate is escaped, never raw");
  assert.match(failure(1, 2, { big: 10n }), /10n/, "a BigInt does not make the failure line throw");
});

test("the CPU-time ratio tells linear work from quadratic work (negative control)", () => {
  const linear = cpuRatio((n) => {
    const xs = Array.from({ length: n }, (_, i) => i);
    return () => { let s = 0; for (let k = 0; k < 20; k++) for (const x of xs) s += x; assert.ok(s >= 0); };
  }, 50_000, 4);
  const quadratic = cpuRatio((n) => {
    const xs = Array.from({ length: n }, (_, i) => i);
    return () => { let s = 0; for (const x of xs) for (const y of xs) s += x ^ y; assert.ok(s >= 0); };
  }, 1_500, 4);
  assert.ok(linear < 8, `linear work read ${linear.toFixed(1)}`);
  assert.ok(quadratic > 10, `quadratic work read ${quadratic.toFixed(1)}`);
});
```

- [ ] **Step 3: Run and expect the failure.** `node --test "tools/checks/agent/stress/*.test.ts"`. Expected: `# tests 6`, `# pass 0`, `# fail 6`, each failing with `Error: not implemented`; no import error.
- [ ] **Step 4: Overwrite the stub with the kit.** Overwrite `tools/checks/agent/stress/prng.ts` with exactly:

```ts
// The X3 stress kit: one seeded generator, the two knobs, hostile generators, the failure line and a CPU-time ratio.
// Not a test. Every stress file draws its randomness from `rng(seed)` and nothing else (ST-02), and measures time only
// with `process.cpuUsage()` (ST-04): a wall clock on a busy machine is noise, CPU time of this process is not.
//
// Knobs (read once, by `knobs(env)`, never at import):
//   PHIUTO_STRESS_SEED   a whole number from 0 to 2^32-1; anything else is the fixed default seed (DEFAULT_SEED)
//   PHIUTO_STRESS_SCALE  a whole number from 1 to 1,000; anything else is 1 (the default scale runs at every lane gate;
//                        20 is the deep run of the exit gate, ST-09)

/** The fixed default seed [S]: a date, so a reader can tell it is arbitrary. */
export const DEFAULT_SEED = 20261007;
/** The largest scale a run may ask for [S]: 1,000 x the default is hours, which is a mistake rather than a deep run. */
export const SCALE_MAX = 1_000;
/** How much of a failing input the failure line shows (ST-02). */
export const SHOWN_CHARS = 200;

export type Knobs = { readonly seed: number; readonly scale: number };

const wholeIn = (raw: string | undefined, lo: number, hi: number): number | null => {
  if (raw === undefined || !/^[0-9]{1,10}$/.test(raw.trim())) return null;
  const n = Number(raw.trim());
  return n >= lo && n <= hi ? n : null;
};

/** The two knobs from an environment (a parameter, so the tests of this file stay hermetic). */
export function knobs(env: Readonly<Record<string, string | undefined>>): Knobs {
  return {
    seed: wholeIn(env.PHIUTO_STRESS_SEED, 0, 0xffffffff) ?? DEFAULT_SEED,
    scale: wholeIn(env.PHIUTO_STRESS_SCALE, 1, SCALE_MAX) ?? 1,
  };
}

/** The knobs of this run: the one place a stress file reads the environment. */
export const runKnobs = (): Knobs => knobs(process.env);

/** mulberry32: a 32-bit seeded generator, uniform in [0, 1). Same seed, same sequence, on any machine. */
export function rng(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A whole number in [lo, hi]. */
export const intIn = (r: () => number, lo: number, hi: number): number => lo + Math.floor(r() * (hi - lo + 1));
/** One element of a non-empty list. */
// the cast: the index is in range for the non-empty lists every caller passes, which the checker cannot see
export const pick = <T,>(r: () => number, list: readonly T[]): T => list[Math.floor(r() * list.length)] as T;

/**
 * The hostile alphabet, as UTF-16 units: ASCII, markup and JSON metacharacters, every class of the shared strip rule
 * (C0, C1, zero-width, bidi, isolates, tags), the code points the strip rule keeps on purpose (DEL, soft hyphen, the line
 * and paragraph separators, U+034F), combining marks, a composition exclusion, an emoji ZWJ sequence, a non-BMP letter and
 * LONE surrogates. Every entry is spelled with String.fromCharCode or String.fromCodePoint: the editing tools would decode a
 * four-digit escape into the raw character (Global Constraints).
 */
export const SOUP: readonly string[] = [
  "a", "b", "Z", "0", "9", " ", "\t", "\n", "\r", "*", "`", "#", "-", ".", "[", "]", "(", ")", "<", ">", "&", "\"", "'", "\\", "/", ":",
  ...[0x00, 0x01, 0x08, 0x0b, 0x1f, 0x7f, 0x80, 0x9f, 0xad].map((c) => String.fromCharCode(c)),
  ...[0x200b, 0x200d, 0x200f, 0x2028, 0x2029, 0x202a, 0x202e, 0x2060, 0x2066, 0x2069, 0x206a, 0xfeff, 0x034f, 0x0301, 0x0308, 0x0958, 0x00e5, 0x0065]
    .map((c) => String.fromCodePoint(c)),
  String.fromCodePoint(0xe0001), String.fromCodePoint(0xe007f), String.fromCodePoint(0x1f600),
  String.fromCodePoint(0x1f469, 0x200d, 0x1f4bb), String.fromCodePoint(0x1d400),
  String.fromCharCode(0xd800), String.fromCharCode(0xdbff), String.fromCharCode(0xdc00), String.fromCharCode(0xdfff),
];

/** A string of up to `maxUnits` UTF-16 units drawn from SOUP (it may end in, or hold, a lone surrogate). */
export function soup(r: () => number, maxUnits: number): string {
  const target = intIn(r, 0, maxUnits);
  let out = "";
  while (out.length < target) out += pick(r, SOUP);
  return out.length > maxUnits ? out.slice(0, maxUnits) : out;
}

/** Keys a hostile frame may carry: the prototype's own names and look-alikes that normalise onto them. */
export const HOSTILE_KEYS: readonly string[] = [
  "__proto__", "constructor", "toString", "valueOf", "hasOwnProperty", "prototype",
  "__pro" + String.fromCodePoint(0x200b) + "to__", "se" + String.fromCodePoint(0x200b) + "q", "kind", "seq", "text", "blocks", "claims",
];

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

/** A JSON value at most `depth` deep and `width` wide, with hostile keys and numbers at the edges of the wire's ranges. */
export function json(r: () => number, depth: number, width: number): Json {
  const roll = r();
  if (depth <= 0 || roll < 0.45) {
    return pick<Json>(r, [
      null, true, false, 0, -0, 1, -1, 3.5, 10_000, 10_001, 99, 100, 3_600, 3_601, Number.MAX_SAFE_INTEGER, -Number.MAX_SAFE_INTEGER, 1e308,
      soup(r, 24), "done", "answer", "status", "working", "stated", "own:scout", "s1", "T1", "guide", "act",
    ]);
  }
  if (roll < 0.7) return Array.from({ length: intIn(r, 0, width) }, () => json(r, depth - 1, width));
  const out: { [key: string]: Json } = {};
  for (let i = intIn(r, 0, width); i > 0; i--) {
    // a computed key in a literal makes an OWN property even for "__proto__", as JSON.parse does
    Object.defineProperty(out, pick(r, HOSTILE_KEYS.concat([soup(r, 6)])), { value: json(r, depth - 1, width), enumerable: true, writable: true, configurable: true });
  }
  return out;
}

/** The failure line of ST-02: the seed, the iteration and the first SHOWN_CHARS units of the input, escaped. */
export function failure(seed: number, iteration: number, input: unknown): string {
  const text = typeof input === "string" ? input : safeStringify(input);
  const shown = JSON.stringify(text.slice(0, SHOWN_CHARS));
  const more = text.length > SHOWN_CHARS ? ` (+${text.length - SHOWN_CHARS} more)` : "";
  return `seed=${seed} iteration=${iteration} input=${shown}${more} (rerun: PHIUTO_STRESS_SEED=${seed})`;
}

function safeStringify(value: unknown): string {
  try {
    return JSON.stringify(value, (_k, v: unknown) => (typeof v === "bigint" ? `${v}n` : v)) ?? String(value);
  } catch {
    return Object.prototype.toString.call(value);
  }
}

const cpuMs = (): number => {
  const u = process.cpuUsage();
  return (u.user + u.system) / 1000;
};

/** Best of `runs` CPU-time measurements of `fn`, in milliseconds. */
export function bestCpuMs(runs: number, fn: () => void): number {
  let best = Infinity;
  for (let i = 0; i < runs; i++) {
    const t0 = cpuMs();
    fn();
    best = Math.min(best, cpuMs() - t0);
  }
  return best;
}

/** The floor a small measurement is raised to, so a 0.01 ms run cannot make a ratio of 1,000 [S]. */
export const CPU_FLOOR_MS = 0.5;

/**
 * CPU time of the input of size `factor * n` over that of size `n`, best of 5 after one warm-up of each (ST-04). `prepare`
 * builds the input OUTSIDE the measurement and returns the work to time. Linear work gives about `factor`; quadratic about
 * `factor` squared. A ratio over `limit` is measured once more before it is reported, so one descheduling cannot fail a gate.
 */
export function cpuRatio(prepare: (size: number) => () => void, n: number, factor = 4, limit = factor * 3): number {
  const small = prepare(n);
  const large = prepare(n * factor);
  small();
  large();
  const measure = (): number => bestCpuMs(5, large) / Math.max(CPU_FLOOR_MS, bestCpuMs(5, small));
  const first = measure();
  return first < limit ? first : Math.min(first, measure());
}
```

- [ ] **Step 5: Run and expect pass.** `node --test "tools/checks/agent/stress/*.test.ts"`. Expected: `# tests 6`, `# pass 6`, `# fail 0`, in well under a second.
- [ ] **Step 6: The typecheck config.** `node --test` strips types without checking them, and FE0a's `tools/checks/agent/tsconfig.json` includes only that folder's own files, so this folder needs its own. Create `tools/checks/agent/stress/tsconfig.json` with exactly:

```json
{
  "extends": "../tsconfig.json",
  "include": ["./*.ts", "../corpus.ts", "../../../../frontend/src/app/scout/agent/**/*.ts", "../../../../frontend/src/app/scout/live.ts", "../../../../frontend/src/app/scout/engineClient.ts", "../../../../frontend/src/app/scout/types.ts"]
}
```

Run `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/stress/tsconfig.json`. Expected: no output, exit 0 (the installed compiler; no `npx`; `noEmit`, nothing written).
- [ ] **Step 7: Mutation rows P1 to P3 (the kit can fail).** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" P1 P2 P3`. Expected three `RED` lines and `not red: 0`: P1 (a seed above 2^32 - 1 accepted) fails `the knobs take a whole number ...` at `seed "4294967296"`; P2 (the whole input shown) fails `the failure line ...`; P3 (the ratio inverted) fails `the CPU-time ratio tells linear work from quadratic work` at `quadratic work read 0.1`.
- [ ] **Step 8: Checkpoint.** Report the counts, the tsc result and the three RED lines. Never stage or commit.

### Task 3: `chatWire.ts` under fuzz

**Files:**
- Create: `tools/checks/agent/stress/chatwire.fuzz.test.ts`

**Interfaces:**
- Consumes (FE0a): `chatWire.ts` `parseFrame(raw: string): Frame | null`, `parseEnd(raw: string): EndStatus`, `parseAccepted(body: unknown): Accepted | null`, `assembleBody(input: TurnInput): Assembled`, `buildHistory(messages, bound): HistoryItem[]`, `classifyFailure(f: FailureLike, scoutSent: boolean): TurnFailure`, `cutText(text, max)`, types `HistoryItem`, `HistoryMessage`, `TurnInput`; `answer/normalize.ts` `normalizeString`; `copy.ts` `NOT_CONNECTED`, `SCOUT_GONE`, `STOPPED`, `UNKNOWN_CODE`, `UNREACHABLE`; `flags.ts` caps; `types.ts` `Frame`. From Task 2: `cpuRatio`, `failure`, `intIn`, `json`, `pick`, `rng`, `runKnobs`, `soup`, `Json`.
- Produces: nothing another file imports.

This test watches code FE0a wrote earlier, so its first run is green; the mutation rows of Step 3 are the proof that it can fail. FE0a's `chatwire.test.ts` holds the examples and `chatwire-bounds.test.ts` the 10x-cap cases; nothing here repeats them.

- [ ] **Step 1: Write the test.** Create `tools/checks/agent/stress/chatwire.fuzz.test.ts` with exactly:

```ts
// ST-01, ST-03 and ST-07 for chatWire.ts: seeded structural fuzz of every parser (totality, closed vocabularies, caps,
// idempotence, no unseen code point, no prototype reached), the prefix property that stands in for "split at every
// byte", the request body's byte budget, the history rule at 10,000 messages, and the failure classifier on hostile text.
// FE0a's chatwire.test.ts and chatwire-bounds.test.ts hold the examples and the 10x-cap cases; nothing here repeats them.
// Mutation record:
//   seen red 2026-10-07: a claim status the client does not know passes through (closed vocabulary)
//   seen red 2026-10-07: a source title no longer cut at 300 (caps)
//   seen red 2026-10-07: the answer's lang flipped on every parse (idempotence)
//   seen red 2026-10-07: normalizeText keeps a "__proto__" key (a frame reaches a prototype)
//   seen red 2026-10-07: parseFrame "repairs" a payload that lacks its closing brace (a cut frame is delivered)
//   seen red 2026-10-07: parseAccepted without its mode check (a 202 with no mode is accepted)
//   seen red 2026-10-07: assembleBody drops at most one history item (`if` for `while`): the body passes 16 KiB
//   seen red 2026-10-07: buildHistory de-duplicates with indexOf (quadratic: ratio about 15)
//   seen red 2026-10-07: classifyFailure no longer cuts the server's sentence (a 1 MB detail reaches the dock)
//   seen red 2026-10-07: normalizeText builds arrays by spreading in a reduce (parseFrame quadratic)
//   seen red 2026-10-07: bytesOf without its catch (a BigInt digest throws out of assembleBody, X3-01)
//   seen red 2026-10-07: the empty check on the raw message (two U+200B are sent, X3-02)
import test from "node:test";
import assert from "node:assert/strict";
import {
  assembleBody, buildHistory, classifyFailure, cutText, parseAccepted, parseEnd, parseFrame,
} from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import type { HistoryItem, HistoryMessage, TurnInput } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { normalizeString } from "../../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { NOT_CONNECTED, SCOUT_GONE, STOPPED, UNKNOWN_CODE, UNREACHABLE } from "../../../../frontend/src/app/scout/agent/copy.ts";
import {
  ACTIONS_MAX, ANSWER_MAX_CHARS, BODY_MAX_BYTES, DETAIL_MAX, DIGEST_MAX_BYTES, FRAME_MAX_CHARS, HISTORY_ITEM_MAX, HISTORY_MAX_ITEMS,
  MESSAGE_MAX, QUOTE_MAX, SEQ_MAX, SOURCES_MAX, STEP_LABEL_MAX, SUGGESTIONS_MAX, SUGGESTION_MAX,
} from "../../../../frontend/src/app/scout/agent/flags.ts";
import type { Frame } from "../../../../frontend/src/app/scout/agent/types.ts";
import { cpuRatio, failure, intIn, json, pick, rng, runKnobs, soup } from "./prng.ts";
import type { Json } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Frames per property at scale 1 [S]. */
const FRAMES = 3_000 * scale;
/** Bodies per property at scale 1 [S]. */
const BODIES = 600 * scale;
/** A CPU-time ratio for 4x the input: linear reads about 4, quadratic about 16 [S]. */
const RATIO_MAX = 10;

/**
 * The shared strip set, written out from the spec list (knowledge part, K0a SQ4), so this test does not read the
 * module it judges: C0 except tab and newline, C1, U+200B to U+200F, U+202A to U+202E, U+2060, U+2066 to U+2069, U+FEFF,
 * U+E0000 to U+E007F.
 */
const UNSEEN_RANGES: readonly (readonly [number, number])[] = [
  [0x00, 0x08], [0x0b, 0x1f], [0x80, 0x9f], [0x200b, 0x200f], [0x202a, 0x202e], [0x2060, 0x2060], [0x2066, 0x2069], [0xfeff, 0xfeff], [0xe0000, 0xe007f],
];
const unseenIn = (s: string): number | null => {
  for (const ch of s) {
    const cp = ch.codePointAt(0) ?? 0;
    if (UNSEEN_RANGES.some(([lo, hi]) => cp >= lo && cp <= hi)) return cp;
  }
  return null;
};
const endsInsidePair = (s: string): boolean => {
  const last = s.charCodeAt(s.length - 1);
  return s.length > 0 && last >= 0xd800 && last <= 0xdbff;
};

/** Every string in a value, keys included. */
function strings(v: unknown, out: string[] = []): string[] {
  if (typeof v === "string") out.push(v);
  else if (Array.isArray(v)) for (const x of v) strings(x, out);
  else if (v !== null && typeof v === "object") for (const [k, x] of Object.entries(v)) { out.push(k); strings(x, out); }
  return out;
}

/** A frame-shaped value: a real frame of a random kind whose fields are replaced, at random, by hostile JSON. */
function frameLike(r: () => number): Json {
  const base: Record<string, Json> = pick<Record<string, Json>>(r, [
    { kind: "status", phase: "working" },
    { kind: "step", tool: "platform_help_lookup", label: "Looking", ok: true },
    { kind: "answer", blocks: [{ text: "t", claims: [{ text: "c", status: "stated", source_ids: ["s1"], quote: "q" }] }], suggestions: ["s"],
      sources: [{ id: "s1", host: "a.example.invalid", url: "", title: "T", publisher: "P", tier: "A", cls: "c", access: "read", fetched_at: "", published: "", stale: false, cited: true }],
      notices: ["ai_draft"], lang: "sv", partial: true },
    { kind: "intent", mode: "guide", steps: [{ action_id: "leads.view.set", args: { view: "table" }, tier: "T1", confirm: false }] },
    { kind: "refusal", code: "chat_off_topic", detail: "No." },
    { kind: "limit", left_today: 3, retry_after_s: 60 },
  ]);
  const seq = r() < 0.8 ? pick<Json>(r, [0, 1, 2, 7, SEQ_MAX]) : pick<Json>(r, [SEQ_MAX + 1, -1, 2.5, "3", Number.MAX_SAFE_INTEGER]);
  const out: Record<string, Json> = { seq, ...base };
  for (const key of Object.keys(out)) if (key !== "seq" && r() < (key === "kind" ? 0.03 : 0.12)) out[key] = json(r, 4, 6);
  if (r() < 0.3) Object.defineProperty(out, pick(r, ["__proto__", "constructor", "toString", "x"]), { value: json(r, 2, 3), enumerable: true, writable: true, configurable: true });
  const deepen = (v: Json): Json => (Array.isArray(v) ? v.map(deepen) : v !== null && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, deepen(x)])) : typeof v === "string" ? (r() < 0.05 ? "y".repeat(intIn(r, 100, 9_000)) : r() < 0.15 ? v + soup(r, 40) : v) : v);
  return deepen(out);
}

/** The closed-vocabulary and cap rules of one parsed frame. Returns the first broken rule, or "". */
function broken(f: Frame): string {
  if (!Number.isSafeInteger(f.seq) || f.seq < 0 || f.seq > SEQ_MAX) return `seq ${f.seq}`;
  switch (f.kind) {
    case "status":
      return ["checking", "working", "writing"].includes(f.phase) ? "" : `phase ${f.phase}`;
    case "step":
      return /^[a-z0-9_]{1,64}$/.test(f.tool) && f.label.length <= STEP_LABEL_MAX ? "" : "step";
    case "refusal":
      return /^[a-z_]{1,48}$/.test(f.code) && f.detail.length <= DETAIL_MAX ? "" : "refusal";
    case "limit":
      return [f.left_today === null || (Number.isInteger(f.left_today) && f.left_today >= 0 && f.left_today <= 99),
        f.retry_after_s === null || (Number.isInteger(f.retry_after_s) && f.retry_after_s >= 0 && f.retry_after_s <= 3_600)].every(Boolean) ? "" : "limit";
    case "intent":
      return ["guide", "act"].includes(f.mode) && f.steps.length >= 1 && f.steps.length <= 8
        && f.steps.every((s) => ["T0", "T1", "T2", "T3"].includes(s.tier) && Object.getPrototypeOf(s.args) === Object.prototype) ? "" : "intent";
    case "answer": {
      if (f.blocks.length > 16 || f.sources.length > SOURCES_MAX || f.suggestions.length > SUGGESTIONS_MAX || !["en", "sv"].includes(f.lang)) return "answer lists";
      if (f.suggestions.some((s) => s.length > SUGGESTION_MAX)) return "suggestion cap";
      for (const b of f.blocks) {
        if (b.text.length > ANSWER_MAX_CHARS || b.claims.length > 48) return "block cap";
        for (const c of b.claims) {
          if (!["stated", "inferred", "unknown"].includes(c.status)) return `claim status ${c.status}`;
          if (c.text.length > ANSWER_MAX_CHARS || (c.quote?.length ?? 0) > QUOTE_MAX || c.source_ids.length > 8) return "claim cap";
        }
      }
      for (const s of f.sources) {
        if (!["A", "B", "C", "unreviewed", "own"].includes(s.tier) || !["read", "reviewed", "link_only", "snippet", "own"].includes(s.access)) return "source vocabulary";
        if (s.title.length > 300 || s.url.length > 2_048 || s.host.length > 253 || s.publisher.length > 200) return "source cap";
      }
      return f.notices.every((n) => ["instructions_ignored", "source_unavailable", "module_stale", "ai_draft"].includes(n)) ? "" : "notice";
    }
  }
}

/** Seeded raw payloads: frame-shaped JSON most of the time, raw soup and random JSON the rest. */
function* payloads(r: () => number, n: number): Generator<[number, string]> {
  for (let i = 0; i < n; i++) {
    const roll = r();
    yield [i, roll < 0.8 ? JSON.stringify(frameLike(r)) : roll < 0.9 ? JSON.stringify(json(r, 5, 5)) : soup(r, 200)];
  }
}

test("parseFrame and parseEnd are total: closed vocabularies, caps, no unseen code point, no surrogate split by a cut", () => {
  const r = rng(seed);
  let parsed = 0;
  for (const [i, raw] of payloads(r, FRAMES)) {
    const where = failure(seed, i, raw);
    const f = parseFrame(raw);
    assert.ok(["done", "stopped", "refused", "limit", "failed"].includes(parseEnd(raw)), where);
    if (f === null) continue;
    parsed += 1;
    assert.equal(broken(f), "", where);
    for (const s of strings(f)) {
      assert.equal(unseenIn(s), null, `unseen U+${unseenIn(s)?.toString(16)} in ${JSON.stringify(s.slice(0, 40))}: ${where}`);
    }
  }
  assert.ok(parsed > FRAMES / 3, `only ${parsed} of ${FRAMES} payloads were frames: the generator is too hostile to test the parser`);
});

test("a parsed frame re-parses to itself (idempotence), and pretty-printed JSON, as multi-line data joins it, parses the same", () => {
  const r = rng(seed ^ 1);
  for (const [i, raw] of payloads(r, FRAMES)) {
    const f = parseFrame(raw);
    if (f === null) continue;
    const where = failure(seed, i, raw);
    assert.deepEqual(parseFrame(JSON.stringify(f)), f, where);
    const pretty = JSON.stringify(f, null, 1);
    if (pretty.length <= FRAME_MAX_CHARS) assert.deepEqual(parseFrame(pretty), f, where);
  }
});

test("hostile keys never reach a prototype: nothing lands on Object.prototype and every args object is a plain object", () => {
  const before = Object.getOwnPropertyNames(Object.prototype).sort();
  const r = rng(seed ^ 2);
  for (let i = 0; i < FRAMES; i++) {
    const steps = [{ action_id: "a.b", tier: "T1", args: json(r, 3, 4) }];
    const raw = `{"kind":"intent","seq":1,"mode":"act","__proto__":{"polluted":1},"steps":${JSON.stringify(steps)}}`
      .replace('"args":{', '"args":{"__proto__":{"polluted":2},"constructor":{"prototype":{"polluted":3}},');
    const f = parseFrame(raw);
    if (f === null || f.kind !== "intent") continue;
    for (const s of f.steps) {
      assert.equal(Object.getPrototypeOf(s.args), Object.prototype, failure(seed, i, raw));
      assert.equal(Object.hasOwn(s.args, "__proto__"), false, failure(seed, i, raw));
    }
  }
  assert.deepEqual(Object.getOwnPropertyNames(Object.prototype).sort(), before);
  assert.equal(({} as Record<string, unknown>).polluted, undefined);
});

test("a frame cut at any offset is never delivered; the end event cut at any offset is failed (the chunk-boundary property)", () => {
  const r = rng(seed ^ 3);
  let checked = 0;
  for (const [, raw] of payloads(r, 300 * scale)) {
    const f = parseFrame(raw);
    if (f === null) continue;
    const whole = JSON.stringify(f);
    for (let cut = 0; cut < whole.length; cut++) {
      assert.equal(parseFrame(whole.slice(0, cut)), null, failure(seed, cut, whole));
    }
    checked += 1;
  }
  const end = JSON.stringify({ status: "done" });
  for (let cut = 0; cut < end.length; cut++) assert.equal(parseEnd(end.slice(0, cut)), "failed", `end cut at ${cut}`);
  assert.ok(checked > 50, `only ${checked} frames were cut`);
});

test("parseAccepted is total and fails a 202 only for its turn or its mode", () => {
  const r = rng(seed ^ 4);
  for (let i = 0; i < FRAMES; i++) {
    const body: Record<string, Json> = { turn: pick<Json>(r, ["a".repeat(32), "A".repeat(32), "a".repeat(31), 7, null]), mode: pick<Json>(r, ["front", "scout", "deep", "x", null]) };
    for (const key of ["left_today", "chat_open", "extra", "__proto__"]) if (r() < 0.6) Object.defineProperty(body, key, { value: json(r, 2, 3), enumerable: true });
    const where = failure(seed, i, body);
    const a = parseAccepted(JSON.parse(JSON.stringify(body)));
    const good = body.turn === "a".repeat(32) && ["front", "scout", "deep"].includes(String(body.mode));
    assert.equal(a !== null, good, where);
    if (a === null) continue;
    assert.ok(a.left_today === null || (Number.isInteger(a.left_today) && a.left_today >= 0 && a.left_today <= 99), where);
    assert.ok(a.chat_open === null || typeof a.chat_open === "boolean", where);
  }
  for (const junk of [null, undefined, 1, "x", [], [{ turn: "a".repeat(32), mode: "front" }]]) assert.equal(parseAccepted(junk), null);
});

const SCOUT = "d".repeat(32);
const bytes = (v: unknown): number => new TextEncoder().encode(JSON.stringify(v)).length;

function turnInput(r: () => number): TurnInput {
  const filler = pick(r, ["x", String.fromCharCode(1), String.fromCodePoint(0x1f600), " "]);
  return {
    message: pick(r, ["", "  ", "hi", " a ", soup(r, 40), filler.repeat(intIn(r, MESSAGE_MAX - 2, MESSAGE_MAX + 2)), " ".repeat(5) + "x".repeat(MESSAGE_MAX) + " ".repeat(5)]),
    history: Array.from({ length: intIn(r, 0, 12) }, (): HistoryItem => ({ role: pick(r, ["user", "assistant"] as const), text: pick(r, [soup(r, 50), filler.repeat(HISTORY_ITEM_MAX)]) })),
    bound: pick(r, [null, SCOUT, "D".repeat(32), "x"]),
    screen: { route: "run", run: { phase: "x" }, board: { shown: 3 }, sources: {}, ui: { pad: soup(r, intIn(r, 0, 3_000)) } },
    actions: Array.from({ length: intIn(r, 0, 80) }, () => pick(r, ["leads.view.set", "a".repeat(48), "a".repeat(49), "Bad", soup(r, 10)])),
    lang: pick(r, ["", "en", "sv"] as const),
    turnId: "t".repeat(22),
  };
}

test("assembleBody: inside 16 KiB unless no history is left, never a refused part, history oldest-first, refusals for the right reason", () => {
  const r = rng(seed ^ 5);
  for (let i = 0; i < BODIES; i++) {
    const input = turnInput(r);
    const where = failure(seed, i, input);
    const out = assembleBody(input);
    // the shared strip first, as the server reads it (X3-02): a message of only unseen characters is empty
    const message = normalizeString(input.message).trim();
    if (!out.ok) {
      const reason = message === "" ? "empty" : message.length > MESSAGE_MAX ? "too_long" : "bad_scout";
      assert.equal(out.reason, reason, where);
      continue;
    }
    const b = out.body;
    assert.equal(b.message, message, where);
    assert.ok(b.message.length <= MESSAGE_MAX, where);
    assert.ok(bytes(b) <= BODY_MAX_BYTES || b.history.length === 0, `${bytes(b)} bytes with ${b.history.length} history items: ${where}`);
    assert.deepEqual(b.history, input.history.slice(input.history.length - b.history.length), `not the newest suffix: ${where}`);
    assert.ok(bytes(b.screen) <= DIGEST_MAX_BYTES, where);
    assert.equal(input.bound === null, b.scout === undefined, where);
    if (input.bound === null) for (const slice of ["run", "board", "sources"]) assert.equal(b.screen?.[slice], undefined, where);
    assert.ok((b.actions ?? []).length <= ACTIONS_MAX && new Set(b.actions).size === (b.actions ?? []).length, where);
    assert.ok((b.actions ?? []).every((a) => /^[a-z0-9_.]{1,48}$/.test(a)), where);
  }
});

test("assembleBody: a digest holding a BigInt or a cycle is dropped, never thrown (X3-01)", () => {
  const cycle: Record<string, unknown> = {};
  cycle.self = cycle;
  for (const screen of [{ ui: { n: 1n } }, cycle]) {
    const input: TurnInput = { message: "hi", history: [], bound: null, screen, actions: [], lang: "en", turnId: "t".repeat(22) };
    const out = assembleBody(input);
    assert.ok(out.ok && Object.keys(out.body.screen ?? {}).length === 0);
  }
});

test("assembleBody: a message of only unseen characters is empty, as the server will read it (X3-02)", () => {
  for (const message of [String.fromCodePoint(0x200b, 0x200b), String.fromCharCode(1).repeat(10), String.fromCodePoint(0x202e) + " "]) {
    const out = assembleBody({ message, history: [], bound: null, screen: {}, actions: [], lang: "en", turnId: "t".repeat(22) });
    assert.deepEqual(out, { ok: false, reason: "empty" });
  }
});

test("buildHistory: at most 8 items, exactly the filtered newest, each cut without a split pair, linear at 10,000 messages", () => {
  const r = rng(seed ^ 6);
  const tags = [null, SCOUT, "e".repeat(32)];
  const transcript = (n: number): HistoryMessage[] =>
    Array.from({ length: n }, () => ({ role: pick(r, ["user", "assistant"] as const), text: pick(r, ["", "  ", soup(r, 30), "y".repeat(HISTORY_ITEM_MAX - 1) + String.fromCodePoint(0x1f600)]), scoutTag: pick(r, tags) }));
  for (let i = 0; i < 200 * scale; i++) {
    const messages = transcript(intIn(r, 0, 40));
    const bound = pick(r, tags);
    const out = buildHistory(messages, bound);
    const expected = messages.filter((m) => (m.scoutTag === null || m.scoutTag === bound) && m.text.trim() !== "").slice(-HISTORY_MAX_ITEMS);
    assert.equal(out.length, expected.length, failure(seed, i, messages));
    out.forEach((item, k) => {
      assert.equal(item.text, cutText(expected[k]?.text ?? "", HISTORY_ITEM_MAX));
      assert.ok(item.text.length <= HISTORY_ITEM_MAX && !(endsInsidePair(item.text) && !endsInsidePair(expected[k]?.text ?? "")));
    });
  }
  const ratio = cpuRatio((n) => {
    const messages = transcript(n);
    return () => assert.ok(buildHistory(messages, SCOUT).length <= HISTORY_MAX_ITEMS);
  }, 10_000 * scale, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `buildHistory: 4x the transcript cost ${ratio.toFixed(1)}x the CPU time`);
});

const OURS = [NOT_CONNECTED, SCOUT_GONE, STOPPED, UNKNOWN_CODE, UNREACHABLE];

test("classifyFailure on hostile messages: a closed kind, our sentence or the server's cleaned and cut, never the raw code", () => {
  const r = rng(seed ^ 7);
  const big = String.fromCodePoint(0x202e) + "x".repeat(1_000_000);
  for (let i = 0; i < FRAMES; i++) {
    const f = {
      status: pick(r, [0, 400, 404, 413, 429, 500, 502, intIn(r, -1, 999)]),
      code: pick(r, ["aborted", "network", "not_found", "chat_off", "chat_limit_you", "http_502", soup(r, 20), "x".repeat(5_000)]),
      message: i % 500 === 0 ? big : pick(r, ["", "  ", soup(r, 600), "Fine."]),
    };
    const where = failure(seed, i, { ...f, message: f.message.slice(0, 60) });
    const out = classifyFailure(f, r() < 0.5);
    assert.ok(["not_connected", "scout_gone", "limited", "refused", "unreachable", "aborted", "failed"].includes(out.kind), where);
    const detail = cutText(normalizeString(f.message), DETAIL_MAX);
    assert.ok(OURS.includes(out.text) || out.text === detail, where);
    assert.ok(out.text.length <= DETAIL_MAX && unseenIn(out.text) === null, where);
    assert.ok(out.text !== f.code || OURS.includes(out.text) || out.text === detail, where);
  }
});

test("parseFrame is linear up to its cap: 4x the frame costs well under 16x the CPU time", () => {
  const ratio = cpuRatio((n) => {
    // n characters of JSON: n / 4 one-letter suggestions ("s", is four characters); 4n stays under FRAME_MAX_CHARS
    const raw = JSON.stringify({ kind: "answer", seq: 1, blocks: [{ text: "b", claims: [] }], suggestions: Array.from({ length: n / 4 }, () => "s"), sources: [] });
    return () => assert.ok(parseFrame(raw));
  }, 13_000, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `parseFrame: 4x the frame cost ${ratio.toFixed(1)}x the CPU time`);
});
```

- [ ] **Step 2: Run it.** `node --test tools/checks/agent/stress/chatwire.fuzz.test.ts`. Expected: `# tests 11`, `# pass 11`, `# fail 0`. A failure of `assembleBody: a digest holding a BigInt ...` or `... only unseen characters is empty ...` means FE0a's fix of X3-01 or X3-02 is not in the code: report it to FE0a's owner, do not weaken the test.
- [ ] **Step 3: Mutation rows C1 to C10.** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" C1 C2 C3 C4 C5 C6 C7 C8 C9 C10 C11 C12`. Expected twelve `RED` lines and `not red: 0` (about 10 s): C1 an unknown claim status passes (`parseFrame and parseEnd are total`), C2 a source title no longer cut (same test), C3 the answer's `lang` flipped on every parse (`a parsed frame re-parses to itself`), C4 `normalizeText` keeps `__proto__` (`hostile keys never reach a prototype`), C5 a payload without its closing brace is "repaired" (`a frame cut at any offset ...`), C6 no mode check in `parseAccepted` (`parseAccepted is total ...`), C7 `if` for `while` in the history trim (`assembleBody: inside 16 KiB ...`, about 19,000 bytes with 6 items), C8 a quadratic `indexOf` de-duplication in `buildHistory` (ratio about 14), C9 the server's sentence no longer cut (`classifyFailure on hostile messages`), C10 arrays built by spreading in a reduce (`parseFrame is linear up to its cap`, ratio about 20), C11 `bytesOf` without its catch (the X3-01 test: a BigInt digest throws), C12 the empty check on the raw message (the X3-02 test).
- [ ] **Step 4: Checkpoint.** Report the counts (11 pass) and the twelve RED lines. Never stage or commit.

### Task 4: `turnStream.ts` under event-order fuzz

**Files:**
- Create: `tools/checks/agent/stress/turnstream.fuzz.test.ts`

**Interfaces:**
- Consumes (FE0a): `turnStream.ts` `runTurnStream(env: StreamEnv, handlers: StreamHandlers, after = 0): { close(): void }`, types `LiveSource`, `StreamEnv`; `flags.ts` `FRAME_MAX_CHARS`, `MAX_REOPENS`, `TURN_DEADLINE_MS`. From Task 2: `failure`, `intIn`, `pick`, `rng`, `runKnobs`.
- Produces: nothing another file imports.

During a turn only the newest unclosed source dispatches, as a browser does; once the turn is over every source, closed or not, is made to fire again (the hostile case). The first run is green; the mutation rows prove it can fail.

- [ ] **Step 1: Write the test.** Create `tools/checks/agent/stress/turnstream.fuzz.test.ts` with exactly:

```ts
// ST-07 for the turn stream: seeded interleavings of open, message (next, replayed, duplicate, garbage, oversized),
// end, error (reconnecting or closed), clock advances and Stop, on a fake clock and fake sources. The rules hold for
// ANY order, so an order nobody wrote down is still covered. During a turn only the CURRENT source dispatches (the
// browser never fires a closed EventSource); after the turn ends, every source, closed or not, is made to fire again,
// which is the hostile case: nothing may reach the dock then.
// There is no byte-level parser on the client (the browser's EventSource splits the stream into `data` strings), so
// ST-07's "split at every byte" is the prefix property of chatwire.fuzz.test.ts.
// Mutation record:
//   seen red 2026-10-07: onEnd without its stopped guard (a second end reaches the dock)
//   seen red 2026-10-07: stop() no longer clears the deadline timer (a timer outlives the turn)
//   seen red 2026-10-07: the give-up threshold raised to MAX_REOPENS * 100 (an error storm reopens without bound)
//   seen red 2026-10-07: a frame at the last seq is delivered (`frame.seq < st.lastSeq`)
//   seen red 2026-10-07: abandon() no longer closes the source it gives up (two live sources)
//   seen red 2026-10-07: the turn deadline is ten times TURN_DEADLINE_MS
import test from "node:test";
import assert from "node:assert/strict";
import { runTurnStream } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import type { LiveSource, StreamEnv } from "../../../../frontend/src/app/scout/agent/turnStream.ts";
import { FRAME_MAX_CHARS, MAX_REOPENS, TURN_DEADLINE_MS } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Interleavings per run at scale 1 [S]: about 1.5 s on the plan author's machine. */
const SEQUENCES = 5_000 * scale;
/** Events per interleaving [S]. */
const STEPS = 60;
/** The three timers the policy may hold at once: reopen, stale, deadline. */
const TIMERS_MAX = 3;

class Source implements LiveSource {
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  ends: ((e: { data: string }) => void)[] = [];
  closed = false;
  addEventListener(_type: "end", listener: (e: { data: string }) => void): void {
    this.ends.push(listener);
  }
  close(): void {
    this.closed = true;
    this.readyState = 2;
  }
}

type Rig = {
  sources: Source[]; timers: Map<number, { at: number; fn: () => void }>; now: number; log: string[];
  seqs: number[]; terminal: number; closedByUs: boolean; opensSinceOpen: number; maxOpensSinceOpen: number;
};

function rig(r: () => number, throwRate: number): { rg: Rig; env: StreamEnv } {
  const rg: Rig = { sources: [], timers: new Map(), now: 0, log: [], seqs: [], terminal: 0, closedByUs: false, opensSinceOpen: 0, maxOpensSinceOpen: 0 };
  let next = 1;
  const env: StreamEnv = {
    url: (after) => `/e?after=${after}`,
    open: () => {
      if (r() < throwRate) throw new Error("no stream");
      const s = new Source();
      rg.sources.push(s);
      rg.opensSinceOpen += 1;
      rg.maxOpensSinceOpen = Math.max(rg.maxOpensSinceOpen, rg.opensSinceOpen);
      return s;
    },
    setTimer: (fn, ms) => {
      const id = next++;
      rg.timers.set(id, { at: rg.now + ms, fn });
      return id;
    },
    clearTimer: (h) => {
      if (typeof h === "number") rg.timers.delete(h);
    },
    random: r,
  };
  return { rg, env };
}

function advance(rg: Rig, ms: number): void {
  const to = rg.now + ms;
  for (;;) {
    let due: [number, { at: number; fn: () => void }] | undefined;
    for (const entry of rg.timers) if (entry[1].at <= to && (due === undefined || entry[1].at < due[1].at)) due = entry;
    if (due === undefined) break;
    rg.timers.delete(due[0]);
    rg.now = due[1].at;
    due[1].fn();
  }
  rg.now = to;
}

const live = (rg: Rig): Source[] => rg.sources.filter((s) => !s.closed);

/** One message payload: the next frame, a replay, a duplicate, garbage, an oversized frame or an unknown kind. */
function payload(r: () => number, last: number): string {
  const seq = pick(r, [last + 1, last + 1, last + 2, last, Math.max(0, last - 1), 0]);
  return pick(r, [
    JSON.stringify({ kind: "status", seq, phase: "working" }),
    JSON.stringify({ kind: "step", seq, tool: "t", label: "l", ok: true }),
    JSON.stringify({ kind: "nope", seq }),
    "{not json",
    JSON.stringify({ kind: "status", seq, phase: "working", pad: "x".repeat(FRAME_MAX_CHARS) }),
  ]);
}

/** Fires one event at the current (newest, unclosed) source, advances the clock, or presses Stop. */
function act(r: () => number, rg: Rig, stream: { close(): void }): string {
  const current = live(rg).at(-1);
  const roll = r();
  if (roll < 0.04) {
    rg.closedByUs = true;
    stream.close();
    return "stop";
  }
  if (roll < 0.3) {
    const ms = pick(r, [10, 1_000, 2_500, 5_000, 31_000, 61_000]);
    advance(rg, ms);
    return `advance ${ms}`;
  }
  if (current === undefined) return "no source";
  if (roll < 0.45) {
    current.readyState = 1;
    rg.opensSinceOpen = 0;
    current.onopen?.();
    return "open";
  }
  if (roll < 0.75) {
    const data = payload(r, rg.seqs.at(-1) ?? 0);
    current.onmessage?.({ data });
    return `message ${data.slice(0, 40)}`;
  }
  if (roll < 0.8) {
    const data = pick(r, ['{"status":"done"}', '{"status":"weird"}', "junk"]);
    for (const l of current.ends) l({ data });
    return `end ${data}`;
  }
  current.readyState = r() < 0.3 ? 2 : 0;
  current.onerror?.();
  return `error ${current.readyState}`;
}

/** After the turn is over: every source, closed or not, fires everything it can, and the clock runs far ahead. */
function afterTheEnd(rg: Rig): void {
  for (const s of rg.sources) {
    s.onopen?.();
    s.onmessage?.({ data: JSON.stringify({ kind: "status", seq: 9_999, phase: "working" }) });
    for (const l of s.ends) l({ data: '{"status":"done"}' });
    s.onerror?.();
  }
  advance(rg, 10 * TURN_DEADLINE_MS);
}

test("event-order fuzz: one terminal callback, increasing seq, nothing after the end, timers bounded and cleared", () => {
  const r = rng(seed);
  for (let i = 0; i < SEQUENCES; i++) {
    const { rg, env } = rig(r, i % 50 === 0 ? 0.5 : 0);
    const trace: string[] = [];
    const where = (): string => failure(seed, i, trace.slice(-12).join(" | "));
    const over = (): boolean => rg.terminal > 0 || rg.closedByUs;
    const stream = runTurnStream(env, {
      onFrame: (f) => {
        assert.ok(!over(), `a frame after the end: ${where()}`);
        rg.seqs.push(f.seq);
      },
      onEnd: (status) => {
        assert.ok(!over(), `an end after the end: ${where()}`);
        rg.terminal += 1;
        rg.log.push(`end:${status}`);
      },
      onGiveUp: (reason) => {
        assert.ok(!over(), `a give-up after the end: ${where()}`);
        rg.terminal += 1;
        rg.log.push(`giveup:${reason}`);
      },
    });
    for (let step = 0; step < STEPS && !over(); step++) {
      trace.push(act(r, rg, stream));
      assert.ok(rg.timers.size <= TIMERS_MAX, `${rg.timers.size} timers pending: ${where()}`);
      assert.ok(live(rg).length <= 1, `${live(rg).length} live sources: ${where()}`);
      assert.ok(rg.maxOpensSinceOpen <= MAX_REOPENS + 1, `${rg.maxOpensSinceOpen} sources opened with no open between: ${where()}`);
      assert.ok(over() || rg.now < TURN_DEADLINE_MS, `the turn outlived its deadline: ${where()}`);
    }
    if (!over()) advance(rg, TURN_DEADLINE_MS);
    assert.ok(over(), `the turn never ended: ${where()}`);
    assert.ok(rg.terminal <= 1, `${rg.terminal} terminal callbacks: ${where()}`);
    assert.equal(rg.timers.size, 0, `timers left after the end: ${where()}`);
    assert.equal(live(rg).length, 0, `a source left open after the end: ${where()}`);
    for (let k = 1; k < rg.seqs.length; k++) assert.ok((rg.seqs[k] ?? 0) > (rg.seqs[k - 1] ?? 0), `seq not increasing ${rg.seqs.join(",")}: ${where()}`);
    afterTheEnd(rg);
    assert.ok(rg.terminal <= 1, `a terminal callback after the end: ${where()}`);
  }
});

test("an error storm of 10,000 consecutive errors opens at most MAX_REOPENS + 1 sources and gives up once", () => {
  const r = rng(seed ^ 0x5a5a);
  const { rg, env } = rig(r, 0);
  let gaveUp = 0;
  runTurnStream(env, { onFrame: () => assert.fail("no frame was sent"), onEnd: () => assert.fail("no end was sent"), onGiveUp: () => (gaveUp += 1) });
  for (let i = 0; i < 10_000 * scale; i++) {
    const current = live(rg).at(-1);
    if (current !== undefined) {
      current.readyState = intIn(r, 0, 1) === 0 ? 0 : 2;
      current.onerror?.();
    } else {
      advance(rg, 31_000);
    }
  }
  assert.ok(rg.sources.length <= MAX_REOPENS + 1, `${rg.sources.length} sources opened`);
  assert.equal(gaveUp, 1);
  assert.equal(rg.timers.size, 0);
  assert.equal(live(rg).length, 0);
});
```

- [ ] **Step 2: Run it.** `node --test tools/checks/agent/stress/turnstream.fuzz.test.ts`. Expected: `# pass 2`, `# fail 0` (about 0.5 s).
- [ ] **Step 3: Mutation rows T1 to T6.** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" T1 T2 T3 T4 T5 T6`. Expected six `RED` lines and `not red: 0`: T1 `onEnd` without its stopped guard (`an end after the end`), T2 the deadline timer not cleared by `stop()` (`timers left after the end`), T3 the give-up threshold raised a hundredfold (`5 sources opened`, the error-storm test), T4 a frame at the last seq delivered (`seq not increasing`), T5 `abandon()` without `es.close()` (`a source left open after the end`), T6 the deadline ten times longer (`the turn outlived its deadline`).
- [ ] **Step 4: Checkpoint.** Report the counts and the six RED lines. Never stage or commit.

### Task 5: `machine.ts` in long frozen walks

**Files:**
- Create: `tools/checks/agent/stress/machine.fuzz.test.ts`

**Interfaces:**
- Consumes (FE0a): `machine.ts` `INITIAL_STATE`, `reduce(s: DockState, e: DockEvent): DockState`, types `DockEvent`, `DockState`; `chatWire.ts` `parseFrame`, type `TurnFailure`; `flags.ts` `FRAME_MAX_CHARS`, `MESSAGE_MAX`, `TRANSCRIPT_MAX`. From Task 2: `failure`, `intIn`, `pick`, `rng`, `runKnobs`, `soup`.
- Produces: nothing another file imports.

FE0a's `machine-walk.test.ts` already checks the structural rules after every event over 400 short walks; this file adds what only a long conversation shows. The draft rule is deliberate: the composer's `maxLength` is the cap, and a reducer that cut the draft would leave the textarea and the state disagreeing, so the property is "kept exactly as typed".

- [ ] **Step 1: Write the test.** Create `tools/checks/agent/stress/machine.fuzz.test.ts` with exactly:

```ts
// Extends FE0a's machine-walk.test.ts (which holds the structural rules after every event) with what a long
// conversation needs: the reducer never mutates its arguments (TS-05: state and event are deep-frozen), the transcript
// stays at TRANSCRIPT_MAX with unique ids and the newest message last, its text stays inside a bound that follows from
// the parsers' caps, and the draft is kept exactly as typed (the composer's maxLength is the cap: a reducer that cut it
// would leave the textarea and the state disagreeing).
// A walk mixes whole turns (send, frames, end) with every other event as noise, so it reaches the transcript cap; the
// frames come from parseFrame over seeded payloads, so the walk sees what the real parser lets through.
// Mutation record:
//   seen red 2026-10-07: the step reducer pushes onto the frozen work log (TypeError: object is not extensible)
//   seen red 2026-10-07: the transcript keeps TRANSCRIPT_MAX + 1 messages
//   seen red 2026-10-07: every assistant reply has the id "assistant" (duplicate ids)
//   seen red 2026-10-07: onDraft cuts the draft to 2,000 characters
import test from "node:test";
import assert from "node:assert/strict";
import { INITIAL_STATE, reduce } from "../../../../frontend/src/app/scout/agent/machine.ts";
import type { DockEvent, DockState } from "../../../../frontend/src/app/scout/agent/machine.ts";
import { parseFrame } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import type { TurnFailure } from "../../../../frontend/src/app/scout/agent/chatWire.ts";
import { FRAME_MAX_CHARS, MESSAGE_MAX, TRANSCRIPT_MAX } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Walks and steps per walk at scale 1 [S]: 40 x 400 steps reach the transcript cap in most walks. */
const WALKS = 40 * scale;
const STEPS = 400;
/** What one message can hold: a sent text is at most MESSAGE_MAX (assembleBody refuses more), an answer at most one frame. */
const MESSAGE_TEXT_MAX = Math.max(MESSAGE_MAX, FRAME_MAX_CHARS);

function deepFreeze<T>(value: T): T {
  if (value !== null && typeof value === "object" && !Object.isFrozen(value)) {
    Object.freeze(value);
    for (const v of Object.values(value)) deepFreeze(v);
  }
  return value;
}

/** One frame event from the real parser; a payload it drops becomes a `stale` event. */
function frameEvent(r: () => number, kind: string): DockEvent {
  const seq = intIn(r, 1, 50);
  const raw: Record<string, unknown> = {
    status: { kind, seq, phase: "working" },
    step: { kind, seq, tool: "t", label: soup(r, 40), ok: true },
    answer: { kind, seq, blocks: [{ text: soup(r, 80), claims: [{ text: "x" + soup(r, 60), status: "inferred", source_ids: [] }] }], sources: [], suggestions: [], notices: [], lang: "en" },
    intent: { kind, seq, mode: pick(r, ["guide", "act"]), steps: [{ action_id: "a.b", tier: "T1", args: {} }] },
    refusal: { kind, seq, code: "chat_off_topic", detail: soup(r, 50) },
    limit: { kind, seq, left_today: intIn(r, 0, 5), retry_after_s: pick(r, [null, 60]) },
  };
  const frame = parseFrame(JSON.stringify(raw[kind]));
  return frame === null ? { type: "stale" } : { type: "frame", frame };
}

const failureOf = (kind: TurnFailure["kind"]): TurnFailure => ({ kind, code: "c", text: "sentence", retryAfterS: null });

/** A whole turn as the dock sends it, ending as most turns do. */
function turn(r: () => number, id: string): DockEvent[] {
  return [
    { type: "open" },
    { type: "send", id, text: pick(r, ["hi", "x".repeat(MESSAGE_MAX), soup(r, 30) + "q"]), scoutTag: pick(r, [null, "a".repeat(32)]) },
    { type: "accepted", turn: "t".repeat(32), leftToday: pick(r, [null, 3]) },
    frameEvent(r, "status"), frameEvent(r, "step"), frameEvent(r, pick(r, ["answer", "answer", "answer", "intent", "refusal", "limit"])),
    { type: "end", status: pick(r, ["done", "done", "done", "done", "stopped", "refused", "limit", "failed"] as const) },
    // the limited phase ends with its countdown in the dock; here at once, so the next turn can be sent
    { type: "limit_over" },
  ];
}

/** Every other event, as noise between turns. */
function noise(r: () => number, id: string): DockEvent {
  return pick<DockEvent>(r, [
    { type: "open" }, { type: "close" }, { type: "draft", text: pick(r, ["", "typed", soup(r, 20)]) },
    { type: "send", id, text: "again", scoutTag: null }, { type: "accepted", turn: "u".repeat(32), leftToday: null },
    frameEvent(r, pick(r, ["status", "step", "answer", "intent", "refusal", "limit"])),
    { type: "end", status: pick(r, ["done", "stopped", "refused", "limit", "failed"] as const) },
    { type: "stale" }, { type: "reconnected" }, { type: "give_up" },
    { type: "post_failed", failure: failureOf(pick(r, ["not_connected", "scout_gone", "limited", "refused", "unreachable", "aborted", "failed"] as const)) },
    { type: "stop" }, { type: "show_me" }, { type: "do_it" }, { type: "autostart" }, { type: "handover" }, { type: "pause" }, { type: "resume" },
    { type: "plan_done" }, { type: "plan_failed", ran: 1 }, { type: "limit_over" }, { type: "set_act_allowed", on: r() < 0.5 },
    // clear empties the transcript: rare, or no walk would reach the cap this file tests
    r() < 0.05 ? { type: "clear" } : { type: "stale" },
  ]);
}

test("long walks: the reducer never mutates its frozen arguments; the transcript stays bounded, newest last, ids unique", () => {
  const r = rng(seed);
  let n = 0;
  const nextId = (): string => `m${n++}`;
  let reachedCap = 0;
  for (let walk = 0; walk < WALKS; walk++) {
    let s: DockState = deepFreeze({ ...INITIAL_STATE });
    let atCap = false;
    const trace: string[] = [];
    for (let step = 0; step < STEPS; step++) {
      const events: DockEvent[] = r() < 0.7 ? turn(r, nextId()) : [noise(r, nextId())];
      for (const raw of events) {
        const event = deepFreeze(raw);
        trace.push(event.type);
        const where = (): string => failure(seed, walk, trace.slice(-10).join(","));
        let next: DockState;
        try {
          next = reduce(s, event);
        } catch (error) {
          assert.fail(`reduce threw ${String(error)}: ${where()}`);
        }
        assert.ok(next.messages.length <= TRANSCRIPT_MAX, `${next.messages.length} messages: ${where()}`);
        const ids = next.messages.map((m) => m.id);
        assert.equal(new Set(ids).size, ids.length, `duplicate message ids: ${where()}`);
        const chars = next.messages.reduce((sum, m) => sum + m.text.length, 0);
        assert.ok(chars <= TRANSCRIPT_MAX * MESSAGE_TEXT_MAX, `${chars} characters in the transcript: ${where()}`);
        if (event.type === "send" && next !== s) assert.equal(next.messages.at(-1)?.id, event.id, `the sent message is not last: ${where()}`);
        s = deepFreeze(next);
        atCap ||= s.messages.length === TRANSCRIPT_MAX;
      }
    }
    if (atCap) reachedCap += 1;
  }
  assert.ok(reachedCap > WALKS / 2, `only ${reachedCap} of ${WALKS} walks reached the transcript cap: the walk is too short to test it`);
});

test("the draft is kept exactly as typed, a 10 MB draft included, and typing never adds to the transcript", () => {
  const r = rng(seed ^ 1);
  for (let i = 0; i < 2_000 * scale; i++) {
    const text = pick(r, ["", soup(r, 50), "y".repeat(MESSAGE_MAX + intIn(r, 1, 50))]);
    const s = reduce(reduce(INITIAL_STATE, { type: "open" }), { type: "draft", text });
    assert.equal(s.draft, text, failure(seed, i, text));
    assert.equal(s.messages.length, 0, "typing never adds to the transcript");
  }
  const huge = "z".repeat(10_000_000);
  assert.equal(reduce(INITIAL_STATE, { type: "draft", text: huge }).draft.length, 10_000_000);
});
```

- [ ] **Step 2: Run it.** `node --test tools/checks/agent/stress/machine.fuzz.test.ts`. Expected: `# pass 2`, `# fail 0` (about 0.8 s). A failure `only N of 40 walks reached the transcript cap` means a change in FE0a's reducer makes turns fail more often: report it, do not lower the bar.
- [ ] **Step 3: Mutation rows M1 to M4.** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" M1 M2 M3 M4`. Expected four `RED` lines and `not red: 0`: M1 the step reducer pushes onto the frozen work log (`reduce threw TypeError: Cannot add property 0, object is not extensible`), M2 the transcript keeps 201 (`201 messages`), M3 every reply has the id `assistant` (`duplicate message ids`), M4 the draft cut at 2,000 (the draft test).
- [ ] **Step 4: Checkpoint.** Report the counts and the four RED lines. Never stage or commit.

### Task 6: `answer/normalize.ts` and `answer/inline.ts`, and the corpus parity fuzz

**Files:**
- Create: `tools/checks/agent/stress/normalize.fuzz.test.ts`, `tools/checks/agent/stress/inline.fuzz.test.ts`

**Interfaces:**
- Consumes (FE0a): `answer/normalize.ts` `normalizeString(text: string): string`, `normalizeText(value: unknown, depth = 0): unknown`; `answer/inline.ts` `newBudget(chars?, nodes?)`, `parseBody(text, b?): { blocks: BodyBlock[]; shortened: boolean }`, types `BodyBlock`, `BodyInline`; `flags.ts` `ANSWER_MAX_CHARS`, `ANSWER_MAX_DEPTH`, `ANSWER_MAX_NODES`; `tools/checks/agent/corpus.ts` `loadCorpus()`, `loadStripCorpus()` (both throw when their file is missing: a missing corpus is a failure, never a skip). From Task 2: `cpuRatio`, `failure`, `intIn`, `pick`, `rng`, `runKnobs`, `soup`.
- Produces: nothing another file imports.

The parity properties use the Python side's own output as the oracle: each row of K0a's `strip_corpus.json` was generated in Python from `STRIPPED_RANGES`, so "the stripped rows vanish and the kept rows stay, wherever they are inserted into BE0's corpus texts" is a cross-language property that needs no subprocess. NFC can grow a string: U+FB2C becomes three UTF-16 units (measured over every code point), so the growth bound is 3x, not "never longer" (reviewer A4's suggestion would be red on correct code).

- [ ] **Step 1: Write the normalize test.** Create `tools/checks/agent/stress/normalize.fuzz.test.ts` with exactly:

```ts
// ST-01 and ST-03 for answer/normalize.ts, and the corpus parity fuzz. FE0a's normalize.test.ts holds the examples, the
// shared corpus and K0a's 33 boundary rows; this file adds seeded scale (20,000 strings), idempotence, a growth bound,
// a CPU-time ratio over an object with 100,000 keys, the key-collision rule, and two parity properties that use the
// Python side's own output as the oracle: K0a's strip_corpus.json (each row's `normalised` was generated in Python from
// STRIPPED_RANGES) and BE0's hostile_corpus.json (read only; its secret- and token-shaped cases are skipped, so no
// key-shaped string can reach a failure line).
// Mutation record:
//   seen red 2026-10-07: NFC before the strip (idempotence: e, ZWSP, combining acute needs two passes)
//   seen red 2026-10-07: normalizeText counts the output keys for every key (quadratic: ratio about 16)
//   seen red 2026-10-07: the first of two colliding keys wins (`if (!(clean in out))`)
//   seen red 2026-10-07: the stripped range U+2066 to U+2069 narrowed to U+2066 to U+2068 (parity with the Python rows)
import test from "node:test";
import assert from "node:assert/strict";
import { normalizeString, normalizeText } from "../../../../frontend/src/app/scout/agent/answer/normalize.ts";
import { loadCorpus, loadStripCorpus } from "../corpus.ts";
import { cpuRatio, failure, intIn, pick, rng, runKnobs, soup } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Strings per property at scale 1 [S]. */
const STRINGS = 20_000 * scale;
/** The worst NFC growth of one UTF-16 unit is 3 (U+FB2C, measured over every code point on 2026-10-07 with Node 25.8.2). */
const NFC_GROWTH_MAX = 3;
/** A CPU-time ratio for 4x the keys: linear reads about 4, quadratic about 16 [S]. */
const RATIO_MAX = 10;

const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/u;

test("normalizeString over 20,000 seeded strings: idempotent, nothing unseen survives, at most 3x longer, NFC", () => {
  const r = rng(seed);
  for (let i = 0; i < STRINGS; i++) {
    const s = soup(r, 64);
    const once = normalizeString(s);
    const where = failure(seed, i, s);
    assert.equal(normalizeString(once), once, where);
    assert.doesNotMatch(once, UNSEEN, where);
    assert.ok(once.length <= NFC_GROWTH_MAX * s.length, where);
    assert.equal(once.normalize("NFC"), once, where);
  }
});

test("normalizeText is linear in the number of keys: 4x the keys well under 16x the CPU time, and 100,000 keys are all kept", () => {
  const wide = (n: number): Record<string, string> => {
    const out: Record<string, string> = {};
    for (let k = 0; k < n; k++) out[`k${k}${String.fromCodePoint(0x200b)}`] = `v${k}`;
    return out;
  };
  const ratio = cpuRatio((n) => {
    const value = wide(n);
    return () => assert.equal(Object.keys(normalizeText(value) as object).length, n);
  }, 2_500 * scale, 4, RATIO_MAX);
  assert.ok(ratio < RATIO_MAX, `normalizeText: 4x the keys cost ${ratio.toFixed(1)}x the CPU time`);
  assert.equal(Object.keys(normalizeText(wide(100_000)) as object).length, 100_000);
});

test("two keys that normalise to one: the later key wins, as JSON.parse's own duplicate rule does", () => {
  const zw = String.fromCodePoint(0x200b);
  assert.deepEqual(normalizeText({ a: 1, [`a${zw}`]: 2 }), { a: 2 });
  assert.deepEqual(normalizeText({ [`a${zw}`]: 2, a: 1 }), { a: 1 });
  assert.deepEqual(normalizeText(JSON.parse('{"a":1,"a":3}')), { a: 3 });
});

/** K0a's rows as code points: which ones the Python side strips, which it keeps. */
function stripTable(): { stripped: number[]; kept: number[] } {
  const stripped: number[] = [], kept: number[] = [];
  for (const row of loadStripCorpus()) {
    const middle = [...row.text][1]?.codePointAt(0);
    if (middle === undefined) continue;
    (row.normalised === row.text ? kept : stripped).push(middle);
  }
  return { stripped, kept };
}

/** BE0's corpus, short cases only, without the secret- and token-shaped ones. */
function shortCases(): { id: string; text: string }[] {
  return loadCorpus().filter((c) => c.text.length <= 4_096 && !/^(key|hex|secret|token)/.test(c.id));
}

test("parity with the Python rows: K0a's stripped code points vanish and its kept ones stay, wherever they are inserted", () => {
  const { stripped, kept } = stripTable();
  assert.ok(stripped.length >= 9 && kept.length >= 9 && stripped.length + kept.length >= 30, `${stripped.length} stripped and ${kept.length} kept rows`);
  const cases = shortCases();
  const r = rng(seed ^ 1);
  for (let i = 0; i < 2_000 * scale; i++) {
    const base = pick(r, cases);
    const chars = [...base.text];
    const inserted: number[] = [];
    for (let k = intIn(r, 1, 6); k > 0; k--) {
      const cp = pick(r, r() < 0.6 ? stripped : kept);
      chars.splice(intIn(r, 0, chars.length), 0, String.fromCodePoint(cp));
      inserted.push(cp);
    }
    const where = `case ${base.id}, inserted ${inserted.map((c) => c.toString(16)).join(" ")}, iteration ${i}, seed ${seed}`;
    const out = normalizeString(chars.join(""));
    // a stripped row vanishes: the result is the clean base with the kept insertions only
    assert.equal(out, normalizeString(chars.filter((ch) => !stripped.includes(ch.codePointAt(0) ?? -1)).join("")), where);
    // a kept row stays: each kept code point occurs as often as in the clean base plus the times it was inserted
    const count = (text: string, cp: number): number => [...text].filter((ch) => ch.codePointAt(0) === cp).length;
    const clean = normalizeString(base.text);
    for (const cp of new Set(inserted.filter((c) => kept.includes(c)))) {
      assert.equal(count(out, cp), count(clean, cp) + inserted.filter((c) => c === cp).length, where);
    }
  }
});

test("parity of concatenation over BE0's corpus: cleaning two texts then joining them is cleaning the join", () => {
  const cases = shortCases();
  const r = rng(seed ^ 2);
  for (let i = 0; i < 2_000 * scale; i++) {
    const a = pick(r, cases), b = pick(r, cases);
    const glue = pick(r, ["", String.fromCodePoint(0x0301), String.fromCodePoint(0x200b), soup(r, 4)]);
    assert.equal(normalizeString(a.text + glue + b.text), normalizeString(normalizeString(a.text) + normalizeString(glue) + normalizeString(b.text)),
      `cases ${a.id} + ${b.id}, iteration ${i}, seed ${seed}`);
  }
});
```

- [ ] **Step 2: Write the inline test.** Create `tools/checks/agent/stress/inline.fuzz.test.ts` with exactly:

```ts
// ST-03 for answer/inline.ts over 100,000 seeded inputs from the grammar's own alphabet (letters, space, `*`, `**`,
// backtick, newline, `# `, `- `, `1. `, a fence, indentation). FE0a's inline.test.ts holds the examples and the hostile
// corpus, inline-scale.test.ts the CPU-time ratios; this file adds the properties that hold for every input: the AST is
// closed, emphasis nests at most ANSWER_MAX_DEPTH deep and lists at most 2, the node count stays within
// ANSWER_MAX_NODES, the same input gives the same AST, and no letter is lost or invented (conservation: every `a` and
// `b` of the input is in the AST, except on a fence line, whose info string the grammar drops on purpose, SQ5).
// Mutation record:
//   seen red 2026-10-07: a heading drops the first character after `# ` (conservation)
//   seen red 2026-10-07: spend() allows one node past the budget (`b.nodes < 0`): 501 nodes
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseBody } from "../../../../frontend/src/app/scout/agent/answer/inline.ts";
import type { BodyBlock, BodyInline } from "../../../../frontend/src/app/scout/agent/answer/inline.ts";
import { ANSWER_MAX_CHARS, ANSWER_MAX_DEPTH, ANSWER_MAX_NODES } from "../../../../frontend/src/app/scout/agent/flags.ts";
import { failure, intIn, pick, rng, runKnobs } from "./prng.ts";

const { seed, scale } = runKnobs();
/** Short inputs per run at scale 1 [S]: the spec's 100,000. */
const INPUTS = 100_000 * scale;
/** Long inputs (up to 20,000 units, past the 16 KiB cut) per run at scale 1 [S]. */
const LONG_INPUTS = 200 * scale;
const ALPHABET: readonly string[] = ["a", "b", " ", "*", "**", "`", "\n", "\n\n", "# ", "## ", "- ", "  - ", "1. ", "`".repeat(3), "    "];

type Census = { nodes: number; emDepth: number; listDepth: number; letters: string; unknown: string[] };

function inlineCensus(nodes: readonly BodyInline[], depth: number, c: Census): void {
  for (const n of nodes) {
    c.nodes += 1;
    if (n.t === "text" || n.t === "code") c.letters += n.v;
    else if (n.t === "strong" || n.t === "em") {
      c.emDepth = Math.max(c.emDepth, depth + 1);
      inlineCensus(n.c, depth + 1, c);
    } else if (n.t !== "br") c.unknown.push(JSON.stringify(n).slice(0, 40));
  }
}

function blockCensus(blocks: readonly BodyBlock[], listDepth: number, c: Census): void {
  for (const b of blocks) {
    c.nodes += 1;
    if (b.t === "p") inlineCensus(b.c, 0, c);
    else if (b.t === "code") c.letters += b.v;
    else if (b.t === "list") {
      c.listDepth = Math.max(c.listDepth, listDepth + 1);
      for (const item of b.items) blockCensus(item, listDepth + 1, c);
    } else c.unknown.push(JSON.stringify(b).slice(0, 40));
  }
}

const census = (blocks: readonly BodyBlock[]): Census => {
  const c: Census = { nodes: 0, emDepth: 0, listDepth: 0, letters: "", unknown: [] };
  blockCensus(blocks, 0, c);
  return c;
};

/** The letters the grammar must keep: every `a` and `b`, except on a fence line (its info string is dropped). */
const keptLetters = (text: string): string =>
  text.split("\n").filter((line) => !/^ {0,3}`{3}/.test(line)).join("").replace(/[^ab]/g, "");

function check(text: string, i: number, s: number): void {
  const where = failure(s, i, text);
  const out = parseBody(text, newBudget());
  const c = census(out.blocks);
  assert.deepEqual(c.unknown, [], where);
  assert.ok(c.emDepth <= ANSWER_MAX_DEPTH, `emphasis ${c.emDepth} deep: ${where}`);
  assert.ok(c.listDepth <= 2, `lists ${c.listDepth} deep: ${where}`);
  assert.ok(c.nodes <= ANSWER_MAX_NODES, `${c.nodes} nodes: ${where}`);
  assert.deepEqual(parseBody(text, newBudget()), out, `not deterministic: ${where}`);
  if (!out.shortened) assert.equal(c.letters.replace(/[^ab]/g, "").length, keptLetters(text).length, `a letter was lost or invented: ${where}`);
}

test("100,000 seeded inputs: a closed AST, bounded depth and nodes, deterministic, no letter lost or invented", () => {
  const r = rng(seed);
  for (let i = 0; i < INPUTS; i++) {
    let text = "";
    const length = intIn(r, 0, 60);
    while (text.length < length) text += pick(r, ALPHABET);
    check(text, i, seed);
  }
});

test("long inputs past the 16 KiB cut: the same properties, and the cut is reported", () => {
  const r = rng(seed ^ 1);
  for (let i = 0; i < LONG_INPUTS; i++) {
    let text = "";
    const length = intIn(r, 1_000, 20_000);
    const family = pick(r, [ALPHABET, ["a", "\n\n"], ["- a\n", "  - b\n"], ["*a", "**", " "], ["`a", "b`"], ["# a\n"]]);
    while (text.length < length) text += pick(r, family);
    check(text, i, seed);
    if (text.length > ANSWER_MAX_CHARS) assert.equal(parseBody(text, newBudget()).shortened, true, failure(seed, i, text));
  }
});
```

- [ ] **Step 3: Run them.** `node --test tools/checks/agent/stress/normalize.fuzz.test.ts tools/checks/agent/stress/inline.fuzz.test.ts`. Expected: `# pass 7`, `# fail 0` (5 and 2; about 1 s). `strip_corpus.json is not written yet` or `hostile_corpus.json is not written yet` means K0a or BE0 has not landed: stop and report BLOCKED.
- [ ] **Step 4: Mutation rows N1 to N4, I1 and I2.** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" N1 N2 N3 N4 I1 I2`. Expected six `RED` lines and `not red: 0` (N2 alone takes about 30 s: the quadratic mutant is slow by design): N1 NFC before the strip (`normalizeString over 20,000 seeded strings`), N2 `Object.keys(out)` counted for every key (the linearity test, ratio about 20), N3 the first of two colliding keys wins, N4 the stripped range U+2066 to U+2069 narrowed to U+2068 (the Python-rows parity test names the case and the inserted code points), I1 a heading drops its first character (`a letter was lost or invented`), I2 `spend()` allows one node past the budget (`501 nodes`).
- [ ] **Step 5: Checkpoint.** Report the counts and the six RED lines. Never stage or commit.

### Task 7: The no-network proof and the node stress gate

**Files:**
- Create: `tools/checks/agent/stress/nonetwork.test.ts`

**Interfaces:**
- Consumes (FE0a): every pure module, imported dynamically AFTER the stubs: `flags`, `copy`, `answer/normalize`, `answer/inline`, `chatWire`, `turnStream`, `machine`; (FE0b) `answer/marks`, `labels`, `dockShared`. Node built-ins `node:child_process`, `node:dgram`, `node:dns`, `node:http`, `node:https`, `node:module` (`syncBuiltinESMExports`), `node:net`, `node:tls`.
- Produces: nothing another file imports.

This is the TypeScript twin of the backend's offline proof (X2) and the run-time half of TS-04: the static guard of FE0a reads the source, this watches the process. `crypto.getRandomValues` stays available: it is the one randomness TS-04 allows (`newTurnId`). `chatClient.ts` and the components are not pure and are not loaded (`chatClient.ts` imports `../engineClient` without a suffix, which `node --test` cannot resolve; FE0a SQ13).

- [ ] **Step 1: Write the test.** Create `tools/checks/agent/stress/nonetwork.test.ts` with exactly:

```ts
// The TypeScript twin of the backend's offline proof (X2), and the run-time half of TS-04 and TEST-03: every network
// door, subprocess door, clock, random source and timer of this process is replaced by a stub that records the call and
// throws, the pure modules are imported only AFTER that (so an import-time side effect is caught too), and every pure
// entry point is called once. The static guard (FE0a static.test.ts) reads the source; this watches the process.
// `crypto.getRandomValues` stays: it is the one randomness TS-04 allows (newTurnId).
// Mutation record:
//   seen red 2026-10-07: copy.ts calls globalThis.fetch at import ("fetch" recorded, the import throws)
//   seen red 2026-10-07: machine.ts reads Date.now() in `settle` ("Date.now" recorded during the smoke)
import test from "node:test";
import assert from "node:assert/strict";
import childProcess from "node:child_process";
import dgram from "node:dgram";
import dns from "node:dns";
import http from "node:http";
import https from "node:https";
import { syncBuiltinESMExports } from "node:module";
import net from "node:net";
import tls from "node:tls";

/** Every call to a stubbed door, in order. Each stub records first and then throws, so a caught throw is still seen. */
const calls: string[] = [];
const refuse = (name: string) => (..._args: unknown[]): never => {
  calls.push(name);
  throw new Error(`X3 no-network: ${name} was called`);
};

/** Replaces `obj[key]` with a refusing stub; returns the restore. */
function stub(obj: object, key: string, name: string): () => void {
  const had = Object.getOwnPropertyDescriptor(obj, key);
  Object.defineProperty(obj, key, { value: refuse(name), writable: true, configurable: true });
  return () => (had === undefined ? Reflect.deleteProperty(obj, key) : Object.defineProperty(obj, key, had));
}

// the network and subprocess doors: installed for the whole file, before any pure module is imported
for (const key of ["fetch", "XMLHttpRequest", "EventSource", "WebSocket"]) stub(globalThis, key, key);
for (const [mod, name, keys] of [
  [net, "net", ["connect", "createConnection"]], [http, "http", ["request", "get"]], [https, "https", ["request", "get"]],
  [tls, "tls", ["connect"]], [dns, "dns", ["lookup", "resolve"]], [dgram, "dgram", ["createSocket"]],
  [childProcess, "child_process", ["spawn", "spawnSync", "exec", "execSync", "execFile", "execFileSync", "fork"]],
] as const) {
  for (const key of keys) stub(mod, key, `${name}.${key}`);
}
stub(net.Socket.prototype, "connect", "net.Socket.connect");
syncBuiltinESMExports(); // `import { connect } from "node:net"` in any later module now sees the stub too

/** The clock, randomness and timers TS-04 bans in pure modules: stubbed only around the imports and the smoke. */
function banTheEnvironment(): () => void {
  const undo = [
    stub(Date, "now", "Date.now"), stub(Math, "random", "Math.random"), stub(globalThis, "setTimeout", "setTimeout"),
    stub(globalThis, "setInterval", "setInterval"), stub(globalThis, "queueMicrotask", "queueMicrotask"), stub(performance, "now", "performance.now"),
  ];
  return () => undo.reverse().forEach((u) => u());
}

const AGENT = "../../../../frontend/src/app/scout/agent/";
type Mod = Record<string, unknown>;
const fn = (m: Mod, name: string): ((...args: never[]) => unknown) => {
  const f = m[name];
  assert.equal(typeof f, "function", `${name} is exported`);
  return f as (...args: never[]) => unknown; // checked just above; the arguments below are each function's own types
};

test("the stubs are live: every network and subprocess door throws and is recorded (negative control)", async () => {
  const before = calls.length;
  assert.throws(() => fetch("about:blank"));
  assert.throws(() => net.connect(9));
  assert.throws(() => http.get("about:blank"));
  assert.throws(() => childProcess.spawnSync("true"));
  const esm = await import("node:net");
  assert.throws(() => esm.connect(9), "the ESM named export is the stub as well");
  assert.deepEqual(calls.slice(before), ["fetch", "net.connect", "http.get", "child_process.spawnSync", "net.connect"]);
  const undo = banTheEnvironment();
  try {
    assert.throws(() => Date.now());
    assert.throws(() => Math.random());
  } finally {
    undo();
  }
  calls.length = before; // the controls are not a finding
});

test("every pure module imports and runs with no network, no subprocess, no clock, no randomness and no timer", async () => {
  const before = calls.length;
  const undo = banTheEnvironment();
  try {
    const [flags, copy, normalize, inline, wire, stream, machine, marks, labels, shared] = (await Promise.all(
      ["flags", "copy", "answer/normalize", "answer/inline", "chatWire", "turnStream", "machine", "answer/marks", "labels", "dockShared"]
        .map((name) => import(`${AGENT}${name}.ts`)),
    )) as Mod[];
    assert.ok(flags && copy && normalize && inline && wire && stream && machine && marks && labels && shared);
    // `as never` below: the modules are loaded dynamically as Record<string, unknown>, so the checker cannot know each
    // function's parameter types; every value passed is of the type the function declares
    assert.equal(typeof flags.AGENT_OPEN, "boolean");
    fn(copy, "sentenceFor")("chat_off" as never, "" as never);
    fn(copy, "leftTodayText")(3 as never);
    fn(normalize, "normalizeText")({ a: "x" } as never);
    fn(inline, "parseBody")("**a** `b`\n- c" as never);
    const frame = fn(wire, "parseFrame")('{"kind":"status","seq":1,"phase":"working"}' as never);
    assert.ok(frame);
    fn(wire, "parseEnd")('{"status":"done"}' as never);
    fn(wire, "parseAccepted")({ turn: "a".repeat(32), mode: "front" } as never);
    fn(wire, "assembleBody")({ message: "hi", history: [], bound: null, screen: {}, actions: [], lang: "en", turnId: fn(wire, "newTurnId")() } as never);
    fn(wire, "buildHistory")([] as never, null as never);
    fn(wire, "classifyFailure")({ status: 500, code: "x", message: "" } as never, false as never);
    fn(wire, "langOf")("sv-SE" as never);
    const timers: (() => void)[] = [];
    const handle = fn(stream, "runTurnStream")({
      url: () => "/e", open: () => ({ readyState: 0, onopen: null, onmessage: null, onerror: null, addEventListener: () => undefined, close: () => undefined }),
      setTimer: (f: () => void) => timers.push(f), clearTimer: () => undefined, random: () => 0.5,
    } as never, { onFrame: () => undefined, onEnd: () => undefined } as never) as { close(): void };
    handle.close();
    fn(stream, "turnEventsUrl")("/x" as never, "a".repeat(32) as never, 0 as never);
    const s = fn(machine, "reduce")(machine.INITIAL_STATE as never, { type: "open" } as never);
    fn(machine, "reduce")(s as never, { type: "draft", text: "x" } as never);
    fn(machine, "displayState")(s as never);
    fn(machine, "escapeAction")(s as never, { modalOpen: false, navOpen: false, defaultPrevented: false } as never);
    fn(marks, "hostMatches")("https://a.example.invalid/x" as never, "a.example.invalid" as never);
    fn(marks, "footerLine")([] as never);
    fn(labels, "explain")("network" as never, "" as never);
    assert.equal(typeof shared.DOCK_ID, "string");
  } finally {
    undo();
  }
  assert.deepEqual(calls.slice(before), [], `a pure module reached: ${calls.slice(before).join(", ")}`);
});
```

- [ ] **Step 2: Run it.** `node --test tools/checks/agent/stress/nonetwork.test.ts`. Expected: `# pass 2`, `# fail 0`. The first test is the negative control: if it fails, a stub is not live and the second test proves nothing.
- [ ] **Step 3: Mutation rows X1 and X2.** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py" X1 X2`. Expected two `RED` lines: X1 `copy.ts` calls `globalThis.fetch` at import (`X3 no-network: fetch was called`), X2 `machine.ts` reads `Date.now()` when the dock opens (`X3 no-network: Date.now was called`).
- [ ] **Step 4: The whole node half, three times.** `for i in 1 2 3; do node --test "tools/checks/agent/stress/*.test.ts" 2>&1 | grep -E "^ℹ (tests|pass|fail|todo|duration)"; done`. Expected each time: `tests 30`, `pass 30`, `fail 0`, `todo 0`; on the plan author's machine about 1.2 s of wall time each (the default scale must stay under 20 s; ST-09).
- [ ] **Step 5: Another seed, and the deep scale.** `PHIUTO_STRESS_SEED=12345 node --test "tools/checks/agent/stress/*.test.ts"` and then `PHIUTO_STRESS_SCALE=20 node --test "tools/checks/agent/stress/*.test.ts"`. Expected both: `pass 30`, `fail 0`; record the deep run's duration (about 17 s on the plan author's machine). A failure under another seed is a real finding: copy its `seed=... iteration=... input=...` line into the report and stop.
- [ ] **Step 6: Typecheck, all mutation rows, and the W1 glob untouched.** `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/stress/tsconfig.json` (no output, exit 0); `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py"` (33 `RED` lines, `not red: 0`, about 1 minute); `node --test "tools/checks/agent/*.test.ts"` reports exactly the counts it reported before Task 2 (this folder is not in that glob).
- [ ] **Step 7: Checkpoint.** Report the three runs, the other-seed and deep runs with durations, tsc, the 33 RED lines, and that FE0a's glob count is unchanged. Never stage or commit.

### Task 8: The browser soak, `test_agent_browser_stress.py`

**Files:**
- Create: `backend/tests/test_agent_browser_stress.py`

**Interfaces:**
- Consumes (FE0b, imported as `B`): `tests/test_agent_browser.py` `Engine` (with `_events`, `_json`, `turns`, `event_gets`, `violations`, `queue`, `handle`), `Reply`, `say`, `session(*, width, height, mobile, reduced_motion, engine_name, engine)`, `goto`, `open_dock`, `composer`, `ask`, `until`, `status`, `step`, `answer`, `block`, `claim`, `long_answer`, `rich_answer`, `needs_site`, `ENGINES`, `wire`, `parse_qs`. The served flag-on build of w1e's run script.
- Produces: nothing another file imports.

Why the waits look the way they do: in Chromium every Playwright locator action or assertion keeps about two DOM nodes alive (measured 2026-10-07: +100 nodes over 50 turns driven with locators, +0 driven from the page), so the two tests that count DOM nodes drive their turns from inside the page (`TALK_JS`: React's value setter, an input event, Enter, then a wait on animation frames). The slow stream is a stub of its own (`DripEngine`): one frame per events response with `retry: 50`, so the browser's own reconnect fetches the next one 50 ms later; its cursor is per turn because the browser repeats the first URL and Playwright's intercepted request shows no `Last-Event-ID` (finding X3-04). Layout shift is bounded per turn (from one key or pointer press to the next): Core Web Vitals' CLS is the largest 5 s session window, and a soak's back-to-back turns chain windows a visitor never makes (finding X3-03 records the numbers).

- [ ] **Step 1: Write the test file.** Create `backend/tests/test_agent_browser_stress.py` with exactly:

```python
"""Ask Phiuto's dock under a soak, in a real browser (engineering standards ST-07, ST-08; plan X3, the browser half).

Same harness as plan w1e's `test_agent_browser.py`, used by import (its stub engine, its session with the page-error,
hydration, CSP and contract checks, and its helpers), so the stub cannot drift. Skipped, with the reason printed (`-rs`),
unless PHIUTO_E2E_SITE names a served flag-on production build, exactly like the w1e tests: serve it with
`${TMPDIR:-/tmp}/phiuto-e2e.sh on` (plan w1e, Task 0) and run this file with the command of plan X3, Task 8, which fills
PHIUTO_E2E_ENGINES with the engines that already launch. Chromium is required; Firefox and WebKit run the parametrised
subset only if they launch (never installed here).

No fixed sleep: every wait is an `expect`, the stub's own state (`B.until`), or a page-side wait on animation frames.
The seed and the scale are the stress knobs of the node half: PHIUTO_STRESS_SEED (default 20261007), PHIUTO_STRESS_SCALE.

Seen red 2026-10-07 (one line per mutant, plan X3 Task 9):
  B1 machine.ts transcript cap removed: 300 messages in the DOM (test_three_hundred_messages...)
  B2 AgentDock.tsx: an effect that adds a document listener on every open, without cleanup (test_two_hundred_open_close...)
  B3 Transcript.tsx: overflowWrap dropped from the assistant style (test_a_resize_storm...)
  B4 AgentDock.tsx stop(): the turn's event stream no longer closed (test_fifty_stops...)
  B5 dockShared.ts: an animation on the launcher (test_reduced_motion_holds_through_a_soak)
  B6 Transcript.tsx: the user bubble given a 400 px minimum width (test_400_percent_zoom...)
  B7 AgentDock.tsx: the starters shown again above the transcript once an answer is ready (test_layout_shift..., 390)
  B8 Answer.tsx: a source link made without the host check (test_a_long_word_and_a_hostile..., 1440)
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import random
import re
from typing import Any, AsyncIterator

import pytest
from playwright.async_api import Page, Route, expect

from tests import test_agent_browser as B

needs_site = B.needs_site


def _whole(raw: str | None, lo: int, hi: int) -> int | None:
    """The knob rule of `tools/checks/agent/stress/prng.ts`: a whole number in range, else None."""
    if raw is None or not re.fullmatch(r"[0-9]{1,10}", raw.strip()):
        return None
    value = int(raw.strip())
    return value if lo <= value <= hi else None


_SEED = _whole(os.environ.get("PHIUTO_STRESS_SEED"), 0, 0xFFFFFFFF)
SEED = 20261007 if _SEED is None else _SEED               # a seed of 0 is a seed: no `or` here
SCALE = _whole(os.environ.get("PHIUTO_STRESS_SCALE"), 1, 1000) or 1

TURNS = 150 * SCALE                 # 300 messages: the transcript cap (200) is reached at turn 100
CYCLES = 200 * SCALE                # open and close
STOPS = 50 * SCALE                  # aborts mid-stream
RESIZES = 50 * SCALE
DOM_NODES_MAX = 6_000               # [S] the whole page after 300 messages: about 3x what the plan author measured
NODE_GROWTH_MAX = 1.05              # [S] nodes after turn 150 over nodes after turn 100, once the transcript is capped
LISTENER_SLACK = 4                  # [S] JS event listeners that may differ between open/close cycle 10 and cycle 200
LAYOUT_SHIFT_MAX = 0.1              # [A] Core Web Vitals' "good" CLS, applied to each turn's own shifts (WATCH_JS)
DRIP_RETRY_MS = 50                  # frames 50 ms apart: each events response carries one frame and asks for a 50 ms retry

# Unhandled rejections, and layout shift per turn: the shifts no input excused (hadRecentInput false), summed from one key
# press or pointer press to the next, and the worst such sum kept. Core Web Vitals' CLS is the largest 5 s session window;
# a soak sends its turns back to back with no reading time, which chains windows a visitor never makes, so the bound
# here is per turn (seen 2026-10-07: about 0.04 per answer at 1440 px, 0.32 summed over 10 back-to-back turns).
WATCH_JS = """(() => {
  const x3 = window.__x3 = { rejections: [], turn: 0, worst: 0, total: 0, supported: true };
  addEventListener('unhandledrejection', (e) => x3.rejections.push(String(e.reason).slice(0, 200)));
  const close = () => { x3.worst = Math.max(x3.worst, x3.turn); x3.turn = 0; };
  addEventListener('keydown', close, true);
  addEventListener('pointerdown', close, true);
  try {
    new PerformanceObserver((list) => { for (const e of list.getEntries()) if (!e.hadRecentInput) { x3.turn += e.value; x3.total += e.value; } })
      .observe({ type: 'layout-shift', buffered: true });
  } catch (e) { x3.supported = false; }   // Firefox and WebKit have no layout-shift entries
})();"""

TWO_FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"
DOCK_GEOMETRY = """() => {
  const dock = document.querySelector('aside[data-agent-dock]'), body = document.querySelector('[data-agent-body]');
  const d = dock.getBoundingClientRect(), iw = document.documentElement.getBoundingClientRect().width;
  return { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, dock: dock.scrollWidth - dock.clientWidth,
           body: body.scrollWidth - body.clientWidth, left: d.left, right: d.right, iw }; }"""
# fully in the viewport and not under the dock's sticky composer, to a pixel (IntersectionObserver ratios round to 0.98 here)
UNCOVERED = """(el) => { const r = el.getBoundingClientRect(), form = document.querySelector('aside[data-agent-dock] form').getBoundingClientRect();
  return r.top >= -1 && r.bottom <= Math.min(innerHeight, form.top) + 1 && r.height > 0; }"""
MOTION_JS = """() => {
  const els = [...document.querySelectorAll('[data-agent-launcher], aside[data-agent-dock], aside[data-agent-dock] *')];
  const secs = (v) => Math.max(0, ...v.split(',').map((x) => (x.includes('ms') ? parseFloat(x) / 1000 : parseFloat(x)) || 0));
  return { n: els.length, animated: els.filter((e) => getComputedStyle(e).animationName !== 'none').length,
           slowest: Math.max(0, ...els.map((e) => secs(getComputedStyle(e).transitionDuration))),
           behavior: getComputedStyle(document.documentElement).scrollBehavior }; }"""


class DripEngine(B.Engine):
    """w1e's stub, with a slow stream: each events GET returns ONE frame (or the end) and a 50 ms retry, so the browser's
    own reconnect fetches the next one. `hold_at[handle] = k` holds the k-th GET of that turn until `release` is set:
    the page is then mid-stream with a request in flight."""

    def __init__(self) -> None:
        super().__init__()
        self.hold_at: dict[str, int] = {}
        self.release = asyncio.Event()
        self.gets: dict[str, int] = {}

    async def _events(self, route: Route, url: Any, handle: str, cors: dict[str, str]) -> None:
        reply = self.turns.get(handle)
        if reply is None:
            return await self._json(route, 404, {"detail": "There is no such scout.", "code": "not_found"}, cors)
        self.event_gets.append(handle)
        self.gets[handle] = self.gets.get(handle, 0) + 1
        if self.gets[handle] == self.hold_at.get(handle):
            await self.release.wait()
        # the cursor is the stub's own: the k-th GET of a turn serves frame k. The browser's native reconnect sends the
        # first URL again (after=0), and Playwright's intercepted request does not show a Last-Event-ID (seen 2026-10-07)
        after = max(int(B.parse_qs(url.query).get("after", ["0"])[0] or 0), self.gets[handle] - 1)
        body = f"retry: {DRIP_RETRY_MS}\n\n"
        if after < len(reply.frames):
            seq = after + 1
            frame = {"seq": seq, **reply.frames[after]}
            assert B.wire.project_frame(frame) is not None, f"the real backend would drop this frame: {frame.get('kind')!r}"
            body += f"id: {seq}\ndata: {json.dumps(frame)}\n\n"
        else:
            body += f"event: end\ndata: {json.dumps({'status': reply.end})}\n\n"
        await route.fulfill(status=200, headers={**cors, "cache-control": "no-store"}, content_type="text/event-stream; charset=utf-8", body=body)


@contextlib.asynccontextmanager
async def soak(**options: Any) -> AsyncIterator[tuple[Page, B.Engine]]:
    """w1e's session (page errors, hydration, CSP and contract violations fail it on exit), plus unhandled rejections."""
    async with B.session(**options) as (page, engine, _problems):
        await page.add_init_script(WATCH_JS)
        yield page, engine
        assert await page.evaluate("window.__x3 ? window.__x3.rejections : []") == []


# Turns typed and sent from inside the page: React's own value setter, an input event, Enter on the composer, then a wait
# (animation frames, at most 10 s a turn) until the newest message holds the reply. Not Playwright locators: in Chromium
# every locator action or assertion keeps about two DOM nodes alive (measured 2026-10-07: +100 nodes over 50 turns driven
# with locators, +0 driven from the page), which would read as a leak the page does not have.
TALK_JS = """async ({ first, last, word }) => {
  const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
  const frame = () => new Promise((done) => requestAnimationFrame(done));
  for (let n = first; n <= last; n++) {
    const box = document.querySelector('aside[data-agent-dock] textarea[data-agent-composer]');
    setValue.call(box, 'Question ' + n);
    box.dispatchEvent(new Event('input', { bubbles: true }));
    await frame();
    box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
    const want = word + ' ' + n + '.', until = performance.now() + 10000;
    while (![...document.querySelectorAll('[data-agent-msg=assistant]')].at(-1)?.textContent.includes(want)) {
      if (performance.now() > until) throw new Error('no reply ' + want);
      await frame();
    }
  }
  return true; }"""


async def converse(page: Page, engine: B.Engine, first: int, last: int, word: str = "Reply") -> None:
    """Turns `first` to `last`, each answered `<word> <n>.` by the stub; the page types, sends and waits (TALK_JS)."""
    engine.queue(*[B.say(f"{word} {n}.") for n in range(first, last + 1)])
    assert await page.evaluate(TALK_JS, {"first": first, "last": last, "word": word})


async def counters(page: Page) -> dict[str, int]:
    """Chromium's DOM counters after a forced garbage collection (CDP)."""
    cdp = await page.context.new_cdp_session(page)
    await cdp.send("HeapProfiler.collectGarbage")
    found = await cdp.send("Memory.getDOMCounters")
    await cdp.detach()
    return {"nodes": found["nodes"], "listeners": found["jsEventListeners"], "documents": found["documents"]}


@needs_site
def test_three_hundred_messages_keep_the_transcript_and_the_dom_bounded() -> None:
    """ST-08: 150 turns (300 messages) through the stub. The transcript holds its last 200 messages, the DOM stops
    growing once it is capped, and no page error, rejection or contract violation happens on the way."""
    async def go() -> None:
        async with soak() as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            capped = TURNS * 2 // 3
            await converse(page, engine, 1, capped)
            await expect(page.locator("[data-agent-msg]")).to_have_count(200)
            at_cap = await counters(page)
            await converse(page, engine, capped + 1, TURNS)
            at_end = await counters(page)
            await expect(page.locator("[data-agent-msg]")).to_have_count(200)
            await expect(page.locator("[data-agent-msg=user]").first).to_contain_text(f"Question {TURNS - 99}")
            assert at_end["nodes"] <= at_cap["nodes"] * NODE_GROWTH_MAX, (at_cap, at_end)
            assert at_end["nodes"] <= DOM_NODES_MAX, at_end
            assert at_end["listeners"] <= at_cap["listeners"] + LISTENER_SLACK, (at_cap, at_end)
    asyncio.run(go())


@needs_site
def test_two_hundred_open_close_cycles_leave_nothing_behind() -> None:
    """ST-08 rapid open and close: focus lands on the composer on every open and on the launcher on every close; one dock
    host, no leftover `data-agent-open`; listeners and nodes the same at cycle 200 as at cycle 10."""
    async def go() -> None:
        async with soak() as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 1)
            launcher = page.locator("[data-agent-launcher]")
            seen: dict[int, dict[str, int]] = {}
            for cycle in range(1, CYCLES + 1):
                await B.composer(page).press("Escape")                       # closes the idle dock (frontend 8)
                await expect(launcher).to_be_focused()
                assert await page.evaluate("document.documentElement.hasAttribute('data-agent-open')") is False
                await launcher.click()
                await expect(B.composer(page)).to_be_focused()
                if cycle in (10, CYCLES):
                    seen[cycle] = await counters(page)
            assert await page.locator("[data-agent-host]").count() == 1
            assert await page.locator("aside[data-agent-dock]").count() == 1
            assert seen[CYCLES]["listeners"] <= seen[10]["listeners"] + LISTENER_SLACK, seen
            assert seen[CYCLES]["nodes"] <= seen[10]["nodes"] * NODE_GROWTH_MAX, seen
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_a_resize_storm_never_scrolls_the_page_sideways(engine_name: str) -> None:
    """ST-08 resize storm: 50 seeded widths from 320 to 1440 with the dock open over a 400-character word. After each
    resize settles (two animation frames), neither the page, the dock nor its body scrolls sideways, and the dock is
    inside the viewport."""
    async def go() -> None:
        rnd = random.Random(SEED)
        async with soak(engine_name=engine_name) as (page, engine):
            engine.queue(B.long_answer())
            await B.goto(page)
            await B.open_dock(page)
            await B.ask(page, "Tell me about a very long source")
            await expect(page.locator("[data-agent-answer]")).to_have_count(1)
            for i in range(RESIZES):
                size = {"width": rnd.randint(320, 1440), "height": rnd.randint(500, 900)}
                await page.set_viewport_size(size)
                await page.evaluate(TWO_FRAMES)
                g = await page.evaluate(DOCK_GEOMETRY)
                where = f"resize {i} to {size} (seed {SEED}): {g}"
                assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, where
                assert g["left"] >= -1 and g["right"] <= g["iw"] + 1, where
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_fifty_stops_mid_stream_deliver_nothing_late(engine_name: str) -> None:
    """ST-07 and ST-08 in the browser: a slow stream (one frame per response, 50 ms apart) stopped mid-stream 50 times,
    each time with a request in flight. After Stop the turn's stream is never fetched again and its answer never
    appears; the next turn is the barrier that proves time has passed. Seen red: the dock's Stop no longer closes the
    stream (the held request completes, the browser reconnects, and the stopped turn's `end` finishes the next turn)."""
    async def go() -> None:
        rnd = random.Random(SEED ^ 1)
        engine = DripEngine()
        async with soak(engine_name=engine_name, engine=engine) as (page, _):
            await B.goto(page)
            await B.open_dock(page)
            line = page.locator("[data-agent-status]")
            stopped: dict[str, int] = {}
            for n in range(1, STOPS + 1):
                hold = rnd.randint(2, 6)
                engine.release = asyncio.Event()
                engine.queue(B.Reply(frames=[B.status("working"), *[B.step("platform_help_lookup", f"Step {k}") for k in range(5)],
                                             B.answer([B.block([B.claim(f"LATE {n}", "inferred")])])]))
                await B.ask(page, f"Slow question {n}")
                handle = f"{len(engine.turns):032x}"
                engine.hold_at[handle] = hold
                await B.until(lambda h=handle, k=hold: engine.gets.get(h, 0) >= k, f"GET {hold} of turn {n}")
                # a short timeout: when a stopped stream leaks, its late `end` finishes THIS turn and Stop never appears
                await page.get_by_role("button", name="Stop").click(timeout=10_000)
                await expect(line).to_have_text("Stopped. Nothing further will run.")
                stopped[handle] = hold
                engine.release.set()                                            # the held response arrives after Stop
            engine.queue(B.say("Barrier."))
            await B.ask(page, "The last question")
            await expect(page.locator("[data-agent-msg=assistant]").last).to_contain_text("Barrier.")
            assert {h: engine.gets.get(h, 0) for h in stopped} == stopped, "a stopped turn's stream was fetched again"
            assert "LATE" not in await page.locator("aside[data-agent-dock]").inner_text()
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
@pytest.mark.parametrize("width", [320, 1440])
def test_a_long_word_and_a_hostile_answer_after_a_soak(width: int, engine_name: str) -> None:
    """After 30 turns, a 400-character word and w1e's hostile answer: no sideways scroll, no script, no image, and the
    only links are the three whose host is the source's own (the long answer's source and w1e's two)."""
    async def go() -> None:
        async with soak(width=width, height=800, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            dock = await B.open_dock(page)
            await converse(page, engine, 1, 30)
            engine.queue(B.long_answer(), B.Reply(frames=[B.status("writing"), B.rich_answer()]))
            await B.ask(page, "A very long word")
            await expect(page.locator("[data-agent-answer]")).to_have_count(31)
            await B.ask(page, "Something hostile")
            await expect(page.locator("[data-agent-answer]")).to_have_count(32)
            g = await page.evaluate(DOCK_GEOMETRY)
            assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, g
            assert await page.evaluate("window.__pwned") is None
            assert await dock.locator("img").count() == 0
            hrefs = sorted(set(await dock.locator("a[href]").evaluate_all("(els) => els.map((a) => a.href)")))
            assert hrefs == sorted(f"https://{host}/report" for host in ("a" * 60 + ".example.invalid", "blog.example.invalid", "stats.example.invalid")), hrefs
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_reduced_motion_holds_through_a_soak(engine_name: str) -> None:
    """A11Y-06 after 20 turns and 5 open and close cycles with reduced motion: no animation, no transition and instant
    scrolling on the launcher, the dock and everything in it."""
    async def go() -> None:
        async with soak(reduced_motion=True, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 20)
            for _ in range(5):
                await B.composer(page).press("Escape")
                await expect(page.locator("[data-agent-launcher]")).to_be_focused()
                await page.locator("[data-agent-launcher]").click()
                await expect(B.composer(page)).to_be_focused()
            result = await page.evaluate(MOTION_JS)
            assert result["n"] > 20 and result["animated"] == 0 and result["slowest"] <= 0.001 and result["behavior"] == "auto", result
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("engine_name", B.ENGINES)
def test_400_percent_zoom_reflow_after_a_soak(engine_name: str) -> None:
    """WCAG 1.4.10 after 20 turns: 400% zoom of a 1280 by 1024 window is 320 by 256 CSS px. Nothing scrolls sideways, and
    both the newest answer and the composer can be brought fully into view."""
    async def go() -> None:
        async with soak(width=320, height=256, engine_name=engine_name) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            await converse(page, engine, 1, 20)
            g = await page.evaluate(DOCK_GEOMETRY)
            assert g["page"] <= 0 and g["dock"] <= 0 and g["body"] <= 0, g
            newest = page.locator("[data-agent-msg=assistant]").last
            await newest.scroll_into_view_if_needed()
            assert await newest.evaluate(UNCOVERED), "the newest answer cannot be brought fully into view"
            await B.composer(page).scroll_into_view_if_needed()
            await expect(B.composer(page)).to_be_in_viewport(ratio=1)
    asyncio.run(go())


@needs_site
@pytest.mark.parametrize("width", [390, 1440])
def test_layout_shift_stays_under_the_threshold(width: int) -> None:
    """ST-08: 10 slow turns (16 frames 50 ms apart, so each answer lands long after the press) and an open and close:
    the layout shift no input excused stays under 0.1 within every turn. Chromium only: the other engines have no
    layout-shift entries. Seen red: the starters shown again above the transcript once an answer is ready."""
    async def go() -> None:
        async with soak(width=width, height=800, engine=DripEngine()) as (page, engine):
            await B.goto(page)
            await B.open_dock(page)
            for n in range(1, 11):
                # 16 frames 50 ms apart: the answer lands about 0.8 s after the press, past the 0.5 s an input excuses
                engine.queue(B.Reply(frames=[B.status("working"), *[B.step("platform_help_lookup", f"Step {k}") for k in range(14)],
                                             B.answer([B.block([B.claim(f"Slow reply {n}.", "inferred")])])]))
                await B.ask(page, f"Slow question {n}")
                await expect(page.locator("[data-agent-msg=assistant]", has_text=f"Slow reply {n}.")).to_have_count(1)
            await B.composer(page).press("Escape")
            await page.locator("[data-agent-launcher]").click()
            await expect(B.composer(page)).to_be_focused()
            await page.evaluate(TWO_FRAMES)
            x3 = await page.evaluate("({ ...window.__x3, worst: Math.max(window.__x3.worst, window.__x3.turn) })")
            assert x3["supported"] and 0 < x3["total"], x3                       # the observer saw this page's shifts at all
            assert x3["worst"] <= LAYOUT_SHIFT_MAX, x3
    asyncio.run(go())
```

- [ ] **Step 2: The default-suite shape.** `cd backend && uv run pytest tests/test_agent_browser_stress.py -o addopts="" -p no:warnings -q -rs` with `PHIUTO_E2E_SITE` unset. Expected: `10 skipped`, each line `PHIUTO_E2E_SITE is unset: no production build is being served` (a skip that says why; the backend's full suite keeps its shape).
- [ ] **Step 3: Serve the flag-on build and run the soak.** From the repo root: `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" on`, then
```bash
cd "$(git rev-parse --show-toplevel)/backend" && PHIUTO_E2E_ENGINES="$(sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" engines)" \
  PHIUTO_E2E_SITE="http://127.0.0.1:${PHIUTO_E2E_PORT:-3100}" uv run pytest tests/test_agent_browser_stress.py -o addopts="" -p no:warnings -v -rs --durations=0
```
Expected: `22 passed, 0 skipped` when all three engines launch (`10 passed` with Chromium only; each other engine adds 6). Record the duration per engine from `--durations=0` (in the review harness: Chromium 67 s for its 10, Firefox 88 s and WebKit 25 s for their 6 each; Firefox's 50 stops take 74 s because its reconnect waits longer than the 50 ms the stream asks). Then `sh "${TMPDIR:-/tmp}/phiuto-e2e.sh" down`. If a test fails here but passed in the harness of Task 9, the difference is the real site (the Nav, the scout page, the server-rendered launcher, hydration): report the failing assertion with its message; do not loosen a bound.
- [ ] **Step 4: Stability and another seed.** Repeat the pytest line of Step 3 twice more with the site served, and once with `PHIUTO_STRESS_SEED=777` in front of it. Expected: the same counts every time. A test that fails once without a code change is quarantined (`mv backend/tests/test_agent_browser_stress.py backend/tests/test_agent_browser_stress.py.wip`) and reported the same hour (TEST-10); never retried until green.
- [ ] **Step 5: Checkpoint.** Report the summary lines, the engines that ran (any engine that could not launch is UNRUN, never installed), the per-engine durations and the seed run. Never stage or commit.

### Task 9: The overlay harness and the browser mutation rows

**Why this task exists:** the browser mutants change FE0a's and FE0b's components, which only their owners may edit in the shared tree, and a Next build per mutant would take minutes and share `.next`. The harness bundles the dock from an overlay copy of `frontend/` with TypeScript's own `transpileModule` (from the installed `node_modules`, read only), serves it with the repository's real `globals.css` and a CSP header through Playwright routes, and swaps w1e's `session` for one that loads it, so the soak file runs unchanged. It is NOT the real site (no Nav, no scout page, no server rendering, no hydration of prerendered HTML): it is the vehicle for the mutation rows only; Task 8 is the evidence on the real build.

**Files:**
- Create (outside the repository): `${TMPDIR:-/tmp}/x3-harness/bundle.mjs`, `host.tsx`, `navigation.ts`, `index.html`, `overlay.sh`, `mutate.py`, `x3_harness.py`

**Interfaces:**
- Consumes: `frontend/` (copied, never written), `frontend/node_modules/typescript` and React 19 (read only), the soak file of Task 8, w1e's `tests/test_agent_browser.py`.
- Produces: `sh overlay.sh [ROW]` (copy, optional mutant, bundle); `mutate.py <front> --anchors`; the pytest plugin `-p x3_harness` (with `PYTHONPATH` set to the harness directory).

- [ ] **Step 1: The bundler.** Create `${TMPDIR:-/tmp}/x3-harness/bundle.mjs` with exactly:

```js
// X3 overlay harness: bundle the dock for a plain <script> without Next (no build, no .next). TypeScript's own
// transpileModule (from the repo's installed node_modules, read only) turns each TS/TSX module into CommonJS; every module
// is wrapped in one IIFE with a tiny require. React 19 comes from the same node_modules. Writes only bundle.js beside it.
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const H = path.dirname(fileURLToPath(import.meta.url));
const FE = path.join(H, "front");
const require = createRequire(path.join(FE, "package.json"));
const ts = require("typescript");
// the flag-on build's public variables, inlined as Next inlines them; the engine origin is the w1e stub's
const ENV = { NODE_ENV: "production", NEXT_PUBLIC_ENGINE_URL: "http://localhost:8099", NEXT_PUBLIC_PRIVACY_URL: "https://github.com/site/privacy", NEXT_PUBLIC_AGENT: "on" };
const alias = { "next/navigation": path.join(H, "navigation.ts"), "@x3/mount": path.join(FE, "src/app/scout/agent/AgentMount.tsx") };
const modules = new Map();

function tryExt(p) {
  for (const c of [p, p + ".ts", p + ".tsx", p + ".js", path.join(p, "index.ts"), path.join(p, "index.tsx")]) {
    if (fs.existsSync(c) && fs.statSync(c).isFile()) return c;
  }
  throw new Error("cannot resolve " + p);
}
function resolveFile(from, spec) {
  if (alias[spec]) return alias[spec];
  if (spec.startsWith("@/")) return tryExt(path.join(FE, "src", spec.slice(2)));
  if (spec.startsWith(".")) return tryExt(path.resolve(path.dirname(from), spec));
  return require.resolve(spec, { paths: [FE] });
}
function load(abs) {
  if (modules.has(abs)) return modules.get(abs);
  const rec = { id: modules.size, code: "", deps: new Map() };
  modules.set(abs, rec);
  let src = fs.readFileSync(abs, "utf8");
  if (/\.tsx?$/.test(abs)) {
    src = ts.transpileModule(src, { fileName: abs, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText;
  }
  rec.code = src;
  for (const m of src.matchAll(/require\(\s*["']([^"']+)["']\s*\)/g)) {
    if (rec.deps.has(m[1])) continue;
    let dep = null;
    try {
      dep = resolveFile(abs, m[1]);
    } catch {
      dep = null; // a conditional require inside node_modules that this bundle never takes
    }
    rec.deps.set(m[1], dep);
    if (dep !== null) load(dep);
  }
  return rec;
}

const entry = path.join(H, "host.tsx");
load(entry);
let out = "(function(){var process={env:" + JSON.stringify(ENV) + "};var defs={};var cache={};\n";
out += "function req(id){if(cache[id])return cache[id].exports;var m=cache[id]={exports:{}};defs[id].fn.call(m.exports,m,m.exports,function(s){var t=defs[id].map[s];if(t===undefined||t===null)throw new Error('no module '+s);return req(t);});return m.exports;}\n";
for (const [, rec] of modules) {
  const map = {};
  for (const [spec, dep] of rec.deps) map[spec] = dep === null ? null : modules.get(dep).id;
  out += `defs[${rec.id}]={map:${JSON.stringify(map)},fn:function(module,exports,require){${rec.code}\n}};\n`;
}
out += `req(${modules.get(entry).id});})();\n`;
fs.writeFileSync(path.join(H, "bundle.js"), out);
console.log(`bundled ${modules.size} modules, ${out.length} bytes`);
```

- [ ] **Step 2: The host page and the navigation stand-in.** Create `${TMPDIR:-/tmp}/x3-harness/host.tsx` with exactly:

```tsx
// X3 overlay harness page: a stand-in for app/layout.tsx + app/scout/layout.tsx + a scout page, enough to run the dock
// with the real globals.css. NOT the real site: no Nav, no ScoutEntry, no server rendering, no hydration of prerendered HTML.
import { createRoot } from "react-dom/client";
import { AgentMount } from "@x3/mount";

function Page() {
  return (
    <section style={{ padding: "24px var(--page-pad)" }}>
      <h1>Your scout (harness)</h1>
      <label className="label" htmlFor="site">Your website</label>
      <input id="site" className="input" type="text" />
      {Array.from({ length: 40 }, (_, i) => (
        <p key={i} style={{ margin: "0 0 12px" }}>Filler paragraph {i}, so the page scrolls.</p>
      ))}
    </section>
  );
}

function Host() {
  return (
    <>
      <a href="#main" className="skip-link">Skip to content</a>
      <header style={{ position: "sticky", top: 0, zIndex: 60, height: "var(--nav-h)", background: "#fff" }}>Phiuto</header>
      <main id="main">
        <Page />
        <AgentMount />
      </main>
      <footer><a href="#top" style={{ display: "inline-block", padding: "12px" }}>Footer link</a></footer>
    </>
  );
}

const root = document.getElementById("root");
if (root) createRoot(root).render(<Host />);
```

Create `${TMPDIR:-/tmp}/x3-harness/navigation.ts` with exactly:

```ts
// X3 overlay harness stand-in for next/navigation: the page's pathname, re-read on popstate.
import { useSyncExternalStore } from "react";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}
export function usePathname(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname, () => "/scout");
}
```

Create `${TMPDIR:-/tmp}/x3-harness/index.html` with exactly:

```html
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>X3 harness</title><link rel="stylesheet" href="/globals.css"></head><body><div id="root"></div><script src="/bundle.js"></script></body></html>
```

- [ ] **Step 3: The overlay script and the mutation rows.** Create `${TMPDIR:-/tmp}/x3-harness/overlay.sh` with exactly:

```sh
#!/bin/sh
# x3-harness/overlay.sh [MUTANT]: copy frontend/ (sources only) into front/ beside this script, apply ONE mutant row of
# mutate.py when an id is given (exact string, exactly once, or it stops), and bundle the dock into bundle.js.
# It writes only inside its own directory: `rsync --delete` acts on front/ alone, and a repository file is never touched.
set -eu
H="$(cd "$(dirname "$0")" && pwd)"
ROOT="${X3_ROOT:-$(git rev-parse --show-toplevel)}"
mkdir -p "$H/front"
rsync -a --delete --exclude .next --exclude node_modules --exclude '.env*' "$ROOT/frontend/" "$H/front/"
ln -sfn "$ROOT/frontend/node_modules" "$H/front/node_modules"
if [ $# -gt 0 ]; then "$ROOT/backend/.venv/bin/python" -B "$H/mutate.py" "$H/front" "$1"; fi
node "$H/bundle.mjs"
```

Create `${TMPDIR:-/tmp}/x3-harness/mutate.py` with exactly:

```python
"""X3 overlay harness: apply one browser mutation row to the overlay copy front/ (never to the repository). Each row is an
exact string that must occur exactly once in its file; anything else stops with exit 2. `mutate.py <front> --anchors`
only reports, per row, whether its anchor occurs exactly once."""
from __future__ import annotations

import pathlib
import sys

A = "src/app/scout/agent/"
ROWS: dict[str, tuple[str, str, str]] = {
    "B1": (A + "machine.ts", "[...messages, message].slice(-TRANSCRIPT_MAX)", "[...messages, message]"),
    "B2": (A + "AgentDock.tsx", "  useEffect(() => {\n    if (open) input.current?.focus();\n  }, [open]);",
           '  useEffect(() => {\n    if (open) { input.current?.focus(); document.addEventListener("keydown", () => undefined); }\n  }, [open]);'),
    "B3": (A + "Transcript.tsx", 'const ASSISTANT: CSSProperties = { minWidth: 0, overflowWrap: "anywhere" };', "const ASSISTANT: CSSProperties = { minWidth: 0 };"),
    "B4": (A + "AgentDock.tsx", "    turn.abort.abort();\n    turn.events?.close();\n    live.current = null;", "    turn.abort.abort();\n    live.current = null;"),
    "B5": (A + "dockShared.ts", '"[data-agent-launcher]{position:fixed;z-index:50;margin:0;', '"[data-agent-launcher]{position:fixed;z-index:50;animation:pulse 2s infinite;margin:0;'),
    "B6": (A + "Transcript.tsx", '  maxWidth: "88%",', '  maxWidth: "88%",\n  minWidth: 400,'),
    "B7": (A + "AgentDock.tsx", '{state.messages.length === 0 ? <Intro run={route === "run"} onPick={send} /> : null}',
           '{state.messages.length === 0 || phase === "answer" ? <Intro run={route === "run"} onPick={send} /> : null}'),
    "B8": (A + "answer/Answer.tsx", 'const href = safe !== "" && hostMatches(safe, source.host) ? safe : "";', "const href = safe;"),
}


def main(front: str, row: str) -> int:
    rel, old, new = ROWS[row]
    path = pathlib.Path(front) / rel
    text = path.read_text(encoding="utf8")
    if text.count(old) != 1:
        print(f"{row}: the anchor occurs {text.count(old)} times in {rel}; stop and report (the plan's source moved)")
        return 2
    path.write_text(text.replace(old, new), encoding="utf8")
    print(f"{row}: mutant applied to the overlay copy of {rel}")
    return 0


def anchors(front: str) -> int:
    counts = {row: (pathlib.Path(front) / rel).read_text(encoding="utf8").count(old) for row, (rel, old, _new) in ROWS.items()}
    for row, n in counts.items():
        print(f"{row}: {'ok' if n == 1 else f'ANCHOR x{n}'} ({ROWS[row][0]})")
    return 0 if all(n == 1 for n in counts.values()) else 1


if __name__ == "__main__":
    sys.exit(anchors(sys.argv[1]) if sys.argv[2] == "--anchors" else main(sys.argv[1], sys.argv[2]))
```

- [ ] **Step 4: The pytest plugin.** Create `${TMPDIR:-/tmp}/x3-harness/x3_harness.py` with exactly:

```python
"""pytest plugin of the X3 overlay harness (load with `-p x3_harness`, this directory on PYTHONPATH). It replaces w1e's
`session` so the page is served from this directory (index.html, the overlay's real globals.css, bundle.js) by
Playwright routes under PHIUTO_E2E_SITE, with a CSP header like the site's, instead of a Next server. Every check of
w1e's session stays: page errors, hydration messages, CSP violations, contract violations. NOT the real site."""
from __future__ import annotations

import contextlib
import pathlib
import re
from typing import Any, AsyncIterator

from playwright.async_api import Page, Route, async_playwright

HERE = pathlib.Path(__file__).resolve().parent
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self' http://localhost:8099; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
FILES = {"/globals.css": (HERE / "front/src/app/globals.css", "text/css"), "/bundle.js": (HERE / "bundle.js", "application/javascript")}


def pytest_collection_finish(session: Any) -> None:
    # after collection: the test module has imported w1e's module by then, and `tests` is importable (pytest put the
    # backend directory on sys.path while collecting); the soak reads `B.session` when each test runs
    from tests import test_agent_browser as B

    async def site(route: Route) -> None:
        path = "/" + route.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0].split("#")[0]
        if path in ("/", "/scout", "/scout/run"):
            return await route.fulfill(status=200, content_type="text/html; charset=utf-8", headers={"content-security-policy": CSP},
                                       body=(HERE / "index.html").read_text())
        if path in FILES:
            file, kind = FILES[path]
            return await route.fulfill(status=200, content_type=kind, body=file.read_text())
        await route.fulfill(status=404, body="no")

    @contextlib.asynccontextmanager
    async def harness_session(*, width: int = 1440, height: int = 900, mobile: bool = False, reduced_motion: bool = False,
                      engine_name: str = "chromium", engine: Any = None) -> AsyncIterator[tuple[Page, Any, list[str]]]:
        engine = engine or B.Engine()
        async with async_playwright() as p:
            browser = await getattr(p, engine_name).launch(headless=True)
            try:
                context = await browser.new_context(viewport={"width": width, "height": height}, has_touch=mobile,
                                                    reduced_motion="reduce" if reduced_motion else "no-preference")
                await context.add_init_script(B.CSP_PROBE)
                await context.route(re.compile("^" + re.escape(B.SITE) + "/"), site)
                page = await context.new_page()
                problems: list[str] = []
                page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))
                page.on("console", lambda msg: problems.append(f"console: {msg.text}") if msg.type == "error" and B.BROKEN.search(msg.text) else None)
                await page.route(re.compile("^" + re.escape(B.ENGINE) + "/"), engine.handle)
                yield page, engine, problems
                problems.extend(await page.evaluate("window.__csp || []"))
                assert problems == []
                assert engine.violations == []
            finally:
                await browser.close()

    B.session = harness_session
```

- [ ] **Step 5: Build the unmutated overlay and run the soak in it.** From the repo root: `H="${TMPDIR:-/tmp}/x3-harness"; sh "$H/overlay.sh"` (expected `bundled 41 modules, ...`), then `backend/.venv/bin/python -B "$H/mutate.py" "$H/front" --anchors` (8 lines `ok`), then
```bash
H="${TMPDIR:-/tmp}/x3-harness"; cd "$(git rev-parse --show-toplevel)/backend" && PHIUTO_E2E_SITE=http://127.0.0.1:3109 PYTHONPATH="$H" \
  uv run pytest tests/test_agent_browser_stress.py -p x3_harness -o addopts="" -p no:warnings -q
```
Expected: `10 passed` (Chromium; about 67 s). Port 3109 is never contacted: every request to it is answered by a route. If the module count differs from 41, FE0a or FE0b added an import: that is fine as long as the run is green.
- [ ] **Step 6: Mutation rows B1 to B8.** For each row, from the repo root: `sh "$H/overlay.sh" <ROW>` (expected `<ROW>: mutant applied to the overlay copy of ...`), run the pytest line of Step 5 with `-k "<selector>"` (expected `1 failed`), then `sh "$H/overlay.sh"` (the overlay copy is restored from the repository) and the same pytest line again (expected `1 passed`). Rows, selectors and the RED seen on 2026-10-07:

| Row | Mutant (in the overlay copy) | `-k` selector | RED seen |
|---|---|---|---|
| B1 | `machine.ts`: the transcript cap removed | `three_hundred_messages` | `Expected count '200' Actual value: 300` |
| B2 | `AgentDock.tsx`: a document listener added on every open, without cleanup | `two_hundred_open_close` | listeners 326 at cycle 10, 516 at cycle 200 |
| B3 | `Transcript.tsx`: `overflowWrap` dropped from the assistant style | `resize_storm` | `body: 2294` at the first width |
| B4 | `AgentDock.tsx` `stop()`: `turn.events?.close()` removed | `fifty_stops` | `Locator.click: Timeout 10000ms exceeded` waiting for Stop: the stopped stream reconnects and its `end` finishes the next turn |
| B5 | `dockShared.ts`: an animation on the launcher | `reduced_motion_holds` | `'animated': 1` |
| B6 | `Transcript.tsx`: the user bubble given a 400 px minimum width | `400_percent_zoom` | `body: 92` at 320 by 256 |
| B7 | `AgentDock.tsx`: the starters shown again above the transcript once an answer is ready | `layout_shift and 390` | about 0.33 in one turn (bound 0.1) |
| B8 | `Answer.tsx`: a source link made without the host check | `hostile and 1440` | `https://elsewhere.example.invalid/x` among the links |

- [ ] **Step 7: Engines.** Run the Step 5 line once more with `-k "resize or stops or hostile or reduced_motion or 400_percent"` and `PHIUTO_E2E_ENGINES=firefox,webkit` in front (only engines that launch; the run script's `engines` subcommand says which). Expected: `12 passed` (6 per engine).
- [ ] **Step 8: Checkpoint.** Report the harness run, the eight rows (RED line and GREEN line each), the engine run, and that nothing in the repository changed (`git status --short frontend/src/app/scout` shows only FE0a's and FE0b's own state, the same as before this task). Never stage or commit.

### Task 10: Exit gate

**Files:** none created or modified. This task runs the gates and reports.

**Interfaces:**
- Consumes: every file of Tasks 1 to 9 (`tools/checks/agent/stress/*`, `backend/tests/test_agent_browser_stress.py`, `${TMPDIR:-/tmp}/x3-harness/*`), w1e's run script `${TMPDIR:-/tmp}/phiuto-e2e.sh` (`on`, `engines`, `down`) and its served flag-on build.
- Produces: the gate report only; nothing another plan imports.

- [ ] **Step 1:** `node --test "tools/checks/agent/stress/*.test.ts"`: `tests 30`, `pass 30`, `fail 0`, `todo 0`.
- [ ] **Step 2:** `PHIUTO_STRESS_SCALE=20 node --test "tools/checks/agent/stress/*.test.ts"`: the same counts; record the duration (the exit gate's deep run, ST-09).
- [ ] **Step 3:** `node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/stress/tsconfig.json`: exit 0, no output.
- [ ] **Step 4:** `backend/.venv/bin/python -B "${TMPDIR:-/tmp}/x3-harness/node_mutants.py"`: 33 `RED` lines, `not red: 0`.
- [ ] **Step 5:** The browser soak on the served flag-on build (Task 8 Step 3): `22 passed, 0 skipped` with three engines (`10 passed` Chromium only), with the per-engine durations.
- [ ] **Step 6:** `cd backend && uv run pytest tests/test_agent_browser_stress.py -o addopts="" -p no:warnings -q -rs` with `PHIUTO_E2E_SITE` unset: `10 skipped` with the reason.
- [ ] **Step 7: Checkpoint (report to the founder; never stage or commit).** The counts above, the 33 node and 8 browser mutation rows, the informational findings (X3-03, X3-04) with their owners, the engines that ran, and "what X3 does not prove" (below).

## Findings raised by this plan

Recorded in rubric form; the owners fix them, this plan only pins them. X3-03 and X3-04 are informational and stay open.

- **X3-01 · Minor · FE0a Task 8 (`chatWire.ts`). FIXED in the FE0a plan, 2026-10-07; pinned by the X3-01 test and row C11.** `assembleBody` threw (`TypeError`) when the screen digest holds a BigInt or a cycle, because `bytesOf` calls `JSON.stringify` unguarded; its result type promises totality (TS-02), and in the dock the throw escapes `send()` so the turn silently never starts. **Fix (applied by FE0a):** `bytesOf` returns `Number.POSITIVE_INFINITY` from a `catch` around `JSON.stringify`, so the digest cap drops such a digest to `{}`. FE2 (the digest's producer) inherits the rule.
- **X3-02 · Minor · FE0a Task 8 (`chatWire.ts`). FIXED in the FE0a plan, 2026-10-07; pinned by the X3-02 test and row C12.** A message of only unseen characters (two U+200B; ten U+0001; U+202E and a space) passed `assembleBody`'s empty check and was sent; BE0's `parse_chat_body` strips it to nothing and refuses it with `chat_body` (verified against BE0's plan text, 2026-10-07), so the visitor reads a refusal for an empty message and the w1e stub records a contract violation. **Fix (applied by FE0a):** the message is `normalizeString(input.message).trim()` before the empty check, so such a message is `empty`, and the body carries the cleaned message (X3's body property reads it that way).
- **X3-03 · Minor · FE0b Task 5 (dock layout), for the design peer.** Each answer that lands more than 0.5 s after the press moves the work log and the composer about 42 px at 1440 (layout shift about 0.043 per answer; 0.026 at 390; the composer also shrinks from 144 to 92 px when Stop leaves). Under 0.1 per turn, so the soak passes; 10 back-to-back slow turns sum to 0.32 to 0.41. No bound is broken; the design peer may keep the composer's height or append the answer below the work log.
- **X3-04 · Minor · FE0b Task 3 (the stub's resume branch).** The browser's native EventSource reconnect repeats the first URL (`after=0`) and Playwright's intercepted request shows no `Last-Event-ID` (neither `headers` nor `all_headers()`), so the stub's `max(after, last-event-id)` always serves from frame 1; the client's replay drop (`seq <= lastSeq`) is what keeps w1e's tests right, and the stub's resume path is never exercised. BE2's events-route test must cover `Last-Event-ID` itself.
- Minor, no test: `Composer.tsx` writes `maxLength={2000}` as a literal (import `MESSAGE_MAX`); `classifyFailure` passes `code` uncut into the reducer's state (never rendered; cut it to 48 like a frame's code).

## What X3 does not prove

The browser mutation rows ran in the overlay harness, not on the Next production build: the real-site evidence is Task 8's run, which the plan author could not make (the author may not build the frontend); the harness has no Nav, no scout page and no server rendering, and it serves a CSP header written to match the site's, not read from `next.config.ts`. Layout shift is measured on Chromium only (the other engines have no layout-shift entries). Node 24 was not run (25.8.2 only). Nothing here replaces the manual screen-reader pass (A11Y-07) or a real phone.

## Spec questions

- **SQ1. Where the stress files live.** The brief allowed `tools/checks/agent/stress/` or directly `tools/checks/agent/`. *Chosen:* `stress/`, run as `node --test "tools/checks/agent/stress/*.test.ts"`, so the W1 gate's glob stays as fast as FE0a made it and a deep run never slows a lane gate; the index's exit gate should add this line (and the browser soak line) to its "Verification" block.
- **SQ2. "Chunk-boundary independence".** There is no byte-level parser on the client (the browser's EventSource yields whole `data` strings), so the property is: every prefix of a frame payload is dropped, and multi-line data (as an SSE `data:` split joins it) parses to the same frame. If a later wave adds a `fetch`-stream parser, it needs the byte-split property itself.
- **SQ3. A DOM bound in nodes, not elements.** `Memory.getDOMCounters` counts every live node, detached ones included; the bound is the whole page (6,000 [S], about 4.5x the 1,330 measured) plus "flat once the transcript is capped" (at most 5% growth from turn 100 to 150).
- **SQ4. Layout shift per turn.** Core Web Vitals' CLS uses 5 s session windows; a soak's back-to-back turns chain them. *Chosen:* the 0.1 "good" bound [A] applied to each turn's own unexcused shifts (X3-03).

## Exit gate checklist

| Gate item | Task | Command and expectation |
|---|---|---|
| Node half green at default scale, stable, seed-independent | 7, 10 | `node --test "tools/checks/agent/stress/*.test.ts"`: 30 tests, 30 pass, three times; `PHIUTO_STRESS_SEED=12345`: the same |
| Deep scale | 7, 10 | `PHIUTO_STRESS_SCALE=20 ...`: the same counts, duration recorded |
| Typed | 2, 10 | `tsc -p tools/checks/agent/stress/tsconfig.json`: exit 0 |
| Every node property mutation-checked (ST-10) | 2 to 7 | `node_mutants.py`: 33 RED, `not red: 0` |
| No network, subprocess, clock, randomness or timer in a pure module | 7 | `nonetwork.test.ts` with its negative control; X1, X2 RED |
| Browser soak on the real flag-on build | 8 | 22 passed (three engines) or 10 (Chromium), 0 skipped; per-engine durations |
| Every soak mutation-checked | 9 | B1 to B8: RED then GREEN in the overlay harness |
| Skips say why | 8 | `10 skipped` with the reason when no site is served |
| Defects visible, not hidden | 3 | X3-01, X3-02 fixed by FE0a and pinned (C11, C12); X3-03, X3-04 reported to their owners |
| Nothing outside the owned paths changed | every task | `git status --short` of the owned paths only; `frontend/` unchanged by this plan |

**How this plan was checked (re-run 2026-10-07 after FE0a fixed X3-01 and X3-02).** Every code block above was extracted from this file into a fresh scratch tree (its `Create ... with exactly:` and `Overwrite ... with exactly:` blocks, in order), beside the CURRENT plan text of FE0a (sha256 25af5f86...b7ac55), FE0b (7ece2da7...4dc2), BE0 (df952bc4...ac55; its `<!-- file: -->` blocks, used by the browser stub) and K0a (28cab552...533f) extracted the same way, with FE0a's `live.ts` and `engineClient.ts` edits applied to copies of the real files and the real repository modules they import (symlinked read only: `backend/phiuto/*`, `frontend/src/app/scout/ui.tsx`, `types.ts`, `components/Proof.tsx`, `globals.css`, `frontend/node_modules`). Results on Node 25.8.2, Python 3.13 and Playwright 1.62.0: the prng stub RED (`fail 6`, "not implemented") then GREEN; the node half `tests 30, pass 30, fail 0, todo 0` three times (1.17 to 1.21 s each), the same under `PHIUTO_STRESS_SEED=12345`, and in 16.5 s at `PHIUTO_STRESS_SCALE=20`; `tsc` clean; all 33 node mutation rows RED then GREEN through `node_mutants.py` (54 s); the W1 glob `tools/checks/agent/*.test.ts` green beside it (0 failures, and the same count with and without this plan's folder, which it does not include; the absolute count belongs to FE0a, FE0b, S0 and X1, whichever have landed). The browser half ran in the overlay harness of Task 9, which is NOT the real Next server, through the plan's own `overlay.sh` and `-p x3_harness` with the venv's `pytest` console script (what `uv run pytest` runs): Chromium `10 passed in 66.62s`, Firefox and WebKit `12 passed` in 113 s (Firefox's 50 stops alone 74 s), rows B1 to B8 each `1 failed` then `1 passed`, and `10 skipped` with the reason when no site is set. Not run by the plan author: Task 8 Steps 3 and 4 on the real production build (the author may not build the frontend), and Node 24.
