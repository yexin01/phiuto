"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";

import { Tick } from "../../../components/Proof";

import { VISUALLY_HIDDEN } from "../ui";
import { STEP_NOT_FINISHED } from "./copy.ts";
import { LABELS, stepKind } from "./labels.ts";
import type { StepRow } from "./machine.ts";

const LIST: CSSProperties = { listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-hairline)" };
const ROW: CSSProperties = {
  display: "flex",
  gap: "var(--space-2)",
  alignItems: "baseline",
  padding: "var(--space-2) 0",
  borderBottom: "1px solid var(--color-hairline)",
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-note)",
  color: "var(--color-ink-2)",
  overflowWrap: "anywhere",
};

/** The newest text, handed on at most every `ms` (the RunFeed pattern: a hidden polite region that does not chatter). */
function useThrottled(text: string, ms: number): string {
  const [shown, setShown] = useState("");
  const last = useRef(0);
  useEffect(() => {
    if (text === "") return;
    const wait = Math.max(0, last.current + ms - Date.now());
    const id = setTimeout(() => {
      last.current = Date.now();
      setShown(text);
    }, wait);
    return () => clearTimeout(id);
  }, [text, ms]);
  return shown;
}

/**
 * The work log: real step frames, in order, never a shimmer. The server's `label` is the sentence, a
 * normalised text node in `<bdi>`; the tool selects a kind word from a closed map. The list is not a
 * live region (a screen reader would hear every row); one hidden polite region speaks the newest row,
 * throttled to two seconds. FE1 adds the guide step card to this file.
 */
export function StepCard({ steps }: { steps: readonly StepRow[] }) {
  const newest = steps.at(-1);
  const spoken = useThrottled(newest ? `${stepKind(newest.tool)}: ${newest.label}` : "", 2000);
  return (
    <div style={{ minWidth: 0 }}>
      <p aria-live="polite" aria-atomic="true" data-agent-announce style={VISUALLY_HIDDEN}>
        {spoken}
      </p>
      {steps.length > 0 ? (
        <ol aria-label={LABELS.steps} data-agent-steps style={LIST}>
          {steps.map((s, i) => (
            <li key={i} data-agent-step data-ok={s.ok ? "yes" : "no"} style={ROW}>
              <Tick size={14} kind={s.ok ? "ink" : "cut"} />
              <span style={{ color: "var(--color-graphite)" }}>{stepKind(s.tool)}</span>
              <bdi>{s.label}</bdi>
              {s.ok ? null : <span style={VISUALLY_HIDDEN}>{STEP_NOT_FINISHED}</span>}
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
