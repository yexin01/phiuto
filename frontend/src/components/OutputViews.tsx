"use client";

import { useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

import { Galley, Mark, Ref, Tick } from "@/components/Proof";
import { BG, CUT, CUT_WASH, GRAPHITE, INK, INK_2, SURFACE_SOFT, ink } from "@/lib/tokens";

/**
 * What a run hands back, in the three shapes it is read in: the pipeline the
 * seller works, the file and the record everything else consumes, and the
 * gap report, the half of the answer nobody else ships.
 *
 * The tabs sit on the page; the panels sit on the layout board below them as
 * sheets. Do not wrap this in another `.board`: the grids would not line up.
 *
 * All three panels stay mounted and the inactive ones are `hidden`, so each
 * tab's `aria-controls` always resolves. The tablist roves: Left and Right
 * move between tabs (and select them), Home and End jump to the ends, and
 * only the selected tab is in the tab order. The ids `tab-*` and `panel-*`
 * are fixed, so there is one instance per page.
 *
 * The checker's marks draw when their sheet first comes into view, through
 * `data-proof="scroll"`: in the pipeline, a pencil tick on every checked cell
 * and the highlighter on each lead's reason to call; in the gap report, the
 * red margin notes.
 */

type View = "pipeline" | "export" | "gap";

const TABS: { id: View; label: string }[] = [
  { id: "pipeline", label: "Pipeline" },
  { id: "export", label: "Export" },
  { id: "gap", label: "Gap report" },
];

type Lead = {
  co: string;
  /** The role to reach, from the seller's playbook. Absent when the company could not be tested: the row is a gap and says so. */
  role?: string;
  signal: string;
  /** The signal was checked against a public source. */
  signalChecked?: true;
  conf?: string;
  sources: number;
};

/** Illustrative leads in the shape a finished run actually returns. */
const LEADS: Lead[] = [
  {
    co: "Nordpump Industri AB",
    role: "Hållbarhetschef",
    signal: "Hiring ESG analyst",
    signalChecked: true,
    conf: "96%",
    sources: 4,
  },
  {
    co: "Svea Flow Systems AB",
    role: "CFO",
    signal: "Hiring ESG role",
    signalChecked: true,
    conf: "94%",
    sources: 5,
  },
  {
    co: "Baltika Pumpteknik AB",
    role: "Head of Sustainability",
    signal: "News: first report",
    conf: "92%",
    sources: 3,
  },
  {
    co: "Kalmar Processpump AB",
    role: "Ekonomichef",
    signal: "Competitor footprint",
    conf: "91%",
    sources: 4,
  },
  {
    co: "Götaverk Hydraulik AB",
    signal: "CSRD scope",
    sources: 2,
  },
];

const SHEET_HEADERS = [
  "company",
  "org_nr",
  "role_to_reach",
  "signal",
  "confidence",
  "source_count",
];

/** The same leads as the flat file that lands in a sheet without mapping. `null` is an honest blank. */
const SHEET_ROWS: (string | null)[][] = [
  ["Nordpump Industri AB", "556610-2314", "Hållbarhetschef", "hiring_esg", "0.96", "4"],
  ["Svea Flow Systems AB", "556201-8890", "CFO", "hiring_esg", "0.94", "5"],
  ["Baltika Pumpteknik AB", "556744-1207", "Head of Sustainability", "first_report", "0.92", "3"],
  // The company that could not be tested ships too, carried in the export rather than dropped from it.
  ["Götaverk Hydraulik AB", "556318-4402", null, "csrd_scope", null, "2"],
];

const REPORT_LEDGER: [string, string][] = [
  ["Qualifying leads", "41"],
  ["Could not be tested, and why", "9"],
  ["Claims without a source", "0"],
];

type Gap = {
  title: string;
  body: ReactNode;
  /** What the run already tried, completing "Tried …". */
  tried?: string;
  /** What would close the gap, completing "What would close it: …". */
  close?: string;
};

/** What the run could not complete, why, and what it would take to close it. */
const GAPS: Gap[] = [
  {
    title: "9 could not be tested from public pages.",
    body: "Delivered with the company and what was missing, counted separately, never guessed.",
    tried: "company websites, press, filings and annual reports.",
    close: "a longer search, or asking them yourself.",
  },
  {
    title: "3 signals are older than your freshness bar.",
    body: "Your bar is six months. These are delivered as unverified rather than presented as fact.",
    close: "a fresh check on each, or a call to ask them yourself.",
  },
  {
    title: "1 company has contradictory headcounts across two sources.",
    body: "Both are shown with their sources. Neither is guessed, and the lead is flagged before you open with it.",
    tried: "the company website (2025) and a press release (2026).",
  },
];


/* ── styles ──────────────────────────────────────────────────────────────── */

const HAIR = `1px solid ${ink(0.12)}`;
const DIVIDE = `1px solid ${ink(0.28)}`;
const EDGE = "clamp(16px, 2.2vw, 24px)";
/**
 * Prose inside a tabular context. The build emits `font-feature-settings: "tnum"` beside every
 * `tabular-nums`, and that property inherits, so both are reset or colons and commas space out.
 */
const PROPORTIONAL: CSSProperties = { fontVariantNumeric: "normal", fontFeatureSettings: "normal" };
/** The space between sheets and files on the board. */
const GAP = "clamp(12px, 1.6vw, 18px)";
const SR_ONLY: CSSProperties = {
  position: "absolute",
  width: 1,
  height: 1,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
};

/** A file, not a record: the barely-there panel with a hairline frame. */
const FILE: CSSProperties = {
  background: SURFACE_SOFT,
  border: HAIR,
  borderRadius: "var(--radius-sm)",
  minWidth: 0,
};
const FILE_HEAD: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "baseline",
  justifyContent: "space-between",
  gap: "6px 16px",
  padding: "11px 16px 10px",
  borderBottom: HAIR,
};

