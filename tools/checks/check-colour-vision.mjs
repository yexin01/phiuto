#!/usr/bin/env node
// Colour-vision proof for the checker's marks (docs/PRODUCT-DESIGN-REBUILD-PLAN.md section 7.2, 8).
// Simulates deuteranopia and protanopia (Machado 2009, full severity, in linear RGB) and reports
// CIE76 distance between the marks. A rough guide, not a conformance test: the marks are also
// shape-coded (underline, dotted, strike, fill), which is what WCAG 1.4.1 requires.
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../../frontend/src/app/globals.css", import.meta.url), "utf8");
const tok = (name) => {
  const m = css.match(new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!m) throw new Error(`--color-${name} not found in globals.css`);
  return m[1];
};
const MARKS = { checked: tok("pencil"), cut: tok("cut"), ink: tok("text") };
const MIN = 60; // checked vs cut, per the plan's success measure

const M = {
  deuteranopia: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  protanopia: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
};
const toLin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toSrgb = (c) => { c = Math.min(1, Math.max(0, c)); return c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055; };
const rgb = (hex) => [1, 3, 5].map((i) => toLin(parseInt(hex.slice(i, i + 2), 16) / 255));
const sim = (hex, m) => m.map((row) => toSrgb(row[0] * rgb(hex)[0] + row[1] * rgb(hex)[1] + row[2] * rgb(hex)[2]));
function lab(srgb) {
  const [r, g, b] = srgb.map(toLin);
  const x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, y = 0.2126 * r + 0.7152 * g + 0.0722 * b, z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883;
  const f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
  return [116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))];
}
const dE = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
const normal = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);

let fail = false;
for (const [label, m] of [["normal", null], ...Object.entries(M)]) {
  const col = (hex) => lab(m ? sim(hex, m) : normal(hex));
  const pairs = [["checked", "cut"], ["checked", "ink"], ["cut", "ink"]];
  const row = pairs.map(([a, b]) => `${a}/${b} ${dE(col(MARKS[a]), col(MARKS[b])).toFixed(0)}`).join("  ");
  const checkedCut = dE(col(MARKS.checked), col(MARKS.cut));
  if (checkedCut < MIN) fail = true;
  console.log(`${label.padEnd(13)} ${row}`);
}
if (fail) { console.error(`FAIL - checked vs cut is under ${MIN} in a simulation`); process.exit(1); }
console.log(`OK - checked vs cut is at least ${MIN} under normal vision, deuteranopia and protanopia.`);
