"use client";

import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from "react";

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
 * While the scout runs, a "Pause updates" control freezes the list (WCAG 2.2.2, DESIGN.md); it
 * goes when the run ends, and if it held the keyboard focus, the selected tab takes it.
 */

type View = "table" | "board" | "dossier";

const TABS: readonly { id: View; label: string }[] = [
  { id: "table", label: "Table" },
  { id: "board", label: "Board" },
  { id: "dossier", label: "Dossier" },
];

/** The engine's rank order (1 first); a lead without a rank keeps its place after the ranked ones. */
function ranked(leads: Lead[]): Lead[] {
  const rank = (lead: Lead) => (typeof lead.rank === "number" && lead.rank > 0 ? lead.rank : Infinity);
  return [...leads].sort((a, b) => rank(a) - rank(b));
}

export function LeadViews({ leads, goal, live }: { leads: Lead[]; goal: GoalSpec | null; live: boolean }) {
  const base = useId();
  const [view, setView] = useState<View>("table");
  const [picked, setPicked] = useState<string | null>(null);
  // WCAG 2.2.2: while the scout runs, rows arrive and re-rank under the reader; pausing freezes what
  // is shown until they resume (the latest list is kept, never lost)
  const [frozen, setFrozen] = useState<Lead[] | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  // set by a row that opens a dossier; the effect after that render moves focus to its heading
  const focusDossier = useRef(false);
  // set by the Pause control as it leaves when the run ends, if it held focus
  const pauseHadFocusRef = useRef(false);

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

  useEffect(() => {
    if (!focusDossier.current) return;
    focusDossier.current = false;
    heading.current?.focus();
  }, [view, picked]);

  // the run ended under a reader on "Pause updates": the tab next to it, not the page, gets focus
  useEffect(() => {
    if (live || !pauseHadFocusRef.current) return;
    pauseHadFocusRef.current = false;
    tabRefs.current[TABS.findIndex((tab) => tab.id === view)]?.focus();
  }, [live, view]);

  const open = (id: string) => {
    focusDossier.current = true;
    setPicked(id);
    setView("dossier");
  };

  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const last = TABS.length - 1;
    let next: number;
    if (e.key === "ArrowRight") next = i === last ? 0 : i + 1;
    else if (e.key === "ArrowLeft") next = i === 0 ? last : i - 1;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = last;
    else return;
    e.preventDefault();
    setView(TABS[next].id);
    tabRefs.current[next]?.focus();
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

      {displayLeads.length > 0 && view !== "dossier" && displayLeads[0] ? (
        <PrioritySpotlight lead={displayLeads[0]} goal={goal} onWorkLead={open} />
      ) : null}

      <div role="tablist" aria-label="How to see the companies" className="tabs" style={{ marginBottom: "var(--space-4)" }}>
        {TABS.map((tab, i) => {
          const on = view === tab.id;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={tabId(tab.id)}
              className="tab"
              aria-selected={on}
              aria-controls={panelId(tab.id)}
              tabIndex={on ? 0 : -1}
              onClick={() => setView(tab.id)}
              onKeyDown={(e) => onTabKey(e, i)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={panelId("table")} aria-labelledby={tabId("table")} hidden={view !== "table"} className="view-panel">
        <StillProof still={!live}>
          {(still) => (
            <LeadTable
              leads={displayLeads}
              goal={goal}
              still={still}
              onOpen={open}
              dispositions={dispositions}
              onDispositionChange={setDisposition}
            />
          )}
        </StillProof>
      </div>

      <div role="tabpanel" id={panelId("board")} aria-labelledby={tabId("board")} hidden={view !== "board"} className="view-panel">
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

      <div role="tabpanel" id={panelId("dossier")} aria-labelledby={tabId("dossier")} hidden={view !== "dossier"} className="view-panel">
        {current ? (
          <div style={{ display: "grid", gap: "var(--space-6)" }}>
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
