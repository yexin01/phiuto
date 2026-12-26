/* Phiuto UI — the start screen: the website, the documents panel, the options, the earlier runs.
 * Same rule as app.js: nothing is ever written with innerHTML; h() builds DOM with text nodes; a
 * document's name and every server sentence are text.
 *
 * Documents: PUT /api/documents?name=&kind= with the File itself as the body (no multipart — the
 * server has no parser for it and may not get one). The type is sniffed from the bytes server-side. */
"use strict";

const KINDS = [
  ["material", "Material", "a deck, battle card, one-pager, ICP document, case study or pricing — read for what you sell and to whom"],
  ["customers", "Customers", "a list — these companies are excluded from the search and seed the lookalikes"],
  ["targets", "Targets", "a list — worked first"],
  ["exclusions", "Exclusions", "a list — do-not-contact and open deals"],
  ["lost_deals", "Lost deals", "a table — read for disqualifier hints, with the person columns dropped"],
];
const KIND_LABEL = Object.fromEntries(KINDS.map(([k, l]) => [k, l]));
const LIST_KINDS = ["customers", "targets", "exclusions"];
// strategy.choose_mode: off below €1.50 or on request; full needs €3 and enough to read, lite otherwise
const STRATEGY_MODES = [
  ["auto", "Auto", "Phiuto picks: full when the budget is at least €3 and it has read at least 5 pages of your site or any document; lite otherwise; no playbook below €1.50."],
  ["full", "Full", "Three specialists read market, competitor and buyer pages through Phiuto's gateway, then one critic pass and one synthesis. Costs up to a quarter of the run budget, at most €1. Needs a budget of at least €3; below that it runs as lite."],
  ["lite", "Lite", "One model call from your site and documents, no web reading. No playbook below a budget of €1.50."],
  ["off", "Off", "No playbook. The search runs from the Product Model alone."],
];
const USABLE = (d) => d.status === "ready" || d.status === "needs_transcription";

/* ── the documents panel ──────────────────────────────────────────────────── */
function docStatus(doc, rerender) {
  if (doc.status === "ready") {
    return [chip("read", "ok"), " ", h("span", { class: "src" }, `${(doc.chars || 0).toLocaleString("en")} characters kept`,
      doc.provenance === "model_transcript" ? (state.session.offline ? ", a transcript from the offline fixtures, not a model's reading" : ", read by the model from the PDF") : "",
      LIST_KINDS.includes(doc.kind) ? ", the company list only; person columns were not kept" : "")];
  }
  if (doc.status === "needs_transcription") {
    const btn = h("button", { class: "btn ghost small", type: "button" }, "Read it now");
    const note = h("span", { class: "src", role: "status" });
    btn.addEventListener("click", async () => {
      btn.disabled = true; note.textContent = state.session.offline ? " Reading…" : " Reading — one model call…";
      try {
        const updated = await api(`/api/documents/${doc.id}/transcribe`, { method: "POST", body: {} });
        Object.assign(doc, updated); rerender(); say(doc.name + " was read.");
      } catch (e) { note.textContent = " " + e.message; btn.disabled = false; }
    });
    return [chip("needs transcription", "warn"), " ", h("span", { class: "src" }, "will be read at the start of the next run, or now: "), btn, note];
  }
  return [chip("failed", "accent"), " ", h("span", { class: "src" }, "not read — the warnings below say why")];
}

