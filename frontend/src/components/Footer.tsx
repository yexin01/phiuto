import Link from "next/link";
import { Wordmark } from "./Logo";
import { footerColumns } from "@/lib/site";
import { BG, INK, ink } from "@/lib/tokens";

/** 44px tall hit area; the column's gap is gone so the list is no taller than its targets need. */
const LINK_STYLE = { fontSize: 15, display: "inline-flex", alignItems: "center", minHeight: 44, minWidth: 44 } as const;

/**
 * The colophon: the tagline set as the last line of the galley, the site's
 * links, and the imprint — who set it, where, in what.
 */
export function Footer() {
  return (
    <div style={{ color: INK, background: BG, borderTop: `1px solid ${ink(0.12)}` }}>
      <div style={{ maxWidth: "var(--page-max)", margin: "0 auto", padding: "clamp(64px,8vw,104px) var(--page-pad) 28px" }}>
        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(26px, 3vw, 40px)",
            fontWeight: 480,
            lineHeight: 1.18,
            letterSpacing: "-0.015em",
            maxWidth: "22ch",
            margin: "0 0 clamp(48px, 6vw, 80px)",
            textWrap: "balance",
          }}
        >
          You focus on the conversation. We focus on finding the right people to have it with.
        </p>

        <div
          data-foot-cols
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1.4fr) repeat(3, minmax(0, 1fr))",
            gap: "36px 40px",
            alignItems: "start",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 14, alignItems: "flex-start" }}>
            <Wordmark />
            <p style={{ fontSize: 15, lineHeight: 1.55, color: "var(--color-ink-2)", margin: 0, maxWidth: "34ch" }}>
              Goal-driven lead generation for sales teams: the company, the role to reach, the
              reason to call, and the evidence behind them.
            </p>
          </div>

          {footerColumns.map((col) => (
            <nav
              key={col.title}
              aria-label={col.title}
              style={{ display: "flex", flexDirection: "column", gap: 0, alignItems: "flex-start" }}
            >
              <span style={{ fontSize: 13, fontWeight: 650, color: "var(--color-graphite)", marginBottom: 2 }}>
                {col.title}
              </span>
              {col.links.map((link) =>
                link.external ? (
                  <a
                    key={link.label}
                    href={link.href}
                    target="_blank"
                    rel="noopener"
                    className="link-accent-hover"
                    style={LINK_STYLE}
                  >
                    {link.label}
                  </a>
                ) : (
                  <Link key={link.label} href={link.href} className="link-accent-hover" style={LINK_STYLE}>
                    {link.label}
                  </Link>
                ),
              )}
            </nav>
          ))}
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            flexWrap: "wrap",
            gap: "8px 24px",
            marginTop: "clamp(48px, 6vw, 72px)",
            paddingTop: 18,
            borderTop: `1px solid ${ink(0.1)}`,
            fontSize: 13.5,
            color: "var(--color-graphite)",
          }}
        >
          <span>© 2026 Phiuto. Stockholm, Sweden. Pre-seed.</span>
          <span>Set in Literata and Schibsted Grotesk.</span>
        </div>
      </div>
    </div>
  );
}