const CSV_CELL: CSSProperties = {
  padding: "8px 12px",
  textAlign: "left",
  whiteSpace: "nowrap",
  borderBottom: HAIR,
  borderRight: HAIR,
};
const CSV_TH: CSSProperties = {
  ...CSV_CELL,
  fontWeight: 500,
  fontSize: 12,
  color: GRAPHITE,
  background: SURFACE_SOFT,
  borderBottom: DIVIDE,
};
const CSV_TD: CSSProperties = { ...CSV_CELL, background: BG, color: INK };
const CSV_ROW_N: CSSProperties = {
  ...CSV_CELL,
  width: 40,
  textAlign: "right",
  fontSize: 11.5,
  color: GRAPHITE,
  background: SURFACE_SOFT,
};

/** A cell with an optional checker's tick in a fixed leading slot, so text columns stay aligned. */
function Checked({ on, delay, children }: { on: boolean; delay: number; children: ReactNode }) {
  return (
    <span style={{ display: "inline-grid", gridTemplateColumns: "14px auto", columnGap: 7, alignItems: "center" }}>
      <span style={{ display: "block", width: 14, height: 14 }}>
        {on ? <Tick size={14} delay={delay} label="Checked" /> : null}
      </span>
      <span>{children}</span>
    </span>
  );
}

/**
 * A gap as one of the checker's red queries: what would close it, then what was already tried.
 * Set with the global note classes, like Proof's notes, but with its own body so the "tried"
 * line stays proportional (`.note-when` is tabular, for dates).
 */
function GapNoteBody({ gap, n }: { gap: Gap; n: number }) {
  return (
    <>
      <span className="note-n">{n}</span>
      <span>
        <span className="note-verdict">{gap.close ? "What would close it:" : "Tried:"}</span>{" "}
        <span className="note-src">{gap.close ?? gap.tried}</span>
        {gap.close && gap.tried ? (
          <span style={{ display: "block", marginTop: 2, color: GRAPHITE }}>Tried {gap.tried}</span>
        ) : null}
      </span>
    </>
  );
}

/* ── panels ──────────────────────────────────────────────────────────────── */

