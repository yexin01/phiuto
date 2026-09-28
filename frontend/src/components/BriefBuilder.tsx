"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import {
  CAPS,
  CARD,
  Chip,
  FlashLine,
  INPUT,
  StatusPill,
  ToolButton,
  scrollToSection,
  useFlash,
  useFocusClearance,
} from "@/components/ToolParts";
import {
  clearStored,
  copyText,
  downloadText,
  printSummary,
  consumeShareHash,
  buildShareUrl,
  readStored,
  writeStored,
} from "@/lib/browser";
import {
  BRIEF_DISCLAIMER,
  BRIEF_LIMITS,
  EMPTY_BRIEF,
  GEOS,
  PERSONAS,
  SIGNALS,
  SIZE_BANDS,
  briefToJson,
  briefToMarkdown,
  compileBrief,
  sanitizeBrief,
} from "@/lib/brief";
import type { BriefInput } from "@/lib/brief";
import { CONTACT_LABEL, LINKEDIN_URL } from "@/lib/site";
import { ACCENT, ACCENT_DEEP, INK, ink } from "@/lib/tokens";

const STORAGE_KEY = "phiuto:brief:v1";

/** How many questions to show before "+N more" — the full list is in every export. */
const QUESTIONS_SHOWN = 5;

/** Two worked briefs, from two different sectors, so the tool shows it is not built for one. */
const EXAMPLES: { label: string; brief: BriefInput }[] = [
  {
    label: "Example: CSRD reporting software",
    brief: {
      ...EMPTY_BRIEF,
      offer: "We sell a CSRD reporting tool to mid-sized companies in Sweden. I want sustainability leads.",
    },
  },
  {
    label: "Example: predictive maintenance",
    brief: {
      ...EMPTY_BRIEF,
      offer: "We sell predictive-maintenance sensors and software to manufacturers.",
      target: "Manufacturers with several production sites",
      size: "250–999",
      geo: ["Sweden"],
      personas: ["Operations"],
      signals: ["Expansion"],
      competitors: "Acme Condition Monitoring, Nordic ServiceCo",
      goal: "30",
    },
  },
];

const toggle = (list: string[], v: string) =>
  list.includes(v) ? list.filter((x) => x !== v) : [...list, v];

function Label({ htmlFor, children, hint }: { htmlFor?: string; children: string; hint?: string }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <label htmlFor={htmlFor} style={{ fontSize: 16, fontWeight: 700, lineHeight: 1.3 }}>
        {children}
      </label>
      {hint && (
        <div id={htmlFor ? `${htmlFor}-hint` : undefined} style={{ fontSize: 14, lineHeight: 1.45, color: ink(0.62), marginTop: 2 }}>
          {hint}
        </div>
      )}
    </div>
  );
}

function ChipGroup({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div role="group" aria-labelledby={id} style={{ marginBottom: 22 }}>
      <div id={id} style={{ marginBottom: 8 }}>
        <span style={{ fontSize: 16, fontWeight: 700, lineHeight: 1.3 }}>{label}</span>
        {hint && <span style={{ display: "block", fontSize: 14, lineHeight: 1.45, color: ink(0.62), marginTop: 2 }}>{hint}</span>}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>{children}</div>
    </div>
  );
}

const H3: React.CSSProperties = { ...CAPS, color: ACCENT_DEEP, margin: "0 0 12px" };

/**
 * "Write the brief. See what the scout would ask." — the demo as the call to
 * action (pattern 7 in `docs/SITE-CRAFT.md`), and the first half of the
 * scouting interview made real: the seller's words go in, a seller model with
 * every field marked stated / inferred / unknown comes out, with the questions
 * the live scout would ask and the plan it would propose.
 *
 * It runs by fixed rules in the visitor's browser (`lib/brief.ts`) and says so.
 * Nothing is sent anywhere; the draft stays in `localStorage`, and the share
 * link carries it in the URL fragment, which no server receives.
 */
