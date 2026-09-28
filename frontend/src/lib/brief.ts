/**
 * The brief compiler behind `BriefBuilder`.
 *
 * It is the first half of the scouting interview (`identity/02-product.md`,
 * "The scouting interview"), run by fixed rules in the visitor's browser: turn
 * what a seller typed into a seller model whose every field is marked *stated*,
 * *inferred* or *unknown*, and turn the gaps into the questions the live scout
 * would ask.
 *
 * What it is not — and the UI says so beside the output: it reads keywords, it
 * does not reason about a market, and it estimates nothing. Yield, cost and
 * duration appear at plan preview, which needs the engine. The site publishes no
 * first-party performance numbers, so none can appear here.
 *
 * Pure functions, no DOM.
 */

export type Provenance = "stated" | "inferred" | "unknown";

export const SIZE_BANDS = ["1–49", "50–249", "250–999", "1,000+"] as const;
export const GEOS = [
  "Sweden",
  "Norway",
  "Denmark",
  "Finland",
  "DACH",
  "Rest of Europe",
  "Outside Europe",
] as const;
export const PERSONAS = [
  "CEO / founder",
  "CFO / finance",
  "Sales / revenue",
  "Marketing",
  "Operations",
  "IT / security",
  "HR / people",
  "Sustainability",
  "Procurement",
] as const;

/** The fixed signal vocabulary from `identity/02-product.md`, minus the competitor view (its own field). */
export const SIGNALS = [
  { label: "Hiring for a relevant role", key: "hiring_relevant_role" },
  { label: "New regulatory obligation", key: "regulatory_obligation" },
  { label: "Funding round", key: "funding" },
  { label: "Leadership change", key: "leadership_change" },
  { label: "Expansion", key: "expansion" },
  { label: "Product launch", key: "product_launch" },
  { label: "News mention", key: "news_mention" },
] as const;

export type BriefInput = {
  offer: string;
  target: string;
  size: string;
  geo: string[];
  personas: string[];
  signals: string[];
  competitors: string;
  exclusions: string;
  goal: string;
};

export const EMPTY_BRIEF: BriefInput = {
  offer: "",
  target: "",
  size: "",
  geo: [],
  personas: [],
  signals: [],
  competitors: "",
  exclusions: "",
  goal: "",
};

export const BRIEF_LIMITS = { offer: 600, target: 600, competitors: 300, exclusions: 600, goal: 3 };

const MAX_GOAL = 500;
const DEFAULT_GOAL = 50;
const MAX_LIST = 12;
const MAX_ITEM = 60;

/** Pull one string field out of untrusted JSON, capped. */
function str(v: unknown, max: number): string {
  return typeof v === "string" ? v.slice(0, max) : "";
}

/** Keep only values that are real chips — a share link is untrusted input. */
function pick(v: unknown, allowed: readonly string[]): string[] {
  if (!Array.isArray(v)) return [];
  return allowed.filter((a) => v.includes(a));
}

/** Rebuild a brief from untrusted JSON (a share link, localStorage). Null if it is not an object. */
export function sanitizeBrief(value: unknown): BriefInput | null {
  if (typeof value !== "object" || value === null) return null;
  const v = value as Record<string, unknown>;
  const size = (SIZE_BANDS as readonly string[]).includes(v.size as string) ? (v.size as string) : "";
  return {
    offer: str(v.offer, BRIEF_LIMITS.offer),
    target: str(v.target, BRIEF_LIMITS.target),
    size,
    geo: pick(v.geo, GEOS),
    personas: pick(v.personas, PERSONAS),
    signals: pick(
      v.signals,
      SIGNALS.map((s) => s.label),
    ),
    competitors: str(v.competitors, BRIEF_LIMITS.competitors),
    exclusions: str(v.exclusions, BRIEF_LIMITS.exclusions),
    goal: str(v.goal, 12).replace(/\D/g, "").slice(0, BRIEF_LIMITS.goal),
  };
}

/** Comma, semicolon or newline separated names → a trimmed, de-duplicated list. */
export function parseList(s: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of s.split(/[\n,;]+/)) {
    const item = part.trim().replace(/\s+/g, " ").slice(0, MAX_ITEM);
    const k = item.toLowerCase();
    if (item && !seen.has(k)) {
      seen.add(k);
      out.push(item);
    }
    if (out.length >= MAX_LIST) break;
  }
  return out;
}

