"use client";

import { useId, useRef, type CSSProperties, type ReactNode } from "react";

import { HeldBackNote, MarketSize, StackSummary, runExtras } from "./extras";
import { GapReport } from "./GapReport";
import { InsightsNarrative } from "./InsightsNarrative";
import { Learned, learnedLines } from "./Learned";
import { ExecutiveSummary } from "./dashboard/ExecutiveSummary";
import { StillProof, fits, items } from "./LeadDossier";
import { LeadViews, type LeadViewsHandle } from "./LeadViews";
import { OwnedScout, ScoutForNewCompanies } from "./OwnerActions";
import { RejectedSet } from "./RejectedSet";
import { assessedAny, couldNotFinish } from "./rejections/groups.ts";
import { ResultSummary } from "./ResultSummary";
import { ScoutAgainLink, TRY_AGAIN } from "./ScoutAgainLink";
import { StudiesPanel, hasStudies, studyShown } from "./StudiesPanel";
import { TERMINAL_STATUSES, type Lead, type PublicRun, type Rejected } from "./types";
import { buttonClass, plural } from "./ui";
import { GATE_STOP_WORDS, gateStopOf } from "./words.ts";

/**
 * What a scout found, section by section, each appearing as its data arrives: where to start, the
 * companies to work, what we understood (the seller model), the market's figures, what people say
 * (the studies), the ones set aside, and — once the run has ended — what the scout learned and how
 * the search went. A scout the understanding gate stopped says so instead of showing an empty search.
 * Each section is a sheet for the run screen's layout board: mount `<Results>` directly on that
 * `.board`, not inside another sheet.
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

type Section = "gate" | "start" | "learned" | "leads" | "model" | "market" | "studies" | "rejected" | "gap";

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
    <section className="op-sheet" aria-labelledby={headingId}>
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
  // companies the visitor left out: the view counts them and names none
  const unlisted = result?.hidden_rejected ?? 0;
  const finished = TERMINAL_STATUSES.includes(run.status);
  const studies = result?.studies;
  const extras = runExtras(result);
  // the gate stopped the scout before any search: there is no list, and "nothing fit" would be false
  const gate = gateStopOf(result);
  const listed = !gate && (leads.length > 0 || (finished && Boolean(result)));
  // nothing was kept because the scout could not do the work: no finding about the market, and worth running again
  const unfinished = run.status === "done" && couldNotFinish(result);
  const learned = finished && !gate ? learnedLines(leads, rejected, unlisted) : [];
  // the cards above the list open the dossier inside it
  const views = useRef<LeadViewsHandle>(null);

  // each section appears once its data exists
  // in the order they are laid out: the first one shown that a model wrote into carries the disclosure
  const shown: Record<Section, boolean> = {
    gate: gate !== null,
    // with no company that fits it points at what was checked, so only where something was
    start: listed && (leads.some(fits) || (rejected.length > 0 && assessedAny(leads, rejected))),
    learned: learned.length > 0,
    leads: listed,
    model: Boolean(model),
    market: extras.marketSize.length > 0 || extras.marketContext.length > 0,
    studies: hasStudies(studies),
    rejected: rejected.length > 0,
    gap: finished && Boolean(result?.gap_report),
  };
  // the gate's sentence is the site's own, so the disclosure waits for what a model did write
  const first = (Object.keys(shown) as Section[]).find((section) => section !== "gate" && shown[section]) ?? null;
  const heldBack = <HeldBackNote withheld={extras.moderationWithheld} style={{ margin: "0 0 var(--space-4)" }} />;

  return (
    <div style={{ display: "grid", minWidth: 0 }}>
      {gate ? (
        <Sheet title="We stopped before searching" disclose={false} lede={GATE_STOP_WORDS[gate]}>
          <p style={LEDE}>
            No company was looked for. If the scout read your site wrongly, say under “What do you sell?” what it is and which
            kind of business buys it.
          </p>
          {heldBack}
          <div>
            <ScoutAgainLink run={run} className={buttonClass("ink")} />
          </div>
        </Sheet>
      ) : null}

      {shown.start ? (
        <ResultSummary
          leads={leads}
          rejected={rejected}
          disclosure={first === "start" ? <p style={DISCLOSURE}>{AI_DISCLOSURE}</p> : null}
          onOpen={(id, from) => views.current?.open(id, from)}
        />
      ) : null}

      {shown.learned ? <Learned lines={learned} disclosure={first === "learned" ? <p style={DISCLOSURE}>{AI_DISCLOSURE}</p> : null} /> : null}

      {shown.leads ? (
        <Sheet
          title="Companies to work"
          disclose={first === "leads"}
          lede={
            leads.length
              ? `${leadsLede(leads)} Public scouts show companies and the role to reach, never names.`
              : unfinished
                ? "The scout could not finish the search, so it has no company to show. That says nothing about your market. How the search went, below, says what happened."
                : run.status === "done"
                  ? `The scout found no company that fits closely enough to show.${result?.gap_report ? " How the search went, below, says why." : ""}`
                  : "The scout stopped before it had a company to show."
          }
        >
          {heldBack}
          {leads.length ? (
            <>
              <ExecutiveSummary leads={leads} rejected={rejected} unlisted={unlisted} />
              <OwnedScout id={run.id}>
                <LeadViews ref={views} leads={leads} goal={run.goal} live={!finished} />
                <ScoutForNewCompanies run={run} finished={finished} />
              </OwnedScout>
              <StackSummary rows={result?.stack_summary} headingLevel={3} />
            </>
          ) : (
            <div>
              <ScoutAgainLink run={run} className={buttonClass("outline")} label={unfinished ? TRY_AGAIN : undefined} />
            </div>
          )}
        </Sheet>
      ) : null}

      {model ? (
        <Sheet title="What we understood" disclose={first === "model"}>
          <StillProof still={finished}>
            {(still) => <InsightsNarrative model={model} goal={run.goal} strategy={run.strategy} website={run.website} still={still} />}
          </StillProof>
          {finished && !gate ? (
            <p style={{ ...LEDE, margin: "var(--space-4) 0 0" }}>
              Not quite right? <ScoutAgainLink run={run} className={buttonClass("inline")} />
            </p>
          ) : null}
        </Sheet>
      ) : null}

      {shown.market ? (
        <Sheet title="Your market" disclose={first === "market"}>
          <MarketSize
            bare
            headingLevel={2}
            sizes={extras.marketSize}
            context={extras.marketContext}
            omitted={extras.marketOmitted}
            contextFor={extras.marketContextFor}
            scoutSentence={extras.marketScout}
          />
        </Sheet>
      ) : null}

      {shown.studies ? (
        <Sheet
          title={
            studyShown(studies, "hackernews")
              ? "What people say about your market"
              : studyShown(studies, "reddit")
                ? "What buyers say"
                : "A company's LinkedIn page, from search results"
          }
          disclose={first === "studies"}
        >
          <StudiesPanel studies={studies} />
        </Sheet>
      ) : null}

      {shown.rejected ? (
        <Sheet
          title="Set aside"
          disclose={first === "rejected"}
          lede={
            `${plural(rejected.length, "company", "companies")} that came up and were not taken further, by reason.` +
            (unlisted ? ` Not listed: ${unlisted} more, on the list of companies to leave out.` : "")
          }
        >
          <RejectedSet rejected={rejected} unlisted={unlisted} />
        </Sheet>
      ) : null}

      {finished && result?.gap_report ? (
        <Sheet title="How the search went" disclose={first === "gap"}>
          <GapReport report={result.gap_report} rejected={rejected} kept={leads.length} unlisted={unlisted} unfinished={unfinished} />
        </Sheet>
      ) : null}
    </div>
  );
}
