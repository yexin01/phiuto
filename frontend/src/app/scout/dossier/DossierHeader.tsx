"use client";

import { useState, type Ref } from "react";
import type { GoalSpec, Lead } from "../types";
import { DATA_FONT, buttonClass, toneColor, type Tone } from "../ui";
import { DispositionTagger } from "../workflow/DispositionTagger";
import { DossierQueueNav } from "../workflow/DossierQueueNav";
import type { LeadDisposition } from "../workflow/workflowTypes";

export function ExternalLink({ href, label }: { href: string; label?: string }) {
  try {
    const u = new URL(href);
    // only http(s) is a link: a javascript:/data: address from a scraped page must never reach an href
    if (u.protocol !== "https:" && u.protocol !== "http:") return null;
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className={buttonClass("quiet")}>
        {label ?? u.hostname}
      </a>
    );
  } catch {
    return null;
  }
}

/** Generates a tailored cold outreach opener from the verified intelligence. */
function generateOpener(lead: Lead, goal: GoalSpec | null): string {
  const company = lead.company?.name || "Company";
  const role = goal?.persona?.[0]?.titles?.[0] || goal?.persona?.[0]?.function || "the team";
  const angle = lead.approach?.angle;
  const facts = lead.approach?.facts_to_mention?.[0];
  const hook = facts || angle || `your recent growth at ${company}`;

  return `Hi — reaching out to ${role} at ${company}.\n\nNoticed that ${hook}.\n\nGiven this, thought it would be relevant to connect on how we support teams tackling this. Open to a brief 10-minute exchange this week?`;
}

export function DossierHeader({
  lead,
  goal,
  standing,
  routeLabel,
  headingRef,
  queueProps,
  currentDisposition,
  onDispositionChange,
}: {
  lead: Lead;
  goal: GoalSpec | null;
  standing: { text: string; tone: Tone };
  routeLabel: string | null;
  headingRef?: Ref<HTMLHeadingElement> | undefined;
  queueProps?: { currentIndex: number; totalCount: number; onNavigate: (idx: number) => void } | undefined;
  currentDisposition?: LeadDisposition | undefined;
  onDispositionChange?: ((leadId: string, status: LeadDisposition | null) => void) | undefined;
}) {
  const company = lead.company;
  const site = company.website ? company.website.replace(/^https?:\/\//i, "").replace(/\/+$/, "") : "";
  const place = [company.city, company.country].filter(Boolean).join(", ");
  const about = [company.sector, place, company.employees && `${company.employees} employees`].filter(Boolean).join(", ");

  const [copied, setCopied] = useState(false);

  const onCopyOpener = async () => {
    const text = generateOpener(lead, goal);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Fallback if clipboard API restricted
      setCopied(false);
    }
  };

  const fitPercent = typeof lead.confidence?.company_fit === "number" ? Math.round(lead.confidence.company_fit * 100) : null;
  const timingPercent = typeof lead.confidence?.timing === "number" ? Math.round(lead.confidence.timing * 100) : null;

  return (
    <header style={{ display: "grid", gap: "var(--space-2)", paddingBottom: "var(--space-4)" }}>
      {/* Top Queue Stepper Row if available */}
      {queueProps && (
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--color-hairline)", paddingBottom: "var(--space-2)", marginBottom: "var(--space-2)" }}>
          <DossierQueueNav
            currentIndex={queueProps.currentIndex}
            totalCount={queueProps.totalCount}
            onNavigate={queueProps.onNavigate}
          />
          {onDispositionChange && (
            <DispositionTagger
              leadId={lead.id}
              currentStatus={currentDisposition}
              onStatusChange={onDispositionChange}
              compact
            />
          )}
        </div>
      )}

      {/* Title & Quick Actions Row */}
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: "var(--space-3)" }}>

        <div>
          <h3
            ref={headingRef}
            tabIndex={-1}
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(24px, 2.2vw, 30px)",
              fontWeight: 520,
              lineHeight: 1.12,
              margin: 0,
              overflowWrap: "anywhere",
            }}
          >
            {company.name}
          </h3>
          {site || about ? (
            <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)", margin: "4px 0 0" }}>
              {company.website ? <ExternalLink href={company.website} label={site} /> : null}
              {site && about ? ", " : null}
              {about}
            </p>
          ) : null}
        </div>

        {/* 1-Click Action Button: Copy Tailored Opener */}
        <button
          type="button"
          className={buttonClass("outline")}
          onClick={onCopyOpener}
          title="Copies a tailored, non-spammy outreach message drafted from verified public signals"
          style={{
            fontSize: "var(--text-ui)",
            padding: "6px 14px",
            minHeight: 36,
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            cursor: "pointer",
          }}
        >
          {copied ? "✓ Opener copied!" : "📋 Copy tailored opener"}
        </button>
      </div>

      {company.orgnr ? (
        <p style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-graphite)", margin: 0 }}>
          Registration number <span style={{ fontFamily: DATA_FONT, color: "var(--color-text)" }}>{company.orgnr}</span>
          {company.register_url ? (
            <>
              {" "}
              in <ExternalLink href={company.register_url} label={company.register_name || "company register"} />
            </>
          ) : null}
        </p>
      ) : null}

      {/* Badges and Metrics */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "var(--space-1) var(--space-6)", marginTop: "var(--space-2)" }}>
        <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 600, color: toneColor(standing.tone) }}>
          {standing.text}
        </span>
        {fitPercent !== null ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
            Fit <strong data-num style={{ color: "var(--color-text)" }}>{fitPercent}%</strong>
          </span>
        ) : null}
        {timingPercent !== null ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
            Timing <strong data-num style={{ color: "var(--color-text)" }}>{timingPercent}%</strong>
          </span>
        ) : null}
        {routeLabel ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-text)" }}>{routeLabel}</span>
        ) : null}
      </div>
    </header>
  );
}