const words = (s: string) => s.trim().split(/\s+/).filter(Boolean).length;
const oneLine = (s: string) => s.trim().replace(/\s+/g, " ");

export type FieldKey =
  | "offer"
  | "target"
  | "size"
  | "geography"
  | "persona"
  | "signals"
  | "competitors"
  | "exclusions"
  | "goal";

export type ModelField = {
  key: FieldKey;
  label: string;
  value: string;
  status: Provenance;
  /** Why an inferred value was inferred, or a caveat on a stated one. */
  note?: string;
};

export type Question = { field: FieldKey; ask: string; assumption: string };

export type Market = "unspecified" | "sweden" | "sweden-plus" | "nordics" | "outside";

export type BriefModel = {
  ready: boolean;
  fields: ModelField[];
  counts: Record<Provenance, number>;
  /** Every question, in fixed field order. The UI shows the first few. */
  questions: Question[];
  market: { kind: Market; note: string };
  criteria: string[];
  plan: { rung: string; title: string; detail: string }[];
  wontAttempt: string[];
};

/** Offer keywords → the buyer they usually imply. Deliberately small and blunt. */
const PERSONA_RULES: { re: RegExp; personas: string[] }[] = [
  {
    re: /\b(csrd|esg|sustainab\w*|carbon|emission\w*|climate)\b/i,
    personas: ["Sustainability", "CFO / finance"],
  },
  { re: /\b(payroll|hr|recruit\w*|talent acquisition|onboarding)\b/i, personas: ["HR / people"] },
  {
    re: /\b(security|cyber\w*|soc ?2|iso ?27001|nis2|gdpr|compliance)\b/i,
    personas: ["IT / security"],
  },
  {
    re: /\b(invoice\w*|accounting|bookkeep\w*|erp|treasury|finance|audit\w*|expense\w*)\b/i,
    personas: ["CFO / finance"],
  },
  { re: /\b(crm|sales|outbound|revenue)\b/i, personas: ["Sales / revenue"] },
  { re: /\b(marketing|seo|brand\w*|campaign\w*)\b/i, personas: ["Marketing"] },
  {
    re: /\b(logistic\w*|warehouse|supply chain|fleet|maintenance|manufactur\w*|production)\b/i,
    personas: ["Operations"],
  },
  { re: /\b(procure\w*|sourcing)\b/i, personas: ["Procurement"] },
];

/**
 * Geography is only read from a plain "in Sweden", or "Swedish companies" in the
 * target — never from a bare "Swedish", which could describe the seller
 * ("a Swedish startup selling to US retailers"). Whatever these find is marked
 * inferred and carried into the market note and criteria as an assumption.
 */
const SWEDEN_IN_RE = /\b(?:in|across|within|throughout)\s+(?:sweden|sverige)\b/i;
const SWEDEN_ADJ_RE =
  /\bswedish\s+(?:compan(?:y|ies)|firms?|businesses|organi[sz]ations|manufacturers|retailers|smes?|smbs?)\b/i;

const REGULATORY_RE =
  /\b(csrd|nis2|ai act|directive|new regulations?|regulatory (?:requirements?|deadlines?|changes?|obligations?)|reporting obligations?)\b/i;

/**
 * Vague size words → the band the scout would otherwise assume. Phrases, not
 * single words: a bare "large" or "small" describes models, parts and teams as
 * often as companies.
 */
const SIZE_WORDS: { re: RegExp; band: string }[] = [
  { re: /\b(mid[- ]?sized?|midsize|mid[- ]market|smes?|smbs?)\b/i, band: "50–249" },
  { re: /\bsmall (?:businesses|business|companies|firms)\b/i, band: "1–49" },
  {
    re: /\b(?:(?:large|big) (?:companies|enterprises|firms|corporations|businesses)|enterprises)\b/i,
    band: "1,000+",
  },
];

function classifyMarket(geo: string[]): { kind: Market; note: string } {
  if (geo.length === 0) {
    return {
      kind: "unspecified",
      note: "No geography given. Phiuto starts in Sweden, so that is where a first run would be.",
    };
  }
  const hasSweden = geo.includes("Sweden");
  if (hasSweden && geo.length === 1) {
    return { kind: "sweden", note: "Inside Phiuto's first market." };
  }
  if (hasSweden) {
    return {
      kind: "sweden-plus",
      note: "Sweden is Phiuto's first market. A first run would cover Sweden; the other markets come later.",
    };
  }
  if (geo.every((g) => g === "Norway" || g === "Denmark" || g === "Finland")) {
    return {
      kind: "nordics",
      note: "The Nordics come after Sweden. The brief is still worth writing; Phiuto's first runs are in Sweden.",
    };
  }
  return {
    kind: "outside",
    note: "Outside Phiuto's first market (Sweden). The brief still works as a plan; Phiuto's first runs are in Sweden.",
  };
}

