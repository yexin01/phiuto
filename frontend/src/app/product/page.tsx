import type { CSSProperties, ReactNode } from "react";
import type { Metadata } from "next";
import { BetaBand } from "@/components/BetaBand";
import { ContactBand } from "@/components/ContactBand";
import { LeadInspector } from "@/components/LeadInspector";
import { Galley, Tick } from "@/components/Proof";
import { RiseText } from "@/components/RiseText";
import { Section } from "@/components/Section";
import { ProductSourceGraph } from "@/components/SourceGraph";
import { SystemArchitecture } from "@/components/SystemArchitecture";
import Link from "next/link";
import { ScoutExample } from "@/components/ScoutExample";
import { pageMetadata, routes, scoutActionLabel } from "@/lib/site";
import { SCOUT_OPEN } from "@/app/scout/live";
import { GRAPHITE, INK, ink } from "@/lib/tokens";

export const metadata: Metadata = pageMetadata({
  title: "Product",
  description:
    "The pipeline a search hands back, the system that produces it, the source territory it navigates, the scout and the workspace, with the evidence behind every claim.",
  path: "/product",
});

/* ── Type roles ────────────────────────────────────────────────────────────
   Literata sets the claims (headings, ledes, events, figures); Schibsted
   Grotesk is the checker (figure heads, labels, notes, table data). */

const H2: CSSProperties = {
  fontSize: "var(--text-h2)",
  fontWeight: 540,
  lineHeight: 1.06,
  letterSpacing: "-0.022em",
  maxWidth: "21ch",
  margin: "0 0 clamp(20px, 2.2vw, 28px)",
};

const H3: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 540,
  lineHeight: 1.2,
  letterSpacing: "-0.014em",
  margin: 0,
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: "var(--color-ink-2)",
  maxWidth: "62ch",
  margin: 0,
};

const BODY: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-body)",
  lineHeight: 1.62,
  color: "var(--color-ink-2)",
  margin: 0,
};

/** The line a section lands on: set, not shouted, and in one colour. */
const CODA: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(23px, 2.3vw, 31px)",
  fontWeight: 460,
  lineHeight: 1.34,
  letterSpacing: "-0.012em",
  color: "var(--color-text)",
  maxWidth: "38ch",
  margin: "clamp(72px, 8vw, 120px) 0 0",
};

/** The checker's interface voice at figure-head size. */
const FIG_TITLE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  fontWeight: 650,
  lineHeight: 1.35,
  color: "var(--color-text)",
};

const NOTE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
};

const TABULAR: CSSProperties = { fontVariantNumeric: "tabular-nums lining-nums" };

/** A ledger's head and foot rule, and the hairline between its rows. */
const RULE_INK = "1px solid var(--color-text)";
const HAIRLINE = "1px solid var(--color-hairline)";

/** The space between a section's heading block and its first figure. */
const HEAD_GAP = "clamp(44px, 5vw, 72px)";

/* ── #pipeline data (illustrative) ─────────────────────────────────────────── */

/** Ninety days of pipeline, stage by stage. The last two are outcomes the
 *  seller confirmed, so they carry the checker's tick. */
const FUNNEL: { label: string; value: string; sub: string; confirmed?: boolean }[] = [
  { label: "Leads found", value: "1,284", sub: "across 9 searches" },
  { label: "Qualifying", value: "612", sub: "48% of previous" },
  { label: "Contacted", value: "410", sub: "67% of previous" },
  { label: "Replied", value: "126", sub: "31% of previous" },
  { label: "Meetings", value: "48", sub: "38% of previous" },
  { label: "Won", value: "11", sub: "23% of previous", confirmed: true },
  { label: "Expanding", value: "4", sub: "36% of previous", confirmed: true },
];

/** Twelve weeks of replies and meetings booked, per week. */
const REPLIES = [2, 3, 2, 4, 5, 4, 6, 7, 6, 8, 9, 11];
const MEETINGS = [1, 1, 2, 2, 2, 3, 3, 4, 4, 5, 6, 8];
const Y_MAX = 12;
const Y_TICKS = [0, 4, 8, 12];
const LAST = REPLIES.length - 1;

