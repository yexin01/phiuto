"use client";

import { useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";

import { Mark, Ref, type MarkKind } from "@/components/Proof";

import type { Lead } from "./data";
import {
  BATTLECARDS,
  buildAccountBrief,
  buildInbound,
  buildMeetingPrep,
  runIcpQuery,
  type AccountBrief,
  type IcpResult,
  type InboundRow,
  type MeetingPrep,
} from "./growthData";
import { Illustrative, StatTile } from "./ui";

type Tab = "icp" | "brief" | "prep" | "battle" | "inbound";
const TABS: { key: Tab; label: string }[] = [
  { key: "icp", label: "ICP tester" },
  { key: "brief", label: "Account brief" },
  { key: "prep", label: "Meeting prep" },
  { key: "battle", label: "Battlecards" },
  { key: "inbound", label: "Inbound triage" },
];

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/** The one label voice in this panel: the checker's, sans 650, sentence case. */
const LABEL: CSSProperties = {
  display: "block",
  fontFamily: SANS,
  fontSize: 13.5,
  fontWeight: 650,
  letterSpacing: 0,
  lineHeight: 1.35,
  color: "var(--color-ink-2)",
  margin: "0 0 6px",
};

/** A source line under a claim. */
const SOURCE: CSSProperties = { fontFamily: SANS, fontSize: 13, lineHeight: 1.45, color: "var(--color-graphite)", margin: "6px 0 0" };

const SR_ONLY: CSSProperties = {
  position: "absolute",
  width: 1,
  height: 1,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
};

const VERDICT: Record<MarkKind, string> = {
  signal: "Reason to call.",
  check: "Checked.",
  infer: "Inferred.",
  cut: "Can't verify.",
};

/**
 * Five small tools that run alongside the funnel, as one tabbed section. The
 * tabs are a real tablist: arrow keys move between them, and each panel keeps
 * its state while another is open.
 */
export function ToolsPanel({ leads, onOpenLead }: { leads: Lead[]; onOpenLead: (leadId: string) => void }) {
  const [tab, setTab] = useState<Tab>("icp");
  const uid = useId();
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const brief = useMemo(() => buildAccountBrief(leads), [leads]);
  const prep = useMemo(() => buildMeetingPrep(leads), [leads]);
  const inbound = useMemo(() => buildInbound(leads), [leads]);

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const last = TABS.length - 1;
    const to =
      e.key === "ArrowRight" ? (i === last ? 0 : i + 1) : e.key === "ArrowLeft" ? (i === 0 ? last : i - 1) : e.key === "Home" ? 0 : e.key === "End" ? last : -1;
    if (to < 0) return;
    e.preventDefault();
    const next = TABS[to];
    if (!next) return;
    setTab(next.key);
    tabRefs.current[to]?.focus();
  };

  return (
    <div>
      <div role="tablist" aria-label="Tools" className="tabs" style={{ marginBottom: "clamp(28px, 3.5vw, 44px)" }}>
        {TABS.map((t, i) => {
          const on = t.key === tab;
          return (
            <button
              key={t.key}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`${uid}-tab-${t.key}`}
              aria-selected={on}
              aria-controls={`${uid}-panel-${t.key}`}
              tabIndex={on ? 0 : -1}
              className="tab"
              onClick={() => setTab(t.key)}
              onKeyDown={(e) => onKeyDown(e, i)}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {TABS.map((t) => (
        <div
          key={t.key}
          role="tabpanel"
          id={`${uid}-panel-${t.key}`}
          aria-labelledby={`${uid}-tab-${t.key}`}
          tabIndex={0}
          hidden={t.key !== tab}
        >
          {t.key === "icp" && <IcpTester />}
          {t.key === "brief" && <AccountBriefView brief={brief} />}
          {t.key === "prep" && <MeetingPrepView prep={prep} />}
          {t.key === "battle" && <BattlecardsView />}
          {t.key === "inbound" && <InboundView rows={inbound} onOpenLead={onOpenLead} />}
        </div>
      ))}
    </div>
  );
}

function IcpTester() {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<IcpResult | null>(null);
  const uid = useId();
  const run = () => {
    if (query.trim()) setResult(runIcpQuery(query));
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(28px, 3.5vw, 40px)", maxWidth: 920 }}>
      <div>
        <label htmlFor={`${uid}-q`} style={LABEL}>
          Paste a company, a domain, or a LinkedIn URL
        </label>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <input
            id={`${uid}-q`}
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") run();
            }}
            placeholder="e.g. northvolt.com"
            aria-describedby={`${uid}-hint`}
            autoComplete="off"
            spellCheck={false}
            style={{ flex: "1 1 240px", width: "auto", minWidth: 0 }}
          />
          <button type="button" className="btn btn-ink" style={{ flex: "none" }} onClick={run}>
            Test it
          </button>
        </div>
        <p id={`${uid}-hint`} className="hint" style={{ margin: "8px 0 0" }}>
          Research Analyst reads their site, registry filing and job boards live. Nothing is looked up in a stored list.
        </p>
      </div>

      <span role="status" style={SR_ONLY}>
        {result ? `${result.verdict}. Fit score ${result.score}.` : ""}
      </span>

      {result ? (
        <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)" }}>
          <article key={`${result.name}-${result.score}`} className="sheet" data-proof="scroll" aria-label={`Verdict on ${result.name}`}>
            <header
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "flex-end",
                justifyContent: "space-between",
                gap: "16px 28px",
                padding: "clamp(20px, 2.6vw, 30px) clamp(18px, 2.6vw, 32px) 20px",
                borderBottom: RULE,
              }}
            >
              <div style={{ minWidth: 0, flex: "1 1 280px" }}>
                <p style={{ ...LABEL, color: "var(--color-text)" }}>{result.verdict}</p>
                <h3 style={{ fontSize: "var(--text-h3)", fontWeight: 540, lineHeight: 1.15, margin: "0 0 6px" }}>{result.headline}</h3>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--color-graphite)", overflowWrap: "anywhere" }}>{result.name}</p>
              </div>
              <div style={{ flex: "none", textAlign: "right" }}>
                <StatTile label="Fit score" value={String(result.score)} />
                <div style={{ marginTop: 4 }}>
                  <Illustrative />
                </div>
              </div>
            </header>

            <ol style={{ listStyle: "none", margin: 0, padding: "4px clamp(18px, 2.6vw, 32px)" }}>
              {result.reasons.map((r, i) => (
                <li
                  key={r.k}
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "baseline",
                    gap: "6px 24px",
                    padding: "16px 0",
                    borderTop: i === 0 ? 0 : HAIR,
                  }}
                >
                  <span style={{ ...LABEL, flex: "0 0 4.6rem", fontSize: 12.5, color: "var(--color-graphite)", margin: 0 }}>{r.k}</span>
                  <div style={{ flex: "3 1 260px", minWidth: 0 }}>
                    <span style={{ fontFamily: SERIF, fontSize: 17, lineHeight: 1.5 }}>
                      <Mark kind={r.kind} delay={120 + i * 170}>
                        {r.v}
                      </Mark>
                      <Ref n={i + 1} kind={r.kind} />
                    </span>
                  </div>
                  <p
                    className="note mk-note"
                    data-kind={r.kind}
                    style={
                      {
                        flex: "2 1 200px",
                        minWidth: 0,
                        margin: 0,
                        display: "grid",
                        gridTemplateColumns: "1.7em minmax(0, 1fr)",
                        ["--mk-delay" as string]: `${380 + i * 170}ms`,
                      } as CSSProperties
                    }
                  >
                    <span className="note-n">{i + 1}</span>
                    <span>
                      <span className="note-verdict">{VERDICT[r.kind]}</span>
                      <span className="note-src"> {r.s}</span>
                    </span>
                  </p>
                </li>
              ))}
            </ol>

            <div style={{ padding: "18px clamp(18px, 2.6vw, 32px) clamp(20px, 2.6vw, 30px)", borderTop: RULE }}>
              <h4 style={LABEL}>What would change my mind</h4>
              <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {result.counters.map((c, i) => (
                  <li
                    key={i}
                    style={{ padding: "8px 0", borderTop: i === 0 ? 0 : HAIR, fontSize: 14.5, lineHeight: 1.55, color: "var(--color-ink-2)", maxWidth: "70ch" }}
                  >
                    {c}
                  </li>
                ))}
              </ul>
            </div>
          </article>
        </div>
      ) : (
        <p className="hint" style={{ margin: 0 }}>
          No verdict yet. Every answer arrives with the page it came from, and with the case against it.
        </p>
      )}
    </div>
  );
}

