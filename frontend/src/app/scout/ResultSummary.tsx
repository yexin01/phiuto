"use client";

import { useId, type ReactNode } from "react";

import { anySource, checkedSource, fits, hostOf, lines, reasonToCall, signalLabel, sourceCount, text } from "./LeadDossier";
import type { Lead, Rejected } from "./types";
import { plural } from "./ui";

/** The first useful answer: what to inspect next, before the run trace and model reading. */
export function ResultSummary({
  leads,
  rejected,
  disclosure,
  onOpen,
}: {
  leads: Lead[];
  rejected: Rejected[];
  /** The results' one AI disclosure, when this is the first results heading on the screen. */
  disclosure: ReactNode;
  /** Opens a company's dossier; `from` takes the focus back when the dossier is closed. */
  onOpen: (id: string, from: HTMLElement) => void;
}) {
  const fitting = leads.filter(fits);
  const visible = [...fitting].sort((a, b) => a.rank - b.rank).slice(0, 3);
  if (!visible.length && !rejected.length) return null;

  return (
    <section className="op-sheet" aria-labelledby="scout-result-summary">
      <h2 id="scout-result-summary" style={{ margin: "0 0 var(--space-2)", fontSize: "var(--text-h3)", fontWeight: 520 }}>
        Start here
      </h2>
      {disclosure}
      <p style={{ margin: "0 0 var(--space-4)", color: "var(--color-ink-2)", maxWidth: "68ch" }}>
        {fitting.length
          ? "The strongest are below. Open a card to inspect the evidence and gaps."
          : "No company is settled enough to recommend yet. The search record below shows what was checked and where evidence stopped."}
      </p>
      {visible.length ? (
        <div className="op-start">
          {visible.map((lead) => (
            <Card key={lead.id} lead={lead} onOpen={onOpen} />
          ))}
        </div>
      ) : null}
    </section>
  );
}

/** A company as one button that opens its dossier. Its name and the action are what it is called. */
function Card({ lead, onOpen }: { lead: Lead; onOpen: (id: string, from: HTMLElement) => void }) {
  const id = useId();
  const reading = readingOf(lead);
  return (
    <button
      type="button"
      className="op-start-card"
      aria-labelledby={`${id}-name ${id}-go`}
      aria-describedby={`${id}-why ${id}-count`}
      onClick={(e) => onOpen(lead.id, e.currentTarget)}
    >
      <strong id={`${id}-name`}>{lead.company.name || lead.company.domain}</strong>
      <span id={`${id}-why`} className={reading.from ? "op-start-why" : undefined}>
        {reading.from ? <span className="op-start-from">{reading.from}</span> : null}
        <span>{reading.words}</span>
      </span>
      <span id={`${id}-count`} className="op-start-count">{plural(sourceCount(lead), "source")} behind this result</span>
      <span id={`${id}-go`} className="op-start-go">
        Open the evidence and gaps
      </span>
    </button>
  );
}

/**
 * The one reading under a company: its confirmed reason to call, else the scout's own reading of why it
 * fits. Both are words the engine or a model wrote, so `from` says which, and where it was read.
 */
function readingOf(lead: Lead): { from: string; words: string } {
  const call = reasonToCall(lead);
  if (call && text(call.summary)) {
    const read = checkedSource(call.evidence);
    const seen = read ?? anySource(call.evidence);
    const where = seen ? `, ${read ? "read from" : "from a search result on"} ${hostOf(seen.url)}` : "";
    return { from: `${signalLabel(call)}${where}`, words: text(call.summary) };
  }
  const why = lines(lead.why)[0];
  return why ? { from: "The scout's reading", words: why } : { from: "", words: "Company fit needs review" };
}
