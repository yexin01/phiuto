"use client";

import { ACCENT, BG, INK, ink } from "@/lib/tokens";

/**
 * Last resort: an error thrown by the root layout itself, before the nav,
 * footer or stylesheet exist. It must render its own <html> and <body> and
 * cannot rely on anything from the app, so the styling here is deliberately
 * self-contained rather than shared with the design system.
 */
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
          fontFamily: "Archivo, system-ui, sans-serif",
        }}
      >
        <main style={{ maxWidth: 1280, margin: "0 auto", padding: "96px clamp(20px,4.5vw,32px)" }}>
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
            }}
          >
            The site failed to load.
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
            Reloading usually clears it.
          </p>
          <button
            type="button"
            onClick={reset}
            style={{
              background: ACCENT,
              color: BG,
              border: "none",
              cursor: "pointer",
              fontFamily: "inherit",
              fontWeight: 800,
              fontSize: 16,
              padding: "14px 26px",
            }}
          >
            Try again
          </button>
          {error.digest && (
            <div
              style={{
                marginTop: 32,
                fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                fontSize: 13,
                color: ink(0.5),
              }}
            >
              reference {error.digest}
            </div>
          )}
        </main>
      </body>
    </html>
  );
}
