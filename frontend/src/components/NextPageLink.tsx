import Link from "next/link";

/**
 * The full-width "Continue →" bar that closes every page and hands the
 * reader to the next one in the narrative order.
 */
export function NextPageLink({ href, label }: { href: string; label: string }) {
  return (
    <Link
      href={href}
      aria-label="Next page"
      className="next-page"
      style={{
        display: "block",
        fontFamily: "var(--font-heading)",
        color: "#201e1d",
        textDecoration: "none",
        borderTop: "2px solid rgba(32,30,29,0.4)",
        background: "#f3f2f2",
      }}
    >
      <div
        style={{
          maxWidth: 1280,
          margin: "0 auto",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: 16,
          padding: "34px clamp(20px,4.5vw,32px)",
          flexWrap: "wrap",
        }}
      >
        <span
          style={{
            fontSize: 13,
            fontWeight: 800,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: "rgba(32,30,29,0.5)",
          }}
        >
          Continue
        </span>
        <span style={{ fontSize: "clamp(24px,3.2vw,40px)", fontWeight: 800, letterSpacing: "-0.015em" }}>
          {label} →
        </span>
      </div>
    </Link>
  );
}
