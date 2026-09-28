/**
 * The selling-time arithmetic behind `SellingTimeCalculator`.
 *
 * Pure functions, no DOM, so the maths can be exercised without a browser.
 *
 * The rule this file exists to honour: the site publishes no first-party
 * performance numbers (`content.ts` says why). Every figure this produces is
 * the visitor's own inputs run through visible arithmetic. The defaults below
 * are placeholders the UI labels as such — they are not benchmarks, and no
 * Phiuto price or yield appears anywhere in here.
 */

export type CurrencyCode = "SEK" | "EUR" | "USD" | "GBP";

export const CURRENCIES: { code: CurrencyCode; label: string }[] = [
  { code: "SEK", label: "SEK (kr)" },
  { code: "EUR", label: "EUR (€)" },
  { code: "USD", label: "USD ($)" },
  { code: "GBP", label: "GBP (£)" },
];

export type RoiKey =
  | "sellers"
  | "researchHours"
  | "hourlyCost"
  | "leadsPerMonth"
  | "toolSpend"
  | "outsourcedSpend"
  | "handoffShare"
  | "minutesPerConversation";

export type RoiInputs = Record<RoiKey, number>;

/** What the visitor typed, per field. A missing key means "untouched". */
export type RoiRaw = Partial<Record<RoiKey, string>>;

export type RoiSpec = { min: number; max: number; step: number; def: number };

/** A working week and a working year — stated to the visitor, not hidden. */
export const WORK_WEEK_HOURS = 40;
export const WORKING_WEEKS = 46;

const BASE: Record<RoiKey, RoiSpec & { money?: boolean }> = {
  sellers: { min: 1, max: 100, step: 1, def: 4 },
  researchHours: { min: 0, max: WORK_WEEK_HOURS, step: 0.5, def: 8 },
  hourlyCost: { min: 0, max: 200, step: 5, def: 45, money: true },
  leadsPerMonth: { min: 0, max: 1000, step: 5, def: 40 },
  toolSpend: { min: 0, max: 5000, step: 50, def: 300, money: true },
  outsourcedSpend: { min: 0, max: 20000, step: 250, def: 0, money: true },
  handoffShare: { min: 0, max: 100, step: 5, def: 50 },
  minutesPerConversation: { min: 5, max: 180, step: 5, def: 45 },
};

export const ROI_KEYS = Object.keys(BASE) as RoiKey[];

/** 1 kr is not 1 €: money sliders and placeholders scale so SEK looks like SEK. */
function moneyScale(currency: CurrencyCode): number {
  return currency === "SEK" ? 10 : 1;
}

export function roiSpec(key: RoiKey, currency: CurrencyCode): RoiSpec {
  const b = BASE[key];
  if (!b.money) return { min: b.min, max: b.max, step: b.step, def: b.def };
  const s = moneyScale(currency);
  return { min: b.min, max: b.max * s, step: b.step * s, def: b.def * s };
}

export function clamp(n: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, n));
}

/** Counts and percentages: a typed 12.3456 or 1e-7 must not reach the arithmetic or the page. */
const WHOLE: ReadonlySet<RoiKey> = new Set([
  "sellers",
  "leadsPerMonth",
  "handoffShare",
  "minutesPerConversation",
]);

/** Parse what a person typed. Blank or garbage becomes the field's minimum. */
export function parseField(raw: string, key: RoiKey, currency: CurrencyCode): number {
  const spec = roiSpec(key, currency);
  const n = Number(raw.trim().replace(",", "."));
  const v = Number.isFinite(n) ? n : spec.min;
  return clamp(WHOLE.has(key) ? Math.round(v) : v, spec.min, spec.max);
}

/** Typed value where there is one, the placeholder default where there is not. */
export function resolveInputs(raw: RoiRaw, currency: CurrencyCode): RoiInputs {
  const out = {} as RoiInputs;
  for (const key of ROI_KEYS) {
    const r = raw[key];
    out[key] = r === undefined ? roiSpec(key, currency).def : parseField(r, key, currency);
  }
  return out;
}

export type RoiResult = {
  /** Hours the whole team spends finding and checking leads, per week. */
  teamHoursPerWeek: number;
  /** One seller's share of a 40-hour week, 0–1. */
  shareOfWeek: number;
  /** Cost of that time, per month and per year. */
  researchCostPerMonth: number;
  researchCostPerYear: number;
  /** Time + tools + outsourced, per month. */
  totalCostPerMonth: number;
  /** Everything above, divided by the qualified leads needed. Null when none are. */
  costPerLead: number | null;
  /** What handing over `handoffShare` of the research gives back. */
  hoursBackPerWeek: number;
  hoursBackPerYear: number;
  conversationsBackPerWeek: number;
  /** The research time you would stop paying for — tools and outsourcing are NOT counted as savings. */
  timeCostHandedOffPerMonth: number;
};

