import Link from "next/link";
import { HomeSourceGraph } from "@/components/SourceGraph";
import { HowItWorksLoop } from "@/components/HowItWorksLoop";
import { Kicker, Section } from "@/components/Section";
import { LogoMark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { OutputViews } from "@/components/OutputViews";
import { PlanModeDemo } from "@/components/PlanModeDemo";
import { ResultStats } from "@/components/ResultStats";
import { SourcesMarquee } from "@/components/SourcesMarquee";
import { CTA_LABEL, routes } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/** Who this is built for, as the hero states it. */
const AUDIENCES = ["B2B sales", "GTM & revenue teams", "Agencies", "Founder-led sales"];

/** The work a seller does by hand before a conversation ever starts. */
const BY_HAND = [
  { term: "Targeting", gloss: "which companies actually fit what you sell" },
  { term: "Listing", gloss: "built by hand, or bought stale" },
  { term: "The person", gloss: "who inside the company owns the problem" },
  { term: "Qualifying", gloss: "is there any reason to call them now" },
  { term: "Opening", gloss: "something true to say in the first line" },
];

/** Why the search is curated around one business rather than filled in from a template. */
const YOURS = [
  {
    n: "01",
    title: "The search is designed with you",
    body: "We interview you first, then propose the plan — sources, order, expected yield, cost. Bring your own list, your own target accounts, your own hunches and we follow them. Bring nothing and we propose the whole thing. You edit either way.",
  },
  {
    n: "02",
    title: "Your leads, your criteria",
    body: "Fit is defined by you, not by whatever the database happens to filter on. Exclusions, competitors, personas and the freshness bar are yours — and the leads come back measured against them, not against a generic score.",
  },
  {
    n: "03",
    title: "Analytics on your data, not a dashboard",
    body: "Which segments, signals and personas actually convert to meetings — for you, with sample sizes shown, tracked as a trend rather than a snapshot. Reported in the units you already manage: conversations per week, hours back, cost per qualified lead.",
  },
];

/** What the system does between the brief and the pipeline. */
const STEPS = [
  {
    term: "Understands",
    gloss: "interviews you until its assumptions about your business are resolved",
  },
  {
    term: "Plans",
    gloss:
      "proposes a search you edit and approve — sources, expected yield and cost, before anything is spent",
  },
  {
    term: "Executes",
    gloss: "a swarm of agents searches public sources for the companies and the people",
  },
  { term: "Verifies", gloss: "cross-checks every material claim against an independent source" },
  {
    term: "Evaluates",
    gloss: "measures the leads against the goal: fit, person, signal, confidence",
  },
  {
    term: "Re-plans",
    gloss:
      "changes strategy when the goal is not yet satisfied — or says honestly why it can't be",
    accent: true,
  },
  {
    term: "Delivers & learns",
    gloss:
      "a pipeline of people worth talking to — and what happens next feeds the next search",
  },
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
              Goal-driven lead generation for sales teams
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
              <span style={{ display: "block" }}>Every seller deserves a scout.</span>
              <span style={{ display: "block", color: ACCENT }}>Here&#39;s yours.</span>
            </h1>
            <p
              data-reveal="2"
              style={{
                fontSize: 26,
                fontWeight: 800,
                letterSpacing: "-0.015em",
                lineHeight: 1.25,
                margin: "0 0 20px",
                maxWidth: 560,
              }}
            >
              Stop building lists. Start booking meetings.
            </p>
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
              Qualified leads with the person, the reason to call and the evidence behind both. You
              describe what you sell and who buys it; we build the search around <i>your</i>{" "}
              pipeline — and stay with you from first contact to customer success.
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
              style={{ marginTop: 24, display: "flex", flexWrap: "wrap", gap: 8 }}
            >
              {AUDIENCES.map((a) => (
                <span
                  key={a}
                  style={{
                    border: "1px solid rgba(32,30,29,0.4)",
                    padding: "7px 14px",
                    fontSize: 13.5,
                    fontWeight: 700,
                  }}
                >
                  {a}
                </span>
              ))}
            </div>
            <div
              data-reveal="3"
              style={{ marginTop: 16, fontSize: 14.5, color: "rgba(32,30,29,0.55)" }}
            >
              Built and proven first with small sales teams in Sweden — onboarding 3–5 design
              partners now.
            </div>
          </div>

          <PlanModeDemo />
        </div>
      </section>

      <SourcesMarquee />

      {/* ── The problem ────────────────────────────────────────────────── */}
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
          <span style={{ display: "block" }}>Sellers spend their week finding people</span>
          <span style={{ display: "block" }}>instead of talking to them.</span>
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
              A B2B seller at a small company does the work before the conversation by hand: decide
              who to target, build the list, find the actual person, check they are still relevant,
              read enough to open well.
            </p>
            <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
              The tools that exist assume the seller already knows the answer. Databases sell a
              filter. Workflow builders need someone to wire them up. Outreach tools send more
              messages to the same bad list.
            </p>
          </div>

          <div style={{ display: "flex", flexDirection: "column" }}>
            {BY_HAND.map((r, i) => (
              <div
                key={r.term}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "140px 1fr",
                  gap: 20,
                  alignItems: "baseline",
                  padding: "14px 0",
                  borderTop:
                    i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                  ...(i === BY_HAND.length - 1
                    ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                    : null),
                }}
              >
                <span style={{ fontSize: 18, fontWeight: 800 }}>{r.term}</span>
                <span style={{ fontSize: 15, color: "rgba(32,30,29,0.55)" }}>{r.gloss}</span>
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
          The list is the problem. Everyone else is selling a faster way to send to it.
        </p>
      </Section>

      {/* ── Built around your pipeline ─────────────────────────────────── */}
      <Section id="yours" label="Built around you">
        <Kicker>Built around your pipeline</Kicker>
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
          Not a tool you configure. A search built with you.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Every sales team sells something different to someone different. So the search
          architecture isn&#39;t a template you fill in — it is curated around your offer, your
          ICP, your exclusions and your definition of a good lead, and it sharpens every time you
          tell us what happened.
        </p>

        <div
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))",
            gap: 8,
            margin: "0 0 40px",
          }}
        >
          {YOURS.map((c) => (
            <div
              key={c.n}
              data-reveal="auto"
              style={{
                border: "1px solid rgba(32,30,29,0.4)",
                padding: "28px 26px",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <span style={{ fontSize: 13, fontWeight: 800, letterSpacing: "0.12em", color: ACCENT }}>
                {c.n}
              </span>
              <span
                style={{
                  fontSize: 21,
                  fontWeight: 800,
                  letterSpacing: "-0.01em",
                  lineHeight: 1.2,
                }}
              >
                {c.title}
              </span>
              <span style={{ fontSize: 15.5, lineHeight: 1.55, color: "rgba(32,30,29,0.75)" }}>
                {c.body}
              </span>
            </div>
          ))}
        </div>

        <div
          data-reveal="0"
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            gap: "12px 18px",
            borderTop: "2px solid rgba(32,30,29,0.4)",
            padding: "24px 0 0",
          }}
        >
          <span
            style={{
              fontSize: 13,
              fontWeight: 800,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: "rgba(32,30,29,0.55)",
            }}
          >
            One system, end to end
          </span>
          <span
            style={{
              fontSize: "clamp(20px,2.4vw,28px)",
              fontWeight: 800,
              letterSpacing: "-0.01em",
            }}
          >
            Your product → the right leads → the meeting → the win → customer success
          </span>
        </div>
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
          <span style={{ display: "block" }}>Brief the scout. Approve the plan.</span>
          <span style={{ display: "block" }}>Work the pipeline.</span>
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
          A goal-driven multi-agent system for sales.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column" }}>
          {STEPS.map((c, i) => (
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
                ...(i === STEPS.length - 1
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

        {/* the week, before and after */}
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
              Most of the week
            </div>
            <p
              style={{
                fontSize: 15,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.6)",
                margin: "12px 0 0",
              }}
            >
              not selling — building the list, hunting for the person, checking relevance, guessing
              an angle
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
                to an approved plan, with cost and expected yield shown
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
                style={{
                  fontSize: 26,
                  fontWeight: 800,
                  letterSpacing: "-0.01em",
                  lineHeight: 1,
                }}
              >
                Hours
              </span>
              <span style={{ fontSize: 15, color: "rgba(32,30,29,0.65)" }}>
                to a pipeline of verified people, with the reason to call
              </span>
            </div>
          </div>
        </div>
      </Section>

      {/* ── Under the hood ─────────────────────────────────────────────── */}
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
              Agents exploring the source territory. Right now.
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
              Every source we touch becomes a node in a graph our agents traverse in parallel — a
              team page that names the right person turns red, a dead end gets mapped so no agent
              wastes time there twice.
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
              Every run leaves the map smarter, and every outcome you mark sharpens the model of
              your business. That is the moat.
            </p>
            <Link
              data-reveal="3"
              href={`${routes.product}#pipeline`}
              className="btn btn-ink-outline"
              style={{ gap: 10, fontSize: 16, padding: "12px 22px" }}
            >
              See the pipeline and the analytics →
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
          One brief in. A week of conversations out.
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
          What the €0 demo run above hands back: qualified leads gathered over free public routes —
          the company, the person who owns the problem, the signal that makes now the moment, and an
          honest account of the ones we could not complete. Hours of research back, and a reason to
          call attached to every name.
        </p>

        <ResultStats />
        <OutputViews />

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
          A lead is not a row.{" "}
          <span style={{ color: ACCENT }}>If we can&#39;t verify it, we say so.</span>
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
          Ready for the most powerful tool a seller can have?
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
          We are onboarding a small number of design partners: small sales teams in Sweden — B2B
          sales, GTM teams, agencies, founder-led sales.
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
            Two minutes — tell us what you sell and who you sell to. We build the first search with
            you.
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
            Every seller deserves a scout. Here&#39;s yours.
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
