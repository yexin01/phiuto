/* Phiuto UI — boot, router, api(), the shared helpers. No framework, no build step, no dependency.
 *
 * One rule matters more than the rest: almost every string on screen came from a public web page,
 * from a model, or from another client, so NOTHING is ever written with innerHTML. `h()` builds DOM
 * with text nodes and forwards only a known set of attributes; `link()` refuses anything but
 * http(s); `upload://` evidence renders as "your document: <name>", never as a link.
 *
 * One code base, two modes. GET /api/session says which: "local" (no sign-in, the key from the
 * server's environment) or "hosted" (sign-in required, the client's own key kept in this browser
 * and sent in the X-OpenAI-Key header on the three routes that take it). Every state-changing
 * request carries X-Phiuto-Request: 1 — the server's CSRF guard. A 401 anywhere goes to #/signin.
 *
 * Files: app.js (this) · auth.js (sign-in, invite sign-up, reset, account) · playbook.js (the
 * playbook, read-only and as an editor) · start.js (the start screen: key, documents, options) ·
 * run.js (the run view, the review pause, the dossier). They share this file's global scope and
 * are loaded with `defer` in that order; boot() runs on DOMContentLoaded, after all of them. */
"use strict";

const state = {
  session: null,            // GET /api/session
  runId: null, run: null, log: [], tab: "leads", es: null, refreshTimer: null, reopenTimer: null,
  pause: null,              // the review pause's DOM, kept across re-renders so edits survive a refresh
  reviewStale: null,        // {key, message}: a 409 review_stale sentence for ONE pause, run+stage keyed
  erase: null,              // the erase card's DOM, kept the same way: {runId, el}
  keep: null,               // the keep-scouting card's DOM, kept the same way: {runId, el}
  returnTo: "",             // where to go after signing in
  prefill: null,            // "Run again": what the start screen starts from
  keyReport: null,          // the last KeyReport for the key in this browser (never the key itself)
  envKeyReport: null,       // the server-side key's report, in local mode
  docs: [], uploads: [], docSelected: new Set(),
};
const $main = document.getElementById("main");
const $meta = document.getElementById("meta");
const $foot = document.getElementById("foot");
const $status = document.getElementById("status");
const $drawer = document.getElementById("drawer");
const $brandsub = document.getElementById("brandsub");
const $runstatus = document.getElementById("runstatus");     // the run's status, for screen readers; outside <main> so a re-render never re-announces it

const RUN_ID = /^[a-f0-9]{12}$/;
const TERMINAL = ["done", "failed", "cancelled", "interrupted"];

/* ── tiny DOM helpers ─────────────────────────────────────────────────────── */
// Only these attributes are ever set, and only from names written in this code — never from data.
const ATTRS = new Set(["class", "id", "type", "href", "target", "rel", "role", "hidden", "disabled", "checked", "selected",
  "value", "placeholder", "autocomplete", "name", "for", "tabindex", "title", "rows", "min", "max", "step", "required",
  "readonly", "download", "multiple", "accept", "colspan", "lang", "spellcheck", "inputmode", "maxlength", "minlength", "open"]);
const PROPS = new Set(["value", "checked", "disabled", "hidden", "selected", "readonly", "required", "multiple", "open"]);

/* The only hrefs ever set: http(s)://…, #…, or a path on this server. A browser reads "\" as "/" in
 * an http(s) URL and drops tabs and newlines inside one, so "/\evil.example" and "/<tab>/evil.example"
 * would both leave the site: a backslash or a control character anywhere refuses the href. */
