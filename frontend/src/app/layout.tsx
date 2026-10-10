import { SCOUT_OPEN } from "@/app/scout/live";
import type { Metadata, Viewport } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import { Intro } from "@/components/Intro";
import { RevealController } from "@/components/RevealController";
import { INTRO_BOOT } from "@/lib/intro";
import { FAVICON, siteUrl } from "@/lib/site";
import { BG } from "@/lib/tokens";
import "./globals.css";

/**
 * Two faces, two voices. Literata sets the claims: headlines, prose, the lead
 * as a proof. Schibsted Grotesk — drawn for a Scandinavian newsroom — is the
 * checker: margin notes, the interface, tables. Both are variable, so one file
 * each covers every weight; Literata's optical-size axis sharpens the display
 * cuts automatically.
 */
const literata = Literata({
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  display: "swap",
  variable: "--font-literata",
});

const schibsted = Schibsted_Grotesk({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-schibsted",
});

const TITLE = "Phiuto — a scouting team for every seller";
const DESCRIPTION =
  `Every seller deserves a scout. Phiuto is goal-driven lead generation for sales teams, and the scout ${SCOUT_OPEN ? "is open in beta for anyone to try" : "opens soon as a public beta"}: give it your website, and a swarm of agents searches public sources for the companies that fit, each with the role to reach, the reason to call and the evidence behind both, plus an honest account of the ones it could not complete.`;

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: { default: TITLE, template: "%s — Phiuto" },
  description: DESCRIPTION,
  applicationName: "Phiuto",
  icons: { icon: FAVICON },
  openGraph: {
    type: "website",
    siteName: "Phiuto",
    title: TITLE,
    description: DESCRIPTION,
    url: "/",
    locale: "en_US",
  },
  twitter: { card: "summary_large_image", title: TITLE, description: DESCRIPTION },
  // No `robots` here on purpose. Indexing is the default, so an explicit
  // `index, follow` adds nothing — and it would propagate to the not-found
  // render, contradicting the `noindex` Next emits there.
};

export const viewport: Viewport = {
  themeColor: BG,
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the inline script below sets `data-intro` on <html>
    // before React hydrates, on purpose.
    <html lang="en" className={`${literata.variable} ${schibsted.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: INTRO_BOOT }} />
      </head>
      <body>
        <Intro />
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        <Nav />
        <main id="main">{children}</main>
        <footer>
          <Footer />
        </footer>
        <RevealController />
      </body>
    </html>
  );
}