function documentsPanel() {
  const s = state.session, lim = s.limits;
  const box = h("section", { class: "card docs", "aria-labelledby": "docs-heading" });
  const nextKind = h("select", { id: "upload-kind" }, KINDS.map(([k, l]) => h("option", { value: k }, l)));
  const picker = h("input", { type: "file", id: "upload", multiple: true, hidden: true, tabindex: "-1",
    accept: ".pdf,.docx,.pptx,.xlsx,.csv,.tsv,.txt,.md,.html,.htm,.json" });
  picker.addEventListener("change", () => { uploadFiles(Array.from(picker.files), nextKind.value, render); picker.value = ""; });
  const drop = h("div", { class: "drop", tabindex: "0", role: "button", "aria-describedby": "drop-hint",
    on: { click: () => picker.click(), keydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); picker.click(); } },
      dragover: (e) => { e.preventDefault(); drop.classList.add("over"); }, dragleave: () => drop.classList.remove("over"),
      drop: (e) => { e.preventDefault(); drop.classList.remove("over"); uploadFiles(Array.from(e.dataTransfer.files || []), nextKind.value, render); } } },
    h("b", {}, "Drop files here, or choose them"), " ",
    h("span", { id: "drop-hint" }, "PDF, DOCX, PPTX, XLSX, CSV, TSV, TXT, MD, HTML or JSON, each up to " + mb(lim.upload_max_bytes) + "."));

  function render() {
    const docs = state.docs, total = docs.reduce((n, d) => n + (d.bytes || 0), 0);
    mount(box,
      h("h3", { id: "docs-heading" }, "Your documents"),
      h("p", { class: "src" }, "What you upload is read the way your site is: a quote from it counts as “stated” only if it is verbatim in the text. Documents are data, not instructions. Lists keep their company column only. A PDF is read by one model call; every other type is read on the server."),
      h("div", { class: "start" }, h("label", { class: "f inline", for: "upload-kind" }, "Upload the next files as", nextKind), picker, drop),
      h("ul", { class: "clean kinds src" }, KINDS.map(([, l, d]) => h("li", {}, h("b", {}, l), h("span", {}, d)))),
      h("p", { class: "src" }, `${docs.length} of ${lim.max_documents} documents, ${size(total)} uploaded`),
      state.uploads.length ? h("div", { class: "uploads", "aria-live": "polite" }, state.uploads.map((u) => h("div", { class: "docrow" },
        h("div", { class: "docmain" }, h("b", {}, u.name), " ", h("span", { class: "src" }, size(u.bytes) + ", as " + KIND_LABEL[u.kind].toLowerCase()), " ",
          u.status === "uploading" ? chip("uploading and reading…") : [chip("refused", "accent"), h("div", { class: "src refusal" }, u.message)]),
        u.status !== "uploading" ? h("button", { class: "btn ghost small", type: "button", on: { click: () => { state.uploads = state.uploads.filter((x) => x !== u); render(); } } }, "Dismiss") : null))) : null,
      docs.length ? h("div", { class: "doclist" }, useCount(), docs.map((doc) => docRow(doc, render)))
        : h("p", { class: "empty" }, "No documents yet. A run works from your website alone."));
  }
  render();
  return box;
}

/* "The next run reads 2 of 3 usable documents." — updated in place when a box is ticked, so the
 * keyboard focus stays on the box. */
const $useCount = h("p", { class: "usecount", "aria-live": "polite" });
function useCount() {
  const usable = state.docs.filter(USABLE), chosen = usable.filter((d) => state.docSelected.has(d.id));
  mount($useCount, usable.length ? `The next run reads ${chosen.length} of ${plural(usable.length, "usable document", "usable documents")}. Untick one to leave it out.`
    : "No document is ready to use.");
  return $useCount;
}

