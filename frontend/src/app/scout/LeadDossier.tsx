import { Fragment, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type Ref } from "react";

import { Claim, Endnotes, Galley, Mark, Tick, type Note as ProofNote } from "@/components/Proof";

import { DossierHeader } from "./dossier/DossierHeader";
import { DossierTabs, type DossierTabId } from "./dossier/DossierTabs";
import { CompanyFacts, CompanyTimeline, HiringByTeam, StackFacts, leadExtras } from "./extras";
import { PersonaOpenerSelector } from "./workflow/PersonaOpenerSelector";
import { RegistryDeepLinks } from "./workflow/RegistryDeepLinks";
import type { LeadDisposition } from "./workflow/workflowTypes";
import type {
  CompetitorView,
  ContactRoute,
  CriterionResult,
  Evidence,
  GoalSpec,
  Lead,
  LeadStatus,
  Route,
  Signal,
  SignalType,
  SourceKind,
} from "./types";
import { fitWords, items, lines, reasonToCall, roleName, roleToReach, strongestSignal } from "./words.ts";
import { DATA_FONT, ExternalLink, MICRO, plural, safeHttpUrl, type Tone } from "./ui";

/**
 * One company, set as a proof (DESIGN.md "The Checked Proof"), and the small kit the other result
 * views share with it: the table, the board, the narrative and the studies read the same words for
 * a route, a fit, a signal and a source from here, so a company is never described two ways.
 *
 * The palette law, as the results apply it:
 *   check   blue pencil   only where a page the scout read itself backs the claim (grounded
 *                         evidence with an address and a retrieval date; the margin note says which)
 *   infer   graphite      inferred, or backed only by a search result nobody opened
 *   cut     red strike    what the scout could not verify
 *   signal  highlighter   the one reason to get in touch now, at most one per company
 *
 * People-free (ledger Ruling 15): a public scout holds companies and the ROLE to reach, never a
 * person. There is no person, buying group, profile link or personal route to render, and the
 * person dial is not collected. The one drafted message (`PersonaOpenerSelector`) is addressed to
 * a role, with a bracketed line for the seller's own offer; it never names a person. Free text the engine or a model wrote (a description, a quote,
 * a signal's summary, the drafted angle) sits in a labelled frame ("Read from nordlys.se"), never
 * in Phiuto's own voice (Rulings 34 and 45); an engine address is shown as its host only
 * (Addendum 5) and linked only through `ExternalLink`.
 *
 * No "use client": only the run screen's client tree imports this kit (Results and LeadViews, and
 * the views they render). `StillProof` holds state and a layout effect, so never render it, or a
 * view that uses it, from a server component.
 */

// ── the shared words ─────────────────────────────────────────────────────────

// The pure helpers live in words.ts (no React, so the export utilities and the node checks can load them).
export { fitWords, items, lines, reasonToCall, roleName, roleToReach, strongestSignal };

/** Where a company stands, in the seller's terms (frontend contract, "People-free results"). */
export const ROUTE_LABEL: Record<Route, string> = {
  personal_priority: "Work this account this week",
  personal_standard: "Work it when there is room",
  sequence_candidate: "Keep warm",
  hold_for_signal: "Watch for a signal",
  skip: "Skip for now",
};

/** Most urgent first. */
export const ROUTE_ORDER: readonly Route[] = [
  "personal_priority",
  "personal_standard",
  "sequence_candidate",
  "hold_for_signal",
  "skip",
];

export function routeOf(lead: Lead): Route | null {
  const route = lead.routing?.route;
  return typeof route === "string" && Object.hasOwn(ROUTE_LABEL, route) ? route : null;
}

/**
 * A company's standing. Every fitting company in a public scout is `company_only` because no name
 * was looked for: that is "a company that fits", never a failure (Ruling 15).
 */
const STATUS: Record<LeadStatus, { text: string; tone: Tone }> = {
  qualifying: { text: "A company that fits", tone: "ink" },
  unreachable: { text: "A company that fits", tone: "ink" },
  company_only: { text: "A company that fits", tone: "ink" },
  undecidable: { text: "Not settled: its public pages don't say enough", tone: "graphite" },
  disqualified: { text: "Doesn't fit", tone: "graphite" },
};

export function statusOf(lead: Lead): { text: string; tone: Tone } {
  return Object.hasOwn(STATUS, lead.status) ? STATUS[lead.status] : { text: "A company the scout checked", tone: "graphite" };
}

/** The companies that count as found: the rest were checked and did not settle, or did not fit. */
export function fits(lead: Lead): boolean {
  return lead.status === "qualifying" || lead.status === "unreachable" || lead.status === "company_only";
}

/**
 * A playbook segment's own test ("C-p…", strategy.is_segment_criterion): it says which play a
 * company belongs to, not whether it fits, so the engine leaves it out of the fit and out of the
 * reasons (deliver._scored), and so do the results.
 */
function isSegmentTest(criterion: CriterionResult): boolean {
  return typeof criterion.criterion_id === "string" && criterion.criterion_id.startsWith("C-p");
}

