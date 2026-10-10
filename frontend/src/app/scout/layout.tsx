import type { ReactNode } from "react";

import { AgentMount } from "./agent/AgentMount";
import { AGENT_OPEN } from "./agent/flags.ts";

/**
 * The scout's layout. `/scout` and `/scout/run` share it, so it persists across the client navigation
 * between them and the dock keeps its conversation (test BR11 pins that on Next 15.5.25). It is
 * static on purpose: nothing dynamic is read here, so both pages stay prerendered. The build flag is
 * read HERE, on the server, so a flag-off build renders no `AgentMount` and the flag-off pages REQUEST none of the
 * agent's code. The build still emits the agent's chunks as static files (finding FE0b-F1, an open founder decision):
 * nothing here claims they are absent from the deployment.
 */
export default function ScoutLayout({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      {AGENT_OPEN ? <AgentMount /> : null}
    </>
  );
}