/** Compile a brief. Never throws, and never invents a value the seller did not give or a rule did not read. */
export function compileBrief(b: BriefInput): BriefModel {
  const offer = oneLine(b.offer);
  const target = oneLine(b.target);
  const text = `${offer} ${target}`;
  const fields: ModelField[] = [];
  const questions: Question[] = [];
  const ask = (field: FieldKey, q: string, assumption: string) =>
    questions.push({ field, ask: q, assumption });

  // Offer
  if (!offer) {
    fields.push({ key: "offer", label: "Offer", value: "—", status: "unknown" });
    ask("offer", "What do you sell, in one plain sentence?", "None — there is nothing to plan from.");
  } else {
    fields.push({ key: "offer", label: "Offer", value: offer, status: "stated" });
    if (words(offer) < 4) {
      ask(
        "offer",
        `“${offer}” names a category, not an offer. What problem does it solve, and what do buyers use instead today?`,
        "I would search on the category name alone, which finds everyone and no one.",
      );
    }
  }

  // Target
  if (!target) {
    fields.push({ key: "target", label: "Target companies", value: "—", status: "unknown" });
    ask(
      "target",
      "Which companies buy it — a sector, a situation, anything they have in common?",
      "I would start from every company in the size and geography you gave: a much larger, weaker list.",
    );
  } else {
    fields.push({ key: "target", label: "Target companies", value: target, status: "stated" });
  }

  // Size
  if (b.size) {
    fields.push({ key: "size", label: "Company size", value: `${b.size} employees`, status: "stated" });
  } else {
    const hit = SIZE_WORDS.map((w) => ({ w, m: text.match(w.re) }))
      .filter((x) => x.m)
      .sort((a, b) => (a.m?.index ?? 0) - (b.m?.index ?? 0))[0];
    if (hit?.m) {
      fields.push({
        key: "size",
        label: "Company size",
        value: `${hit.w.band} employees`,
        status: "inferred",
        note: `You wrote “${hit.m[0]}”.`,
      });
      ask(
        "size",
        `“${hit.m[0]}” — which size band do you mean?`,
        `I would read it as ${hit.w.band} employees.`,
      );
    } else {
      fields.push({ key: "size", label: "Company size", value: "—", status: "unknown" });
      ask(
        "size",
        "How big are the companies you sell to — employees, or turnover?",
        "None. I would leave size open and say so in the gap report.",
      );
    }
  }

  // Geography — chips win; failing that, a plain "in Sweden" is read (and flagged), nothing more.
  const swedenMention = b.geo.length
    ? null
    : (text.match(SWEDEN_IN_RE) ?? target.match(SWEDEN_ADJ_RE));
  const geoList = b.geo.length ? b.geo : swedenMention ? ["Sweden"] : [];
  const market = swedenMention
    ? {
        kind: "sweden" as Market,
        note: "Read from your text, not stated: Sweden, Phiuto's first market. Confirm it.",
      }
    : classifyMarket(geoList);
  if (b.geo.length) {
    fields.push({ key: "geography", label: "Geography", value: b.geo.join(", "), status: "stated" });
  } else if (swedenMention) {
    fields.push({
      key: "geography",
      label: "Geography",
      value: "Sweden",
      status: "inferred",
      note: `You wrote “${swedenMention[0]}”.`,
    });
    ask("geography", "Sweden only, or wider?", "Sweden only — it is where Phiuto starts.");
  } else {
    fields.push({ key: "geography", label: "Geography", value: "—", status: "unknown" });
    ask(
      "geography",
      "Where are the companies — Sweden, the Nordics, wider?",
      "Sweden, because that is where Phiuto starts.",
    );
  }

  // Persona
  if (b.personas.length) {
    fields.push({ key: "persona", label: "Who buys", value: b.personas.join(", "), status: "stated" });
    if (b.personas.length > 1) {
      ask(
        "persona",
        `Of ${b.personas.join(" and ")}, who is the first contact — and who is the sponsor?`,
        `I would start with ${b.personas[0]}.`,
      );
    }
  } else {
    const rules = PERSONA_RULES.map((r) => ({ r, m: offer.match(r.re) })).filter((x) => x.m);
    const inferred = [...new Set(rules.flatMap((x) => x.r.personas))].slice(0, 3);
    if (inferred.length) {
      fields.push({
        key: "persona",
        label: "Who buys",
        value: inferred.join(", "),
        status: "inferred",
        note: `Read from “${rules[0].m?.[0]}” in your offer.`,
      });
      ask(
        "persona",
        `Is the buyer ${inferred.join(" or ")}? And who blocks the deal?`,
        `I would target ${inferred[0]} first.`,
      );
    } else {
      fields.push({ key: "persona", label: "Who buys", value: "—", status: "unknown" });
      ask(
        "persona",
        "Who decides, who influences and who blocks at the buying company?",
        "I would look for the most senior owner of the problem I can identify.",
      );
    }
  }

  // Signals
  if (b.signals.length) {
    fields.push({ key: "signals", label: "Buying signals", value: b.signals.join(", "), status: "stated" });
  } else {
    const reg = text.match(REGULATORY_RE);
    if (reg) {
      fields.push({
        key: "signals",
        label: "Buying signals",
        value: "New regulatory obligation",
        status: "inferred",
        note: `“${reg[0]}” suggests a regulatory trigger.`,
      });
      ask(
        "signals",
        "Is a regulation the trigger — or do hiring, funding or a change of leadership matter as much?",
        "I would look for companies newly in scope of the rule.",
      );
    } else {
      fields.push({ key: "signals", label: "Buying signals", value: "—", status: "unknown" });
      ask(
        "signals",
        "What makes a company buy now — hiring, a new rule, a funding round, a change of leadership?",
        "I would look for job posts and news that name your problem.",
      );
    }
  }

  // Competitors
  const competitors = parseList(b.competitors);
  if (competitors.length) {
    fields.push({ key: "competitors", label: "Competitors", value: competitors.join(", "), status: "stated" });
  } else {
    fields.push({ key: "competitors", label: "Competitors", value: "—", status: "unknown" });
    ask(
      "competitors",
      "Who do you lose to? I will look for their footprint at each lead.",
      "None — I would skip the competitor view.",
    );
  }

  // Exclusions
  const exclusions = parseList(b.exclusions);
  if (exclusions.length) {
    fields.push({ key: "exclusions", label: "Exclusions", value: exclusions.join(", "), status: "stated" });
  } else {
    fields.push({ key: "exclusions", label: "Exclusions", value: "—", status: "unknown" });
    ask(
      "exclusions",
      "Which companies should I skip — current customers, competitors, open deals?",
      "None. You might be handed your own customers.",
    );
  }

  // Definition of done
  const typed = Number.parseInt(b.goal.trim(), 10);
  const goalStated = Number.isFinite(typed) && typed >= 1;
  const goal = goalStated ? Math.min(typed, MAX_GOAL) : DEFAULT_GOAL;
  const goalNote = goalStated
    ? typed > MAX_GOAL
      ? `This builder stops at ${MAX_GOAL}.`
      : undefined
    : `A default of ${DEFAULT_GOAL} — no number given.`;
  fields.push({
    key: "goal",
    label: "Definition of done",
    value: `${goal} qualified ${goal === 1 ? "lead" : "leads"}`,
    status: goalStated ? "stated" : "inferred",
    ...(goalNote ? { note: goalNote } : null),
  });

  const counts: Record<Provenance, number> = { stated: 0, inferred: 0, unknown: 0 };
  for (const f of fields) counts[f.status] += 1;

  const persona = fields.find((f) => f.key === "persona")!;
  const signals = fields.find((f) => f.key === "signals")!;
  const size = fields.find((f) => f.key === "size")!;
  // An inferred value carried into the criteria or plan keeps its tag: the
  // seller model promises stated / inferred / unknown, and the export must too.
  const tagged = (f: ModelField, v = f.value) => (f.status === "inferred" ? `${v} (inferred)` : v);
  const personaText = persona.status === "unknown" ? "decision-maker" : tagged(persona);
  const geoText = b.geo.length
    ? b.geo.join(", ")
    : swedenMention
      ? "Sweden (inferred — confirm)"
      : "Sweden (assumed — see the questions)";
  const signalText = tagged(signals, signals.value.toLowerCase());
  const companies = goal === 1 ? "company" : "companies";

  const criteria = [
    `${goal} ${companies}${target ? ` — ${target}` : ""}${size.status === "unknown" ? "" : `, ${tagged(size)}`}; geography: ${geoText}; ${exclusions.length ? `none of the ${exclusions.length} you excluded` : "none on your exclusion list"}.`,
    `A named person at each — ${personaText} — with a role dated by a public professional source.`,
    "A work contact route for each, read from where the employer published it — or an explicit statement that none is published.",
    "At least 90% confidence on company fit and the person's current role. Anything below is reported as a gap, not rounded up.",
    signals.status === "unknown"
      ? "Buying signals: decided in the interview, before anything runs."
      : `At least one evidenced signal (${signalText}) on every lead marked warm.`,
    "Freshness: role confirmed within 6 months, company data within 12.",
    `If fewer than ${goal} truly fit, you get the ones that do and a gap report saying why — never a padded list.`,
  ];

  const plan = [
    {
      rung: "A",
      title: "Build the company universe",
      detail: `Company registers (size, sector, legal form), public reports and industry lists${target ? `, filtered to: ${target}` : ""}.`,
    },
    {
      rung: "B",
      title: "Find the people",
      detail: `Company websites, press and filings, looking for ${persona.status === "unknown" ? "the most senior owner of the problem" : `these roles: ${tagged(persona)}`}. Professional profiles are read only to confirm and date a role already found — never to discover people.`,
    },
    {
      rung: "C",
      title: "Signals and competitor view",
      detail: `Job posts, news and report metadata${signals.status === "unknown" ? "" : ` for ${signalText}`}.${competitors.length ? ` Footprints of ${competitors.join(", ")} at each lead.` : ""}`,
    },
    {
      rung: "D",
      title: "Verify",
      detail:
        "A second, independent source for company fit and current role. What cannot be corroborated is delivered as a gap.",
    },
  ];

  const wontAttempt = [
    "Anything behind Phiuto's own logins.",
    "A contact route that would have to be guessed — no email-pattern guessing, no purchased or appended contact data, no mobile numbers.",
    "Personal details the employer did not publish professionally.",
    "Paid data — unless you enable it at a checkpoint.",
    "Sending anything. Phiuto drafts; you decide.",
  ];

  return {
    ready: fields[0].status !== "unknown",
    fields,
    counts,
    questions,
    market,
    criteria,
    plan,
    wontAttempt,
  };
}

