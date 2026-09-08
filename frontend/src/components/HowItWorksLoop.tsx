"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";

const STEPS = [
  { n: "01", label: "Brief" },
  { n: "02", label: "Plan" },
  { n: "03", label: "Search" },
  { n: "04", label: "Extract" },
  { n: "05", label: "Verify" },
  { n: "↺", label: "Re-plan" },
];

/**
 * The six-cell loop diagram. Cells fill with the accent tint as the reader
 * scrolls through the section, so the diagram is walked rather than just
 * shown. The sixth cell is the one that matters: a search returns whatever it
 * found, while this stops only when the brief is satisfied — and the return
 * arm is what the reader should leave with.
 */
export function HowItWorksLoop() {
  const [lit, setLit] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const how = document.getElementById("how");
      if (!how) return;
      const r = how.getBoundingClientRect();
      const prog = Math.min(
        1,
        Math.max(0, (innerHeight * 0.75 - r.top) / Math.max(1, r.height * 0.85)),
      );
      setLit(Math.round(prog * 6));
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div data-reveal="0" style={{ margin: "48px 0 0", overflowX: "auto" }}>
      <div style={{ minWidth: 700, maxWidth: 1080 }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(6,1fr)",
            border: "2px solid #201e1d",
          }}
        >
          {STEPS.map((s, i) => (
            <div
              key={s.label}
              style={{
                padding: "14px 16px",
                borderRight: i < STEPS.length - 1 ? "1px solid rgba(32,30,29,0.4)" : undefined,
                background: i < lit ? "#fff2ef" : undefined,
                transition: "background 0.35s",
              }}
            >
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  color: ACCENT,
                  margin: "0 0 5px",
                }}
              >
                {s.n}
              </div>
              <div
                style={{
                  fontSize: 15,
                  fontWeight: 800,
                  letterSpacing: "0.04em",
                  textTransform: "uppercase",
                }}
              >
                {s.label}
              </div>
            </div>
          ))}
        </div>

        {/* the return arm: evaluate → re-plan → run again */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(6,1fr)" }}>
          <div style={{ gridColumn: "2/6", padding: "0 24px" }}>
            <div
              style={{
                height: 20,
                borderLeft: `2px solid ${ACCENT}`,
                borderBottom: `2px solid ${ACCENT}`,
                borderRight: `2px solid ${ACCENT}`,
                position: "relative",
              }}
            >
              <span
                style={{
                  position: "absolute",
                  left: -6,
                  top: -10,
                  color: ACCENT,
                  fontSize: 13,
                  fontWeight: 800,
                  lineHeight: 1,
                }}
              >
                ↑
              </span>
            </div>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 12.5,
                color: "#ae1800",
                marginTop: 7,
                textAlign: "center",
              }}
            >
              leads do not hold up → re-plan and search again
            </div>
          </div>
          <div
            style={{
              gridColumn: "6/7",
              fontFamily: "var(--font-mono)",
              fontSize: 12.5,
              color: "rgba(32,30,29,0.6)",
              marginTop: 8,
              padding: "0 2px",
            }}
          >
            leads hold up → deliver
          </div>
        </div>
      </div>
    </div>
  );
}
