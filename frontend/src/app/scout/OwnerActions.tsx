"use client";

import { createContext, useContext, useState, useSyncExternalStore, type ReactNode } from "react";

import { MARKS_NOTE, NOT_FIT_CHOICES, markProblem } from "./companyInputs";
import { hasDeleteToken, markLead, readMarks, scoutAgain, subscribeToTokens } from "./engineClient";
import { RunStatusBanner, bannerReasonFor, type BannerReason } from "./RunStatusBanner";
import { visitorText } from "./scoutReducer";
import { scoutRunHref, type MarkKind, type NotFitReason, type PublicRun, type ScoutId } from "./types";
import { buttonClass } from "./ui";

/**
 * What only the owner of a scout can do with its results: say which companies fit, and scout again for
 * new ones. The owner is the browser that holds the scout's delete token; anyone else who opens the
 * link sees none of this, and the engine refuses their request anyway. No account, no address, no free
 * text: a mark is one of two buttons and, at most, a reason from a fixed list.
 */

const OwnedScoutContext = createContext<ScoutId | null>(null);

/** Gives the views below it the scout's id when this browser owns it, and nothing when it does not. */
export function OwnedScout({ id, children }: { id: ScoutId; children: ReactNode }) {
  const owner = useSyncExternalStore(
    subscribeToTokens,
    () => hasDeleteToken(id),
    () => false,
  );
  return <OwnedScoutContext.Provider value={owner ? id : null}>{children}</OwnedScoutContext.Provider>;
}

/** "Good fit" and "Not a fit" for one company, or nothing for a reader who does not own the scout. */
export function LeadMark({ lead, company, focusable = true, note = false }: { lead: string; company: string; focusable?: boolean; note?: boolean }) {
  const scout = useContext(OwnedScoutContext);
  return scout ? <MarkControls scout={scout} lead={lead} company={company} focusable={focusable} note={note} /> : null;
}

const noMarks = () => undefined;

function MarkControls({ scout, lead, company, focusable, note }: { scout: ScoutId; lead: string; company: string; focusable: boolean; note: boolean }) {
  // the table's row and the dossier read the same stored mark, so both show a change made in either
  const state = useSyncExternalStore(subscribeToTokens, () => readMarks(scout)[lead], noMarks);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  const tab = focusable ? undefined : -1;

  const send = async (mark: MarkKind | "clear", reason: NotFitReason | "" = "") => {
    // not `disabled`: a disabled button drops the keyboard focus it holds
    if (pending) return;
    setPending(true);
    setProblem("");
    const res = await markLead(scout, lead, mark, reason);
    setPending(false);
    if (!res.ok) setProblem(markProblem(res.status));
  };
  const button = (mark: MarkKind, label: string) => (
    <button
      type="button"
      className="chip"
      aria-pressed={state?.mark === mark}
      aria-disabled={pending || undefined}
      tabIndex={tab}
      onClick={() => void send(state?.mark === mark ? "clear" : mark)}
    >
      {label}
    </button>
  );

  return (
    <div style={{ display: "grid", gap: "var(--space-1)", justifyItems: "start", fontWeight: 400 }}>
      <div role="group" aria-label={`Is ${company} a fit?`} style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
        {button("good_fit", "Good fit")}
        {button("bad_fit", "Not a fit")}
        {state?.mark === "bad_fit" ? (
          <select
            className="input"
            aria-label={`Why ${company} is not a fit`}
            value={state.reason}
            tabIndex={tab}
            onChange={(event) => void send("bad_fit", event.target.value as NotFitReason | "")}
            style={{ width: "auto", maxWidth: "100%", minHeight: 34, padding: "4px 8px" }}
          >
            <option value="">Why? (optional)</option>
            {NOT_FIT_CHOICES.map((choice) => (
              <option key={choice.value} value={choice.value}>
                {choice.label}
              </option>
            ))}
          </select>
        ) : null}
      </div>
      <span role="status" className="hint">
        {problem}
      </span>
      {note ? <span className="hint">{MARKS_NOTE}</span> : null}
    </div>
  );
}

// the scout that "Scout again" just opened, so its page can take the focus once
let arrivingAt: ScoutId | null = null;

export function takeArrival(id: ScoutId): boolean {
  if (arrivingAt !== id) return false;
  arrivingAt = null;
  return true;
}

/**
 * The owner's next step on the results: a new scout of the same website for companies not shown yet.
 * The engine reads this scout's companies and marks itself, so nothing about them is sent from here.
 */
export function ScoutForNewCompanies({ run, finished }: { run: PublicRun; finished: boolean }) {
  const scout = useContext(OwnedScoutContext);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  const [banner, setBanner] = useState<BannerReason | null>(null);
  if (!scout) return null;

  const start = async () => {
    if (pending) return;
    setPending(true);
    setProblem("");
    setBanner(null);
    const res = await scoutAgain(run.website, scout);
    if (res.ok) {
      arrivingAt = res.data.id;
      // only the fragment changes: the run screen reads it and opens the new scout, without a reload
      window.location.assign(scoutRunHref(res.data.id));
      window.scrollTo(0, 0);
      return;
    }
    setPending(false);
    const reason = bannerReasonFor(res.code, res.status);
    if (reason) setBanner(reason);
    else if (res.status === 404) setProblem("This scout was deleted or has expired, so there is nothing to scout again from.");
    else setProblem((res.status === 400 && visitorText(res.message)) || "The new scout didn't start. Try again in a moment.");
  };

  return (
    <div className="op-panel">
      <p className="op-panel-note" style={{ maxWidth: "68ch" }}>
        Mark the companies “Good fit” or “Not a fit”. A new scout of your site leaves out every company on this scout’s list and,
        where you say why one is not a fit, steers away from that kind. {MARKS_NOTE}
      </p>
      {finished ? (
        <div>
          <button type="button" className={buttonClass("ink")} aria-disabled={pending || undefined} onClick={() => void start()}>
            {pending ? "Starting…" : "Scout again for new companies"}
          </button>
        </div>
      ) : null}
      <p role="status" className="hint" style={{ margin: 0 }}>
        {problem}
      </p>
      <RunStatusBanner reason={banner} />
    </div>
  );
}
