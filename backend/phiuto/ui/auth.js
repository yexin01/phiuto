/* Phiuto UI — sign-in, invite sign-up with terms acceptance, password reset, the account page.
 * Same rule as app.js: nothing is ever written with innerHTML; h() builds DOM with text nodes.
 *
 * The two disclosure blocks below are copied VERBATIM from docs/legal/byok-disclosure.md — same
 * sentences, same order, nothing added. The only substitution is {terms_version} in block 2, filled
 * from GET /api/session. Changing a word there means bumping TERMS_VERSION (docs/legal/README.md). */
"use strict";

/* Block 1 — shown in the key panel, before the client enters a key. */
const KEY_DISCLOSURE = {
  heading: "Your OpenAI API key",
  body: "Phiuto runs on your own OpenAI key. It is used for three things only: the model calls in your runs, reading PDFs you upload, and checking that the key works.",
  points: [
    "The key is kept in this browser: until you close this tab, or on this device if you tick \"Remember on this device\". \"Forget key\" removes it.",
    "It is sent to Phiuto over an encrypted connection with each run, key check or PDF transcription, and held in server memory only while that run or request lasts.",
    "Phiuto never writes it to disk, a database, a backup or a log.",
    "You can revoke it at any time in your OpenAI dashboard, under API keys.",
    "We recommend a dedicated OpenAI project key with an expiry date and a hard project spend limit.",
    "OpenAI bills model and web-search usage to you, not to Phiuto. Costs shown here are estimates; your OpenAI dashboard is the record.",
    "Checking the key costs a fraction of a cent, on your key.",
  ],
};
/* Block 2 — shown at sign-up, beside the acceptance tick-box. */
const TERMS_ACCEPTANCE = "By creating an account you accept, on behalf of your organisation, Phiuto's processor terms (version {terms_version}) for the documents and lists you upload, and you confirm that you have read how your OpenAI API key is handled. You confirm that you may lawfully upload that material, and that using your OpenAI key with a hosted service is allowed under your agreement with OpenAI. We have not verified that for you: OpenAI's documentation tells customers not to share an API key with others, and we have had no legal review of whether OpenAI's terms allow this use. Check your agreement with OpenAI before you accept. We record the version you accepted and when. People found in public sources are handled as described in our privacy notice. These terms are a draft that has not yet had professional legal review.";

function keyDisclosure() {
  return h("div", { class: "disclosure" },
    h("h3", {}, KEY_DISCLOSURE.heading),
    h("p", {}, KEY_DISCLOSURE.body),
    list(KEY_DISCLOSURE.points));
}
/* Block 2 as text nodes. "processor terms" and "privacy notice" become links only when the session
 * names where the operator publishes them (processor_terms_url / privacy_notice_url, http(s) only);
 * the words stay the same either way. */
