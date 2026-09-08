import { Fragment, type CSSProperties, type ReactNode } from "react";
import type { Metadata } from "next";
import { Kicker, Section } from "@/components/Section";
import { LeadInspector } from "@/components/LeadInspector";
import { NextPageLink } from "@/components/NextPageLink";
import { PlanStrategyTable } from "@/components/PlanStrategyTable";
import { ProductSourceGraph } from "@/components/SourceGraph";
import { SystemArchitecture } from "@/components/SystemArchitecture";
import { pageMetadata, routes } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";
const DIVIDER = "rgba(32,30,29,0.4)";
const HAIRLINE = "rgba(32,30,29,0.25)";

export const metadata: Metadata = pageMetadata({
  title: "Product",
  description:
    "From “this is what I sell” to a working pipeline: an interview that gets your business, a search architecture curated around it, a plan you approve with the cost shown — and a place to work the leads from first contact through to customer success, with the analytics built on your own outcomes.",
  path: "/product",
});

/** Every section heading on this page shares one scale; only the measure moves. */
const H2: CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
};

/** The label above a panel or a column of rows. */
const LABEL: CSSProperties = {
  fontSize: 14,
  fontWeight: 800,
  letterSpacing: "0.14em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.55)",
};

/** The closing line each section lands on. */
const CODA: CSSProperties = {
  fontSize: 24,
  fontWeight: 800,
  letterSpacing: "-0.01em",
  lineHeight: 1.35,
};

/* ── #pipeline ─────────────────────────────────────────────────────────────── */

/** Ninety days of pipeline, stage by stage. The last two are the accent field:
 *  the point of the product is that it does not stop at the meeting. */
const FUNNEL: { label: string; value: string; sub: string; won?: boolean }[] = [
  { label: "Leads found", value: "1,284", sub: "across 9 searches" },
  { label: "Qualifying", value: "612", sub: "48% of previous" },
  { label: "Contacted", value: "410", sub: "67% of previous" },
  { label: "Replied", value: "126", sub: "31% of previous" },
  { label: "Meetings", value: "48", sub: "38% of previous" },
  { label: "Won", value: "11", sub: "23% of previous", won: true },
  { label: "Expanding", value: "4", sub: "36% of previous", won: true },
];

/** Twelve weeks, plotted in the chart's own 620×178 viewBox. */
const WEEK_X = [40, 90.9, 141.8, 192.7, 243.6, 294.5, 345.5, 396.4, 447.3, 498.2, 549.1, 600];
const REPLIES_Y = [127, 115.5, 127, 104, 92.5, 104, 81, 69.5, 81, 58, 46.5, 23.5];
const MEETINGS_Y = [138.5, 138.5, 127, 127, 127, 115.5, 115.5, 104, 104, 92.5, 81, 58];
const GRIDLINES: { y: number; label: string }[] = [
  { y: 150, label: "0" },
  { y: 104, label: "4" },
  { y: 58, label: "8" },
  { y: 12, label: "12" },
];

const points = (ys: number[]) => WEEK_X.map((x, i) => `${x},${ys[i]}`).join(" ");

/** Cost per qualified lead across nine runs — the curve that decides whether
 *  this is software or services. */
const COST_RUNS: { run: string; width: string; accent?: boolean; value: string }[] = [
  { run: "run 1", width: "100%", value: "€18.40" },
  { run: "run 5", width: "61%", value: "€11.20" },
  { run: "run 9", width: "41%", accent: true, value: "€7.60" },
];

/** Patterns found in this seller's own outcomes, with the sample size shown. */
const WORKING: { label: string; width: string; pct: string; n: string; accent?: boolean }[] = [
  { label: "Recent sustainability hire", width: "86%", pct: "38%", n: "n=63", accent: true },
  { label: "Sustainability lead as first contact", width: "66%", pct: "29%", n: "n=142", accent: true },
  { label: "No competitor footprint visible", width: "55%", pct: "24%", n: "n=88" },
  { label: "First report due this year", width: "48%", pct: "21%", n: "n=51" },
  { label: "CFO as first contact", width: "20%", pct: "9%", n: "n=97" },
];

