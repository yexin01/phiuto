"use client";

import { useMemo, useState } from "react";

import { ACCENT, BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { BATTLECARDS, buildAccountBrief, buildInbound, buildMeetingPrep, runIcpQuery, type IcpResult } from "./growthData";
import { CAPS, CARD, FieldLabel, HAIRLINE, MONO } from "./ui";

type Tab = "icp" | "brief" | "prep" | "battle" | "inbound";
const TABS: { key: Tab; label: string }[] = [
  { key: "icp", label: "ICP tester" },
  { key: "brief", label: "Account brief" },
  { key: "prep", label: "Meeting prep" },
  { key: "battle", label: "Battlecards" },
  { key: "inbound", label: "Inbound triage" },
];

/** Five small "anytime" tools the sidebar in the prototype keeps under
 * Reach out / Qualify \u2014 grouped into one tabbed section here instead of a
 * second nav rail, since this site has no other app-shell precedent. */
export function ToolsPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const [tab, setTab] = useState<Tab>("icp");
  const brief = useMemo(() => buildAccountBrief(leads), [leads]);
  const prep = useMemo(() => buildMeetingPrep(leads), [leads]);
  const inbound = useMemo(() => buildInbound(leads), [leads]);

  return (
    <div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 20 }}>
        {TABS.map((t) => {
          const on = t.key === tab;
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              aria-pressed={on}
              style={{ fontSize: 12.5, fontWeight: 800, border: `1px solid ${on ? INK : ink(0.3)}`, background: on ? INK : "transparent", color: on ? BG : INK, padding: "8px 14px", cursor: "pointer" }}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {tab === "icp" && <IcpTester />}
      {tab === "brief" && <AccountBriefView brief={brief} />}
      {tab === "prep" && <MeetingPrepView prep={prep} />}
      {tab === "battle" && <BattlecardsView />}
      {tab === "inbound" && <InboundView rows={inbound} onOpenLead={onOpenLead} />}
    </div>
  );
}

function IcpTester() {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<IcpResult | null>(null);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16, maxWidth: 820 }}>
      <div style={CARD}>
        <FieldLabel>Paste a company, a domain, or a LinkedIn URL</FieldLabel>
        <div style={{ display: "flex", gap: 9, flexWrap: "wrap" }}>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. northvolt.com"
            style={{ flex: 1, minWidth: 220, border: `1px solid ${ink(0.3)}`, background: BG, color: INK, padding: "13px 14px", fontSize: 14.5, fontWeight: 500, fontFamily: "var(--font-heading)" }}
          />
          <button
            type="button"
            className="btn btn-accent"
            style={{ flex: "none", fontSize: 14, padding: "13px 24px" }}
            onClick={() => query.trim() && setResult(runIcpQuery(query))}
          >
            Test it
          </button>
        </div>
        <div style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.62), marginTop: 6 }}>
          Research Analyst reads their site, registry filing and job boards live. Nothing is looked up in a stored list.
        </div>
      </div>

      {result ? (
        <div style={CARD}>
          <div style={{ display: "flex", alignItems: "flex-end", gap: 18, flexWrap: "wrap", marginBottom: 18 }}>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 11.5, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", color: result.verdict === "Strong fit" ? ACCENT : ink(0.7), marginBottom: 8 }}>
                {result.verdict}
              </div>
              <h3 style={{ fontSize: "clamp(20px,3vw,30px)", fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1.1, margin: 0 }}>{result.headline}</h3>
              <div style={{ fontSize: 13, color: ink(0.7), marginTop: 8 }}>{result.name}</div>
            </div>
            <div style={{ marginLeft: "auto", textAlign: "right" }}>
              <div style={{ fontFamily: MONO, fontSize: 40, fontWeight: 700, letterSpacing: "-0.03em", lineHeight: 1, color: result.verdict === "Strong fit" ? ACCENT : INK }}>{result.score}</div>
              <div style={{ ...CAPS, fontSize: 10.5, marginTop: 5 }}>fit score</div>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 14, borderTop: `1px solid ${HAIRLINE}`, paddingTop: 16 }}>
            {result.reasons.map((r) => (
              <div key={r.k}>
                <div style={{ display: "flex", gap: 11, alignItems: "baseline" }}>
                  <span style={{ flex: "none", fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.6), width: 62 }}>{r.k}</span>
                  <span style={{ minWidth: 0, fontSize: 14.5, lineHeight: 1.5 }}>{r.v}</span>
                </div>
                <div style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.62), marginTop: 6, marginLeft: 73 }}>{r.s}</div>
              </div>
            ))}
          </div>
          <div style={{ marginTop: 18, background: SURFACE_SOFT, border: `1px solid ${ink(0.2)}`, padding: 15 }}>
            <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", textTransform: "uppercase", color: ACCENT, marginBottom: 8 }}>What would change my mind</div>
            {result.counters.map((c, i) => (
              <div key={i} style={{ fontSize: 13, lineHeight: 1.55, color: ink(0.85), marginBottom: 6 }}>
                {c}
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div style={{ border: `1px dashed ${ink(0.3)}`, padding: 34, textAlign: "center", color: ink(0.7) }}>
          <div style={{ fontSize: 14, fontWeight: 800, marginBottom: 5 }}>No verdict yet</div>
          <div style={{ fontSize: 12.5 }}>Every answer arrives with the page it came from, and with the case against it.</div>
        </div>
      )}
    </div>
  );
}

