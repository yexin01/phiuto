// S0-ts: the engineering standards TS-01, TS-04, TS-06, TS-10, SEC-03 and "no console" over every .ts and .tsx file
// under frontend/src/app/scout/agent/ and over frontend/src/app/scout/layout.tsx, read AFTER a small lexer has blanked
// comments, string, template and regex literal text (so a word in a string or a comment is never a hit, and a
// `${...}` expression inside a template is still code). Rules (docs/superpowers/plans/2026-10-06-phiuto-superagent-
// engineering-standards.md):
//   TS-01  no `any` type, no `@ts-ignore`, no `@ts-expect-error`, no `as unknown as`, no non-null `x!.` / `x!)`.
//   TS-04  a PURE module names no `window`, `document`, `navigator`, `localStorage`, `sessionStorage`, `Math.random`,
//          `Date.now`, `setTimeout`, `setInterval`, `fetch`, `EventSource`; no other file uses `Math.random` (SEC-03)
//          or `Date.now` unless WAIVERS names it.
//   TS-06  a file is at most 400 lines.
//   TS-10  HEURISTIC: in a .tsx file, a run of JSX text (after a `>`, up to the next `<`, `{` or `}`, with no `;`, `=`,
//          `&&` or `||` in it) longer than 40 characters is prose that belongs in copy.ts or labels.ts. Known blind
//          spots: text split by `{...}` into pieces of 40 or less, and a quote that opens after a space inside JSX
//          text (it is lexed as a string and blanked to the end of the line). A reviewer still holds TS-10.
//   console  no `console.` anywhere.
// The whole check is skipped, with a printed reason, ONLY while frontend/src/app/scout/agent does not exist.
// A rule is waived only by a WAIVERS entry "<file>|<rule>|<token>" -> "reason [YYYY-MM-DD]" plus a ledger line.
// PLAN_FINDINGS lists open violations reported to a plan's owner (plan S0, "Plan findings"); each has a `todo` test
// that passes once the plan's code is fixed (then delete the entry). It is empty: S0-07 was ruled a waiver.
// SEC-03 itself: the waived Math.random may only feed the reconnect jitter, and the turn id must come from
// crypto.getRandomValues (the "SEC-03:" tests below).
// Mutation record (plan S0, Task 2 Steps 6 to 13):
//   seen red 2026-10-09 (scratch copy): TS-06 limit 400 -> 4000                  -> "negative control: TS-06 a 401-line file"
//   seen red 2026-10-09 (scratch copy): the `any` pattern narrowed to `: any`     -> "negative control: TS-01 as any"
//   seen red 2026-10-09 (scratch copy): comments no longer blanked                 -> "lexer: comments, strings and template text are blanked, ${} code is kept"
//   seen red 2026-10-09 (scratch copy): an apostrophe after a letter opens a string -> "lexer: a slash after a value is a division, and an apostrophe in JSX text opens no string"
//   seen red 2026-10-09 (scratch copy): "fetch" removed from PURE_BANNED           -> "negative control: TS-04 fetch in a pure module"
//   seen red 2026-10-09 (scratch copy): Math.random allowed outside pure modules   -> "negative control: SEC-03 Math.random in a shell"
//   seen red 2026-10-09 (scratch copy): TS-10 limit 40 -> 400                      -> "negative control: TS-10 a long JSX sentence"
//   seen red 2026-10-09 (scratch copy): the `=>` of an arrow read as a tag's end   -> "negative control, compliant twin: an arrow function in a JSX attribute is not text"
//   seen red 2026-10-09 (scratch copy): the walk skips subdirectories              -> "the file walk reaches agent/answer/ and layout.tsx, and nothing else"
//   seen red 2026-10-09 (scratch copy): a turn id accepted without crypto          -> "negative control: SEC-03 a turn id drawn from Math.random"
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { tempDir } from "./tempdir.ts";

export interface Comment { readonly line: number; readonly text: string }
export interface Lexed { readonly code: string; readonly comments: readonly Comment[] }
export interface Violation { readonly file: string; readonly line: number; readonly rule: string; readonly token: string }

