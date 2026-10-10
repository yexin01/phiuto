/**
 * Ask Phiuto: the one build switch and every limit and timing the agent code shares. Pure, so
 * `node --test` can load it: imports carry their `.ts` suffix and no `@/` alias. Nothing under
 * `agent/**` reads `process.env`; the flag is read once, in `../live.ts`.
 *
 * Every number marked "start" is a starting value with no measurement behind it (frontend part,
 * "How to read the numbers"): none may reach a user-facing sentence.
 */
import { AGENT_FLAG, SCOUT_OPEN } from "../live.ts";

/** The dock exists in this build: the scout is open AND `NEXT_PUBLIC_AGENT=on`. Dark by default. */
export const AGENT_OPEN: boolean = SCOUT_OPEN && AGENT_FLAG;

// ── the visitor's message and what is sent with it ───────────────────────────
/** The composer's `maxLength`, equal to the server's cap (backend part, section 3). */
export const MESSAGE_MAX = 2_000;
/** History items sent: the last 8, each at most 1 KiB, oldest dropped first until the body fits. */
export const HISTORY_MAX_ITEMS = 8;
export const HISTORY_ITEM_MAX = 1_024;
/** The whole POST body (the server accepts 64 KiB). */
export const BODY_MAX_BYTES = 16 * 1_024;
/** At most 48 action ids (the server takes 64) and 2 KiB of digest. */
export const ACTIONS_MAX = 48;
export const DIGEST_MAX_BYTES = 2_048;

// ── the answer renderer's bounds (start) ─────────────────────────────────────
export const ANSWER_MAX_CHARS = 16 * 1_024;
export const ANSWER_MAX_NODES = 500;
export const ANSWER_MAX_DEPTH = 3;
export const SOURCES_MAX = 20;
/** A claim's quote: the projector's own cap (backend `wire._claim`), so a verified quote is never cut; a parity test reads it. */
export const QUOTE_MAX = 400;
export const STEP_LABEL_MAX = 120;
export const SUGGESTIONS_MAX = 8;
export const SUGGESTION_MAX = 300;
export const DETAIL_MAX = 400;
/** A frame longer than this is dropped before it is parsed. The server keeps at most 24 KiB per event (backend part, section 2); 64 KiB leaves room for JSON escapes. [S] */
export const FRAME_MAX_CHARS = 64 * 1_024;
/** A turn has a few dozen frames (the server keeps 64): a larger `seq` is a broken frame, and one would outrank every real frame after it. [S] */
export const SEQ_MAX = 10_000;
/** The dock keeps this many messages in memory, oldest dropped first; the history rule reads the last 8. [S] */
export const TRANSCRIPT_MAX = 200;

// ── the turn stream (same constants as `engineClient.openEvents`, duplicated on purpose) ──
/** Reopen 2 s doubling to 30 s, each wait drawn from its upper half. */
export const REOPEN_MIN_MS = 2_000;
export const REOPEN_MAX_MS = 30_000;
/** Errors in a row, with no `open` between them, after which the browser's own retries are stopped. */
export const MAX_ERRORS_IN_A_ROW = 3;
/** A reconnect still pending after this long is reported as "retrying". */
export const STALE_AFTER_MS = 5_000;
/** Hand reopens that may fail in a row before the turn is Failed. */
export const MAX_REOPENS = 3;
/** The wall clock of one turn on the client (start). */
export const TURN_DEADLINE_MS = 120_000;

// ── the act runtime (FE3 reads these; defined here so there is one place) ───
export const DWELL_MS = 700;
export const MAX_ACTIONS_PER_TURN = 8;
export const MAX_TURN_MS = 60_000;
export const MIN_GAP_MS = 600;
