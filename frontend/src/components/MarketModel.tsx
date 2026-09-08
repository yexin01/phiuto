"use client";

import { useEffect, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/**
 * The bottom-up model.
 *
 * Two anchors rather than one. The business population is the universe; it is
 * not a forecast, because no GTM product has ever converted a meaningful
 * fraction of it. The second anchor is what the most successful SMB GTM
 * platform ever built actually reached in twenty years — and the scenario grid
 * runs off that, not off the population. Every input is on the page so the
 * arithmetic can be argued with.
 */
const ANCHORS = [
  {
    value: "~3.9M",
    label: "The universe",
    body: "employer businesses with fewer than 50 employees, in the three B2B-selling sectors, across the US, EU-27 and the UK",
    source: "US Census SUSB 2022 · Eurostat 2022 · UK ONS BPE 2025",
  },
  {
    value: "288,706",
    label: "What actually converts",
    body: "HubSpot’s paying customers at 31 Dec 2025, +16% year on year, at $11,683 average subscription revenue per customer — after roughly twenty years and billions in sales and marketing",
    source: "HubSpot FY2025 results",
    accent: true,
  },
];

/** Accounts, expressed against the empirical ceiling rather than the population. */
const SHARES = [
  { pct: "1%", n: 2887 },
  { pct: "5%", n: 14435 },
  { pct: "10%", n: 28871 },
];

/**
 * Assumed annual revenue per account, used only to turn an account count into a
 * revenue figure. This is NOT our pricing — nothing has been priced. The band is
 * simply what comparable tools in this segment are observed to charge.
 */
const PRICES = [1200, 3000, 6000];

const fmtArr = (n: number) => {
  const m = n / 1_000_000;
  return `$${m < 100 ? m.toFixed(1) : Math.round(m)}M`;
};

export function MarketModel() {
  const [on, setOn] = useState(false);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setOn(true);
      return;
    }
    const target = document.getElementById("model");
    if (!target) {
      setOn(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setOn(true);
          io.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    io.observe(target);
    return () => io.disconnect();
  }, []);

  return (
    <div style={{ maxWidth: 1120 }}>
      {/* the two anchors */}
      <div
        data-reveal="3"
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: 0,
          borderTop: "2px solid rgba(32,30,29,0.4)",
          borderBottom: "2px solid rgba(32,30,29,0.4)",
          margin: "0 0 48px",
        }}
      >
        {ANCHORS.map((a, i) => (
          <div
            key={a.label}
            style={{
              padding: i === 0 ? "26px 30px 26px 0" : "26px 0 26px 30px",
              borderLeft: i === 1 ? "1px solid rgba(32,30,29,0.25)" : undefined,
            }}
          >
            <div
              style={{
                fontSize: "clamp(32px,3.6vw,48px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1,
                ...(a.accent ? { color: ACCENT } : null),
              }}
            >
              {a.value}
            </div>
            <div style={{ fontSize: 15.5, fontWeight: 800, margin: "14px 0 6px" }}>{a.label}</div>
            <div style={{ fontSize: 15.5, lineHeight: 1.5, color: "rgba(32,30,29,0.72)" }}>
              {a.body}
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
              {a.source}
            </div>
          </div>
        ))}
      </div>

      {/* the grid */}
      <div
        data-reveal="0"
        style={{
          fontSize: 13,
          fontWeight: 800,
          letterSpacing: "0.14em",
          textTransform: "uppercase",
          color: "rgba(32,30,29,0.55)",
          margin: "0 0 14px",
        }}
      >
        Resulting ARR — at an assumed revenue per account. We have not priced anything.
      </div>
      <div data-reveal="0" data-scroll-x tabIndex={0}>
        <div style={{ minWidth: 680 }}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1.5fr 1fr 1fr 1fr",
              gap: 20,
              padding: "0 0 12px",
              borderBottom: "2px solid rgba(32,30,29,0.4)",
            }}
          >
            <span
              style={{
                fontSize: 13,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
              }}
            >
              Accounts
            </span>
            {PRICES.map((p) => (
              <span
                key={p}
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  letterSpacing: "0.12em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.55)",
                  textAlign: "right",
                }}
              >
                ${(p / 12).toFixed(0)}/mo
              </span>
            ))}
          </div>

          {SHARES.map((s, ri) => (
            <div
              key={s.pct}
              style={{
                display: "grid",
                gridTemplateColumns: "1.5fr 1fr 1fr 1fr",
                gap: 20,
                alignItems: "baseline",
                padding: "18px 0",
                borderBottom:
                  ri === SHARES.length - 1
                    ? "2px solid rgba(32,30,29,0.4)"
                    : "1px solid rgba(32,30,29,0.25)",
              }}
            >
              <span style={{ fontSize: 16 }}>
                <b style={{ fontWeight: 800 }}>{s.n.toLocaleString("en-US")}</b>
                <span style={{ color: "rgba(32,30,29,0.55)", display: "block", fontSize: 13.5 }}>
                  {s.pct} of HubSpot’s count
                </span>
              </span>
              {PRICES.map((p, ci) => {
                // The middle row at the middle price is the base case.
                const base = ri === 1 && ci === 1;
                return (
                  <span
                    key={p}
                    style={{
                      fontSize: base ? 22 : 19,
                      fontWeight: base ? 800 : 600,
                      textAlign: "right",
                      color: base ? ACCENT : INK,
                      opacity: on ? 1 : 0,
                      transition: `opacity 0.5s ease ${(ri * 3 + ci) * 0.06}s`,
                    }}
                  >
                    {fmtArr(s.n * p)}
                  </span>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <p
        style={{
          fontSize: 14.5,
          lineHeight: 1.55,
          color: "rgba(32,30,29,0.6)",
          margin: "18px 0 0",
          maxWidth: 900,
        }}
      >
        Our arithmetic, not a research firm’s. <b style={{ fontWeight: 800, color: INK }}>The
        product has no price yet</b> — the columns are modelling assumptions drawn from what
        comparable tools charge, not an offer. Penetration is expressed against HubSpot’s account
        count rather than the business population, because the population has never been a
        forecast. The universe figure mixes reference years (US and EU 2022, UK 2025) and mixes a
        US band that includes zero-employee employer firms with EU and UK bands that do not — so it
        is an order of magnitude, not a target.
      </p>
    </div>
  );
}