function termsText() {
  const s = state.session || {};
  const version = s.terms_version || "";
  const links = [["processor terms", s.processor_terms_url], ["privacy notice", s.privacy_notice_url]];
  const linked = (text) => {
    for (const [words, url] of links) {
      const at = text.indexOf(words);
      if (at >= 0 && /^https?:\/\//i.test(url || "")) return [...linked(text.slice(0, at)), link(url, words), ...linked(text.slice(at + words.length))];
    }
    return [text];
  };
  const parts = TERMS_ACCEPTANCE.split("{terms_version}");
  return h("p", { class: "terms", id: "terms-text" }, parts.flatMap((part, i) => (i ? [version, ...linked(part)] : linked(part))));
}

/* A password manager needs the account's name beside a password field. Hidden, not focusable, not
 * read out; empty where the page does not know the address (a reset link does not reveal it). */
function hiddenUsername(value) {
  return h("input", { type: "text", class: "sr", autocomplete: "username", value: value || "", readonly: true, tabindex: "-1", "aria-hidden": "true" });
}

/* What the sign-in and sign-up pages say about a key this browser still holds, before anyone is
 * signed in: which workspace it belongs to cannot be shown, only that it is there and whose it is not. */
function heldKeyNotice() {
  const held = keyHeld();
  if (!held) return null;
  const box = h("div", { class: "notice" });
  const forget = h("button", { class: "btn ghost small", type: "button", on: { click: () => { keyForget(); mount(box, "The key was removed from this browser."); } } }, "Forget key");
  mount(box, "This browser holds an OpenAI key ",
    held === "localStorage" ? "remembered on this device " : "kept for this tab ",
    "for the workspace that entered it. Only that workspace can use it here; if an account of another workspace signs in, it is removed. ",
    forget);
  return box;
}

// auth.validate_password: 10 to 256 characters, not the e-mail address; length is the only strength rule
const PASSWORD_RULES = "At least 10 characters, at most 256. Length is the only rule — a short phrase works well. It cannot be your e-mail address.";

/* ── small form helpers ───────────────────────────────────────────────────── */
function field(label, input, hint) {
  return h("label", { class: "f" }, label, hint ? [" ", h("small", {}, hint)] : null, input);
}
function errorBox() { return h("div", { class: "notice", hidden: true, role: "alert" }); }
function showError(box, e) {
  mount(box, e.message, fieldErrors(e));
  box.hidden = false;
}
/* Runs fn with the button disabled; an error lands in the box as the server's sentence. A session
 * that ended mid-form already went to #/signin through api(), so that one is not shown here. */
async function submit(button, box, fn) {
  box.hidden = true; button.disabled = true;
  try { await fn(); }
  catch (e) { if (!(e instanceof ApiError && e.status === 401 && e.code === "sign_in")) showError(box, e); }
  finally { button.disabled = false; }
}
function afterSignIn(payload) {
  state.session = payload;
  const to = state.returnTo && !/^#\/(signin|join|reset)/.test(state.returnTo) ? state.returnTo : "#/";
  state.returnTo = "";
  go(to);
}

/* ── #/signin ─────────────────────────────────────────────────────────────── */
function renderSignIn() {
  const email = h("input", { type: "email", id: "email", autocomplete: "username", required: true, maxlength: 254 });
  const pw = h("input", { type: "password", id: "password", autocomplete: "current-password", required: true });
  const btn = h("button", { class: "btn accent", type: "submit" }, "Sign in");
  const err = errorBox();
  const form = h("form", { class: "authbox", on: { submit: (ev) => { ev.preventDefault(); submit(btn, err, async () => {
    const payload = await api("/api/auth/login", { method: "POST", body: { email: email.value.trim(), password: pw.value }, noRedirect: true });
    afterSignIn(payload);
  }); } } },
    h("h1", {}, "Sign in"),
    state.returnTo ? h("p", { class: "src" }, "Sign in to continue where you were.") : null,
    heldKeyNotice(),
    field("E-mail", email), field("Password", pw),
    err, h("p", {}, btn),
    h("p", { class: "src" }, "Accounts are created by invitation. If you were given an invitation link, open it; it takes you to sign-up.",
      state.session.signup === "open" ? [" Or ", h("a", { href: "#/join/open" }, "create an account"), "."] : null),
    h("p", { class: "src" }, "Forgot your password? Ask the operator of this server for a reset link. Phiuto sends no e-mail, so the link is handed to you directly."));
  mount($main, form);
  email.focus();
}

/* ── #/join/<invite> ──────────────────────────────────────────────────────── */
function renderJoin(token) {
  const invite = token === "open" ? "" : token;
  const s = state.session;
  if (!invite && s.signup !== "open") {
    // the server refuses sign-up without an invitation (403 invite_required): no form that cannot work
    mount($main, h("div", { class: "authbox" }, h("h1", {}, "Create your account"),
      h("p", { class: "notice" }, "Accounts are created by invitation. Ask us for an invitation link."),
      h("p", { class: "src" }, "If you were given one, open it; it takes you to sign-up. Already have an account? ", h("a", { href: "#/signin" }, "Sign in"), ".")));
    return;
  }
  const email = h("input", { type: "email", id: "email", autocomplete: "username", required: true, maxlength: 254 });
  const pw = h("input", { type: "password", id: "password", autocomplete: "new-password", required: true, minlength: 10, maxlength: 256 });
  const ws = h("input", { type: "text", id: "workspace", autocomplete: "organization", maxlength: 120 });
  const accept = h("input", { type: "checkbox", id: "accept", required: true, "aria-describedby": "terms-text" });
  const btn = h("button", { class: "btn accent", type: "submit" }, "Create the account");
  const err = errorBox();
  const form = h("form", { class: "authbox", on: { submit: (ev) => { ev.preventDefault(); submit(btn, err, async () => {
    if (!accept.checked) { showError(err, new Error("Tick \"I accept\" to create the account.")); return; }
    const payload = await api("/api/auth/signup", { method: "POST", noRedirect: true, body: {
      email: email.value.trim(), password: pw.value, invite: invite || null, workspace_name: ws.value.trim(), accept_terms: true } });
    afterSignIn(payload);
    if (payload.workspace) say("Account created. Your workspace is called " + payload.workspace.name + ".");
  }); } } },
    h("h1", {}, "Create your account"),
    s.authenticated && s.user ? h("p", { class: "notice" }, "You are signed in as " + s.user.email + ". Creating an account here signs you in to the new one instead.") : null,
    h("p", { class: "src" }, invite ? "You are here through an invitation link. It works once." : "Sign-up without an invitation is open on this server."),
    heldKeyNotice(),
    field("E-mail", email, "your sign-in name; nothing is ever sent to it"),
    field("Password", pw, PASSWORD_RULES),
    field("Workspace name", ws, "optional — the name of your company or team. Used only when the invitation creates a workspace and did not come with a name of its own"),
    h("div", { class: "card terms-card" },
      termsText(),
      h("details", {}, h("summary", {}, "How your OpenAI API key is handled"), keyDisclosure()),
      h("label", { class: "check" }, accept, h("span", {}, h("b", {}, "I accept")))),
    err, h("p", {}, btn),
    h("p", { class: "src" }, "Already have an account? ", h("a", { href: "#/signin" }, "Sign in"), "."));
  mount($main, form);
  email.focus();
}

/* ── #/reset/<token> ──────────────────────────────────────────────────────── */
function renderReset(token) {
  const pw = h("input", { type: "password", id: "password", autocomplete: "new-password", required: true, minlength: 10, maxlength: 256 });
  const again = h("input", { type: "password", id: "password2", autocomplete: "new-password", required: true });
  const btn = h("button", { class: "btn accent", type: "submit" }, "Set the password");
  const err = errorBox();
  const form = h("form", { class: "authbox", on: { submit: (ev) => { ev.preventDefault(); submit(btn, err, async () => {
    if (pw.value !== again.value) { showError(err, new Error("The two passwords differ.")); return; }
    await api("/api/auth/reset", { method: "POST", body: { token, password: pw.value }, noRedirect: true });
    Object.assign(state.session, { authenticated: false, user: null, workspace: null });      // the reset signs out everywhere
    renderChrome();
    mount($main, h("div", { class: "authbox" }, h("h1", {}, "Password set"),
      h("p", {}, "Every session of this account was signed out. ", h("a", { href: "#/signin" }, "Sign in"), " with the new password.")));
  }); } } },
    h("h1", {}, "Set a new password"),
    h("p", { class: "src" }, "This link was issued by the operator of this server. It works once, for 24 hours."),
    hiddenUsername(""),
    field("New password", pw, PASSWORD_RULES), field("The same password again", again),
    err, h("p", {}, btn));
  mount($main, form);
  pw.focus();
}

/* ── #/account ────────────────────────────────────────────────────────────── */
const lines = (v) => String(v || "").split(/[\n,]/).map((s) => s.trim()).filter(Boolean);
const num = (el) => (el.value.trim() ? Number(el.value) : null);

/* The run options form, shared by the start screen and the account page. Returns {el, collect()}
 * where collect() gives only the fields the client set — a stored default then keeps following the
 * service's default for everything left blank. Review defaults to ON when hosted: the client
 * approves the Product Model and the playbook before the search spends on their key. */
function optionsForm(profile, session) {
  const p = profile || {}, d = session.defaults, lim = session.limits;
  const f = {};
  const shown = (v) => (Array.isArray(v) ? v.join("\n") : v == null ? "" : String(v));
  const fld = (key, label, hint, area, type) => {
    f[key] = h(area ? "textarea" : "input", area ? { rows: 3 } : { type: type || "text", inputmode: type === "number" ? "decimal" : null, step: type === "number" ? "any" : null, min: type === "number" ? "0" : null });
    f[key].value = shown(p[key]);
    return field(label, f[key], hint);
  };
  const review = h("input", { type: "checkbox", checked: p.review != null ? !!p.review : hosted() });
  const thorough = h("input", { type: "checkbox", checked: !!p.thorough });
  /* Shows what the server STORED (it clamps to its limits: tenancy.clamp_options), the way the form was
   * first filled — a form that keeps the typed value would say a limit was saved that was not. */
  const fill = (stored) => {
    const q = stored || {};
    for (const key of Object.keys(f)) f[key].value = shown(q[key]);
    review.checked = q.review != null ? !!q.review : hosted();
    thorough.checked = !!q.thorough;
  };
  const el = h("div", {},
    h("div", { class: "grid" },
      fld("n_leads", "How many leads", `default ${d.n_leads}, at most ${lim.max_n_leads}`, false, "number"),
      fld("geographies", "Target geography", "one per line — else read from your site and documents; if none says, the playbook asks", true),
      fld("persona_titles", "Titles you sell to", "one per line", true),
      fld("competitors", "Competitors", "added to what your site names", true),
      fld("capacity_per_week", "Conversations you can run per week", "default 20 — drives routing and the 30/60/90 targets", false, "number"),
      fld("budget_eur", "Budget ceiling, €", `hard stop, default ${eur(d.budget_eur)}, at most ${eur(lim.max_budget_eur)}`, false, "number"),
      fld("max_minutes", "Time ceiling, minutes", `default ${d.max_minutes}, at most ${lim.max_minutes}`, false, "number"),
      fld("language", "Opener language", "ISO code, e.g. sv — else your site's"),
      fld("exclusions", "Exclude these companies", "customers, open deals — one per line", true),
      fld("target_list", "Your own target list", "names or domains — worked first", true),
      fld("brief", "Anything else Phiuto should know", "in your words", true)),
    h("label", { class: "check" }, thorough, h("span", {}, h("b", {}, "Thorough search. "), "Add OpenAI's long-running agentic search to build the company universe: more companies considered, several extra minutes, and roughly €1–2 more on the key (an estimate, not measured). Off = four fast search angles.")),
    h("label", { class: "check" }, review, h("span", {}, h("b", {}, "Pause for my review. "), "Stop after reading my site and documents to show the Product Model and the playbook, and again to approve the plan — before the search spends on the key. Off = fully automatic.")));
  const collect = () => {
    const out = {};
    const put = (k, v) => { if (v != null && v !== "" && !(Array.isArray(v) && !v.length)) out[k] = v; };
    put("n_leads", num(f.n_leads)); put("geographies", lines(f.geographies.value)); put("persona_titles", lines(f.persona_titles.value));
    put("competitors", lines(f.competitors.value)); put("capacity_per_week", num(f.capacity_per_week)); put("budget_eur", num(f.budget_eur));
    put("max_minutes", num(f.max_minutes)); put("language", f.language.value.trim()); put("exclusions", lines(f.exclusions.value));
    put("target_list", lines(f.target_list.value)); put("brief", f.brief.value.trim());
    out.review = review.checked; out.thorough = thorough.checked;
    return out;
  };
  return { el, collect, fill, f, review, thorough };
}

/* Where the stored profile differs from what was sent — the server's limits — in sentences:
 * "Budget ceiling set to €25.00, this server's maximum." Empty when everything was kept as sent. */
const CLAMPED = [["n_leads", "Number of leads", String], ["capacity_per_week", "Conversations per week", String],
  ["budget_eur", "Budget ceiling", eur], ["max_minutes", "Time ceiling", (v) => plural(v, "minute", "minutes")]];
function clampedSentences(sent, stored) {
  const out = [];
  for (const [key, label, show] of CLAMPED) {
    if (sent[key] == null || stored[key] === sent[key]) continue;
    out.push(stored[key] == null ? label + " was not kept: the service's default applies."
      : `${label} set to ${show(stored[key])}, this server's ${stored[key] < sent[key] ? "maximum" : "minimum"}.`);
  }
  const shortened = Object.keys(sent).some((k) => (Array.isArray(sent[k]) || typeof sent[k] === "string") && stored[k] != null && stored[k].length < sent[k].length);
  if (shortened) out.push("A list or the brief was shortened to this server's limit.");
  return out;
}

async function renderAccount() {
  const s = state.session;
  const ws = await api("/api/workspace");
  const name = h("input", { type: "text", id: "wsname", value: ws.name || "", maxlength: 120 });
  const site = h("input", { type: "text", id: "wssite", value: ws.website || "", placeholder: "yourcompany.com", autocomplete: "url", maxlength: 2000 });
  const opts = optionsForm(ws.profile, s);
  const saveBtn = h("button", { class: "btn accent", type: "submit" }, "Save");
  const saveErr = errorBox();
  const wsForm = h("form", { on: { submit: (ev) => { ev.preventDefault(); submit(saveBtn, saveErr, async () => {
    const sent = opts.collect();
    const view = await api("/api/workspace", { method: "PATCH", body: { name: name.value, website: site.value, profile: sent } });
    s.workspace = { id: view.id, name: view.name, website: view.website, profile: view.profile };
    name.value = view.name || ""; site.value = view.website || "";
    opts.fill(view.profile);
    renderChrome(); say(["Saved.", ...clampedSentences(sent, view.profile || {})].join(" "));
  }); } } },
    h("div", { class: "grid" }, field("Workspace name", name), field("Your website", site, "pre-filled on the start screen")),
    h("h3", { class: "sub" }, "Default run options"),
    h("p", { class: "src" }, "What the start screen starts from. A field left blank keeps the service's default."),
    opts.el, saveErr, h("p", {}, saveBtn));

  const usage = ws.usage || {};
  const sections = [
    h("section", { class: "card" }, h("h2", {}, "Workspace"),
      h("p", { class: "src" }, `${plural(usage.documents || 0, "document", "documents")}, ${size(usage.documents_bytes)} uploaded, ${plural(usage.active_runs || 0, "run", "runs")} in progress`,
        ws.terms_version ? `. Terms version ${ws.terms_version} accepted ${when(ws.terms_accepted_at)} UTC` : ""),
      wsForm),
    h("section", { class: "card" }, h("h2", {}, "Download everything"),
      h("p", {}, "One JSON file with your runs and their ledgers, your documents as Phiuto kept them, the seller models, the playbooks and your outcome marks. It holds no cached pages of other people's sites, and no key — there is none to export."),
      h("p", {}, h("a", { class: "btn ghost small", href: "/api/workspace/export", download: true }, "Download everything (JSON)"))),
  ];
  // The key lives in this browser, not in the workspace, so the page that manages the workspace has
  // to say where it is — otherwise the only place that explains it is the start screen's key panel,
  // which is not where anyone goes to take something back.
  if (hosted()) {
    const keyCard = keyHeld()
      ? h("section", { class: "card" }, h("h2", {}, "Your OpenAI key"), heldKeyNotice(),
        h("p", { class: "src" }, "Phiuto never stores it: it is sent with a run and held for that run only. Forgetting it here removes it from this browser, nothing else."))
      : h("section", { class: "card" }, h("h2", {}, "Your OpenAI key"),
        h("p", {}, "This browser holds no key. Enter one on the start screen when you begin a run — Phiuto keeps it in the browser, never on the server."));
    sections.push(keyCard);
  }
  if (hosted()) {
    const username = () => hiddenUsername(s.user ? s.user.email : "");
    const cur = h("input", { type: "password", id: "pwcur", autocomplete: "current-password", required: true });
    const nw = h("input", { type: "password", id: "pwnew", autocomplete: "new-password", required: true, minlength: 10, maxlength: 256 });
    const pwBtn = h("button", { class: "btn ghost", type: "submit" }, "Change the password");
    const pwErr = errorBox();
    const pwForm = h("form", { on: { submit: (ev) => { ev.preventDefault(); submit(pwBtn, pwErr, async () => {
      const r = await api("/api/auth/password", { method: "POST", body: { current: cur.value, new: nw.value } });
      cur.value = nw.value = "";
      say(`Password changed. ${plural(r.other_sessions_ended || 0, "other session was", "other sessions were")} signed out.`);
    }); } } },
      username(), h("div", { class: "grid" }, field("Current password", cur), field("New password", nw, PASSWORD_RULES)),
      pwErr, h("p", {}, pwBtn));
    const delPw = h("input", { type: "password", id: "pwdel", autocomplete: "current-password", required: true });
    const delBtn = h("button", { class: "btn accent", type: "submit" }, "Delete this workspace");
    const delErr = errorBox();
    const delForm = h("form", { on: { submit: (ev) => { ev.preventDefault(); submit(delBtn, delErr, async () => {
      await api("/api/workspace", { method: "DELETE", body: { password: delPw.value } });
      // the key was kept for this workspace only, and the workspace is gone: nothing can use it here any more
      const held = !!keyGet();
      if (held) keyForget();
      Object.assign(s, { authenticated: false, user: null, workspace: null });
      renderChrome();
      mount($main, h("div", { class: "authbox" }, h("h1", {}, "Workspace deleted"),
        h("p", {}, "Its runs, documents, playbooks, outcome marks and accounts are gone. The audit log keeps identifiers and counts, and nothing else. People you erased stay blocked from collection."),
        held ? h("p", {}, "The OpenAI key this browser held for the workspace was removed from this browser. It still works at OpenAI until you revoke it in your OpenAI dashboard, under API keys.") : null,
        h("p", {}, h("a", { href: "#/signin" }, "Sign in"), " with another account.")));
    }); } } },
      h("p", {}, h("b", {}, "This cannot be undone. "), "Every run, document, playbook, outcome mark and account in this workspace is deleted, and the workspace's directory on the server is removed. A run in progress is stopped first. Download everything first if you want to keep any of it."),
      username(), h("div", { class: "grid" }, field("Your password, to confirm", delPw)),
      delErr, h("p", {}, delBtn));
    sections.push(
      h("section", { class: "card" }, h("h2", {}, "Password"), h("p", { class: "src" }, "Signed in as " + (s.user ? s.user.email : "")), pwForm),
      h("section", { class: "card danger" }, h("h2", {}, "Delete the workspace"), delForm));
  }
  mount($main, h("div", { class: "page" }, h("a", { href: "#/", class: "back" }, "Start"),
    h("h1", {}, hosted() ? "Account" : "Defaults"),
    hosted() ? null : h("p", { class: "src" }, "Local mode has no accounts. These defaults are kept in workspace.json in the data directory."),
    sections));
}