const FILE_LINES_MAX = 400; // TS-06
const JSX_TEXT_MAX = 40; // TS-10 heuristic
const PURE = new Set(["marks.ts", "labels.ts", "normalize.ts", "inline.ts", "chatWire.ts", "turnStream.ts", "machine.ts",
  "flags.ts", "types.ts", "copy.ts"]);
const PURE_BANNED = ["window", "document", "navigator", "localStorage", "sessionStorage", "Math.random", "Date.now",
  "setTimeout", "setInterval", "fetch", "EventSource"];
const EVERYWHERE_BANNED: readonly (readonly [string, string])[] = [["SEC-03", "Math.random"], ["TS-04", "Date.now"]];
const TS01: readonly (readonly [string, RegExp])[] = [
  ["any", /(?<![\w$.])any(?![\w$])/],
  ["as unknown as", /\bas\s+unknown\s+as\b/],
  ["non-null !", /[\w$)\]]!(?=[.)\];,[:])/],
];
const DATED = /\S.{9,}\[\d{4}-\d{2}-\d{2}\]$/;

// "<file relative to frontend/src/app/scout>|<rule>|<token>" -> "reason [YYYY-MM-DD]".
export const WAIVERS: ReadonlyMap<string, string> = new Map([
  ["agent/AgentDock.tsx|TS-04|Date.now", "a shell: the visible countdown and the retry window read the clock [2026-10-07]"],
  ["agent/StepCard.tsx|TS-04|Date.now", "a shell: the step announcer's throttle reads the clock [2026-10-07]"],
  ["agent/chatClient.ts|SEC-03|Math.random", "finding S0-07, ruled by the controller: the shell's reconnect jitter, not an " +
    "id or a token; turn ids still come from crypto.getRandomValues (tested below) [2026-10-07]"],
]);

// Open violations in the plans' code (plan S0, "Plan findings"): key -> finding id. None is open.
export const PLAN_FINDINGS: ReadonlyMap<string, string> = new Map<string, string>([]);

// ---- the checker --------------------------------------------------------------------------------------------------

const IDENT = /[\w$]/;
const REGEX_AFTER = new Set(["(", ",", "=", ":", "[", "!", "&", "|", "?", "{", ";", "+", "-", "*", "%", "~", "^"]);
const REGEX_AFTER_WORD = new Set(["return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
  "yield", "await"]);

const blank = (text: string): string => text.replace(/[^\n]/g, " ");

function quotedEnd(src: string, i: number): number {
  const quote = src[i];
  let j = i + 1;
  while (j < src.length && src[j] !== quote && src[j] !== "\n") j += src[j] === "\\" ? 2 : 1;
  return Math.min(src[j] === quote ? j + 1 : j, src.length);
}

function regexEnd(src: string, i: number): number {
  let j = i + 1;
  let inClass = false;
  while (j < src.length && src[j] !== "\n") {
    const c = src[j];
    if (c === "\\") { j += 2; continue; }
    if (c === "[") inClass = true;
    else if (c === "]") inClass = false;
    else if (c === "/" && !inClass) return j + 1;
    j += 1;
  }
  return j;
}

/** From just after a backtick or a template's closing `}`: [end, opensExpression]. */
function templateEnd(src: string, i: number): readonly [number, boolean] {
  let j = i;
  while (j < src.length) {
    if (src[j] === "\\") { j += 2; continue; }
    if (src[j] === "`") return [j + 1, false];
    if (src[j] === "$" && src[j + 1] === "{") return [j + 2, true];
    j += 1;
  }
  return [src.length, false];
}

function regexAllowed(code: string): boolean {
  const before = code.trimEnd();
  const last = before.slice(-1);
  if (last === "") return true;
  if (REGEX_AFTER.has(last)) return true;
  const word = /[\w$]+$/.exec(before);
  return word !== null && REGEX_AFTER_WORD.has(word[0]);
}

