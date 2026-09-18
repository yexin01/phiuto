"use client";

import { useState } from "react";

import { ACCENT, ACCENT_DEEP, ACCENT_TINT, BG, INK, SURFACE, SURFACE_SOFT, ink } from "@/lib/tokens";

/** Local alias kept so the many call sites below read unchanged. */
const DEEP = ACCENT_DEEP;

const DIVIDER = ink(0.4);
const HAIRLINE = ink(0.25);

type Lead = {
  name: string;
  company: string;
  role: string;
  fit: string;
  stage: string;
  /** How many independent sources stand behind the record. */
  prov: number;
  /** Criterion, the evidence for it, and the computed confidence. */
  why: { t: string; ev: string; c: string }[];
  /** What we could not stand behind — always shown, never padded over. */
  not: { t: string; ev: string }[];
  signals: { t: string; d: string }[];
  team: string;
  comp: string;
};

/**
 * Three leads in the shape a finished run returns them — including the one
 * where no person could be established, which is delivered as a gap report
 * rather than dropped or guessed at.
 */
const LEADS: Lead[] = [
  {
    name: "Karin Ahlberg",
    company: "Nordpump Industri AB",
    role: "Hållbarhetschef",
    fit: "96%",
    stage: "meeting",
    prov: 7,
    why: [
      { t: "In CSRD scope from FY2026", ev: "register + filing", c: "0.98" },
      { t: "Owns reporting — role confirmed 14 Jun 2026", ev: "team page + profile", c: "0.96" },
      { t: "No reporting tool visible", ev: "4 sources, absence recorded", c: "0.71" },
      { t: "Not an existing customer", ev: "your exclusion list", c: "1.00" },
    ],
    not: [
      { t: "Tenure before 2024 unverified", ev: "no dated source" },
      { t: "Direct line not published", ev: "never collected" },
    ],
    signals: [
      { t: "regulatory obligation · strong", d: "FY2026" },
      { t: "hiring ESG analyst · strong", d: "11 days ago" },
      { t: "news mention · moderate", d: "5 weeks ago" },
    ],
    team: "Karin — decision-maker · M. Ek (CFO) — sponsor · group finance — likely blocker",
    comp: "No footprint found. 3 sources checked, including two competitor case-study pages.",
  },
  {
    name: "Marcus Lind",
    company: "Svea Flow Systems AB",
    role: "CFO",
    fit: "91%",
    stage: "contacted",
    prov: 5,
    why: [
      { t: "Headcount and turnover inside your band", ev: "filed accounts 2025", c: "0.97" },
      { t: "Owns the budget — role confirmed 2 Aug 2026", ev: "filing + press", c: "0.93" },
      { t: "Hiring into sustainability", ev: "job post, 6 days old", c: "0.89" },
    ],
    not: [
      { t: "Sustainability lead not publicly identifiable", ev: "CFO used as entry instead" },
      { t: "Scope status inferred, not filed", ev: "flagged as inferred" },
    ],
    signals: [
      { t: "hiring relevant role · strong", d: "6 days ago" },
      { t: "leadership change · moderate", d: "3 months ago" },
    ],
    team: "Marcus — decision-maker · board — sponsor · no influencer publicly identifiable",
    comp: "Competitor footprint: a case study naming a rival tool, 2024. Angle: renewal timing.",
  },
  {
    name: "No person found",
    company: "Götaverk Hydraulik AB",
    role: "company_only",
    fit: "—",
    stage: "gap report",
    prov: 2,
    why: [
      { t: "Company fits every hard criterion", ev: "register + filing", c: "0.95" },
      { t: "First report due this year", ev: "regulatory scope", c: "0.92" },
    ],
    not: [
      { t: "No decision-maker publicly identifiable", ev: "team, press, filings tried" },
      { t: "Delivered as company_only, never padded", ev: "counted separately" },
      { t: "Closing it: your own network account, or ~€14 of paid data", ev: "priced, your call" },
    ],
    signals: [{ t: "regulatory obligation · strong", d: "FY2026" }],
    team: "Not publicly visible — we say so rather than guess a name.",
    comp: "Not assessed — no person to assess it against.",
  },
];

const CAPS: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: ink(0.55),
};

const BLOCK: React.CSSProperties = {
  padding: "18px 22px",
  borderBottom: `1px solid ${HAIRLINE}`,
};

/**
 * The pipeline's lead list beside the record it opens. Picking a lead swaps the
 * whole right-hand panel — the criteria it met, what we could not stand behind,
 * the dated signals, the buying group and the competitor view.
 *
 * Hover is tracked in state rather than by a utility class: the hover colour
 * depends on whether the row is the selected one (which does not change at all),
 * so no single CSS rule covers both cases.
 */
