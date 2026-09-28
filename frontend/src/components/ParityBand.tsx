import { Kicker, Section } from "@/components/Section";
import { ACCENT, ACCENT_DEEP, ACCENT_TINT, INK, ink } from "@/lib/tokens";

/**
 * Table stakes first: what a filter database does, and Phiuto does too. Conceding
 * these buys the credibility for the second band — the one claim that matters.
 */
const TABLE_STAKES = [
  "Search company registers and filter by sector, size and legal form.",
  "Show who holds which role at a company, and since when.",
  "Hand the result back as a sheet or JSON.",
];

/**
 * The filter-versus-goal table, verbatim from `identity/01-identity.md` ("The
 * core distinction"). It is the sharpest statement of the product we have, and
 * until now it was not on the site.
 */
const ROWS: { filter: string; goal: string }[] = [
  {
    filter: "You pick filters on a pre-built database",
    goal: "You state a goal; the system works out what evidence would satisfy it",
  },
  {
    filter: "The list is whatever matched the filters",
    goal: "The list is measured against explicit completion criteria",
  },
  {
    filter: "Stops when the export is done",
    goal: "Stops when the goal is satisfied — or is shown to be unattainable at a stated cost",
  },
  {
    filter: "Failure is an empty or noisy export",
    goal: "Failure is an unmet criterion, which triggers a new strategy",
  },
  { filter: "Unit of work: the record", goal: "Unit of work: the completed goal" },
  {
    filter: "The seller does the qualification",
    goal: "The system qualifies, with evidence, and says what it could not verify",
  },
];

const BAND_LABEL = {
  fontSize: 13,
  fontWeight: 800,
  letterSpacing: "0.14em",
  textTransform: "uppercase" as const,
  margin: "0 0 14px",
};

/**
 * "A database executes a filter. Phiuto pursues a goal." — pattern 6 in
 * `docs/SITE-CRAFT.md`: a comparison that concedes the first half. No vendor is
 * named; the band structure carries the argument without it.
 *
 * A server component: no state, so it costs no client JS. On a phone each row
 * stacks and every cell carries its own column label, since the header row is
 * hidden there (`data-hide-sm`, `data-mobile-label` in `globals.css`).
 */
export function ParityBand() {
  return (
    <Section id="difference" label="How it differs">
      <Kicker>How it differs</Kicker>
      <h2
        data-reveal="1"
        style={{
          fontSize: "clamp(34px,4.5vw,54px)",
          fontWeight: 800,
          letterSpacing: "-0.02em",
          lineHeight: 1.06,
          margin: "0 0 20px",
          maxWidth: 900,
        }}
      >
        A database executes a filter. Phiuto pursues a goal.
      </h2>
      <p
        data-reveal="2"
        style={{ fontSize: 19, lineHeight: 1.55, margin: "0 0 48px", maxWidth: 780, color: ink(0.75) }}
      >
        The register search, role look-up and export a prospecting database offers, we do too. We
        treat them as the first step of a plan, not as the product.
      </p>

      <div data-reveal="3" style={{ marginBottom: 56 }}>
        <h3 style={{ ...BAND_LABEL, color: ink(0.62) }}>Table stakes — we do this too</h3>
        <ul
          style={{
            listStyle: "none",
            margin: 0,
            padding: 0,
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(min(260px, 100%), 1fr))",
            gap: 16,
          }}
        >
          {TABLE_STAKES.map((t) => (
            <li
              key={t}
              style={{
                border: `1px solid ${ink(0.4)}`,
                padding: "16px 18px",
                fontSize: 17,
                lineHeight: 1.45,
              }}
            >
              <b style={{ color: ACCENT, marginRight: 8 }} aria-hidden="true">
                ✓
              </b>
              {t}
            </li>
          ))}
        </ul>
      </div>

      <div data-reveal="0">
        <h3 style={{ ...BAND_LABEL, color: ACCENT_DEEP }}>Where the filter stops — where we start</h3>
        <div role="table" aria-label="Filter-driven prospecting compared with goal-driven scouting">
          <div
            role="row"
            data-hide-sm
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              padding: "0 0 10px",
              borderBottom: `2px solid ${INK}`,
            }}
          >
            <span
              role="columnheader"
              style={{ fontSize: 14, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", color: ink(0.62) }}
            >
              Filter-driven prospecting
            </span>
            <span
              role="columnheader"
              style={{ fontSize: 14, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", color: ACCENT_DEEP, paddingLeft: 14 }}
            >
              Goal-driven scouting — Phiuto
            </span>
          </div>
          {ROWS.map((r) => (
            <div
              key={r.filter}
              role="row"
              className="row-hover"
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                borderBottom: `1px solid ${ink(0.25)}`,
              }}
            >
              <span
                role="cell"
                style={{ fontSize: 17, lineHeight: 1.5, color: ink(0.7), padding: "18px 32px 18px 0" }}
              >
                <span data-mobile-label style={{ fontSize: 12.5, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", color: ink(0.62), marginBottom: 2 }}>
                  Filter-driven
                </span>
                {r.filter}
              </span>
              <span
                role="cell"
                style={{
                  fontSize: 17,
                  lineHeight: 1.5,
                  fontWeight: 700,
                  background: ACCENT_TINT,
                  padding: "18px 14px",
                }}
              >
                <span data-mobile-label style={{ fontSize: 12.5, fontWeight: 800, letterSpacing: "0.1em", textTransform: "uppercase", color: ACCENT_DEEP, marginBottom: 2 }}>
                  Phiuto
                </span>
                {r.goal}
              </span>
            </div>
          ))}
        </div>
      </div>

      <p
        data-reveal="0"
        style={{
          fontSize: 24,
          fontWeight: 800,
          letterSpacing: "-0.01em",
          lineHeight: 1.35,
          margin: "48px 0 0",
          maxWidth: 900,
        }}
      >
        Goal completion — not the number of records — is the unit.{" "}
        <span style={{ color: ACCENT }}>Everything else follows from that.</span>
      </p>
    </Section>
  );
}
