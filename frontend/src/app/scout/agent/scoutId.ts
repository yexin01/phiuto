"use client";

import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

import { SCOUT_PATH, isScoutId } from "../types";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

const fragment = (): string => window.location.hash.slice(1);
const onTheServer = (): string => "";

/**
 * Where the dock is, from the pathname and the fragment (the pattern of `ScoutRun.tsx`'s own
 * token read; static, no search-params hook). `route` is the digest's value set; `scoutId` is the
 * share link's 32 hex, only on `/scout/run`, and null until the fragment holds one.
 *
 * SINGLE READER (controller ruling 2026-10-09; a test enforces it): this is the ONLY module under
 * `agent/` that may read the URL fragment. The value is read-only here: never logged, never
 * stored, never put into a URL, a DOM attribute or text. Only exactly 32 lowercase hex is
 * accepted (anything else gives null, never the raw fragment). It goes to the engine only in the
 * chat request's `scout` field, via `chatWire`. The layout mount must stay static and must not
 * read the fragment: it takes the id from this hook's caller, never from the URL.
 */
export function useScoutRoute(): { route: "entry" | "run" | "other"; scoutId: string | null } {
  const pathname = usePathname();
  const hash = useSyncExternalStore(subscribe, fragment, onTheServer);
  const route = pathname === SCOUT_PATH ? "entry" : pathname === `${SCOUT_PATH}/run` ? "run" : "other";
  return { route, scoutId: route === "run" && isScoutId(hash) ? hash : null };
}
