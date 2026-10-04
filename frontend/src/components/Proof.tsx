import type { CSSProperties, ReactNode } from "react";

/**
 * The checker's marks, as components. Server-safe: sequencing is pure CSS
 * (see "the checker's marks" in globals.css), so a proof renders fully
 * checked without JavaScript and under reduced motion.
 *
 * Palette law, restated where it is applied:
 *   check   blue pencil underline   checked against a public source
 *   signal  highlighter             the one reason to call now
 *   infer   dotted graphite         inferred, not stated
 *   cut     red pencil strike       could not be verified; cut
 *
 * A proof is laid out as a galley: set text on the left, the checker's
 * margin on the right. Put claims inside a `<Galley>`; their notes float into
 * the margin beside the line they belong to, and fold into `<Endnotes>` below
 * 1024px.
 */

export type MarkKind = "check" | "signal" | "infer" | "cut";

export type Note = {
  /** Footnote number; omit for an unnumbered margin remark. */
  n?: number | string;
  kind: MarkKind;
  /** The checker's verdict, first: "Checked.", "Can't verify.", "Inferred." */
  verdict: string;
  /** Where it was checked. */
  src?: string;
  /** When it was retrieved. */
  when?: string;
};

type Timed = {
  /** Start of this mark's stroke, in ms from the moment the proof plays. */
  delay?: number | undefined;
};

function timing(delay: number | undefined, extra?: CSSProperties): CSSProperties | undefined {
  if (delay === undefined) return extra;
  return { ["--mk-delay" as string]: `${delay}ms`, ...extra } as CSSProperties;
}

/** A marked span of set text. */
export function Mark({
  kind,
  delay,
  children,
}: Timed & { kind: MarkKind; children: ReactNode }) {
  return (
    <span className={`mk-${kind}`} style={timing(delay)}>
      {children}
    </span>
  );
}

/** The superscript that points into the margin. Decorative: the note itself is read from the endnotes. */
export function Ref({ n, kind }: { n: number | string; kind: MarkKind }) {
  return (
    <sup
      className="mk-ref"
      aria-hidden="true"
      data-kind={kind === "check" ? undefined : kind}
    >
      {n}
    </sup>
  );
}

function NoteBody({ note }: { note: Note }) {
  return (
    <>
      <span className="note-n">{note.n ?? ""}</span>
      <span>
        <span className="note-verdict">{note.verdict}</span>
        {note.src ? <span className="note-src"> {note.src}</span> : null}
        {note.when ? <span className="note-when" style={{ display: "block" }}>{note.when}</span> : null}
      </span>
    </>
  );
}

/**
 * A note in the margin, floated beside the line it is placed on. Hidden from
 * assistive tech: `<Endnotes>` carries the same notes in reading order.
 */
export function SideNote({ note, delay }: Timed & { note: Note }) {
  return (
    <span className="sidenote note mk-note" data-kind={note.kind} aria-hidden="true" style={timing(delay)}>
      <NoteBody note={note} />
    </span>
  );
}

/**
 * A claim: the marked text, its reference, and its margin note, drawn in that
 * order. The note follows the stroke by `noteLag` ms.
 */
export function Claim({
  note,
  delay,
  noteLag = 280,
  children,
}: Timed & { note: Note; noteLag?: number; children: ReactNode }) {
  return (
    <>
      <Mark kind={note.kind} delay={delay}>
        {children}
      </Mark>
      {note.n !== undefined ? <Ref n={note.n} kind={note.kind} /> : null}
      <SideNote note={note} delay={delay === undefined ? undefined : delay + noteLag} />
    </>
  );
}

/** The notes in reading order: visible below 1024px, screen-reader-only above it. */
export function Endnotes({ notes, label = "The checker's notes" }: { notes: Note[]; label?: string }) {
  return (
    <ol className="proof-endnotes" aria-label={label}>
      {notes.map((note, i) => (
        <li key={i} className="note" data-kind={note.kind}>
          <NoteBody note={note} />
        </li>
      ))}
    </ol>
  );
}

/**
 * Set text with the checker's margin to its right. Everything inside flows in
 * the text column; `<SideNote>`s float into the margin.
 */
export function Galley({
  children,
  style,
  play,
}: {
  children: ReactNode;
  style?: CSSProperties;
  /**
   * "play" draws the marks on first paint (use once, above the fold);
   * "scroll" draws them when the galley scrolls into view; omitted, the
   * marks are simply there.
   */
  play?: "play" | "scroll";
}) {
  return (
    <div className="galley-wrap" data-proof={play}>
      <div className="galley" style={style}>
        {children}
      </div>
    </div>
  );
}

/** The checker's rubber stamp. */
export function Stamp({
  children,
  date,
  kind = "check",
  rotate = -5,
  delay,
  style,
}: Timed & {
  children: ReactNode;
  date?: string;
  kind?: "check" | "cut";
  rotate?: number;
  style?: CSSProperties;
}) {
  return (
    <span
      className="stamp"
      data-kind={kind === "cut" ? "cut" : undefined}
      style={timing(delay, { ["--stamp-rot" as string]: `${rotate}deg`, ...style } as CSSProperties)}
    >
      {children}
      {date ? <small>{date}</small> : null}
    </span>
  );
}

/** A drawn tick. "check" (blue) means checked against a public source; "cut" a failure to verify; "ink" any other confirmation. */
export function Tick({
  size = 16,
  kind = "check",
  delay,
  label,
}: Timed & { size?: number; kind?: "check" | "cut" | "ink"; label?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      style={{ flex: "none", overflow: "visible", ...timing(delay, { ["--mk-len" as string]: 30 } as CSSProperties) }}
    >
      {kind === "cut" ? (
        <path className="mk-stroke" data-kind="cut" d="M4 4.4C8.4 8.6 12 12.4 16.2 16M16 4.2C11.6 8.4 8.2 12 4.2 16.1" />
      ) : (
        // "check" is blue: checked against a public source. "ink" is the same
        // stroke for anything else that is confirmed: a rule enforced in code,
        // a step reported, an outcome the seller marked.
        <path
          className="mk-stroke"
          data-kind={kind === "ink" ? "ink" : undefined}
          d="M3.2 11.2C4.8 12 6.3 13.6 7.7 16.2C10.2 10.6 13.3 6.4 17.2 3"
        />
      )}
    </svg>
  );
}
