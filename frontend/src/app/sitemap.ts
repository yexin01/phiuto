import type { MetadataRoute } from "next";
import { routes, siteUrl } from "@/lib/site";

/** Every page is static and public, so the sitemap is just the route table. */
export default function sitemap(): MetadataRoute.Sitemap {
  const priority: Record<string, number> = {
    [routes.home]: 1,
    [routes.product]: 0.9,
  };
  return Object.values(routes).map((path) => ({
    url: `${siteUrl}${path === "/" ? "" : path}`,
    changeFrequency: "monthly" as const,
    priority: priority[path] ?? 0.5,
  }));
}
