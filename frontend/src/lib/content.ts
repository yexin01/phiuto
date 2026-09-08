/**
 * Cited facts, shared across pages.
 *
 * Every number on this site belongs here, with the primary source that
 * supports it. The rule the site holds itself to: we are pre-launch with no
 * customers, so we publish nobody's first-party performance claims — least of
 * all our own. Market-level numbers only, each attributed on the page where it
 * appears. If a figure has no primary source, it does not ship.
 */

export type Fact = {
  /** The figure as it is set on the page. */
  value: string;
  /** What it measures, in one line. */
  meaning: string;
  /** Who published it — rendered next to the number, never omitted. */
  source: string;
};

/** The three numbers the home page argument rests on. */
export const PROOF: Fact[] = [
  {
    value: "3.9 years",
    meaning:
      "median US job tenure, January 2024 — the lowest since 2002; 2.7 years for workers aged 25–34, which is the seat most B2B lists target",
    source: "US Bureau of Labor Statistics",
  },
  {
    value: "15–20% → 8%",
    meaning:
      "average reply rate on campaigns under 200 prospects, against campaigns of 500–1,000. Bigger lists are measurably worse",
    source: "Saleshandy — 53.1M emails, Jan–Jun 2026",
  },
  {
    value: "0.3%",
    meaning:
      "the spam-complaint ceiling Google publishes for senders. It publishes no bounce threshold at all — the 2% and 5% figures quoted at you are vendor folklore",
    source: "Google sender guidelines",
  },
];

/** What durable follow-up costs today, and who it excludes. */
export const ANCHORS: Fact[] = [
  {
    value: "$30,250",
    meaning:
      "median annual contract for UserGems across 172 recorded purchases, ranging $13,275–$69,569 — the price of having someone watch your buyers for you",
    source: "Vendr buyer guide",
  },
  {
    value: "10,000",
    meaning:
      "contacts Champify publishes as the floor at which its product delivers its best ROI. If you have never sold anything, you have nothing to diff",
    source: "Champify FAQ",
  },
  {
    value: "$2,000–$6,000",
    meaning:
      "Champify's published monthly tiers, for 15,000 to 150,000 tracked contacts. This capability exists. It has never been sold to a small team",
    source: "Champify pricing",
  },
];

/**
 * The category's pricing model, in its own words. Three primary sources that
 * together show the incumbents charge you to keep your data fresh — and then
 * advise you not to.
 */
export const OWN_WORDS: { quote: string; who: string }[] = [
  {
    quote: "do not roll over into the following billing cycle or upon renewal",
    who: "Apollo — on its own credits",
  },
  {
    quote: "any unused credits will be reset at the end of the annual cycle",
    who: "Lusha — on annual credits",
  },
  {
    quote: "can result in unnecessary credit usage",
    who: "Clay — advising users to turn auto-update off",
  },
  {
    quote: "isn't suited to accommodate bulk-mailing scenarios",
    who: "Microsoft — on Exchange Online",
  },
];

/** The verification states an address can be in. Never a boolean. */
export const EMAIL_STATES: { state: string; means: string; tone: "ok" | "warn" | "bad" | "mute" }[] =
  [
    { state: "valid", means: "the mailbox answered", tone: "ok" },
    { state: "catch_all", means: "the domain accepts everything — nobody can know", tone: "warn" },
    { state: "role_based", means: "info@, sales@ — a desk, not a person", tone: "warn" },
    { state: "unknown", means: "we could not determine it, and we say so", tone: "mute" },
    { state: "disposable", means: "a throwaway provider", tone: "bad" },
    { state: "invalid", means: "rejected — excluded from export", tone: "bad" },
  ];

/**
 * The band under the hero: the classes of public source a scouting run walks,
 * in the order the prototype sets them. Kept apart from `SOURCES` below, which
 * names specific services for the product page's provenance section.
 */
export const MARQUEE_SOURCES = [
  "company registers",
  "websites",
  "team pages",
  "press",
  "filings",
  "job posts",
  "public reports",
  "event pages",
  "tender notices",
];

/** Where the data comes from. Named, checkable, unglamorous. */
export const SOURCES = [
  "SEC EDGAR",
  "Companies House",
  "Greenhouse boards",
  "Lever postings",
  "Ashby",
  "company websites",
  "funding announcements",
  "press",
  "national registries",
];

/** What we do not touch, and the specific way each one kills a company. */
export const NOT_TOUCHED: { thing: string; because: string }[] = [
  {
    thing: "LinkedIn — scraping, automation, or your session cookie",
    because:
      "CNIL fined Kaspr €240,000 in December 2024 over a LinkedIn-harvesting extension; in March 2026 it closed the injunction because Kaspr had deleted its database and stopped collecting. LinkedIn sued Proxycurl, which shut down in July 2025, and banned HeyReach's pages in March 2026. A tool built on a platform that can switch it off is not infrastructure.",
  },
  {
    thing: "A warmup pool or warmup network",
    because:
      "It manufactures engagement signals that the mailbox providers are actively hunting. You connect your own mailbox and we pace it to the published limits instead.",
  },
  {
    thing: "Your mailbox, read to build our database",
    because:
      "Two of the largest vendors in this category disclose in their own privacy policies that they do exactly this. We connect to send and to read replies to your own campaigns. Nothing leaves your account.",
  },
  {
    thing: "Visitor de-anonymisation and bidstream intent",
    because:
      "Person-level identification of anonymous web traffic is the fastest-moving legal exposure in the category, and topic-intent feeds are unfalsifiable by construction.",
  },
];

/** Integration surface, by when it ships. Honest about what does not exist yet. */
export const INTEGRATIONS: { tier: string; when: string; items: string[] }[] = [
  {
    tier: "At launch",
    when: "the product does not work without these",
    items: [
      "Microsoft 365 / Outlook",
      "CSV, with column presets",
      "Google Sheets",
      "Webhooks",
      "REST API",
    ],
  },
  {
    tier: "First 90 days",
    when: "",
    items: ["HubSpot", "Pipedrive", "Slack", "Gmail", "MCP server"],
  },
  {
    tier: "Months 4–9",
    when: "",
    items: ["Attio", "Salesforce", "Instantly", "Smartlead", "Zapier", "Make", "n8n", "Cal.com"],
  },
];
