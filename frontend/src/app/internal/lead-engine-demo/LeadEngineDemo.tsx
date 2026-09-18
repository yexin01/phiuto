"use client";

import { useEffect, useMemo, useRef, useState, type RefObject } from "react";

import { Kicker, Section } from "@/components/Section";
import { ACCENT, BG, INK, SURFACE, ink } from "@/lib/tokens";

import { BriefTurnBody, briefSummary, INITIAL_BRIEF, TURN_LABELS, type BriefState } from "./BriefTurnBody";
import { ConversationsPanel } from "./ConversationsPanel";
import { CustomerSuccessPanel } from "./CustomerSuccessPanel";
import {
  FLEET,
  JOURNEY,
  PLANS,
  SAMPLE_URL,
  buildLeads,
  planByKey,
  runFindings,
  taskCompany,
  taskFor,
  type PlanKey,
} from "./data";
import { DealsPanel } from "./DealsPanel";
import { HomePanel } from "./HomePanel";
import { LeadsPanel } from "./LeadsPanel";
import { OutreachPanel } from "./OutreachPanel";
import { SequencePanel } from "./SequencePanel";
import { TeamDetail } from "./TeamDetail";
import { ToolsPanel } from "./ToolsPanel";
import { TrackingPanel } from "./TrackingPanel";
import { CAPS, CARD, DIVIDER, FieldLabel, HAIRLINE, MONO, StatTile } from "./ui";
import { useRunTerritory } from "./useRunTerritory";

const LEAD_COUNT = 18;

function scrollTo(ref: RefObject<HTMLDivElement | null>) {
  ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });
}

/**
 * The Lead Engine internal demo: intro → brief → plan → run → leads →
 * outreach, one client component per stage, orchestrated here. Every
 * section below is gated behind the previous one's own action, so the page
 * grows as the visitor plays with it instead of loading fully assembled.
 */
