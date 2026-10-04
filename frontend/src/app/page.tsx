import type { CSSProperties } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { Section } from "@/components/Section";
import { BetaBand } from "@/components/BetaBand";
import { ContactBand } from "@/components/ContactBand";
import { Wordmark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { OutputViews } from "@/components/OutputViews";
import { HeroGalley } from "@/components/HeroGalley";
import { RiseText } from "@/components/RiseText";
import { ProcessFlow } from "@/components/ProcessFlow";
import { Claim, Endnotes, Galley, type Note } from "@/components/Proof";
import { ResultStats } from "@/components/ResultStats";
import { SourcesMarquee } from "@/components/SourcesMarquee";
import { InstantScoutSandbox } from "@/components/InstantScoutSandbox";
import { ScoutEngineBento } from "@/components/ScoutEngineBento";
import { LiquidMetalLogo } from "@/components/LiquidMetalLogo";
import { AmbientFluidMesh } from "@/components/AmbientFluidMesh";
import { MagneticCTAButton } from "@/components/MagneticCTAButton";
import { PersonaLensBar } from "@/components/PersonaLensBar";
import { VerificationTraceScrubber } from "@/components/VerificationTraceScrubber";
import { LINKEDIN_URL, routes } from "@/lib/site";
import { BG, GRAPHITE, INK, INK_2, SEAGLASS, bg, ink } from "@/lib/tokens";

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

/** Which field of a bought-list row the checker queried. */
type Queried = "title" | "person" | "row";

/**
 * The problem, shown rather than argued: a bought list as it arrives, run past
 * the checker, who queries every row in red. Illustrative. The companies are
 * the invented ones from the engine's offline fixtures and the people are
 * invented too; no real list, vendor or person is depicted.
 */
const BOUGHT_LIST: { company: string; person: string; title: string; queried: Queried; note: Note }[] = [
  {
    company: "Hallsta Verkstad AB",
    person: "Anders Lindqvist",
    title: "Head of purchasing",
    queried: "title",
    note: { n: 1, kind: "cut", verdict: "No source.", src: "Nothing public backs the title." },
  },
  {
    company: "Östgöta Gjuteri AB",
    person: "Maria Holm",
    title: "Marketing manager",
    queried: "title",
    note: { n: 2, kind: "cut", verdict: "Title dated 2022.", src: "Nothing since." },
  },
  {
    company: "Småland Plast AB",
    person: "Per Nyström",
    title: "CEO",
    queried: "person",
    note: { n: 3, kind: "cut", verdict: "Left the company?", src: "Not on the team page." },
  },
  {
    company: "Ostgota Gjuteri AB",
    person: "M. Holm",
    title: "Marketing mgr",
    queried: "row",
    note: { n: 4, kind: "cut", verdict: "Duplicate.", src: "Row two again, spelled differently." },
  },
];

/** When each query lands once the list scrolls into view, in ms. */
const QUERY_AT = (i: number) => 250 + i * 520;

/* ── type roles for this page ─────────────────────────────────────────── */

/** A section heading: Literata at the h2 role. */
const H2: CSSProperties = {
  fontSize: "var(--text-h2)",
  fontWeight: 540,
  lineHeight: 1.06,
  letterSpacing: "-0.022em",
  maxWidth: "20em",
  margin: "0 0 clamp(22px, 2.4vw, 32px)",
};

/** Prose that opens a section: the Literata lede, stepped back to ink 2. */
const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: INK_2,
  maxWidth: "62ch",
  margin: 0,
};

/** A pull line or coda: one thought set large, all of it in ink. */
const PULL: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(28px, 3.1vw, 42px)",
  fontWeight: 480,
  lineHeight: 1.2,
  letterSpacing: "-0.018em",
  color: INK,
  maxWidth: "26ch",
  margin: "clamp(64px, 8vw, 112px) 0 0",
  textWrap: "balance",
};

/** A figure's label, in the checker's voice. Every figure with numbers has one. */
const CAPTION: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-micro)",
  lineHeight: 1.4,
  color: GRAPHITE,
};

/**
 * One line of the bought list's CSV export. Mono because these are raw CSV
 * cells. Each line is tall enough for its margin query to sit beside it, and
 * spans the full text column so the query floats into the margin.
 */
const CSV_LINE: CSSProperties = {
  fontFamily: "var(--font-mono)",
  fontSize: 14,
  lineHeight: 1.7,
  color: INK,
  margin: 0,
  padding: "16px 0",
  borderBottom: `1px solid ${ink(0.12)}`,
  overflowWrap: "break-word",
};


