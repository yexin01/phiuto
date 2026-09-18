/**
 * Mock data and pure generator functions for the Lead Engine internal demo.
 *
 * Ported from `repo-example/phiuto-pitch-deck/project/Phiuto Demo - Lead
 * Engine.dc.html` — the prototype's `FLEET`, `TEAM`, `PLANS`, `SIG`, `NAMES`
 * and `Component.build()` / `draftFor()` logic, translated to typed
 * TypeScript. Every name, city and number below is fictional. Nothing here
 * calls a network — nothing on this page does.
 */

/** One of the six functions the fleet is organised into. */
export type FleetFunction = {
  key: string;
  title: string;
  n: number;
  blurb: string;
  roles: { role: string; n: number }[];
  tools: string[];
  rule: string;
};

export const FLEET: FleetFunction[] = [
  {
    key: "research",
    title: "Research Analyst",
    n: 22,
    blurb: "Reads the market so you never open a registry yourself.",
    roles: [
      { role: "Registry Crawler", n: 6 },
      { role: "Filing Reader", n: 4 },
      { role: "Company Profiler", n: 5 },
      { role: "Source Ranker", n: 3 },
      { role: "Coverage Auditor", n: 4 },
    ],
    tools: ["Allabolag", "Brønnoysund", "Virk", "PRH", "Crunchbase"],
    rule: "Cites the page and the date, or the claim does not ship.",
  },
  {
    key: "sdr",
    title: "SDR",
    n: 24,
    blurb: "Finds who started moving this week, and writes the first line.",
    roles: [
      { role: "Job-Post Watcher", n: 7 },
      { role: "Funding Watcher", n: 4 },
      { role: "Incident Watcher", n: 5 },
      { role: "Opener Writer", n: 5 },
      { role: "Sequencer", n: 3 },
    ],
    tools: ["LinkedIn Jobs", "Teamtailor", "status pages", "email", "LinkedIn"],
    rule: "Stops the whole sequence the moment a human answers.",
  },
  {
    key: "se",
    title: "Sales Engineer",
    n: 16,
    blurb: "Reads their stack and tells you what to say about it.",
    roles: [
      { role: "Stack Detector", n: 5 },
      { role: "Repo Reader", n: 4 },
      { role: "Architecture Mapper", n: 3 },
      { role: "Objection Prepper", n: 4 },
    ],
    tools: ["GitHub", "Wappalyzer", "engineering docs", "job specs"],
    rule: "Never claims a vendor it cannot see on a subdomain or in a spec.",
  },
  {
    key: "revops",
    title: "RevOps",
    n: 14,
    blurb: "Keeps the data clean and the numbers honest.",
    roles: [
      { role: "Entity Matcher", n: 5 },
      { role: "Deliverability Prober", n: 3 },
      { role: "CRM Sync", n: 3 },
      { role: "Forecast Modeller", n: 3 },
    ],
    tools: ["org numbers", "SMTP probe", "HubSpot", "your closed-won set"],
    rule: "Below your confidence floor: company only, never a guessed name.",
  },
  {
    key: "ae",
    title: "AE Support",
    n: 14,
    blurb: "Preps you for the room and writes up what happened after.",
    roles: [
      { role: "Brief Writer", n: 4 },
      { role: "Meeting Prepper", n: 3 },
      { role: "Battlecard Keeper", n: 3 },
      { role: "Note Taker", n: 4 },
    ],
    tools: ["calendar", "call recordings", "competitor pages", "your deck"],
    rule: "One page. If it needs two, it was not prepped properly.",
  },
  {
    key: "cs",
    title: "CS Manager",
    n: 10,
    blurb: "Watches the ones you already won — for growth and for risk.",
    roles: [
      { role: "Health Monitor", n: 4 },
      { role: "Expansion Watcher", n: 3 },
      { role: "Churn Sentinel", n: 3 },
    ],
    tools: ["product usage", "status pages", "LinkedIn moves"],
    rule: "Flags churn risk before renewal, not at it.",
  },
];

