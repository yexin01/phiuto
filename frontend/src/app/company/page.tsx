import type { Metadata } from "next";
import type { CSSProperties } from "react";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { LogoMark } from "@/components/Logo";
import { CTA_LABEL, LINKEDIN_URL, routes, pageMetadata } from "@/lib/site";
import styles from "./page.module.css";

const ACCENT = "#ec3013";
const INK = "#201e1d";

export const metadata: Metadata = pageMetadata({
  title: "Company",
  description:
    "Give every seller a scout — one that understands their business, knows where to look, finds the right person, checks the facts, and remembers what worked. Who we serve first, how we operate, and where it goes.",
  path: "/company",
});

/** Expansion order. The engine does not change; the source ecosystem does. */
const GEO: { region: string; note: string; first?: boolean }[] = [
  {
    region: "Sweden",
    note: "now — company data is complete, legally clear, and roles are unusually visible",
    first: true,
  },
  {
    region: "Nordics",
    note: "next — where Swedish sellers already sell; a deliberate stress test",
  },
  { region: "Europe", note: "then" },
  {
    region: "Global",
    note: "the architecture doesn't change — the source ecosystem and the person-finding playbook do",
  },
];

/**
 * The products that sit on top of the one engine. Border weight and text colour
 * carry how near each one is — live, next, later.
 */
const MODULES: {
  name: string;
  status: string;
  border: string;
  color?: string;
  statusColor: string;
}[] = [
  {
    name: "Sales scouting",
    status: "Live — the wedge",
    border: `2px solid ${ACCENT}`,
    statusColor: ACCENT,
  },
  {
    name: "Account intelligence",
    status: "Next — same engine, one account",
    border: "1px solid rgba(32,30,29,0.5)",
    statusColor: "rgba(32,30,29,0.6)",
  },
  {
    name: "Partner & channel discovery",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Market mapping",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Team tier",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Recruiting research",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
];

/** How we operate — the four rules the product is held to. */
const PRINCIPLES = [
  {
    title: "The objective is the contract",
    body: "Every search becomes measurable completion criteria before work begins — how many leads, fitting which profile, with what evidence. If we can't state what “done” means, we don't start.",
  },
  {
    title: "Ask, don't assume",
    body: "The scout surfaces every assumption it is making about your offer, target, persona and competitors. Silent guessing is the failure mode we exist to remove.",
  },
  {
    title: "Uncertainty is a first-class output",
    body: "We report confidence, coverage and freshness, and we say which claims about a person remain unverified. A wrong job title loses the call.",
  },
  {
    title: "Respect for the person on the other end",
    body: "Every material claim traces to a source and a retrieval time, and every role is dated. The lead is a person, not a row — public professional information only, erasure on request, nothing sent without you.",
  },
];

/** The argument for the vision, one clause per row. */
const VISION_ROWS = [
  { subject: "The best teams", predicate: "have always had someone who does the research properly." },
  {
    subject: "Almost nobody else",
    predicate: "does — they buy a database and do the thinking themselves.",
  },
  { subject: "Every AI tool", predicate: "in the category automates the sending, not the research." },
  { subject: "We believe", predicate: "the research is the product." },
];

/**
 * The three doors out of this page. Each declares its own link treatment: the
 * two accent links deepen on hover, the ink one turns accent — matching the
 * prototype's per-link `style-hover` rather than one shared rule.
 */
const CONTACT_CARDS: {
  title: string;
  body: string;
  href: string;
  cta: string;
  external?: boolean;
  border: string;
  linkColor: string;
  linkWeight: number;
  linkClass: string;
}[] = [
  {
    title: "Sales teams",
    body: "One to ten people doing the selling, with a search you keep repeating.",
    href: routes.waitlist,
    cta: `${CTA_LABEL} →`,
    border: "1px solid rgba(32,30,29,0.4)",
    linkColor: ACCENT,
    linkWeight: 800,
    linkClass: "link-deep-hover",
  },
  {
    title: "Investors",
    body: "Pre-seed. Positioning, market and competitive framing on the investors page; deck on request.",
    href: routes.investors,
    cta: "See the analysis →",
    border: "1px solid rgba(32,30,29,0.4)",
    linkColor: INK,
    linkWeight: 700,
    linkClass: "link-accent-hover",
  },
  {
    title: "Everyone else",
    body: "Press, partnerships, or you just find the problem interesting — reach the founder directly.",
    href: LINKEDIN_URL,
    external: true,
    cta: "Get in touch on LinkedIn →",
    border: `2px solid ${ACCENT}`,
    linkColor: ACCENT,
    linkWeight: 800,
    linkClass: "link-deep-hover",
  },
];

/** The three section headings share one scale; only the measure differs. */
const H2: CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
};

