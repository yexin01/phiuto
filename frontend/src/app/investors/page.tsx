import type { Metadata } from "next";
import type { ReactNode } from "react";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { MarketModel } from "@/components/MarketModel";
import { PriceAnchors } from "@/components/Numbers";
import { NextPageLink } from "@/components/NextPageLink";
import { CTA_LABEL, routes, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const DEEP = "#ae1800";
const DIVIDER = "2px solid rgba(32,30,29,0.4)";
const HAIRLINE = "1px solid rgba(32,30,29,0.25)";

export const metadata: Metadata = pageMetadata({
  title: "Investors",
  description:
    "The audited numbers in this category say something different from the analyst reports. What the filings show, where the money actually went, and the seam we are building into.",
  path: "/investors",
});

const H2: React.CSSProperties = {
  fontSize: "clamp(32px,4.2vw,50px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
};

/**
 * The leader's own filings. Every figure here is from an SEC-filed 8-K or S-1
 * and was independently re-checked against the filing text, because this is the
 * one page where a wrong number is fatal.
 */
const FILED: { value: string; label: string; note: string; accent?: boolean }[] = [
  {
    value: "$1,249.5M",
    label: "ZoomInfo FY2025 revenue",
    note: "+3% year over year",
  },
  {
    value: "$1.207–1.217B",
    label: "FY2026 revenue guidance",
    note: "a ~3% decline at the midpoint — cut sharply in May, partly restored in August",
    accent: true,
  },
  {
    value: "89%",
    label: "Net revenue retention, Q2 2026",
    note: "90% at Dec 2025 and Mar 2026. Below 100%, the installed base shrinks before a single new logo",
    accent: true,
  },
  {
    value: "$650.5M",
    label: "GAAP goodwill impairment, Q2 2026",
    note: "driving a GAAP operating loss of $622.0M in the quarter",
  },
];

/** The lesson in category TAM claims, told with the leader's own S-1. */
const TAM_ROWS: { label: string; value: ReactNode; note: string }[] = [
  {
    label: "Claimed TAM, 2020 S-1",
    value: <>~$30B</>,
    note: "built by counting companies in three employee-size bands and multiplying by observed contract value — the same method every analyst report in this category uses",
  },
  {
    label: "Actual revenue, FY2025",
    value: <>$1.25B</>,
    note: "five years later, from the company that published the estimate",
  },
  {
    label: "Realised share of its own TAM",
    value: <span style={{ color: ACCENT }}>4.2%</span>,
    note: "and now going backwards",
  },
];

/** Where capital actually went while the incumbent contracted. */
const ROUNDS: { co: string; rounds: string; note: string; accent?: boolean }[] = [
  {
    co: "Clay",
    rounds: "$46M at $500M → $40M at $1.25B → $100M at $3.1B",
    note: "Series B (Jun 2024), expansion at 2.5× seven months later, then a CapitalG-led Series C in Aug 2025 with 10,000+ customers and $204M raised in total. Employee tenders followed at $1.5B and, in Jan 2026, $5B",
    accent: true,
  },
  {
    co: "Unify",
    rounds: "$6.6M → $12M → $40M at $260M",
    note: "seeded by the OpenAI Startup Fund with Thrive and Emergence; Series A co-led by Emergence and Thrive; Series B led by Battery",
  },
  {
    co: "Common Room",
    rounds: "$32.3M at ~$300M",
    note: "Series B led by Greylock, with Index, Madrona, Next Play and 01 Advisors",
  },
  {
    co: "Warmly · Keyplay",
    rounds: "$17M · $3M",
    note: "the smaller signal and account-scoring companies — a Series A stack and a single seed respectively",
  },
  {
    co: "Apollo",
    rounds: "$100M at $1.6B",
    note: "Series D led by Bain Capital Ventures in Aug 2023, ~$250M raised in total. No public valuation reset in the three years since; $150M ARR self-announced in May 2025",
  },
  {
    co: "Dun & Bradstreet",
    rounds: "$1,006.2M",
    note: "FY2024 Sales & Marketing revenue — then taken private by Clearlake and delisted, so the category lost half of its audited visibility",
  },
];

const STANCE = [
  {
    term: "No analyst TAM",
    body: "The eight analyst estimates for this category span $3.65B to $4.85B for the same year, and their CAGRs run from 10% to 17.6% — while the audited leader grew 3% and now guides to a decline. Every one of those reports is sold by a firm that profits from the report. We will not put a number on this page that we would not defend in diligence — so the model in the next section is our own arithmetic, with its inputs and its caveats on the page.",
  },
  {
    term: "What we will say instead",
    body: "The identifiable revenue of the named sourcing and outreach vendors is a few billion dollars, most of it concentrated in two companies, one of which is shrinking. That is a real market. It is not a $60B one, and a company that needs it to be $60B is telling you something about itself.",
  },
  {
    term: "Where the value is moving",
    body: "Selling rows is commoditising — that is what 89% net revenue retention at the leader means. What is not commoditising is knowing when a row stopped being true. That capability is priced at $15,000 to $60,000 a year today and gated behind an installed base most companies do not have.",
  },
];

/**
 * The category's identifiable revenue, kept in two evidentiary tiers and never
 * summed into a headline. Mixing an audited annual figure with a self-reported
 * ARR milestone from a different month produces a number that cannot survive
 * diligence, so we do not produce one.
 */
const REVENUE_TIERS: { tier: string; note: string; rows: { co: string; v: string; when: string }[] }[] = [
  {
    tier: "Audited — filed with the SEC",
    note: "the only two figures in this category an auditor has ever signed",
    rows: [
      { co: "ZoomInfo", v: "$1,249.5M", when: "FY2025 revenue, +3%" },
      { co: "Dun & Bradstreet", v: "$1,006.2M", when: "FY2024 Sales & Marketing — then taken private" },
    ],
  },
  {
    tier: "Company-disclosed — their own announcements",
    note: "self-reported ARR milestones, unaudited, and each stated as of a different month",
    rows: [
      { co: "Gong", v: ">$500M", when: "ARR, May 2026, >55% year on year" },
      { co: "Apollo", v: "$150M", when: "ARR, May 2025" },
      { co: "Clay", v: "$100M", when: "ARR, Dec 2025 — enterprise net retention above 200%" },
    ],
  },
];

/** Dated changes that make this buildable now and not in 2023. */
const WHY_NOW: { when: string; what: string; why: string }[] = [
  {
    when: "Mar 2023 → now",
    what: "GPT-4 launched at $30 and $60 per million input and output tokens. gpt-5-nano is $0.05 and $0.40; Gemini 2.5 Flash-Lite is $0.10 and $0.40.",
    why: "Reading and classifying every company website in a segment went from a budget line to a rounding error. The brief-from-a-URL step is the part that was not affordable before.",
  },
  {
    when: "Still open",
    what: "Greenhouse and Lever publish job postings over unauthenticated public endpoints; SEC EDGAR is free at ten requests a second with a declared user agent.",
    why: "The hiring and filing signals we key on are free, timestamped and legitimately public — no platform relationship to lose.",
  },
  {
    when: "No public API",
    what: "The EU's Business Registers Interconnection System is portal-only.",
    why: "European company data takes real work rather than a subscription, which is exactly why the incumbents' European coverage is weakest where our first users are.",
  },
  {
    when: "1 Feb 2024",
    what: "Google and Yahoo began requiring SPF, DKIM and DMARC and a spam-complaint rate under 0.30% from bulk senders. Google reported a 75% drop in unauthenticated messages.",
    why: "Volume outbound stopped working as a strategy. Small, well-targeted lists went from a preference to the only thing that clears the filters.",
  },
  {
    when: "Nov 2025",
    what: "Gmail escalated enforcement from folder placement to temporary and then permanent rejection.",
    why: "The cost of a bad list moved from a low reply rate to a dead domain — which is what makes a projected bounce figure worth paying for.",
  },
  {
    when: "1 Aug 2026",
    what: "California's DROP obligation takes effect: registered data brokers must poll consumer deletion requests and process them within 45 days.",
    why: "Suppression, provenance and retention have to be in the schema before the first record is stored. Retrofitting them is what breaks incumbents.",
  },
];

/** The cautionary tale, stated with its actual sourcing. */
const ELEVEN_X = [
  { k: "Raised", v: "$24M Series A led by Benchmark, then $50M at ~$350M led by a16z" },
  {
    k: "What an employee told TechCrunch",
    v: "“We were losing 70–80% of customers that came through the door”",
  },
  { k: "What followed", v: "the founder stepped down as CEO on 5 May 2025, about six weeks after the story ran" },
];

const WHERE_WE_ARE = [
  { term: "Product", gloss: "in active development. Nothing is generally available" },
  { term: "Revenue", gloss: "none" },
  { term: "Customers", gloss: "none. Design partners are being onboarded one at a time" },
  { term: "Team", gloss: "founder-led, pre-seed" },
  {
    term: "The ask",
    gloss: "design partners first, capital second — in that order, deliberately",
    accent: true,
  },
];

export default function InvestorsPage() {
  return (
    <>
      {/* ── Intro ──────────────────────────────────────────────────────── */}
      <Section
        label="Investors intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Investors</Kicker>
        <h1
          data-reveal="1"
          style={{
            fontSize: "clamp(36px,5vw,62px)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.03,
            margin: "0 0 20px",
            maxWidth: 1000,
          }}
        >
          The lead database is a depreciating asset.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 16px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Phiuto sells sales leads, and gets them by searching rather than by storing — which is
          the whole thesis, because the stored asset is the thing losing value. This page has no
          analyst TAM and no customer logos, because we have no customers. What it has: the audited
          position of the incumbent whose database that is, a bottom-up model with every input
          showing, where the capital actually went, and the dated reasons this is buildable now.
        </p>
        <p
          data-reveal="2"
          style={{
            fontSize: 16.5,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 820,
            color: "rgba(32,30,29,0.6)",
          }}
        >
          Every figure below was checked against the primary filing or the company&rsquo;s own
          announcement. Where a widely repeated number failed that check, it is not here.
        </p>
      </Section>

      {/* ── 01 The stakes ──────────────────────────────────────────────── */}
      <Section id="stakes" label="The stakes">
        <Kicker>01 — What is actually happening</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          The leader of this category is shrinking.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          ZoomInfo is the largest pure-play seller of B2B contact data, and the only one still
          filing with the SEC after Dun &amp; Bradstreet went private. Its own numbers:
        </p>

        <div
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(240px,100%),1fr))",
            borderTop: DIVIDER,
            borderBottom: DIVIDER,
            maxWidth: 1120,
          }}
        >
          {FILED.map((f, i) => (
            <div
              key={f.label}
              style={{
                padding:
                  i === 0
                    ? "26px 26px 26px 0"
                    : i === FILED.length - 1
                      ? "26px 0 26px 26px"
                      : "26px",
                borderRight: i < FILED.length - 1 ? HAIRLINE : undefined,
              }}
            >
              <div
                style={{
                  fontSize: "clamp(26px,2.8vw,38px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1.05,
                  ...(f.accent ? { color: ACCENT } : null),
                }}
              >
                {f.value}
              </div>
              <div style={{ fontSize: 15, fontWeight: 800, margin: "12px 0 6px" }}>{f.label}</div>
              <div style={{ fontSize: 14.5, lineHeight: 1.5, color: "rgba(32,30,29,0.62)" }}>
                {f.note}
              </div>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 13,
            color: "rgba(32,30,29,0.5)",
            margin: "14px 0 0",
            maxWidth: 900,
          }}
        >
          Source: ZoomInfo Technologies 8-K exhibits filed 2026-02-09 and 2026-08-05, and the 2020
          Form S-1. Interim figures are unaudited.
        </p>

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "48px 0 0",
            maxWidth: 940,
          }}
        >
          Net revenue retention below 100% is the whole thesis in one number.{" "}
          <span style={{ color: ACCENT }}>
            Customers who bought rows are buying fewer of them every year.
          </span>
        </p>
      </Section>

      {/* ── 02 What a TAM report is worth ──────────────────────────────── */}
      <Section id="market" label="Market">
        <Kicker>02 — What a market estimate is worth here</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          The best cautionary tale is the leader&rsquo;s own S-1.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          In 2020 ZoomInfo told public markets its addressable market was about thirty billion
          dollars, and showed the arithmetic. Here is how that estimate aged:
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column", maxWidth: 1060 }}>
          {TAM_ROWS.map((r, i) => (
            <div
              key={r.label}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(200px,300px) minmax(120px,180px) 1fr",
                gap: 28,
                alignItems: "baseline",
                padding: "20px 0",
                borderTop: i === 0 ? DIVIDER : HAIRLINE,
                ...(i === TAM_ROWS.length - 1 ? { borderBottom: DIVIDER } : null),
              }}
            >
              <span style={{ fontSize: 16.5, fontWeight: 800 }}>{r.label}</span>
              <span
                style={{
                  fontSize: "clamp(26px,2.6vw,34px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1,
                }}
              >
                {r.value}
              </span>
              <span style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.65)" }}>
                {r.note}
              </span>
            </div>
          ))}
        </div>

        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 64,
            alignItems: "start",
            margin: "48px 0 0",
          }}
        >
          {STANCE.map((s) => (
            <div key={s.term} style={{ paddingTop: 20, borderTop: HAIRLINE }}>
              <div style={{ fontSize: 17.5, fontWeight: 800, margin: "0 0 10px" }}>{s.term}</div>
              <p style={{ fontSize: 16.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.75)" }}>
                {s.body}
              </p>
            </div>
          ))}
        </div>

        <div
          data-reveal="0"
          style={{
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: "rgba(32,30,29,0.55)",
            margin: "64px 0 8px",
          }}
        >
          What the category demonstrably earns — in two evidentiary tiers, never summed
        </div>
        {REVENUE_TIERS.map((t) => (
          <div key={t.tier} style={{ maxWidth: 1000, margin: "0 0 28px" }}>
            <div
              style={{
                display: "flex",
                gap: "6px 18px",
                alignItems: "baseline",
                flexWrap: "wrap",
                padding: "16px 0 10px",
                borderBottom: DIVIDER,
              }}
            >
              <span style={{ fontSize: 16.5, fontWeight: 800 }}>{t.tier}</span>
              <span style={{ fontSize: 14.5, color: "rgba(32,30,29,0.55)" }}>{t.note}</span>
            </div>
            {t.rows.map((r) => (
              <div
                key={r.co}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(150px,220px) minmax(110px,150px) 1fr",
                  gap: 24,
                  alignItems: "baseline",
                  padding: "14px 0",
                  borderBottom: HAIRLINE,
                }}
              >
                <span style={{ fontSize: 17, fontWeight: 800 }}>{r.co}</span>
                <span
                  style={{
                    fontSize: 20,
                    fontWeight: 800,
                    letterSpacing: "-0.01em",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {r.v}
                </span>
                <span style={{ fontSize: 15.5, color: "rgba(32,30,29,0.65)" }}>{r.when}</span>
              </div>
            ))}
          </div>
        ))}
        <p
          data-reveal="0"
          style={{
            fontSize: 16.5,
            lineHeight: 1.55,
            margin: "8px 0 0",
            maxWidth: 900,
            color: "rgba(32,30,29,0.7)",
          }}
        >
          Vendors whose revenue exists only as a third-party estimate are excluded entirely. That
          leaves roughly two and a quarter billion dollars of audited revenue and another
          three-quarters of a billion self-reported — concentrated in five companies, one of which
          is shrinking and one of which has been taken private.
        </p>
      </Section>

      {/* ── 03 The model ───────────────────────────────────────────────── */}
      <Section id="model" label="The model">
        <Kicker>03 — The model, with its inputs showing</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 920 }}>
          What this is worth if it works.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 860,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Built from two anchors instead of a research report. The first is the business population,
          computed from national statistics rather than quoted from a secondary source. The second
          is the one that actually constrains the answer: what the most successful SMB go-to-market
          platform ever built converted that population into.
        </p>

        <MarketModel />

        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 64,
            alignItems: "start",
            margin: "48px 0 0",
          }}
        >
          <p style={{ fontSize: 18.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            The base case is a business in the tens of millions of ARR, and the aggressive corner
            is roughly $173M. That is a real company on the wedge alone, and a poor fit for anyone
            underwriting a billion-dollar outcome on it. We would rather say so here than in the
            second meeting.
          </p>
          <p style={{ fontSize: 18.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            The expansion is not more rows and not more seats. The same search engine answers a
            different definition of a good lead — supplier qualification, candidate search, partner
            and channel sourcing. We are not sizing that here, because a company with no customers
            sizing its second market is how these pages lose credibility. It is why the wedge is
            worth taking, not a number we are asking anyone to underwrite.
          </p>
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "48px 0 0",
            maxWidth: 940,
          }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>
            One more number, because it cuts against us:
          </span>{" "}
          the US sales-representative occupation is 1,571,400 jobs and the Bureau of Labor Statistics
          projects it{" "}
          <span style={{ color: ACCENT }}>flat to slightly down through 2035</span>. Any model in
          this category that assumes a growing pool of seats is assuming something the labour
          statistics do not support.
        </p>
      </Section>

      {/* ── 04 Where the money went ────────────────────────────────────── */}
      <Section id="capital" label="Where the money went">
        <Kicker>04 — Where the capital went instead</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 920 }}>
          Not into more rows. Into what happens to them.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 860,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          While the incumbent wrote down goodwill, the money moved to orchestration and signals —
          companies whose product is what to do with a contact rather than the contact itself. Each
          round below is confirmed against the company&rsquo;s own announcement.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column", maxWidth: 1120 }}>
          {ROUNDS.map((r, i) => (
            <div
              key={r.co}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(140px,190px) minmax(200px,330px) 1fr",
                gap: 28,
                alignItems: "baseline",
                padding: "20px 0",
                borderTop: i === 0 ? DIVIDER : HAIRLINE,
                ...(i === ROUNDS.length - 1 ? { borderBottom: DIVIDER } : null),
              }}
            >
              <span
                style={{
                  fontSize: 18,
                  fontWeight: 800,
                  ...(r.accent ? { color: ACCENT } : null),
                }}
              >
                {r.co}
              </span>
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 14.5,
                  lineHeight: 1.5,
                  fontWeight: 700,
                }}
              >
                {r.rounds}
              </span>
              <span style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.65)" }}>
                {r.note}
              </span>
            </div>
          ))}
        </div>

        <div
          data-reveal="0"
          style={{
            border: `2px solid ${DEEP}`,
            padding: "26px 28px",
            margin: "48px 0 0",
            maxWidth: 1000,
          }}
        >
          <div
            style={{
              fontSize: 13,
              fontWeight: 800,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: DEEP,
              margin: "0 0 16px",
            }}
          >
            And the cautionary tale — 11x
          </div>
          {ELEVEN_X.map((e, i) => (
            <div
              key={e.k}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(180px,260px) 1fr",
                gap: 24,
                alignItems: "baseline",
                padding: "12px 0",
                borderTop: i === 0 ? undefined : HAIRLINE,
              }}
            >
              <span style={{ fontSize: 15, fontWeight: 800, color: "rgba(32,30,29,0.6)" }}>
                {e.k}
              </span>
              <span style={{ fontSize: 16.5, lineHeight: 1.5 }}>{e.v}</span>
            </div>
          ))}
          <p
            style={{
              fontSize: 16.5,
              lineHeight: 1.55,
              margin: "20px 0 0",
              color: "rgba(32,30,29,0.8)",
            }}
          >
            This is why we do not use the phrase “AI SDR”, do not send unsupervised, and will not
            publish a performance number before we publish the method that produced it. The category
            spent 2025 learning that automating the sending was the easy half.
          </p>
        </div>
      </Section>

      {/* ── 05 Why now ─────────────────────────────────────────────────── */}
      <Section id="whynow" label="Why now">
        <Kicker>05 — Why now, and not in 2023</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 920 }}>
          Six dated changes, three of them regulatory.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 860,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Three made the product buildable at this price. Three made the old way stop working —
          which is the more useful half, because a competitor cannot reverse them by raising a
          round.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column", maxWidth: 1120 }}>
          {WHY_NOW.map((w, i) => (
            <div
              key={w.when}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(120px,160px) 1.3fr 1fr",
                gap: 28,
                alignItems: "baseline",
                padding: "22px 0",
                borderTop: i === 0 ? DIVIDER : HAIRLINE,
                ...(i === WHY_NOW.length - 1 ? { borderBottom: DIVIDER } : null),
              }}
            >
              <span
                style={{
                  fontSize: 14,
                  fontWeight: 800,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color: ACCENT,
                }}
              >
                {w.when}
              </span>
              <span style={{ fontSize: 17, lineHeight: 1.5 }}>{w.what}</span>
              <span style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.65)" }}>
                {w.why}
              </span>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "48px 0 0",
            maxWidth: 940,
          }}
        >
          Every one of those regulatory dates punishes volume and rewards precision.{" "}
          <span style={{ color: ACCENT }}>
            The product this market now permits is a small list, kept true.
          </span>
        </p>
      </Section>

      {/* ── 06 The seam ────────────────────────────────────────────────── */}
      <Section id="seam" label="The seam">
        <Kicker>06 — The seam</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 940 }}>
          A capability worth $30,000 a year, sold to nobody under ten thousand contacts.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 860,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Watching your buyers over time is already price-validated. It is not reachable below the
          enterprise line, because every product that does it works by diffing an installed base:
        </p>

        <PriceAnchors />

        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 64,
            alignItems: "start",
            margin: "48px 0 0",
          }}
        >
          <p style={{ fontSize: 18.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            The excluded segment is not a cheaper tier of the same customer. A company selling its
            first ten deals has nothing to diff, so the tracked set has to be manufactured from a
            description rather than imported from a CRM. That is a different product, and it is the
            one we are building.
          </p>
          <p style={{ fontSize: 18.5, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            The second structural opening is the incumbents&rsquo; own revenue model. They meter
            refreshes, which puts it at war with data staying true — Clay&rsquo;s own documentation
            advises turning auto-update off to conserve credits. Whatever we eventually charge for,
            it cannot be the refresh, because the refresh is the product.
          </p>
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 26,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.32,
            margin: "48px 0 0",
            maxWidth: 960,
          }}
        >
          The rows business is commoditising in public, in audited filings.{" "}
          <span style={{ color: ACCENT }}>Knowing when a row stopped being true is not.</span>
        </p>
      </Section>

      {/* ── 07 Where we are ────────────────────────────────────────────── */}
      <Section id="status" label="Where we are">
        <Kicker>07 — Where we are</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 48px", maxWidth: 860 }}>
          Early, and specific about it.
        </h2>

        <div data-reveal="2" style={{ display: "flex", flexDirection: "column", maxWidth: 1000 }}>
          {WHERE_WE_ARE.map((w, i) => (
            <div
              key={w.term}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(160px,260px) 1fr",
                gap: 24,
                alignItems: "baseline",
                padding: "18px 0",
                borderTop: i === 0 ? DIVIDER : HAIRLINE,
                ...(i === WHERE_WE_ARE.length - 1 ? { borderBottom: DIVIDER } : null),
              }}
            >
              <span
                style={{
                  fontSize: 18,
                  fontWeight: 800,
                  letterSpacing: "0.04em",
                  textTransform: "uppercase",
                  ...(w.accent ? { color: ACCENT } : null),
                }}
              >
                {w.term}
              </span>
              <span style={{ fontSize: 17.5, color: "rgba(32,30,29,0.72)" }}>{w.gloss}</span>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "40px 0 0",
            maxWidth: 880,
            color: "rgba(32,30,29,0.8)",
          }}
        >
          The next milestone is not revenue. It is five hundred hand-verified records against our
          own target segments, with the method published before the result — including the parts
          that look bad. In a category whose credibility problem is self-run benchmarks, that is the
          asset worth having first.
        </p>

        <div
          data-reveal="0"
          style={{ display: "flex", gap: 14, flexWrap: "wrap", margin: "40px 0 0" }}
        >
          <Link
            href={routes.waitlist}
            className="btn btn-accent"
            style={{ fontSize: 16, padding: "14px 26px" }}
          >
            {CTA_LABEL}
          </Link>
          <Link
            href={routes.product}
            className="btn btn-outline"
            style={{ fontSize: 16, padding: "14px 26px" }}
          >
            How the product works
          </Link>
        </div>
        <p
          style={{
            fontSize: 15,
            lineHeight: 1.5,
            margin: "20px 0 0",
            color: "rgba(32,30,29,0.6)",
          }}
        >
          Deck and memoranda on request. Sources for every figure on this page available in full —
          ask and we will send the filings.
        </p>
      </Section>

      <NextPageLink href={routes.home} label="Back to the start" />
    </>
  );
}