/** One lead's whole life. The accent days are the two the system owns rather
 *  than the seller: the re-check before contact, and what the win writes back. */
const TIMELINE: { day: string; title: string; body: string; accent?: boolean }[] = [
  {
    day: "Day 0",
    title: "Opener drafted",
    body: "Fact-based, evidence-linked, rewritten by you. Phiuto has no send button.",
  },
  {
    day: "Day 0",
    title: "Re-checked before contact",
    body: "Role still current, company still in scope — verified the morning you reach out.",
    accent: true,
  },
  {
    day: "Day 4",
    title: "Follow-up proposed",
    body: "Drafted only because a new signal landed: they published the report.",
  },
  {
    day: "Day 9",
    title: "Replied",
    body: "Marked in the pipeline — the first real outcome data on this segment.",
  },
  {
    day: "Day 12",
    title: "Meeting",
    body: "Buying group updated: CFO added as sponsor from a public appointment notice.",
  },
  {
    day: "Day 54",
    title: "Won",
    body: "Written back to your model: this profile, this signal, this persona, this approach.",
    accent: true,
  },
  {
    day: "Day 90",
    title: "Expansion signal",
    body: "They opened a second site. Same engine, now working for customer success.",
    accent: true,
  },
];

/* ── #idea ─────────────────────────────────────────────────────────────────── */

/** What a database asks of you, in the order it asks it. */
const DATABASE_STEPS = ["Pick filters", "Search → Export", "Done — the thinking is still yours"];

/* ── #system ───────────────────────────────────────────────────────────────── */

/** The rules that are not a policy page — they are checks in the code path. */
const NON_NEGOTIABLES = [
  "Provenance is part of the record, not a log.",
  "Confidence is computed from corroboration — never asserted by a model.",
  "Licence terms and personal-data limits are checked in code, at acquisition and at delivery.",
  "Budgets are hard ceilings — nothing spends past your approval.",
  "Every run is replayable — auditable end to end.",
  "“No decision-maker is publicly identifiable, because Y” is an output type, not an exception.",
];

/* ── #depth ────────────────────────────────────────────────────────────────── */

/** Each refusal, and why it is a refusal rather than a missing feature. */
const NOT_A: { lead: string; rest: string }[] = [
  {
    lead: "Not a contact database.",
    rest: "We don't sell a pre-built list with a search box. We find, for your goal, the people who fit — and show our work.",
  },
  {
    lead: "Not an AI SDR.",
    rest: "Phiuto does not blast sequences. It prepares the conversation; you decide to have it. Nothing is ever sent without you.",
  },
  {
    lead: "Not a workflow builder.",
    rest: "No canvas of nodes to wire up. The plan is proposed by the system and edited by you, not authored from scratch.",
  },
  {
    lead: "Not a scraper of private data.",
    rest: "Nothing from behind our own logins, nothing a person hasn't made publicly and professionally visible, nothing that breaches a platform's terms.",
  },
  {
    lead: "Not a model company.",
    rest: "The model is a component. The intelligence is in understanding the seller, source knowledge, strategy selection and evaluation.",
  },
  {
    lead: "Not a replacement for the seller.",
    rest: "Phiuto assembles and verifies the context; you have the conversation.",
  },
];

const QUESTIONS: { q: string; a: string }[] = [
  {
    q: "Isn't this just scraping LinkedIn?",
    a: "No. People are found from public evidence across many sources; profiles only confirm a role, within terms. Later, your own account — as an explicitly consented, scoped connection. It is the only posture that survives enforcement.",
  },
  {
    q: "How do you know the data is right?",
    a: "Confidence is computed from independent corroboration, not asserted, with provenance on every material claim and a date on every role. We'd rather deliver 41 of 50 with a gap report than 50 with 12 guesses.",
  },
  {
    q: "Won't the AI labs just do this?",
    a: "Models improve reasoning, not access, consent, source knowledge, verification, or your outcome history. Those are accumulated operational assets, and one of them is a model of your business that a competitor would have to be re-taught.",
  },
  {
    q: "What happens when a goal can't be completed?",
    a: "Phiuto says so: which companies fit but have no publicly identifiable decision-maker, why, and what it would cost to close the gap. A system that can only succeed will pad the list.",
  },
];

