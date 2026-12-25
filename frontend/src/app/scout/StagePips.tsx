import type { CSSProperties, ReactNode } from "react";

import { Tick } from "@/components/Proof";

import type { ScoutState } from "./scoutReducer";
import { STAGES, isStage, type StageId } from "./types";
import { VISUALLY_HIDDEN } from "./ui";
import { drawIn } from "./useLiveDrawing";

/**
 * The engine's four stages as cells of a pipeline, advanced only by what the run reported: a stage
 * has started when its `stage` event came (or a later stage's did), is done when a later one began
 * or the run finished, and is current while the engine is in it. Never a percentage: the engine does
 * not know how far through a stage it is, so neither does the page.
 *
 * DESIGN.md, "The live scout": a cell lights when its stage starts, an ink rule stroking across its
 * head; a done stage gets an ink tick (a step reported, not a source checked); the current stage's
 * name carries the dotted graphite underline (working, not yet checked), still, with no idle loop;
 * upcoming stages are plain graphite.
 */

export type PipState = "upcoming" | "current" | "done" | "stopped";

function stageIndex(stage: StageId): number {
  return STAGES.findIndex((s) => s.id === stage);
}

/** The furthest stage the run has reached, or -1 before the first. */
export function reachedStage(state: ScoutState): number {
  const seen = state.stagesSeen.map(stageIndex);
  return Math.max(-1, isStage(state.stage) ? stageIndex(state.stage) : -1, ...seen);
}

export function pipStates(state: ScoutState): PipState[] {
  // the gate's stop: the site was read, and no later stage was started
  if (state.gate) return STAGES.map((_, i) => (i === 0 ? "done" : "upcoming"));
  if (state.phase === "done") return STAGES.map(() => "done");
  const at = reachedStage(state);
  const ended = state.phase === "failed";
  return STAGES.map((_, i) => (i < at ? "done" : i > at ? "upcoming" : ended ? "stopped" : "current"));
}

/** Read by assistive tech after the stage's name, in place of what the marks show. */
const SAID: Record<PipState, string> = {
  done: "done",
  current: "in progress",
  stopped: "stopped here",
  upcoming: "not started",
};

const LABEL: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  lineHeight: 1.35,
};

/** Which of a cell's marks arrived while the view was live, and so draw in. */
export type PipDrawing = { rule: boolean; tick: boolean };

const STILL: PipDrawing = { rule: false, tick: false };

/**
 * One stage's cell: the head rule (a hairline, and the ink rule over it once the stage has started),
 * its numeral and name, and `children` under it (the pipeline's steps).
 */
export function StagePip({
  index,
  pip,
  status,
  drawing = STILL,
  children,
}: {
  index: number;
  pip: PipState;
  /** The run's status from its snapshot: says whether a stop was a failure, and whether it waits. */
  status: string | undefined;
  drawing?: PipDrawing;
  children?: ReactNode;
}) {
  const stage = STAGES[index];
  const current = pip === "current";
  // a public scout never pauses for the seller; should one ever wait, say so rather than mark it busy
  const waiting = current && status === "awaiting_user";
  const failed = status === "failed";
  return (
    <li aria-current={current ? "step" : undefined} style={{ minWidth: 0 }}>
      <span aria-hidden="true" style={{ display: "block", position: "relative", height: 2, background: "var(--color-hairline)" }}>
        {pip !== "upcoming" ? (
          <span data-proof={drawIn(drawing.rule)} style={{ position: "absolute", inset: 0 }}>
            <span className="flow-rule" style={{ height: 2, background: "var(--color-text)" }} />
          </span>
        ) : null}
      </span>
      <span style={{ display: "flex", alignItems: "baseline", gap: "var(--space-2)", paddingTop: "var(--space-2)" }}>
        <span aria-hidden="true" data-num style={{ ...LABEL, fontSize: "var(--text-micro)", fontWeight: 650, color: "var(--color-graphite)" }}>
          {index + 1}
        </span>
        <span style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: "2px var(--space-2)", minWidth: 0 }}>
          <span
            className={current && !waiting ? "mk-infer" : undefined}
            style={{
              ...LABEL,
              fontWeight: current ? 650 : 550,
              color: pip === "upcoming" ? "var(--color-graphite)" : "var(--color-text)",
            }}
          >
            {stage.label}
          </span>
          {pip === "done" ? (
            <span data-proof={drawIn(drawing.tick)} style={{ display: "inline-flex" }}>
              <Tick kind="ink" size={14} />
            </span>
          ) : null}
          {waiting ? (
            <span aria-hidden="true" style={{ ...LABEL, fontSize: "var(--text-note)", color: "var(--color-graphite)" }}>
              Waiting
            </span>
          ) : null}
          {pip === "stopped" ? (
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              {failed ? <Tick kind="cut" size={14} /> : null}
              <span aria-hidden="true" style={{ ...LABEL, fontSize: "var(--text-note)", color: failed ? "var(--color-cut)" : "var(--color-graphite)" }}>
                Stopped
              </span>
            </span>
          ) : null}
          <span style={VISUALLY_HIDDEN}>, {waiting ? "waiting" : SAID[pip]}</span>
        </span>
      </span>
      {children}
    </li>
  );
}

/** The four stages as one grid of cells: side by side from 720 px, one under another below. */
export const PIPELINE_GRID: CSSProperties = {
  listStyle: "none",
  margin: 0,
  padding: 0,
  display: "grid",
  gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
  gap: "var(--space-4)",
};

/**
 * The stages alone, every mark shown drawn: for a summary of a scout that has ended (the live
 * process view draws the same cells, with their steps, in `PipelineTrace`).
 */
export function StagePips({ state }: { state: ScoutState }) {
  const pips = pipStates(state);
  return (
    <ol aria-label="Stages" data-stack-sm style={PIPELINE_GRID}>
      {STAGES.map((stage, i) => (
        <StagePip key={stage.id} index={i} pip={pips[i]} status={state.run?.status} />
      ))}
    </ol>
  );
}
