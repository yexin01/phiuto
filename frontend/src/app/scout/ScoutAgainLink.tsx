"use client";

import Link from "next/link";

import { prepareDraft } from "./briefMemory";
import { SCOUT_PATH, type PublicRun } from "./types";

/** Back to the entry page with this scout's brief filled in, to change and send again. */
export function ScoutAgainLink({ run, className }: { run: PublicRun; className: string }) {
  return (
    <Link href={SCOUT_PATH} className={className} onClick={() => prepareDraft(run)}>
      Change the brief and scout again
    </Link>
  );
}