export function LeadInspector() {
  const [picked, setPicked] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const lead = LEADS[picked];

  return (
    <div
      data-cols
      data-reveal="0"
      style={{
        display: "grid",
        gridTemplateColumns: "5fr 7fr",
        gap: 8,
        alignItems: "stretch",
        margin: "0 0 56px",
      }}
    >
      <div
        style={{
          border: `2px solid ${INK}`,
          background: BG,
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div style={{ ...CAPS, padding: "12px 18px", borderBottom: `1px solid ${DIVIDER}` }}>
          Leads — sorted by fit
        </div>

        {LEADS.map((l, i) => {
          const on = i === picked;
          return (
            <button
              key={l.name}
              type="button"
              // Selection is otherwise carried by background colour and weight
              // alone, neither of which reaches a screen reader.
              aria-pressed={on}
              onClick={() => setPicked(i)}
              onMouseEnter={() => setHovered(i)}
              onMouseLeave={() => setHovered((h) => (h === i ? null : h))}
              style={{
                textAlign: "left",
                cursor: "pointer",
                border: "none",
                borderBottom: `1px solid ${i === LEADS.length - 1 ? "transparent" : HAIRLINE}`,
                background: on ? ACCENT_TINT : hovered === i ? SURFACE : BG,
                fontFamily: "var(--font-heading)",
                padding: "16px 18px",
                display: "grid",
                gridTemplateColumns: "1fr auto",
                gap: "6px 14px",
                transition: "background 0.2s",
              }}
            >
              <span style={{ fontSize: 16, fontWeight: 800, color: on ? ACCENT : INK }}>
                {l.name}
              </span>
              <span
                style={{
                  fontSize: 15,
                  fontWeight: 800,
                  textAlign: "right",
                  color: l.fit === "—" ? DEEP : INK,
                }}
              >
                {l.fit}
              </span>
              <span style={{ fontSize: 13.5, color: ink(0.62) }}>{l.company}</span>
              <span
                style={{
                  fontSize: 11.5,
                  fontWeight: 800,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                  textAlign: "right",
                  color: l.stage === "gap report" ? DEEP : ink(0.5),
                }}
              >
                {l.stage}
              </span>
            </button>
          );
        })}

        <div
          style={{
            padding: "14px 18px",
            fontSize: 13.5,
            lineHeight: 1.5,
            color: ink(0.55),
          }}
        >
          Fit is measured against <i>your</i> criteria — not a vendor&#39;s generic score. Click a
          lead.
        </div>
      </div>

      <div
        style={{
          border: `2px solid ${INK}`,
          background: SURFACE_SOFT,
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "baseline",
            justifyContent: "space-between",
            gap: 16,
            flexWrap: "wrap",
            padding: "18px 22px",
            borderBottom: `1px solid ${DIVIDER}`,
          }}
        >
          <span>
            <b style={{ fontSize: 20, fontWeight: 800, display: "block" }}>{lead.name}</b>
            <span style={{ fontSize: 14.5, color: ink(0.7) }}>
              {lead.role} · {lead.company}
            </span>
          </span>
          <span style={{ textAlign: "right" }}>
            <b
              style={{
                fontSize: 24,
                fontWeight: 800,
                display: "block",
                color: lead.fit === "—" ? DEEP : ACCENT,
              }}
            >
              {lead.fit}
            </b>
            <span
              style={{
                fontSize: 11.5,
                fontWeight: 800,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: ink(0.5),
              }}
            >
              fit · {lead.prov} sources
            </span>
          </span>
        </div>

        <div style={BLOCK}>
          <div style={{ ...CAPS, margin: "0 0 10px" }}>
            Why this lead — criterion, evidence, confidence
          </div>
          {lead.why.map((w) => (
            <div
              key={w.t}
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 120px 52px",
                gap: 14,
                alignItems: "center",
                padding: "7px 0",
              }}
            >
              <span style={{ fontSize: 14.5, color: ink(0.85) }}>{w.t}</span>
              <span style={{ fontSize: 12.5, color: ink(0.5) }}>{w.ev}</span>
              <span
                style={{
                  fontSize: 14,
                  fontWeight: 800,
                  textAlign: "right",
                  color: Number(w.c) < 0.85 ? DEEP : INK,
                }}
              >
                {w.c}
              </span>
            </div>
          ))}
        </div>

        <div style={{ ...BLOCK, background: BG }}>
          <div style={{ ...CAPS, color: DEEP, margin: "0 0 10px" }}>
            Why not — what we could not stand behind
          </div>
          {lead.not.map((n) => (
            <div
              key={n.t}
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 150px",
                gap: 14,
                alignItems: "baseline",
                padding: "6px 0",
              }}
            >
              <span style={{ fontSize: 14.5, color: ink(0.85) }}>{n.t}</span>
              <span style={{ fontSize: 12.5, color: ink(0.5) }}>{n.ev}</span>
            </div>
          ))}
        </div>

        <div style={BLOCK}>
          <div style={{ ...CAPS, margin: "0 0 10px" }}>Signals — dated, with strength</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {lead.signals.map((s) => {
              const strong = s.t.indexOf("strong") > -1;
              return (
                <span
                  key={s.t}
                  style={{
                    border: `1px solid ${strong ? ACCENT : DIVIDER}`,
                    background: strong ? ACCENT_TINT : "transparent",
                    padding: "7px 12px",
                    fontSize: 13,
                    fontWeight: 700,
                    color: strong ? DEEP : ink(0.75),
                  }}
                >
                  {s.t} <span style={{ fontWeight: 400, opacity: 0.7 }}>· {s.d}</span>
                </span>
              );
            })}
          </div>
        </div>

        <div
          style={{
            padding: "18px 22px",
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 18,
          }}
        >
          <div>
            <div style={{ ...CAPS, margin: "0 0 8px" }}>Buying group</div>
            <span style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.8) }}>
              {lead.team}
            </span>
          </div>
          <div>
            <div style={{ ...CAPS, margin: "0 0 8px" }}>Competitor view</div>
            <span style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.8) }}>
              {lead.comp}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
