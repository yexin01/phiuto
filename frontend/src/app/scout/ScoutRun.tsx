"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";

import { Tick } from "@/components/Proof";
import { Section } from "@/components/Section";

import { startedInThisTab } from "./engineClient";
import { CalmProgressBar } from "./run/CalmProgressBar";
import { ExportPanel } from "./ExportPanel";
import { ProcessView } from "./ProcessView";
import { Results } from "./Results";
import { RunStatusBanner, bannerReasonFor } from "./RunStatusBanner";
import type { ScoutState, SourceRows } from "./scoutReducer";
import { SourcesExplorer } from "./SourcesExplorer";
import { SCOUT_PATH, isScoutId, type PublicRun, type ScoutId } from "./types";
import { DATA_FONT, Digits, StatusText, buttonClass, domainOf, formatDuration, useInterval, type Tone } from "./ui";
import { useScoutRun } from "./useScoutRun";
import { heldCounts, useSources } from "./useSources";

// ── the token in the fragment (ledger Ruling 16, revised) ────────────────────

function subscribeToHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** The token after `#` — or, on a link made before the token moved there, in `?id=`. */
function readToken(): string {
  return window.location.hash.slice(1) || new URLSearchParams(window.location.search).get("id") || "";
}

/** The server never sees a fragment: it renders the opening state, never "invalid link". */
function noTokenOnTheServer(): null {
  return null;
}

/**
 * `/scout/run#<token>`: reads the token, refuses a malformed one without asking the engine, and
 * mounts one run's screen per token.
 */
export function ScoutRun() {
  const token = useSyncExternalStore(subscribeToHash, readToken, noTokenOnTheServer);
  // Next moves the address bar to /scout/run#… only when a navigation commits, so the first
  // render after the entry page's router.push still reads that page's empty fragment. Until the
  // first commit nothing is judged, and a real link never flashes "isn't valid".
  const [settled, setSettled] = useState(false);
  useEffect(() => setSettled(true), []);

  useEffect(() => {
    const legacy = new URLSearchParams(window.location.search).get("id");
    if (legacy === null) return;
    // a link from before the token moved into the fragment: move it there, out of the query string
    window.history.replaceState(null, "", `${window.location.pathname}#${window.location.hash.slice(1) || legacy}`);
  }, []);

  if (token === null || !settled) return <Opening />;
  if (!isScoutId(token)) return <InvalidLink />;
  return <RunScreen key={token} id={token} />;
}

// ── layout ───────────────────────────────────────────────────────────────────

function Frame({ children }: { children: ReactNode }) {
  return (
    <Section
      label="Your scout"
      rule={false}
      padding="clamp(32px, 5vw, 64px) var(--page-pad) clamp(56px, 8vw, 112px)"
      innerStyle={{ display: "grid", gap: "var(--space-8)" }}
    >
      {children}
    </Section>
  );
}

const H1: CSSProperties = {
  fontSize: "var(--text-h1)",
  fontWeight: 540,
  lineHeight: 1.02,
  letterSpacing: "-0.028em",
  margin: 0,
  overflowWrap: "anywhere",
};

const LEDE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "var(--text-lede)",
  lineHeight: 1.55,
  color: "var(--color-ink-2)",
  maxWidth: "58ch",
  margin: 0,
};

const NOTE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
  margin: 0,
};

const UI_TEXT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  lineHeight: 1.5,
  color: "var(--color-text)",
  margin: 0,
};

// ── states without a run ─────────────────────────────────────────────────────

/** Before the fragment is read: the same neutral frame the run screen opens in. */
function Opening() {
  return (
    <Frame>
      <h1 style={H1}>Your scout</h1>
      <p style={NOTE}>Opening your scout…</p>
      <noscript>
        <p style={UI_TEXT}>A scout runs live in the page, so it needs JavaScript to show you anything.</p>
      </noscript>
    </Frame>
  );
}

function InvalidLink() {
  return (
    <Frame>
      <h1 style={H1}>This scout link isn&apos;t valid</h1>
      <p style={LEDE}>Check that you copied the whole link, or start a new scout.</p>
      <div>
        <Link href={SCOUT_PATH} className={buttonClass("ink")}>
          Start a scout
        </Link>
      </div>
    </Frame>
  );
}