export function LeadEngineDemo() {
  const teamRef = useRef<HTMLDivElement>(null);
  const briefRef = useRef<HTMLDivElement>(null);
  const planRef = useRef<HTMLDivElement>(null);
  const runRef = useRef<HTMLDivElement>(null);
  const leadsRef = useRef<HTMLDivElement>(null);
  const outreachRef = useRef<HTMLDivElement>(null);
  const sequenceRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const convRef = useRef<HTMLDivElement>(null);
  const dealsRef = useRef<HTMLDivElement>(null);
  const introRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const [briefStarted, setBriefStarted] = useState(false);
  const [turn, setTurn] = useState(0);
  const [turnExpanded, setTurnExpanded] = useState(false);
  const [brief, setBrief] = useState<BriefState>(INITIAL_BRIEF);
  const [usedSample, setUsedSample] = useState(false);

  const [planKey, setPlanKey] = useState<PlanKey>("broad");
  const [planReady, setPlanReady] = useState(false);

  const [running, setRunning] = useState(false);
  const [runDone, setRunDone] = useState(false);
  const [logLines, setLogLines] = useState<string[]>([]);

  const [leadsReady, setLeadsReady] = useState(false);
  const leads = useMemo(() => buildLeads(LEAD_COUNT), []);

  const [outreachLeadId, setOutreachLeadId] = useState<string | null>(null);
  const [focusLeadId, setFocusLeadId] = useState<string | null>(null);

  const [showTeam, setShowTeam] = useState(false);
  const [sequenceReady, setSequenceReady] = useState(false);
  const [sent, setSent] = useState(false);

  const plan = planByKey(planKey);
  const briefDone = turn >= 6;

  const stats = useRunTerritory(canvasRef, running, LEAD_COUNT, () => {
    setRunning(false);
    setRunDone(true);
  });

  useEffect(() => {
    if (!running) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setLogLines(plan.nodes.slice(0, 6).map((n, i) => taskFor(n.kind, n.source, taskCompany(i), () => 0.5)));
      return;
    }
    let i = 0;
    const id = setInterval(() => {
      const node = plan.nodes[i % plan.nodes.length];
      if (node) {
        const line = taskFor(node.kind, node.source, taskCompany(i), Math.random);
        setLogLines((prev) => [line, ...prev].slice(0, 7));
      }
      i++;
    }, 700);
    return () => clearInterval(id);
  }, [running, plan]);

  useEffect(() => {
    if (briefDone) setPlanReady(true);
  }, [briefDone]);

  const startBrief = () => {
    setBriefStarted(true);
    requestAnimationFrame(() => scrollTo(briefRef));
  };
  const fillSample = () => {
    setBrief((b) => ({ ...b, url: SAMPLE_URL }));
    setUsedSample(true);
  };
  const acceptTurn = () => {
    if (turn === 0 && !brief.url) fillSample();
    setTurnExpanded(false);
    setTurn((t) => Math.min(6, t + 1));
    if (turn === 5) requestAnimationFrame(() => scrollTo(planRef));
  };
  const decideRest = () => {
    if (!brief.url) fillSample();
    setTurn(6);
    setTurnExpanded(false);
    requestAnimationFrame(() => scrollTo(planRef));
  };
  const runIt = () => {
    setRunDone(false);
    setLogLines([]);
    setRunning(true);
    requestAnimationFrame(() => scrollTo(runRef));
  };
  const seeLeads = () => {
    setLeadsReady(true);
    requestAnimationFrame(() => scrollTo(leadsRef));
  };
  const draftForLead = (leadId: string) => {
    setOutreachLeadId(leadId);
    requestAnimationFrame(() => scrollTo(outreachRef));
  };
  const openTeam = () => {
    setShowTeam(true);
    requestAnimationFrame(() => scrollTo(teamRef));
  };
  const reviewQueue = () => {
    setSequenceReady(true);
    requestAnimationFrame(() => scrollTo(sequenceRef));
  };
  const onSequenceSent = () => {
    setSent(true);
    requestAnimationFrame(() => scrollTo(trackRef));
  };
  const jumpToLead = (leadId: string) => {
    setLeadsReady(true);
    setFocusLeadId(leadId);
    requestAnimationFrame(() => scrollTo(leadsRef));
  };
  const jumpToConversations = () => {
    requestAnimationFrame(() => scrollTo(convRef));
  };
  const jumpToDeals = () => {
    requestAnimationFrame(() => scrollTo(dealsRef));
  };
  const jumpToTop = () => {
    requestAnimationFrame(() => scrollTo(introRef));
  };

  const namedFirst = leads.find((l) => l.namedContact)?.id ?? leads[0]?.id ?? "";

  return (
    <>
      {/* ── banner ─────────────────────────────────────────────────────── */}
      <Section rule={false} padding="20px clamp(20px,4.5vw,32px) 0">
        <div
          style={{
            border: `1px solid ${ACCENT}`,
            background: "var(--color-accent-100)",
            color: ACCENT,
            padding: "12px 16px",
            fontSize: 13.5,
            fontWeight: 700,
            lineHeight: 1.5,
          }}
        >
          Internal preview — not linked from the site, not indexed. This walks through the Lead
          Engine concept with scripted animation and mocked data; nothing here runs a real search
          or sends a real message.
        </div>
      </Section>

      {/* ── intro ──────────────────────────────────────────────────────── */}
      <Section rule={false}>
        <div ref={introRef} />
        <Kicker reveal="0">Internal demo · lead engine</Kicker>
        <h1 data-reveal="1" style={{ fontSize: "clamp(32px,4.6vw,54px)", letterSpacing: "-0.02em", margin: "0 0 20px", maxWidth: 900 }}>
          I&#39;m Phiuto. Your GTM team, <span style={{ color: ACCENT }}>already staffed.</span>
        </h1>
        <p data-reveal="2" style={{ fontSize: 17, lineHeight: 1.6, color: ink(0.78), maxWidth: 680, margin: "0 0 32px" }}>
          Behind me: a hundred agents in six functions — the GTM team you would hire if hiring
          were instant. Research, SDR, sales engineering, RevOps, AE support, customer success.
          Tell me your situation. We find the leads, and we show you the page every claim came
          from.
        </p>

        <div data-reveal="3" style={{ marginBottom: 32 }}>
          <FieldLabel>First contact to a qualified pipeline — one place</FieldLabel>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {JOURNEY.map((label, i) => (
              <span
                key={label}
                style={{ fontSize: 12.5, fontWeight: 700, border: `1px solid ${ink(0.3)}`, padding: "7px 14px", color: i === 0 ? ACCENT : INK }}
              >
                {label}
              </span>
            ))}
          </div>
        </div>

        <div data-reveal="4" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 8, marginBottom: 32 }}>
          {FLEET.map((f) => (
            <div key={f.key} style={{ border: `1px solid ${ink(0.3)}`, padding: "16px 17px" }}>
              <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 8 }}>
                <span style={{ fontSize: 14.5, fontWeight: 800 }}>{f.title}</span>
                <span style={{ marginLeft: "auto", fontFamily: MONO, fontSize: 14, fontWeight: 700 }}>{f.n}</span>
              </div>
              <p style={{ fontSize: 12.5, lineHeight: 1.5, color: ink(0.72), margin: "0 0 10px", minHeight: 38 }}>{f.blurb}</p>
              <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                {f.roles.map((r) => (
                  <div key={r.role} style={{ display: "flex", gap: 8, fontSize: 11.5 }}>
                    <span style={{ color: ink(0.72) }}>{r.role}</span>
                    <span style={{ marginLeft: "auto", fontFamily: MONO, color: ink(0.55) }}>{r.n}</span>
                  </div>
                ))}
              </div>
              <div style={{ borderTop: `1px solid ${HAIRLINE}`, marginTop: 10, paddingTop: 8, fontSize: 11, lineHeight: 1.45, color: ink(0.62) }}>
                {f.rule}
              </div>
            </div>
          ))}
        </div>

        {!briefStarted && (
          <div data-reveal="5" style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-accent" style={{ fontSize: 15, padding: "13px 24px" }} onClick={startBrief}>
              Tell me your situation →
            </button>
            <button type="button" className="btn btn-outline" style={{ fontSize: 14, padding: "12px 22px" }} onClick={openTeam}>
              Meet the whole team
            </button>
          </div>
        )}
      </Section>

      {/* ── the team, expanded ─────────────────────────────────────────── */}
      {showTeam && (
        <Section>
          <div ref={teamRef} />
          <TeamDetail onClose={() => setShowTeam(false)} />
        </Section>
      )}

      {/* ── the brief ──────────────────────────────────────────────────── */}
      {briefStarted && (
        <Section id="brief">
          <div ref={briefRef} />
          <Kicker reveal="0">01 · the brief</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 28px", maxWidth: 760 }}>
            Six things I&#39;d propose, and you accept, edit or argue with.
          </h2>

          {turn > 0 && (
            <div style={{ marginBottom: 20, display: "flex", flexDirection: "column", gap: 6, maxWidth: 780 }}>
              {TURN_LABELS.slice(0, turn).map((label, i) => (
                <button
                  key={label}
                  type="button"
                  onClick={() => {
                    setTurn(i);
                    setTurnExpanded(true);
                  }}
                  style={{
                    textAlign: "left",
                    cursor: "pointer",
                    border: `1px solid ${HAIRLINE}`,
                    background: BG,
                    padding: "10px 14px",
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                  }}
                >
                  <span
                    style={{
                      width: 16,
                      height: 16,
                      flex: "none",
                      background: INK,
                      color: BG,
                      fontSize: 10,
                      fontWeight: 800,
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    ✓
                  </span>
                  <span style={{ ...CAPS, fontSize: 10.5, width: 110, flex: "none" }}>{label}</span>
                  <span style={{ fontSize: 12.5, color: ink(0.65), minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {briefSummary(i, brief)}
                  </span>
                  <span style={{ marginLeft: "auto", fontSize: 11.5, fontWeight: 700, color: ink(0.5) }}>Change</span>
                </button>
              ))}
            </div>
          )}

          {!briefDone && (
            <div style={{ ...CARD, maxWidth: 780 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
                <span style={{ ...CAPS, color: ACCENT }}>Phiuto · {turn + 1} of 6</span>
              </div>
              <BriefTurnBody turn={turn} brief={brief} setBrief={setBrief} expanded={turnExpanded} usedSample={usedSample} />
              <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", marginTop: 20 }}>
                <button type="button" className="btn btn-accent" style={{ fontSize: 14, padding: "12px 22px" }} onClick={acceptTurn}>
                  {turn === 0 ? (brief.url ? "That's it — read it" : "Read it") : "Accept and continue"}
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  style={{ fontSize: 13.5, padding: "11px 18px" }}
                  onClick={() => setTurnExpanded((v) => !v)}
                >
                  {turnExpanded ? "Hide the details" : "Adjust"}
                </button>
                {turn === 0 && (
                  <button
                    type="button"
                    onClick={fillSample}
                    style={{ background: "transparent", border: 0, fontSize: 12.5, fontWeight: 700, color: ink(0.55), cursor: "pointer" }}
                  >
                    ★ Use the sample company
                  </button>
                )}
                <button
                  type="button"
                  onClick={decideRest}
                  style={{ marginLeft: "auto", background: "transparent", border: `1px solid ${ink(0.3)}`, fontSize: 12.5, fontWeight: 700, padding: "10px 14px", cursor: "pointer" }}
                >
                  Let Phiuto decide the rest →
                </button>
              </div>
            </div>
          )}

          {briefDone && (
            <p style={{ fontSize: 14.5, color: ink(0.62), maxWidth: 700 }}>
              Brief locked. Any of the six is still editable — click it above.
            </p>
          )}
        </Section>
      )}

      {/* ── the plan ───────────────────────────────────────────────────── */}
      {planReady && (
        <Section>
          <div ref={planRef} />
          <Kicker reveal="0">02 · the plan</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 20px", maxWidth: 760 }}>
            {plan.key === "lateral"
              ? "I would ignore the obvious signals and hunt public pain."
              : plan.key === "safe"
                ? "I would stay tight to the shape that already closed for you."
                : "I would run two signal branches in parallel, then check the stack."}
          </h2>
          <p style={{ fontSize: 15.5, lineHeight: 1.65, color: ink(0.8), maxWidth: 680, marginBottom: 24 }}>
            Start from the {brief.geos.length || 4} Nordic registries and keep the{" "}
            {brief.shapes.join(", ") || "shape you described"}. I merge the branches, detect who
            already has a vendor, confirm a human at each survivor, and rank on{" "}
            {brief.balance > 60 ? "freshness" : "fit"}. Anyone I cannot name, you get as a company
            with a switchboard number — not as a guess.
          </p>

          <div style={{ display: "flex", gap: "clamp(18px,3vw,40px)", flexWrap: "wrap", marginBottom: 28 }}>
            <StatTile label="Sources" value={String(9 + brief.geos.length)} />
            <StatTile label="Expected leads" value={plan.est.replace("~", "")} tone="accent" />
            <StatTile label="Run time" value="~6 min" />
            <StatTile label="Cost" value={`€${12 + (9 + brief.geos.length) * 7}`} />
          </div>

          <FieldLabel>Or take a different angle</FieldLabel>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 8, marginBottom: 28 }}>
            {PLANS.map((p) => {
              const on = p.key === planKey;
              return (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => setPlanKey(p.key)}
                  aria-pressed={on}
                  style={{
                    textAlign: "left",
                    cursor: "pointer",
                    border: `1px solid ${on ? INK : ink(0.25)}`,
                    background: on ? INK : BG,
                    color: on ? BG : INK,
                    padding: 14,
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <span style={{ display: "flex", gap: 8 }}>
                    <span style={{ ...CAPS, fontSize: 10, opacity: 0.7, color: on ? BG : undefined }}>{p.kicker}</span>
                    <span style={{ marginLeft: "auto", fontSize: 11, fontWeight: 700, opacity: 0.75 }}>{p.est}</span>
                  </span>
                  <span style={{ fontSize: 16, fontWeight: 800 }}>{p.name}</span>
                  <span style={{ fontSize: 12, lineHeight: 1.5, opacity: 0.85 }}>{p.desc}</span>
                </button>
              );
            })}
          </div>

          <FieldLabel>This is the plan — an editable graph in the real product</FieldLabel>
          <div
            style={{
              border: `1px solid ${DIVIDER}`,
              borderLeft: 0,
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit,minmax(200px,1fr))",
              marginBottom: 28,
            }}
          >
            {plan.nodes.map((n) => (
              <div key={n.title} style={{ padding: "14px 16px", borderLeft: `1px solid ${DIVIDER}`, borderTop: `1px solid ${DIVIDER}` }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
                  <span style={{ width: 7, height: 7, background: n.kind === "signal" ? ACCENT : ink(0.5) }} />
                  <span style={{ ...CAPS, fontSize: 9.5 }}>{n.kind}</span>
                </div>
                <div style={{ fontSize: 13, fontWeight: 700, lineHeight: 1.3 }}>{n.title}</div>
                <div style={{ fontSize: 11, color: ink(0.55), marginTop: 4 }}>{n.source}</div>
              </div>
            ))}
          </div>

          <button type="button" className="btn btn-accent" style={{ fontSize: 15, padding: "13px 26px" }} onClick={runIt}>
            Run it →
          </button>
        </Section>
      )}

      {/* ── the run ────────────────────────────────────────────────────── */}
      {(running || runDone) && (
        <Section>
          <div ref={runRef} />
          <Kicker reveal="0">03 · the run</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 20px", maxWidth: 760 }}>
            {runDone ? "Run complete." : "A hundred agents, working your graph."}
          </h2>

          <div style={{ border: `2px solid ${INK}`, background: INK, marginBottom: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap", padding: "14px 18px", borderBottom: "1px solid rgba(243,242,242,0.16)" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 10, fontSize: 12.5, fontWeight: 700, color: BG }}>
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    background: ACCENT,
                    display: "inline-block",
                    animation: running ? "phiuto-caret 1.1s step-end infinite" : "none",
                  }}
                />
                {runDone ? "All 100 agents reported back" : "Live · 5 scouts on 140 sources"}
              </span>
              <span style={{ marginLeft: "auto", fontFamily: MONO, fontSize: 12, color: "rgba(243,242,242,0.72)" }}>
                {Math.round(stats.progress * 100)}%
              </span>
            </div>
            <canvas
              ref={canvasRef}
              role="img"
              aria-label={`Simulated agent run: ${stats.hits} hits and ${stats.dead} dead ends across ${stats.probed} probed sources.`}
              style={{ display: "block", width: "100%", height: "min(46vh,380px)" }}
            />
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3,minmax(0,1fr))", borderTop: "1px solid rgba(243,242,242,0.16)" }}>
              <div style={{ padding: "13px 18px", borderRight: "1px solid rgba(243,242,242,0.12)" }}>
                <div style={{ ...CAPS, color: "rgba(243,242,242,0.6)", fontSize: 10.5 }}>Companies seen</div>
                <div style={{ fontFamily: MONO, fontSize: 19, color: BG, marginTop: 4 }}>
                  {Math.round(stats.probed * 20.3).toLocaleString("en-US")}
                </div>
              </div>
              <div style={{ padding: "13px 18px", borderRight: "1px solid rgba(243,242,242,0.12)" }}>
                <div style={{ ...CAPS, color: "rgba(243,242,242,0.6)", fontSize: 10.5 }}>Live signals</div>
                <div style={{ fontFamily: MONO, fontSize: 19, color: ACCENT, marginTop: 4 }}>{stats.hits}</div>
              </div>
              <div style={{ padding: "13px 18px" }}>
                <div style={{ ...CAPS, color: "rgba(243,242,242,0.6)", fontSize: 10.5 }}>Qualified</div>
                <div style={{ fontFamily: MONO, fontSize: 19, color: BG, marginTop: 4 }}>
                  {runDone ? LEAD_COUNT : Math.round(stats.progress * LEAD_COUNT * 0.7)}
                </div>
              </div>
            </div>
          </div>

          <div data-cols style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 28 }}>
            <div style={{ border: `1px solid ${ink(0.3)}`, padding: 18 }}>
              <FieldLabel>The squad, in order</FieldLabel>
              <div style={{ display: "flex", flexDirection: "column" }}>
                {plan.nodes.map((n, i) => {
                  const band = plan.nodes.length ? i / plan.nodes.length : 0;
                  const state = stats.progress > band + 1 / plan.nodes.length ? "done" : stats.progress > band ? "live" : "queued";
                  return (
                    <div key={n.title} style={{ display: "flex", alignItems: "baseline", gap: 10, padding: "8px 0", borderBottom: `1px solid ${HAIRLINE}` }}>
                      <span style={{ width: 7, height: 7, flex: "none", borderRadius: "50%", background: state === "live" ? ACCENT : state === "done" ? INK : ink(0.25) }} />
                      <span style={{ fontSize: 12.5, fontWeight: 700, width: "42%", flex: "none" }}>{n.title}</span>
                      <span style={{ fontSize: 11, color: state === "live" ? ACCENT : ink(0.55) }}>
                        {state === "done" ? "complete" : state === "live" ? "working…" : "queued"}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
            <div style={{ border: `2px solid ${INK}`, background: INK, color: BG, padding: 18, minHeight: 190 }}>
              <FieldLabel>
                <span style={{ color: "rgba(243,242,242,0.62)" }}>Live feed</span>
              </FieldLabel>
              <div style={{ display: "flex", flexDirection: "column", gap: 7, fontFamily: MONO, fontSize: 11.5 }}>
                {logLines.length === 0 && <span style={{ color: "rgba(243,242,242,0.45)" }}>waiting for deployment…</span>}
                {logLines.map((line, i) => (
                  <div key={i} style={{ color: "rgba(243,242,242,0.85)" }}>
                    {line}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {runDone && (
            <div data-cols style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <div style={{ border: `1px solid ${ink(0.3)}`, padding: 20 }}>
                <FieldLabel>What the run found</FieldLabel>
                <p style={{ fontSize: 14.5, lineHeight: 1.6, margin: "0 0 14px" }}>
                  Scanned roughly {Math.round(stats.probed * 20.3).toLocaleString("en-US")} Nordic
                  software companies and could stand behind {LEAD_COUNT} of them. Several are
                  company-only because a human could not be confirmed above your {brief.minConf}%
                  floor.
                </p>
                <div style={{ display: "flex", gap: 18, flexWrap: "wrap", fontSize: 12, fontWeight: 700, color: ink(0.6), borderTop: `1px solid ${HAIRLINE}`, paddingTop: 12 }}>
                  <span>Wall time 6m 12s</span>
                  <span>Cost €94</span>
                  <span>Per qualified lead €1.88</span>
                </div>
                <button type="button" className="btn btn-accent" style={{ marginTop: 16, fontSize: 14, padding: "11px 20px" }} onClick={seeLeads}>
                  See the {LEAD_COUNT} leads →
                </button>
              </div>
              <div style={{ border: `1px solid ${ink(0.3)}`, padding: 20, background: SURFACE }}>
                <FieldLabel>Honest notes</FieldLabel>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {runFindings(LEAD_COUNT).map((f, i) => (
                    <div key={i} style={{ display: "flex", gap: 8, fontSize: 13, lineHeight: 1.5, color: ink(0.85) }}>
                      <span style={{ flex: "none", color: ACCENT, fontWeight: 700 }}>·</span>
                      <span>{f}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </Section>
      )}

      {/* ── leads ──────────────────────────────────────────────────────── */}
      {leadsReady && (
        <Section>
          <div ref={leadsRef} />
          <Kicker reveal="0">04 · the leads</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            Sliced however you need them right now.
          </h2>
          <LeadsPanel key={focusLeadId ?? "default"} leads={leads} onDraft={draftForLead} {...(focusLeadId ? { initialSelectedId: focusLeadId } : {})} />
          <p style={{ fontSize: 13, color: ink(0.5), margin: "16px 0 0" }}>
            Illustrative leads, real structure — deterministic mock data, not a live search.
          </p>
        </Section>
      )}

      {/* ── outreach ───────────────────────────────────────────────────── */}
      {outreachLeadId !== null && (
        <Section>
          <div ref={outreachRef} />
          <Kicker reveal="0">05 · reach out</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            Drafted from the evidence, not from a template.
          </h2>
          <OutreachPanel leads={leads} initialLeadId={outreachLeadId || namedFirst} />
          {!sequenceReady && (
            <button type="button" className="btn btn-accent" style={{ marginTop: 24, fontSize: 14, padding: "12px 22px" }} onClick={reviewQueue}>
              Review the sending queue →
            </button>
          )}
        </Section>
      )}

      {/* ── the sequence ───────────────────────────────────────────────── */}
      {sequenceReady && (
        <Section>
          <div ref={sequenceRef} />
          <Kicker reveal="0">06 · the sequence</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            Your sequence, your approval queue.
          </h2>
          <SequencePanel leads={leads} onSend={onSequenceSent} />
        </Section>
      )}

      {/* ── tracking ───────────────────────────────────────────────────── */}
      {sent && (
        <Section>
          <div ref={trackRef} />
          <Kicker reveal="0">07 · win & keep</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            What actually happened.
          </h2>
          <TrackingPanel leads={leads} onOpenLead={jumpToLead} />
        </Section>
      )}

      {/* ── conversations ──────────────────────────────────────────────── */}
      {sent && (
        <Section>
          <div ref={convRef} />
          <Kicker reveal="0">08 · conversations</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            The conversations you&#39;re in — each with the next move, and who suggested it.
          </h2>
          <ConversationsPanel leads={leads} onOpenLead={jumpToLead} onDeals={jumpToDeals} />
        </Section>
      )}

      {/* ── deals ──────────────────────────────────────────────────────── */}
      {sent && (
        <Section>
          <div ref={dealsRef} />
          <Kicker reveal="0">09 · deals</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            Named with your stages, traced back to the signal.
          </h2>
          <DealsPanel leads={leads} onOpenLead={jumpToLead} />
        </Section>
      )}

      {/* ── customer success ───────────────────────────────────────────── */}
      {sent && (
        <Section>
          <Kicker reveal="0">10 · customer success</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            The same squads that found them now watch them.
          </h2>
          <CustomerSuccessPanel onNextRun={jumpToTop} />
        </Section>
      )}

      {/* ── home dashboard ─────────────────────────────────────────────── */}
      {sent && (
        <Section>
          <Kicker reveal="0">11 · home</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            What needs you today.
          </h2>
          <HomePanel leads={leads} onOpenConversations={jumpToConversations} />
        </Section>
      )}

      {/* ── tools ──────────────────────────────────────────────────────── */}
      {runDone && (
        <Section>
          <Kicker reveal="0">12 · tools</Kicker>
          <h2 data-reveal="1" style={{ fontSize: "clamp(26px,3.2vw,38px)", margin: "0 0 24px", maxWidth: 760 }}>
            The small tools that run alongside the funnel.
          </h2>
          <ToolsPanel leads={leads} onOpenLead={jumpToLead} />
          <div style={{ marginTop: 28, background: SURFACE, border: `1px solid ${ink(0.25)}`, padding: "16px 18px", fontSize: 13.5, lineHeight: 1.55, color: ink(0.75) }}>
            End of the internal preview. Every screen above ports the prototype at{" "}
            <code style={{ fontFamily: MONO }}>repo-example/phiuto-pitch-deck</code> into this
            site&#39;s design system — <code style={{ fontFamily: MONO }}>identity/12–14</code>{" "}
            describe the real backend plan, and none of it is built yet.
          </div>
        </Section>
      )}
    </>
  );
}
