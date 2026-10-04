"use client";

import type { Lead, Rejected } from "./types";
import { fits } from "./LeadDossier";
import { plural } from "./ui";

const SUMMARY_STYLE = {
  padding: "clamp(16px, 3vw, 32px)",
  border: "1px solid var(--color-pencil)",
  background: "var(--color-paper)",
  minWidth: 0,
};

/** The first useful answer: what to inspect next, before the run trace and model reading. */
export function ResultSummary({ leads, rejected }: { leads: Lead[]; rejected: Rejected[] }) {
  const fitting = leads.filter(fits);
  const visible = [...fitting].sort((a, b) => a.rank - b.rank).slice(0, 3);
  if (!visible.length && !rejected.length) return null;

  return (
    <section className="sheet" aria-labelledby="scout-result-summary" style={SUMMARY_STYLE}>
      <h2 id="scout-result-summary" style={{ margin: "0 0 var(--space-2)", fontSize: "var(--text-h3)", fontWeight: 520 }}>
        Start here
      </h2>
      <p style={{ margin: "0 0 var(--space-4)", color: "var(--color-ink-2)", maxWidth: "68ch" }}>
        {fitting.length
          ? `${plural(fitting.length, "company is", "companies are")} the strongest starting point. Open a card below to inspect the evidence and gaps.`
          : "No company is settled enough to recommend yet. The search record below shows what was checked and where evidence stopped."}
      </p>
      {visible.length ? (
        <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "var(--space-3)" }}>
          {visible.map((lead) => (
            <article key={lead.id} style={{ display: "grid", gap: "var(--space-2)", padding: "var(--space-3)", border: "1px solid var(--color-hairline)" }}>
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
