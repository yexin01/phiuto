"use client";

import { useMemo, useState } from "react";

import { ACCENT, ACCENT_DEEP, BG, INK, ink } from "@/lib/tokens";

import { CHANNELS, draftFor, type Channel, type Lead } from "./data";
import { CAPS, FieldLabel, MONO, SliderField } from "./ui";

const DEEP = ACCENT_DEEP;

/** Pick a lead, pick a channel, draft a first-touch message from that
 * lead's own evidence. Nothing here sends anything. */
export function OutreachPanel({ leads, initialLeadId }: { leads: Lead[]; initialLeadId: string }) {
  const named = useMemo(() => leads.filter((l) => l.namedContact), [leads]);
  const [leadId, setLeadId] = useState(initialLeadId);
  const [channel, setChannel] = useState<Channel>("email");
  const [warmth, setWarmth] = useState(70);
  const [sigLine, setSigLine] = useState(true);

  const lead = leads.find((l) => l.id === leadId) ?? named[0] ?? leads[0];
  const draft = lead ? draftFor(lead, channel, warmth, sigLine) : "";

  if (!lead) return null;

  return (
    <div data-cols style={{ display: "grid", gridTemplateColumns: "1fr 1.4fr", gap: 8, alignItems: "start" }}>
      <div style={{ border: `2px solid ${INK}`, background: BG, padding: 20, display: "flex", flexDirection: "column", gap: 16 }}>
        <div>
          <FieldLabel>Drafting for</FieldLabel>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
            {named.slice(0, 10).map((l) => (
              <button
                key={l.id}
                type="button"
                onClick={() => setLeadId(l.id)}
                aria-pressed={l.id === lead.id}
                style={{
                  cursor: "pointer",
                  fontSize: 12,
                  fontWeight: 700,
                  border: `1px solid ${l.id === lead.id ? INK : ink(0.3)}`,
                  background: l.id === lead.id ? INK : "transparent",
                  color: l.id === lead.id ? BG : INK,
                  padding: "5px 9px",
                }}
              >
                {l.company}
              </button>
            ))}
          </div>
        </div>
        <div>
          <FieldLabel>Channel</FieldLabel>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
            {CHANNELS.map((c) => (
              <button
                key={c.key}
                type="button"
                onClick={() => setChannel(c.key)}
                aria-pressed={channel === c.key}
                style={{
                  cursor: "pointer",
                  fontSize: 12.5,
                  fontWeight: 700,
                  border: `1px solid ${channel === c.key ? ACCENT : ink(0.3)}`,
                  background: channel === c.key ? "var(--color-accent-100)" : "transparent",
                  color: channel === c.key ? DEEP : INK,
                  padding: "7px 12px",
                }}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>
        {channel === "email" && (
          <div>
            <SliderField
              value={warmth}
              onChange={setWarmth}
              lo="Straight to the point"
              hi="Warm and contextual"
              valueLabel={warmth > 60 ? "Warm" : warmth > 30 ? "Even" : "Direct"}
            />
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, marginTop: 12, cursor: "pointer" }}>
              <input type="checkbox" checked={sigLine} onChange={(e) => setSigLine(e.target.checked)} />
              Include the &ldquo;reply tracking on&rdquo; signature line
            </label>
          </div>
        )}
        <p style={{ fontSize: 12, color: ink(0.55), margin: 0 }}>
          Drafted from this lead&#39;s own evidence — not a template. Nothing sends from this screen; this is a demo.
        </p>
      </div>

      <div style={{ border: `2px solid ${INK}`, background: INK, color: BG, padding: "22px 24px" }}>
        <div style={{ ...CAPS, color: "rgba(243,242,242,0.62)", marginBottom: 14 }}>
          {lead.company} · {CHANNELS.find((c) => c.key === channel)?.label}
        </div>
        <pre
          style={{
            margin: 0,
            fontFamily: MONO,
            fontSize: 13,
            lineHeight: 1.65,
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}
        >
          {draft}
        </pre>
      </div>
    </div>
  );
}