/** A 0–1 dial as a whole percentage, or "" when there is no number. */
export function percent(value: number): string {
  return Number.isFinite(value) ? `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%` : "";
}

/** Each signal type in words the scout owns: the type is structured data, its summary is not. */
export const SIGNAL_LABEL: Record<SignalType, string> = {
  hiring_relevant_role: "Hiring for a matching role",
  regulatory_obligation: "A regulatory obligation applies",
  funding: "Funding reported",
  leadership_change: "A leadership change reported",
  expansion: "Expansion reported",
  product_launch: "Product launch reported",
  news_mention: "Mentioned in the news",
  competitor_footprint: "Uses a competing product",
};

export function signalLabel(signal: Signal): string {
  return Object.hasOwn(SIGNAL_LABEL, signal.type) ? SIGNAL_LABEL[signal.type] : "A signal";
}

/** When a signal happened: its age if the engine dated it, else its date as given, else "Undated". */
export function signalWhen(signal: Signal): string {
  const age = signal.age_days;
  if (typeof age === "number" && Number.isFinite(age) && age >= 0) {
    if (age === 0) return "Today";
    if (age === 1) return "Yesterday";
    return age < 60 ? `${age} days ago` : `${Math.round(age / 30)} months ago`;
  }
  return partialDate(signal.date) || "Undated";
}

/** The sentence every public result says where a name would be. */
export function roleSentence(goal: GoalSpec | null): string {
  const role = roleName(roleToReach(goal));
  return role ? `The role to reach: ${role}. Public scouts do not show names.` : "Public scouts do not show names.";
}

const SOURCE_KIND: Record<SourceKind, string> = {
  seller_site: "Your website",
  company_site: "The company's website",
  press: "Press",
  job_post: "A job ad",
  directory: "A directory",
  search_hit: "A search result",
  register: "A company register",
  other: "A web page",
  seller_document: "Your document",
  seller_document_transcript: "Your document",
  market_page: "A market page",
  seller_edit: "Your own edit",
  broker: "A people-data provider",
  search: "A search result",
};

function sourceKind(evidence: Evidence): string {
  return Object.hasOwn(SOURCE_KIND, evidence.source_kind) ? SOURCE_KIND[evidence.source_kind] : "A web page";
}

// ── data hygiene ─────────────────────────────────────────────────────────────

