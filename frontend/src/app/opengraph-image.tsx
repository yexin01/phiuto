import { ImageResponse } from "next/og";

export const alt = "Phiuto — sales leads searched for you, not sold from a database";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const BG = "#f3f2f2";
const INK = "#201e1d";
const ACCENT = "#ec3013";

/**
 * Archivo, fetched from Google Fonts as TrueType because Satori cannot parse
 * woff2. The old User-Agent is what makes the CSS endpoint serve ttf rather
 * than woff2. Returns null on any failure so a network problem degrades the
 * card to a system sans instead of failing the build.
 */
async function archivo(weight: number): Promise<ArrayBuffer | null> {
  try {
    const css = await fetch(`https://fonts.googleapis.com/css2?family=Archivo:wght@${weight}`, {
      headers: { "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_6_8)" },
    }).then((r) => r.text());
    const url = css.match(/src: url\((.+?)\) format\('(?:opentype|truetype)'\)/)?.[1];
    if (!url) return null;
    const res = await fetch(url);
    if (!res.ok) return null;
    return await res.arrayBuffer();
  } catch {
    return null;
  }
}

/**
 * The link preview card, inherited by every route that does not define its own.
 *
 * Rendered by Satori, which supports a subset of CSS — flexbox only, no grid,
 * and every element with more than one child needs an explicit display.
 */
export default async function OpengraphImage() {
  const [bold, regular] = await Promise.all([archivo(800), archivo(400)]);
  const fonts = [
    ...(bold ? [{ name: "Archivo", data: bold, weight: 800 as const, style: "normal" as const }] : []),
    ...(regular
      ? [{ name: "Archivo", data: regular, weight: 400 as const, style: "normal" as const }]
      : []),
  ];

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          background: BG,
          color: INK,
          fontFamily: fonts.length ? "Archivo" : "sans-serif",
          padding: "64px 72px",
          justifyContent: "space-between",
        }}
      >
        {/* masthead — the red tile and the wordmark */}
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div
            style={{
              width: 56,
              height: 56,
              background: ACCENT,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div style={{ width: 22, height: 22, background: BG, display: "flex" }} />
          </div>
          <div
            style={{
              fontSize: 30,
              fontWeight: 800,
              letterSpacing: "0.14em",
              display: "flex",
            }}
          >
            PHIUTO
          </div>
          <div
            style={{
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: "0.16em",
              color: ACCENT,
              marginLeft: 12,
              display: "flex",
            }}
          >
            SALES LEADS
          </div>
        </div>

        {/* the claim */}
        <div style={{ display: "flex", flexDirection: "column" }}>
          <div
            style={{
              fontSize: 58,
              fontWeight: 800,
              letterSpacing: "-0.03em",
              lineHeight: 1.03,
              display: "flex",
              flexDirection: "column",
            }}
          >
            <div style={{ display: "flex" }}>Every lead tool sells you</div>
            <div style={{ display: "flex" }}>a limited, general database.</div>
            <div style={{ display: "flex", color: ACCENT }}>This one searches for yours.</div>
          </div>
        </div>

        {/* the rule and the sub */}
        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ width: "100%", height: 3, background: INK, display: "flex" }} />
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-end",
              marginTop: 22,
            }}
          >
            <div
              style={{
                fontSize: 27,
                lineHeight: 1.4,
                color: "rgba(32,30,29,0.72)",
                maxWidth: 900,
                display: "flex",
              }}
            >
              Goal-driven search that comes back with the leads that actually fit you — named, with
              an address state and a source on every field. Not a slice of someone else’s database.
            </div>
          </div>
        </div>
      </div>
    ),
    { ...size, ...(fonts.length ? { fonts } : null) },
  );
}
