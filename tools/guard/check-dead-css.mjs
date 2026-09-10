#!/usr/bin/env node
// tools/guard/check-dead-css.mjs - the check `npm run build` structurally cannot do.
//
// WHY THIS EXISTS. On 2026-09-09 a green build shipped 28 dead interactive
// states and one reduced-motion accessibility bug. typecheck, lint and build
// all passed, because `display:flex` in JSX and `display:none` in a media query
// are both perfectly valid - nothing in the toolchain compares them.
//
// WHAT IT DOES NOT CATCH: anything not expressible as a conditional CSS rule
// losing to an inline style. It says nothing about contrast, layout, keyboard
// access or whether the copy is true. Do not read a green run as "the page is
// fine" - it means exactly one bug class is absent.
//
// Catches one class of bug: a CSS rule that is meant to apply CONDITIONALLY
// (inside an @media block, or on a :hover/:focus state) but can never win,
// because an element carries an UNCONDITIONAL inline style setting the same
// property. Inline styles beat any selector that lacks !important.
//
// Zero dependencies. Node builtins only. Reads the build output:
//   frontend/.next/static/css/*.css      (compiled CSS - what actually shipped)
//   frontend/.next/server/app/*.html     (prerendered HTML - what actually shipped)

import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const ROOT = process.argv[2] ?? ".";
const CSS_DIR = join(ROOT, ".next/static/css");
const HTML_DIR = join(ROOT, ".next/server/app");

// ---------- 1. parse compiled CSS into conditional rules ----------
function parseCss(css) {
  const rules = [];
  let i = 0, buf = "", stack = [];
  while (i < css.length) {
    const c = css[i];
    if (c === "/" && css[i + 1] === "*") { i = css.indexOf("*/", i) + 2 || css.length; continue; }
    if (c === "{") {
      const head = buf.trim(); buf = ""; i++;
      if (head.startsWith("@")) { stack.push(head); }
      else {
        // a declaration block: read to matching }
        let depth = 1, j = i, body = "";
        while (j < css.length && depth > 0) {
          if (css[j] === "{") depth++;
          else if (css[j] === "}") { depth--; if (!depth) break; }
          body += css[j]; j++;
        }
        rules.push({ selector: head, body, at: [...stack] });
        i = j + 1;
      }
      continue;
    }
    if (c === "}") { stack.pop(); buf = ""; i++; continue; }
    buf += c; i++;
  }
  return rules;
}

function declarations(body) {
  const out = [];
  for (const raw of body.split(";")) {
    const k = raw.indexOf(":");
    if (k < 0) continue;
    const prop = raw.slice(0, k).trim().toLowerCase();
    const val = raw.slice(k + 1).trim();
    if (!/^[a-z-]+$/.test(prop)) continue;
    out.push({ prop, val, important: /!\s*important\s*$/i.test(val) });
  }
  return out;
}

// rightmost compound of a selector -> the element the rule actually targets
function targetKeys(selector) {
  const keys = [];
  for (const alt of selector.split(",")) {
    const compound = alt.trim().split(/\s+|(?=>)|(?<=>)/).filter(Boolean).pop() ?? "";
    const state = /:(hover|focus|focus-visible|focus-within|active)\b/.exec(compound);
    for (const m of compound.matchAll(/\.([A-Za-z0-9_-]+)/g)) keys.push({ key: "." + m[1], state: state?.[1] ?? null });
    for (const m of compound.matchAll(/\[([A-Za-z0-9_-]+)[^\]]*\]/g)) keys.push({ key: "[" + m[1] + "]", state: state?.[1] ?? null });
  }
  return keys;
}

// property families - inline `background` also defeats `background-color`
const FAMILY = (p) => p.split("-")[0];

const index = new Map(); // key -> [{prop, val, why, selector}]
const vars = new Map();
let cssFiles = 0;
for (const f of readdirSync(CSS_DIR)) {
  if (!f.endsWith(".css")) continue;
  cssFiles++;
  const parsed = parseCss(readFileSync(join(CSS_DIR, f), "utf8"));
  for (const rule of parsed) {
    if (/(^|,)\s*:root\s*$/.test(rule.selector)) {
      for (const m of rule.body.matchAll(/(--[A-Za-z0-9_-]+)\s*:\s*([^;]+)/g)) vars.set(m[1], m[2].trim());
    }
  }
  for (const rule of parsed) {
    const media = rule.at.filter((a) => a.startsWith("@media"));
    for (const { key, state } of targetKeys(rule.selector)) {
      // only CONDITIONAL rules: inside @media, or on an interaction state
      const why = state ? `:${state}` : media.length ? media.join(" ") : null;
      if (!why) continue;
      for (const d of declarations(rule.body)) {
        if (d.important) continue; // !important already wins - fine
        if (!index.has(key)) index.set(key, []);
        index.get(key).push({ ...d, why, selector: rule.selector.replace(/\s+/g, " ") });
      }
    }
  }
}

