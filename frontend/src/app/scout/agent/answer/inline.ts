/**
 * Text to a closed AST, in one linear pass per line (frontend part, section 11). The only nodes
 * that can come out are text, line break, strong (`**`), em (`*`), inline code, fenced code (as
 * text), lists to depth 2 and paragraphs; a leading `#` run followed by a space is a bold paragraph.
 * Everything else is literal text: `<`, `[`, `!`, `|`, raw HTML, tables, reference definitions.
 * THERE IS NO LINK SYNTAX AND NO AUTOLINKING: the only anchors on the page come from `sources[]`.
 * No regular expression touches untrusted text here, so no input can make it backtrack; a shared
 * `Budget` caps characters and nodes for a whole answer, and a cut sets `shortened`. Linear time:
 * every scanner position is visited once, and the one `indexOf` that looks ahead (a closing
 * backtick) resumes after what it found. Kept small on purpose (at most 20 decision points per
 * function): the inline scanner is `Scan` plus one function per marker, the block parser is `Block`
 * plus one function per line kind.
 */
import { ANSWER_MAX_CHARS, ANSWER_MAX_DEPTH, ANSWER_MAX_NODES } from "../flags.ts";

export type BodyInline =
  | { t: "text"; v: string }
  | { t: "br" }
  | { t: "code"; v: string }
  | { t: "strong"; c: BodyInline[] }
  | { t: "em"; c: BodyInline[] };
/** A list item is a run of blocks: its paragraph, then at most one nested list (depth 2). */
export type BodyBlock = { t: "p"; c: BodyInline[] } | { t: "code"; v: string } | { t: "list"; ordered: boolean; items: BodyBlock[][] };

/** What is left for one answer. `nodes` below 0 means a node was refused: stop parsing. */
export type Budget = { chars: number; nodes: number; shortened: boolean };

export function newBudget(chars: number = ANSWER_MAX_CHARS, nodes: number = ANSWER_MAX_NODES): Budget {
  return { chars, nodes, shortened: false };
}

/** Spends one node; false (and `shortened`) once none is left. */
export function spend(b: Budget): boolean {
  if (b.nodes <= 0) {
    b.nodes = -1;
    b.shortened = true;
    return false;
  }
  b.nodes -= 1;
  return true;
}

/** Cuts `text` to what is left and never inside a surrogate pair. */
export function take(b: Budget, text: string): string {
  if (text.length <= b.chars) {
    b.chars -= text.length;
    return text;
  }
  let end = Math.max(0, b.chars);
  const last = text.charCodeAt(end - 1);
  if (end > 0 && last >= 0xd800 && last <= 0xdbff) end -= 1;
  b.chars = 0;
  b.shortened = true;
  return text.slice(0, end);
}

// ── inline ───────────────────────────────────────────────────────────────────

type Open = { kind: "strong" | "em"; mark: string; out: BodyInline[] };

function addText(out: BodyInline[], v: string, b: Budget): void {
  if (v === "") return;
  const last = out[out.length - 1];
  if (last !== undefined && last.t === "text") {
    last.v += v;
    return;
  }
  if (spend(b)) out.push({ t: "text", v });
}

const isSpace = (c: number): boolean => c === 32 || c === 9 || c === 10;

/** The inline scanner's state: `i` is the position, `run` the start of the pending plain text. */
type Scan = { text: string; b: Budget; root: BodyInline[]; stack: Open[]; i: number; run: number; noMoreTicks: boolean };

const here = (st: Scan): BodyInline[] => (st.stack.length ? (st.stack[st.stack.length - 1] as Open).out : st.root);

function flush(st: Scan, end: number): void {
  if (end > st.run) addText(here(st), st.text.slice(st.run, end), st.b);
}

function lineBreak(st: Scan): void {
  flush(st, st.i);
  if (spend(st.b)) here(st).push({ t: "br" });
  st.i += 1;
  st.run = st.i;
}

function backtick(st: Scan): void {
  // one backtick pair: the first miss proves no later backtick can match, so this stays linear
  const close = st.noMoreTicks ? -1 : st.text.indexOf("`", st.i + 1);
  if (close === -1) st.noMoreTicks = true;
  if (close <= st.i + 1) {
    st.i += 1;
    return;
  }
  flush(st, st.i);
  if (spend(st.b)) here(st).push({ t: "code", v: st.text.slice(st.i + 1, close) });
  st.i = close + 1;
  st.run = st.i;
}

