import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import { RevealController } from "@/components/RevealController";
import { FAVICON, siteUrl } from "@/lib/site";
import "./globals.css";

const archivo = Archivo({
  subsets: ["latin"],
  weight: ["400", "600", "700", "800"],
  style: ["normal", "italic"],
  display: "swap",
  variable: "--font-archivo",
});

const TITLE = "Phiuto — a scouting team for every seller";
const DESCRIPTION =
  "Every seller deserves a scout. Phiuto is goal-driven lead generation for sales teams: describe what you sell and who buys it, approve the plan, and a swarm of agents searches public sources for the companies and the people — qualified leads with the person, the reason to call and the evidence behind both, plus an honest account of the ones it could not complete.";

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
    locale: "en",
  },
  twitter: { card: "summary_large_image", title: TITLE, description: DESCRIPTION },
  // No `robots` here on purpose. Indexing is the default, so an explicit
  // `index, follow` adds nothing — and it would propagate to the not-found
  // render, contradicting the `noindex` Next emits there.
};

export const viewport: Viewport = {
  themeColor: "#f3f2f2",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={archivo.variable}>
      <body>
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        <header>
          <Nav />
        </header>
        <main id="main">{children}</main>
        <footer>
          <Footer />
        </footer>
        <RevealController />
      </body>
    </html>
  );
}
