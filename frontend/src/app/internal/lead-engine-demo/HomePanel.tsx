"use client";

import { useMemo } from "react";

import { Mark } from "@/components/Proof";

import type { Lead } from "./data";
import { buildHome } from "./growthData";
import { Illustrative } from "./ui";

/** The demo's fixed "today" (data.ts anchors every date to 9 Sep 2026, a Wednesday). */
const TODAY = "Wednesday 9 September";

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/**
 * Day two and beyond: what needs the seller today, assembled from the work
 * the fleet did overnight. The one reason to call carries the highlighter;
 * everything else is a ruled list. Only the block the demo can act on has an
 * action.
 */
export function HomePanel({ leads, onOpenConversations }: { leads: Lead[]; onOpenConversations: () => void }) {
  const home = useMemo(() => buildHome(leads), [leads]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(48px, 6vw, 80px)" }}>
      {/* Today's one thing. */}
      <div data-proof="scroll">
        <p style={{ margin: "0 0 14px", fontSize: 13.5, fontWeight: 550, color: "var(--color-graphite)" }}>{TODAY}</p>
        <h3
          style={{
            fontSize: "clamp(24px, 2.6vw, 34px)",
            fontWeight: 520,
            lineHeight: 1.14,
            letterSpacing: "-0.018em",
            margin: "0 0 16px",
            maxWidth: "26ch",
          }}
        >
          {home.heroSignal ? (
            <>
              {home.heroSubject}{" "}
              <Mark kind="signal" delay={250}>
                {home.heroSignal}
              </Mark>
              .
            </>
          ) : (
            home.heroTitle
          )}
        </h3>
        <p style={{ fontFamily: SERIF, fontSize: "var(--text-lede)", lineHeight: 1.55, color: "var(--color-ink-2)", margin: "0 0 10px", maxWidth: "60ch" }}>
          {home.heroWhy}
        </p>
        <p className="hint" style={{ margin: "0 0 26px", maxWidth: "70ch" }}>
          {home.heroSource}
        </p>
        <button type="button" className="btn btn-ink" onClick={onOpenConversations}>
          Read the drafted reply
        </button>
      </div>

      {/* The blocks, as ruled rows. */}
      <div>
        <div style={{ display: "flex", justifyContent: "flex-end", paddingBottom: 10, borderBottom: RULE }}>
          <Illustrative />
        </div>
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {home.blocks.map((b) => (
            <li
              key={b.title}
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "14px clamp(24px, 4vw, 56px)",
                padding: "22px 0",
                borderBottom: HAIR,
              }}
            >
              <div style={{ flex: "1 1 200px", maxWidth: 340, minWidth: 0 }}>
                <h4 style={{ fontFamily: SANS, fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: "0 0 6px" }}>{b.title}</h4>
                <p style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 10px", margin: 0 }}>
                  <span
                    style={{
                      fontFamily: SERIF,
                      fontSize: 30,
                      fontWeight: 480,
                      lineHeight: 1.05,
                      letterSpacing: "-0.015em",
                      fontVariantNumeric: "tabular-nums lining-nums",
                    }}
                  >
                    {b.count}
                  </span>
                  <span style={{ fontSize: 13.5, color: "var(--color-graphite)" }}>{b.sub}</span>
                </p>
                {b.go === "conversations" ? (
                  <button type="button" className="btn btn-quiet" style={{ marginTop: 6 }} onClick={onOpenConversations}>
                    {b.goLabel}
                  </button>
                ) : null}
              </div>
              <ul style={{ flex: "2 1 300px", minWidth: 0, listStyle: "none", margin: 0, padding: 0 }}>
                {b.items.map((it, i) => (
                  <li
                    key={i}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "minmax(0, auto) minmax(0, 1fr) auto",
                      gap: 14,
                      alignItems: "baseline",
                      padding: "9px 0",
                      borderTop: i === 0 ? 0 : HAIR,
                    }}
                  >
                    <span style={{ fontSize: 14.5, fontWeight: 550, whiteSpace: "nowrap" }}>{it.a}</span>
                    <span style={{ minWidth: 0, fontSize: 13.5, color: "var(--color-ink-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {it.b}
                    </span>
                    <span
                      style={{
                        fontSize: 13.5,
                        fontWeight: it.c === "Risk" ? 650 : 400,
                        color: it.c === "Risk" ? "var(--color-cut)" : "var(--color-text)",
                        fontVariantNumeric: "tabular-nums",
                        textAlign: "right",
                      }}
                    >
                      {it.c}
                    </span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </div>

      {/* The night shift. */}
      <div>
        <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 14px", paddingBottom: 12, borderBottom: RULE }}>
          <h3 style={{ fontFamily: SANS, fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: 0 }}>What the fleet did while you slept</h3>
          <span style={{ fontSize: 13.5, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>23:00 to 07:00</span>
          <span style={{ marginLeft: "auto" }}>
            <Illustrative />
          </span>
        </div>
        <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {home.night.map((n) => (
            <li
              key={n.agent + n.at}
              style={{
                display: "grid",
                gridTemplateColumns: "3.4rem minmax(0, 1fr)",
                gap: "2px 14px",
                alignItems: "baseline",
                padding: "11px 0",
                borderBottom: HAIR,
              }}
            >
              <span style={{ fontSize: 13.5, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>{n.at}</span>
              <span style={{ minWidth: 0, display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "0 12px" }}>
                <span style={{ fontSize: 14, fontWeight: 650, flex: "0 0 min(14rem, 100%)" }}>{n.agent}</span>
                <span style={{ fontSize: 14, color: "var(--color-ink-2)", flex: "1 1 16rem", minWidth: 0 }}>{n.text}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
