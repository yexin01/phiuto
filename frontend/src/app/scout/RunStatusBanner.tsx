import { Tick } from "@/components/Proof";

import { REFUSAL_CODES, type RefusalCode } from "./types";
import { Digits, VISUALLY_HIDDEN, formatDuration } from "./ui";

/**
 * Why the scout cannot take a run right now, in words. Fixed copy: no euros, no provider, no keys
 * (ledger Rulings 10 and 20) — the visitor sees that the day is full, never what it cost.
 */
export type BannerReason = RefusalCode | "daily_cap" | "concurrency" | "closing" | "not_configured" | "network";

const OTHER_REASONS: readonly BannerReason[] = ["daily_cap", "concurrency", "closing", "not_configured", "network"];

export function isBannerReason(code: string): code is BannerReason {
  return (REFUSAL_CODES as readonly string[]).includes(code) || (OTHER_REASONS as readonly string[]).includes(code);
}

/**
 * A refusal or an unreachable engine → the banner that says it; null for anything the banner does
 * not cover (a bad website is said under the field).
 */
export function bannerReasonFor(code: string, status: number): BannerReason | null {
  if (isBannerReason(code)) return code;
  // an engine that is up but not serving the public scout is, to a visitor, not connected
  if (code === "not_public") return "not_configured";
  if (status === 429) return "rate_limited";
  if (status === 0 || status >= 500 || code === "bad_response") return "network";
  return null;
}

const RATE_LIMITED = "That's a lot of scouting from one connection.";

/** The banner's words. A counting rate limit says its first sentence here; the time left is rendered apart. */
function sentence(reason: BannerReason, counting: boolean): string {
  switch (reason) {
    case "daily_cap":
    case "budget_paused":
      return "Today's scouts are spoken for. It opens again tomorrow.";
    case "concurrency":
    case "at_capacity":
      return "Every scout is out right now. Try again in a minute.";
    case "rate_limited":
      return counting ? RATE_LIMITED : `${RATE_LIMITED} Try again in a moment.`;
    case "visitor_busy":
      return "You already have a scout running. You can start another when it has finished.";
    case "visitor_share":
      return "You have used your share of today's scouts. You can start another tomorrow.";
    case "closing":
      return "We're restarting. Try again in a minute.";
    case "not_configured":
      return "The scout isn't connected here yet.";
    case "network":
      return "We can't reach the scout right now.";
  }
}

/** Red is for what could not happen; a full day, a busy hour or a limit is simply said in ink. */
function isFault(reason: BannerReason): boolean {
  return reason === "not_configured" || reason === "network";
}

/**
 * A ruled note, mounted for as long as its page is, so its live region already exists when a
 * refusal arrives (words inserted together with a new live region are often not announced). The
 * region holds only words that do not change while the note stands: a countdown re-rendered every
 * second inside it would be re-announced every second, so the ticking time is shown aria-hidden
 * beside it and assistive tech hears a steady "Try again later" once.
 */
export function RunStatusBanner({ reason, secondsLeft = null }: { reason: BannerReason | null; secondsLeft?: number | null }) {
  const fault = reason !== null && isFault(reason);
  const counting = reason === "rate_limited" && secondsLeft !== null && secondsLeft > 0;
  return (
    <div
      style={
        reason === null
          ? undefined
          : {
              display: "flex",
              alignItems: "baseline",
              gap: "var(--space-2)",
              padding: "var(--space-3) 0 var(--space-3) var(--space-4)",
              borderLeft: `2px solid ${fault ? "var(--color-cut)" : "var(--color-text)"}`,
              fontFamily: "var(--font-sans)",
              fontSize: "var(--text-ui)",
              lineHeight: 1.45,
              color: "var(--color-text)",
            }
      }
    >
      {fault ? (
        <span style={{ alignSelf: "center" }}>
          <Tick kind="cut" size={14} />
        </span>
      ) : null}
      <p style={{ margin: 0 }}>
        <span role="status">
          {reason === null ? null : sentence(reason, counting)}
          {counting ? <span style={VISUALLY_HIDDEN}> Try again later.</span> : null}
        </span>
        {counting ? (
          <span aria-hidden="true">
            {" "}
            Try again in <Digits text={formatDuration(secondsLeft)} />.
          </span>
        ) : null}
      </p>
    </div>
  );
}