function safeHref(v) {
  const s = String(v == null ? "" : v);
  if (/[\\\u0000-\u001f\u007f]/.test(s)) return null;
  return /^(https?:\/\/|#|\/(?![\/\\]))/i.test(s) ? s : null;
}

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "on") for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
    else if (k === "style") Object.assign(el.style, v);
    else if (k === "href") { const ok = safeHref(v); if (ok != null) el.setAttribute("href", ok); }
    else if (k.startsWith("aria-")) el.setAttribute(k, String(v));
    else if (!ATTRS.has(k)) continue;
    else if (PROPS.has(k)) el[k === "readonly" ? "readOnly" : k] = v === true ? true : v;
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
function mount(el, ...kids) {
  el.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false)
    .map((k) => (k instanceof Node ? k : document.createTextNode(String(k)))));
}
/* An outside link: http(s) only, a new tab, no opener, no referrer. Anything else is plain text. */
function link(url, text) {
  if (!/^https?:\/\//i.test(url || "") || safeHref(url) == null) return h("span", {}, text || url || "");
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text || url);
}
const chip = (text, kind) => h("span", { class: "chip " + (kind || "") }, text);
const statusChip = (s) => chip(s || "unknown", s === "stated" ? "ok" : s === "unknown" ? "warn" : "");
const pct = (x) => Math.round((x || 0) * 100) + "%";
const host = (url) => { try { return new URL(url).host.replace(/^www\./, ""); } catch { return url || ""; } };
const list = (items, cls) => h("ul", { class: cls || "clean" }, (items || []).map((t) => h("li", {}, t)));
const eur = (x) => "€" + (Number(x) || 0).toFixed(2);
const when = (iso) => (iso || "").slice(0, 16).replace("T", " ");
/* The day a source was read, "12 Dec 2026" (UTC): what a claim rests on has an age. */
const readOn = (iso) => { const d = new Date(iso); return isNaN(d) ? when(iso) : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); };
const mb = (bytes) => ((bytes || 0) / 1048576).toFixed((bytes || 0) >= 10485760 ? 0 : 1) + " MB";
const size = (bytes) => { const n = bytes || 0; return n < 1024 ? plural(n, "byte", "bytes") : n < 1048576 ? Math.round(n / 1024) + " KB" : mb(n); };
const plural = (n, one, many) => n + " " + (n === 1 ? one : many);

/* An uploaded document enters the engine as a pseudo-page at upload://<doc_id>/<name>. It is shown
 * as the seller's own document, never as a link. */
function uploadName(url) {
  const m = /^upload:\/\/[a-f0-9]{12}\/(.*)$/i.exec(url || "");
  if (!m) return null;
  try { return decodeURIComponent(m[1]); } catch { return m[1]; }
}
function source(url) {
  const name = uploadName(url);
  return name != null ? h("span", {}, "your document: " + name) : link(url, host(url));
}
/* A claim the seller rewrote at the review pause carries one "seller_edit" evidence with no page: it
 * is the seller's own statement, shown as such, and never as something read on a page.
 * The quote carries the checker's mark for its verdict: a blue pencil underline where it was found
 * verbatim, a red strike where it was not, a dotted graphite line where only a machine transcript of
 * a PDF carries it. The verdict word repeats it in the same colour, so colour is never the only sign. */
function evidence(evs) {
  return (evs || []).filter((e) => e.url || e.source_kind === "seller_edit").map((e) => {
    if (!e.url) return h("div", { class: "src evline" }, h("span", { class: "verdict infer" }, "your correction at the review, not read from a page"));
    const doc = uploadName(e.url) != null;
    const transcript = e.grounded && e.source_kind === "seller_document_transcript";
    const verdict = e.source_kind === "broker" ? "reported by a people-data provider, not read from a page" : !e.grounded ? "not verified"
      : transcript ? "verbatim in a machine transcript of your PDF, not checked against the PDF itself"
        : doc ? "verbatim in your document" : "verified on the page";
    const mark = !e.grounded ? "cut" : transcript ? "infer" : "check";
    return h("div", { class: "evidence" },
      e.quote ? h("blockquote", { class: "q" }, h("span", { class: "mk-" + mark }, "“" + e.quote + "”")) : null,
      h("div", { class: "src evline" }, source(e.url), h("span", { class: "verdict " + mark }, verdict),
        e.fetched_at && !doc ? h("span", {}, (e.source_kind === "broker" ? "reported " : "read ") + readOn(e.fetched_at)) : null));
  });
}