/** Closes the top frame: an empty frame stays literal. */
function closeFrame(st: Scan, top: Open): void {
  st.stack.pop();
  const width = top.kind === "em" ? 1 : 2;
  if (top.out.length === 0) addText(here(st), top.mark + "*".repeat(width), st.b);
  else if (spend(st.b)) here(st).push({ t: top.kind, c: top.out });
}

/** Handles one run of asterisks (closing frames, opening one, or literal text), then moves past the run. */
function starRun(st: Scan): void {
  const { text, i } = st;
  let j = i;
  while (j < text.length && text.charCodeAt(j) === 42) j += 1;
  flush(st, i);
  let left = j - i;
  const canClose = i > 0 && !isSpace(text.charCodeAt(i - 1));
  const canOpen = j < text.length && !isSpace(text.charCodeAt(j));
  while (left > 0 && st.b.nodes >= 0) {
    const top = st.stack[st.stack.length - 1];
    if (top !== undefined && canClose && left >= (top.kind === "em" ? 1 : 2)) {
      left -= top.kind === "em" ? 1 : 2;
      closeFrame(st, top);
      continue;
    }
    const kind = left >= 2 ? "strong" : "em";
    if (canOpen && st.stack.length < ANSWER_MAX_DEPTH && !st.stack.some((f) => f.kind === kind)) {
      st.stack.push({ kind, mark: kind === "strong" ? "**" : "*", out: [] });
      left -= kind === "strong" ? 2 : 1;
      continue;
    }
    addText(here(st), "*".repeat(left), st.b);
    left = 0;
  }
  st.i = j;
  st.run = j;
}

/** What never closed is literal: its opener, then what it held. */
function settle(st: Scan): void {
  while (st.stack.length) {
    const open = st.stack.pop() as Open; // the loop condition says it exists
    const parent = here(st);
    addText(parent, open.mark, st.b);
    for (const item of open.out) {
      const last = parent[parent.length - 1];
      if (item.t === "text" && last !== undefined && last.t === "text") last.v += item.v;
      else parent.push(item);
    }
  }
}

function inlineNodes(text: string, b: Budget): BodyInline[] {
  const st: Scan = { text, b, root: [], stack: [], i: 0, run: 0, noMoreTicks: false };
  while (st.i < text.length && b.nodes >= 0) {
    const c = text.charCodeAt(st.i);
    if (c === 10) lineBreak(st);
    else if (c === 96) backtick(st);
    else if (c === 42) starRun(st);
    else st.i += 1;
  }
  if (b.nodes >= 0) flush(st, text.length);
  settle(st);
  return st.root;
}

/** One run of inline text (a claim, a heading): charges the budget for its characters and nodes. */
export function parseInline(raw: string, b: Budget): BodyInline[] {
  return inlineNodes(take(b, raw), b);
}

// ── blocks ───────────────────────────────────────────────────────────────────

type RawItem = { level: 0 | 1; ordered: boolean; lines: string[] };

function leadingSpaces(line: string): number {
  let k = 0;
  while (k < line.length && line.charCodeAt(k) === 32) k += 1;
  return k;
}

/** The marker of a list line: its width and whether it is numbered, or null. Marker plus one space. */
function marker(line: string, at: number): { width: number; ordered: boolean } | null {
  const c = line.charCodeAt(at);
  if ((c === 45 || c === 42 || c === 43) && line.charCodeAt(at + 1) === 32) return { width: 2, ordered: false };
  let d = at;
  while (d < line.length && d - at < 9 && line.charCodeAt(d) >= 48 && line.charCodeAt(d) <= 57) d += 1;
  const stop = line.charCodeAt(d);
  if (d > at && (stop === 46 || stop === 41) && line.charCodeAt(d + 1) === 32) return { width: d + 2 - at, ordered: true };
  return null;
}

type RawList = { t: "list"; ordered: boolean; items: BodyBlock[][] };

/** A nested item joins the parent's one sub-list, which it opens when there is none. False: stop, no node left. */
function addNested(parent: BodyBlock[], r: RawItem, content: BodyInline[], b: Budget): boolean {
  let sub = parent[parent.length - 1];
  if (sub === undefined || sub.t !== "list") {
    if (!spend(b)) return false;
    sub = { t: "list", ordered: r.ordered, items: [] };
    parent.push(sub);
  }
  if (spend(b)) sub.items.push([{ t: "p", c: content }]);
  return true;
}

