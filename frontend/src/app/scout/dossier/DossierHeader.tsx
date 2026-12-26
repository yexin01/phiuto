"use client";

import { useState, type Ref } from "react";
import { GroupNote, leadExtras } from "../extras";
import { LeadMark } from "../OwnerActions";
import { SourceCredit } from "../SourceCredit";
import type { GoalSpec, Lead } from "../types";
import { DATA_FONT, buttonClass, safeHttpUrl, toneColor, type Tone } from "../ui";
import { fitWords, timingUnknown, whatToDo } from "../words.ts";
import { DispositionTagger } from "../workflow/DispositionTagger";
import { DossierQueueNav } from "../workflow/DossierQueueNav";
import { openerRoles, openingMessage } from "../workflow/personaOpeners";
import type { LeadDisposition } from "../workflow/workflowTypes";

/**
 * A button-styled link to an address the engine supplied. It goes through the same gate as `ui.tsx`'s `ExternalLink`
 * (`safeHttpUrl`: http(s) only, credentials dropped) and carries the same `rel`, so a scraped page's address is never
 * linked as it was written and never leaves with an endorsement.
 */
export function ExternalLink({ href, label }: { href: string; label?: string }) {
  const url = safeHttpUrl(href);
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer nofollow ugc" className={buttonClass("quiet")}>
      {label ?? new URL(url).hostname}
    </a>
  );
}

export function DossierHeader({
  lead,
  goal,
  standing,
  headingRef,
  queueProps,
  currentDisposition,
  onDispositionChange,
}: {
  lead: Lead;
  goal: GoalSpec | null;
  standing: { text: string; tone: Tone };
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
    // the same message the panel below offers, for the first role the run's goal names
    const text = openingMessage(lead, openerRoles(goal)[0]).body;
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
  // the word carries what the number cannot: a must-have nobody could test, a size outside the one asked for
  const fitWord = fitWords(lead);
  const toDo = whatToDo(lead);

  return (
    <header style={{ display: "grid", gap: "var(--space-2)", paddingBottom: "var(--space-4)" }}>
      {/* Top Queue Stepper Row if available */}
      {queueProps && (
        // wraps: the stepper and the three marks do not fit one line at 320px
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--color-hairline)", paddingBottom: "var(--space-2)", marginBottom: "var(--space-2)" }}>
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

        {/* Copies the opening message */}
        <button
          type="button"
          className={`${buttonClass("outline")} op-tool`}
          onClick={onCopyOpener}
          title="Copies a short opening message drafted from this company's public signals. Edit it before you use it."
        >
          {copied ? "Message copied" : "Copy opening message"}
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

      <SourceCredit
        company={company}
        full
        style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", color: "var(--color-graphite)", overflowWrap: "anywhere" }}
      />

      <GroupNote group={leadExtras(lead).group} />

      {/* Badges and Metrics */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "var(--space-1) var(--space-6)", marginTop: "var(--space-2)" }}>
        <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 600, color: toneColor(standing.tone) }}>
          {standing.text}
        </span>
        {fitPercent !== null ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
            {fitWord ? `${fitWord},` : "Fit"} <strong data-num style={{ color: "var(--color-text)" }}>{fitPercent}%</strong>
          </span>
        ) : null}
        {timingUnknown(lead) ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>Timing not checked</span>
        ) : timingPercent !== null ? (
          <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-ink-2)" }}>
            Timing <strong data-num style={{ color: "var(--color-text)" }}>{timingPercent}%</strong>
          </span>
        ) : null}
        {toDo ? <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", color: "var(--color-text)" }}>{toDo}</span> : null}
      </div>

      <LeadMark lead={lead.id} company={company.name} note />
    </header>
  );
}
