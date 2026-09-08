import type { Metadata } from "next";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { LogoMark } from "@/components/Logo";
import { NextPageLink } from "@/components/NextPageLink";
import { CTA_LABEL, LINKEDIN_URL, routes, pageMetadata } from "@/lib/site";
import styles from "./page.module.css";

const ACCENT = "#ec3013";
const INK = "#201e1d";

export const metadata: Metadata = pageMetadata({
  title: "Company",
  description:
    "Make the world\u2019s data reachable — by people and by the agents working for them. Who we serve first, how we operate, and where a goal-driven search engine goes next.",
  path: "/company",
});

/** Segment order. The engine is general; the go-to-market is deliberately not. */
const EXPANSION = [
  {
    region: "Founder-led sales",
    note: "now — the seat with no installed base, and therefore no incumbent",
    live: true,
  },
  { region: "Small B2B teams", note: "next — the same brief, shared, and written into a CRM", live: false },
  { region: "Agencies", note: "then — per-client isolation and reporting", live: false },
  { region: "Everyone who follows up", note: "recruiting, partnerships, capital — the same primitives", live: false },
];

/** What gets stacked on the monitor. Weight tracks how near each one is. */
const MODULES: {
  name: string;
  status: string;
  border: string;
  color?: string;
  statusColor: string;
}[] = [
  {
    name: "Sales leads",
    status: "First — the one we are building",
    border: `2px solid ${ACCENT}`,
    statusColor: ACCENT,
  },
  {
    name: "Job-change tracking on your own CRM",
    status: "Next — the same diff, pointed at your contacts",
    border: "1px solid rgba(32,30,29,0.5)",
    statusColor: "rgba(32,30,29,0.6)",
  },
  {
    name: "Partner and channel sourcing",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Recruiting",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Local and offline SMB",
    status: "Later — needs its own sourcing design",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
  {
    name: "Investor and capital sourcing",
    status: "Later",
    border: "1px solid rgba(32,30,29,0.3)",
    color: "rgba(32,30,29,0.6)",
    statusColor: "rgba(32,30,29,0.45)",
  },
];

const PRINCIPLES = [
  {
    title: "The brief is the contract",
    body: "Every request becomes an editable object with named criteria before any work happens. If we cannot state who you are looking for in a sentence you would sign, we have not started yet.",
  },
  {
    title: "A state, not a checkmark",
    body: "We report what we know, what we could not determine, and how sure we are. An address that cannot be verified says so. Uncertainty is an output, not an omission.",
  },
  {
    title: "Provenance always",
    body: "Every field traces to a source, a collection method and a time. Not because it is tidy, but because your buyer’s lawyer will eventually ask, and because a regulator once fined a company for using leads whose origin it could not evidence.",
  },
  {
    title: "The method before the number",
    body: "This category is full of vendors publishing self-run studies in which they beat their main competitor by fifty points. When we have numbers, we will publish how we got them first — including the parts that look bad.",
  },
];

const VISION_ROWS = [
  { subject: "The internet", predicate: "made information accessible." },
  { subject: "Google", predicate: "made it discoverable." },
  { subject: "The CRM", predicate: "made the customers you already have legible." },
  { subject: "Nobody", predicate: "did that for the ones you have not met yet." },
];

type ContactCard = {
  title: string;
  body: string;
  href: string;
  cta: string;
  external?: boolean;
  accent?: boolean;
};

const CONTACT_CARDS: ContactCard[] = [
  {
    title: "Selling something to other businesses",
    body: "Bring us a paragraph about who buys from you. We build the first brief by hand and send it back.",
    href: routes.waitlist,
    cta: `${CTA_LABEL} →`,
    accent: true,
  },
  {
    title: "Investors",
    body: "Early stage, in active development, no revenue. Market and competitive analysis on the investors page; deck and memoranda on request.",
    href: routes.investors,
    cta: "See the analysis →",
  },
  {
    title: "Everyone else",
    body: "Press, partnerships, or you just think the problem is interesting — reach the founder directly.",
    href: LINKEDIN_URL,
    external: true,
    cta: "Get in touch on LinkedIn →",
  },
];

const H2: React.CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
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
            maxWidth: 980,
          }}
        >
          Finding your next customer should not start with a stale database.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 780,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          That is the mission. The engine underneath is a goal-driven search — it goes out and
          establishes what has to be true rather than reading it off a stored row. This page is who
          we serve first, how we operate, and where it goes next.
        </p>
      </Section>

      {/* ── Who it's for ───────────────────────────────────────────────── */}
      <Section id="start" label="Who it's for">
        <Kicker>Who it’s for</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          The seat with no installed base.
        </h2>
        <div
          data-cols
          data-reveal="2"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 72,
            alignItems: "start",
            margin: "0 0 40px",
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
              Everything that keeps watching your buyers for you is priced for companies that
              already have ten thousand contacts in a CRM. Below that line there is nothing — not a
              cheaper tier, nothing at all — because those products work by diffing an installed
              base, and a company selling its first ten deals does not have one.
            </p>
            <p style={{ fontSize: 19, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.8)" }}>
              That is not a smaller version of the enterprise customer. It is a different product:
              the tracked set has to be manufactured rather than imported. Building it is the whole
              company.
            </p>
          </div>
          <div>
            <p
              style={{
                fontSize: 19,
                lineHeight: 1.55,
                margin: "0 0 20px",
                color: "rgba(32,30,29,0.8)",
              }}
            >
              <b style={{ fontWeight: 800, color: INK }}>Why this one:</b> the entry price the
              incumbents defend is two orders of magnitude above ours, the capability they gate is
              tractable once the schema is right, and the excluded segment is documented in a
              competitor’s own published guidance.
            </p>
            <Link
              href={routes.useCases}
              className="btn btn-ink-outline"
              style={{ gap: 10, fontSize: 16, padding: "12px 22px" }}
            >
              The five seats, and which two we build for →
            </Link>
          </div>
        </div>
      </Section>

      {/* ── Where it goes ──────────────────────────────────────────────── */}
      <Section id="growth" label="Where it goes">
        <Kicker>Where it goes</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          One engine. One segment at a time.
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
          A monitored set of people and companies, with per-field provenance and a diff on every
          run, is not a sales primitive. It is the primitive under anything where you have to follow
          up with someone over time. But go-to-market is not the same as architecture, so:
        </p>

        <div
          data-cols
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 64,
            alignItems: "start",
          }}
        >
          <div>
            <div
              style={{
                fontSize: 13,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.5)",
                margin: "0 0 12px",
              }}
            >
              Segments, in order
            </div>
            {EXPANSION.map((e, i) => (
              <div
                key={e.region}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(140px,1fr) 1.4fr",
                  gap: 20,
                  alignItems: "baseline",
                  padding: "15px 0",
                  borderTop:
                    i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                  ...(i === EXPANSION.length - 1
                    ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                    : null),
                }}
              >
                <span
                  style={{
                    fontSize: 17,
                    fontWeight: 800,
                    ...(e.live ? { color: ACCENT } : null),
                  }}
                >
                  {e.region}
                </span>
                <span style={{ fontSize: 15, color: "rgba(32,30,29,0.6)" }}>{e.note}</span>
              </div>
            ))}
          </div>

          <div>
            <div
              style={{
                fontSize: 13,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.5)",
                margin: "0 0 12px",
              }}
            >
              What stacks on the monitor
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {MODULES.map((m) => (
                <div
                  key={m.name}
                  style={{
                    border: m.border,
                    padding: "13px 18px",
                    display: "flex",
                    alignItems: "baseline",
                    justifyContent: "space-between",
                    gap: "8px 20px",
                    flexWrap: "wrap",
                  }}
                >
                  <span
                    style={{
                      fontSize: 15.5,
                      fontWeight: 800,
                      letterSpacing: "0.04em",
                      textTransform: "uppercase",
                      ...(m.color ? { color: m.color } : null),
                    }}
                  >
                    {m.name}
                  </span>
                  <span style={{ fontSize: 13.5, color: m.statusColor }}>{m.status}</span>
                </div>
              ))}
            </div>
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
          <span style={{ color: ACCENT }}>In order, not at once.</span> The machinery carries over;
          the go-to-market does not — one seat until it is won, and the rest is upside rather than a
          launch promise.
        </p>
      </Section>

      {/* ── How we operate ─────────────────────────────────────────────── */}
      <Section id="principles" label="How we operate">
        <Kicker>How we operate</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 56px", maxWidth: 840 }}>
          Built to be trusted with the list you sell from.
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
            maxWidth: 900,
          }}
        >
          <span style={{ color: ACCENT }}>Failing honestly beats succeeding vaguely.</span> “We
          could not find an address for these nineteen, and here is why” is a better product than a
          full-looking column that quietly bounces.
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
          <div>
            {VISION_ROWS.map((v, i) => (
              <div
                key={v.subject}
                data-stack-sm
                style={{
                  display: "grid",
                  gridTemplateColumns: "minmax(120px,180px) 1fr",
                  gap: 20,
                  alignItems: "baseline",
                  padding: "16px 0",
                  borderTop:
                    i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                  ...(i === VISION_ROWS.length - 1
                    ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                    : null),
                }}
              >
                <span
                  style={{
                    fontSize: 20,
                    fontWeight: 800,
                    ...(i === VISION_ROWS.length - 1 ? { color: ACCENT } : null),
                  }}
                >
                  {v.subject}
                </span>
                <span style={{ fontSize: 18, color: "rgba(32,30,29,0.72)" }}>{v.predicate}</span>
              </div>
            ))}
          </div>
          <div>
            <p
              style={{
                fontSize: 26,
                fontWeight: 800,
                letterSpacing: "-0.01em",
                lineHeight: 1.3,
                margin: "0 0 20px",
              }}
            >
              Every company has a list of people it should be talking to, and no way to keep it
              true.
            </p>
            <p style={{ fontSize: 18, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.75)" }}>
              The record of who they are, where they went and why today is the day — kept current,
              with its sources attached. Start with the smallest teams, because they are the ones
              nobody built it for.
            </p>
          </div>
        </div>
      </Section>

      {/* ── Contact ────────────────────────────────────────────────────── */}
      <Section id="contact" label="Contact">
        <Kicker>Contact</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 48px", maxWidth: 820 }}>
          Three doors.
        </h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit,minmax(min(280px,100%),1fr))",
            gap: 24,
          }}
        >
          {CONTACT_CARDS.map((c) => (
            <div key={c.title} data-reveal="auto">
              <div
                className={styles.card}
                style={{
                  background: c.accent ? "#fff2ef" : "#eae9e9",
                  border: c.accent ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.35)",
                  padding: "28px 24px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                  height: "100%",
                  alignItems: "flex-start",
                }}
              >
                <div style={{ fontSize: 18, fontWeight: 800, lineHeight: 1.25 }}>{c.title}</div>
                <div
                  style={{
                    fontSize: 15.5,
                    lineHeight: 1.5,
                    color: "rgba(32,30,29,0.72)",
                    flex: 1,
                  }}
                >
                  {c.body}
                </div>
                {c.external ? (
                  <a
                    href={c.href}
                    target="_blank"
                    rel="noopener"
                    className="link-accent-hover"
                    style={{ fontSize: 15.5, fontWeight: 800, color: INK }}
                  >
                    {c.cta}
                  </a>
                ) : (
                  <Link
                    href={c.href}
                    className="link-accent-hover"
                    style={{ fontSize: 15.5, fontWeight: 800, color: INK }}
                  >
                    {c.cta}
                  </Link>
                )}
              </div>
            </div>
          ))}
        </div>

        <div style={{ height: 2, background: "rgba(32,30,29,0.4)", margin: "64px 0 24px" }} />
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
            A list is a photograph of something that is moving. Ours keeps up.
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
            <LogoMark ink={INK} accent={ACCENT} />
            <span>PHIUTO</span>
          </span>
        </div>
      </Section>

      <NextPageLink href={routes.investors} label="Investors" />
    </>
  );
}
