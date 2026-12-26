"use client";

import type { ReactNode } from "react";

import { LIST, items, reasonToCall, timingUnknown, undecided } from "./LeadDossier";
import { mainRejection } from "./RejectedSet";
import type { Lead, Rejected } from "./types";

/**
 * What a finished scout learned about the search itself, as counts over its own closed codes: why
 * most companies were set aside, what public pages could not settle, how many companies have no
 * confirmed reason to call, and for how many nobody could look for one. No model sentence and no criterion's text is repeated here.
 */
export function learnedLines(leads: Lead[], rejected: Rejected[], unlisted: number): string[] {
  const out: string[] = [];
  const main = mainRejection(rejected, unlisted);
  if (main) {
    const reason = main.title.charAt(0).toLowerCase() + main.title.slice(1);
    const head = main.n * 2 > main.total ? "Most companies set aside" : "The commonest reason a company was set aside";
    out.push(`${head}: ${reason} (${main.n} of ${main.total}).`);
  }
  const companies = items<Lead>(leads);
  const of = (n: number) => `${n} of ${companies.length} ${companies.length === 1 ? "company" : "companies"}`;
  for (const [kind, words] of [["hard", "a must-have"], ["soft", "a preference"]] as const) {
    const n = companies.filter((lead) => undecided(lead).some((c) => c.kind === kind)).length;
    if (n) out.push(`Public pages could not settle ${words} at ${of(n)}.`);
  }
  const unknown = companies.filter((lead) => timingUnknown(lead)).length;
  const quiet = companies.filter((lead) => reasonToCall(lead) === null).length - unknown;
  if (quiet) out.push(`No confirmed reason to call was found at ${of(quiet)}.`);
  if (unknown) out.push(`Timing was not checked at ${of(unknown)}.`);
  return out;
}

export function Learned({ lines, disclosure }: { lines: string[]; disclosure: ReactNode }) {
  return (
    <section className="op-sheet" aria-labelledby="scout-learned">
      <h2 id="scout-learned" style={{ margin: "0 0 var(--space-3)", fontSize: "var(--text-h3)", fontWeight: 520 }}>
        What the scout learned
      </h2>
      {disclosure}
      <ul style={{ ...LIST, display: "grid", gap: "var(--space-2)", maxWidth: "68ch" }}>
        {lines.map((line) => (
          <li key={line} style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
            {line}
          </li>
        ))}
      </ul>
    </section>
  );
}
