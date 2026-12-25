/* Phiuto UI — the go-to-market playbook (strategy.py's GtmStrategy): read-only for the run's
 * Playbook tab and the #/playbook page, and as a plain-input editor inside the review pause.
 * Same rule as app.js: nothing is ever written with innerHTML; every string is a text node.
 * Every claim carries its status — stated (verbatim in the seller's own material), inferred, or
 * unknown — and its evidence; an upload:// source renders as "your document: <name>". */
"use strict";

const SOURCE_TYPE = {
  open_web: "the open web", association_list: "association or member lists", exhibitor_list: "exhibitor lists",
  award_list: "award or ranking lists", competitor_customers: "competitor customer pages", job_posts: "job posts",
  press: "the press", lookalike: "lookalikes of your customers",
};
const ALT_KIND = { competitor: "competitor", status_quo: "what they do today", in_house: "built in-house", adjacent_tool: "an adjacent tool" };
const SIGNAL = {
  hiring_relevant_role: "hiring", regulatory_obligation: "regulation", funding: "funding", leadership_change: "leadership change",
  expansion: "expansion", product_launch: "product launch", news_mention: "in the news", competitor_footprint: "competitor footprint",
};
const SPECIALIST_SEAMS = ["strategy.market", "strategy.rivals", "strategy.buyers"];
const rel = (r) => (r || "").replace(/_/g, " ");

/* strategy._research_line: what the header may claim — only the research that ran. */
function researchLine(s) {
  if (s.mode !== "full" && s.mode !== "lite") return "How it was researched is not recorded";
  if (s.mode !== "full") return "One model call, no web research";
  const ran = SPECIALIST_SEAMS.length - SPECIALIST_SEAMS.filter((x) => (s.skipped || []).includes(x)).length;
  if (ran === SPECIALIST_SEAMS.length) return "Web research by three specialists, through Phiuto's gateway";
  return ran ? `Web research by ${["one", "two"][ran - 1]} of three specialists` : "Segment draft only; web research did not run";
}

/* A recipe as one sentence a seller can read: what to search, where, what to test against. */
function recipeSentence(r, seg) {
  const tests = (r.qualify_with || []).map((id) => { const c = (seg.criteria || []).find((k) => k.id === id); return c ? c.text : null; }).filter(Boolean);
  return h("li", {},
    "Search ", SOURCE_TYPE[r.source_type] || rel(r.source_type), " for “", r.query || "", "”",
    r.verified && r.source_url ? [", starting from ", link(r.source_url, host(r.source_url))] : null,
    tests.length ? "; test each company against: " + tests.join("; ") : "",
    ". ", r.verified ? chip("list page opened", "ok") : chip("no list page opened"),
    r.rationale ? h("div", { class: "src" }, r.rationale) : null);
}