export const BRIEF_DISCLAIMER =
  "A first pass compiled in your browser by fixed rules — not the scout itself. It reads keywords; it does not reason about your market, and it estimates nothing. Yield, cost and duration are shown at plan preview, before anything is spent.";

/** The brief as Markdown — paste it into a doc, a ticket, or a message. */
export function briefToMarkdown(m: BriefModel): string {
  const L: string[] = [];
  L.push("# Scouting brief", "", `_${BRIEF_DISCLAIMER}_`, "", "## Seller model", "");
  for (const f of m.fields) {
    L.push(`- **${f.label}** — ${f.value} \`[${f.status}]\`${f.note ? ` — ${f.note}` : ""}`);
  }
  L.push("", `Market: ${m.market.note}`);
  if (m.questions.length) {
    L.push("", "## What the scout would ask", "");
    m.questions.forEach((q, i) => L.push(`${i + 1}. ${q.ask} _Assumption otherwise: ${q.assumption}_`));
  }
  if (m.ready) {
    L.push("", "## Definition of done (default thresholds)", "", ...m.criteria.map((c) => `- ${c}`));
    L.push("", "## Search plan", "");
    for (const p of m.plan) L.push(`- **${p.rung} — ${p.title}.** ${p.detail}`);
    L.push("", "Expected yield, cost and duration: shown at plan preview, before anything is spent.");
    L.push("", "## Will not be attempted", "", ...m.wontAttempt.map((w) => `- ${w}`));
  }
  return L.join("\n");
}

/** The same content as JSON, for anything that would rather parse than read. */
export function briefToJson(input: BriefInput, m: BriefModel): string {
  return JSON.stringify(
    {
      schema: "phiuto.brief/1",
      note: BRIEF_DISCLAIMER,
      input,
      model: {
        fields: m.fields,
        market: m.market,
        questions: m.questions,
        definition_of_done: m.ready ? m.criteria : [],
        plan: m.ready ? m.plan : [],
        wont_attempt: m.ready ? m.wontAttempt : [],
      },
    },
    null,
    2,
  );
}
