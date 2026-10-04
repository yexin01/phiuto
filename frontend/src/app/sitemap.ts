import type { MetadataRoute } from "next";
import { routes, siteUrl } from "@/lib/site";
import { SCOUT_LIVE } from "./scout/live";

/**
 * Derived from `routes` alone — which is how an unlisted route stays unlisted:
 * `/internal/lead-engine-demo` is deliberately absent from that object, so it can never
 * reach the sitemap by accident. Every page emitted here is static and public.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const priority: Record<string, number> = {
    [routes.home]: 1,
    [routes.product]: 0.9,
  };
  // /scout is noindex without an engine (scout/page.tsx), so it stays out of the sitemap too.
  return Object.values(routes)
    .filter((path) => path !== routes.scout || SCOUT_LIVE)
    .map((path) => ({
    url: `${siteUrl}${path === "/" ? "" : path}`,
    changeFrequency: "monthly" as const,
    priority: priority[path] ?? 0.5,
  }));
}