function segmentCard(seg, i) {
  const claims = (items, render) => (items && items.length ? items.map(render) : h("p", { class: "src" }, "None found — unknown, not assumed."));
  return h("section", { class: "card segment", "aria-label": "Segment " + (i + 1) },
    h("h3", {}, h("span", { class: "seq" }, String(i + 1)), seg.name || "Segment without a name", " ", statusChip(seg.status)),
    seg.rationale ? h("p", {}, seg.rationale) : h("p", { class: "src" }, "No rationale recorded."), evidence(seg.evidence),
    seg.sectors && seg.sectors.length ? h("p", { class: "src" }, "Sectors: " + seg.sectors.join(", ")) : null,
    seg.seed_customers && seg.seed_customers.length ? h("p", { class: "src" }, "Your customers in this segment, as your own material names them: " + seg.seed_customers.join(", ")) : null,
    seg.order_facts && seg.order_facts.length ? h("p", { class: "src" }, "Ranked here because: " + seg.order_facts.join("; ") + ". Counted facts, not a score.") : null,
    seg.tier_rule ? [h("h4", {}, "Tier rule"), h("p", {}, seg.tier_rule)] : null,
    h("h4", {}, "Criteria observable on a company's public footprint"),
    claims(seg.criteria, (c) => h("div", { class: "claim" }, chip(c.kind, c.kind === "hard" ? "ink" : ""), " ", c.text, " ", statusChip(c.status),
      c.test_hint ? h("div", { class: "src" }, "Where to look: " + c.test_hint) : null, evidence(c.evidence))),
    seg.disqualifiers && seg.disqualifiers.length ? [h("h4", {}, "Not this segment"), seg.disqualifiers.map((c) => h("div", { class: "claim" }, c.text, " ", statusChip(c.status), evidence(c.evidence)))] : null,
    h("h4", {}, "Buying group, with titles in the market's language"),
    claims(seg.buying_group, (r) => h("div", { class: "claim" }, h("b", {}, r.function), ", " + rel(r.relation) + " ", statusChip(r.status),
      h("div", { class: "src" }, (r.titles || []).join(", ") || "no title seen"), evidence(r.evidence))),
    h("h4", {}, "Triggers: the public event that makes now the time"),
    claims(seg.triggers, (t) => h("div", { class: "claim" }, chip(SIGNAL[t.signal_type] || rel(t.signal_type)), " ", t.description, " ", statusChip(t.status),
      t.where_observable ? h("div", { class: "src" }, "Observable at: " + t.where_observable) : null, evidence(t.evidence))),
    h("h4", {}, "Alternatives, including doing nothing"),
    claims(seg.alternatives, (a) => h("div", { class: "claim" }, h("b", {}, a.name), " ", chip(ALT_KIND[a.kind] || rel(a.kind)), " ", statusChip(a.status),
      a.angle ? h("div", {}, a.angle) : h("div", { class: "src" }, "No angle: nothing about it was found on a page Phiuto opened."), evidence(a.evidence))),
    h("h4", {}, "Messaging: what to say, and the proof"),
    claims(seg.messaging, (m) => h("div", { class: "claim" }, h("b", {}, m.pillar), " ", statusChip(m.status),
      m.proof ? h("blockquote", { class: "q" }, "Proof, from your own material: “" + m.proof + "”") : h("div", { class: "src" }, "No proof in your material — an unproven pillar, and said so."),
      evidence(m.evidence))),
    h("h4", {}, "Search recipes the engine runs for this segment"),
    seg.recipes && seg.recipes.length ? h("ul", { class: "clean" }, seg.recipes.map((r) => recipeSentence(r, seg))) : h("p", { class: "src" }, "None."),
    h("p", { class: "src" }, plural(seg.evidence_count || 0, "piece", "pieces") + " of evidence behind this segment."));
}

/* opts.meta: the stored row's version/status when the page shows the workspace's latest;
 * opts.exportNote: what the Markdown export gives, when it is not simply this playbook. */
