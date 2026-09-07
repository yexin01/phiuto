import Link from "next/link";
import { HomeSourceGraph } from "@/components/SourceGraph";
import { HowItWorksLoop } from "@/components/HowItWorksLoop";
import { Kicker, Section } from "@/components/Section";
import { LogoMark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { PlanModeDemo } from "@/components/PlanModeDemo";
import { ResultStats } from "@/components/ResultStats";
import { ResultViews } from "@/components/ResultViews";
import { SourcesMarquee } from "@/components/SourcesMarquee";
import { CTA_LABEL, routes } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

const PROBLEM_STEPS = [
  { term: "Finding", gloss: "which sources even hold it" },
  { term: "Accessing", gloss: "APIs, credentials, licences" },
  { term: "Extracting", gloss: "from formats never meant for machines" },
  { term: "Combining", gloss: "resolving the same entity across sources" },
  { term: "Verifying", gloss: "is any of it actually right?" },
];

const CAPABILITIES = [
  { term: "Understands", gloss: "turns the objective into measurable data requirements" },
  { term: "Plans", gloss: "discovers sources and possible acquisition strategies — and shows cost before spending" },
  { term: "Executes", gloss: "searches, queries, extracts, enriches, connects" },
  { term: "Evaluates", gloss: "measures progress, quality, coverage and cost" },
  { term: "Re-plans", gloss: "changes strategy when the objective isn't yet satisfied", accent: true },
  { term: "Verifies", gloss: "determines whether the result actually meets the goal" },
  { term: "Delivers", gloss: "returns structured, usable data with provenance" },
];

export default function HomePage() {
  return (
    <>
      {/* ── Hero ───────────────────────────────────────────────────────── */}
      <section
        id="top"
        aria-label="Hero"
        style={{ fontFamily: "var(--font-heading)", color: INK }}
      >
        <div
          data-cols
          style={{
            maxWidth: 1280,
            margin: "0 auto",
            display: "grid",
            gridTemplateColumns: "7fr 5fr",
            gap: 72,
            alignItems: "start",
            padding: "clamp(56px,8vw,96px) clamp(20px,4.5vw,32px) clamp(64px,8vw,100px)",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start" }}>
            <div
              data-reveal="0"
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.16em",
                textTransform: "uppercase",
                color: ACCENT,
                margin: "0 0 28px",
              }}
            >
              “Google + Bloomberg for data”
            </div>
            <h1
              data-reveal="1"
              style={{
                fontSize: "clamp(36px,5vw,62px)",
                fontWeight: 800,
                letterSpacing: "-0.025em",
                lineHeight: 1.04,
                margin: "0 0 28px",
              }}
            >
              <span style={{ display: "block" }}>You focus on what you want to build.</span>
              <span style={{ display: "block", color: ACCENT }}>
                We focus on getting the data to you.
              </span>
            </h1>
            <p
              data-reveal="2"
              style={{
                fontSize: 20,
                lineHeight: 1.5,
                margin: "0 0 40px",
                maxWidth: 560,
                color: "rgba(32,30,29,0.75)",
              }}
            >
              Phiuto turns a data objective into verified data. You define the goal; our agents
              find, acquire and verify the data — and return it structured, with provenance. For
              humans, companies and AI agents.
            </p>
            <div data-reveal="3" style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
              <Link
                href={routes.waitlist}
                className="btn btn-accent"
                style={{ fontSize: 16, padding: "14px 26px" }}
              >
                {CTA_LABEL}
              </Link>
              <a href="#how" className="btn btn-outline" style={{ fontSize: 16, padding: "14px 26px" }}>
                See how it works
              </a>
            </div>
            <div
              data-reveal="3"
              style={{ marginTop: 20, fontSize: 14.5, color: "rgba(32,30,29,0.55)" }}
            >
              Pre-seed — onboarding 2–3 design partners in Sweden with a recurring supplier-data
              problem.
            </div>
          </div>

          <PlanModeDemo />
        </div>
      </section>

      <SourcesMarquee />

      {/* ── Problem ────────────────────────────────────────────────────── */}
      <Section id="problem" label="Problem" rule={false}>
        <Kicker>The problem</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(34px,4.5vw,54px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 56px",
            maxWidth: 820,
          }}
        >
          <span style={{ display: "block" }}>The world&#39;s data exists.</span>
          <span style={{ display: "block" }}>Getting to it is the problem.</span>
        </h2>
        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 72,
            alignItems: "start",
          }}
        >
          <div>
            <p
              style={{
                fontSize: 19,
                lineHeight: 1.55,
                margin: "0 0 20px",
                color: "rgba(32,30,29,0.8)",
              }}
            >
              Companies need external data every day — and it is scattered across APIs, portals,
              registries, filings and providers. Getting anything useful means finding it,
              accessing it, extracting it, combining it and verifying it.
            </p>
            <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
              Today that means manual research, custom integrations, scraping, pipelines, multiple
              subscriptions and recurring engineering work.
            </p>
          </div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            {PROBLEM_STEPS.map((s, i) => (
              <div
                key={s.term}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "140px 1fr",
                  gap: 20,
                  alignItems: "baseline",
                  padding: "14px 0",
                  borderTop:
                    i === 0
                      ? "2px solid rgba(32,30,29,0.4)"
                      : "1px solid rgba(32,30,29,0.25)",
                  ...(i === PROBLEM_STEPS.length - 1
                    ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                    : null),
                }}
              >
                <span style={{ fontSize: 18, fontWeight: 800 }}>{s.term}</span>
                <span style={{ fontSize: 15, color: "rgba(32,30,29,0.55)" }}>{s.gloss}</span>
              </div>
            ))}
          </div>
        </div>
        <p
          data-reveal="0"
          style={{
            fontSize: 28,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.3,
            margin: "64px 0 0",
            maxWidth: 900,
          }}
        >
          Companies spend valuable resources getting data — instead of creating value on top of it.
        </p>
      </Section>

      {/* ── How it works ───────────────────────────────────────────────── */}
      <Section id="how" label="How it works">
        <Kicker>How it works</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(34px,4.5vw,54px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 20px",
            maxWidth: 900,
          }}
        >
          <span style={{ display: "block" }}>Tell Phiuto the goal.</span>
          <span style={{ display: "block" }}>Its agents work out how to get the data.</span>
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.5,
            margin: "0 0 56px",
            color: "rgba(32,30,29,0.62)",
          }}
        >
          A goal-driven multi-agent system for data acquisition.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column" }}>
          {CAPABILITIES.map((c, i) => (
            <div
              key={c.term}
              className="row-hover"
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(150px,260px) 1fr",
                gap: 24,
                alignItems: "baseline",
                padding: "16px 0",
                borderTop:
                  i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                ...(i === CAPABILITIES.length - 1
                  ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                  : null),
              }}
            >
              <span
                style={{
                  fontSize: 19,
                  fontWeight: 800,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                  ...(c.accent ? { color: ACCENT } : null),
                }}
              >
                {c.term}
              </span>
              <span style={{ fontSize: 18, color: "rgba(32,30,29,0.72)" }}>{c.gloss}</span>
            </div>
          ))}
        </div>

        <HowItWorksLoop />

        {/* today vs. with Phiuto */}
        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr auto 1fr",
            alignItems: "stretch",
            margin: "64px 0 0",
            maxWidth: 1080,
            gap: 0,
          }}
        >
          <div
            style={{
              border: "1px solid rgba(32,30,29,0.4)",
              padding: "26px 30px",
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
            }}
          >
            <div
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.5)",
                margin: "0 0 12px",
              }}
            >
              Today
            </div>
            <div
              style={{
                fontSize: "clamp(40px,4.2vw,58px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1,
                color: "rgba(32,30,29,0.5)",
              }}
            >
              Weeks
            </div>
            <p
              style={{
                fontSize: 15,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.6)",
                margin: "12px 0 0",
              }}
            >
              of analyst work — finding sources, subscriptions, integrations, cleaning,
              verification
            </p>
          </div>

          <div data-hide-sm style={{ display: "flex", alignItems: "center", padding: "0 20px" }}>
            <span style={{ fontSize: 30, fontWeight: 800, color: ACCENT }}>→</span>
          </div>

          <div
            style={{
              border: `2px solid ${ACCENT}`,
              background: "#fff2ef",
              padding: "26px 30px",
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
            }}
          >
            <div
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: ACCENT,
                margin: "0 0 12px",
              }}
            >
              With Phiuto
            </div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 14, flexWrap: "wrap" }}>
              <span
                style={{
                  fontSize: "clamp(40px,4.2vw,58px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1,
                }}
              >
                Minutes
              </span>
              <span style={{ fontSize: 15, color: "rgba(32,30,29,0.65)" }}>
                to an approved plan, with cost shown
              </span>
            </div>
            <div
              style={{
                height: 1,
                background: "rgba(32,30,29,0.2)",
                alignSelf: "stretch",
                margin: "16px 0",
              }}
            />
            <div style={{ display: "flex", alignItems: "baseline", gap: 14, flexWrap: "wrap" }}>
              <span
                style={{ fontSize: 26, fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1 }}
              >
                Hours
              </span>
              <span style={{ fontSize: 15, color: "rgba(32,30,29,0.65)" }}>
                to verified, sourced data
              </span>
            </div>
          </div>
        </div>
      </Section>

      {/* ── Under the hood — the live source graph ─────────────────────── */}
      <Section id="graph" label="Live graph">
        <div
          data-cols
          style={{
            display: "grid",
            gridTemplateColumns: "5fr 7fr",
            gap: 48,
            alignItems: "center",
          }}
        >
          <div>
            <Kicker>Under the hood</Kicker>
            <h2
              data-reveal="1"
              style={{
                fontSize: "clamp(32px,4vw,48px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1.06,
                margin: "0 0 18px",
              }}
            >
              Agents exploring the data territory. Right now.
            </h2>
            <p
              data-reveal="2"
              style={{
                fontSize: 17.5,
                lineHeight: 1.55,
                color: "rgba(32,30,29,0.75)",
                margin: "0 0 14px",
              }}
            >
              Every source we touch becomes a node in a graph our agents traverse in parallel —
              hits turn red, dead ends get mapped so no agent wastes time there twice.
            </p>
            <p
              data-reveal="2"
              style={{
                fontSize: 17.5,
                lineHeight: 1.55,
                color: "rgba(32,30,29,0.75)",
                margin: "0 0 26px",
              }}
            >
              Every run leaves the map smarter. That map is the moat.
            </p>
            <Link
              data-reveal="3"
              href={`${routes.product}#graph`}
              className="btn btn-ink-outline"
              style={{ gap: 10, fontSize: 16, padding: "12px 22px" }}
            >
              See how the system works →
            </Link>
          </div>

          <HomeSourceGraph />
        </div>
      </Section>

      {/* ── What you get ───────────────────────────────────────────────── */}
      <Section id="results" label="What you get">
        <Kicker>What you get</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(34px,4.5vw,54px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 20px",
            maxWidth: 860,
          }}
        >
          One goal in. A dataset out.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 780,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          What the €0 demo run above hands back: hundreds of entities gathered over free public
          routes, resolved, verified and shaped for corporate use — the same result in a table for
          people, JSON for your pipelines, and a structured response for AI agents.
        </p>

        <ResultStats />
        <ResultViews />

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "56px 0 0",
            maxWidth: 900,
          }}
        >
          Gathered on free routes. Delivered corporate-ready —{" "}
          <span style={{ color: ACCENT }}>
            one contract for humans, pipelines and AI agents.
          </span>
        </p>
      </Section>

      {/* ── Early access — the red poster field ────────────────────────── */}
      <Section
        id="access"
        label="Early access"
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
          What could you build if the data were accessible?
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
          We are onboarding a small number of design partners in procurement — supplier discovery
          and qualification, Sweden first.
        </p>
        <div
          data-reveal="3"
          style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}
        >
          <Link
            href={routes.waitlist}
            className="btn btn-ink"
            style={{ fontSize: 16, padding: "15px 28px" }}
          >
            {CTA_LABEL}
          </Link>
          <span style={{ fontSize: 15, color: "rgba(243,242,242,0.8)" }}>
            Two minutes — tell us your recurring data problem.
          </span>
        </div>

        <div style={{ height: 2, background: "rgba(243,242,242,0.55)", margin: "72px 0 28px" }} />
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            flexWrap: "wrap",
            gap: 16,
          }}
        >
          <span style={{ fontSize: 17, fontWeight: 600, lineHeight: 1.5 }}>
            You focus on what you want to build. We focus on getting the data to you.
          </span>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 9,
              fontSize: 18,
              fontWeight: 800,
              letterSpacing: "0.06em",
            }}
          >
            <LogoMark ink="#f3f2f2" accent="#f3f2f2" />
            <span>PHIUTO</span>
          </span>
        </div>
      </Section>

      <NextPageLink href={routes.product} label="The product" />
    </>
  );
}
