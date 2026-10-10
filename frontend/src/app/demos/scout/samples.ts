/**
 * The three prepared sample briefs for the sample run. Every company is
 * invented and so is every figure: this is the shape of a result, not a result.
 */
export const SAMPLES = [
  {
    key: "saas",
    label: "Nordic B2B software",
    seller: "Brightdesk (fictional)",
    hint: "Customer success software",
    leads: [
      ["Northstar Systems", "VP Revenue Operations", "Hiring RevOps leadership"],
      ["Klarity Group", "Head of Customer Success", "Opening a second Nordic team"],
      ["Fjordline Software", "Chief Commercial Officer", "New market launch this quarter"],
    ],
  },
  {
    key: "industrial",
    label: "Industrial technology",
    seller: "Verkstad Ltd (fictional)",
    hint: "Heavy machining and assembly",
    leads: [
      ["Granit Maskin", "Head of Operations", "Posted three production-engineer roles"],
      ["Nordvik Tooling", "Purchasing Manager", "New plant announced in its annual report"],
      ["Sjoberg Components", "Plant Manager", "Expanding its assembly line"],
    ],
  },
  {
    key: "cleantech",
    label: "Cleantech and reporting",
    seller: "Freightly (fictional)",
    hint: "Freight mobility and emissions reporting",
    leads: [
      ["Havsbris Logistics", "Sustainability Lead", "Published a new emissions target"],
      ["Tallskog Transport", "Head of Fleet", "Hiring a fleet electrification manager"],
      ["Ljusa Retail Group", "Supply Chain Director", "Reporting under a new disclosure rule"],
    ],
  },
] as const;

export type Sample = (typeof SAMPLES)[number];

export function sampleByKey(key: string | null | undefined): Sample {
  return SAMPLES.find((s) => s.key === key) ?? SAMPLES[0];
}
