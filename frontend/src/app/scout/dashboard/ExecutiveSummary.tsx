"use client";

import type { Lead, Rejected } from "../types";
import { fitWords, reasonToCall } from "../LeadDossier";
import { plural } from "../ui";

/** `unlisted`: companies set aside that the view does not list; they were considered all the same. */
export function ExecutiveSummary({ leads, rejected, unlisted }: { leads: Lead[]; rejected: Rejected[]; unlisted: number }) {
  const totalLeads = leads.length;
  // the same bar as the table's "Strong fit" word
  const highFitCount = leads.filter((l) => typeof l.confidence?.headline === "number" && fitWords(l.confidence.headline) === "Strong fit").length;
  // only a signal the scout confirmed at its source counts: the same bar as the highlighted reason to call
  const callCount = leads.filter((l) => reasonToCall(l) !== null).length;
  const setAside = rejected.length + unlisted;
  const totalEvaluated = totalLeads + setAside;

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
        <span className="op-stat-l">With a reason to call</span>
        <div className="op-stat-n"><span data-num>{callCount}</span></div>
        <p>{plural(callCount, "company has", "companies have")} a timing signal the scout confirmed at its source.</p>
      </div>

      <div className="op-stat">
        <span className="op-stat-l">Companies considered</span>
        <div className="op-stat-n">
          <span data-num>{totalEvaluated}</span>
          <small>in all</small>
        </div>
        <p>{setAside} of them were set aside, with the reason kept.</p>
      </div>
    </div>
  );
}
