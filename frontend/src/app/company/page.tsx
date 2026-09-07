import type { Metadata } from "next";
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
    "Make the world's data discoverable, accessible and usable. Who Phiuto serves first, how we operate, and where it goes next.",
  path: "/company",
});

/** Rollout order. Sweden is live; the rest are the same engine, more sources. */
const EXPANSION = [
  { region: "Sweden", note: "now — structured, accessible, legally clear sources", live: true },
  { region: "Nordics", note: "next — the same registry family", live: false },
  { region: "Europe", note: "then", live: false },
  { region: "Global", note: "the architecture doesn't change — the sources grow", live: false },
];

/** The vertical modules stacked on the engine — weight tracks how near they are. */
const MODULES: {
  name: string;
  status: string;
  border: string;
  color?: string;
  statusColor: string;
}[] = [
  {
    name: "Procurement",
    status: "Live — the wedge",
    border: `2px solid ${ACCENT}`,
    statusColor: ACCENT,
  },
  {
    name: "Financial intelligence",
    status: "Next — shared source work",
    border: "1px solid rgba(32,30,29,0.5)",
    statusColor: "rgba(32,30,29,0.6)",
  },
  {
    name: "Supply chain",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Compliance",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Market intelligence",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Sales intelligence",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
];

const PRINCIPLES = [
  {
    title: "The objective is the contract",
    body: "Every request becomes measurable completion criteria before work begins. If we can't state what “done” means, we don't start.",
  },
  {
    title: "Ask, don't assume",
    body: "Paid access, credentials and licence decisions are surfaced to you — never spent or breached on your behalf.",
  },
  {
    title: "Uncertainty is a first-class output",
    body: "We report confidence, coverage, freshness and what remains unverified — not a full-looking table that is quietly wrong.",
  },
  {
    title: "Provenance always",
    body: "Every material field traces back to a source, a retrieval time and a transformation history.",
  },
];

const VISION_ROWS = [
  { subject: "The internet", predicate: "made information accessible." },
  { subject: "Google", predicate: "made it discoverable." },
  { subject: "Bloomberg", predicate: "made critical financial information usable." },
  { subject: "The cloud", predicate: "made computing available on demand." },
];

const CONTACT: {
  title: string;
  body: string;
  href: string;
  cta: string;
  border: string;
  linkClass: string;
  linkWeight: number;
  linkColor: string;
  external?: boolean;
}[] = [
  {
    title: "Buyers & sourcing teams",
    body: "A recurring supplier-data problem, in Sweden or the Nordics.",
    href: routes.waitlist,
    cta: "Become a design partner →",
    border: `2px solid ${ACCENT}`,
    linkClass: styles.linkAccent,
    linkWeight: 800,
    linkColor: ACCENT,
  },
  {
    title: "Investors",
    body: "Early stage, in active development. Market and competitive analysis on the investors page; deck and memoranda on request.",
    href: routes.investors,
    cta: "See the analysis →",
    border: "1px solid rgba(32,30,29,0.4)",
    linkClass: "link-accent-hover",
    linkWeight: 700,
    linkColor: INK,
  },
  {
    title: "Everyone else",
    body: "Press, partnerships, or you just find the problem interesting — reach the founder directly.",
    href: LINKEDIN_URL,
    external: true,
    cta: "Get in touch on LinkedIn →",
    border: `2px solid ${ACCENT}`,
    linkClass: "link-deep-hover",
    linkWeight: 800,
    linkColor: ACCENT,
  },
];

/** The connector captions between the three layers of the stack diagram. */
function StackJoin({ children }: { children: string }) {
  return (
    <div style={{ fontSize: 14, color: "rgba(32,30,29,0.45)", padding: "6px 0 6px 18px" }}>
      {children}
    </div>
  );
}

export default function CompanyPage() {
  return (
    <>
      {/* ── Intro ──────────────────────────────────────────────────────── */}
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
          Make the world&apos;s data discoverable, accessible and usable.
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
          That is the mission. This page is who we serve first, how we operate, and where it goes.
        </p>
      </Section>

      {/* ── Who it's for ───────────────────────────────────────────────── */}
      <Section id="start" label="Who it's for">
        <Kicker>Who it&apos;s for</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(34px,4.5vw,54px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 56px",
          }}
        >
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
              Procurement — supplier discovery and qualification. Sweden first.
            </div>
            <p
              style={{
                fontSize: 18,
                lineHeight: 1.55,
                margin: "0 0 18px",
                color: "rgba(32,30,29,0.8)",
              }}
            >
              Buyers need manufacturers that meet technical, certification, financial and
              geographic requirements. The data is fragmented across catalogues, registries,
              certification bodies and filings — and it is needed repeatedly. Today it takes weeks
              of analyst work.
            </p>
            <p style={{ fontSize: 18, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
              <b style={{ fontWeight: 800, color: INK }}>Why this one:</b> the pain is expensive,
              the requirement recurs, verification genuinely matters, and the sources overlap
              heavily within an industry — which is what makes our source knowledge compound.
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
            {EXPANSION.map((e, i) => (
              <div
                key={e.region}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: 16,
                  padding: "13px 0",
                  borderTop: "1px solid rgba(32,30,29,0.25)",
                  ...(i === EXPANSION.length - 1
                    ? { borderBottom: "1px solid rgba(32,30,29,0.25)" }
                    : null),
                }}
              >
                <span
                  style={{
                    fontSize: 19,
                    fontWeight: e.live ? 800 : 600,
                    color: e.live ? ACCENT : "rgba(32,30,29,0.62)",
                  }}
                >
                  {e.region}
                </span>
                <span
                  style={{ fontSize: 14, color: "rgba(32,30,29,0.55)", textAlign: "right" }}
                >
                  {e.note}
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
              Same engine, expanding source ecosystem.
            </p>
          </div>
        </div>

        {/* The stack: modules on the engine, the engine exposed as an API. */}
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
              gridTemplateColumns: "repeat(auto-fit,minmax(min(170px,100%),1fr))",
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

          <StackJoin>built on ↓</StackJoin>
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
            <span
              style={{ fontSize: 15, color: "rgba(32,30,29,0.7)", flex: 1, minWidth: "min(240px,100%)" }}
            >
              goal-driven data acquisition — understands · plans · executes · evaluates · re-plans
              · verifies · delivers
            </span>
          </div>

          <StackJoin>exposed as ↓</StackJoin>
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
            <span
              style={{ fontSize: 14.5, color: "rgba(32,30,29,0.55)", flex: 1, minWidth: "min(240px,100%)" }}
            >
              eventually, applications and agents call the same engine directly — no module needed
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
          go-to-market is not — procurement until it&apos;s won, financial intelligence next, the
          rest is upside rather than a launch promise.
        </p>
      </Section>

      {/* ── How we operate ─────────────────────────────────────────────── */}
      <Section id="principles" label="How we operate">
        <Kicker>How we operate</Kicker>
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
          Built to be trusted with your data problem.
        </h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(230px,100%),1fr))",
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
          <span style={{ color: ACCENT }}>Failing honestly beats succeeding vaguely.</span> “82%
          coverage, here&apos;s what&apos;s missing” is a better product than 100% that&apos;s
          quietly wrong.
        </p>
      </Section>

      {/* ── Vision ─────────────────────────────────────────────────────── */}
      <Section id="vision" label="Vision">
        <Kicker marginBottom={48}>The vision</Kicker>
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
          <div style={{ display: "flex", flexDirection: "column" }}>
            {VISION_ROWS.map((r, i) => (
              <div
                key={r.subject}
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
                <span style={{ fontSize: 18, fontWeight: 800 }}>{r.subject}</span>
                <span style={{ fontSize: 18, color: "rgba(32,30,29,0.62)" }}>{r.predicate}</span>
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
                Eventually an AI agent should simply say:
              </span>
              <span style={{ fontSize: 24, fontWeight: 800, color: ACCENT }}>
                “I need this data.”
              </span>
            </div>
          </div>

          <div>
            <p style={{ fontSize: 19, margin: "0 0 16px", color: "rgba(32,30,29,0.62)" }}>
              Phiuto wants to make the world&apos;s data —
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
                Discoverable.
              </span>
              <span data-reveal="auto" style={{ display: "block" }}>
                Accessible.
              </span>
              <span data-reveal="auto" style={{ display: "block" }}>
                Usable.
              </span>
            </h2>
            <p style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>
              For humans, companies and AI agents.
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
              <span style={{ fontWeight: 800, color: INK }}>“Google + Bloomberg for data.”</span>
            </p>
          </div>
        </div>
      </Section>

      {/* ── Contact ────────────────────────────────────────────────────── */}
      <Section id="contact" label="Contact">
        <Kicker>Contact</Kicker>
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(34px,4.5vw,54px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.06,
            margin: "0 0 48px",
            maxWidth: 860,
          }}
        >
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
          {CONTACT.map((c) => (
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
              {"external" in c && c.external ? (
                <a
                  href={c.href}
                  target="_blank"
                  rel="noopener"
                  className={c.linkClass}
                  style={{
                    fontSize: 15,
                    fontWeight: c.linkWeight,
                    color: c.linkColor,
                    textDecoration: "none",
                    marginTop: "auto",
                  }}
                >
                  {c.cta}
                </a>
              ) : (
                <Link
                  href={c.href}
                  className={c.linkClass}
                  style={{
                    fontSize: 15,
                    fontWeight: c.linkWeight,
                    color: c.linkColor,
                    textDecoration: "none",
                    marginTop: "auto",
                  }}
                >
                  {c.cta}
                </Link>
              )}
            </div>
          ))}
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
    </>
  );
}
