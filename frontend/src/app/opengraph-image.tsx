import { ImageResponse } from "next/og";
import { PhiutoMark } from "@/components/PhiutoMark";
import { BG, CUT, GRAPHITE, INK, INK_2, PENCIL, ink } from "@/lib/tokens";

export const alt = "Phiuto — a scouting team for every seller";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

/**
 * A Google Fonts family, fetched as TrueType because Satori cannot parse
 * woff2. The old User-Agent is what makes the CSS endpoint serve ttf rather
 * than woff2; a pinned `opsz` asks for the static instance cut for that size.
 * Returns null on any failure so a network problem degrades the card to the
 * default sans instead of failing the build.
 */
async function googleFont(query: string): Promise<ArrayBuffer | null> {
  try {
    const res = await fetch(`https://fonts.googleapis.com/css2?family=${query}`, {
      headers: { "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_6_8)" },
    });
    if (!res.ok) return null;
    const url = (await res.text()).match(/src: url\((.+?)\) format\('(?:opentype|truetype)'\)/)?.[1];
    if (!url) return null;
    const file = await fetch(url);
    if (!file.ok) return null;
    return await file.arrayBuffer();
  } catch {
    return null;
  }
}

/**
 * The faces the card sets, and exactly the weights it uses. Literata's display
 * instance (opsz 72) sets the headline and the wordmark, as the site's hero
 * does at that size; its text instance sets the proof line. Schibsted Grotesk
 * is the checker: the margin notes, the reference numbers and the stamp.
 */
const FACES = [
  { name: "Literata", query: "Literata:opsz,wght@72,500", weight: 500 },
  { name: "Literata", query: "Literata:opsz,wght@36,400", weight: 400 },
  { name: "Schibsted Grotesk", query: "Schibsted+Grotesk:wght@400", weight: 400 },
  { name: "Schibsted Grotesk", query: "Schibsted+Grotesk:wght@700", weight: 700 },
] as const;

const SERIF = "Literata";
const SANS = "Schibsted Grotesk";

/**
 * The pencil stroke of `.mk-cut` in globals.css, as a data URI Satori can
 * paint. Built from the tokens rather than restated: Satori cannot read var(),
 * and a stretched background is the one way to lay a drawn stroke under text
 * whose width is only known at layout.
 */
function stroke(path: string, colour: string): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 10" preserveAspectRatio="none"><path d="${path}" fill="${colour}"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}
const STRIKE = stroke("M1 6.2C44 4.6 96 4.2 150 4.4S190 5 199 3.8L199 5.6C186 6.8 150 6.6 100 6.6S36 7.8 1 7.8Z", CUT);

/** The footnote reference that points into the margin (`.mk-ref`). */
function Ref({ n, colour }: { n: number; colour: string }) {
  return (
    <div style={{ display: "flex", fontFamily: SANS, fontSize: 18, fontWeight: 700, color: colour, marginLeft: 5, marginTop: 1 }}>
      {n}
    </div>
  );
}

/** A margin note (`.note`): the number, the verdict in the mark's colour, the source beneath. */
function MarginNote({ n, colour, verdict, src }: { n: number; colour: string; verdict: string; src: string }) {
  return (
    <div style={{ display: "flex", fontFamily: SANS, fontSize: 19, lineHeight: 1.38 }}>
      <div style={{ display: "flex", width: 30, flexShrink: 0, fontWeight: 700, color: colour }}>{n}</div>
      <div style={{ display: "flex", flexDirection: "column" }}>
        <div style={{ display: "flex", fontWeight: 700, color: colour }}>{verdict}</div>
        <div style={{ display: "flex", color: INK_2 }}>{src}</div>
      </div>
    </div>
  );
}

/**
 * The dotted graphite underline of `.mk-infer`: a claim that is inferred, not
 * checked against a source. One dot per tile, repeated along the text.
 */
const DOTS = `url("data:image/svg+xml,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="7" height="4"><circle cx="1.75" cy="2" r="1.4" fill="${GRAPHITE}"/></svg>`,
)}")`;

/**
 * The link preview card, inherited by every route that does not define its own:
 * the hero in miniature. The headline set in Literata, then two lines of the
 * illustrative lead as a proof, one inferred in graphite and one cut in red,
 * with the checker's notes past a margin rule.
 *
 * Rendered by Satori, which supports a subset of CSS: flexbox only, no grid,
 * no custom properties, and every element with more than one child needs an
 * explicit display.
 */
