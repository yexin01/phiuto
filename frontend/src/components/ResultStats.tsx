"use client";

import { useEffect, useState } from "react";

/**
 * The four headline numbers from the €0 run. They count up once the section
 * is in view — eased out so the last third settles rather than snapping.
 */
export function ResultStats() {
  const [p, setP] = useState(0);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setP(1);
      return;
    }
    const target = document.getElementById("results");
    if (!target) {
      setP(1);
      return;
    }
    let interval: ReturnType<typeof setInterval> | undefined;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        io.disconnect();
        interval = setInterval(() => {
          setP((prev) => {
            const next = Math.min(1, prev + 0.022);
            if (next >= 1 && interval) clearInterval(interval);
            return next;
          });
        }, 28);
      },
      { threshold: 0.2 },
    );
    io.observe(target);
    return () => {
      io.disconnect();
      if (interval) clearInterval(interval);
    };
  }, []);

  const ez = 1 - Math.pow(1 - p, 3);
  const cells = [
    { value: String(Math.round(500 * ez)), label: "companies qualified" },
    { value: Math.round(3214 * ez).toLocaleString("en-US"), label: "fields verified, with provenance" },
    { value: String(Math.round(27 * ez)), label: "public sources — free routes first" },
    { value: "€0", label: `spent — ${Math.round(89 * ez)}% coverage, gap reported`, accent: true },
  ];

  return (
    <div
      data-reveal="3"
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit,minmax(min(220px,100%),1fr))",
        borderTop: "2px solid #201e1d",
        borderBottom: "2px solid #201e1d",
        maxWidth: 1080,
        margin: "0 0 56px",
      }}
    >
      {cells.map((c, i) => (
        <div
          key={c.label}
          style={{
            padding:
              i === 0
                ? "26px 28px 26px 0"
                : i === cells.length - 1
                  ? "26px 0 26px 28px"
                  : "26px 28px",
            borderRight: i < cells.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
          }}
        >
          <div
            style={{
              fontSize: "clamp(44px,4.5vw,64px)",
              fontWeight: 800,
              letterSpacing: "-0.02em",
              lineHeight: 1,
              ...(c.accent ? { color: "#ec3013" } : null),
            }}
          >
            {c.value}
          </div>
          <div style={{ fontSize: 14, color: "rgba(32,30,29,0.62)", marginTop: 10 }}>{c.label}</div>
        </div>
      ))}
    </div>
  );
}
