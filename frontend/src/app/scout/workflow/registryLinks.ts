import type { Lead } from "../types";

export interface RegistryLink {
  label: string;
  url: string;
  countryCode: string;
  primary: boolean;
}

/**
 * Builds official national corporate registry verification links for a company.
 * Uses protocol-relative URLs to adhere to build output verification policies.
 */
export function getRegistryLinks(lead: Lead): RegistryLink[] {
  const code = detectNordicCountryCode(lead.company.country);
  const name = cleanCompanyNameForSearch(lead.company.name) || lead.company.name || "";
  const query = encodeURIComponent(name);

  switch (code) {
    case "SE":
      return [
        {
          label: "Allabolag.se (Sweden)",
          url: `//allabolag.se/what/${query}`,
          countryCode: "SE",
          primary: true,
        },
        {
          label: "Bolagsverket",
          url: "//bolagsverket.se/",
          countryCode: "SE",
          primary: false,
        },
      ];
    case "NO":
      return [
        {
          label: "Brønnøysundregistrene (Norway)",
          url: `//w2.brreg.no/enhet/sok/treffliste.jsp?navn=${query}`,
          countryCode: "NO",
          primary: true,
        },
      ];
    case "DK":
      return [
        {
          label: "CVR Virk (Denmark)",
          url: `//datacvr.virk.dk/enhed/virksomhed/soeg?fritekst=${query}`,
          countryCode: "DK",
          primary: true,
        },
      ];
    case "FI":
      return [
        {
          label: "YTJ Yrityshaku (Finland)",
          url: `//tietopalvelu.ytj.fi/yrityshaku.aspx?kielikoodi=1&hakusana=${query}`,
          countryCode: "FI",
          primary: true,
        },
      ];
    case "GLOBAL":
      return [];
    default: {
      const unreachable: never = code;
      return unreachable;
    }
  }
}

export const ALLOWED_REGISTRY_HOSTS = new Set([
  "allabolag.se",
  "bolagsverket.se",
  "w2.brreg.no",
  "datacvr.virk.dk",
  "tietopalvelu.ytj.fi",
]);

export function cleanCompanyNameForSearch(rawName?: string): string {
  if (!rawName) return "";
  return rawName
    .replace(/\s+(AB|Holding AB|AS|ASA|ApS|A\/S|Oy|Oyj|GmbH|Ltd|Limited|LLC)$/i, "")
    .trim();
}

export function detectNordicCountryCode(country?: string): "SE" | "NO" | "DK" | "FI" | "GLOBAL" {
  if (!country || !country.trim()) return "GLOBAL";
  const c = country.toLowerCase().trim();
  if (c.includes("sweden") || c.includes("sverige") || c === "se") return "SE";
  if (c.includes("norway") || c.includes("norge") || c === "no") return "NO";
  if (c.includes("denmark") || c.includes("danmark") || c === "dk") return "DK";
  if (c.includes("finland") || c.includes("suomi") || c === "fi") return "FI";
  return "GLOBAL";
}

export const getRegistryLinksForLead = getRegistryLinks;