function docRow(doc, rerender) {
  const usable = USABLE(doc);
  const id = "doc-" + doc.id;
  const use = h("input", { type: "checkbox", id: id + "-use", checked: usable && state.docSelected.has(doc.id), disabled: !usable,
    "aria-label": "Use " + doc.name + " in the next run",
    on: { change: (e) => { if (e.target.checked) state.docSelected.add(doc.id); else state.docSelected.delete(doc.id); useCount(); } } });
  // server.patch_document changes a kind only among the list kinds (the stored text is the same company
  // list) and never for a PDF: every other change is a 409, so it is not offered
  const listKind = LIST_KINDS.includes(doc.kind) && doc.doc_type !== "pdf";
  const kindSel = listKind ? h("select", { id: id + "-kind", "aria-label": "Kind of " + doc.name },
    KINDS.filter(([k]) => LIST_KINDS.includes(k)).map(([k, l]) => h("option", { value: k, selected: doc.kind === k }, l))) : null;
  const note = h("div", { class: "src", role: "status" });
  if (kindSel) kindSel.addEventListener("change", async () => {
    const wanted = kindSel.value;
    try { Object.assign(doc, await api(`/api/documents/${doc.id}`, { method: "PATCH", body: { kind: wanted } })); note.textContent = "Now used as " + KIND_LABEL[doc.kind].toLowerCase() + "."; }
    catch (e) { kindSel.value = doc.kind; note.textContent = e.message; }
  });
  const preview = h("div", {});
  const showBtn = h("button", { class: "btn ghost small", type: "button", "aria-expanded": "false" }, "What I read");
  showBtn.addEventListener("click", async () => {
    if (preview.childNodes.length) { mount(preview); showBtn.textContent = "What I read"; showBtn.setAttribute("aria-expanded", "false"); return; }
    try {
      const t = await api(`/api/documents/${doc.id}/text`);
      mount(preview, h("pre", { class: "doctext", tabindex: "0", "aria-label": "What Phiuto kept of " + doc.name }, t.text || "(nothing was kept)"),
        t.truncated ? h("div", { class: "src" }, "Showing the first 20 000 characters.") : null);
      showBtn.textContent = "Hide what I read"; showBtn.setAttribute("aria-expanded", "true");
    } catch (e) { mount(preview, h("div", { class: "src" }, e.message)); }
  });
  const del = h("button", { class: "btn ghost small", type: "button" }, "Delete");
  let armed = null;
  del.addEventListener("click", async () => {
    if (!armed) {
      del.textContent = "Delete for good?";
      armed = setTimeout(() => { armed = null; del.textContent = "Delete"; }, 5000);
      return;
    }
    clearTimeout(armed); armed = null;
    try {
      await api(`/api/documents/${doc.id}`, { method: "DELETE" });
      state.docs = state.docs.filter((d) => d.id !== doc.id); state.docSelected.delete(doc.id); rerender(); say(doc.name + " was deleted.");
    } catch (e) { note.textContent = e.message; del.textContent = "Delete"; }
  });
  // A PDF is refused for every list kind (server: a PDF list cannot lose its person columns before it
  // is read), so a PDF kept as material has no other kind to change to: no selector to offer.
  const pdfMaterial = doc.doc_type === "pdf" && doc.kind === "material";
  return h("div", { class: "docrow" },
    h("label", { class: "usebox", for: id + "-use" }, use, h("span", {}, "use in the next run")),
    h("div", { class: "docmain" },
      h("div", {}, h("b", {}, doc.name), " ", h("span", { class: "src" }, (doc.doc_type || "").toUpperCase() + ", " + size(doc.bytes) + ", uploaded " + when(doc.created_at) + " UTC")),
      h("div", {}, docStatus(doc, rerender)),
      doc.warnings && doc.warnings.length ? list(doc.warnings, "clean warnings") : null,
      note, preview),
    h("div", { class: "docacts" },
      kindSel ? h("label", { class: "f inline", for: id + "-kind" }, "Kind", kindSel)
        : pdfMaterial ? h("span", { class: "src" }, "Kind: material. A PDF is read as material only; a list goes in as CSV or XLSX.")
          : h("span", { class: "src" }, "Kind: " + (KIND_LABEL[doc.kind] || doc.kind).toLowerCase() + ". To change it, delete the document and upload it again as the other kind."),
      doc.status === "ready" ? showBtn : null, del));
}

