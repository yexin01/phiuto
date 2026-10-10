// The TypeScript twin of the backend's offline proof (X2), and the run-time half of TS-04 and TEST-03: every network
// door, subprocess door, clock, random source and timer of this process is replaced by a stub that records the call and
// throws, the pure modules are imported only AFTER that (so an import-time side effect is caught too), and every pure
// entry point is called once. The static guard (FE0a static.test.ts) reads the source; this watches the process.
// `crypto.getRandomValues` stays: it is the one randomness TS-04 allows (newTurnId).
// Mutation record:
//   seen red 2026-10-09 (scratch copy): copy.ts calls globalThis.fetch at import ("fetch" recorded, the import throws)
//   seen red 2026-10-09 (scratch copy): machine.ts reads Date.now() in the `open` handler ("Date.now" recorded during the smoke)
//   seen red 2026-10-09 (scratch copy): machine.ts reads `new Date().getTime()` in `open` ("new Date()" recorded; X3-FIX)
//   seen red 2026-10-09 (scratch copy): machine.ts calls setImmediate in `open` ("setImmediate" recorded; X3-FIX)
//   seen red 2026-10-09 (scratch copy): the setImmediate stub removed (negative control: "Missing expected exception"; X3-FIX)
//   seen red 2026-10-09 (scratch copy): `new Date()` passed through (negative control: "Missing expected exception"; X3-FIX)
//   seen red 2026-10-09 (scratch copy): the localStorage getter stub removed (negative control; X3-FIX)
import { existsSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
import childProcess from "node:child_process";
import dgram from "node:dgram";
import dns from "node:dns";
import http from "node:http";
import https from "node:https";
import { syncBuiltinESMExports } from "node:module";
import net from "node:net";
import tls from "node:tls";

/** Every call to a stubbed door, in order. Each stub records first and then throws, so a caught throw is still seen. */
const calls: string[] = [];
const refuse = (name: string) => (..._args: unknown[]): never => {
  calls.push(name);
  throw new Error(`X3 no-network: ${name} was called`);
};

/** Replaces `obj[key]` with a refusing stub; returns the restore. */
function stub(obj: object, key: string, name: string): () => void {
  const had = Object.getOwnPropertyDescriptor(obj, key);
  Object.defineProperty(obj, key, { value: refuse(name), writable: true, configurable: true });
  return () => (had === undefined ? Reflect.deleteProperty(obj, key) : Object.defineProperty(obj, key, had));
}

// the network and subprocess doors: installed for the whole file, before any pure module is imported
for (const key of ["fetch", "XMLHttpRequest", "EventSource", "WebSocket"]) stub(globalThis, key, key);
for (const [mod, name, keys] of [
  [net, "net", ["connect", "createConnection"]], [http, "http", ["request", "get"]], [https, "https", ["request", "get"]],
  [tls, "tls", ["connect"]], [dns, "dns", ["lookup", "resolve"]], [dgram, "dgram", ["createSocket"]],
  [childProcess, "child_process", ["spawn", "spawnSync", "exec", "execSync", "execFile", "execFileSync", "fork"]],
] as const) {
  for (const key of keys) stub(mod, key, `${name}.${key}`);
}
stub(net.Socket.prototype, "connect", "net.Socket.connect");
syncBuiltinESMExports(); // `import { connect } from "node:net"` in any later module now sees the stub too

/** Replaces the getter `obj[key]` (globalThis.localStorage, ...) with one that records and throws; returns the restore. */
function stubGetter(obj: object, key: string, name: string): () => void {
  const had = Object.getOwnPropertyDescriptor(obj, key);
  Object.defineProperty(obj, key, { get: refuse(name), configurable: true });
  return () => (had === undefined ? Reflect.deleteProperty(obj, key) : Object.defineProperty(obj, key, had));
}

/**
 * `Date` itself, so that `new Date()` and `Date()` (the current time, the same clock as Date.now) throw, while a Date
 * of a given time (`new Date(0)`) and `Date.parse` / `Date.UTC` still work: a pure module may format a time it is given.
 */
function stubDate(): () => void {
  const real = Date;
  const guarded = new Proxy(real, {
    construct: (target, args: unknown[], newTarget) => (args.length === 0 ? refuse("new Date()")() : Reflect.construct(target, args, newTarget)),
    apply: () => refuse("Date()")(),
  });
  const had = Object.getOwnPropertyDescriptor(globalThis, "Date");
  Object.defineProperty(globalThis, "Date", { value: guarded, writable: true, configurable: true });
  return () => (had === undefined ? Reflect.deleteProperty(globalThis, "Date") : Object.defineProperty(globalThis, "Date", had));
}

/**
 * The clock, randomness, timers and browser stores TS-04 bans in pure modules: stubbed only around the imports and the
 * smoke. `process.nextTick` stays: the module loader needs it. `navigator.sendBeacon` does not exist in Node, so
 * `navigator.sendBeacon?.()` would be skipped silently: the stub makes it exist, and throw.
 */
function banTheEnvironment(): () => void {
  const undo = [
    stub(Date, "now", "Date.now"), stubDate(), stub(Math, "random", "Math.random"), stub(globalThis, "setTimeout", "setTimeout"),
    stub(globalThis, "setInterval", "setInterval"), stub(globalThis, "setImmediate", "setImmediate"),
    stub(globalThis, "queueMicrotask", "queueMicrotask"), stub(performance, "now", "performance.now"),
    stub(crypto, "randomUUID", "crypto.randomUUID"), stubGetter(globalThis, "localStorage", "localStorage"),
    stubGetter(globalThis, "sessionStorage", "sessionStorage"), stub(navigator, "sendBeacon", "navigator.sendBeacon"),
  ];
  return () => undo.reverse().forEach((u) => u());
}

const AGENT = "../../../../frontend/src/app/scout/agent/";
type Mod = Record<string, unknown>;
const fn = (m: Mod, name: string): ((...args: never[]) => unknown) => {
  const f = m[name];
  assert.equal(typeof f, "function", `${name} is exported`);
  return f as (...args: never[]) => unknown; // checked just above; the arguments below are each function's own types
};

test("the stubs are live: every network and subprocess door throws and is recorded (negative control)", async () => {
  const before = calls.length;
  assert.throws(() => fetch("about:blank"));
  assert.throws(() => net.connect(9));
  assert.throws(() => http.get("about:blank"));
  assert.throws(() => childProcess.spawnSync("true"));
  const esm = await import("node:net");
  assert.throws(() => esm.connect(9), "the ESM named export is the stub as well");
  assert.deepEqual(calls.slice(before), ["fetch", "net.connect", "http.get", "child_process.spawnSync", "net.connect"]);
  const undo = banTheEnvironment();
  const banned = calls.length;
  try {
    assert.throws(() => Date.now());
    assert.throws(() => Math.random());
    assert.throws(() => new Date());
    assert.throws(() => Date());
    assert.throws(() => setImmediate(() => undefined));
    assert.throws(() => crypto.randomUUID());
    assert.throws(() => localStorage);
    assert.throws(() => sessionStorage);
    assert.throws(() => navigator.sendBeacon("/x"));
    assert.deepEqual(calls.slice(banned), [
      "Date.now", "Math.random", "new Date()", "Date()", "setImmediate", "crypto.randomUUID", "localStorage", "sessionStorage", "navigator.sendBeacon",
    ]);
    // a time the module is given still works, and so does the one randomness TS-04 allows
    assert.equal(new Date(0).getTime(), 0);
    assert.equal(Date.UTC(1970, 0, 1), 0);
    assert.equal(crypto.getRandomValues(new Uint8Array(4)).length, 4);
  } finally {
    undo();
  }
  assert.equal(typeof new Date().getTime(), "number", "the real Date is back after the ban");
  assert.equal(typeof setImmediate, "function", "the real setImmediate is back after the ban");
  calls.length = before; // the controls are not a finding
});

test("every pure module imports and runs with no network, no subprocess, no clock, no randomness and no timer", async () => {
  const before = calls.length;
  const undo = banTheEnvironment();
  try {
    // dockShared.ts (FE0b-T4..T9) is not built yet: it joins the list the moment the file exists, so no edit is needed then
    const names = ["flags", "copy", "answer/normalize", "answer/inline", "chatWire", "turnStream", "machine", "answer/marks", "labels"];
    const hasShared = existsSync(new URL(`${AGENT}dockShared.ts`, import.meta.url));
    if (hasShared) names.push("dockShared");
    const [flags, copy, normalize, inline, wire, stream, machine, marks, labels, shared] = (await Promise.all(
      names.map((name) => import(`${AGENT}${name}.ts`)),
    )) as Mod[];
    assert.ok(flags && copy && normalize && inline && wire && stream && machine && marks && labels);
    // `as never` below: the modules are loaded dynamically as Record<string, unknown>, so the checker cannot know each
    // function's parameter types; every value passed is of the type the function declares
    assert.equal(typeof flags.AGENT_OPEN, "boolean");
    fn(copy, "sentenceFor")("chat_off" as never, "" as never);
    fn(copy, "leftTodayText")(3 as never);
    fn(normalize, "normalizeText")({ a: "x" } as never);
    fn(inline, "parseBody")("**a** `b`\n- c" as never);
    const frame = fn(wire, "parseFrame")('{"kind":"status","seq":1,"phase":"working"}' as never);
    assert.ok(frame);
    fn(wire, "parseEnd")('{"status":"done"}' as never);
    fn(wire, "parseAccepted")({ turn: "a".repeat(32), mode: "front" } as never);
    fn(wire, "assembleBody")({ message: "hi", history: [], bound: null, screen: {}, actions: [], lang: "en", turnId: fn(wire, "newTurnId")() } as never);
    fn(wire, "buildHistory")([] as never, null as never);
    fn(wire, "classifyFailure")({ status: 500, code: "x", message: "" } as never, false as never);
    fn(wire, "langOf")("sv-SE" as never);
    const timers: (() => void)[] = [];
    const handle = fn(stream, "runTurnStream")({
      url: () => "/e", open: () => ({ readyState: 0, onopen: null, onmessage: null, onerror: null, addEventListener: () => undefined, close: () => undefined }),
      setTimer: (f: () => void) => timers.push(f), clearTimer: () => undefined, random: () => 0.5,
    } as never, { onFrame: () => undefined, onEnd: () => undefined } as never) as { close(): void };
    handle.close();
    fn(stream, "turnEventsUrl")("/x" as never, "a".repeat(32) as never, 0 as never);
    const s = fn(machine, "reduce")(machine.INITIAL_STATE as never, { type: "open" } as never);
    fn(machine, "reduce")(s as never, { type: "draft", text: "x" } as never);
    fn(machine, "displayState")(s as never);
    fn(machine, "escapeAction")(s as never, { modalOpen: false, navOpen: false, defaultPrevented: false } as never);
    fn(marks, "hostMatches")("https://a.example.invalid/x" as never, "a.example.invalid" as never);
    fn(marks, "footerLine")([] as never);
    fn(labels, "explain")("network" as never, "" as never);
    if (hasShared) assert.equal(typeof shared?.DOCK_ID, "string");
  } finally {
    undo();
  }
  assert.deepEqual(calls.slice(before), [], `a pure module reached: ${calls.slice(before).join(", ")}`);
});
