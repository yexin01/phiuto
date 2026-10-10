/**
 * Mock data and pure generator functions for the Lead Engine internal demo.
 *
 * Ported from `repo-example/phiuto-pitch-deck/project/Phiuto Demo - Lead
 * Engine.dc.html` — the prototype's `FLEET`, `TEAM`, `PLANS`, `SIG`, `NAMES`
 * and `Component.build()` / `draftFor()` logic, translated to typed
 * TypeScript. Every name, city and number below is fictional. Nothing here
 * calls a network — nothing on this page does.
 */

import {
  type CompositeIntent,
  type IntentConvictionTier,
  type WarmPathConnection,
  type WarmPathVector,
  type AccountSwarm,
  type SwarmStep,
  type SwarmChannel,
  type DeliverabilityAuditResult,
  type TerritoryMarketSize,
  calculateCompositeIntent,
  buildWarmPathGraph,
  buildSwarmCadence,
  auditDeliverability,
  calculateTerritoryWhitespace,
} from "./gtmIntelligence.ts";

export {
  calculateCompositeIntent,
  buildWarmPathGraph,
  buildSwarmCadence,
  auditDeliverability,
  calculateTerritoryWhitespace,
};

export type {
  CompositeIntent,
  IntentConvictionTier,
  WarmPathConnection,
  WarmPathVector,
  AccountSwarm,
  SwarmStep,
  SwarmChannel,
  DeliverabilityAuditResult,
  TerritoryMarketSize,
};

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
    blurb: "Concept, not built. Finds who started moving this week; Phiuto sends no messages.",
    roles: [
      { role: "Job-Post Watcher", n: 7 },
      { role: "Funding Watcher", n: 4 },
      { role: "Incident Watcher", n: 5 },
      { role: "Opener Writer", n: 5 },
      { role: "Sequencer", n: 3 },
    ],
    tools: ["LinkedIn Jobs", "Teamtailor", "status pages", "email", "LinkedIn"],
    rule: "Concept: a human stays in charge of every message.",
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
  url?: string | undefined;
  resourceLabel?: string | undefined;
  verified?: boolean | undefined;
};

export type TechStackItem = {
  name: string;
  category: string;
  status: string;
  evidence: string;
  url?: string | undefined;
};

export type WhyFactor = {
  title: string;
  detail: string;
  metric?: string | undefined;
  source: string;
  url?: string | undefined;
};

export type WhyNotRisk = {
  risk: string;
  severity: "high" | "medium" | "low";
  evidence: string;
  counterStrategy: string;
};

export type LeadResources = {
  websiteUrl: string;
  careersUrl: string;
  registryName: string;
  registryOrgNr: string;
  registryUrl: string;
  statusPageUrl?: string | undefined;
  githubRepoUrl?: string | undefined;
  linkedinCompanyUrl?: string | undefined;
};

export type LeadContactResources = {
  email: string;
  linkedinUrl: string;
  githubUrl?: string | undefined;
  phone?: string | undefined;
};

export type SignalDecayStatus = "fresh" | "active" | "cooling";

export type TimingWindow = {
  detectedAt: string;
  daysRemaining: number;
  decayStatus: SignalDecayStatus;
  triggerMilestone: string;
  confidenceRetention: number;
};

export type CommitteeRoleCategory =
  | "economic_buyer"
  | "champion"
  | "evaluator"
  | "governance_gate";

export type BuyingCommitteeMember = {
  id: string;
  roleCategory: CommitteeRoleCategory;
  categoryLabel: string;
  name: string;
  title: string;
  directEmail?: string | undefined;
  linkedinUrl?: string | undefined;
  githubUrl?: string | undefined;
  phone?: string | undefined;
  coreKpi: string;
  personaHook: string;
  primaryObjection: string;
  counterNarrative: string;
};

export type MigrationFrictionLevel = "low" | "medium" | "high";

export type DisplacementPlaybook = {
  incumbentVendor: string;
  incumbentCategory: "Legacy APM" | "Log Aggregator" | "Cloud Native" | "DIY In-House";
  estimatedRenewalQuarter: string;
  contractVulnerability: string;
  frictionLevel: MigrationFrictionLevel;
  wedgeStrategy: string;
  coExistencePath: string;
  technicalPayoff: string;
};

export type EconomicImpact = {
  baselineAnnualApmSpendEur: number;
  projectedSavingsEur: number;
  projectedSavingsPercent: number;
  paybackPeriodWeeks: number;
  engineeringHeadcount: number;
  estimatedMicroserviceCount: number;
  calculationBasis: string;
};

