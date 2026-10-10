"use client";

import { useEffect, useRef } from "react";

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

  // Keyboard accelerators: Alt+ArrowLeft and Alt+ArrowRight, only while focus is inside this dossier,
  // never in a field, and only claimed (preventDefault) when they do something. Alt+Left is the
  // browser's Back on Windows and Linux, so a handler that swallowed it everywhere would trap visitors.
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    const dossier = nav.current?.closest("article") ?? nav.current?.parentElement;
    if (!dossier) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const t = e.target;
      if (t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      const to = e.key === "ArrowLeft" ? (hasPrev ? currentIndex - 1 : -1) : hasNext ? currentIndex + 1 : -1;
      if (to < 0) return;
      e.preventDefault();
      onNavigate(to);
      // The next company's dossier is a new element, so focus would fall to the page and the next
      // Alt+Arrow would no longer be inside a dossier: put it on the new dossier's heading.
      requestAnimationFrame(() =>
        requestAnimationFrame(() => document.querySelector<HTMLElement>("article.op-dossier h3[tabindex='-1']")?.focus()),
      );
    };

    dossier.addEventListener("keydown", handleKeyDown as EventListener);
    return () => dossier.removeEventListener("keydown", handleKeyDown as EventListener);
  }, [hasPrev, hasNext, currentIndex, onNavigate]);

  return (
    <nav ref={nav} aria-label="Lead queue traversal" style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <button
        type="button"
        className="btn btn-outline op-tool"
        disabled={!hasPrev}
        onClick={() => onNavigate(currentIndex - 1)}
        title="Previous lead (Alt + Left Arrow)"
        aria-label="Previous lead"
      >
        Prev
      </button>

      <span style={{ fontSize: "var(--text-note)", fontFamily: "var(--font-sans)", color: "var(--color-graphite)", whiteSpace: "nowrap" }}>
        <strong data-num style={{ color: "var(--color-text)" }}>{currentIndex + 1}</strong> of <span data-num>{totalCount}</span>
      </span>

      <button
        type="button"
        className="btn btn-outline op-tool"
        disabled={!hasNext}
        onClick={() => onNavigate(currentIndex + 1)}
        title="Next lead (Alt + Right Arrow)"
        aria-label="Next lead"
      >
        Next
      </button>
    </nav>
  );
}
