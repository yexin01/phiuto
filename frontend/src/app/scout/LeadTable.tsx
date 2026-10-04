import type { CSSProperties } from "react";

import { Mark } from "@/components/Proof";

import {
  ROUTE_LABEL,
  fitWords,
  hostOf,
  percent,
  proofAttr,
  reasonToCall,
  roleName,
  roleToReach,
  routeOf,
  signalLabel,
  signalWhen,
  statusOf,
  strongestSignal,
  text,
} from "./LeadDossier";
import type { GoalSpec, Lead } from "./types";
import { DATA_FONT, buttonClass, toneColor } from "./ui";
import { DispositionTagger } from "./workflow/DispositionTagger";
import type { LeadDisposition } from "./workflow/workflowTypes";

/**
 * The companies as a proof table: one row each, in the engine's rank order. The company's name is
 * the row's control: it opens that company's dossier. The one reason to get in touch now carries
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
const HEADERS = ["Company", "What its site says it does", "The role to reach", "What to do", "Fit", "Strongest timing signal"] as const;

const CELL: CSSProperties = { fontFamily: "var(--font-sans)", lineHeight: 1.4, color: "var(--color-text)" };
const QUIET: CSSProperties = { display: "block", marginTop: 3, fontSize: "var(--text-note)", color: "var(--color-graphite)" };

/** One line of a description: the dossier carries the rest, in its labelled frame. */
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
  dispositions,
  onDispositionChange,
}: {
  leads: Lead[];
  goal: GoalSpec | null;
  /** The run has ended: the highlighter is simply there, drawn and still. */
  still: boolean;
  onOpen: (id: string) => void;
  dispositions?: Record<string, LeadDisposition> | undefined;
  onDispositionChange?: ((leadId: string, status: LeadDisposition | null) => void) | undefined;
}) {
  const role = roleName(roleToReach(goal));
  return (
    <div data-scroll-x tabIndex={0} role="region" aria-label="The companies, as a table. Scrolls sideways on a narrow screen.">
      <table className="proof-table" data-proof={proofAttr(still)} style={{ minWidth: 880 }}>
        <caption style={{ ...QUIET, textAlign: "left", captionSide: "bottom", padding: "var(--space-3) 14px 0" }}>
          Choose a company to open its dossier. Public scouts show the role to reach, not names.
        </caption>
        <thead>
          <tr>
            {HEADERS.map((h) => (
              <th key={h} scope="col" style={h === "Fit" ? { textAlign: "right" } : undefined}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {leads.map((lead, i) => {
            const call = reasonToCall(lead);
            const unconfirmed = call ? null : strongestSignal(lead);
            const route = routeOf(lead);
            const standing = statusOf(lead);
            const fit = lead.confidence?.headline;
            const shown = typeof fit === "number" ? percent(fit) : "";
            const host = hostOf(lead.company.website);
            return (
              <tr key={lead.id} className="table-row">
                <th scope="row" style={{ ...CELL, fontSize: 14.5, fontWeight: 400, whiteSpace: "normal", borderBottom: "1px solid var(--color-hairline)", padding: "13px 14px", verticalAlign: "top" }}>
                  <button
                    type="button"
                    className={buttonClass("inline")}
                    onClick={() => onOpen(lead.id)}
                    style={{ fontFamily: "var(--font-serif)", fontSize: 16.5, fontWeight: 520, textAlign: "left", overflowWrap: "anywhere" }}
                  >
                    {lead.company.name}
                  </button>
                  {host ? <span style={{ ...QUIET, fontFamily: DATA_FONT }}>{host}</span> : null}
                  {standing.tone !== "ink" ? <span style={{ ...QUIET, color: toneColor(standing.tone) }}>{standing.text}</span> : null}
                  {onDispositionChange && (
                    <div style={{ marginTop: 6 }}>
                      <DispositionTagger
                        leadId={lead.id}
                        currentStatus={dispositions?.[lead.id]}
                        onStatusChange={onDispositionChange}
                        compact
                      />
                    </div>
                  )}
                </th>
                <td style={CELL}>{text(lead.company.description) ? <span style={CLAMP}>{text(lead.company.description)}</span> : <span style={QUIET}>Not stated</span>}</td>
                <td style={CELL}>{role || <span style={QUIET}>Not settled</span>}</td>
                <td style={CELL}>{route ? ROUTE_LABEL[route] : <span style={QUIET}>Not routed</span>}</td>
                <td style={{ ...CELL, textAlign: "right", whiteSpace: "nowrap" }}>
                  {shown ? (
                    <>
                      <span style={{ display: "block", fontWeight: 600 }}>{fitWords(fit as number)}</span>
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
                    <span style={QUIET}>No live signal yet</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
