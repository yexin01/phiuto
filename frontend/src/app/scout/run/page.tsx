import type { Metadata } from "next";

import { pageMetadata } from "@/lib/site";

import { ScoutRun } from "../ScoutRun";

/**
 * One scout's screen, at `/scout/run#<token>`. The token rides in the fragment, which the browser
 * keeps to itself, so the route is ONE static page with nothing dynamic about it: no segment, no
 * query string, no server function, no Suspense — `ScoutRun` reads the fragment after mount and
 * shows a neutral opening state until then. Never indexed and never a Referer source: every address
 * of it is somebody's share link (ledger Ruling 16, revised).
 */
export const metadata: Metadata = {
  ...pageMetadata({
    title: "Your scout",
    description: "A scout's run: every search and source as it happens, then what it found. The link is the only way back to it.",
    path: "/demos/scout/run",
  }),
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function ScoutRunPage() {
  return <ScoutRun />;
}
