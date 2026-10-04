"use client";

import { useEffect, useId, useMemo, useState, type CSSProperties, type ReactNode } from "react";

import { Mark, Ref, Stamp, Tick, type MarkKind } from "@/components/Proof";

import { buildDisqualificationRecords, calculateTerritoryWhitespace, type Lead, type LeadSignal } from "./data";
import { BuyingCommitteeView } from "./components/BuyingCommitteeView";
import { CompositeIntentBadge } from "./components/CompositeIntentBadge";
import { CorporateHierarchyView } from "./components/CorporateHierarchyView";
import { DeliverabilityBadge } from "./components/DeliverabilityBadge";
import { DisplacementPlaybookView } from "./components/DisplacementPlaybookView";
import { DisqualificationDrawer } from "./components/DisqualificationDrawer";
import { EconomicImpactCard } from "./components/EconomicImpactCard";
import { LeadExportModal } from "./components/LeadExportModal";
import { SwarmCadenceModal } from "./components/SwarmCadenceModal";
import { TerritoryWhitespaceDrawer } from "./components/TerritoryWhitespaceDrawer";
import { TimingWindowBadge } from "./components/TimingWindowBadge";
import { WarmPathModal } from "./components/WarmPathModal";
import { WebhookSettingsModal } from "./components/WebhookSettingsModal";


import { watchKey, watchlistStore } from "./watchlistStore";
import { rememberedWebhookConfig, webhookDispatcher } from "./webhookDispatcher";
import { StatTile } from "./ui";

/**
 * The leads, as the checker hands them over: an index of the run on the left,
 * and the selected lead on the right set as a checked proof. Every claim in
 * the proof carries its mark and a numbered note: blue pencil where a source
 * confirms it, dotted graphite where it is inferred, a red strike where it
 * could not be verified, and the highlighter on the one reason to call.
 *
 * Same two-column shape as `components/LeadInspector.tsx` on the product page.
 */

/** The demo's fixed "today" (data.ts anchors every signal date to it). */
const CHECKED_ON = "9 Sep 2026";

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

const H4: CSSProperties = {
  fontFamily: SANS,
  fontSize: 13.5,
  fontWeight: 650,
  letterSpacing: 0,
  lineHeight: 1.3,
  color: "var(--color-ink-2)",
  margin: 0,
};

const VERDICT: Record<MarkKind, string> = {
  signal: "Reason to call.",
  check: "Checked.",
  infer: "Inferred.",
  cut: "Can't verify.",
};

type Evidence = {
  key: string;
  kind: MarkKind;
  claim: string;
  src?: string | undefined;
  when?: string | undefined;
  url?: string | undefined;
};

/** The first, freshest signal is the reason to call. An absence ("no vendor
 * detectable", "likely rolling their own") is read, not seen: inferred. */
function signalKind(s: LeadSignal, i: number): MarkKind {
  if (i === 0) return "signal";
  return s.type === "Tech stack" ? "infer" : "check";
}

function signalEvidence(lead: Lead): Evidence[] {
  return lead.signals.map((s, i) => ({
    key: `${s.type}-${s.days}`,
    kind: signalKind(s, i),
    claim: s.text,
    src: s.source,
    when: `${s.type} signal, ${s.ago}, ${s.date}`,
    url: s.url,
  }));
}

function contactEvidence(lead: Lead): Evidence {
  if (!lead.namedContact) {
    return {
      key: "contact",
      kind: "cut",
      claim: "A named decision maker",
      src: "No contact above your confidence floor. Company only, not a guess.",
    };
  }
  return {
    key: "contact",
    kind: lead.contactConf === "High" ? "check" : "infer",
    claim: `${lead.contactName}, ${lead.contactRole}`,
    src: lead.contactSource.replace(/ \+ /g, " and "),
    when: `${lead.contactConf} confidence`,
    url: lead.contactResources?.linkedinUrl,
  };
}

