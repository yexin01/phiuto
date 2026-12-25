/* Phiuto UI — the start screen: the website, the key panel, the documents panel, the options, the
 * earlier runs. Same rule as app.js: nothing is ever written with innerHTML; h() builds DOM with
 * text nodes; a document's name and every server sentence are text.
 *
 * The key: pasted here, checked with POST /api/key/check (the X-OpenAI-Key header), kept in this
 * browser (sessionStorage, or localStorage when "Remember on this device" is ticked) together with
 * the id of the workspace it was entered for, sent with a run or a PDF transcription in the same
 * header, and never written anywhere else — not in a body, not in the URL, not to the console. The
 * panel's copy is docs/legal/byok-disclosure.md block 1.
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
const KEY_CODE = {
  ok: "key works", invalid_key: "not accepted by OpenAI", missing_scope: "missing a permission", no_credit: "no credit",
  model_blocked: "a model is blocked", rate_limited: "rate limited", region_unsupported: "region not supported",
  unreachable: "OpenAI not reachable",
};
// strategy.choose_mode: off below €1.50 or on request; full needs €3 and enough to read, lite otherwise
const STRATEGY_MODES = [
  ["auto", "Auto", "Phiuto picks: full when the budget is at least €3 and it has read at least 5 pages of your site or any document; lite otherwise; no playbook below €1.50."],
  ["full", "Full", "Three specialists read market, competitor and buyer pages through Phiuto's gateway, then one critic pass and one synthesis. Costs up to a quarter of the run budget, at most €1, on your key. Needs a budget of at least €3; below that it runs as lite."],
  ["lite", "Lite", "One model call from your site and documents, no web reading. No playbook below a budget of €1.50."],
  ["off", "Off", "No playbook. The search runs from the Product Model alone."],
];
const USABLE = (d) => d.status === "ready" || d.status === "needs_transcription";

/* ── the key panel ────────────────────────────────────────────────────────── */
function keyReportView(r) {
  if (!r) return null;
  const models = r.models || {}, lim = r.limits || {};
  const offline = state.session && state.session.offline;       // the fixtures answered; no key was looked at
  return h("div", { class: "keyreport" },
    h("p", {}, chip(offline ? "not checked, offline fixtures" : r.ok ? "key works" : KEY_CODE[r.code] || r.code, offline ? "warn" : r.ok ? "ok" : "warn"), " ", r.message),
    models.strong || models.fast ? h("p", { class: "src" }, (offline ? "Models a live run would use: " : "Models it will use: ") + (models.strong || "not settled") + " for reasoning, " + (models.fast || "not settled") + " for the fast steps.") : null,
    lim.hint ? h("p", { class: "src" }, lim.hint)
      : lim.rpm || lim.tpm ? h("p", { class: "src" }, `OpenAI allows this key ${lim.rpm || "an unknown number of"} requests and ${lim.tpm || "an unknown number of"} tokens per minute.`)
        : r.ok && !offline ? h("p", { class: "src" }, "Usage tier: not known — OpenAI's answer carried no rate-limit figures.") : null);
}

function keyPanel(onChange) {
  if (!keyFromBrowser()) return envKeyPanel();
  const s = state.session;
  const input = h("input", { type: "password", id: "openai-key", autocomplete: "off", spellcheck: false, placeholder: "sk-…", maxlength: 400 });
  const remember = h("input", { type: "checkbox", id: "remember-key", checked: keyRemembered() });
  const check = h("button", { class: "btn small", type: "button" }, "Check key");
  const forget = h("button", { class: "btn ghost small", type: "button" }, "Forget key");
  const out = h("div", { "aria-live": "polite" });
  const stored = h("p", { class: "src" });
  const render = () => {
    const have = !!keyGet();
    mount(stored, have ? (keyRemembered()
      ? "A key for this workspace is kept in this browser on this device until you press “Forget key”, or until an account of another workspace signs in here."
      : "A key for this workspace is kept in this browser until this tab closes or you sign out.") + " Paste another to replace it."
      : "No key for this workspace in this browser yet.");
    mount(out, have ? keyReportView(state.keyReport) : null,
      have && !state.keyReport ? h("p", { class: "src" }, "Not checked yet. Check it before starting a run.") : null);
    forget.hidden = !have;
    onChange();
  };
  check.addEventListener("click", async () => {
    const pasted = input.value.trim();
    if (pasted) { keySet(pasted, remember.checked); input.value = ""; }
    else if (!keyGet()) { mount(out, h("p", { class: "notice", role: "alert" }, "Paste your OpenAI key first.")); input.focus(); return; }
    check.disabled = true;
    // a failed request (rate limit, network) says nothing about the key: the last report for the SAME
    // key stands; a newly pasted key has none until its own check answers
    const previous = pasted ? null : state.keyReport;
    state.keyReport = null;
    mount(out, h("p", { class: "src" }, s.offline ? "Checking…" : "Checking — one tiny call on your key…"));
    try { keyReportSave(await api("/api/key/check", { method: "POST", body: {}, key: true })); }
    catch (e) {
      if (previous) keyReportSave(previous);
      check.disabled = false; render();
      out.prepend(h("p", { class: "notice", role: "alert" }, e.message));
      return;
    }
    check.disabled = false;
    render();
  });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); check.click(); } });
  remember.addEventListener("change", () => { const k = keyGet(); if (k) { const r = state.keyReport; keySet(k, remember.checked); if (r) keyReportSave(r); } render(); });
  forget.addEventListener("click", () => { keyForget(); input.value = ""; render(); say("The key was removed from this browser."); });
  render();
  return h("section", { class: "card keypanel" },
    keyDisclosure(),
    s.offline ? h("p", { class: "notice" }, h("b", {}, "Offline fixtures. "), "On this server the check is answered without calling OpenAI and runs make no model calls, so nothing is spent on a key. The panel works as it does on a live server.") : null,
    h("label", { class: "f", for: "openai-key" }, "OpenAI API key"),
    h("div", { class: "start" }, input, check, forget),
    h("label", { class: "check" }, remember, h("span", {}, "Remember on this device")),
    stored, out);
}