export type DisqualificationAuditRecord = {
  companyName: string;
  domain: string;
  disqualifiedAt: string;
  failedCriterionId: string;
  reasonCategory: "Non-Operating" | "Wrong Geo" | "Headcount Out of Bounds" | "No Detectable Cloud Stack";
  verbatimEvidence: string;
  sourceUrl: string;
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
  // Enhanced insight & grounding fields:
  signalCategory: "Hiring" | "Incidents" | "Funding" | "Tech stack" | "Leadership" | "Open source";
  techStack: TechStackItem[];
  whyFactors: WhyFactor[];
  whyNotRisks: WhyNotRisk[];
  resources: LeadResources;
  contactResources?: LeadContactResources | undefined;
  // Next-Gen Capabilities:
  timingWindow: TimingWindow;
  buyingCommittee: BuyingCommitteeMember[];
  displacementPlaybook: DisplacementPlaybook;
  economicImpact: EconomicImpact;
  compositeIntent: CompositeIntent;
  warmPath: WarmPathConnection[];
  swarmCadence: AccountSwarm;
  deliverability: DeliverabilityAuditResult;
};

function slugOf(name: string): string {
  return name
    .toLowerCase()
    .replace(/[åä]/g, "a")
    .replace(/ö/g, "o")
    .replace(/ø/g, "o")
    .replace(/[^a-z0-9]/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

function registryDetails(domain: string, cc: string, r: () => number) {
  const baseSlug = domain.replace(/\.[a-z]+$/, "");
  if (cc === "SE") {
    const org = `556${100 + Math.floor(r() * 899)}-${1000 + Math.floor(r() * 8999)}`;
    return {
      registryName: "Bolagsverket / Allabolag",
      registryOrgNr: org,
      registryUrl: `//www.allabolag.se/foretag/${baseSlug}/${org.replace("-", "")}`,
    };
  }
  if (cc === "NO") {
    const org = `9${10 + Math.floor(r() * 89)} ${100 + Math.floor(r() * 899)} ${100 + Math.floor(r() * 899)}`;
    return {
      registryName: "Brønnøysundregistrene",
      registryOrgNr: org,
      registryUrl: `//w2.brreg.no/enhet/sok/detalj.jsp?orgnr=${org.replace(/\s/g, "")}`,
    };
  }
  if (cc === "DK") {
    const org = `DK ${10000000 + Math.floor(r() * 89999999)}`;
    return {
      registryName: "Virk Central Business Register",
      registryOrgNr: org,
      registryUrl: `//datacvr.virk.dk/enhed/virksomhed/${org.replace(/\D/g, "")}`,
    };
  }
  const org = `${1000000 + Math.floor(r() * 8999999)}-${Math.floor(r() * 9)}`;
  return {
    registryName: "PRH / YTJ Registry",
    registryOrgNr: org,
    registryUrl: `//tietopalvelu.ytj.fi/yritystiedot.aspx?yavain=${org.replace("-", "")}`,
  };
}

function signalUrl(type: SignalType, domain: string, slug: string, r: () => number): string {
  switch (type) {
    case "Hiring":
      return `https://www.linkedin.com/jobs/view/${3920000000 + Math.floor(r() * 70000000)}`;
    case "Funding":
      return `//www.allabolag.se/foretag/${slug}`;
    case "Reliability":
      return `//status.${domain}/incidents`;
    case "Open source":
      return `https://github.com/${slug}/service-core/commits`;
    case "Tech stack":
      return `https://github.com/${slug}/infrastructure`;
    case "Leadership":
      return `https://www.linkedin.com/company/${slug}`;
    case "Launch":
      return `//${domain}/docs/api`;
    case "Content":
      return `//${domain}/blog/scaling-microservices`;
    default:
      return `//${domain}`;
  }
}

function signalLabel(type: SignalType): string {
  switch (type) {
    case "Hiring":
      return "LinkedIn Job Spec";
    case "Funding":
      return "Corporate Registry Filing";
    case "Reliability":
      return "Public Status & Incident Log";
    case "Open source":
      return "GitHub Commit History";
    case "Tech stack":
      return "Engineering Repo Manifest";
    case "Leadership":
      return "Executive Announcement";
    case "Launch":
      return "Public API Documentation";
    case "Content":
      return "Engineering Blog Post";
    default:
      return "Public Web Source";
  }
}

function techStackOf(r: () => number, domain: string, slug: string, topType: SignalType): TechStackItem[] {
  const items: TechStackItem[] = [];

  if (topType === "Open source" || topType === "Hiring" || r() > 0.3) {
    items.push({
      name: "OpenTelemetry SDK",
      category: "Observability",
      status: "In-house SDK instrumentation",
      evidence: `Extracted from github.com/${slug}/service-core: go.opentelemetry.io/otel imported across 14 packages.`,
      url: `https://github.com/${slug}/service-core`,
    });
  } else {
    items.push({
      name: "Prometheus & Grafana",
      category: "Observability",
      status: "Metrics collector (Self-hosted)",
      evidence: "Prometheus metrics scrape annotations found on k8s ingress manifests.",
      url: `https://github.com/${slug}/infrastructure`,
    });
  }

  items.push({
    name: "Kubernetes (EKS / GKE)",
    category: "Infrastructure",
    status: "Production microservices cluster",
    evidence: "Helm charts and k8s deployment configs public in engineering repo.",
    url: `https://github.com/${slug}/infrastructure`,
  });

  items.push({
    name: "Apache Kafka",
    category: "Event Streaming",
    status: "High-throughput event bus",
    evidence: "Job specs require experience with distributed event streams and consumer lag monitoring.",
    url: `https://www.linkedin.com/jobs/view/${3920000000 + Math.floor(r() * 70000000)}`,
  });

  if (r() > 0.45) {
    items.push({
      name: "Datadog (Legacy Agent)",
      category: "Incumbent APM",
      status: "Renewal / review window",
      evidence: "Datadog agent tags detected on legacy subdomains; job specs cite custom metrics bill fatigue.",
      url: `https://${domain}`,
    });
  } else {
    items.push({
      name: "Zero Commercial APM",
      category: "Incumbent APM",
      status: "Absence verified",
      evidence: "Zero third-party APM or monitoring script tags detected across all probed subdomains.",
      url: `https://${domain}`,
    });
  }

  return items;
}

function whyFactorsOf(
  domain: string,
  top: LeadSignal,
  stage: string,
  employees: number,
  loc: { city: string },
): WhyFactor[] {
  const factors: WhyFactor[] = [];

  let trigTitle = "Active Platform & SRE Hiring Surge";
  let trigMetric = "3 open roles";
  if (top.type === "Reliability") {
    trigTitle = "Public Outage & Latency Escalation";
    trigMetric = "4 latency events";
  } else if (top.type === "Funding") {
    trigTitle = `${stage} Growth Mandate & Tooling Window`;
    trigMetric = `${stage} close`;
  } else if (top.type === "Open source") {
    trigTitle = "In-House Instrumentation Fatigue";
    trigMetric = "Active commits";
  }

  factors.push({
    title: trigTitle,
    detail: `${top.text}. In our closed-won archetype, this specific trigger marks the exact 60-day window where engineering leadership selects their observability vendor.`,
    metric: trigMetric,
    source: top.source,
    url: top.url,
  });

  factors.push({
    title: "High-Throughput Microservice Architecture",
    detail: `${employees} engineers shipping distributed services across ${loc.city}. Scaling past 30 microservices without automated distributed tracing creates cascading blind spots during production releases.`,
    metric: `${employees} staff`,
    source: "Bolagsverket & Engineering analysis",
    url: `https://${domain}`,
  });

  const budgetBand = employees < 40 ? "€8k–€14k" : employees < 90 ? "€14k–€26k" : employees < 180 ? "€26k–€48k" : "€48k–€90k";
  factors.push({
    title: "Direct Discretionary Tooling Authority",
    detail: `At ${stage} and ${employees} headcount, the infrastructure tooling budget is held directly by VP/Head of Engineering without requiring prolonged board or central procurement gates.`,
    metric: `${budgetBand} ARR`,
    source: "Closed-won Nordic benchmark data",
    url: `https://${domain}`,
  });

  return factors;
}

function whyNotRisksOf(
  employees: number,
  namedContact: boolean,
  contactName: string,
): WhyNotRisk[] {
  const risks: WhyNotRisk[] = [];

  risks.push({
    risk: "Incumbent APM inertia (Datadog/CloudWatch legacy footprint)",
    severity: employees > 120 ? "high" : "medium",
    evidence: "Job specs reference legacy monitoring pipelines; team likely has an existing annual contract in place.",
    counterStrategy: "Do not pitch a rip-and-replace. Position Trailmark as zero-sidecar Otel ingestion that runs alongside Datadog and cuts high-cardinality metrics costs by 60%.",
  });

  risks.push({
    risk: "Strong DIY / In-house engineering bias",
    severity: "medium",
    evidence: "Public GitHub commits indicate senior engineers enjoy writing custom OpenTelemetry span wrappers.",
    counterStrategy: "Compliment their OpenTelemetry foundation. Frame Trailmark as the backend storage and query layer that ingests their exact custom spans with zero SDK rewrites.",
  });

  if (!namedContact) {
    risks.push({
      risk: "Decision maker unconfirmed above confidence floor",
      severity: "high",
      evidence: "Public pages do not publish the direct email or line for the Head of Infrastructure; switchboard listed only.",
      counterStrategy: "Treat as company-only lead: reach out via telephone switchboard or engage their backup staff engineer contributor on GitHub.",
    });
  } else {
    risks.push({
      risk: "Procurement threshold for mid-market engineering teams",
      severity: employees > 160 ? "medium" : "low",
      evidence: `At ${employees} employees, purchases above €20k may require finance review.`,
      counterStrategy: `Structure initial pilot in the €14k departmental tier to keep approval within ${contactName.split(" ")[0]}'s direct credit card or signing threshold.`,
    });
  }

  return risks;
}

export function calculateTimingWindow(
  top: LeadSignal,
  category: Lead["signalCategory"]
): TimingWindow {
  const daysAgo = top.days;
  const now = new Date("2026-10-03T22:00:00Z").getTime();
  const detectedAt = new Date(now - daysAgo * 24 * 60 * 60 * 1000).toISOString().split("T")[0] as string;

  const windowDurations: Record<Lead["signalCategory"], { totalDays: number; milestone: string }> = {
    Incidents: { totalDays: 14, milestone: "Post-incident review & architecture stability cycle active" },
    "Tech stack": { totalDays: 21, milestone: "Active OpenTelemetry migration branch detected in public repo" },
    Hiring: { totalDays: 35, milestone: "Candidate interviewing loop / 3 SRE openings unfilled" },
    Funding: { totalDays: 60, milestone: "New capital allocation window / discretionary tooling budget unlocked" },
    Leadership: { totalDays: 45, milestone: "New engineering leadership 90-day vendor review window" },
    "Open source": { totalDays: 30, milestone: "OpenTelemetry contributor PR cycle active" },
  };

  const config = windowDurations[category] ?? { totalDays: 28, milestone: "Active market evaluation window" };
  const daysRemaining = Math.max(1, config.totalDays - daysAgo);

  const halfLife = config.totalDays / 2;
  const safeDaysAgo = Math.max(0, daysAgo);
  const confidenceRetention = Math.max(0.1, Number(Math.exp((-0.693 * safeDaysAgo) / halfLife).toFixed(2)));

  let decayStatus: SignalDecayStatus = "fresh";
  if (confidenceRetention < 0.45 || daysRemaining <= 3) {
    decayStatus = "cooling";
  } else if (confidenceRetention < 0.75) {
    decayStatus = "active";
  } else {
    decayStatus = "fresh";
  }

  return {
    detectedAt,
    daysRemaining,
    decayStatus,
    triggerMilestone: config.milestone,
    confidenceRetention,
  };
}

export function calculateEconomicImpact(
  employees: number,
  stage: string,
  techStack: TechStackItem[]
): EconomicImpact {
  const engRatio = stage.includes("Seed") ? 0.65 : stage.includes("Series A") ? 0.50 : 0.35;
  const engineeringHeadcount = Math.max(8, Math.round(employees * engRatio));
  const hasKafka = techStack.some((t) => t.name.includes("Kafka"));
  const hasK8s = techStack.some((t) => t.name.includes("Kubernetes"));
  const complexityMultiplier = (hasKafka ? 1.35 : 1.0) * (hasK8s ? 1.25 : 1.0);
  const estimatedMicroserviceCount = Math.max(12, Math.round(engineeringHeadcount * 0.75 * complexityMultiplier));

  const baselineAnnualApmSpendEur = Math.round(engineeringHeadcount * 1450 * (complexityMultiplier * 0.9));
  const projectedSavingsPercent = 58;
  const projectedSavingsEur = Math.round(baselineAnnualApmSpendEur * (projectedSavingsPercent / 100));
  const paybackPeriodWeeks = Number((3.2 + (engineeringHeadcount > 100 ? 1.6 : 0.5)).toFixed(1));

  return {
    baselineAnnualApmSpendEur,
    projectedSavingsEur,
    projectedSavingsPercent,
    paybackPeriodWeeks,
    engineeringHeadcount,
    estimatedMicroserviceCount,
    calculationBasis: `Benchmarked against €1,450/eng/yr APM baseline for ${engineeringHeadcount} engineers managing ~${estimatedMicroserviceCount} microservices.`,
  };
}

export function buildBuyingCommittee(
  domain: string,
  r: () => number,
  namedContact: boolean,
  contactName: string,
  contactRole: string,
  contactEmail: string,
  contactPhone: string,
  contactLinkedin: string,
  contactGithub?: string | undefined
): BuyingCommitteeMember[] {
  const committee: BuyingCommitteeMember[] = [];
  const fn1 = namedContact ? (contactName.split(" ")[0] as string) : pick(r, FIRST);
  const ln1 = namedContact ? contactName.split(" ").slice(1).join(" ") : pick(r, LAST);

  committee.push({
    id: "economic_buyer",
    roleCategory: "economic_buyer",
    categoryLabel: "Economic Buyer",
    name: namedContact && (contactRole.includes("VP") || contactRole.includes("CTO")) ? contactName : `${fn1} ${ln1}`,
    title: namedContact && (contactRole.includes("VP") || contactRole.includes("CTO")) ? contactRole : "VP of Engineering",
    directEmail: namedContact && (contactRole.includes("VP") || contactRole.includes("CTO")) ? contactEmail : `${fn1.toLowerCase()}.${ln1.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`,
    linkedinUrl: namedContact && (contactRole.includes("VP") || contactRole.includes("CTO")) ? contactLinkedin : `https://www.linkedin.com/in/${fn1.toLowerCase()}-${ln1.toLowerCase().replace(/[^a-z]/g, "")}`,
    phone: contactPhone,
    coreKpi: "Telemetry cloud spend margin, developer velocity & vendor consolidation",
    personaHook: "Reduce high-cardinality telemetry cloud invoices by 55% without mandating code rewrites.",
    primaryObjection: "We cannot afford an expensive migration cycle that distracts product roadmaps.",
    counterNarrative: "Zero SDK rewrites: Trailmark ingests standard OpenTelemetry spans over existing pipelines in <30 minutes.",
  });

  const fn2 = pick(r, FIRST);
  const ln2 = pick(r, LAST);
  committee.push({
    id: "champion",
    roleCategory: "champion",
    categoryLabel: "Technical Champion",
    name: `${fn2} ${ln2}`,
    title: pick(r, ["Head of SRE", "Staff Platform Engineer", "Lead Infrastructure Architect"]),
    directEmail: `${fn2.toLowerCase()}.${ln2.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`,
    linkedinUrl: `https://www.linkedin.com/in/${fn2.toLowerCase()}-${ln2.toLowerCase().replace(/[^a-z]/g, "")}`,
    githubUrl: contactGithub ?? `https://github.com/${fn2.toLowerCase()}${ln2.toLowerCase().slice(0, 3)}`,
    coreKpi: "MTTR reduction, zero alert fatigue & high-cardinality trace querying in <200ms",
    personaHook: "Sub-second trace lookups across Kafka & Kubernetes without sampling or dropping spans.",
    primaryObjection: "Another vendor dashboard our on-call engineers have to monitor.",
    counterNarrative: "Integrates directly with your existing Slack alert webhooks and PagerDuty escalations.",
  });

  const fn3 = pick(r, FIRST);
  const ln3 = pick(r, LAST);
  committee.push({
    id: "evaluator",
    roleCategory: "evaluator",
    categoryLabel: "Technical Evaluator",
    name: `${fn3} ${ln3}`,
    title: "Senior DevOps Engineer",
    directEmail: `${fn3.toLowerCase()}.${ln3.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`,
    linkedinUrl: `https://www.linkedin.com/in/${fn3.toLowerCase()}-${ln3.toLowerCase().replace(/[^a-z]/g, "")}`,
    coreKpi: "Helm chart deployment simplicity, resource overhead & zero sidecar memory bloat",
    personaHook: "Standard OpenTelemetry Collector exporter configuration with under 15MB daemonset footprint.",
    primaryObjection: "Does this require deploying heavyweight sidecars to our Kubernetes clusters?",
    counterNarrative: "Zero sidecars: runs as a standard Otel collector pipeline or cloud gateway endpoint.",
  });

  const fn4 = pick(r, FIRST);
  const ln4 = pick(r, LAST);
  committee.push({
    id: "governance_gate",
    roleCategory: "governance_gate",
    categoryLabel: "Security & Governance",
    name: `${fn4} ${ln4}`,
    title: "Head of Information Security / DPO",
    directEmail: `${fn4.toLowerCase()}.${ln4.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`,
    linkedinUrl: `https://www.linkedin.com/in/${fn4.toLowerCase()}-${ln4.toLowerCase().replace(/[^a-z]/g, "")}`,
    phone: contactPhone,
    coreKpi: "GDPR / Schrems II compliance, EU data residency (Stockholm/Frankfurt), SOC2 Type II",
    personaHook: "Full EU data sovereignty with telemetry data stored exclusively in Stockholm/Frankfurt.",
    primaryObjection: "Do traces contain customer PII or leave European jurisdictions?",
    counterNarrative: "Automated regex PII scrubbing at the edge and certified ISO 27001 / SOC2 Type II infrastructure.",
  });

  return committee;
}

export function buildDisplacementPlaybook(
  company: string,
  techStack: TechStackItem[],
  r: () => number
): DisplacementPlaybook {
  const hasDatadog = techStack.some((t) => t.name.includes("Datadog"));
  const quarters = ["Q1 2027", "Q2 2027", "Q3 2027", "Q4 2026"];
  const renewalQ = pick(r, quarters);

  if (hasDatadog) {
    return {
      incumbentVendor: "Datadog",
      incumbentCategory: "Legacy APM",
      estimatedRenewalQuarter: renewalQ,
      contractVulnerability: "High overage surcharges on custom metrics and log indexing volume.",
      frictionLevel: "medium",
      wedgeStrategy: "Dual-ship telemetry: filter high-volume traces via Otel collector to Trailmark while keeping Datadog for legacy host dashboards.",
      coExistencePath: "Runs concurrently with zero agent collisions using OpenTelemetry standard OTLP dual-export.",
      technicalPayoff: `Eliminates 62% of ${company}'s monthly Datadog ingest surcharges within 14 days.`,
    };
  }

  return {
    incumbentVendor: "In-House Prometheus & Grafana / CloudWatch",
    incumbentCategory: "DIY In-House",
    estimatedRenewalQuarter: "Ongoing internal maintenance cycle",
    contractVulnerability: "High engineering hours spent maintaining storage clusters, retention disks, and broken dashboards.",
    frictionLevel: "low",
    wedgeStrategy: "Position as managed storage and indexing backend for their existing Grafana dashboards via Prometheus remote_write.",
    coExistencePath: "Point their existing Prometheus remote_write to Trailmark without touching frontend Grafana dashboards.",
    technicalPayoff: "Recovers ~15 hours of senior SRE maintenance time per week with 10x faster trace lookups.",
  };
}

export function buildDisqualificationRecords(): DisqualificationAuditRecord[] {
  return [
    {
      companyName: "Nordic DevCraft Agency AB",
      domain: "nordicdevcraft.example",
      disqualifiedAt: "2026-10-03 21:58",
      failedCriterionId: "C-01",
      reasonCategory: "Non-Operating",
      verbatimEvidence: "Website and Bolagsverket filing identify company as an IT consulting agency and staff augmentation provider rather than a B2B product company.",
      sourceUrl: "nordicdevcraft.example/services",
    },
    {
      companyName: "Scandic Baltic Logistics OY",
      domain: "scandicbaltic.example",
      disqualifiedAt: "2026-10-03 21:59",
      failedCriterionId: "C-04",
      reasonCategory: "No Detectable Cloud Stack",
      verbatimEvidence: "Legacy monolith detected on on-premises Windows Server; zero cloud or container telemetry markers in public job specs.",
      sourceUrl: "scandicbaltic.example/rekry",
    },
    {
      companyName: "Krone Retail Solutions ApS",
      domain: "kroneretail.dk",
      disqualifiedAt: "2026-10-03 22:01",
      failedCriterionId: "C-02",
      reasonCategory: "Headcount Out of Bounds",
      verbatimEvidence: "CVR filing records only 4 total employees; under the 15-employee qualification floor.",
      sourceUrl: "https://datacvr.virk.dk",
    },
    {
      companyName: "Fjord Energy Holding AS",
      domain: "fjordenergy.example",
      disqualifiedAt: "2026-10-03 22:02",
      failedCriterionId: "C-03",
      reasonCategory: "Wrong Geo",
      verbatimEvidence: "Operating headquarters and engineering team relocated to London, UK outside specified Nordic search territory.",
      sourceUrl: "fjordenergy.example/about",
    },
  ];
}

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
    const slug = slugOf(name);
    const domain = domainOf(name);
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
        url: signalUrl(t, domain, slug, r),
        resourceLabel: signalLabel(t),
        verified: t !== "Tech stack" || r() > 0.3,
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

    const reg = registryDetails(domain, loc.cc, r);
    const contactEmail = `${fn.toLowerCase()}.${ln.toLowerCase().replace(/[åäö]/g, "o")}@${domain}`;
    const contactLinkedin = `https://www.linkedin.com/in/${fn.toLowerCase()}-${ln.toLowerCase().replace(/[^a-z]/g, "")}`;
    const contactGithub = r() > 0.5 ? `https://github.com/${fn.toLowerCase()}${ln.toLowerCase().slice(0, 3)}` : undefined;
    const contactPhone = `+${loc.cc === "SE" ? "46" : loc.cc === "NO" ? "47" : loc.cc === "DK" ? "45" : "358"} 8 ${100 + Math.floor(r() * 800)} ${100 + Math.floor(r() * 800)}`;

    const contactLinks = namedContact
      ? [
          contactEmail,
          contactLinkedin.replace("https://", ""),
          contactGithub ? contactGithub.replace("https://", "") : `switchboard ${contactPhone}`,
        ]
      : [`careers@${domain}`, `switchboard ${contactPhone}`];

    const contactResources: LeadContactResources | undefined = namedContact
      ? {
          email: contactEmail,
          linkedinUrl: contactLinkedin,
          githubUrl: contactGithub,
          phone: contactPhone,
        }
      : undefined;

    const resources: LeadResources = {
      websiteUrl: `//${domain}`,
      careersUrl: `//${domain}/careers`,
      registryName: reg.registryName,
      registryOrgNr: reg.registryOrgNr,
      registryUrl: reg.registryUrl,
      statusPageUrl: `//status.${domain}`,
      githubRepoUrl: `https://github.com/${slug}/infrastructure`,
      linkedinCompanyUrl: `https://www.linkedin.com/company/${slug}`,
    };

    const signalCategory: Lead["signalCategory"] =
      top.type === "Hiring"
        ? "Hiring"
        : top.type === "Reliability"
          ? "Incidents"
          : top.type === "Funding"
            ? "Funding"
            : top.type === "Tech stack"
              ? "Tech stack"
              : top.type === "Leadership"
                ? "Leadership"
                : "Open source";

    const techStack = techStackOf(r, domain, slug, top.type);
    const whyFactors = whyFactorsOf(domain, top, stage, employees, loc);
    const whyNotRisks = whyNotRisksOf(employees, namedContact, contactName);

    // Next-gen intelligence generators:
    const timingWindow = calculateTimingWindow(top, signalCategory);
    const buyingCommittee = buildBuyingCommittee(
      domain,
      r,
      namedContact,
      contactName,
      contactRole,
      contactEmail,
      contactPhone,
      contactLinkedin,
      contactGithub
    );
    const displacementPlaybook = buildDisplacementPlaybook(name, techStack, r);
    const economicImpact = calculateEconomicImpact(employees, stage, techStack);
    const compositeIntent = calculateCompositeIntent(signals, techStack, urgScore);
    const warmPath = buildWarmPathGraph(name, domain, buyingCommittee, i * 17 + 5);
    const swarmCadence = buildSwarmCadence(name, domain, buyingCommittee, economicImpact, displacementPlaybook);
    const deliverability = auditDeliverability(contactEmail, domain);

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
      signalCategory,
      techStack,
      whyFactors,
      whyNotRisks,
      resources,
      contactResources,
      timingWindow,
      buyingCommittee,
      displacementPlaybook,
      economicImpact,
      compositeIntent,
      warmPath,
      swarmCadence,
      deliverability,
    });
  }
  return out;
}