/** Cost per qualified lead across nine runs: the curve that decides whether
 *  this is software or services. Earlier runs are the comparison. */
const COST_RUNS: { run: string; width: string; value: string; latest?: boolean }[] = [
  { run: "Run 1", width: "100%", value: "€18.40" },
  { run: "Run 5", width: "61%", value: "€11.20" },
  { run: "Run 9", width: "41%", value: "€7.60", latest: true },
];

/** Patterns found in this seller's own outcomes, with the sample size shown. */
const WORKING: { label: string; width: string; pct: string; n: number }[] = [
  { label: "Recent sustainability hire", width: "86%", pct: "38%", n: 63 },
  { label: "Sustainability lead as first contact", width: "66%", pct: "29%", n: 142 },
  { label: "No competitor footprint visible", width: "55%", pct: "24%", n: 88 },
  { label: "First report due this year", width: "48%", pct: "21%", n: 51 },
  { label: "CFO as first contact", width: "20%", pct: "9%", n: 97 },
];

/** One lead's whole life. The ticked days are checks and confirmed outcomes:
 *  the re-check before contact, the win, and the expansion it led to. */
const TIMELINE: { day: string; title: string; body: string; tick?: "Checked" | "Confirmed outcome" }[] = [
  {
    day: "Day 0",
    title: "Opener drafted",
    body: "Fact-based, evidence-linked, rewritten by you. Phiuto has no send button.",
  },
  {
    day: "Day 0",
    title: "Re-checked before contact",
    body: "Role still current, company still in scope — verified the morning you reach out.",
    tick: "Checked",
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
    tick: "Confirmed outcome",
  },
  {
    day: "Day 90",
    title: "Expansion signal",
    body: "They opened a second site. Same engine, now working for customer success.",
    tick: "Confirmed outcome",
  },
];

/* ── #system data ──────────────────────────────────────────────────────────── */

/** Rules that are not a policy page: each is a check in the code path. Not a
 *  sequence, so not numbered. */
const NON_NEGOTIABLES = [
  "Provenance is part of the record, not a log.",
  "Confidence is computed from corroboration — never asserted by a model.",
  "Licence terms and personal-data limits are checked in code, at acquisition and at delivery.",
  "Budgets are hard ceilings — a run stops at its limit, never past it.",
  "Every run keeps its evidence trail — auditable end to end.",
  "“This company could not be tested from public pages, because Y” is an output type, not an exception.",
];

/** The intro's margin: the three parts of the page, in the order the lede names them. */
const CONTENTS = [
  { href: "#pipeline", label: "The pipeline" },
  { href: "#system", label: "The system" },
  { href: "#graph", label: "The source graph" },
  { href: "#scout", label: "The scout" },
  { href: "#workspace", label: "The workspace" },
];

/* ── Pieces ────────────────────────────────────────────────────────────────── */

/** The label every figure with numbers carries. The site publishes no
 *  first-party numbers, so the page says so where the numbers are. */
function Illustrative() {
  return (
    <span
      style={{
        display: "inline-block",
        fontFamily: "var(--font-sans)",
        fontSize: "var(--text-micro)",
        fontWeight: 650,
        lineHeight: 1.3,
        color: "var(--color-graphite)",
        border: "1px solid var(--color-divider)",
        borderRadius: "var(--radius-sm)",
        padding: "2px 7px",
        whiteSpace: "nowrap",
      }}
    >
      Illustrative
    </span>
  );
}

/** A figure's head: its title (and an optional gloss) left, the label right. */
function FigureHead({
  title,
  sub,
  children,
}: {
  title: ReactNode;
  sub?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <figcaption
      style={{
        display: "flex",
        alignItems: "flex-start",
        justifyContent: "space-between",
        gap: "10px 20px",
        flexWrap: "wrap",
        margin: "0 0 18px",
      }}
    >
      <span style={{ minWidth: 0 }}>
        <span style={{ ...FIG_TITLE, display: "block" }}>{title}</span>
        {sub ? <span style={{ ...NOTE, display: "block", marginTop: 3 }}>{sub}</span> : null}
      </span>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        {children}
        <Illustrative />
      </span>
    </figcaption>
  );
}

