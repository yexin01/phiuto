export type StageId = "understand" | "plan" | "find" | "deliver";

export const MILESTONES: readonly { id: StageId; label: string; plainDesc: string }[] = [
  { id: "understand", label: "1. Understand", plainDesc: "Reading what you sell and who buys it" },
  { id: "plan", label: "2. Plan", plainDesc: "Formulating search criteria & buyer personas" },
  { id: "find", label: "3. Verify", plainDesc: "Scanning Nordic registries & company websites" },
  { id: "deliver", label: "4. Deliver", plainDesc: "Fact-checking sources & writing dossiers" },
];

export function stageIndex(stage: string | null): number {
  if (stage === "understand") return 0;
  if (stage === "plan") return 1;
  if (stage === "find") return 2;
  if (stage === "deliver") return 3;
  return -1;
}

/** Translates raw crawler telemetry into human, reassuring status copy for sellers. */
export function deriveFriendlyStatus(
  stage: string | null,
  leadCount: number,
  hits: number,
  terminal: boolean
): string {
  if (terminal) {
    return `Scout complete: ${leadCount} qualified ${leadCount === 1 ? "company" : "companies"} ready with cited public evidence.`;
  }

  if (stage === null) {
    return "Starting the scout.";
  }
  if (stage === "understand") {
    return "Reading your website pages to map your product capabilities and ICP...";
  }
  if (stage === "plan") {
    return "Designing search angles across Swedish company registers and live job ads...";
  }
  if (stage === "find") {
    if (leadCount > 0) {
      return `Found candidate matches — currently verifying team pages and criteria for ${leadCount} qualified accounts...`;
    }
    return hits > 0
      ? `Scanning ${hits.toLocaleString()} public sources and cross-referencing criteria...`
      : "Searching Bolagsverket registries and active hiring feeds...";
  }
  if (stage === "deliver") {
    return "Finalizing dossiers, grounding claims in public URLs, and compiling the action plan...";
  }
  return "Waiting for the next stage from the run.";
}
