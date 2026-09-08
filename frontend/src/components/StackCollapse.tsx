"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";

/**
 * The stack a person running outbound alone actually has open, and what each
 * one is nominally for. The point of the list is recognition, not accusation —
 * nobody chose this, it accumulated.
 */
const STACK = [
  { tool: "A list tool", job: "to find companies", gap: "its addresses bounce", replaced: true },
  { tool: "An email finder", job: "to fix that", gap: "so do some of its", replaced: true },
  { tool: "A verifier", job: "to catch the rest", gap: "it cannot see catch-alls", replaced: true },
  {
    tool: "A spreadsheet",
    job: "where it all really lives",
    gap: "and where it goes to die",
    replaced: true,
  },
  {
    tool: "A sequencer",
    job: "to actually send",
    gap: "keep it — we hand the list to it",
    replaced: false,
  },
  {
    tool: "A CRM",
    job: "to remember what happened",
    gap: "keep it — we write into it",
    replaced: false,
  },
];

/** What we take over, and what we deliberately do not. */
const SPLIT = [
  {
    side: "ours",
    label: "Find · verify · keep true",
    note: "the list tool, the finder, the verifier and the spreadsheet collapse into one object that stays true",
  },
  {
    side: "yours",
    label: "Send · store",
    note: "your sequencer and your CRM stay exactly where they are — we wire into them",
  },
];

/**
 * The stack, folding. Each row dims and strikes through as the reader scrolls,
 * then the replacement lands — deliberately not a claim to replace all six,
 * because the honest offer is that three of them go and the rest get wired.
 */
export function StackCollapse() {
  const [lit, setLit] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const section = document.getElementById("stack");
      if (!section) return;
      const r = section.getBoundingClientRect();
      const prog = Math.min(
        1,
        Math.max(0, (innerHeight * 0.8 - r.top) / Math.max(1, r.height * 0.72)),
      );
      setLit(Math.round(prog * (STACK.length + 1)));
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div data-reveal="0" style={{ maxWidth: 1080 }}>
      <div
        style={{
          fontSize: 13,
          fontWeight: 800,
          letterSpacing: "0.14em",
          textTransform: "uppercase",
          color: "rgba(32,30,29,0.5)",
          margin: "0 0 4px",
        }}
      >
        Open right now
      </div>

      {STACK.map((s, i) => {
        const off = i < lit && s.replaced;
        return (
          <div
            key={s.tool}
            data-stack-sm
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(160px,240px) minmax(160px,1fr) 1fr",
              gap: 24,
              alignItems: "baseline",
              padding: "16px 0",
              borderTop: i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
              ...(i === STACK.length - 1
                ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                : null),
              opacity: off ? 0.4 : 1,
              transition: "opacity 0.45s",
            }}
          >
            <span
              style={{
                fontSize: 18,
                fontWeight: 800,
                textDecorationLine: off ? "line-through" : "none",
                textDecorationColor: ACCENT,
                textDecorationThickness: 2,
              }}
            >
              {s.tool}
            </span>
            <span style={{ fontSize: 16.5, color: "rgba(32,30,29,0.72)" }}>{s.job}</span>
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 13.5,
                color: s.replaced ? DEEP : "rgba(32,30,29,0.55)",
              }}
            >
              — {s.gap}
            </span>
          </div>
        );
      })}

      <p
        style={{
          fontSize: 22,
          fontWeight: 800,
          letterSpacing: "-0.01em",
          lineHeight: 1.35,
          margin: "32px 0 0",
          maxWidth: 940,
        }}
      >
        Six logins, six bills, and one shared blind spot:{" "}
        <span style={{ color: ACCENT }}>
          when someone changes job, every one of them is wrong at once
        </span>{" "}
        — and not one of them tells you.
      </p>

      {/* what we take, and what we deliberately leave */}
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: 0,
          margin: "48px 0 0",
          opacity: lit > STACK.length ? 1 : 0.5,
          transition: "opacity 0.5s",
        }}
      >
        {SPLIT.map((p) => {
          const ours = p.side === "ours";
          return (
            <div
              key={p.label}
              style={{
                border: ours ? `2px solid ${ACCENT}` : "1px solid rgba(32,30,29,0.4)",
                background: ours ? "#fff2ef" : undefined,
                padding: "26px 28px",
              }}
            >
              <div
                style={{
                  fontSize: 12,
                  fontWeight: 800,
                  letterSpacing: "0.14em",
                  textTransform: "uppercase",
                  color: ours ? ACCENT : "rgba(32,30,29,0.5)",
                  margin: "0 0 12px",
                }}
              >
                {ours ? "These four collapse into one" : "These two stay yours"}
              </div>
              <div
                style={{
                  fontSize: "clamp(22px,2.4vw,30px)",
                  fontWeight: 800,
                  letterSpacing: "-0.015em",
                  lineHeight: 1.15,
                  color: ours ? INK : "rgba(32,30,29,0.62)",
                }}
              >
                {p.label}
              </div>
              <p
                style={{
                  fontSize: 15.5,
                  lineHeight: 1.5,
                  color: "rgba(32,30,29,0.7)",
                  margin: "12px 0 0",
                }}
              >
                {p.note}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
