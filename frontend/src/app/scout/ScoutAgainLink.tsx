"use client";

import Link from "next/link";

import { prepareDraft } from "./briefMemory";
import { SCOUT_PATH, type PublicRun } from "./types";

/** The link's words after a scout that could not finish: it opens the form filled in, and starts nothing itself. */
export const TRY_AGAIN = "Try again with this brief";

/** Back to the entry page with this scout's brief filled in, to change and send again. */
export function ScoutAgainLink({ run, className, label = "Change the brief and scout again" }: { run: PublicRun; className: string; label?: string | undefined }) {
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
      {label}
    </Link>
  );
}