export function BriefBuilder() {
  const [brief, setBrief] = useState<BriefInput>(EMPTY_BRIEF);
  // Nothing is written to storage until the visitor has changed something: an
  // untouched visitor leaves no trace, and Reset can actually clear the draft.
  const [armed, setArmed] = useState(false);
  const restored = useRef(false);
  const root = useRef<HTMLDivElement>(null);
  useFocusClearance(root);
  const [message, flash] = useFlash();

  // Restore after mount, never during render, and re-apply on `hashchange`: a
  // share link pasted into the tab this page is already open in changes only the
  // fragment, so nothing remounts.
  useEffect(() => {
    const applyLink = (): boolean => {
      const shared = sanitizeBrief(consumeShareHash("brief"));
      if (!shared) return false;
      setBrief(shared);
      scrollToSection("brief");
      return true;
    };
    // Once only: Strict Mode re-runs effects in development, and a second pass
    // would find the fragment already consumed and load the old draft over the link.
    if (!restored.current) {
      restored.current = true;
      if (!applyLink()) {
        try {
          const stored = readStored(STORAGE_KEY);
          const saved = stored ? sanitizeBrief(JSON.parse(stored)) : null;
          if (saved) setBrief(saved);
        } catch {
          // A corrupt draft is just no draft.
        }
      }
    }
    window.addEventListener("hashchange", applyLink);
    return () => window.removeEventListener("hashchange", applyLink);
  }, []);

  useEffect(() => {
    if (armed) writeStored(STORAGE_KEY, JSON.stringify(brief));
  }, [armed, brief]);

  const model = useMemo(() => compileBrief(brief), [brief]);
  const markdown = useMemo(() => briefToMarkdown(model), [model]);
  const set = <K extends keyof BriefInput>(k: K, v: BriefInput[K]) => {
    setArmed(true);
    setBrief((b) => ({ ...b, [k]: v }));
  };

  const reset = () => {
    setArmed(false);
    setBrief(EMPTY_BRIEF);
    clearStored(STORAGE_KEY);
    flash("Cleared.");
  };
  const copyMd = async () =>
    flash((await copyText(markdown)) ? "Brief copied as Markdown." : "Copy failed — download it instead.");
  const copyLink = async () => {
    const url = buildShareUrl("brief", brief);
    if (await copyText(url)) flash("Link copied. It holds your brief, not a server.");
    else window.prompt("Copy this link:", url);
  };
  const copyAndOpen = async () =>
    flash(
      (await copyText(markdown))
        ? "Brief copied — paste it into the message."
        : "Could not copy — use “Copy Markdown” first.",
    );

  const { counts, questions } = model;
  const shown = questions.slice(0, QUESTIONS_SHOWN);

  return (
    <div ref={root}>
      <div
        data-cols
        style={{ display: "grid", gridTemplateColumns: "5fr 7fr", gap: 48, alignItems: "start" }}
      >
        {/* The brief. `minWidth: 0` on both grid children — see SellingTimeCalculator. */}
        <div style={{ ...CARD, minWidth: 0 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 22 }}>
            {EXAMPLES.map((ex) => (
              <ToolButton
                key={ex.label}
                onClick={() => {
                  setArmed(true);
                  setBrief(ex.brief);
                }}
              >
                {ex.label}
              </ToolButton>
            ))}
          </div>

          <div style={{ marginBottom: 22 }}>
            <Label htmlFor="brief-offer" hint="One or two sentences. What it is and the problem it solves.">
              What do you sell?
            </Label>
            <textarea
              id="brief-offer"
              value={brief.offer}
              maxLength={BRIEF_LIMITS.offer}
              rows={3}
              onChange={(e) => set("offer", e.target.value)}
              aria-describedby="brief-offer-hint"
              style={{ ...INPUT, resize: "vertical" }}
            />
          </div>

          <div style={{ marginBottom: 22 }}>
            <Label htmlFor="brief-target" hint="A sector, a situation, anything they have in common.">
              Which companies buy it?
            </Label>
            <textarea
              id="brief-target"
              value={brief.target}
              maxLength={BRIEF_LIMITS.target}
              rows={2}
              onChange={(e) => set("target", e.target.value)}
              aria-describedby="brief-target-hint"
              style={{ ...INPUT, resize: "vertical" }}
            />
          </div>

          <ChipGroup id="brief-size" label="How big are they?" hint="Employees. Tap again to clear.">
            {SIZE_BANDS.map((s) => (
              <Chip key={s} label={s} on={brief.size === s} onClick={() => set("size", brief.size === s ? "" : s)} />
            ))}
          </ChipGroup>

          <ChipGroup id="brief-geo" label="Where are they?">
            {GEOS.map((g) => (
              <Chip key={g} label={g} on={brief.geo.includes(g)} onClick={() => set("geo", toggle(brief.geo, g))} />
            ))}
          </ChipGroup>

          <ChipGroup id="brief-personas" label="Who buys?" hint="Pick everyone who decides, influences or blocks.">
            {PERSONAS.map((p) => (
              <Chip
                key={p}
                label={p}
                on={brief.personas.includes(p)}
                onClick={() => set("personas", toggle(brief.personas, p))}
              />
            ))}
          </ChipGroup>

          <ChipGroup id="brief-signals" label="What makes them buy now?" hint="Observable events, not intentions.">
            {SIGNALS.map((s) => (
              <Chip
                key={s.key}
                label={s.label}
                on={brief.signals.includes(s.label)}
                onClick={() => set("signals", toggle(brief.signals, s.label))}
              />
            ))}
          </ChipGroup>

          <div style={{ marginBottom: 22 }}>
            <Label htmlFor="brief-competitors" hint="Who you lose to. Separate with commas.">
              Competitors
            </Label>
            <input
              id="brief-competitors"
              type="text"
              value={brief.competitors}
              maxLength={BRIEF_LIMITS.competitors}
              onChange={(e) => set("competitors", e.target.value)}
              aria-describedby="brief-competitors-hint"
              style={INPUT}
            />
          </div>

          <div style={{ marginBottom: 22 }}>
            <Label htmlFor="brief-exclusions" hint="Customers, competitors, open deals. Separate with commas.">
              Companies to skip
            </Label>
            <input
              id="brief-exclusions"
              type="text"
              value={brief.exclusions}
              maxLength={BRIEF_LIMITS.exclusions}
              onChange={(e) => set("exclusions", e.target.value)}
              aria-describedby="brief-exclusions-hint"
              style={INPUT}
            />
          </div>

          <div>
            <Label htmlFor="brief-goal" hint="How many qualified leads make this search done. Blank means 50.">
              Definition of done
            </Label>
            <input
              id="brief-goal"
              type="text"
              inputMode="numeric"
              value={brief.goal}
              placeholder="50"
              onChange={(e) => set("goal", e.target.value.replace(/\D/g, "").slice(0, BRIEF_LIMITS.goal))}
              aria-describedby="brief-goal-hint"
              style={{ ...INPUT, width: 112, fontWeight: 700 }}
            />
          </div>
        </div>

        {/* What the scout makes of it */}
        <div style={{ minWidth: 0 }}>
          {!model.ready ? (
            <div key="empty" style={{ ...CARD, border: `2px dashed ${INK}` }}>
              <div style={H3}>The seller model</div>
              <p style={{ fontSize: 18, lineHeight: 1.5, margin: "0 0 10px", fontWeight: 700 }}>
                Start with what you sell.
              </p>
              <p style={{ fontSize: 16, lineHeight: 1.55, margin: 0, color: ink(0.7) }}>
                The model builds as you type: every field marked stated, inferred or unknown, the
                questions the scout would ask, and the search plan it would propose. Or load an
                example.
              </p>
            </div>
          ) : (
            <div key="model" style={{ ...CARD, overflowWrap: "anywhere" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: 12,
                  flexWrap: "wrap",
                  marginBottom: 14,
                }}
              >
                <div style={{ ...H3, margin: 0 }}>The seller model</div>
                <div style={{ fontSize: 14, fontWeight: 700, color: ink(0.7) }}>
                  {counts.stated} stated · {counts.inferred} inferred · {counts.unknown} unknown
                </div>
              </div>

              <dl style={{ margin: 0 }}>
                {model.fields.map((f) => (
                  <div
                    key={f.key}
                    data-stack-sm
                    style={{
                      display: "grid",
                      gridTemplateColumns: "150px 1fr auto",
                      gap: 14,
                      alignItems: "baseline",
                      padding: "11px 0",
                      borderTop: `1px solid ${ink(0.25)}`,
                    }}
                  >
                    <dt style={{ fontSize: 14, fontWeight: 800, color: ink(0.62) }}>{f.label}</dt>
                    <dd style={{ margin: 0, fontSize: 16, lineHeight: 1.45, overflowWrap: "anywhere" }}>
                      {f.value}
                      {f.note && (
                        <span style={{ display: "block", fontSize: 14, color: ink(0.62), marginTop: 2 }}>
                          {f.note}
                        </span>
                      )}
                    </dd>
                    <dd style={{ margin: 0 }}>
                      <StatusPill status={f.status} />
                    </dd>
                  </div>
                ))}
              </dl>
              <p style={{ fontSize: 14.5, lineHeight: 1.5, margin: "12px 0 0", color: ink(0.7), borderTop: `1px solid ${ink(0.25)}`, paddingTop: 12 }}>
                <b>Market.</b> {model.market.note}
              </p>

              {shown.length > 0 && (
                <div style={{ marginTop: 28 }}>
                  <div style={H3}>What the scout would ask</div>
                  <ol style={{ margin: 0, padding: 0, listStyle: "none" }}>
                    {shown.map((q, i) => (
                      <li
                        key={`${q.field}-${i}`}
                        style={{ padding: "11px 0", borderTop: `1px solid ${ink(0.25)}` }}
                      >
                        <div style={{ fontSize: 16, fontWeight: 700, lineHeight: 1.4 }}>{q.ask}</div>
                        <div style={{ fontSize: 14, lineHeight: 1.45, color: ink(0.62), marginTop: 3 }}>
                          Assumption otherwise: {q.assumption}
                        </div>
                      </li>
                    ))}
                  </ol>
                  {questions.length > shown.length && (
                    <p style={{ fontSize: 14, color: ink(0.62), margin: "8px 0 0" }}>
                      + {questions.length - shown.length} more in the export.
                    </p>
                  )}
                </div>
              )}

              <div style={{ marginTop: 28 }}>
                <div style={H3}>Definition of done · default thresholds</div>
                <ul style={{ margin: 0, paddingLeft: 20, fontSize: 16, lineHeight: 1.55 }}>
                  {model.criteria.map((c) => (
                    <li key={c} style={{ marginBottom: 6 }}>
                      {c}
                    </li>
                  ))}
                </ul>
              </div>

              <div style={{ marginTop: 28 }}>
                <div style={H3}>The plan it would propose</div>
                <ol style={{ margin: 0, padding: 0, listStyle: "none" }}>
                  {model.plan.map((p) => (
                    <li
                      key={p.rung}
                      data-stack-sm
                      style={{
                        display: "grid",
                        gridTemplateColumns: "44px minmax(0, 1fr)",
                        gap: 14,
                        padding: "11px 0",
                        borderTop: `1px solid ${ink(0.25)}`,
                      }}
                    >
                      <span style={{ fontSize: 22, fontWeight: 800, color: ACCENT, lineHeight: 1.2 }}>{p.rung}</span>
                      <span style={{ fontSize: 16, lineHeight: 1.5, minWidth: 0, overflowWrap: "anywhere" }}>
                        <b>{p.title}.</b> {p.detail}
                      </span>
                    </li>
                  ))}
                </ol>
                <p style={{ fontSize: 14.5, lineHeight: 1.5, color: ink(0.7), margin: "10px 0 0" }}>
                  <b>Yield, cost and duration are not estimated here.</b> They appear at plan preview,
                  before anything is spent.
                </p>
              </div>

              <div style={{ marginTop: 28 }}>
                <div style={H3}>What it will not attempt</div>
                <ul style={{ margin: 0, paddingLeft: 20, fontSize: 16, lineHeight: 1.55 }}>
                  {model.wontAttempt.map((w) => (
                    <li key={w} style={{ marginBottom: 6 }}>
                      {w}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <p style={{ fontSize: 14.5, lineHeight: 1.55, color: ink(0.7), margin: "16px 0 16px", maxWidth: 720 }}>
            {BRIEF_DISCLAIMER}
          </p>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
            {model.ready && (
              <>
                <a
                  href={LINKEDIN_URL}
                  target="_blank"
                  rel="noopener"
                  onClick={copyAndOpen}
                  className="btn btn-accent"
                  style={{ fontSize: 15, padding: "12px 20px" }}
                >
                  Copy this brief &amp; {CONTACT_LABEL.toLowerCase()} on LinkedIn
                </a>
                <ToolButton onClick={copyMd}>Copy Markdown</ToolButton>
                <ToolButton onClick={() => downloadText("phiuto-brief.md", markdown, "text/markdown")}>
                  Download .md
                </ToolButton>
                <ToolButton
                  onClick={() => downloadText("phiuto-brief.json", briefToJson(brief, model), "application/json")}
                >
                  Download .json
                </ToolButton>
                <ToolButton onClick={copyLink}>Copy share link</ToolButton>
                <ToolButton onClick={printSummary}>Print / save as PDF</ToolButton>
              </>
            )}
            <ToolButton onClick={reset}>Reset</ToolButton>
          </div>
          <div style={{ marginTop: 10 }}>
            <FlashLine message={message} />
          </div>
          <p style={{ fontSize: 13.5, lineHeight: 1.5, color: ink(0.6), margin: "8px 0 0", maxWidth: 720 }}>
            Runs in your browser. Nothing you write is sent anywhere; the draft stays on this device.
          </p>
        </div>
      </div>

      {/* Print-only: the brief as a plain document, shown only when the Print button asked. */}
      <div className="print-only" data-print-area style={{ color: INK }}>
        <h2 style={{ fontSize: 24, margin: "0 0 8px" }}>Scouting brief</h2>
        <p style={{ fontSize: 12.5, fontStyle: "italic", margin: "0 0 14px" }}>{BRIEF_DISCLAIMER}</p>
        <h3 style={{ fontSize: 15, margin: "0 0 6px" }}>Seller model</h3>
        <ul style={{ fontSize: 12.5, lineHeight: 1.5, margin: "0 0 8px", paddingLeft: 18 }}>
          {model.fields.map((f) => (
            <li key={f.key}>
              <b>{f.label}</b> — {f.value} [{f.status}]{f.note ? ` — ${f.note}` : ""}
            </li>
          ))}
        </ul>
        <p style={{ fontSize: 12.5, margin: "0 0 14px" }}>Market: {model.market.note}</p>
        {questions.length > 0 && (
          <>
            <h3 style={{ fontSize: 15, margin: "0 0 6px" }}>What the scout would ask</h3>
            <ol style={{ fontSize: 12.5, lineHeight: 1.5, margin: "0 0 14px", paddingLeft: 18 }}>
              {questions.map((q, i) => (
                <li key={`${q.field}-${i}`}>
                  {q.ask} <i>Assumption otherwise: {q.assumption}</i>
                </li>
              ))}
            </ol>
          </>
        )}
        {model.ready && (
          <>
            <h3 style={{ fontSize: 15, margin: "0 0 6px" }}>Definition of done (default thresholds)</h3>
            <ul style={{ fontSize: 12.5, lineHeight: 1.5, margin: "0 0 14px", paddingLeft: 18 }}>
              {model.criteria.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <h3 style={{ fontSize: 15, margin: "0 0 6px" }}>Search plan</h3>
            <ul style={{ fontSize: 12.5, lineHeight: 1.5, margin: "0 0 6px", paddingLeft: 18 }}>
              {model.plan.map((p) => (
                <li key={p.rung}>
                  <b>
                    {p.rung} — {p.title}.
                  </b>{" "}
                  {p.detail}
                </li>
              ))}
            </ul>
            <p style={{ fontSize: 12.5, margin: "0 0 14px" }}>
              Expected yield, cost and duration: shown at plan preview, before anything is spent.
            </p>
            <h3 style={{ fontSize: 15, margin: "0 0 6px" }}>Will not be attempted</h3>
            <ul style={{ fontSize: 12.5, lineHeight: 1.5, margin: 0, paddingLeft: 18 }}>
              {model.wontAttempt.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}
