"use client";

import { BG, INK, SURFACE_SOFT, ink } from "@/lib/tokens";

import {
  APPROVER_OPTIONS,
  CRM_OPTIONS,
  EXCLUSION_OPTIONS,
  EXTRACTED_DEFAULTS,
  GEO_OPTIONS,
  SAMPLE_FILES,
  SHAPE_OPTIONS,
  SIGNAL_OPTIONS,
  TONE_OPTIONS,
  type ExtractedField,
} from "./data";
import { ChipToggle, FieldLabel, HAIRLINE, SliderField, TextField } from "./ui";

export type BriefState = {
  url: string;
  extracted: ExtractedField[];
  icp: string;
  geos: string[];
  shapes: string[];
  ideas: string;
  sigs: string[];
  balance: number;
  minConf: number;
  excl: string[];
  rules: string;
  crm: string[];
  approver: string[];
  stageNames: string;
  tone: string[];
};

export const INITIAL_BRIEF: BriefState = {
  url: "",
  extracted: EXTRACTED_DEFAULTS,
  icp: "Series A–C product companies with 25–200 engineers running services in production. Someone owns reliability but nobody owns observability tooling yet.",
  geos: ["Sweden", "Norway", "Denmark", "Finland"],
  shapes: ["25–200 engineers", "Series A–C", "Runs microservices", "No incumbent vendor"],
  ideas: "Worth testing: companies whose status page got noisier right after a launch.",
  sigs: ["Hiring platform/SRE", "Raised in last 12mo", "Public incidents", "Tracing commits", "New eng leader"],
  balance: 62,
  minConf: 70,
  excl: ["Agencies & consultancies", "Companies already using Datadog", "Under 15 people"],
  rules:
    "Never invent a contact — if you cannot cite the page you found them on, give me the company only. Say when the evidence is thin.",
  crm: ["HubSpot"],
  approver: ["I approve every send"],
  stageNames: "Meeting booked · Evaluating · Proposal · Won",
  tone: ["Direct", "Technical"],
};

export const TURN_LABELS = ["Product", "What it is", "Who to chase", "What's urgent", "Never do this", "How you work"];

export function toggleIn(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : list.concat([value]);
}