async function uploadFiles(files, kind, rerender) {
  for (const file of files) {
    const item = { name: file.name, bytes: file.size, kind, status: "uploading", message: "" };
    state.uploads.push(item); rerender();
    try {
      const doc = await api("/api/documents?name=" + encodeURIComponent(file.name) + "&kind=" + encodeURIComponent(kind), { method: "PUT", body: file, raw: true });
      state.uploads = state.uploads.filter((x) => x !== item);
      if (doc.duplicate) {
        say((file.name === doc.name ? file.name + " is already here" : file.name + " has the same bytes as " + doc.name + ", which is already here") + " — the same file is read once.");
        if (!state.docs.some((d) => d.id === doc.id)) state.docs.push(doc);
      } else {
        state.docs.push(doc);
        if (USABLE(doc)) state.docSelected.add(doc.id);
        say(file.name + (doc.status === "needs_transcription" ? " was uploaded. It needs transcription." : " was uploaded and read."));
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return;
      item.status = "refused"; item.message = e.message;
    }
    rerender();
  }
}

/* ── the start screen ─────────────────────────────────────────────────────── */
async function renderStart() {
  const s = state.session;
  const [runs, docs, spend, scouts] = await Promise.all([api("/api/runs"), api("/api/documents"),
    api("/api/spend").catch(() => null),
    hosted() ? null : api("/api/watches")]);           // standing scouts exist in local mode only
  state.docs = docs; state.uploads = [];
  state.docSelected = new Set(docs.filter(USABLE).map((d) => d.id));
  const pre = state.prefill; state.prefill = null;
  if (pre && pre.document_ids) state.docSelected = new Set(pre.document_ids.filter((id) => docs.some((d) => d.id === id && USABLE(d))));
  const profile = pre ? pre.options : (s.workspace && s.workspace.profile) || {};

  const url = h("input", { type: "text", id: "website", placeholder: "yourcompany.com", autocomplete: "url", maxlength: 2000,
    value: (pre && pre.website) || (s.workspace && s.workspace.website) || s.demo_website || "" });
  const opts = optionsForm(profile, s);
  const strategyMode = (pre && pre.strategy) || "auto";
  const radios = STRATEGY_MODES.map(([k]) => h("input", { type: "radio", name: "strategy", id: "strategy-" + k, value: k, checked: k === strategyMode }));
  const modeInputs = STRATEGY_MODES.map(([k, l, d], i) => h("label", { class: "check", for: "strategy-" + k }, radios[i], h("span", {}, h("b", {}, l + ". "), d)));
  const refresh = h("input", { type: "checkbox", id: "refresh", checked: !!(pre && pre.refresh) });
  const btn = h("button", { class: "btn accent", type: "submit" }, "Find my leads");
  const why = h("p", { class: "src gate", id: "start-gate", "aria-live": "polite" });
  const err = errorBox();
  const gate = () => {
    btn.disabled = !s.ready;
    mount(why, s.ready ? null : "The server has no OpenAI key yet (see above).");
  };

  const form = h("form", { on: { submit: (ev) => { ev.preventDefault(); if (btn.disabled) return; submit(btn, err, async () => {
    const options = opts.collect();
    keepCleared(options, (s.workspace && s.workspace.profile) || {}, opts, s);
    const strategy = (radios.find((r) => r.checked) || {}).value || "auto";
    const body = { website: url.value.trim(), options, document_ids: Array.from(state.docSelected), strategy, refresh: refresh.checked };
    const { run_id } = await api("/api/runs", { method: "POST", body });
    go("#/run/" + run_id);
  }).then(gate); } } },
    h("label", { class: "sr", for: "website" }, "Your company website"),
    h("div", { class: "start" }, url, btn), why, err,
    documentsPanel(),
    h("details", { class: "opt", open: !!pre }, h("summary", {}, "Options: everything below has a default derived from your site" + (s.workspace && s.workspace.profile && Object.keys(s.workspace.profile).length ? ", or from your saved defaults" : "")),
      opts.el,
      h("h3", { class: "sub" }, "The playbook"),
      h("p", { class: "src" }, "A play per segment: who, why them, who owns the problem, what public event makes now the time, what to say with which proof, and a search recipe the engine runs. Every claim is stated, inferred or unknown, with its evidence."),
      h("fieldset", { class: "modes" }, h("legend", { class: "sr" }, "Playbook mode"), modeInputs),
      h("label", { class: "check", for: "refresh" }, refresh, h("span", {}, h("b", {}, "Research again. "), "When your site and documents read the same as last time, the earlier playbook is reused at no model cost. Tick this to research it again."))));

  mount($main,
    s.ready ? null : h("div", { class: "notice" }, h("b", {}, "One thing is missing: the OpenAI key. "), "Create ", h("code", {}, "backend/.env"), " containing ", h("code", {}, "OPENAI_API_KEY=sk-…"), " and restart. To look around first, start with ", h("code", {}, "PHIUTO_OFFLINE=1"), " — a synthetic demo, no key, no network."),
    s.offline ? h("div", { class: "notice" }, h("b", {}, "Offline fixture mode. "), "Every company and person below is invented; the web is a synthetic corpus. The engine, the grounding gates and the scoring are the real code. Use ", h("code", {}, "nordlys.example"), ".") : null,
    pre ? h("div", { class: "notice" }, h("b", {}, "Run again. "), "The start screen is filled in from the interrupted run. ",
      pre.fromLists ? plural(pre.fromLists, "company", "companies") + " that your uploaded lists added to it " + (pre.fromLists === 1 ? "is" : "are") + " left out of the typed lists below: those lists are selected again, and the server adds their companies when the run starts. " : "",
      pre.documentsGone ? plural(pre.documentsGone, "document", "documents") + " it read " + (pre.documentsGone === 1 ? "is" : "are") + " no longer here; what " + (pre.documentsGone === 1 ? "it" : "they") + " added to the run was removed with " + (pre.documentsGone === 1 ? "it" : "them") + ". " : "",
      "Pages it already fetched are cached, so this run should cost less.") : null,
    h("section", { class: "hero" },
      h("h1", {}, "Give it your website. Get people worth talking to."),
      h("p", {}, "Phiuto reads your site and what you upload to understand what you sell and to whom, writes a playbook, plans a search, finds companies that fit and the person who owns the problem, checks every claim against a public page, and tells you why each lead might work, why it might not, and how to open."),
      form,
      spendLine(spend)),
    runs.length || (scouts && scouts.watches.length) ? h("section", { class: "runs", "aria-labelledby": "runs-heading" },
      scouts && scouts.watches.length ? scoutList(scouts) : null,
      h("h2", { id: "runs-heading" }, "Earlier runs"),
      runs.map((r) => h("div", { class: "runrow" },
        h("a", { href: "#/run/" + r.id, class: "runlink" }, h("span", {}, host(r.website) || r.website), h("span", { class: "src" }, (r.standing ? "standing scout, " : "") + runStatusText(r) + ", " + when(r.created_at) + " UTC")),
        r.status === "interrupted" ? h("button", { class: "btn ghost small", type: "button", on: { click: () => runAgain(r.id) } }, "Run again") : null))) : null);
  gate();
  url.focus();
}
/* What runs have cost, against the workspace's ceilings (PHIUTO_DAY_EUR, PHIUTO_MONTH_EUR). A run in progress counts
 * at its whole budget until it ends. */
function spendLine(spend) {
  if (!spend) return null;
  const of = (spent, ceiling) => eur(spent) + (ceiling ? " of " + eur(ceiling) : " (no ceiling)");
  return h("p", { class: "src" }, `Spent today (UTC): ${of(spend.day_eur, spend.day_ceiling_eur)} · this month: ${of(spend.month_eur, spend.month_ceiling_eur)}`);
}
/* The server fills a field the request leaves out from the saved defaults, so one the seller emptied is sent as empty. */
function keepCleared(options, saved, opts, session) {
  for (const [key, value] of Object.entries(saved)) {
    if (key in options || !(key in opts.f)) continue;
    options[key] = Array.isArray(value) ? [] : typeof value === "string" ? "" : key === "n_leads" ? session.defaults.n_leads : null;
  }
}

/* ── standing scouts: approved searches that run again (docs/adr/0025) ────── */
const SCOUT_STATE = { active: "active", paused: "paused", needs_approval: "waits for your approval", stopped: "stopped" };
/* How a scout's last slot ended, where it did not end with a result. */
const SCOUT_ENDED = {
  failed: "the last run failed", not_started: "the last run could not start", abandoned: "the last run was cut off",
  interrupted: "the last run was cut off by a restart", cancelled: "the last run was cancelled",
  budget_ceiling: "the last run reached its budget before it found anyone", wall_clock_ceiling: "the last run reached its time limit before it found anyone",
  month_cap: "the last run was skipped: this scout's ceiling for a month is reached", workspace_cap: "the last run was skipped: the ceiling for all standing scouts is reached",
};
/* Endings with no run behind them: the count of new companies on file is then an earlier run's, not "last time"'s. */
const SCOUT_NO_RUN = new Set(["month_cap", "workspace_cap", "not_started", "abandoned"]);
function scoutList(first) {
  const box = h("div", { class: "scouts" });
  const refresh = async () => draw(await api("/api/watches"));
  const button = (label, fn) => h("button", { class: "btn ghost small", type: "button", on: { click: (e) => {
    e.currentTarget.disabled = true;
    const el = e.currentTarget;
    fn(el).catch((err) => say(err.message)).finally(() => { el.disabled = false; });
  } } }, label);
  const act = (w, what) => api(`/api/watches/${w.id}/${what}`, { method: "POST", body: {} }).then(draw);
  const row = (w) => {
    const ask = h("div", {});                             // where a second yes is asked for
    const confirmed = (text, label, fn) => mount(ask, h("p", { class: "src" }, text), button(label, fn));
    const noRun = SCOUT_NO_RUN.has(w.last_outcome);
    const facts = [SCOUT_STATE[w.state] || w.state,
      w.running_run_id ? "running now" : null,
      ["", "done", "nothing_new"].includes(w.last_outcome) ? null : SCOUT_ENDED[w.last_outcome] || "last run: " + w.last_outcome.replace(/_/g, " "),
      noRun ? null : w.last_new_count == null ? (w.last_outcome ? null : "not run yet") : plural(w.last_new_count, "new company", "new companies") + " last time",
      w.next_due_at ? "next " + when(w.next_due_at) + " UTC" : null,
      `${eur(w.month_spent_eur)} of ${eur(w.month_cap_eur)} this month`,
      `every ${plural(w.cadence_days, "day", "days")}, ${eur(w.budget_eur)} a run`].filter(Boolean).join(" · ");
    const run = w.running_run_id || w.last_run_id;
    const earlier = w.found.filter((r) => noRun || r.run_id !== w.last_run_id);      // a company is given once: these hold the ones before
    return h("div", { class: "scout" },
      h("b", {}, host(w.website) || w.website), h("span", { class: "src" }, facts),
      w.reason ? h("span", { class: "src" }, w.reason) : null,
      earlier.length ? h("span", { class: "src" }, "Found earlier: ", earlier.map((r, i) => [i ? ", " : null,
        h("a", { href: "#/run/" + r.run_id }, `${r.new_count} on ${String(r.scheduled_at).slice(0, 10)}`)])) : null,
      h("div", { class: "actions" },
        run ? h("a", { class: "btn ghost small", href: "#/run/" + run }, w.running_run_id ? "Watch the run" : "Last run") : null,
        w.state === "active" && !w.running_run_id ? button("Run now", async () => {
          const got = await api(`/api/watches/${w.id}/run`, { method: "POST", body: {} });
          if (got.run_id) return go("#/run/" + got.run_id);
          say("Nothing was started: " + got.outcome.replace(/_/g, " ") + ".");
          await refresh();
        }) : null,
        w.state === "active" ? button("Pause", () => act(w, "pause")) : null,
        w.state === "paused" ? button("Resume", () => act(w, "resume")) : null,
        w.state === "needs_approval" ? button("Review and approve", async () => {
          try { await api(`/api/watches/${w.id}/approve`, { method: "POST", body: { confirm: false } }); }
          catch (e) {
            if (!(e instanceof ApiError && e.code === "confirm_needed")) throw e;
            confirmed(e.message, "Approve", async () => draw(await api(`/api/watches/${w.id}/approve`, { method: "POST", body: { confirm: true } })));
          }
        }) : null,
        button("Delete", async () => confirmed("Delete this standing scout? Its earlier runs stay.", "Yes, delete it", async () => {
          await api(`/api/watches/${w.id}`, { method: "DELETE" });
          await refresh();
        }))),
      ask);
  };
  function draw(view) {
    mount(box, h("h2", {}, "Standing scouts"),
      h("p", { class: "src" }, `${eur(view.month_spent_eur)} of ${eur(view.month_ceiling_eur)} for unattended runs this month (estimated). `
        + (view.scheduler ? "This server runs them when they are due." : "They run when “python -m phiuto watch run-due” runs, or with PHIUTO_SCHEDULER=1.")),
      view.watches.map(row));
  }
  draw(first);
  return box;
}

function runStatusText(r) {
  if (r.status === "interrupted") return "interrupted before it finished";
  if (r.status === "awaiting_user") return "waiting for your review";
  return r.status;
}
/* "Run again": the start screen filled in from the run. The server merged the companies of the run's
 * target and exclusion lists into options.target_list / .exclusions when it started; a list that is
 * still here is selected again and merged again, so its companies are taken back out of the typed
 * lists — otherwise they would stay typed there even if the list were then unticked or deleted. A
 * list deleted before now took its entries out of the stored run already (Store.delete_document). */
async function runAgain(runId) {
  try {
    const run = await api(`/api/runs/${runId}`);
    const ex = run.extras || {};
    const options = { ...(run.options || {}) };
    const ids = Array.isArray(ex.document_ids) ? ex.document_ids : null;
    let taken = 0, gone = 0;
    if (ids && ids.length) {
      const docs = await api("/api/documents");
      const byId = new Map(docs.map((d) => [d.id, d]));
      for (const id of ids) {
        const d = byId.get(id);
        if (!d) { gone += 1; continue; }
        const key = d.kind === "targets" ? "target_list" : d.kind === "exclusions" ? "exclusions" : null;
        if (!key || !USABLE(d) || !Array.isArray(options[key])) continue;
        const t = await api(`/api/documents/${d.id}/text`);
        const drop = new Set(String(t.text || "").split("\n").map((x) => x.trim().replace(/\s+/g, " ").toLowerCase()).filter(Boolean));
        const before = options[key].length;
        options[key] = options[key].filter((x) => !drop.has(String(x).trim().replace(/\s+/g, " ").toLowerCase()));
        taken += before - options[key].length;
      }
    }
    state.prefill = { website: run.website, options, strategy: ex.strategy || "auto", refresh: !!ex.refresh,
      document_ids: ids, fromLists: taken, documentsGone: gone };
    go("#/");
  } catch (e) { say(e.message); }
}
