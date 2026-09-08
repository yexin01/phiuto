import type { CSSProperties, ReactNode } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { pageMetadata, routes } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";
/** The pressed-accent tone, used here as a label colour on the two warning panels. */
const DEEP = "#ae1800";
const DIVIDER = "2px solid rgba(32,30,29,0.4)";
const HAIRLINE = "1px solid rgba(32,30,29,0.25)";

export const metadata: Metadata = pageMetadata({
  title: "Investors",
  description:
    "The case as it stands after the pivot to goal-driven sales scouting: the problem, the wedge, the competition, the moat, and the experiments that decide whether any of it is true.",
  path: "/investors",
});

/** Every numbered section opens with the same heading and the same standfirst. */
const H2: CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
  margin: "0 0 20px",
  maxWidth: 880,
};

const LEAD: CSSProperties = {
  fontSize: 18,
  lineHeight: 1.55,
  margin: "0 0 48px",
  maxWidth: 820,
  color: "rgba(32,30,29,0.75)",
};

/** The stance the page opens with, stated before any argument is made. */
const STANCE = [
  "Pre-seed",
  "Built and proven first with small sales teams in Sweden",
  "No paying customers yet — claims are hypotheses unless marked otherwise",
];

/** What a seller can buy today — and the fourth card, which is the claim. */
const CATEGORIES: { title: string; body: string; accent?: boolean }[] = [
  {
    title: "Databases with filters",
    body: "Generic, stale on people, weak on the Nordic SMEs our customers actually sell into, priced for enterprise. The thinking stays with the seller.",
  },
  {
    title: "Workflow builders",
    body: "Powerful — if you have a sales-ops person who can wire up enrichment steps. Small teams can't and won't.",
  },
  {
    title: "Outreach automation",
    body: "Sends more messages to the same bad list, faster. When reply rates collapse, the list is usually the problem.",
  },
  {
    title: "The list is the problem",
    body: "Everyone is selling a faster way to send to it. We believe the research is the product.",
    accent: true,
  },
];

/** The three moments in which a team goes looking for something like this. */
const TRIGGERS: { term: string; gloss: string }[] = [
  {
    term: "Starting outbound",
    gloss: "A founder or small team has to start, and has nobody to do the research.",
  },
  {
    term: "Paying and still manual",
    gloss:
      "A database subscription is in place and lists are still built by hand, because the data doesn't fit their market.",
  },
  {
    term: "Results collapsed",
    gloss: "Reply rates are down and the team suspects the list, not the message.",
  },
];

/** The market work that is owed, in the order it will be done. */
const SIZING: { term: string; gloss: string }[] = [
  {
    term: "Case 1 — the wedge",
    gloss:
      "Small sales teams in Sweden and the Nordics — B2B sales, GTM teams, agencies, founder-led sales: how many teams of one to ten sellers, what they spend today on databases, tools and time. Bottom-up, every assumption labelled.",
  },
  {
    term: "Case 2 — the engine",
    gloss:
      "Goal-driven scouting beyond the wedge: account intelligence, partner discovery, market mapping. Why it is venture-scale — not why the first hundred customers exist.",
  },
  {
    term: "Never conflated",
    gloss:
      "The arena a market operates in is not addressable revenue. Case 1 before Case 2, in that order, every time.",
  },
];

/** Only the third column of the comparison table is set in the accent. */
const RIVAL_HEADS: { head: string; accent?: boolean }[] = [
  { head: "They'll say" },
  { head: "What they sell" },
  { head: "Our answer", accent: true },
];