/* Local mode: the key is the server's own, from backend/.env, and the same route says whether it
 * works. On offline fixtures the check is free and runs at once; live it costs a fraction of a
 * cent on that key, so it runs on a click. */
function envKeyPanel() {
  const s = state.session;
  const out = h("div", { "aria-live": "polite" });
  const run = async () => {
    mount(out, h("p", { class: "src" }, "Checking…"));
    try { state.envKeyReport = await api("/api/key/check", { method: "POST", body: {} }); mount(out, keyReportView(state.envKeyReport)); }
    catch (e) { mount(out, h("p", { class: "notice", role: "alert" }, e.message)); }
  };
  if (state.envKeyReport) mount(out, keyReportView(state.envKeyReport));
  else if (s.offline) run();
  return h("section", { class: "card keypanel" },
    h("h3", {}, "OpenAI key"),
    h("p", {}, s.offline ? "None needed: this server runs on offline fixtures."
      : s.ready ? "The server's own, from OPENAI_API_KEY in backend/.env. It is not sent to this page."
        : "Not set. Put OPENAI_API_KEY in backend/.env and restart."),
    !s.offline && s.ready && !state.envKeyReport ? h("p", {}, h("button", { class: "btn ghost small", type: "button", on: { click: run } }, "Check it"),
      h("span", { class: "src" }, " One tiny call, a fraction of a cent, on that key.")) : null,
    out);
}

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
      btn.disabled = true; note.textContent = state.session.offline ? " Reading…" : " Reading — one model call on your key…";
      try {
        const updated = await api(`/api/documents/${doc.id}/transcribe`, { method: "POST", body: {}, key: true });
        Object.assign(doc, updated); rerender(); say(doc.name + " was read.");
      } catch (e) { note.textContent = " " + e.message; btn.disabled = false; }
    });
    return [chip("needs transcription", "warn"), " ", h("span", { class: "src" }, "will be read with your key at the start of the next run, or now: "), btn, note];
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
      h("p", { class: "src" }, "What you upload is read the way your site is: a quote from it counts as “stated” only if it is verbatim in the text. Documents are data, not instructions. Lists keep their company column only. A PDF is read by one model call on your key; every other type is read on the server."),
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
    const keyOk = !keyFromBrowser() || !!(keyGet() && state.keyReport && state.keyReport.ok);
    btn.disabled = !(s.ready && keyOk);
    mount(why, !s.ready ? "The server has no OpenAI key yet (see above)." : keyOk ? null
      : !keyGet() ? "Paste your OpenAI key below and check it — the start button waits for a checked key."
        : "Check your key below — the start button waits for a key that works.");
  };

  const form = h("form", { on: { submit: (ev) => { ev.preventDefault(); if (btn.disabled) return; submit(btn, err, async () => {
    const options = opts.collect();
    keepCleared(options, (s.workspace && s.workspace.profile) || {}, opts, s);
    const strategy = (radios.find((r) => r.checked) || {}).value || "auto";
    const body = { website: url.value.trim(), options, document_ids: Array.from(state.docSelected), strategy, refresh: refresh.checked };
    const { run_id } = await api("/api/runs", { method: "POST", body, key: keyFromBrowser() });
    go("#/run/" + run_id);
  }).then(gate); } } },
    h("label", { class: "sr", for: "website" }, "Your company website"),
    h("div", { class: "start" }, url, btn), why, err,
    keyPanel(gate),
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
      "Pages it already fetched are cached, so this run should cost less.", keyFromBrowser() ? " Check your key again if it is not kept here." : "") : null,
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
    const facts = [SCOUT_STATE[w.state] || w.state,
      w.running_run_id ? "running now" : null,
      w.last_new_count == null ? (w.last_outcome ? "last run: " + w.last_outcome.replace(/_/g, " ") : "not run yet")
        : plural(w.last_new_count, "new company", "new companies") + " last time",
      w.next_due_at ? "next " + when(w.next_due_at) + " UTC" : null,
      `${eur(w.month_spent_eur)} of ${eur(w.month_cap_eur)} this month`,
      `every ${plural(w.cadence_days, "day", "days")}, ${eur(w.budget_eur)} a run`].filter(Boolean).join(" · ");
    const run = w.running_run_id || w.last_run_id;
    return h("div", { class: "scout" },
      h("b", {}, host(w.website) || w.website), h("span", { class: "src" }, facts),
      w.reason ? h("span", { class: "src" }, w.reason) : null,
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
  if (r.status === "interrupted") return "interrupted — the server restarted during the run";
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
