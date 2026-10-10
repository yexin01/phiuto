// S1, S9, S13 (scheme part), S16 and the import rules, by reading the source of agent/** (and
// layout.tsx once it exists). Comments are stripped first. A pattern here is the cheap, honest
// version of "no storage written": the browser pass proves it at run time, this keeps a line that
// could break it from being written.
// Mutation record:
//   seen red 2026-10-09 (scratch copy): an `innerHTML` assignment added to inline.ts (a markup sink)
//   seen red 2026-10-09 (scratch copy): `localStorage` referenced in chatWire.ts (the history persisted)
//   seen red 2026-10-09 (scratch copy): a `.ts` import without its suffix in turnStream.ts (node cannot load it)
//   seen red 2026-10-09 (scratch copy): a `turn_id:` key written in chatClient.ts (a second place that builds the request body)
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const SCOUT = fileURLToPath(new URL("../../../frontend/src/app/scout/", import.meta.url));
const AGENT = join(SCOUT, "agent");

function* walk(dir: string): Generator<string> {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    if (e.isDirectory()) yield* walk(path);
    else if (/\.(ts|tsx)$/.test(e.name)) yield path;
  }
}
const strip = (src: string): string => src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^[ \t]*\/\/.*$/gm, "");
const files = [...walk(AGENT), ...(existsSync(join(SCOUT, "layout.tsx")) ? [join(SCOUT, "layout.tsx")] : [])].map((path) => ({
  rel: relative(SCOUT, path), text: strip(readFileSync(path, "utf8")),
}));

const BANNED: [string, RegExp][] = [
  ["S1 markup sink", /\b(innerHTML|dangerouslySetInnerHTML|outerHTML|insertAdjacentHTML)\b|document\.write\b|\beval\s*\(|\bnew\s+Function\b/],
  ["S9 browser storage", /\b(localStorage|sessionStorage|indexedDB|cookieStore)\b|document\.cookie\b/],
  ["S16 dynamic rendering", /\b(cookies|headers)\s*\(|\bsearchParams\b|\buseSearchParams\b/],
  ["the environment is read once, in live.ts", /\bprocess\.env\b/],
  ["a scheme literal reaches the bundle", /:\/\//],
];

test("agent/** has files to scan", () => {
  assert.ok(files.length >= 9, `only ${files.length} files`);
});

for (const [name, pattern] of BANNED) {
  test(`${name}: none in agent/** or layout.tsx`, () => {
    for (const f of files) {
      const hit = f.text.split("\n").findIndex((line) => pattern.test(line));
      assert.equal(hit, -1, `${f.rel}:${hit + 1}`);
    }
  });
}

test("engineClient is imported only by chatClient.ts, and nothing under agent/ uses the @/ alias", () => {
  for (const f of files) {
    if (f.rel !== "agent/chatClient.ts") assert.doesNotMatch(f.text, /engineClient/, f.rel);
    assert.doesNotMatch(f.text, /from\s+["']@\//, f.rel);
  }
});

test("the request body is built in one place: `turn_id` is a key only in chatWire.ts", () => {
  for (const f of files) if (f.rel !== "agent/chatWire.ts") assert.doesNotMatch(f.text, /\bturn_id\s*:/, f.rel);
});

const PURE = ["flags", "types", "copy", "machine", "chatWire", "turnStream", "answer/normalize", "answer/inline"];

test("pure modules import only relative paths with an explicit .ts suffix, so node --test can load them", () => {
  for (const name of PURE) {
    const f = files.find((x) => x.rel === `agent/${name}.ts`);
    assert.ok(f, `agent/${name}.ts exists`);
    for (const m of f.text.matchAll(/\bfrom\s+["']([^"']+)["']/g)) {
      assert.match(m[1] ?? "", /^\.{1,2}\/.*\.ts$/, `${f.rel} imports ${m[1]}`);
    }
  }
});