function renderPlaybook(s, opts = {}) {
  if (!s) return h("p", { class: "empty" }, opts.emptyText || "No playbook.");
  const byDay = {};
  for (const step of s.plan_30_60_90 || []) (byDay[step.day] = byDay[step.day] || []).push(step);
  const segName = (id) => { const seg = (s.segments || []).find((x) => x.id === id); return seg ? seg.name : id; };
  const skipped = s.skipped || [];
  return h("div", { class: "playbook" },
    h("div", { class: "card" },
      h("h3", {}, "The playbook", " ", s.mode === "full" || s.mode === "lite" ? chip(s.mode) : null,
        opts.meta && opts.meta.status ? [" ", chip(opts.meta.status === "approved" ? "approved by you" : opts.meta.status, opts.meta.status === "approved" ? "ink" : "")] : null),
      h("p", {}, s.summary || "No summary."),
      h("p", { class: "src" }, researchLine(s) + ". " + [
        (opts.meta && opts.meta.version) || s.version ? "Version " + ((opts.meta && opts.meta.version) || s.version) : null,
        s.created_at ? "made " + when(s.created_at) + " UTC" : null,         // left out, never printed empty, when a row has none
        plural((s.sources_read || []).length, "source", "sources") + " read",
        typeof s.cost_eur === "number" ? `stage cost ≈ ${eur(s.cost_eur)}, estimated from token counts at OpenAI list prices${hosted() ? "." : "; your OpenAI dashboard is the record."}` : "stage cost not recorded."]
        .filter(Boolean).join(", ")),
      skipped.length ? h("p", { class: "src" }, "Did not run: " + skipped.join(", ") + ". Their parts of the playbook are unknown, not guessed; the flags below say why.") : null,
      h("div", { class: "src legend" }, h("span", {}, chip("stated", "ok"), " verbatim in your site or documents"), h("span", {}, chip("inferred"), " concluded by Phiuto"),
        h("span", {}, chip("unknown", "warn"), " nothing found, and not assumed"),
        h("p", {}, "No number here came from a model: segment order, the tier rules and the 30/60/90 targets are worked out in code.")),
      opts.exportable !== false ? h("p", {}, h("a", { class: "btn ghost small", href: "/api/strategy/export.md", download: true }, "Export as Markdown"),
        opts.exportNote ? h("span", { class: "src" }, " " + opts.exportNote) : null) : null),
    (s.segments || []).length ? (s.segments || []).map(segmentCard) : h("p", { class: "empty" }, "No segment could be drawn from what was read."),
    s.assumptions && s.assumptions.length ? h("div", { class: "card" }, h("h3", {}, "Assumptions, each with what would prove it wrong"),
      s.assumptions.map((a) => h("div", { class: "claim" }, a.text, " ", statusChip(a.status), h("div", { class: "src" }, a.falsifier ? "Proved wrong if: " + a.falsifier : "No falsifier recorded.")))) : null,
    s.open_questions && s.open_questions.length ? h("div", { class: "card" }, h("h3", {}, "Open questions, answered by default unless you say otherwise"),
      s.open_questions.map((q) => h("div", { class: "claim" }, h("b", {}, q.question), h("div", {}, "Default: " + q.default), h("div", { class: "src" }, "Cost of the default: " + q.cost_of_default)))) : null,
    Object.keys(byDay).length ? h("div", { class: "card" }, h("h3", {}, "30 / 60 / 90 days"),
      [30, 60, 90].filter((d) => byDay[d]).map((d) => h("div", { class: "claim" }, h("h4", {}, "By day " + d),
        byDay[d].map((st) => h("div", { class: "step" }, st.segment_id ? h("div", { class: "src" }, segName(st.segment_id)) : null, h("div", {}, st.action),
          h("div", {}, h("b", {}, "Target: "), st.target), st.basis ? h("div", { class: "src" }, "Basis: " + st.basis) : null))))) : null,
    s.flags && s.flags.length ? h("div", { class: "card" }, h("h3", {}, "Flags: what was dropped, demoted or left unresolved"), list(s.flags)) : null,
    h("div", { class: "card" }, h("h3", {}, `Sources read (${(s.sources_read || []).length})`),
      s.sources_read && s.sources_read.length ? h("ul", { class: "clean" }, s.sources_read.map((u) => h("li", {}, source(u)))) : h("p", { class: "src" }, "None.")));
}

/* ── the editor for the review pause ─────────────────────────────────────── */
/* Whether a value would show the reader anything at all — the mirror of strategy._visible, so the
 * browser and the server refuse the same names. `trim()` alone is not enough: a zero-width space is
 * not whitespace to either language, and a name made of them renders as an empty label in the
 * Playbook tab, the 30/60/90 plan and the export. Removed ANYWHERE, not trimmed from the ends, or
 * "​ ​" survives — the two sides must agree, and the server is the one an API client meets. */
const INVISIBLE = /[​‌‍⁠﻿᠎­]/gu;
const visible = (text) => String(text == null ? "" : text).replace(INVISIBLE, "").trim() !== "";

/* Segment names, criteria, buying-group functions and titles, and recipe queries as plain inputs.
 * collect() returns the edited playbook, or null when nothing was touched (then no new version is
 * saved). Everything else — evidence, triggers, alternatives, messaging — is shown, not edited: an
 * edit cannot invent evidence, and the server lints what comes back (strategy.validate_edited).
 * showErrors() puts a 422's messages beside the inputs they name; it returns the ones it could not
 * place. reportValidity() runs the browser's own constraint check before an approval is sent, because
 * nothing else does — the pause is not a form. Input limits mirror GtmStrategy's, and the segment
 * name's `required` + `pattern` mirror what validate_edited refuses; the server is still the
 * authority on both. */
