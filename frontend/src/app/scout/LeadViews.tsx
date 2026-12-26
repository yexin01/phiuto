"use client";

import {
  useEffect,
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type KeyboardEvent,
  type Ref,
  type RefObject,
} from "react";

import { LeadBoard } from "./LeadBoard";
import { LeadDossier, StillProof } from "./LeadDossier";
import { LeadTable } from "./LeadTable";
import { PrioritySpotlight } from "./dashboard/PrioritySpotlight";
import type { GoalSpec, Lead } from "./types";
import { buttonClass, plural } from "./ui";
import { ExportToolbar } from "./workflow/ExportToolbar";
import { LeadFilterBar } from "./workflow/LeadFilterBar";
import { applyLeadFilters, DEFAULT_FILTER_CRITERIA } from "./workflow/leadFilters";
import { useSessionDisposition } from "./workflow/useSessionDisposition";
import type { LeadFilterCriteria } from "./workflow/workflowTypes";

/**
 * The companies in the three shapes a seller reads them: a table to scan, a board by what to do
 * next, and a dossier per company. The tablist roves like the site's OutputViews: Left and Right
 * move between tabs and select them, Home and End jump to the ends, and only the selected tab is
 * in the tab order. Every panel stays mounted and the others are `hidden`, so each tab's
 * `aria-controls` always resolves. A company's name in the table or on the board opens its
 * dossier and hands focus to its heading. Ids come from `useId`, so nothing clashes on the page.
 *
 * From 1280px the dossier is a sheet beside the list instead of a third tab: the tablist then has
 * two tabs (Table, Board), only one tabpanel is exposed, and the sheet is a labelled region that
 * sticks under the header and scrolls on its own. Below 1280px it stays the third tab. Either way
 * `Escape` closes the dossier and hands focus back to the company (or the card) that opened it.
 * While the scout runs, a "Pause updates" control freezes the list (WCAG 2.2.2, DESIGN.md); it
 * goes when the run ends, and if it held the keyboard focus, the selected tab takes it.
 */

type View = "table" | "board" | "dossier";

/** What the page outside the list can ask of it: open a company's dossier, as a "Start here" card does. */
export type LeadViewsHandle = { open: (id: string, from: HTMLElement) => void };

const TABS: readonly { id: View; label: string }[] = [
  { id: "table", label: "Table" },
  { id: "board", label: "Board" },
  { id: "dossier", label: "Dossier" },
];

/** From this width the dossier sits beside the list (keep in step with `.op-split` in globals.css). */
const WIDE_QUERY = "(min-width: 1280px)";

