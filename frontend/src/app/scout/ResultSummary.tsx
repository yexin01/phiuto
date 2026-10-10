"use client";

import type { Lead, Rejected } from "./types";
import { fits } from "./LeadDossier";

/** The first useful answer: what to inspect next, before the run trace and model reading. */
export function ResultSummary({ leads, rejected }: { leads: Lead[]; rejected: Rejected[] }) {
  const fitting = leads.filter(fits);
  const visible = [...fitting].sort((a, b) => a.rank - b.rank).slice(0, 3);
  if (!visible.length && !rejected.length) return null;

  return (
    <section className="op-sheet" aria-labelledby="scout-result-summary">
      <h2 id="scout-result-summary" style={{ margin: "0 0 var(--space-2)", fontSize: "var(--text-h3)", fontWeight: 520 }}>
        Start here
      </h2>
      <p style={{ margin: "0 0 var(--space-4)", color: "var(--color-ink-2)", maxWidth: "68ch" }}>
        {fitting.length
          ? "The strongest are below. Open a card to inspect the evidence and gaps."
          : "No company is settled enough to recommend yet. The search record below shows what was checked and where evidence stopped."}
      </p>
      {visible.length ? (
        <div className="op-start">
          {visible.map((lead) => (
            <article key={lead.id}>
              <strong style={{ overflowWrap: "anywhere" }}>{lead.company.name || lead.company.domain}</strong>
              <span style={{ color: "var(--color-ink-2)", fontSize: "var(--text-note)" }}>
                {lead.signals[0]?.summary || lead.why[0] || "Company fit needs review"}
              </span>
              <span style={{ color: "var(--color-graphite)", fontSize: "var(--text-micro)" }}>
                {evidenceCount(lead)} {evidenceCount(lead) === 1 ? "source" : "sources"} behind this result
              </span>
            </article>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function evidenceCount(lead: Lead): number {
  return [
    ...lead.company.evidence,
    ...lead.criteria.flatMap((criterion) => criterion.evidence),
    ...lead.signals.flatMap((signal) => signal.evidence),
  ].length;
}
