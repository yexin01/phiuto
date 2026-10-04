"use client";

import Link from "next/link";
import { useState } from "react";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";
import { DemoNav } from "../DemoNav";
import { GRAPHITE, INK, SEAGLASS } from "@/lib/tokens";

const SAMPLE_TARGETS = [
  { label: "Nordic B2B SaaS", domain: "planhat.com", hint: "Customer success software" },
  { label: "Industrial technology", domain: "hallstaverkstad.se", hint: "Heavy machining and assembly" },
  { label: "CleanTech / ESG", domain: "einride.tech", hint: "Freight mobility and reporting" },
] as const;

export function MockScoutDemo() {
  const [selected, setSelected] = useState<(typeof SAMPLE_TARGETS)[number]>(SAMPLE_TARGETS[0]);

  return (
    <Section label="Demo · Scout" rule={false} padding="clamp(32px, 5vw, 72px) var(--page-pad) clamp(72px, 9vw, 128px)">
      <DemoNav active="scout" />
      <div style={{ display: "grid", gap: "clamp(34px, 5vw, 64px)", maxWidth: 900 }}>
        <header style={{ display: "grid", gap: 16, maxWidth: 720 }}>
          <span className="stamp">Open demo · fictional data</span>
          <h1 style={{ margin: 0, maxWidth: "12ch", fontSize: "clamp(42px, 7vw, 82px)", lineHeight: 0.98, letterSpacing: "-0.045em", fontWeight: 540 }}>Start with a brief.</h1>
          <p style={{ margin: 0, fontFamily: "var(--font-serif)", fontSize: "clamp(18px, 2vw, 23px)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>Choose a prepared territory, then watch the Scout turn it into a checked shortlist.</p>
        </header>
        <div className="sheet" style={{ display: "grid", gap: 24, padding: "clamp(22px, 4vw, 40px)", borderTop: `4px solid ${SEAGLASS}` }}>
          <div style={{ display: "grid", gap: 8 }}>
            <span className="label">Select a sample brief</span>
            <div style={{ display: "grid", gap: 8 }}>
              {SAMPLE_TARGETS.map((sample) => (
                <button key={sample.domain} type="button" onClick={() => setSelected(sample)} aria-pressed={selected.domain === sample.domain} style={{ display: "flex", justifyContent: "space-between", gap: 16, alignItems: "center", textAlign: "left", padding: "15px 16px", border: `1px solid ${selected.domain === sample.domain ? SEAGLASS : "var(--color-hairline)"}`, borderRadius: 10, background: selected.domain === sample.domain ? "rgba(216, 240, 236, 0.45)" : "transparent", color: INK, cursor: "pointer", font: "inherit" }}>
                  <span><strong>{sample.label}</strong><br /><small style={{ color: GRAPHITE }}>{sample.hint}</small></span>
                  <span style={{ color: SEAGLASS, fontSize: 13 }}>{selected.domain === sample.domain ? "Selected" : "Choose"}</span>
                </button>
              ))}
            </div>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, paddingTop: 18, borderTop: "1px solid var(--color-hairline)" }}>
            <Link href={`${routes.demoScout}/run`} className="btn btn-ink">Run {selected.label}</Link>
            <span style={{ color: GRAPHITE, fontSize: 13 }}>Prepared run · no account · no real requests</span>
          </div>
        </div>
        <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
          {["Discovery", "Verification", "Handoff"].map((step, index) => <div key={step} style={{ display: "grid", gap: 8, paddingTop: 16, borderTop: `2px solid ${index === 0 ? SEAGLASS : "var(--color-hairline)"}` }}><span className="stamp">0{index + 1}</span><strong>{step}</strong><span style={{ color: GRAPHITE, fontSize: 14, lineHeight: 1.5 }}>{["Find the right account patterns.", "Check signals against public evidence.", "Return a focused list with reasons."][index]}</span></div>)}
        </div>
      </div>
    </Section>
  );
}
