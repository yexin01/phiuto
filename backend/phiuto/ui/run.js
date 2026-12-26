/* Phiuto UI — the run view: the stage rail, the tabs (leads, model, playbook, plan, rejected,
 * report), the review pause with the model AND the playbook, the dossier. Same rule as app.js:
 * nothing is ever written with innerHTML; every string from a page or a model is a text node;
 * link() refuses anything but http(s). */
"use strict";

const STATUS = {
  qualifying: ["Ready to reach", "ok"], unreachable: ["Person found, no direct route", "warn"],
  company_only: ["Company only", ""], undecidable: ["Undecidable", ""], disqualified: ["Disqualified", ""],
};
const ROUTE = {
  personal_priority: ["Personal, priority", "ink"], personal_standard: ["Personal, standard", ""],
  sequence_candidate: ["Sequence candidate", ""], hold_for_signal: ["Hold for signal", ""], skip: ["Skip", ""],
};
const REASON = {
  failed_hard_criterion: "Failed a hard criterion", excluded_by_seller: "Excluded by your own list",
  person_not_publicly_identifiable: "No person publicly identifiable", unresolvable_entity: "Could not be resolved to a company site",
  not_attempted: "Not attempted", duplicate: "Duplicate",
  already_delivered: "Delivered by an earlier run", already_known: "Known to you: a customer, dismissed or snoozed",
  rule: "Skipped because of your rules",
};
// why a lead was a bad fit: the engine's closed list (outcomes.REASONS), in words
const BAD_FIT_REASONS = {
  wrong_sector: "Wrong sector", too_small: "Too small", too_big: "Too big", wrong_geo: "Wrong place",
  competitor: "A competitor", already_customer: "Already a customer", other: "Something else",
};
const STAGES = [["understand", "Understand", "read your site and documents"], ["playbook", "Playbook", "segments, triggers, recipes"],
  ["plan", "Plan", "and a cheap probe"], ["find", "Find", "companies, people, signals"], ["deliver", "Deliver", "dossiers"]];
// deliver.py writes these two prefixes; they are matched here, never parsed further
const PLAYBOOK_MATCH = "Matches your playbook segment: ";
const PLAYBOOK_FACT = "From your playbook — ";

/* ── the run view ─────────────────────────────────────────────────────────── */
function openRun(runId) {
  closeStream();
  // reviewStale belongs to the pause: cleared here as well as in route(), so the invariant lives in
  // the function that resets the run view rather than depending on which caller reached it
  Object.assign(state, { runId, run: null, log: [], tab: "leads", pause: null, erase: null, reviewStale: null,
    cell: null, gridRejected: false });
  mount($main, h("p", { class: "empty" }, "Loading the run…"));
  refresh().then(() => {
    if (state.runId !== runId) return;
    openStream(runId);             // a finished run's stream sends its ledger once, then "end"
  }).catch((e) => { if (!(e instanceof ApiError && e.status === 401)) mount($main, h("p", { class: "notice", role: "alert" }, e.message), h("a", { href: "#/", class: "back" }, "Start")); });
}
/* The ledger as server-sent events. The server ends each response after about 15 seconds WITHOUT an
 * "end" frame, and the browser reconnects by itself from the last id it saw: that "error" arrives
 * with readyState CONNECTING and needs nothing from us — above all no refresh, which would rebuild
 * the page every 15 seconds. Only a stream the browser gave up on (CLOSED: an answer that is not a
 * stream — 401, 404, a 429 when too many are open) is followed by one refresh — a 401 then goes to
 * #/signin through api() — and, while the run is still live, one new stream a few seconds later. A
 * page that keeps being refused is polling that way. */
function openStream(runId) {
  // from the last entry held: a stream opened anew sends no Last-Event-ID, and would repeat the ledger
  const after = state.log.length ? state.log[state.log.length - 1].seq : 0;
  const es = new EventSource(`/api/runs/${runId}/events?after=${after}`);
  state.es = es;
  es.onmessage = (msg) => {
    let ev; try { ev = JSON.parse(msg.data); } catch { return; }
    state.log.push(ev);
    scheduleRefresh(["stage", "model", "strategy", "plan", "await", "done", "error"].includes(ev.kind) ? 0 : 700);
  };
  es.addEventListener("end", () => { closeStream(); refresh().catch(() => {}); });
  es.onerror = () => {
    if (es.readyState !== EventSource.CLOSED) return;        // the 15-second rotation: the browser reconnects
    if (state.es === es) state.es = null;
    if (state.runId !== runId || (state.run && TERMINAL.includes(state.run.status))) return;
    // a refresh refused for now (429, 503, no network) must not end the polling; signed out or gone does
    refresh().catch((e) => { if (e.status === 401 || e.status === 404) throw e; }).then(() => {
      if (state.runId !== runId || state.es || !state.run || TERMINAL.includes(state.run.status)) return;
      clearTimeout(state.reopenTimer);
      state.reopenTimer = setTimeout(() => { if (state.runId === runId && !state.es) openStream(runId); }, 3000);
    }).catch(() => {});
  };
}
function scheduleRefresh(ms) {
  clearTimeout(state.refreshTimer);
  state.refreshTimer = setTimeout(() => refresh().catch(() => {}), ms);
}
async function refresh() {
  if (!state.runId) return;
  const id = state.runId;
  const run = await api(`/api/runs/${id}`);
  if (state.runId !== id || run.id !== id) return;
  state.run = run;
  renderRun();
}

function stageIndex(run) {
  if (run.status === "done") return 99;
  const order = STAGES.map((s) => s[0]);
  if (run.stage === "understand") return run.strategy || state.log.some((e) => e.kind === "strategy") ? 1 : 0;
  if (run.stage === "model") return 1;                  // the pause: model and playbook are on the table
  return Math.max(0, order.indexOf(run.stage));
}

/* Where the keyboard is, so a re-render can put it back: the review pause and the erase card are the
 * same nodes after a refresh (they are cached), everything else is found again by its id. */
function focusMark() {
  const el = document.activeElement;
  if (!el || el === document.body || !$main.contains(el)) return null;
  const mark = { el, id: el.id || "" };
  try { mark.start = el.selectionStart; mark.end = el.selectionEnd; mark.dir = el.selectionDirection; } catch { /* no selection on this input type */ }
  return mark;
}
function focusRestore(mark) {
  if (!mark) return;
  const target = document.contains(mark.el) ? mark.el : mark.id ? document.getElementById(mark.id) : null;
  if (!target || document.activeElement === target) return;
  target.focus({ preventScroll: true });
  if (mark.start != null && typeof target.setSelectionRange === "function") {
    try { target.setSelectionRange(mark.start, mark.end, mark.dir || "none"); } catch { /* not a text input */ }
  }
}
/* What THIS run spent on its playbook, from the ledger's one "strategy" event (understand._playbook):
 * {eur, reused}, or null until that event has arrived. Not run.strategy.cost_eur — a reused playbook
 * keeps the cost of the run that derived it, though this run spent nothing on it. */
function playbookSpend() {
  const ev = state.log.find((e) => e.kind === "strategy" && e.data && typeof e.data.cost_eur === "number");
  return ev ? { eur: ev.data.cost_eur, reused: !!ev.data.reused } : null;
}
/* The sidebar's cost line before the run is totalled: never €0.00 while the key is being spent. */
function costSoFar(run, live) {
  if (run.result) return [eur(run.result.total_cost_eur), null];
  const pb = playbookSpend();
  const note = !pb ? null : pb.reused ? "The playbook was reused, at no model cost."
    : "The playbook stage: ≈ " + eur(pb.eur) + ".";
  return [live ? "not totalled yet" : "not totalled", note && (note + (live ? " The rest is totalled when the run ends." : ""))];
}
/* One panel that cannot be laid out (a row stored in an older shape) says so in its own place; the
 * rest of the run view — the review pause above all — stays usable. */
function safePanel(key, run, result) {
  try { return PANELS[key](run, result); }
  catch (e) { return h("p", { class: "notice" }, "This part of the run could not be laid out: " + (e && e.message ? e.message : "an unexpected shape") + ". The JSON export has everything that was stored."); }
}

