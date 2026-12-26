import { useRef, useState, type CSSProperties, type KeyboardEvent } from "react";

import { Mark } from "@/components/Proof";

import {
  evidenceCounts,
  fitWords,
  hostOf,
  percent,
  proofAttr,
  reasonToCall,
  roleName,
  roleToReach,
  signalLabel,
  signalWhen,
  statusOf,
  strongestSignal,
  text,
  timingUnknown,
  whatToDo,
} from "./LeadDossier";
import { LeadMark } from "./OwnerActions";
import { SourceCredit } from "./SourceCredit";
import type { GoalSpec, Lead } from "./types";
import { DATA_FONT, buttonClass, toneColor } from "./ui";
import { DispositionTagger } from "./workflow/DispositionTagger";
import type { LeadDisposition } from "./workflow/workflowTypes";

/**
 * The companies as a proof table: one row each, in the engine's rank order. The company's name is
 * the row's control: it opens that company's dossier. The rows rove: one row is in the tab order,
 * Up and Down move to the next or previous row, Home and End to the first or last, and Enter or
 * Space on a row opens its dossier. Tab then goes through that row's own controls (its source
 * link, the triage buttons and, for the scout's owner, the fit marks) before it leaves the table. The one reason to get in touch now carries
 * the highlighter, at most one per row; a signal whose page could not be read is named plainly and
 * said to be unconfirmed, never highlighted. The table scrolls sideways inside its own focusable
 * region on a narrow screen, never the page.
 *
 * No "use client": the handler comes from `LeadViews`, the client component that owns the tabs.
 */

/**
 * "What its site says it does": the description is the company's own words, read from its pages,
 * not Phiuto's. A table cell cannot hold the labelled "Read from" frame, so its column header is
 * its label (a `th scope="col"`, read with every cell); the dossier sets the full text in the frame.
 */
const DESCRIPTION = "What its site says it does";
const HEADERS = ["Company", DESCRIPTION, "The role to reach", "What to do", "Fit", "Strongest timing signal", "Evidence"] as const;

const CELL: CSSProperties = { fontFamily: "var(--font-sans)", lineHeight: 1.4, color: "var(--color-text)" };
const QUIET: CSSProperties = { display: "block", marginTop: 3, fontSize: "var(--text-note)", color: "var(--color-graphite)" };

/** One line of a description: the dossier carries the rest, in its labelled frame. */
const GLYPH = {
  check: "M3.5 10.8 L8 15.2 L16.5 5",
  infer: "M3.5 15.5 L10 5 L16.5 15.5",
  cut: "M5 5 L15 15 M15 5 L5 15",
} as const;

/**
 * The evidence column, the signature at table size: a tick for what was checked against a page, a caret for
 * what was inferred, a cross for what could not be verified, each with its count. A kind with none is left
 * out; the words are said once for a reader who does not see the marks.
 */
function Evidence({ lead }: { lead: Lead }) {
  const counts = evidenceCounts(lead);
  const kinds = (["check", "infer", "cut"] as const).flatMap((kind) => {
    const n = kind === "check" ? counts.checked : kind === "infer" ? counts.inferred : counts.cut;
    return n > 0 ? [{ kind, n }] : [];
  });
  if (!kinds.length) return <span style={QUIET}>None yet</span>;
  const words = kinds.map(({ kind, n }) => `${n} ${kind === "check" ? "checked" : kind === "infer" ? "inferred" : "could not be verified"}`).join(", ");
  return (
    <span className="op-ev" role="img" aria-label={words} title={words}>
      {kinds.map(({ kind, n }) => (
        <span key={kind} data-kind={kind}>
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d={GLYPH[kind]} />
          </svg>
          <span data-num>{n}</span>
        </span>
      ))}
    </span>
  );
}

const CLAMP: CSSProperties = {
  display: "-webkit-box",
  WebkitLineClamp: 1,
  WebkitBoxOrient: "vertical",
  overflow: "hidden",
  maxWidth: "34ch",
  color: "var(--color-ink-2)",
};

