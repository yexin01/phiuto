import type { CSSProperties } from "react";
import Link from "next/link";

import { Section } from "@/components/Section";
import { SCOUT_OPEN } from "@/app/scout/live";
import { routes, scoutActionLabel } from "@/lib/site";
import { GRAPHITE, INK_2, ink } from "@/lib/tokens";

/**
 * The open beta, stated plainly: what anyone can do today, what it does not do yet. One component
 * for both pages, so the two cannot disagree about what the beta is. The claims mirror
 * /scout's own copy and the public-scout decisions (roles only, never a named person; registers
 * in Sweden, Norway and Finland, job ads in Sweden). No first-party numbers, no customers.
 */

const H2: CSSProperties = {
  fontSize: "var(--text-h2)",
  fontWeight: 540,
  lineHeight: 1.06,
  letterSpacing: "-0.022em",
  maxWidth: "20em",
  margin: "0 0 clamp(22px, 2.4vw, 32px)",
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: INK_2,
  maxWidth: "62ch",
  margin: 0,
};

const TERM: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  letterSpacing: "-0.012em",
  margin: 0,
};

const GLOSS: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-body)",
  lineHeight: 1.62,
  color: INK_2,
  maxWidth: "60ch",
  margin: 0,
};

/** The first fact follows `SCOUT_OPEN` (ADR-0020): a closed build must not read as open. */
const FACTS = [
  SCOUT_OPEN
    ? {
        term: "Open to everyone",
        gloss: "No account and no login. Paste your company's website and press the button.",
      }
    : {
        term: "Open to everyone, soon",
        gloss: "No account and no login will be needed. You will paste your company's website and press the button.",
      },
  {
    term: "Every source visible",
    gloss:
      "You watch it search, page by page, and keep the list of everything it read. A claim it cannot back with a source is cut, not padded.",
  },
  {
    term: "Companies and roles",
    gloss:
      "Public scouts return the companies that fit and the role to reach at each. Never a named person. A search built with the founder can go further.",
  },
];

export function BetaBand() {
  return (
    <Section id="beta" label={SCOUT_OPEN ? "The scout, open beta" : "The scout, opening soon"}>
      <h2 style={H2}>{SCOUT_OPEN ? "The scout is open. Try it on your own website." : "The scout opens soon as a public beta."}</h2>
      <p style={LEDE}>
        {SCOUT_OPEN ? "It is a beta, and it says so." : "Anyone will be able to try it, and it will be a beta."} Runs can be slow, and coverage is uneven: public company
        registers are searched in Sweden, Norway and Finland today and job ads in Sweden. Elsewhere the
        scout works from company websites and the open web.
      </p>

      <ul
        role="list"
        style={{
          listStyle: "none",
          margin: "clamp(32px, 4vw, 52px) 0 0",
          padding: 0,
          borderTop: `1px solid ${ink(0.28)}`,
        }}
      >
        {FACTS.map((fact) => (
          <li
            key={fact.term}
            data-stack-sm
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(0, 4fr) minmax(0, 7fr)",
              gap: "10px 32px",
              alignItems: "baseline",
              padding: "clamp(20px, 2.4vw, 30px) 0",
              borderBottom: `1px solid ${ink(0.12)}`,
            }}
          >
            <h3 style={TERM}>{fact.term}</h3>
            <p style={GLOSS}>{fact.gloss}</p>
          </li>
        ))}
      </ul>

      <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "14px 24px", marginTop: "clamp(28px, 3.4vw, 44px)" }}>
        <Link href={routes.scout} className="btn btn-ink" style={{ minHeight: 48, padding: "0 28px", fontSize: 15 }}>
          {scoutActionLabel(SCOUT_OPEN)}
        </Link>
        <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5, color: GRAPHITE, maxWidth: "44ch" }}>
          {SCOUT_OPEN ? "Open beta: expect rough edges, and tell the founder what breaks." : "Message the founder on LinkedIn to hear when it opens."}
        </span>
      </div>
    </Section>
  );
}
