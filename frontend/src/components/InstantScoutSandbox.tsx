"use client";

import { useState } from "react";
import {
  AQUA_GREEN,
  BG,
  DEEP_SEAGLASS,
  GRAPHITE,
  INK,
  INK_2,
  SEAFOAM,
  SEAGLASS,
  ink,
} from "@/lib/tokens";
import { ProofAuditDrawer, type ProofRecord } from "@/components/ProofAuditDrawer";

interface TargetData {
  id: string;
  name: string;
  domain: string;
  country: string;
  flag: string;
  register: string;
  orgNr: string;
  headcount: string;
  growth: string;
  role: string;
  signals: {
    source: string;
    text: string;
    date: string;
    verified: boolean;
  }[];
  opener: string;
}

const PRESETS: TargetData[] = [
  {
    id: "nordlys",
    name: "Nordlys Energi AB",
    domain: "nordlysenergi.se",
    country: "Sweden",
    flag: "🇸🇪",
    register: "Bolagsverket",
    orgNr: "556812-4921",
    headcount: "450+ Staff",
    growth: "+14% YoY",
    role: "Staff Platform & Observability Lead",
    signals: [
      {
        source: "Public PR & Open Source",
        text: "Migrating core event stream to OpenTelemetry Collector clusters",
        date: "2 weeks ago",
        verified: true,
      },
      {
        source: "Stockholm Job Spec",
        text: "Actively hiring 6 Distributed Tracing & Site Reliability Engineers",
        date: "3 days ago",
        verified: true,
      },
      {
        source: "Annual Filing (Bolagsverket)",
        text: "Capital expenditure on EU cloud infrastructure expanded in Q4 filing",
        date: "Recent",
        verified: true,
      },
    ],
    opener:
      "I noticed the open role for Distributed Tracing in Stockholm — teams expanding OTel clusters at your scale usually hit tracing latency spikes. Phiuto captures service gaps across clusters with zero sidecars. Worth comparing notes?",
  },
  {
    id: "hallsta",
    name: "Hallsta Verkstad AB",
    domain: "hallstaverkstad.se",
    country: "Sweden",
    flag: "🇸🇪",
    register: "Bolagsverket",
    orgNr: "556944-1290",
    headcount: "320+ Staff",
    growth: "+19% YoY",
    role: "VP Core Supply Chain Infrastructure",
    signals: [
      {
        source: "Public Status Incident",
        text: "Latency degradation on supplier dispatch webhooks resolved",
        date: "Last month",
        verified: true,
      },
      {
        source: "Engineering Blog",
        text: "Decentralizing order reconciliation pipelines across Nordic warehouses",
        date: "10 days ago",
        verified: true,
      },
      {
        source: "Company Registry",
        text: "Headcount consolidated under new industrial automation entity",
        date: "Last quarter",
        verified: true,
      },
    ],
    opener:
      "Saw the architectural note on decentralizing warehouse transaction pipelines. When cross-border supplier traces fail, pinpointing whether the gateway or downstream ERP timed out often takes hours. 15 minutes to see how our engine maps this automatically?",
  },
  {
    id: "ostgota",
    name: "Östgöta Gjuteri AB",
    domain: "ostgotagjuteri.se",
    country: "Sweden",
    flag: "🇸🇪",
    register: "Bolagsverket",
    orgNr: "556102-8374",
    headcount: "240+ Staff",
    growth: "+8% YoY",
    role: "Head of Environmental Compliance & Quality Ops",
    signals: [
      {
        source: "Bolagsverket Annual Filing",
        text: "Amended board filing reflects new European CSRD reporting schedule",
        date: "1 month ago",
        verified: true,
      },
      {
        source: "Linköping Job Board",
        text: "Hiring ESG data automation & emissions tracking architects",
        date: "5 days ago",
        verified: true,
      },
      {
        source: "Registry Changelog",
        text: "Upgraded ISO 14001 environmental compliance certifications",
        date: "3 weeks ago",
        verified: true,
      },
    ],
    opener:
      "Saw the new CSRD compliance note in your annual filing and your hiring push for ESG data automation. Most Nordic manufacturers scaling emissions tracking hit verification bottlenecks. Would love to share our proof engine benchmarks.",
  },
  {
    id: "suomi",
    name: "Suomi Logistiikka Oy",
    domain: "suomilogistiikka.fi",
    country: "Finland",
    flag: "🇫🇮",
    register: "PRH YTJ",
    orgNr: "2646674-9",
    headcount: "520+ Staff",
    growth: "+22% YoY",
    role: "Director of Dispatch & Real-Time Logistics",
    signals: [
      {
        source: "PRH Business Register",
        text: "Capital expansion filing for Nordic freight terminal hubs",
        date: "Recent filing",
        verified: true,
      },
      {
        source: "Helsinki Tech Hub",
        text: "Benchmarking sub-100ms algorithmic routing for delivery batches",
        date: "1 week ago",
        verified: true,
      },
      {
        source: "Public Status Feed",
        text: "3 minor gateway timeout alerts during peak Friday dispatch windows",
        date: "Last 30 days",
        verified: true,
      },
    ],
    opener:
      "Noticed the peak dispatch window latency notices and your push for sub-100ms routing. We scout real-time dispatch telemetry signals across public benchmarks with zero guesswork. Worth 15 minutes to test your stack?",
  },
];

