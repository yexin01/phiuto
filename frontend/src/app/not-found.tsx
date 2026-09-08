import Link from "next/link";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";

// Next emits its own `noindex` for a not-found render, so this deliberately
// does not add a second robots tag.
export const metadata = {
  title: "Page not found",
  description: "This page does not exist. Every page the site does have is listed here.",
};

const DESTINATIONS: { label: string; href: string; gloss: string }[] = [
  { label: "Home", href: routes.home, gloss: "what Phiuto does, and a run you can watch" },
  { label: "Product", href: routes.product, gloss: "the brief, the states, and what the send engine refuses" },
  { label: "Use cases", href: routes.useCases, gloss: "the five seats, and which two we build for" },
  { label: "Company", href: routes.company, gloss: "who it is for, and where it goes" },
  { label: "Investors", href: routes.investors, gloss: "the market case, with its sources" },
  { label: "Design partners", href: routes.waitlist, gloss: "tell us who you sell to" },
];

/**
 * 404, in the house style: state the fact, then hand over the whole map.
 * Someone lands here from a stale link, so the useful thing is the list of
 * pages that do exist — not an apology.
 */
export default function NotFound() {
  return (
    <Section
      label="Page not found"
      rule={false}
      padding="clamp(56px,8vw,96px) clamp(20px,4.5vw,32px) clamp(64px,8vw,100px)"
    >
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "7fr 5fr",
          gap: 72,
          alignItems: "start",
        }}
      >
        <div>
          <div
            style={{
              fontSize: 14,
              fontWeight: 800,
              letterSpacing: "0.16em",
              textTransform: "uppercase",
              color: "#ec3013",
              margin: "0 0 24px",
            }}
          >
            Error 404
          </div>
          <h1
            style={{
              fontSize: "clamp(34px,4.5vw,54px)",
              fontWeight: 800,
              letterSpacing: "-0.02em",
              lineHeight: 1.06,
              margin: "0 0 20px",
              maxWidth: 820,
            }}
          >
            <span style={{ display: "block" }}>This page does not exist.</span>
            <span style={{ display: "block" }}>The data still does.</span>
          </h1>
          <p
            style={{
              fontSize: 19,
              lineHeight: 1.55,
              margin: "0 0 40px",
              maxWidth: 560,
              color: "rgba(32,30,29,0.75)",
            }}
          >
            Nothing is served at this address — the link is either stale or mistyped. Everything
            the site does have is listed here.
          </p>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
            <Link
              href={routes.home}
              className="btn btn-accent"
              style={{ fontSize: 16, padding: "14px 26px" }}
            >
              Back to the home page
            </Link>
            <Link
              href={routes.waitlist}
              className="btn btn-outline"
              style={{ fontSize: 16, padding: "14px 26px" }}
            >
              Become a design partner
            </Link>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column" }}>
          <div
            style={{
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: "0.12em",
              textTransform: "uppercase",
              color: "rgba(32,30,29,0.45)",
              margin: "0 0 14px",
            }}
          >
            Every page
          </div>
          {DESTINATIONS.map((d, i) => (
            <Link
              key={d.href}
              href={d.href}
              data-stack-sm
              className="row-hover"
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(120px,160px) 1fr",
                gap: 20,
                alignItems: "baseline",
                padding: "14px 0",
                textDecoration: "none",
                color: "#201e1d",
                borderTop:
                  i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                ...(i === DESTINATIONS.length - 1
                  ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                  : null),
              }}
            >
              <span style={{ fontSize: 18, fontWeight: 800 }}>{d.label}</span>
              <span style={{ fontSize: 15, color: "rgba(32,30,29,0.55)" }}>{d.gloss}</span>
            </Link>
          ))}
        </div>
      </div>
    </Section>
  );
}
