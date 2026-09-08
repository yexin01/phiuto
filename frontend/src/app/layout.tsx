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

const TITLE = "Phiuto — sales leads searched for you, not sold from a database";
const DESCRIPTION =
  "Every lead tool sells you a limited, general database. Phiuto is a sales lead platform built on goal-driven search: describe who you sell to and it goes out across the open web and comes back with the leads that actually fit you — named B2B buyers, each address in a state rather than a yes, with a source on every field. Not a slice of somebody else\u2019s database, and not stale the day it arrives.";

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