export function InstantScoutSandbox() {
  const [selectedId, setSelectedId] = useState<string>("nordlys");
  const [activeTab, setActiveTab] = useState<"evidence" | "filing" | "opener">("evidence");
  const [isSimulating, setIsSimulating] = useState<boolean>(false);
  const [selectedRecord, setSelectedRecord] = useState<ProofRecord | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState<boolean>(false);

  const current = PRESETS.find((p) => p.id === selectedId) ?? PRESETS[0]!;

  const handleSelectPreset = (id: string) => {
    if (id === selectedId) return;
    setIsSimulating(true);
    setSelectedId(id);
    setTimeout(() => {
      setIsSimulating(false);
    }, 280);
  };

  const handleOpenAudit = (signal: (typeof current.signals)[0]) => {
    setSelectedRecord({
      title: `${current.name} · ${signal.source}`,
      sourceType: signal.source,
      jurisdiction: `${current.country} (${current.register})`,
      registryNumber: current.orgNr,
      filingDate: signal.date,
      extractedStatement: signal.text,
      verificationHash: "sha256:7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069",
      publicUrl: `//${current.domain}`,
      status: "VERIFIED",
    });
    setIsDrawerOpen(true);
  };

  return (
    <div
      className="spotlight-card"
      style={{
        padding: "clamp(20px, 3vw, 32px)",
        background: "rgba(251, 251, 249, 0.88)",
      }}
    >
      {/* Top Header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 16,
          paddingBottom: 20,
          borderBottom: `1px solid ${ink(0.08)}`,
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
            <span
              style={{
                display: "inline-block",
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: AQUA_GREEN,
                boxShadow: `0 0 8px ${AQUA_GREEN}`,
              }}
            />
            <span
              style={{
                fontFamily: "var(--font-sans)",
                fontSize: "var(--text-micro)",
                fontWeight: 700,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: DEEP_SEAGLASS,
              }}
            >
              Instant Scout Sandbox
            </span>
          </div>
          <p
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "clamp(18px, 1.8vw, 22px)",
              fontWeight: 500,
              color: INK,
              margin: 0,
            }}
          >
            Watch what the swarm extracts from any Nordic target
          </p>
        </div>

        {/* Preset Selector Chips */}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {PRESETS.map((preset) => {
            const isSelected = preset.id === selectedId;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => handleSelectPreset(preset.id)}
                className="btn-magnetic"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "6px 14px",
                  borderRadius: 9999,
                  fontSize: 13,
                  fontWeight: 600,
                  fontFamily: "var(--font-sans)",
                  cursor: "pointer",
                  border: `1px solid ${isSelected ? DEEP_SEAGLASS : ink(0.15)}`,
                  background: isSelected ? DEEP_SEAGLASS : "rgba(255, 255, 255, 0.7)",
                  color: isSelected ? BG : INK,
                  boxShadow: isSelected ? "0 4px 12px rgba(26, 80, 72, 0.2)" : "none",
                }}
              >
                <span>{preset.flag}</span>
                <span>{preset.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Target Summary Banner */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(180px, 100%), 1fr))",
          gap: 16,
          padding: "18px 0",
          opacity: isSimulating ? 0.35 : 1,
          transition: "opacity 0.25s ease",
        }}
      >
        <div style={{ padding: "12px 16px", background: "rgba(255, 255, 255, 0.6)", borderRadius: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, color: GRAPHITE, textTransform: "uppercase" }}>
            Target Company
          </span>
          <div style={{ fontSize: 17, fontWeight: 700, color: INK, marginTop: 2 }}>
            {current.name}{" "}
            <span style={{ fontSize: 13, fontWeight: 500, color: GRAPHITE }}>({current.domain})</span>
          </div>
        </div>

        <div style={{ padding: "12px 16px", background: "rgba(255, 255, 255, 0.6)", borderRadius: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, color: GRAPHITE, textTransform: "uppercase" }}>
            Public Register
          </span>
          <div style={{ fontSize: 15, fontWeight: 650, color: DEEP_SEAGLASS, marginTop: 2 }}>
            {current.register} • {current.orgNr}
          </div>
        </div>

        <div style={{ padding: "12px 16px", background: "rgba(255, 255, 255, 0.6)", borderRadius: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, color: GRAPHITE, textTransform: "uppercase" }}>
            Decision Maker Role
          </span>
          <div style={{ fontSize: 15, fontWeight: 650, color: INK, marginTop: 2 }}>{current.role}</div>
        </div>

        <div style={{ padding: "12px 16px", background: "rgba(255, 255, 255, 0.6)", borderRadius: 8 }}>
          <span style={{ fontSize: 11, fontWeight: 700, color: GRAPHITE, textTransform: "uppercase" }}>
            Verified Scale
          </span>
          <div style={{ fontSize: 15, fontWeight: 650, color: INK, marginTop: 2 }}>
            {current.headcount} <span style={{ color: SEAGLASS }}>({current.growth})</span>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div
        style={{
          display: "flex",
          gap: 6,
          borderBottom: `1px solid ${ink(0.08)}`,
          paddingBottom: 12,
          marginTop: 8,
        }}
      >
        <button
          type="button"
          onClick={() => setActiveTab("evidence")}
          style={{
            padding: "6px 14px",
            fontSize: 13,
            fontWeight: 650,
            borderRadius: 6,
            border: "none",
            cursor: "pointer",
            background: activeTab === "evidence" ? SEAFOAM : "transparent",
            color: activeTab === "evidence" ? DEEP_SEAGLASS : INK_2,
          }}
        >
          Verified Public Signals ({current.signals.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("opener")}
          style={{
            padding: "6px 14px",
            fontSize: 13,
            fontWeight: 650,
            borderRadius: 6,
            border: "none",
            cursor: "pointer",
            background: activeTab === "opener" ? SEAFOAM : "transparent",
            color: activeTab === "opener" ? DEEP_SEAGLASS : INK_2,
          }}
        >
          Evidence-Backed Opener
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("filing")}
          style={{
            padding: "6px 14px",
            fontSize: 13,
            fontWeight: 650,
            borderRadius: 6,
            border: "none",
            cursor: "pointer",
            background: activeTab === "filing" ? SEAFOAM : "transparent",
            color: activeTab === "filing" ? DEEP_SEAGLASS : INK_2,
          }}
        >
          Nordic Authority Seal
        </button>
      </div>

      {/* Tab Panels */}
      <div
        style={{
          paddingTop: 16,
          opacity: isSimulating ? 0.35 : 1,
          transition: "opacity 0.25s ease",
        }}
      >
        {activeTab === "evidence" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {current.signals.map((sig, idx) => (
              <div
                key={idx}
                style={{
                  display: "flex",
                  alignItems: "flex-start",
                  justifyContent: "space-between",
                  gap: 16,
                  padding: "12px 16px",
                  background: "rgba(255, 255, 255, 0.75)",
                  border: `1px solid ${ink(0.06)}`,
                  borderRadius: 8,
                }}
              >
                <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
                  <span
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      width: 20,
                      height: 20,
                      borderRadius: "50%",
                      background: SEAFOAM,
                      color: DEEP_SEAGLASS,
                      fontSize: 12,
                      fontWeight: 800,
                      marginTop: 2,
                    }}
                  >
                    ✓
                  </span>
                  <div>
                    <div style={{ fontSize: 14.5, fontWeight: 550, color: INK }}>{sig.text}</div>
                    <div style={{ fontSize: 12, color: GRAPHITE, marginTop: 4 }}>
                      Source: <span style={{ color: DEEP_SEAGLASS, fontWeight: 600 }}>{sig.source}</span> • Citing date: {sig.date}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleOpenAudit(sig)}
                  aria-label={`Inspect verified proof record for ${sig.source}`}
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: SEAGLASS,
                    background: "rgba(96, 192, 171, 0.14)",
                    padding: "4px 10px",
                    borderRadius: 4,
                    whiteSpace: "nowrap",
                    border: `1px solid ${AQUA_GREEN}`,
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 4,
                    transition: "all 0.15s ease",
                  }}
                >
                  <span>Verified Proof</span>
                  <span aria-hidden="true">↗</span>
                </button>
              </div>
            ))}
          </div>
        )}

        {activeTab === "opener" && (
          <div
            style={{
              padding: "18px 20px",
              background: "rgba(255, 255, 255, 0.8)",
              border: `1px solid ${ink(0.08)}`,
              borderRadius: 8,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
              <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: GRAPHITE }}>
                Channel: LinkedIn / InMail to {current.role}
              </span>
              <span style={{ fontSize: 11, color: SEAGLASS, fontWeight: 600 }}>
                • 0% marketing fluff, 100% signal citation
              </span>
            </div>
            <p
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "clamp(15px, 1.3vw, 17px)",
                lineHeight: 1.6,
                color: INK,
                margin: 0,
                fontStyle: "italic",
              }}
            >
              &ldquo;{current.opener}&rdquo;
            </p>
          </div>
        )}

        {activeTab === "filing" && (
          <div
            style={{
              padding: "16px 20px",
              background: "rgba(255, 255, 255, 0.8)",
              border: `1px solid ${ink(0.08)}`,
              borderRadius: 8,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              flexWrap: "wrap",
              gap: 16,
            }}
          >
            <div>
              <div style={{ fontSize: 16, fontWeight: 700, color: DEEP_SEAGLASS }}>
                {current.flag} {current.register} Official Registry Record
              </div>
              <div style={{ fontSize: 13, color: GRAPHITE, marginTop: 4 }}>
                Organization Number: <code style={{ fontFamily: "var(--font-mono)" }}>{current.orgNr}</code> • Jurisdiction: {current.country}
              </div>
              <div style={{ fontSize: 12, color: INK_2, marginTop: 6 }}>
                Every company in Phiuto is anchored directly to its national filing ledger before any outreach is prepared.
              </div>
            </div>
            <div
              style={{
                padding: "8px 16px",
                borderRadius: 8,
                background: "rgba(26, 80, 72, 0.08)",
                border: `1px solid ${DEEP_SEAGLASS}`,
                textAlign: "center",
              }}
            >
              <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: DEEP_SEAGLASS }}>
                Status
              </span>
              <div style={{ fontSize: 14, fontWeight: 800, color: DEEP_SEAGLASS }}>Active & Legal Entity</div>
            </div>
          </div>
        )}
      </div>

      {/* Accessible Proof Audit Slide-Over Drawer */}
      <ProofAuditDrawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        record={selectedRecord}
      />
    </div>
  );
}
