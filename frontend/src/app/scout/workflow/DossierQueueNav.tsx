"use client";

import { useEffect, type CSSProperties } from "react";
import { DEEP_SEAGLASS, ink } from "@/lib/tokens";

interface DossierQueueNavProps {
  currentIndex: number;
  totalCount: number;
  onNavigate: (index: number) => void;
}

export function DossierQueueNav({
  currentIndex,
  totalCount,
  onNavigate,
}: DossierQueueNavProps) {
  const hasPrev = currentIndex > 0;
  const hasNext = currentIndex < totalCount - 1;

  // Keyboard navigation accelerators: Alt+ArrowLeft and Alt+ArrowRight
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key === "ArrowLeft") {
        if (hasPrev) onNavigate(currentIndex - 1);
      } else if (e.altKey && e.key === "ArrowRight") {
        if (hasNext) onNavigate(currentIndex + 1);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [hasPrev, hasNext, currentIndex, onNavigate]);

  const navBtnStyle = (disabled: boolean): CSSProperties => ({
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    padding: "3px 8px",
    fontSize: 12,
    fontFamily: "var(--font-sans)",
    fontWeight: 500,
    borderRadius: 4,
    border: `1px solid ${ink(0.14)}`,
    background: disabled ? "transparent" : "var(--color-bg)",
    color: disabled ? "var(--color-graphite)" : DEEP_SEAGLASS,
    cursor: disabled ? "not-allowed" : "pointer",
    opacity: disabled ? 0.45 : 1,
    transition: "all 0.15s ease",
  });

  return (
    <nav aria-label="Lead queue traversal" style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <button
        type="button"
        style={navBtnStyle(!hasPrev)}
        disabled={!hasPrev}
        onClick={() => onNavigate(currentIndex - 1)}
        title="Previous lead (Alt + Left Arrow)"
        aria-label="Previous lead"
      >
        ← Prev
      </button>

      <span
        style={{
          fontSize: 12,
          fontFamily: "var(--font-mono)",
          color: "var(--color-graphite)",
          whiteSpace: "nowrap",
        }}
      >
        <strong style={{ color: "var(--color-text)" }}>{currentIndex + 1}</strong> of {totalCount}
      </span>

      <button
        type="button"
        style={navBtnStyle(!hasNext)}
        disabled={!hasNext}
        onClick={() => onNavigate(currentIndex + 1)}
        title="Next lead (Alt + Right Arrow)"
        aria-label="Next lead"
      >
        Next →
      </button>
    </nav>
  );
}
