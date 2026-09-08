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
export const siteUrl =
  process.env.NEXT_PUBLIC_SITE_URL ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : "http://localhost:3000");

export const routes = {
  home: "/",
  product: "/product",
  company: "/company",
  investors: "/investors",
  waitlist: "/waitlist",
  identity: "/identity",
} as const;

export type NavItem = { label: string; href: string };

export const navItems: NavItem[] = [
  { label: "Home", href: routes.home },
  { label: "Product", href: routes.product },
  { label: "Company", href: routes.company },
  { label: "Investors", href: routes.investors },
];

export const CTA_LABEL = "Become a design partner";

/** The founder's LinkedIn — the primary "reach us" route across the site. */
export const LINKEDIN_URL = "https://www.linkedin.com/in/yexin01";
export const CONTACT_LABEL = "Get in touch";

/**
 * Where a waitlist application goes when the API cannot take it. Used only to build
 * the mailto: escape hatch in WaitlistForm's error state, so it ships in the client
 * bundle and is therefore harvestable — swap it for a forwarding address on the
 * domain when one exists. WAITLIST_NOTIFY_TO on the server is set separately.
 */
export const CONTACT_EMAIL = "yexin@outlook.it";

export const TAGLINE_A = "Every seller deserves a scout.";
export const TAGLINE_B = "Stop building lists. Start booking meetings.";

export const footerColumns: { title: string; links: (NavItem & { external?: boolean })[] }[] = [
  {
    title: "Product",
    links: [
      { label: "How it works", href: `${routes.home}#how` },
      { label: "Plan Mode", href: `${routes.product}#plan` },
      { label: "The pipeline", href: `${routes.product}#pipeline` },
      { label: "The system", href: `${routes.product}#system` },
      { label: "The source graph", href: `${routes.product}#graph` },
      { label: "What you get", href: `${routes.home}#results` },
    ],
  },
  {
    title: "Solutions",
    links: [
      { label: "Sales scouting", href: `${routes.company}#start` },
      { label: "Where it goes next", href: `${routes.company}#growth` },
      { label: "Design partners", href: routes.waitlist },
    ],
  },
  {
    title: "Resources",
    links: [
      { label: "In depth", href: `${routes.product}#depth` },
      // Relabelled per route by footerColumnsFor() below.
      { label: "Investor material", href: routes.investors },
      { label: "Identity", href: routes.identity },
    ],
  },
  {
    title: "Support",
    links: [
      { label: "Get in touch — LinkedIn", href: LINKEDIN_URL, external: true },
      { label: "Contact", href: `${routes.company}#contact` },
    ],
  },
  {
    title: "Company",
    links: [
      { label: "About", href: routes.company },
      { label: "Vision", href: `${routes.company}#vision` },
      { label: "Investors", href: routes.investors },
    ],
  },
];

/**
 * The one footer link the prototypes word differently per page: the home page
 * calls it "Market analysis", the other four call it "Investor material".
 * The app renders one shared footer, so the label is resolved from the route.
 */
export function footerColumnsFor(pathname: string) {
  const label = pathname === routes.home ? "Market analysis" : "Investor material";
  return footerColumns.map((col) =>
    col.title === "Resources"
      ? {
          ...col,
          links: col.links.map((l) => (l.href === routes.investors ? { ...l, label } : l)),
        }
      : col,
  );
}

/** Favicon: the Phiuto mark, inlined exactly as the prototypes emit it. */
export const FAVICON =
  "data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20120%20120%22%3E%3Crect%20width%3D%22120%22%20height%3D%22120%22%20fill%3D%22%23ec3013%22%2F%3E%3Cg%20fill%3D%22%23f3f2f2%22%3E%3Crect%20x%3D%2242%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2230%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2237%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2263%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2244%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2228%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2242%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2270%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2284%22%20y%3D%2251%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2228%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2235%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2277%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2284%22%20y%3D%2258%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2265%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2272%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3Crect%20x%3D%2256%22%20y%3D%2279%22%20width%3D%226%22%20height%3D%226%22%2F%3E%3C%2Fg%3E%3Cg%20fill%3D%22%23f3f2f2%22%20opacity%3D%220.6%22%3E%3Crect%20x%3D%2221%22%20y%3D%2247%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2293%22%20y%3D%2242%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2224%22%20y%3D%2262%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2290%22%20y%3D%2260%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2249%22%20y%3D%2268%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3Crect%20x%3D%2265%22%20y%3D%2270%22%20width%3D%224%22%20height%3D%224%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E";

/** The generated link-preview card at `app/opengraph-image.tsx`. */
export const OG_IMAGE = "/opengraph-image";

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
      locale: "en",
      // A page that declares its own `openGraph` replaces the parent's wholesale,
      // so the root `opengraph-image` file is NOT inherited here — without this
      // every route but "/" would share as a bare text card.
      images: [{ url: OG_IMAGE, width: 1200, height: 630, alt: `${title} — Phiuto` }],
    },
    twitter: {
      card: "summary_large_image" as const,
      title: `${title} — Phiuto`,
      description,
      images: [OG_IMAGE],
    },
  };
}
