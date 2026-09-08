import Link from "next/link";
import { BriefDemo } from "@/components/BriefDemo";
import { FollowUpTimeline } from "@/components/FollowUpTimeline";
import { HomeSourceGraph } from "@/components/SourceGraph";
import { HowItWorksLoop } from "@/components/HowItWorksLoop";
import { Kicker, Section } from "@/components/Section";
import { LogoMark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { OutputViews } from "@/components/OutputViews";
import { PriceAnchors, ProofNumbers } from "@/components/Numbers";
import { SourcesMarquee } from "@/components/SourcesMarquee";
import { OWN_WORDS } from "@/lib/content";
import { CTA_LABEL, routes } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/** Input to output, in the order it happens. This is documentation, not a pitch. */
const STEPS = [
  {
    n: "01",
    term: "Describe",
    gloss:
      "paste your URL, write a sentence, or hand us your three best customers. No filters, no Boolean, no table to build",
  },
  {
    n: "02",
    term: "Correct the brief",
    gloss:
      "we read the site and hand back a brief you can edit in plain English — the segment, the size, the geography, the triggers, and named examples with the sentence that matched each one",
  },
  {
    n: "03",
    term: "Get companies",
    gloss:
      "sixty to two hundred and fifty, each carrying its evidence. Deliberately not ten thousand",
  },
  {
    n: "04",
    term: "Get the person",
    gloss:
      "the role that actually signs at that size of company — the owner of a twelve-person practice, not a VP of Marketing who does not exist there",
  },
  {
    n: "05",
    term: "Get an address with a state",
    gloss:
      "valid, catch-all, role, unknown — never a checkmark — with the projected bounce shown before the run costs you anything",
    accent: true,
  },
  {
    n: "06",
    term: "Get a reason to write",
    gloss:
      "the most recent qualifying event, its date and its source URL. If there is not one, we say so instead of inventing one",
  },
  {
    n: "07",
    term: "Send, or take it with you",
    gloss:
      "your own mailbox, paced and gated — or export it and use the sending stack you already own",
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
              Monitored prospecting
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
              <span style={{ display: "block" }}>Describe what you sell.</span>
              <span style={{ display: "block" }}>Get the people who buy it.</span>
              <span style={{ display: "block", color: ACCENT }}>Then it keeps watching them.</span>
            </h1>
            <p
              data-reveal="2"
              style={{
                fontSize: 20,
                lineHeight: 1.5,
                margin: "0 0 40px",
                maxWidth: 580,
                color: "rgba(32,30,29,0.75)",
              }}
            >
              One input — a URL, a sentence, your best customers — becomes a small verified list:
              named companies, the person who decides, an address with a stated confidence, and a
              dated reason to write. Then the list stays alive. When someone changes job, they come
              back to the top of your queue with their history attached.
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
              style={{ marginTop: 20, fontSize: 14.5, color: "rgba(32,30,29,0.55)", maxWidth: 520 }}
            >
              Early-stage, in active development. No customers yet, and no accuracy percentage —
              because we have not earned one.
            </div>
          </div>

          <BriefDemo />
        </div>
      </section>

      <SourcesMarquee />

      {/* ── The arithmetic ─────────────────────────────────────────────── */}
      <Section id="problem" label="The arithmetic" rule={false}>
        <Kicker>The arithmetic</Kicker>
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
          <span style={{ display: "block" }}>A list is a photograph</span>
          <span style={{ display: "block" }}>of something that is moving.</span>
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
          None of the numbers below are ours. We have not sent anything yet, so we have not earned
          the right to publish one. These are the three that make the case anyway.
        </p>

        <ProofNumbers />

        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 72,
            alignItems: "start",
            margin: "56px 0 0",
          }}
        >
          <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            Everyone in this category sells you a bigger photograph. Bigger is measurably worse —
            that is the industry’s own data, not a claim of ours. And the picture starts decaying
            the day it is taken, because the people in it change employer every few years.
          </p>
          <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
            So the thing worth paying for is not more rows. It is being told, in October, that the
            person you wrote to in April now runs a team somewhere else — and getting her back with
            the thread still attached.
          </p>
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 28,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.3,
            margin: "56px 0 0",
            maxWidth: 940,
          }}
        >
          Every product in this category ships a sequence that ends.{" "}
          <span style={{ color: ACCENT }}>This one does not have an end.</span>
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
          One input in. Seven things out.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.5,
            margin: "0 0 56px",
            color: "rgba(32,30,29,0.62)",
            maxWidth: 760,
          }}
        >
          No table to build, no enrichment columns to wire, no GTM engineer to hire.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column" }}>
          {STEPS.map((c, i) => (
            <div
              key={c.term}
              className="row-hover"
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "44px minmax(150px,240px) 1fr",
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
              <span style={{ fontSize: 13, fontWeight: 800, color: ACCENT }}>{c.n}</span>
              <span
                style={{
                  fontSize: 19,
                  fontWeight: 800,
                  letterSpacing: "0.04em",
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
      </Section>

      {/* ── It does not stop — the section the site is built around ────── */}
      <Section id="monitor" label="It does not stop">
        <Kicker>The part nobody sells you</Kicker>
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
          <span style={{ display: "block" }}>Worth more in month six</span>
          <span style={{ display: "block" }}>than in week one.</span>
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 20px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.8)",
          }}
        >
          Watching your buyers for you is a capability that already exists. It is sold at fifteen to
          sixty thousand dollars a year, and it only works if you already have ten thousand contacts
          in a CRM to diff against. Here is a competitor describing who they cannot serve:
        </p>

        <figure
          data-reveal="2"
          style={{
            margin: "0 0 48px",
            borderLeft: `2px solid ${ACCENT}`,
            padding: "6px 0 6px 24px",
            maxWidth: 820,
          }}
        >
          <blockquote style={{ margin: 0, fontSize: 24, fontWeight: 800, lineHeight: 1.35 }}>
            “…at least 10,000 contacts to track.”
          </blockquote>
          <figcaption
            style={{
              fontSize: 13,
              fontWeight: 700,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: "rgba(32,30,29,0.5)",
              marginTop: 10,
            }}
          >
            Champify, on when its product delivers its best ROI — with a stated carve-out for
            high-ACV companies
          </figcaption>
        </figure>

        <PriceAnchors />

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "48px 0 0",
            maxWidth: 900,
          }}
        >
          If you have never sold anything, you have nothing to diff.{" "}
          <span style={{ color: ACCENT }}>So we build the tracked set instead of demanding it.</span>
        </p>

        <FollowUpTimeline />

        <p
          data-reveal="0"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "40px 0 0",
            maxWidth: 860,
            color: "rgba(32,30,29,0.8)",
          }}
        >
          A saved brief is a standing monitor, not a query. Every run returns a diff — who moved,
          which company entered, what expired — never the same rows re-rendered. A “not now” becomes
          a date. A referral becomes a new contact. An out-of-office reschedules itself. Nothing
          here terminates silently.
        </p>
      </Section>

      {/* ── Why nobody else does this ──────────────────────────────────── */}
      <Section id="pricing-truth" label="Why nobody else does this">
        <Kicker>Why nobody else does this</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(32px,4vw,48px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 20px",
            maxWidth: 900,
          }}
        >
          Their pricing is at war with your data staying fresh.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Not our characterisation. Theirs — four quotations, from four vendors’ own pages:
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column", maxWidth: 1000 }}>
          {OWN_WORDS.map((w, i) => (
            <div
              key={w.who}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "1fr minmax(200px,320px)",
                gap: 24,
                alignItems: "baseline",
                padding: "18px 0",
                borderTop:
                  i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                ...(i === OWN_WORDS.length - 1
                  ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                  : null),
              }}
            >
              <span style={{ fontSize: 19, fontWeight: 600, lineHeight: 1.4 }}>“{w.quote}”</span>
              <span
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                }}
              >
                {w.who}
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
            maxWidth: 900,
          }}
        >
          The market leader’s own documentation tells you to turn auto-update off to save credits.{" "}
          <span style={{ color: ACCENT }}>
            We charge for the monitor, so refreshing is free by construction.
          </span>
        </p>
      </Section>

      {/* ── What you get ───────────────────────────────────────────────── */}
      <Section id="output" label="What you get">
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
          A dataset, a CRM, or a webhook. Your choice.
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
          The same list as a working surface you run your outreach from, as a flat file that lands
          in HubSpot or Pipedrive without mapping, or as a record your own agent can read. Export is
          default-on and free — including after you cancel.
        </p>

        <OutputViews />
      </Section>

      {/* ── Under the hood ─────────────────────────────────────────────── */}
      <Section id="graph" label="Where it looks">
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
            <Kicker>Where it looks</Kicker>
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
              Public sources, read logged out.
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
              Registries, company sites, public ATS boards, filings and press. Every source we touch
              becomes a node our agents traverse — hits turn red, dead ends get mapped so no agent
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
              There is no LinkedIn in it, and we will never ask for your session cookie. That is an
              architectural fact about how we are built, not a legal opinion — and the reason for it
              is on the product page.
            </p>
            <Link
              data-reveal="3"
              href={`${routes.product}#sources`}
              className="btn btn-ink-outline"
              style={{ gap: 10, fontSize: 16, padding: "12px 22px" }}
            >
              Where the data comes from →
            </Link>
          </div>

          <HomeSourceGraph />
        </div>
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
          Tell us who you sell to. We will build the first brief by hand and send it back.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 20,
            lineHeight: 1.5,
            margin: "0 0 44px",
            maxWidth: 660,
            color: "rgba(243,242,242,0.85)",
          }}
        >
          No customers yet. No case studies. No accuracy percentage, because this category is full
          of vendors publishing self-run benchmarks in which they beat everyone by fifty points, and
          we would rather publish the method first.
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
            Two minutes — one paragraph about who buys from you.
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
            A list is a photograph of something that is moving. Ours keeps watching.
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
