import { useId, type CSSProperties, type ReactNode } from "react";

import { Tick } from "@/components/Proof";

import { DATA_FONT, MICRO, Note, VISUALLY_HIDDEN } from "../ui";
import { count, str } from "./read";

/**
 * The small kit every extras panel is set with: a section and its heading, a ruled row with the
 * checker's mark beside it, and the labelled frame for words that are not Phiuto's. The type roles
 * are the lead dossier's own (LeadDossier.tsx `LABEL`, `CLAIM_TEXT`, `SUPPORT`), copied rather than
 * imported because the dossier will import these panels and a cycle would leave a constant unset.
 * Every value is a `var(--…)` token; nothing here has a fixed width, so a panel folds to 320px.
 *
 * The palette law, as the panels apply it:
 *   check   a blue tick beside a fact read from a public source, with its source and date
 *   infer   a dotted graphite underline: declared by the company itself, or inferred from a date
 *   cut     a red tick: a gap or a refusal
 *   signal  the highlighter: the one reason to get in touch now, at most one per lead
 */

/** Said when a panel has nothing to show and the host wants one quiet line rather than nothing. */
export const NOT_USED = "Not used in this scout.";

export type HeadingLevel = 2 | 3 | 4 | 5 | 6;

/**
 * What every panel takes besides its facts. `headingLevel` is the level of the panel's own heading:
 * 4 is a section of a lead dossier (the company is h3), 2 or 3 a section of the results page.
 * `bare`: the host supplies the heading and the frame (a Results `Sheet`), so the panel renders its
 * body only. `whenEmpty`: one quiet line to say when there is nothing to show; leave it out and an
 * empty panel renders nothing at all.
 */
export type PanelProps = {
  headingLevel?: HeadingLevel | undefined;
  bare?: boolean | undefined;
  whenEmpty?: string | undefined;
};

const HEADING_TAG: Record<HeadingLevel, "h2" | "h3" | "h4" | "h5" | "h6"> = { 2: "h2", 3: "h3", 4: "h4", 5: "h5", 6: "h6" };

// ── type roles ───────────────────────────────────────────────────────────────

/** A ruled list: hairlines between items, no boxes (DESIGN.md "no card grids"). */
export const LIST: CSSProperties = { listStyle: "none", margin: 0, padding: 0 };

/** A panel's heading: the checker's sans, sentence case, ink. */
export const LABEL: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  fontWeight: 650,
  lineHeight: 1.3,
  color: "var(--color-text)",
  margin: "0 0 var(--space-3)",
};

/** A sub-heading inside a panel: smaller, in ink-2. */
const SUB: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  fontWeight: 650,
  lineHeight: 1.3,
  color: "var(--color-ink-2)",
  margin: "var(--space-4) 0 var(--space-1)",
};

/** A claim, set in type. */
export const CLAIM: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: 16.5,
  lineHeight: 1.5,
  color: "var(--color-text)",
  margin: 0,
  overflowWrap: "anywhere",
};

/** The checker's small voice beneath a claim. */
export const SUPPORT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
  margin: 0,
  overflowWrap: "anywhere",
};

/** A real datum in the data font: a DNS host, a dataset code. Never a label's costume. */
export const DATUM: CSSProperties = { fontFamily: DATA_FONT, fontSize: "0.9em", overflowWrap: "anywhere" };

const SECTION: CSSProperties = { borderTop: "1px solid var(--color-hairline)", padding: "var(--space-4) 0 var(--space-6)" };

const ROW: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "18px minmax(0, 1fr)",
  columnGap: "var(--space-3)",
  alignItems: "start",
  padding: "var(--space-2) 0",
  borderBottom: "1px solid var(--color-hairline)",
};

/** The mark column beside a claim: its tick sits on the claim's first line. */
const MARK_CELL: CSSProperties = { display: "flex", paddingTop: 4 };

// ── the panel ────────────────────────────────────────────────────────────────

/**
 * A titled section. The heading is a real heading of the level the host asks for, and the section
 * is named by it. `bare` renders the children alone, for a host that already has its own heading.
 */
export function Panel({ title, level, bare, children }: { title: string; level: HeadingLevel; bare: boolean; children: ReactNode }) {
  const id = useId();
  if (bare) return <div style={{ minWidth: 0 }}>{children}</div>;
  const Heading = HEADING_TAG[level];
  return (
    <section aria-labelledby={id} style={{ ...SECTION, minWidth: 0 }}>
      <Heading id={id} style={LABEL}>
        {title}
      </Heading>
      {children}
    </section>
  );
}

