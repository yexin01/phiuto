"use client";

import { useState } from "react";

const INK = "#201e1d";
const ACCENT = "#ec3013";
const ALERT = "#ae1800";
const MUTE = "rgba(32,30,29,0.5)";
const COLS = "1.5fr 1.5fr 1.6fr 1.5fr 1fr";

type View = "workspace" | "csv" | "api";

const TABS: { id: View; label: string }[] = [
  { id: "workspace", label: "Workspace — where you work it" },
  { id: "csv", label: "CSV — column presets" },
  { id: "api", label: "JSON · API · MCP" },
];

const HEADERS = ["Company", "Who decides", "Address", "Reason to write", "On the brief"];

type Row = {
  co: string;
  who: string;
  role: string;
  email: string;
  state: "valid" | "catch_all" | "role_based" | "unknown";
  signal: string;
  when: string;
  weeks: string;
  moved?: boolean;
};

/** Illustrative records in the shape the product actually returns. */
const ROWS: Row[] = [
  {
    co: "Cedar Dental Group",
    who: "Maya Ortiz",
    role: "VP Operations",
    email: "m.ortiz@cedardental.com",
    state: "valid",
    signal: "changed employer",
    when: "6 d",
    weeks: "19 wk",
    moved: true,
  },
  {
    co: "Lakeshore Family Dental",
    who: "Ray Whitfield",
    role: "Owner",
    email: "r.whitfield@lakeshorefd.com",
    state: "valid",
    signal: "opened a second location",
    when: "3 wk",
    weeks: "19 wk",
  },
  {
    co: "Northgate Dental Arts",
    who: "Ellis Barnes",
    role: "Practice Manager",
    email: "e.barnes@northgatedental.com",
    state: "valid",
    signal: "hiring an operations manager",
    when: "11 d",
    weeks: "12 wk",
  },
  {
    co: "Prairie Smile Partners",
    who: "Dana Koh",
    role: "Owner",
    email: "d.koh@prairiesmile.com",
    state: "catch_all",
    signal: "—",
    when: "",
    weeks: "19 wk",
  },
  {
    co: "Copperfield Dental",
    who: "unresolved",
    role: "—",
    email: "info@copperfielddental.com",
    state: "role_based",
    signal: "—",
    when: "",
    weeks: "19 wk",
  },
];

const STATE_COLOR: Record<Row["state"], string> = {
  valid: INK,
  catch_all: ALERT,
  role_based: ALERT,
  unknown: MUTE,
};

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
  textAlign: i === 4 ? "right" : "left",
});

const comment = (text: string) => <span style={{ color: "rgba(243,242,242,0.45)" }}>{text}</span>;

/**
 * The same list in the three shapes it is actually consumed in — a working
 * surface, a flat file that lands in a CRM without mapping, and a record an
 * agent can read. All three panels stay mounted and the inactive ones are
 * `hidden`, so each tab's `aria-controls` always resolves. The table is a CSS
 * grid rather than a <table>, so it carries the table roles explicitly.
 */
export function OutputViews() {
  const [view, setView] = useState<View>("workspace");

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
        id="panel-workspace"
        aria-labelledby="tab-workspace"
        hidden={view !== "workspace"}
        data-scroll-x
        tabIndex={0}
        style={{ border: `2px solid ${INK}`, background: "#f3f2f2" }}
      >
        <div role="table" aria-label="The list — sample records" style={{ minWidth: 940 }}>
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
              key={r.co}
              role="row"
              className="table-row"
              style={{
                display: "grid",
                gridTemplateColumns: COLS,
                gap: 16,
                padding: "13px 20px",
                borderBottom: i < ROWS.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
                ...(r.moved ? { background: "#fff2ef" } : null),
              }}
            >
              <span role="cell" style={{ fontSize: 15, fontWeight: 700 }}>
                {r.co}
              </span>
              <span role="cell" style={{ fontSize: 14.5 }}>
                <span style={{ fontWeight: 600 }}>{r.who}</span>
                <span style={{ color: "rgba(32,30,29,0.55)", display: "block", fontSize: 13 }}>
                  {r.role}
                </span>
              </span>
              <span role="cell" style={{ fontSize: 13 }}>
                <span
                  style={{
                    fontFamily: "var(--font-mono)",
                    color: r.state === "valid" ? "rgba(32,30,29,0.8)" : MUTE,
                    display: "block",
                    overflowWrap: "anywhere",
                  }}
                >
                  {r.email}
                </span>
                <span
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontWeight: 700,
                    color: STATE_COLOR[r.state],
                  }}
                >
                  {r.state}
                </span>
              </span>
              <span role="cell" style={{ fontSize: 14, color: "rgba(32,30,29,0.8)" }}>
                {r.moved ? (
                  <b style={{ color: ACCENT, fontWeight: 800 }}>↺ {r.signal}</b>
                ) : (
                  r.signal
                )}
                {r.when && (
                  <span style={{ color: "rgba(32,30,29,0.5)", display: "block", fontSize: 12.5 }}>
                    {r.when} ago · source linked
                  </span>
                )}
              </span>
              <span
                role="cell"
                style={{
                  fontSize: 14,
                  textAlign: "right",
                  fontWeight: r.moved ? 800 : 400,
                  color: r.moved ? ACCENT : "rgba(32,30,29,0.62)",
                }}
              >
                {r.weeks}
              </span>
            </div>
          ))}
        </div>
      </div>

      <pre
        role="tabpanel"
        id="panel-csv"
        aria-labelledby="tab-csv"
        hidden={view !== "csv"}
        data-scroll-x
        tabIndex={0}
        style={preStyle}
      >
{`company_name,company_domain,company_employees,person_name,person_title,`}{comment("…")}{`
Cedar Dental Group,cedardental.com,24,Maya Ortiz,VP Operations,
Lakeshore Family Dental,lakeshorefd.com,11,Ray Whitfield,Owner,

`}{comment("// one row per person. flat, denormalised, no nested columns.")}{`
`}{comment("// email_status ships in the file — you filter before you send.")}{`
`}{comment("// column presets: HubSpot · Pipedrive · Salesforce · Attio")}
      </pre>

      <pre
        role="tabpanel"
        id="panel-api"
        aria-labelledby="tab-api"
        hidden={view !== "api"}
        data-scroll-x
        tabIndex={0}
        style={preStyle}
      >
{`{
  "person_id": "p_84f21",          `}{comment("// stable across employers — a job change is a diff, not a bounce")}{`
  "name": "Maya Ortiz",
  "employment": {
    "company_domain": "cedardental.com",
    "title_raw": "VP Operations",  "seniority": "vp",  "department": "operations",
    "start_date": "2026-07-01",    "previous": "northgatedental.com"
  },
  "work_email": {
    "address": "m.ortiz@cedardental.com",
    "status": "valid",             `}{comment("// enum, never a boolean")}{`
    "confidence": 94, "verified_at": "2026-09-02T09:14Z"
  },
  "signals": [
    { "type": "job_change", "detected_at": "2026-09-01",
      "source_url": "cedardental.com/about/leadership", "decay_days": 90 }
  ],
  "provenance": { "collection_method": "logged_out_fetch", "collected_at": "2026-09-01" },
  "retention_expires_at": "2029-09-01"   `}{comment("// does not restart on refresh")}{`
}`}
      </pre>

      <p style={{ fontSize: 14, color: "rgba(32,30,29,0.5)", margin: "14px 0 0" }}>
        Illustrative records, real structure. Every field carries where it came from, how, and
        when — and an address carries a state rather than a checkmark.
      </p>
    </div>
  );
}
