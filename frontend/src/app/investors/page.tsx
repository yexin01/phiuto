import type { Metadata } from "next";
import type { CSSProperties, ReactNode } from "react";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { routes, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";
const DIVIDER = "2px solid rgba(32,30,29,0.4)";
const HAIRLINE = "1px solid rgba(32,30,29,0.25)";

export const metadata: Metadata = pageMetadata({
  title: "Investors",
  description:
    "Market and competitive analysis behind Phiuto, summarised from our research base. Every figure names its source; ranges are shown where sources disagree.",
  path: "/investors",
});

/** The section heading; only its measure changes from section to section. */
const H2: CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
  margin: "0 0 20px",
};

const LEDE: CSSProperties = {
  fontSize: 18,
  lineHeight: 1.55,
  margin: "0 0 48px",
  color: "rgba(32,30,29,0.75)",
};

const COL_HEAD: CSSProperties = {
  fontSize: 13,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
};

/** The prototype's inline <b> — always 800, sometimes re-asserting full ink. */
function Strong({ children, color }: { children: ReactNode; color?: string }) {
  return <b style={{ fontWeight: 800, ...(color ? { color } : null) }}>{children}</b>;
}

const STAKES: {
  value: string;
  suffix?: string;
  body: string;
  source: string;
  accent?: boolean;
}[] = [
  {
    value: "€2T",
    suffix: " / yr",
    body: "EU public procurement — ~14% of EU GDP, across 250,000+ public authorities",
    source: "European Commission · verified at source",
    accent: true,
  },
  {
    value: "SEK 800B+",
    suffix: " / yr",
    body: "Swedish public procurement — roughly one fifth of GDP; ~4,000 procuring organisations",
    source: "Upphandlingsmyndigheten · Konkurrensverket",
  },
  {
    value: "$49.2B",
    suffix: " 2025",
    body: "Global financial market data spend, +6.5% YoY — a record every year for a decade",
    source: "Burton-Taylor · verified at source",
  },
  {
    value: "Weeks",
    body: "of analyst work per sourcing decision today — ~18,500 procurements advertised per year in Sweden alone",
    source: "The wedge problem",
  },
];

/** Market table, rows 1–4. The SOM row spans both cases and is written out. */
const MARKET_ROWS: { label: string; case1: ReactNode; case2: ReactNode }[] = [
  {
    label: "TAM today (2025)",
    case1: (
      <>
        <Strong color={INK}>~$11B</Strong> — procurement software + analytics slice,
        de-duplicated
      </>
    ),
    case2: (
      <>
        <Strong color={INK}>~$30–35B</Strong> — adds company-data intelligence and the
        external-data slice of integration
      </>
    ),
  },
  {
    label: "TAM 2030–31",
    case1: (
      <>
        <Strong color={INK}>~$23–30B</Strong> at ~9.5–11% category CAGR
      </>
    ),
    case2: (
      <>
        <Strong color={INK}>~$60–80B</Strong>; the agentic-AI layer alone forecast at 40–46% CAGR
      </>
    ),
  },
  {
    label: "SAM — Europe (2025)",
    case1: (
      <>
        <Strong color={INK}>€2–4B</Strong> — supplier discovery, qualification and company data
      </>
    ),
    case2: (
      <>
        <Strong color={INK}>€7–9B</Strong> core categories, → €16–20B by 2031
      </>
    ),
  },
  {
    label: "Vision arena",
    case1: <>€2T/yr EU public procurement — the spend our answers decide</>,
    case2: (
      <>
        <Strong color={INK}>$350–400B/yr</Strong> external-data economy → $550–750B early 2030s.{" "}
        <Strong color={DEEP}>The arena, not addressable revenue</Strong> — most of it is consumer
        data today
      </>
    ),
  },
];

const MARKET_SUMMARY: { label: string; value: string }[] = [
  { label: "TAM", value: "~$30B → $60–80B by 2030" },
  { label: "SAM", value: "€7–9B Europe · wedge €2–3B" },
  { label: "SOM", value: "~€2.5M ARR · Nordics · 36 mo" },
];