function AccountBriefView({ brief }: { brief: AccountBrief | null }) {
  if (!brief) return <EmptyNote text="No named lead yet to write a brief on — run it first." />;
  const pad = "clamp(20px, 3vw, 44px)";
  return (
    <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)" }}>
      <article className="sheet" aria-label={`Account brief, ${brief.company}`} style={{ maxWidth: 860, margin: "0 auto" }}>
        <header style={{ padding: `${pad} ${pad} 18px`, borderBottom: RULE }}>
          <h3 style={{ fontSize: "var(--text-h3)", fontWeight: 540, lineHeight: 1.15, margin: "0 0 8px" }}>{brief.company}</h3>
          <p style={{ display: "flex", flexWrap: "wrap", gap: "2px 14px", margin: 0, fontSize: 13.5, color: "var(--color-ink-2)" }}>
            {brief.line.map((part) => (
              <span key={part}>{part}</span>
            ))}
            <span style={{ color: "var(--color-graphite)" }}>Written by AE Support, one page</span>
          </p>
        </header>
        <div style={{ padding: `8px ${pad} ${pad}` }}>
          {brief.sections.map((s, i) => (
            <section key={s.h} style={{ padding: "18px 0", borderTop: i === 0 ? 0 : HAIR }}>
              <h4 style={LABEL}>{s.h}</h4>
              <p style={{ fontFamily: SERIF, fontSize: 17, lineHeight: 1.6, margin: 0, maxWidth: "66ch" }}>{s.b}</p>
              <p style={SOURCE}>{s.s}</p>
            </section>
          ))}
        </div>
      </article>
    </div>
  );
}