function PipelineSheet() {
  /** Cell padding: tighter between columns than the class default, the sheet's own edge at either end. */
  const cell = (col: number, extra?: CSSProperties): CSSProperties => ({
    paddingLeft: col === 0 ? EDGE : 12,
    paddingRight: col === 4 ? EDGE : 12,
    ...(col >= 3 ? { textAlign: "right" as const } : null),
    ...extra,
  });
  const headers = ["Company", "Role to reach", "Signal", "Confidence", "Provenance"];

  return (
    <div className="sheet" data-proof="scroll" style={{ borderRadius: "var(--radius-sm)" }}>
      <div data-scroll-x tabIndex={0} role="region" aria-label="The pipeline, sample leads. Scrolls sideways.">
        <table className="proof-table" aria-label="The pipeline, sample leads" style={{ minWidth: 880 }}>
          <thead>
            <tr>
              {headers.map((h, col) => (
                <th key={h} scope="col" style={cell(col, { paddingTop: 14 })}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {LEADS.map((l, i) => {
              const gap = l.role === undefined;
              const base: CSSProperties = i === LEADS.length - 1 ? { borderBottom: 0 } : {};
              const d = 180 + i * 150;
              return (
                <tr key={l.co} className="table-row" data-gap={gap ? "" : undefined}>
                  <td style={cell(0, { ...base, whiteSpace: "nowrap", fontWeight: 650, color: INK })}>{l.co}</td>
                  <td style={cell(1, { ...base, whiteSpace: "nowrap" })}>
                    {l.role ? (
                      <span style={{ color: INK }}>{l.role}</span>
                    ) : (
                      <span style={{ color: CUT, fontWeight: 550 }}>Could not be tested</span>
                    )}
                  </td>
                  <td style={cell(2, { ...base, ...PROPORTIONAL, whiteSpace: "nowrap", color: gap ? CUT : INK })}>
                    <Checked on={l.signalChecked === true} delay={d + 90}>
                      {/* The signal is the reason to call: the highlighter's, one per lead. */}
                      {gap ? l.signal : <Mark kind="signal" delay={d + 40}>{l.signal}</Mark>}
                    </Checked>
                  </td>
                  <td style={cell(3, { ...base, fontWeight: 650, color: INK })}>
                    {l.conf ?? <span style={{ fontWeight: 400, color: GRAPHITE }}>None</span>}
                  </td>
                  <td style={cell(4, { ...base, whiteSpace: "nowrap", color: INK_2 })}>{l.sources} sources</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ExportFiles() {
  return (
    <>
      {/* ── the flat file ─────────────────────────────────────────────── */}
      <div style={FILE}>
        <div style={FILE_HEAD}>
          <span style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "2px 12px", minWidth: 0 }}>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 13,
                color: INK,
                overflowWrap: "anywhere",
                minWidth: 0,
              }}
            >
              phiuto_csrd_sweden_2026-09.csv
            </span>
            <span style={{ fontSize: "var(--text-note)", color: GRAPHITE, fontVariantNumeric: "tabular-nums" }}>
              50 rows
            </span>
          </span>
          <span style={{ fontSize: "var(--text-note)", color: GRAPHITE }}>CSV, Google Sheets, Excel</span>
        </div>

        <div data-scroll-x tabIndex={0} role="region" aria-label="The export sheet, sample rows. Scrolls sideways.">
          <table
            aria-label="The export sheet, sample rows"
            style={{
              width: "100%",
              minWidth: 900,
              borderCollapse: "collapse",
              fontFamily: "var(--font-mono)",
              fontSize: 12.5,
              lineHeight: 1.5,
            }}
          >
            <thead>
              <tr>
                <th scope="col" style={{ ...CSV_TH, ...CSV_ROW_N, borderBottom: DIVIDE }}>
                  <span style={SR_ONLY}>Row</span>
                </th>
                {SHEET_HEADERS.map((h, i) => (
                  <th
                    key={h}
                    scope="col"
                    style={{ ...CSV_TH, ...(i === SHEET_HEADERS.length - 1 ? { borderRight: 0 } : null) }}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {SHEET_ROWS.map((row, r) => (
                <tr key={row[0]}>
                  <td style={CSV_ROW_N}>{r + 1}</td>
                  {row.map((cell, i) => {
                    const edge = i === row.length - 1 ? { borderRight: 0 } : null;
                    if (cell === null) {
                      return (
                        <td key={SHEET_HEADERS[i]} style={{ ...CSV_TD, ...edge, background: CUT_WASH }}>
                          <span style={SR_ONLY}>empty</span>
                        </td>
                      );
                    }
                    return (
                      <td key={SHEET_HEADERS[i]} style={{ ...CSV_TD, ...edge }}>
                        {cell}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            margin: 0,
            padding: "10px 16px 11px",
            fontSize: "var(--text-note)",
            color: GRAPHITE,
          }}
        >
          <span
            aria-hidden="true"
            style={{ flex: "none", width: 12, height: 12, background: CUT_WASH, border: HAIR }}
          />
          Empty cells are empty on purpose. A blank beats a guess.
        </p>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: GAP, minWidth: 0 }}>
        {/* ── the record, as JSON ───────────────────────────────────────── */}
        <div style={{ ...FILE, flex: "7 1 420px" }}>
          <div style={FILE_HEAD}>
            <span style={{ fontSize: "var(--text-note)", fontWeight: 650, color: INK_2 }}>JSON</span>
          </div>
          <pre
            data-scroll-x
            tabIndex={0}
            aria-label="The same lead as JSON. Scrolls sideways."
            style={{
              margin: 0,
              padding: "16px 18px 18px",
              fontFamily: "var(--font-mono)",
              fontSize: 12.5,
              lineHeight: 1.7,
              color: INK,
            }}
          >
{`{
  "goal_id": "g_2481",
  "status": "delivered",            `}<span style={{ color: GRAPHITE }}>{"// stops on criteria, not on steps"}</span>{`
  "qualifying": 41, "undecidable": 9, "spend_eur": 0,
  "lead": {
    "company":       { "name": "Nordpump Industri AB", "org_nr": "556610-2314" },
    "role_to_reach": { "title": "Hållbarhetschef", "from": "playbook" },
    "signals":       [ { "type": "hiring_relevant_role", "strength": "strong" },
                       { "type": "regulatory_obligation", "strength": "strong" } ]
  },
  "gaps": [ { "reason": "undecidable", "count": 9 } ]
}`}
          </pre>
        </div>

        {/* ── the report: a sheet, because it is a record someone opens ── */}
        <div
          className="sheet"
          style={{
            flex: "5 1 300px",
            minWidth: 0,
            borderRadius: "var(--radius-sm)",
            padding: "18px clamp(18px, 2.4vw, 26px) 20px",
          }}
        >
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "baseline",
              justifyContent: "space-between",
              gap: "2px 12px",
            }}
          >
            <span style={{ fontSize: 15, fontWeight: 650, color: INK }}>HTML report</span>
            <span style={{ fontSize: "var(--text-note)", color: GRAPHITE }}>Print or forward</span>
          </div>
          <p
            style={{
              margin: "12px 0 0",
              fontFamily: "var(--font-serif)",
              fontSize: 16,
              lineHeight: 1.55,
              color: INK_2,
            }}
          >
            The same run as one page. Evidence links and the confidence number sit beside every lead,
            and the gaps keep their reasons, so the next person to open it sees why each lead is
            there.
          </p>
          <ul style={{ listStyle: "none", margin: "16px 0 0", padding: 0, borderTop: DIVIDE }}>
            {REPORT_LEDGER.map(([label, n], i) => (
              <li
                key={label}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: 12,
                  padding: "8px 0",
                  borderBottom: i < REPORT_LEDGER.length - 1 ? HAIR : undefined,
                  fontSize: 14,
                }}
              >
                <span style={{ color: INK_2 }}>{label}</span>
                <span style={{ fontWeight: 650, color: INK, fontVariantNumeric: "tabular-nums" }}>{n}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </>
  );
}

function GapSheet() {
  return (
    <div
      className="sheet"
      style={{
        borderRadius: "var(--radius-sm)",
        padding: "clamp(22px, 3vw, 36px) clamp(18px, 3vw, 40px) clamp(24px, 3vw, 36px)",
      }}
    >
      <p
        style={{
          margin: "0 0 clamp(18px, 2vw, 26px)",
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(20px, 1.7vw, 23px)",
          fontWeight: 500,
          lineHeight: 1.35,
          letterSpacing: "-0.008em",
          color: INK,
          textWrap: "balance",
        }}
      >
        The goal was 50. The run delivered 41 at €0, and 9 more that could not be tested.
      </p>

      <Galley play="scroll">
        {GAPS.map((g, i) => (
          <p
            key={g.title}
            style={{
              margin: 0,
              padding: "16px 0 18px",
              borderTop: i === 0 ? DIVIDE : HAIR,
              fontFamily: "var(--font-serif)",
              fontSize: 16.5,
              lineHeight: 1.55,
              color: INK_2,
            }}
          >
            {/* In the margin at 1024px and up; the list after the gaps carries it below that. */}
            <span
              className="sidenote note mk-note"
              data-kind="cut"
              aria-hidden="true"
              style={{ ["--mk-delay" as string]: `${220 + i * 260}ms` } as CSSProperties}
            >
              <GapNoteBody gap={g} n={i + 1} />
            </span>
            <span
              style={{
                display: "block",
                margin: "0 0 4px",
                fontSize: 18.5,
                fontWeight: 540,
                lineHeight: 1.35,
                letterSpacing: "-0.006em",
                color: INK,
              }}
            >
              {g.title}
              <Ref n={i + 1} kind="cut" />
            </span>
            {g.body}
          </p>
        ))}
        <ol className="proof-endnotes" aria-label="What would close each gap">
          {GAPS.map((g, i) => (
            <li key={g.title} className="note" data-kind="cut">
              <GapNoteBody gap={g} n={i + 1} />
            </li>
          ))}
        </ol>
      </Galley>

      <div style={{ margin: "clamp(22px, 2.4vw, 32px) 0 0", paddingTop: "clamp(18px, 2vw, 24px)", borderTop: DIVIDE }}>
        <p
          style={{
            margin: 0,
            maxWidth: "34ch",
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(21px, 2vw, 26px)",
            fontWeight: 500,
            lineHeight: 1.3,
            letterSpacing: "-0.012em",
            color: INK,
            textWrap: "balance",
          }}
        >
          Failing honestly beats succeeding vaguely. A padded list costs you the call.
        </p>
      </div>
    </div>
  );
}

/* ── the figure ──────────────────────────────────────────────────────────── */

export function OutputViews() {
  const [view, setView] = useState<View>("pipeline");
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const last = TABS.length - 1;
    let next: number;
    if (e.key === "ArrowRight") next = i === last ? 0 : i + 1;
    else if (e.key === "ArrowLeft") next = i === 0 ? last : i - 1;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = last;
    else return;
    e.preventDefault();
    setView(TABS[next].id);
    tabRefs.current[next]?.focus();
  };

  return (
    <figure style={{ margin: 0 }}>
      <div role="tablist" aria-label="What a run returns" className="tabs">
        {TABS.map((tab, i) => {
          const on = view === tab.id;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              className="tab"
              aria-selected={on}
              aria-controls={`panel-${tab.id}`}
              tabIndex={on ? 0 : -1}
              onClick={() => setView(tab.id)}
              onKeyDown={(e) => onTabKey(e, i)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="board" style={{ padding: "clamp(12px, 2vw, 28px)" }}>
        <div role="tabpanel" id="panel-pipeline" aria-labelledby="tab-pipeline" hidden={view !== "pipeline"} className="view-panel">
          <PipelineSheet />
        </div>

        <div
          role="tabpanel"
          id="panel-export"
          aria-labelledby="tab-export"
          hidden={view !== "export"}
          className="view-panel"
          style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: GAP }}
        >
          <ExportFiles />
        </div>

        <div role="tabpanel" id="panel-gap" aria-labelledby="tab-gap" hidden={view !== "gap"} tabIndex={0} className="view-panel">
          <GapSheet />
        </div>
      </div>

      <figcaption
        style={{
          margin: "14px 0 0",
          maxWidth: "72ch",
          fontSize: "var(--text-note)",
          lineHeight: 1.5,
          color: GRAPHITE,
        }}
      >
        Illustrative leads. Every claim traces to a source and a retrieval time — a stale fact
        loses the call.
      </figcaption>
    </figure>
  );
}