/** The five comparisons we will be asked to answer, and the answer. */
const RIVALS: { they: string; vendors?: string; sell: string; answer: ReactNode }[] = [
  {
    they: "Contact databases",
    vendors: "ZoomInfo · Apollo · Cognism · Lusha",
    sell: "A pre-built list with a search box, strongest on US enterprise",
    answer:
      "We start from the seller's goal, find the person from public evidence, and show the evidence. Strongest where they are weakest: the Nordic SME.",
  },
  {
    they: "Enrichment workflow builders",
    vendors: "Clay",
    sell: "Pipelines you build yourself — superb for a sales-ops person",
    answer:
      "Our customers don't have that person. The scout builds the plan; the seller edits it. Goal-driven, not workflow-driven.",
  },
  {
    they: "AI SDRs",
    vendors: "11x · Artisan · AiSDR",
    sell: "Automated sending at volume",
    answer:
      "We refuse to send without the seller and compete on whether the list was right in the first place.",
  },
  {
    they: "Nordic company data",
    vendors: "Vainu · Goava · D&B (ex-Bisnode)",
    sell: "Company data and triggers",
    answer: (
      <>
        The closest local comparison — and a likely <i>source</i> rather than a competitor. They
        don&#39;t find the person, plan the search, or learn the seller.
      </>
    ),
  },
  {
    they: "Foundation labs / LinkedIn",
    sell: "Reasoning, and the professional graph itself",
    answer:
      "Models improve reasoning, not access, licensing, verification or a seller's outcome history. We find people from public evidence, confirm within terms, and later use the seller's own consented account — the only durable posture.",
  },
];

/** The seven assets the scout accumulates by being run. */
const MOAT: { term: string; gloss: ReactNode }[] = [
  {
    term: "Seller models",
    gloss:
      "What each customer sells, to whom, against whom, and what a won deal looked like. Per customer — and the reason their second search is better than their first.",
  },
  {
    term: "Source intelligence",
    gloss:
      "Where Nordic B2B information lives, what it holds, on what legal basis, what it costs, when it breaks. Observed, not scrapeable.",
  },
  {
    term: "Search knowledge",
    gloss: (
      <>
        Which strategies find the <i>decision-maker</i> for which kind of target, at what cost.
        Measured from runs, never assumed.
      </>
    ),
  },
  {
    term: "Entity graph",
    gloss:
      "Companies shared and durable; people linked to dated roles, isolated per seller and built as a cheap re-check capability, because roles decay in months.",
  },
  {
    term: "Provenance",
    gloss:
      "Where every claim came from. Turns a lead from plausible into safe to open a call with.",
  },
  {
    term: "Execution history",
    gloss: "What succeeded, what failed, what it cost. The training data for strategy selection.",
  },
  {
    term: "Outcome data",
    gloss:
      "Which leads became meetings — the asset a database vendor structurally cannot have, because they never see what happened after the export.",
  },
];

/** The six experiments, each with a kill/continue signal. */
const EXPERIMENTS: { term: string; gloss: string }[] = [
  {
    term: "E1 · the brief",
    gloss:
      "Can a short interview compile a brief into testable criteria — without the seller feeling interrogated?",
  },
  {
    term: "E2 · the person",
    gloss:
      "Is a named decision-maker publicly identifiable for a useful share of targets, with profiles only confirming? The experiment most likely to change the plan.",
  },
  {
    term: "E3 · the loop",
    gloss:
      "Does Phiuto beat a seller with a stopwatch on time, and a general browsing agent on fit, accuracy and provenance?",
  },
  {
    term: "E4 · the pull",
    gloss:
      "Will sellers work leads inside Phiuto, or export and never return? Decides whether the suite is the retention story.",
  },
  {
    term: "E5 · the economics",
    gloss:
      "Does cost per qualified lead fall across runs with overlapping targets? The central experiment of the company.",
  },
  {
    term: "E6 · the legal basis",
    gloss:
      "Does the legitimate-interest assessment justify the person-level fields — read by someone who does this professionally, before the first external run?",
  },
];

/** The instrumented metrics — three that prove the demo, three that prove the business. */
const METRICS: { kind: "demo" | "business"; name: string; gloss: ReactNode }[] = [
  { kind: "demo", name: "Goal completion rate", gloss: " — finished without human rescue" },
  { kind: "business", name: "Conversation rate", gloss: " — vs. the seller's own baseline" },
  { kind: "demo", name: "Lead accuracy", gloss: " — material fields correct on audit" },
  { kind: "business", name: "Cost per qualified lead", gloss: " — must trend down" },
  { kind: "demo", name: "Fit acceptance", gloss: " — leads the seller marks “contact”" },
  { kind: "business", name: "Suite retention", gloss: " — still marking outcomes a week later" },
];

