// Loader for the shared hostile corpus, backend/tests/fixtures/agent/hostile_corpus.json, which the
// backend's BE0 writes (BE0 runs BEFORE this plan) and both suites read, so the Python and
// TypeScript strippers face one list. JSON has no safe spelling of an invisible character, so such
// text is a CODE-POINT ARRAY, {"id": "bidi", "cp": [97, 98, 99, 8238]}, expanded here with
// String.fromCodePoint. Oversized cases are DESCRIPTORS, for example
// {"id":"line-1mb","repeat":"a","count":1000000} (optional "prefix" and "suffix"), expanded here at
// load so the file stays under 100 KB.
//
// The file's outer shape is BE0's, so the walk is tolerant: any object with a string "id" and
// either a string "text", a "cp" array, or a "repeat" + "count" descriptor is a case, wherever it
// sits. An optional "normalised" (a string or a code-point array) is the Python side's expected
// output for the shared strip rule. A case with a "template" and a "pnr_stem" (the personnummer
// probes, whose Luhn digit the Python loader appends) is backend-only and is not expanded here.
// A missing file is a FAILURE, never a skip: a green run must mean the corpus was read.
//
// loadStripCorpus reads K0a's boundary corpus (backend/tests/fixtures/knowledge/strip_corpus.json):
// both ends of every stripped range and the neighbour of each, as {id, cp | text, normalised}.
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const CORPUS_PATH = fileURLToPath(new URL("../../../backend/tests/fixtures/agent/hostile_corpus.json", import.meta.url));
export const STRIP_CORPUS_PATH = fileURLToPath(new URL("../../../backend/tests/fixtures/knowledge/strip_corpus.json", import.meta.url));
/** A descriptor or code-point array may not expand past this many characters. */
const MAX_EXPANDED = 5_000_000;

export type CorpusCase = { id: string; text: string; normalised: string | null };

/** A code-point array as text; null when it is not an array of integers in 0 to 0x10FFFF. */
function fromCodePoints(value: unknown): string | null {
  if (!Array.isArray(value) || value.length > MAX_EXPANDED) return null;
  if (!value.every((cp) => Number.isInteger(cp) && cp >= 0 && cp <= 0x10ffff)) return null;
  return value.map((cp: number) => String.fromCodePoint(cp)).join("");
}

/** A corpus text as the file spells it: a string, or a code-point array. */
const spelled = (value: unknown): string | null => (typeof value === "string" ? value : fromCodePoints(value));

export function expandCase(entry: Record<string, unknown>): string | null {
  if (typeof entry.text === "string") return entry.text;
  if (entry.cp !== undefined) return fromCodePoints(entry.cp);
  const { repeat, count } = entry;
  if (typeof repeat !== "string" || typeof count !== "number" || !Number.isInteger(count) || count < 0) return null;
  if (repeat.length * count > MAX_EXPANDED) throw new Error(`corpus case ${String(entry.id)} expands past ${MAX_EXPANDED} characters`);
  const prefix = typeof entry.prefix === "string" ? entry.prefix : "";
  const suffix = typeof entry.suffix === "string" ? entry.suffix : "";
  return prefix + repeat.repeat(count) + suffix;
}

export function collectCases(json: unknown, out: CorpusCase[] = []): CorpusCase[] {
  if (Array.isArray(json)) {
    for (const item of json) collectCases(item, out);
  } else if (typeof json === "object" && json !== null) {
    const entry = json as Record<string, unknown>; // a decoded JSON object: its keys are read one by one below
    const text = typeof entry.id === "string" ? expandCase(entry) : null;
    if (text !== null) out.push({ id: String(entry.id), text, normalised: spelled(entry.normalised) });
    else for (const value of Object.values(entry)) collectCases(value, out);
  }
  return out;
}

function readJson(path: string, missing: string): unknown {
  if (!existsSync(path)) throw new Error(missing);
  return JSON.parse(readFileSync(path, "utf8"));
}

/** Every case with descriptors expanded. Throws when the file does not exist or yields no case. */
export function loadCorpus(path: string = CORPUS_PATH): CorpusCase[] {
  const cases = collectCases(readJson(path, "hostile_corpus.json is not written yet: plan w1b (BE0) runs before this plan; stop and report BLOCKED"));
  // a present file that yields nothing would make every corpus test pass without testing anything
  if (cases.length === 0) throw new Error("hostile_corpus.json holds no case with an id and a text, a cp or a repeat and count; update collectCases in corpus.ts");
  return cases;
}

/** K0a's boundary rows, each with its expected output. Throws when the file does not exist or has fewer than 30 rows. */
export function loadStripCorpus(path: string = STRIP_CORPUS_PATH): { id: string; text: string; normalised: string }[] {
  const rows = collectCases(readJson(path, "strip_corpus.json is not written yet: plan w1a (K0a) runs before this plan; stop and report BLOCKED"));
  if (rows.length < 30 || rows.some((r) => r.normalised === null)) throw new Error("strip_corpus.json must hold at least 30 rows, each with a normalised value");
  return rows.map((r) => ({ id: r.id, text: r.text, normalised: r.normalised ?? "" }));
}
