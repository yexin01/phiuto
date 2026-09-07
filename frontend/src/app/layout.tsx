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

const TITLE = "Phiuto — Google + Bloomberg for data";
const DESCRIPTION =
  "Phiuto turns a data objective into verified data. You define the goal; our agents find, acquire and verify the data — and return it structured, with provenance.";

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
