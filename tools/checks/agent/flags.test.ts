// The build switch is dark by default, and the shared limits are the spec's numbers.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): live.ts AGENT_FLAG changed to `!== "off"` (the dock would be on by default)
import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import * as flags from "../../../frontend/src/app/scout/agent/flags.ts";

const FLAGS = pathToFileURL(fileURLToPath(new URL("../../../frontend/src/app/scout/agent/flags.ts", import.meta.url))).href;
const ENGINE = { NEXT_PUBLIC_ENGINE_URL: "https://engine.example.invalid", NEXT_PUBLIC_PRIVACY_URL: "https://privacy.example.invalid/p" };

/** AGENT_OPEN as a fresh process sees it: the flag is read once at import, from the build environment. */
function agentOpen(env: Record<string, string>): string {
  const r = spawnSync(process.execPath, ["--input-type=module", "-e", `import("${FLAGS}").then((m) => console.log(m.AGENT_OPEN))`], { env: { PATH: process.env.PATH ?? "", ...env }, encoding: "utf8" });
  return r.stdout.trim();
}

test("dark by default: the dock exists only with the flag AND an open scout", () => {
  assert.equal(agentOpen({}), "false");
  assert.equal(agentOpen({ NEXT_PUBLIC_AGENT: "on" }), "false", "no engine, no privacy notice");
  assert.equal(agentOpen({ ...ENGINE }), "false", "the scout is open but the flag is not");
  assert.equal(agentOpen({ ...ENGINE, NEXT_PUBLIC_AGENT: "yes" }), "false", "only the exact value on counts");
  assert.equal(agentOpen({ ...ENGINE, NEXT_PUBLIC_AGENT: "on" }), "true");
});

test("the limits are the spec's starting values", () => {
  assert.deepEqual(
    [flags.MESSAGE_MAX, flags.HISTORY_MAX_ITEMS, flags.HISTORY_ITEM_MAX, flags.BODY_MAX_BYTES, flags.ACTIONS_MAX, flags.DIGEST_MAX_BYTES],
    [2_000, 8, 1_024, 16_384, 48, 2_048],
  );
  assert.deepEqual([flags.ANSWER_MAX_CHARS, flags.ANSWER_MAX_NODES, flags.ANSWER_MAX_DEPTH, flags.SOURCES_MAX, flags.QUOTE_MAX], [16_384, 500, 3, 20, 400]);
  assert.deepEqual([flags.FRAME_MAX_CHARS, flags.SEQ_MAX, flags.TRANSCRIPT_MAX], [65_536, 10_000, 200]);
  assert.deepEqual([flags.DWELL_MS, flags.MAX_ACTIONS_PER_TURN, flags.MAX_TURN_MS, flags.MIN_GAP_MS, flags.TURN_DEADLINE_MS], [700, 8, 60_000, 600, 120_000]);
  assert.deepEqual([flags.REOPEN_MIN_MS, flags.REOPEN_MAX_MS, flags.MAX_ERRORS_IN_A_ROW, flags.STALE_AFTER_MS, flags.MAX_REOPENS], [2_000, 30_000, 3, 5_000, 3]);
});
