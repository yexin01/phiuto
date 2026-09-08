import { MARQUEE_SOURCES } from "@/lib/content";

/** The scrolling copy ends on a separator, so the loop seam reads as one list. */
const LOOP = `${MARQUEE_SOURCES.join(" · ")} ·`;
/** The still copy is a sentence, not a loop, so it ends on the last source. */
const STILL = MARQUEE_SOURCES.join(" · ");

const type: React.CSSProperties = {
  fontSize: 15,
  fontWeight: 600,
  letterSpacing: "0.06em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.6)",
};

const itemStyle: React.CSSProperties = { ...type, paddingRight: 48 };

/**
 * The band of sources under the hero. Two identical runs slide by half their
 * combined width, so the loop is seamless; hovering or touching pauses it.
 *
 * The prototype ships two mutually exclusive markups for this band — a
 * scrolling one and a still one — and the still version is not the scrolling
 * version stopped. It is a single wrapping copy, because a `white-space:nowrap`
 * track frozen at translateX(0) inside `overflow:hidden` would cut six of the
 * nine sources off the right edge of a phone. Both are rendered here and
 * globals.css picks one on `prefers-reduced-motion`; the hidden branch is
 * `display:none`, so the list is announced exactly once.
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
        <span style={itemStyle}>{LOOP}</span>
        <span style={itemStyle} aria-hidden="true">
          {LOOP}
        </span>
      </div>
      <div className="marquee-static" style={type}>
        {STILL}
      </div>
    </div>
  );
}
