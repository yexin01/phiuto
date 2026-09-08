"use client";

import { useState } from "react";

const INK = "#201e1d";
const ACCENT = "#ec3013";
const DEEP = "#ae1800";
const MUTE = "rgba(32,30,29,0.55)";

const PIPELINE_COLS = "2fr 1.5fr 1.4fr 1.5fr 0.8fr 1fr";
const SHEET_COLS = "1.5fr 1fr 1fr 1.2fr 1fr 1fr 0.7fr 0.7fr";

type View = "pipeline" | "export" | "gap";

const TABS: { id: View; label: string }[] = [
  { id: "pipeline", label: "Pipeline — the seller" },
  { id: "export", label: "Export — sheet · JSON · CRM" },
  { id: "gap", label: "Gap report — the honest half" },
];

const PIPELINE_HEADERS = ["Company", "Person", "Role — dated", "Signal", "Conf.", "Provenance"];

type Lead = {
  co: string;
  person: string;
  /** Set when no person could be established — the cell reads as a gap, not a blank. */
  personGap?: boolean;
  role: string;
  confirmed: string;
  signal: React.ReactNode;
  conf: string;
  confGap?: boolean;
  sources: string;
};

/** Illustrative leads in the shape a finished run actually returns. */
const LEADS: Lead[] = [
  {
    co: "Nordpump Industri AB",
    person: "Karin Ahlberg",
    role: "Hållbarhetschef",
    confirmed: "· confirmed Jun 2026",
    signal: (
      <>
        <b style={{ color: ACCENT }}>✓</b> CSRD scope
      </>
    ),
    conf: "96%",
    sources: "4 sources",
  },
  {
    co: "Svea Flow Systems AB",
    person: "Marcus Lind",
    role: "CFO",
    confirmed: "· confirmed Aug 2026",
    signal: (
      <>
        <b style={{ color: ACCENT }}>✓</b> hiring ESG role
      </>
    ),
    conf: "94%",
    sources: "5 sources",
  },
  {
    co: "Baltika Pumpteknik AB",
    person: "Elin Sjöberg",
    role: "Head of Sustainability",
    confirmed: "· confirmed May 2026",
    signal: "news — first report",
    conf: "92%",
    sources: "3 sources",
  },
  {
    co: "Kalmar Processpump AB",
    person: "Johan Wikström",
    role: "Ekonomichef",
    confirmed: "· confirmed Jul 2026",
    signal: <span style={{ color: DEEP }}>competitor footprint</span>,
    conf: "91%",
    sources: "4 sources",
  },
  {
    co: "Götaverk Hydraulik AB",
    person: "no person publicly identifiable",
    personGap: true,
    role: "—",
    confirmed: "· company_only",
    signal: "in gap report",
    conf: "—",
    confGap: true,
    sources: "2 sources",
  },
];

const SHEET_HEADERS = [
  "company",
  "org_nr",
  "person",
  "role",
  "role_confirmed",
  "signal",
  "confidence",
  "source_count",
];

/** The same leads as the flat file that lands in a sheet without mapping. */
const SHEET_ROWS: (string | null)[][] = [
  [
    "Nordpump Industri AB",
    "556610-2314",
    "Karin Ahlberg",
    "Hållbarhetschef",
    "2026-06-14",
    "csrd_scope",
    "0.96",
    "4",
  ],
  [
    "Svea Flow Systems AB",
    "556201-8890",
    "Marcus Lind",
    "CFO",
    "2026-08-02",
    "hiring_esg",
    "0.94",
    "5",
  ],
  [
    "Baltika Pumpteknik AB",
    "556744-1207",
    "Elin Sjöberg",
    "Head of Sustainability",
    "2026-05-21",
    "first_report",
    "0.92",
    "3",
  ],
];

/** The incomplete row, carried in the export rather than dropped from it. `null` is an honest blank. */
const SHEET_GAP_ROW: (string | null)[] = [
  "Götaverk Hydraulik AB",
  "556318-4402",
  null,
  "company_only",
  null,
  "csrd_scope",
  null,
  "2",
];

const GAP_TILES: { label: string; value: string; accent?: boolean }[] = [
  { label: "Goal", value: "50" },
  { label: "Delivered", value: "41", accent: true },
  { label: "Company only", value: "9" },
  { label: "Spent", value: "€0" },
];

type Gap = {
  n: string;
  title: string;
  body: React.ReactNode;
  tried?: string;
  close?: string;
};