/** The journey strip under the hero headline. */
export const JOURNEY = ["Your brief", "The plan", "Find", "Qualify", "Reach out"];

export type PlanKey = "safe" | "broad" | "lateral";

export type PlanNode = { kind: string; title: string; source: string };

export type PlanDef = {
  key: PlanKey;
  name: string;
  kicker: string;
  est: string;
  desc: string;
  nodes: PlanNode[];
};

export const PLANS: PlanDef[] = [
  {
    key: "safe",
    name: "Tight and safe",
    kicker: "Conservative",
    est: "~28 leads",
    desc: "Only companies matching your closed-won shape, only signals you named. Highest precision, smallest pool.",
    nodes: [
      { kind: "seed", title: "Nordic dev-tools companies", source: "Allabolag + Brønnoysund" },
      { kind: "filter", title: "20–200 people, Series A–C", source: "registry + Crunchbase" },
      { kind: "signal", title: "Hiring platform / SRE roles", source: "LinkedIn Jobs" },
      { kind: "enrich", title: "Find the eng decision maker", source: "LinkedIn + company site" },
      { kind: "score", title: "Score, rank, explain", source: "your step-6 weights" },
    ],
  },
  {
    key: "broad",
    name: "Broad and balanced",
    kicker: "Recommended",
    est: "~50 leads",
    desc: "Two signal branches running in parallel plus stack detection. Balanced precision, enough volume for a quarter.",
    nodes: [
      { kind: "seed", title: "Nordic dev-tools companies", source: "Allabolag + Brønnoysund" },
      { kind: "filter", title: "20–300 people, Series A–C", source: "registry + Crunchbase" },
      { kind: "signal", title: "Hiring platform / SRE roles", source: "LinkedIn Jobs" },
      { kind: "signal", title: "Funding & headcount growth", source: "Allabolag" },
      { kind: "merge", title: "Merge & dedupe", source: "domain + org number" },
      { kind: "signal", title: "Detect current stack", source: "Wappalyzer + job specs" },
      { kind: "enrich", title: "Contact + two backups", source: "LinkedIn + company site" },
      { kind: "score", title: "Score, rank, explain", source: "your step-6 weights" },
    ],
  },
  {
    key: "lateral",
    name: "Lateral and curious",
    kicker: "Exploratory",
    est: "~74 leads",
    desc: "Ignores the obvious signals. Hunts public pain — incidents, tracing commits, latency blog posts — then checks nobody sold them first.",
    nodes: [
      { kind: "seed", title: "All Nordic tech, 15+ people", source: "registries + GitHub orgs" },
      { kind: "signal", title: "Status-page incident frequency", source: "status pages + RSS" },
      { kind: "signal", title: "Tracing / latency commits", source: "GitHub" },
      { kind: "signal", title: "Talks & posts on debugging", source: "blogs + conference programmes" },
      { kind: "merge", title: "Merge & dedupe", source: "domain + org number" },
      { kind: "crosscheck", title: "No incumbent vendor", source: "Wappalyzer + job specs" },
      { kind: "enrich", title: "Contact + warm-intro paths", source: "LinkedIn + your network" },
      { kind: "score", title: "Score, rank, explain", source: "your step-6 weights" },
    ],
  },
];

export function planByKey(key: PlanKey): PlanDef {
  const plan = PLANS.find((p) => p.key === key);
  if (!plan) throw new Error(`Unknown plan: ${key}`);
  return plan;
}

/** Signal types a lead can be found by, with what each one means and where it comes from. */
export const SIGNAL_TYPES = [
  "Hiring",
  "Funding",
  "Tech stack",
  "Reliability",
  "Open source",
  "Leadership",
  "Launch",
  "Content",
] as const;
export type SignalType = (typeof SIGNAL_TYPES)[number];

