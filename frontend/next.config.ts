import type { NextConfig } from "next";

import { engineBase } from "./src/app/scout/live";

/**
 * The scout's engine as the browser calls it: the ORIGIN of the address the
 * client uses, taken by the client's own rule (`engineBase`: an absolute
 * http(s) URL, and plain http in a production build only for a loopback host),
 * or "" when the scout has no engine. Like the client's copy it is fixed when
 * the site is built, so the policy and the page always name the same engine.
 * `URL.origin` is scheme, host and port only: no `;`, space or quote in the
 * variable can reach the header. (An IPv6 literal such as http://[::1] cannot
 * be named in a CSP source, so a local pass uses localhost or 127.0.0.1.)
 * Next 15 compiles this file into a module without a filename, so the import
 * below resolves against the working directory: run `next` from frontend/, as
 * npm, CI and Vercel's Root Directory already do.
 */
function engineOrigin(raw: string | undefined): string {
  const base = engineBase(raw);
  return base ? new URL(base).origin : "";
}

const ENGINE_ORIGIN = engineOrigin(process.env.NEXT_PUBLIC_ENGINE_URL);

/**
 * Content-Security-Policy (ledger Ruling 35), for every page. It cannot stop
 * an injected INLINE script: Next inlines the RSC payload as a couple of dozen
 * `self.__next_f.push(...)` scripts in every prerendered page (and layout.tsx
 * and not-found.tsx carry small boot scripts), so script-src must allow
 * 'unsafe-inline' — a nonce would have to be minted per request, which turns
 * every page dynamic and gives up static prerendering. What it does do: no
 * script, style, font or image from another origin; no plugin; no <base>
 * rewrite; no framing by any site; forms post only to the site; and a page
 * talks (fetch, EventSource) only to itself and the scout's engine, which
 * blunts exfiltration by injected code. It does not cover top-level
 * navigation, WebRTC or window.open. 'unsafe-eval' is for the dev server's
 * bundles only. upgrade-insecure-requests only with an https engine: a local
 * pass against an http://127.0.0.1 engine must keep working.
 */
function contentSecurityPolicy(): string {
  const dev = process.env.NODE_ENV !== "production";
  return [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    `connect-src 'self'${ENGINE_ORIGIN ? ` ${ENGINE_ORIGIN}` : ""}`,
    "object-src 'none'",
    "base-uri 'none'",
    "frame-ancestors 'none'",
    "form-action 'self'",
    ...(ENGINE_ORIGIN.startsWith("https:") ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

/**
 * Baseline hardening for a public site. DNS prefetch is off: the scout's
 * results link to prospects' sites, and prefetching would resolve each of
 * them as the page renders. The opener policy keeps a page this site opens
 * from reaching back into it.
 */
const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy() },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-DNS-Prefetch-Control", value: "off" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), browsing-topics=()",
  },
  {
    key: "Strict-Transport-Security",
    value: "max-age=63072000; includeSubDomains; preload",
  },
];

/**
 * A scout's link carries its token in the fragment, which no browser puts in
 * a Referer (a legacy `?id=` token is deliberately not read at all, see
 * ScoutRun). no-referrer on the run page (on top of its own metadata) makes sure
 * nothing of its address leaves with a click on a prospect's link, not even
 * that it was a scout. Listed after the site-wide entry, so it wins here.
 */
const scoutRunHeaders = [{ key: "Referrer-Policy", value: "no-referrer" }];

/**
 * `noindex` as a header too, for the pages a crawler must not keep: a scout's page (its address is a secret link) and the
 * fictional demos. The robots meta tag in each page's metadata is the first line; a header is read before any HTML and
 * cannot be lost to a template change (security plan fe-07).
 */
const noindexHeaders = [{ key: "X-Robots-Tag", value: "noindex, nofollow" }];

/**
 * The site was five pages plus a waitlist; retired routes
 * were public, so anything already linking or indexing them gets sent to the
 * page that absorbed the content rather than a 404. Permanent, because the
 * pages are not coming back.
 */
const removedRoutes = [
  { source: "/company", destination: "/", permanent: true },
  { source: "/investors", destination: "/", permanent: true },
  { source: "/identity", destination: "/", permanent: true },
  { source: "/waitlist", destination: "/", permanent: true },
];

/**
 * Pages folded into /product, and the unlisted preview that became the public
 * workspace preview. Temporary (307) on purpose: browsers cache a permanent
 * redirect for good, so switch these to `permanent: true` only after a pass
 * over the live site confirms every destination (ADR-0020).
 */
const foldedRoutes = [
  { source: "/product/scout", destination: "/product#scout", permanent: false },
  { source: "/product/lead-engine", destination: "/product#workspace", permanent: false },
  { source: "/internal/lead-engine-demo", destination: "/demos/lead-engine", permanent: false },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      { source: "/scout/run", headers: [...scoutRunHeaders, ...noindexHeaders] },
      // `:path+`, not `:path*`: the hub `/demos` is indexable and in the sitemap; only the samples under it are noindex.
      { source: "/demos/:path+", headers: noindexHeaders },
    ];
  },
  async redirects() {
    return [...removedRoutes, ...foldedRoutes];
  },
};

export default nextConfig;