export function LeadTable({
  leads,
  goal,
  still,
  onOpen,
  openId = null,
  compact = false,
  dispositions,
  onDispositionChange,
}: {
  leads: Lead[];
  goal: GoalSpec | null;
  /** The run has ended: the highlighter is simply there, drawn and still. */
  still: boolean;
  onOpen: (id: string) => void;
  /** The company whose dossier is open: its row is marked, for the eye and as `aria-current`. */
  openId?: string | null | undefined;
  /** The dossier sits beside the table: the long description column leaves (the dossier sets it in full). */
  compact?: boolean | undefined;
  dispositions?: Record<string, LeadDisposition> | undefined;
  onDispositionChange?: ((leadId: string, status: LeadDisposition | null) => void) | undefined;
}) {
  const role = roleName(roleToReach(goal));
  const body = useRef<HTMLTableSectionElement>(null);
  // the row that holds the tab stop: the last one focused, else the first
  const [stop, setStop] = useState<string | null>(null);
  const stopId = leads.some((lead) => lead.id === stop) ? stop : (leads[0]?.id ?? null);
  const headers = compact ? HEADERS.filter((h) => h !== DESCRIPTION) : HEADERS;

  const onNameKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const last = leads.length - 1;
    let next: number;
    if (e.key === "ArrowDown") next = Math.min(i + 1, last);
    else if (e.key === "ArrowUp") next = Math.max(i - 1, 0);
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = last;
    else return;
    e.preventDefault();
    body.current?.querySelectorAll<HTMLButtonElement>("button[data-open-lead]")[next]?.focus();
  };

  return (
    <div data-scroll-x tabIndex={0} role="region" aria-label="The companies, as a table. Scrolls sideways on a narrow screen.">
      <table className="proof-table" data-proof={proofAttr(still)} style={{ minWidth: compact ? 720 : 960 }}>
        <caption style={{ ...QUIET, display: "table-caption", textAlign: "left", captionSide: "bottom", padding: "var(--space-3) 12px 0" }}>
          Choose a company to open its dossier. Public scouts show the role to reach, not names. Evidence: a tick is checked against a page the scout opened, a caret is inferred, a cross could not be verified.
        </caption>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h} scope="col" style={h === "Fit" ? { textAlign: "right" } : undefined}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody ref={body}>
          {leads.map((lead, i) => {
            const call = reasonToCall(lead);
            const unconfirmed = call ? null : strongestSignal(lead);
            const toDo = whatToDo(lead);
            const standing = statusOf(lead);
            const fit = lead.confidence?.headline;
            const shown = typeof fit === "number" ? percent(fit) : "";
            const host = hostOf(lead.company.website);
            return (
              <tr key={lead.id} className="table-row" data-open={openId === lead.id ? "" : undefined}>
                <th scope="row" style={{ ...CELL, fontSize: 14.5, fontWeight: 400, whiteSpace: "normal", borderBottom: "1px solid var(--color-hairline)", padding: "10px 12px", verticalAlign: "top" }}>
                  <button
                    type="button"
                    className={`${buttonClass("inline")} op-name`}
                    data-open-lead={lead.id}
                    aria-current={openId === lead.id ? "true" : undefined}
                    tabIndex={lead.id === stopId ? 0 : -1}
                    onFocus={() => setStop(lead.id)}
                    onKeyDown={(e) => onNameKey(e, i)}
                    onClick={() => onOpen(lead.id)}
                    style={{ fontFamily: "var(--font-serif)", fontSize: 16, fontWeight: 520, textAlign: "left", overflowWrap: "anywhere" }}
                  >
                    {lead.company.name}
                  </button>
                  {host ? <span style={{ ...QUIET, fontFamily: DATA_FONT }}>{host}</span> : null}
                  <SourceCredit company={lead.company} focusable={lead.id === stopId} style={QUIET} />
                  {standing.tone !== "ink" ? <span style={{ ...QUIET, color: toneColor(standing.tone) }}>{standing.text}</span> : null}
                  {onDispositionChange && (
                    <div style={{ marginTop: 6 }}>
                      <DispositionTagger
                        leadId={lead.id}
                        currentStatus={dispositions?.[lead.id]}
                        onStatusChange={onDispositionChange}
                        focusable={lead.id === stopId}
                        compact
                      />
                    </div>
                  )}
                  <LeadMark lead={lead.id} company={lead.company.name} focusable={lead.id === stopId} />
                </th>
                {compact ? null : (
                  <td style={CELL}>{text(lead.company.description) ? <span style={CLAMP}>{text(lead.company.description)}</span> : <span style={QUIET}>Not stated</span>}</td>
                )}
                <td style={CELL}>{role || <span style={QUIET}>Not settled</span>}</td>
                <td style={CELL}>{toDo || <span style={QUIET}>Not routed</span>}</td>
                <td style={{ ...CELL, textAlign: "right", whiteSpace: "nowrap" }}>
                  {shown ? (
                    <>
                      <span style={{ display: "block", fontWeight: 600 }}>{fitWords(lead)}</span>
                      <span data-num style={{ ...QUIET, display: "block" }}>
                        {shown}
                      </span>
                    </>
                  ) : (
                    <span style={QUIET}>Not scored</span>
                  )}
                </td>
                <td style={CELL}>
                  {call ? (
                    <>
                      <Mark kind="signal" delay={180 + Math.min(i, 10) * 120}>
                        {signalLabel(call)}
                      </Mark>
                      <span style={QUIET}>{signalWhen(call)}</span>
                    </>
                  ) : unconfirmed ? (
                    <>
                      {signalLabel(unconfirmed)}
                      <span style={QUIET}>{signalWhen(unconfirmed)}, not confirmed</span>
                    </>
                  ) : (
                    <span style={QUIET}>{timingUnknown(lead) ? "Timing not checked" : "No live signal yet"}</span>
                  )}
                </td>
                <td style={CELL}>
                  <Evidence lead={lead} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