export function LeadsPanel({
  leads,
  onDraft,
  initialSelectedId,
}: {
  leads: Lead[];
  onDraft: (leadId: string) => void;
  initialSelectedId?: string;
}) {
  const [sort, setSort] = useState<"score" | "urgency">("score");
  const [query, setQuery] = useState("");
  const [contactFilter, setContactFilter] = useState<"all" | "named">("all");
  const [urgencyFilter, setUrgencyFilter] = useState<"all" | "high">("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [watchlistFilterOnly, setWatchlistFilterOnly] = useState(false);
  const [watchlistCount, setWatchlistCount] = useState(0);
  const [selectedId, setSelectedId] = useState<string>(initialSelectedId ?? leads[0]?.id ?? "");
  const [isExportOpen, setIsExportOpen] = useState(false);
  const [isWebhookModalOpen, setIsWebhookModalOpen] = useState(false);
  const [isDisqualificationOpen, setIsDisqualificationOpen] = useState(false);
  const [isWarmPathOpen, setIsWarmPathOpen] = useState(false);
  const [isSwarmCadenceOpen, setIsSwarmCadenceOpen] = useState(false);
  const [isWhitespaceOpen, setIsWhitespaceOpen] = useState(false);
  const [syncStatus, setSyncStatus] = useState<string | null>(null);
  const [isWatchingSelected, setIsWatchingSelected] = useState(false);
  const disqualificationRecords = useMemo(() => buildDisqualificationRecords(), []);
  const territoryWhitespace = useMemo(() => calculateTerritoryWhitespace(1420, leads), [leads]);
  const detailId = useId();

  useEffect(() => {
    const unsub = watchlistStore.subscribe((accs) => {
      setWatchlistCount(accs.length);
    });
    return unsub;
  }, []);

  const filtered = useMemo(() => {
    return leads.filter((l) => {
      if (contactFilter === "named" && !l.namedContact) return false;
      if (urgencyFilter === "high" && l.urgency !== "High") return false;
      if (categoryFilter !== "all" && l.signalCategory !== categoryFilter) return false;
      if (watchlistFilterOnly) {
        const orgNr = watchKey(l);
        if (!watchlistStore.isWatched(orgNr)) return false;
      }
      if (query.trim()) {
        const q = query.toLowerCase();
        const matchCompany = l.company.toLowerCase().includes(q);
        const matchCity = l.city.toLowerCase().includes(q);
        const matchStage = l.stage.toLowerCase().includes(q);
        const matchContact = l.contactName.toLowerCase().includes(q) || l.contactRole.toLowerCase().includes(q);
        const matchTech = l.techStack.some((t) => t.name.toLowerCase().includes(q) || t.category.toLowerCase().includes(q));
        const matchSignal = l.signals.some((s) => s.text.toLowerCase().includes(q));
        if (!matchCompany && !matchCity && !matchStage && !matchContact && !matchTech && !matchSignal) {
          return false;
        }
      }
      return true;
    });
  }, [leads, contactFilter, urgencyFilter, categoryFilter, watchlistFilterOnly, query]);

  const sorted = useMemo(
    () => [...filtered].sort((a, b) => (sort === "urgency" ? b.urgScore - a.urgScore : b.score - a.score)),
    [filtered, sort],
  );

  const selected = sorted.find((l) => l.id === selectedId) ?? sorted[0] ?? leads.find((l) => l.id === selectedId) ?? leads[0];
  const companyOnlyCount = leads.filter((l) => !l.namedContact).length;
  const highUrgencyCount = leads.filter((l) => l.urgency === "High").length;
  const hasActiveFilters = query.trim() !== "" || contactFilter !== "all" || urgencyFilter !== "all" || categoryFilter !== "all" || watchlistFilterOnly;

  useEffect(() => {
    if (selected) {
      const orgNr = watchKey(selected);
      setIsWatchingSelected(watchlistStore.isWatched(orgNr));
    }
  }, [selected, watchlistCount]);

  const resetFilters = () => {
    setQuery("");
    setContactFilter("all");
    setUrgencyFilter("all");
    setCategoryFilter("all");
    setWatchlistFilterOnly(false);
  };

  return (
    <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)" }}>
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 5fr) minmax(0, 7fr)",
          gap: "clamp(12px, 1.8vw, 24px)",
          alignItems: "start",
        }}
      >
        {/* The index. */}
        <div className="sheet" style={{ minWidth: 0 }}>
          {/* Header & Sort */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "10px 16px",
              padding: "16px clamp(14px, 1.8vw, 20px)",
              borderBottom: RULE,
            }}
          >
            <span style={{ minWidth: 0 }}>
              <span style={{ display: "block", fontSize: 15, fontWeight: 650, fontVariantNumeric: "tabular-nums" }}>
                {leads.length} leads
              </span>
              {companyOnlyCount > 0 && (
                <span style={{ display: "block", fontSize: 13, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>
                  {companyOnlyCount} company only
                </span>
              )}
            </span>
            <div style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="chip"
                onClick={() => setIsDisqualificationOpen(true)}
                title="View rejected accounts filtered out before enrichment"
                style={{ fontSize: 11.5 }}
              >
                Filtered ({disqualificationRecords.length})
              </button>
              <button
                type="button"
                className="chip"
                onClick={() => setIsExportOpen(true)}
                title="Export qualified pipeline as CSV, Markdown or JSON"
                style={{ fontSize: 11.5 }}
              >
                Export ↓
              </button>
              <button
                type="button"
                className="chip"
                onClick={() => setIsWebhookModalOpen(true)}
                title="Configure real-time webhooks and bi-directional CRM writeback"
                style={{ fontSize: 11.5 }}
              >
                CRM Webhook ⚡
              </button>
              <button
                type="button"
                className="chip"
                onClick={() => setIsWhitespaceOpen(true)}
                title="Explore Nordic addressable territory TAM/SAM/SOM whitespace"
                style={{ fontSize: 11.5 }}
              >
                Territory Whitespace 🌐
              </button>
              <span role="group" aria-label="Sort leads" style={{ display: "inline-flex", gap: 6 }}>
                {(["score", "urgency"] as const).map((s) => (
                  <button key={s} type="button" className="chip" aria-pressed={sort === s} onClick={() => setSort(s)}>
                    {s === "score" ? "Best fit" : "Most urgent"}
                  </button>
                ))}
              </span>
            </div>
          </div>

          {/* Search & Noise Reduction Toolbar */}
          <div style={{ padding: "12px clamp(14px, 1.8vw, 20px) 10px", borderBottom: HAIR }}>
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              <span aria-hidden="true" style={{ position: "absolute", left: 10, fontSize: 13, color: "var(--color-graphite)", pointerEvents: "none" }}>
                🔍
              </span>
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter company, role, tech stack..."
                aria-label="Filter leads"
                style={{
                  width: "100%",
                  padding: "7px 10px 7px 30px",
                  fontFamily: SANS,
                  fontSize: 13,
                  color: "var(--color-text)",
                  background: "var(--color-surface-soft)",
                  border: HAIR,
                  borderRadius: 2,
                  outline: "none",
                }}
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear search"
                  style={{
                    position: "absolute",
                    right: 8,
                    background: "none",
                    border: 0,
                    cursor: "pointer",
                    fontSize: 13,
                    color: "var(--color-graphite)",
                    padding: 2,
                  }}
                >
                  ✕
                </button>
              )}
            </div>

            {/* Quick Filter Chips */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 8 }}>
              <button
                type="button"
                className="chip"
                aria-pressed={contactFilter === "named"}
                onClick={() => setContactFilter(contactFilter === "named" ? "all" : "named")}
                style={{ fontSize: 11.5, padding: "2px 8px" }}
              >
                Named contact ({leads.length - companyOnlyCount})
              </button>
              <button
                type="button"
                className="chip"
                aria-pressed={urgencyFilter === "high"}
                onClick={() => setUrgencyFilter(urgencyFilter === "high" ? "all" : "high")}
                style={{ fontSize: 11.5, padding: "2px 8px" }}
              >
                High urgency ({highUrgencyCount})
              </button>
              <button
                type="button"
                className="chip"
                aria-pressed={watchlistFilterOnly}
                onClick={() => setWatchlistFilterOnly(!watchlistFilterOnly)}
                style={{
                  fontSize: 11.5,
                  padding: "2px 8px",
                  color: watchlistFilterOnly ? "var(--color-ink)" : undefined,
                  fontWeight: watchlistFilterOnly ? 650 : 400,
                }}
              >
                Watchlist ({watchlistCount})
              </button>
              {(["Hiring", "Incidents", "Funding", "Tech stack"] as const).map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className="chip"
                  aria-pressed={categoryFilter === cat}
                  onClick={() => setCategoryFilter(categoryFilter === cat ? "all" : cat)}
                  style={{ fontSize: 11.5, padding: "2px 8px" }}
                >
                  {cat}
                </button>
              ))}
            </div>

            {/* Triage feedback bar */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 8, fontSize: 12, color: "var(--color-graphite)" }}>
              <span>
                Showing {sorted.length} of {leads.length} leads
              </span>
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={resetFilters}
                  style={{
                    background: "none",
                    border: 0,
                    cursor: "pointer",
                    color: "var(--color-pencil-deep)",
                    textDecoration: "underline",
                    fontSize: 12,
                    padding: 0,
                  }}
                >
                  Reset filters
                </button>
              )}
            </div>
          </div>

          <div
            aria-hidden="true"
            style={{
              display: "flex",
              justifyContent: "space-between",
              padding: "10px clamp(14px, 1.8vw, 20px) 8px",
              fontSize: 12.5,
              fontWeight: 650,
              color: "var(--color-graphite)",
              borderBottom: HAIR,
            }}
          >
            <span>Company &amp; Signal</span>
            <span>Fit</span>
          </div>

          {sorted.length === 0 ? (
            <div style={{ padding: "32px 20px", textAlign: "center" }}>
              <p style={{ margin: "0 0 10px", fontSize: 14, color: "var(--color-graphite)" }}>
                No leads matched your filters.
              </p>
              <button type="button" className="chip" onClick={resetFilters}>
                Reset all filters
              </button>
            </div>
          ) : (
            <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {sorted.map((l) => {
                const on = l.id === selected?.id;
                return (
                  <li
                    key={l.id}
                    className="row-hover"
                    style={{
                      borderBottom: HAIR,
                      ...(on ? { background: "var(--color-surface)", boxShadow: "inset 3px 0 0 var(--color-text)" } : null),
                    }}
                  >
                    <button
                      type="button"
                      aria-pressed={on}
                      aria-controls={detailId}
                      onClick={() => setSelectedId(l.id)}
                      style={{
                        width: "100%",
                        textAlign: "left",
                        cursor: "pointer",
                        border: 0,
                        background: "transparent",
                        color: "var(--color-text)",
                        fontFamily: SANS,
                        padding: "11px clamp(14px, 1.8vw, 20px)",
                        display: "grid",
                        gridTemplateColumns: "minmax(0, 1fr) auto",
                        alignItems: "baseline",
                        gap: "2px 14px",
                      }}
                    >
                      <span style={{ minWidth: 0, fontSize: 14.5, fontWeight: on ? 650 : 550, lineHeight: 1.3, display: "flex", alignItems: "center", gap: 6 }}>
                        {l.company}
                        <span
                          style={{
                            fontSize: 11,
                            fontWeight: 600,
                            padding: "1px 6px",
                            borderRadius: 2,
                            background: "var(--color-surface)",
                            color: "var(--color-ink-2)",
                            border: HAIR,
                          }}
                        >
                          {l.signalCategory}
                        </span>
                      </span>
                      <span
                        style={{
                          fontFamily: SERIF,
                          fontSize: 18,
                          fontWeight: on ? 560 : 460,
                          lineHeight: 1,
                          fontVariantNumeric: "tabular-nums lining-nums",
                        }}
                      >
                        {l.score}
                      </span>
                      <span
                        style={{
                          minWidth: 0,
                          display: "flex",
                          flexWrap: "wrap",
                          alignItems: "center",
                          gap: "2px 10px",
                          fontSize: 12.5,
                          color: "var(--color-graphite)",
                        }}
                      >
                        <span>{l.city}</span>
                        <span>{l.stage}</span>
                        {l.namedContact ? (
                          <span style={{ color: "var(--color-ink-2)" }}>{l.contactName.split(" ")[0]} ({l.contactRole.split(",")[0]})</span>
                        ) : (
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 3, color: "var(--color-cut)" }}>
                            <Tick kind="cut" size={10} />
                            Company only
                          </span>
                        )}
                      </span>
                      <span
                        style={{
                          fontSize: 12,
                          textAlign: "right",
                          whiteSpace: "nowrap",
                          display: "flex",
                          flexDirection: "column",
                          alignItems: "flex-end",
                          gap: 4,
                        }}
                      >
                        <span
                          style={{
                            fontWeight: l.urgency === "High" ? 650 : 400,
                            color: l.urgency === "High" ? "var(--color-text)" : l.urgency === "Medium" ? "var(--color-ink-2)" : "var(--color-graphite)",
                          }}
                        >
                          {l.urgency} urgency
                        </span>
                        <TimingWindowBadge timing={l.timingWindow} compact />
                        {l.compositeIntent && <CompositeIntentBadge intent={l.compositeIntent} compact />}
                        {l.deliverability && <DeliverabilityBadge deliverability={l.deliverability} compact />}
                      </span>

                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* The proof. Keyed by lead, so a new selection is checked afresh. */}
        {selected ? (
          <LeadProof
            key={selected.id}
            id={detailId}
            lead={selected}
            onDraft={onDraft}
            isWatching={isWatchingSelected}
            onToggleWatch={() => {
              const orgNr = watchKey(selected);
              if (watchlistStore.isWatched(orgNr)) {
                watchlistStore.removeAccount(orgNr);
                setIsWatchingSelected(false);
              } else {
                watchlistStore.addLead(selected, "daily");
                setIsWatchingSelected(true);
              }
            }}
            onOpenWarmPath={() => setIsWarmPathOpen(true)}
            onOpenSwarmCadence={() => setIsSwarmCadenceOpen(true)}
            syncStatus={syncStatus}
            onSyncCrm={async () => {
              const config = rememberedWebhookConfig();
              if (!config?.url.trim() || !config.secretKey.trim()) {
                setSyncStatus("Set a webhook endpoint first");
                setTimeout(() => setSyncStatus(null), 3500);
                return;
              }
              setSyncStatus("Syncing...");
              try {
                const attempt = await webhookDispatcher.dispatchLead(selected, config);
                setSyncStatus(attempt.success ? "Sent to webhook" : "Not sent");
                setTimeout(() => setSyncStatus(null), 3500);
              } catch {
                setSyncStatus("Sync failed");
                setTimeout(() => setSyncStatus(null), 3000);
              }
            }}
          />
        ) : (
          <p className="hint" style={{ margin: 0 }}>
            No leads in this run.
          </p>
        )}
      </div>
      {isExportOpen && (
        <LeadExportModal leads={sorted} selectedLead={selected} onClose={() => setIsExportOpen(false)} />
      )}
      {isDisqualificationOpen && (
        <DisqualificationDrawer records={disqualificationRecords} onClose={() => setIsDisqualificationOpen(false)} />
      )}
      {isWebhookModalOpen && (
        <WebhookSettingsModal
          sampleLead={selected}
          isOpen={isWebhookModalOpen}
          onClose={() => setIsWebhookModalOpen(false)}
        />
      )}
      {isWarmPathOpen && selected && selected.warmPath && (
        <WarmPathModal
          company={selected.company}
          domain={selected.domain}
          connections={selected.warmPath}
          isOpen={isWarmPathOpen}
          onClose={() => setIsWarmPathOpen(false)}
        />
      )}
      {isSwarmCadenceOpen && selected && selected.swarmCadence && (
        <SwarmCadenceModal
          swarm={selected.swarmCadence}
          isOpen={isSwarmCadenceOpen}
          onClose={() => setIsSwarmCadenceOpen(false)}
        />
      )}
      {isWhitespaceOpen && (
        <TerritoryWhitespaceDrawer
          whitespace={territoryWhitespace}
          isOpen={isWhitespaceOpen}
          onClose={() => setIsWhitespaceOpen(false)}
        />
      )}
    </div>
  );
}

function LeadProof({
  id,
  lead,
  onDraft,
  isWatching,
  onToggleWatch,
  onOpenWarmPath,
  onOpenSwarmCadence,
  syncStatus,
  onSyncCrm,
}: {
  id: string;
  lead: Lead;
  onDraft: (leadId: string) => void;
  isWatching: boolean;
  onToggleWatch: () => void;
  onOpenWarmPath: () => void;
  onOpenSwarmCadence: () => void;
  syncStatus: string | null;
  onSyncCrm: () => void;
}) {
  const signals = signalEvidence(lead);
  const contact = contactEvidence(lead);
  const deal: Evidence = { key: "deal", kind: "infer", claim: lead.deal, src: lead.dealBasis };
  // Numbered in reading order: signals, then the contact, then the deal band.
  const n = (e: Evidence) => [...signals, contact, deal].indexOf(e) + 1;
  const pad = "clamp(18px, 2.4vw, 28px)";

  return (
    <article id={id} aria-label={lead.company} className="sheet" data-proof="scroll" style={{ minWidth: 0 }}>
      {/* Head: the company, what it is, how well it fits. */}
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "flex-start",
          justifyContent: "space-between",
          gap: "16px 24px",
          padding: `${pad} ${pad} 20px`,
          borderBottom: RULE,
        }}
      >
        <div style={{ minWidth: 0, flex: "1 1 240px" }}>
          <h3 style={{ fontSize: "var(--text-h3)", fontWeight: 540, lineHeight: 1.12, margin: "0 0 8px" }}>
            <a
              href={lead.resources.websiteUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "inherit", textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 6 }}
            >
              {lead.company}
              <span aria-hidden="true" style={{ fontSize: "0.65em", opacity: 0.6 }}>
                ↗
              </span>
            </a>
          </h3>
          <p
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: "4px 14px",
              margin: 0,
              fontSize: 13.5,
              color: "var(--color-ink-2)",
            }}
          >
            <a
              href={lead.resources.websiteUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--color-graphite)", textDecoration: "underline", textUnderlineOffset: 3 }}
            >
              {lead.domain}
            </a>
            <span>{lead.city}</span>
            <span>{lead.employees} people</span>
            <span>{lead.stage}</span>
            <a
              href={lead.resources.registryUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                color: "var(--color-graphite)",
                textDecoration: "underline",
                textUnderlineOffset: 3,
                display: "inline-flex",
                alignItems: "center",
                gap: 3,
              }}
            >
              {lead.resources.registryName} ({lead.resources.registryOrgNr}) ↗
            </a>
          </p>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "14px 22px", minWidth: 0 }}>
          {lead.namedContact ? (
            <Stamp date={CHECKED_ON} rotate={-5} delay={1150}>
              Checked
            </Stamp>
          ) : (
            <Stamp kind="cut" rotate={-4} delay={1150}>
              Company only
            </Stamp>
          )}
          <div style={{ textAlign: "right" }}>
            <StatTile label="Fit score" value={String(lead.score)} />
            <div style={{ fontSize: 12.5, color: "var(--color-graphite)", marginTop: 2 }}>{lead.urgency} urgency</div>
          </div>
        </div>
        <div style={{ width: "100%", marginTop: 14, display: "flex", flexDirection: "column", gap: 10 }}>
          <TimingWindowBadge timing={lead.timingWindow} />
          {lead.compositeIntent && (
            <CompositeIntentBadge intent={lead.compositeIntent} />
          )}
          {lead.deliverability && (
            <DeliverabilityBadge deliverability={lead.deliverability} />
          )}
        </div>

        <div style={{ width: "100%", marginTop: 12, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="chip"
              onClick={onToggleWatch}
              style={{
                fontSize: 12,
                fontWeight: 650,
                background: isWatching ? "var(--color-pencil-wash)" : "transparent",
                color: isWatching ? "var(--color-ink)" : "var(--color-graphite)",
                border: "1px solid var(--color-divider)",
                padding: "4px 10px",
              }}
            >
              {isWatching ? "✓ Watching (Continuous Daily)" : "+ Add to Continuous Watchlist"}
            </button>
            <button
              type="button"
              className="chip"
              onClick={onOpenWarmPath}
              style={{
                fontSize: 12,
                border: "1px solid var(--color-divider)",
                padding: "4px 10px",
              }}
              title="Traverse 2nd-degree alumni, past colleague & investor syndicate warm paths"
            >
              2nd-Degree Warm Paths ({lead.warmPath?.length ?? 0}) ↗
            </button>
            <button
              type="button"
              className="chip"
              onClick={onOpenSwarmCadence}
              style={{
                fontSize: 12,
                border: "1px solid var(--color-divider)",
                padding: "4px 10px",
              }}
              title="View choreographed 7-day 5-touch multi-threaded buying committee swarm"
            >
              7-Day Swarm Cadence ({lead.swarmCadence?.totalTouches ?? 5} touches) ➔
            </button>
            <button
              type="button"
              className="chip"
              onClick={onSyncCrm}
              style={{
                fontSize: 12,
                border: "1px solid var(--color-divider)",
                padding: "4px 10px",
              }}
            >
              {syncStatus || "Sync to CRM (Attio/HubSpot) ⚡"}
            </button>
          </div>
          <span style={{ fontSize: 11.5, color: "var(--color-graphite)", fontFamily: "var(--font-mono)" }}>
            {lead.resources?.registryOrgNr || "No registry id"}
          </span>
        </div>
      </header>

      {/* Signals with primary URLs */}
      <Block pad={pad} title="Signals" aside="Dated, verified with source">
        <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {signals.map((e, i) => (
            <EvidenceRow key={e.key} e={e} n={n(e)} delay={i * 170} first={i === 0} />
          ))}
        </ol>
      </Block>

      {/* Point of contact & direct resources */}
      <Block pad={pad} title="Point of contact" aside="Decision maker & direct channels">
        <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
          <EvidenceRow e={contact} n={n(contact)} delay={signals.length * 170} first />
        </ol>
        {lead.namedContact && lead.contactResources ? (
          <div style={{ marginTop: 14, paddingTop: 12, borderTop: HAIR }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 14 }}>
              <a
                href={`mailto:${lead.contactResources.email}`}
                className="btn btn-quiet"
                style={{ fontSize: 13, padding: "5px 12px", height: "auto", textDecoration: "none" }}
              >
                ✉ {lead.contactResources.email}
              </a>
              <a
                href={lead.contactResources.linkedinUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-quiet"
                style={{ fontSize: 13, padding: "5px 12px", height: "auto", textDecoration: "none" }}
              >
                LinkedIn ↗
              </a>
              {lead.contactResources.githubUrl && (
                <a
                  href={lead.contactResources.githubUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn btn-quiet"
                  style={{ fontSize: 13, padding: "5px 12px", height: "auto", textDecoration: "none" }}
                >
                  GitHub ↗
                </a>
              )}
              {lead.contactResources.phone && (
                <a
                  href={`tel:${lead.contactResources.phone}`}
                  className="btn btn-quiet"
                  style={{ fontSize: 13, padding: "5px 12px", height: "auto", textDecoration: "none" }}
                >
                  ☎ {lead.contactResources.phone}
                </a>
              )}
            </div>

            <dl style={{ margin: 0, padding: 0 }}>
              {lead.org.map((o) => (
                <div
                  key={o.tag}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "5.5rem minmax(0, 1fr)",
                    gap: 12,
                    alignItems: "baseline",
                    padding: "8px 0",
                    borderTop: HAIR,
                    fontSize: 14,
                  }}
                >
                  <dt style={{ fontSize: 12.5, fontWeight: 650, color: "var(--color-graphite)" }}>{o.tag}</dt>
                  <dd style={{ margin: 0, display: "flex", flexWrap: "wrap", gap: "0 10px", minWidth: 0 }}>
                    <span style={{ fontWeight: 550 }}>{o.name}</span>
                    <span style={{ color: "var(--color-ink-2)" }}>{o.role}</span>
                    <span style={{ color: "var(--color-graphite)" }}>{o.note}</span>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        ) : (
          <div style={{ marginTop: 10, fontSize: 13.5, color: "var(--color-graphite)", display: "flex", gap: 10, alignItems: "center" }}>
            <span>Verified switchboard: {lead.contactLinks.find((l) => l.includes("switchboard")) ?? "Available in corporate filing"}</span>
            <a
              href={lead.resources.careersUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--color-pencil-deep)", textDecoration: "underline" }}
            >
              Careers page ↗
            </a>
          </div>
        )}
      </Block>

      {/* Multi-Threaded Decision Unit & Buying Committee */}
      <Block pad={pad} title="Multi-threaded buying committee" aside="Persona-specific hooks, objections & direct channels">
        <BuyingCommitteeView members={lead.buyingCommittee} onDraftOutreach={() => onDraft(lead.id)} />
      </Block>

      {/* Detected Stack & Architecture */}
      <Block pad={pad} title="Detected stack & architecture" aside="Public repos, job specs & subdomains">
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 10 }}>
          {lead.techStack.map((tech) => (
            <div
              key={tech.name}
              style={{
                padding: "12px 14px",
                background: "var(--color-surface-soft)",
                border: HAIR,
                borderRadius: 2,
              }}
            >
              <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8, marginBottom: 4 }}>
                <span style={{ fontWeight: 650, fontSize: 13.5 }}>{tech.name}</span>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 600,
                    padding: "1px 6px",
                    borderRadius: 2,
                    background: "var(--color-surface)",
                    color: "var(--color-graphite)",
                    border: HAIR,
                  }}
                >
                  {tech.category}
                </span>
              </div>
              <div style={{ fontSize: 12, fontWeight: 550, color: "var(--color-pencil-deep)", marginBottom: 6 }}>
                {tech.status}
              </div>
              <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45, color: "var(--color-ink-2)" }}>
                {tech.evidence}
              </p>
              {tech.url && (
                <div style={{ marginTop: 8 }}>
                  <a
                    href={tech.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      fontSize: 12,
                      color: "var(--color-graphite)",
                      textDecoration: "underline",
                      textUnderlineOffset: 2,
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 3,
                    }}
                  >
                    Verify source finding ↗
                  </a>
                </div>
              )}
            </div>
          ))}
        </div>
      </Block>

      {/* Incumbent Displacement & Coexistence Wedge */}
      <Block pad={pad} title="Incumbent displacement playbook" aside="Non-disruptive parallel coexistence architecture">
        <DisplacementPlaybookView playbook={lead.displacementPlaybook} company={lead.company} />
      </Block>

      {/* Financial ROI & Economic Impact */}
      <Block pad={pad} title="Economic impact & ROI model" aside="Benchmarked against telemetry cloud spend">
        <EconomicImpactCard impact={lead.economicImpact} company={lead.company} />
      </Block>

      {/* Enterprise Group Structure (Koncernstruktur) */}
      <Block pad={pad} title="Enterprise group structure" aside="Official Bolagsverket ownership graph & cross-entity routing">
        <CorporateHierarchyView
          companyName={lead.company}
          orgNr={lead.resources?.registryOrgNr || `556000-${lead.id.slice(0, 4)}`}
          country="SE"
        />
      </Block>

      {/* Why this lead: Structured Positive Drivers */}
      <Block pad={pad} title="Why this lead" aside="Core qualification thesis & buying triggers">
        <p style={{ fontFamily: SERIF, fontSize: 17, lineHeight: 1.6, margin: 0, maxWidth: "66ch" }}>{lead.why}</p>
        <p className="hint" style={{ margin: "10px 0 16px", maxWidth: "66ch" }}>
          {lead.timing}
        </p>

        <div style={{ display: "grid", gap: 10, marginTop: 14 }}>
          {lead.whyFactors.map((factor, idx) => (
            <div
              key={idx}
              style={{
                padding: "12px 16px",
                background: "var(--color-surface)",
                border: HAIR,
                borderRadius: 2,
                display: "grid",
                gap: 6,
              }}
            >
              <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                <span style={{ fontWeight: 650, fontSize: 14, color: "var(--color-text)" }}>{factor.title}</span>
                {factor.metric && (
                  <span
                    style={{
                      fontFamily: SERIF,
                      fontSize: 12.5,
                      fontWeight: 550,
                      color: "var(--color-pencil-deep)",
                      background: "var(--color-surface-soft)",
                      padding: "2px 8px",
                      borderRadius: 2,
                      border: HAIR,
                    }}
                  >
                    {factor.metric}
                  </span>
                )}
              </div>
              <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.5, color: "var(--color-ink-2)" }}>{factor.detail}</p>
              <div style={{ fontSize: 12, color: "var(--color-graphite)" }}>
                Source:{" "}
                {factor.url ? (
                  <a
                    href={factor.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{ color: "var(--color-graphite)", textDecoration: "underline" }}
                  >
                    {factor.source} ↗
                  </a>
                ) : (
                  factor.source
                )}
              </div>
            </div>
          ))}
        </div>
      </Block>

      {/* Why it might not work: Structured Friction Points & Objection Battlecard */}
      <Block
        pad={pad}
        title={
          <span style={{ display: "inline-flex", alignItems: "center", gap: 7, color: "var(--color-cut)" }}>
            <Tick kind="cut" size={13} />
            Why it might not work
          </span>
        }
        aside="Known deal risks & battlecard counter-strategies"
      >
        <p style={{ fontFamily: SERIF, fontSize: 16.5, lineHeight: 1.6, color: "var(--color-ink-2)", margin: "0 0 16px", maxWidth: "66ch" }}>
          {lead.risk}
        </p>

        <div style={{ display: "grid", gap: 12 }}>
          {lead.whyNotRisks.map((riskItem, idx) => (
            <div
              key={idx}
              style={{
                padding: "14px 16px",
                background: "var(--color-surface-soft)",
                border: riskItem.severity === "high" ? "1px solid rgba(200, 59, 45, 0.25)" : HAIR,
                borderRadius: 2,
              }}
            >
              <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
                <span style={{ fontWeight: 650, fontSize: 14, color: "var(--color-text)" }}>{riskItem.risk}</span>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 650,
                    padding: "1px 7px",
                    borderRadius: 2,
                    textTransform: "uppercase",
                    letterSpacing: "0.04em",
                    ...(riskItem.severity === "high"
                      ? { background: "rgba(200, 59, 45, 0.1)", color: "var(--color-cut)" }
                      : { background: "var(--color-surface)", color: "var(--color-graphite)" }),
                  }}
                >
                  {riskItem.severity} risk
                </span>
              </div>
              <p style={{ margin: "0 0 10px", fontSize: 13, lineHeight: 1.5, color: "var(--color-ink-2)" }}>
                <strong style={{ fontWeight: 600 }}>Evidence:</strong> {riskItem.evidence}
              </p>
              <div
                style={{
                  padding: "8px 12px",
                  background: "var(--color-surface)",
                  border: "1px solid var(--color-divider)",
                  fontSize: 13,
                  lineHeight: 1.45,
                  color: "var(--color-ink-2)",
                }}
              >
                <strong style={{ color: "var(--color-pencil-deep)", fontWeight: 650 }}>Sales battlecard counter-strategy:</strong>{" "}
                {riskItem.counterStrategy}
              </div>
            </div>
          ))}
        </div>
      </Block>

      {/* Verified Resources & Audit Trail */}
      <Block pad={pad} title="Verified resources & audit trail" aside="Primary public sources checked">
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 10 }}>
          <a
            href={lead.resources.websiteUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="row-hover"
            style={{
              display: "block",
              padding: "10px 14px",
              background: "var(--color-surface)",
              border: HAIR,
              borderRadius: 2,
              textDecoration: "none",
              color: "inherit",
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>Company Website</div>
            <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
              {lead.domain} ↗
            </div>
          </a>
          <a
            href={lead.resources.careersUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="row-hover"
            style={{
              display: "block",
              padding: "10px 14px",
              background: "var(--color-surface)",
              border: HAIR,
              borderRadius: 2,
              textDecoration: "none",
              color: "inherit",
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>Careers & Job Board</div>
            <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
              {lead.domain}/careers ↗
            </div>
          </a>
          <a
            href={lead.resources.registryUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="row-hover"
            style={{
              display: "block",
              padding: "10px 14px",
              background: "var(--color-surface)",
              border: HAIR,
              borderRadius: 2,
              textDecoration: "none",
              color: "inherit",
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>Official Corporate Registry</div>
            <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
              {lead.resources.registryOrgNr} ({lead.resources.registryName.split(" ")[0]}) ↗
            </div>
          </a>
          {lead.resources.statusPageUrl && (
            <a
              href={lead.resources.statusPageUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="row-hover"
              style={{
                display: "block",
                padding: "10px 14px",
                background: "var(--color-surface)",
                border: HAIR,
                borderRadius: 2,
                textDecoration: "none",
                color: "inherit",
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>Public Status Feed</div>
              <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
                status.{lead.domain} ↗
              </div>
            </a>
          )}
          {lead.resources.githubRepoUrl && (
            <a
              href={lead.resources.githubRepoUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="row-hover"
              style={{
                display: "block",
                padding: "10px 14px",
                background: "var(--color-surface)",
                border: HAIR,
                borderRadius: 2,
                textDecoration: "none",
                color: "inherit",
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>Engineering Repos</div>
              <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
                GitHub telemetry ↗
              </div>
            </a>
          )}
          {lead.resources.linkedinCompanyUrl && (
            <a
              href={lead.resources.linkedinCompanyUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="row-hover"
              style={{
                display: "block",
                padding: "10px 14px",
                background: "var(--color-surface)",
                border: HAIR,
                borderRadius: 2,
                textDecoration: "none",
                color: "inherit",
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 650, color: "var(--color-graphite)" }}>LinkedIn Organization</div>
              <div style={{ fontSize: 13.5, fontWeight: 550, marginTop: 2, color: "var(--color-text)" }}>
                Company page ↗
              </div>
            </a>
          )}
        </div>
      </Block>

      {/* Deal band */}
      <Block pad={pad} title="Deal band">
        <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
          <EvidenceRow e={deal} n={n(deal)} delay={(signals.length + 1) * 170} first large />
        </ol>
      </Block>

      {/* Best way in */}
      <Block pad={pad} title="Best way in" last>
        <p style={{ fontFamily: SERIF, fontSize: 20, fontWeight: 500, lineHeight: 1.3, letterSpacing: "-0.008em", margin: "0 0 12px" }}>
          {lead.approachHeadline}
        </p>
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {lead.approach.map((a, i) => (
            <li
              key={i}
              style={{ padding: "10px 0", borderTop: HAIR, fontSize: 14.5, lineHeight: 1.55, color: "var(--color-ink-2)", maxWidth: "70ch" }}
            >
              {a}
            </li>
          ))}
        </ul>

        {/* The opener: a pull line, set in the proof's own type. */}
        <p
          style={{
            fontFamily: SERIF,
            fontSize: "clamp(18px, 1.6vw, 21px)",
            fontWeight: 450,
            lineHeight: 1.45,
            letterSpacing: "-0.006em",
            textIndent: "-0.42em",
            margin: "22px 0 0",
            paddingTop: 20,
            borderTop: RULE,
            maxWidth: "58ch",
          }}
        >
          &ldquo;{lead.opener}&rdquo;
        </p>

        {lead.namedContact ? (
          <button type="button" className="btn btn-ink" style={{ marginTop: 24 }} onClick={() => onDraft(lead.id)}>
            Draft outreach for this lead
          </button>
        ) : (
          <p className="hint" style={{ margin: "20px 0 0" }}>
            Company only, so no draft: there is no named person to write to.
          </p>
        )}
      </Block>
    </article>
  );
}

function Block({
  pad,
  title,
  aside,
  last = false,
  children,
}: {
  pad: string;
  title: ReactNode;
  aside?: string;
  last?: boolean;
  children: ReactNode;
}) {
  return (
    <section style={{ padding: `20px ${pad} ${last ? pad : "22px"}`, borderBottom: last ? 0 : HAIR }}>
      <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 12px", marginBottom: 10 }}>
        <h4 style={H4}>{title}</h4>
        {aside ? <span style={{ fontSize: 12.5, color: "var(--color-graphite)" }}>{aside}</span> : null}
      </div>
      {children}
    </section>
  );
}

/**
 * One checked claim: the claim set in Literata with its mark and reference on
 * the left, the checker's note on the right. The two wrap into one column
 * when the sheet is narrow, the note under its claim.
 */
function EvidenceRow({
  e,
  n,
  delay,
  first = false,
  large = false,
}: {
  e: Evidence;
  n: number;
  delay: number;
  first?: boolean;
  large?: boolean;
}) {
  return (
    <li
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "baseline",
        gap: "6px 28px",
        padding: "12px 0",
        borderTop: first ? 0 : HAIR,
      }}
    >
      <div style={{ flex: "3 1 280px", minWidth: 0 }}>
        <span
          style={{
            fontFamily: SERIF,
            fontSize: large ? 24 : 17,
            fontWeight: large ? 480 : 400,
            lineHeight: large ? 1.3 : 1.5,
            fontVariantNumeric: large ? "tabular-nums lining-nums" : undefined,
          }}
        >
          <Mark kind={e.kind} delay={delay}>
            {e.claim}
          </Mark>
          <Ref n={n} kind={e.kind} />
        </span>
      </div>
      <p
        className="note mk-note"
        data-kind={e.kind}
        style={
          {
            flex: "2 1 190px",
            minWidth: 0,
            margin: 0,
            display: "grid",
            gridTemplateColumns: "1.7em minmax(0, 1fr)",
            ["--mk-delay" as string]: `${delay + 260}ms`,
          } as CSSProperties
        }
      >
        <span className="note-n">{n}</span>
        <span>
          <span className="note-verdict">{VERDICT[e.kind]}</span>
          {e.src ? (
            e.url ? (
              <span className="note-src">
                {" "}
                <a
                  href={e.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{
                    color: "var(--color-pencil-deep)",
                    textDecoration: "underline",
                    textUnderlineOffset: 3,
                    fontWeight: 550,
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 3,
                  }}
                >
                  {e.src} <span aria-hidden="true" style={{ fontSize: "0.85em", opacity: 0.85 }}>↗</span>
                </a>
              </span>
            ) : (
              <span className="note-src"> {e.src}</span>
            )
          ) : null}
          {e.when ? (
            <span className="note-when" style={{ display: "block" }}>
              {e.when}
            </span>
          ) : null}
        </span>
      </p>
    </li>
  );
}