/** Comments blanked (and returned), string/template/regex literal text blanked with its delimiters kept, `${}` code
 * kept. Same length and line breaks as `src`, so a hit's line number is the source's. A quote right after an
 * identifier character (JSX text such as "can't") does not open a string. */
export function lex(src: string): Lexed {
  let code = "";
  const comments: Comment[] = [];
  const resume: number[] = [];
  let depth = 0;
  let i = 0;
  const literal = (end: number, open: number, close: number): void => {
    code += src.slice(i, i + open) + blank(src.slice(i + open, end - close)) + src.slice(end - close, end);
    i = end;
  };
  const template = (from: number): void => {
    const [end, opens] = templateEnd(src, from);
    code += blank(src.slice(from, opens ? end - 2 : end - 1)) + src.slice(opens ? end - 2 : end - 1, end);
    if (opens) resume.push(depth);
    i = end;
  };
  while (i < src.length) {
    const c = src[i] ?? "";
    const pair = src.slice(i, i + 2);
    if (pair === "//" || pair === "/*") {
      const n = pair === "//" ? src.indexOf("\n", i) : src.indexOf("*/", i + 2);
      const end = n === -1 ? src.length : pair === "//" ? n : n + 2;
      comments.push({ line: lineOf(src, i), text: src.slice(i, end) });
      code += blank(src.slice(i, end));
      i = end;
    } else if ((c === '"' || c === "'") && !IDENT.test(src[i - 1] ?? "")) literal(quotedEnd(src, i), 1, 1);
    else if (c === "`") { code += c; template(i + 1); }
    else if (c === "/" && regexAllowed(code)) literal(regexEnd(src, i), 1, 1);
    else if (c === "}" && resume.length > 0 && resume[resume.length - 1] === depth) { resume.pop(); code += c; template(i + 1); }
    else {
      depth += c === "{" ? 1 : c === "}" ? -1 : 0;
      code += c;
      i += 1;
    }
  }
  return { code, comments };
}

function lineOf(text: string, index: number): number {
  return text.slice(0, index).split("\n").length;
}