const BODY_BOLD: CSSProperties = { fontWeight: 800, color: INK };
const DEPTH_P: CSSProperties = { fontSize: 16.5, lineHeight: 1.55, color: "rgba(32,30,29,0.8)" };

/** One row of the closing accordion: the rule is heavy above the first and
 *  below the last, hairline in between, so the stack reads as one block. */
function DepthItem({
  title,
  first,
  last,
  children,
}: {
  title: string;
  first?: boolean;
  last?: boolean;
  children: ReactNode;
}) {
  return (
    <details
      style={{
        borderTop: first ? `2px solid ${DIVIDER}` : `1px solid ${HAIRLINE}`,
        ...(last ? { borderBottom: `2px solid ${DIVIDER}` } : null),
      }}
    >
      <summary
        className="link-accent-hover"
        style={{
          display: "flex",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: 24,
          padding: "22px 0",
          cursor: "pointer",
          listStyle: "none",
          fontSize: 20,
          fontWeight: 800,
        }}
      >
        <span>{title}</span>
        <span style={{ color: ACCENT, fontSize: 22 }}>+</span>
      </summary>
      {children}
    </details>
  );
}

export default function ProductPage() {
  return (
    <>
      {/* ── Intro ──────────────────────────────────────────────────────── */}
      <Section
        label="Product intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Product</Kicker>
        <h1
          data-reveal="1"
          style={{
            fontSize: "clamp(38px,5vw,64px)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.03,
            margin: "0 0 20px",
            maxWidth: 960,
          }}
        >
          A pipeline that builds itself around your sales goal.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 760,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          From “this is what I sell” to a working pipeline: an interview that gets your business, a
          search architecture curated around it, a plan you approve with the cost shown — and a
          place to work the leads from first contact through to customer success, with the analytics
          built on your own outcomes.
        </p>
      </Section>

      {/* ── Plan Mode ──────────────────────────────────────────────────── */}
      <Section id="plan" label="Plan Mode">
        <Kicker>Plan Mode</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          See the plan — and the cost — before it is spent.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 760,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Phiuto weighs search strategies across public, seller-connected and commercial sources —
          scored on yield, fit quality, freshness, cost, speed, access and compliance. It picks the
          best path for your goal, not the most complete one available: a founder who wants twenty
          good conversations this month should not be sold a paid-data path. You can remove a
          source, add your own list, tighten a criterion or cap the budget before anything runs.
        </p>

        <PlanStrategyTable />

        <p data-reveal="0" style={{ ...CODA, margin: "56px 0 0", maxWidth: 860 }}>
          If a goal needs paid access, your own connected account, or personal data beyond the
          public professional baseline, Phiuto asks rather than assuming.
        </p>
      </Section>

      {/* ── The pipeline ───────────────────────────────────────────────── */}
      <Section id="pipeline" label="The pipeline">
        <Kicker>The pipeline</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          From lead to customer success — in one place.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 44px",
            maxWidth: 880,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          The search hands over a pipeline, not a spreadsheet. Every lead arrives with the evidence
          behind it, the signal that makes now the moment, and a confidence number you can argue
          with. Every outcome you mark goes back into a search architecture built around your team —
          so the next brief is sharper than the last.
        </p>

        {/* the 90-day funnel */}
        <div
          data-reveal="3"
          style={{ border: `2px solid ${INK}`, background: "#f7f6f6", margin: "0 0 56px" }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
              flexWrap: "wrap",
              padding: "12px 18px",
              borderBottom: `1px solid ${DIVIDER}`,
            }}
          >
            <span
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
              }}
            >
              Your pipeline — last 90 days, 9 searches
            </span>
            <span style={{ fontSize: 12.5, color: "rgba(32,30,29,0.55)" }}>illustrative</span>
          </div>
          <div
            data-scroll-x
            tabIndex={0}
            style={{ display: "grid", gridTemplateColumns: "repeat(7,minmax(0,1fr))" }}
          >
            {FUNNEL.map((f, i) => (
              <div
                key={f.label}
                style={{
                  padding: "16px 18px",
                  borderRight: i === FUNNEL.length - 1 ? "none" : `1px solid ${DIVIDER}`,
                  minWidth: 0,
                  ...(f.won ? { background: "#fff2ef" } : null),
                }}
              >
                <div
                  style={{
                    fontSize: 11.5,
                    fontWeight: 800,
                    letterSpacing: "0.1em",
                    textTransform: "uppercase",
                    color: f.won ? ACCENT : "rgba(32,30,29,0.55)",
                  }}
                >
                  {f.label}
                </div>
                <div
                  style={{
                    fontSize: "clamp(24px,2.6vw,34px)",
                    fontWeight: 800,
                    letterSpacing: "-0.02em",
                    lineHeight: 1.1,
                    marginTop: 6,
                  }}
                >
                  {f.value}
                </div>
                <div style={{ fontSize: 12.5, color: "rgba(32,30,29,0.5)", marginTop: 2 }}>
                  {f.sub}
                </div>
              </div>
            ))}
          </div>
        </div>

        <LeadInspector />

        {/* the analytics, built on this seller's own outcomes */}
        <div data-reveal="0" style={{ ...LABEL, margin: "0 0 16px" }}>
          Analytics — built on your outcomes, not a benchmark
        </div>
        <div
          data-cols
          data-reveal="1"
          style={{
            display: "grid",
            gridTemplateColumns: "7fr 5fr",
            gap: 8,
            margin: "0 0 56px",
          }}
        >
          <div style={{ border: `1px solid ${DIVIDER}`, padding: "24px 26px" }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "baseline",
                gap: 16,
                flexWrap: "wrap",
                margin: "0 0 14px",
              }}
            >
              <span style={{ fontSize: 17, fontWeight: 800 }}>
                Conversations and meetings per week
              </span>
              <span style={{ display: "inline-flex", gap: 16, flexWrap: "wrap" }}>
                <span style={{ fontSize: 12.5, fontWeight: 700, color: "rgba(32,30,29,0.55)" }}>
                  <span
                    style={{
                      display: "inline-block",
                      width: 14,
                      height: 2,
                      background: "rgba(32,30,29,0.45)",
                      verticalAlign: "middle",
                      marginRight: 6,
                    }}
                  />
                  replies
                </span>
                <span style={{ fontSize: 12.5, fontWeight: 700, color: ACCENT }}>
                  <span
                    style={{
                      display: "inline-block",
                      width: 14,
                      height: 3,
                      background: ACCENT,
                      verticalAlign: "middle",
                      marginRight: 6,
                    }}
                  />
                  meetings booked
                </span>
              </span>
            </div>

            <svg
              viewBox="0 0 620 178"
              width="100%"
              style={{ display: "block" }}
              role="img"
              aria-label="Meetings booked and conversations per week over twelve weeks"
            >
              {GRIDLINES.map((g) => (
                <g key={g.label}>
                  <line
                    x1="40"
                    y1={g.y}
                    x2="600"
                    y2={g.y}
                    stroke="rgba(32,30,29,0.15)"
                    strokeWidth="1"
                  />
                  <text
                    x="30"
                    y={g.y + 4}
                    textAnchor="end"
                    fontFamily="Archivo,sans-serif"
                    fontSize="11"
                    fill="rgba(32,30,29,0.45)"
                  >
                    {g.label}
                  </text>
                </g>
              ))}
              <polyline
                points={points(REPLIES_Y)}
                fill="none"
                stroke="rgba(32,30,29,0.45)"
                strokeWidth="2"
              />
              <polyline points={points(MEETINGS_Y)} fill="none" stroke={ACCENT} strokeWidth="2.5" />
              {WEEK_X.map((x, i) => (
                <circle key={x} cx={x} cy={MEETINGS_Y[i]} r="3" fill={ACCENT} />
              ))}
              <text
                x="40"
                y="172"
                fontFamily="Archivo,sans-serif"
                fontSize="11"
                fill="rgba(32,30,29,0.45)"
              >
                w1
              </text>
              <text
                x="600"
                y="172"
                textAnchor="end"
                fontFamily="Archivo,sans-serif"
                fontSize="11"
                fill="rgba(32,30,29,0.45)"
              >
                w12
              </text>
            </svg>

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: 24,
                marginTop: 12,
                paddingTop: 14,
                borderTop: `1px solid ${HAIRLINE}`,
              }}
            >
              <span style={{ fontSize: 14.5, color: "rgba(32,30,29,0.75)" }}>
                Meetings <b style={BODY_BOLD}>8× in 12 weeks</b>
              </span>
              <span style={{ fontSize: 14.5, color: "rgba(32,30,29,0.75)" }}>
                Research time <b style={BODY_BOLD}>−11 h/week</b> vs. your own baseline
              </span>
            </div>
          </div>

          <div
            style={{
              border: `1px solid ${DIVIDER}`,
              padding: "24px 26px",
              display: "flex",
              flexDirection: "column",
            }}
          >
            <span style={{ fontSize: 17, fontWeight: 800, margin: "0 0 4px" }}>
              Cost per qualified lead
            </span>
            <span style={{ fontSize: 13.5, color: "rgba(32,30,29,0.55)", margin: "0 0 14px" }}>
              The number that decides whether this is software or services.
            </span>
            {COST_RUNS.map((c) => (
              <div
                key={c.run}
                style={{
                  display: "grid",
                  gridTemplateColumns: "64px 1fr 78px",
                  gap: 14,
                  alignItems: "center",
                  padding: "9px 0",
                }}
              >
                <span style={{ fontSize: 13, fontWeight: 800, color: "rgba(32,30,29,0.55)" }}>
                  {c.run}
                </span>
                <div style={{ height: 12, background: "rgba(32,30,29,0.12)" }}>
                  <div
                    style={{
                      height: 12,
                      width: c.width,
                      background: c.accent ? ACCENT : "rgba(32,30,29,0.45)",
                    }}
                  />
                </div>
                <span
                  style={{
                    fontSize: 15,
                    fontWeight: 800,
                    textAlign: "right",
                    ...(c.accent ? { color: ACCENT } : null),
                  }}
                >
                  {c.value}
                </span>
              </div>
            ))}
            <span
              style={{
                fontSize: 14,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.7)",
                marginTop: 14,
                paddingTop: 14,
                borderTop: `1px solid ${HAIRLINE}`,
              }}
            >
              Falls because the companies are already resolved, the sources are already understood,
              and your model already knows what a good lead looks like.
            </span>
          </div>
        </div>

        {/* what's working, and one lead's whole life */}
        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "6fr 6fr",
            gap: 56,
            margin: "0 0 8px",
          }}
        >
          <div>
            <div style={{ ...LABEL, margin: "0 0 4px" }}>
              What&#39;s working — for you, with sample sizes
            </div>
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                borderBottom: `2px solid ${DIVIDER}`,
              }}
            >
              {WORKING.map((w) => (
                <div
                  key={w.label}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1fr 120px 62px",
                    gap: 16,
                    alignItems: "center",
                    padding: "11px 0",
                    borderTop: `1px solid ${HAIRLINE}`,
                  }}
                >
                  <span style={{ fontSize: 15.5, color: "rgba(32,30,29,0.82)" }}>{w.label}</span>
                  <div style={{ height: 10, background: "rgba(32,30,29,0.12)" }}>
                    <div
                      style={{
                        height: 10,
                        width: w.width,
                        background: w.accent ? ACCENT : "rgba(32,30,29,0.45)",
                      }}
                    />
                  </div>
                  <span style={{ fontSize: 14.5, fontWeight: 800, textAlign: "right" }}>
                    {w.pct}
                    <span
                      style={{
                        display: "block",
                        fontSize: 11.5,
                        fontWeight: 600,
                        color: "rgba(32,30,29,0.45)",
                      }}
                    >
                      {w.n}
                    </span>
                  </span>
                </div>
              ))}
            </div>
            <p
              style={{
                fontSize: 16,
                lineHeight: 1.55,
                color: "rgba(32,30,29,0.75)",
                margin: "20px 0 0",
              }}
            >
              When a pattern is strong enough, Phiuto proposes it as a change to your search —{" "}
              <i>
                “your won deals skew to companies that hired into the function in the last six
                months; shall I weight that?”
              </i>{" "}
              You confirm it or dismiss it. Nothing changes behind your back.
            </p>
          </div>

          <div>
            <div style={{ ...LABEL, margin: "0 0 4px" }}>
              One lead, first outreach to customer success
            </div>
            <div style={{ display: "flex", flexDirection: "column" }}>
              {TIMELINE.map((t, i) => (
                <div
                  key={t.title}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "78px 1fr",
                    gap: 18,
                    padding: "14px 0",
                    borderTop: `1px solid ${HAIRLINE}`,
                    ...(i === TIMELINE.length - 1
                      ? { borderBottom: `2px solid ${DIVIDER}` }
                      : null),
                  }}
                >
                  <span
                    style={{
                      fontSize: 13,
                      fontWeight: 800,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: t.accent ? ACCENT : "rgba(32,30,29,0.5)",
                    }}
                  >
                    {t.day}
                  </span>
                  <span>
                    <b style={{ fontSize: 15.5, fontWeight: 800, display: "block" }}>{t.title}</b>
                    <span
                      style={{ fontSize: 14.5, lineHeight: 1.5, color: "rgba(32,30,29,0.7)" }}
                    >
                      {t.body}
                    </span>
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <p data-reveal="0" style={{ ...CODA, margin: "56px 0 0", maxWidth: 940 }}>
          Every number here is yours — measured on your leads, your outcomes, your market.{" "}
          <span style={{ color: ACCENT }}>
            A run that produces no reusable knowledge is a run we ran badly.
          </span>
        </p>
      </Section>

      {/* ── Why it's different ─────────────────────────────────────────── */}
      <Section id="idea" label="Why it's different">
        <Kicker>Why it&#39;s different</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 56px" }}>
          Goal-driven, not filter-driven.
        </h2>

        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 64,
            alignItems: "start",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ ...LABEL, margin: "0 0 8px" }}>A database with filters</div>
            {DATABASE_STEPS.map((s, i) => (
              <Fragment key={s}>
                {i > 0 ? (
                  <div style={{ fontSize: 15, color: "rgba(32,30,29,0.45)", paddingLeft: 18 }}>
                    ↓
                  </div>
                ) : null}
                <div
                  style={{
                    border: "1px solid rgba(32,30,29,0.35)",
                    padding: "12px 18px",
                    fontSize: 16,
                    fontWeight: 600,
                    color: "rgba(32,30,29,0.6)",
                  }}
                >
                  {s}
                </div>
              </Fragment>
            ))}
            <p
              style={{
                fontSize: 17,
                lineHeight: 1.5,
                margin: "16px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              The list is whatever matched the filters. It stops when the export finishes — whether
              or not anyone in it is worth calling.
            </p>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ ...LABEL, color: ACCENT, margin: "0 0 8px" }}>Phiuto</div>
            <div style={{ border: `2px solid ${INK}`, padding: "12px 18px", fontSize: 16 }}>
              <b style={{ fontWeight: 800 }}>Goal</b> — “50 Swedish companies in CSRD scope, the
              person who owns reporting at each, none of my customers.”
            </div>
            <div style={{ fontSize: 15, color: "rgba(32,30,29,0.45)", paddingLeft: 18 }}>↓</div>
            <div
              style={{
                border: `2px solid ${INK}`,
                padding: "12px 18px",
                fontSize: 16,
                fontWeight: 800,
              }}
            >
              Understand → Plan → Search → Verify → Evaluate
            </div>
            <div style={{ fontSize: 15, color: "rgba(32,30,29,0.45)", paddingLeft: 18 }}>↓</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div style={{ border: `2px solid ${INK}`, padding: "12px 16px", fontSize: 15.5 }}>
                <b style={{ fontWeight: 800 }}>Achieved?</b> Deliver the pipeline
              </div>
              <div
                style={{
                  border: `2px solid ${ACCENT}`,
                  color: DEEP,
                  padding: "12px 16px",
                  fontSize: 15.5,
                }}
              >
                <b style={{ fontWeight: 800 }}>Not yet?</b> Re-plan → search again ↺
              </div>
            </div>
            <p
              style={{
                fontSize: 17,
                lineHeight: 1.5,
                margin: "16px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              The search is constructed around the goal. It stops when the goal is satisfied — or
              when it can honestly say what it would take, and what it could not verify.
            </p>
          </div>
        </div>

        <div style={{ height: 2, background: DIVIDER, margin: "64px 0 28px" }} />
        <p
          data-reveal="0"
          style={{
            fontSize: 30,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.25,
            margin: 0,
          }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>A database executes a filter.</span>{" "}
          <span style={{ color: ACCENT }}>Phiuto pursues a goal.</span>
        </p>
      </Section>

      {/* ── The system ─────────────────────────────────────────────────── */}
      <Section id="system" label="The system">
        <Kicker>The system</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 860 }}>
          A qualified lead is not one API call.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Between “this is what I sell” and a person worth calling sits a coordinated system of
          specialised components — each one a real engineering problem. The agents are not the
          product; the system that drives them toward a sales objective, learns your business along
          the way, and can prove how it got there, is.
        </p>

        <SystemArchitecture />

        <div data-reveal="0" style={{ ...LABEL, margin: "72px 0 8px" }}>
          Non-negotiables — enforced in code
        </div>
        <div
          data-cols
          data-reveal="1"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            columnGap: 64,
            maxWidth: 1080,
          }}
        >
          {NON_NEGOTIABLES.map((n, i) => (
            <div
              key={n}
              style={{
                display: "flex",
                gap: 16,
                alignItems: "baseline",
                padding: "14px 0",
                borderTop: `1px solid ${HAIRLINE}`,
              }}
            >
              <span style={{ fontSize: 13, fontWeight: 800, color: ACCENT }}>
                {String(i + 1).padStart(2, "0")}
              </span>
              <span style={{ fontSize: 16, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>{n}</span>
            </div>
          ))}
        </div>

        <p data-reveal="0" style={{ ...CODA, margin: "56px 0 0", maxWidth: 900 }}>
          <span style={{ color: "rgba(32,30,29,0.62)" }}>The models are rented.</span> The seller
          models, the source intelligence, the company graph and the outcome data are ours — and
          they compound with every run.
        </p>
      </Section>

      {/* ── The source graph ───────────────────────────────────────────── */}
      <Section id="graph" label="The source graph">
        <Kicker>The source graph</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          Where the people are, as a territory our agents navigate.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 18,
            lineHeight: 1.55,
            margin: "0 0 40px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Every source we&#39;ve ever touched — registers, team pages, press, filings, job boards —
          is a node in a graph, connected by what links to what. Agents traverse it in parallel:
          reaching a node probes it, a page that names the right person turns it red and opens its
          neighbours, a dead end is recorded so no agent wastes time there again. The graph is live
          below.
        </p>

        <ProductSourceGraph />

        <p
          data-reveal="0"
          style={{
            fontSize: 15,
            lineHeight: 1.55,
            color: "rgba(32,30,29,0.62)",
            margin: "20px 0 0",
            maxWidth: 800,
          }}
        >
          Every traversal leaves the graph smarter: which sources name the decision-maker for which
          kind of company, what they cost, where they fail. Person-level knowledge decays in months
          and stays isolated per seller; company- and source-level knowledge is durable, and it is
          shared.
        </p>
      </Section>

      {/* ── In depth ───────────────────────────────────────────────────── */}
      <Section id="depth" label="In depth">
        <Kicker>In depth</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px" }}>
          If you want the detail.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.5,
            margin: "0 0 48px",
            maxWidth: 700,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          The core is above. The rest is here — positioning, personal data, pricing — for whoever is
          looking for it.
        </p>

        <div style={{ display: "flex", flexDirection: "column", maxWidth: 980 }}>
          <DepthItem title="What Phiuto is not" first>
            <div
              style={{
                padding: "4px 0 32px",
                display: "flex",
                flexDirection: "column",
                gap: 14,
                maxWidth: 860,
              }}
            >
              {NOT_A.map((n) => (
                <p key={n.lead} style={{ ...DEPTH_P, margin: 0 }}>
                  <b style={BODY_BOLD}>{n.lead}</b> {n.rest}
                </p>
              ))}
            </div>
          </DepthItem>

          <DepthItem title="Trust, provenance and personal data">
            <div style={{ padding: "4px 0 32px", maxWidth: 860 }}>
              <p style={{ ...DEPTH_P, margin: "0 0 16px" }}>
                For every material result, Phiuto can expose its <b style={BODY_BOLD}>source</b>,{" "}
                <b style={BODY_BOLD}>retrieval time</b>,{" "}
                <b style={BODY_BOLD}>transformation history</b>,{" "}
                <b style={BODY_BOLD}>verification</b>, <b style={BODY_BOLD}>confidence</b> — and its{" "}
                <b style={BODY_BOLD}>limitations</b>: what remains uncertain or unobtainable.
              </p>
              <p style={{ ...DEPTH_P, margin: "0 0 16px" }}>
                Licence terms are enforced in code: retention, redistribution and rate limits are
                attributes of each source, checked at acquisition and at delivery. Budgets are hard
                ceilings — no goal spends past its authorised limit without a checkpoint.
              </p>
              <p style={{ ...DEPTH_P, margin: 0 }}>
                People are found from public evidence — company websites, press, filings, registers.
                Public professional profiles are read within platform terms only to confirm and date
                a role we already found elsewhere; never from behind our own logins, never as a bulk
                crawl. Lawful basis is recorded per field, private contact details and anything
                about private life are blocked at extraction, retention and erasure run in code, and
                your person data is isolated from every other seller&#39;s. A seller should never be
                embarrassed on a call by something we said.
              </p>
            </div>
          </DepthItem>

          <DepthItem title="How pricing works">
            <div style={{ padding: "4px 0 32px", maxWidth: 860 }}>
              <p style={{ ...DEPTH_P, margin: "0 0 16px" }}>
                <b style={BODY_BOLD}>Subscription plus usage per completed goal</b> — the
                subscription covers the pipeline and small public-source searches; larger searches
                are priced on the plan you approved. Never per record, which rewards padding the
                list, and never per message sent.
              </p>
              <p style={{ ...DEPTH_P, margin: 0 }}>
                Four layers, sequenced: <b style={BODY_BOLD}>SaaS per seller</b> — the pipeline, the
                seller model, follow-up and tracking · <b style={BODY_BOLD}>usage</b> per completed
                goal · <b style={BODY_BOLD}>CRM connection, then a team tier</b> · a{" "}
                <b style={BODY_BOLD}>developer API</b>, only once goals complete unattended. Land
                with the seller. Expand to the team. Then to the stack.
              </p>
            </div>
          </DepthItem>

          <DepthItem title="Questions we get" last>
            <div
              style={{
                padding: "4px 0 32px",
                display: "flex",
                flexDirection: "column",
                gap: 20,
                maxWidth: 860,
              }}
            >
              {QUESTIONS.map((q) => (
                <div key={q.q}>
                  <p style={{ fontSize: 17, fontWeight: 800, margin: "0 0 6px" }}>{q.q}</p>
                  <p style={{ ...DEPTH_P, margin: 0 }}>{q.a}</p>
                </div>
              ))}
            </div>
          </DepthItem>
        </div>
      </Section>

      <NextPageLink href={routes.company} label="Company" />
    </>
  );
}
