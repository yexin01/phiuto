"use client";

import Link from "next/link";

import { prepareDraft } from "./briefMemory";
import { SCOUT_PATH, type PublicRun } from "./types";

/** Back to the entry page with this scout's brief filled in, to change and send again. */
export function ScoutAgainLink({ run, className }: { run: PublicRun; className: string }) {
  return (
    <Link
      href={SCOUT_PATH}
      className={className}
      onClick={(event) => {
        // only for a click that opens the form here: a new tab gets no draft, and one left behind
        // would fill the next, unrelated visit to the form
        if (event.button === 0 && !(event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)) prepareDraft(run);
      }}
    >
      Change the brief and scout again
    </Link>
  );
}