/**
 * `deletedHere`: the scout was deleted from this page, so the screen says so plainly (F5 brief
 * Revision 3 of 15:30, carried from F4-review-5 I-2) and focus moves to that sentence: the delete
 * button that had focus went with the board, and focus must not fall to the page. A link that was
 * already dead when opened (deleted elsewhere, or expired: every public 404 has one shape) says both
 * and leaves focus where it is.
 */
function Gone({ deletedHere }: { deletedHere: boolean }) {
  const lede = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (deletedHere) lede.current?.focus();
  }, [deletedHere]);
  return (
    <div style={{ display: "grid", gap: "var(--space-4)", justifyItems: "start" }}>
      <p ref={lede} tabIndex={-1} style={LEDE}>
        {deletedHere ? "Deleted. Nobody can open this scout any more." : "This scout was deleted or has expired."}
      </p>
      <Link href={SCOUT_PATH} className={buttonClass("ink")}>
        {deletedHere ? "Scout another site" : "Start a new scout"}
      </Link>
    </div>
  );
}

/**
 * Why a run stopped, in the screen's own words (ledger Rulings 25 and 30): the code and the status
 * are mapped here, and no sentence the engine wrote is shown — those were written for a key holder.
 */
function stoppedSentence(run: PublicRun | null): string {
  const code = run?.error_help?.code ?? "";
  if (code === "site_unreadable")
    return "We couldn't read that website, so there was nothing to search from. Check the address, and that the site opens in an ordinary browser without a login. A site that refuses automated readers is reported as blocked, not worked around.";
  if (code === "interrupted" || run?.status === "interrupted")
    return "The scout was restarted before it finished. What it had found is kept below.";
  if (run?.status === "cancelled") return "This scout was stopped before it finished. What it had found is kept below.";
  return "The scout stopped on a problem on our side. It isn't anything about your website.";
}

/** A ruled note: red only when the run genuinely failed; a restart or a stop is simply said. */
function Stopped({ run }: { run: PublicRun | null }) {
  return (
    <div
      style={{
        padding: "var(--space-3) 0 var(--space-3) var(--space-4)",
        borderLeft: `2px solid ${run?.status === "failed" ? "var(--color-cut)" : "var(--color-text)"}`,
      }}
    >
      <p style={{ ...UI_TEXT, maxWidth: "70ch" }}>{stoppedSentence(run)}</p>
    </div>
  );
}

// ── the run screen ───────────────────────────────────────────────────────────

/**
 * The run's state as words; the one confirmation, "Done", carries an ink tick (a step reported, not a
 * source check). A scout deleted from this page says "Deleted", as the sentence under it does: only a
 * link that was already dead when opened can be either.
 */
function statusOf(state: ScoutState, deletedHere: boolean): { label: string; tone: Tone; done: boolean } {
  switch (state.phase) {
    case "done":
      return { label: "Done", tone: "ink", done: true };
    case "failed":
      return { label: "Stopped", tone: state.run?.status === "failed" ? "cut" : "graphite", done: false };
    case "gone":
      return { label: deletedHere ? "Deleted" : "Deleted or expired", tone: "graphite", done: false };
    case "refused":
      return { label: "Not connected", tone: "cut", done: false };
    default:
      if (!state.run) return { label: "Connecting", tone: "graphite", done: false };
      if (state.run.status === "queued") return { label: "Waiting to start", tone: "graphite", done: false };
      if (state.run.status === "awaiting_user") return { label: "Waiting", tone: "graphite", done: false };
      return { label: "Scouting", tone: "ink", done: false };
  }
}

function elapsedLine(state: ScoutState, now: number): string {
  const run = state.run;
  if (!run) return "";
  const started = Date.parse(run.created_at);
  if (state.phase === "live") return now && !Number.isNaN(started) ? `Running for ${formatDuration((now - started) / 1000)}` : "";
  const took = run.result?.elapsed_seconds;
  if (typeof took === "number" && took > 0) return `Took ${formatDuration(took)}`;
  const ended = Date.parse(run.updated_at);
  return Number.isNaN(started) || Number.isNaN(ended) ? "" : `Took ${formatDuration((ended - started) / 1000)}`;
}