/** The two "↓" captions that thread the stack diagram together. */
const STACK_ARROW: CSSProperties = {
  fontSize: 14,
  color: "rgba(32,30,29,0.45)",
  padding: "6px 0 6px 18px",
};

export default function CompanyPage() {
  return (
    <>
      {/* ── Company intro ──────────────────────────────────────────────── */}
      <Section
        label="Company intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Company</Kicker>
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
          Give every seller a scout.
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
          One that understands their business, knows where to look, finds the right person, checks
          the facts, and remembers what worked. This page is who we serve first, how we operate, and
          where it goes.
        </p>
      </Section>

      {/* ── Who it's for ───────────────────────────────────────────────── */}
      <Section id="start" label="Who it's for">
        <Kicker>Who it&#39;s for</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 56px" }}>
          Start narrow. Build universal.
        </h2>

        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "3fr 2fr",
            gap: 72,
            alignItems: "start",
          }}
        >
          <div>
            <div
              style={{
                fontSize: 28,
                fontWeight: 800,
                letterSpacing: "-0.01em",
                lineHeight: 1.2,
                margin: "0 0 20px",
              }}
            >
              Built and proven first with small sales teams in Sweden.
            </div>
            <p
              style={{
                fontSize: 18,
                lineHeight: 1.55,
                margin: "0 0 18px",
                color: "rgba(32,30,29,0.8)",
              }}
            >
              One to ten people doing the selling — B2B sales teams, go-to-market and revenue teams,
              agencies and consultancies selling services, and founders selling for themselves.
              Software, services, industrial equipment, materials, consulting. No researcher, no
              sales-ops person, no enterprise data budget: the gap between what they need and what
              they can operate is widest here.
            </p>
            <p style={{ fontSize: 18, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
              <b style={{ fontWeight: 800, color: INK }}>Why start here:</b> our first customers all
              target the same Swedish and Nordic companies, so the registers, the company universe
              and the source behaviour overlap even when their products differ — which is what lets
              the knowledge compound at low volume. Sector-agnostic on purpose: the seller model
              carries the sector, the engine does not, and whether the scouting interview generalises
              is the central product bet.
            </p>
          </div>

          <div style={{ display: "flex", flexDirection: "column" }}>
            <div
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
                margin: "0 0 10px",
              }}
            >
              Geographic expansion — in order
            </div>
            {GEO.map((g, i) => (
              <div
                key={g.region}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: 16,
                  padding: "13px 0",
                  borderTop: "1px solid rgba(32,30,29,0.25)",
                  ...(i === GEO.length - 1
                    ? { borderBottom: "1px solid rgba(32,30,29,0.25)" }
                    : null),
                }}
              >
                <span
                  style={{
                    fontSize: 19,
                    ...(g.first
                      ? { fontWeight: 800, color: ACCENT }
                      : { fontWeight: 600, color: "rgba(32,30,29,0.62)" }),
                  }}
                >
                  {g.region}
                </span>
                <span
                  style={{ fontSize: 14, color: "rgba(32,30,29,0.55)", textAlign: "right" }}
                >
                  {g.note}
                </span>
              </div>
            ))}
            <p
              style={{
                fontSize: 16,
                lineHeight: 1.5,
                margin: "18px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              Same engine. The company half of a lead is verifiable here; the person half is the
              honest challenge, and we measure it before we build on it.
            </p>
          </div>
        </div>

        {/* The footer links straight to #growth, so this label carries the id —
            and its own scroll-margin, since the sheet's rule only covers
            sections. */}
        <div
          id="growth"
          data-reveal="0"
          style={{
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: "rgba(32,30,29,0.55)",
            margin: "72px 0 14px",
            scrollMarginTop: 90,
          }}
        >
          One engine — products on top
        </div>

        <div data-reveal="1" style={{ display: "flex", flexDirection: "column", maxWidth: 1080 }}>
          <div
            style={{
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              color: "rgba(32,30,29,0.4)",
              margin: "0 0 8px",
            }}
          >
            Vertical modules
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))",
              gap: 8,
            }}
          >
            {MODULES.map((m) => (
              <div
                key={m.name}
                style={{
                  border: m.border,
                  padding: "14px 16px",
                  ...(m.color ? { color: m.color } : null),
                }}
              >
                <div style={{ fontSize: 16, fontWeight: 800, margin: "0 0 6px" }}>{m.name}</div>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 800,
                    letterSpacing: "0.1em",
                    textTransform: "uppercase",
                    color: m.statusColor,
                  }}
                >
                  {m.status}
                </span>
              </div>
            ))}
          </div>

          <div style={STACK_ARROW}>built on ↓</div>

          <div
            style={{
              border: `2px solid ${INK}`,
              background: "#eae9e9",
              padding: "16px 22px",
              display: "flex",
              alignItems: "baseline",
              gap: "12px 24px",
              flexWrap: "wrap",
            }}
          >
            <span
              style={{
                fontSize: 16,
                fontWeight: 800,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
              }}
            >
              The engine
            </span>
            <span style={{ fontSize: 15, color: "rgba(32,30,29,0.7)", flex: 1, minWidth: 240 }}>
              goal-driven scouting — understands · plans · executes · verifies · evaluates ·
              re-plans · delivers · follows up · learns
            </span>
          </div>

          <div style={STACK_ARROW}>exposed as ↓</div>

          <div
            style={{
              border: "1px solid rgba(32,30,29,0.5)",
              padding: "14px 22px",
              display: "flex",
              alignItems: "baseline",
              gap: "12px 24px",
              flexWrap: "wrap",
            }}
          >
            <span
              style={{
                fontSize: 15,
                fontWeight: 800,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.7)",
              }}
            >
              Developer API &amp; AI agents
            </span>
            <span style={{ fontSize: 14.5, color: "rgba(32,30,29,0.55)", flex: 1, minWidth: 240 }}>
              eventually, applications and agents call the same engine for goal-driven B2B scouting
              — but not until goals complete unattended
            </span>
          </div>
        </div>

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
          <span style={{ color: ACCENT }}>In order, not at once.</span> The engine is general; the
          company must not be — sales scouting until it&#39;s won, account intelligence next.
          Recruiting-shaped goals are a different legal regime and are refused until they are
          designed properly. The rest is upside, not a launch promise.
        </p>
      </Section>

      {/* ── How we operate ─────────────────────────────────────────────── */}
      <Section id="principles" label="How we operate">
        <Kicker>How we operate</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 56px", maxWidth: 820 }}>
          Built to be trusted with a person&#39;s name.
        </h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(230px,1fr))",
            gap: 24,
          }}
        >
          {PRINCIPLES.map((p) => (
            /* The reveal observer writes inline `transform` and `transition` onto
               every [data-reveal] node, and an inline declaration outranks a
               stylesheet rule — so a hover lift on the same element would lose
               both its offset and its timing. Holding the reveal on a wrapper
               leaves the card free to run the prototype's lift exactly as
               authored: translateY(-5px) over 0.35s cubic-bezier(0.16,1,0.3,1). */
            <div key={p.title} data-reveal="auto">
              <div
                className={styles.card}
                style={{
                  background: "#eae9e9",
                  padding: "28px 24px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 12,
                }}
              >
                <div style={{ fontSize: 18, fontWeight: 800, lineHeight: 1.25 }}>{p.title}</div>
                <div style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.72)" }}>
                  {p.body}
                </div>
              </div>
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
            margin: "56px 0 0",
            maxWidth: 860,
          }}
        >
          <span style={{ color: ACCENT }}>Failing honestly beats succeeding vaguely.</span> “41 of
          50 — 9 fit the company but no decision-maker is publicly identifiable, and here&#39;s what
          it would take” is a better product than a padded list.
        </p>
      </Section>

      {/* ── Vision ─────────────────────────────────────────────────────── */}
      <Section id="vision" label="Vision">
        <Kicker marginBottom={48}>The vision</Kicker>
        <div
          data-cols
          data-reveal="2"
          style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 72, alignItems: "start" }}
        >
          <div style={{ display: "flex", flexDirection: "column" }}>
            {VISION_ROWS.map((v, i) => (
              <div
                key={v.subject}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(110px,180px) 1fr",
                  gap: 20,
                  alignItems: "baseline",
                  padding: "13px 0",
                  borderTop: "1px solid rgba(32,30,29,0.25)",
                  ...(i === VISION_ROWS.length - 1
                    ? { borderBottom: "1px solid rgba(32,30,29,0.25)" }
                    : null),
                }}
              >
                <span style={{ fontSize: 18, fontWeight: 800 }}>{v.subject}</span>
                <span style={{ fontSize: 18, color: "rgba(32,30,29,0.62)" }}>{v.predicate}</span>
              </div>
            ))}
            <div
              style={{
                marginTop: 28,
                display: "flex",
                alignItems: "baseline",
                gap: 16,
                flexWrap: "wrap",
              }}
            >
              <span style={{ fontSize: 16, color: "rgba(32,30,29,0.62)" }}>
                A seller should simply be able to say:
              </span>
              <span style={{ fontSize: 24, fontWeight: 800, color: ACCENT }}>
                “This is what I sell. Find me the people.”
              </span>
            </div>
          </div>

          <div>
            <p style={{ fontSize: 19, margin: "0 0 16px", color: "rgba(32,30,29,0.62)" }}>
              Phiuto works out —
            </p>
            <h2
              data-reveal="1"
              style={{
                fontSize: "clamp(38px,5vw,64px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1.02,
                margin: "0 0 20px",
              }}
            >
              <span data-reveal="auto" style={{ display: "block" }}>
                Who fits.
              </span>
              <span data-reveal="auto" style={{ display: "block" }}>
                Where to look.
              </span>
              <span data-reveal="auto" style={{ display: "block" }}>
                Who the person is.
              </span>
            </h2>
            <p style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>
              Whether it&#39;s true. When the goal is met. What worked.
            </p>
            <p
              style={{
                fontSize: 18,
                lineHeight: 1.5,
                margin: "18px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              In shorthand —{" "}
              <span style={{ fontWeight: 800, color: INK }}>
                a scouting team for every seller.
              </span>
            </p>
          </div>
        </div>
      </Section>

      {/* ── Contact ────────────────────────────────────────────────────── */}
      <Section id="contact" label="Contact">
        <Kicker>Contact</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 48px", maxWidth: 860 }}>
          Talk to us.
        </h2>
        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr 1fr",
            gap: 24,
            maxWidth: 1080,
          }}
        >
          {CONTACT_CARDS.map((c) => {
            const linkStyle: CSSProperties = {
              fontSize: 15,
              fontWeight: c.linkWeight,
              color: c.linkColor,
              textDecoration: "none",
              marginTop: "auto",
            };
            return (
              <div
                key={c.title}
                style={{
                  border: c.border,
                  padding: "26px 24px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                  alignItems: "flex-start",
                }}
              >
                <div style={{ fontSize: 18, fontWeight: 800 }}>{c.title}</div>
                <p
                  style={{
                    fontSize: 15,
                    lineHeight: 1.5,
                    color: "rgba(32,30,29,0.72)",
                    margin: 0,
                  }}
                >
                  {c.body}
                </p>
                {c.external ? (
                  <a
                    href={c.href}
                    target="_blank"
                    rel="noopener"
                    className={c.linkClass}
                    style={linkStyle}
                  >
                    {c.cta}
                  </a>
                ) : (
                  <Link href={c.href} className={c.linkClass} style={linkStyle}>
                    {c.cta}
                  </Link>
                )}
              </div>
            );
          })}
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
            Two minutes — tell us what you sell and who you sell to.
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
    </>
  );
}
