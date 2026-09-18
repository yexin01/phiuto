import { Section } from "@/components/Section";
import { ACCENT, BG, bg } from "@/lib/tokens";
import { CONTACT_LABEL, LINKEDIN_URL } from "@/lib/site";

/**
 * The red poster field that closes both pages.
 *
 * It was written once and pasted twice — the two copies were byte-identical, so
 * a wording change had to be made in both files or the pages would disagree
 * about what the company asks for. The site has exactly one call to action, so
 * it gets exactly one component.
 *
 * `children` renders inside the same Section, after the CTA row: the home page
 * closes with a sign-off there, the product page ends at the CTA.
 */
export function ContactBand({ children }: { children?: React.ReactNode }) {
  return (
    <Section
      id="contact"
      label="Get in touch"
      rule={false}
      background={ACCENT}
      color={BG}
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
        Tell us what you sell and who you sell to.
      </h2>
      <p
        data-reveal="2"
        style={{
          fontSize: 20,
          lineHeight: 1.5,
          margin: "0 0 44px",
          maxWidth: 640,
          color: bg(0.85),
        }}
      >
        We are early, and working with a small number of teams first — B2B sales, GTM and revenue
        teams, agencies, founder-led sales.
      </p>
      <div
        data-reveal="3"
        style={{ display: "flex", flexWrap: "wrap", gap: 16, alignItems: "center" }}
      >
        <a
          href={LINKEDIN_URL}
          target="_blank"
          rel="noopener"
          className="btn btn-ink"
          style={{ fontSize: 16, padding: "15px 28px" }}
        >
          {CONTACT_LABEL}
        </a>
        <span style={{ fontSize: 15, color: bg(0.8) }}>
          Message the founder on LinkedIn. We build the first search with you.
        </span>
      </div>
      {children}
    </Section>
  );
}