/** A string field, trimmed, or "". */
export function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/** The host a visitor would land on, without "www.", or "" for anything that is not http(s). */
export function hostOf(url: string): string {
  const safe = safeHttpUrl(url);
  return safe ? new URL(safe).hostname.replace(/^www\./, "") : "";
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const MONTH = new Intl.DateTimeFormat("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });

/** A retrieval time as a date a person reads ("14 Jun 2026"), or "". */
export function dateOf(iso: string): string {
  const t = typeof iso === "string" ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? "" : DAY.format(t);
}

/** "2026", "2026-08" or "2026-08-02" as it reads, never widened to a day it did not name. */
function partialDate(value: string): string {
  const m = typeof value === "string" ? /^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?/.exec(value.trim()) : null;
  if (!m) return "";
  if (m[3]) return dateOf(`${m[1]}-${m[2]}-${m[3]}T00:00:00Z`);
  if (m[2]) {
    const t = Date.parse(`${m[1]}-${m[2]}-01T00:00:00Z`);
    return Number.isNaN(t) ? m[1] : MONTH.format(t);
  }
  return m[1];
}

// ── the checker's notes ──────────────────────────────────────────────────────

/**
 * Evidence that lets a claim wear the blue pencil: a page the scout opened itself (the quote was
 * found there verbatim), with an address and a retrieval date to put in the margin.
 */
export function checkedSource(evidence: unknown): Evidence | null {
  return items<Evidence>(evidence).find((e) => e.grounded === true && hostOf(e.url) !== "" && dateOf(e.fetched_at) !== "") ?? null;
}

/** Any evidence with an address a visitor can follow. */
export function anySource(evidence: unknown): Evidence | null {
  return items<Evidence>(evidence).find((e) => hostOf(e.url) !== "") ?? null;
}

export type NoteDraft = Omit<ProofNote, "n">;

/** "Checked." with the host and the date, when a page the scout read backs it; else "Inferred.". */
export function evidenceNote(evidence: unknown): NoteDraft {
  const checked = checkedSource(evidence);
  if (checked) return { kind: "check", verdict: "Checked.", src: hostOf(checked.url), when: dateOf(checked.fetched_at) };
  const seen = anySource(evidence);
  if (seen) return { kind: "infer", verdict: "Inferred.", src: `From a search result on ${hostOf(seen.url)}, not a page the scout read.` };
  return { kind: "infer", verdict: "Inferred.", src: "Not stated on a page the scout read." };
}

/**
 * A galley's notes, numbered in reading order. A render builds a fresh one, adds each note where
 * its claim is set, and hands the list to `<Endnotes>`: the margin and the endnotes stay in step.
 */
export function noteBook(): { notes: ProofNote[]; add: (draft: NoteDraft) => ProofNote } {
  const notes: ProofNote[] = [];
  return {
    notes,
    add(draft) {
      const note = { ...draft, n: notes.length + 1 };
      notes.push(note);
      return note;
    },
  };
}

/**
 * How a result's marks arrive (DESIGN.md "The live scout"): while the run is live they draw once,
 * as their proof scrolls into view; a finished or reopened run renders fully drawn and still, so
 * nothing on the results moves once the run is done. For `<Galley {...proofing(still)}>`; a plain
 * container takes `data-proof={proofAttr(still)}`. Its parent renders it inside `<StillProof>`.
 */
export function proofing(still: boolean): { play?: "scroll" } {
  return still ? {} : { play: "scroll" };
}

export function proofAttr(still: boolean): "scroll" | undefined {
  return still ? undefined : "scroll";
}

/**
 * Keeps a proof still once the run ends while it is on screen. RevealController arms a live proof
 * that is below the fold or in a hidden tab as "wait" and keeps watching it; dropping `data-proof`
 * when the run ends does not end that watch, so the proof would still be set to "play" and draw
 * from nothing the first time it came into view, after the run was done. So when `still` turns
 * true, `children` renders once more as live, and before that frame paints a proof still waiting
 * is mounted afresh: a node the controller never saw, with no `data-proof`, its marks simply
 * there. A proof that already drew keeps its node, and any focus inside it, and only loses the
 * attribute. A proof still waiting can hold focus too: the controller plays a proof only once it
 * rises above a line 18% up from the viewport's bottom, so a short table in that band is on
 * screen, focusable and still waiting. So the focused element's place in the box is noted before
 * the remount and the same place is focused after it: the remount renders the same props without
 * `data-proof`, so that place is the same control. The box is `display: contents`, so it lays
 * nothing out. Client-only (state and layout effects): it is rendered under Results and
 * LeadViews, never by a server component.
 */
export function StillProof({ still, children }: { still: boolean; children: (still: boolean) => ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const refocus = useRef<FocusSpot | null>(null);
  const [shown, setShown] = useState({ still, round: 0 });
  useLayoutEffect(() => {
    if (shown.still === still) return;
    const root = box.current;
    const waiting = Boolean(root?.querySelector('[data-proof="wait"]'));
    if (waiting && root) refocus.current = focusSpot(root);
    setShown((prev) => ({ still, round: waiting ? prev.round + 1 : prev.round }));
  }, [still, shown.still]);
  useLayoutEffect(() => {
    const spot = refocus.current;
    refocus.current = null;
    if (spot && box.current) focusAgain(box.current, spot);
  }, [shown.round]);
  return (
    <div ref={box} style={{ display: "contents" }}>
      <Fragment key={shown.round}>{children(shown.still)}</Fragment>
    </div>
  );
}

/** Where the focused element sits under a root: its tag and the element-child indexes that lead to it. */
type FocusSpot = { tag: string; path: number[] };

/** The focused element's place under `root`, or null when focus is not inside it. */
function focusSpot(root: Element): FocusSpot | null {
  const focused = document.activeElement;
  if (!focused || focused === root || !root.contains(focused)) return null;
  const path: number[] = [];
  for (let el = focused; el !== root; ) {
    const parent = el.parentElement;
    if (!parent) return null;
    path.unshift(Array.from(parent.children).indexOf(el));
    el = parent;
  }
  return { tag: focused.tagName, path };
}

/**
 * Focuses the element at `spot` under `root`, only when focus has fallen to the page (it never
 * takes focus from anywhere else) and only when the element there has the same tag.
 */
function focusAgain(root: Element, spot: FocusSpot): void {
  const now = document.activeElement;
  if (now !== null && now !== document.body) return;
  let el: Element | undefined = root;
  for (const i of spot.path) el = el?.children[i];
  if (el?.tagName === spot.tag) (el as HTMLElement).focus({ preventScroll: true });
}

/** When a note's mark draws once its proof plays: in reading order, capped so a long proof still lands quickly. */
export function markDelay(note: ProofNote): number {
  return 120 + Math.min(Number(note.n) - 1, 10) * 140;
}

/** A claim with its mark, reference and margin note, drawn in reading order. */
export function Checked({ note, children }: { note: ProofNote; children: ReactNode }) {
  return (
    <Claim note={note} delay={markDelay(note)}>
      {children}
    </Claim>
  );
}

// ── type roles ───────────────────────────────────────────────────────────────

/** A ruled list: hairlines between items, no boxes (DESIGN.md "no card grids"). */
export const LIST: CSSProperties = { listStyle: "none", margin: 0, padding: 0 };

/** A sub-section's heading: the checker's sans, sentence case, ink. */
export const LABEL: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-ui)",
  fontWeight: 650,
  lineHeight: 1.3,
  color: "var(--color-text)",
  margin: "0 0 var(--space-3)",
};

/** A claim, set in type. */
export const CLAIM_TEXT: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: 16.5,
  lineHeight: 1.5,
  color: "var(--color-text)",
  margin: 0,
  overflowWrap: "anywhere",
};

/** The checker's small voice beneath a claim. */
export const SUPPORT: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  lineHeight: 1.45,
  color: "var(--color-graphite)",
  margin: 0,
  overflowWrap: "anywhere",
};