function renderRun() {
  const run = state.run; if (!run) return;
  renderChrome();
  const result = run.result || {};
  result.leads = result.leads || []; result.rejected = result.rejected || [];
  const at = stageIndex(run);
  const live = !TERMINAL.includes(run.status);
  const tabs = [["leads", `Leads (${result.leads.length})`], ["grid", "By criterion"], ["model", "What I understood"], ["playbook", "Playbook"], ["plan", "Plan"],
    ["rejected", `Rejected (${result.rejected.length})`], ["report", "Report"], ["known", "Known companies"],
    ["learned", "Learned"]];
  const named = result.leads.filter((l) => l.person).length;
  const known = result.rejected.filter((r) => r.stage === "memory").length;     // remembered from earlier runs, skipped
  const ruled = result.rejected.filter((r) => r.stage === "rule").length;       // turned away by a rule the seller switched on
  const docs = run.documents || [];
  const pause = run.status === "awaiting_user" ? reviewPause(run) : null;
  if (!pause) state.pause = null;
  else if (state.pause.sync) state.pause.sync();          // the cached pause's cost line follows the ledger
  const [cost, costNote] = costSoFar(run, live);
  const scroll = window.scrollY;
  const focus = focusMark();
  // outside <main>, and only when it changes: a re-render must not read the status out again
  const statusLine = "Status: " + runStatusText(run) + (run.stage ? ", stage " + run.stage : "") + ".";
  if ($runstatus.textContent !== statusLine) $runstatus.textContent = statusLine;

  mount($main,
    h("div", { class: "runhead" },
      // focusable from code only: an approval moves the keyboard here, since the pause it was in is gone
      h("div", {}, h("a", { href: "#/", class: "back" }, "New search"), h("h1", { class: "runtitle", id: "run-title", tabindex: "-1" }, host(run.website)),
        h("p", {}, run.goal ? run.goal.statement : run.status === "interrupted" ? "Interrupted." : run.status === "awaiting_user" ? "The site is read. Waiting for your review."
          : TERMINAL.includes(run.status) ? "Stopped before a goal was set." : run.model ? "The site is read. Setting the goal…" : "Reading the site…"),
        docs.length ? h("p", { class: "src" }, "Documents used: " + docs.map((d) => d.name + " (" + (KIND_LABEL[d.kind] || d.kind).toLowerCase() + ")").join(", ")) : null),
      h("div", { class: "start" },
        live ? h("button", { class: "btn ghost small", type: "button", on: { click: () => api(`/api/runs/${run.id}/cancel`, { method: "POST", body: {} }).then(() => refresh()).catch((e) => say(e.message)) } }, "Cancel") : null,
        run.status === "interrupted" ? h("button", { class: "btn ghost small", type: "button", on: { click: () => runAgain(run.id) } }, "Run again") : null,
        run.status === "done" ? h("button", { class: "btn small", type: "button", title: "A new run with the same options, documents and ceilings. " + (state.session.memory ? "Companies you already know are skipped." : "Company memory is off (PHIUTO_MEMORY), so it may deliver the same companies again."),
          on: { click: (e) => findMore(run, e.currentTarget) } }, "Find more like this run") : null,
        run.status === "done" && !hosted() ? h("button", { class: "btn ghost small", type: "button", title: "This search again on a schedule, under ceilings you approve first.",
          "aria-expanded": String(!!(state.keep && state.keep.runId === run.id)),
          on: { click: () => { state.keep = state.keep && state.keep.runId === run.id ? null : { runId: run.id, el: keepCard(run) }; renderRun(); } } }, "Keep scouting") : null,
        run.result ? ["csv", "json", "html"].map((fmt) => h("a", { class: "btn ghost small", href: `/api/runs/${run.id}/export/${fmt}`, download: true }, fmt.toUpperCase())) : null)),
    h("ol", { class: "rail", "aria-label": "Stages" }, STAGES.map(([key, name, sub], i) => h("li", { class: i < at ? "done" : i === at ? "on" : "", "aria-current": i === at ? "step" : null }, name,
      h("small", {}, key === "playbook" && i < at && !run.strategy ? "skipped, no playbook this run" : sub)))),
    run.extras && run.extras.watch_id ? h("p", { class: "src" }, chip("Standing scout run"), " It holds only companies you did not already have.") : null,
    state.keep && state.keep.runId === run.id && run.status === "done" ? state.keep.el : null,
    run.status === "failed" ? h("div", { class: "notice", role: "alert" }, h("b", {}, "The run stopped. "), run.error_help ? run.error_help.message : run.error || "") : null,
    run.status === "cancelled" ? h("div", { class: "notice" }, h("b", {}, "Cancelled. "), run.result ? "What it found before it was stopped is below." : "It was stopped before it found anything.") : null,
    run.status === "interrupted" ? h("div", { class: "notice", role: "alert" }, h("b", {}, "Interrupted. "), run.error || "The server restarted while this run was in progress.", run.result ? " What it found so far stays exportable." : " It had not found anything to export yet.", " “Run again” fills in the start screen; pages already fetched are cached.") : null,
    continueCard(run),
    pause,
    h("div", { class: "layout" },
      h("div", { style: { minWidth: "0" } },
        h("div", { class: "tabs", role: "tablist", "aria-label": "Run views" }, tabs.map(([key, label]) => h("button", { type: "button", role: "tab", id: "tab-" + key, "aria-controls": "panel",
          "aria-selected": String(state.tab === key), tabindex: state.tab === key ? "0" : "-1",
          on: { click: () => { state.tab = key; state.known = state.learned = null; renderRun(); const t = document.getElementById("tab-" + key); if (t) t.focus(); }, keydown: tabKeys } }, label))),
        h("div", { class: "panel", role: "tabpanel", id: "panel", "aria-labelledby": "tab-" + state.tab }, safePanel(state.tab, run, result))),
      h("aside", { class: "side", "aria-label": "Run summary" },
        h("h2", {}, "So far"),
        // two counts, not "7 / 3": the engine may deliver more leads than were asked for, and a fraction would read as progress
        [["Leads asked for", run.goal ? run.goal.n_leads : "…"], ["Leads with a named person", named], ["Ready to reach", result.leads.filter((l) => l.status === "qualifying").length],
          ["Company only", result.leads.filter((l) => l.status === "company_only").length], ["Rejected, with a reason", result.rejected.length - known],
          known ? ["Already known, skipped", known] : null,
          ruled ? ["Skipped by your rules", ruled] : null,
          ["Estimated cost", cost]].filter(Boolean).map(([k, v]) => h("div", { class: "stat" }, h("span", {}, k), h("b", {}, v))),
        costNote ? h("p", { class: "src", id: "cost-note" }, costNote) : null,
        h("h2", { style: { marginTop: "18px" } }, live ? "Live" : "Ledger"),
        h("div", { class: "log", id: "log", tabindex: "0", role: "log", "aria-label": "Run log" }, state.log.map((ev) => h("div", { class: ev.kind },
          h("span", { class: "t", title: ev.ts ? ev.ts + " UTC" : null }, String(ev.ts || "").slice(11, 19)),
          h("span", {}, h("span", { class: "k" }, String(ev.kind).replace(/_/g, " ")), " ", ev.message)))))));
  const log = document.getElementById("log"); if (log) log.scrollTop = log.scrollHeight;
  window.scrollTo(0, scroll);
  focusRestore(focus);
}
/* Arrow keys move between tabs (WAI-ARIA tabs pattern); Tab leaves the tab list. */
function tabKeys(e) {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const all = Array.from(e.currentTarget.parentNode.querySelectorAll("[role=tab]"));
  const next = all[(all.indexOf(e.currentTarget) + (e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length];
  next.click();
}

/* ── the review pause: the model AND the playbook ─────────────────────────── */
/* Built once per pause and kept in state.pause, so a refresh or a tab click does not throw away
 * what the seller has typed. */
function reviewPause(run) {
  const key = run.id + ":" + run.stage;
  if (state.pause && state.pause.key === key) return state.pause.el;
  const isModel = run.stage === "model";
  if (isModel && state.tab === "leads") state.tab = "model";      // the model and the playbook are what is under review
  const s = state.session;
  // a hosted session reports no budget (the money is the operator's), so there is no figure to approve there
  const ceiling = hosted() ? null : (run.options && run.options.budget_eur) || s.defaults.budget_eur;
  // what the playbook cost THIS run, from the ledger (playbookSpend); filled in by sync() on each
  // render, because the pause is built once and the ledger may not have arrived yet
  const spentNote = h("span", {});
  const sync = () => {
    const pb = run.strategy ? playbookSpend() : null;
    const text = !pb ? "" : pb.reused ? "; the playbook was reused, at no model cost" : pb.eur ? `; the playbook stage has cost ≈ ${eur(pb.eur)} of it` : "";
    if (spentNote.textContent !== text) spentNote.textContent = text;
  };
  const box = h("textarea", { class: "json", id: "model-json", spellcheck: false });
  let modelDirty = false;
  if (isModel) { box.value = JSON.stringify(run.model, null, 2); box.addEventListener("input", () => { modelDirty = true; }); }
  // a playbook the editor cannot lay out (a row stored in an older shape) is shown read-only, and the
  // run can still be approved as it is, or cancelled
  let editor = null, readOnly = null;
  if (isModel && run.strategy) {
    try { editor = playbookEditor(run.strategy); }
    catch (e) {
      let shown; try { shown = renderPlaybook(run.strategy, { exportable: false }); } catch { shown = null; }
      readOnly = h("div", {}, h("p", { class: "src" }, "This playbook cannot be corrected here (" + (e && e.message ? e.message : "an unexpected shape") + "). Approving keeps it as it is."), shown);
    }
  }
  const asked = isModel ? reviewQuestions(run.questions) : null;
  const n = h("input", { type: "number", id: "plan-n", inputmode: "numeric", min: "1", max: s.limits.max_n_leads, placeholder: String(run.goal ? run.goal.n_leads : "") });
  // role="alert" works for the 422 path, where this element is already in the document when the
  // message is mounted. It does NOT announce the stale-review sentence below, which is mounted before
  // insertion — the status line (role="status") is what announces that one.
  const err = h("div", { class: "notice", id: "review-notice", hidden: true, role: "alert" });
  // A refused approval that reloads this pause (409 review_stale) leaves its sentence here, because
  // the `err` it was written into belonged to the pause the reload threw away. Shown once, in the
  // pause the seller is now looking at, beside the fields they are about to correct again. The stash
  // carries the pause it belongs to: found by review, an unconsumed sentence (the 409 arrived and the
  // run then ended, so no pause was built) surfaced on the NEXT run's first review, telling that
  // seller their corrections were dropped when nothing had happened.
  if (state.reviewStale && state.reviewStale.key === key) {
    mount(err, state.reviewStale.message);
    err.hidden = false;
    state.reviewStale = null;
  }
  const btn = h("button", { class: "btn accent", type: "button" }, ceiling == null ? "Approve and continue" : `Approve and spend up to ${eur(ceiling)}`);
  const send = async () => {
    const body = { stage: run.stage };
    err.hidden = true;
    if (editor) editor.clearErrors();
    // the browser's own check first: a blank segment name is refused here, not after a round trip
    if (editor && editor.reportValidity && !editor.reportValidity()) return;
    if (asked && !asked.valid()) return;
    try {
      if (isModel) {
        // answers to the questions are edits of the model, laid over the JSON box when that was corrected too
        const model = JSON.parse(modelDirty ? box.value : JSON.stringify(run.model));
        if ((asked && asked.apply(model)) || modelDirty) body.model = model;
      }
      if (editor) { const edited = editor.collect(); if (edited) body.strategy = edited; }
      if (!isModel && n.value.trim()) body.options = { n_leads: Number(n.value) };
      // An edit is approved against the copy it was made FROM: the server refuses (409 review_stale)
      // when the stored model or playbook changed meanwhile — an erasure or a deleted document while
      // this pause was open — so a browser cannot put a removed person back as the seller's own edit.
      if (body.model || body.strategy) body.review_token = run.review_token;
    } catch (e) { mount(err, "That JSON does not parse: " + e.message); err.hidden = false; return; }
    btn.disabled = true;
    try {
      const r = await api(`/api/runs/${run.id}/approve`, { method: "POST", body });
      // said in the status line, not in `err`: this pause is thrown away by the refresh below
      say(r && r.ok === false ? "Nothing is parked here any more — the run has moved on or ended." : "Approved. The run continues.");
      state.pause = null;
      await refresh();
      // the button that had the keyboard went with the pause: the run's title takes it (found again by id on each render)
      const title = document.getElementById("run-title");
      if (title && state.runId === run.id) title.focus();
    } catch (e) {
      if (e.status === 409 && e.code === "review_stale") {
        // The stored copy moved under this pause — an erasure or a deleted document rewrote the run's
        // model or playbook while it was open — so nothing was saved. Reload the pause so the next
        // correction is made from what Phiuto holds now.
        //
        // NOT into `err`, which lives in this pause's DOM and goes with the refresh below: the seller
        // would have watched their typing revert with no reason given. The sentence is handed to the
        // pause the refresh builds, tagged with THIS pause so it can never surface on another run's
        // review, and the status line announces it.
        //
        // Our own wording, not the server's: `review_stale` is the contract, and the server's sentence
        // ends by asking for a reload that this branch has just performed.
        const why = "The playbook changed while you were reviewing it — an erasure or a deleted document rewrote "
          + "what Phiuto stored. Nothing you typed was saved, and the run is still waiting. This pause has been "
          + "reloaded from what Phiuto holds now; make your corrections again.";
        state.reviewStale = { key, message: why };
        say(why);
        state.pause = null;
        await refresh();
        // the refresh dropped focus to <body> on a page thousands of pixels tall: put it on the
        // explanation, which sits directly above the approve button the seller just pressed. When the
        // run ended inside this window there is no pause and no notice, so fall back to the run's
        // title the way the success path does — never leave the keyboard on <body>.
        const notice = document.getElementById("review-notice");
        if (notice && !notice.hidden) { notice.tabIndex = -1; notice.focus(); }
        else { const title = document.getElementById("run-title"); if (title && state.runId === run.id) title.focus(); }
        return;
      }
      // a 422 names the fields; the run stays parked and the edits stay on screen
      const rest = editor && e.errors && e.errors.length ? editor.showErrors(e.errors) : e.errors;
      const allPlaced = e.status === 422 && e.errors && e.errors.length && !(rest && rest.length);
      mount(err, allPlaced ? "Some fields are not valid. Each one says why, beside it." : e.message, rest && rest.length ? fieldErrors({ errors: rest }) : null,
        e.status === 422 ? h("p", {}, "Nothing was saved and the run is still waiting. Correct the fields and approve again.") : null);
      err.hidden = false;
    } finally { btn.disabled = false; }
  };
  btn.addEventListener("click", send);
  const el = h("section", { class: "notice review", "aria-labelledby": "review-heading" }, h("div", { class: "review-sheet" },
    h("h2", { id: "review-heading" }, isModel ? "Review: what I read, and the playbook" : "Review: the plan"),
    h("p", {}, isModel ? "Here is what I read from your site and documents, and the playbook I drew from it. I marked what I inferred — correct me. "
      : "This is the plan, and what a cheap probe found. ",
      // what approving does with a correction, and nothing more: the server decides a claim's status,
      // and the tabs show what it decided after the approval
      isModel ? "What you correct is used as you write it, and a corrected playbook is saved as a new approved version. Nothing is searched, and nothing more is spent, until you approve."
        : (run.plan && run.plan.preview ? run.plan.preview.narrative : "")),
    isModel ? h("p", { class: "src" }, "The Product Model is laid out in the “What I understood” tab below; the playbook in full is in the “Playbook” tab.") : null,
    asked ? asked.el : null,
    isModel ? h("details", { class: "edit" }, h("summary", {}, "Correct the Product Model (JSON)"), h("label", { class: "sr", for: "model-json" }, "Product Model as JSON"), box) : h("p", {}, h("label", { class: "f inline", for: "plan-n" }, "Change the number of leads", n)),
    editor ? h("details", { class: "edit", open: true }, h("summary", {}, "Correct the playbook: segment names, criteria, titles and search recipes"),
      // engine.py after the model pause: a model edit is used as posted; otherwise an approved playbook
      // edit is folded into the Product Model again (understand.model_for_approved_playbook). The search
      // reads the run's playbook for its angles, the approach drafts for the segment and its messaging.
      h("p", { class: "src" }, "What a playbook correction changes in this run: the Product Model the search reads is drawn again from the approved playbook — its job titles, sectors and triggers, and any hard criterion every segment shares — unless you also correct the Product Model JSON above; then your JSON is what the search reads, and the playbook is not folded into it (answers to the questions above are kept either way). The search angles are built from the segment names, the search recipes and the criteria a recipe tests against. Segment names and titles decide which segment a lead is matched to and which messaging its approach draft uses."),
      editor.el) : null,
    readOnly ? h("details", { class: "edit", open: true }, h("summary", {}, "The playbook"), readOnly) : null,
    isModel && !run.strategy ? h("p", { class: "src" }, (run.extras || {}).strategy === "off" ? "No playbook for this run: it was switched off." : "No playbook for this run: the budget was below the playbook's floor, or the stage could not run. The ledger says which.") : null,
    err,
    // the sign-off line: spend starts at this button, so the checker's stamp sits on its rule
    h("p", { class: "approve" }, h("span", { class: "stamp", "aria-hidden": "true" }, "Sign-off", ceiling == null ? null : h("small", {}, "ceiling " + eur(ceiling))),
      btn, ceiling == null ? null : [" ", h("span", { class: "src" }, `${eur(ceiling)} is this run's hard ceiling`, spentNote, ". Estimates from token counts; your OpenAI dashboard is the record.")])));
  state.pause = { key, el, sync };
  sync();
  return el;
}

/* The questions of the model pause (understand.review_questions): what the search would otherwise guess. Every one may
 * be left empty. `apply` writes the answers into a copy of the model, which is then posted like any other correction,
 * so the server marks each as the seller's own statement. Null when there is nothing to ask. */
function reviewQuestions(questions) {
  if (!questions || !questions.length) return null;
  const inputs = {};
  const input = (key, attrs) => (inputs[key] = h("input", { id: "ask-" + key, ...attrs }));
  const value = (key) => (inputs[key] ? inputs[key].value.trim() : "");
  const hint = (q) => (q.status === "unknown" ? "Nothing in your material says." : "My guess from your material: " + q.read);
  const rows = questions.map((q) => h("p", {},
    q.field === "size"
      ? [h("b", {}, q.question), h("span", { class: "sub src" }, hint(q)),
        h("label", { class: "f inline" }, "From",
          input("min", { type: "number", min: "1", inputmode: "numeric", "aria-label": "From how many employees" }),
          "to", input("max", { type: "number", min: "1", inputmode: "numeric", "aria-label": "Up to how many employees" }))]
      : h("label", { class: "f" }, q.question, h("small", { class: "sub" }, hint(q)),
        input(q.field, { type: "text", maxlength: "200", placeholder: q.field === "not_for" ? "separate several with ;" : null }))));
  return {
    el: h("div", { class: "questions" }, h("h3", {}, "Before I search: what I would otherwise guess"),
      h("p", { class: "src" }, "Answer what you know and leave the rest empty. An answer is kept as your own statement."), rows),
    valid: () => {
      if (inputs.max) inputs.max.setCustomValidity(value("max") && Number(value("min")) > Number(value("max")) ? "The upper figure is below the lower one." : "");
      return Object.values(inputs).every((i) => i.reportValidity());
    },
    apply: (model) => {
      const icp = model.icp || (model.icp = {});
      const split = (text, by) => text.split(by).map((x) => x.trim()).filter(Boolean);
      let any = false;
      if (value("geography")) { icp.geographies = split(value("geography"), /[,;]/); any = true; }
      if (value("min") || value("max")) {
        icp.size_min = Number(value("min")) || null; icp.size_max = Number(value("max")) || null; any = true;
      }
      if (value("not_for")) { model.disqualifiers = [...(model.disqualifiers || []), ...split(value("not_for"), ";").map((v) => ({ value: v }))]; any = true; }
      // first, so the answer is among the signals the search is told about
      if (value("trigger")) { model.timing_signals = [{ value: value("trigger") }, ...(model.timing_signals || [])]; any = true; }
      return any;
    },
  };
}

/* ── panels ───────────────────────────────────────────────────────────────── */
const fld = (f) => (f ? h("div", {}, f.value, " ", statusChip(f.status), evidence(f.evidence)) : "—");

/* A lead a continuation took over says so, with what the seller marked it then: a mark stays with its own run. */
const fromEarlier = (run, l) => {
  if (!l.carried) return null;
  const mark = (run.earlier_marks || {})[l.id];
  return [" ", chip("from the earlier run"), mark ? [" ", chip("marked " + mark.replace(/_/g, " ") + " there", "warn")] : null];
};

const PANELS = {
  leads(run, result) {
    // a standing scout's empty run usually means nothing was new, not that nothing fits: its report says which
    const standing = run.extras && run.extras.watch_id && result.gap_report ? result.gap_report.narrative : "";
    if (!result.leads.length) return h("p", { class: "empty" }, run.status === "done" ? standing || "No company fit the criteria. The Rejected tab shows why — that is usually where the fix is." : "Companies flow through one at a time; leads appear here as each one finishes.");
    return h("div", { class: "tablewrap", role: "region", "aria-label": "Leads, scrolls sideways", tabindex: "0" }, h("table", {},
      h("caption", { class: "sr" }, "Leads, best first. Open a row for its dossier."),
      h("thead", {}, h("tr", {}, ["#", "Company", "Person", "Status", "Do what", "Confidence", "Timing"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, result.leads.map((l) => {
        const [sLabel, sKind] = STATUS[l.status] || [l.status, ""];
        const [rLabel, rKind] = l.routing ? ROUTE[l.routing.route] || ["", ""] : ["", ""];
        const top = l.signals && l.signals[0];
        return h("tr", { class: "lead", tabindex: "0", id: /^[A-Za-z0-9_-]{1,64}$/.test(l.id || "") ? "lead-" + l.id : null, "aria-label": "Open the dossier for " + l.company.name,
          on: { click: (e) => openDossier(l, e.currentTarget), keydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDossier(l, e.currentTarget); } } } },
          h("td", {}, l.rank), h("td", {}, h("b", {}, l.company.name), fromEarlier(run, l), h("span", { class: "sub" }, [l.company.city, l.company.country].filter(Boolean).join(", ") || l.company.domain)),
          h("td", {}, l.person ? [l.person.name, h("span", { class: "sub" }, l.person.title)] : h("span", { class: "sub" }, nobody(l))),
          h("td", {}, chip(sLabel, sKind)), h("td", {}, rLabel ? chip(rLabel, rKind) : ""),
          h("td", {}, h("b", {}, pct(l.confidence.headline)), h("span", { class: "sub" }, "limited by " + l.confidence.limited_by), h("div", { class: "bar" + (l.confidence.headline < 0.6 ? " low" : "") }, h("i", { style: { width: pct(l.confidence.headline) } }))),
          h("td", {}, top ? [chip(top.strength_label, top.strength_label === "strong" ? (top.verified ? "signal" : "ink") : ""), h("span", { class: "sub" }, top.summary)] : h("span", { class: "sub" }, untimed(l) ? "timing not checked" : "no signal found")));
      }))));
  },

  grid(run) { return matrixPanel(run.grid); },

  model(run) {
    const m = run.model; if (!m) return h("p", { class: "empty" }, run.status === "interrupted" ? "The run was interrupted before the site was read." : "Reading the site…");
    return h("div", {},
      h("div", { class: "card" }, h("h3", {}, "The Product Model of ", m.seller_name),
        h("p", { class: "src" }, "Read from " + plural(m.pages_read.length, "page", "pages") + " of your own site and documents. A ‘stated’ claim whose quote is not on the page is demoted automatically."),
        h("div", { class: "src legend" }, h("span", {}, chip("stated", "ok"), " the material says it"), h("span", {}, chip("inferred"), " I concluded it"), h("span", {}, chip("unknown", "warn"), " not found")),
        h("dl", { class: "kv" }, h("dt", {}, "Offer"), h("dd", {}, fld(m.offer)), h("dt", {}, "Category"), h("dd", {}, fld(m.category)),
          h("dt", {}, "Price band"), h("dd", {}, fld(m.price_band)), h("dt", {}, "Tone"), h("dd", {}, m.tone || "—"))),
      h("div", { class: "card" }, h("h3", {}, "Who it is for"), h("dl", { class: "kv" },
        h("dt", {}, "Sectors"), h("dd", {}, (m.icp.sectors || []).join(", ") || "—", " ", statusChip(m.icp.status)),
        h("dt", {}, "Size"), h("dd", {}, m.icp.size_min || m.icp.size_max ? `${m.icp.size_min || 1}–${m.icp.size_max || "…"} employees` : "not stated",
          (m.icp.seller_stated || []).includes("size") ? [" ", statusChip("stated")] : null),
        h("dt", {}, "Geography"), h("dd", {}, (m.icp.geographies || []).join(", ") || "not stated on the site",
          (m.icp.seller_stated || []).includes("geographies") ? [" ", statusChip("stated")] : null),
        h("dt", {}, "Must be true"), h("dd", {}, m.qualifying_attributes.length ? m.qualifying_attributes.map(fld) : "none on file"),
        h("dt", {}, "Not for"), h("dd", {}, ((lines) => (lines.length ? lines.map(fld) : "none on file"))(
          // every line that gates, once: the site's own, and those the playbook or you added (compile_goal reads both)
          [...new Map([...m.disqualifiers, ...(m.playbook_not_for || [])].map((f) => [f.value.trim().toLowerCase(), f])).values()]),
          h("div", { class: "src" }, "These rule companies out. At the review, deleting a line from the Product Model JSON drops it, in whichever list it sits.")))),
      h("div", { class: "card" }, h("h3", {}, "Who owns the problem"), m.buying_group.length ? m.buying_group.map((r) => h("p", {}, h("b", {}, r.function), ", " + rel(r.relation) + " ", statusChip(r.status), h("span", { class: "sub src" }, r.titles.join(", ")))) : h("p", { class: "src" }, "Not found.")),
      h("div", { class: "card" }, h("h3", {}, "Value propositions"), m.value_props.length ? m.value_props.map((v) => h("div", { class: "claim" }, h("b", {}, v.claim), " ", statusChip(v.status), v.proof ? h("div", { class: "src" }, "Proof: " + v.proof) : null, evidence(v.evidence))) : h("p", { class: "src" }, "None found.")),
      h("div", { class: "card" }, h("h3", {}, "Against whom, and when"), h("dl", { class: "kv" },
        h("dt", {}, "Competitors"), h("dd", {}, m.competitors.length ? m.competitors.map((c) => h("div", {}, h("b", {}, c.name), c.angle ? ": " + c.angle : "")) : "none named"),
        h("dt", {}, "Timing signals"), h("dd", {}, m.timing_signals.length ? m.timing_signals.map(fld) : "none found"),
        h("dt", {}, "Named customers"), h("dd", {}, (m.named_customers || []).join(", ") || "none found", h("div", { class: "src" }, "These are excluded from the search.")))),
      m.gaps_flagged.length ? h("div", { class: "card" }, h("h3", {}, "What I could not work out"), list(m.gaps_flagged)) : null,
      run.goal && run.goal.assumptions.length ? h("div", { class: "card" }, h("h3", {}, "Defaults I applied, none silently"), list(run.goal.assumptions)) : null);
  },

  playbook(run) {
    if (!run.strategy) {
      const mode = (run.extras || {}).strategy;
      return h("p", { class: "empty" }, run.model ? (mode === "off" ? "No playbook: it was switched off for this run." : "No playbook for this run: the budget was below the playbook's floor, or the stage could not run. The ledger says which.")
        : run.status === "interrupted" ? "The run was interrupted before a playbook was written." : "The playbook is written right after the site is read.");
    }
    return renderPlaybook(run.strategy, { exportNote: "The export is the playbook of your most recent run that has one, which may not be this run." });
  },

  plan(run) {
    const p = run.plan, g = run.goal; if (!p || !g) return h("p", { class: "empty" }, run.status === "interrupted" ? "The run was interrupted before a plan was made." : "Planning…");
    return h("div", {},
      h("div", { class: "card" }, h("h3", {}, "The plan, as a sentence"), h("p", {}, p.sentence), h("p", {}, p.archetypes.map((a) => [chip(a), " "]))),
      p.preview ? h("div", { class: "card" }, h("h3", {}, (run.extras || {}).continues ? "Preview: what is left to do (estimates)" : "Preview: a small sample, and what it suggests (estimates)"), h("p", {}, p.preview.narrative)) : null,
      h("div", { class: "card" }, h("h3", {}, "Completion criteria"), g.criteria.map((c) => h("p", {}, chip(c.kind, c.kind === "hard" ? "ink" : ""), " ", c.text, " ", h("span", { class: "src" }, "(" + c.status + ")")))),
      h("div", { class: "card tablewrap" }, h("h3", {}, "Strategy ladder"), h("table", {}, h("thead", {}, h("tr", {}, ["Rung", "Purpose", "Sources", "Est. €"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, p.rungs.map((r) => h("tr", {}, h("td", {}, h("span", { class: "seq" }, r.id), h("b", {}, r.title)), h("td", {}, r.purpose, h("span", { class: "sub src" }, r.capabilities.join(", "))), h("td", {}, r.sources.join("; ")), h("td", {}, r.est_cost_eur.toFixed(2))))))),
      h("div", { class: "card" }, h("h3", {}, "What will not be attempted"), list(p.wont_attempt)),
      h("div", { class: "card" }, h("h3", {}, "Personal data: what, and on what basis"), list(p.personal_data)),
      h("div", { class: "card" }, h("h3", {}, "It stops when"), list(p.stop_conditions)));
  },

  rejected(run, result) {
    if (!result.rejected.length) return h("p", { class: "empty" }, "Nothing has been rejected yet.");
    const groups = {};
    for (const r of result.rejected) {
      const code = r.stage === "rule" ? "rule" : r.reason_code;
      (groups[code] = groups[code] || []).push(r);
    }
    return h("div", {}, h("p", { class: "src" }, "Everything excluded is here with its reason. If one reason dominates, the criterion behind it is probably wrong — not the companies."),
      Object.entries(groups).map(([code, rows]) => h("div", { class: "card" }, h("h3", {}, (REASON[code] || code) + " (" + rows.length + ")"),
        rows.map((r) => h("div", { class: "claim" }, h("b", {}, r.company_name), r.domain ? h("span", { class: "src" }, "  " + r.domain) : null, h("div", {}, r.reason), evidence(r.evidence))))));
  },

  known() { return knownCard(); },

  learned() { return learnedCard(); },

  report(run, result) {
    const g = result.gap_report;
    if (!g) return h("div", {}, h("p", { class: "empty" }, "The gap report is written when the run finishes."), eraseCard());
    const max = Math.max(1, ...g.funnel.map((f) => f.count));
    return h("div", {},
      h("div", { class: "card" }, h("h3", {}, "Gap report"), h("p", {}, g.narrative), chip("ended: " + g.termination.replace(/_/g, " "), g.termination === "goal_satisfied" ? "ok" : "warn"),
        g.next_steps.length ? [h("h3", { style: { marginTop: "14px" } }, "What it would take"), list(g.next_steps)] : null,
        g.looked_again ? h("p", { class: "src" }, `Looked again: ${plural(g.looked_again, "company", "companies")}, ${plural(g.criteria_settled || 0, "criterion", "criteria")} settled. Only pages of their own sites were read.`) : null),
      h("div", { class: "card funnel" }, h("h3", {}, "Funnel"), g.funnel.map((f) => h("div", {}, h("span", {}, f.label), h("span", { class: "track" }, h("i", { style: { width: (f.count / max * 100) + "%" } })), h("b", {}, f.count)))),
      criteriaCard(g),
      marketCard(g.market_estimate),
      h("div", { class: "card" }, h("h3", {}, "Where the leads came from"), g.source_yield.map((s) => h("p", {}, h("b", {}, s.label), ": " + s.count + " leads — " + s.note))),
      h("div", { class: "card tablewrap" }, h("h3", {}, "Cost by model seam, estimated from token counts at OpenAI list prices"), h("table", {}, h("thead", {}, h("tr", {}, ["Seam", "Model", "Calls", "Tokens in", "of which cached", "Tokens out", "Searches", "≈ €"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, result.costs.map((c) => h("tr", {}, h("td", {}, h("code", {}, c.seam)), h("td", {}, c.model || "—"), h("td", {}, c.calls), h("td", {}, c.input_tokens), h("td", {}, c.cached_tokens || 0), h("td", {}, c.output_tokens), h("td", {}, c.searches), h("td", {}, c.est_eur.toFixed(3))))))),
      eraseCard());
  },
};

/* Company by criterion (matrix.grid): the stored verdicts side by side. A cell opens its reason and quotes under the
 * table; which one is open lives in state.cell, so a live run's refreshes keep it. */
const VERDICT = { pass: ["pass", "ok"], fail: ["fail", "accent"], undecidable: ["could not be tested", "warn"] };
function matrixPanel(table) {
  if (!table) return h("p", { class: "empty" }, "No company's criteria have been judged yet.");
  const turned = table.rows.filter((r) => r.rejected).length;
  const rows = table.rows.filter((r) => state.gridRejected || !r.rejected);
  const keyOf = (r) => (r.lead_id || r.domain || r.company).replace(/[^A-Za-z0-9_-]/g, "_");
  const picked = state.cell;
  const row = picked && rows.find((r) => keyOf(r) === picked.row);
  const at = picked ? table.criteria.findIndex((c) => c.id === picked.criterion) : -1;
  const cell = row && at >= 0 ? row.cells[at] : null;
  const pick = (r, c) => { state.cell = { row: keyOf(r), criterion: c.id }; renderRun(); };
  return h("div", {},
    h("p", { class: "src" }, "Each cell is the verdict the run stored. Choose one for its reason and quotes."),
    turned ? h("p", {}, h("label", { class: "f inline" }, h("input", { type: "checkbox", id: "grid-rejected", checked: state.gridRejected,
      on: { change: (e) => { state.gridRejected = e.currentTarget.checked; renderRun(); } } }),
    "Also show " + plural(turned, "company", "companies") + " turned away after their criteria were judged")) : null,
    rows.length ? h("div", { class: "tablewrap", role: "region", "aria-label": "Companies by criterion, scrolls sideways", tabindex: "0" },
      h("table", { class: "matrix" },
        h("thead", {}, h("tr", {}, h("th", {}, "Company"), table.criteria.map((c) => h("th", {}, chip(c.kind, c.kind === "hard" ? "ink" : ""), " ", c.text)))),
        h("tbody", {}, rows.map((r) => h("tr", {}, h("td", {}, h("b", {}, r.company), r.rejected ? h("span", { class: "sub" }, "rejected: " + (REASON[r.reason_code] || r.reason_code)) : null),
          r.cells.map((value, i) => {
            const c = table.criteria[i];
            if (!value) return h("td", {}, "—");
            const [label, kind] = VERDICT[value.verdict] || [String(value.verdict), ""];
            const on = !!cell && keyOf(r) === picked.row && c.id === picked.criterion;
            return h("td", {}, h("button", { type: "button", class: "cell", id: "cell-" + keyOf(r) + "-" + c.id.replace(/[^A-Za-z0-9_-]/g, "_"),
              "aria-expanded": String(on), "aria-label": r.company + ", " + c.text + ": " + label, on: { click: () => pick(r, c) } }, chip(label, kind)));
          }))))))
      : h("p", { class: "empty" }, "No delivered company yet; the box above shows the ones turned away."),
    cell ? h("div", { class: "card" }, h("h3", {}, row.company), h("p", {}, table.criteria[at].text),
      h("p", {}, chip((VERDICT[cell.verdict] || [cell.verdict])[0], (VERDICT[cell.verdict] || ["", ""])[1]), " ", cell.reason),
      evidence(cell.evidence), cell.evidence.length ? null : h("p", { class: "src" }, "No quote is held for this verdict.")) : null);
}

/* Which criterion turns companies away: counts of the stored verdicts (matrix.criteria_funnel), never a score. */
function criteriaCard(g) {
  const steps = g.criteria_funnel || [];
  if (!steps.length) return null;
  return h("div", { class: "card tablewrap" }, h("h3", {}, "Which criterion turns companies away"),
    h("p", { class: "src" }, "Counted over the companies whose criteria were judged. One company can fail more than one."),
    h("table", { class: "counts" }, h("thead", {}, h("tr", {}, ["Criterion", "Passed", "Failed", "Could not be tested"].map((t) => h("th", {}, t)))),
      h("tbody", {}, steps.map((c) => h("tr", {}, h("td", {}, chip(c.kind, c.kind === "hard" ? "ink" : ""), " ", c.label),
        h("td", {}, c.passed), h("td", {}, c.failed), h("td", {}, c.untestable))))));
}

/* Why a lead has no person: not looked for, or looked for and not found (deliver.compute_confidence says the same). */
function nobody(l) {
  const gaps = l.gaps || [];
  return l.status === "undecidable" ? "not looked for, the fit was not established"
    : gaps.includes("names_not_collected") ? "names are not collected"
    : gaps.includes("people_search_failed") ? "the search for one failed" : "nobody publicly identifiable";
}

/* The study of a lead's news failed, or there was none for want of an established fit: nothing is known of its timing,
 * not even that there is no signal. */
const untimed = (l) => (l.gaps || []).includes("timing_not_checked") ? "Timing was not checked: the search for recent news about them did not complete."
  : l.status === "undecidable" ? "No news about them was looked for: the company's fit was not established." : "";

/* What the open registers counted, beside how many of the companies assessed fit (matrix.market_estimate). */
function marketCard(m) {
  if (!m) return null;
  return h("div", { class: "card" }, h("h3", {}, "The market the registers count"),
    h("p", {}, m.summary), m.caveat ? h("p", { class: "src" }, m.caveat) : null);
}

/* The same search again: same website, options, documents and ceilings. What earlier runs delivered is skipped. */
/* "Keep scouting": this finished search again on a schedule. The terms are shown in words before they can be approved,
 * and what is approved is exactly what was shown (watch.py, docs/adr/0025). Kept in state.keep so a refresh of the run
 * view does not throw away what was typed. */
function keepCard(run) {
  // a continuation's own ceilings are what the run before it had left; the server takes the first run's where a field is empty
  const later = !!(run.extras && run.extras.continues), own = run.options || {}, d = state.session.defaults;
  const every = h("select", {}, [[1, "every day"], [7, "every week"], [14, "every 2 weeks"], [30, "every 30 days"]]
    .map(([v, l]) => h("option", { value: v, selected: v === 7 }, l)));
  const number = (value, placeholder) => h("input", { type: "number", step: "any", min: "0", inputmode: "decimal", value: value == null ? "" : value, placeholder });
  const budget = later ? number(null, "as the first run") : number(own.budget_eur != null ? own.budget_eur : d.budget_eur);
  const minutes = later ? number(null, "as the first run") : number(own.max_minutes != null ? own.max_minutes : d.max_minutes);
  const cap = number(null, "a month of runs");
  const terms = h("div", { "aria-live": "polite" });
  const err = errorBox();
  const ask = h("button", { class: "btn small", type: "button" }, "Show the terms");
  const body = (confirm) => ({ run_id: run.id, cadence_days: Number(every.value), budget_eur: num(budget),
    max_minutes: num(minutes), month_cap_eur: num(cap), confirm });
  for (const input of [every, budget, minutes, cap]) input.addEventListener("input", () => mount(terms));
  ask.addEventListener("click", () => submit(ask, err, async () => {
    const shown = body(false);
    try { await api("/api/watches", { method: "POST", body: shown }); }
    catch (e) {
      if (!(e instanceof ApiError && e.code === "confirm_needed")) throw e;
      const yes = h("button", { class: "btn accent small", type: "button" }, "Approve and keep scouting");
      yes.addEventListener("click", () => submit(yes, err, async () => {
        await api("/api/watches", { method: "POST", body: { ...shown, confirm: true } });
        mount(terms, h("p", { class: "src" }, "Saved. It is listed under Standing scouts on the start page."));
      }));
      mount(terms, h("p", {}, e.message), yes);
    }
  }));
  return h("section", { class: "card", "aria-label": "Keep scouting" }, h("h2", {}, "Keep scouting"),
    h("p", { class: "src" }, "This search runs again on a schedule and returns only companies you do not already have."),
    h("div", { class: "grid" }, field("How often", every), field("Budget for one run, €", budget), field("Minutes for one run", minutes),
      field("Ceiling for a month, €", cap)),
    h("div", { class: "actions" }, ask), err, terms);
}

/* What a new search takes from a run's options. A continuation's ceilings are what the run before it had left, so the
 * server sends the first run's for it (null where that run is gone: the service's default). */
function newSearchOptions(run) { return { ...(run.options || {}), ...run.first_ceilings }; }

async function findMore(run, button) {
  button.disabled = true;
  try {
    const ex = run.extras || {};
    let ids = Array.isArray(ex.document_ids) ? ex.document_ids : [];
    if (ids.length) {                               // one deleted since is left out rather than refusing the start
      const here = new Set((await api("/api/documents")).map((d) => d.id));
      ids = ids.filter((id) => here.has(id));
    }
    const body = { website: run.website, options: { ...newSearchOptions(run), include_seen: false }, document_ids: ids,
      strategy: ex.strategy || "auto", refresh: false };
    const { run_id } = await api("/api/runs", { method: "POST", body });
    go("#/run/" + run_id);
  } catch (e) { say(e.message); button.disabled = false; }
}

/* A run that ended early: what a continuation carries over and what it may still spend. Built once per run, so that a
 * re-render (a tab, a late event) does not wipe what was typed. */
function continueCard(run) {
  const c = run.continuation;
  if (!c || !TERMINAL.includes(run.status)) return null;
  if (c.continued_by) return h("div", { class: "notice" }, h("b", {}, "Continued. "), h("a", { href: "#/run/" + c.continued_by }, "Open the run that took this one up"), ".");
  if (state.cont && state.cont.runId === run.id) return state.cont.el;
  const money = h("input", { type: "number", id: "cont-budget", min: "0.01", step: "0.01", value: c.budget_eur > 0 ? c.budget_eur : null });
  const minutes = h("input", { type: "number", id: "cont-minutes", min: "0.1", step: "0.1", value: c.max_minutes > 0 ? c.max_minutes : null });
  const review = h("input", { type: "checkbox", id: "cont-review" });
  const said = (input) => (input.value.trim() ? Number(input.value) : null);
  const button = h("button", { class: "btn small", type: "button", on: { click: async () => {
    button.disabled = true;
    try {
      const body = { budget_eur: said(money), max_minutes: said(minutes), review: review.checked };
      const { run_id } = await api(`/api/runs/${run.id}/continue`, { method: "POST", body });
      go("#/run/" + run_id);
    } catch (e) { say(e.message); button.disabled = false; }
  } } }, "Continue this run");
  const el = h("div", { class: "notice" },
    h("p", {}, h("b", {}, "This run ended early. "),
      `A continuation is a new run that carries over ${plural(c.leads, "lead", "leads")} and ${c.rejected} rejected`
      + (c.candidates ? `, and first reads the ${plural(c.candidates, "company", "companies")} found and not yet read` : "")
      + ". Your own site is not read or planned again."),
    h("p", { class: "src" }, `Known to be left of this run's ceilings: ${eur(c.budget_eur)} and ${c.max_minutes} minutes. Change them to set new ones.`),
    h("p", {}, h("label", { for: "cont-budget" }, "Budget, € "), money, " ", h("label", { for: "cont-minutes" }, "Minutes "), minutes),
    h("label", { class: "check", for: "cont-review" }, review, h("span", {}, "Show me the plan again before searching")),
    button);
  state.cont = { runId: run.id, el };
  return el;
}

/* The companies this workspace remembers and a later search will skip, each with a way back. Built when the tab is
 * opened and kept in state.known, so a live run's refreshes do not reload it under the reader's hand. */
function knownCard() {
  if (state.known && state.known.runId === state.runId) return state.known.el;
  const body = h("div", {}, h("p", { class: "empty" }, "Loading…"));
  const el = h("div", { class: "card" }, h("h3", {}, "Known companies"),
    h("p", { class: "src" }, "Companies you were given, marked or dismissed, in any run and for any website." + (state.session.memory ? " A later search skips them, whichever website it is for, unless you restore them." : "")), body);
  state.known = { runId: state.runId, el };
  const row = (c) => {
    const item = h("div", { class: "claim" }, h("b", {}, c.name || c.company_key), h("span", { class: "src" }, "  " + c.company_key), " ",
      chip(c.state === "snoozed" ? "snoozed until " + c.until : c.state), " ",
      h("button", { class: "btn ghost small", type: "button", "aria-label": "Restore " + (c.name || c.company_key), on: { click: async (e) => {
        const button = e.currentTarget;
        button.disabled = true;
        try {
          await api("/api/memory/forget", { method: "POST", body: { company_key: c.company_key } });
          item.remove();
          say("Restored. A later search may find it again.");
        } catch (err) { say(err.message); button.disabled = false; }
      } } }, "Restore"));
    return item;
  };
  api("/api/memory").then((m) => {
    const skipped = m.companies.filter((c) => c.skipped);
    mount(body, !m.enabled ? h("p", { class: "notice" }, "Company memory is switched off (PHIUTO_MEMORY): no search skips anything.")
      : skipped.length ? skipped.map(row) : h("p", { class: "empty" }, "No company is remembered yet."));
  }).catch((e) => mount(body, h("p", { class: "notice", role: "alert" }, e.message)));
  return el;
}

/* The rules the marks suggest, the ones switched on, and what this run learned (docs/adr/0031). Built when the tab is
 * opened and kept in state.learned, like the known companies; built again once the run ends and has lessons to show. */
function learnedCard() {
  const runId = state.runId, run = state.run, ended = TERMINAL.includes(run.status);
  if (state.learned && state.learned.runId === runId && state.learned.ended === ended) return state.learned.el;
  const rulesBox = h("div", {}, h("p", { class: "empty" }, "Loading…"));
  const lessonsBox = h("div", {});
  const el = h("div", {}, h("div", { class: "card" }, h("h3", {}, "What the scout learned"),
    h("p", { class: "src" }, "Marks that agree are proposed as rules for the website they were made for: here ", h("b", {}, run.website), ". Nothing changes until you switch a rule on, the next search for that website reads the rules that are on, and switching one off undoes it."), rulesBox), lessonsBox);
  state.learned = { runId, ended, el };
  const failed = (box) => (e) => mount(box, h("p", { class: "notice", role: "alert" }, e.message));
  const load = () => api("/api/rules?run_id=" + encodeURIComponent(runId)).then((r) => mount(rulesBox, ruleList(r, load))).catch(failed(rulesBox));
  load();
  if (ended) api(`/api/runs/${runId}/lessons`).then((l) => mount(lessonsBox, lessonsCard(l, run))).catch(failed(lessonsBox));
  return el;
}

/* What a rule would have done to past results: counted when it was proposed, and for one that is on, counted again as
 * marks arrive. The companies the seller marked well are named: they are what the rule would cost. */
function rulePreview(rule) {
  const p = rule.preview || {};
  if (rule.kind === "competitor") return [h("p", { class: "src" }, "Leaves that company out, and tells the next search who you compete with.")];
  const effect = rule.kind === "lookalike_seed" ? `${p.affected} of ${p.companies} past companies are like these: you marked ${p.marked_good_count} well and ${p.marked_bad_count} as wrong.`
    : rule.kind === "persona_title" ? `At ${p.affected} of ${p.companies} past companies it concerns the contact that was chosen.`
    : `It would have turned away ${p.affected} of ${p.companies} past companies, ${p.marked_bad_count} of them marked by you as wrong.`;
  return [h("p", {}, effect),
    p.marked_good_count && rule.kind !== "lookalike_seed" ? h("p", { class: "notice", role: "alert" }, h("b", {}, "Careful. "),
      `It would also have touched ${plural(p.marked_good_count, "company", "companies")} you marked well: `,
      (p.marked_good || []).map((g) => g.company + " (" + g.mark + ")").join(", ")) : null,
    p.too_few ? h("p", { class: "src" }, `Too few to tell how often it would be right: ${plural(p.judged, "marked company", "marked companies")} so far.`) : null];
}

function ruleList(data, reload) {
  if (!data.enabled) return h("p", { class: "notice" }, "Learned rules are switched off (PHIUTO_RULES): nothing is proposed or applied.");
  if (!data.rules.length) return h("p", { class: "empty" }, "No rule yet. One is proposed once several companies are marked the same way.");
  const act = (rule, action, said) => async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    try { await api("/api/rules/" + action, { method: "POST", body: { id: rule.id } }); say(said); await reload(); }
    catch (err) { say(err.message); button.disabled = false; }
  };
  const press = (label, rule, action, said, attrs) => h("button", Object.assign({ class: "btn ghost small", type: "button",
    id: `rule-${action}-${rule.id}`, on: { click: act(rule, action, said) } }, attrs), label);
  const marked = (m) => (m.company || "a company") + " (" + (BAD_FIT_REASONS[m.reason] || m.mark.replace(/_/g, " ")) + ")";
  const row = (rule) => h("div", { class: "claim" }, h("b", {}, rule.sentence),
    rule.site ? null : h("p", { class: "src" }, "For every website: it was made before rules were kept apart by website."),
    rule.evidence.length ? h("p", { class: "src" }, "From your marks: " + rule.evidence.map(marked).join(", ")) : null,
    rulePreview(rule),
    rule.state === "proposed" ? h("p", {},
      press("Switch on", rule, "activate", "Switched on. The next search applies it.", {}), " ",
      press("Dismiss", rule, "dismiss", "Dismissed. It will not be proposed again.", {}))
    : h("p", {}, press(rule.state === "active" ? "On" : "Off", rule, rule.state === "active" ? "retire" : "activate",
      rule.state === "active" ? "Switched off." : "Switched on.", { role: "switch", "aria-checked": String(rule.state === "active"), "aria-label": rule.sentence })));
  return [["proposed", "Proposed"], ["active", "Switched on"], ["retired", "Set aside"]].map(([wanted, title]) => {
    const rows = data.rules.filter((r) => r.state === wanted);
    return rows.length ? [h("h4", {}, title), rows.map(row)] : null;
  });
}

function lessonsCard(l, run) {
  const criterion = (id) => (((run.goal && run.goal.criteria) || []).find((c) => c.id === id) || {}).text || id;
  return h("div", { class: "card" }, h("h3", {}, "What this run learned"), h("ul", { class: "clean" },
    h("li", {}, plural(l.known_skipped, "company you already know was", "companies you already know were") + " skipped."),
    l.rules.length ? l.rules.map((r) => h("li", {}, "Rule applied: " + r.sentence + (r.skipped ? ` It turned away ${r.skipped}.` : "")))
      : h("li", {}, "No rule was switched on for this run."),
    l.criteria.map((c) => h("li", {}, plural(c.rejected, "company", "companies") + " failed: " + criterion(c.id))),
    l.sources.map((s) => h("li", {}, `From ${s.origin.replace(/_/g, " ")}: ${s.delivered} delivered` + (s.went_well ? `, ${s.went_well} of them you took further.` : ".")))));
}

/* The marks of one lead: one is current, and pressing it again takes it back. "bad_fit" also asks why, from the
 * engine's closed list; answering is optional. */
function outcomeControls(run, l) {
  const url = `/api/runs/${run.id}/leads/${l.id}/outcome`;
  const why = h("select", { id: "why-" + l.id }, h("option", { value: "" }, "No reason given"),
    Object.entries(BAD_FIT_REASONS).map(([code, text]) => h("option", { value: code }, text)));
  why.value = (run.outcome_reasons || {})[l.id] || "";
  const whyRow = h("label", { class: "f inline why", for: "why-" + l.id, hidden: run.outcomes[l.id] !== "bad_fit" }, "Why is it a bad fit?", why);
  const remember = (mark, reason) => {
    for (const r of [run, state.run]) {
      if (!r || r.id !== run.id || !r.outcomes) continue;
      if (mark) r.outcomes[l.id] = mark; else delete r.outcomes[l.id];
      r.outcome_reasons = { ...r.outcome_reasons, [l.id]: reason || "" };
    }
  };
  why.addEventListener("change", () => {
    const reason = why.value;
    api(url, { method: "POST", body: { mark: "bad_fit", reason } })
      .then(() => { remember("bad_fit", reason); say("Reason saved."); }).catch((e) => say(e.message));
  });
  const buttons = state.session.outcome_marks.map((m) => h("button", { class: "btn ghost small", type: "button", "aria-pressed": String(run.outcomes[l.id] === m), on: { click: async (e) => {
    const pressed = e.currentTarget, off = pressed.getAttribute("aria-pressed") === "true";
    try {
      await api(url, off ? { method: "DELETE" } : { method: "POST", body: { mark: m } });
      remember(off ? "" : m);
      // in place: rebuilding the sheet would reset its scroll and move the keyboard to Close
      for (const b of pressed.parentNode.querySelectorAll("button")) b.setAttribute("aria-pressed", String(!off && b === pressed));
      why.value = "";
      whyRow.hidden = off || m !== "bad_fit";
      say(off ? "Took back " + m + "." : "Marked " + m + ".");
    }
    catch (err) { say(err.message); }
  } } }, m));
  return [h("div", { class: "marks" }, buttons), whyRow];
}

/* Built once per run and kept in state.erase, like the review pause: a refresh (a live run refreshes
 * on its events) must not empty what the seller is typing. */
function eraseCard() {
  if (state.erase && state.erase.runId === state.runId) return state.erase.el;
  const name = h("input", { type: "text", id: "erase-name", placeholder: "First name Last name", autocomplete: "off", maxlength: 200 });
  const dom = h("input", { type: "text", id: "erase-domain", placeholder: "company-domain.se", autocomplete: "off", maxlength: 300 });
  const out = h("p", { class: "src", role: "status" });
  const btn = h("button", { class: "btn ghost small", type: "button" }, "Erase");
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    mount(out);
    try {
      const r = await api("/api/erase", { method: "POST", body: { name: name.value, domain: dom.value } });
      const words = name.value.trim().split(/\s+/).length;
      if (!r.searches_going) name.value = dom.value = "";     // kept, to erase again once that search has ended
      // whatever else changed is counted beside the runs (Store.erase_person_report)
      const others = ["payloads_purged", "versions_rewritten", "events_rewritten", "sources_blanked", "feature_rows",
        "assessments_purged", "profiles_rewritten"].reduce((sum, key) => sum + (r[key] || 0), 0);
      const nothing = !r.runs_rewritten && !others;
      const rewritten = nothing ? "Nothing stored here had this name in it."
        : `${plural(r.runs_rewritten || 0, "stored run was", "stored runs were")} rewritten`
          + (others ? `, and ${plural(others, "other record was", "other records were")} changed or removed.` : ".");
      // "Erased." must never be said, through the seller to the person who asked, of something that has not finished, nor of
      // a name with a title or a company beside it, which cannot be told from a name and finds nobody
      const said = r.searches_going
        ? `Not finished: a search started outside this server (the command line or a timer) is still going and may write the name back. Erase again when it has ended. So far: ${rewritten}`
        : nothing ? `${rewritten} No later search will collect them under it.` + (words > 2 ? " If a title or a company stands beside the name, erase the name alone as well." : "")
          : `Erased. ${rewritten}`;
      out.textContent = said; say(said);
      refresh().catch(() => {});
    }
    catch (e) { out.textContent = e.message; }
    finally { btn.disabled = false; }
  });
  const el = h("div", { class: "card" }, h("h3", {}, "Erase a person"),
    h("p", { class: "src" }, "One step: removes every stored value about them across all runs of this workspace, and blocks them from being collected again in every workspace on this server."),
    h("div", { class: "grid" }, field("Full name", name), field("Their company's domain", dom)), h("p", {}, btn), out);
  state.erase = { runId: state.runId, el };
  return el;
}

/* ── the dossier (identity/14 §8.1) ───────────────────────────────────────── */
/* A line that came from the playbook is shown as such: the seller can tell it from a fact about
 * the lead. */
function labelled(text) {
  if (text.startsWith(PLAYBOOK_MATCH)) return h("li", {}, chip("playbook", "ink"), " ", "Matches your playbook segment: ", h("b", {}, text.slice(PLAYBOOK_MATCH.length)));
  if (text.startsWith(PLAYBOOK_FACT)) return h("li", {}, chip("from your playbook", "ink"), " ", text.slice(PLAYBOOK_FACT.length));
  return h("li", {}, text);
}
const labelledList = (items) => (items && items.length ? h("ul", { class: "clean" }, items.map(labelled)) : h("p", { class: "src" }, "None recorded."));

/* The person's public profile as a SEARCH RESULT showed it (models.Person.profile_url): a link for
 * the seller to open, never a verified fact and never a contact route. */
function profileLink(p) {
  if (!p || !p.profile_url || !/^https?:\/\//i.test(p.profile_url)) return null;
  const name = /(^|\.)linkedin\.com$/i.test(host(p.profile_url)) ? "LinkedIn" : host(p.profile_url);
  const origin = (p.evidence || [])[0];
  const provider = origin && origin.source_kind === "broker";     // a people-data provider gave it, not a search result
  return h("p", { class: "src profile" }, link(p.profile_url, name), provider ? ", reported by a people-data provider, not opened or verified" : ", seen in a search result, not opened or verified");
}

/* The check on Google Maps (docs/adr/0022), offered only where the server says it is on. A section of its own, never
 * part of the lead's evidence, and no map in it: what Google answers is drawn here and kept nowhere — not in the run, the
 * lead or an export — so closing the dossier forgets it. */
function mapsCheck(l, run) {
  if (!state.session.maps_check) return null;
  const path = `/api/runs/${run.id}/leads/${l.id}/maps-check`;
  const out = h("div", { "aria-live": "polite" });
  const press = async (button, method, show) => {
    button.disabled = true;
    try { mount(out, show(await api(path, { method }))); }
    catch (err) { mount(out, h("p", {}, err.message)); }
    button.disabled = false;
  };
  const answer = (a) => {
    if (!a.found) return h("p", {}, "Google Maps names no place for this company's name and town.");
    const g = a.google, brand = h("span", {}, "Google Maps");
    brand.setAttribute("translate", "no");                    // Google's name is never translated
    return [
      h("p", { class: "src" }, "A possible match, not verified: Google's first hit for the company's name and town. Fetched live just now and not stored."),
      h("div", { class: "gmaps" },
        h("dl", { class: "kv" }, h("dt", {}, "Name"), h("dd", {}, g.name), h("dt", {}, "Business status"), h("dd", {}, g.business_status || "not stated")),
        g.maps_uri ? h("p", {}, link(g.maps_uri, "Open the listing")) : null,
        h("p", { class: "gmaps-by" }, brand, g.attributions.map(([provider, uri]) => [" · ", link(uri, provider)]))),
      h("button", { class: "btn ghost small", type: "button", on: { click: (e) => press(e.currentTarget, "DELETE",
        () => h("p", {}, "The link to that place was removed.")) } }, "Not this company? Remove the link"),
    ];
  };
  return h("section", { class: "card maps" }, h("h3", {}, "Google Maps check"),
    h("p", { class: "src" }, "Sends this company's name and town to Google. Of the answer, Phiuto keeps the place ID and nothing else."),
    h("button", { class: "btn ghost small", type: "button", on: { click: (e) => press(e.currentTarget, "POST", answer) } }, "Check on Google Maps"),
    out,
    h("p", { class: "src" }, "This application includes Google Maps features and content. Their use is subject to the current ",
      link("https://maps.google.com/help/terms_maps/", "Google Maps End User Additional Terms of Service"), " and the ",
      link("https://policies.google.com/privacy", "Google Privacy Policy"), "."));
}

// where the company came from — a register, an open map, a search, a list page — and that source's licence
function whereFrom(c) {
  if (!c.source_name && !c.licence) return null;
  return h("p", { class: "src" }, "Where from: ", c.source_url ? link(c.source_url, c.source_name || host(c.source_url)) : c.source_name,
    c.licence ? " · " + c.licence : "");
}

function openDossier(l, opener) {
  const c = l.confidence, run = state.run;
  const [sLabel, sKind] = STATUS[l.status] || [l.status, ""];
  const [rLabel, rKind] = l.routing ? ROUTE[l.routing.route] || ["", ""] : ["", ""];
  const limit = (c.limited_by || "").startsWith("company") ? "fit" : (c.limited_by || "").startsWith("timing") ? "timing" : "person";
  const dial = (key, label, val, note) => h("div", { class: "dial" + (key === limit ? " limit" : "") + (val < 0.6 ? " low" : "") }, h("span", {}, label),
    h("span", { class: "meter" }, h("i", { style: { width: pct(val) } })), h("b", {}, pct(val)), h("span", {}, note));
  const route = l.person && l.person.contact_route;
  const mark = run.outcomes[l.id];
  const back = opener || document.activeElement;
  const close = () => {
    $drawer.hidden = true; mount($drawer); document.removeEventListener("keydown", onKey); state.drawerClose = null;
    // the row that opened it may have been rebuilt by a refresh meanwhile: find it again by its id
    const to = back && document.contains(back) ? back : back && back.id ? document.getElementById(back.id) : null;
    if (to) to.focus();
  };
  const onKey = (e) => {
    if (e.key === "Escape") close();
    else if (e.key === "Tab") {           // keep the keyboard inside the dialog while it is open
      const f = Array.from(sheet.querySelectorAll("a[href],button,input,select,textarea,[tabindex='0']")).filter((x) => !x.disabled && x.offsetParent !== null);
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    }
  };
  if (typeof state.drawerClose === "function") { document.removeEventListener("keydown", state.drawerKey); }
  document.addEventListener("keydown", onKey);
  state.drawerClose = close; state.drawerKey = onKey;
  const sec = (title, ...body) => h("section", { class: "card" }, h("h3", {}, title), body);

  const sheet = h("div", { class: "sheet" },
    h("div", { class: "sheet-bar" }, h("span", {}, "Lead dossier"), h("button", { class: "btn ghost small close", type: "button", on: { click: close } }, "Close")),
    h("div", { class: "dossier-head" }, h("h2", { id: "dossier-title" }, l.company.name), h("div", { class: "src byline" }, link(l.company.website, host(l.company.website)),
      l.company.orgnr ? h("span", {}, "org.nr ", h("code", {}, l.company.orgnr)) : null, l.company.employees ? h("span", {}, l.company.employees + " employees") : null),
      h("p", {}, l.company.description),
      whereFrom(l.company),
      h("div", { class: "who" }, l.person ? [h("b", {}, l.person.name), ", " + l.person.title] : h("em", {}, "No person: " + nobody(l) + ".")),
      profileLink(l.person),
      h("p", {}, h("b", {}, "Contact route: "), route ? [route.value, " ", route.evidence && route.evidence.source_kind === "broker" ? chip("reported by a data provider, not published", "warn") : chip("published by the employer", "ok")] : [h("em", {}, "not published"), " — never guessed. ", l.company_route ? ["Fallback: ", l.company_route.kind === "email" ? l.company_route.value : link(l.company_route.value, "their contact page")] : ""]),
      h("p", {}, chip(sLabel, sKind), " ", rLabel ? chip(rLabel, rKind) : "", " ", l.routing && !l.routing.automation_allowed ? chip("below the automation floor, human only", "warn") : "", fromEarlier(run, l)),
      l.routing ? h("p", {}, l.routing.reason) : null),
    h("div", { class: "dials" }, dial("fit", "Company fit", c.company_fit, "does it meet the criteria?"), dial("person", "Person identification", c.person_identification, "right person, that role, now?"), dial("timing", "Timing", c.timing, "a live reason to call?")),
    h("p", { class: "src" }, h("b", {}, pct(c.headline) + ", limited by " + c.limited_by + ". "), "The headline is the weakest critical dial, never an average. Every number is computed from corroboration, source and recency; no model produced it."),
    sec("Why this lead", labelledList(l.why)),
    sec("Why not, and what is uncertain", list(l.why_not), c.basis.length ? h("div", { class: "src" }, c.basis.join(" ")) : null),
    l.approach ? sec("Recommended approach", h("dl", { class: "kv" }, h("dt", {}, "Channel"), h("dd", {}, l.approach.channel), h("dt", {}, "Angle"), h("dd", {}, l.approach.angle)),
      h("div", { class: "opener" }, l.approach.opener),
      h("button", { class: "btn ghost small", type: "button", on: { click: (e) => navigator.clipboard.writeText(l.approach.opener).then(() => { e.target.textContent = "Copied"; }, () => say("The browser refused the clipboard. Select the draft and copy it.")) } }, "Copy the draft"),
      h("span", { class: "src" }, "  A draft for you to rewrite. Phiuto never sends anything."),
      h("h4", {}, "Why it could work"), list(l.approach.success_factors),
      h("h4", {}, "Why it might not"), list(l.approach.risk_factors),
      h("h4", {}, "Facts worth raising"), labelledList(l.approach.facts_to_mention),
      l.approach.avoid.length ? [h("h4", {}, "Avoid"), list(l.approach.avoid)] : null) : null,
    sec("Timing", l.signals.length ? l.signals.map((s, i) => h("div", { class: "claim" }, chip(s.strength_label, s.strength_label === "strong" ? (i === 0 && s.verified ? "signal" : "ink") : ""), " ", s.verified ? "" : chip("unverified", "warn"), " ", s.summary,
      h("span", { class: "src" }, s.date ? "  " + s.date + (s.age_days != null ? ` (${s.age_days} days ago)` : "") : "  undated"), evidence(s.evidence))) : h("p", {}, untimed(l) || "No dated buying signal was found. That is unknown timing, not bad timing.")),
    sec("Competitive position", l.competitor_view.length ? l.competitor_view.map((v) => h("div", { class: "claim" }, h("b", {}, v.competitor), ": " + v.basis + " ", chip(v.confidence + " confidence"), v.angle ? h("p", {}, h("b", {}, "Your angle: "), v.angle) : null, evidence(v.evidence))) : h("p", {}, l.status === "undecidable" ? "Not looked for: the company's fit was not established." : "None of your named competitors shows up in their public footprint.")),
    l.buying_group.length ? sec("Buying group", l.buying_group.map((p) => {
      const ev = evidence(p.evidence);        // every Person is grounded: its source, shown as the person's own is
      return h("div", { class: "claim" }, h("b", {}, p.name), ", " + p.title + " ", chip(rel(p.relation)), profileLink(p), ev,
        h("p", { class: "src" }, !ev.length ? "No source was stored with this person." : p.corroborated ? "Corroborated by a second, independent source." : (p.evidence[0] && p.evidence[0].source_kind === "broker") ? "Single source: a people-data provider. No page names this person — confirm the role." : "Single source. The role is as current as that page."));
    })) : null,
    sec("Criteria", l.criteria.map((k) => h("div", { class: "claim" }, chip(k.verdict, k.verdict === "pass" ? "ok" : k.verdict === "fail" ? "accent" : "warn"), " ", k.text, h("div", { class: "src" }, k.reason), evidence(k.evidence)))),
    l.raise_confidence.length ? sec("What would raise confidence", list(l.raise_confidence)) : null,
    l.person ? sec("Provenance for the person", evidence(l.person.evidence), h("p", { class: "src" }, l.person.corroborated ? "Corroborated by a second, independent source." : l.person.evidence[0] && l.person.evidence[0].source_kind === "broker" ? "Single source: a people-data provider. No page names this person — confirm the role." : "Single source. The role is as current as that page.")) : null,
    mapsCheck(l, run),
    // a mark is kept with the company's facts, and tells the next search not to deliver the company again (ADR-0024)
    sec("What happened?", h("p", { class: "src" }, "One click, and a second takes it back. Recorded for your own tracking, and included in this run's JSON export and in “Download everything”. " + (state.session.memory ? "Later searches skip a company you were given or marked (see Known companies). " : "Company memory is off (PHIUTO_MEMORY), so a later search may deliver this company again. ") + "Marks that agree may be proposed as a rule (see Learned), which changes nothing until you switch it on." + (state.session.history ? " A bad fit also counts against the source that found the company, so later searches for this website may ask others first." : "")),
      outcomeControls(run, l)));
  $drawer.setAttribute("aria-labelledby", "dossier-title");
  $drawer.removeAttribute("aria-label");
  mount($drawer, sheet);
  $drawer.hidden = false;
  $drawer.onclick = (e) => { if (e.target === $drawer) close(); };
  sheet.querySelector(".close").focus();
}
