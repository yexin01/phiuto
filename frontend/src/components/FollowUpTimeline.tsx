"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";

type Entry = {
  when: string;
  what: string;
  /** The turn — what every other product in this category does here instead. */
  instead?: string;
  tone: "ink" | "mute" | "accent";
};

/**
 * One list, over six months. The first three entries are where a sequencer
 * stops; the rest is the product. Written as events rather than features
 * because the claim is temporal — nothing here is visible in a demo, only in
 * a calendar.
 */
const ENTRIES: Entry[] = [
  {
    when: "Week 1",
    what: "First touch goes out, paced to 40 a day. You approved every one of them. No tracking pixel.",
    tone: "ink",
  },
  {
    when: "Week 2",
    what: "“Not now — ask me after budget in January.” Scheduled for 14 January, with the thread attached.",
    instead: "elsewhere: marked closed-lost, and forgotten",
    tone: "accent",
  },
  {
    when: "Week 6",
    what: "112 people have not replied. Nothing is dropped and nothing is re-sent. The brief keeps running on them.",
    instead: "elsewhere: sequence complete",
    tone: "mute",
  },
  {
    when: "Week 11",
    what: "Northgate posts for an operations manager. The brief catches it and the account comes back with the posting linked.",
    tone: "accent",
  },
  {
    when: "Week 14",
    what: "Two companies you have never seen enter the brief. You did not re-run anything — a brief is a standing monitor, not a query.",
    tone: "ink",
  },
  {
    when: "Week 19",
    what: "Maya Ortiz is now VP Operations at Cedar Dental Group. She returns to the top of your queue with week 2’s thread attached.",
    instead: "elsewhere: a bounce, six weeks later",
    tone: "accent",
  },
];

/**
 * The timeline, lit progressively as the reader scrolls its section — the
 * same scroll mapping the loop diagram uses, so the two read as one system.
 */
export function FollowUpTimeline() {
  const [lit, setLit] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const section = document.getElementById("monitor");
      if (!section) return;
      const r = section.getBoundingClientRect();
      const prog = Math.min(
        1,
        Math.max(0, (innerHeight * 0.78 - r.top) / Math.max(1, r.height * 0.8)),
      );
      setLit(Math.round(prog * ENTRIES.length));
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div data-reveal="0" style={{ maxWidth: 1080, margin: "48px 0 0" }}>
      {ENTRIES.map((e, i) => {
        const on = i < lit;
        const accent = e.tone === "accent";
        return (
          <div
            key={e.when}
            data-stack-sm
            style={{
              display: "grid",
              gridTemplateColumns: "120px 1fr",
              gap: 24,
              alignItems: "baseline",
              padding: "20px 22px 20px 0",
              borderTop: i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
              ...(i === ENTRIES.length - 1
                ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                : null),
              background: on && accent ? "#fff2ef" : undefined,
              opacity: on ? 1 : 0.45,
              transition: "background 0.4s, opacity 0.4s",
            }}
          >
            <span
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: accent ? ACCENT : "rgba(32,30,29,0.5)",
              }}
            >
              {e.when}
            </span>
            <span>
              <span
                style={{
                  display: "block",
                  fontSize: 17.5,
                  lineHeight: 1.5,
                  color: e.tone === "mute" ? "rgba(32,30,29,0.62)" : INK,
                  fontWeight: accent ? 600 : 400,
                }}
              >
                {e.what}
              </span>
              {e.instead && (
                <span
                  style={{
                    display: "block",
                    fontFamily: "var(--font-mono)",
                    fontSize: 13,
                    color: "#ae1800",
                    margin: "8px 0 0",
                  }}
                >
                  {e.instead}
                </span>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}