export function computeRoi(i: RoiInputs): RoiResult {
  const teamHoursPerWeek = i.sellers * i.researchHours;
  const monthsPerYear = 12;
  const weeksPerMonth = WORKING_WEEKS / monthsPerYear;
  const researchCostPerMonth = teamHoursPerWeek * weeksPerMonth * i.hourlyCost;
  const totalCostPerMonth = researchCostPerMonth + i.toolSpend + i.outsourcedSpend;
  const hoursBackPerWeek = (teamHoursPerWeek * i.handoffShare) / 100;
  return {
    teamHoursPerWeek,
    shareOfWeek: i.researchHours / WORK_WEEK_HOURS,
    researchCostPerMonth,
    researchCostPerYear: researchCostPerMonth * monthsPerYear,
    totalCostPerMonth,
    costPerLead: i.leadsPerMonth > 0 ? totalCostPerMonth / i.leadsPerMonth : null,
    hoursBackPerWeek,
    hoursBackPerYear: hoursBackPerWeek * WORKING_WEEKS,
    conversationsBackPerWeek: (hoursBackPerWeek * 60) / i.minutesPerConversation,
    timeCostHandedOffPerMonth: (researchCostPerMonth * i.handoffShare) / 100,
  };
}

export function formatMoney(n: number, currency: CurrencyCode): string {
  const s = Math.round(n).toLocaleString("en-GB");
  switch (currency) {
    case "SEK":
      return `${s} kr`;
    case "EUR":
      return `€${s}`;
    case "USD":
      return `$${s}`;
    case "GBP":
      return `£${s}`;
  }
}

export function formatNumber(n: number, digits = 1): string {
  const rounded = Math.round(n * 10 ** digits) / 10 ** digits;
  return rounded.toLocaleString("en-GB", { maximumFractionDigits: digits });
}

export const ROI_LABELS: Record<RoiKey, string> = {
  sellers: "People doing sales",
  researchHours: "Hours each spends finding and checking leads, per week",
  hourlyCost: "What an hour of their time costs you",
  leadsPerMonth: "Qualified leads you need per month",
  toolSpend: "Databases and list tools, per month",
  outsourcedSpend: "SDRs, agencies or freelance research, per month",
  handoffShare: "Share of that research you would hand to a scout",
  minutesPerConversation: "Minutes per conversation, including prep and notes",
};

/**
 * The plain-text version a seller can paste to a manager. Says which inputs are
 * still placeholders, because a business case that hides that is not one.
 */
export function roiSummary(
  raw: RoiRaw,
  currency: CurrencyCode,
  inputs: RoiInputs,
  r: RoiResult,
): string {
  const m = (n: number) => formatMoney(n, currency);
  const placeholders = ROI_KEYS.filter((k) => raw[k] === undefined);
  const lines = [
    "Selling-time arithmetic — worked on the Phiuto site with the reader's own inputs",
    "",
    `Team: ${inputs.sellers} ${inputs.sellers === 1 ? "person" : "people"} doing sales, ${formatNumber(inputs.researchHours)} h each per week finding and checking leads (${formatNumber(r.shareOfWeek * 100, 0)}% of a ${WORK_WEEK_HOURS}-hour week).`,
    `That is ${formatNumber(r.teamHoursPerWeek)} hours a week, worth ${m(r.researchCostPerMonth)} a month (${m(r.researchCostPerYear)} a year) at ${m(inputs.hourlyCost)} per hour.`,
    `Adding ${m(inputs.toolSpend)} in tools and ${m(inputs.outsourcedSpend)} outsourced a month, finding leads costs ${m(r.totalCostPerMonth)} a month.`,
    r.costPerLead === null
      ? "No qualified-lead target entered, so no cost per lead."
      : `At ${inputs.leadsPerMonth} qualified leads a month, one costs ${m(r.costPerLead)} all in — the price to beat.`,
    `Handing off ${inputs.handoffShare}% of the research gives back ${formatNumber(r.hoursBackPerWeek)} hours a week (${formatNumber(r.hoursBackPerYear, 0)} a year), or about ${formatNumber(r.conversationsBackPerWeek)} more ${inputs.minutesPerConversation}-minute conversations a week. At that hand-off share the time alone is worth ${m(r.timeCostHandedOffPerMonth)} a month.`,
    "",
    `Assumptions: ${WORK_WEEK_HOURS}-hour week, ${WORKING_WEEKS} working weeks a year; every research hour goes into the leads named above; tool and outsourced spend counts toward today's cost but not toward savings. No Phiuto price or yield is assumed; none is set yet.`,
    placeholders.length
      ? `Still placeholder values, not measured: ${placeholders.map((k) => ROI_LABELS[k].toLowerCase()).join("; ")}.`
      : "Every input was entered by the reader.",
  ];
  return lines.join("\n");
}

/** Only what round-trips through a share link: raw strings and a currency code. */
export type RoiShare = { currency: CurrencyCode; raw: RoiRaw };

/** Rebuild a share payload from untrusted JSON, dropping anything unexpected. */
export function sanitizeRoiShare(value: unknown): RoiShare | null {
  if (typeof value !== "object" || value === null) return null;
  const v = value as { currency?: unknown; raw?: unknown };
  const currency = CURRENCIES.find((c) => c.code === v.currency)?.code ?? "SEK";
  const raw: RoiRaw = {};
  if (typeof v.raw === "object" && v.raw !== null) {
    const src = v.raw as Record<string, unknown>;
    for (const key of ROI_KEYS) {
      const s = src[key];
      // Normalised to a clean numeric string, so a number input never holds text
      // it cannot display while the arithmetic quietly uses something else.
      if (typeof s === "string" && s.length <= 12) raw[key] = String(parseField(s, key, currency));
    }
  }
  return { currency, raw };
}
