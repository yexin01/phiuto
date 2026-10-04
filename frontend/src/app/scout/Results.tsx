"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

import { GapReport } from "./GapReport";
import { InsightsNarrative } from "./InsightsNarrative";
import { ExecutiveSummary } from "./dashboard/ExecutiveSummary";
import { StillProof, fits, items } from "./LeadDossier";
import { LeadViews } from "./LeadViews";
import { RejectedSet } from "./RejectedSet";
import { ResultSummary } from "./ResultSummary";
import { StudiesPanel, hasStudies, studyShown } from "./StudiesPanel";
import { TERMINAL_STATUSES, type Lead, type PublicRun, type Rejected } from "./types";
import { plural } from "./ui";

/**
 * What a scout found, section by section, each appearing as its data arrives: what we understood
 * (the seller model), what buyers say (the studies), the companies to work, the ones set aside,
 * and — once the run has ended — how the search went. Each section is a sheet for the run
 * screen's layout board: mount `<Results>` directly on that `.board`, not inside another sheet.
 * Every heading is an h2 that carries its own weight (no eyebrow, DESIGN.md). While the run is
 * live, a section's marks draw once as it scrolls into view; once the run has ended (a finished or
 * reopened scout) everything is drawn and still (DESIGN.md "The live scout").
 *
 * The run arrives already cleaned for a visitor (`publicRun`, scoutReducer.ts); money and people
 * are absent from its type. It holds nothing itself; "use client" marks it as the results' entry:
 * everything under it (the kit in LeadDossier.tsx, ui.tsx's helpers) runs in the client tree.
 */

/**
 * The results are a language model's reading of public pages, and the visitor is told so once,
 * under the first results heading on the screen, whichever section that is (ledger Ruling 66d,
 * F4 brief Revision 7). The run screen does not repeat it.
 */
const AI_DISCLOSURE = "Written by an AI language model from public pages. It can be wrong.";

type Section = "model" | "studies" | "leads" | "rejected" | "gap";

const H2: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 520,
  lineHeight: 1.18,
  margin: "0 0 var(--space-2)",
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  lineHeight: 1.5,
  color: "var(--color-ink-2)",
  maxWidth: "68ch",
  margin: "0 0 var(--space-6)",
};

const DISCLOSURE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
  maxWidth: "68ch",
  margin: "0 0 var(--space-3)",
};

function Sheet({ title, lede, disclose, children }: { title: string; lede?: ReactNode; disclose: boolean; children: ReactNode }) {
  const headingId = useId();
  return (
    <section className="sheet" aria-labelledby={headingId} style={{ padding: "clamp(16px, 3vw, 32px)", minWidth: 0 }}>
      <h2 id={headingId} style={lede || disclose ? H2 : { ...H2, marginBottom: "var(--space-6)" }}>
        {title}
      </h2>
      {disclose ? <p style={lede ? DISCLOSURE : { ...DISCLOSURE, marginBottom: "var(--space-6)" }}>{AI_DISCLOSURE}</p> : null}
      {lede ? <p style={LEDE}>{lede}</p> : null}
      {children}
    </section>
  );
}

/** How many of the companies fit, and how many more did not settle: counts the run produced. */
function leadsLede(leads: Lead[]): string {
  const fitting = leads.filter(fits).length;
  const unsettled = leads.length - fitting;
  if (!fitting) return `${plural(unsettled, "company was", "companies were")} checked but not settled from public pages.`;
  const head = `${plural(fitting, "company fits", "companies fit")}.`;
  return unsettled ? `${head} ${plural(unsettled, "more was", "more were")} checked but not settled from public pages.` : head;
}

export function Results({ run }: { run: PublicRun }) {
  const result = run.result;
  const model = run.model;
  const leads = items<Lead>(result?.leads);
  const rejected = items<Rejected>(result?.rejected);
  const finished = TERMINAL_STATUSES.includes(run.status);
  const studies = result?.studies;

  // each section appears once its data exists; the first one on the screen carries the disclosure
  const shown: Record<Section, boolean> = {
    model: Boolean(model),
    studies: hasStudies(studies),
    leads: leads.length > 0 || (finished && Boolean(result)),
    rejected: rejected.length > 0,
    gap: finished && Boolean(result?.gap_report),
  };
  const first = (Object.keys(shown) as Section[]).find((section) => shown[section]) ?? null;

  return (
    <div style={{ display: "grid", gap: "clamp(10px, 2.2vw, 28px)", minWidth: 0 }}>
      {(leads.length > 0 || (finished && Boolean(result))) ? <ResultSummary leads={leads} rejected={rejected} /> : null}

      {model ? (
        <Sheet title="What we understood" disclose={first === "model"}>
          <StillProof still={finished}>
            {(still) => <InsightsNarrative model={model} goal={run.goal} strategy={run.strategy} website={run.website} still={still} />}
          </StillProof>
        </Sheet>
      ) : null}

      {shown.studies ? (
        <Sheet title={studyShown(studies, "reddit") ? "What buyers say" : "What the scout found on LinkedIn"} disclose={first === "studies"}>
          <StudiesPanel studies={studies} />
        </Sheet>
      ) : null}

      {shown.leads ? (
        <Sheet
          title="Companies to work"
          disclose={first === "leads"}
          lede={
            leads.length
              ? `${leadsLede(leads)} Public scouts show companies and the role to reach, never names.`
              : `The scout found no company that fits closely enough to show.${result?.gap_report ? " How the search went, below, says why." : ""}`
          }
        >
          {leads.length ? (
            <>
              <ExecutiveSummary leads={leads} rejected={rejected} />
              <LeadViews leads={leads} goal={run.goal} live={!finished} />
            </>
          ) : null}
        </Sheet>
      ) : null}

      {shown.rejected ? (
        <Sheet
          title="Set aside"
          disclose={first === "rejected"}
          lede={`${plural(rejected.length, "company", "companies")} the scout checked and did not take further, by why.`}
        >
          <RejectedSet rejected={rejected} />
        </Sheet>
      ) : null}

      {finished && result?.gap_report ? (
        <Sheet title="How the search went" disclose={first === "gap"}>
          <GapReport report={result.gap_report} />
        </Sheet>
      ) : null}
    </div>
  );
}
