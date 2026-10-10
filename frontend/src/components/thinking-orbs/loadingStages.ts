/**
 * Phiuto's loading stages and the orb that stands for each. Our own code (not vendored): the one place that decides which
 * of the nine upstream animations a stage gets, and the sentence a screen reader hears for it.
 *
 * Three families of stage exist or are planned:
 *  - the scout engine's four stages (`StageId` in `app/scout/types.ts`, the words are the engine's own);
 *  - the run's connection states around them (starting, reconnecting, waiting);
 *  - the Ask Phiuto dock's turn phases (`checking`, `researching`, `writing`: the wire frame's `phase` values map to these).
 *
 * `listening` is deliberately unmapped: it is a voice-input animation and Phiuto has no voice input.
 *
 * DESIGN.md, "The live scout", says there is no looping idle animation while waiting for an event, and a figure that loops
 * needs a visible Pause control. An orb loops. Wiring it into a screen is therefore a design decision for the founder and the
 * design session; this module only decides the mapping and gives the wrapper (`PhiutoOrb`) a `paused` prop for that control.
 */
import type { StageId } from "@/app/scout/types";

import type { OrbState } from "./types";

/** Every stage an orb can stand for: the four engine stages plus the states around them. */
export type LoadingStage =
  | StageId
  | "starting"
  | "reconnecting"
  | "waiting"
  | "sources"
  | "checking"
  | "researching"
  | "writing";

/** Stage to animation. A `satisfies` check makes a new engine stage a compile error here, not a silent blank. */
export const ORB_FOR_STAGE = {
  understand: "weaving", // strands plait: a site's words are being worked into one reading
  plan: "shaping", // the outline morphs circle to triangle to square: a plan taking shape
  find: "searching", // a scan meridian sweeps a dotted globe: companies are being looked for
  deliver: "composing", // an undulating sash: the write-up is being composed
  starting: "connecting", // a constellation wires itself: the run is being opened
  reconnecting: "connecting",
  waiting: "breathing", // a slow ring: nothing to report yet
  sources: "searching",
  checking: "breathing", // the chat's gate is deciding whether and how to answer
  researching: "working", // particles on orbits: tools are running
  writing: "composing",
} as const satisfies Record<LoadingStage, OrbState>;

/** What a screen reader hears. The four engine stages use the engine's own words (`STAGES` in `app/scout/types.ts`). */
export const ORB_LABEL: Record<LoadingStage, string> = {
  understand: "Reading your site",
  plan: "Planning the search",
  find: "Scouting companies",
  deliver: "Writing it up",
  starting: "Starting the scout",
  reconnecting: "Reconnecting",
  waiting: "Waiting for the engine",
  sources: "Reading the list of sources",
  checking: "Checking the question",
  researching: "Looking things up",
  writing: "Writing the answer",
};
