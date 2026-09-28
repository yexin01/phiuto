import type { Metadata } from "next";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { ContactBand } from "@/components/ContactBand";
import { LogoMark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { OutputViews } from "@/components/OutputViews";
import { ParityBand } from "@/components/ParityBand";
import { PlanModeDemo } from "@/components/PlanModeDemo";
import { ResultStats } from "@/components/ResultStats";
import { SellingTimeCalculator } from "@/components/SellingTimeCalculator";
import { SourcesMarquee } from "@/components/SourcesMarquee";
import { CONTACT_LABEL, LINKEDIN_URL, routes } from "@/lib/site";
import { ACCENT, BG, INK, bg, ink } from "@/lib/tokens";

/**
 * The home page's canonical, and nothing else.
 *
 * Four permanent redirects land here, so this URL — the site's highest-value
 * one — needs a `<link rel="canonical">`. It does NOT call `pageMetadata()`
 * like `/product` does: the root layout already sets this page's title,
 * description, `openGraph` and twitter card, and a child that declares its own
 * `openGraph` REPLACES the parent's wholesale, which would silently drop the
 * root `opengraph-image`. Declaring only `alternates` adds the canonical and
 * leaves everything else inherited.
 */
export const metadata: Metadata = {
  alternates: { canonical: routes.home },
};

/** Who this is built for, as the hero states it. */
const AUDIENCES = ["B2B sales", "GTM & revenue teams", "Agencies", "Founder-led sales"];

/**
 * How it works, in three steps.
 *
 * The system actually runs seven — understand, plan, execute, verify, evaluate,
 * re-plan, deliver. A stranger reading a home page does not need seven, so they
 * are collapsed into the three the reader lives through, with the re-plan clause
 * kept inside step three: the refusal is the brand, and quietly dropping it to
 * make the pitch cleaner would be the one compression that costs something.
 * The full sequence is on the product page.
 */
const STEPS = [
  {
    term: "Brief the scout",
    gloss:
      "You describe what you sell and who buys it. It interviews you until its assumptions about your business are resolved.",
  },
  {
    term: "Approve the plan",
    gloss:
      "It proposes a search you edit and approve — sources, expected yield and cost, shown before anything is spent.",
  },
  {
    term: "Work the pipeline",
    gloss:
      "Agents search public sources for the companies and the people, and cross-check every material claim against an independent source. You get a pipeline of people worth talking to — and when the goal cannot be met, it says so.",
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
                color: ink(0.75),
              }}
            >
              Qualified leads with the person, the reason to call and the evidence behind both. You
              describe what you sell and who buys it; we build the search around <i>your</i>{" "}
              pipeline — and stay with you from first contact to customer success.
            </p>
            <div data-reveal="3" style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
              <a
                href={LINKEDIN_URL}
                target="_blank"
                rel="noopener"
                className="btn btn-accent"
                style={{ fontSize: 16, padding: "14px 26px" }}
              >
                {CONTACT_LABEL}
              </a>
              <Link
                href={routes.product}
                className="btn btn-outline"
                style={{ fontSize: 16, padding: "14px 26px" }}
              >
                See the product
              </Link>
            </div>
            <div
              data-reveal="3"
              style={{ marginTop: 24, display: "flex", flexWrap: "wrap", gap: 8 }}
            >
              {AUDIENCES.map((a) => (
                <span
                  key={a}
                  style={{
                    border: `1px solid ${ink(0.4)}`,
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
              style={{ marginTop: 16, fontSize: 14.5, color: ink(0.55) }}
            >
              Built first with small sales teams in Sweden. Early, and plain about what it will not
              do.
            </div>
            <div
              data-reveal="3"
              style={{
                marginTop: 14,
                display: "flex",
                flexWrap: "wrap",
                gap: "6px 20px",
                fontSize: 15.5,
                fontWeight: 700,
              }}
            >
              <span style={{ color: ink(0.55) }}>Try it in your browser:</span>
              <a href="#calculator" className="link-accent-hover">
                Run your numbers →
              </a>
              <Link href={`${routes.product}#brief`} className="link-accent-hover">
                Write a brief →
              </Link>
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
          <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: ink(0.8) }}>
            A B2B seller at a small company does the work before the conversation by hand: decide
            who to target, build the list, find the actual person, check they are still relevant,
            read enough to open well.
          </p>
          <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: ink(0.8) }}>
            The tools that exist assume the seller already knows the answer. Databases sell a
            filter. Workflow builders need someone to wire them up. Outreach tools send more
            messages to the same bad list.
          </p>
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

      <ParityBand />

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
            color: ink(0.62),
          }}
        >
          Three steps. Nothing runs until you approve it.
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
                padding: "22px 0",
                borderTop: i === 0 ? `2px solid ${ink(0.4)}` : `1px solid ${ink(0.25)}`,
                ...(i === STEPS.length - 1 ? { borderBottom: `2px solid ${ink(0.4)}` } : null),
              }}
            >
              <span
                style={{
                  fontSize: 19,
                  fontWeight: 800,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                }}
              >
                {c.term}
              </span>
              <span style={{ fontSize: 18, lineHeight: 1.5, color: ink(0.72) }}>
                {c.gloss}
              </span>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 17,
            lineHeight: 1.55,
            margin: "28px 0 0",
            maxWidth: 780,
            color: ink(0.6),
          }}
        >
          The whole sequence — how the plan is chosen, what the agents actually do, and where the
          data comes from — is on{" "}
          <Link href={routes.product} className="link-accent-hover">
            the product page
          </Link>
          .
        </p>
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
            color: ink(0.75),
          }}
        >
          What the €0 demo run above hands back: qualified leads gathered over free public routes —
          the company, the person who owns the problem, the signal that makes now the moment, and
          the evidence behind each one. Plus an honest account of the ones we could not complete.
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

      {/* ── Your numbers ───────────────────────────────────────────────── */}
      <Section id="calculator" label="Your numbers">
        <Kicker>Your numbers</Kicker>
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
          Your arithmetic, not ours.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 780,
            color: ink(0.75),
          }}
        >
          Fill in your own week. The sums are done in plain sight, and this calculator publishes no
          number of its own — no benchmark, no price. What comes out is the price a scout has to beat for
          your team.
        </p>

        <SellingTimeCalculator />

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
          If the number says no, <span style={{ color: ACCENT }}>believe it.</span>
        </p>
      </Section>

      <ContactBand>

        <div style={{ height: 2, background: bg(0.55), margin: "72px 0 28px" }} />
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
            <LogoMark ink={BG} accent={BG} />
            <span>PHIUTO</span>
          </span>
        </div>
      </ContactBand>

      <NextPageLink href={routes.product} label="The product" />
    </>
  );
}