function MeetingPrepView({ prep }: { prep: MeetingPrep | null }) {
  if (!prep) return <EmptyNote text="No meeting booked yet to prep for — run it and send outreach first." />;
  const pad = "clamp(20px, 3vw, 40px)";
  return (
    <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)" }}>
      <article
        className="sheet"
        aria-label="Meeting prep"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(300px, 100%), 1fr))",
          gap: `0 ${pad}`,
          padding: pad,
          alignItems: "start",
        }}
      >
        <div style={{ minWidth: 0, paddingBottom: 24 }}>
          <p style={{ margin: "0 0 6px", fontSize: 13.5, fontWeight: 550, color: "var(--color-graphite)" }}>{prep.when}</p>
          <h3 style={{ fontSize: "var(--text-h3)", fontWeight: 540, lineHeight: 1.2, margin: "0 0 22px" }}>{prep.who}</h3>
          <h4 style={LABEL}>Run it like this</h4>
          <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {prep.agenda.map((a, i) => (
              <li
                key={i}
                style={{
                  display: "grid",
                  gridTemplateColumns: "1.6em minmax(0, 1fr)",
                  padding: "10px 0",
                  borderTop: i === 0 ? 0 : HAIR,
                  fontFamily: SERIF,
                  fontSize: 16.5,
                  lineHeight: 1.5,
                }}
              >
                <span
                  aria-hidden="true"
                  style={{ fontFamily: SANS, fontSize: 12.5, fontWeight: 650, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums", paddingTop: 3 }}
                >
                  {i + 1}
                </span>
                <span>{a}</span>
              </li>
            ))}
          </ol>
        </div>
        <div style={{ minWidth: 0 }}>
          <h4 style={{ ...LABEL, color: "var(--color-text)", fontSize: 15, marginBottom: 4 }}>Four things to know before you join</h4>
          {prep.facts.map((f, i) => (
            <section key={f.k} style={{ padding: "14px 0", borderTop: i === 0 ? 0 : HAIR }}>
              <h5 style={{ ...LABEL, fontSize: 12.5, color: "var(--color-graphite)", margin: "0 0 3px" }}>{f.k}</h5>
              <p style={{ fontFamily: SERIF, fontSize: 16.5, lineHeight: 1.5, margin: 0 }}>{f.v}</p>
              <p style={SOURCE}>{f.s}</p>
            </section>
          ))}
        </div>
      </article>
    </div>
  );
}