/** A section's heading and lede. */
function SectionHead({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <div style={{ margin: `0 0 ${HEAD_GAP}` }}>
      <h2 style={H2}>{title}</h2>
      <p style={LEDE}>{children}</p>
    </div>
  );
}

/** The funnel as a proof tally: one ruled ledger row, stage by stage. */
function PipelineTally() {
  return (
    <figure style={{ margin: "0 0 clamp(56px, 6vw, 88px)" }}>
      <FigureHead title="Your pipeline, last 90 days, 9 searches">
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-micro)",
            fontWeight: 550,
            color: "var(--color-graphite)",
            whiteSpace: "nowrap",
          }}
        >
          <Tick size={14} kind="ink" />
          Confirmed outcome
        </span>
      </FigureHead>

      <div data-scroll-x data-proof="scroll" tabIndex={0} role="region" aria-label="Pipeline by stage">
        <table
          className="proof-table"
          style={{
            minWidth: 720,
            tableLayout: "fixed",
            borderTop: RULE_INK,
            borderBottom: RULE_INK,
          }}
        >
          <thead>
            <tr>
              {FUNNEL.map((f) => (
                <th
                  key={f.label}
                  scope="col"
                  style={{
                    padding: "12px 16px 10px 0",
                    fontSize: "var(--text-note)",
                    fontWeight: 550,
                    color: "var(--color-graphite)",
                    borderBottom: HAIRLINE,
                  }}
                >
                  {f.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              {FUNNEL.map((f, i) => (
                <td key={f.label} style={{ padding: "18px 16px 4px 0", borderBottom: "none" }}>
                  <span
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 8,
                      fontFamily: "var(--font-serif)",
                      fontSize: "clamp(28px, 2.7vw, 40px)",
                      fontWeight: 480,
                      lineHeight: 1.05,
                      letterSpacing: "-0.02em",
                      color: "var(--color-text)",
                      ...TABULAR,
                    }}
                  >
                    {f.value}
                    {f.confirmed ? (
                      <Tick size={20} kind="ink" delay={i === FUNNEL.length - 1 ? 420 : 180} label="Confirmed outcome" />
                    ) : null}
                  </span>
                </td>
              ))}
            </tr>
            <tr>
              {FUNNEL.map((f) => (
                <td
                  key={f.label}
                  style={{ ...NOTE, padding: "4px 16px 10px 0", borderBottom: "none", ...TABULAR }}
                >
                  {f.sub}
                </td>
              ))}
            </tr>
            <tr aria-hidden="true">
              {FUNNEL.map((f, i) => {
                // The bar is the stage's share of the one before it; the first stage is the whole.
                const share = /(\d+)%/.exec(f.sub);
                return (
                  <td key={f.label} style={{ padding: "0 16px 18px 0", borderBottom: "none" }}>
                    <span
                      className="flow-bar"
                      style={
                        {
                          ["--w" as string]: `${share ? Number(share[1]) : 100}%`,
                          ["--mk-delay" as string]: `${i * 140}ms`,
                        } as CSSProperties
                      }
                    />
                  </td>
                );
              })}
            </tr>
          </tbody>
        </table>
      </div>
    </figure>
  );
}

const yPct = (v: number) => `${(1 - v / Y_MAX) * 100}%`;
const polyline = (vs: number[]) => vs.map((v, i) => `${i},${Y_MAX - v}`).join(" ");

/** Replies and meetings per week. The lines are SVG stretched to the plot; the
 *  labels are HTML, so they stay legible at every width instead of scaling
 *  with a viewBox. Ink is the measured series, graphite the comparison. */
