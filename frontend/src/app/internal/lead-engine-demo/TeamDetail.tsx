"use client";

import { GRAPHITE, INK, INK_2 } from "@/lib/tokens";

import { FLEET } from "./data";
import { CAPS, DIVIDER, HAIRLINE } from "./ui";

/**
 * The expanded "Meet the whole team" view: the six functions as a ruled
 * roster, one row each. A row reads left to right: the function and its
 * headcount, the roles inside it set with dot leaders like a contents page,
 * then the tools it may use and the one rule it keeps, quoted as its own
 * claim. Rows wrap on their own at narrow widths; nothing forces a minimum
 * wider than the phone.
 */
export function TeamDetail({ onClose }: { onClose: () => void }) {
  const total = FLEET.reduce((s, f) => s + f.n, 0);

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-end", gap: "20px 32px", flexWrap: "wrap", marginBottom: "clamp(28px, 3.4vw, 44px)" }}>
        <h2
          style={{
            flex: "1 1 420px",
            minWidth: 0,
            fontSize: "clamp(28px, 3vw, 42px)",
            fontWeight: 540,
            lineHeight: 1.08,
            letterSpacing: "-0.022em",
            margin: 0,
            maxWidth: "30ch",
          }}
        >
          In this preview, a hundred sample agents in six functions, each with a speciality, its tools and one rule.
        </h2>
        <button type="button" className="btn btn-outline" onClick={onClose}>
          Back to work
        </button>
      </div>

      <ol aria-label="The fleet" style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${DIVIDER}` }}>
        {FLEET.map((f) => (
          <li
            key={f.key}
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "18px clamp(24px, 4vw, 56px)",
              padding: "clamp(20px, 2.4vw, 28px) 0",
              borderBottom: `1px solid ${HAIRLINE}`,
            }}
          >
            <div style={{ flex: "1 1 220px", minWidth: 0 }}>
              <h3 style={{ fontSize: 22, fontWeight: 540, lineHeight: 1.15, letterSpacing: "-0.012em", margin: "0 0 4px" }}>{f.title}</h3>
              <div style={{ fontSize: 13.5, fontWeight: 550, color: GRAPHITE, fontVariantNumeric: "tabular-nums", marginBottom: 10 }}>
                {f.n} agents
              </div>
              <p style={{ fontSize: 15, lineHeight: 1.55, color: INK_2, margin: 0, maxWidth: "34ch" }}>{f.blurb}</p>
            </div>

            <div style={{ flex: "1 1 240px", minWidth: 0 }}>
              <div style={{ ...CAPS, marginBottom: 6 }}>Roles</div>
              <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
                {f.roles.map((r) => (
                  <li key={r.role} style={{ display: "flex", alignItems: "baseline", gap: 8, fontSize: 14.5, lineHeight: 1.9 }}>
                    <span style={{ minWidth: 0 }}>{r.role}</span>
                    <span aria-hidden="true" style={{ flex: 1, minWidth: 16, borderBottom: `1px dotted ${DIVIDER}`, transform: "translateY(-4px)" }} />
                    <span style={{ fontVariantNumeric: "tabular-nums", fontWeight: 550 }}>{r.n}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div style={{ flex: "1.3 1 260px", minWidth: 0 }}>
              <div style={{ ...CAPS, marginBottom: 6 }}>Tools it can use</div>
              <p style={{ fontSize: 14.5, lineHeight: 1.55, color: INK, margin: "0 0 14px" }}>{f.tools.join(", ")}</p>
              <div style={{ ...CAPS, marginBottom: 4 }}>The rule it keeps</div>
              <p style={{ fontFamily: "var(--font-serif)", fontSize: 17, fontStyle: "italic", lineHeight: 1.5, color: INK, margin: 0 }}>
                &ldquo;{f.rule}&rdquo;
              </p>
            </div>
          </li>
        ))}
      </ol>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          gap: 16,
          padding: "12px 0 0",
          borderTop: `1px solid ${DIVIDER}`,
          marginTop: -1,
          fontSize: 14.5,
          fontWeight: 650,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <span>In all</span>
        <span>{total} agents</span>
      </div>
    </div>
  );
}
