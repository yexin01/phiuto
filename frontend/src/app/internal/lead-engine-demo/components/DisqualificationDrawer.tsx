"use client";

import { useDialogFocus } from "@/lib/useDialogFocus";

import { BG, CUT, GRAPHITE, INK, INK_2, PENCIL, ink } from "@/lib/tokens";

import type { DisqualificationAuditRecord } from "../data";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";

export interface DisqualificationDrawerProps {
  records: readonly DisqualificationAuditRecord[];
  onClose: () => void;
}

export function DisqualificationDrawer({ records, onClose }: DisqualificationDrawerProps) {
  const dialogRef = useDialogFocus<HTMLDivElement>(true, onClose);
  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="disqualification-drawer-title"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: ink(0.45),
        display: "flex",
        alignItems: "center",
        justifyContent: "flex-end",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          ...CARD,
          width: "100%",
          maxWidth: 680,
          height: "100vh",
          borderRadius: 0,
          padding: "clamp(24px, 4vw, 40px)",
          display: "flex",
          flexDirection: "column",
          gap: 20,
          overflowY: "auto",
        }}
      >
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 16 }}>
          <div>
            <span style={{ ...CAPS, color: CUT, letterSpacing: "0.06em", display: "block" }}>
              Disqualification audit trail: never enrich the doomed
            </span>
            <h3 id="disqualification-drawer-title" style={{ margin: "4px 0 0", fontSize: 20, fontWeight: 650, color: INK }}>
              Transparent Rejections ({records.length} Accounts Filtered)
            </h3>
            <p style={{ margin: "6px 0 0", fontSize: 13, color: GRAPHITE, lineHeight: 1.45 }}>
              Cheap disqualifiers run first to prevent burning tokens and polluting CRM pipeline with unviable prospects.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close disqualification drawer"
            style={{
              background: "transparent",
              border: 0,
              fontSize: 22,
              cursor: "pointer",
              color: GRAPHITE,
              padding: "4px 8px",
            }}
          >
            ✕
          </button>
        </div>

        {/* List of Disqualified Records */}
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {records.map((rec) => (
            <div
              key={rec.domain}
              style={{
                padding: "16px",
                background: BG,
                border: `1px solid ${HAIRLINE}`,
                borderLeft: `3px solid ${CUT}`,
                borderRadius: 2,
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <div>
                  <h4 style={{ margin: 0, fontSize: 15, fontWeight: 650, color: INK }}>{rec.companyName}</h4>
                  <span style={{ fontSize: 12, fontFamily: MONO, color: GRAPHITE }}>{rec.domain}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span
                    style={{
                      padding: "2px 6px",
                      borderRadius: 2,
                      fontSize: 11,
                      fontFamily: MONO,
                      fontWeight: 650,
                      background: ink(0.06),
                      color: CUT,
                    }}
                  >
                    {rec.failedCriterionId}
                  </span>
                  <span
                    style={{
                      padding: "2px 8px",
                      borderRadius: 2,
                      fontSize: 11.5,
                      fontWeight: 600,
                      background: ink(0.04),
                      color: INK_2,
                    }}
                  >
                    {rec.reasonCategory}
                  </span>
                </div>
              </div>

              <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.45, color: INK_2 }}>
                <strong style={{ color: INK, fontWeight: 600 }}>Deterministic Gate Failure:</strong>{" "}
                {rec.verbatimEvidence}
              </p>

              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingTop: 4 }}>
                <span style={{ fontSize: 11.5, color: GRAPHITE }}>Evaluated: {rec.disqualifiedAt}</span>
                {/^https?:\/\//.test(rec.sourceUrl) ? (
                  <a
                    href={rec.sourceUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    style={{
                      fontSize: 12,
                      color: PENCIL,
                      textDecoration: "underline",
                      textUnderlineOffset: 2,
                    }}
                  >
                    Verify primary source
                  </a>
                ) : (
                  <span style={{ fontSize: 12, color: GRAPHITE }}>Source (fictional): {rec.sourceUrl}</span>
                )}
              </div>
            </div>
          ))}
        </div>

        {/* Footer info */}
        <div style={{ marginTop: "auto", paddingTop: 16, borderTop: `1px solid ${HAIRLINE}` }}>
          <p style={{ margin: 0, fontSize: 12, color: GRAPHITE, lineHeight: 1.4 }}>
            In production, Phiuto’s calibrated gate halts ingestion the moment a hard disqualification criterion fires, saving over 70% in downstream API and crawler costs.
          </p>
        </div>
      </div>
    </div>
  );
}
