"use client";

import { Tick } from "@/components/Proof";
import { couldNotFinish } from "../rejections/groups.ts";
import { countersOf, type ScoutState } from "../scoutReducer";
import { buttonClass } from "../ui";
import { MILESTONES, deriveFriendlyStatus, stageIndex } from "./statusDerivation";

export { deriveFriendlyStatus };

/**
 * Where the run stands: one line saying what the scout is doing, the two counts, and the engine's four
 * stages as ruled steps. A finished or current step is ink, never blue: a stage reported is not a source
 * checked. "Inspect" opens the live lanes and source feeds.
 */
export function CalmProgressBar({
  state,
  isInspectorOpen,
  onToggleInspector,
}: {
  state: ScoutState;
  isInspectorOpen: boolean;
  onToggleInspector: () => void;
}) {
  const currentIdx = stageIndex(state.stage);
  // the gate's stop ends the run after the first stage: nothing was searched, so there is nothing to count
  const gated = state.gate !== null;
  const done = state.phase === "done";
  const counts = countersOf(state);
  const leadCount = counts.leads;
  const rejectedCount = counts.rejected;
  const failed = state.phase === "failed";
  const unfinished = done && couldNotFinish(state.run?.result);
  const listed = state.run?.result?.leads.length ?? 0;
  const statusMsg = deriveFriendlyStatus(state.stage, leadCount, counts.hits, done, gated, unfinished, listed);

  return (
    <section className="op-run" aria-label="Scout progress summary">
      <div className="op-run-head">
        <div>
          {/* a stopped run says why once, in the status block above; this line carries the stage and the counts only */}
          {failed ? null : <h2 className="op-run-title">{statusMsg}</h2>}
          <span style={{ display: "block", marginTop: failed ? 0 : 4, fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", fontWeight: 650, color: "var(--color-graphite)" }}>
            {gated ? "No search was run" : failed || unfinished ? "Stopped" : done ? "Finished" : "The scout is running"}
          </span>
        </div>

        {gated ? null : (
          <div className="op-run-count">
            <span>
              <strong data-num>{leadCount}</strong> {leadCount === 1 ? "fits" : "fit"}
            </span>
            <span>
              <strong data-num>{rejectedCount}</strong> set aside
            </span>
          </div>
        )}
      </div>

      {/* The four stages */}
      <div className="op-steps">
        {MILESTONES.map((m, idx) => {
          const isPassed = gated ? idx === 0 : done || idx < currentIdx;
          const isCurrent = !gated && !done && idx === currentIdx;
          return (
            <div key={m.id} className="op-step" data-state={isPassed ? "done" : isCurrent ? "current" : "todo"} aria-current={isCurrent ? "step" : undefined}>
              <strong>
                {isPassed ? <Tick kind="ink" size={12} /> : null}
                {m.label}
                {isPassed ? <span className="sr-only"> (done)</span> : null}
              </strong>
              <p>{m.plainDesc}</p>
            </div>
          );
        })}
      </div>

      {/* Progressive disclosure: the full process */}
      <div>
        <button type="button" className={buttonClass("quiet")} onClick={onToggleInspector} aria-expanded={isInspectorOpen}>
          {isInspectorOpen ? "Hide the process" : "Show the process"}
        </button>
      </div>
    </section>
  );
}
