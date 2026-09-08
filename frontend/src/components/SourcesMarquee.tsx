import { SOURCES } from "@/lib/content";

const LINE = `${SOURCES.join(" · ")} ·`;

const itemStyle: React.CSSProperties = {
  fontSize: 15,
  fontWeight: 600,
  letterSpacing: "0.06em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.6)",
  paddingRight: 48,
};

/**
 * The band of named sources under the hero. Two identical runs slide by half
 * their combined width, so the loop is seamless; hovering pauses it. Every
 * entry is a source we actually read, logged out — the list doubles as the
 * claim that there is no LinkedIn in it.
 */
export function SourcesMarquee() {
  return (
    <div
      style={{
        borderTop: "2px solid rgba(32,30,29,0.4)",
        borderBottom: "2px solid rgba(32,30,29,0.4)",
        overflow: "hidden",
        fontFamily: "var(--font-heading)",
      }}
    >
      <div
        className="marquee-track"
        style={{ display: "flex", whiteSpace: "nowrap", width: "max-content", padding: "14px 0" }}
      >
        <span style={itemStyle}>{LINE}</span>
        <span style={itemStyle} aria-hidden="true">
          {LINE}
        </span>
      </div>
    </div>
  );
}