/* ── the key, kept in this browser and nowhere else ────────────────────────── */
// sessionStorage by default; localStorage only when "Remember on this device" is ticked. The key is
// read here and put in one request header by api(); it is never logged, never put in a URL or body.
// It is stored WITH the id of the workspace it was entered for, and used for that workspace only: an
// entry that belongs to another workspace is removed the moment another account is signed in here,
// never sent — one client's runs must not bill another client's OpenAI account. Signing out removes
// the copy kept for the tab; a key remembered on this device stays, for its own workspace.
const KEY_NAME = "phiuto.openai_key", KEY_REPORT = "phiuto.key_report";
const KEY_STORES = ["sessionStorage", "localStorage"];
/* The workspace a key may be used for: the signed-in one, or none. */
function keyScope() {
  const s = state.session;
  return s && s.authenticated && s.workspace && s.workspace.id ? String(s.workspace.id) : "";
}
function keyStore(name) { try { return window[name]; } catch { return null; } }
/* {ws, key} from one store; an entry an earlier build wrote without a workspace reads as {ws: ""}. */
function keyRead(name) {
  const store = keyStore(name);
  let raw = null;
  try { raw = store && store.getItem(KEY_NAME); } catch { return null; }
  if (!raw) return null;
  try { const v = JSON.parse(raw); if (v && typeof v.ws === "string" && typeof v.key === "string") return v; } catch { /* not ours */ }
  return { ws: "", key: "" };
}
function keyRemove(name) {
  const store = keyStore(name);
  try { if (store) { store.removeItem(KEY_NAME); store.removeItem(KEY_REPORT); } } catch { /* storage unavailable */ }
}
/* The signed-in workspace's key and where it is kept, or null. Nobody signed in: nothing is used and
 * nothing is removed. Signed in: an entry for any other workspace is removed, not used. */
function keyEntry() {
  const ws = keyScope();
  if (!ws) return null;
  let found = null;
  for (const name of KEY_STORES) {
    const v = keyRead(name);
    if (!v) continue;
    if (v.ws !== ws || !v.key) { keyRemove(name); continue; }
    if (!found) found = { store: name, key: v.key };
  }
  return found;
}
/* Whether this browser holds a key for ANY workspace, and how — for the sign-in page, where nobody
 * is signed in yet. */
function keyHeld() {
  for (const name of KEY_STORES) { const v = keyRead(name); if (v && v.key) return name; }
  return "";
}
function keyGet() { const e = keyEntry(); return e ? e.key : ""; }
function keyRemembered() { const e = keyEntry(); return !!e && e.store === "localStorage"; }
function keyForget() {
  for (const name of KEY_STORES) keyRemove(name);
  state.keyReport = null;
}
function keySet(value, remember) {
  keyForget();
  const ws = keyScope();
  if (!ws) return;
  const store = keyStore(remember ? "localStorage" : "sessionStorage");
  try { if (store) store.setItem(KEY_NAME, JSON.stringify({ ws, key: value })); } catch { /* storage unavailable */ }
}
function keyReportSave(report) {           // the report holds no key: ok, code, message, models, limits
  state.keyReport = report;
  const e = keyEntry(), store = e && keyStore(e.store);
  try { if (store) store.setItem(KEY_REPORT, JSON.stringify({ ws: keyScope(), report })); } catch { /* storage unavailable */ }
}
/* Brings state.keyReport in line with who is signed in: the report of this workspace's key, or none. */
function keySync() {
  const e = keyEntry(), store = e && keyStore(e.store);
  state.keyReport = null;
  if (!store) return;
  try {
    const v = JSON.parse(store.getItem(KEY_REPORT) || "null");
    if (v && v.ws === keyScope() && v.report && typeof v.report === "object") state.keyReport = v.report;
  } catch { /* no report, or not ours */ }
}

/* ── api() ─────────────────────────────────────────────────────────────────── */
class ApiError extends Error {
  constructor(message, status, code, errors, retryAfter) {
    super(message); this.status = status; this.code = code || ""; this.errors = errors || []; this.retryAfter = retryAfter || 0;
  }
}
function plainSeconds(n) {
  if (n < 90) return plural(n, "second", "seconds");
  if (n < 5400) return "about " + plural(Math.round(n / 60), "minute", "minutes");
  return "about " + plural(Math.round(n / 3600), "hour", "hours");
}
/* opts: method, body (an object → JSON; a File/Blob with raw:true → the body as it is), key:true adds
 * the X-OpenAI-Key header from this browser, noRedirect:true keeps a 401 on the page (sign-in). */