function AccountBriefView({ brief }: { brief: ReturnType<typeof buildAccountBrief> }) {
  if (!brief) return <EmptyNote text="No named lead yet to write a brief on — run it first." />;
  return (
    <div style={{ ...CARD, maxWidth: 820 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap", borderBottom: `1px solid ${HAIRLINE}`, paddingBottom: 16, marginBottom: 20 }}>
        <h3 style={{ fontSize: "clamp(22px,3vw,30px)", fontWeight: 800, letterSpacing: "-0.01em", margin: 0 }}>{brief.company}</h3>
        <span style={{ fontFamily: MONO, fontSize: 12, color: ink(0.7) }}>{brief.line}</span>
        <span style={{ marginLeft: "auto", fontSize: 11.5, fontWeight: 800, color: ink(0.7) }}>written by AE Support · one page</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        {brief.sections.map((s) => (
          <div key={s.h}>
            <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", textTransform: "uppercase", color: ink(0.6), marginBottom: 7 }}>{s.h}</div>
            <div style={{ fontSize: 15, lineHeight: 1.6 }}>{s.b}</div>
            <div style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.62), marginTop: 6 }}>{s.s}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function MeetingPrepView({ prep }: { prep: ReturnType<typeof buildMeetingPrep> }) {
  if (!prep) return <EmptyNote text="No meeting booked yet to prep for — run it and send outreach first." />;
  return (
    <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(300px,1fr))", gap: 16, alignItems: "start" }}>
      <div style={CARD}>
        <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", textTransform: "uppercase", color: ACCENT, marginBottom: 8 }}>{prep.when}</div>
        <div style={{ fontSize: 22, fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1.15, marginBottom: 18 }}>{prep.who}</div>
        <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", textTransform: "uppercase", color: ink(0.6), marginBottom: 10 }}>Run it like this</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {prep.agenda.map((a, i) => (
            <div key={i} style={{ display: "flex", gap: 10, fontSize: 14, lineHeight: 1.55 }}>
              <span style={{ flex: "none", color: ACCENT }}>—</span>
              <span>{a}</span>
            </div>
          ))}
        </div>
      </div>
      <div style={CARD}>
        <div style={{ fontSize: 13, fontWeight: 800, marginBottom: 14 }}>Four things to know before you join</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {prep.facts.map((f) => (
            <div key={f.k}>
              <div style={{ fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.6), marginBottom: 4 }}>{f.k}</div>
              <div style={{ fontSize: 14, lineHeight: 1.5 }}>{f.v}</div>
              <div style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.62), marginTop: 6 }}>{f.s}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function BattlecardsView() {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 8 }}>
      {BATTLECARDS.map((b) => (
        <div key={b.name} style={{ border: `1px solid ${ink(0.3)}`, padding: 20 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
            <span style={{ fontSize: 20, fontWeight: 800, letterSpacing: "-0.01em" }}>{b.name}</span>
            <span style={{ marginLeft: "auto", fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.65) }}>{b.kicker}</span>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div>
              <div style={{ fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: INK, marginBottom: 4 }}>When you win</div>
              <div style={{ fontSize: 13.5, lineHeight: 1.55 }}>{b.win}</div>
            </div>
            <div>
              <div style={{ fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ACCENT, marginBottom: 4 }}>When you lose</div>
              <div style={{ fontSize: 13.5, lineHeight: 1.55 }}>{b.lose}</div>
            </div>
            <div style={{ background: SURFACE_SOFT, border: `1px solid ${ink(0.2)}`, padding: 13 }}>
              <div style={{ fontSize: 10.5, fontWeight: 800, letterSpacing: "0.07em", textTransform: "uppercase", color: ink(0.6), marginBottom: 5 }}>Say this</div>
              <div style={{ fontSize: 13.5, lineHeight: 1.55 }}>{b.say}</div>
            </div>
            <div style={{ fontSize: 11, lineHeight: 1.45, color: ink(0.62) }}>{b.source}</div>
          </div>
        </div>
      ))}
    </div>
  );
}

function InboundView({ rows, onOpenLead }: { rows: ReturnType<typeof buildInbound>; onOpenLead: (leadId: string) => void }) {
  if (rows.length === 0) return <EmptyNote text="Nothing waiting yet — run it first." />;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 940 }}>
      {rows.map((i) => (
        <button
          key={i.leadId}
          type="button"
          onClick={() => onOpenLead(i.leadId)}
          className="row-hover"
          style={{ textAlign: "left", background: BG, border: `1px solid ${ink(0.25)}`, padding: "16px 18px", cursor: "pointer", display: "flex", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}
        >
          <span style={{ minWidth: 0, flex: 1 }}>
            <span style={{ display: "flex", alignItems: "baseline", gap: 9, flexWrap: "wrap" }}>
              <span style={{ fontSize: 14.5, fontWeight: 800 }}>{i.company}</span>
              <span style={{ fontSize: 12.5, color: ink(0.75) }}>{i.who}</span>
              <span style={{ fontSize: 12.5, color: ink(0.85) }}>{i.ask}</span>
            </span>
            <span style={{ display: "block", fontSize: 11, lineHeight: 1.45, color: ink(0.62), marginTop: 6 }}>{i.source}</span>
          </span>
          <span style={{ flex: "none", textAlign: "right" }}>
            <span style={{ display: "block", fontFamily: MONO, fontSize: 18, fontWeight: 700, letterSpacing: "-0.02em" }}>{i.score}</span>
            <span style={{ display: "block", fontSize: 11, fontWeight: 800, color: i.verdict === "Route to you now" ? ACCENT : ink(0.65), marginTop: 3 }}>{i.verdict}</span>
          </span>
        </button>
      ))}
    </div>
  );
}

function EmptyNote({ text }: { text: string }) {
  return (
    <div style={{ border: `1px dashed ${ink(0.3)}`, padding: 34, textAlign: "center", color: ink(0.7), maxWidth: 820 }}>
      <div style={{ fontSize: 13.5 }}>{text}</div>
    </div>
  );
}