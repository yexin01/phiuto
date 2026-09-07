const SOURCES =
  "APIs · government portals · websites · registries · databases · PDFs · catalogues · financial filings · commercial providers ·";

const itemStyle: React.CSSProperties = {
  fontSize: 15,
  fontWeight: 600,
  letterSpacing: "0.06em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.6)",
  paddingRight: 48,
};

/**
 * The band of source types under the hero. Two identical runs slide by
 * half their combined width, so the loop is seamless; hovering pauses it.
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
        <span style={itemStyle}>{SOURCES}</span>
        <span style={itemStyle} aria-hidden="true">
          {SOURCES}
        </span>
      </div>
    </div>
  );
}
