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