function watchWide(onChange: () => void): () => void {
  const query = window.matchMedia(WIDE_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** False on the server and for the first client render, so hydration matches; then the real width. */
function useWide(): boolean {
  return useSyncExternalStore(
    watchWide,
    () => window.matchMedia(WIDE_QUERY).matches,
    () => false,
  );
}

/** The engine's rank order (1 first); a lead without a rank keeps its place after the ranked ones. */
function ranked(leads: Lead[]): Lead[] {
  const rank = (lead: Lead) => (typeof lead.rank === "number" && lead.rank > 0 ? lead.rank : Infinity);
  return [...leads].sort((a, b) => rank(a) - rank(b));
}

export function LeadViews({ leads, goal, live, ref }: { leads: Lead[]; goal: GoalSpec | null; live: boolean; ref?: Ref<LeadViewsHandle> }) {
  const base = useId();
  const wide = useWide();
  // the list the seller reads in (table or board) and, apart from it, whether a dossier is open: below
  // 1280px an open dossier is the third tab, from 1280px it is the sheet beside the list
  const [view, setView] = useState<"table" | "board">("table");
  const [dossierOpen, setDossierOpen] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  // WCAG 2.2.2: while the scout runs, rows arrive and re-rank under the reader; pausing freezes what
  // is shown until they resume (the latest list is kept, never lost)
  const [frozen, setFrozen] = useState<Lead[] | null>(null);
  const tabRefs = useRef<Partial<Record<View, HTMLButtonElement | null>>>({});
  const heading = useRef<HTMLHeadingElement>(null);
  const split = useRef<HTMLDivElement>(null);
  // a row that opens a dossier bumps `focusTick`; the effect after that render moves focus to its heading
  const [focusTick, setFocusTick] = useState(0);
  // Escape bumps `closeTick` and raises `refocus`; the effect after that render gives focus back to the
  // company that opened it, once. `closeTick` alone never resets, so without the flag every later
  // Table/Board switch (the effect also depends on `view`) would pull focus back to the old row.
  const [closeTick, setCloseTick] = useState(0);
  const refocus = useRef(false);
  const openedBy = useRef<string | null>(null);
  // the control outside the list that opened the dossier, which then takes the focus back
  const openedFrom = useRef<HTMLElement | null>(null);
  // set by the Pause control as it leaves when the run ends, if it held the keyboard focus
  const pauseHadFocusRef = useRef(false);
  // polite status for screen readers: opening and closing the dossier is otherwise silent
  const [said, setSaid] = useState("");

  // Workflow triage & session dispositions
  const { dispositions, setDisposition } = useSessionDisposition();
  const [criteria, setCriteria] = useState<LeadFilterCriteria>(DEFAULT_FILTER_CRITERIA);

  const latest = useMemo(() => ranked(leads), [leads]);
  const paused = live && frozen !== null;
  const ordered = paused ? frozen : latest;
  const waiting = paused ? latest.filter((lead) => !frozen.some((shown) => shown.id === lead.id)).length : 0;

  // Filter pipeline
  const filteredResult = useMemo(
    () => applyLeadFilters(ordered, criteria, dispositions),
    [ordered, criteria, dispositions]
  );
  const displayLeads = filteredResult.leads;

  // a picked company stays picked while snapshots arrive; before any pick, the first one is shown
  const current =
    displayLeads.find((lead) => lead.id === picked) ??
    displayLeads[0] ??
    ordered.find((lead) => lead.id === picked) ??
    ordered[0] ??
    null;

  const currentIdx = current ? displayLeads.findIndex((l) => l.id === current.id) : -1;
  const queueProps =
    currentIdx !== -1 && displayLeads.length > 1
      ? {
          currentIndex: currentIdx,
          totalCount: displayLeads.length,
          onNavigate: (idx: number) => {
            if (displayLeads[idx]) {
              setPicked(displayLeads[idx].id);
            }
          },
        }
      : undefined;

  const tabs = wide ? TABS.filter((tab) => tab.id !== "dossier") : TABS;
  // the tab the reader is on: with the sheet beside the list, the list's own view
  const selected: View = !wide && dossierOpen ? "dossier" : view;
  const sheetShown = dossierOpen && current !== null;

  useEffect(() => {
    if (focusTick === 0) return;
    heading.current?.focus();
  }, [focusTick]);

  // Escape closed the dossier: the company that opened it takes focus back, else the tab the list is on
  useEffect(() => {
    if (!refocus.current) return;
    refocus.current = false;
    const id = openedBy.current;
    const outside = openedFrom.current?.isConnected ? openedFrom.current : null;
    const back =
      outside ??
      [...(split.current?.querySelectorAll<HTMLElement>("[data-open-lead]") ?? [])].find(
        (el) => el.dataset.openLead === id && el.getClientRects().length > 0,
      );
    (back ?? tabRefs.current[view])?.focus();
  }, [closeTick, view]);

  // the run ended under a reader on "Pause updates": the tab next to it, not the page, gets focus
  useEffect(() => {
    if (live || !pauseHadFocusRef.current) return;
    pauseHadFocusRef.current = false;
    tabRefs.current[selected]?.focus();
  }, [live, selected]);

  const open = (id: string) => {
    openedFrom.current = null;
    openedBy.current = id;
    setPicked(id);
    setDossierOpen(true);
    setFocusTick((n) => n + 1);
    const name = ordered.find((lead) => lead.id === id)?.company.name;
    setSaid(name ? `Dossier open for ${name}. Escape closes it.` : "Dossier open. Escape closes it.");
  };

  // a card above the list can name a company the filters or a pause hide: show it, never its neighbour
  useImperativeHandle(ref, () => ({
    open: (id, from) => {
      if (!ordered.some((lead) => lead.id === id)) setFrozen(null);
      if (!displayLeads.some((lead) => lead.id === id)) setCriteria(DEFAULT_FILTER_CRITERIA);
      open(id);
      openedFrom.current = from;
    },
  }));

  const close = () => {
    // a company opened from a row: focus goes back to the row of the company the dossier shows now
    if (openedBy.current !== null && current) openedBy.current = current.id;
    setDossierOpen(false);
    refocus.current = true;
    setCloseTick((n) => n + 1);
    setSaid("Dossier closed.");
  };

  const choose = (id: View) => {
    if (id === "dossier") {
      openedBy.current = null;
      openedFrom.current = null;
      setDossierOpen(true);
      return;
    }
    setView(id);
    // below 1280px the list and the dossier take turns; beside it, the sheet stays
    if (!wide) setDossierOpen(false);
  };

  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const last = tabs.length - 1;
    let next: number;
    if (e.key === "ArrowRight") next = i === last ? 0 : i + 1;
    else if (e.key === "ArrowLeft") next = i === 0 ? last : i - 1;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = last;
    else return;
    e.preventDefault();
    choose(tabs[next].id);
    tabRefs.current[tabs[next].id]?.focus();
  };

  // Escape in the list or the dossier closes the dossier. Not while an evidence drawer or a text field
  // has it (the drawer is a dialog; a field's own Escape is its business).
  const onSplitKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "Escape" || e.defaultPrevented || !dossierOpen) return;
    const target = e.target as HTMLElement;
    if (target.closest("dialog") || target.closest("input, textarea")) return;
    e.preventDefault();
    close();
  };

  const tabId = (v: View) => `${base}-tab-${v}`;
  const panelId = (v: View) => `${base}-panel-${v}`;

  return (
    <div style={{ minWidth: 0 }}>
      {live ? (
        <PauseControl paused={paused} waiting={waiting} onToggle={() => setFrozen(paused ? null : latest)} hadFocusRef={pauseHadFocusRef} />
      ) : null}

      {/* Triage Search & Filters */}
      <LeadFilterBar
        criteria={criteria}
        onCriteriaChange={setCriteria}
        result={filteredResult}
        dispositions={dispositions}
      />

      {/* Instant Client CRM CSV & Territory Markdown Export */}
      <ExportToolbar leads={displayLeads} goal={goal} dispositions={dispositions} />

      {displayLeads.length > 0 && selected !== "dossier" && displayLeads[0] ? (
        <PrioritySpotlight lead={displayLeads[0]} goal={goal} onWorkLead={open} />
      ) : null}

      <p className="sr-only" role="status">
        {said}
      </p>

      {/* they sit beside "Good fit" and "Not a fit", which the next scout does read */}
      <p className="hint">Star, Queue, Done and Drop are your own notes, kept in this tab only. The next scout does not learn from them.</p>

      <div ref={split} className="op-split" data-wide={wide ? "" : undefined} data-open={wide && sheetShown ? "" : undefined} onKeyDown={onSplitKey}>
        <div className="op-split-list">
          <div role="tablist" aria-label="How to see the companies" className="tabs" style={{ marginBottom: "var(--space-4)" }}>
            {tabs.map((tab, i) => {
              const on = selected === tab.id;
              return (
                <button
                  key={tab.id}
                  ref={(el) => {
                    tabRefs.current[tab.id] = el;
                  }}
                  type="button"
                  role="tab"
                  id={tabId(tab.id)}
                  className="tab"
                  aria-selected={on}
                  aria-controls={panelId(tab.id)}
                  tabIndex={on ? 0 : -1}
                  onClick={() => choose(tab.id)}
                  onKeyDown={(e) => onTabKey(e, i)}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div role="tabpanel" id={panelId("table")} aria-labelledby={tabId("table")} hidden={selected !== "table"} className="view-panel">
            <StillProof still={!live}>
              {(still) => (
                <LeadTable
                  leads={displayLeads}
                  goal={goal}
                  still={still}
                  onOpen={open}
                  openId={dossierOpen && current ? current.id : null}
                  compact={wide && sheetShown}
                  dispositions={dispositions}
                  onDispositionChange={setDisposition}
                />
              )}
            </StillProof>
          </div>

          <div role="tabpanel" id={panelId("board")} aria-labelledby={tabId("board")} hidden={selected !== "board"} className="view-panel">
            <StillProof still={!live}>
              {(still) => (
                <LeadBoard
                  leads={displayLeads}
                  still={still}
                  onOpen={open}
                  dispositions={dispositions}
                  onDispositionChange={setDisposition}
                />
              )}
            </StillProof>
          </div>
        </div>

        {/* below 1280px the third tab's panel; from 1280px a labelled region beside the list, never a tabpanel */}
        <div
          {...(wide ? { role: "region", "aria-label": "Dossier" } : { role: "tabpanel", "aria-labelledby": tabId("dossier") })}
          id={panelId("dossier")}
          hidden={!dossierOpen}
          className="view-panel op-split-sheet"
        >
          {current ? (
            // the dossier lies on its desk: the one sheet on the page that is lifted off the paper
            <div className="board op-desk" style={{ display: "grid", gap: "var(--space-6)" }}>
              {wide ? (
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button type="button" className={buttonClass("quiet")} aria-keyshortcuts="Escape" onClick={close}>
                    Close dossier
                  </button>
                </div>
              ) : null}
              {displayLeads.length > 1 ? (
                <div style={{ maxWidth: "32rem" }}>
                  <label className="label" htmlFor={`${base}-pick`}>
                    Company
                  </label>
                  <select id={`${base}-pick`} className="input" value={current.id} onChange={(e) => setPicked(e.target.value)}>
                    {displayLeads.map((lead) => (
                      <option key={lead.id} value={lead.id}>
                        {lead.company.name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}
              {/* keyed: a new pick is a new proof, so while the run is live its marks draw again */}
              <StillProof still={!live}>
                {(still) => (
                  <LeadDossier
                    key={current.id}
                    lead={current}
                    goal={goal}
                    still={still}
                    headingRef={heading}
                    queueProps={queueProps}
                    currentDisposition={dispositions[current.id]}
                    onDispositionChange={setDisposition}
                  />
                )}
              </StillProof>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

/**
 * "Pause updates" / "Resume updates", rendered only while the scout runs. When the run ends it
 * goes; once its node has left the page, focus is on the body and nothing can tell where it was.
 * A layout effect's cleanup runs before React takes the node out, so it can still see whether
 * the button held focus, and it leaves that answer in `hadFocusRef` for the list to act on.
 * The "waiting" line is a status message (WCAG 4.1.3): its live region mounts with the button and
 * only its text changes, so a screen-reader user who paused the list still hears companies arrive.
 */
function PauseControl({
  paused,
  waiting,
  onToggle,
  hadFocusRef,
}: {
  paused: boolean;
  waiting: number;
  onToggle: () => void;
  hadFocusRef: RefObject<boolean>;
}) {
  const button = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const el = button.current;
    return () => {
      hadFocusRef.current = el !== null && el === document.activeElement;
    };
  }, [hadFocusRef]);
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "0 var(--space-4)", marginBottom: "var(--space-2)" }}>
      <button ref={button} type="button" className={buttonClass("quiet")} onClick={onToggle}>
        {paused ? "Resume updates" : "Pause updates"}
      </button>
      <span className="hint" role="status">
        {paused && waiting ? `${plural(waiting, "new company", "new companies")} waiting.` : ""}
      </span>
    </div>
  );
}
