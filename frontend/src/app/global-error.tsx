"use client";

import type { CSSProperties } from "react";
import { PhiutoMark } from "@/components/PhiutoMark";
import { BG, CUT, INK, INK_2, ink } from "@/lib/tokens";

/**
 * Last resort: an error thrown by the root layout itself, before the nav,
 * footer or stylesheet exist. It renders its own <html> and <body>, and
 * neither globals.css nor next/font applies here, so every value is inline:
 * colours from lib/tokens.ts, the role scale copied from globals.css, and the
 * two faces named by family with a fallback (Literata sets the claim, the
 * grotesk is the checker). Only a component with no stylesheet dependency,
 * the mark, is shared.
 *
 * The composition is the error page's in miniature: the slug line, the
 * claim, a hairline, the checker's margin with a red stamp and the reference.
 */

const SERIF = "Literata, Georgia, serif";
const SANS = "'Schibsted Grotesk', system-ui, sans-serif";
const MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace";
const HAIRLINE = `1px solid ${ink(0.12)}`;
const PAD = "clamp(20px, 4.5vw, 40px)";

/** `.stamp` from globals.css, restated inline: an artifact, so stamp capitals. */
const STAMP: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  padding: "7px 12px 6px",
  border: `2px solid ${CUT}`,
  borderRadius: 4,
  boxShadow: `inset 0 0 0 2px ${BG}, inset 0 0 0 3px ${CUT}`,
  color: CUT,
  fontFamily: SANS,
  fontSize: 11.5,
  fontWeight: 800,
  letterSpacing: "0.1em",
  textTransform: "uppercase",
  lineHeight: 1.15,
  transform: "rotate(-4deg)",
  opacity: 0.92,
  userSelect: "none",
};

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          background: BG,
          color: INK,
          fontFamily: SANS,
          fontSize: 16,
          lineHeight: 1.55,
          WebkitFontSmoothing: "antialiased",
        }}
      >
        <title>Something went wrong — Phiuto</title>

        {/* The slug line: the wordmark only. No navigation here; the root
            layout is what failed, so the one way forward is to try again. */}
        <header style={{ borderBottom: `1px solid ${ink(0.1)}` }}>
          <div
            style={{
              maxWidth: 1320,
              height: 64,
              margin: "0 auto",
              padding: `0 ${PAD}`,
              display: "flex",
              alignItems: "center",
            }}
          >
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <PhiutoMark size={32} />
              <span
                style={{
                  fontFamily: SERIF,
                  fontSize: 21,
                  fontWeight: 620,
                  letterSpacing: "-0.012em",
                  lineHeight: 1,
                  transform: "translateY(1px)",
                }}
              >
                Phiuto
              </span>
            </div>
          </div>
        </header>

        <main
          style={{
            maxWidth: 1320,
            margin: "0 auto",
            padding: `clamp(40px, 6vw, 88px) ${PAD} clamp(88px, 10vw, 144px)`,
          }}
        >
          <h1
            style={{
              fontFamily: SERIF,
              fontSize: "clamp(38px, 4.6vw, 62px)",
              fontWeight: 540,
              lineHeight: 1.02,
              letterSpacing: "-0.028em",
              textWrap: "balance",
              margin: "0 0 clamp(28px, 3.2vw, 48px)",
            }}
          >
            The site failed to load.
          </h1>

          {/* The galley in miniature: the text column and the checker's
              margin, each ruled at the head, stacking when the width runs out. */}
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: "32px clamp(28px, 3.4vw, 56px)" }}>
            <div style={{ flex: "1 1 440px", minWidth: 0, borderTop: HAIRLINE, paddingTop: 22 }}>
              <p
                style={{
                  fontFamily: SERIF,
                  fontSize: "clamp(19px, 1.5vw, 22px)",
                  lineHeight: 1.55,
                  color: INK_2,
                  margin: "0 0 clamp(28px, 3vw, 40px)",
                }}
              >
                Reloading usually clears it.
              </p>
              <button
                type="button"
                onClick={reset}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  minHeight: 50,
                  padding: "0 26px",
                  background: INK,
                  color: BG,
                  border: "none",
                  borderRadius: 2,
                  cursor: "pointer",
                  fontFamily: SANS,
                  fontSize: 16,
                  fontWeight: 650,
                  letterSpacing: "-0.005em",
                  lineHeight: 1,
                }}
              >
                Try again
              </button>
            </div>

            <div
              style={{
                flex: "0 1 300px",
                minWidth: 0,
                borderTop: HAIRLINE,
                paddingTop: 22,
                display: "flex",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: 18,
              }}
            >
              <span aria-hidden="true" style={STAMP}>
                Failed
              </span>
              {error.digest ? (
                <p style={{ margin: 0, fontFamily: SANS, fontSize: 13.5, lineHeight: 1.45, color: INK_2 }}>
                  <span style={{ fontWeight: 650, color: CUT }}>Error reference.</span>
                  <code
                    style={{
                      display: "block",
                      marginTop: 2,
                      fontFamily: MONO,
                      fontSize: 12.5,
                      lineHeight: 1.5,
                      overflowWrap: "anywhere",
                    }}
                  >
                    {error.digest}
                  </code>
                </p>
              ) : null}
            </div>
          </div>
        </main>
      </body>
    </html>
  );
}
