import type { CSSProperties } from "react";

import { Claim, Endnotes, Galley, type Note } from "@/components/Proof";

/**
 * What a scout hands back, before anyone has typed anything: one lead set as a proof. Illustrative.
 * The company is the invented one the hero already uses, and the lead names the role to reach,
 * never a person, which is what a public scout returns. Facts and marks match LeadProof, so the
 * two never disagree about what a result contains.
 */

const NOTES: Note[] = [
  { kind: "infer", verdict: "Illustrative lead.", src: "Invented company. A public scout names the role to reach, never the person." },
  { n: 1, kind: "infer", verdict: "From your playbook.", src: "The role that owns CSRD reporting at a company like this." },
  { n: 2, kind: "check", verdict: "Checked.", src: "Public company register and the annual filing." },
  { n: 3, kind: "signal", verdict: "Reason to call.", src: "A job post, eleven days old." },
  { n: 4, kind: "cut", verdict: "Can't verify.", src: "No dated source for it. Cut before delivery." },
];

const H2: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  margin: "clamp(56px, 7vw, 96px) 0 clamp(16px, 1.8vw, 24px)",
};

export function ScoutExample() {
  const [intro, n1, n2, n3, n4] = NOTES;
  return (
    <>
      <h2 id="scout-example" style={H2}>
        What you get back
      </h2>
      {/* The measure is capped on the galley, not the paragraph: a floated note anchors to the right edge of the
          box that holds it, so a capped paragraph put the notes (and the rule beside them) in the text. 35em of
          the serif is about 60 characters. */}
      <Galley
        play="scroll"
        style={{
          ["--ex-size" as string]: "clamp(19px, 1.6vw, 22px)",
          maxWidth: "calc(35 * var(--ex-size) + var(--galley-margin))",
        }}
      >
        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "var(--ex-size)",
            lineHeight: 1.62,
            margin: 0,
          }}
        >
          {/* the intro remark sits in the margin beside the line it qualifies */}
          <Claim note={intro}>Nordpump Industri AB</Claim>: the role to reach is the{" "}
          <Claim note={n1}>head of sustainability</Claim>. The company falls{" "}
          <Claim note={n2}>inside CSRD scope from its 2026 financial year</Claim>, and eleven days ago
          it <Claim note={n3}>advertised for an ESG analyst</Claim>. One claim was{" "}
          <Claim note={n4}>cut</Claim>.
        </p>
        <Endnotes notes={NOTES} label="The checker's notes on the example lead" />
      </Galley>
      <p
        style={{
          fontFamily: "var(--font-sans)",
          fontSize: "var(--text-ui)",
          lineHeight: 1.55,
          color: "var(--color-graphite)",
          maxWidth: "58ch",
          margin: "16px 0 0",
        }}
      >
        Illustrative. Blue is checked against a public source, the highlighter is the reason to call,
        and red is cut because nothing backs it.
      </p>
    </>
  );
}
