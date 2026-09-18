"use client";

import Link from "next/link";
import { useEffect } from "react";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";
import { ACCENT, ink } from "@/lib/tokens";

/**
 * Route-level error boundary. Catches a render or data failure anywhere under
 * the root layout, so a malfunction shows the site's own page — with a way
 * forward — instead of a blank screen.
 */
export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Replace with the error reporter once one is wired up; until then the
    // console is the only record, and the digest is what correlates with the
    // server-side log on Vercel.
    console.error("Unhandled error", error);
  }, [error]);

  return (
    <Section
      label="Something went wrong"
      rule={false}
      padding="clamp(56px,8vw,96px) clamp(20px,4.5vw,32px) clamp(64px,8vw,100px)"
    >
      <div
        style={{
          fontSize: 14,
          fontWeight: 800,
          letterSpacing: "0.16em",
          textTransform: "uppercase",
          color: ACCENT,
          margin: "0 0 24px",
        }}
      >
        Something went wrong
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
        <span style={{ display: "block" }}>This page failed to load.</span>
        <span style={{ display: "block" }}>That one is on us.</span>
      </h1>
      <p
        style={{
          fontSize: 19,
          lineHeight: 1.55,
          margin: "0 0 40px",
          maxWidth: 560,
          color: ink(0.75),
        }}
      >
        Trying again usually clears it. If it keeps happening, tell us what you were doing and we
        will look.
      </p>
      <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
        <button
          type="button"
          onClick={reset}
          className="btn btn-accent"
          style={{ fontSize: 16, padding: "14px 26px" }}
        >
          Try again
        </button>
        <Link
          href={routes.home}
          className="btn btn-outline"
          style={{ fontSize: 16, padding: "14px 26px" }}
        >
          Back to the home page
        </Link>
      </div>
      {error.digest && (
        <div
          style={{
            marginTop: 32,
            fontFamily: "var(--font-mono)",
            fontSize: 13,
            color: ink(0.5),
          }}
        >
          reference {error.digest}
        </div>
      )}
    </Section>
  );
}
