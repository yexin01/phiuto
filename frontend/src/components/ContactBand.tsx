import type { CSSProperties, ReactNode } from "react";
import Link from "next/link";

import { Section } from "@/components/Section";
import { BG, INK, PENCIL_ON_INK, bg } from "@/lib/tokens";
import { SCOUT_OPEN } from "@/app/scout/live";
import { CONTACT_LABEL, LINKEDIN_URL, routes } from "@/lib/site";

/**
 * The page's one dense ink band, and the site's one call to action.
 *
 * Paper type on an ink field: the heading set in Literata at page-title
 * scale, the terms of the offer beneath it, and the LinkedIn button in paper.
 * Secondary text holds at bg(0.72) or higher, so it clears AA on ink.
 *
 * The band re-scopes `--color-pencil` to the on-ink pencil: the global focus
 * ring is drawn in the pencil, and the ordinary pencil is too dark to see on
 * ink. Anything pencil inside the band therefore stays legible.
 *
 * It was written once and pasted twice — the two copies were byte-identical, so
 * a wording change had to be made in both files or the pages would disagree
 * about what the company asks for. The site has exactly one call to action, so
 * it gets exactly one component.
 *
 * `children` renders inside the same Section, after the CTA row: the home page
 * closes with a sign-off there, the product page ends at the CTA.
 */
export function ContactBand({ children }: { children?: ReactNode }) {
  return (
    <Section
      id="contact"
      label="Get in touch"
      rule={false}
      background={INK}
      color={BG}
      padding="clamp(80px, 9.5vw, 136px) var(--page-pad)"
      style={{ ["--color-pencil" as string]: PENCIL_ON_INK } as CSSProperties}
    >
      <h2
        style={{
          fontSize: "var(--text-h1)",
          fontWeight: 520,
          lineHeight: 1.04,
          letterSpacing: "-0.026em",
          maxWidth: "15em",
          margin: "0 0 clamp(20px, 2.2vw, 28px)",
          color: BG,
        }}
      >
        Tell us what you sell and who you sell to.
      </h2>
      <p
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: "var(--text-lede)",
          lineHeight: 1.55,
          maxWidth: "52ch",
          margin: "0 0 clamp(32px, 3.6vw, 48px)",
          color: bg(0.8),
        }}
      >
        We are early, and working with a small number of teams first — B2B sales, GTM and revenue
        teams, agencies, founder-led sales.
      </p>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "14px 20px" }}>
        <a
          href={LINKEDIN_URL}
          target="_blank"
          rel="noopener"
          className="btn-warm-chrome"
          style={{ minHeight: 48, padding: "0 28px", fontSize: 15 }}
        >
          {CONTACT_LABEL}
        </a>
        <Link
          href={routes.scout}
          style={{
            minHeight: 48,
            padding: "0 24px",
            fontSize: 15,
            fontWeight: 600,
            fontFamily: "var(--font-sans)",
            color: "#ffffff",
            borderRadius: 9999,
            border: "1px solid rgba(96, 192, 171, 0.35)",
            background: "rgba(58, 136, 120, 0.25)",
            backdropFilter: "blur(12px)",
            WebkitBackdropFilter: "blur(12px)",
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            textDecoration: "none",
            transition: "all 200ms ease",
          }}
        >
          {SCOUT_OPEN ? "Try the scout" : "The scout: opening soon"}
        </Link>
        <span
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-ui)",
            lineHeight: 1.5,
            color: bg(0.74),
            maxWidth: "44ch",
          }}
        >
          Message the founder on LinkedIn. We build the first search with you. That search can go
          further than a public scout.
        </span>
      </div>
      {children}
    </Section>
  );
}
