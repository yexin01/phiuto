"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Mark, Tick } from "@/components/Proof";
import { Section } from "@/components/Section";
import { StageRail } from "@/components/StageRail";
import { SCOUT_OPEN } from "@/app/scout/live";
import { routes, scoutActionLabel } from "@/lib/site";
import { DemoNav } from "../DemoNav";
import { sampleByKey } from "./samples";

const COMPLETE_STAGE = 4;

const STAGES = ["Brief accepted", "Sources searched", "Evidence checked", "Shortlist ready"] as const;


export function MockScoutRun() {
  // The prerender draws the default sample's page; the chosen one is read from the address after mount.
  // `useSearchParams` here needed a Suspense boundary with no fallback, so the prerender held no run at all
  // and the footer jumped hundreds of pixels when it arrived (CLS 0.34 to 0.78).
  const [sampleKey, setSampleKey] = useState<string | null>(null);
  const sample = sampleByKey(sampleKey);
  useEffect(() => {
    setSampleKey(new URLSearchParams(window.location.search).get("sample"));
  }, []);
  // 0 on the server AND on the first client render: reading matchMedia in the initialiser made a reduced-motion
  // visitor's first render differ from the prerendered HTML (a hydration mismatch); the preference is read after mount
  const [stage, setStage] = useState(0);
  const complete = stage === COMPLETE_STAGE;

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) setStage(COMPLETE_STAGE);
  }, []);

  useEffect(() => {
    if (complete) return;
    const timer = window.setTimeout(() => setStage((current) => current + 1), 900);
    return () => window.clearTimeout(timer);
    // re-arm after every stage: with only `complete` here the timer ran once and the run stalled at stage 1
  }, [complete, stage]);

  return (
    <Section className="op" label="Sample run" rule={false} padding="clamp(24px, 3.5vw, 48px) var(--page-pad) clamp(56px, 8vw, 112px)">
      <DemoNav active="scout" />
      <div style={{ display: "grid", gap: "var(--space-6)", maxWidth: 1040 }}>
        <header className="op-head">
          <h1 style={{ margin: 0, fontSize: "clamp(28px, 3vw, 40px)", lineHeight: 1.08, letterSpacing: "-0.024em", fontWeight: 540 }}>{sample.seller}</h1>
          <span className="hint">{complete ? "Sample run, finished" : "Sample run, in progress"}</span>
          <StageRail current={complete ? "leads" : "run"} />
        </header>
        <div aria-live="polite" style={{ display: "grid", gap: 12 }}>
          <div className="op-steps">
            {STAGES.map((label, index) => (
              <div key={label} className="op-step" data-state={index < stage ? "done" : index === stage ? "current" : "todo"}>
                <strong>
                  {index < stage ? <Tick kind="ink" size={12} /> : null}
                  {label}
                </strong>
              </div>
            ))}
          </div>
          {!complete ? <p style={{ margin: 0, fontWeight: 650 }}>Reading public signals and checking company fit…</p> : null}
        </div>
        {complete ? (
          <div style={{ display: "grid", gap: 18 }}>
            <h2 style={{ margin: 0, maxWidth: "24ch", fontSize: "var(--text-h3)", fontWeight: 540 }}>Three checked starting points.</h2>
            <div data-scroll-x tabIndex={0} role="region" aria-label="The sample companies, as a table. Scrolls sideways on a narrow screen.">
              <table className="proof-table" style={{ minWidth: 640 }}>
                <thead>
                  <tr>
                    <th scope="col">Company</th>
                    <th scope="col">The role to reach</th>
                    <th scope="col">Reason to call</th>
                    <th scope="col">Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {sample.leads.map(([company, role, signal], i) => (
                    <tr key={company} className="table-row">
                      <th scope="row" style={{ padding: "10px 12px", textAlign: "left", verticalAlign: "top", fontFamily: "var(--font-serif)", fontSize: 16, fontWeight: 520, whiteSpace: "normal", color: "var(--color-text)", borderBottom: "1px solid var(--color-hairline)" }}>
                        {company}
                        <span className="hint" style={{ display: "block", fontFamily: "var(--font-sans)", fontWeight: 400 }}>Sample lead</span>
                      </th>
                      <td>{role}</td>
                      <td>
                        <Mark kind="signal" delay={180 + i * 120}>{signal}</Mark>
                      </td>
                      <td>
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                          <Tick kind="check" size={14} />
                          Checked against a public source (sample)
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
              <Link href={routes.scout} className="btn btn-ink">{SCOUT_OPEN ? "Run it on your own site" : scoutActionLabel(SCOUT_OPEN)}</Link>
              <Link href={routes.demoScout} className="btn btn-quiet">Try another sample</Link>
              <Link href={`${routes.product}#scout`} className="btn btn-quiet">How the scout works</Link>
            </div>
            <p className="hint" style={{ margin: 0 }}>Fictional companies and signals.{" "}{SCOUT_OPEN ? "A real run has the same shape, with live sources and evidence links you can open." : "A real run will have the same shape, with live sources and evidence links you can open."}</p>
          </div>
        ) : (
          /* reserves most of the finished table's height, so the footer does not jump when the shortlist arrives */
          <div className="op-status" style={{ minHeight: 360, alignContent: "start" }}>
            <p>Building the shortlist one source at a time…</p>
          </div>
        )}
      </div>
    </Section>
  );
}