const AGENT_SIGNALS: { value: string; body: ReactNode; source: string }[] = [
  {
    value: "15×",
    body: (
      <>
        growth in AI &quot;user action&quot; crawling in 2025 — agents fetching pages to complete a user&#39;s
        task.{" "}
      </>
    ),
    source: "Cloudflare Radar, measured",
  },
  {
    value: "$37B · 3×",
    body: (
      <>
        enterprise generative-AI spend in 2025, tripled YoY — and the layer connecting models to
        external systems and data is the least-built part: $1.5B of $18B infrastructure spend.
        Small today means early, not absent.{" "}
      </>
    ),
    source: "Menlo Ventures",
  },
  {
    value: "40% by 2026",
    body: (
      <>
        of enterprise applications will embed task-specific AI agents, up from under 5% in 2025; a
        third of enterprise software agentic by 2028.{" "}
      </>
    ),
    source: "Gartner",
  },
  {
    value: "HTTP 402",
    body: (
      <>
        the web is starting to meter and charge agents for access (pay-per-crawl). Free browsing is
        ending — which converts scraping into exactly our problem: strategy across licensed,
        priced, heterogeneous sources with cost accounting and provenance.{" "}
      </>
    ),
    source: "Cloudflare, secondary",
  },
];

const COMPETITORS: { category: string; names: ReactNode; sell: ReactNode; gap: ReactNode }[] = [
  {
    category: "Supplier discovery & data",
    names: "Scoutbee→Coupa · Tealbook+Supplier.io · Veridion",
    sell: "A pre-built supplier database with a search box",
    gap: "Construct an acquisition strategy per objective; measure completion; report gaps",
  },
  {
    category: "Nordic procurement tech",
    names: "Sievo · Ignite · Kodiak Hub · Tendium",
    sell: "Analytics on your own spend; SRM on existing suppliers; tender workflows",
    gap: (
      <>
        Outside-in discovery and qualification of <i>new</i> suppliers, with evidence
      </>
    ),
  },
  {
    category: "Nordic company data",
    names: "Vainu · Roaring · D&B/Bisnode",
    sell: "Registry-sourced firmographics for sales and CRM",
    gap: "Qualification against technical and certification criteria; verification; per-field provenance",
  },
  {
    category: "Agent-native web data",
    names: "Parallel · Exa · Bright Data · Apify",
    sell: (
      <>
        Search, extraction and proxy APIs — the <i>means</i> of acquisition
      </>
    ),
    gap: "Own the objective: completion criteria, source strategy, cross-source verification, licensing per source",
  },
  {
    category: "Incumbent suites",
    names: "Coupa · SAP Ariba · JAGGAER · Ivalua",
    sell: "End-to-end spend management for global enterprises",
    gap: "Serve the mid-market; work outside their own network's transaction data",
  },
];

const LANDSCAPE_NOTES: { value: string; body: string; accent?: boolean }[] = [
  {
    value: "$150M+",
    body: "of VC validated buyer-side supplier discovery — then both leaders were absorbed within ~8 months (Coupa/Scoutbee, Tealbook/Supplier.io). The category earns exits; the independent field is momentarily empty.",
  },
  {
    value: "$340M+ · $2B",
    body: "raised in ~a year for agent-native web data (Parallel, Exa), at valuations to $2B. \"AI agents need a data layer\" is Sequoia's and Benchmark's priced position, not our speculation.",
  },
  {
    value: "Unfunded",
    body: "the middle of the stack: between the database companies and the retrieval APIs, nobody owns completion criteria, verification, provenance — and the honesty to deliver 43-of-50 with a gap report.",
    accent: true,
  },
];

/** Read down the columns: demo metrics left, business metrics right. */
const METRICS: { kind: "demo" | "business"; term: string; gloss: string }[] = [
  { kind: "demo", term: "Goal completion rate", gloss: " — finished without human rescue" },
  { kind: "business", term: "Cost per completed goal", gloss: " — must trend down" },
  { kind: "demo", term: "Accuracy", gloss: " — % of material fields correct on human audit" },
  { kind: "business", term: "Human intervention rate", gloss: " — must trend down" },
  { kind: "demo", term: "Coverage", gloss: " — % of the requested universe found" },
  {
    kind: "business",
    term: "Source reuse rate",
    gloss: " — must trend up: the flywheel, measured",
  },
];

