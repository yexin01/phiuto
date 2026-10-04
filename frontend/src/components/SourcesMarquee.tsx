import { MARQUEE_SOURCES } from "@/lib/content";
import { DEEP_SEAGLASS, SEAGLASS, ink } from "@/lib/tokens";

/**
 * The checker's index under the hero: one refined strip that displays
 * where the checking is conducted across public data streams.
 */
export function SourcesMarquee() {
  return (
    <div
      style={{
        borderTop: `1px solid ${ink(0.08)}`,
        borderBottom: `1px solid ${ink(0.08)}`,
        background: "rgba(251, 251, 249, 0.5)",
      }}
    >
      <div
        style={{
          maxWidth: "var(--page-max)",
          margin: "0 auto",
          padding: "16px var(--page-pad)",
          display: "flex",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "10px 18px",
        }}
      >
        <span
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "13px",
            fontWeight: 650,
            letterSpacing: "0.04em",
            textTransform: "uppercase",
            color: DEEP_SEAGLASS,
          }}
        >
          Public Sources Verified:
        </span>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 8px" }}>
          {MARQUEE_SOURCES.map((source) => (
            <span
              key={source}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                padding: "3px 10px",
                borderRadius: 9999,
                fontSize: 12.5,
                fontFamily: "var(--font-sans)",
                fontWeight: 500,
                color: "var(--color-ink-2)",
                background: "rgba(216, 240, 236, 0.4)",
                border: "1px solid rgba(58, 136, 120, 0.16)",
              }}
            >
              <span
                style={{
                  width: 5,
                  height: 5,
                  borderRadius: "50%",
                  background: SEAGLASS,
                  display: "inline-block",
                }}
              />
              {source}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