/** What the run could not complete, why, and what it would take to close it. */
const GAPS: Gap[] = [
  {
    n: "9",
    title: "Company fits — no person publicly identifiable",
    body: (
      <>
        Delivered as <code style={{ fontFamily: "ui-monospace,monospace", fontSize: 13 }}>company_only</code>,
        counted separately, never padded with a plausible name.
      </>
    ),
    tried: "Tried: team pages · management pages · press · filings · annual reports",
    close: "your own network account, or paid data — ~€120, est. 6 of 9",
  },
  {
    n: "3",
    title: "Role older than your freshness bar",
    body: "Your bar is six months. These are delivered as unverified rather than presented as fact.",
    close: "a €4 re-check each, or call and ask them yourself",
  },
  {
    n: "1",
    title: "Contradictory title across two sources",
    body: "Both are shown with their sources. Neither is guessed, and the lead is flagged before you open with it.",
    tried: "Tried: company website (2025) · press release (2026)",
  },
];

const pipelineHeaderCell = (i: number): React.CSSProperties => ({
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  color: MUTE,
  ...(i >= 4 ? { textAlign: "right" as const } : null),
});

const sheetHeaderCell: React.CSSProperties = {
  fontSize: 11.5,
  fontWeight: 800,
  letterSpacing: "0.06em",
  textTransform: "uppercase",
  color: MUTE,
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
};

const sheetCell: React.CSSProperties = {
  fontSize: 13,
  color: "rgba(32,30,29,0.85)",
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
};

const CAPS: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: MUTE,
};

const FORMAT_CHIP: React.CSSProperties = {
  border: "1px solid rgba(32,30,29,0.4)",
  padding: "5px 10px",
  fontSize: 11.5,
  fontWeight: 800,
};

const CRM_CHIP: React.CSSProperties = {
  border: "1px solid rgba(32,30,29,0.4)",
  padding: "6px 12px",
  fontSize: 12.5,
  fontWeight: 800,
};

const comment = (text: string) => <span style={{ color: "rgba(243,242,242,0.45)" }}>{text}</span>;

/**
 * What a run hands back, in the three shapes it is read in: the pipeline the
 * seller works, the file and record everything else consumes, and the gap
 * report — the half of the answer nobody else ships.
 *
 * All three panels stay mounted and the inactive ones are `hidden`, so each
 * tab's `aria-controls` always resolves. The tables are CSS grids rather than
 * `<table>`s, so they carry the table roles explicitly.
 */
