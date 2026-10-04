import { useState } from "react";

import { TICKER_MAX, type Phase, type TickerLine } from "./scoutReducer";

/**
 * When the live scout draws a mark, and when it shows it already drawn (DESIGN.md, "The live
 * scout"): while a run is live each real event draws one mark as it arrives, but a finished or
 * reopened run renders fully drawn and still. Arriving on this page is not enough to tell the two
 * apart: a page that opens a scout receives its whole ledger again from the first event, in a burst.
 * So a mark draws only when it lands after the view has CAUGHT UP with the engine; one that was
 * there when the view mounted, or came with the replayed history, is simply there.
 *
 * Nothing here makes a mark: marks come from the ledger (`useLaneMarks`, the pipeline). This decides
 * only whether a mark that the ledger made is drawn in or shown.
 */

/**
 * A ledger line at most this old, by the browser's clock, is news. The comparison crosses two clocks,
 * the engine's and the browser's, so it is generous: a browser clock more than this fast keeps the
 * view still (every mark shown, none drawn in); one that is slow lets recent history draw in. Both
 * fail towards a page that is merely less lively.
 */
export const CATCH_UP_MS = 30_000;

function isRecent(ts: string, now: number): boolean {
  const at = Date.parse(ts);
  // an unreadable time says nothing about history: draw, as a live page would
  return Number.isNaN(at) || now - at <= CATCH_UP_MS;
}

/**
 * True from the first batch of new ledger lines that is entirely recent: the oldest line in it is
 * news, and the ticker did not drop any line of it for want of room (TICKER_MAX). A replay's batch
 * starts with an old line, so it never qualifies; the first live event after it does. Lines present
 * at mount are history whatever their age. Once caught up, a view stays caught up: a reconnect's
 * backlog is still news to this page.
 */
export function useCaughtUp(ticker: readonly TickerLine[]): boolean {
  const [memo, setMemo] = useState(() => ({ caughtUp: false, seen: ticker.at(-1)?.seq ?? 0 }));
  if (memo.caughtUp) return true;
  const newest = ticker.at(-1)?.seq ?? 0;
  if (newest <= memo.seen) return false;
  const fresh = ticker.filter((line) => line.seq > memo.seen);
  const dropped = ticker.length >= TICKER_MAX && ticker[0].seq > memo.seen;
  const caughtUp = !dropped && isRecent(fresh[0].ts, Date.now());
  setMemo({ caughtUp, seen: newest });
  return caughtUp;
}

/**
 * Whether marks that appear now draw in, for every part of the process view alike. While the run is
 * live: once the view has caught up (`useCaughtUp`). At its end: only when this view watched it end,
 * unpaused, so the end's own marks (the last stage's tick, "Finished", the feed's last line, the
 * stamp) land as it finishes. A run that ended behind a pause is shown still on play, like one that
 * ended before the view caught up: nothing moves once the run is done (DESIGN.md, "The live scout").
 * `phase` and `paused` are the view's: a paused view shows a frozen state, whose phase changes on
 * play without the end having been watched.
 */
export function useDrawNow(phase: Phase, paused: boolean, caughtUp: boolean): boolean {
  const live = phase === "live";
  const [memo, setMemo] = useState({ live, paused, endWatched: false });
  if (memo.live === live && memo.paused === paused) return caughtUp && (live || memo.endWatched);
  // the phase left "live" right after an unpaused render: the end happened in view
  const endWatched = memo.endWatched || (memo.live && !live && !memo.paused && caughtUp);
  setMemo({ live, paused, endWatched });
  return caughtUp && (live || endWatched);
}

/**
 * Which of `keys` first appeared while `live`: those draw in on insertion (their container carries
 * `data-proof="play"`), every other one is drawn still. A key keeps the answer it got when it first
 * appeared, so a mark never redraws; keys present at mount are still. React's "adjust state when a
 * prop changes" pattern: state is set during render only when a key is new.
 */
export function useDrawnLive(keys: readonly string[], live: boolean): ReadonlySet<string> {
  const [memo, setMemo] = useState(() => ({ seen: new Set(keys) as ReadonlySet<string>, live: new Set<string>() as ReadonlySet<string> }));
  const fresh = keys.filter((key) => !memo.seen.has(key));
  if (!fresh.length) return memo.live;
  const next = {
    seen: new Set([...memo.seen, ...fresh]) as ReadonlySet<string>,
    live: live ? (new Set([...memo.live, ...fresh]) as ReadonlySet<string>) : memo.live,
  };
  setMemo(next);
  return next.live;
}

/**
 * The `data-proof` value for a mark's own wrapper: "play" draws it in on insertion (globals.css,
 * "the checker's marks"); none leaves it drawn. The process view has no `data-proof` above its
 * marks, so each mark answers for itself and a still one cannot be caught by a playing ancestor.
 */
export function drawIn(live: boolean): "play" | undefined {
  return live ? "play" : undefined;
}
