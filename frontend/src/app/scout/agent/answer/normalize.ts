/**
 * The shared unseen-character rule, in TypeScript: strip first, then NFC. The Python twin is
 * `knowledge.hygiene.normalise_text`; both read `backend/tests/fixtures/agent/hostile_corpus.json` and
 * `backend/tests/fixtures/knowledge/strip_corpus.json` (K0a's boundary rows).
 * Stripped: C0 and C1 controls except newline and tab (DEL, U+007F, the soft hyphen, U+2028 and U+2029 and
 * U+034F stay, as in the Python twin), U+200B to U+200F, U+2060, U+FEFF, U+202A to U+202E, U+2066 to
 * U+2069 and U+E0000 to U+E007F. Strip BEFORE NFC, so U+0065 U+200B
 * U+0301 becomes the one code point U+00E9; the other order leaves two. Case and line breaks stay.
 */
const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u0080-\u009f\u{200b}-\u{200f}\u{2060}\u{feff}\u{202a}-\u{202e}\u{2066}-\u{2069}\u{e0000}-\u{e007f}]/gu;

/** The deepest frame we read. A real frame is under 8 levels; anything deeper is dropped, not passed through. */
const MAX_DEPTH = 32;

export function normalizeString(text: string): string {
  return text.replace(UNSEEN, "").normalize("NFC");
}

/**
 * A deep walk over a decoded frame: every string value (and every key) is normalised, so a slot
 * cannot be forgotten. Beyond MAX_DEPTH a value becomes null (fail closed). `__proto__` keys are
 * dropped so a hostile frame cannot reach an object's prototype.
 */
export function normalizeText(value: unknown, depth = 0): unknown {
  if (typeof value === "string") return normalizeString(value);
  if (value === null || typeof value !== "object") return value;
  if (depth >= MAX_DEPTH) return null;
  if (Array.isArray(value)) return value.map((item) => normalizeText(item, depth + 1));
  const out: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(value)) {
    const clean = normalizeString(key);
    if (clean === "__proto__") continue;
    out[clean] = normalizeText(item, depth + 1);
  }
  return out;
}
