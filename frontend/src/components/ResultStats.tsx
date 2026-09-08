"use client";

import { useEffect, useRef, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/** The four numbers a finished €0 run reports — including the two it could not close. */
const STATS: { to: number; label: string; render?: (n: number) => string }[] = [
  { to: 41, label: "leads qualifying — company + named person" },
  {
    to: 268,
    label: "material claims verified, with provenance",
    render: (n) => n.toLocaleString("en-US"),
  },
  { to: 9, label: "company-only — no person publicly identifiable" },
];

/**
 * The result strip under "What you get". The counters hold at zero until the
 * section is actually on screen, then ease up to their final values — the run
 * is being reported, not decorated. The fourth cell is fixed at €0: the point
 * of the whole demo is that the ceiling held.
 *
 * Ported from the prototype's `startStats()` / `afterFx()`: 0.022 of progress
 * every 28ms, eased with 1-(1-p)³.
 */
export function ResultStats() {
  const host = useRef<HTMLDivElement>(null);
  const [p, setP] = useState(0);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setP(1);
      return;
    }
    const target = document.getElementById("results") ?? host.current;
    if (!target) {
      setP(1);
      return;
    }

    let timer: ReturnType<typeof setInterval> | undefined;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        io.disconnect();
        timer = setInterval(() => {
          setP((prev) => {
            const next = Math.min(1, prev + 0.022);
            if (next >= 1) clearInterval(timer);
            return next;
          });
        }, 28);
      },
      { threshold: 0.2 },
    );
    io.observe(target);

    return () => {
      io.disconnect();
      clearInterval(timer);
    };
  }, []);

  const ez = 1 - Math.pow(1 - p, 3);
  const value = (to: number) => Math.round(to * ez);

  return (
    <div
      ref={host}
      data-reveal="3"
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))",
        borderTop: `2px solid ${INK}`,
        borderBottom: `2px solid ${INK}`,
        maxWidth: 1080,
        margin: "0 0 56px",
      }}
    >
      {STATS.map((s, i) => (
        <div
          key={s.label}
          style={{
            padding: i === 0 ? "26px 28px 26px 0" : "26px 28px",
            borderRight: "1px solid rgba(32,30,29,0.25)",
          }}
        >
          <div
            style={{
              fontSize: "clamp(44px,4.5vw,64px)",
              fontWeight: 800,
              letterSpacing: "-0.02em",
              lineHeight: 1,
            }}
          >
            {s.render ? s.render(value(s.to)) : value(s.to)}
          </div>
          <div style={{ fontSize: 14, color: "rgba(32,30,29,0.62)", marginTop: 10 }}>{s.label}</div>
        </div>
      ))}
      <div style={{ padding: "26px 0 26px 28px" }}>
        <div
          style={{
            fontSize: "clamp(44px,4.5vw,64px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1,
            color: ACCENT,
          }}
        >
          €0
        </div>
        <div style={{ fontSize: 14, color: "rgba(32,30,29,0.62)", marginTop: 10 }}>
          spent — {value(41)} of 50, gap reported
        </div>
      </div>
    </div>
  );
}
