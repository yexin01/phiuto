import type { Metadata } from "next";
import { Kicker, Section } from "@/components/Section";
import { WaitlistForm } from "@/components/WaitlistForm";
import { LINKEDIN_URL, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";

export const metadata: Metadata = pageMetadata({
  title: "Design partners",
  description:
    "We are onboarding 3–5 small sales teams in Sweden — B2B sales, GTM teams, agencies, founder-led sales. You bring a target you keep having to find; we run the search with you until the leads are ones you would actually call.",
  path: "/waitlist",
});

/** The engagement, in the order a design partner lives it. */
const NEXT_STEPS = [
  {
    n: "01",
    text: "The scouting interview: what you sell, who buys, who blocks, who you lose to — and what “done” means.",
  },
  {
    n: "02",
    text: "We run the search repeatedly; you mark which leads you would contact, and what happened when you did.",
  },
  {
    n: "03",
    text: "It earns its place — subscription plus per-goal usage, cost and expected yield shown before anything runs.",
  },
];

export default function WaitlistPage() {
  return (
    // A single band, no top rule and a shorter lead-in than the standard
    // section: this page opens the site rather than continuing it.
    <Section
      label="Waitlist"
      rule={false}
      padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(64px,9vw,110px)"
    >
      <Kicker>Design partners — small sales teams, Sweden</Kicker>
      <h1
        data-reveal="1"
        style={{
          fontSize: "clamp(38px,5vw,64px)",
          fontWeight: 800,
          letterSpacing: "-0.025em",
          lineHeight: 1.03,
          margin: "0 0 20px",
          maxWidth: 900,
        }}
      >
        Tell us what you sell, and who you sell to.
      </h1>
      <p
        data-reveal="2"
        style={{
          fontSize: 19,
          lineHeight: 1.55,
          margin: 0,
          maxWidth: 740,
          color: "rgba(32,30,29,0.75)",
        }}
      >
        We are onboarding 3–5 small sales teams in Sweden — B2B sales, GTM teams, agencies,
        founder-led sales. You bring a target you keep having to find; we run the search with you
        until the leads are ones you would actually call — and stay for what happens next.
      </p>

      <div
        data-cols
        data-reveal="3"
        style={{
          display: "grid",
          gridTemplateColumns: "3fr 2fr",
          gap: 64,
          marginTop: 56,
          alignItems: "start",
        }}
      >
        <div>
          <WaitlistForm />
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
            What happens next
          </div>
          {NEXT_STEPS.map((s, i) => (
            <div
              key={s.n}
              style={{
                display: "flex",
                gap: 16,
                alignItems: "baseline",
                padding: "16px 0",
                borderTop: "1px solid rgba(32,30,29,0.25)",
                ...(i === NEXT_STEPS.length - 1
                  ? { borderBottom: "1px solid rgba(32,30,29,0.25)" }
                  : null),
              }}
            >
              <span style={{ fontSize: 13, fontWeight: 800, color: ACCENT }}>{s.n}</span>
              <span style={{ fontSize: 16, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>
                {s.text}
              </span>
            </div>
          ))}

          {/* The form is the slow path; the founder's inbox is the fast one. */}
          <div
            style={{
              border: `2px solid ${ACCENT}`,
              background: "#fff2ef",
              padding: "22px 24px",
              margin: "28px 0 0",
              display: "flex",
              flexDirection: "column",
              gap: 10,
              alignItems: "flex-start",
            }}
          >
            <div style={{ fontSize: 16, fontWeight: 800 }}>The fastest way to reach us</div>
            <p
              style={{
                fontSize: 15,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.72)",
                margin: 0,
              }}
            >
              We’re in active development — a direct message beats any form. We reply to every
              message.
            </p>
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              className="btn btn-accent-hover"
              style={{ gap: 10, fontSize: 15, padding: "12px 20px" }}
            >
              <span
                aria-hidden="true"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  width: 20,
                  height: 20,
                  background: "#f3f2f2",
                  color: "#201e1d",
                  fontSize: 12,
                  fontWeight: 800,
                }}
              >
                in
              </span>
              Get in touch on LinkedIn
            </a>
          </div>
          <p
            style={{
              fontSize: 15,
              lineHeight: 1.5,
              margin: "18px 0 0",
              color: "rgba(32,30,29,0.62)",
            }}
          >
            Investors — the deck is available on request.
          </p>
        </div>
      </div>
    </Section>
  );
}
