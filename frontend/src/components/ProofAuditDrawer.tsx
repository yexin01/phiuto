"use client";

import { useEffect, useRef } from "react";
import { DEEP_SEAGLASS, SEAGLASS, PALE_MINT, AQUA_GREEN, ink, bg } from "@/lib/tokens";

export interface ProofRecord {
  title: string;
  sourceType: string;
  jurisdiction: string;
  registryNumber: string;
  filingDate: string;
  extractedStatement: string;
  verificationHash: string;
  publicUrl: string;
  status: "ACTIVE" | "VERIFIED" | "SOLVENT";
}

export interface ProofAuditDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  record: ProofRecord | null;
  triggerRef?: React.RefObject<HTMLElement | null>;
}

export function ProofAuditDrawer({
  isOpen,
  onClose,
  record,
  triggerRef,
}: ProofAuditDrawerProps) {
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;

    // Body scroll lock
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // Auto-focus close button
    closeButtonRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        triggerRef?.current?.focus();
        return;
      }

      // Focus trap
      if (e.key === "Tab" && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;

        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen, onClose, triggerRef]);

  if (!isOpen || !record) return null;

  return (
    <div
      role="presentation"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        display: "flex",
        justifyContent: "flex-end",
        background: "rgba(17, 40, 36, 0.45)",
        backdropFilter: "blur(6px)",
        WebkitBackdropFilter: "blur(6px)",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
          triggerRef?.current?.focus();
        }
      }}
    >
      <div
        ref={drawerRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="audit-drawer-title"
        style={{
          width: "min(520px, 100%)",
          height: "100%",
          background: bg(1),
          boxShadow: `-12px 0 40px ${ink(0.18)}`,
          display: "flex",
          flexDirection: "column",
          overflowY: "auto",
          borderLeft: `1px solid ${ink(0.12)}`,
        }}
      >
        {/* Header */}
        <div
          style={{
            padding: "var(--space-4)",
            borderBottom: `1px solid ${ink(0.08)}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            background: "rgba(251, 251, 249, 0.95)",
            position: "sticky",
            top: 0,
            zIndex: 10,
          }}
        >
          <div>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: "11px",
                textTransform: "uppercase",
                letterSpacing: "0.06em",
                color: DEEP_SEAGLASS,
                fontWeight: 600,
              }}
            >
              Public Registry Provenance
            </span>
            <h3
              id="audit-drawer-title"
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "20px",
                fontWeight: 500,
                color: DEEP_SEAGLASS,
                margin: "4px 0 0",
              }}
            >
              {record.title}
            </h3>
          </div>
          <button
            ref={closeButtonRef}
            onClick={() => {
              onClose();
              triggerRef?.current?.focus();
            }}
            aria-label="Close audit panel"
            style={{
              background: "transparent",
              border: `1px solid ${ink(0.14)}`,
              borderRadius: "var(--radius-sm)",
              width: "32px",
              height: "32px",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              cursor: "pointer",
              color: "var(--color-text)",
              fontSize: "16px",
            }}
          >
            ✕
          </button>
        </div>

        {/* Content Body */}
        <div style={{ padding: "var(--space-4)", display: "grid", gap: "var(--space-4)" }}>
          {/* Status Chip & Jurisdiction */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "4px",
                fontFamily: "var(--font-mono)",
                fontSize: "11px",
                color: SEAGLASS,
                background: "rgba(58, 136, 120, 0.1)",
                padding: "3px 8px",
                borderRadius: "4px",
                border: `1px solid ${PALE_MINT}`,
              }}
            >
              <span>✓</span> {record.status} RECORD
            </span>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: "11px",
                color: "var(--color-graphite)",
                padding: "3px 8px",
                borderRadius: "4px",
                border: `1px solid ${ink(0.08)}`,
              }}
            >
              Jurisdiction: {record.jurisdiction}
            </span>
          </div>

          {/* Filing Data Sheet */}
          <div
            style={{
              background: "var(--color-surface-soft)",
              border: `1px solid ${ink(0.08)}`,
              borderRadius: "var(--radius-sm)",
              padding: "var(--space-3)",
              display: "grid",
              gap: "8px",
              fontSize: "13px",
              fontFamily: "var(--font-mono)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--color-graphite)" }}>National Registry ID:</span>
              <strong style={{ color: "var(--color-text)" }}>{record.registryNumber}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--color-graphite)" }}>Source Type:</span>
              <span>{record.sourceType}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ color: "var(--color-graphite)" }}>Recorded Timestamp:</span>
              <span>{record.filingDate}</span>
            </div>
          </div>

          {/* Verbatim Record Excerpt */}
          <div style={{ display: "grid", gap: "6px" }}>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: "11px",
                textTransform: "uppercase",
                letterSpacing: "0.05em",
                color: DEEP_SEAGLASS,
                fontWeight: 600,
              }}
            >
              Extracted Grounding Evidence:
            </span>
            <div
              style={{
                background: "#ffffff",
                borderLeft: `3px solid ${AQUA_GREEN}`,
                padding: "var(--space-3)",
                borderRadius: "0 var(--radius-sm) var(--radius-sm) 0",
                border: `1px solid ${ink(0.08)}`,
                borderLeftWidth: "3px",
                fontSize: "13.5px",
                lineHeight: 1.5,
                color: "var(--color-ink-2)",
              }}
            >
              “{record.extractedStatement}”
            </div>
          </div>

          {/* Cryptographic SHA256 Fingerprint */}
          <div
            style={{
              background: "#102420",
              color: "#d8f0ec",
              borderRadius: "var(--radius-sm)",
              padding: "var(--space-3)",
              fontFamily: "var(--font-mono)",
              fontSize: "11px",
              display: "grid",
              gap: "4px",
            }}
          >
            <span style={{ color: AQUA_GREEN, textTransform: "uppercase" }}>Audit Hash (SHA-256):</span>
            <span style={{ wordBreak: "break-all", opacity: 0.9 }}>{record.verificationHash}</span>
          </div>

          {/* Source Link */}
          <div>
            <a
              href={record.publicUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                fontFamily: "var(--font-mono)",
                fontSize: "12px",
                color: DEEP_SEAGLASS,
                textDecoration: "underline",
                fontWeight: 600,
              }}
            >
              Inspect Source Record ({record.sourceType}) ↗
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
