import type { Fact } from "@/lib/content";
import { ANCHORS, PROOF } from "@/lib/content";

const ACCENT = "#ec3013";

/**
 * A ruled band of cited figures.
 *
 * Deliberately not animated and deliberately not ours. This company has no
 * customers, so it has no first-party numbers it has earned the right to
 * publish — every figure here belongs to someone else and is attributed in
 * the cell it sits in. The attribution line is not fine print; it is the
 * argument.
 */
function FactBand({ facts, accentLast = false }: { facts: Fact[]; accentLast?: boolean }) {
  return (
    <div
      data-reveal="3"
      style={{
        display: "grid",
        gridTemplateColumns: `repeat(auto-fit,minmax(min(260px,100%),1fr))`,
        borderTop: "2px solid #201e1d",
        borderBottom: "2px solid #201e1d",
        maxWidth: 1080,
      }}
    >
      {facts.map((f, i) => {
        const accent = accentLast && i === facts.length - 1;
        return (
          <div
            key={f.value}
            style={{
              padding:
                i === 0
                  ? "26px 28px 26px 0"
                  : i === facts.length - 1
                    ? "26px 0 26px 28px"
                    : "26px 28px",
              borderRight: i < facts.length - 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
            }}
          >
            <div
              style={{
                fontSize: "clamp(30px,3.4vw,44px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1.05,
                ...(accent ? { color: ACCENT } : null),
              }}
            >
              {f.value}
            </div>
            <div
              style={{
                fontSize: 15,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.72)",
                margin: "12px 0 0",
              }}
            >
              {f.meaning}
            </div>
            <div
              style={{
                fontSize: 12.5,
                fontWeight: 700,
                letterSpacing: "0.06em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.45)",
                margin: "12px 0 0",
              }}
            >
              {f.source}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** The three numbers the whole argument rests on. */
export function ProofNumbers() {
  return <FactBand facts={PROOF} />;
}

/** What durable follow-up costs today, and the installed base it demands. */
export function PriceAnchors() {
  return <FactBand facts={ANCHORS} accentLast />;
}