/**
 * The run's age, ticking once a second while it is live. Its own component, so the tick re-renders
 * this line and nothing else on the screen (the process view, the results and the sources under it
 * do not need a clock).
 */
function Elapsed({ state }: { state: ScoutState }) {
  const [now, setNow] = useState(0);
  useInterval(() => setNow(Date.now()), state.phase === "live" ? 1000 : null);
  const elapsed = elapsedLine(state, now);
  return elapsed ? (
    <span style={{ ...NOTE, fontSize: "var(--text-ui)" }}>
      <Digits text={elapsed} />
    </span>
  ) : null;
}

function RunScreen({ id }: { id: ScoutId }) {
  const { state, forget } = useScoutRun(id);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const [deletedHere, setDeletedHere] = useState(false);
  // the visitor who just started this scout gets its link once, in full: it is the only way back
  const fresh = startedInThisTab(id);

  const live = state.phase === "live";
  const settled = state.phase === "done" || state.phase === "failed";
  // What the run is, is known once a snapshot has landed, or once the stream has said it ended.
  // Until then (a moment, on opening a link) the board would have to guess: whether the process
  // opens full or as a summary, and whether the sources list is still growing.
  const known = state.run !== null || settled;

  useEffect(() => {
    if (copy === "idle") return;
    const t = setTimeout(() => setCopy("idle"), 2400);
    return () => clearTimeout(t);
  }, [copy]);

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
  };

  const status = statusOf(state, deletedHere);
  const site = domainOf(state.run?.website ?? state.website);

  return (
    <Frame>
      <header style={{ display: "grid", gap: "var(--space-3)", paddingBottom: "var(--space-6)", borderBottom: "1px solid var(--color-hairline)" }}>
        <h1 style={H1}>{site || "Your scout"}</h1>
        {/* the tick draws when "Done" arrives; the elapsed time ticks outside the live region */}
        <div data-proof="play" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-2) var(--space-6)" }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--space-2)" }}>
            {status.done ? <Tick kind="ink" size={16} /> : null}
            <span role="status">
              <StatusText tone={status.tone}>{status.label}</StatusText>
            </span>
          </span>
          {live && state.connection === "retrying" ? <StatusText tone="graphite">Reconnecting…</StatusText> : null}
          <Elapsed state={state} />
        </div>
        {state.phase === "gone" ? null : (
          <>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)" }}>
              <p style={NOTE}>
                {fresh
                  ? "Keep this link: there is no account, so it is the only way back to your scout. Anyone you send it to can open it."
                  : "Anyone with this link can open this scout."}
              </p>
              <button type="button" className={buttonClass("quiet")} onClick={copyLink}>
                Copy link
              </button>
              <span role="status" style={NOTE}>
                {copy === "copied" ? "Link copied." : copy === "failed" ? "Couldn't copy the link. Take it from the address bar." : ""}
              </span>
            </div>
            {fresh ? (
              <p style={{ ...NOTE, fontFamily: DATA_FONT, color: "var(--color-text)", overflowWrap: "anywhere" }}>{window.location.href}</p>
            ) : null}
          </>
        )}
      </header>

      {state.phase === "gone" ? (
        <Gone deletedHere={deletedHere} />
      ) : state.phase === "refused" && state.error ? (
        <RunStatusBanner reason={bannerReasonFor(state.error.code, 0) ?? "network"} />
      ) : !known ? (
        <p style={NOTE}>Opening your scout…</p>
      ) : (
        <>
          {state.phase === "failed" ? <Stopped run={state.run} /> : null}
          <Board
            id={id}
            state={state}
            live={live}
            settled={settled}
            onDeleted={() => {
              setDeletedHere(true);
              forget();
            }}
          />
          {ABUSE_CONTACT ? <ReportLink /> : null}
        </>
      )}
    </Frame>
  );
}