/**
 * The label-and-gloss row four of these sections are built from: a fixed label
 * column, a hairline above each row, and a heavy rule closing the list.
 */
function TermRow({ term, gloss, last }: { term: string; gloss: ReactNode; last?: boolean }) {
  return (
    <div
      data-stack-sm
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(150px,230px) 1fr",
        gap: 24,
        alignItems: "baseline",
        padding: "15px 0",
        borderTop: HAIRLINE,
        ...(last ? { borderBottom: DIVIDER } : null),
      }}
    >
      <span style={{ fontSize: 16.5, fontWeight: 800 }}>{term}</span>
      <span style={{ fontSize: 16.5, lineHeight: 1.5, color: "rgba(32,30,29,0.78)" }}>{gloss}</span>
    </div>
  );
}

/** The uppercase micro-label that titles a list or a panel. */
function PanelLabel({
  children,
  color = "rgba(32,30,29,0.55)",
  fontSize = 12,
  marginBottom = 12,
  reveal,
}: {
  children: ReactNode;
  color?: string;
  fontSize?: number;
  marginBottom?: number;
  reveal?: string;
}) {
  return (
    <div
      {...(reveal ? { "data-reveal": reveal } : {})}
      style={{
        fontSize,
        fontWeight: 800,
        letterSpacing: "0.14em",
        textTransform: "uppercase",
        color,
        margin: `0 0 ${marginBottom}px`,
      }}
    >
      {children}
    </div>
  );
}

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
            fontSize: "clamp(38px,5vw,64px)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.03,
            margin: "0 0 20px",
            maxWidth: 960,
          }}
        >
          The case, and what we don&#39;t yet know.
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
          Phiuto pivoted to goal-driven sales scouting on 8 September 2026. This page is the case as
          it stands after the pivot: the problem, the wedge, the competition, the moat, and the
          experiments that decide whether any of it is true. Where the evidence base was built for
          the old wedge, it is withdrawn rather than reused.
        </p>
        <div data-reveal="3" style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          {STANCE.map((s) => (
            <span
              key={s}
              style={{
                border: "1px solid rgba(32,30,29,0.4)",
                padding: "8px 16px",
                fontSize: 14,
                fontWeight: 600,
              }}
            >
              {s}
            </span>
          ))}
        </div>
      </Section>

      {/* ── 01 The problem ─────────────────────────────────────────────── */}
      <Section label="01 The problem">
        <Kicker>01 — The problem</Kicker>
        <h2 data-reveal="1" style={H2}>
          <span style={{ display: "block" }}>Prospecting is a research problem</span>
          <span style={{ display: "block" }}>dressed up as a data problem.</span>
        </h2>
        <p data-reveal="2" style={LEAD}>
          Ask a good sales researcher to find the right people for a product and they don&#39;t open
          a database. They ask questions: what do you sell, who owns that problem, what is usually
          true of a company that buys, who blocks, who do you lose to. Then they go and look —
          websites, reports, news, filings — and they check. Almost no small team has that person.
          Every AI tool in the category automates the <i>sending</i>.
        </p>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(250px,1fr))",
            gap: 8,
            margin: "0 0 40px",
          }}
        >
          {CATEGORIES.map((c) => (
            <div
              key={c.title}
              data-reveal="auto"
              style={{
                border: c.accent ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.4)",
                padding: "28px 26px",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <span
                style={{
                  fontSize: "clamp(28px,3.2vw,42px)",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  lineHeight: 1.05,
                  ...(c.accent ? { color: ACCENT } : null),
                }}
              >
                {c.title}
              </span>
              <span style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>
                {c.body}
              </span>
            </div>
          ))}
        </div>

        <PanelLabel reveal="0" fontSize={14} marginBottom={8}>
          The buying trigger — one of three moments
        </PanelLabel>
        <div data-reveal="1" style={{ display: "flex", flexDirection: "column", maxWidth: 1080 }}>
          {TRIGGERS.map((t, i) => (
            <TermRow key={t.term} {...t} last={i === TRIGGERS.length - 1} />
          ))}
        </div>
      </Section>

      {/* ── 02 Market ──────────────────────────────────────────────────── */}
      <Section label="02 Market">
        <Kicker>02 — Market sizing</Kicker>
        <h2 data-reveal="1" style={H2}>
          No market number on this page. On purpose.
        </h2>
        <p data-reveal="2" style={LEAD}>
          Phiuto pivoted to sales scouting on 8 September 2026. The previous evidence base was built
          for a different wedge and is withdrawn, not recycled: a research pass for the sales wedge
          is the first item on the roadmap, and no figure goes on a slide until it traces to a
          source with a verification tier. We would rather be asked about the gap than quoted a
          number we no longer stand behind.
        </p>

        <div
          data-reveal="3"
          style={{
            border: `2px solid ${INK}`,
            background: "#eae9e9",
            padding: "clamp(24px,4vw,34px)",
            maxWidth: 1080,
            margin: "0 0 40px",
          }}
        >
          <PanelLabel color={DEEP} marginBottom={10}>
            What we will size, and in what order
          </PanelLabel>
          <div style={{ display: "flex", flexDirection: "column" }}>
            {SIZING.map((s, i) => (
              <TermRow key={s.term} {...s} last={i === SIZING.length - 1} />
            ))}
          </div>
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: 0,
            maxWidth: 900,
          }}
        >
          Until it lands, the problem slide uses the seller&#39;s own numbers — hours a week, reply
          rate, cost per meeting. Stronger anyway.
        </p>
      </Section>

      {/* ── 03 Competition ─────────────────────────────────────────────── */}
      <Section label="03 Competition">
        <Kicker>03 — Competitive landscape</Kicker>
        <h2 data-reveal="1" style={H2}>
          We will be compared to five things.
        </h2>
        <p data-reveal="2" style={LEAD}>
          Named vendors are from general knowledge as of the pivot and are being re-verified in a
          refreshed competitive memo before anything goes into a diligence pack. The comparison
          below is our positioning, not a claim about their shipped roadmaps.
        </p>

        <div data-reveal="3" data-scroll-x tabIndex={0} style={{ margin: "0 0 40px" }}>
          <div style={{ minWidth: 880, maxWidth: 1140 }}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "250px 1fr 1.2fr",
                gap: 24,
                padding: "0 0 12px",
                borderBottom: DIVIDER,
              }}
            >
              {RIVAL_HEADS.map((h) => (
                <span
                  key={h.head}
                  style={{
                    fontSize: 13,
                    fontWeight: 800,
                    letterSpacing: "0.12em",
                    textTransform: "uppercase",
                    color: h.accent ? ACCENT : "rgba(32,30,29,0.55)",
                  }}
                >
                  {h.head}
                </span>
              ))}
            </div>

            {RIVALS.map((r, i) => (
              <div
                key={r.they}
                style={{
                  display: "grid",
                  gridTemplateColumns: "250px 1fr 1.2fr",
                  gap: 24,
                  padding: "16px 0",
                  borderBottom: i === RIVALS.length - 1 ? DIVIDER : HAIRLINE,
                }}
              >
                <span style={{ fontSize: 15, fontWeight: 800 }}>
                  {r.they}
                  {r.vendors ? (
                    <span
                      style={{
                        display: "block",
                        fontSize: 13,
                        fontWeight: 400,
                        color: "rgba(32,30,29,0.55)",
                        marginTop: 3,
                      }}
                    >
                      {r.vendors}
                    </span>
                  ) : null}
                </span>
                <span style={{ fontSize: 15.5, lineHeight: 1.45, color: "rgba(32,30,29,0.75)" }}>
                  {r.sell}
                </span>
                <span style={{ fontSize: 15.5, lineHeight: 1.45 }}>{r.answer}</span>
              </div>
            ))}
          </div>
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 15,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 880,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          This is the question that will decide the round, and we would rather open with it than be
          asked.
        </p>
      </Section>

      {/* ── 04 The moat ────────────────────────────────────────────────── */}
      <Section label="04 The moat">
        <Kicker>04 — The moat</Kicker>
        <h2 data-reveal="1" style={H2}>
          <span style={{ display: "block" }}>The moat isn&#39;t the model.</span>
          <span style={{ display: "block" }}>It&#39;s what the scout learns.</span>
        </h2>
        <p data-reveal="2" style={LEAD}>
          Seven assets, none available off the shelf, all produced by running goals and working
          pipelines. Every completed goal and every worked lead generates more of all seven.
        </p>

        <div
          data-reveal="3"
          style={{ display: "flex", flexDirection: "column", maxWidth: 1080, margin: "0 0 40px" }}
        >
          {MOAT.map((m, i) => (
            <TermRow key={m.term} {...m} last={i === MOAT.length - 1} />
          ))}
        </div>

        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 40,
            maxWidth: 1080,
          }}
        >
          <div style={{ border: `2px solid ${INK}`, padding: "26px 28px" }}>
            <PanelLabel>Genuinely defensible</PanelLabel>
            <p style={{ fontSize: 16, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.82)" }}>
              The seller model plus outcome history, per customer — switching means re-teaching a
              competitor your business. The company graph and source intelligence for the Nordic
              market, once dense. And the compliance posture: doing person data properly is slower
              to build, and it survives the enforcement that will eventually reach the scrapers.
            </p>
          </div>
          <div
            style={{ border: `2px solid ${ACCENT}`, background: "#fff2ef", padding: "26px 28px" }}
          >
            <PanelLabel color={DEEP}>Weaker than it looks — said first</PanelLabel>
            <p style={{ fontSize: 16, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.82)" }}>
              Multi-agent orchestration is engineering, not moat. Public data is public. Drafts and
              reminders are table stakes. And with low volume the flywheel barely turns: the first
              eighteen months are defended by focus and execution speed, not accumulated data.
              Claiming a network effect at zero volume loses more credibility than it gains.
            </p>
          </div>
        </div>
      </Section>

      {/* ── 05 What we are proving ─────────────────────────────────────── */}
      <Section label="05 What we are proving">
        <Kicker>05 — Where we are</Kicker>
        <h2 data-reveal="1" style={H2}>
          What we&#39;re proving now.
        </h2>
        <p data-reveal="2" style={LEAD}>
          Pre-seed, building Phase 0: one canonical goal shape, end to end, in Sweden, exercised
          with briefs from at least two sectors. Six experiments run before and alongside the code,
          each with a kill/continue signal — and the metrics instrumented in the product from run
          one, not in a spreadsheet later.
        </p>

        <div
          data-cols
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0 64px",
            maxWidth: 1080,
            margin: "0 0 40px",
          }}
        >
          {EXPERIMENTS.map((e, i) => (
            <TermRow key={e.term} {...e} last={i === EXPERIMENTS.length - 1} />
          ))}
        </div>

        {/* Two columns of three: the closing hairline falls on the last visual row. */}
        <div
          data-cols
          data-reveal="0"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0 64px",
            maxWidth: 1080,
          }}
        >
          {METRICS.map((m, i) => (
            <div
              key={m.name}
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
                <b style={{ fontWeight: 800 }}>{m.name}</b>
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
            maxWidth: 840,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          The first three prove the demo. The rest prove the business — if cost per qualified lead
          doesn&#39;t fall with volume, this is a services business with software framing, and
          we&#39;d rather know in month six than year three.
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
          <div style={{ maxWidth: 640 }}>
            <div style={{ fontSize: 20, fontWeight: 800, margin: "0 0 8px" }}>
              The investor pack
            </div>
            <p style={{ fontSize: 15.5, lineHeight: 1.5, margin: 0, color: "rgba(32,30,29,0.72)" }}>
              A 12-slide deck and the identity, product, architecture and strategy documents behind
              it. The market and competitive memoranda are being rebuilt for the sales wedge and are
              withdrawn until they are sourced. We&#39;re not formally raising; we talk early to
              investors who know this space.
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
