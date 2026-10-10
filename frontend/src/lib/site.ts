import { SCOUT_OPEN } from "@/app/scout/live";

/**
 * Site-wide content and routing constants.
 *
 * The Claude Design prototypes link between flat `.dc.html` files; the app
 * maps each of those to a route here so the two stay comparable.
 */

/**
 * Absolute origin of the deployed site.
 *
 * Set NEXT_PUBLIC_SITE_URL once a custom domain exists. Until then Vercel
 * supplies VERCEL_PROJECT_PRODUCTION_URL for the project's production domain,
 * so previews and production both resolve correctly with no configuration.
 */
const siteUrlFromEnv =
  process.env.NEXT_PUBLIC_SITE_URL ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : undefined);

// A production build with neither variable set silently bakes localhost into
// robots.txt, sitemap.xml and every canonical/og:url — a broken deploy that
// looks green. Say so loudly; do not throw, because a local `npm run build`
// legitimately has neither and that build is the repo's only gate.
//
// Server only: a client bundle inlines NEXT_PUBLIC_SITE_URL but cannot see
// VERCEL_PROJECT_PRODUCTION_URL, so in a visitor's browser the guard would fire
// on every page load even on a correctly configured deploy.
if (typeof window === "undefined" && process.env.NODE_ENV === "production" && siteUrlFromEnv === undefined) {
  console.warn(
    "[phiuto] Neither NEXT_PUBLIC_SITE_URL nor VERCEL_PROJECT_PRODUCTION_URL is set. " +
      "This production build will ship http://localhost:3000 in robots.txt, sitemap.xml " +
      "and every canonical and og:url. Set NEXT_PUBLIC_SITE_URL before deploying.",
  );
}

export const siteUrl = siteUrlFromEnv ?? "http://localhost:3000";

export const routes = {
  home: "/",
  product: "/product",
  scout: "/scout",
  demos: "/demos",
  demoScout: "/demos/scout",
  leadEngineDemo: "/demos/lead-engine",
} as const;

/**
 * What a page is, in one word, so a visitor can always tell a sample from the
 * real thing: `marketing` explains, `sample` shows fictional data, `live` runs
 * the real scout. Nav, footer, sitemap and the 404 all read this table, so a
 * route cannot be in one and forgotten in another.
 */
export type RouteMode = "marketing" | "sample" | "live";

export type RouteEntry = {
  path: string;
  /** The one name a visitor sees for this destination, everywhere. */
  label: string;
  /** What the 404 says it is. */
  gloss: string;
  mode: RouteMode;
};

export const routeTable: RouteEntry[] = [
  {
    path: routes.home,
    label: "Home",
    gloss: "What Phiuto does, and one lead checked in front of you.",
    mode: "marketing",
  },
  {
    path: routes.product,
    label: "Product",
    gloss: "The pipeline, the system behind it, the scout and the workspace, and where the data comes from.",
    mode: "marketing",
  },
  {
    path: routes.demos,
    label: "Examples",
    gloss: "A sample run and a workspace preview, both on fictional data.",
    mode: "sample",
  },
  {
    path: routes.scout,
    label: "Scout",
    gloss: SCOUT_OPEN
      ? "The scout. Paste your company's website and watch it work."
      : "The scout, opening soon as a public beta. See how it works.",
    mode: "live",
  },
];

export type NavItem = { label: string; href: string };

/** Header and phone-menu links. The scout is the button beside them, not an item. */
export const navItems: NavItem[] = [
  { label: "Product", href: routes.product },
  { label: "Examples", href: routes.demos },
];

/** The founder's LinkedIn. A quiet link in the header, never the primary button. */
export const LINKEDIN_URL = "https://www.linkedin.com/in/yexin01";
export const CONTACT_LABEL = "Talk to the founder";

export const TAGLINE_A = "Every seller deserves a scout.";

/** The header button and every scout call to action: honest about whether the scout is open. */
export function scoutActionLabel(open: boolean): string {
  return open ? "Try the scout" : "See how the scout works";
}

/** The same action where the header has no room for the long label (phones). */
export function scoutActionLabelShort(open: boolean): string {
  return open ? "Try the scout" : "See the scout";
}

/**
 * The footer: the real destinations, the section anchors worth deep-linking,
 * and the one way to reach a person.
 */
export const footerColumns: { title: string; links: (NavItem & { external?: boolean })[] }[] = [
  {
    title: "Site",
    links: [
      { label: "Home", href: routes.home },
      { label: "Product", href: routes.product },
      { label: "Examples", href: routes.demos },
      { label: "Scout", href: routes.scout },
    ],
  },
  {
    title: "Product",
    links: [
      { label: "How it works", href: `${routes.home}#how` },
      { label: "The pipeline", href: `${routes.product}#pipeline` },
      { label: "The system", href: `${routes.product}#system` },
      { label: "The scout", href: `${routes.product}#scout` },
      { label: "The workspace", href: `${routes.product}#workspace` },
      { label: "The source graph", href: `${routes.product}#graph` },
    ],
  },
  {
    title: "Contact",
    links: [{ label: CONTACT_LABEL, href: LINKEDIN_URL, external: true }],
  },
];

/** Favicon: the Phiuto logo (the pixel glyph on its Deep Seaglass tile). */
export const FAVICON =
  "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20120%20120%22%3E%3Crect%20width%3D%22120%22%20height%3D%22120%22%20fill%3D%22%231a5048%22%2F%3E%3Cg%20fill%3D%22%23fbfbf9%22%3E%3Crect%20x%3D%2242%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2228%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2284%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2228%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2284%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2265%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2272%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2279%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3C%2Fg%3E%3Cg%20fill%3D%22%23fbfbf9%22%20opacity%3D%220.6%22%3E%3Crect%20x%3D%2221%22%20y%3D%2247%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2293%22%20y%3D%2242%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2224%22%20y%3D%2262%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%2260%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2268%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2265%22%20y%3D%2270%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E";

/** The generated link-preview card at `app/opengraph-image.tsx`. */
const OG_IMAGE = "/opengraph-image";

/**
 * Per-page metadata. Next inherits `openGraph` from the root layout wholesale
 * rather than deriving it from a child's `title`, so without this every route
 * would share the home page's card and og:url — one link preview for the whole
 * site. Each page declares its own here.
 */
export function pageMetadata({
  title,
  description,
  path,
}: {
  title: string;
  description: string;
  path: string;
}) {
  return {
    title,
    description,
    alternates: { canonical: path },
    openGraph: {
      type: "website" as const,
      siteName: "Phiuto",
      title: `${title} — Phiuto`,
      description,
      url: path,
      locale: "en_US",
      // A page that declares its own `openGraph` replaces the parent's wholesale,
      // so the root `opengraph-image` file is NOT inherited here — without this
      // every route but "/" would share as a bare text card.
      images: [{ url: OG_IMAGE, width: 1200, height: 630, alt: `${title} — Phiuto` }],
    },
    twitter: {
      card: "summary_large_image" as const,
      title: `${title} — Phiuto`,
      description,
      images: [{ url: OG_IMAGE, alt: `${title} — Phiuto` }],
    },
  };
}
