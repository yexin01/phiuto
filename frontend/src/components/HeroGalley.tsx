import Link from "next/link";
import { Claim, Endnotes, Galley, SideNote, Stamp, type Note } from "./Proof";
import { SCOUT_OPEN } from "@/app/scout/live";
import { CONTACT_LABEL, LINKEDIN_URL, routes } from "@/lib/site";

/**
 * The hero's galley: the pitch, then one lead set as a proof and checked in
 * front of the reader — blue where a public source confirms it, the
 * highlighter on the reason to call, graphite where it is inferred, and one
 * claim struck in red because nothing dated backs it.
 *
 * Every fact below is the illustrative lead the product page already shows
 * (`LeadInspector`): the role to reach from the seller's playbook (inferred,
 * never checked at the company), CSRD scope from FY2026, an ESG-analyst post
 * eleven days old, no reporting tool visible (inferred, 0.71), a consultancy
 * relationship with no dated source. No new claims; the company is invented,
 * and the lead names the role to reach, never a person.
 */

const NOTES: Note[] = [
  { kind: "infer", verdict: "Illustrative lead.", src: "Invented company. A public scout names the role to reach, never the person." },
  { n: 1, kind: "infer", verdict: "From your playbook.", src: "The role that owns CSRD reporting at a company like this." },
  { n: 2, kind: "check", verdict: "Checked.", src: "Bolagsverket register and the annual filing.", when: "Retrieved 14 Jun 2026" },
  { n: 3, kind: "signal", verdict: "Reason to call.", src: "Job post, eleven days old.", when: "Retrieved 14 Jun 2026" },
  { n: 4, kind: "infer", verdict: "Inferred.", src: "Absence recorded on four sources. Confidence 0.71." },
  { n: 5, kind: "cut", verdict: "Can't verify.", src: "No dated source for it. Cut before delivery." },
];

/** When each mark lands, in ms after first paint. The eye reads the headline first. */
const T = { intro: 500, c1: 800, c2: 1450, c3: 2100, c4: 2750, c5: 3300, stamp: 4150 };

export function HeroGalley() {
  const [intro, n1, n2, n3, n4, n5] = NOTES;
  return (
    <Galley play="play">
      {/* A proof is stamped in its top corner once it has been through the checker. */}
      <span className="sidenote sidenote--plain" aria-hidden="true">
        <Stamp date="14 Jun 2026" delay={T.stamp} rotate={-6} style={{ fontSize: 13, padding: "9px 16px 8px" }}>
          Checked
        </Stamp>
      </span>
      <p
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(22px, 2vw, 27px)",
          fontWeight: 500,
          lineHeight: 1.3,
          letterSpacing: "-0.01em",
          margin: "0 0 12px",
        }}
      >
        Stop building lists. Start booking meetings.
      </p>
      <p
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: "var(--text-lede)",
          lineHeight: 1.55,
          color: "var(--color-ink-2)",
          margin: "0 0 clamp(28px, 3vw, 40px)",
          maxWidth: "60ch",
        }}
      >
        Phiuto is a scouting team for B2B sellers. Give it your website; it works out what you
        sell and who buys it, searches public sources for the companies that fit, and hands back
        the role to reach, the reason to call and the evidence behind both.
      </p>

      <p
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(20px, 1.75vw, 24px)",
          lineHeight: 1.62,
          margin: 0,
          paddingTop: 20,
          borderTop: "1px solid var(--color-hairline)",
        }}
      >
        <SideNote note={intro} delay={T.intro} />
        At Nordpump Industri AB, the role to reach is the{" "}
        <Claim note={n1} delay={T.c1}>
          head of sustainability
        </Claim>
        , and the company falls{" "}
        <Claim note={n2} delay={T.c2}>
          inside CSRD scope from its 2026 financial year
        </Claim>
        . Eleven days ago it{" "}
        <Claim note={n3} delay={T.c3}>
          advertised for an ESG analyst
        </Claim>
        .{" "}
        <Claim note={n4} delay={T.c4}>
          No reporting tool is visible
        </Claim>{" "}
        anywhere on its site.{" "}
        <Claim note={n5} delay={T.c5}>
          It already works with a reporting consultancy.
        </Claim>
      </p>

      <Endnotes notes={NOTES} />

      <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap", marginTop: "clamp(28px, 3vw, 40px)" }}>
        <Link href={routes.scout} className="btn btn-ink" style={{ minHeight: 50, padding: "0 26px", fontSize: 16 }}>
          {SCOUT_OPEN ? "Try the scout, open beta" : "The scout: opening soon"}
        </Link>
        <a href={LINKEDIN_URL} target="_blank" rel="noopener" className="btn btn-outline" style={{ minHeight: 50, padding: "0 26px", fontSize: 16 }}>
          {CONTACT_LABEL}
        </a>
        <Link href={routes.product} className="btn btn-quiet" style={{ fontSize: 16 }}>
          See the product
        </Link>
      </div>
      <p style={{ margin: "18px 0 0", fontSize: 14.5, lineHeight: 1.55, color: "var(--color-graphite)", maxWidth: "58ch" }}>
        For B2B sales, GTM and revenue teams, agencies and founder-led sales. Built first with small
        sales teams in Sweden. Early, and plain about what it will not do.
      </p>
    </Galley>
  );
}
