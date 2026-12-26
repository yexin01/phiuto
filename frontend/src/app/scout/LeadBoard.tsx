import { useId } from "react";

import { Mark } from "@/components/Proof";

import { LIST, ROUTE_LABEL, ROUTE_ORDER, fitWords, percent, proofAttr, reasonToCall, routeOf, signalLabel, signalWhen, statusOf, strongestSignal } from "./LeadDossier";
import type { Lead, Route } from "./types";
import { Micro, buttonClass, plural, toneColor } from "./ui";
import { SourceCredit } from "./SourceCredit";
import { DispositionTagger } from "./workflow/DispositionTagger";
import type { LeadDisposition } from "./workflow/workflowTypes";

/**
 * The companies by what to do with them: the layout board, one ruled column per route that has a
 * company in it, most urgent first, each column a sheet of paper on the board. A company is a ruled
 * line (its name opens the dossier) with its fit and the one reason to get in touch now under the
 * highlighter; a signal whose page could not be read is named plainly and said to be unconfirmed,
 * never highlighted. No icons, and no grid of identical bordered cards (DESIGN.md).
 *
 * Each column is headed at h3, under the "Companies to work" sheet's h2, and labelled by it.
 *
 * No "use client": the handler comes from `LeadViews`.
 */

type Column = { key: Route | "none"; label: string; leads: Lead[] };

function columnsOf(leads: Lead[]): Column[] {
  const by = new Map<Route | "none", Lead[]>();
  for (const lead of leads) {
    const key = routeOf(lead) ?? "none";
    by.set(key, [...(by.get(key) ?? []), lead]);
  }
  const columns: Column[] = ROUTE_ORDER.flatMap((route) => {
    const inRoute = by.get(route);
    return inRoute ? [{ key: route, label: ROUTE_LABEL[route], leads: inRoute }] : [];
  });
  const none = by.get("none");
  return none ? [...columns, { key: "none", label: "Not routed yet", leads: none }] : columns;
}

const QUIET_NOTE = { fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-graphite)" } as const;

export function LeadBoard({
  leads,
  still,
  onOpen,
  dispositions,
  onDispositionChange,
}: {
  leads: Lead[];
  /** The run has ended: the highlighter is simply there, drawn and still. */
  still: boolean;
  onOpen: (id: string) => void;
  dispositions?: Record<string, LeadDisposition> | undefined;
  onDispositionChange?: ((leadId: string, status: LeadDisposition | null) => void) | undefined;
}) {
  const base = useId();
  const columns = columnsOf(leads);
  return (
    <div
      className="board"
      data-proof={proofAttr(still)}
      style={{
        padding: "clamp(10px, 2vw, 20px)",
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(230px, 100%), 1fr))",
        gap: "clamp(10px, 1.6vw, 18px)",
        alignItems: "start",
      }}
    >
      {columns.map((column, c) => {
        const headingId = `${base}-${column.key}`;
        return (
          <section key={column.key} className="sheet" aria-labelledby={headingId} style={{ minWidth: 0, padding: "var(--space-4)" }}>
            <h3 id={headingId} style={{ margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650, lineHeight: 1.3 }}>
              {column.label}
            </h3>
            <Micro style={{ margin: "2px 0 var(--space-3)" }}>{plural(column.leads.length, "company", "companies")}</Micro>
            <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
              {column.leads.map((lead, i) => {
                const call = reasonToCall(lead);
                const unconfirmed = call ? null : strongestSignal(lead);
                const fit = lead.confidence?.headline;
                const shown = typeof fit === "number" ? percent(fit) : "";
                const standing = statusOf(lead);
                return (
                  <li key={lead.id} style={{ padding: "var(--space-3) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 }}>
                    <button
                      type="button"
                      className={buttonClass("inline")}
                      data-open-lead={lead.id}
                      onClick={() => onOpen(lead.id)}
                      style={{ fontFamily: "var(--font-serif)", fontSize: 16.5, fontWeight: 520, lineHeight: 1.3, textAlign: "left", overflowWrap: "anywhere" }}
                    >
                      {lead.company.name}
                    </button>
                    <SourceCredit company={lead.company} style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-graphite)" }} />
                    {onDispositionChange && (
                      <div style={{ marginTop: 4 }}>
                        <DispositionTagger
                          leadId={lead.id}
                          currentStatus={dispositions?.[lead.id]}
                          onStatusChange={onDispositionChange}
                          compact
                        />
                      </div>
                    )}
                    <span style={{ display: "block", marginTop: 3, fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-ink-2)" }}>
                      {standing.tone === "ink" ? null : <span style={{ color: toneColor(standing.tone) }}>{standing.text}. </span>}
                      {shown ? (
                        <>
                          {fitWords(lead) ? `${fitWords(lead)}, ` : "Fit "}
                          <span data-num>{shown}</span>
                        </>
                      ) : (
                        "Fit not scored"
                      )}
                    </span>
                    <span style={{ display: "block", marginTop: "var(--space-2)", fontFamily: "var(--font-serif)", fontSize: 15, lineHeight: 1.45 }}>
                      {call ? (
                        <>
                          <Mark kind="signal" delay={200 + Math.min(c * 3 + i, 12) * 110}>
                            {signalLabel(call)}
                          </Mark>
                          <span style={{ display: "block", ...QUIET_NOTE }}>{signalWhen(call)}</span>
                        </>
                      ) : unconfirmed ? (
                        <>
                          {signalLabel(unconfirmed)}
                          <span style={{ display: "block", ...QUIET_NOTE }}>{signalWhen(unconfirmed)}, not confirmed</span>
                        </>
                      ) : (
                        <span style={QUIET_NOTE}>No live signal yet</span>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