export const SIG: Record<SignalType, { meaning: string; src: string[] }> = {
  Hiring: {
    meaning: "Adding people faster than they can support them",
    src: ["LinkedIn Jobs", "Teamtailor", "company careers page"],
  },
  Funding: {
    meaning: "Fresh budget, new board pressure",
    src: ["Allabolag", "Brønnoysund", "Crunchbase"],
  },
  "Tech stack": {
    meaning: "Building the thing you replace, or nothing at all",
    src: ["job requirements", "Wappalyzer", "engineering docs"],
  },
  Reliability: {
    meaning: "Public evidence that observability is hurting",
    src: ["status page", "incident RSS"],
  },
  "Open source": {
    meaning: "Engineers already solving this in the open",
    src: ["GitHub", "commit history"],
  },
  Leadership: {
    meaning: "A new owner with a mandate to change tooling",
    src: ["LinkedIn", "press release"],
  },
  Launch: {
    meaning: "New surface area to instrument",
    src: ["changelog", "product blog"],
  },
  Content: {
    meaning: "They are already talking about the problem",
    src: ["engineering blog", "conference programme"],
  },
};

export const CITIES: { city: string; cc: string; w: number }[] = [
  { city: "Stockholm", cc: "SE", w: 14 },
  { city: "Gothenburg", cc: "SE", w: 5 },
  { city: "Malmö", cc: "SE", w: 4 },
  { city: "Uppsala", cc: "SE", w: 2 },
  { city: "Oslo", cc: "NO", w: 8 },
  { city: "Trondheim", cc: "NO", w: 2 },
  { city: "Copenhagen", cc: "DK", w: 8 },
  { city: "Aarhus", cc: "DK", w: 2 },
  { city: "Helsinki", cc: "FI", w: 7 },
  { city: "Tampere", cc: "FI", w: 2 },
];

const NAMES = [
  "Kravel", "Nordhaus Labs", "Skogr", "Bitvara", "Fjordly", "Lagom Systems", "Vinter Data", "Kolla",
  "Brygga", "Strandline", "Alva Compute", "Norrbit", "Tundra Labs", "Frekvens", "Hägern", "Gnista",
  "Karta Systems", "Loppa", "Mynt Pay", "Odla", "Prisma Nord", "Rutger Labs", "Saltö", "Tjärn",
  "Ubik", "Vågen", "Wexo", "Yttre", "Ålund Tech", "Ärla", "Bjerk", "Cirkla", "Dalsjö", "Eklund Labs",
  "Fältet", "Grynna", "Havsvind", "Ilva", "Jonsered Data", "Klarhet", "Lumin Nord", "Måsen",
  "Nystart", "Orbit Kolo", "Pelago", "Qvist", "Rimfrost", "Sundby", "Torgny AI", "Vindhamn",
];
const FIRST = [
  "Anna", "Erik", "Johan", "Mira", "Oskar", "Sofia", "Lars", "Nadia", "Petter", "Elin", "Jonas",
  "Karin", "Mattias", "Tove", "Henrik", "Sara", "Nils", "Ida", "Kasper", "Freja", "Aleksi", "Ville",
  "Jenni", "Bjørn", "Ingrid", "Rasmus", "Line", "Emil", "Maja", "Teemu",
];
const LAST = [
  "Lindqvist", "Hagen", "Berg", "Nyström", "Dahl", "Sørensen", "Mäkinen", "Holm", "Ek", "Vikström",
  "Aalto", "Kristensen", "Rask", "Sundberg", "Bakke", "Öberg", "Salminen", "Lund", "Fors", "Hovland",
];