const resolve = (v) => {
  let out = String(v), n = 0;
  while (/var\(/.test(out) && n++ < 5) out = out.replace(/var\((--[A-Za-z0-9_-]+)[^)]*\)/g, (_, k) => vars.get(k) ?? _);
  return out.trim().toLowerCase().replace(/\s+/g, " ");
};

// ---------- 2. scan prerendered HTML for inline styles ----------
const findings = [];
let htmlFiles = 0, elementsScanned = 0;
for (const f of readdirSync(HTML_DIR)) {
  if (!f.endsWith(".html")) continue;
  htmlFiles++;
  const html = readFileSync(join(HTML_DIR, f), "utf8");
  for (const m of html.matchAll(/<([a-zA-Z][a-zA-Z0-9-]*)\s([^>]*?)>/g)) {
    const attrs = m[2];
    const style = /style="([^"]*)"/.exec(attrs);
    if (!style) continue;
    elementsScanned++;
    const inline = new Map();
    for (const d of declarations(style[1].replace(/&quot;/g, '"'))) inline.set(d.prop, d);
    const keys = [];
    const cls = /class="([^"]*)"/.exec(attrs);
    if (cls) for (const c of cls[1].split(/\s+/).filter(Boolean)) keys.push("." + c);
    for (const a of attrs.matchAll(/\s(data-[A-Za-z0-9-]+)[=\s>]/g)) keys.push("[" + a[1] + "]");
    for (const key of keys) {
      for (const rule of index.get(key) ?? []) {
        const hit = inline.get(rule.prop)
          ?? [...inline.values()].find((d) => FAMILY(d.prop) === FAMILY(rule.prop) && (d.prop.length < rule.prop.length || rule.prop.length < d.prop.length));
        if (!hit || hit.important) continue;
        const same = resolve(rule.val) === resolve(hit.val);
        findings.push({
          route: f, selector: rule.selector, cond: rule.why, prop: rule.prop,
          wanted: rule.val, inline: `${hit.prop}:${hit.val}`, el: m.index, same,
        });
      }
    }
  }
}

// ---------- 3. report ----------
const groups = new Map();
const seenEl = new Set();
for (const f of findings) {
  const elKey = `${f.route}|${f.el}|${f.prop}|${f.cond}`;
  if (seenEl.has(elKey)) continue; seenEl.add(elKey);
  const k = `${f.route}|${f.selector}|${f.prop}|${f.same}`;
  if (!groups.has(k)) groups.set(k, { ...f, n: 0 });
  groups.get(k).n++;
}
const dead = [...groups.values()].filter((g) => !g.same);
const harmless = [...groups.values()].filter((g) => g.same);
console.log(`scanned ${cssFiles} css file(s), ${htmlFiles} prerendered route(s), ${elementsScanned} elements with inline styles`);
if (!dead.length && !harmless.length) { console.log("OK - no conditional CSS rule is defeated by an inline style."); process.exit(0); }
if (dead.length) console.log(`\nDEAD CSS - a conditional rule that can never win (inline style outranks it):\n`);
for (const g of dead) {
  console.log(`  [FAIL] ${g.route}  ${g.selector} { ${g.prop}: ${g.wanted} }`);
  console.log(`         applies only under ${g.cond}, but ${g.n} matching element(s) ship style="${g.inline}"`);
  console.log(`         => the ${g.cond === ":hover" || g.cond === ":active" ? "state never renders" : "conditional state never renders"}. Fix: !important, or drop the inline ${g.prop}.\n`);
}
for (const g of harmless) {
  console.log(`  [info] ${g.route}  ${g.selector} { ${g.prop} } x${g.n} - dead too, but the inline value already equals the intended one. No visible bug.`);
}
process.exit(dead.length ? 1 : 0);