function jsxText(file: string, code: string): Violation[] {
  const out: Violation[] = [];
  // a `>` that closes a tag: after a name, a quote, an attribute's `}` or `/`; never the `>` of `=>` or of `a > b`
  for (const m of code.matchAll(/(?<=[\w"'}/])>([^<>{}]*)(?=[<{}])/g)) {
    const text = (m[1] ?? "").replace(/\s+/g, " ").trim();
    if (text.length > JSX_TEXT_MAX && /[A-Za-z]{2,}/.test(text) && !/;|=|&&|\|\|/.test(text)) {
      out.push({ file, line: lineOf(code, m.index ?? 0), rule: "TS-10", token: text });
    }
  }
  return out;
}

function hits(file: string, code: string, rule: string, token: string, pattern: RegExp): Violation[] {
  const out: Violation[] = [];
  code.split("\n").forEach((text, n) => {
    if (pattern.test(text)) out.push({ file, line: n + 1, rule, token });
  });
  return out;
}

const word = (name: string): RegExp => new RegExp(`(?<![\\w$.])${name.replace(".", "\\s*\\.\\s*")}(?![\\w$])`);

/** Every violation in one file's source. `file` is the path relative to frontend/src/app/scout. Pure. */
export function checkSource(file: string, src: string): Violation[] {
  const { code, comments } = lex(src);
  const name = file.split("/").pop() ?? file;
  const out: Violation[] = [];
  for (const [token, pattern] of TS01) out.push(...hits(file, code, "TS-01", token, pattern));
  for (const c of comments) {
    for (const token of ["@ts-ignore", "@ts-expect-error"]) {
      if (c.text.includes(token)) out.push({ file, line: c.line, rule: "TS-01", token });
    }
  }
  if (PURE.has(name)) for (const token of PURE_BANNED) out.push(...hits(file, code, "TS-04", token, word(token)));
  else for (const [rule, token] of EVERYWHERE_BANNED) out.push(...hits(file, code, rule, token, word(token)));
  out.push(...hits(file, code, "console", "console.", /(?<![\w$.])console\s*\./));
  const lines = src.split("\n").length - (src.endsWith("\n") ? 1 : 0);
  if (lines > FILE_LINES_MAX) out.push({ file, line: lines, rule: "TS-06", token: `${lines} lines` });
  if (file.endsWith(".tsx")) out.push(...jsxText(file, code));
  return out;
}

/** SEC-03: `newTurnId` draws its bytes from crypto.getRandomValues (lexed code of chatWire.ts). */
export function turnIdIsCryptographic(code: string): boolean {
  return /function newTurnId\([^)]*crypto\.getRandomValues\(/.test(code);
}

/** SEC-03: every Math.random of a file only feeds an injected jitter source (`random: () => Math.random()`). */
export function randomOnlyFeedsJitter(code: string): boolean {
  return code.split("\n").every((line) => !/Math\s*\.\s*random/.test(line) || /\brandom:\s*\(\)\s*=>\s*Math\.random\(\)/.test(line));
}

export const keyOf = (v: Violation): string => `${v.file}|${v.rule}|${v.token}`;

/** Every .ts/.tsx file under `scout`/agent (any depth) plus `scout`/layout.tsx when it exists, relative, sorted. */
export function scoutFiles(scout: string): string[] {
  const found: string[] = [];
  const walk = (dir: string): void => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      if (e.isDirectory()) walk(join(dir, e.name));
      else if (/\.tsx?$/.test(e.name)) found.push(relative(scout, join(dir, e.name)).split("\\").join("/"));
    }
  };
  if (existsSync(join(scout, "agent"))) walk(join(scout, "agent"));
  if (existsSync(join(scout, "layout.tsx"))) found.push("layout.tsx");
  return found.sort();
}

// ---- end of the checker -------------------------------------------------------------------------------------------

// ---- the lexer ------------------------------------------------------------------------------------------------------

test("lexer: comments, strings and template text are blanked, ${} code is kept", () => {
  const src = 'const a = "any"; // any here\n/* window */ const b = `x ${window.y} any`;\n';
  const { code, comments } = lex(src);
  assert.equal(code.length, src.length);
  assert.doesNotMatch(code, /\bany\b/);
  assert.match(code, /\$\{window\.y\}/);
  assert.deepEqual(comments.map((c) => c.line), [1, 2]);
});

test("lexer: a regex literal holding // or a quote is not a comment or a string", () => {
  const { code } = lex("const r = /https?:\\/\\/[^']+/g; const t = window;\n");
  assert.match(code, /const t = window;/);
});

test("lexer: a slash after a value is a division, and an apostrophe in JSX text opens no string", () => {
  assert.match(lex("const x = a / b; const y = c / d; window;\n").code, /window;/);
  assert.match(lex("<p>We can't go; window</p>\n").code, /window/);
});

test("lexer: nested templates return to code at the right brace", () => {
  const { code } = lex("const s = `a ${f({ k: `b ${any} c` })} d`; window;\n");
  assert.match(code, /\$\{any\}/);
  assert.match(code, /window;/);
});

// ---- negative controls (TEST-06) ----------------------------------------------------------------------------------

const BAD: readonly (readonly [string, string, string, string])[] = [ // [name, file, source, expected key]
  ["TS-01 : any", "agent/x.ts", "export const f = (a: any): number => 1;\n", "agent/x.ts|TS-01|any"],
  ["TS-01 as any", "agent/x.ts", "export const f = (a: unknown) => a as any;\n", "agent/x.ts|TS-01|any"],
  ["TS-01 any[]", "agent/x.ts", "export const xs: any[] = [];\n", "agent/x.ts|TS-01|any"],
  ["TS-01 <any>", "agent/x.ts", "export const m = new Map<string, any>();\n", "agent/x.ts|TS-01|any"],
  ["TS-01 @ts-ignore", "agent/x.ts", "// @ts-ignore\nexport const x = 1;\n", "agent/x.ts|TS-01|@ts-ignore"],
  ["TS-01 @ts-expect-error", "agent/x.ts", "/* @ts-expect-error */ export const x = 1;\n",
    "agent/x.ts|TS-01|@ts-expect-error"],
  ["TS-01 as unknown as", "agent/x.ts", "export const n = (s: string) => s as unknown as number;\n",
    "agent/x.ts|TS-01|as unknown as"],
  ["TS-01 non-null", "agent/x.ts", "export const n = (m: Map<string, string>) => m.get('a')!.length;\n",
    "agent/x.ts|TS-01|non-null !"],
  ["TS-04 fetch in a pure module", "agent/chatWire.ts", "export const go = () => fetch('/x');\n",
    "agent/chatWire.ts|TS-04|fetch"],
  ["TS-04 window in a pure module", "agent/answer/inline.ts", "export const w = () => window.innerWidth;\n",
    "agent/answer/inline.ts|TS-04|window"],
  ["TS-04 a timer in a pure module", "agent/turnStream.ts", "export const t = () => setTimeout(() => 1, 5);\n",
    "agent/turnStream.ts|TS-04|setTimeout"],
  ["SEC-03 Math.random in a shell", "agent/Dock.tsx", "export const r = () => Math.random();\n",
    "agent/Dock.tsx|SEC-03|Math.random"],
  ["TS-04 Date.now in a shell", "agent/Dock.tsx", "export const r = () => Date.now();\n", "agent/Dock.tsx|TS-04|Date.now"],
  ["console", "layout.tsx", "export const f = () => console.log('x');\n", "layout.tsx|console|console."],
  ["TS-06 a 401-line file", "agent/x.ts", "export const x = 1;\n".repeat(401), "agent/x.ts|TS-06|401 lines"],
  ["TS-10 a long JSX sentence", "agent/X.tsx",
    "export const X = () => <p>This sentence is written straight into the component.</p>;\n",
    "agent/X.tsx|TS-10|This sentence is written straight into the component."],
];

for (const [name, file, src, expected] of BAD) {
  test(`negative control: ${name}`, () => {
    const keys = checkSource(file, src).map(keyOf);
    assert.ok(keys.includes(expected), `${expected} not in ${JSON.stringify(keys)}`);
  });
}

const GOOD: readonly (readonly [string, string, string])[] = [ // [name, file, source with no violation]
  ["words in strings and comments", "agent/chatWire.ts",
    "// window, fetch and any in a comment\nexport const s = \"any window fetch Date.now()\";\n"],
  ["identifiers that only contain a banned word", "agent/flags.ts",
    "export const fetched = 1; export const company = 2; export const anyway = 3; const o = { many: 1 }; o.many;\n"],
  ["a timer handed in as a parameter", "agent/turnStream.ts",
    "export interface Timers { readonly setTimer: (fn: () => void, ms: number) => number }\n"],
  ["a cryptographic random source in a shell", "agent/chatClient.ts",
    "export const r = () => crypto.getRandomValues(new Uint32Array(1))[0];\n"],
  ["copy through COPY, short JSX text, code with > and <", "agent/X.tsx",
    "export const X = () => <p title=\"a long attribute that is not text at all here\">{COPY.x} Ok</p>;\n" +
    "export const y = (a: number, b: number) => a > b && someLongFunctionName(a, b) < 10 && anotherOne(b) > 3;\n"],
  ["an arrow function in a JSX attribute is not text", "agent/answer/X.tsx",
    "export const X = () => <button onClick={() => document.getElementById(rowId(n))?.focus()}>[{n}]</button>;\n"],
  ["!== and a logical not", "agent/x.ts", "export const f = (a: number, b: boolean) => a!==1 && !b && (!b);\n"],
  ["exactly 400 lines", "agent/x.ts", "export const x = 1;\n".repeat(400)],
];

for (const [name, file, src] of GOOD) {
  test(`negative control, compliant twin: ${name}`, () => {
    assert.deepEqual(checkSource(file, src).map(keyOf), []);
  });
}

test("negative control: SEC-03 a turn id drawn from Math.random", () => {
  assert.equal(turnIdIsCryptographic(lex("export function newTurnId(): string { return String(Math.random()); }\n").code), false);
  assert.equal(turnIdIsCryptographic(lex(
    "export function newTurnId(bytes: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string { return ''; }\n").code), true);
});

test("negative control: SEC-03 Math.random used for anything but the jitter", () => {
  assert.equal(randomOnlyFeedsJitter(lex("const id = Math.random().toString(36);\n").code), false);
  assert.equal(randomOnlyFeedsJitter(lex("      random: () => Math.random(),\n").code), true);
});

test("the file walk reaches agent/answer/ and layout.tsx, and nothing else", () => {
  const scout = tempDir("s0ts-");
  for (const rel of ["agent/a.ts", "agent/answer/B.tsx", "agent/notes.md", "layout.tsx", "page.tsx", "live.ts"]) {
    mkdirSync(join(scout, rel, ".."), { recursive: true });
    writeFileSync(join(scout, rel), "export {};\n");
  }
  assert.deepEqual(scoutFiles(scout), ["agent/a.ts", "agent/answer/B.tsx", "layout.tsx"]);
});

test("every waiver carries a reason and a date", () => {
  for (const [key, reason] of WAIVERS) {
    assert.equal(key.split("|").length, 3, key);
    assert.match(reason, DATED, key);
  }
});

// ---- the repository -----------------------------------------------------------------------------------------------

const SCOUT = fileURLToPath(new URL("../../../frontend/src/app/scout/", import.meta.url));
const ABSENT = existsSync(join(SCOUT, "agent")) ? false : "frontend/src/app/scout/agent does not exist yet (FE0a creates it)";
const FILES = ABSENT === false ? scoutFiles(SCOUT) : [];
const found = FILES.flatMap((f) => checkSource(f, readFileSync(join(SCOUT, f), "utf8")));

test("agent/** and layout.tsx obey TS-01, TS-04, TS-06, TS-10, SEC-03 and the console rule", { skip: ABSENT }, () => {
  assert.ok(FILES.length > 0, "the agent directory exists but holds no .ts or .tsx file");
  const open = found.filter((v) => !WAIVERS.has(keyOf(v)) && !PLAN_FINDINGS.has(keyOf(v)));
  assert.deepEqual(open.map((v) => `${v.file}:${v.line} ${v.rule} ${v.token}`), []);
});

test("every waiver still matches a violation in a file that exists", { skip: ABSENT }, () => {
  const keys = new Set(found.map(keyOf));
  const stale = [...WAIVERS.keys()].filter((k) => FILES.includes(k.split("|")[0] ?? "") && !keys.has(k));
  assert.deepEqual(stale, []);
});

const CHAT_WIRE = join(SCOUT, "agent", "chatWire.ts");
const CHAT_CLIENT = join(SCOUT, "agent", "chatClient.ts");
const NO_WIRE = existsSync(CHAT_WIRE) ? false : "agent/chatWire.ts does not exist yet (FE0a Task 8 creates it)";

test("SEC-03: the turn id is drawn from crypto.getRandomValues, and Math.random only feeds the jitter", { skip: NO_WIRE }, () => {
  assert.ok(turnIdIsCryptographic(lex(readFileSync(CHAT_WIRE, "utf8")).code), "newTurnId does not use crypto.getRandomValues");
  for (const f of FILES) {
    if (f !== "agent/chatClient.ts") continue;
    assert.ok(randomOnlyFeedsJitter(lex(readFileSync(CHAT_CLIENT, "utf8")).code), "Math.random reaches more than the jitter");
  }
});

for (const [key, id] of PLAN_FINDINGS) {
  test(`plan finding ${id} is fixed: ${key}`, { todo: id }, () => {
    assert.ok(!found.some((v) => keyOf(v) === key), `${key} is still in the plan's code`);
  });
}
