"use client";

import type { Lead, Rejected } from "../types";
import { fitWords } from "../LeadDossier";
import { plural } from "../ui";

export function ExecutiveSummary({ leads, rejected }: { leads: Lead[]; rejected: Rejected[] }) {
  const totalLeads = leads.length;
  // the same bar as the table's "Strong fit" word
  const highFitCount = leads.filter((l) => typeof l.confidence?.headline === "number" && fitWords(l.confidence.headline) === "Strong fit").length;
  const triggerCount = leads.filter((l) => l.signals && l.signals.length > 0).length;
  const totalEvaluated = totalLeads + rejected.length;

  return (
    <div className="op-stats" aria-label="Counts for this run">
      <div className="op-stat">
        <span className="op-stat-l">Strong fits</span>
        <div className="op-stat-n">
          <span data-num>{highFitCount}</span>
          <small>/ {totalLeads} total</small>
        </div>
        <p>Fit judged against your brief. Open a company to see the evidence.</p>
      </div>

      <div className="op-stat">
        <span className="op-stat-l">With a timing signal</span>
        <div className="op-stat-n"><span data-num>{triggerCount}</span></div>
        <p>{plural(triggerCount, "company has", "companies have")} a dated signal, such as hiring or a leadership change.</p>
      </div>

      <div className="op-stat">
        <span className="op-stat-l">Companies considered</span>
        <div className="op-stat-n">
          <span data-num>{totalEvaluated}</span>
          <small>in all</small>
        </div>
        <p>{rejected.length} of them were set aside, with the reason kept.</p>
      </div>
    </div>
  );
}
