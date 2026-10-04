import { formatCount, safeHttpUrl } from "../ui";

/**
 * Reading the wire. Every extra's facts reach the browser as JSON the engine wrote from pages and
 * open data anyone can influence, so nothing is trusted to be the kind the type says: a string is
 * read through `str`, a number through `num`, a list through `arr` / `strs`, an address through
 * `hostOf`, and what does not fit is dropped rather than shown as "undefined" or "NaN". No React
 * here: `shared.tsx` holds the pieces that render.
 */

/** Bidirectional overrides and control characters: a reader sees none of them, a word can hide behind them. */
const UNSEEN = /[\p{Cc}‪-‮⁦-⁩]/gu;

/** A string field: whitespace collapsed, controls and bidi overrides removed, cut at `max`. "" if it is not a string. */
export function str(value: unknown, max = 400): string {
  if (typeof value !== "string") return "";
  const flat = value.replace(/\s+/g, " ").replace(UNSEEN, "").trim();
  return flat.length > max ? `${flat.slice(0, max - 1).trimEnd()}…` : flat;
}

/** A finite number, or null. */
export function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** A whole, non-negative count, or null. */
export function count(value: unknown): number | null {
  const n = num(value);
  return n !== null && n >= 0 && Number.isInteger(n) ? n : null;
}

/** An object the wire says is an object, or null. */
export function record<T>(value: unknown): T | null {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as T) : null;
}

/** The objects in a list the wire says is a list of objects; anything else is dropped. */
export function arr<T>(value: unknown): T[] {
  return Array.isArray(value) ? (value.filter((x) => typeof x === "object" && x !== null && !Array.isArray(x)) as T[]) : [];
}

/** The non-empty strings in a list of strings, each read through `str`. */
export function strs(value: unknown, max = 160): string[] {
  return Array.isArray(value) ? value.flatMap((x) => (str(x, max) ? [str(x, max)] : [])) : [];
}

/**
 * An address the engine supplied as an http(s) URL (credentials dropped), or "": anything else
 * (javascript:, data:, a bare word) is never carried further, so it can never be printed either.
 */
export function link(value: unknown): string {
  return safeHttpUrl(value);
}

/** The host a visitor would land on, without "www.", or "" for anything that is not http(s). */
export function hostOf(url: unknown): string {
  const safe = safeHttpUrl(url);
  return safe ? new URL(safe).hostname.replace(/^www\./, "") : "";
}

const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** "2026-09-19" out of "2026-09-19" or a full ISO time, or "": the sort key and the `dateTime` attribute. */
export function isoDay(value: unknown): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(str(value, 40));
  if (!m) return "";
  return Number.isNaN(Date.parse(`${m[1]}-${m[2]}-${m[3]}T00:00:00Z`)) ? "" : `${m[1]}-${m[2]}-${m[3]}`;
}

/** A date as a person reads it ("19 Sep 2026"), or "". */
export function dateOf(value: unknown): string {
  const day = isoDay(value);
  return day ? DAY.format(Date.parse(`${day}T00:00:00Z`)) : "";
}

/** The year at the front of a date string ("2014-03-01" gives "2014"), or "". */
export function yearOf(value: unknown): string {
  return /^(\d{4})/.exec(str(value, 40))?.[1] ?? "";
}

export function cap(value: string): string {
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : value;
}

/** "5" or "5+" when the source says the true figure may be higher. */
export function atLeast(n: number, floor: boolean): string {
  return `${formatCount(n)}${floor ? "+" : ""}`;
}

/** A word list as a sentence part: "A", "A and B", "A, B and C". */
export function listed(words: readonly string[]): string {
  if (words.length <= 1) return words[0] ?? "";
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

let regions: Intl.DisplayNames | undefined;
let languages: Intl.DisplayNames | undefined;

/** An ISO 3166-1 alpha-2 code as a country name ("SE" gives "Sweden"); the code itself when it is not known; "" when it is no code. */
export function countryName(code: unknown): string {
  const c = str(code, 8).toUpperCase();
  if (!/^[A-Z]{2}$/.test(c)) return "";
  try {
    regions ??= new Intl.DisplayNames(["en"], { type: "region" });
    return regions.of(c) ?? c;
  } catch {
    return c;
  }
}

/** ISO 3166-1 alpha-2 codes from a list of strings, upper case, each once, in order: anything that is not two letters is dropped. */
export function countryCodes(value: unknown): string[] {
  const codes = strs(value, 8).map((c) => c.toUpperCase()).filter((c) => /^[A-Z]{2}$/.test(c));
  return [...new Set(codes)];
}

/** An ISO 639-1 code as a language name ("nb" gives "Norwegian Bokmål"); the code itself when it is not known. */
export function languageName(code: unknown): string {
  const c = str(code, 12);
  if (!/^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$/.test(c)) return "";
  try {
    languages ??= new Intl.DisplayNames(["en"], { type: "language" });
    return languages.of(c) ?? c;
  } catch {
    return c;
  }
}

/** Phiuto's own vendor and page categories (data/dnsfacts_rules.json, data/vendors.json) in words. */
const CATEGORY: Record<string, string> = {
  email: "E-mail",
  "email-delivery": "E-mail delivery",
  "email-security": "E-mail security",
  "email-marketing": "E-mail marketing",
  "chat-support": "Chat and support",
  collaboration: "Collaboration",
  security: "Security",
  "marketing-automation": "Marketing automation",
  platform: "Platform",
  ai: "AI",
  "developer-tools": "Developer tools",
  "crm-marketing": "CRM and marketing",
  crm: "CRM",
  surveys: "Surveys",
  billing: "Billing",
  advertising: "Advertising",
  "e-signature": "E-signature",
  "creative-documents": "Creative and documents",
  payments: "Payments",
  "video-meetings": "Video meetings",
  design: "Design",
  consent: "Consent management",
  analytics: "Analytics",
  "communications-api": "Communications API",
  automation: "Automation",
  cms: "Website platform",
  recruiting: "Recruiting",
  "visitor-identification": "Visitor identification",
  ecommerce: "E-commerce",
  pr: "PR and newsrooms",
  "tag-management": "Tag management",
  scheduling: "Scheduling",
  forms: "Forms",
  reviews: "Reviews",
  "publisher-advertising": "Publisher advertising",
  "error-monitoring": "Error monitoring",
};

export function categoryLabel(category: unknown): string {
  const key = str(category, 60).toLowerCase();
  if (!key) return "";
  return Object.hasOwn(CATEGORY, key) ? (CATEGORY[key] ?? "") : cap(key.replace(/[-_]+/g, " "));
}

/** A vendor's name reduced to what two spellings of the same vendor share: "Office 365" stays apart, "HubSpot" and "hubspot" meet. */
export function vendorKey(name: string): string {
  return name.normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "").toLowerCase();
}
