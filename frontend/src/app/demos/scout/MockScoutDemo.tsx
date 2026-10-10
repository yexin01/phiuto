"use client";

import Link from "next/link";
import { useState } from "react";
import { Section } from "@/components/Section";
import { StageRail } from "@/components/StageRail";
import { SCOUT_OPEN } from "@/app/scout/live";
import { routes, scoutActionLabel } from "@/lib/site";
import { DemoNav } from "../DemoNav";
import { SAMPLES } from "./samples";

const STEPS = [
  ["Discovery", "Find the right account patterns."],
  ["Verification", "Check signals against public evidence."],
  ["Handoff", "Return a focused list with reasons."],
] as const;

export function MockScoutDemo() {
  const [selected, setSelected] = useState<(typeof SAMPLES)[number]>(SAMPLES[0]);

  return (
    <Section className="op" label="Sample run" rule={false} padding="clamp(24px, 3.5vw, 48px) var(--page-pad) clamp(56px, 8vw, 112px)">
      <DemoNav active="scout" />
      <header style={{ display: "grid", gap: 12, maxWidth: 720, marginBottom: "clamp(24px, 3vw, 40px)" }}>
        <h1 style={{ margin: 0, maxWidth: "20ch", fontSize: "clamp(32px, 3.6vw, 48px)", lineHeight: 1.05, letterSpacing: "-0.026em", fontWeight: 540 }}>Start with a brief.</h1>
        <p style={{ margin: 0, fontFamily: "var(--font-serif)", fontSize: "var(--text-lede)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>Pick one of three fictional sellers and watch a prepared run turn its brief into a checked shortlist. To run the real thing on your own website, use the scout.</p>
      </header>
      <div className="op-entry">
        <div style={{ minWidth: 0, maxWidth: 680 }}>
          <div style={{ marginBottom: "var(--space-6)" }}>
            <StageRail current="brief" />
          </div>
          <div style={{ display: "grid", gap: 8 }}>
            <span className="label">Pick a sample seller</span>
            <div style={{ display: "grid", gap: 8 }}>
              {SAMPLES.map((sample) => (
                <button key={sample.key} type="button" className="op-choice" onClick={() => setSelected(sample)} aria-pressed={selected.key === sample.key}>
                  <span>
                    <strong>{sample.label}</strong>
                    <small>{sample.hint}</small>
                  </span>
                  <span className="op-choice-state">{selected.key === sample.key ? "Selected" : "Choose"}</span>
                </button>
              ))}
            </div>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, marginTop: "var(--space-6)" }}>
            <Link href={`${routes.demoScout}/run?sample=${selected.key}`} className="btn btn-ink">Run this sample</Link>
            <Link href={routes.scout} className="btn btn-quiet">{SCOUT_OPEN ? "Run it on your own site" : scoutActionLabel(SCOUT_OPEN)}</Link>
            <span className="hint">No account, and no real requests are made</span>
          </div>
        </div>
        <aside aria-label="What a sample run shows">
          <ol role="list" className="op-steps-list">
            {STEPS.map(([step, line], index) => (
              <li key={step}>
                <span className="op-rail-n" style={{ color: "var(--color-graphite)" }}>{index + 1}</span>
                <p style={{ margin: 0 }}>
                  <strong>{step}</strong>
                  <span className="hint" style={{ display: "block" }}>{line}</span>
                </p>
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </Section>
  );
}