async function api(path, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  const headers = {};
  const changes = method !== "GET" && method !== "HEAD";
  if (changes) headers["X-Phiuto-Request"] = "1";
  // JSON on every state-changing request (the CSRF contract); a raw upload is the one exception
  if (changes || opts.body != null) headers["Content-Type"] = opts.raw ? "application/octet-stream" : "application/json";
  if (opts.key) { const k = keyGet(); if (k) headers["X-OpenAI-Key"] = k; }
  const body = opts.body == null ? undefined : opts.raw ? opts.body : JSON.stringify(opts.body);
  let res;
  try { res = await fetch(path, { method, headers, body, credentials: "same-origin", cache: "no-store" }); }
  catch { throw new ApiError("Phiuto is not answering. Check the connection and try again.", 0, "network"); }
  if (res.ok) return res.status === 204 ? null : res.json();
  let payload = null;
  try { payload = await res.json(); } catch { /* not JSON */ }
  // the server's own sentence, verbatim; a proxy's page without one gets ours
  let message = (payload && typeof payload.detail === "string" && payload.detail) || "The request was refused (HTTP " + res.status + ").";
  let retry = 0;
  if (res.status === 429) {
    retry = Math.ceil(Number(res.headers.get("Retry-After")) || 0);
    if (retry > 0) {
      message = /^Too many requests\./.test(message) ? "Too many requests. Try again in " + plainSeconds(retry) + "."
        : message + " The server asks you to wait " + plainSeconds(retry) + " before trying again.";
    }
  }
  if (res.status === 401 && !opts.noRedirect) signInRequired();
  throw new ApiError(message, res.status, payload && payload.code, payload && payload.errors, retry);
}
function signInRequired() {
  if (state.session) { state.session.authenticated = false; state.session.user = null; state.session.workspace = null; }
  const here = location.hash || "#/";
  if (!/^#\/(signin|join|reset)/.test(here) && here !== "#/" && here !== "#") state.returnTo = here;
  go("#/signin");
}
/* A short line at the foot of the window, for what just happened. Read out by screen readers. */
let statusTimer = null;
function say(text) {
  mount($status, text ? h("span", {}, text) : null);
  clearTimeout(statusTimer);
  if (text) statusTimer = setTimeout(() => mount($status), 7000);
}
/* "field: message" lines from a 422, with the body. prefix dropped. */
function fieldErrors(err) {
  if (!err || !err.errors || !err.errors.length) return null;
  return list(err.errors.map((e) => (e.field || "").replace(/^body\./, "") + ": " + e.message), "clean errors");
}

/* ── chrome: header, footer ───────────────────────────────────────────────── */
const hosted = () => !!state.session && state.session.mode === "hosted";
/* Whether this browser supplies the key. Hosted: always — also on offline fixtures, where the server
 * says key_source "env" because it needs none, so the panel still behaves as it does live. */
const keyFromBrowser = () => hosted() || (!!state.session && state.session.key_source === "client");

function renderChrome() {
  const s = state.session, r = state.run && state.run.result;
  $brandsub.textContent = hosted() ? "Lead engine" : "Lead engine, local";
  const signedIn = !!s.authenticated;
  mount($meta,
    chip(s.offline ? "offline fixtures" : hosted() ? "live, your OpenAI key" : s.ready ? "live, OpenAI" : "no API key",
      s.offline ? "warn" : s.ready ? "ok" : "accent"),
    chip(hosted() ? "hosted" : "local"),
    r ? chip("≈ " + eur(r.total_cost_eur) + " est.") : null,
    r ? chip(Math.round(r.elapsed_seconds || 0) + " s") : null,
    r ? chip((r.fetches || 0) + " fetches, " + (r.cache_hits || 0) + " cached") : null,
    r && r.renders ? chip(r.renders + " rendered in Chromium") : null,
    r && r.blocked ? chip(r.blocked + " sites refused bots" + (r.stealth_used ? ", stealth on" : ", not circumvented"), r.stealth_used ? "ink" : "warn") : null,
    signedIn && hosted() && s.workspace ? h("span", { class: "ws", title: s.user ? "Signed in as " + s.user.email : null }, s.workspace.name) : null,
    signedIn ? h("a", { href: "#/playbook" }, "Playbook") : null,
    signedIn ? h("a", { href: "#/account" }, hosted() ? "Account" : "Defaults") : null,
    hosted() && signedIn ? h("button", { class: "btn ghost small", type: "button", on: { click: signOut } }, "Sign out") : null);
  const where = hosted()
    ? "Runs on this Phiuto server; each workspace has its own database and files. "
    : "Runs on this machine. ";
  const calls = s.offline
    ? "This server runs on offline fixtures: every company and person is invented, and no call leaves it. "
    : hosted()
      ? "Model calls go to OpenAI on your key; the search reads public web pages. "
      : "The only outside calls are to OpenAI, on the key in backend/.env, and to the public web pages the search reads. ";
  mount($foot, where, calls, "Phiuto sends nothing to a lead — every opener is a draft for you to rewrite.");
}
async function signOut() {
  try { await api("/api/auth/logout", { method: "POST", body: {}, noRedirect: true }); } catch { /* the cookie is gone either way */ }
  // the copy kept for this tab goes with the session; one remembered on this device stays, for this workspace only
  const e = keyEntry();
  if (e && e.store === "sessionStorage") keyRemove("sessionStorage");
  Object.assign(state.session, { authenticated: false, user: null, workspace: null });
  state.keyReport = null;
  state.returnTo = "";
  go("#/signin");
  say(e && e.store === "sessionStorage" ? "Signed out. The OpenAI key kept for this tab was removed from this browser." : "Signed out.");
}

/* ── router ───────────────────────────────────────────────────────────────── */
function parseRoute() {
  const hash = location.hash.replace(/^#/, "");
  if (!hash || hash === "/") return { name: "start" };
  let m;
  if (hash === "/signin") return { name: "signin" };
  if (hash === "/account") return { name: "account" };
  if (hash === "/playbook") return { name: "playbook" };
  if ((m = /^\/join\/([A-Za-z0-9_-]{1,600})$/.exec(hash))) return { name: "join", token: m[1] };
  if ((m = /^\/reset\/([A-Za-z0-9_-]{1,600})$/.exec(hash))) return { name: "reset", token: m[1] };
  if ((m = /^\/run\/([a-f0-9]{12})$/.exec(hash))) return { name: "run", id: m[1] };
  if (RUN_ID.test(hash)) return { name: "run", id: hash };          // the first UI's bare #<id>
  return { name: "missing" };
}
function go(hash) {
  if (location.hash === hash) route(); else location.hash = hash;
}
async function route() {
  closeStream();
  closeDrawer();
  // reviewStale goes with the pause: it belongs to one run at one stage, and a sentence nobody read
  // must not be waiting when the seller opens some later review
  state.runId = null; state.run = null; state.pause = null; state.erase = null; state.reviewStale = null;
  mount($runstatus);
  keySync();               // who is signed in decides which key, if any, this browser may use
  const r = parseRoute(), s = state.session;
  const open = r.name === "signin" || r.name === "join" || r.name === "reset";
  if (hosted() && !s.authenticated && !open) { signInRequired(); return; }
  if (!hosted() && open) { go("#/"); return; }            // local mode has no accounts
  if (r.name === "signin" && s.authenticated) { go("#/"); return; }
  renderChrome();
  window.scrollTo(0, 0);
  try {
    if (r.name === "start") await renderStart();
    else if (r.name === "signin") renderSignIn();
    else if (r.name === "join") renderJoin(r.token);
    else if (r.name === "reset") renderReset(r.token);
    else if (r.name === "account") await renderAccount();
    else if (r.name === "playbook") await renderPlaybookPage();
    else if (r.name === "run") openRun(r.id);
    else mount($main, h("p", { class: "notice" }, "There is no such page."), h("a", { href: "#/", class: "back" }, "Start"));
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return;
    mount($main, h("p", { class: "notice", role: "alert" }, e.message), h("a", { href: "#/", class: "back" }, "Start"));
  }
}
function closeStream() { if (state.es) { state.es.close(); state.es = null; } clearTimeout(state.refreshTimer); clearTimeout(state.reopenTimer); }
function closeDrawer() {
  if (typeof state.drawerClose === "function") state.drawerClose();
  else { $drawer.hidden = true; mount($drawer); }
}

async function boot() {
  // the skip link must not go through the hash router (#main is not a route): it moves focus instead
  const skip = document.querySelector(".skip");
  if (skip) skip.addEventListener("click", (e) => { e.preventDefault(); $main.focus(); });
  try { state.session = await api("/api/session", { noRedirect: true }); }
  catch (e) { mount($main, h("p", { class: "notice", role: "alert" }, "The API is not answering: " + e.message)); return; }
  window.addEventListener("hashchange", route);
  route();
}
document.addEventListener("DOMContentLoaded", boot);
