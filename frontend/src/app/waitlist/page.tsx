import type { Metadata } from "next";
import { pageMetadata, LINKEDIN_URL } from "@/lib/site";
import { Kicker, Section } from "@/components/Section";
import { WaitlistForm } from "@/components/WaitlistForm";

const ACCENT = "#ec3013";

export const metadata: Metadata = pageMetadata({
  title: "Design partners",
  description:
    "Tell us who you sell to. We build the first brief by hand and send back a real list of sales leads — companies, the person who decides, and addresses with their states.",
  path: "/waitlist",
});

const NEXT_STEPS = [
  { n: "01", text: "You send one paragraph about who buys from you. That is the whole application." },
  {
    n: "02",
    text: "We build the brief by hand and send back a real list — named companies, the person who decides, and addresses with their states.",
  },
  {
    n: "03",
    text: "You tell us where it is wrong. Right now that is the entire product roadmap, and it is worth more to us than a signature.",
  },
];

export default function WaitlistPage() {
  return (
    // A single band, no top rule and a shorter lead-in than the standard
    // section: this page opens the site rather than continuing it.
    <Section
      label="Design partners"
      rule={false}
      padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(64px,9vw,110px)"
    >
      <Kicker>Design partners — a small number</Kicker>
      <h1
        data-reveal="1"
        style={{
          fontSize: "clamp(38px,5vw,64px)",
          fontWeight: 800,
          letterSpacing: "-0.025em",
          lineHeight: 1.03,
          margin: "0 0 20px",
          maxWidth: 940,
        }}
      >
        Tell us who you sell to. We will build the first brief by hand.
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
        Not a waitlist for a launch email. You write a paragraph; we do the work manually and send
        back a real list you can judge. If it is bad, telling us why is the most useful thing anyone
        can do for this product today.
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

          <div
            style={{
              border: "1px solid rgba(32,30,29,0.35)",
              padding: "20px 22px",
              margin: "28px 0 0",
              display: "flex",
              flexDirection: "column",
              gap: 8,
            }}
          >
            <div style={{ fontSize: 15, fontWeight: 800 }}>What we will not do with it</div>
            <p style={{ fontSize: 14.5, lineHeight: 1.5, color: "rgba(32,30,29,0.72)", margin: 0 }}>
              Your paragraph is used to build your brief and nothing else. We do not add you to a
              database, we do not sell it, and we do not read your mailbox — none of which is true
              of every company in this category.
            </p>
          </div>

          {/* The form is the slow path; the founder's inbox is the fast one. */}
          <div
            style={{
              border: `2px solid ${ACCENT}`,
              background: "#fff2ef",
              padding: "22px 24px",
              margin: "20px 0 0",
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
              We&rsquo;re in active development — a direct message beats any form. We reply to
              every message.
            </p>
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              className="btn btn-accent"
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
