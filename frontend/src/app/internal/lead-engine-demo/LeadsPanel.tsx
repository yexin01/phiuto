"use client";

import { useMemo, useState } from "react";

import { ACCENT, ACCENT_DEEP, BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { CAPS, DIVIDER, FieldLabel, HAIRLINE, MONO } from "./ui";

const DEEP = ACCENT_DEEP;

/** The leads list + detail panel, in the same two-column shape as
 * `components/LeadInspector.tsx` elsewhere on the site. */
export function LeadsPanel({
  leads,
  onDraft,
  initialSelectedId,
}: {
  leads: Lead[];
  onDraft: (leadId: string) => void;
  initialSelectedId?: string;
}) {
  const [sort, setSort] = useState<"score" | "urgency">("score");
  const [selectedId, setSelectedId] = useState<string>(initialSelectedId ?? leads[0]?.id ?? "");

  const sorted = useMemo(
    () => [...leads].sort((a, b) => (sort === "urgency" ? b.urgScore - a.urgScore : b.score - a.score)),
    [leads, sort],
  );
  const selected = leads.find((l) => l.id === selectedId) ?? sorted[0];

  return (
    <div data-cols style={{ display: "grid", gridTemplateColumns: "5fr 7fr", gap: 8, alignItems: "stretch" }}>
      <div style={{ border: `2px solid ${INK}`, background: BG, display: "flex", flexDirection: "column" }}>
        <div
          style={{
            ...CAPS,
            padding: "12px 18px",
            borderBottom: `1px solid ${DIVIDER}`,
            display: "flex",
            alignItems: "center",
            gap: 10,
          }}
        >
          <span>{leads.length} leads</span>
          <span style={{ marginLeft: "auto", display: "inline-flex", gap: 6 }}>
            {(["score", "urgency"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSort(s)}
                aria-pressed={sort === s}
                style={{
                  cursor: "pointer",
                  border: `1px solid ${ink(0.3)}`,
                  background: sort === s ? INK : "transparent",
                  color: sort === s ? BG : INK,
                  fontSize: 10.5,
                  fontWeight: 800,
                  letterSpacing: "0.06em",
                  textTransform: "uppercase",
                  padding: "5px 8px",
                }}
              >
                {s === "score" ? "Best fit" : "Most urgent"}
              </button>
            ))}
          </span>
        </div>
        {sorted.map((l) => {
          const on = l.id === selected?.id;
          return (
            <button
              key={l.id}
              type="button"
              aria-pressed={on}
              onClick={() => setSelectedId(l.id)}
              className="row-hover"
              style={{
                textAlign: "left",
                cursor: "pointer",
                border: "none",
                borderBottom: `1px solid ${HAIRLINE}`,
                background: on ? "var(--color-accent-100)" : "transparent",
                fontFamily: "var(--font-heading)",
                padding: "13px 18px",
                display: "grid",
                gridTemplateColumns: "1fr auto",
                gap: "4px 12px",
              }}
            >
              <span style={{ fontSize: 14.5, fontWeight: 800, color: on ? ACCENT : INK }}>{l.company}</span>
              <span style={{ fontSize: 14, fontWeight: 800, color: l.namedContact ? INK : DEEP }}>{l.score}</span>
              <span style={{ fontSize: 12.5, color: ink(0.62) }}>
                {l.city} · {l.stage}
              </span>
              <span
                style={{
                  fontSize: 10.5,
                  fontWeight: 800,
                  letterSpacing: "0.06em",
                  textTransform: "uppercase",
                  textAlign: "right",
                  color: l.urgency === "High" ? ACCENT : ink(0.5),
                }}
              >
                {l.urgency}
              </span>
            </button>
          );
        })}
      </div>

      {selected && (
        <div style={{ border: `2px solid ${INK}`, background: SURFACE_SOFT, display: "flex", flexDirection: "column" }}>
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
              <b style={{ fontSize: 20, fontWeight: 800, display: "block" }}>{selected.company}</b>
              <span style={{ fontSize: 13.5, color: ink(0.7) }}>
                {selected.domain} · {selected.city} · {selected.employees} people · {selected.stage}
              </span>
            </span>
            <span style={{ textAlign: "right" }}>
              <b style={{ fontSize: 24, fontWeight: 800, display: "block", color: ACCENT }}>{selected.score}</b>
              <span style={{ ...CAPS, fontSize: 11 }}>fit · {selected.urgency.toLowerCase()} urgency</span>
            </span>
          </div>

          <div style={{ padding: "18px 22px", borderBottom: `1px solid ${HAIRLINE}` }}>
            <FieldLabel>Why this lead</FieldLabel>
            <p style={{ fontSize: 14.5, lineHeight: 1.6, color: ink(0.85), margin: 0 }}>{selected.why}</p>
            <p style={{ fontSize: 12.5, lineHeight: 1.5, color: ink(0.55), margin: "10px 0 0" }}>{selected.timing}</p>
          </div>

          <div style={{ padding: "18px 22px", borderBottom: `1px solid ${HAIRLINE}`, background: BG }}>
            <FieldLabel>
              <span style={{ color: DEEP }}>Why it might not work</span>
            </FieldLabel>
            <p style={{ fontSize: 14, lineHeight: 1.55, color: ink(0.8), margin: 0 }}>{selected.risk}</p>
          </div>

          <div style={{ padding: "18px 22px", borderBottom: `1px solid ${HAIRLINE}` }}>
            <FieldLabel>Signals — dated, with source</FieldLabel>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {selected.signals.map((s) => (
                <div key={`${s.type}-${s.days}`} style={{ display: "flex", gap: 10, fontSize: 13, lineHeight: 1.5 }}>
                  <span
                    style={{
                      flex: "none",
                      fontSize: 9.5,
                      fontWeight: 800,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      background: INK,
                      color: BG,
                      padding: "2px 7px",
                      height: "fit-content",
                    }}
                  >
                    {s.type}
                  </span>
                  <span style={{ color: ink(0.85) }}>
                    {s.text} <span style={{ color: ink(0.5) }}>· {s.ago} · {s.source}</span>
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div style={{ padding: "18px 22px", borderBottom: `1px solid ${HAIRLINE}` }}>
            <FieldLabel>Point of contact</FieldLabel>
            {selected.namedContact ? (
              <>
                <div style={{ fontSize: 16, fontWeight: 800 }}>{selected.contactName}</div>
                <div style={{ fontSize: 13, color: ink(0.65), marginBottom: 8 }}>
                  {selected.contactRole} · {selected.contactConf.toLowerCase()} confidence
                </div>
              </>
            ) : (
              <div style={{ fontSize: 15, fontWeight: 800, color: DEEP, marginBottom: 8 }}>
                No contact above your confidence floor — company only, not a guess.
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
              {selected.org.map((o) => (
                <div key={o.tag} style={{ display: "flex", alignItems: "baseline", gap: 8, fontSize: 12.5 }}>
                  <span style={{ ...CAPS, fontSize: 10, flex: "none", width: 66 }}>{o.tag}</span>
                  <span style={{ fontWeight: 700 }}>{o.name}</span>
                  <span style={{ color: ink(0.55) }}>{o.role}</span>
                  <span style={{ marginLeft: "auto", color: ink(0.5) }}>{o.note}</span>
                </div>
              ))}
            </div>
          </div>

          <div style={{ padding: "18px 22px", borderBottom: `1px solid ${HAIRLINE}`, background: BG }}>
            <FieldLabel>Deal band</FieldLabel>
            <div style={{ fontFamily: MONO, fontSize: 22, fontWeight: 700 }}>{selected.deal}</div>
            <p style={{ fontSize: 12.5, color: ink(0.6), margin: "5px 0 0" }}>{selected.dealBasis}</p>
          </div>

          <div style={{ padding: "18px 22px", display: "flex", flexDirection: "column", gap: 12 }}>
            <FieldLabel>Best way in</FieldLabel>
            <div style={{ fontSize: 15, fontWeight: 700, lineHeight: 1.3 }}>{selected.approachHeadline}</div>
            {selected.approach.map((a, i) => (
              <div key={i} style={{ display: "flex", gap: 9, fontSize: 13.5, lineHeight: 1.55, color: ink(0.82) }}>
                <span style={{ flex: "none", color: ACCENT, fontWeight: 700 }}>·</span>
                <span>{a}</span>
              </div>
            ))}
            <div style={{ border: `1px solid ${ink(0.3)}`, padding: 12, fontSize: 13.5, lineHeight: 1.55, fontStyle: "italic" }}>
              &ldquo;{selected.opener}&rdquo;
            </div>
            <button
              type="button"
              className="btn btn-accent"
              style={{ alignSelf: "flex-start", marginTop: 4, fontSize: 14, padding: "11px 20px" }}
              onClick={() => onDraft(selected.id)}
            >
              Draft outreach for this lead →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
