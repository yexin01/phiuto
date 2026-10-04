"use client";

import type { CSSProperties } from "react";
import { countersOf, type ScoutState } from "../scoutReducer";
import { DATA_FONT, MICRO, buttonClass } from "../ui";
import { MILESTONES, deriveFriendlyStatus, stageIndex } from "./statusDerivation";

export { deriveFriendlyStatus };

const CONTAINER: CSSProperties = {
  background: "var(--color-surface)",
  border: "1px solid var(--color-hairline)",
  borderRadius: "var(--radius-md)",
  padding: "clamp(16px, 2.5vw, 24px)",
  display: "grid",
  gap: "var(--space-4)",
};

const STEP_BAR: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(min(140px, 100%), 1fr))",
  gap: "var(--space-2)",
  alignItems: "stretch",
};

export function CalmProgressBar({
  state,
  isInspectorOpen,
  onToggleInspector,
}: {
  state: ScoutState;
  isInspectorOpen: boolean;
  onToggleInspector: () => void;
}) {
  const currentIdx = stageIndex(state.stage);
  const done = state.phase === "done";
  const counts = countersOf(state);
  const leadCount = counts.leads;
  const rejectedCount = counts.rejected;
  const failed = state.phase === "failed";
  const statusMsg = failed
    ? "This scout stopped before it finished. The counts above are what it had verified."
    : deriveFriendlyStatus(state.stage, leadCount, counts.hits, done);

  return (
    <section className="sheet" style={CONTAINER} aria-label="Scout progress summary">
      {/* Top Header: Dynamic Status & Live Action */}
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "baseline", gap: "var(--space-2)" }}>
        <div>
          <span style={{ ...MICRO, color: "var(--color-pencil)", fontWeight: 700 }}>
            {done ? "✓ SEARCH COMPLETED" : failed ? "SCOUT STOPPED" : "AUTONOMOUS RESEARCH IN PROGRESS"}
          </span>
          <h2
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(18px, 1.8vw, 22px)",
              fontWeight: 520,
              lineHeight: 1.25,
              margin: "4px 0 0",
              color: "var(--color-text)",
            }}
          >
            {statusMsg}
          </h2>
        </div>

        {/* Live Counters Pill */}
        <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)", fontFamily: "var(--font-sans)", fontSize: "var(--text-note)" }}>
          <span style={{ color: "var(--color-text)" }}>
            <strong data-num style={{ fontFamily: DATA_FONT, color: "var(--color-pencil)" }}>{leadCount}</strong> qualified
          </span>
          <span style={{ color: "var(--color-divider)" }}>•</span>
          <span style={{ color: "var(--color-graphite)" }}>
            <span data-num style={{ fontFamily: DATA_FONT }}>{rejectedCount}</span> filtered out
          </span>
        </div>
      </div>

      {/* 4-Stage Milestone Stepper */}
      <div style={STEP_BAR}>
        {MILESTONES.map((m, idx) => {
          const isPassed = done || idx < currentIdx;
          const isCurrent = !done && idx === currentIdx;

          return (
            <div
              key={m.id}
              style={{
                borderTop: `3px solid ${isPassed || isCurrent ? "var(--color-pencil)" : "var(--color-divider)"}`,
                paddingTop: "var(--space-2)",
                opacity: isPassed || isCurrent ? 1 : 0.6,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span
                  style={{
                    fontFamily: "var(--font-sans)",
                    fontSize: "var(--text-micro)",
                    fontWeight: 700,
                    color: isPassed ? "var(--color-pencil)" : isCurrent ? "var(--color-text)" : "var(--color-graphite)",
                  }}
                >
                  {isPassed ? "✓ " : ""}
                  {m.label}
                </span>
                {isCurrent ? (
                  <span
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: "50%",
                      background: "var(--color-pencil)",
                      display: "inline-block",
                    }}
                  />
                ) : null}
              </div>
              <p
                style={{
                  fontFamily: "var(--font-sans)",
                  fontSize: "var(--text-micro)",
                  color: "var(--color-graphite)",
                  margin: "2px 0 0",
                  lineHeight: 1.35,
                }}
              >
                {m.plainDesc}
              </p>
            </div>
          );
        })}
      </div>

      {/* Progressive Disclosure Toggle: Live Technical Telemetry */}
      <div style={{ display: "flex", justifyContent: "flex-end", borderTop: "1px solid var(--color-hairline)", paddingTop: "var(--space-2)" }}>
        <button
          type="button"
          className={buttonClass("quiet")}
          onClick={onToggleInspector}
          style={{ fontSize: "var(--text-micro)", color: "var(--color-graphite)", cursor: "pointer" }}
        >
          {isInspectorOpen ? "▲ Hide live technical telemetry" : "▼ Inspect live crawler lanes & source feeds"}
        </button>
      </div>
    </section>
  );
}