/** A panel with nothing to show: the one quiet line the host asked for, or nothing. */
export function Vacant({ title, level, bare, message }: { title: string; level: HeadingLevel; bare: boolean; message: string | undefined }) {
  const words = str(message, 200);
  if (!words) return null;
  return (
    <Panel title={title} level={level} bare={bare}>
      <Note>{words}</Note>
    </Panel>
  );
}

/** A heading one level below the panel's own. */
export function SubHeading({ level, children }: { level: HeadingLevel; children: ReactNode }) {
  const Heading = HEADING_TAG[level === 6 ? 6 : ((level + 1) as HeadingLevel)];
  return <Heading style={SUB}>{children}</Heading>;
}

// ── a row with the checker's mark ────────────────────────────────────────────

export type Verdict = "check" | "cut" | "infer" | "plain";

/**
 * One row of a ruled list. The blue tick (`check`) and the red one (`cut`) sit in the mark column
 * and are decorative: `context` says the same thing to assistive tech, read before the row's own
 * words ("Read from their public job board."). `infer` and `plain` leave the column empty; the
 * row's own words carry a dotted underline (`Mark kind="infer"`) where the claim is inferred.
 */
export function Row({
  verdict = "plain",
  context,
  children,
  style,
}: {
  verdict?: Verdict;
  context?: string | undefined;
  children: ReactNode;
  style?: CSSProperties | undefined;
}) {
  return (
    <li style={{ ...ROW, ...style }}>
      <span aria-hidden="true" style={MARK_CELL}>
        {verdict === "check" ? <Tick size={16} kind="check" /> : verdict === "cut" ? <Tick size={16} kind="cut" /> : null}
      </span>
      <div style={{ minWidth: 0 }}>
        {context ? <span style={VISUALLY_HIDDEN}>{context} </span> : null}
        {children}
      </div>
    </li>
  );
}

/** A quiet line in the checker's small voice. */
export function Small({ children, style }: { children: ReactNode; style?: CSSProperties | undefined }) {
  return <p style={{ ...SUPPORT, marginTop: "var(--space-1)", ...style }}>{children}</p>;
}

/** The one fixed sentence the automatic content check earns (INTEGRATION-moderation section 5): no count, no reason. */
export const HELD_BACK = "Some lines were held back by an automated content check.";

/**
 * The line for a run in which the content check held text back, to sit once under the results header.
 * `withheld` is `runExtras(result).moderationWithheld` (or `result.moderation.withheld`): the sentence
 * shows only when it is a whole number above 0, and renders nothing for 0, a missing value or junk.
 * Text the check held back arrives as "" and is left out wherever it would have been (never an empty
 * bullet); this line is the only place a visitor is told that it happened.
 */
export function HeldBackNote({ withheld, style }: { withheld?: number | null | undefined; style?: CSSProperties | undefined }) {
  const n = count(withheld);
  if (n === null || n <= 0) return null;
  return <Small style={style}>{HELD_BACK}</Small>;
}

// ── the labelled frame for words that are not Phiuto's ───────────────────────

const FRAME: CSSProperties = {
  margin: "var(--space-2) 0 0",
  padding: "var(--space-1) 0 var(--space-1) var(--space-4)",
  borderLeft: "2px solid var(--color-divider)",
  minWidth: 0,
};

/**
 * Words a company, a job board or a site wrote, set apart and labelled with where they were read, so
 * a sentence planted on a scouted page never reads as Phiuto speaking (ledger Rulings 34 and 45). A
 * title, a department, a location, a headline and a name the site gives itself all sit in one.
 */
export function Framed({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <figure style={FRAME}>
      <figcaption style={{ ...MICRO, margin: "0 0 var(--space-1)", overflowWrap: "anywhere" }}>{label}</figcaption>
      {children}
    </figure>
  );
}

/** The frame for text read from one host: "Read from job-boards.greenhouse.io". */
export function ReadFrom({ host, children }: { host: string; children: ReactNode }) {
  return (
    <Framed
      label={
        host ? (
          <>
            Read from <span style={{ fontFamily: DATA_FONT, fontWeight: 400 }}>{host}</span>
          </>
        ) : (
          "Read by the scout"
        )
      }
    >
      {children}
    </Framed>
  );
}
