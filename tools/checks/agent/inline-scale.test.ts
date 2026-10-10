// S15 linearity, the part inline.test.ts cannot see: parseBody cuts to 16 KiB before scanning, so here the cut is
// lifted and the scanner meets 8x more text: a linear scanner takes about 8x the CPU time, a quadratic one about 64x.
// The bound (24x), the floor (0.5 ms) and the sizes are [S] starting values. CPU time, best of 5 and one confirming
// re-measure keep a busy machine from failing it; a wall-clock ratio did fail 2 runs in 6 (seen 2026-10-07).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): canClose computed from a copy of the whole prefix (the mixed_close family: ratio about 70)
import test from "node:test";
import assert from "node:assert/strict";
import { newBudget, parseText } from "../../../frontend/src/app/scout/agent/answer/inline.ts";

const FAMILIES: Record<string, (n: number) => string> = {
  stars: (n) => "*".repeat(n),
  open_strong: (n) => "**a ".repeat(n / 4),
  mixed_close: (n) => "*a**b*c**".repeat(n / 9),
  ticks: (n) => "`a`b".repeat(n / 4),
  list_lines: (n) => Array.from({ length: n / 10 }, (_, i) => `${" ".repeat(i % 4)}- item`).join("\n"),
  headings: (n) => "# h *x*\n".repeat(n / 8),
  fences: (n) => "```\nx\n".repeat(n / 8),
};
const SMALL = 1 << 12;
const LARGE = 1 << 15;
const cpuMs = (): number => {
  const u = process.cpuUsage();
  return (u.user + u.system) / 1000;
};
const bestOf = (runs: number, fn: () => void): number => {
  let best = Infinity;
  for (let i = 0; i < runs; i++) {
    const t0 = cpuMs();
    fn();
    best = Math.min(best, cpuMs() - t0);
  }
  return best;
};

for (const [name, make] of Object.entries(FAMILIES)) {
  test(`S15 linear scan: ${name}, 8x the input costs well under 24x the time`, () => {
    const small = make(SMALL);
    const large = make(LARGE);
    const scan = (text: string) => () => parseText(text, newBudget(Infinity, Infinity));
    scan(small)(); // warm up the JIT
    const ratio = (): number => bestOf(5, scan(large)) / Math.max(0.5, bestOf(5, scan(small)));
    const first = ratio();
    const worst = first < 24 ? first : ratio(); // confirm before failing
    assert.ok(worst < 24, `${name}: ${SMALL} to ${LARGE} chars, CPU-time ratio ${worst.toFixed(1)} (first ${first.toFixed(1)})`);
  });
}
