"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const DIVIDER = "rgba(32,30,29,0.4)";
const HAIRLINE = "rgba(32,30,29,0.25)";

const COLS = "320px 1fr 70px 90px 90px";

/**
 * The three rungs Plan Mode weighs, cheapest first. The bar widths are the
 * animated part: they sit at 0% until the section is on screen, then grow into
 * `width`, each one a beat behind the last.
 */
const STRATEGIES: {
  label: string;
  width: string;
  delay: string;
  fill: string;
  count: string;
  cost: string;
  note: string;
  /** The recommended rung is set in the heavy weight and the accent. */
  emphasis?: boolean;
}[] = [
  {
    label: "Register + company websites",
    width: "72%",
    delay: "",
    fill: "rgba(32,30,29,0.45)",
    count: "22/50",
    cost: "€0",
    note: "people missing",
  },
  {
    label: "+ press, filings, job posts",
    width: "89%",
    delay: " 0.15s",
    fill: "rgba(32,30,29,0.45)",
    count: "41/50",
    cost: "€0",
    note: "no paid data",
  },
  {
    label: "+ your own account or paid data",
    width: "96%",
    delay: " 0.3s",
    fill: ACCENT,
    count: "47/50",
    cost: "€300",
    note: "checkpoint",
    emphasis: true,
  },
];

const HEAD: React.CSSProperties = {
  fontSize: 13,
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.55)",
};

/**
 * The strategy comparison under "See the plan — and the cost — before it is
 * spent". Ported from the prototype's `barsOn` state: an observer on #plan at
 * 25% flips the bars on once, and reduced motion skips straight to full.
 */
export function PlanStrategyTable() {
  const [barsOn, setBarsOn] = useState(false);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setBarsOn(true);
      return;
    }
    const plan = document.getElementById("plan");
    if (!plan) {
      setBarsOn(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        setBarsOn(true);
        io.disconnect();
      },
      { threshold: 0.25 },
    );
    io.observe(plan);
    return () => io.disconnect();
  }, []);

  return (
    <div data-reveal="3" data-scroll-x tabIndex={0} style={{ maxWidth: 980 }}>
      <div style={{ display: "flex", flexDirection: "column", minWidth: 740 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: COLS,
            gap: 24,
            alignItems: "center",
            padding: "0 0 12px",
            borderBottom: `2px solid ${DIVIDER}`,
          }}
        >
          <span style={HEAD}>Strategy</span>
          <span style={HEAD}>Leads meeting the criteria</span>
          {/* The count column is headed by a deliberate blank — the numbers read
              as a continuation of the bar beside them. */}
          <span style={{ ...HEAD, textAlign: "right" }}> </span>
          <span style={{ ...HEAD, textAlign: "right" }}>Cost</span>
          <span style={{ ...HEAD, textAlign: "right" }}>Note</span>
        </div>

        {STRATEGIES.map((s, i) => (
          <div
            key={s.label}
            style={{
              display: "grid",
              gridTemplateColumns: COLS,
              gap: 24,
              alignItems: "center",
              padding: "18px 0",
              borderBottom:
                i === STRATEGIES.length - 1 ? `2px solid ${DIVIDER}` : `1px solid ${HAIRLINE}`,
            }}
          >
            <span style={{ fontSize: 17, fontWeight: s.emphasis ? 800 : 600 }}>{s.label}</span>
            <div style={{ height: 10, background: "rgba(32,30,29,0.12)" }}>
              <div
                style={{
                  height: 10,
                  background: s.fill,
                  width: barsOn ? s.width : "0%",
                  transition: `width 1.2s ease${s.delay}`,
                }}
              />
            </div>
            <span
              style={{ fontSize: 17, textAlign: "right", ...(s.emphasis ? { fontWeight: 800 } : null) }}
            >
              {s.count}
            </span>
            <span
              style={{ fontSize: 17, textAlign: "right", ...(s.emphasis ? { fontWeight: 800 } : null) }}
            >
              {s.cost}
            </span>
            <span
              style={{ fontSize: 17, textAlign: "right", ...(s.emphasis ? { fontWeight: 800 } : null) }}
            >
              {s.note}
            </span>
          </div>
        ))}

        <div style={{ padding: "12px 2px 0" }}>
          <span style={{ fontSize: 13, color: "rgba(32,30,29,0.5)" }}>
            Illustrative example — not measured results.
          </span>
        </div>
      </div>
    </div>
  );
}
