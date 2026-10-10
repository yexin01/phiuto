import { Tick } from "@/components/Proof";

/**
 * Where a scout is, in the four stages a seller meets: the brief they give, the plan the scout reads
 * back, the run, and the leads. Words and an ink rule, never a percentage: it says which stage, not
 * how far. A finished stage carries an ink tick (a step reported, not a source check, so never blue).
 * Not a control and not navigation, so it is a list with `aria-current="step"` on the stage in hand.
 */
export type RailStage = "brief" | "plan" | "run" | "leads";

const STAGES: readonly { id: RailStage; label: string }[] = [
  { id: "brief", label: "Brief" },
  { id: "plan", label: "Plan" },
  { id: "run", label: "Run" },
  { id: "leads", label: "Leads" },
];

export function StageRail({ current, label = "Where this scout is" }: { current: RailStage; label?: string }) {
  const at = STAGES.findIndex((stage) => stage.id === current);
  return (
    <ol className="op-rail" role="list" aria-label={label}>
      {STAGES.map((stage, i) => {
        const state = i < at ? "done" : i === at ? "current" : "todo";
        return (
          <li key={stage.id} data-state={state} aria-current={state === "current" ? "step" : undefined}>
            {state === "done" ? <Tick kind="ink" size={13} /> : <span className="op-rail-n" aria-hidden="true">{i + 1}</span>}
            <span>{stage.label}</span>
            {state === "done" ? <span className="sr-only"> (done)</span> : null}
          </li>
        );
      })}
    </ol>
  );
}
