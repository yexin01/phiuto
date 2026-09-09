import type { NextConfig } from "next";

/**
 * Baseline hardening for a public marketing site. A strict Content-Security-
 * Policy is deliberately absent: the reveal bootstrap in the root layout is an
 * inline script, so a real CSP needs per-request nonces, and that turns every
 * page dynamic and gives up static prerendering. Worth revisiting if the site
 * ever serves user content.
 */
const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "SAMEORIGIN" },
  { key: "X-DNS-Prefetch-Control", value: "on" },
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
 * The site was five pages plus a waitlist; it is now two. These four routes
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

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async redirects() {
    return removedRoutes;
  },
};

export default nextConfig;