/**
 * The run's board, mounted once the run's state is known. It reads the scout's sources feed once for
 * everything on it: the explorer lists the rows and the process figure counts them (F2 review I-2),
 * so the rate-limited feed is polled once and both say the same. Mounted only now, as the explorer
 * always was: a link still opening has no state to judge the feed's end by, and a deleted or dead
 * scout is not read again.
 */
function Board({ id, state, live, settled, onDeleted }: { id: ScoutId; state: ScoutState; live: boolean; settled: boolean; onDeleted: () => void }) {
  const sources = useSources(id, live);
  const rows = useMemo(() => heldCounts(sources.counts, sources.reported), [sources.counts, sources.reported]);
  return (
    // No data-proof on the board: each figure on it decides for itself what draws (DESIGN.md, "The live scout").
    <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)", display: "grid", gap: "clamp(10px, 2.2vw, 28px)" }}>
      <Process state={state} rows={rows} />
      {/* Results are sheets of their own, and say once that a language model wrote them. */}
      {state.run ? <Results run={state.run} /> : null}
      <SourcesExplorer sources={sources} live={live} />
      <ExportPanel id={id} finished={settled} onDeleted={onDeleted} />
    </div>
  );
}

// ── the process, full or summed up ───────────────────────────────────────────

/**
 * The process figure's place on the board (F5 brief item 1, F2 report concern 2). While the run is
 * live it is F2's full live view. A visitor who watched the run keeps that view when it ends: its end
 * lands in view (the last stage tick, "Finished", the stamp: DESIGN.md, "The live scout"), and the
 * results they may be reading below do not jump up under them. A scout that had already ended when
 * this page opened it starts as a summary, its stages and its counts by source, and "Show the
 * process" opens the whole figure, drawn and still.
 */
function Process({ state, rows }: { state: ScoutState; rows: SourceRows }) {
  const [opened, setOpened] = useState(false);

  const figure = useRef<HTMLDivElement>(null);
  const focusFigure = useRef(false);
  useEffect(() => {
    if (!focusFigure.current) return;
    focusFigure.current = false;
    figure.current?.querySelector<HTMLElement>("h2")?.focus();
  });

  return (
    <div style={{ display: "grid", gap: "var(--space-3)" }}>
      <CalmProgressBar
        state={state}
        isInspectorOpen={opened}
        onToggleInspector={() => {
          if (!opened) focusFigure.current = true;
          setOpened((prev) => !prev);
        }}
      />
      {opened ? (
        <div ref={figure} style={{ display: "contents" }}>
          <ProcessView state={state} rows={rows} />
        </div>
      ) : null}
    </div>
  );
}


// ── reporting a scout (ledger Ruling 66c) ────────────────────────────────────

/**
 * One plain address, or "": a value that could add a recipient or a header to the mail (a `?`, `&`,
 * `#`, comma, semicolon or space) is refused rather than escaped. A `mailto:` prefix is accepted.
 */
function abuseAddress(raw: string | undefined): string {
  const text = (raw ?? "").trim().replace(/^mailto:/i, "");
  return /^[^\s@?&#,;:/\\<>"'()[\]]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/i.test(text) ? text : "";
}

/**
 * Where anyone who opens a scout can report it: the operator's abuse address, fixed when the site is
 * built (`NEXT_PUBLIC_ABUSE_CONTACT`, frontend/.env.example); unset, no link is shown. Read here, not
 * in live.ts beside the scout's other switches, only because live.ts is not this task's file.
 */
const ABUSE_CONTACT = abuseAddress(process.env.NEXT_PUBLIC_ABUSE_CONTACT);

/** The scout's own link goes into the draft, so the operator knows which scout is meant; the visitor sees it before sending. */
function ReportLink() {
  const subject = encodeURIComponent("Report a scout");
  const body = encodeURIComponent(`Scout link: ${window.location.href}\n\nWhat is wrong with it:\n`);
  return (
    <p style={{ margin: 0 }}>
      <a href={`mailto:${ABUSE_CONTACT}?subject=${subject}&body=${body}`} className={buttonClass("quiet")}>
        Report this scout
      </a>
    </p>
  );
}
