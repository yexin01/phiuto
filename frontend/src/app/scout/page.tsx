import type { CSSProperties } from "react";
import type { Metadata } from "next";

import { Section } from "@/components/Section";
import { pageMetadata } from "@/lib/site";

import { SCOUT_LIVE } from "./live";
import { ScoutEntry } from "./ScoutEntry";
import { ScoutExample } from "@/components/ScoutExample";
import { SCOUT_OPEN } from "./live";

/**
 * Indexed only when the scout has an engine to talk to (ledger Ruling 24): a deploy of this tree
 * without the backend must not publish a dead third page.
 */
export const metadata: Metadata = {
  ...pageMetadata({
    title: "Scout",
    description:
      "Give the scout your company's website. It reads what you sell, looks for companies that fit in public company registers and job ads where available (Sweden, Norway and Finland today), company websites and the open web, and shows you every source it used.",
    path: "/demos/scout",
  }),
  robots: SCOUT_LIVE ? undefined : { index: false, follow: false },
};

/**
 * What the scout does after the button is pressed, in the order it does it. The register and
 * job-ad lanes exist for the Nordic countries only, so step 2 says where (ledger Ruling 66e): a
 * seller elsewhere must not be told the scout searched sources it has none of.
 */
const STEPS = [
  "It reads your website to learn what you sell and who buys it.",
  "It searches public company registers and job ads where available (Sweden, Norway and Finland today), company websites and the open web for companies that match, and reads their pages.",
  "You get the companies that fit and the role to reach at each, with the sources behind them. Public scouts do not show people's names.",
];

/* ── type roles (DESIGN.md) ─────────────────────────────────────────────── */

/** The page's claim: Literata at the h1 role. */
const H1: CSSProperties = {
  fontSize: "var(--text-h1)",
  fontWeight: 540,
  lineHeight: 1.02,
  letterSpacing: "-0.028em",
  maxWidth: "18ch",
  margin: "0 0 clamp(20px, 2.2vw, 28px)",
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: "var(--color-ink-2)",
  maxWidth: "58ch",
  margin: "0 0 clamp(32px, 3.6vw, 48px)",
};

const H2: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  margin: "clamp(56px, 7vw, 96px) 0 clamp(16px, 1.8vw, 24px)",
};

/** The step number: small, graphite, in the margin beside its line — never a label above it. */
const NUMERAL: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  fontWeight: 650,
  color: "var(--color-graphite)",
  fontVariantNumeric: "tabular-nums",
};

const STEP: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-body)",
  lineHeight: 1.62,
  color: "var(--color-ink-2)",
  maxWidth: "60ch",
  margin: 0,
};

/**
 * The public scout's front door (ADR-0013), set as a proof on plain paper: the claim, the one field,
 * and the steps it sets going. Not a sheet on the board — the board is where the product works, so
 * the page changes ground only when a scout is running. Static like the rest of the site: the one
 * live part, the field that starts a run and asks the engine whether it is taking runs, is a client
 * island.
 */
export default function ScoutPage() {
  return (
    <Section label="Start a scout" rule={false} padding="clamp(40px, 6vw, 88px) var(--page-pad) clamp(88px, 10vw, 144px)">
      <h1 style={H1}>The scout reads your website and finds the companies that fit.</h1>
      <p style={LEDE}>You watch it work, search by search and page by page, and see every source it used.</p>
      <p style={{ ...LEDE, fontSize: "var(--text-ui)", margin: "-24px 0 clamp(32px, 3.6vw, 48px)" }}>
        {SCOUT_OPEN ? "Open beta: no account needed, rough edges expected." : "Opening soon. You can see how it works below."}
      </p>

      <ScoutEntry />

      <ScoutExample />

      <h2 id="scout-steps" style={H2}>
        What happens when you press it
      </h2>
      {/* role="list": WebKit drops a list's semantics under `list-style: none`, and the order is the point */}
      <ol
        role="list"
        aria-labelledby="scout-steps"
        style={{ listStyle: "none", margin: 0, padding: 0, maxWidth: 820, borderTop: "1px solid var(--color-divider)" }}
      >
        {STEPS.map((step, i) => (
          <li
            key={step}
            style={{
              display: "grid",
              gridTemplateColumns: "2.25em minmax(0, 1fr)",
              alignItems: "baseline",
              padding: "clamp(16px, 2vw, 24px) 0",
              borderBottom: "1px solid var(--color-hairline)",
            }}
          >
            <span style={NUMERAL}>{i + 1}</span>
            <p style={STEP}>{step}</p>
          </li>
        ))}
      </ol>

      {/* Progressive Disclosure: Deep Dive on Agent Architecture for Technical Buyers */}
      <details
        style={{
          marginTop: "clamp(36px, 4.5vw, 64px)",
          maxWidth: 820,
          border: "1px solid var(--color-hairline)",
          borderRadius: "var(--radius-md)",
          padding: "var(--space-4) var(--space-6)",
          background: "var(--color-surface)",
        }}
      >
        <summary
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-ui)",
            fontWeight: 650,
            color: "var(--color-text)",
            cursor: "pointer",
            outline: "none",
            userSelect: "none",
          }}
        >
          <span>Deep dive: How our autonomous agents verify companies behind the scenes</span>
        </summary>
        <div style={{ marginTop: "var(--space-3)", display: "grid", gap: "var(--space-3)", color: "var(--color-ink-2)" }}>
          <p style={{ fontFamily: "var(--font-serif)", fontSize: 15.5, lineHeight: 1.6, margin: 0 }}>
            Phiuto does not execute static keyword filters or sell stale databases. It deploys two coordinated agent tiers:
          </p>
          <div style={{ display: "grid", gap: "var(--space-2)", fontSize: "var(--text-note)", fontFamily: "var(--font-sans)" }}>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>1. Broad Discovery (System 1):</span>{" "}
              Identifies candidate pools across Nordic registries (Bolagsverket), official job ads (Platsbanken), and live web search.
            </div>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>2. Grounded Verification (System 2):</span>{" "}
              Inspects each candidate&apos;s real website. Extracts direct evidence quotes for your ICP criteria, confirms headcount and geography, and eliminates poor fits before you waste time contacting them.
            </div>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>3. The Checked Proof:</span>{" "}
              Every assertion links to a public source and retrieval timestamp. If a fact cannot be verified, it is flagged openly — never hallucinated.
            </div>
          </div>
        </div>
      </details>
    </Section>
  );
}