function BattlecardsView() {
  const uid = useId();
  return (
    <div>
      <h3 id={`${uid}-h`} style={SR_ONLY}>
        Battlecards
      </h3>
      <div data-scroll-x tabIndex={0} role="region" aria-labelledby={`${uid}-h`} style={{ borderTop: RULE }}>
        <table className="proof-table" style={{ minWidth: 860 }}>
          <thead>
            <tr>
              <th style={{ width: "18%" }}>Against</th>
              <th>When you win</th>
              <th>When you lose</th>
              <th style={{ width: "32%" }}>Say this</th>
            </tr>
          </thead>
          <tbody>
            {BATTLECARDS.map((b) => (
              <tr key={b.name}>
                <th scope="row" style={{ padding: "16px 14px", borderBottom: HAIR, whiteSpace: "normal", verticalAlign: "top" }}>
                  <span style={{ display: "block", fontFamily: SERIF, fontSize: 20, fontWeight: 540, color: "var(--color-text)", lineHeight: 1.2 }}>
                    {b.name}
                  </span>
                  <span style={{ display: "block", fontSize: 13, fontWeight: 550, color: "var(--color-graphite)", marginTop: 4 }}>{b.kicker}</span>
                </th>
                <td style={{ padding: "16px 14px", lineHeight: 1.55, color: "var(--color-ink-2)" }}>{b.win}</td>
                <td style={{ padding: "16px 14px", lineHeight: 1.55, color: "var(--color-ink-2)" }}>{b.lose}</td>
                <td style={{ padding: "16px 14px" }}>
                  <span style={{ display: "block", fontFamily: SERIF, fontSize: 16.5, lineHeight: 1.5 }}>{b.say}</span>
                  <span style={{ ...SOURCE, display: "block" }}>{b.source}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function InboundView({ rows, onOpenLead }: { rows: InboundRow[]; onOpenLead: (leadId: string) => void }) {
  if (rows.length === 0) return <EmptyNote text="Nothing waiting yet — run it first." />;
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0, maxWidth: 980, borderTop: RULE }}>
      {rows.map((i, k) => {
        const now = i.verdict === "Route to you now";
        return (
          <li key={`${i.leadId}-${k}`} className="row-hover" style={{ borderBottom: HAIR }}>
            <button
              type="button"
              onClick={() => onOpenLead(i.leadId)}
              style={{
                width: "100%",
                textAlign: "left",
                cursor: "pointer",
                border: 0,
                background: "transparent",
                color: "var(--color-text)",
                fontFamily: SANS,
                padding: "16px 8px 16px 0",
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) auto",
                gap: "4px 20px",
                alignItems: "baseline",
              }}
            >
              <span style={{ minWidth: 0 }}>
                <span style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "0 12px" }}>
                  <span style={{ fontSize: 15, fontWeight: 650 }}>{i.company}</span>
                  <span style={{ fontSize: 13.5, color: "var(--color-ink-2)" }}>{i.who}</span>
                  <span style={{ fontSize: 14.5 }}>{i.ask}</span>
                </span>
                <span style={{ ...SOURCE, display: "block", margin: "4px 0 0" }}>{i.source}</span>
              </span>
              <span style={{ textAlign: "right" }}>
                <span style={{ display: "block", fontFamily: SERIF, fontSize: 20, fontWeight: 480, lineHeight: 1.1, fontVariantNumeric: "tabular-nums lining-nums" }}>
                  {i.score}
                </span>
                <span
                  style={{
                    display: "block",
                    fontSize: 13,
                    marginTop: 3,
                    whiteSpace: "nowrap",
                    fontWeight: now ? 650 : 400,
                    color: now ? "var(--color-text)" : "var(--color-graphite)",
                  }}
                >
                  {i.verdict}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function EmptyNote({ text }: { text: string }) {
  return (
    <p className="hint" style={{ margin: 0, maxWidth: "60ch" }}>
      {text}
    </p>
  );
}