export function shortText(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n).replace(/[ ,.]+$/, "")}…` : s;
}

export function briefSummary(index: number, b: BriefState): string {
  switch (index) {
    case 0:
      return b.url || "not set";
    case 1:
      return shortText(b.extracted[1]?.value ?? "", 70);
    case 2:
      return shortText(b.icp, 70);
    case 3:
      return `${b.sigs.length} signals · ${b.balance > 66 ? "urgency-led" : b.balance < 34 ? "fit-led" : "balanced"}`;
    case 4:
      return `${b.excl.length} exclusions · ${shortText(b.rules, 44)}`;
    case 5:
      return `${b.crm.join(", ")} · ${shortText(b.approver.join(", "), 30)}`;
    default:
      return "";
  }
}

/** The content of one of the brief's six turns — proposal shown collapsed,
 * the underlying chips/sliders/text shown once "Adjust" is clicked. */
export function BriefTurnBody({
  turn,
  brief,
  setBrief,
  expanded,
  usedSample,
}: {
  turn: number;
  brief: BriefState;
  setBrief: (updater: (b: BriefState) => BriefState) => void;
  expanded: boolean;
  usedSample: boolean;
}) {
  const set = <K extends keyof BriefState>(key: K, value: BriefState[K]) =>
    setBrief((b) => ({ ...b, [key]: value }));

  if (turn === 0) {
    return (
      <>
        <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>What are you selling?</h3>
        <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 560 }}>
          A URL is enough. I read the site, the docs, the pricing page and the changelog myself —
          you don&#39;t have to summarise anything for me.
        </p>
        <input
          value={brief.url}
          onChange={(e) => set("url", e.target.value)}
          placeholder="yourproduct.com"
          style={{ width: "100%", border: `1px solid ${ink(0.3)}`, background: BG, padding: "12px 13px", fontSize: 15, fontWeight: 600, marginBottom: 12 }}
        />
        <div style={{ border: `1.5px dashed ${ink(0.28)}`, background: SURFACE_SOFT, padding: 16, textAlign: "center" }}>
          <div style={{ fontSize: 13.5, fontWeight: 700 }}>Drop a deck, a pricing PDF, call notes — or nothing at all</div>
          <div style={{ fontSize: 12, color: ink(0.55), marginTop: 4 }}>Optional. The site alone is usually enough to start.</div>
        </div>
        {usedSample && (
          <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 12 }}>
            {SAMPLE_FILES.map((f) => (
              <div key={f.name} style={{ display: "flex", alignItems: "center", gap: 10, border: `1px solid ${HAIRLINE}`, padding: "8px 11px", fontSize: 12 }}>
                <span style={{ flex: "none", fontSize: 9.5, fontWeight: 800, letterSpacing: "0.05em", background: INK, color: BG, padding: "3px 6px" }}>{f.kind}</span>
                <span style={{ fontWeight: 700, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
                <span style={{ marginLeft: "auto", flex: "none", color: ink(0.5) }}>{f.size}</span>
                <span style={{ flex: "none", fontWeight: 700 }}>read</span>
              </div>
            ))}
          </div>
        )}
      </>
    );
  }

  if (turn === 1) {
    return (
      <>
        <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>Here&#39;s what I think you sell.</h3>
        <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 600 }}>
          Fourteen pages read. Correct me now and everything downstream inherits the fix — or let
          it stand.
        </p>
        {expanded ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {brief.extracted.map((field, i) => (
              <div key={field.label}>
                <FieldLabel>{field.label}</FieldLabel>
                <input
                  value={field.value}
                  onChange={(e) => {
                    const next = brief.extracted.slice();
                    next[i] = { ...(next[i] as ExtractedField), value: e.target.value };
                    set("extracted", next);
                  }}
                  style={{ width: "100%", border: `1px solid ${ink(0.3)}`, background: BG, padding: "9px 11px", fontSize: 13.5, fontWeight: 600 }}
                />
                <div style={{ fontSize: 11, color: ink(0.5), marginTop: 4 }}>
                  from {field.source} · {field.conf} sure
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div style={{ background: SURFACE_SOFT, border: `1px solid ${HAIRLINE}`, padding: "15px 17px" }}>
            <div style={{ fontSize: 15, lineHeight: 1.6, marginBottom: 10 }}>
              {brief.extracted[1]?.value}. Bought by a {brief.extracted[3]?.value}.
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 13 }}>
              <span>
                <b>Price band</b> — {brief.extracted[5]?.value}
              </span>
              <span>
                <b>You beat</b> — {brief.extracted[6]?.value}
              </span>
            </div>
          </div>
        )}
      </>
    );
  }

  if (turn === 2) {
    return (
      <>
        <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>So this is who I would go after.</h3>
        <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 600 }}>
          Built from your two closed deals and the shape of your product — not from a generic ICP
          template.
        </p>
        <div style={{ background: SURFACE_SOFT, border: `1px solid ${HAIRLINE}`, padding: "15px 17px", marginBottom: 18, fontSize: 14.5, lineHeight: 1.6 }}>
          {brief.icp}
        </div>
        {expanded && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div>
              <FieldLabel>Geography</FieldLabel>
              <ChipToggle options={GEO_OPTIONS} selected={brief.geos} onToggle={(v) => set("geos", toggleIn(brief.geos, v))} />
            </div>
            <div>
              <FieldLabel>Company shape</FieldLabel>
              <ChipToggle options={SHAPE_OPTIONS} selected={brief.shapes} onToggle={(v) => set("shapes", toggleIn(brief.shapes, v))} />
            </div>
            <div>
              <FieldLabel>Who counts as a lead</FieldLabel>
              <TextField value={brief.icp} onChange={(v) => set("icp", v)} placeholder="Describe them the way you would to a colleague" />
            </div>
            <div>
              <FieldLabel>Hunches worth testing</FieldLabel>
              <TextField value={brief.ideas} onChange={(v) => set("ideas", v)} />
              <div style={{ fontSize: 11.5, color: ink(0.55), marginTop: 5 }}>
                Half-formed is fine — I test hunches as their own branch instead of averaging them in.
              </div>
            </div>
          </div>
        )}
      </>
    );
  }

  if (turn === 3) {
    return (
      <>
        <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>And this is what I would treat as urgent.</h3>
        <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 600 }}>
          Fit tells me who could buy. These tell me who is deciding this quarter.
        </p>
        <div style={{ background: SURFACE_SOFT, border: `1px solid ${HAIRLINE}`, padding: "15px 17px", marginBottom: 18, fontSize: 14.5, lineHeight: 1.6 }}>
          I will rank on {brief.balance > 60 ? "how fresh the trigger is, then fit" : "how well they fit, then the trigger"}, and
          refuse to name a contact I am less than {brief.minConf}% sure of.
        </div>
        {expanded && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div>
              <FieldLabel>Signals that mean &ldquo;now&rdquo;</FieldLabel>
              <ChipToggle options={SIGNAL_OPTIONS} selected={brief.sigs} onToggle={(v) => set("sigs", toggleIn(brief.sigs, v))} />
            </div>
            <SliderField
              value={brief.balance}
              onChange={(v) => set("balance", v)}
              lo="Perfect fit"
              hi="Right now"
              valueLabel={brief.balance > 66 ? "Urgency-led" : brief.balance < 34 ? "Fit-led" : "Even"}
            />
            <SliderField value={brief.minConf} onChange={(v) => set("minConf", v)} min={40} max={95} lo="40%" hi="95%" valueLabel={`${brief.minConf}%`} />
          </div>
        )}
      </>
    );
  }

  if (turn === 4) {
    return (
      <>
        <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>Anything I should never do?</h3>
        <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 600 }}>
          The fastest way to make this useful is to tell me what would make it useless.
        </p>
        <div style={{ background: SURFACE_SOFT, border: `1px solid ${HAIRLINE}`, padding: "15px 17px", marginBottom: 18, fontSize: 14.5, lineHeight: 1.6 }}>
          {brief.rules}
        </div>
        {expanded && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div>
              <FieldLabel>Never show me</FieldLabel>
              <ChipToggle options={EXCLUSION_OPTIONS} selected={brief.excl} onToggle={(v) => set("excl", toggleIn(brief.excl, v))} />
            </div>
            <div>
              <FieldLabel>House rules</FieldLabel>
              <TextField value={brief.rules} onChange={(v) => set("rules", v)} placeholder="e.g. never contact anyone we spoke to this year" />
            </div>
          </div>
        )}
      </>
    );
  }

  return (
    <>
      <h3 style={{ fontSize: "clamp(22px,2.6vw,30px)", margin: "0 0 10px" }}>And how does your team actually work?</h3>
      <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.72), margin: "0 0 18px", maxWidth: 600 }}>
        So the suite matches your process instead of asking you to match ours.
      </p>
      <div style={{ background: SURFACE_SOFT, border: `1px solid ${HAIRLINE}`, padding: "15px 17px", marginBottom: 18, fontSize: 14.5, lineHeight: 1.6 }}>
        {brief.crm.join(" + ")}, {(brief.approver[0] ?? "you approve everything").toLowerCase()}, and a{" "}
        {brief.tone.join(", ").toLowerCase()} voice.
      </div>
      {expanded && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div>
            <FieldLabel>Where deals live</FieldLabel>
            <ChipToggle options={CRM_OPTIONS} selected={brief.crm} onToggle={(v) => set("crm", toggleIn(brief.crm, v))} />
          </div>
          <div>
            <FieldLabel>Who approves a send</FieldLabel>
            <ChipToggle options={APPROVER_OPTIONS} selected={brief.approver} onToggle={(v) => set("approver", toggleIn(brief.approver, v))} />
          </div>
          <div>
            <FieldLabel>Your pipeline stages</FieldLabel>
            <input
              value={brief.stageNames}
              onChange={(e) => set("stageNames", e.target.value)}
              style={{ width: "100%", border: `1px solid ${ink(0.3)}`, background: BG, padding: "10px 12px", fontSize: 13.5, fontWeight: 600 }}
            />
          </div>
          <div>
            <FieldLabel>How you write</FieldLabel>
            <ChipToggle options={TONE_OPTIONS} selected={brief.tone} onToggle={(v) => set("tone", toggleIn(brief.tone, v))} />
          </div>
        </div>
      )}
    </>
  );
}
