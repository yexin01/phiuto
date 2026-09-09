import type { CSSProperties } from "react";
import type { Metadata } from "next";
import { Kicker, Section } from "@/components/Section";
import { LeadInspector } from "@/components/LeadInspector";
import { ProductSourceGraph } from "@/components/SourceGraph";
import { SystemArchitecture } from "@/components/SystemArchitecture";
import { CONTACT_LABEL, LINKEDIN_URL, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DIVIDER = "rgba(32,30,29,0.4)";
const HAIRLINE = "rgba(32,30,29,0.25)";

export const metadata: Metadata = pageMetadata({
  title: "Product",
  description:
    "The pipeline a search hands back, the system that produces it, and the source territory it navigates — from first contact through to customer success, with the evidence behind every claim.",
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

const BODY_BOLD: CSSProperties = { fontWeight: 800, color: INK };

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
          Three things, in order: the pipeline a search hands back and how it is worked from first
          contact through to customer success, the system that produces it, and the source territory
          it navigates. Every material claim carries the evidence behind it.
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

      {/* ── Get in touch — the red poster field ────────────────────── */}
      <Section
        id="contact"
        label="Get in touch"
        rule={false}
        background={ACCENT}
        color="#f3f2f2"
        padding="clamp(72px,10vw,120px) clamp(20px,4.5vw,32px)"
      >
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(36px,5.4vw,68px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.04,
            margin: "0 0 24px",
            maxWidth: 1000,
          }}
        >
          Tell us what you sell and who you sell to.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 20,
            lineHeight: 1.5,
            margin: "0 0 44px",
            maxWidth: 640,
            color: "rgba(243,242,242,0.85)",
          }}
        >
          We are early, and working with a small number of teams first — B2B sales, GTM and revenue
          teams, agencies, founder-led sales.
        </p>
        <div
          data-reveal="3"
          style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}
        >
          <a
            href={LINKEDIN_URL}
            target="_blank"
            rel="noopener"
            className="btn btn-ink"
            style={{ fontSize: 16, padding: "15px 28px" }}
          >
            {CONTACT_LABEL}
          </a>
          <span style={{ fontSize: 15, color: "rgba(243,242,242,0.8)" }}>
            Message the founder on LinkedIn. We build the first search with you.
          </span>
        </div>
      </Section>
    </>
  );
}
