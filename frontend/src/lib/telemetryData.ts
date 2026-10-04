export interface TelemetryStage {
  step: 1 | 2 | 3 | 4;
  id: "register" | "crawl" | "signal" | "dossier";
  label: string;
  sublabel: string;
  durationMs: number;
  simulatedPayload: {
    status: number;
    protocol: string;
    endpoint: string;
    headers: Record<string, string>;
    verificationHash: string;
    extractedFacts: string[];
  };
}

export const TELEMETRY_STAGES: readonly TelemetryStage[] = [
  {
    step: 1,
    id: "register",
    label: "1. National Register Lookup",
    sublabel: "Bolagsverket & Nordic Registrars",
    durationMs: 420,
    simulatedPayload: {
      status: 200,
      protocol: "HTTPS / TLS 1.3",
      endpoint: "//bolagsverket.se/api/v2/company/556703-1234",
      headers: {
        "content-type": "application/json; charset=utf-8",
        "x-registry-jurisdiction": "SE-Bolagsverket",
        "x-legal-status": "ACTIVE_ONGOING_CONCERN",
        "cache-control": "public, max-age=86400",
      },
      verificationHash: "sha256:7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069",
      extractedFacts: [
        "Verified Legal Entity: Nordlys Energi AB",
        "Swedish Org Number: 556703-1234",
        "Registered HQ: Stockholm, Sweden",
        "Status: Active / Solvent (Zero Liquidation)",
      ],
    },
  },
  {
    step: 2,
    id: "crawl",
    label: "2. Transparent Web Crawler",
    sublabel: "Honest HTTP Headers & ETag Proof",
    durationMs: 860,
    simulatedPayload: {
      status: 200,
      protocol: "HTTP/2",
      endpoint: "//nordlysenergi.se/press/expansion",
      headers: {
        "user-agent": "PhiutoScoutBot/1.0 (+//phiuto.com/scout)",
        "etag": 'W/"65e0-5f2847291a840"',
        "last-modified": "Thu, 02 Oct 2026 08:14:22 GMT",
        "strict-transport-security": "max-age=31536000; includeSubDomains",
      },
      verificationHash: "sha256:9b71d224bd62f3785d96d46ad3ea3d73319bfbc2890caadae2dff72519673ca7",
      extractedFacts: [
        "Page crawl validated via RFC 9110 ETag",
        "SSL Certificate verified valid through 2027",
        "Zero headless browser bot evasion required",
      ],
    },
  },
  {
    step: 3,
    id: "signal",
    label: "3. Timing Signal Extraction",
    sublabel: "Grounded Growth Triggers",
    durationMs: 640,
    simulatedPayload: {
      status: 200,
      protocol: "INTERNAL / INFERENCE",
      endpoint: "engine://signals/timing-extraction",
      headers: {
        "x-signal-category": "COMMERCIAL_EXPANSION",
        "x-timing-confidence": "0.94",
        "x-hallucination-gate": "VERIFIED_PASS",
      },
      verificationHash: "sha256:3a0885c34e06bc8917852a32c4ff06f9d0c897f254e0c40e1f7c18600d8d7b32",
      extractedFacts: [
        "Signal: Opening 3 regional logistics hubs in Malmö and Gothenburg",
        "Hiring Surge: Active search for Head of B2B Commercial Partnerships",
        "Recency: Disclosed within the last 14 business days",
      ],
    },
  },
  {
    step: 4,
    id: "dossier",
    label: "4. Verified Dossier Assembly",
    sublabel: "Role Identification & Citation",
    durationMs: 310,
    simulatedPayload: {
      status: 200,
      protocol: "INTERNAL / DELIVER",
      endpoint: "engine://deliver/proof-packet",
      headers: {
        "x-target-role": "VP Commercial Operations / Head of Sales",
        "x-personal-data": "NONE_COLLECTED (Ruling 15)",
        "x-provenance-citations": "3_VERIFIED_LINKS",
      },
      verificationHash: "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      extractedFacts: [
        "Decision Role: Head of B2B Partnerships / VP Commercial",
        "Approach Angle: Scaling regional fulfillment logistics",
        "Evidence Package: 100% grounded in public records and honest HTTP traces",
      ],
    },
  },
] as const;
