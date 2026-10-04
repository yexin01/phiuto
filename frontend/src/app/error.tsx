"use client";

import Link from "next/link";
import { useEffect, type CSSProperties } from "react";
import { Galley, Stamp } from "@/components/Proof";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";

/**
 * The digest, as the checker's note: the verdict in red pencil, then the
 * identifier itself in mono, because it is one. Rendered twice, as the proof
 * primitives are: floated into the margin at 1024px and up (hidden from
 * assistive tech there), and as a visible endnote below that (read by
 * assistive tech at every width).
 */
function DigestNote({ digest }: { digest: string }) {
  return (
    <>
      <span className="note-n" />
      <span>
        <span className="note-verdict">Error reference.</span>
        <code
          style={{
            display: "block",
            marginTop: 2,
            fontFamily: "var(--font-mono)",
            fontSize: 12.5,
            lineHeight: 1.5,
            color: "var(--color-ink-2)",
            overflowWrap: "anywhere",
          }}
        >
          {digest}
        </code>
      </span>
    </>
  );
}

/**
 * Route-level error boundary. Catches a render or data failure anywhere under
 * the root layout, so a malfunction shows the site's own page, with a way
 * forward, instead of a blank screen. Set as a proof that did not make it
 * through: stamped in red, the reference in the margin.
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

  const digest = error.digest;

  return (
    <Section
      label="Something went wrong"
      rule={false}
      padding="clamp(40px, 6vw, 88px) var(--page-pad) clamp(88px, 10vw, 144px)"
    >
      <h1
        style={{
          fontSize: "var(--text-h1)",
          fontWeight: 540,
          lineHeight: 1.02,
          letterSpacing: "-0.028em",
          margin: "0 0 clamp(28px, 3.2vw, 48px)",
        }}
      >
        <span style={{ display: "block" }}>This page failed to load.</span>
        <span style={{ display: "block" }}>That one is on us.</span>
      </h1>

      <Galley play="play">
        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "var(--text-lede)",
            lineHeight: 1.55,
            color: "var(--color-ink-2)",
            margin: 0,
            paddingTop: 22,
            borderTop: "1px solid var(--color-hairline)",
          }}
        >
          {/* Stamped in its top corner, as every proof is; the reference beneath. */}
          <span className="sidenote sidenote--plain" aria-hidden="true">
            <Stamp kind="cut" delay={620} rotate={-4}>
              Failed
            </Stamp>
          </span>
          {digest ? (
            <span
              className="sidenote note mk-note"
              data-kind="cut"
              aria-hidden="true"
              style={{ "--mk-delay": "240ms" } as CSSProperties}
            >
              <DigestNote digest={digest} />
            </span>
          ) : null}
          Trying again usually clears it. If it keeps happening, tell us what you were doing and we
          will look.
        </p>

        {digest ? (
          <ol className="proof-endnotes" aria-label="Error reference">
            <li className="note" data-kind="cut">
              <DigestNote digest={digest} />
            </li>
          </ol>
        ) : null}

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "12px 24px",
            flexWrap: "wrap",
            marginTop: "clamp(28px, 3vw, 40px)",
          }}
        >
          <button
            type="button"
            onClick={reset}
            className="btn btn-ink"
            style={{ minHeight: 50, padding: "0 26px", fontSize: 16 }}
          >
            Try again
          </button>
          <Link href={routes.home} className="btn btn-quiet" style={{ fontSize: 16 }}>
            Back to the home page
          </Link>
        </div>
      </Galley>
    </Section>
  );
}
