import Link from "next/link";
import { Claim, Endnotes, Galley, Stamp, Tick, type Note } from "@/components/Proof";
import { Section } from "@/components/Section";
import { routes } from "@/lib/site";

// Next emits its own `noindex` for a not-found render, so this deliberately
// does not add a second robots tag.
export const metadata = {
  title: "Page not found",
  description: "This page does not exist. Every page the site does have is listed here.",
};

const CUT: Note = { n: 1, kind: "cut", verdict: "Can't verify.", src: "No page at this address." };

const DESTINATIONS: { label: string; href: string; gloss: string }[] = [
  { label: "Home", href: routes.home, gloss: "What Phiuto does, and a run you can watch." },
  {
    label: "Product",
    href: routes.product,
    gloss: "The pipeline, the system behind it, and where the data comes from.",
  },
];

/** When each mark lands, in ms after first paint: cut the address, tick what exists, stamp it. */
const T = { cut: 380, tick: [1150, 1330], stamp: 1720 };

const ADDRESS_ID = "not-found-address";

/**
 * The address as the reader typed it. Not-found is prerendered once for every
 * unknown path, so the server cannot know which one was asked for; this runs
 * while the HTML is parsed, before first paint, and writes it in. The span it
 * fills suppresses the hydration warning for its one text node. Without
 * JavaScript, or after a client-side navigation (React leaves inserted
 * scripts inert), the fallback wording stays, and the proof still reads.
 */
const FILL_ADDRESS = `(function(){try{var e=document.getElementById("${ADDRESS_ID}");if(!e)return;var p=location.pathname;try{p=decodeURI(p)}catch(_){}e.textContent=location.host+p}catch(_){}})();`;

/**
 * 404 as a small proof. The address that was asked for is set as a claim and
 * cut, because nothing is served there; the two pages that do exist are
 * ticked beneath it. Someone lands here from a stale link, so the useful
 * thing is the map of what exists, not an apology.
 */
export default function NotFound() {
  return (
    <Section
      label="Page not found"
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
        <span style={{ display: "block" }}>This page does not exist.</span>
        <span style={{ display: "block" }}>The data still does.</span>
      </h1>

      <Galley play="play">
        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(23px, 2.3vw, 32px)",
            fontWeight: 450,
            lineHeight: 1.3,
            letterSpacing: "-0.012em",
            overflowWrap: "anywhere",
            margin: 0,
            paddingTop: 22,
            borderTop: "1px solid var(--color-hairline)",
          }}
        >
          <Claim note={CUT} delay={T.cut}>
            <span id={ADDRESS_ID} suppressHydrationWarning>
              The address you followed
            </span>
          </Claim>
          {/* The sheet is stamped once the checker is through with it. */}
          <span className="sidenote sidenote--plain" aria-hidden="true" style={{ marginTop: 18 }}>
            <Stamp kind="cut" date="Error 404" delay={T.stamp} rotate={-4}>
              Not found
            </Stamp>
          </span>
        </p>
        <script dangerouslySetInnerHTML={{ __html: FILL_ADDRESS }} />

        <Endnotes notes={[CUT]} label="The checker's note" />

        <p
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "var(--text-lede)",
            lineHeight: 1.55,
            color: "var(--color-ink-2)",
            maxWidth: "58ch",
            margin: "clamp(24px, 2.6vw, 36px) 0 clamp(32px, 3.6vw, 52px)",
          }}
        >
          Nothing is served at this address — the link is either stale or mistyped. The site is two
          pages, and both are listed here.
        </p>

        <nav aria-label="Every page">
          <ul style={{ listStyle: "none", margin: 0, padding: 0, borderBottom: "1px solid var(--color-hairline)" }}>
            {DESTINATIONS.map((d, i) => (
              <li
                key={d.href}
                style={{
                  display: "grid",
                  gridTemplateColumns: "22px minmax(0, 1fr)",
                  columnGap: 16,
                  alignItems: "baseline",
                  padding: "14px 0 16px",
                  borderTop: "1px solid var(--color-hairline)",
                }}
              >
                {/* Optical: the tick sits on the label's cap height, not its line box. */}
                <span style={{ display: "flex", alignSelf: "start", paddingTop: 17 }}>
                  <Tick size={18} kind="ink" delay={T.tick[i]} />
                </span>
                <div
                  data-stack-sm
                  style={{
                    display: "grid",
                    gridTemplateColumns: "minmax(0, 190px) minmax(0, 1fr)",
                    columnGap: 24,
                    alignItems: "baseline",
                  }}
                >
                  <Link
                    href={d.href}
                    className="btn-quiet"
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      justifySelf: "start",
                      fontFamily: "var(--font-serif)",
                      fontSize: "clamp(24px, 2.2vw, 30px)",
                      fontWeight: 500,
                      letterSpacing: "-0.014em",
                      lineHeight: 1.2,
                    }}
                  >
                    {d.label}
                  </Link>
                  <span
                    style={{
                      fontSize: "var(--text-ui)",
                      lineHeight: 1.5,
                      color: "var(--color-ink-2)",
                    }}
                  >
                    {d.gloss}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </nav>
      </Galley>
    </Section>
  );
}
