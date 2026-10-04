"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";
import { DemoNav } from "../DemoNav";
import { GRAPHITE, INK, SEAGLASS } from "@/lib/tokens";

const COMPLETE_STAGE = 4;

const STAGES = ["Brief accepted", "Sources searched", "Evidence checked", "Shortlist ready"] as const;
const LEADS = [
  ["Northstar Systems", "VP Revenue Operations", "Hiring RevOps leadership", "94%"],
  ["Klarity Group", "Head of Customer Success", "Opening a second Nordic team", "91%"],
  ["Fjordline Software", "Chief Commercial Officer", "New market launch this quarter", "87%"],
] as const;

export function MockScoutRun() {
  const [stage, setStage] = useState(() =>
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ? COMPLETE_STAGE
      : 0,
  );
  const complete = stage === COMPLETE_STAGE;

  useEffect(() => {
    if (complete) return;
    const timer = window.setTimeout(() => setStage((current) => current + 1), 900);
    return () => window.clearTimeout(timer);
  }, [complete]);

  return (
    <Section label="Demo · Scout run" rule={false} padding="clamp(32px, 5vw, 72px) var(--page-pad) clamp(72px, 9vw, 128px)">
      <DemoNav active="scout" />
      <div style={{ display: "grid", gap: "clamp(32px, 5vw, 56px)", maxWidth: 980 }}>
        <header style={{ display: "flex", justifyContent: "space-between", alignItems: "end", gap: 20, flexWrap: "wrap", borderBottom: "1px solid var(--color-hairline)", paddingBottom: 24 }}>
          <div style={{ display: "grid", gap: 10 }}><span className="stamp">{complete ? "Run complete" : "Scout is working"}</span><h1 style={{ margin: 0, fontSize: "clamp(34px, 5vw, 60px)", lineHeight: 1, fontWeight: 540 }}>planhat.com</h1></div>
          <span style={{ color: GRAPHITE, fontSize: 13 }}>{complete ? "Mock run · 00:03.6" : "Mock run · gathering evidence…"}</span>
        </header>
        <div aria-live="polite" style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${STAGES.length}, minmax(0, 1fr))`, gap: 8 }}>{STAGES.map((label, index) => <div key={label} style={{ display: "grid", gap: 8 }}><div style={{ height: 6, borderRadius: 99, background: index < stage ? SEAGLASS : "var(--color-hairline)", transition: "background 300ms ease" }} /><span style={{ color: index < stage ? INK : GRAPHITE, fontSize: 12, fontWeight: index === stage - 1 ? 700 : 500 }}>{label}</span></div>)}</div>
          {!complete ? <p style={{ margin: 0, color: SEAGLASS, fontWeight: 650 }}>Reading public signals and checking company fit…</p> : null}
        </div>
        {complete ? <div style={{ display: "grid", gap: 18 }}><div style={{ display: "grid", gap: 8 }}><span className="stamp">Shortlist ready</span><h2 style={{ margin: 0, maxWidth: "16ch", fontSize: "clamp(28px, 4vw, 44px)", fontWeight: 540 }}>Three checked starting points.</h2></div><div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>{LEADS.map(([company, role, signal, score]) => <article key={company} className="sheet" style={{ display: "grid", gap: 14, padding: 22 }}><div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}><span className="chip">{score} fit</span><span style={{ color: SEAGLASS, fontSize: 13 }}>✓ checked</span></div><div><h3 style={{ margin: "0 0 5px", fontSize: 20 }}>{company}</h3><p style={{ margin: 0, color: "var(--color-ink-2)" }}>{role}</p></div><p style={{ margin: 0, paddingTop: 12, borderTop: "1px solid var(--color-hairline)", color: INK, fontSize: 13 }}>{signal}</p></article>)}</div><div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", paddingTop: 8 }}><Link href={routes.productScout} className="btn btn-ink">See how Scout works</Link><Link href={routes.demoScout} className="btn btn-quiet">Run another demo</Link></div><p style={{ margin: 0, color: GRAPHITE, fontSize: 13 }}>Fictional companies and signals. The real product uses the same shape with live sources and evidence links.</p></div> : <div className="sheet" style={{ minHeight: 180, display: "grid", placeItems: "center", padding: 28, color: GRAPHITE }}><span>Building the shortlist one source at a time…</span></div>}
      </div>
    </Section>
  );
}
