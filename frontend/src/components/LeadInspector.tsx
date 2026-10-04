"use client";

import { useId, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { Mark, Stamp, Tick } from "./Proof";
import { GRAPHITE } from "@/lib/tokens";

/** A criterion the lead meets, set as a claim, with the checker's evidence. */
type Criterion = {
  t: string;
  /** Where the evidence came from. */
  ev: string;
  /** The computed confidence. */
  c: string;
  /** Inferred from what is absent or implied, not stated by a source: graphite, never the pencil. */
  inferred?: boolean;
  /** Read from the seller's own data, not checked against a public source: an ink tick, never the pencil's. */
  own?: boolean;
};

/** Something we could not stand behind, and why. Always shown, never padded over. */
type Cut = { t: string; ev: string };

type Signal = {
  t: string;
  strength: string;
  /** When it happened. */
  d: string;
  /** The one reason to call now: it takes the highlighter. At most one per lead. */
  call?: boolean;
};

type Lead = {
  company: string;
  /** The role to reach, from the seller's playbook. Null when the lead is delivered as a gap. */
  role: string | null;
  /** Fit against the seller's own criteria. Null for a gap: a criterion could not be tested. */
  fit: string | null;
  stage: string;
  /** How many independent sources stand behind the record. */
  prov: number;
  why: Criterion[];
  not: Cut[];
  signals: Signal[];
  comp: string;
  /** What it would take to close a gap report. */
  close?: { t: string; ev: string };
};

/**
 * Three leads in the shape a finished run returns them, keyed by company and
 * the role to reach, including one that could not be tested from public pages.
 * That one is delivered as a gap report, not dropped and not guessed at. Invented
 * companies; illustrative figures; never a person's name. Nordpump Industri AB
 * is the same lead the home page's hero checks, and is marked the same way
 * here: the missing reporting tool is inferred, the ESG-analyst post is the
 * reason to call.
 */
const LEADS: Lead[] = [
  {
    company: "Nordpump Industri AB",
    role: "Hållbarhetschef",
    fit: "96%",
    stage: "Meeting",
    prov: 4,
    why: [
      { t: "In CSRD scope from FY2026", ev: "Register and filing", c: "0.98" },
      { t: "Head of sustainability owns CSRD reporting", ev: "From your playbook", c: "0.90", inferred: true },
      { t: "No reporting tool visible", ev: "Absence recorded on 4 sources", c: "0.71", inferred: true },
      { t: "Not an existing customer", ev: "Your exclusion list", c: "1.00", own: true },
    ],
    not: [
      { t: "Works with a reporting consultancy", ev: "No dated source" },
      { t: "Direct line not published", ev: "The switchboard is the route" },
    ],
    signals: [
      { t: "Regulatory obligation", strength: "strong", d: "FY2026" },
      { t: "Hiring ESG analyst", strength: "strong", d: "11 days ago", call: true },
      { t: "News mention", strength: "moderate", d: "5 weeks ago" },
    ],
    comp: "No footprint found. 3 sources checked, including two competitor case-study pages.",
  },
  {
    company: "Svea Flow Systems AB",
    role: "CFO",
    fit: "94%",
    stage: "Contacted",
    prov: 5,
    why: [
      { t: "Headcount and turnover inside your band", ev: "Filed accounts 2025", c: "0.97" },
      { t: "The CFO owns the budget for it here", ev: "From your playbook", c: "0.88", inferred: true },
      { t: "Hiring into sustainability", ev: "Job post, 6 days old", c: "0.89" },
    ],
    not: [{ t: "Scope status inferred, not filed", ev: "Flagged as inferred" }],
    signals: [{ t: "Hiring relevant role", strength: "strong", d: "6 days ago", call: true }],
    comp: "Competitor footprint: a case study naming a rival tool, 2024. Angle: renewal timing.",
  },
  {
    company: "Götaverk Hydraulik AB",
    role: null,
    fit: null,
    stage: "Gap report",
    prov: 2,
    why: [
      { t: "Company fits every hard criterion", ev: "Register and filing", c: "0.95" },
      { t: "First report due this year", ev: "Regulatory scope", c: "0.92" },
    ],
    not: [{ t: "Whether a reporting tool is in place could not be tested", ev: "Company website, press and filings tried" }],
    signals: [{ t: "Regulatory obligation", strength: "strong", d: "FY2026" }],
    comp: "Not assessed: the run stopped at the gap before reading competitor pages.",
    close: { t: "A longer search, or asking them yourself.", ev: "Your call." },
  },
];

/* ── type roles ─────────────────────────────────────────────────────────── */

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";

/** Read by assistive tech, not seen. */
const SR_ONLY: CSSProperties = {
  position: "absolute",
  width: 1,
  height: 1,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
};

/** The checker's section labels: sans, sentence case, ink. */
const LABEL: CSSProperties = {
  fontFamily: SANS,
  fontSize: "var(--text-note)",
  fontWeight: 650,
  lineHeight: 1.3,
  letterSpacing: 0,
  color: "var(--color-text)",
  margin: 0,
};

/** Column headers and captions. */
const MICRO: CSSProperties = {
  fontFamily: SANS,
  fontSize: "var(--text-micro)",
  fontWeight: 650,
  lineHeight: 1.3,
  color: "var(--color-graphite)",
};

/** A claim about the lead, set in type. */
const CLAIM: CSSProperties = {
  display: "block",
  fontFamily: SERIF,
  fontSize: 16.5,
  lineHeight: 1.42,
  color: "var(--color-text)",
  overflowWrap: "anywhere",
};

/** The checker's evidence beneath a claim. */
const EVIDENCE: CSSProperties = {
  display: "block",
  fontFamily: SANS,
  fontSize: 13,
  lineHeight: 1.45,
  color: "var(--color-graphite)",
  marginTop: 3,
};

const LIST: CSSProperties = { listStyle: "none", margin: 0, padding: 0 };

const SECTION: CSSProperties = {
  borderTop: "1px solid var(--color-hairline)",
  padding: "20px 0 22px",
};

/** A mark column beside a claim: the tick sits on the claim's first line. */
const MARK_CELL: CSSProperties = { display: "flex", paddingTop: 3.5 };

function delayStyle(ms: number, extra?: CSSProperties): CSSProperties {
  return { ["--mk-delay" as string]: `${ms}ms`, ...extra } as CSSProperties;
}

/**
 * The inferred check: the pencil's tick, but in graphite and dotted, the same
 * tentative line as the `.mk-infer` underline. Written into place like a note.
 */
function InferTick({ delay }: { delay: number }) {
  return (
    <span className="mk-note" style={delayStyle(delay, { display: "inline-flex" })}>
      <svg
        width={16}
        height={16}
        viewBox="0 0 20 20"
        role="img"
        aria-label="Inferred"
        style={{ flex: "none", overflow: "visible" }}
      >
        <path
          d="M3.2 11.2C4.8 12 6.3 13.6 7.7 16.2C10.2 10.6 13.3 6.4 17.2 3"
          fill="none"
          stroke={GRAPHITE}
          strokeWidth={2.2}
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeDasharray="0.1 3.6"
        />
      </svg>
    </span>
  );
}

/** A section label with an optional column header over the right margin. */
function Head({ children, col }: { children: ReactNode; col?: string }) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "baseline",
        flexWrap: "wrap",
        gap: "4px 16px",
        margin: "0 0 10px",
      }}
    >
      <h4 style={LABEL}>{children}</h4>
      {col ? (
        <span aria-hidden="true" style={MICRO}>
          {col}
        </span>
      ) : null}
    </div>
  );
}

