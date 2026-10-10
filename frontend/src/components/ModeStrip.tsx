import { GRAPHITE, INK, ink } from "@/lib/tokens";

/**
 * Says, in a fixed place under the header, whether the page in front of you is
 * a sample or the real thing. Sentence case and plain words: a sample must
 * never pass for a result, and a result must never be mistaken for a sample.
 */
const COPY = {
  sample: { head: "Sample data.", rest: "Everything on this page is fictional and nothing here is a live run." },
  live: { head: "Live run.", rest: "This is a real search on real public sources." },
  // the scout's front door: the same place says whether it is taking runs
  open: { head: "Open beta.", rest: "No account needed, rough edges expected." },
  closed: { head: "Opening soon.", rest: "You can see how it works below." },
} as const;

export function ModeStrip({ mode }: { mode: keyof typeof COPY }) {
  const c = COPY[mode];
  return (
    <div data-mode={mode} style={{ borderBottom: `1px solid ${ink(0.1)}` }}>
      <p
        style={{
          maxWidth: "var(--page-max)",
          margin: "0 auto",
          padding: "9px var(--page-pad)",
          fontSize: 13.5,
          lineHeight: 1.45,
          color: GRAPHITE,
        }}
      >
        <span style={{ color: INK, fontWeight: 650 }}>{c.head}</span> {c.rest}
      </p>
    </div>
  );
}
