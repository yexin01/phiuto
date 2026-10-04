"use client";

import Link from "next/link";
import { useState } from "react";
import { routes } from "@/lib/site";
import { DemoNav } from "./DemoNav";
import { DEEP_SEAGLASS, GRAPHITE, INK, SEAGLASS } from "@/lib/tokens";

const DEMOS = [
  {
    href: routes.demoScout,
    label: "Scout",
    title: "Watch a territory become a shortlist.",
    body: "Give the scout a company website and follow discovery, verification, evidence, and handoff in one run.",
    status: "Interactive run",
    accent: SEAGLASS,
  },
  {
    href: routes.leadEngineDemo,
    label: "Lead Engine",
    title: "Explore the operating system behind the scout.",
    body: "Move through leads, conversations, sequences, pipeline, territory whitespace, and account intelligence using prepared sandbox data.",
    status: "Workspace preview",
    accent: DEEP_SEAGLASS,
  },
];

export function DemoHub() {
  const [running, setRunning] = useState<string | null>(null);

  return (
    <div style={{ display: "grid", gap: "clamp(48px, 7vw, 88px)" }}>
      <DemoNav active="hub" />
      <div style={{ display: "grid", gap: 18, maxWidth: 760 }}>
        <span className="stamp">Phiuto demos</span>
        <h1 style={{ margin: 0, maxWidth: "13ch", fontSize: "clamp(44px, 7vw, 88px)", lineHeight: 0.98, letterSpacing: "-0.045em", fontWeight: 540 }}>
          See the system think in public.
        </h1>
        <p style={{ margin: 0, maxWidth: "58ch", fontFamily: "var(--font-serif)", fontSize: "clamp(19px, 2vw, 25px)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>
          These are prepared environments, not screenshots. Start a run, wait for the evidence to gather, and inspect the decisions the system makes along the way.
        </p>
      </div>

      <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 18 }}>
        {DEMOS.map((demo) => (
          <article key={demo.href} className="sheet" style={{ display: "grid", gap: 24, padding: "clamp(24px, 4vw, 44px)", minHeight: 360, borderTop: `4px solid ${demo.accent}` }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 16, alignItems: "start" }}>
              <span style={{ fontSize: 13, fontWeight: 700, color: demo.accent, textTransform: "uppercase", letterSpacing: "0.08em" }}>{demo.label}</span>
              <span className="chip">{demo.status}</span>
            </div>
            <div style={{ display: "grid", gap: 12 }}>
              <h2 style={{ margin: 0, maxWidth: "16ch", fontSize: "clamp(28px, 3vw, 42px)", lineHeight: 1.05, fontWeight: 540, letterSpacing: "-0.025em" }}>{demo.title}</h2>
              <p style={{ margin: 0, maxWidth: "44ch", fontFamily: "var(--font-serif)", color: "var(--color-ink-2)", lineHeight: 1.6 }}>{demo.body}</p>
            </div>
            <div style={{ alignSelf: "end", display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14 }}>
              <Link href={demo.href} className="btn btn-ink" onClick={() => setRunning(demo.href)}>
                {running === demo.href ? "Opening demo…" : "Open demo"}
              </Link>
              <span style={{ fontSize: 13, color: GRAPHITE }}>Mock data · no account required</span>
            </div>
          </article>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.2fr) minmax(240px, 0.8fr)", gap: 24, padding: "24px 0", borderTop: `1px solid ${INK}`, borderBottom: "1px solid var(--color-hairline)" }}>
        <div>
          <h2 style={{ margin: "0 0 10px", fontSize: "clamp(25px, 3vw, 36px)", fontWeight: 540 }}>Designed to feel like a run, not a slideshow.</h2>
          <p style={{ margin: 0, maxWidth: "60ch", color: "var(--color-ink-2)", lineHeight: 1.6 }}>Every demo starts with a calm loading state, reveals work in stages, and keeps uncertain or rejected evidence visible. The data is fictional; the workflow is the product.</p>
        </div>
        <div style={{ display: "grid", gap: 10, alignContent: "start", fontSize: 14, color: GRAPHITE }}>
          <span>01 · Brief accepted</span>
          <span>02 · Sources searched</span>
          <span>03 · Evidence checked</span>
          <span>04 · Shortlist ready</span>
        </div>
      </div>
    </div>
  );
}
