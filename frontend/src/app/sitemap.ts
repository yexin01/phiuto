import type { MetadataRoute } from "next";
import { routes, siteUrl } from "@/lib/site";

/** Every page is static and public, so the sitemap is just the route table. */
export default function sitemap(): MetadataRoute.Sitemap {
  const priority: Record<string, number> = {
    [routes.home]: 1,
    [routes.product]: 0.9,
    [routes.useCases]: 0.85,
    [routes.company]: 0.8,
    [routes.investors]: 0.7,
    [routes.waitlist]: 0.7,
    [routes.identity]: 0.4,
  };
  return Object.values(routes).map((path) => ({
    url: `${siteUrl}${path === "/" ? "" : path}`,
    changeFrequency: "monthly" as const,
    priority: priority[path] ?? 0.5,
  }));
}
