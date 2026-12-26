export type StageId = "understand" | "plan" | "find" | "deliver";

export const MILESTONES: readonly { id: StageId; label: string; plainDesc: string }[] = [
  { id: "understand", label: "1. Understand", plainDesc: "Reading what you sell and who buys it" },
  { id: "plan", label: "2. Plan", plainDesc: "Planning who to look for and where" },
  { id: "find", label: "3. Find", plainDesc: "Searching public sources and reading company websites" },
  { id: "deliver", label: "4. Deliver", plainDesc: "Checking each claim against its source and writing up the companies" },
];

export function stageIndex(stage: string | null): number {
  if (stage === "understand") return 0;
  if (stage === "plan") return 1;
  if (stage === "find") return 2;
  if (stage === "deliver") return 3;
  return -1;
}

/** The run's stage and counts as one plain sentence. It says only what the counts say. */
export function deriveFriendlyStatus(
  stage: string | null,
  leadCount: number,
  hits: number,
  terminal: boolean,
  stoppedBeforeSearching = false,
  couldNotFinish = false,
  listed = 0
): string {
  if (stoppedBeforeSearching) {
    return "Stopped before searching.";
  }
  if (terminal) {
    if (leadCount > 0) return `Finished. ${leadCount} ${leadCount === 1 ? "company fits" : "companies fit"}, each with the public sources behind it.`;
    // companies can be on the list without one that fits: each was checked and none settled
    if (listed > 0) return "Finished. No company is settled as a fit.";
    return couldNotFinish
      ? "The scout could not finish the search, so this says nothing about your market."
      : "Finished. No company fit closely enough to show.";
  }

  if (stage === null) {
    return "Starting the scout.";
  }
  if (stage === "understand") {
    return "Reading your website to learn what you sell and who buys it.";
  }
  if (stage === "plan") {
    return "Planning the search: who to look for and where.";
  }
  if (stage === "find") {
    if (leadCount > 0) {
      return `${leadCount} ${leadCount === 1 ? "company" : "companies"} found so far. Checking each against your brief.`;
    }
    return hits > 0
      ? `${hits.toLocaleString()} search results looked through so far.`
      : "Searching public sources for companies that fit.";
  }
  if (stage === "deliver") {
    return "Checking each claim against its source and writing up the companies.";
  }
  return "Waiting for the next stage from the run.";
}
