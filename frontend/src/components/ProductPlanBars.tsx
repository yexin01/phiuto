"use client";

import { useEffect, useState } from "react";

const COLS = "320px 1fr 70px 90px 90px";

const HEAD: { label: string; right?: boolean }[] = [
  { label: "Strategy" },
  { label: "Coverage" },
  { label: " ", right: true },
  { label: "Cost", right: true },
  { label: "Confidence", right: true },
];

/**
 * The three candidate strategies Plan Mode scores. `width` is the coverage the
 * bar grows to; the staggered transition delays walk the eye down the table.
 */
const ROWS = [
  {
    name: "Single public source",
    width: "72%",
    bar: "rgba(32,30,29,0.45)",
    transition: "width 1.2s ease",
    cells: ["72%", "€0", "81%"],
    strong: false,
    rule: "1px solid rgba(32,30,29,0.25)",
  },
  {
    name: "Multiple public sources",
    width: "89%",
    bar: "rgba(32,30,29,0.45)",
    transition: "width 1.2s ease 0.15s",
    cells: ["89%", "€0", "88%"],
    strong: false,
    rule: "1px solid rgba(32,30,29,0.25)",
  },
  {
    name: "Public + commercial API",
    width: "96%",
    bar: "#ec3013",
    transition: "width 1.2s ease 0.3s",
    cells: ["96%", "€300", "95%"],
    strong: true,
    rule: "2px solid rgba(32,30,29,0.4)",
  },
];

/**
 * The Plan Mode comparison table. The coverage bars sit at zero until the
 * section is a quarter in view, then grow — so the reader watches the
 * strategies being weighed rather than arriving at a finished chart.
 */
export function ProductPlanBars() {
  const [on, setOn] = useState(false);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setOn(true);
      return;
    }
    const plan = document.getElementById("plan");
    if (!plan) {
      setOn(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setOn(true);
          io.disconnect();
        }
      },
      { threshold: 0.25 },
    );
    io.observe(plan);
    return () => io.disconnect();
  }, []);

  return (
    <div data-reveal="3" style={{ overflowX: "auto", maxWidth: 980 }}>
      <div style={{ display: "flex", flexDirection: "column", minWidth: 740 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: COLS,
            gap: 24,
            alignItems: "center",
            padding: "0 0 12px",
            borderBottom: "2px solid rgba(32,30,29,0.4)",
          }}
        >
          {HEAD.map((h) => (
            <span
              key={h.label}
              style={{
                fontSize: 13,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
                ...(h.right ? { textAlign: "right" as const } : null),
              }}
            >
              {h.label}
            </span>
          ))}
        </div>

        {ROWS.map((r) => (
          <div
            key={r.name}
            style={{
              display: "grid",
              gridTemplateColumns: COLS,
              gap: 24,
              alignItems: "center",
              padding: "18px 0",
              borderBottom: r.rule,
            }}
          >
            <span style={{ fontSize: 17, fontWeight: r.strong ? 800 : 600 }}>{r.name}</span>
            <div style={{ height: 10, background: "rgba(32,30,29,0.12)" }}>
              <div
                style={{
                  height: 10,
                  background: r.bar,
                  width: on ? r.width : "0%",
                  transition: r.transition,
                }}
              />
            </div>
            {r.cells.map((c) => (
              <span
                key={c}
                style={{
                  fontSize: 17,
                  textAlign: "right",
                  ...(r.strong ? { fontWeight: 800 } : null),
                }}
              >
                {c}
              </span>
            ))}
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
