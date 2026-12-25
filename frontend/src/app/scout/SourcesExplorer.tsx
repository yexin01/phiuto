"use client";

import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
} from "react";

import { EvidenceDrawer } from "./EvidenceDrawer";
import { HonestyLabel } from "./HonestyLabel";
import { SourceLane, type DrawerEntry, type KindFilter, type OutcomeFilter, type SourceFilters } from "./SourceLane";
import { MICRO, buttonClass, formatCount, plural } from "./ui";
import { countItems, laneTotal, type LaneCounts, type Sources } from "./useSources";
import { shownLanes } from "./lanes";
import { LANES, LANE_LABEL, LOOKUP_LANES, type Lane, type SourceItem } from "./types";

/**
 * Every source the scout touched, as a sheet on the run's board: one tab per lane (with its count),
 * filters for the kind of row and a page's outcome, a text filter, and the selected lane's rows —
 * each search followed by its results, each page with its outcome. A row opens its details in the
 * evidence drawer. While the run is live the list grows by itself, so it can be paused (WCAG
 * 2.2.2): what is shown freezes and new rows wait. A lane with no rows says "Not used in this
 * scout." only when that is known: the run has ended, every row has been read, and neither the rows
 * waiting behind a pause nor the server's counts hold one for it. Never "nothing found".
 *
 * DESIGN.md asks for ONE pause control on the live scout: pass `paused` to drive this list from the
 * run screen's control (the explorer then shows none of its own); leave it out and the explorer
 * offers its own "Pause updates".
 *
 * `sources`: the scout's feed (`useSources`), read by the run screen once for the whole board (the
 * process view counts the same rows). `live` false says the run has ended: with `sources.complete`,
 * it is what lets a lane be called unused. Mount it under the run's `key`: its tab, filters and pause
 * belong to one scout.
 */
export function SourcesExplorer({ sources, live, paused }: { sources: Sources; live: boolean; paused?: boolean }) {
  return paused === undefined ? <Explorer sources={sources} live={live} /> : <Explorer sources={sources} live={live} paused={paused} />;
}

const SHEET: CSSProperties = { minWidth: 0 };
/** A sheet's heading: a real h2, set at the h3 role — a figure's title, not a section's (as ScoutRun's). */
const H2: CSSProperties = { fontSize: "var(--text-h3)", fontWeight: 520, lineHeight: 1.18, margin: "0 0 var(--space-3)" };
const NOTE: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", lineHeight: 1.45, color: "var(--color-graphite)", margin: 0 };
const GROUP_LABEL: CSSProperties = { ...MICRO, marginRight: "var(--space-1)" };

const KIND_CHIPS: readonly { kind: keyof KindFilter; label: string }[] = [
  { kind: "query", label: "Searches" },
  { kind: "hit", label: "Results" },
  { kind: "fetch", label: "Pages" },
];

const OUTCOME_CHIPS: readonly { outcome: OutcomeFilter; label: string }[] = [
  { outcome: "all", label: "All" },
  { outcome: "read", label: "Read" },
  { outcome: "refused", label: "Refused" },
  { outcome: "failed", label: "Failed" },
];

type ByLane = Record<Lane, SourceItem[]>;

/**
 * The rows per lane. A lane whose rows did not change keeps its previous array, so its memoised
 * SourceLane skips the render: rows only ever join (never leave or change), so the same length and
 * the same last seq mean the same rows.
 */
function byLane(items: readonly SourceItem[], previous: ByLane | null): ByLane {
  const lanes = Object.fromEntries(LANES.map((lane) => [lane, [] as SourceItem[]])) as ByLane;
  for (const item of items) lanes[item.lane].push(item);
  if (previous) {
    for (const lane of LANES) {
      const rows = lanes[lane];
      const kept = previous[lane];
      if (rows.length === kept.length && rows.at(-1)?.seq === kept.at(-1)?.seq) lanes[lane] = kept;
    }
  }
  return lanes;
}