export default function InvestorsPage() {
  return (
    <>
      {/* ── Investors intro ────────────────────────────────────────────── */}
      <Section
        label="Investors intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Investors</Kicker>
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
          The case, with its sources.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 28px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Market and competitive analysis behind Phiuto, summarised from our research base. Every
          figure below names its source; ranges are shown where sources disagree; our own
          constructions are labelled as such. The full memoranda — with links, verification tiers
          and disclosed conflicts — are available on request.
        </p>
        <div data-reveal="3" style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          {[
            "Early stage · in active development",
            "Wedge locked: procurement · Sweden first",
            "No paying customers yet — claims are hypotheses unless sourced",
          ].map((tag) => (
            <span
              key={tag}
              style={{
                border: "1px solid rgba(32,30,29,0.4)",
                padding: "8px 16px",
                fontSize: 14,
                fontWeight: 600,
              }}
            >
              {tag}
            </span>
          ))}
        </div>
      </Section>

      {/* ── 01 The stakes ──────────────────────────────────────────────── */}
      <Section label="01 The stakes">
        <Kicker>01 — The stakes</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 860 }}>
          The spend is already budgeted.
        </h2>
        <p data-reveal="2" style={{ ...LEDE, maxWidth: 760 }}>
          These are the stakes our answers decide — actual spend flowing through procurement and
          external data. They are not our revenue.
        </p>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(250px,100%),1fr))",
            gap: 8,
          }}
        >
          {STAKES.map((s) => (
            <div
              key={s.value}
              data-reveal="auto"
              style={{
                border: s.accent ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.4)",
                padding: "28px 26px",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <span
                style={{
                  fontSize: "clamp(36px,4vw,52px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1,
                }}
              >
                {s.value}
                {s.suffix ? (
                  <span
                    style={{ fontSize: "0.5em", fontWeight: 800, color: "rgba(32,30,29,0.55)" }}
                  >
                    {s.suffix}
                  </span>
                ) : null}
              </span>
              <span style={{ fontSize: 15.5, lineHeight: 1.45, color: "rgba(32,30,29,0.8)" }}>
                {s.body}
              </span>
              <span
                style={{
                  fontSize: 12.5,
                  fontWeight: 700,
                  letterSpacing: "0.06em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                  marginTop: "auto",
                }}
              >
                {s.source}
              </span>
            </div>
          ))}
        </div>
      </Section>

      {/* ── 02 Market ──────────────────────────────────────────────────── */}
      <Section label="02 Market">
        <Kicker>02 — Market</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 900 }}>
          Two cases. Defended in that order.
        </h2>
        <p data-reveal="2" style={{ ...LEDE, maxWidth: 820 }}>
          <Strong color={INK}>Case 1</Strong> — the core engine and the procurement wedge — is what
          we defend in diligence. <Strong color={INK}>Case 2</Strong> — the full platform across
          five applications — is why it&#39;s venture-scale. The beachhead is identical in both.
        </p>

        <div data-reveal="3" style={{ overflowX: "auto", margin: "0 0 40px" }}>
          <div style={{ minWidth: 820, maxWidth: 1120 }}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "190px 1fr 1fr",
                gap: 24,
                padding: "0 0 12px",
                borderBottom: DIVIDER,
              }}
            >
              <span style={{ ...COL_HEAD, color: "rgba(32,30,29,0.55)" }}>{" "}</span>
              <span style={COL_HEAD}>Case 1 — engine + wedge</span>
              <span style={{ ...COL_HEAD, color: ACCENT }}>Case 2 — full platform</span>
            </div>
            {MARKET_ROWS.map((r) => (
              <div
                key={r.label}
                style={{
                  display: "grid",
                  gridTemplateColumns: "190px 1fr 1fr",
                  gap: 24,
                  padding: "18px 0",
                  borderBottom: HAIRLINE,
                }}
              >
                <span style={{ fontSize: 15, fontWeight: 800 }}>{r.label}</span>
                <span style={{ fontSize: 16, lineHeight: 1.45, color: "rgba(32,30,29,0.8)" }}>
                  {r.case1}
                </span>
                <span style={{ fontSize: 16, lineHeight: 1.45, color: "rgba(32,30,29,0.8)" }}>
                  {r.case2}
                </span>
              </div>
            ))}
            {/* The SOM row is the point of the table: one number, both cases. */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "190px 1fr 1fr",
                gap: 24,
                padding: "18px 0",
                borderBottom: DIVIDER,
              }}
            >
              <span style={{ fontSize: 15, fontWeight: 800, color: ACCENT }}>
                SOM — Nordics, 36 mo
              </span>
              <span
                style={{
                  fontSize: 16,
                  lineHeight: 1.45,
                  color: "rgba(32,30,29,0.8)",
                  gridColumn: "2/4",
                }}
              >
                <Strong color={INK}>Identical in both cases: ~€2.5M ARR base case</Strong> — ~100
                organisations from a ~10,000-organisation Nordic universe at ~1% penetration, €25k
                ACV. Bottom-up, every assumption labelled; range €0.8–6M. The wedge is the entry
                either way — Case 2 raises the ceiling, not the beachhead.
              </span>
            </div>
          </div>
        </div>

        <div
          data-reveal="0"
          style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "stretch" }}
        >
          {MARKET_SUMMARY.map((m) => (
            <div
              key={m.label}
              style={{ flex: 1, minWidth: "min(220px,100%)", background: "#eae9e9", padding: "20px 24px" }}
            >
              <div
                style={{
                  fontSize: 12,
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                  margin: "0 0 6px",
                }}
              >
                {m.label}
              </div>
              <div style={{ fontSize: 19, fontWeight: 800 }}>{m.value}</div>
            </div>
          ))}
        </div>
        <p data-reveal="0" style={{ fontSize: 13.5, color: "rgba(32,30,29,0.5)", margin: "16px 0 0" }}>
          Sources: Apps Run The World, Mordor, Fortune BI, Grand View, MarketsandMarkets,
          Burton-Taylor, Market Data Forecast. Research-firm sizings disagree — we present ranges
          and name the spread; sums and de-duplications are our own construction, labelled in the
          memorandum.
        </p>
      </Section>

      {/* ── 03 Agent demand ────────────────────────────────────────────── */}
      <Section label="03 Agent demand">
        <Kicker>03 — The long-term customer</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 900 }}>
          Agent demand is measured, not forecast.
        </h2>
        <p data-reveal="2" style={{ ...LEDE, maxWidth: 800 }}>
          The eventual customer is the AI agent — and its consumption of external data is already
          visible in infrastructure traffic and enterprise spend.
        </p>
        <div style={{ display: "flex", flexDirection: "column", maxWidth: 1080 }}>
          {AGENT_SIGNALS.map((s, i) => (
            <div
              key={s.value}
              data-reveal="auto"
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "200px 1fr",
                gap: 20,
                alignItems: "baseline",
                padding: "18px 0",
                borderTop: i === 0 ? DIVIDER : HAIRLINE,
                ...(i === AGENT_SIGNALS.length - 1 ? { borderBottom: DIVIDER } : null),
              }}
            >
              <span style={{ fontSize: 30, fontWeight: 800, letterSpacing: "-0.01em" }}>
                {s.value}
              </span>
              <span style={{ fontSize: 16.5, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>
                {s.body}
                <span
                  style={{
                    fontSize: 13,
                    fontWeight: 700,
                    letterSpacing: "0.06em",
                    textTransform: "uppercase",
                    color: "rgba(32,30,29,0.5)",
                  }}
                >
                  {s.source}
                </span>
              </span>
            </div>
          ))}
        </div>
        <div
          data-reveal="0"
          style={{
            border: `2px solid ${INK}`,
            background: "#eae9e9",
            padding: "26px 30px",
            margin: "40px 0 0",
            maxWidth: 1080,
          }}
        >
          <div
            style={{
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: DEEP,
              margin: "0 0 8px",
            }}
          >
            The counterweight, said before you ask
          </div>
          <p style={{ fontSize: 16.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.85)" }}>
            Gartner also predicts over 40% of agentic-AI projects will be cancelled by end-2027.
            Read correctly, that supports the thesis: agent <i>applications</i> will churn; the
            layer they all depend on — reliable, verified external data — is where durable value
            sits. Our plan is funded by the procurement wedge; the agent layer is upside timing,
            not plan-critical revenue.
          </p>
        </div>
      </Section>

      {/* ── 04 Competition ─────────────────────────────────────────────── */}
      <Section label="04 Competition">
        <Kicker>04 — Competitive landscape</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 920 }}>
          Heavy capital at both ends. Nobody owns the objective.
        </h2>
        <p data-reveal="2" style={{ ...LEDE, maxWidth: 840 }}>
          Procurement suites are buying supplier-discovery capabilities at the top; web-data APIs
          for AI agents are raising at unicorn valuations at the bottom. In between, no company&#39;s
          unit of execution is the completed, verified goal.
        </p>

        <div data-reveal="3" style={{ overflowX: "auto", margin: "0 0 40px" }}>
          <div style={{ minWidth: 860, maxWidth: 1120 }}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "230px 1fr 1.2fr",
                gap: 24,
                padding: "0 0 12px",
                borderBottom: DIVIDER,
              }}
            >
              <span style={{ ...COL_HEAD, color: "rgba(32,30,29,0.55)" }}>Category</span>
              <span style={{ ...COL_HEAD, color: "rgba(32,30,29,0.55)" }}>What they sell</span>
              <span style={{ ...COL_HEAD, color: ACCENT }}>What none of them do</span>
            </div>
            {COMPETITORS.map((c, i) => (
              <div
                key={c.category}
                style={{
                  display: "grid",
                  gridTemplateColumns: "230px 1fr 1.2fr",
                  gap: 24,
                  padding: "16px 0",
                  borderBottom: i === COMPETITORS.length - 1 ? DIVIDER : HAIRLINE,
                }}
              >
                <span style={{ fontSize: 15, fontWeight: 800 }}>
                  {c.category}
                  <span
                    style={{
                      display: "block",
                      fontSize: 13,
                      fontWeight: 400,
                      color: "rgba(32,30,29,0.55)",
                      marginTop: 3,
                    }}
                  >
                    {c.names}
                  </span>
                </span>
                <span style={{ fontSize: 15.5, lineHeight: 1.45, color: "rgba(32,30,29,0.75)" }}>
                  {c.sell}
                </span>
                <span style={{ fontSize: 15.5, lineHeight: 1.45 }}>{c.gap}</span>
              </div>
            ))}
          </div>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(250px,100%),1fr))",
            gap: 8,
            margin: "0 0 40px",
          }}
        >
          {LANDSCAPE_NOTES.map((n) => (
            <div
              key={n.value}
              data-reveal="auto"
              style={{
                border: n.accent ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.4)",
                padding: "24px 26px",
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <span
                style={{
                  fontSize: "clamp(30px,3.2vw,40px)",
                  fontWeight: 800,
                  letterSpacing: "-0.015em",
                  lineHeight: 1,
                  ...(n.accent ? { color: ACCENT } : null),
                }}
              >
                {n.value}
              </span>
              <span style={{ fontSize: 15, lineHeight: 1.45, color: "rgba(32,30,29,0.75)" }}>
                {n.body}
              </span>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 15,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 860,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          Our capability comparison is design intent versus their shipped traction — we say so.
          Full profiles, funding map with disclosed tracker conflicts, capability gap matrix and
          threat postures are in the Competitive Landscape Memorandum.
        </p>
      </Section>

      {/* ── 05 What we're proving ──────────────────────────────────────── */}
      <Section label="05 What we're proving">
        <Kicker>05 — Where we are</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 860 }}>
          What we&#39;re proving now.
        </h2>
        <p data-reveal="2" style={{ ...LEDE, maxWidth: 800 }}>
          We&#39;re an early-stage startup building Phase 0: one procurement goal type, end to
          end, in Sweden. These are the numbers that decide everything — instrumented in the
          product from run one.
        </p>
        <div
          data-cols
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0 64px",
            maxWidth: 1080,
          }}
        >
          {METRICS.map((m, i) => (
            <div
              key={m.term}
              style={{
                display: "flex",
                gap: 16,
                alignItems: "baseline",
                padding: "15px 0",
                borderTop: HAIRLINE,
                ...(i >= METRICS.length - 2 ? { borderBottom: HAIRLINE } : null),
              }}
            >
              <span
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  color: m.kind === "business" ? ACCENT : "rgba(32,30,29,0.45)",
                }}
              >
                {m.kind}
              </span>
              <span style={{ fontSize: 16.5, lineHeight: 1.5, color: "rgba(32,30,29,0.85)" }}>
                <Strong>{m.term}</Strong>
                {m.gloss}
              </span>
            </div>
          ))}
        </div>
        <p
          data-reveal="0"
          style={{
            fontSize: 17,
            lineHeight: 1.5,
            margin: "28px 0 0",
            maxWidth: 800,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          The demo metrics prove the system works. The business metrics prove it&#39;s a software
          business — if cost per goal doesn&#39;t fall with volume, we&#39;d rather know in month six.
        </p>

        <div
          data-reveal="0"
          style={{
            border: `2px solid ${INK}`,
            padding: "clamp(24px,4vw,36px)",
            margin: "48px 0 0",
            maxWidth: 1080,
            display: "flex",
            flexWrap: "wrap",
            gap: 20,
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ maxWidth: 620 }}>
            <div style={{ fontSize: 20, fontWeight: 800, margin: "0 0 8px" }}>
              The investor pack
            </div>
            <p style={{ fontSize: 15.5, lineHeight: 1.5, margin: 0, color: "rgba(32,30,29,0.72)" }}>
              12-slide deck · Market Opportunity Memorandum · Competitive Landscape Memorandum —
              with sources, verification tiers and disclosed conflicts. We&#39;re not formally raising;
              we talk early to investors who know this space.
            </p>
          </div>
          <Link
            href={routes.waitlist}
            className="btn btn-accent"
            style={{ fontSize: 16, padding: "14px 26px" }}
          >
            Request the pack
          </Link>
        </div>
      </Section>
    </>
  );
}