const SECTION: CSSProperties = { borderTop: "1px solid var(--color-hairline)", padding: "var(--space-4) 0 var(--space-6)" };

const ROW: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "18px minmax(0, 1fr)",
  columnGap: "var(--space-3)",
  alignItems: "start",
  padding: "var(--space-2) 0",
};

/** The mark column beside a claim: its tick sits on the claim's first line. */
const MARK_CELL: CSSProperties = { display: "flex", paddingTop: 4 };

// ── the labelled frame for words that are not Phiuto's ───────────────────────

const FRAME: CSSProperties = {
  margin: "var(--space-2) 0 0",
  padding: "var(--space-1) 0 var(--space-1) var(--space-4)",
  borderLeft: "2px solid var(--color-divider)",
  minWidth: 0,
};

/**
 * Words the engine read or a model wrote, set apart and labelled with where they came from, so a
 * sentence planted on a scouted page never reads as Phiuto speaking (ledger Rulings 34 and 45).
 */
export function QuoteFrame({ label, children, style }: { label: ReactNode; children: ReactNode; style?: CSSProperties | undefined }) {
  return (
    <figure style={{ ...FRAME, ...style }}>
      <figcaption style={{ ...MICRO, margin: "0 0 var(--space-1)", overflowWrap: "anywhere" }}>{label}</figcaption>
      {children}
    </figure>
  );
}

/** The frame for text read from a site: "Read from nordlys.se". */
export function ReadFrom({ host, children, style }: { host: string; children: ReactNode; style?: CSSProperties }) {
  return (
    <QuoteFrame
      style={style}
      label={
        host ? (
          <>
            Read from <span style={{ fontFamily: DATA_FONT, fontWeight: 400 }}>{host}</span>
          </>
        ) : (
          "Read by the scout"
        )
      }
    >
      {children}
    </QuoteFrame>
  );
}

/** Framed text, set as the frame's body. */
export function FramedText({ children }: { children: ReactNode }) {
  return <p style={{ ...CLAIM_TEXT, fontSize: 15.5, color: "var(--color-ink-2)" }}>{children}</p>;
}

/** A source to follow: its host is the link (Addendum 5), and a quiet line says what kind of page it is. */
function SourceLink({ evidence }: { evidence: Evidence }) {
  return (
    <p style={{ ...SUPPORT, marginTop: "var(--space-1)" }}>
      {sourceKind(evidence)}: <ExternalLink href={evidence.url} />
      {dateOf(evidence.fetched_at) && evidence.grounded ? `, read ${dateOf(evidence.fetched_at)}` : null}
    </p>
  );
}

// ── the dossier ──────────────────────────────────────────────────────────────

/** One thing the scout could not verify, in its own words, and the model's reason for it, if any. */
type Unverified = { line: string; reason: string };

/**
 * What the scout could not verify, composed from structured fields in its own words: a must-have
 * it could not test, an undecidable criterion by its text (the model's reason goes in the labelled
 * frame beneath it), a signal whose page could not be read by its type, a headcount the site does
 * not state. The engine's `why_not` sentences are never shown: they carry a model's reason and a
 * page's summary in Phiuto's voice, one of them behind a "WORD — fragment" label (ledger Rulings
 * 34 and 45, F4 review I-1). "No dated signal" is the Timing section's to say.
 */
function unverifiedOf(lead: Lead): Unverified[] {
  const out: Unverified[] = [];
  const seen = new Set<string>();
  const push = (line: string, reason = "") => {
    const key = `${line}\n${reason}`;
    if (seen.has(key)) return;
    seen.add(key);
    out.push({ line, reason });
  };
  const open = undecided(lead);
  // a fitting company with an untested must-have: the engine's "uncertain" fit (qualify.assess)
  if (fits(lead) && open.some((c) => c.kind === "hard")) push("Some must-haves could not be tested from public pages, so the fit is probable, not proven.");
  for (const criterion of open) {
    const name = text(criterion.text).replace(/[\s.!?:;,]+$/, "");
    push(name ? `Could not verify: ${name}.` : "Could not verify one of the criteria.", text(criterion.reason));
  }
  for (const signal of items<Signal>(lead.signals)) if (!signal.verified) push(`${signalLabel(signal)}: its page could not be read.`);
  const employees = lead.company.employees;
  if (typeof employees === "string" && !employees.trim()) push("Headcount is not stated on its site, so company size is unconfirmed.");
  return out;
}

/** The criteria the company was found not to meet: on a lead these are preferences (segment tests aside). */
function unmet(lead: Lead): CriterionResult[] {
  return items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "fail" && !isSegmentTest(c));
}

/** The criteria the scout could not settle either way from public pages (segment tests aside). */
export function undecided(lead: Lead): CriterionResult[] {
  return items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "undecidable" && !isSegmentTest(c));
}

/**
 * The checker's three counts for one company, for the table's evidence column: criteria confirmed on a
 * page the scout opened itself (checked), criteria passed on weaker evidence (inferred), and what it
 * could not verify (cut). The same readings the dossier sets out, counted.
 */
