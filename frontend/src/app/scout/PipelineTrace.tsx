import type { CSSProperties } from "react";

import { Tick } from "@/components/Proof";

import { countersOf, type ScoutState } from "./scoutReducer";
import { PIPELINE_GRID, StagePip, pipStates, reachedStage } from "./StagePips";
import { STAGES, type Lane, type StageId } from "./types";
import { VISUALLY_HIDDEN } from "./ui";
import { drawIn, useDrawnLive } from "./useLiveDrawing";

/**
 * The pipeline: the engine's four stages as cells, and inside each the engine's real steps, each
 * lit by the ledger event that proves it happened (DESIGN.md, "The live scout"): a stage's cell
 * lights when the stage starts, a step's ink tick draws when its event arrives, and the step the
 * engine is working towards now carries the dotted graphite mark. Under the cells, one line says in
 * words what the scout is doing. No invented agents, no progress figure.
 *
 * Every proof is a state the ledger or the run's snapshot leaves behind, so a view that opens a
 * scout late lights the same steps as one that watched it (drawn still, not drawn in): a step never
 * depends on having seen its event arrive.
 */

type StepId = "site" | "offer" | "playbook" | "plan" | "fit" | "aside" | "finished";

type Step = {
  id: StepId;
  stage: StageId;
  label: string;
  /**
   * A step the stage always takes, and so the one it is working towards until it is done. The
   * others (a playbook, a company set aside) happen or do not: they light, but are never current.
   */
  main: boolean;
};

/**
 * In the engine's order (engine.py `_execute`, understand.py `derive_product_model`): the seller's
 * site is read, the model of what they sell is written, then the playbook (whose `strategy` event
 * comes before the `model` event, though the model was written first); the plan; companies decided
 * one by one; the delivery.
 */
const STEPS: readonly Step[] = [
  { id: "site", stage: "understand", label: "Read your pages", main: true },
  { id: "offer", stage: "understand", label: "Wrote down what you sell", main: true },
  { id: "playbook", stage: "understand", label: "Drafted a playbook", main: false },
  { id: "plan", stage: "plan", label: "Planned the search", main: true },
  { id: "fit", stage: "find", label: "Found a company that fits", main: true },
  { id: "aside", stage: "find", label: "Set a company aside", main: false },
  { id: "finished", stage: "deliver", label: "Finished", main: true },
];

function reported(state: ScoutState, kind: string): boolean {
  return state.ticker.some((line) => line.kind === kind);
}

function stageAt(stage: StageId): number {
  return STAGES.findIndex((s) => s.id === stage);
}

/**
 * Which steps have happened. Each proof holds from the moment the step's event arrives, and is
 * also left behind by the snapshot or by a later stage, so it survives the ticker dropping old
 * lines: the engine cannot leave "understand" without the site read and the model written
 * (engine.py raises when the home page is unreadable), nor "plan" without planning; a `strategy`
 * event comes only after the model was written.
 */
export function stepsDone(state: ScoutState): ReadonlySet<StepId> {
  const run = state.run;
  const past = (stage: StageId) => reachedStage(state) > stageAt(stage);
  const website = state.lanes.website.fetch;
  const counters = countersOf(state);
  const done = new Set<StepId>();
  const offer = reported(state, "model") || reported(state, "strategy") || Boolean(run?.model) || past("understand");
  if (offer || (state.stage === "understand" && website.ok + website.cache_hit > 0)) done.add("site");
  if (offer) done.add("offer");
  if (reported(state, "strategy") || Boolean(run?.strategy)) done.add("playbook");
  if (reported(state, "plan") || Boolean(run?.plan?.preview) || past("plan")) done.add("plan");
  if (counters.leads > 0) done.add("fit");
  if (counters.rejected > 0) done.add("aside");
  if (state.phase === "done" && !state.gate) done.add("finished");
  return done;
}

/** The step the engine is working towards now: the first main step of the current stage not done yet. */
function currentStep(state: ScoutState, done: ReadonlySet<StepId>): StepId | null {
  if (state.phase !== "live" || state.run?.status === "awaiting_user" || state.stage === null) return null;
  return STEPS.find((step) => step.main && step.stage === state.stage && !done.has(step.id))?.id ?? null;
}

// ── the line in words ────────────────────────────────────────────────────────

/** Where the scout is working, as it reads after "Working through …". */
const WORKING_THROUGH: Record<Lane, string> = {
  website: "company sites",
  registers: "company registers",
  job_ads: "job ads",
  web_search: "the open web",
  news: "the news",
  linkedin: "LinkedIn company pages (from search results)",
  reddit: "Reddit",
  tech: "tech stacks",
  filings: "filings",
  hackernews: "Hacker News",
  visibility: "AI answers",
  statistics: "public statistics",
  archive: "the web archive",
};

