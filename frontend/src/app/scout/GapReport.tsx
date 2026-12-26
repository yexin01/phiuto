import type { CSSProperties } from "react";

import { Tick } from "@/components/Proof";

import { LABEL, LIST, SUPPORT, items, text } from "./LeadDossier";
import { emptyScout } from "./rejections/groups.ts";
import type { FunnelStep, GapReport as GapReportData, Rejected, Termination } from "./types";
import { plural } from "./ui";

/**
 * How the search went, in the scout's own words, composed from structured fields only: why it
 * stopped (from the termination CODE, and for a scout that kept no company from why each was set
 * aside: `emptyScout`), how many companies it was asked for and how many fit, the
 * funnel as proportional bars with their counts, the gaps it could not close, and where the fitting
 * companies came from. The engine's `narrative`, `next_steps` and funnel `note`s are never shown:
 * they were written for a key holder ("Stopped at the budget ceiling you authorised.", ledger
 * Ruling 25; "from search, lookalikes and your list", when a visitor has no list), and there is
 * never a cost line. Shown once the run has ended: a live snapshot's termination is a default, not
 * a finding.
 *
 * No "use client": no state. It exists only once the run is done, so its bars and ticks are simply
 * drawn and still: no motion on the results once the run is done (DESIGN.md "The live scout").
 */

const STOPPED: Record<Termination, string> = {
  goal_satisfied: "Goal met: the scout found the companies it was asked for.",
  budget_ceiling: "Stopped at this scout's limit.",
  wall_clock_ceiling: "Stopped at this scout's time limit.",
  diminishing_returns: "Stopped when a whole round of searching added nothing new.",
  unattainable_within_constraints: "Stopped early: the target looks smaller than it seems.",
  cancelled: "Stopped before it finished.",
  error: "Stopped on a problem on our side.",
};

/** Where the fitting companies came from: the engine's origin names, in words. */
const ORIGIN: Record<string, string> = {
  search: "Web search",
  lookalike: "Companies like your customers",
  "signal first": "Found through a signal",
  signal_first: "Found through a signal",
  "seller list": "Your own list",
  seller_list: "Your own list",
  register: "Company registers",
  directory: "Directories",
};

const HEADLINE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(20px, 1.8vw, 24px)",
  fontWeight: 500,
  lineHeight: 1.35,
  color: "var(--color-text)",
  margin: 0,
  textWrap: "balance",
};

function whole(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
}

/**
 * `rejected` and `kept`: the companies set aside, and how many are on the list; `unlisted`: set aside but not listed;
 * `unfinished`: it kept none because it could not do the work (`couldNotFinish`), so "none fit" would be no finding.
 */
export function GapReport(props: { report: GapReportData; rejected: readonly Rejected[]; kept: number; unlisted: number; unfinished: boolean }) {
  const { report, rejected, kept, unlisted, unfinished } = props;
  const requested = whole(report.requested);
  const fit = whole(report.qualifying) + whole(report.unreachable) + whole(report.company_only);
  const undecidable = whole(report.undecidable);
  const disqualified = whole(report.disqualified);
  const empty = emptyScout(report.termination, rejected, kept, unlisted);
  const stopped = empty?.unassessed
    ? "Stopped without assessing any company."
    : Object.hasOwn(STOPPED, report.termination) ? STOPPED[report.termination] : "The scout has finished.";
  const funnel = items<FunnelStep>(report.funnel).filter((s) => text(s.label));
  const widest = Math.max(1, ...funnel.map((s) => whole(s.count)));
  const yieldBy = items<FunnelStep>(report.source_yield).filter((s) => whole(s.count) > 0);

  const gaps: string[] = [];
  if (requested > fit) gaps.push(`${plural(requested - fit, "company", "companies")} short of the ${requested} it was asked for.`);
  if (undecidable) gaps.push(`${plural(undecidable, "company", "companies")} couldn't be settled from public pages, so ${undecidable === 1 ? "it is" : "they are"} not counted as a fit.`);

  return (
    <div style={{ display: "grid", gap: "var(--space-6)", minWidth: 0 }}>
      <div style={{ display: "grid", gap: "var(--space-2)" }}>
        <p style={HEADLINE}>{stopped}</p>
        <p style={{ ...SUPPORT, fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
          {empty
            ? `${requested ? `It was asked for ${requested}. ` : ""}${empty.why}`
            : unfinished ? `${requested ? `It was asked for ${requested} and` : "It"} could not finish, so how many fit is not known.`
            : requested ? `It was asked for ${requested}; ${fit === 0 ? "none" : fit} fit.` : `${plural(fit, "company", "companies")} fit.`}
          {disqualified ? ` ${plural(disqualified, "company", "companies")} checked and set aside for missing a must-have.` : ""}
        </p>
      </div>

      {funnel.length ? (
        <section style={{ minWidth: 0 }}>
          <h3 style={LABEL}>From candidates to companies that fit</h3>
          <ol style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
            {funnel.map((step, i) => {
              const n = whole(step.count);
              return (
                <li key={`${i}-${step.label}`} style={{ padding: "var(--space-3) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-4)" }}>
                    <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-text)", minWidth: 0 }}>{text(step.label)}</span>
                    <span data-num style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 }}>
                      {n}
                    </span>
                  </div>
                  <span className="flow-bar" aria-hidden="true" style={{ marginTop: "var(--space-2)", ["--w" as string]: `${(n / widest) * 100}%` } as CSSProperties} />
                </li>
              );
            })}
          </ol>
        </section>
      ) : null}

      <section style={{ minWidth: 0 }}>
        <h3 style={LABEL}>What it could not close</h3>
        {gaps.length ? (
          <ul style={{ ...LIST, display: "grid", gap: "var(--space-2)" }}>
            {gaps.map((gap, i) => (
              <li key={`${i}-${gap}`} style={{ display: "grid", gridTemplateColumns: "18px minmax(0, 1fr)", columnGap: "var(--space-3)", alignItems: "start" }}>
                <span style={{ display: "flex", paddingTop: 3 }}>
                  <Tick size={16} kind="cut" label="Gap" />
                </span>
                <span style={{ ...SUPPORT, fontSize: "var(--text-ui)", color: "var(--color-text)" }}>{gap}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p style={SUPPORT}>Nothing: it found as many companies as it was asked for.</p>
        )}
      </section>

      {yieldBy.length ? (
        <section style={{ minWidth: 0 }}>
          <h3 style={LABEL}>Where the companies came from</h3>
          <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
            {yieldBy.map((step, i) => {
              const label = text(step.label);
              return (
                <li
                  key={`${i}-${label}`}
                  style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-4)", padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-hairline)" }}
                >
                  <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)" }}>{Object.hasOwn(ORIGIN, label) ? ORIGIN[label] : "Other sources"}</span>
                  <span data-num style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 }}>
                    {whole(step.count)}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
