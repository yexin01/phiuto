"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

import { GRAPHITE, INK, INK_2 } from "@/lib/tokens";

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
import { ChipToggle, FieldLabel, HAIRLINE, SliderField, StateMark, TextField } from "./ui";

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
  stageNames: "Meeting booked, Evaluating, Proposal, Won",
  tone: ["Direct", "Technical"],
};

export const TURN_LABELS = ["Product", "What it is", "Who to chase", "What's urgent", "Never do this", "How you work"];

export function toggleIn(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : list.concat([value]);
}

export function shortText(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n).replace(/[ ,.]+$/, "")}…` : s;
}

function balanceWord(balance: number): string {
  return balance > 66 ? "urgency-led" : balance < 34 ? "fit-led" : "balanced";
}

export function briefSummary(index: number, b: BriefState): string {
  switch (index) {
    case 0:
      return b.url || "Not set";
    case 1:
      return shortText(b.extracted[1]?.value ?? "", 70);
    case 2:
      return shortText(b.icp, 70);
    case 3:
      return `${b.sigs.length} signals, ${balanceWord(b.balance)}`;
    case 4:
      return `${b.excl.length} exclusions. ${shortText(b.rules, 44)}`;
    case 5:
      return `${b.crm.join(", ")}, ${shortText(b.approver.join(", "), 30)}`;
    default:
      return "";
  }
}

/* ── the proof's type ─────────────────────────────────────────────────── */

const H3: CSSProperties = {
  fontSize: "var(--text-h3)",
  fontWeight: 540,
  lineHeight: 1.18,
  letterSpacing: "-0.014em",
  margin: "0 0 8px",
};

/** The scout's aside under its question: the interface voice. */
const ASIDE: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: 15,
  lineHeight: 1.55,
  color: INK_2,
  margin: "0 0 22px",
  maxWidth: "60ch",
};

/** The scout's proposal: a claim about your business, set in Literata. */
const PROPOSAL: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(18px, 1.45vw, 20px)",
  fontWeight: 420,
  lineHeight: 1.6,
  color: INK,
  margin: "0 0 14px",
  maxWidth: "62ch",
};

const FIELDS: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: 22,
  marginTop: 26,
  paddingTop: 22,
  borderTop: `1px solid ${HAIRLINE}`,
};

/** When each assumption's dotted rule arrives, in ms after the turn is shown. */
const STAGGER = 160;

/**
 * An assumption the scout made, marked the way the checker marks anything
 * inferred: a dotted graphite rule. Once the seller changes it, it is their
 * statement and stands in plain ink.
 */
function Assumed({ inferred, order = 0, children }: { inferred: boolean; order?: number; children: ReactNode }) {
  if (!inferred) return <>{children}</>;
  return (
    <span className="mk-infer" style={{ ["--mk-delay" as string]: `${240 + order * STAGGER}ms` } as CSSProperties}>
      {children}
    </span>
  );
}

/** The key to the marks, under a proposal. */
function Legend() {
  return (
    <p className="hint" style={{ margin: 0 }}>
      <span className="mk-infer" style={{ color: INK_2 }}>
        Dotted
      </span>
      : my assumption. Plain: what you told me.
    </p>
  );
}

function same(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((v, i) => v === b[i]);
}

/** The content of one of the brief's six turns: the proposal set as a proof,
 * and the chips, sliders and fields behind it once "Adjust" is clicked. */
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
  const uid = useId();
  const idOf = (name: string) => `${uid}-${name}`;
  const set = <K extends keyof BriefState>(key: K, value: BriefState[K]) =>
    setBrief((b) => ({ ...b, [key]: value }));

  if (turn === 0) {
    return (
      <>
        <h3 style={H3}>What are you selling?</h3>
        <p style={ASIDE}>
          A URL is enough. I read the site, the docs, the pricing page and the changelog myself —
          you don&#39;t have to summarise anything for me.
        </p>
        <FieldLabel htmlFor={idOf("url")}>Your website</FieldLabel>
        <input
          id={idOf("url")}
          className="input"
          value={brief.url}
          onChange={(e) => set("url", e.target.value)}
          placeholder="yourproduct.com"
          inputMode="url"
          autoComplete="url"
          spellCheck={false}
          aria-describedby={idOf("url-hint")}
          style={{ fontSize: 17 }}
        />
        <p id={idOf("url-hint")} className="hint" style={{ margin: "8px 0 0" }}>
          Decks, pricing PDFs and call notes help, but they are optional. The site alone is usually
          enough to start.
        </p>
        {usedSample && (
          <div style={{ marginTop: 22 }}>
            <FieldLabel>Read from the sample company</FieldLabel>
            <ul style={{ listStyle: "none", margin: 0, padding: 0, borderTop: `1px solid ${HAIRLINE}` }}>
              {SAMPLE_FILES.map((f) => (
                <li
                  key={f.name}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "2.6rem minmax(0,1fr) auto auto",
                    alignItems: "center",
                    gap: 12,
                    minHeight: 42,
                    borderBottom: `1px solid ${HAIRLINE}`,
                    fontSize: 14,
                  }}
                >
                  <span style={{ fontSize: 12.5, fontWeight: 650, color: GRAPHITE }}>{f.kind}</span>
                  <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
                  <span style={{ color: GRAPHITE, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}>{f.size}</span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 550 }}>
                    <StateMark state="done" size={14} />
                    Read
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </>
    );
  }

  if (turn === 1) {
    const fx = brief.extracted;
    const inferred = (i: number) => fx[i]?.value === EXTRACTED_DEFAULTS[i]?.value;
    const notes = [1, 3, 5, 6];
    return (
      <>
        <h3 style={H3}>Here&#39;s what I think you sell.</h3>
        <p style={ASIDE}>
          Fourteen pages read. Correct me now and everything downstream inherits the fix — or let
          it stand.
        </p>
        <p style={PROPOSAL}>
          <Assumed inferred={inferred(1)} order={0}>
            {fx[1]?.value}
          </Assumed>
          <Sup n={1} inferred={inferred(1)} />. Bought by a{" "}
          <Assumed inferred={inferred(3)} order={1}>
            {fx[3]?.value}
          </Assumed>
          <Sup n={2} inferred={inferred(3)} />.
        </p>
        <dl style={{ margin: "0 0 18px", display: "grid", gridTemplateColumns: "auto minmax(0, 1fr)", gap: "6px 18px" }}>
          <dt style={{ fontSize: 13.5, fontWeight: 650, color: INK_2, paddingTop: 3 }}>Price band</dt>
          <dd style={{ ...PROPOSAL, fontSize: 17, margin: 0 }}>
            <Assumed inferred={inferred(5)} order={2}>
              {fx[5]?.value}
            </Assumed>
            <Sup n={3} inferred={inferred(5)} />
          </dd>
          <dt style={{ fontSize: 13.5, fontWeight: 650, color: INK_2, paddingTop: 3 }}>You beat</dt>
          <dd style={{ ...PROPOSAL, fontSize: 17, margin: 0 }}>
            <Assumed inferred={inferred(6)} order={3}>
              {fx[6]?.value}
            </Assumed>
            <Sup n={4} inferred={inferred(6)} />
          </dd>
        </dl>
        <ol aria-label="Where each assumption came from" style={{ listStyle: "none", margin: "0 0 14px", padding: 0, display: "grid", gap: 6 }}>
          {notes.map((fi, k) => {
            const field = fx[fi];
            if (!field) return null;
            const guess = inferred(fi);
            return (
              <li
                key={field.label}
                className="note"
                data-kind={guess ? "infer" : undefined}
                style={{ display: "grid", gridTemplateColumns: "1.7em minmax(0,1fr)" }}
              >
                <span className="note-n" style={guess ? undefined : { color: INK }}>
                  {k + 1}
                </span>
                <span>
                  {guess ? (
                    <>
                      <span className="note-verdict">Inferred.</span> Read from {field.source}.{" "}
                      <span className="note-when">{field.conf} sure.</span>
                    </>
                  ) : (
                    <span className="note-verdict" style={{ color: INK }}>
                      Stated by you.
                    </span>
                  )}
                </span>
              </li>
            );
          })}
        </ol>
        <Legend />
        {expanded && (
          <div style={FIELDS}>
            {fx.map((field, i) => (
              <div key={field.label}>
                <FieldLabel htmlFor={idOf(`x${i}`)}>{field.label}</FieldLabel>
                <input
                  id={idOf(`x${i}`)}
                  className="input"
                  value={field.value}
                  aria-describedby={idOf(`x${i}-src`)}
                  onChange={(e) => {
                    const next = fx.slice();
                    next[i] = { ...(next[i] as ExtractedField), value: e.target.value };
                    set("extracted", next);
                  }}
                />
                <p id={idOf(`x${i}-src`)} className="hint" style={{ margin: "6px 0 0" }}>
                  From {field.source}, {field.conf} sure
                </p>
              </div>
            ))}
          </div>
        )}
      </>
    );
  }

  if (turn === 2) {
    return (
      <>
        <h3 style={H3}>So this is who I would go after.</h3>
        <p style={ASIDE}>
          Built from your two closed deals and the shape of your product — not from a generic ICP
          template.
        </p>
        <p style={PROPOSAL}>
          <Assumed inferred={brief.icp === INITIAL_BRIEF.icp}>{brief.icp}</Assumed>
        </p>
        <Legend />
        {expanded && (
          <div style={FIELDS}>
            <div>
              <FieldLabel id={idOf("geo")}>Geography</FieldLabel>
              <ChipToggle labelledBy={idOf("geo")} options={GEO_OPTIONS} selected={brief.geos} onToggle={(v) => set("geos", toggleIn(brief.geos, v))} />
            </div>
            <div>
              <FieldLabel id={idOf("shape")}>Company shape</FieldLabel>
              <ChipToggle labelledBy={idOf("shape")} options={SHAPE_OPTIONS} selected={brief.shapes} onToggle={(v) => set("shapes", toggleIn(brief.shapes, v))} />
            </div>
            <div>
              <FieldLabel htmlFor={idOf("icp")}>Who counts as a lead</FieldLabel>
              <TextField id={idOf("icp")} value={brief.icp} onChange={(v) => set("icp", v)} placeholder="Describe them the way you would to a colleague" />
            </div>
            <div>
              <FieldLabel htmlFor={idOf("ideas")}>Hunches worth testing</FieldLabel>
              <TextField id={idOf("ideas")} value={brief.ideas} onChange={(v) => set("ideas", v)} ariaDescribedBy={idOf("ideas-hint")} />
              <p id={idOf("ideas-hint")} className="hint" style={{ margin: "6px 0 0" }}>
                Half-formed is fine — I test hunches as their own branch instead of averaging them in.
              </p>
            </div>
          </div>
        )}
      </>
    );
  }

  if (turn === 3) {
    const balanceGuess = brief.balance === INITIAL_BRIEF.balance;
    const confGuess = brief.minConf === INITIAL_BRIEF.minConf;
    return (
      <>
        <h3 style={H3}>And this is what I would treat as urgent.</h3>
        <p style={ASIDE}>Fit tells me who could buy. These tell me who is deciding this quarter.</p>
        <p style={PROPOSAL}>
          I will rank on{" "}
          <Assumed inferred={balanceGuess} order={0}>
            {brief.balance > 60 ? "how fresh the trigger is, then fit" : "how well they fit, then the trigger"}
          </Assumed>
          , and refuse to name a contact I am less than{" "}
          <Assumed inferred={confGuess} order={1}>
            <span style={{ fontVariantNumeric: "tabular-nums" }}>{brief.minConf}%</span>
          </Assumed>{" "}
          sure of.
        </p>
        <Legend />
        {expanded && (
          <div style={FIELDS}>
            <div>
              <FieldLabel id={idOf("sigs")}>Signals that mean &ldquo;now&rdquo;</FieldLabel>
              <ChipToggle labelledBy={idOf("sigs")} options={SIGNAL_OPTIONS} selected={brief.sigs} onToggle={(v) => set("sigs", toggleIn(brief.sigs, v))} />
            </div>
            <div>
              <FieldLabel htmlFor={idOf("balance")}>What to rank on first</FieldLabel>
              <SliderField
                id={idOf("balance")}
                value={brief.balance}
                onChange={(v) => set("balance", v)}
                lo="Perfect fit"
                hi="Right now"
                valueLabel={brief.balance > 66 ? "Urgency-led" : brief.balance < 34 ? "Fit-led" : "Even"}
              />
            </div>
            <div>
              <FieldLabel htmlFor={idOf("conf")}>Lowest confidence to name a contact</FieldLabel>
              <SliderField
                id={idOf("conf")}
                value={brief.minConf}
                onChange={(v) => set("minConf", v)}
                min={40}
                max={95}
                lo="40%"
                hi="95%"
                valueLabel={`${brief.minConf}%`}
              />
            </div>
          </div>
        )}
      </>
    );
  }

  if (turn === 4) {
    return (
      <>
        <h3 style={H3}>Anything I should never do?</h3>
        <p style={ASIDE}>The fastest way to make this useful is to tell me what would make it useless.</p>
        <p style={PROPOSAL}>
          <Assumed inferred={brief.rules === INITIAL_BRIEF.rules}>{brief.rules}</Assumed>
        </p>
        <Legend />
        {expanded && (
          <div style={FIELDS}>
            <div>
              <FieldLabel id={idOf("excl")}>Never show me</FieldLabel>
              <ChipToggle labelledBy={idOf("excl")} options={EXCLUSION_OPTIONS} selected={brief.excl} onToggle={(v) => set("excl", toggleIn(brief.excl, v))} />
            </div>
            <div>
              <FieldLabel htmlFor={idOf("rules")}>House rules</FieldLabel>
              <TextField id={idOf("rules")} value={brief.rules} onChange={(v) => set("rules", v)} placeholder="e.g. never contact anyone we spoke to this year" />
            </div>
          </div>
        )}
      </>
    );
  }

  return (
    <>
      <h3 style={H3}>And how does your team actually work?</h3>
      <p style={ASIDE}>So the suite matches your process instead of asking you to match ours.</p>
      <p style={PROPOSAL}>
        <Assumed inferred={same(brief.crm, INITIAL_BRIEF.crm)} order={0}>
          {brief.crm.join(" + ") || "No CRM yet"}
        </Assumed>
        ,{" "}
        <Assumed inferred={same(brief.approver, INITIAL_BRIEF.approver)} order={1}>
          {brief.approver[0] ?? "you approve everything"}
        </Assumed>
        , and a{" "}
        <Assumed inferred={same(brief.tone, INITIAL_BRIEF.tone)} order={2}>
          {brief.tone.join(", ").toLowerCase()}
        </Assumed>{" "}
        voice.
      </p>
      <Legend />
      {expanded && (
        <div style={FIELDS}>
          <div>
            <FieldLabel id={idOf("crm")}>Where deals live</FieldLabel>
            <ChipToggle labelledBy={idOf("crm")} options={CRM_OPTIONS} selected={brief.crm} onToggle={(v) => set("crm", toggleIn(brief.crm, v))} />
          </div>
          <div>
            <FieldLabel id={idOf("approver")}>Who approves a send</FieldLabel>
            <ChipToggle labelledBy={idOf("approver")} options={APPROVER_OPTIONS} selected={brief.approver} onToggle={(v) => set("approver", toggleIn(brief.approver, v))} />
          </div>
          <div>
            <FieldLabel htmlFor={idOf("stages")}>Your pipeline stages</FieldLabel>
            <input id={idOf("stages")} className="input" value={brief.stageNames} onChange={(e) => set("stageNames", e.target.value)} />
          </div>
          <div>
            <FieldLabel id={idOf("tone")}>How you write</FieldLabel>
            <ChipToggle labelledBy={idOf("tone")} options={TONE_OPTIONS} selected={brief.tone} onToggle={(v) => set("tone", toggleIn(brief.tone, v))} />
          </div>
        </div>
      )}
    </>
  );
}

/** The note number after a marked assumption. Decorative: the note list is read in order. */
function Sup({ n, inferred }: { n: number; inferred: boolean }) {
  return (
    <sup className="mk-ref" aria-hidden="true" data-kind={inferred ? "infer" : "signal"}>
      {n}
    </sup>
  );
}
