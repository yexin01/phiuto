import { LANES, type Lane } from "./types";

/**
 * Lanes most scouts never touch (a study switched off, no market given, an extra that is off). A row
 * or a tab for one that did nothing would only say "not used" about something the visitor was never
 * offered, so these appear once the scout has used them. The other lanes are always listed.
 */
const LATER_LANES: ReadonlySet<Lane> = new Set<Lane>(["hackernews", "visibility", "statistics", "archive"]);

/** The lanes a figure lists, in display order: every usual one, and a later one only once `used` says so. */
export function shownLanes(used: (lane: Lane) => boolean): Lane[] {
  return LANES.filter((lane) => !LATER_LANES.has(lane) || used(lane));
}
