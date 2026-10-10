import type { MetadataRoute } from "next";
import { routes, routeTable, siteUrl } from "@/lib/site";
import { SCOUT_OPEN } from "./scout/live";

/**
 * Derived from `routeTable`. Sample pages under /demos/* are noindex and so are
 * absent; /scout is listed only once it is actually open (engine and privacy
 * notice both set), the same condition its own robots tag uses. The retired
 * `/internal/lead-engine-demo` and the folded product sub-pages redirect, so
 * they can never appear here.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const priority: Record<string, number> = {
    [routes.home]: 1,
    [routes.product]: 0.9,
  };
  return routeTable
    .filter((r) => r.path !== routes.scout || SCOUT_OPEN)
    .map((r) => ({
      url: `${siteUrl}${r.path === "/" ? "" : r.path}`,
      changeFrequency: "monthly" as const,
      priority: priority[r.path] ?? 0.5,
    }));
}