/* ── the index: proof slips ─────────────────────────────────────────────── */

function slipStyle(on: boolean): CSSProperties {
  return {
    appearance: "none",
    display: "grid",
    gridTemplateColumns: "minmax(0, 1fr) auto",
    alignItems: "baseline",
    columnGap: 16,
    rowGap: 3,
    width: "100%",
    margin: 0,
    padding: "15px 18px 14px",
    border: 0,
    borderRadius: 0,
    // The slip in hand: the board's own surface, boxed in ink. Blue would
    // claim it had been verified.
    background: on ? "var(--color-surface)" : "transparent",
    boxShadow: on ? "inset 0 0 0 1px var(--color-text)" : "none",
    color: "var(--color-text)",
    font: "inherit",
    textAlign: "left",
    cursor: on ? "default" : "pointer",
    outlineOffset: -4,
    transition: "background-color 180ms var(--ease-out), box-shadow 180ms var(--ease-out)",
  };
}

function Index({
  picked,
  onPick,
  panelId,
}: {
  picked: number;
  onPick: (i: number) => void;
  panelId: string;
}) {
  return (
    <div className="sheet" style={{ minWidth: 0 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: 12,
          padding: "15px 18px 12px",
          borderBottom: "1px solid var(--color-divider)",
        }}
      >
        <span style={LABEL}>Leads, sorted by fit</span>
        <span aria-hidden="true" style={MICRO}>
          Fit
        </span>
      </div>

      <ul style={LIST}>
        {LEADS.map((l, i) => {
          const on = i === picked;
          const gap = l.role === null;
          return (
            <li
              key={l.company}
              className="row-hover"
              style={{
                borderBottom: i < LEADS.length - 1 ? "1px solid var(--color-hairline)" : undefined,
              }}
            >
              <button
                type="button"
                aria-pressed={on}
                aria-controls={panelId}
                onClick={() => onPick(i)}
                style={slipStyle(on)}
              >
                <span
                  style={{
                    fontFamily: SERIF,
                    fontSize: 18.5,
                    fontWeight: 500,
                    lineHeight: 1.25,
                    letterSpacing: "-0.008em",
                  }}
                >
                  {l.company}
                </span>
                {l.fit ? (
                  <span
                    style={{
                      fontFamily: SERIF,
                      fontSize: 20,
                      fontWeight: 500,
                      lineHeight: 1.2,
                      fontVariantNumeric: "tabular-nums",
                      textAlign: "right",
                    }}
                  >
                    {l.fit}
                    <span style={SR_ONLY}> fit</span>
                  </span>
                ) : (
                  <span style={{ ...MICRO, fontWeight: 400, textAlign: "right" }}>Not qualified</span>
                )}
                <span
                  style={{
                    gridColumn: "1 / -1",
                    fontFamily: SANS,
                    fontSize: "var(--text-note)",
                    lineHeight: 1.4,
                    color: "var(--color-ink-2)",
                    overflowWrap: "anywhere",
                  }}
                >
                  {gap ? "Could not be tested" : `The role to reach: ${l.role}`}
                </span>
                <span
                  style={{
                    gridColumn: "1 / -1",
                    marginTop: 7,
                    fontFamily: SANS,
                    fontSize: "var(--text-micro)",
                    fontWeight: 650,
                    lineHeight: 1.3,
                    color: gap ? "var(--color-cut)" : "var(--color-ink-2)",
                  }}
                >
                  {l.stage}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      <p
        style={{
          margin: 0,
          padding: "14px 18px 16px",
          borderTop: "1px solid var(--color-hairline)",
          fontFamily: SANS,
          fontSize: "var(--text-note)",
          lineHeight: 1.5,
          color: "var(--color-graphite)",
        }}
      >
        Fit is measured against <i>your</i> criteria — not a vendor&#39;s generic score. Click a lead.
      </p>
    </div>
  );
}

/* ── the detail: the chosen lead, set as a galley ───────────────────────── */

/**
 * One lead's record. Mounted fresh for every pick (keyed by the parent), so
 * each section is a new proof: RevealController arms it and the checker's
 * marks draw again, in order, on the lead just opened. Each section is its
 * own proof rather than the whole sheet, so a tall record on a short phone
 * still plays section by section.
 */
function Detail({ lead }: { lead: Lead }) {
  const gap = lead.role === null;

  return (
    <>
      {/* A gap's stamp is wider than a fit figure: on a phone it drops under the name, or the name overflows. */}
      <header
        data-proof="scroll"
        data-stack-sm={gap ? "" : undefined}
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 1fr) auto",
          alignItems: "start",
          gap: "14px 20px",
          paddingBottom: 22,
        }}
      >
        <h3
          style={{
            fontFamily: SERIF,
            fontSize: "clamp(24px, 2.2vw, 30px)",
            fontWeight: 520,
            lineHeight: 1.12,
            letterSpacing: "-0.016em",
            margin: 0,
          }}
        >
          {lead.company}
          <span
            style={{
              display: "block",
              marginTop: 8,
              fontFamily: SANS,
              fontSize: 15,
              fontStyle: "normal",
              fontWeight: 400,
              lineHeight: 1.45,
              letterSpacing: 0,
              color: "var(--color-ink-2)",
              overflowWrap: "anywhere",
            }}
          >
            {gap ? "Could not be tested from public pages" : `The role to reach: ${lead.role}`}
          </span>
        </h3>

        {gap ? (
          <div style={{ textAlign: "right", paddingTop: 4 }}>
            <Stamp kind="cut" rotate={-4} delay={320}>
              Gap report
            </Stamp>
            <div style={{ ...MICRO, fontWeight: 400, marginTop: 12 }}>{lead.prov} sources</div>
          </div>
        ) : (
          <div style={{ textAlign: "right" }}>
            <div
              style={{
                fontFamily: SERIF,
                fontSize: "clamp(28px, 2.4vw, 34px)",
                fontWeight: 500,
                lineHeight: 1,
                letterSpacing: "-0.012em",
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {lead.fit}
            </div>
            <div style={{ ...MICRO, fontWeight: 400, marginTop: 7 }}>
              Fit, {lead.prov} sources
            </div>
          </div>
        )}

        {gap ? (
          <p
            style={{
              gridColumn: "1 / -1",
              margin: 0,
              fontFamily: SANS,
              fontSize: "var(--text-note)",
              lineHeight: 1.5,
              color: "var(--color-ink-2)",
            }}
          >
            Delivered with what could not be tested, never padded with a guess. Counted separately.
          </p>
        ) : null}
      </header>

      {/* Why this lead: each criterion checked, its evidence, its confidence. */}
      <div data-proof="scroll" style={SECTION}>
        <Head col="Confidence">Why this lead</Head>
        <ul style={LIST}>
          {lead.why.map((w, i) => {
            const at = 140 + i * 130;
            return (
              <li
                key={w.t}
                style={{
                  display: "grid",
                  gridTemplateColumns: "18px minmax(0, 1fr) auto",
                  columnGap: 12,
                  alignItems: "start",
                  padding: "8px 0",
                }}
              >
                <span style={MARK_CELL}>
                  {w.inferred ? (
                    <InferTick delay={at} />
                  ) : (
                    <Tick size={16} kind={w.own ? "ink" : "check"} label={w.own ? "From your list" : "Checked"} delay={at} />
                  )}
                </span>
                <span style={{ minWidth: 0 }}>
                  {w.inferred ? (
                    <span className="mk-infer" style={delayStyle(at + 80, CLAIM)}>
                      {w.t}
                    </span>
                  ) : (
                    <span style={CLAIM}>{w.t}</span>
                  )}
                  <span style={EVIDENCE}>
                    {w.inferred ? <span style={{ fontWeight: 650 }}>Inferred. </span> : null}
                    {w.ev}
                  </span>
                </span>
                <span
                  style={{
                    paddingTop: 2,
                    fontFamily: SANS,
                    fontSize: 14.5,
                    fontWeight: 550,
                    lineHeight: 1.4,
                    fontVariantNumeric: "tabular-nums",
                    textAlign: "right",
                    color: w.inferred ? "var(--color-graphite)" : "var(--color-text)",
                  }}
                >
                  {w.c}
                  <span style={SR_ONLY}> confidence</span>
                </span>
              </li>
            );
          })}
        </ul>
      </div>

      {/* What we could not stand behind: each item cut in red, with its reason. */}
      <div data-proof="scroll" style={SECTION}>
        <Head>What we could not stand behind</Head>
        <ul style={LIST}>
          {lead.not.map((n, i) => (
            <li
              key={n.t}
              style={{
                display: "grid",
                gridTemplateColumns: "18px minmax(0, 1fr)",
                columnGap: 12,
                alignItems: "start",
                padding: "8px 0",
              }}
            >
              <span style={MARK_CELL}>
                <Tick size={16} kind="cut" label="Cut" delay={160 + i * 150} />
              </span>
              <span style={{ minWidth: 0 }}>
                <span style={CLAIM}>{n.t}</span>
                <span style={EVIDENCE}>{n.ev}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      {lead.close ? (
        <div style={SECTION}>
          <Head>What it would take to close</Head>
          <p style={{ ...CLAIM, margin: 0 }}>{lead.close.t}</p>
          <p style={{ ...EVIDENCE, margin: "3px 0 0" }}>{lead.close.ev}</p>
        </div>
      ) : null}

      {/* Signals: dated lines; the one reason to call takes the highlighter. */}
      <div data-proof="scroll" style={SECTION}>
        <Head col="When">Signals</Head>
        <ul style={LIST}>
          {lead.signals.map((s) => (
            <li
              key={s.t}
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) auto",
                columnGap: 16,
                alignItems: "baseline",
                padding: "7px 0",
              }}
            >
              <span style={{ minWidth: 0 }}>
                <span style={{ fontFamily: SERIF, fontSize: 16.5, lineHeight: 1.42 }}>
                  {s.call ? (
                    <Mark kind="signal" delay={220}>
                      {s.t}
                    </Mark>
                  ) : (
                    s.t
                  )}
                </span>
                <span
                  style={{
                    fontFamily: SANS,
                    fontSize: "var(--text-note)",
                    color: "var(--color-graphite)",
                  }}
                >
                  , {s.strength}
                </span>
                {s.call ? (
                  <span
                    style={{
                      display: "block",
                      marginTop: 3,
                      fontFamily: SANS,
                      fontSize: "var(--text-micro)",
                      fontWeight: 650,
                      color: "var(--color-text)",
                    }}
                  >
                    Reason to call.
                  </span>
                ) : null}
              </span>
              <span
                style={{
                  fontFamily: SANS,
                  fontSize: "var(--text-note)",
                  lineHeight: 1.4,
                  fontVariantNumeric: "tabular-nums",
                  textAlign: "right",
                  color: "var(--color-ink-2)",
                }}
              >
                {s.d}
              </span>
            </li>
          ))}
        </ul>
      </div>

      {/* Competitor view. */}
      <div style={{ ...SECTION, paddingBottom: 0 }}>
        <Head>Competitor view</Head>
        <p
          style={{
            margin: 0,
            fontFamily: SERIF,
            fontSize: 15.5,
            lineHeight: 1.5,
            color: "var(--color-ink-2)",
          }}
        >
          {lead.comp}
        </p>
      </div>
    </>
  );
}

/**
 * The pipeline's lead index beside the record it opens. The index is a sheet of
 * proof slips; the slip in hand is boxed in ink on the board's surface. Picking
 * one swaps the galley on the right: the criteria it met and how sure we are,
 * what we could not stand behind, the dated signals with the one reason to
 * call highlighted, and the competitor view. The lead that could not be
 * tested is stamped as a gap report, with what it would take to close.
 *
 * Export name and zero props are a contract: another route reuses this. It
 * renders sheets and a caption, with no ground of its own: the caller sets it
 * on the layout board (`className="board"`), as the product page does.
 */
export function LeadInspector() {
  const [picked, setPicked] = useState(0);
  const panelId = `${useId()}-lead`;
  const panel = useRef<HTMLDivElement>(null);
  const lead = LEADS[picked];

  // Below 1024px the record stacks under the index: bring it into view when a
  // pick would otherwise change something off the bottom of the screen.
  const pick = (i: number) => {
    setPicked(i);
    const el = panel.current;
    if (!el || el.getBoundingClientRect().top < innerHeight * 0.75) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
  };

  return (
    <figure style={{ margin: 0 }}>
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 5fr) minmax(0, 8fr)",
          gap: "clamp(16px, 2.2vw, 28px)",
          alignItems: "start",
        }}
      >
        <Index picked={picked} onPick={pick} panelId={panelId} />
        <div
          ref={panel}
          id={panelId}
          className="sheet"
          style={{
            minWidth: 0,
            padding: "clamp(16px, 3vw, 36px)",
            scrollMarginTop: "calc(var(--nav-h) + 16px)",
          }}
        >
          {/* Announce the switch, not the whole dossier: the panel below is
              remounted by key on every pick, and a live region on that much
              content reads the entire record aloud each time. */}
          <span aria-live="polite" style={SR_ONLY}>
            {`Showing ${lead.role === null ? `the gap report for ${lead.company}` : lead.company}.`}
          </span>
          <Detail key={picked} lead={lead} />
        </div>
      </div>
      <figcaption
        style={{
          margin: "14px 2px 0",
          fontFamily: SANS,
          fontSize: "var(--text-micro)",
          lineHeight: 1.45,
          color: "var(--color-graphite)",
        }}
      >
        Illustrative leads at invented companies. A public scout shows the role to reach, never
        the person.
      </figcaption>
    </figure>
  );
}