/** What an empty lane's panel says: "Not used in this scout." only when that is known (Ruling 8). */
function EmptyLane({ live, waiting, complete, failed, reported }: {
  live: boolean;
  /** Rows for this lane are held back by a pause. */
  waiting: boolean;
  /** Every row of the ended run has been read (`useSources().complete`). */
  complete: boolean;
  /** The reads stopped on an error before the end. */
  failed: boolean;
  /** The server counted rows for this lane that did not load. */
  reported: boolean;
}) {
  if (waiting) return <p style={NOTE}>New sources from this lane are waiting.</p>;
  if (live) return <p style={NOTE}>Nothing from this lane yet.</p>;
  if (!complete) return <p style={NOTE}>{failed ? "Nothing from this lane could be loaded." : "Nothing from this lane has loaded yet."}</p>;
  if (reported) return <p style={NOTE}>This lane&apos;s sources can&apos;t be shown here.</p>;
  return <HonestyLabel label={{ kind: "unused" }} />;
}

/**
 * "3 searches, 25 results and 12 pages." — only the kinds the lane has. A lookup lane's results are
 * records a lookup read straight from its source ("40 records."), as the counts by source call them.
 */
function laneSummary(counts: LaneCounts, lane: Lane): string {
  const c = counts[lane];
  const parts = [
    c.query ? plural(c.query, "search", "searches") : "",
    c.hit ? plural(c.hit, LOOKUP_LANES.has(lane) ? "record" : "result") : "",
    c.fetch ? plural(c.fetch, "page") : "",
  ].filter(Boolean);
  if (parts.length === 0) return "";
  return `${parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}` : parts[0]}.`;
}

/** The list's state in one sentence, or null when the rows speak for themselves. */
function statusOf(sources: Sources, live: boolean, empty: boolean): { text: string; retry: boolean } | null {
  if (sources.loading && !sources.error) return { text: "Reading the list of sources…", retry: false };
  if (sources.error === "gone") return { text: "This scout's sources are no longer available.", retry: false };
  if (sources.error === "not_configured") return { text: "The sources can't be shown: the scout isn't connected.", retry: false };
  if (sources.error === "unavailable") {
    return live
      ? { text: "The latest sources couldn't be loaded. The scout tries again in a moment.", retry: false }
      : { text: "The sources couldn't be loaded.", retry: true };
  }
  // after the run, until the last rows are read (a final read, or a wait the server asked for)
  if (!live && !sources.complete) return { text: "Reading the rest of the sources…", retry: false };
  if (empty) return { text: live ? "Sources appear here as the scout searches and reads." : "No sources were recorded for this scout.", retry: false };
  return null;
}

/**
 * The sentence sits in one status region that is always mounted, so a screen reader hears it change
 * (failed, finished, deleted) without focus moving (WCAG 4.1.3). Only these state changes go in it:
 * the tab counts and "N new sources waiting." change with every read and stay out, so a live scout
 * does not talk every four seconds. "Try again" sits beside the region, not in the announcement.
 */
function Status({ sources, live, empty, onRetry }: { sources: Sources; live: boolean; empty: boolean; onRetry: (e: MouseEvent<HTMLButtonElement>) => void }) {
  const status = statusOf(sources, live, empty);
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)", marginTop: status ? "var(--space-4)" : 0 }}>
      <div role="status" style={{ minWidth: 0 }}>
        {status ? <p style={status.retry ? { ...NOTE, color: "var(--color-cut)" } : NOTE}>{status.text}</p> : null}
      </div>
      {status?.retry ? (
        <button type="button" className={buttonClass("quiet")} onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

function Explorer({ sources, live, paused }: { sources: Sources; live: boolean; paused?: boolean }) {
  const uid = useId();
  const headingId = `${uid}-heading`;
  const filterId = `${uid}-filter`;
  const showId = `${uid}-show`;
  const outcomeId = `${uid}-outcome`;
  const tabId = (lane: Lane) => `${uid}-tab-${lane}`;
  const panelId = (lane: Lane) => `${uid}-panel-${lane}`;

  // WCAG 2.2.2: paused, the list shows the rows up to this seq; the rest wait
  const [frozenAt, setFrozenAt] = useState<number | null>(null);
  const lastSeq = sources.items.at(-1)?.seq ?? -1;
  const pause = useCallback((on: boolean) => setFrozenAt(on ? lastSeq : null), [lastSeq]);
  // driven from outside: freeze at the rows shown when the run screen's control was pressed
  const controlled = paused !== undefined;
  const pausedFromOutside = paused === true;
  useEffect(() => {
    if (controlled) setFrozenAt((at) => (pausedFromOutside ? (at ?? lastSeq) : null));
  }, [controlled, pausedFromOutside, lastSeq]);
  const shown = useMemo(
    () => (frozenAt === null ? sources.items : sources.items.filter((item) => item.seq <= frozenAt)),
    [sources.items, frozenAt],
  );
  const counts = useMemo(() => (frozenAt === null ? sources.counts : countItems(shown)), [frozenAt, sources.counts, shown]);
  // the previous lane arrays, so unchanged lanes keep theirs (byLane); a render React discards can
  // only leave arrays that byLane compares by their rows, so reusing them is always correct
  const lanesBefore = useRef<ByLane | null>(null);
  const lanes = useMemo(() => {
    const next = byLane(shown, lanesBefore.current);
    lanesBefore.current = next;
    return next;
  }, [shown]);
  const waiting = sources.items.length - shown.length;
  // to the minute: exact enough to tell a row past the two-day window, and steady, so a lane whose
  // rows did not change is not re-rendered by a new read time
  const now = Math.floor(sources.checkedAt / 60_000) * 60_000;

  // the first lane with rows is selected until the visitor picks one, and then it stays put
  const [chosen, setChosen] = useState<Lane | null>(null);
  // a lane held back by a pause, or counted by the server but not loaded, has its tab too
  const visible = shownLanes((lane) => laneTotal(counts, lane) + laneTotal(sources.counts, lane) + laneTotal(sources.reported, lane) > 0);
  const firstActive = LANES.find((lane) => laneTotal(counts, lane) > 0) ?? null;
  useEffect(() => {
    if (chosen === null && firstActive !== null) setChosen(firstActive);
  }, [chosen, firstActive]);
  const selected: Lane = chosen ?? firstActive ?? visible[0];

  const [kinds, setKinds] = useState<KindFilter>({ query: true, hit: true, fetch: true });
  const [outcome, setOutcome] = useState<OutcomeFilter>("all");
  const [text, setText] = useState("");
  const filters: SourceFilters = useMemo(() => ({ kinds, outcome, text }), [kinds, outcome, text]);

  const [drawer, setDrawer] = useState<{ entry: DrawerEntry; from: HTMLElement } | null>(null);
  const openDrawer = useCallback((entry: DrawerEntry, from: HTMLElement) => setDrawer({ entry, from }), []);
  const closeDrawer = useCallback(() => setDrawer(null), []);

  const tabRefs = useRef<Partial<Record<Lane, HTMLButtonElement | null>>>({});

  // "Try again" goes away when the read works, "Resume updates" when pressed after the run: focus
  // then moves to the selected tab instead of falling to the page. Only if it did fall: once the
  // visitor has moved on, nothing is taken from them.
  const refocusFrom = useRef<HTMLElement | null>(null);
  useEffect(() => {
    const from = refocusFrom.current;
    if (!from) return;
    if (from.isConnected) {
      if (document.activeElement !== from) refocusFrom.current = null;
      return;
    }
    refocusFrom.current = null;
    if (document.activeElement === null || document.activeElement === document.body) tabRefs.current[selected]?.focus();
  });
  const onRetry = (e: MouseEvent<HTMLButtonElement>) => {
    refocusFrom.current = e.currentTarget;
    sources.retry();
  };
  const onPause = (e: MouseEvent<HTMLButtonElement>) => {
    const resuming = frozenAt !== null;
    if (resuming && !live) refocusFrom.current = e.currentTarget;
    pause(!resuming);
  };

  const onTabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const at = visible.indexOf(selected);
    const next =
      e.key === "ArrowRight" ? visible[(at + 1) % visible.length]
      : e.key === "ArrowLeft" ? visible[(at - 1 + visible.length) % visible.length]
      : e.key === "Home" ? visible[0]
      : e.key === "End" ? visible[visible.length - 1]
      : null;
    if (next === null) return;
    e.preventDefault();
    setChosen(next);
    tabRefs.current[next]?.focus();
  };

  const redditSource = lanes.reddit.some((item) => item.engine === "reddit_api") ? "api" : "search";
  const settledLoad = !sources.loading;

  return (
    <section className="op-sheet" aria-labelledby={headingId} style={SHEET}>
      <h2 id={headingId} style={H2}>
        The sources the scout used
      </h2>
      <div style={{ display: "grid", gap: "var(--space-4)", minWidth: 0 }}>
        {/* one grid item: the status region stays mounted without adding a gap while it is empty */}
        <div style={{ minWidth: 0 }}>
          <p style={{ ...NOTE, maxWidth: "70ch" }}>The searches, results and pages the scout recorded, in the order they happened. Open a row to see its details.</p>
          <Status sources={sources} live={live} empty={settledLoad && sources.items.length === 0} onRetry={onRetry} />
        </div>

        {!controlled && (live || frozenAt !== null) ? (
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)" }}>
            <button type="button" className={buttonClass("quiet")} onClick={onPause}>
              {frozenAt === null ? "Pause updates" : "Resume updates"}
            </button>
            {frozenAt !== null && waiting > 0 ? <span style={NOTE}>{plural(waiting, "new source")} waiting.</span> : null}
          </div>
        ) : controlled && frozenAt !== null && waiting > 0 ? (
          <p style={NOTE}>{plural(waiting, "new source")} waiting.</p>
        ) : null}

        <div role="tablist" aria-label="Where the sources came from" className="tabs" onKeyDown={onTabKey}>
          {visible.map((lane) => {
            const total = laneTotal(counts, lane);
            const isSelected = lane === selected;
            return (
              <button
                key={lane}
                ref={(el) => {
                  tabRefs.current[lane] = el;
                }}
                type="button"
                role="tab"
                id={tabId(lane)}
                aria-selected={isSelected}
                aria-controls={panelId(lane)}
                tabIndex={isSelected ? 0 : -1}
                className="tab"
                onClick={() => setChosen(lane)}
              >
                {LANE_LABEL[lane]}{" "}
                <span data-num style={{ color: "var(--color-graphite)", fontWeight: 400 }}>
                  {formatCount(total)}
                </span>
              </button>
            );
          })}
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "var(--space-4) var(--space-6)" }}>
          <div role="group" aria-labelledby={showId} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-2)" }}>
            <span id={showId} style={GROUP_LABEL}>
              Show
            </span>
            {KIND_CHIPS.map(({ kind, label }) => (
              <button
                key={kind}
                type="button"
                className="chip"
                aria-pressed={kinds[kind]}
                onClick={() => setKinds((k) => ({ ...k, [kind]: !k[kind] }))}
              >
                {label}
              </button>
            ))}
          </div>
          <div role="group" aria-labelledby={outcomeId} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-2)" }}>
            <span id={outcomeId} style={GROUP_LABEL}>
              Outcome
            </span>
            {OUTCOME_CHIPS.map((chip) => (
              <button key={chip.outcome} type="button" className="chip" aria-pressed={outcome === chip.outcome} onClick={() => setOutcome(chip.outcome)}>
                {chip.label}
              </button>
            ))}
          </div>
          <div style={{ flex: "1 1 240px", minWidth: "min(240px, 100%)" }}>
            <label className="label" htmlFor={filterId}>
              Filter by site or title
            </label>
            <input
              id={filterId}
              className="input"
              type="search"
              value={text}
              onChange={(e) => setText(e.target.value)}
              autoComplete="off"
              spellCheck={false}
            />
          </div>
        </div>
        {outcome !== "all" ? <p style={NOTE}>An outcome applies to pages, so searches and results are hidden while one is chosen.</p> : null}

        {visible.map((lane) => {
          const total = laneTotal(counts, lane);
          return (
            <div
              key={lane}
              role="tabpanel"
              id={panelId(lane)}
              aria-labelledby={tabId(lane)}
              tabIndex={0}
              hidden={lane !== selected}
              style={{ display: "grid", gap: "var(--space-3)", minWidth: 0 }}
            >
              {!settledLoad ? null : total === 0 ? (
                <EmptyLane
                  live={live}
                  waiting={laneTotal(sources.counts, lane) > 0}
                  complete={sources.complete}
                  failed={sources.error !== null}
                  reported={laneTotal(sources.reported, lane) > 0}
                />
              ) : (
                <>
                  <p style={{ ...NOTE, color: "var(--color-ink-2)" }}>{laneSummary(counts, lane)}</p>
                  <HonestyLabel label={{ kind: "lane", lane, redditSource }} />
                  <SourceLane items={lanes[lane]} filters={filters} live={live} now={now} onOpen={openDrawer} />
                </>
              )}
            </div>
          );
        })}
      </div>
      <EvidenceDrawer entry={drawer?.entry ?? null} now={now} onClose={closeDrawer} returnFocus={drawer?.from ?? null} />
    </section>
  );
}
