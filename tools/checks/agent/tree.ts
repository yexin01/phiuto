// Helpers for the check-script tests: a fixture repo in a temp directory, and a run of one script
// against it with --root.
import { spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { tempDir } from "./tempdir.ts";

const CHECKS = fileURLToPath(new URL("../", import.meta.url));
export const SC = "frontend/src/app/scout/";

export function tree(files: Record<string, string>): string {
  const root = tempDir("agent-check-");
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  }
  return root;
}

export function run(script: string, root: string): { code: number | null; out: string } {
  const r = spawnSync(process.execPath, [join(CHECKS, script), "--root", root], { encoding: "utf8" });
  // a script that is missing or throws also exits 1, which is the code a "must fail" case expects: never read a crash as a finding
  if (r.error || r.signal || /\n\s+at .+\)?\s*$/m.test(r.stderr)) throw new Error(`${script} crashed: ${r.error?.message ?? r.signal ?? r.stderr.slice(0, 300)}`);
  return { code: r.status, out: r.stdout + r.stderr };
}

/** A tree both scripts pass: the door files, prose that names fetch( in comments, and a handler-free entry. */
export const GOOD: Record<string, string> = {
  [`${SC}engineClient.ts`]: "export async function call() { return fetch('x'); }\n",
  [`${SC}agent/chatClient.ts`]: "export const open = () => new EventSource('x');\n",
  [`${SC}live.ts`]: "/**\n * says `new EventSource` in prose\n */\nexport const A = 1;\n",
  [`${SC}ScoutEntry.tsx`]: "// fetch( in a whole-line comment\nexport const startRun = () => 1;\n",
};