function TrendChart() {
  const label = (text: string, v: number, strong: boolean) => (
    <>
      <span
        style={{
          position: "absolute",
          left: "100%",
          top: yPct(v),
          width: 7,
          height: 7,
          borderRadius: "50%",
          background: strong ? INK : "var(--color-graphite)",
          boxShadow: strong ? `0 0 0 2px var(--color-bg), 0 0 8px ${ink(0.3)}` : "0 0 0 2px var(--color-bg)",
          transform: "translate(-50%, -50%)",
        }}
      />
      <span
        style={{
          position: "absolute",
          left: "calc(100% + 12px)",
          top: yPct(v),
          transform: "translateY(-50%)",
          fontSize: "var(--text-note)",
          fontWeight: strong ? 650 : 550,
          lineHeight: 1,
          color: strong ? "var(--color-text)" : "var(--color-graphite)",
          whiteSpace: "nowrap",
        }}
      >
        {text}
      </span>
    </>
  );

  return (
    <div
      role="img"
      aria-label="Illustrative data. Over twelve weeks, replies rise from 2 to 11 a week and meetings booked from 1 to 8 a week."
      style={{
        position: "relative",
        height: "clamp(172px, 17vw, 224px)",
        margin: "10px 84px 34px 28px",
        fontFamily: "var(--font-sans)",
        ...TABULAR,
      }}
    >
      <svg
        viewBox={`0 0 ${LAST} ${Y_MAX}`}
        preserveAspectRatio="none"
        width="100%"
        height="100%"
        aria-hidden="true"
        style={{ position: "absolute", inset: 0, overflow: "visible" }}
      >
        {Y_TICKS.map((t) => (
          <line
            key={t}
            x1={0}
            x2={LAST}
            y1={Y_MAX - t}
            y2={Y_MAX - t}
            stroke={t === 0 ? ink(0.28) : ink(0.12)}
            strokeWidth={1}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        <polyline
          points={polyline(REPLIES)}
          fill="none"
          stroke={GRAPHITE}
          strokeWidth={1.5}
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
        <polyline
          points={polyline(MEETINGS)}
          fill="none"
          stroke={INK}
          strokeWidth={2.4}
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>

      {Y_TICKS.map((t) => (
        <span
          key={t}
          style={{
            position: "absolute",
            right: "calc(100% + 10px)",
            top: yPct(t),
            transform: "translateY(-50%)",
            fontSize: 12,
            lineHeight: 1,
            color: "var(--color-graphite)",
          }}
        >
          {t}
        </span>
      ))}

      {label("Replies", REPLIES[LAST], false)}
      {label("Meetings", MEETINGS[LAST], true)}

      {(["Week 1", "Week 12"] as const).map((w, i) => (
        <span
          key={w}
          style={{
            position: "absolute",
            top: "calc(100% + 12px)",
            ...(i === 0 ? { left: 0 } : { right: 0 }),
            fontSize: 12,
            lineHeight: 1,
            color: "var(--color-graphite)",
          }}
        >
          {w}
        </span>
      ))}
    </div>
  );
}

/** Cost per lead, run by run. The latest run is the measured bar; the earlier
 *  runs are the comparison, in graphite. */
function CostRuns() {
  return (
    <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {COST_RUNS.map((c) => (
        <li
          key={c.run}
          style={{
            display: "grid",
            gridTemplateColumns: "3.6em minmax(0, 1fr) 4.2em",
            gap: 14,
            alignItems: "center",
            padding: "11px 0",
          }}
        >
          <span style={{ ...NOTE, ...TABULAR, color: c.latest ? "var(--color-text)" : "var(--color-graphite)" }}>
            {c.run}
          </span>
          <span aria-hidden="true" style={{ position: "relative", height: 7 }}>
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 3,
                width: "100%",
                height: 1,
                background: "var(--color-hairline)",
              }}
            />
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                bottom: 0,
                width: c.width,
                background: c.latest ? "var(--color-text)" : "var(--color-graphite)",
              }}
            />
          </span>
          <span
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: 18,
              fontWeight: c.latest ? 560 : 440,
              textAlign: "right",
              color: "var(--color-text)",
              ...TABULAR,
            }}
          >
            {c.value}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The analytics as one ruled sheet: two figures, one rule between them that
 *  stands vertical side by side and lies flat when they stack. */
function Analytics() {
  return (
    <div style={{ margin: "0 0 clamp(80px, 9vw, 128px)" }}>
      <h3 style={{ ...H3, margin: "0 0 18px" }}>Planned: analytics built on your outcomes, not a benchmark</h3>
      <p style={{ margin: "0 0 14px", fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", color: "var(--color-graphite)" }}>Illustrative demo data — not a Phiuto performance claim.</p>
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 7fr) 1px minmax(0, 5fr)",
          columnGap: "clamp(28px, 3.4vw, 56px)",
          borderTop: RULE_INK,
          borderBottom: HAIRLINE,
          padding: "22px 0 26px",
        }}
      >
        <figure style={{ margin: 0, minWidth: 0 }}>
          <FigureHead title="Conversations and meetings per week" />
          <TrendChart />
          <p
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "6px 28px",
              margin: 0,
              paddingTop: 14,
              borderTop: HAIRLINE,
              fontFamily: "var(--font-sans)",
              fontSize: 14.5,
              lineHeight: 1.5,
              color: "var(--color-ink-2)",
            }}
          >
            <span>
              <b style={{ fontWeight: 650 }}>Illustrative.</b> Meetings{" "}
              <b style={{ fontWeight: 650, color: "var(--color-text)", ...TABULAR }}>8× in 12 weeks</b>
            </span>
            <span>
              Research time <b style={{ fontWeight: 650, color: "var(--color-text)", ...TABULAR }}>−11 h/week</b>{" "}
              vs. your own baseline
            </span>
          </p>
        </figure>

        <div aria-hidden="true" style={{ minHeight: 1, background: "var(--color-hairline)" }} />

        <figure style={{ margin: 0, minWidth: 0, display: "flex", flexDirection: "column" }}>
          <FigureHead
            title="Cost per qualified lead"
            sub="The number that decides whether this is software or services."
          />
          <CostRuns />
          <p
            style={{
              fontFamily: "var(--font-sans)",
              fontSize: 14.5,
              lineHeight: 1.5,
              color: "var(--color-ink-2)",
              margin: "auto 0 0",
              paddingTop: 14,
              borderTop: HAIRLINE,
            }}
          >
            Falls because the companies are already resolved, the sources are already understood,
            and your model already knows what a good lead looks like.
          </p>
        </figure>
      </div>
    </div>
  );
}