export default async function OpengraphImage() {
  const loaded = await Promise.all(FACES.map((f) => googleFont(f.query)));
  const fonts = FACES.flatMap((f, i) => {
    const data = loaded[i];
    return data ? [{ name: f.name, data, weight: f.weight, style: "normal" as const }] : [];
  });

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
          fontFamily: SERIF,
          padding: "58px 80px 78px",
        }}
      >
        {/* The slug line: the wordmark, and the checker's stamp in the far corner. */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center" }}>
            <PhiutoMark size={52} />
            <div style={{ display: "flex", fontSize: 38, fontWeight: 500, letterSpacing: -0.5, marginLeft: 14, marginTop: 3 }}>Phiuto</div>
          </div>
          {/* `.stamp`: an artifact, so stamp capitals. The double ring is two
              nested borders; Satori paints an inset box-shadow unreliably. */}
          <div
            style={{
              display: "flex",
              padding: 3,
              border: `3px solid ${PENCIL}`,
              borderRadius: 6,
              transform: "rotate(-6deg)",
              opacity: 0.92,
              marginRight: 8,
            }}
          >
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                padding: "7px 16px 6px",
                border: `1.5px solid ${PENCIL}`,
                borderRadius: 3,
                color: PENCIL,
                fontFamily: SANS,
                fontWeight: 700,
              }}
            >
              <div style={{ display: "flex", fontSize: 19, letterSpacing: 2 }}>CHECKED</div>
              <div style={{ display: "flex", fontSize: 14, letterSpacing: 1.2, marginTop: 1 }}>14 JUN 2026</div>
            </div>
          </div>
        </div>

        {/* The claim. */}
        <div
          style={{
            display: "flex",
            marginTop: "auto",
            fontSize: 79,
            fontWeight: 500,
            lineHeight: 1,
            letterSpacing: -2.5,
            whiteSpace: "nowrap",
          }}
        >
          Every seller deserves a scout.
        </div>

        {/* The proof: set text ruled at its head, the margin rule, the checker's notes.
            Labelled illustrative in the checker's own voice — this card unfurls on
            LinkedIn, the site's only CTA channel, and must never read as a claim
            about a real person. */}
        <div style={{ display: "flex", marginTop: 46 }}>
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              flex: 1,
              paddingTop: 24,
              borderTop: `1px solid ${ink(0.12)}`,
              fontSize: 35,
              fontWeight: 400,
              lineHeight: 1.3,
              whiteSpace: "nowrap",
            }}
          >
            <div
              style={{
                display: "flex",
                fontFamily: SANS,
                fontSize: 18,
                fontWeight: 700,
                color: GRAPHITE,
                whiteSpace: "normal",
                marginBottom: 16,
              }}
            >
              Illustrative. The role to reach, never the person.
            </div>
            <div style={{ display: "flex", alignItems: "flex-start" }}>
              <div style={{ display: "flex", marginRight: 10 }}>Role to reach:</div>
              <div style={{ display: "flex", position: "relative" }}>
                head of sustainability
                <div
                  style={{
                    position: "absolute",
                    left: 0,
                    right: 0,
                    bottom: -2,
                    height: 4,
                    backgroundImage: DOTS,
                    backgroundSize: "7px 4px",
                    backgroundRepeat: "repeat-x",
                  }}
                />
              </div>
              <Ref n={1} colour={GRAPHITE} />
            </div>
            <div style={{ display: "flex", alignItems: "flex-start", marginTop: 10 }}>
              <div style={{ display: "flex", position: "relative", color: GRAPHITE }}>
                Already works with a consultancy.
                <div
                  style={{
                    position: "absolute",
                    left: -2,
                    right: -2,
                    top: "44%",
                    height: 11,
                    backgroundImage: STRIKE,
                    backgroundSize: "100% 100%",
                    backgroundRepeat: "no-repeat",
                  }}
                />
              </div>
              <Ref n={2} colour={CUT} />
            </div>
          </div>

          {/* The margin rule sits in the gutter, as the galley's does. */}
          <div style={{ display: "flex", width: 1, marginLeft: 26, marginRight: 30, background: ink(0.12) }} />
          <div style={{ display: "flex", flexDirection: "column", width: 318, paddingTop: 26 }}>
            <MarginNote n={1} colour={GRAPHITE} verdict="From your playbook." src="The role that owns the reporting." />
            <div style={{ display: "flex", height: 16 }} />
            <MarginNote n={2} colour={CUT} verdict="Can't verify." src="No dated source. Cut." />
          </div>
        </div>
      </div>
    ),
    { ...size, ...(fonts.length ? { fonts } : null) },
  );
}