function buildLists(raw: RawItem[], b: Budget): BodyBlock[] {
  const out: BodyBlock[] = [];
  let current: RawList | null = null;
  for (const r of raw) {
    if (b.nodes < 0) break;
    const content = inlineNodes(r.lines.join("\n"), b);
    const parent = current?.items[current.items.length - 1];
    if (r.level === 1 && parent !== undefined) {
      if (!addNested(parent, r, content, b)) break;
      continue;
    }
    if (current === null || current.ordered !== r.ordered) {
      if (!spend(b)) break;
      current = { t: "list", ordered: r.ordered, items: [] };
      out.push(current);
    }
    if (spend(b)) current.items.push([{ t: "p", c: content }]);
  }
  return out;
}

/** The block parser's state: finished blocks, the open paragraph, the open list items, the open fence. */
type Block = { b: Budget; blocks: BodyBlock[]; para: string[]; items: RawItem[]; fence: string[] | null };

function flushPara(p: Block): void {
  if (p.para.length && spend(p.b)) p.blocks.push({ t: "p", c: inlineNodes(p.para.join("\n"), p.b) });
  p.para = [];
}

function flushList(p: Block): void {
  p.blocks.push(...buildLists(p.items, p.b));
  p.items = [];
}

function flushAll(p: Block): void {
  flushPara(p);
  flushList(p);
}

/** A line inside a fence is code until the closing fence. */
function fenceLine(p: Block, line: string, closes: boolean): void {
  if (p.fence === null) return;
  if (!closes) {
    p.fence.push(line);
    return;
  }
  if (spend(p.b)) p.blocks.push({ t: "code", v: p.fence.join("\n") });
  p.fence = null;
}

/** One to six `#` and a space make a bold paragraph; anything else returns false and stays text. */
function heading(p: Block, line: string, indent: number): boolean {
  let hashes = indent;
  while (hashes < line.length && line.charCodeAt(hashes) === 35) hashes += 1;
  if (hashes - indent > 6 || line.charCodeAt(hashes) !== 32) return false;
  flushAll(p);
  const head = inlineNodes(line.slice(hashes + 1).trim(), p.b);
  if (head.length && spend(p.b) && spend(p.b)) p.blocks.push({ t: "p", c: [{ t: "strong", c: head }] });
  return true;
}

/** A line that starts nothing: it continues the last list item, or else the paragraph. */
function continueText(p: Block, line: string): void {
  const last = p.items[p.items.length - 1];
  if (last !== undefined) last.lines.push(line);
  else p.para.push(line);
}

function startItem(p: Block, line: string, indent: number, m: { width: number; ordered: boolean }): void {
  flushPara(p);
  const level = indent >= 2 && p.items.length > 0 ? 1 : 0;
  p.items.push({ level, ordered: m.ordered, lines: [line.slice(indent + m.width)] });
}

function handleLine(p: Block, line: string): void {
  const indent = leadingSpaces(line);
  const fenced = indent <= 3 && line.startsWith("```", indent);
  if (p.fence !== null) return fenceLine(p, line, fenced);
  if (fenced) {
    flushAll(p);
    p.fence = [];
    return;
  }
  if (line.trim() === "") return flushAll(p);
  if (indent <= 3 && line.charCodeAt(indent) === 35 && heading(p, line, indent)) return;
  const m = marker(line, indent);
  if (m !== null) startItem(p, line, indent, m);
  else continueText(p, line);
}

/** A whole text body (an authored block, a closed answer): paragraphs, lists, fenced code. */
export function parseText(raw: string, b: Budget): BodyBlock[] {
  const text = take(b, raw);
  const p: Block = { b, blocks: [], para: [], items: [], fence: null };
  let pos = 0;
  while (pos <= text.length && b.nodes >= 0) {
    const end = text.indexOf("\n", pos);
    const stop = end === -1 ? text.length : end;
    handleLine(p, text.slice(pos, stop));
    if (stop === text.length) break;
    pos = stop + 1;
  }
  if (p.fence !== null && spend(b)) p.blocks.push({ t: "code", v: p.fence.join("\n") });
  flushAll(p);
  return p.blocks;
}

/** What `Answer.tsx` calls: one body of text to blocks, with `shortened` set when a bound cut it. */
export function parseBody(text: string, b: Budget = newBudget()): { blocks: BodyBlock[]; shortened: boolean } {
  const blocks = parseText(text, b);
  return { blocks, shortened: b.shortened };
}