function BoughtListLine({ row, delay }: { row: (typeof BOUGHT_LIST)[number]; delay: number }) {
  const { company, person, title, queried, note } = row;
  const query = (text: string) => (
    <Claim note={note} delay={delay}>
      {text}
    </Claim>
  );
  return (
    <p style={CSV_LINE}>
      {queried === "row" ? (
        query(`${company},${person},${title}`)
      ) : (
        <>
          {company},{queried === "person" ? query(person) : person},
          {queried === "title" ? query(title) : title}
        </>
      )}
    </p>
  );
}

export default function HomePage() {
  return (
    <>
      {/* ── Hero: Modern Premium Layout with 3D Liquid Metal Centerpiece ── */}
      <section id="top" aria-label="Hero" style={{ color: INK, position: "relative", overflow: "hidden" }}>
        {/* Living Ambient Fluid Mesh Shader Canvas */}
        <AmbientFluidMesh opacity={0.16} />

        {/* Soft Ambient Mesh Background (ShaderGradient style) */}
        <div
          className="ambient-orb"
          style={{
            top: "-15%",
            right: "5%",
            width: "550px",
            height: "550px",
            background: "radial-gradient(circle, rgba(96, 192, 171, 0.22) 0%, rgba(216, 240, 236, 0.12) 40%, transparent 70%)",
          }}
        />
        <div
          className="ambient-orb"
          style={{
            bottom: "5%",
            left: "-10%",
            width: "600px",
            height: "600px",
            background: "radial-gradient(circle, rgba(26, 80, 72, 0.12) 0%, rgba(58, 136, 120, 0.08) 50%, transparent 70%)",
          }}
        />

        <div
          style={{
            maxWidth: "var(--page-max)",
            margin: "0 auto",
            padding: "clamp(36px, 5vw, 68px) var(--page-pad) clamp(64px, 8vw, 112px)",
            position: "relative",
            zIndex: 1,
          }}
        >
          {/* Top Pill Badge */}
          <div style={{ marginBottom: 24 }}>
            <div className="badge-live">
              <span className="badge-live-pip" />
              <span>Autonomous Lead Scout Engine • Public Beta</span>
            </div>
          </div>

          {/* Dual Column Layout: Pitch & CTA on Left, Giant 3D Liquid Metal Logo on Right */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 460px), 1fr))",
              gap: "clamp(32px, 5vw, 64px)",
              alignItems: "center",
            }}
          >
            <div>
              <h1
                style={{
                  fontSize: "var(--text-display)",
                  fontWeight: 540,
                  lineHeight: 0.98,
                  letterSpacing: "-0.032em",
                  margin: "0 0 clamp(20px, 2.4vw, 32px)",
                }}
              >
                <RiseText>Every seller deserves a scout.</RiseText>
              </h1>

              <p
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "var(--text-lede)",
                  lineHeight: 1.55,
                  color: "var(--color-ink-2)",
                  margin: "0 0 32px",
                  maxWidth: "52ch",
                }}
              >
                Phiuto searches public company registries, filings, job ads, and the open web for
                the exact companies that need what you sell — and delivers the role to reach, the
                reason to call, and the verifiable evidence behind both.
              </p>

              {/* Call to action button group */}
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, marginBottom: 36 }}>
                <MagneticCTAButton href={LINKEDIN_URL}>
                  <span>Book Strategy Call</span>
                  <span aria-hidden="true">→</span>
                </MagneticCTAButton>
                <Link href={routes.product} className="btn-warm-chrome">
                  <span>Explore System</span>
                </Link>
              </div>

              {/* Verified Trust Strip */}
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: "16px 24px",
                  paddingTop: 20,
                  borderTop: "1px solid rgba(26, 80, 72, 0.12)",
                  fontSize: 13.5,
                  color: "var(--color-graphite)",
                  fontFamily: "var(--font-sans)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ color: SEAGLASS, fontWeight: 700 }}>✓</span> 100% public sources cited
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ color: SEAGLASS, fontWeight: 700 }}>✓</span> Zero hallucinated contacts
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ color: SEAGLASS, fontWeight: 700 }}>✓</span> Nordic registers & open web
                </div>
              </div>
            </div>

            {/* Right: 3D Molten Metal Logo Centerpiece */}
            <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: 440 }}>
              <LiquidMetalLogo size={440} />
            </div>
          </div>

          {/* Interactive Instant Scout Sandbox */}
          <div style={{ marginTop: "clamp(48px, 6vw, 84px)" }}>
            <InstantScoutSandbox />
          </div>

          {/* Dynamic Multi-Persona Consensus Lens Switcher */}
          <div style={{ marginTop: "clamp(36px, 5vw, 64px)" }}>
            <PersonaLensBar />
          </div>
        </div>
      </section>

      <SourcesMarquee />

      {/* ── The problem: a bought list, queried ────────────────────────── */}
      <Section id="problem" label="Problem" rule={false}>
        <h2 style={H2}>Sellers spend their week finding people instead of talking to them.</h2>
        <div style={{ display: "grid", gap: "0.9em", maxWidth: "62ch" }}>
          <p style={LEDE}>
            A B2B seller at a small company does the work before the conversation by hand: decide
            who to target, build the list, find the actual person, check they are still relevant,
            read enough to open well.
          </p>
          <p style={LEDE}>
            The tools that exist assume the seller already knows the answer. Databases sell a
            filter. Workflow builders need someone to wire them up. Outreach tools send more
            messages to the same bad list.
          </p>
        </div>

        <Galley play="scroll" style={{ marginTop: "clamp(48px, 6vw, 80px)" }}>
          <figure style={{ margin: 0 }}>
            <figcaption style={{ ...CAPTION, margin: "0 0 12px" }}>
              <span style={{ fontWeight: 650 }}>Illustrative.</span> A typical bought list, before
              anyone checked it.
            </figcaption>
            <p style={{ ...CSV_LINE, color: GRAPHITE, borderTop: `1px solid ${ink(0.28)}`, borderBottom: `1px solid ${ink(0.28)}` }}>
              company,person,title
            </p>
            {BOUGHT_LIST.map((row, i) => (
              <BoughtListLine key={row.company} row={row} delay={QUERY_AT(i)} />
            ))}
          </figure>
          <Endnotes notes={BOUGHT_LIST.map((row) => row.note)} label="The checker's queries" />
        </Galley>

        <div style={{ margin: "clamp(36px, 5vw, 64px) 0 0" }}>
          <p style={{ ...CAPTION, margin: "0 0 16px" }}>
            <span style={{ fontWeight: 650 }}>The contrast:</span> What a verified lead delivered by the scout looks like.
          </p>
          <HeroGalley />
        </div>

        {/* Live Autonomous Verification Telemetry Scrubber */}
        <div style={{ margin: "clamp(32px, 4.5vw, 56px) 0 0" }}>
          <VerificationTraceScrubber />
        </div>

        <p style={PULL}>The list is the problem. Everyone else is selling a faster way to send to it.</p>
      </Section>

      {/* ── How it works ───────────────────────────────────────────────── */}
      <Section id="how" label="How it works">
        <h2 style={H2}>Brief the scout. Watch it work. Work the pipeline.</h2>
        <p style={LEDE}>Three steps. Nothing runs out of sight.</p>

        <div style={{ margin: "clamp(32px, 4vw, 52px) 0 0" }}>
          <ProcessFlow />
        </div>

        <ScoutEngineBento />

        <p
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-ui)",
            lineHeight: 1.55,
            color: INK_2,
            maxWidth: "72ch",
            margin: "28px 0 0",
          }}
        >
          The whole sequence — how the plan is chosen, what the agents actually do, and where the
          data comes from — is on{" "}
          <Link href={routes.product} style={{ color: INK }}>
            the product page
          </Link>
          .
        </p>
      </Section>

      {/* ── What you get ───────────────────────────────────────────────── */}
      <Section id="results" label="What you get">
        <h2 style={H2}>One website in. A week of calls out.</h2>
        <p style={{ ...LEDE, margin: "0 0 clamp(48px, 5.5vw, 72px)" }}>
          What the €0 demo run above hands back: qualified leads gathered over free public routes —
          the company, the role that owns the problem, the signal that makes now the moment, and
          the evidence behind each one. Plus an honest account of the ones we could not complete.
        </p>

        <ResultStats />

        <div style={{ marginTop: "clamp(56px, 7vw, 96px)" }}>
          <OutputViews />
        </div>

        <p style={PULL}>A lead is not a row. If we can&#39;t verify it, we say so.</p>
      </Section>

      <BetaBand />

      <ContactBand>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "16px 32px",
            marginTop: "clamp(72px, 9vw, 120px)",
            paddingTop: 24,
            borderTop: `1px solid ${bg(0.2)}`,
          }}
        >
          <p
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(19px, 1.6vw, 22px)",
              lineHeight: 1.4,
              letterSpacing: "-0.008em",
              color: BG,
              margin: 0,
            }}
          >
            Every seller deserves a scout. Here&#39;s yours.
          </p>
          <Wordmark color={BG} />
        </div>
      </ContactBand>

      <NextPageLink href={routes.product} label="The product" />
    </>
  );
}