/** "a", "a and b", "a, b and c". */
function joined(parts: string[]): string {
  if (parts.length < 2) return parts.join("");
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/**
 * The step in words, from the state shown. `recent`: the lanes in use now (`recentLanes`). Where the
 * ledger has no event between two steps, the line names both rather than guess which is running:
 * the model and the playbook are written with no event between them (the playbook is the one step
 * of "understand" that searches, so a search there shows the model is written), and so are the
 * scoring and the write-up. Before the first event it is the one quiet line DESIGN.md asks for in
 * place of any idle animation.
 */
export function traceLine(state: ScoutState, recent: readonly Lane[]): string {
  if (state.gate) return "The scout stopped before searching.";
  if (state.phase === "done") return "The scout has finished.";
  if (state.phase === "failed") return "The scout stopped before it finished.";
  if (state.run?.status === "awaiting_user") return "Waiting.";
  switch (state.stage) {
    case "understand":
      if (reported(state, "model") || state.run?.model) return "Finished reading your site.";
      if (reported(state, "strategy") || state.run?.strategy || state.tally.queries > 0) return "Drafting a playbook: which kinds of companies to look for.";
      return "Reading your site and working out what you sell.";
    case "plan":
      return reported(state, "plan") ? "Planned the search." : "Choosing sources and trying a small sample.";
    case "find":
      return recent.length ? `Working through ${joined(recent.map((lane) => WORKING_THROUGH[lane]))}.` : "Looking for companies that fit.";
    case "deliver":
      return "Scoring the companies and writing it up.";
    default:
      return state.run?.status === "queued" ? "Waiting to start." : "Waiting for the engine.";
  }
}

// ── the figure ───────────────────────────────────────────────────────────────

const STEP_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.4,
};

/** What a step's line says to assistive tech after its label. */
function stepSaid(lit: boolean, current: boolean, settled: boolean): string {
  if (lit) return "done";
  if (current) return "in progress";
  return settled ? "not done in this scout" : "not yet";
}

/**
 * The pipeline for the state shown. `live`: whether marks that appear now draw in (the view has
 * caught up with the engine, `useCaughtUp`); marks present at mount are drawn still.
 */
export function PipelineTrace({ state, recent, live }: { state: ScoutState; recent: readonly Lane[]; live: boolean }) {
  const pips = pipStates(state);
  const done = stepsDone(state);
  const current = currentStep(state, done);
  const settled = state.phase === "done" || state.phase === "failed";
  const keys = [
    ...STAGES.flatMap((stage, i) => [
      ...(pips[i] !== "upcoming" ? [`rule:${stage.id}`] : []),
      ...(pips[i] === "done" ? [`tick:${stage.id}`] : []),
    ]),
    ...[...done].map((id) => `step:${id}`),
  ];
  const drawnLive = useDrawnLive(keys, live);

  return (
    <div style={{ display: "grid", gap: "var(--space-4)", minWidth: 0 }}>
      <ol aria-label="Stages and steps" data-stack-sm style={PIPELINE_GRID}>
        {STAGES.map((stage, i) => (
          <StagePip
            key={stage.id}
            index={i}
            pip={pips[i]}
            status={state.run?.status}
            drawing={{ rule: drawnLive.has(`rule:${stage.id}`), tick: drawnLive.has(`tick:${stage.id}`) }}
          >
            <ul role="list" style={{ listStyle: "none", margin: "var(--space-2) 0 0", padding: "0 0 var(--space-2)", display: "grid", gap: 4 }}>
              {STEPS.filter((step) => step.stage === stage.id).map((step) => {
                const lit = done.has(step.id);
                const now = current === step.id;
                return (
                  <li key={step.id} style={{ display: "grid", gridTemplateColumns: "14px minmax(0, 1fr)", columnGap: 6, alignItems: "start" }}>
                    <span aria-hidden="true" data-proof={drawIn(drawnLive.has(`step:${step.id}`))} style={{ display: "flex", paddingTop: 2 }}>
                      {lit ? <Tick kind="ink" size={13} /> : null}
                    </span>
                    <span
                      className={now ? "mk-infer" : undefined}
                      style={{ ...STEP_TEXT, color: lit ? "var(--color-text)" : "var(--color-graphite)", overflowWrap: "anywhere" }}
                    >
                      {step.label}
                      <span style={VISUALLY_HIDDEN}>, {stepSaid(lit, now, settled)}</span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </StagePip>
        ))}
      </ol>
      <p
        style={{
          margin: 0,
          fontFamily: "var(--font-sans)",
          fontSize: "var(--text-ui)",
          lineHeight: 1.45,
          color: "var(--color-ink-2)",
          overflowWrap: "anywhere",
        }}
      >
        {traceLine(state, recent)}
      </p>
    </div>
  );
}
