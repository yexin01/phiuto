"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const ALERT = "#ae1800";
const COLS = "160px 1fr 70px 1.7fr";

/**
 * One list of 211 people, broken down by the state of its addresses.
 *
 * The point of the section is that "verified" is not a yes or no. A catch-all
 * MX accepts RCPT TO for every local part, so a verifier receives no rejection
 * signal and structurally cannot know whether the mailbox exists — publishing
 * that as "verified: true" is the lie the category tells. These are the states
 * the export actually carries.
 */
const ROWS: { state: string; n: number; pct: string; note: string; tone: string }[] = [
  {
    state: "valid",
    n: 148,
    pct: "70%",
    note: "the mailbox answered",
    tone: INK,
  },
  {
    state: "role_based",
    n: 27,
    pct: "13%",
    note: "info@, sales@ — a desk, not a person. Sent to separately, or not at all",
    tone: ALERT,
  },
  {
    state: "catch_all",
    n: 21,
    pct: "10%",
    note: "the domain accepts everything, so nobody can know — including us",
    tone: ALERT,
  },
  {
    state: "unknown",
    n: 15,
    pct: "7%",
    note: "we could not determine it, and we say so rather than guessing",
    tone: "rgba(32,30,29,0.5)",
  },
  {
    state: "invalid",
    n: 0,
    pct: "—",
    note: "rejected at verification — never reaches the export",
    tone: "rgba(32,30,29,0.4)",
  },
];

const TOTAL = 211;

export function ContactStates() {
  const [on, setOn] = useState(false);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setOn(true);
      return;
    }
    const target = document.getElementById("contact");
    if (!target) {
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
    io.observe(target);
    return () => io.disconnect();
  }, []);

  return (
    <div data-reveal="3" style={{ overflowX: "auto", maxWidth: 1000 }}>
      <div style={{ display: "flex", flexDirection: "column", minWidth: 720 }}>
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
          {["State", "Share of the list", " ", "What it means"].map((h, i) => (
            <span
              key={h}
              style={{
                fontSize: 13,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
                ...(i === 2 ? { textAlign: "right" as const } : null),
              }}
            >
              {h}
            </span>
          ))}
        </div>

        {ROWS.map((r, i) => (
          <div
            key={r.state}
            style={{
              display: "grid",
              gridTemplateColumns: COLS,
              gap: 24,
              alignItems: "center",
              padding: "16px 0",
              borderBottom:
                i === ROWS.length - 1
                  ? "2px solid rgba(32,30,29,0.4)"
                  : "1px solid rgba(32,30,29,0.25)",
            }}
          >
            <span
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 15,
                fontWeight: 700,
                color: r.tone,
              }}
            >
              {r.state}
            </span>
            <div style={{ height: 10, background: "rgba(32,30,29,0.12)" }}>
              <div
                style={{
                  height: 10,
                  background: r.state === "valid" ? ACCENT : "rgba(32,30,29,0.45)",
                  width: on ? `${(r.n / TOTAL) * 100}%` : "0%",
                  transition: `width 1.2s ease ${i * 0.12}s`,
                }}
              />
            </div>
            <span
              style={{
                fontSize: 16,
                textAlign: "right",
                fontWeight: r.state === "valid" ? 800 : 400,
              }}
            >
              {r.n === 0 ? r.pct : r.n}
            </span>
            <span style={{ fontSize: 15, lineHeight: 1.45, color: "rgba(32,30,29,0.72)" }}>
              {r.note}
            </span>
          </div>
        ))}

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            gap: 24,
            flexWrap: "wrap",
            padding: "18px 0 0",
          }}
        >
          <span style={{ fontSize: 18, fontWeight: 800, letterSpacing: "-0.01em" }}>
            Projected bounce <span style={{ color: ACCENT }}>2.1%</span> — computed from the mix,
            shown before you export and before you send.
          </span>
          <span style={{ fontSize: 13, color: "rgba(32,30,29,0.5)" }}>
            Illustrative list — not measured results.
          </span>
        </div>
      </div>
    </div>
  );
}