export function OutputViews() {
  const [view, setView] = useState<View>("pipeline");

  return (
    <div data-reveal="0" style={{ maxWidth: 1080 }}>
      <div
        role="tablist"
        aria-label="What a run returns"
        style={{
          display: "flex",
          flexWrap: "wrap",
          border: "1px solid rgba(32,30,29,0.4)",
          borderBottom: 0,
          width: "max-content",
          maxWidth: "100%",
        }}
      >
        {TABS.map((tab, i) => {
          const on = view === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              aria-selected={on}
              aria-controls={`panel-${tab.id}`}
              onClick={() => setView(tab.id)}
              style={{
                cursor: "pointer",
                border: "none",
                borderLeft: i > 0 ? "1px solid rgba(32,30,29,0.4)" : undefined,
                fontFamily: "var(--font-heading)",
                fontSize: 14,
                fontWeight: 800,
                padding: "11px 20px",
                background: on ? INK : "transparent",
                color: on ? "#f3f2f2" : INK,
                transition: "background 0.2s, color 0.2s",
              }}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* ── the pipeline the seller works ─────────────────────────────── */}
      <div
        role="tabpanel"
        id="panel-pipeline"
        aria-labelledby="tab-pipeline"
        hidden={view !== "pipeline"}
        data-scroll-x
        tabIndex={0}
        style={{ border: `2px solid ${INK}`, background: "#f3f2f2" }}
      >
        <div role="table" aria-label="The pipeline — sample leads" style={{ minWidth: 900 }}>
          <div
            role="row"
            style={{
              display: "grid",
              gridTemplateColumns: PIPELINE_COLS,
              gap: 16,
              padding: "12px 20px",
              borderBottom: "2px solid rgba(32,30,29,0.4)",
            }}
          >
            {PIPELINE_HEADERS.map((h, i) => (
              <span key={h} role="columnheader" style={pipelineHeaderCell(i)}>
                {h}
              </span>
            ))}
          </div>
          {LEADS.map((r, i) => (
            <div
              key={r.co}
              role="row"
              className="table-row"
              style={{
                display: "grid",
                gridTemplateColumns: PIPELINE_COLS,
                gap: 16,
                padding: "13px 20px",
                borderBottom:
                  i < LEADS.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
              }}
            >
              <span role="cell" style={{ fontSize: 15, fontWeight: 700 }}>
                {r.co}
              </span>
              <span role="cell" style={{ fontSize: 14.5 }}>
                {r.personGap ? <span style={{ color: DEEP }}>{r.person}</span> : r.person}
              </span>
              <span role="cell" style={{ fontSize: 14, color: "rgba(32,30,29,0.75)" }}>
                {r.role} <span style={{ color: "rgba(32,30,29,0.5)" }}>{r.confirmed}</span>
              </span>
              <span role="cell" style={{ fontSize: 14 }}>
                {r.signal}
              </span>
              <span
                role="cell"
                style={{
                  fontSize: 14,
                  fontWeight: 700,
                  textAlign: "right",
                  ...(r.confGap ? { color: DEEP } : null),
                }}
              >
                {r.conf}
              </span>
              <span
                role="cell"
                style={{ fontSize: 13, color: MUTE, textAlign: "right" }}
              >
                {r.sources}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* ── the file, the record and the CRM push ─────────────────────── */}
      <div
        role="tabpanel"
        id="panel-export"
        aria-labelledby="tab-export"
        hidden={view !== "export"}
        style={{ display: view === "export" ? "flex" : undefined, flexDirection: "column", gap: 8 }}
      >
        <div style={{ border: `2px solid ${INK}`, background: "#f3f2f2" }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              flexWrap: "wrap",
              padding: "11px 16px",
              borderBottom: "1px solid rgba(32,30,29,0.4)",
            }}
          >
            <span style={CAPS}>phiuto_csrd_sweden_2026-09.csv — 50 rows</span>
            <span style={{ display: "inline-flex", gap: 6, flexWrap: "wrap" }}>
              {["CSV", "Google Sheets", "Excel"].map((f) => (
                <span key={f} style={FORMAT_CHIP}>
                  {f}
                </span>
              ))}
            </span>
          </div>

          <div data-scroll-x tabIndex={0}>
            <div role="table" aria-label="The export sheet — sample rows" style={{ minWidth: 840 }}>
              <div
                role="row"
                style={{
                  display: "grid",
                  gridTemplateColumns: SHEET_COLS,
                  gap: 12,
                  padding: "10px 16px",
                  borderBottom: "1px solid rgba(32,30,29,0.4)",
                  background: "#eae9e9",
                }}
              >
                {SHEET_HEADERS.map((h) => (
                  <span key={h} role="columnheader" style={sheetHeaderCell}>
                    {h}
                  </span>
                ))}
              </div>
              {SHEET_ROWS.map((row) => (
                <div
                  key={row[0]}
                  role="row"
                  style={{
                    display: "grid",
                    gridTemplateColumns: SHEET_COLS,
                    gap: 12,
                    padding: "10px 16px",
                    borderBottom: "1px solid rgba(32,30,29,0.25)",
                  }}
                >
                  {row.map((cell, i) => (
                    <span key={SHEET_HEADERS[i]} role="cell" style={sheetCell}>
                      {cell}
                    </span>
                  ))}
                </div>
              ))}
              {/* the incomplete row ships too, with its blanks left blank */}
              <div
                role="row"
                style={{
                  display: "grid",
                  gridTemplateColumns: SHEET_COLS,
                  gap: 12,
                  padding: "10px 16px",
                }}
              >
                {SHEET_GAP_ROW.map((cell, i) => (
                  <span
                    key={SHEET_HEADERS[i]}
                    role="cell"
                    style={{ ...sheetCell, ...(i >= 2 ? { color: DEEP } : null) }}
                  >
                    {cell ?? <span style={{ color: "rgba(32,30,29,0.3)" }}>—</span>}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div
            style={{
              padding: "11px 16px",
              borderTop: "1px solid rgba(32,30,29,0.4)",
              fontSize: 12.5,
              color: MUTE,
            }}
          >
            Empty cells are empty on purpose. A blank beats a guess.
          </div>
        </div>

        <div
          data-cols
          style={{
            display: "grid",
            gridTemplateColumns: "7fr 5fr",
            gap: 8,
            alignItems: "start",
          }}
        >
          <pre
            data-scroll-x
            tabIndex={0}
            style={{
              margin: 0,
              border: `2px solid ${INK}`,
              background: INK,
              color: "#f3f2f2",
              padding: "24px 26px",
              fontFamily: "var(--font-mono)",
              fontSize: 13,
              lineHeight: 1.65,
            }}
          >
{`{
  "goal_id": "g_2481",
  "status": "delivered",            `}{comment("// stops on criteria, not on steps")}{`
  "qualifying": 41, "company_only": 9, "spend_eur": 0,
  "lead": {
    "company":  { "name": "Nordpump Industri AB", "org_nr": "556610-2314" },
    "person":   { "name": "Karin Ahlberg",
                  "role": { "title": "Hållbarhetschef", "confidence": 0.96,
                            "confirmed": "2026-06-14",
                            "evidence": ["nordpump.se/om-oss", "profile/confirm"] } },
    "signals":  [ { "type": "regulatory_obligation", "strength": "strong" } ],
    "opener":   "draft — you rewrite it. Nothing is ever sent by Phiuto."
  },
  "gaps": [ { "reason": "person_not_publicly_identifiable", "count": 9 } ]
}`}
          </pre>

          <div
            style={{
              border: "1px solid rgba(32,30,29,0.4)",
              padding: "20px 22px",
              display: "flex",
              flexDirection: "column",
              gap: 12,
            }}
          >
            <span style={CAPS}>CRM push — HubSpot · Pipedrive</span>
            <span style={{ fontSize: 15, lineHeight: 1.55, color: "rgba(32,30,29,0.82)" }}>
              41 contacts and 41 companies created, deduplicated against what you already have.
              Evidence links and the confidence number land on the record, so the next person to
              open it sees why it&#39;s there.
            </span>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <span
                style={{
                  ...CRM_CHIP,
                  border: `1px solid ${ACCENT}`,
                  background: "#fff2ef",
                  color: DEEP,
                }}
              >
                32 created
              </span>
              <span style={CRM_CHIP}>9 matched to existing</span>
              <span style={CRM_CHIP}>0 duplicates written</span>
            </div>
          </div>
        </div>
      </div>

      {/* ── the gap report ────────────────────────────────────────────── */}
      <div
        role="tabpanel"
        id="panel-gap"
        aria-labelledby="tab-gap"
        hidden={view !== "gap"}
        style={{ border: `2px solid ${INK}`, background: "#f3f2f2" }}
      >
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))",
            borderBottom: "1px solid rgba(32,30,29,0.4)",
          }}
        >
          {GAP_TILES.map((t, i) => (
            <div
              key={t.label}
              style={{
                padding: "16px 20px",
                borderRight:
                  i < GAP_TILES.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
              }}
            >
              <div
                style={{
                  fontSize: 11.5,
                  fontWeight: 800,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color: t.accent ? ACCENT : MUTE,
                }}
              >
                {t.label}
              </div>
              <div
                style={{
                  fontSize: 26,
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  marginTop: 4,
                  ...(t.accent ? { color: ACCENT } : null),
                }}
              >
                {t.value}
              </div>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: 20 }}>
          {GAPS.map((g) => (
            <div
              key={g.title}
              style={{
                border: "1px solid rgba(32,30,29,0.4)",
                padding: "20px 22px",
                display: "grid",
                gridTemplateColumns: "auto 1fr",
                gap: 18,
                alignItems: "start",
              }}
            >
              <span
                style={{
                  fontSize: "clamp(30px,3.4vw,44px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1,
                  color: ACCENT,
                }}
              >
                {g.n}
              </span>
              <span style={{ minWidth: 0 }}>
                <b style={{ fontSize: 16.5, fontWeight: 800, display: "block", margin: "0 0 6px" }}>
                  {g.title}
                </b>
                <span
                  style={{
                    fontSize: 14.5,
                    lineHeight: 1.55,
                    color: "rgba(32,30,29,0.78)",
                    display: "block",
                  }}
                >
                  {g.body}
                </span>
                {g.tried && (
                  <span
                    style={{
                      fontSize: 13,
                      lineHeight: 1.5,
                      color: MUTE,
                      display: "block",
                      marginTop: 8,
                    }}
                  >
                    {g.tried}
                  </span>
                )}
                {g.close && (
                  <span
                    style={{
                      fontSize: 13.5,
                      lineHeight: 1.5,
                      display: "block",
                      marginTop: 8,
                      borderTop: "1px solid rgba(32,30,29,0.25)",
                      paddingTop: 8,
                    }}
                  >
                    <b style={{ fontWeight: 800 }}>What would close it:</b> {g.close}
                  </span>
                )}
              </span>
            </div>
          ))}
        </div>

        <div
          style={{
            padding: "18px 20px",
            background: INK,
            color: "#f3f2f2",
            fontSize: 16,
            fontWeight: 800,
            lineHeight: 1.45,
          }}
        >
          Failing honestly beats succeeding vaguely.{" "}
          <span style={{ color: "#ff9783" }}>A padded list costs you the call.</span>
        </div>
      </div>

      <p style={{ fontSize: 14, color: "rgba(32,30,29,0.5)", margin: "14px 0 0" }}>
        Illustrative leads, real structure. Every claim traces to a source and a retrieval time, and
        every role is dated — a wrong job title loses the call.
      </p>
    </div>
  );
}
