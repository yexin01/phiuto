"use client";

import { useState } from "react";

const INK = "#201e1d";
const ALERT = "#ae1800";
const COLS = "2.1fr 1.1fr 1.2fr 0.9fr 0.8fr 0.8fr 1fr";

type View = "table" | "json" | "agent";

const TABS: { id: View; label: string }[] = [
  { id: "table", label: "Table — humans" },
  { id: "json", label: "JSON — ingestion" },
  { id: "agent", label: "Response — AI agents" },
];

const HEADERS = ["Company", "Org.nr", "ISO 9001", "Revenue", "Port", "Conf.", "Provenance"];

const ROWS = [
  { name: "Nordpump Industri AB", org: "556610-2314", iso: true, rev: "€24.6M", port: "31 km", conf: "97%", src: "6 sources" },
  { name: "Svea Flow Systems AB", org: "556482-0917", iso: true, rev: "€41.2M", port: "12 km", conf: "96%", src: "7 sources" },
  { name: "Baltika Pumpteknik AB", org: "556733-4451", iso: true, rev: "€22.9M", port: "48 km", conf: "94%", src: "5 sources" },
  { name: "Kalmar Processpump AB", org: "556201-7783", iso: true, rev: "€35.7M", port: "22 km", conf: "96%", src: "6 sources" },
  { name: "Götaverk Hydraulik AB", org: "556905-1148", iso: false, rev: "€18.3M", port: "9 km", conf: "71%", src: "3 sources" },
];

const preStyle: React.CSSProperties = {
  margin: 0,
  border: `2px solid ${INK}`,
  background: INK,
  color: "#f3f2f2",
  padding: "24px 26px",
  fontFamily: "var(--font-mono)",
  fontSize: 13,
  lineHeight: 1.65,
};

const headerCell = (i: number): React.CSSProperties => ({
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.55)",
  textAlign: i >= 3 ? "right" : "left",
});

const comment = (text: string) => <span style={{ color: "rgba(243,242,242,0.45)" }}>{text}</span>;

/**
 * The same delivered dataset in three shapes — a table for people, JSON for a
 * pipeline, a structured response for an agent. One contract, three readers:
 * that equivalence is the point of the section.
 *
 * All three panels stay mounted and the inactive ones are `hidden`, so the
 * tabs' `aria-controls` always point at an element that exists. The table is a
 * CSS grid rather than a <table>, so it carries the table roles explicitly —
 * without them the column headers are not associated with their cells.
 */
export function ResultViews() {
  const [view, setView] = useState<View>("table");

  return (
    <div data-reveal="0" style={{ maxWidth: 1080 }}>
      <div
        role="tablist"
        aria-label="Output format"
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

      <div
        role="tabpanel"
        id="panel-table"
        aria-labelledby="tab-table"
        hidden={view !== "table"}
        data-scroll-x
        tabIndex={0}
        style={{ border: `2px solid ${INK}`, background: "#f3f2f2" }}
      >
        <div role="table" aria-label="Delivered dataset — sample records" style={{ minWidth: 900 }}>
          <div
            role="row"
            style={{
              display: "grid",
              gridTemplateColumns: COLS,
              gap: 16,
              padding: "12px 20px",
              borderBottom: "2px solid rgba(32,30,29,0.4)",
            }}
          >
            {HEADERS.map((h, i) => (
              <span key={h} role="columnheader" style={headerCell(i)}>
                {h}
              </span>
            ))}
          </div>
          {ROWS.map((r, i) => (
            <div
              key={r.org}
              role="row"
              className="table-row"
              style={{
                display: "grid",
                gridTemplateColumns: COLS,
                gap: 16,
                padding: "13px 20px",
                borderBottom: i < ROWS.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
              }}
            >
              <span role="cell" style={{ fontSize: 15, fontWeight: 700 }}>
                {r.name}
              </span>
              <span
                role="cell"
                style={{ fontFamily: "var(--font-mono)", fontSize: 13.5, color: "rgba(32,30,29,0.7)" }}
              >
                {r.org}
              </span>
              {r.iso ? (
                <span role="cell" style={{ fontSize: 14 }}>
                  <b style={{ color: "#ec3013" }}>✓</b> verified
                </span>
              ) : (
                <span role="cell" style={{ fontSize: 14, color: ALERT }}>
                  ! in gap report
                </span>
              )}
              <span role="cell" style={{ fontSize: 14, textAlign: "right" }}>
                {r.rev}
              </span>
              <span role="cell" style={{ fontSize: 14, textAlign: "right" }}>
                {r.port}
              </span>
              <span
                role="cell"
                style={{
                  fontSize: 14,
                  fontWeight: 700,
                  textAlign: "right",
                  ...(r.iso ? null : { color: ALERT }),
                }}
              >
                {r.conf}
              </span>
              <span
                role="cell"
                style={{ fontSize: 13, color: "rgba(32,30,29,0.55)", textAlign: "right" }}
              >
                {r.src}
              </span>
            </div>
          ))}
        </div>
      </div>

      <pre
        role="tabpanel"
        id="panel-json"
        aria-labelledby="tab-json"
        hidden={view !== "json"}
        data-scroll-x
        tabIndex={0}
        style={preStyle}
      >
{`{
  "goal_id": "g_2481",
  "status": "delivered",            `}{comment("// stops on criteria, not on steps")}{`
  "coverage": 0.89,
  "spend_eur": 0,
  "entities": 500,
  "record": {
    "name": "Nordpump Industri AB",
    "org_nr": "556610-2314",
    "iso_9001":    { "value": true,     "confidence": 0.97,
                     "evidence": ["cert-register/2026-04", "site/quality"] },
    "revenue_eur": { "value": 24600000, "source": "filing/2025-AR",
                     "retrieved": "2026-08-09T14:02Z" }
  },
  "gaps": [ { "field": "iso_9001", "count": 7, "close_cost_eur": 120 } ]
}`}
      </pre>

      <pre
        role="tabpanel"
        id="panel-agent"
        aria-labelledby="tab-agent"
        hidden={view !== "agent"}
        data-scroll-x
        tabIndex={0}
        style={preStyle}
      >
<span style={{ color: "rgba(243,242,242,0.55)" }}>agent →</span>{` phiuto.acquire({ goal: "find 500 qualifying manufacturers…", budget_eur: 0 })

`}<span style={{ color: "#ff9783" }}>phiuto ←</span>{` {
  entities: 500,  coverage: 0.89,  verified_fields: 3214,
  schema: "supplier.v1",           `}{comment("// stable contract per goal type")}{`
  provenance: "per-field",
  gaps: [ { field: "iso_9001", count: 7, close_cost_eur: 120 } ]
}

`}<span style={{ color: "rgba(243,242,242,0.55)" }}>ready for context ingestion — the agent never needs to know which registry, API or website.</span>
      </pre>

      <p style={{ fontSize: 14, color: "rgba(32,30,29,0.5)", margin: "14px 0 0" }}>
        Sample output — illustrative records, real structure. Every cell traces to a source, a
        retrieval time and a transformation history.
      </p>
    </div>
  );
}