/** A block heading with the illustrative label beside it. */
function BlockHead({ children }: { children: ReactNode }) {
  return (
    <div
      style={{
        display: "flex",
        alignItems: "baseline",
        justifyContent: "space-between",
        gap: "10px 20px",
        flexWrap: "wrap",
        margin: "0 0 18px",
      }}
    >
      <h3 style={H3}>{children}</h3>
      <Illustrative />
    </div>
  );
}

/** What's working: a proof table of patterns, each with its sample size. */
function Working() {
  return (
    <div style={{ minWidth: 0 }}>
      <BlockHead>What&#39;s working for you, with sample sizes</BlockHead>
      <ul
        style={{
          listStyle: "none",
          margin: 0,
          padding: 0,
          borderTop: RULE_INK,
          borderBottom: HAIRLINE,
        }}
      >
        {WORKING.map((w, i) => (
          <li
            key={w.label}
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(0, 1fr) clamp(56px, 26%, 140px) 2.6em",
              gap: "0 16px",
              alignItems: "center",
              padding: "13px 0",
              ...(i > 0 ? { borderTop: HAIRLINE } : null),
            }}
          >
            <span style={{ minWidth: 0 }}>
              <span
                style={{
                  display: "block",
                  fontFamily: "var(--font-sans)",
                  fontSize: "var(--text-ui)",
                  lineHeight: 1.35,
                  color: "var(--color-text)",
                }}
              >
                {w.label}
              </span>
              <span style={{ ...NOTE, fontSize: "var(--text-micro)", ...TABULAR }}>
                <i>n</i>&thinsp;=&thinsp;{w.n}
              </span>
            </span>
            <span aria-hidden="true" style={{ position: "relative", height: 3 }}>
              <span
                style={{
                  position: "absolute",
                  left: 0,
                  top: 1,
                  width: "100%",
                  height: 1,
                  background: "var(--color-hairline)",
                }}
              />
              <span
                style={{
                  position: "absolute",
                  left: 0,
                  top: 0,
                  bottom: 0,
                  width: w.width,
                  background: i === 0 ? "var(--color-text)" : "var(--color-graphite)",
                }}
              />
            </span>
            <span
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: 18,
                fontWeight: 500,
                textAlign: "right",
                color: "var(--color-text)",
                ...TABULAR,
              }}
            >
              {w.pct}
            </span>
          </li>
        ))}
      </ul>
      <p style={{ ...BODY, margin: "22px 0 0" }}>
        Planned: when a pattern is strong enough, Phiuto will propose it as a change to your search
        —{" "}
        <i>
          “your won deals skew to companies that hired into the function in the last six months;
          shall I weight that?”
        </i>{" "}
        You will confirm it or dismiss it. Nothing will change behind your back.
      </p>
    </div>
  );
}

