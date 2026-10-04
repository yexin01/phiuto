import { Claim, Endnotes, Galley, Ref, SideNote, type Note } from "./Proof";
import { CUT, DEEP_SEAGLASS, GRAPHITE, INK, SEAGLASS } from "@/lib/tokens";

/**
 * The figures a finished €0 demo run reports, including the ones it could not
 * close. Illustrative: they are the demo run's, not a measured result.
 */
const RUN = { qualified: 41, claims: 268, undecidable: 9, asked: 50 } as const;

const NOTES: Note[] = [
  {
    n: 1,
    kind: "check",
    verdict: "Checked.",
    src: "A lead qualifies only when the company fits your criteria and carries a dated signal.",
  },
  {
    n: 2,
    kind: "check",
    verdict: "Checked.",
    src: "Each claim carries its source and the time it was retrieved.",
  },
  {
    n: 3,
    kind: "cut",
    verdict: "Gap.",
    src: `Delivered as gaps, counted separately from the ${RUN.qualified}.`,
  },
];

/** When each mark lands once the tally scrolls into view, in ms. */
const T = { c1: 200, c2: 900, c3: 1600 };

/**
 * The run's result, set as a tally sentence rather than a row of stat tiles:
 * the figures are claims about the run, so they are typeset and checked like
 * any other claim. The two verified figures carry the blue pencil and a note
 * saying what was checked; the untested figure is not struck (the count is
 * true) but carries the red pencil's note, because those nine are gaps: they
 * could not be tested from public pages.
 *
 * Every number is in the server HTML at its final value; the only motion is
 * the checker's marks drawing when the tally scrolls into view.
 */
export function ResultStats() {
  const [n1, n2, n3] = NOTES;
  return (
    <Galley play="scroll">
      <p
        style={{
          fontFamily: "var(--font-sans)",
          fontSize: "var(--text-micro)",
          lineHeight: 1.4,
          color: GRAPHITE,
          margin: "0 0 14px",
        }}
      >
        <span style={{ fontWeight: 650 }}>Illustrative.</span> The demo run above, with invented
        figures.
      </p>
      <p
        style={{
          fontFamily: "var(--font-serif)",
          fontSize: "clamp(22px, 2.15vw, 30px)",
          fontWeight: 430,
          lineHeight: 1.5,
          letterSpacing: "-0.012em",
          color: INK,
          margin: 0,
        }}
      >
        The demo run returned{" "}
        <Claim note={n1} delay={T.c1}>
          {RUN.qualified} qualifying leads
        </Claim>
        , each a company and the role to reach there, resting on{" "}
        <Claim note={n2} delay={T.c2}>
          {RUN.claims} material claims verified with provenance
        </Claim>
        . Another {RUN.undecidable} could not be tested from public pages
        <Ref n={3} kind="cut" />
        <SideNote note={n3} delay={T.c3} />. It spent €0, delivered {RUN.qualified} of the{" "}
        {RUN.asked} it was asked for, and reported the gap.
      </p>
      {/* Visual Tabular Metrics Rollup */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
          gap: 16,
          marginTop: "clamp(28px, 3.5vw, 40px)",
        }}
      >
        <div
          className="spotlight-card"
          style={{
            padding: "18px 20px",
            background: "rgba(255, 255, 255, 0.75)",
          }}
        >
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: GRAPHITE }}>
            Qualified Lead Yield
          </span>
          <div
            style={{
              fontSize: "clamp(26px, 2.5vw, 32px)",
              fontWeight: 800,
              fontFamily: "var(--font-mono)",
              color: DEEP_SEAGLASS,
              marginTop: 4,
            }}
          >
            41 <span style={{ fontSize: 16, fontWeight: 500, color: GRAPHITE }}>/ 50</span>
          </div>
          <div style={{ fontSize: 12, color: SEAGLASS, fontWeight: 600, marginTop: 4 }}>
            82% target completion rate
          </div>
        </div>

        <div
          className="spotlight-card"
          style={{
            padding: "18px 20px",
            background: "rgba(255, 255, 255, 0.75)",
          }}
        >
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: GRAPHITE }}>
            Verified Claims
          </span>
          <div
            style={{
              fontSize: "clamp(26px, 2.5vw, 32px)",
              fontWeight: 800,
              fontFamily: "var(--font-mono)",
              color: DEEP_SEAGLASS,
              marginTop: 4,
            }}
          >
            268
          </div>
          <div style={{ fontSize: 12, color: SEAGLASS, fontWeight: 600, marginTop: 4 }}>
            All public citations attached
          </div>
        </div>

        <div
          className="spotlight-card"
          style={{
            padding: "18px 20px",
            background: "rgba(255, 255, 255, 0.75)",
          }}
        >
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: GRAPHITE }}>
            Unverified Gaps
          </span>
          <div
            style={{
              fontSize: "clamp(26px, 2.5vw, 32px)",
              fontWeight: 800,
              fontFamily: "var(--font-mono)",
              color: CUT,
              marginTop: 4,
            }}
          >
            9
          </div>
          <div style={{ fontSize: 12, color: GRAPHITE, fontWeight: 500, marginTop: 4 }}>
            Reported as gaps, never guessed
          </div>
        </div>

        <div
          className="spotlight-card"
          style={{
            padding: "18px 20px",
            background: "rgba(255, 255, 255, 0.75)",
          }}
        >
          <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: GRAPHITE }}>
            Client Data Cost
          </span>
          <div
            style={{
              fontSize: "clamp(26px, 2.5vw, 32px)",
              fontWeight: 800,
              fontFamily: "var(--font-mono)",
              color: DEEP_SEAGLASS,
              marginTop: 4,
            }}
          >
            €0
          </div>
          <div style={{ fontSize: 12, color: SEAGLASS, fontWeight: 600, marginTop: 4 }}>
            Zero credits or subscriptions
          </div>
        </div>
      </div>

      <Endnotes notes={NOTES} label="The checker's notes on the run" />
    </Galley>
  );
}