export function evidenceCounts(lead: Lead): { checked: number; inferred: number; cut: number } {
  const passed = items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "pass" && !isSegmentTest(c));
  const checked = passed.filter((c) => checkedSource(c.evidence) !== null).length;
  return { checked, inferred: passed.length - checked, cut: unverifiedOf(lead).length };
}

/**
 * One company as a galley: who it is, the role to reach, why it fits (each criterion marked by how
 * it was checked, its source and date in the margin), what could not be verified (struck in red),
 * the timing signals (the one reason to call highlighted), the competitor view, the drafted approach
 * with no words addressed to anyone, how to reach the company itself, and every source behind it.
 * Below 1024px the margin folds into the endnotes, as the design does.
 */
export function LeadDossier({
  lead,
  goal,
  still,
  headingRef,
  queueProps,
  currentDisposition,
  onDispositionChange,
}: {
  lead: Lead;
  goal: GoalSpec | null;
  /** The run has ended: the marks are simply there, drawn and still (DESIGN.md "The live scout"). */
  still: boolean;
  /** The company's heading takes focus when a row in the table or the board opens this dossier. */
  headingRef?: Ref<HTMLHeadingElement> | undefined;
  queueProps?: { currentIndex: number; totalCount: number; onNavigate: (idx: number) => void } | undefined;
  currentDisposition?: LeadDisposition | undefined;
  onDispositionChange?: ((leadId: string, status: LeadDisposition | null) => void) | undefined;
}) {
  const company = lead.company;
  const book = noteBook();
  const standing = statusOf(lead);
  const call = reasonToCall(lead);
  const passed = items<CriterionResult>(lead.criteria).filter((c) => c.verdict === "pass" && !isSegmentTest(c));
  const unverified = unverifiedOf(lead);
  const failed = unmet(lead);
  const signals = items<Signal>(lead.signals);
  const competitors = items<CompetitorView>(lead.competitor_view);
  const approach = lead.approach;
  const facts = lines(approach?.facts_to_mention);
  const extras = leadExtras(lead);
  const site = hostOf(company.website);
  const route = routeOf(lead);
  const tabBaseId = useId();
  const [activeTab, setActiveTab] = useState<DossierTabId>("action");

  return (
    <article className="sheet op-dossier" style={{ minWidth: 0, padding: "clamp(16px, 3vw, 32px)" }}>
      <DossierHeader
        lead={lead}
        goal={goal}
        standing={standing}
        routeLabel={route ? ROUTE_LABEL[route] : null}
        headingRef={headingRef}
        queueProps={queueProps}
        currentDisposition={currentDisposition}
        onDispositionChange={onDispositionChange}
      />

      <DossierTabs
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        passedCount={passed.length}
        signalsCount={signals.length + competitors.length}
        unverifiedCount={unverified.length + failed.length}
        tabBaseId={tabBaseId}
      />

      {/* Tab Panel 1: Action & Angle (Tier 1 Focus) */}
      <div
        role="tabpanel"
        id={`${tabBaseId}-panel-action`}
        aria-labelledby={`${tabBaseId}-tab-action`}
        hidden={activeTab !== "action"}
      >
        <Galley {...proofing(still)}>
          {call ? (
            <section
              style={{
                ...SECTION,
                background: "var(--color-surface)",
                padding: "var(--space-3) var(--space-4)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--color-hairline)",
              }}
            >
              <span style={{ ...MICRO, color: "var(--color-text)", fontWeight: 700 }}>
                Reason to call now
              </span>
              <p style={{ ...CLAIM_TEXT, marginTop: "var(--space-1)" }}>
                <Mark kind="signal" delay={260}>
                  {signalLabel(call)}
                </Mark>
              </p>
              <p style={{ ...SUPPORT, color: "var(--color-text)", fontWeight: 600 }}>
                The single most urgent reason to get in touch now.
              </p>
              {call.summary ? (
                <FramedText>{text(call.summary)}</FramedText>
              ) : null}
            </section>
          ) : null}

          <section style={SECTION}>
            <h4 style={LABEL}>Who to reach</h4>
            <p style={CLAIM_TEXT}>{roleSentence(goal)}</p>
          </section>

          {approach && (text(approach.channel) || text(approach.angle) || facts.length) ? (
            <section style={SECTION}>
              <h4 style={LABEL}>How to approach it</h4>
              <QuoteFrame label="Drafted by the scout from what it read">
                {text(approach.channel) ? (
                  <p style={{ ...SUPPORT, color: "var(--color-text)" }}>
                    <span style={{ fontWeight: 650 }}>Channel:</span> {text(approach.channel)}
                  </p>
                ) : null}
                {text(approach.angle) ? <FramedText>{text(approach.angle)}</FramedText> : null}
                {facts.length ? (
                  <>
                    <p style={{ ...SUPPORT, color: "var(--color-text)", fontWeight: 650, marginTop: "var(--space-2)" }}>Worth mentioning</p>
                    <ul style={{ margin: "var(--space-1) 0 0", paddingLeft: "1.2em", display: "grid", gap: 4 }}>
                      {facts.map((fact, i) => (
                        <li key={`${i}-${fact}`} style={{ ...CLAIM_TEXT, fontSize: 15.5, color: "var(--color-ink-2)" }}>
                          {fact}
                        </li>
                      ))}
                    </ul>
                  </>
                ) : null}
              </QuoteFrame>
            </section>
          ) : null}

          <section style={SECTION}>
            <h4 style={LABEL}>How to reach the company</h4>
            <CompanyRoute route={lead.company_route} />
          </section>

          <PersonaOpenerSelector lead={lead} goal={goal} />
        </Galley>
      </div>

      {/* Tab Panel 2: Verified Proof (Tier 2 Verification) */}
      <div
        role="tabpanel"
        id={`${tabBaseId}-panel-proof`}
        aria-labelledby={`${tabBaseId}-tab-proof`}
        hidden={activeTab !== "proof"}
      >
        <Galley {...proofing(still)}>
          <section style={SECTION}>
            <h4 style={LABEL}>Why this company fits</h4>
            {passed.length ? (
              <ul style={LIST}>
                {passed.map((criterion, i) => (
                  <WhyLine key={`${criterion.criterion_id}-${i}`} criterion={criterion} note={book.add(evidenceNote(criterion.evidence))} />
                ))}
              </ul>
            ) : (
              <p style={SUPPORT}>No criterion was confirmed on a page the scout read.</p>
            )}
          </section>

          {book.notes.length ? <Endnotes notes={book.notes} label={`The checker's notes on ${company.name}`} /> : null}

          <RegistryDeepLinks lead={lead} />
        </Galley>
      </div>

      {/* Tab Panel 3: Tech & Signals (Tier 3 Context) */}
      <div
        role="tabpanel"
        id={`${tabBaseId}-panel-tech`}
        aria-labelledby={`${tabBaseId}-tab-tech`}
        hidden={activeTab !== "tech"}
      >
        <Galley {...proofing(still)}>
          {text(company.description) ? (
            <section style={SECTION}>
              <h4 style={LABEL}>What it does</h4>
              <ReadFrom host={site}>
                <FramedText>{text(company.description)}</FramedText>
              </ReadFrom>
            </section>
          ) : null}

          <CompanyFacts site={extras.site} />

          <section style={SECTION}>
            <h4 style={LABEL}>Timing signals</h4>
            {signals.length ? (
              <ul style={LIST}>
                {signals.map((signal, i) => (
                  <SignalLine key={`${signal.type}-${i}`} signal={signal} isCall={signal === call} />
                ))}
              </ul>
            ) : (
              <p style={SUPPORT}>No timing signal was found, so there is no sign yet that now is the moment.</p>
            )}
          </section>

          <HiringByTeam hiring={extras.hiring} />
          <CompanyTimeline events={extras.timeline} newsroom={extras.newsroom} signals={signals} />

          {competitors.length ? (
            <section style={SECTION}>
              <h4 style={LABEL}>Competitors</h4>
              <ul style={LIST}>
                {competitors.map((view, i) => (
                  <CompetitorLine key={`${view.competitor}-${i}`} view={view} />
                ))}
              </ul>
            </section>
          ) : null}

          {/* one highlighter a company: a competitor in their DNS takes it only when no signal has */}
          <StackFacts dns={extras.dns} siteVendors={extras.pageVendors} competitors={competitors} highlightCompetitor={!call} />
        </Galley>

        <WhereFrom lead={lead} />
      </div>

      {/* Tab Panel 4: Caveats & Cuts (Tier 3 Quality Control) */}
      <div
        role="tabpanel"
        id={`${tabBaseId}-panel-caveats`}
        aria-labelledby={`${tabBaseId}-tab-caveats`}
        hidden={activeTab !== "caveats"}
      >
        <Galley {...proofing(still)}>
          {failed.length ? (
            <section style={SECTION}>
              <h4 style={LABEL}>What it does not meet</h4>
              <ul style={LIST}>
                {failed.map((criterion, i) => (
                  <UnmetLine key={`${i}-${criterion.criterion_id}`} criterion={criterion} />
                ))}
              </ul>
            </section>
          ) : null}
          <section style={SECTION}>
            <h4 style={LABEL}>What we could not verify</h4>
            {unverified.length ? (
              <ul style={LIST}>
                {unverified.map((item, i) => (
                  <li key={`${i}-${item.line}`} style={ROW}>
                    <span style={MARK_CELL}>
                      <Tick size={16} kind="cut" label="Could not verify" delay={200 + Math.min(i, 8) * 140} />
                    </span>
                    <div style={{ minWidth: 0 }}>
                      <p style={CLAIM_TEXT}>
                        <Mark kind="cut" delay={240 + Math.min(i, 8) * 140}>
                          {item.line}
                        </Mark>
                      </p>
                      {item.reason ? (
                        <QuoteFrame label="The scout's reading">
                          <FramedText>{item.reason}</FramedText>
                        </QuoteFrame>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p style={SUPPORT}>Nothing is flagged as unverified for this company.</p>
            )}
          </section>
        </Galley>
      </div>
    </article>
  );
}


function WhyLine({ criterion, note }: { criterion: CriterionResult; note: ProofNote }) {
  const source = checkedSource(criterion.evidence) ?? anySource(criterion.evidence);
  const quote = text(source?.quote);
  const reason = text(criterion.reason);
  return (
    <li style={{ padding: "var(--space-2) 0" }}>
      <p style={CLAIM_TEXT}>
        <Checked note={note}>{text(criterion.text) || "A criterion"}</Checked>
        {criterion.kind === "soft" ? <span style={{ ...SUPPORT, display: "inline" }}> (a preference)</span> : null}
      </p>
      {source ? (
        <>
          {quote || reason ? (
            <ReadFrom host={hostOf(source.url)}>
              <FramedText>{quote ? `“${quote}”` : reason}</FramedText>
            </ReadFrom>
          ) : (
            <p style={{ ...SUPPORT, marginTop: "var(--space-1)" }}>
              {source.grounded ? "Supported by a page this scout read." : "Supported by a search result the scout did not open."}
            </p>
          )}
          <SourceLink evidence={source} />
        </>
      ) : reason ? (
        <QuoteFrame label="The scout's reading">
          <FramedText>{reason}</FramedText>
        </QuoteFrame>
      ) : null}
    </li>
  );
}

function UnmetLine({ criterion }: { criterion: CriterionResult }) {
  const source = checkedSource(criterion.evidence) ?? anySource(criterion.evidence);
  const reason = text(criterion.reason);
  return (
    <li style={ROW}>
      <span style={MARK_CELL}>
        <Tick size={16} kind="cut" label="Does not meet" delay={160} />
      </span>
      <div style={{ minWidth: 0 }}>
        <p style={CLAIM_TEXT}>{text(criterion.text) || "A criterion"}</p>
        {reason ? (
          <QuoteFrame label="The scout's reading">
            <FramedText>{reason}</FramedText>
          </QuoteFrame>
        ) : null}
        {source ? <SourceLink evidence={source} /> : null}
      </div>
    </li>
  );
}

function SignalLine({ signal, isCall }: { signal: Signal; isCall: boolean }) {
  const checked = signal.verified ? checkedSource(signal.evidence) : null;
  const source = checked ?? anySource(signal.evidence);
  const summary = text(signal.summary);
  const strength = ["strong", "moderate", "weak"].includes(signal.strength_label) ? signal.strength_label : "";
  return (
    <li style={ROW}>
      <span style={MARK_CELL}>
        {checked ? (
          <Tick size={16} kind="check" label="Checked" delay={160} />
        ) : !signal.verified ? (
          <Tick size={16} kind="cut" label="Not confirmed" delay={160} />
        ) : null}
      </span>
      <div style={{ minWidth: 0 }}>
        <span style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "2px var(--space-4)" }}>
          <span style={CLAIM_TEXT}>
            {isCall ? (
              <Mark kind="signal" delay={260}>
                {signalLabel(signal)}
              </Mark>
            ) : (
              signalLabel(signal)
            )}
            {strength ? <span style={{ ...SUPPORT, display: "inline" }}>, {strength}</span> : null}
          </span>
          <span style={{ ...SUPPORT, color: "var(--color-ink-2)" }}>{signalWhen(signal)}</span>
        </span>
        {isCall ? <span style={{ ...SUPPORT, display: "block", fontWeight: 650, color: "var(--color-text)" }}>The reason to get in touch now.</span> : null}
        {!signal.verified ? <span style={{ ...SUPPORT, display: "block" }}>Not confirmed: the page it came from could not be read.</span> : null}
        {summary ? (
          <ReadFrom host={source ? hostOf(source.url) : ""}>
            <FramedText>{summary}</FramedText>
          </ReadFrom>
        ) : null}
        {source ? <SourceLink evidence={source} /> : null}
      </div>
    </li>
  );
}

const CONFIDENCE_WORDS: Record<CompetitorView["confidence"], string> = { high: "high confidence", moderate: "moderate confidence", low: "low confidence" };

function CompetitorLine({ view }: { view: CompetitorView }) {
  const checked = view.present ? checkedSource(view.evidence) : null;
  const source = checked ?? anySource(view.evidence);
  const reading = [text(view.basis), text(view.angle)].filter(Boolean);
  const confidence = Object.hasOwn(CONFIDENCE_WORDS, view.confidence) ? CONFIDENCE_WORDS[view.confidence] : "";
  return (
    <li style={{ ...ROW, borderBottom: "1px solid var(--color-hairline)" }}>
      <span style={MARK_CELL}>{checked ? <Tick size={16} kind="check" label="Checked" delay={160} /> : null}</span>
      <div style={{ minWidth: 0 }}>
        <span style={CLAIM_TEXT}>
          <span style={{ fontWeight: 600 }}>{text(view.competitor) || "A competitor"}</span>
          {view.present ? ": in use here" : ": no sign of it"}
        </span>
        {confidence ? <span style={{ ...SUPPORT, display: "inline" }}>, {confidence}</span> : null}
        {reading.length ? (
          <ReadFrom host={source ? hostOf(source.url) : ""}>
            {reading.map((line, i) => (
              <FramedText key={`${i}-${line}`}>{line}</FramedText>
            ))}
          </ReadFrom>
        ) : null}
        {source ? <SourceLink evidence={source} /> : null}
      </div>
    </li>
  );
}

/** The company's own published route, never a person's: an address or number as data, a page as a link. */
function CompanyRoute({ route }: { route: ContactRoute | null }) {
  const value = text(route?.value);
  // a contact page is shown only as the host it links to: a bare path would print as text (Addendum 5)
  if (!route || !value || route.scope === "personal_work" || (route.kind === "contact_page" && !hostOf(value))) {
    return <p style={SUPPORT}>The company publishes no general contact route on the pages the scout read.</p>;
  }
  const source = route.evidence && hostOf(route.evidence.url) ? route.evidence : null;
  return (
    <>
      <p style={{ ...CLAIM_TEXT, fontSize: "var(--text-ui)", fontFamily: "var(--font-sans)" }}>
        {route.kind === "contact_page" ? (
          <>
            Contact page: <ExternalLink href={value} />
          </>
        ) : (
          <>
            {route.kind === "phone" ? "Switchboard" : "General address"}:{" "}
            <span style={{ fontFamily: DATA_FONT, overflowWrap: "anywhere" }}>{value}</span>
          </>
        )}
      </p>
      {source ? <SourceLink evidence={source} /> : null}
    </>
  );
}

type Site = { host: string; kinds: string[]; read: Evidence[]; seen: Evidence[] };

/** Every evidence behind a company, once per address; a page the scout read outranks the same address seen in search. */
function evidenceByUrl(lead: Lead): Map<string, Evidence> {
  const all = [
    ...items<Evidence>(lead.company.evidence),
    ...items<CriterionResult>(lead.criteria).flatMap((c) => items<Evidence>(c.evidence)),
    ...items<Signal>(lead.signals).flatMap((s) => items<Evidence>(s.evidence)),
    ...items<CompetitorView>(lead.competitor_view).flatMap((v) => items<Evidence>(v.evidence)),
    ...(lead.company_route?.evidence ? [lead.company_route.evidence] : []),
  ];
  const byUrl = new Map<string, Evidence>();
  for (const e of all) {
    const url = safeHttpUrl(e.url);
    if (!url) continue;
    const had = byUrl.get(url);
    if (!had || (!had.grounded && e.grounded)) byUrl.set(url, e);
  }
  return byUrl;
}

/** How many distinct addresses stand behind a company: one page cited three times is one source. */
export function sourceCount(lead: Lead): number {
  return evidenceByUrl(lead).size;
}

/**
 * Every evidence behind the company, by site: addresses are shown as their host only (Addendum 5),
 * so one line per site says how many of its pages the scout read, and when last, and how many it
 * only saw in search results. Each claim above links its own page.
 */
function sitesOf(lead: Lead): Site[] {
  const sites = new Map<string, Site>();
  for (const e of evidenceByUrl(lead).values()) {
    const host = hostOf(e.url);
    const site = sites.get(host) ?? { host, kinds: [], read: [], seen: [] };
    if (!site.kinds.includes(sourceKind(e))) site.kinds.push(sourceKind(e));
    (e.grounded ? site.read : site.seen).push(e);
    sites.set(host, site);
  }
  return [...sites.values()];
}

/** "The company's website and a job ad". */
function kindsLine(kinds: string[]): string {
  return kinds.map((k, i) => (i ? k.charAt(0).toLowerCase() + k.slice(1) : k)).join(" and ");
}

function siteLine(site: Site): string {
  const latest = site.read.map((e) => e.fetched_at).filter((t) => dateOf(t)).sort().at(-1);
  const when = latest ? dateOf(latest) : "";
  const read =
    site.read.length === 1
      ? `Read by the scout${when ? ` on ${when}` : ""}.`
      : site.read.length
        ? `${site.read.length} pages read by the scout${when ? `, the latest on ${when}` : ""}.`
        : "";
  if (!site.seen.length) return read;
  if (!read) return site.seen.length === 1 ? "Seen in search results; the scout did not open the page." : `Seen in ${site.seen.length} search results; the scout did not open the pages.`;
  return `${read} ${plural(site.seen.length, "more page")} seen only in search results.`;
}

/** Every source behind the company, once each: read by the scout, or seen only as a search result. */
function WhereFrom({ lead }: { lead: Lead }) {
  const sites = sitesOf(lead);
  if (!sites.length) return null;
  return (
    <section style={{ ...SECTION, marginTop: "var(--space-4)" }}>
      <h4 style={LABEL}>Where this came from</h4>
      <ol style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
        {sites.map((site) => (
          <li key={site.host} style={{ ...SUPPORT, padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-hairline)" }}>
            <span style={{ color: "var(--color-text)" }}>{kindsLine(site.kinds)}: </span>
            <ExternalLink href={(site.read[0] ?? site.seen[0]).url} />
            <span style={{ display: "block" }}>{siteLine(site)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