/** A single simulated "unit of work" line for the run's live feed, set as a plain sentence. */
export function taskFor(kind: string, source: string, company: string, r: () => number): string {
  const src = source.toLowerCase();
  if (kind === "seed") return `Indexing ${company}, SNI 62.01, org no. 55${1000 + Math.floor(r() * 8999)}`;
  if (kind === "filter") return `Checking the headcount filing for ${company}`;
  if (kind === "merge") return `Deduping ${company} against 2 candidate records`;
  if (kind === "enrich") return `Confirming the decision maker at ${company}`;
  if (kind === "crosscheck") return `Probing ${company.toLowerCase().replace(/[^a-z]/g, "")}.dev subdomains for vendor tags`;
  if (kind === "verify") return `Running an SMTP probe for ${company}`;
  if (kind === "score") return `Scoring ${company} and writing the reason`;
  if (src.includes("github")) return `Reading ${company} commit subjects for span and otel`;
  if (src.includes("status")) return `Parsing 60 days of the ${company} status feed`;
  if (src.includes("allabolag")) return `Pulling the last filed accounts for ${company}`;
  return `Reading ${1 + Math.floor(r() * 9)} open roles at ${company}`;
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
    value: "Developer tooling, observability, APM adjacent",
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

/**
 * Drafts a first-touch message for one lead on one channel, from its own
 * evidence. A company-only lead has no confirmed person, so its drafts greet
 * neutrally and ask for the platform lead instead of naming anyone.
 */
export function draftFor(lead: Lead, channel: Channel, warmth: number, sigLine: boolean): string {
  const first = lead.namedContact ? (lead.contactName.split(" ")[0] as string) : null;
  const sig = lead.top.text.replace(/^./, (c) => c.toLowerCase());

  if (channel === "email") {
    return (
      `Subject: ${warmth > 60 ? `the tracing line in your ${lead.city} job spec` : `${lead.company} + Trailmark`}\n\n` +
      (first ? `Hi ${first},\n\n` : "Hello,\n\n") +
      `I noticed ${sig}.\n\n` +
      (warmth > 40
        ? "Most teams around your size hit the same wall in the same order: first the on-call rota gets ugly, then someone spends a sprint hand-instrumenting spans, then it stalls because nobody owns it.\n\n"
        : "") +
      `Trailmark traces a failing request across services in under a minute without a sidecar. ${lead.employees} engineers puts you in the ${lead.deal} band, so this is a small decision, not a procurement project.\n\n` +
      (first
        ? "Worth 20 minutes to compare notes on how you instrument today? No deck.\n\n"
        : "Could you point me to whoever leads platform engineering? 20 minutes to compare notes, no deck.\n\n") +
      (sigLine ? "Sent from your Trailmark seat, with reply tracking on\n" : "")
    );
  }
  if (channel === "linkedin") {
    return first
      ? `Hi ${first}, I saw ${sig}. I work on Trailmark (tracing across services, no sidecar). Not pitching: genuinely curious whether you are building instrumentation in-house or it is still on the list. Happy to swap notes either way.`
      : `Hello, I saw ${sig}. I work on Trailmark (tracing across services, no sidecar). Not pitching: could you point me to whoever leads platform engineering at ${lead.company}? Happy to swap notes either way.`;
  }
  if (channel === "intro") {
    const economic = lead.org[2] as Lead["org"][number];
    const who = first ?? "the platform lead";
    return (
      `Subject: intro to ${who} at ${lead.company}?\n\n` +
      `Hi, you worked with ${economic.name} (${economic.role} at ${lead.company}). ` +
      `They are ${sig.slice(0, 70)}, which is exactly the moment Trailmark helps.\n\n` +
      `Any chance you would forward the note below to ${who}? Two lines is plenty. I will take it from there.`
    );
  }
  if (channel === "call") {
    const opener = first
      ? `"Hi ${first}, ${lead.contactRole} at ${lead.company}, right? I will be quick. I saw ${sig.slice(0, 60)} and I have one question, then you can tell me to go away."`
      : `"Hello, could I speak to whoever leads platform engineering at ${lead.company}? I will be quick. I saw ${sig.slice(0, 60)} and I have one question for them."`;
    return (
      `Opener (15s)\n${opener}\n\n` +
      'The question\n"When a request fails across services today, who finds it, and how long does it take?"\n\n' +
      'If "we have it covered"\n"Fair. Who is your incumbent?" If none, ask about the hand-rolled setup. If Datadog, end politely and log it as price-blocked.\n\n' +
      'If interested\n"20 minutes, screen share, I will show you a trace on your own stack shape. Tuesday or Thursday?"\n\n' +
      `Do not\nMention pricing before they name a number of engineers. Do not read the ${lead.deal} band out loud.`
    );
  }
  const economic = lead.org[2] as Lead["org"][number];
  return (
    "Day 0: email, the signal note (above)\n" +
    "Day 2: LinkedIn, connect with no message\n" +
    "Day 4: LinkedIn message, one line referencing the same signal\n" +
    "Day 7: email, one new piece of evidence, no follow-up language\n" +
    "Day 12: call, the script above\n" +
    `Day 18: warm intro attempt via ${economic.name}\n` +
    'Day 25: close the loop with "wrong time?" and stop\n\n' +
    "Stops immediately on any reply, meeting booking or unsubscribe."
  );
}