function playbookEditor(strategy) {
  const draft = JSON.parse(JSON.stringify(strategy || {}));
  // a row an older version stored may lack an array; the editor lays out what is there
  const arr = (obj, key) => { if (!Array.isArray(obj[key])) obj[key] = []; return obj[key]; };
  arr(draft, "segments"); arr(draft, "open_questions"); arr(draft, "flags");
  for (const seg of draft.segments) for (const key of ["criteria", "buying_group", "recipes", "triggers", "messaging"]) arr(seg, key);
  let dirty = false;
  const fields = new Map();                // "segments.0.criteria.1.text" → {input, msg}
  const place = (path, input) => {
    const msg = h("span", { class: "fielderr", id: "err-" + path.replace(/\./g, "-"), hidden: true });
    input.setAttribute("aria-describedby", msg.id);
    fields.set(path, { input, msg });
    return [input, msg];
  };
  const text = (obj, key, path, max) => place(path, h("input", { type: "text", value: obj[key] || "", maxlength: max,
    on: { input: (e) => { obj[key] = e.target.value; dirty = true; } } }));
  // the message sits outside the label, so it is the input's description and not part of its name
  const labelled = (label, [input, msg]) => h("div", { class: "edfield" }, h("label", { class: "f" }, label, input), msg);
  // A segment's name decides which leads it matches and what the 30/60/90 plan says, so the browser
  // asks for it before the server has to refuse the approval. `required` alone is satisfied by a
  // space, and the server refuses a name that is only whitespace (strategy.validate_edited trims), so
  // reportValidity() below tests `.trim()` and sets the server's own sentence as the message. Tried
  // and rejected: `pattern=".*\S.*"`. It compiles with the unicode flag, where `.` excludes U+2028
  // and U+2029 — a name pasted out of a document with a line separator in it is valid to the server
  // and the browser refused it, which is the one thing this check must never do. `trim()` also gives
  // one sentence for both mistakes; `title` would have covered the pattern case only.
  const required = ([input, msg]) => {
    input.required = true;
    input.setAttribute("aria-required", "true");
    // a custom message sticks until it is cleared, so the field would stay refused after a correction
    input.addEventListener("input", () => input.setCustomValidity(""));
    return [input, msg];
  };

  const el = h("div", { class: "editor" },
    draft.segments.map((seg, i) => h("div", { class: "card" },
      labelled("Name of segment " + (i + 1), required(text(seg, "name", `segments.${i}.name`, 200))),
      seg.rationale ? h("p", {}, seg.rationale, " ", statusChip(seg.status)) : null, evidence(seg.evidence),
      h("h4", {}, "Criteria"),
      seg.criteria.length ? seg.criteria.map((c, j) => h("div", { class: "edrow" },
        labelled(`Criterion ${j + 1}: hard or soft`, place(`segments.${i}.criteria.${j}.kind`,
          h("select", { on: { change: (e) => { c.kind = e.target.value; dirty = true; } } }, ["hard", "soft"].map((k) => h("option", { value: k, selected: c.kind === k }, k))))),
        labelled(`Criterion ${j + 1}`, text(c, "text", `segments.${i}.criteria.${j}.text`, 400)),
        h("div", { class: "src" }, statusChip(c.status), c.test_hint ? " Where to look: " + c.test_hint : ""))) : h("p", { class: "src" }, "None."),
      h("h4", {}, "Buying group"),
      seg.buying_group.length ? seg.buying_group.map((r, j) => h("div", { class: "edrow" },
        labelled(`Role ${j + 1} function (${rel(r.relation)})`, text(r, "function", `segments.${i}.buying_group.${j}.function`, 200)),
        labelled(`Role ${j + 1} job titles, comma-separated`, place(`segments.${i}.buying_group.${j}.titles`,
          h("input", { type: "text", value: (r.titles || []).join(", "),
            on: { input: (e) => { r.titles = e.target.value.split(",").map((t) => t.trim()).filter(Boolean); dirty = true; } } }))))) : h("p", { class: "src" }, "None."),
      h("h4", {}, "Search recipes"),
      seg.recipes.length ? seg.recipes.map((r, j) => h("div", { class: "edrow" },
        labelled(`Recipe ${j + 1}: search ${SOURCE_TYPE[r.source_type] || rel(r.source_type)} for`, text(r, "query", `segments.${i}.recipes.${j}.query`, 400)))) : h("p", { class: "src" }, "None."),
      seg.triggers.length ? h("p", { class: "src" }, "Triggers: " + seg.triggers.map((t) => t.description).join("; ")) : null,
      seg.messaging.length ? h("div", { class: "src" }, "Messaging: ", seg.messaging.map((m) => h("div", {}, h("b", {}, m.pillar), m.proof ? ", proof: “" + m.proof + "”" : ", no proof in your material"))) : null)),
    draft.open_questions.length ? h("div", { class: "card" }, h("h4", {}, "Open questions: the default applies unless you change the playbook above or the options of your next run"),
      draft.open_questions.map((q) => h("div", { class: "claim" }, h("b", {}, q.question), h("div", {}, "Default: " + q.default), h("div", { class: "src" }, "Cost of the default: " + q.cost_of_default)))) : null,
    h("div", { class: "card" }, h("h4", {}, "The critic's unresolved flags"), draft.flags.length ? list(draft.flags) : h("p", { class: "src" }, "None.")));

  const clearErrors = () => { for (const { input, msg } of fields.values()) { input.removeAttribute("aria-invalid"); msg.hidden = true; mount(msg); } };
  const showErrors = (errors) => {
    clearErrors();
    const unplaced = [];
    for (const e of errors || []) {
      const path = String(e.field || "").replace(/^body\.strategy\./, "");
      let best = "";
      for (const known of fields.keys()) if ((path === known || path.startsWith(known + ".")) && known.length > best.length) best = known;
      if (!best) { unplaced.push(e); continue; }
      const { input, msg } = fields.get(best);
      input.setAttribute("aria-invalid", "true");
      mount(msg, (msg.textContent ? msg.textContent + " " : "") + e.message);
      msg.hidden = false;
    }
    const first = [...fields.values()].find((f) => f.input.getAttribute("aria-invalid"));
    if (first) first.input.focus();
    return unplaced;
  };
  // `required` on its own does nothing here: the pause is a <section>, not a <form>, and the approve
  // button is type="button" — so the browser never runs constraint validation by itself. This is that
  // check, called before the approval is sent, so a blank segment name never becomes a round trip that
  // comes back 422. The server still validates; this only saves the seller the trip.
  const reportValidity = () => {
    for (const { input } of fields.values()) {
      // the server's own sentence, for an empty field and a whitespace-only one alike: the browser's
      // "Please match the requested format." means nothing to a seller who typed one space
      if (input.required && !visible(input.value)) input.setCustomValidity("A segment needs a name.");
      if (input.checkValidity && !input.checkValidity()) {
        input.reportValidity();     // scrolls it into view; app.css keeps the sticky header clear
        input.focus({ preventScroll: true });
        return false;
      }
    }
    return true;
  };
  return { el, collect: () => (dirty ? draft : null), showErrors, clearErrors, reportValidity };
}

/* ── #/playbook: the workspace's latest ───────────────────────────────────── */
async function renderPlaybookPage() {
  let s = null, missing = null;
  try { s = await api("/api/strategy"); } catch (e) { if (e instanceof ApiError && e.status === 404) missing = e.message; else throw e; }
  mount($main, h("div", { class: "page" }, h("a", { href: "#/", class: "back" }, "Start"),
    h("h1", {}, "Playbook"),
    h("p", { class: "src" }, "The latest playbook of this workspace. A run writes one; the version you approve at a review pause is the one its search uses."),
    missing ? h("p", { class: "empty" }, missing)
      : renderPlaybook(s, { meta: { version: s.version, status: s.status }, exportNote: "The export is the playbook of your most recent run that has one, with its Product Model." })));
}
