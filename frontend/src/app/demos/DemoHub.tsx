"use client";

import Link from "next/link";
import { useState } from "react";
import { routes, scoutActionLabel } from "@/lib/site";
import { SCOUT_OPEN } from "@/app/scout/live";
import { DemoNav } from "./DemoNav";
import { GRAPHITE, INK, INK_2 } from "@/lib/tokens";

const DEMOS = [
  {
    href: routes.demoScout,
    label: "Sample run",
    title: "Watch a brief become a shortlist.",
    body: "Pick one of three fictional sellers and follow a prepared run from brief to checked shortlist. It takes a few seconds and sends nothing anywhere.",
    status: "Sample",
    accent: INK,
  },
  {
    href: routes.leadEngineDemo,
    label: "Workspace preview",
    title: "See the workspace around the scout.",
    body: "Step through leads, conversations, sequences, pipeline, territory and account intelligence on prepared, fictional data. It is a preview of where the product is going.",
    status: "Sample",
    accent: INK_2,
  },
];

export function DemoHub() {
  const [running, setRunning] = useState<string | null>(null);

  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: "clamp(48px, 7vw, 88px)" }}>
      <DemoNav active="hub" />
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 18, maxWidth: 760 }}>
        <h1 style={{ margin: 0, maxWidth: "13ch", fontSize: "clamp(44px, 7vw, 88px)", lineHeight: 0.98, letterSpacing: "-0.045em", fontWeight: 540 }}>
          See how it works before you try it.
        </h1>
        <p style={{ margin: 0, maxWidth: "58ch", fontFamily: "var(--font-serif)", fontSize: "clamp(19px, 2vw, 25px)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>
          Both examples run on fictional data, so nothing here is a result. {SCOUT_OPEN ? "When you are ready, the scout does the same on your own website, with real sources you can open." : "When the scout opens, it will do the same on your own website, with real sources you can open."}
        </p>
      </div>

      <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 18 }}>
        {DEMOS.map((demo) => (
          <article key={demo.href} className="sheet" style={{ display: "grid", gap: 24, padding: "clamp(24px, 4vw, 44px)", minHeight: 360, borderTop: `4px solid ${demo.accent}` }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 16, alignItems: "start" }}>
              <span style={{ fontSize: 14, fontWeight: 650, color: demo.accent }}>{demo.label}</span>
              <span className="chip">{demo.status}</span>
            </div>
            <div style={{ display: "grid", gap: 12 }}>
              <h2 style={{ margin: 0, maxWidth: "16ch", fontSize: "clamp(28px, 3vw, 42px)", lineHeight: 1.05, fontWeight: 540, letterSpacing: "-0.025em" }}>{demo.title}</h2>
              <p style={{ margin: 0, maxWidth: "44ch", fontFamily: "var(--font-serif)", color: "var(--color-ink-2)", lineHeight: 1.6 }}>{demo.body}</p>
            </div>
            <div style={{ alignSelf: "end", display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14 }}>
              <Link href={demo.href} className="btn btn-ink" onClick={() => setRunning(demo.href)}>
                {running === demo.href ? "Opening…" : `Open the ${demo.label.toLowerCase()}`}
              </Link>
              <span style={{ fontSize: 13, color: GRAPHITE }}>Fictional data. No account needed.</span>
            </div>
          </article>
        ))}
      </div>

      <div data-cols style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.2fr) minmax(0, 0.8fr)", gap: 24, padding: "24px 0", borderTop: `1px solid ${INK}`, borderBottom: "1px solid var(--color-hairline)" }}>
        <div>
          <h2 style={{ margin: "0 0 10px", fontSize: "clamp(25px, 3vw, 36px)", fontWeight: 540 }}>{SCOUT_OPEN ? "Ready to see it on your own site?" : "The scout opens soon."}</h2>
          <p style={{ margin: 0, maxWidth: "60ch", color: "var(--color-ink-2)", lineHeight: 1.6 }}>{SCOUT_OPEN ? "The live scout needs no account. Paste your company's website and watch it search, with every source it used kept on the page." : "The live scout will need no account. You will paste your company's website and watch it search, with every source it used kept on the page."}</p>
          <p style={{ margin: "16px 0 0" }}><Link href={routes.scout} className="btn btn-ink">{scoutActionLabel(SCOUT_OPEN)}</Link></p>
        </div>
        <div style={{ display: "grid", gap: 10, alignContent: "start", fontSize: 14, color: GRAPHITE }}>
          <span>1. Brief accepted</span>
          <span>2. Sources searched</span>
          <span>3. Evidence checked</span>
          <span>4. Shortlist ready</span>
        </div>
      </div>
    </div>
  );
}