/** Deterministic PRNG (mulberry32) so the same seed always yields the same demo. */
function rngOf(seed: number): () => number {
  let t = seed + 0x6d2b79f5;
  return function rng() {
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function pick<T>(r: () => number, arr: readonly T[]): T {
  return arr[Math.floor(r() * arr.length)] as T;
}
function pickCity(r: () => number): { city: string; cc: string; w: number } {
  const total = CITIES.reduce((s, c) => s + c.w, 0);
  let x = r() * total;
  for (const c of CITIES) {
    x -= c.w;
    if (x <= 0) return c;
  }
  return CITIES[0] as { city: string; cc: string; w: number };
}
function domainOf(name: string): string {
  const base = name
    .toLowerCase()
    .replace(/[åä]/g, "a")
    .replace(/ö/g, "o")
    .replace(/ø/g, "o")
    .replace(/[^a-z0-9]/g, "");
  return base + (name.length % 3 === 0 ? ".io" : ".dev");
}
function agoLabel(d: number): string {
  return d === 0 ? "today" : d === 1 ? "yesterday" : d < 14 ? `${d} days ago` : `${Math.round(d / 7)} weeks ago`;
}
/** Fixed anchor date, so the demo's "today" never drifts between runs. */
const DEMO_TODAY = new Date(2026, 8, 9);
function dateLabel(d: number): string {
  const t = new Date(DEMO_TODAY);
  t.setDate(t.getDate() - d);
  return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

function signalText(type: SignalType, r: () => number, stage: string): string {
  switch (type) {
    case "Hiring":
      return `Posted ${2 + Math.floor(r() * 4)} platform/SRE roles in ${3 + Math.floor(r() * 6)} weeks — one asks for "distributed tracing experience"`;
    case "Funding":
      return `Raised €${3 + Math.floor(r() * 22)}M ${stage}, filed ${2 + Math.floor(r() * 7)} months ago`;
    case "Tech stack":
      return r() > 0.5
        ? "Job specs mention OpenTelemetry but no vendor — likely rolling their own"
        : "No observability vendor detectable on any subdomain";
    case "Reliability":
      return `${3 + Math.floor(r() * 8)} public incidents in 60 days, ${2 + Math.floor(r() * 3)} tagged "latency"`;
    case "Open source":
      return `${5 + Math.floor(r() * 40)} commits touching tracing or span instrumentation this quarter`;
    case "Leadership":
      return `Hired their first ${pick(r, ["VP Engineering", "Head of Platform", "Director of Infrastructure"])} ${1 + Math.floor(r() * 5)} months ago`;
    case "Launch":
      return `Shipped a public API v${1 + Math.floor(r() * 3)} with documented rate limits ${2 + Math.floor(r() * 8)} weeks ago`;
    case "Content":
      return `Engineering blog post on ${pick(r, ["debugging p99 latency", "tracing across services", "on-call load"])}, ${200 + Math.floor(r() * 900)} reactions`;
    default: {
      const never: never = type;
      return never;
    }
  }
}

export type LeadSignal = {
  type: SignalType;
  text: string;
  source: string;
  days: number;
  date: string;
  ago: string;
};

export type Lead = {
  id: string;
  company: string;
  domain: string;
  city: string;
  stage: string;
  employees: number;
  signals: LeadSignal[];
  top: LeadSignal;
  score: number;
  urgScore: number;
  urgency: "High" | "Medium" | "Low";
  namedContact: boolean;
  contactName: string;
  contactRole: string;
  contactConf: "High" | "Medium" | "Withheld";
  contactSource: string;
  contactLinks: string[];
  org: { tag: string; name: string; role: string; note: string }[];
  why: string;
  timing: string;
  risk: string;
  deal: string;
  dealBasis: string;
  similar: { name: string; note: string }[];
  approachHeadline: string;
  approach: string[];
  opener: string;
};

/**
 * Builds `n` deterministic mock leads. Same shape and reasoning `Component
 * .build()` produced in the prototype: seeded per-index, so the same run
 * always returns the same leads — the point is that the "feel" is
 * reproducible, not that a real search happened.
 */
export function buildLeads(n: number): Lead[] {
  const out: Lead[] = [];
  const count = Math.min(n, NAMES.length);
  for (let i = 0; i < count; i++) {
    const r = rngOf(i * 97 + 13);
    const name = NAMES[i] as string;
    const loc = pickCity(r);
    const stage = pick(r, ["Series A", "Series A", "Series B", "Series B", "Series C", "Seed+"]);
    const employees =
      stage === "Seed+"
        ? 18 + Math.floor(r() * 22)
        : stage === "Series A"
          ? 28 + Math.floor(r() * 60)
          : stage === "Series B"
            ? 70 + Math.floor(r() * 110)
            : 140 + Math.floor(r() * 160);

    const sigCount = 2 + Math.floor(r() * 2);
    const used: SignalType[] = [];
    const signals: LeadSignal[] = [];
    for (let k = 0; k < sigCount; k++) {
      let t = pick(r, SIGNAL_TYPES);
      let guard = 0;
      while (used.indexOf(t) >= 0 && guard++ < 8) t = pick(r, SIGNAL_TYPES);
      used.push(t);
      const days = Math.floor(r() * 96);
      signals.push({
        type: t,
        text: signalText(t, r, stage),
        source: pick(r, SIG[t].src),
        days,
        date: dateLabel(days),
        ago: agoLabel(days),
      });
    }
    signals.sort((a, b) => a.days - b.days);
    const top = signals[0] as LeadSignal;
    const recency = top.days;

    const fitBase = 58 + Math.floor(r() * 40);
    const score = Math.max(41, Math.min(97, fitBase - (employees > 260 ? 8 : 0)));
    const urgScore = Math.max(
      8,
      Math.min(99, 100 - recency + (used.indexOf("Reliability") >= 0 ? 12 : 0) - Math.floor(r() * 18)),
    );
    const urgency: Lead["urgency"] = urgScore > 74 ? "High" : urgScore > 46 ? "Medium" : "Low";
    const namedContact = score >= 62;
    const fn = pick(r, FIRST);
    const ln = pick(r, LAST);
    const contactName = namedContact ? `${fn} ${ln}` : "Company only";
    const contactRole = namedContact
      ? pick(r, ["VP Engineering", "Head of Platform", "CTO", "Director of Infrastructure", "Head of SRE", "Engineering Manager, Core"])
      : "No contact above our confidence floor";
    const contactConf: Lead["contactConf"] = namedContact ? (score > 80 ? "High" : "Medium") : "Withheld";
    const contactSource = namedContact
      ? pick(r, ["LinkedIn profile + company team page", "conference speaker bio", "GitHub commit author + team page"])
      : "—";
    const domain = domainOf(name);
    const contactLinks = namedContact
      ? [
          `${fn.toLowerCase()}.${ln.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`,
          `linkedin.com/in/${fn.toLowerCase()}-${ln.toLowerCase().replace(/[^a-z]/g, "")}`,
          r() > 0.6
            ? `github.com/${fn.toLowerCase()}${ln.toLowerCase().slice(0, 3)}`
            : `switchboard +${46 + Math.floor(r() * 3)} 8 ${100 + Math.floor(r() * 800)}`,
        ]
      : [`careers@${domain}`, "switchboard listed on site"];

    const org: Lead["org"] = [
      { tag: "Primary", name: contactName, role: contactRole, note: `${contactConf} confidence` },
      {
        tag: "Backup",
        name: `${pick(r, FIRST)} ${pick(r, LAST)}`,
        role: pick(r, ["Staff Engineer, Platform", "Head of SRE", "Tech Lead, Infrastructure"]),
        note: "signed the tracing commits",
      },
      {
        tag: "Economic",
        name: `${pick(r, FIRST)} ${pick(r, LAST)}`,
        role: pick(r, ["CTO", "CEO", "COO"]),
        note: "owns the tooling budget",
      },
    ];

    const why =
      top.type === "Hiring"
        ? "They are hiring platform and SRE people faster than they are hiring product engineers. In our closed-won set that ratio is the single best predictor: someone has been told to make reliability a function, and they have no tooling budget line yet."
        : top.type === "Funding"
          ? `A round this size at ${stage} usually comes with a board expectation of doubling engineering. Tooling decisions get made in the first two quarters after close, and they are ${Math.max(1, Math.round(recency / 30))} month(s) into that window.`
          : top.type === "Reliability"
            ? "Their own status page is the argument. Repeated latency-tagged incidents mean the pain is public, internally acknowledged and already costing someone their evenings."
            : top.type === "Open source"
              ? "Their engineers are already instrumenting spans by hand in public. That is a buy-versus-build conversation you can have with evidence instead of a pitch."
              : "The signal is softer than a hiring or funding trigger, but it is specific and recent — enough for a first touch, not enough to forecast on.";

    const timing =
      recency < 14
        ? `The freshest signal is ${top.ago}. Reach out this week while it is still the thing they are talking about internally.`
        : recency < 45
          ? `Signal is ${top.ago} — still live, but the internal conversation has probably already started without you.`
          : `Signal is ${top.ago}. Treat as nurture unless something newer lands.`;

    const risk = !namedContact
      ? "We could not confirm a decision maker above your confidence floor, so we are not inventing one. Company-only lead: worth a switchboard call, not a sequence."
      : employees > 220
        ? `At ${employees} people they likely have an incumbent vendor and a procurement process. Longer cycle, bigger deal.`
        : r() > 0.5
          ? "Two of the three signals come from the same source, so this is thinner evidence than the score suggests."
          : "No budget evidence found. They may be pre-revenue on this line and solve it with open source for another two quarters.";

    const band: [number, number] =
      employees < 40 ? [8, 14] : employees < 90 ? [14, 26] : employees < 180 ? [26, 48] : [48, 90];
    const deal = `€${band[0]}k–€${band[1]}k`;
    const dealBasis = `Based on ${employees} engineers against your published per-seat tier and two closed deals of similar size.`;
    const similar = [
      { name: NAMES[(i + 7) % NAMES.length] as string, note: `closed in ${5 + Math.floor(r() * 9)} weeks` },
      { name: NAMES[(i + 19) % NAMES.length] as string, note: `€${band[0] + 4}k, same signal` },
    ];

    const approachHeadline =
      top.type === "Hiring"
        ? "Lead with the job posts, not the product."
        : top.type === "Reliability"
          ? "Lead with their own incident history — carefully."
          : "Lead with the specific thing you saw.";
    const approach = [
      `Reference the exact artefact: ${top.text.toLowerCase().slice(0, 70)}…`,
      namedContact
        ? `Go to ${contactName.split(" ")[0]} directly; cc nobody. Their backup signed the relevant commits, so they can validate you internally.`
        : "No named contact — a switchboard call asking for the platform lead beats an email to a shared inbox.",
      "Ask for 20 minutes to compare notes on how they instrument today. Do not attach a deck to the first touch.",
    ];
    const opener =
      top.type === "Hiring"
        ? `Saw you are hiring platform engineers in ${loc.city} — the tracing line in the spec caught my eye. Are you building instrumentation in-house, or is that still on the list?`
        : top.type === "Funding"
          ? "Congratulations on the round. Most teams at your stage hit the \"we cannot see across services\" wall about two quarters in — curious whether that has started for you yet."
          : `Noticed ${top.text.toLowerCase().slice(0, 60)}. Happy to compare notes on how other ${loc.city} teams handled it — no pitch.`;

    out.push({
      id: `l${i}`,
      company: name,
      domain,
      city: loc.city,
      stage,
      employees,
      signals,
      top,
      score,
      urgScore,
      urgency,
      namedContact,
      contactName,
      contactRole,
      contactConf,
      contactSource,
      contactLinks,
      org,
      why,
      timing,
      risk,
      deal,
      dealBasis,
      similar,
      approachHeadline,
      approach,
      opener,
    });
  }
  return out;
}

/** A single simulated "unit of work" line for the run's live feed. */
export function taskFor(kind: string, source: string, company: string, r: () => number): string {
  if (kind === "seed") return `indexing ${company} · SNI 62.01 · org no. 55${1000 + Math.floor(r() * 8999)}`;
  if (kind === "filter") return `checking headcount filing · ${company}`;
  if (kind === "merge") return `deduping ${company} against 2 candidate records`;
  if (kind === "enrich") return `confirming decision maker · ${company}`;
  if (kind === "crosscheck") return `probing ${company.toLowerCase().replace(/[^a-z]/g, "")}.dev subdomains for vendor tags`;
  if (kind === "verify") return `SMTP probe · ${company}`;
  if (kind === "score") return `scoring ${company} · writing the reason`;
  if (source.indexOf("GitHub") >= 0) return `reading ${company} commit subjects · span, otel`;
  if (source.indexOf("Status") >= 0) return `parsing ${company} status feed · 60 days`;
  if (source.indexOf("Allabolag") >= 0) return `pulling ${company} accounts · last filing`;
  return `reading ${1 + Math.floor(r() * 9)} open roles at ${company}`;
}

export function taskCompany(i: number): string {
  return NAMES[i % NAMES.length] as string;
}

export const GEO_OPTIONS = ["Sweden", "Norway", "Denmark", "Finland", "Iceland", "Baltics"];
export const SHAPE_OPTIONS = [
  "Under 25 engineers", "25–200 engineers", "200+ engineers", "Series A–C", "Bootstrapped",
  "Runs microservices", "No incumbent vendor",
];
export const SIGNAL_OPTIONS = [
  "Hiring platform/SRE", "Hiring GTM heavily", "Raised in last 12mo", "Public incidents",
  "Tracing commits", "New eng leader", "Shipped public API", "Wrote about latency",
];
export const EXCLUSION_OPTIONS = [
  "Agencies & consultancies", "Companies already using Datadog", "Under 15 people",
  "Existing customers", "Anyone we contacted this year",
];
export const CRM_OPTIONS = ["HubSpot", "Pipedrive", "Salesforce", "A spreadsheet"];
export const APPROVER_OPTIONS = ["I approve every send", "Our sales lead approves", "Auto-send once drafted"];
export const TONE_OPTIONS = ["Direct", "Warm", "Technical", "Very short", "Swedish first"];

export type ExtractedField = { label: string; value: string; source: string; conf: string };

export const EXTRACTED_DEFAULTS: ExtractedField[] = [
  { label: "Company", value: "Trailmark", source: "trailmark.dev, footer + about", conf: "98%" },
  {
    label: "Product",
    value: "API observability — traces, latency and error budgets for service-to-service calls",
    source: "homepage + docs overview",
    conf: "94%",
  },
  {
    label: "Category",
    value: "Developer tooling · observability · APM adjacent",
    source: "docs, changelog, comparison pages",
    conf: "91%",
  },
  {
    label: "Who buys it",
    value: "VP Engineering or Head of Platform at a 25–200 engineer product company",
    source: "case studies + call notes PDF",
    conf: "84%",
  },
  {
    label: "Sharpest claim",
    value: "Trace a failing request across 40 services in under a minute, without adding a sidecar",
    source: "homepage hero + mockups",
    conf: "89%",
  },
  {
    label: "Price band",
    value: "From €900/mo, mid tier around €40k/yr",
    source: "Pricing & packaging v3.pdf, p.2",
    conf: "76%",
  },
  {
    label: "Who you beat",
    value: "Datadog, New Relic, and hand-rolled OpenTelemetry setups",
    source: "comparison page + discovery notes",
    conf: "88%",
  },
];

export const SAMPLE_FILES: { kind: string; name: string; size: string }[] = [
  { kind: "PDF", name: "Trailmark — product overview.pdf", size: "2.4 MB" },
  { kind: "PDF", name: "Pricing & packaging v3.pdf", size: "480 KB" },
  { kind: "PNG", name: "Dashboard mockups (4 screens).png", size: "3.1 MB" },
  { kind: "MD", name: "Discovery call notes — Q2.md", size: "61 KB" },
];

export const SAMPLE_URL = "trailmark.dev";

/** What the finished run "found" — the honest-notes list under the results narrative. */
export function runFindings(leadCount: number): string[] {
  return [
    "Hiring signals did most of the work: about half of the live signals came from job posts, and they scored highest.",
    "Status pages were the surprise — a cluster of companies with repeat latency incidents, several not caught by any other source.",
    "Crunchbase added almost nothing over Allabolag for Nordic rounds. Worth turning off to save a few euros a run.",
    `${leadCount} leads qualified. The rest fit the company shape but no person cleared the confidence floor — delivered as company-only, not guessed.`,
  ];
}

export type Channel = "email" | "linkedin" | "intro" | "call" | "sequence";

export const CHANNELS: { key: Channel; label: string }[] = [
  { key: "email", label: "Email" },
  { key: "linkedin", label: "LinkedIn" },
  { key: "intro", label: "Warm intro" },
  { key: "call", label: "Call script" },
  { key: "sequence", label: "Full sequence" },
];

/** Drafts a first-touch message for one lead on one channel, from its own evidence. */
export function draftFor(lead: Lead, channel: Channel, warmth: number, sigLine: boolean): string {
  const first = lead.contactName.split(" ")[0] as string;
  const sig = lead.top.text.replace(/^./, (c) => c.toLowerCase());

  if (channel === "email") {
    return (
      `Subject: ${warmth > 60 ? `the tracing line in your ${lead.city} job spec` : `${lead.company} + Trailmark`}\n\n` +
      `Hi ${first},\n\n` +
      `I noticed ${sig}.\n\n` +
      (warmth > 40
        ? "Most teams around your size hit the same wall in the same order: first the on-call rota gets ugly, then someone spends a sprint hand-instrumenting spans, then it stalls because nobody owns it.\n\n"
        : "") +
      `Trailmark traces a failing request across services in under a minute without a sidecar. ${lead.employees} engineers puts you in the ${lead.deal} band, so this is a small decision, not a procurement project.\n\n` +
      "Worth 20 minutes to compare notes on how you instrument today? No deck.\n\n" +
      (sigLine ? "— Sent from your Trailmark seat · reply tracking on\n" : "")
    );
  }
  if (channel === "linkedin") {
    return `Hi ${first} — saw ${sig}. I work on Trailmark (tracing across services, no sidecar). Not pitching: genuinely curious whether you are building instrumentation in-house or it is still on the list. Happy to swap notes either way.`;
  }
  if (channel === "intro") {
    const economic = lead.org[2] as Lead["org"][number];
    return (
      `Subject: intro to ${first} at ${lead.company}?\n\n` +
      `Hi — you worked with ${economic.name} (${economic.role} at ${lead.company}). ` +
      `They are ${sig.slice(0, 70)}, which is exactly the moment Trailmark helps.\n\n` +
      `Any chance you would forward the note below to ${first}? Two lines is plenty — I will take it from there.`
    );
  }
  if (channel === "call") {
    return (
      `OPENER (15s)\n"Hi ${first} — ${lead.contactRole} at ${lead.company}, right? I will be quick. I saw ${sig.slice(0, 60)} and I have one question, then you can tell me to go away."\n\n` +
      'THE QUESTION\n"When a request fails across services today — who finds it, and how long does it take?"\n\n' +
      'IF "we have it covered"\n"Fair. Who is your incumbent?" → if none: ask about the hand-rolled setup. If Datadog: end politely, log as price-blocked.\n\n' +
      'IF interest\n"20 minutes, screen share, I will show you a trace on your own stack shape. Tuesday or Thursday?"\n\n' +
      `DO NOT\nMention pricing before they name a number of engineers. Do not read the ${lead.deal} band out loud.`
    );
  }
  const economic = lead.org[2] as Lead["org"][number];
  return (
    "DAY 0 · Email — the signal note (above)\n" +
    "DAY 2 · LinkedIn — connect, no message\n" +
    "DAY 4 · LinkedIn DM — one line referencing the same signal\n" +
    "DAY 7 · Email — one new piece of evidence, no follow-up language\n" +
    "DAY 12 · Call — the script above\n" +
    `DAY 18 · Warm intro attempt via ${economic.name}\n` +
    'DAY 25 · Close the loop: "wrong time?" and stop\n\n' +
    "Stops immediately on any reply, meeting booking, or unsubscribe."
  );
}
