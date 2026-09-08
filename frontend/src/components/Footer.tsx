import Link from "next/link";
import { PhiutoMark } from "./PhiutoMark";
import { CONTACT_LABEL, footerColumns, LINKEDIN_URL, routes } from "@/lib/site";

const INK = "#201e1d";

/** Site footer — five link columns over a hairline and the legal line. */
export function Footer() {
  return (
    <div
      style={{
        fontFamily: "var(--font-heading)",
        color: INK,
        borderTop: "2px solid rgba(32,30,29,0.4)",
        background: "#f3f2f2",
      }}
    >
      <div
        style={{
          maxWidth: 1280,
          margin: "0 auto",
          padding: "56px clamp(20px,4.5vw,32px) 28px",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: 24,
            flexWrap: "wrap",
            margin: "0 0 44px",
          }}
        >
          <div>
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 9,
                fontSize: 20,
                fontWeight: 800,
                letterSpacing: "0.02em",
                margin: "0 0 10px",
              }}
            >
              <PhiutoMark />
              <span>PHIUTO</span>
            </div>
            <p
              style={{
                fontSize: 15,
                lineHeight: 1.55,
                color: "rgba(32,30,29,0.62)",
                margin: 0,
                maxWidth: 360,
              }}
            >
              You describe who you sell to. We go and search for the leads that fit — and keep
              searching.
            </p>
            <p
              style={{
                fontSize: 14,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.5)",
                margin: "14px 0 0",
                maxWidth: 360,
              }}
            >
              From <i>fiuto</i> — the hunting dog&rsquo;s nose for what cannot be seen.
            </p>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              className="btn btn-accent"
              style={{ fontSize: 15, padding: "12px 22px" }}
            >
              {CONTACT_LABEL}
            </a>
            <Link
              href={routes.waitlist}
              className="btn btn-outline"
              style={{ fontSize: 15, padding: "12px 22px" }}
            >
              Design partners
            </Link>
          </div>
        </div>

        <div
          data-foot-cols
          style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: "36px 40px" }}
        >
          {footerColumns.map((col) => (
            <div
              key={col.title}
              style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}
            >
              <span
                style={{
                  fontSize: 12,
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.45)",
                }}
              >
                {col.title}
              </span>
              {col.links.map((link) =>
                link.external ? (
                  <a
                    key={`${col.title}-${link.label}`}
                    href={link.href}
                    target="_blank"
                    rel="noopener"
                    className="link-accent-hover"
                    style={{ fontSize: 15, color: INK, textDecoration: "none" }}
                  >
                    {link.label}
                  </a>
                ) : (
                  <Link
                    key={`${col.title}-${link.label}`}
                    href={link.href}
                    className="link-accent-hover"
                    style={{ fontSize: 15, color: INK, textDecoration: "none" }}
                  >
                    {link.label}
                  </Link>
                ),
              )}
            </div>
          ))}
        </div>

        <div style={{ height: 1, background: "rgba(32,30,29,0.25)", margin: "44px 0 20px" }} />
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            flexWrap: "wrap",
            gap: 12,
          }}
        >
          <span style={{ fontSize: 13.5, color: "rgba(32,30,29,0.5)" }}>
            © 2026 Phiuto — sales leads, searched for you
          </span>
          <span style={{ fontSize: 13.5, color: "rgba(32,30,29,0.5)" }}>
            Stockholm, Sweden · Early stage
          </span>
        </div>
      </div>
    </div>
  );
}
