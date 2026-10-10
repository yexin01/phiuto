import type { CSSProperties } from "react";
import type { Metadata } from "next";

import { ModeStrip } from "@/components/ModeStrip";
import { Section } from "@/components/Section";
import { pageMetadata } from "@/lib/site";

import { ScoutEntry } from "./ScoutEntry";
import { ScoutExample } from "@/components/ScoutExample";
import { SCOUT_OPEN } from "./live";

/**
 * Indexed only when the scout is actually open: an engine to talk to (ledger Ruling 24) AND the
 * privacy notice (Ruling 36). A page that says "opening soon" must not be what search results
 * promise, and the sitemap uses the same condition.
 */
export const metadata: Metadata = {
  ...pageMetadata({
    title: "Scout",
    description:
      "Give the scout your company's website. It reads what you sell, looks for companies that fit in public company registers (Sweden, Norway and Finland today) and job ads (Sweden today), company websites and the open web, and shows you every source it used.",
    path: "/scout",
  }),
  robots: SCOUT_OPEN ? undefined : { index: false, follow: false },
};

/**
 * What the scout does after the button is pressed, in the order it does it. The register and
 * job-ad lanes exist for the Nordic countries only, so step 2 says where (ledger Ruling 66e): a
 * seller elsewhere must not be told the scout searched sources it has none of.
 */
const STEPS = [
  "It reads your website to learn what you sell and who buys it.",
  "It searches public company registers (Sweden, Norway and Finland today) and job ads (Sweden today), company websites and the open web for companies that match, and reads their pages.",
  "You get the companies that fit and the role to reach at each, with the sources behind them. Public scouts do not show people's names.",
];

/* ── type roles (DESIGN.md) ─────────────────────────────────────────────── */

/** The page's claim: Literata at the h1 role. */
const H1: CSSProperties = {
  fontSize: "clamp(32px, 3.6vw, 48px)",
  fontWeight: 540,
  lineHeight: 1.05,
  letterSpacing: "-0.026em",
  maxWidth: "28ch",
  margin: "0 0 clamp(14px, 1.6vw, 20px)",
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: "var(--color-ink-2)",
  maxWidth: "58ch",
  margin: "0 0 clamp(24px, 2.8vw, 36px)",
};

const H2: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  margin: "0 0 clamp(12px, 1.4vw, 18px)",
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
    <>
    <ModeStrip mode={SCOUT_OPEN ? "open" : "closed"} />
    <Section className="op" label="Start a scout" rule={false} padding="clamp(32px, 4.5vw, 64px) var(--page-pad) clamp(72px, 9vw, 128px)">
      <h1 style={H1}>The scout reads your website and finds the companies that fit.</h1>
      <p style={LEDE}>You watch it work, search by search and page by page, and see every source it used.</p>

      <div className="op-entry">
        <ScoutEntry />

        <aside aria-labelledby="scout-steps">
          <h2 id="scout-steps" style={H2}>
            What happens when you press it
          </h2>
          {/* role="list": WebKit drops a list's semantics under `list-style: none`, and the order is the point */}
          <ol role="list" aria-labelledby="scout-steps" className="op-steps-list">
            {STEPS.map((step, i) => (
              <li key={step}>
                <span style={NUMERAL}>{i + 1}</span>
                <p style={STEP}>{step}</p>
              </li>
            ))}
          </ol>
        </aside>
      </div>

      <ScoutExample />

      {/* How the scout checks a company: for a reader who wants the detail */}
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
            userSelect: "none",
          }}
        >
          <span>How the scout checks a company</span>
        </summary>
        <div style={{ marginTop: "var(--space-3)", display: "grid", gap: "var(--space-3)", color: "var(--color-ink-2)" }}>
          <p style={{ fontFamily: "var(--font-serif)", fontSize: 15.5, lineHeight: 1.6, margin: 0 }}>
            The scout starts from your goal and checks each company against it. It works in three steps.
          </p>
          <div style={{ display: "grid", gap: "var(--space-2)", fontSize: "var(--text-note)", fontFamily: "var(--font-sans)" }}>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>1. Find candidates.</span>{" "}
              It searches public company registers (Sweden, Norway and Finland today) and job ads (Sweden today), and the open web.
            </div>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>2. Read each company.</span>{" "}
              It reads the candidate&apos;s own website and checks it against your brief. A company that misses a must-have is set aside, with the reason.
            </div>
            <div style={{ padding: "var(--space-2) 0", borderTop: "1px solid var(--color-hairline)" }}>
              <span style={{ fontWeight: 650, color: "var(--color-text)" }}>3. Show the evidence.</span>{" "}
              Each claim about a company points to a public source and the time it was read. A claim the scout could not check is marked as such.
            </div>
          </div>
        </div>
      </details>
    </Section>
    </>
  );
}
