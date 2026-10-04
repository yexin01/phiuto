import Link from "next/link";

import { GRAPHITE, INK, ink } from "@/lib/tokens";

/**
 * The strip that closes a page and hands the reader to the next one in the
 * narrative order: a hairline, a small lead-in in the checker's voice, and
 * the next page's name set large in Literata beside it, the way a galley
 * names what follows. The whole strip is the link, so its accessible name is
 * the visible text; the paper warms under the pointer (`.next-page`).
 */
export function NextPageLink({ href, label }: { href: string; label: string }) {
  return (
    <Link
      href={href}
      className="next-page"
      style={{
        display: "block",
        color: INK,
        textDecoration: "none",
        borderTop: `1px solid ${ink(0.12)}`,
      }}
    >
      <span
        style={{
          display: "flex",
          alignItems: "baseline",
          flexWrap: "wrap",
          gap: "6px 20px",
          maxWidth: "var(--page-max)",
          margin: "0 auto",
          padding: "clamp(30px, 4vw, 48px) var(--page-pad)",
        }}
      >
        <span
          style={{
            fontFamily: "var(--font-sans)",
            fontSize: "var(--text-ui)",
            fontWeight: 550,
            color: GRAPHITE,
          }}
        >
          Next page
        </span>
        <span
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(30px, 3.6vw, 48px)",
            fontWeight: 520,
            lineHeight: 1.1,
            letterSpacing: "-0.022em",
            textDecoration: "underline",
            textDecorationColor: ink(0.28),
            textDecorationThickness: 1,
            textUnderlineOffset: "0.14em",
          }}
        >
          {label}
        </span>
      </span>
    </Link>
  );
}