/** One lead, day by day, down a single rule. Checks and confirmed outcomes
 *  are ticked in pencil as the timeline scrolls into view. */
function Timeline() {
  /** Centre of an event title's first line, where its marker sits. */
  const MID = 12;
  let ticked = 0;
  return (
    <div style={{ minWidth: 0 }}>
      <BlockHead>One lead, as the planned product would follow it</BlockHead>
      <ol
        data-proof="scroll"
        style={{ listStyle: "none", margin: 0, padding: "22px 0 0", borderTop: RULE_INK }}
      >
        {TIMELINE.map((t, i) => {
          const last = i === TIMELINE.length - 1;
          const delay = t.tick ? 200 + ticked++ * 320 : undefined;
          return (
            <li
              key={t.title}
              style={{
                display: "grid",
                gridTemplateColumns: "3.8em 22px minmax(0, 1fr)",
                columnGap: 14,
                alignItems: "baseline",
              }}
            >
              <span
                style={{
                  fontFamily: "var(--font-sans)",
                  fontSize: "var(--text-note)",
                  fontWeight: 550,
                  color: "var(--color-graphite)",
                  textAlign: "right",
                  whiteSpace: "nowrap",
                  ...TABULAR,
                }}
              >
                {t.day}
              </span>
              <span style={{ position: "relative", alignSelf: "stretch" }}>
                {last ? null : (
                  <span
                    className="flow-vline"
                    style={{
                      ["--mk-delay" as string]: `${i * 260}ms`,
                      position: "absolute",
                      left: "50%",
                      top: MID,
                      bottom: -MID,
                      width: 1,
                      marginLeft: -0.5,
                      background: "var(--color-divider)",
                    }}
                  />
                )}
                {t.tick ? (
                  <span
                    style={{
                      position: "absolute",
                      left: "50%",
                      top: MID,
                      display: "grid",
                      placeItems: "center",
                      width: 24,
                      height: 24,
                      borderRadius: "50%",
                      background: "var(--color-bg)",
                      transform: "translate(-50%, -50%)",
                    }}
                  >
                    <Tick size={18} kind="ink" delay={delay} label={t.tick} />
                  </span>
                ) : (
                  <span
                    style={{
                      position: "absolute",
                      left: "50%",
                      top: MID,
                      width: 9,
                      height: 9,
                      borderRadius: "50%",
                      border: "1.5px solid var(--color-text)",
                      background: "var(--color-bg)",
                      transform: "translate(-50%, -50%)",
                    }}
                  />
                )}
              </span>
              <div style={{ paddingBottom: last ? 0 : 26 }}>
                <span
                  style={{
                    display: "block",
                    fontFamily: "var(--font-serif)",
                    fontSize: 18,
                    fontWeight: 540,
                    lineHeight: `${MID * 2}px`,
                    letterSpacing: "-0.01em",
                    color: "var(--color-text)",
                  }}
                >
                  {t.title}
                </span>
                <span
                  style={{
                    display: "block",
                    fontFamily: "var(--font-serif)",
                    fontSize: 15.5,
                    lineHeight: 1.5,
                    color: "var(--color-ink-2)",
                    marginTop: 2,
                  }}
                >
                  {t.body}
                </span>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** A product figure laid on the paste-up board. */
function Board({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div
      className="board"
      style={{
        padding: "clamp(14px, 3.4vw, 48px) clamp(10px, 3vw, 48px)",
        ...style,
      }}
    >
      {children}
    </div>
  );
}

export default function ProductPage() {
  return (
    <>
      {/* ── Intro: the title, the lede, and the page's contents in the margin ── */}
      <Section
        label="Product intro"
        rule={false}
        padding="clamp(56px, 8vw, 128px) var(--page-pad) clamp(72px, 9vw, 136px)"
      >
        <h1
          style={{
            fontSize: "var(--text-h1)",
            fontWeight: 540,
            lineHeight: 1.02,
            letterSpacing: "-0.028em",
            maxWidth: "20ch",
            margin: "0 0 clamp(28px, 3vw, 44px)",
          }}
        >
          <RiseText>A pipeline that builds itself around your sales goal.</RiseText>
        </h1>
        <Galley>
          <nav aria-label="On this page" className="sidenote sidenote--plain" style={{ paddingLeft: 0, marginTop: 4 }}>
            <span style={{ ...NOTE, display: "block", fontWeight: 650, fontSize: "var(--text-micro)", marginBottom: 8 }}>
              On this page
            </span>
            <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {CONTENTS.map((c, i) => (
                <li key={c.href}>
                  <a
                    href={c.href}
                    className="link-accent-hover"
                    style={{
                      display: "grid",
                      gridTemplateColumns: "1.7em minmax(0, 1fr)",
                      padding: "5px 0",
                      fontFamily: "var(--font-sans)",
                      fontSize: "var(--text-ui)",
                      fontWeight: 550,
                    }}
                  >
                    <span style={{ fontWeight: 650, color: "var(--color-graphite)", ...TABULAR }}>{i + 1}</span>
                    <span>{c.label}</span>
                  </a>
                </li>
              ))}
            </ol>
          </nav>
          <p style={{ ...LEDE, maxWidth: "60ch" }}>
            Five things: the pipeline a search hands back, the system that produces it, the source
            territory it navigates, the scout itself, and the workspace around it. Every material claim carries the evidence behind
            it.
          </p>
        </Galley>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px 20px", marginTop: "clamp(28px, 3vw, 40px)" }}>
          <Link href={routes.scout} className="btn btn-ink">
            {scoutActionLabel(SCOUT_OPEN)}
          </Link>
          <Link href={routes.demoScout} className="btn btn-quiet">
            See a sample run
          </Link>
        </div>
      </Section>

      {/* ── The pipeline ───────────────────────────────────────────────── */}
      <Section id="pipeline" label="The pipeline">
        <SectionHead title="From brief to checked pipeline — in one place.">
          The search hands over a pipeline, not a spreadsheet. Every lead arrives with the evidence
          behind it, the signal that makes now the moment, and a confidence number you can argue
          with. Learning from the outcomes you mark is planned, not built: the figures below show
          what it is for.
        </SectionHead>

        <PipelineTally />

        <Board style={{ margin: "0 0 clamp(80px, 9vw, 128px)" }}>
          <LeadInspector />
        </Board>

        <Analytics />

        <div
          data-cols
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
            gap: "clamp(48px, 6vw, 96px)",
            alignItems: "start",
          }}
        >
          <Working />
          <Timeline />
        </div>

        <p style={CODA}>
          The figures here are illustrative. Measuring them on your own leads, outcomes and market
          is planned, not built. A run that produces no reusable knowledge is a run we ran badly.
        </p>
      </Section>

      {/* ── The system ─────────────────────────────────────────────────── */}
      <Section id="system" label="The system">
        <SectionHead title="A qualified lead is not one API call.">
          Between “this is what I sell” and a company worth calling sits a coordinated system of
          specialised components — each one a real engineering problem. The agents are not the
          product; the system that drives them toward a sales goal, learns your business along
          the way, and can prove how it got there, is.
        </SectionHead>

        <SystemArchitecture />

        <div style={{ margin: "clamp(80px, 9vw, 128px) 0 0" }}>
          <h3 style={{ ...H3, margin: "0 0 18px" }}>Non-negotiables, enforced in code</h3>
          <ul
            data-proof="scroll"
            style={{
              listStyle: "none",
              margin: 0,
              padding: 0,
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(360px, 100%), 1fr))",
              columnGap: "clamp(32px, 5vw, 72px)",
              maxWidth: 1080,
              borderTop: RULE_INK,
            }}
          >
            {NON_NEGOTIABLES.map((n, i) => (
              <li
                key={n}
                style={{
                  display: "grid",
                  gridTemplateColumns: "22px minmax(0, 1fr)",
                  gap: 14,
                  alignItems: "start",
                  padding: "18px 0 19px",
                  borderBottom: HAIRLINE,
                }}
              >
                <span style={{ paddingTop: 4 }}>
                  <Tick size={18} kind="ink" delay={120 + i * 140} />
                </span>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "var(--text-body)",
                    lineHeight: 1.5,
                    color: "var(--color-text)",
                  }}
                >
                  {n}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <p style={CODA}>
          The models are rented. The seller models, the source intelligence and the company graph
          are the part we are building to keep. Reusing them from one run to the next is planned,
          not built.
        </p>
      </Section>

      {/* ── The source graph ───────────────────────────────────────────── */}
      <Section id="graph" label="The source graph">
        <SectionHead title="Where the companies are, as a territory our agents navigate.">
          Every source we&#39;ve ever touched — registers, company websites, press, filings, job boards —
          is a node in a graph, connected by what links to what. Agents traverse it in parallel:
          reaching a node probes it, a page that names the right role marks it a hit and opens its
          neighbours, a dead end is recorded so no agent wastes time there again. A simulated
          traversal is below.
        </SectionHead>

        <figure style={{ margin: 0 }}>
          <Board>
            <ProductSourceGraph />
          </Board>
          <figcaption
            style={{
              fontFamily: "var(--font-sans)",
              fontSize: 14.5,
              lineHeight: 1.55,
              color: "var(--color-ink-2)",
              maxWidth: "72ch",
              margin: "20px 0 0",
            }}
          >
            The graph is meant to record which sources carry the evidence for which kind of company,
            what they cost, where they fail. It holds companies and sources, never people: that is the
            part built to last. Carrying it from one run to the next is planned, not built.
          </figcaption>
        </figure>
      </Section>

      {/* ── The scout (was /product/scout) ─────────────────────────────── */}
      <Section id="scout" label="The scout">
        <SectionHead title="A scout that shows its work.">
          The scout turns a seller&#39;s brief into a checked shortlist: discovery, verification,
          the evidence behind each lead, and the reason to reach out. Below is the shape of one
          result. {SCOUT_OPEN ? "The live scout produces it" : "Once the scout opens, it produces this"} from your own website.
        </SectionHead>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, margin: "0 0 clamp(32px, 4vw, 52px)" }}>
          <Link href={routes.scout} className="btn btn-ink">
            {scoutActionLabel(SCOUT_OPEN)}
          </Link>
          <Link href={routes.demoScout} className="btn btn-quiet">
            See a sample run
          </Link>
        </div>
        <ScoutExample />
      </Section>

      {/* ── The workspace (was /product/lead-engine) ───────────────────── */}
      <Section id="workspace" label="The workspace">
        <SectionHead title="The workspace around the scout.">
          Lead Engine is where the scout is heading: account intelligence, buying committees,
          territory whitespace, sequences, pipeline and exports prepared around evidence. Today it
          is a preview on fictional data, not a live feature.
        </SectionHead>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          <Link href={routes.leadEngineDemo} className="btn btn-quiet">
            Open the workspace preview
          </Link>
          <Link href={routes.demos} className="btn btn-quiet">
            All examples
          </Link>
        </div>
      </Section>

      <BetaBand />

      <ContactBand />
    </>
  );
}
