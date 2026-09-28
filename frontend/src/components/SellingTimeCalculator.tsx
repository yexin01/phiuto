"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import {
  CAPS,
  CARD,
  FlashLine,
  INPUT,
  ToolButton,
  scrollToSection,
  useFlash,
  useFocusClearance,
} from "@/components/ToolParts";
import {
  clearStored,
  copyText,
  printSummary,
  consumeShareHash,
  buildShareUrl,
  readStored,
  writeStored,
} from "@/lib/browser";
import {
  CURRENCIES,
  ROI_KEYS,
  ROI_LABELS,
  WORKING_WEEKS,
  WORK_WEEK_HOURS,
  computeRoi,
  formatMoney,
  formatNumber,
  parseField,
  resolveInputs,
  roiSpec,
  roiSummary,
  sanitizeRoiShare,
} from "@/lib/roi";
import type { CurrencyCode, RoiKey, RoiRaw } from "@/lib/roi";
import { CONTACT_LABEL, LINKEDIN_URL } from "@/lib/site";
import { ACCENT, ACCENT_DEEP, INK, ink } from "@/lib/tokens";

const STORAGE_KEY = "phiuto:calculator:v1";

/** Per field: the hint under the label and the unit shown beside the number. */
const META: Record<RoiKey, { hint: string; unit: "money" | "h" | "%" | "min" | "" }> = {
  sellers: { hint: "Founders count.", unit: "" },
  researchHours: {
    hint: "Building lists, finding the person, checking they are still there, reading enough to open well.",
    unit: "h",
  },
  hourlyCost: { hint: "Salary plus overhead, divided by the hours actually worked.", unit: "money" },
  leadsPerMonth: { hint: "People worth a conversation — not records in a file.", unit: "" },
  toolSpend: { hint: "Database seats, enrichment, list subscriptions.", unit: "money" },
  outsourcedSpend: {
    hint: "A part-time SDR, an agency, freelance research. Zero is a fine answer.",
    unit: "money",
  },
  handoffShare: {
    hint: "Your assumption, not our claim. The 50% it starts at is a placeholder — we publish no figure for this.",
    unit: "%",
  },
  minutesPerConversation: { hint: "Only used to turn hours back into conversations.", unit: "min" },
};

const GROUPS: { title: string; keys: RoiKey[] }[] = [
  { title: "Your team", keys: ["sellers", "researchHours", "hourlyCost", "leadsPerMonth"] },
  { title: "What finding leads costs you today", keys: ["toolSpend", "outsourcedSpend"] },
  { title: "What you would hand over", keys: ["handoffShare", "minutesPerConversation"] },
];

function unitLabel(unit: string, currency: CurrencyCode): string {
  if (unit === "money") return CURRENCIES.find((c) => c.code === currency)?.label.split(" ")[0] ?? "";
  return unit;
}

function Field({
  k,
  currency,
  typed,
  value,
  onType,
  onBlur,
}: {
  k: RoiKey;
  currency: CurrencyCode;
  /** What the visitor typed; undefined while the field still holds its placeholder. */
  typed: string | undefined;
  value: number;
  onType: (k: RoiKey, v: string) => void;
  onBlur: (k: RoiKey) => void;
}) {
  const spec = roiSpec(k, currency);
  const id = `calc-${k}`;
  const placeholder = typed === undefined;
  return (
    <div style={{ marginBottom: 22 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: 12,
          flexWrap: "wrap",
          marginBottom: 4,
        }}
      >
        <label htmlFor={id} style={{ fontSize: 16, fontWeight: 700, lineHeight: 1.3 }}>
          {ROI_LABELS[k]}
        </label>
        {placeholder && (
          <span
            style={{
              fontSize: 11.5,
              fontWeight: 800,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              color: ink(0.62),
              border: `1px dashed ${ink(0.5)}`,
              padding: "2px 7px",
            }}
          >
            placeholder
          </span>
        )}
      </div>
      <div id={`${id}-hint`} style={{ fontSize: 14, lineHeight: 1.45, color: ink(0.62), marginBottom: 8 }}>
        {META[k].hint}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: "10px 14px", flexWrap: "wrap" }}>
        <input
          id={id}
          type="number"
          inputMode="decimal"
          min={spec.min}
          max={spec.max}
          step={spec.step}
          value={typed ?? String(spec.def)}
          onChange={(e) => onType(k, e.target.value)}
          onBlur={() => onBlur(k)}
          aria-describedby={`${id}-hint`}
          style={{ ...INPUT, width: 112, flex: "none", fontWeight: 700 }}
        />
        <span style={{ fontSize: 14, fontWeight: 700, color: ink(0.62), width: 34, flex: "none" }}>
          {unitLabel(META[k].unit, currency)}
        </span>
        <input
          type="range"
          min={spec.min}
          max={spec.max}
          step={spec.step}
          value={value}
          onChange={(e) => onType(k, e.target.value)}
          aria-label={`${ROI_LABELS[k]} — slider`}
          style={{ flex: "1 1 140px", minWidth: 0, accentColor: ACCENT }}
        />
      </div>
    </div>
  );
}

function Stat({
  label,
  value,
  note,
  strong,
}: {
  label: string;
  value: string;
  note?: string;
  strong?: boolean;
}) {
  return (
    <div style={{ padding: "12px 0", borderTop: `1px solid ${ink(0.25)}` }}>
      <dt style={{ ...CAPS, marginBottom: 4 }}>{label}</dt>
      <dd style={{ margin: 0 }}>
        <span
          style={{
            fontSize: strong ? 28 : 22,
            fontWeight: 800,
            letterSpacing: "-0.015em",
            lineHeight: 1.15,
          }}
        >
          {value}
        </span>
        {note && (
          <span style={{ display: "block", fontSize: 14, lineHeight: 1.45, color: ink(0.62), marginTop: 2 }}>
            {note}
          </span>
        )}
      </dd>
    </div>
  );
}

/**
 * "Your arithmetic, not ours." — pattern 5 in `docs/SITE-CRAFT.md`.
 *
 * The visitor supplies every number; the page runs them through arithmetic it
 * shows, and publishes none of its own. Nothing is sent anywhere: the state
 * lives in this component, in `localStorage` on this device, and — only when
 * the visitor asks for a share link — in the URL fragment, which no server
 * receives. The maths is in `lib/roi.ts`.
 */
export function SellingTimeCalculator() {
  const [currency, setCurrency] = useState<CurrencyCode>("SEK");
  const [raw, setRaw] = useState<RoiRaw>({});
  // Nothing is written to storage until the visitor has changed something: an
  // untouched visitor leaves no trace, and Reset can actually clear the draft.
  const [armed, setArmed] = useState(false);
  const restored = useRef(false);
  const root = useRef<HTMLDivElement>(null);
  useFocusClearance(root);
  const [message, flash] = useFlash();

  // Restore after mount, never during render: the server has no fragment and no
  // storage, so the first client render must match it exactly. A share link
  // pasted into the tab this page is already open in only changes the fragment —
  // no reload, no remount — so `hashchange` has to apply it too.
  useEffect(() => {
    const applyLink = (): boolean => {
      const shared = sanitizeRoiShare(consumeShareHash("calc"));
      if (!shared) return false;
      setCurrency(shared.currency);
      setRaw(shared.raw);
      scrollToSection("calculator");
      return true;
    };
    // Once only: Strict Mode re-runs effects in development, and a second pass
    // would find the fragment already consumed and load the old draft over the link.
    if (!restored.current) {
      restored.current = true;
      if (!applyLink()) {
        try {
          const stored = readStored(STORAGE_KEY);
          const saved = stored ? sanitizeRoiShare(JSON.parse(stored)) : null;
          if (saved) {
            setCurrency(saved.currency);
            setRaw(saved.raw);
          }
        } catch {
          // A corrupt draft is just no draft.
        }
      }
    }
    window.addEventListener("hashchange", applyLink);
    return () => window.removeEventListener("hashchange", applyLink);
  }, []);

  useEffect(() => {
    if (armed) writeStored(STORAGE_KEY, JSON.stringify({ currency, raw }));
  }, [armed, currency, raw]);

  const inputs = useMemo(() => resolveInputs(raw, currency), [raw, currency]);
  const result = useMemo(() => computeRoi(inputs), [inputs]);
  const summary = useMemo(
    () => roiSummary(raw, currency, inputs, result),
    [raw, currency, inputs, result],
  );
  const m = (n: number) => formatMoney(n, currency);

  const onType = (k: RoiKey, v: string) => {
    setArmed(true);
    setRaw((r) => ({ ...r, [k]: v }));
  };
  const onBlur = (k: RoiKey) =>
    setRaw((r) =>
      r[k] === undefined ? r : { ...r, [k]: String(parseField(r[k] ?? "", k, currency)) },
    );

  // Switching currency does not convert what was typed (that would be inventing
  // an exchange rate) — it re-clamps it to the new range, so a field can never
  // show one number while the arithmetic uses another.
  const onCurrency = (next: CurrencyCode) => {
    setArmed(true);
    setCurrency(next);
    setRaw((r) => {
      const out: RoiRaw = {};
      for (const k of ROI_KEYS) {
        const v = r[k];
        if (v !== undefined) out[k] = String(parseField(v, k, next));
      }
      return out;
    });
  };

  const reset = () => {
    setArmed(false);
    setCurrency("SEK");
    setRaw({});
    clearStored(STORAGE_KEY);
    flash("Back to the placeholders.");
  };
  const copySummary = async () =>
    flash((await copyText(summary)) ? "Summary copied." : "Copy failed — select the text and copy it.");
  const copyLink = async () => {
    const url = buildShareUrl("calc", { currency, raw });
    if (await copyText(url)) flash("Link copied. It holds your numbers, not a server.");
    else window.prompt("Copy this link:", url);
  };
  const copyAndOpen = async () => {
    // The link itself opens LinkedIn; this only puts the summary on the clipboard first.
    flash(
      (await copyText(summary))
        ? "Summary copied — paste it into the message."
        : "Could not copy — use “Copy summary” first.",
    );
  };

  const perLead = result.costPerLead;
  const anyPlaceholder = ROI_KEYS.some((k) => raw[k] === undefined);

  return (
    <div ref={root}>
      <div
        data-cols
        style={{
          display: "grid",
          gridTemplateColumns: "7fr 5fr",
          gap: 56,
          alignItems: "start",
        }}
      >
        {/* Inputs. `minWidth: 0` on both grid children: a grid item's automatic minimum
            is its min-content, which at 320px is wider than the column. */}
        <div style={{ ...CARD, minWidth: 0 }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 12,
              flexWrap: "wrap",
              marginBottom: 20,
            }}
          >
            <div style={{ fontSize: 15, lineHeight: 1.45, color: ink(0.7), maxWidth: 420 }}>
              Every value starts as a <b>placeholder</b>, not a benchmark. Replace each with your own week.
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <label htmlFor="calc-currency" style={{ ...CAPS }}>
                Currency
              </label>
              <select
                id="calc-currency"
                value={currency}
                onChange={(e) => onCurrency(e.target.value as CurrencyCode)}
                style={{ ...INPUT, width: "auto", fontWeight: 700, padding: "8px 10px" }}
              >
                {CURRENCIES.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {GROUPS.map((g) => (
            <fieldset key={g.title} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
              <legend
                style={{
                  ...CAPS,
                  color: ACCENT_DEEP,
                  padding: 0,
                  margin: "8px 0 16px",
                  borderTop: `2px solid ${INK}`,
                  paddingTop: 14,
                  width: "100%",
                }}
              >
                {g.title}
              </legend>
              {g.keys.map((k) => (
                <Field
                  key={k}
                  k={k}
                  currency={currency}
                  typed={raw[k]}
                  value={inputs[k]}
                  onType={onType}
                  onBlur={onBlur}
                />
              ))}
            </fieldset>
          ))}
        </div>

        {/* Results */}
        <div className="calc-sticky" style={{ alignSelf: "start", minWidth: 0 }}>
          <div style={CARD}>
            <div style={{ ...CAPS, color: ACCENT_DEEP, marginBottom: 6 }}>
              Your arithmetic — not ours{anyPlaceholder ? " · from placeholder values" : ""}
            </div>
            <div style={{ fontSize: 15, lineHeight: 1.45, color: ink(0.7), marginBottom: 14 }}>
              The price to beat: what one qualified lead costs you at the volume you entered, all in.
            </div>
            <div
              style={{
                fontSize: "clamp(40px,5vw,56px)",
                fontWeight: 800,
                letterSpacing: "-0.03em",
                lineHeight: 1,
                color: ACCENT,
                margin: "0 0 4px",
              }}
            >
              {perLead === null ? "—" : m(perLead)}
            </div>
            <div style={{ fontSize: 14, color: ink(0.62), marginBottom: 18 }}>
              {perLead === null
                ? "Enter how many qualified leads you need a month."
                : `per qualified lead · ${formatMoney(result.totalCostPerMonth, currency)} a month ÷ ${inputs.leadsPerMonth} leads`}
            </div>

            <dl style={{ margin: 0 }}>
              <Stat
                label="Time spent not selling"
                value={`${formatNumber(result.teamHoursPerWeek)} h a week`}
                note={`${formatNumber(result.shareOfWeek * 100, 0)}% of each seller's ${WORK_WEEK_HOURS}-hour week`}
              />
              <Stat
                label="What that time costs"
                value={`${m(result.researchCostPerMonth)} a month`}
                note={`${m(result.researchCostPerYear)} a year, at ${m(inputs.hourlyCost)} an hour`}
              />
              <Stat
                label={`Handing off ${inputs.handoffShare}% gives back`}
                value={`${formatNumber(result.hoursBackPerWeek)} h a week`}
                note={`about ${formatNumber(result.conversationsBackPerWeek)} more ${inputs.minutesPerConversation}-minute conversations a week · ${formatNumber(result.hoursBackPerYear, 0)} h a year`}
              />
              <Stat
                label="At that hand-off share, the time alone is worth"
                value={`${m(result.timeCostHandedOffPerMonth)} a month`}
                note="Tools and outsourcing are not counted as savings — we assume you keep them."
                strong
              />
            </dl>

            <details style={{ marginTop: 6, borderTop: `1px solid ${ink(0.25)}`, paddingTop: 12 }}>
              <summary style={{ cursor: "pointer", fontSize: 15, fontWeight: 700 }}>
                How this is worked out
              </summary>
              <ul style={{ margin: "10px 0 0", paddingLeft: 20, fontSize: 14, lineHeight: 1.55, color: ink(0.75) }}>
                <li>
                  Team hours = people × hours each. Cost per month = team hours × {WORKING_WEEKS} working
                  weeks ÷ 12 × hourly cost.
                </li>
                <li>
                  Today&#39;s cost = that time + tools + outsourced spend. Cost per lead = today&#39;s cost ÷
                  qualified leads a month.
                </li>
                <li>
                  Every research hour is assumed to go into those leads. A {WORK_WEEK_HOURS}-hour week,{" "}
                  {WORKING_WEEKS} working weeks a year.
                </li>
                <li>No Phiuto price or yield is assumed. None is set yet.</li>
              </ul>
            </details>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 16 }}>
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              onClick={copyAndOpen}
              className="btn btn-accent"
              style={{ fontSize: 15, padding: "12px 20px" }}
            >
              Copy this &amp; {CONTACT_LABEL.toLowerCase()} on LinkedIn
            </a>
            <ToolButton onClick={copySummary}>Copy summary</ToolButton>
            <ToolButton onClick={copyLink}>Copy share link</ToolButton>
            <ToolButton onClick={printSummary}>Print / save as PDF</ToolButton>
            <ToolButton onClick={reset}>Reset</ToolButton>
          </div>
          <div style={{ marginTop: 10 }}>
            <FlashLine message={message} />
          </div>
          <p style={{ fontSize: 13.5, lineHeight: 1.5, color: ink(0.6), margin: "8px 0 0" }}>
            Runs in your browser. Nothing you enter is sent anywhere; the draft stays on this device.
          </p>
        </div>
      </div>

      {/* Print-only: a clean one-page summary for the person who has to sign it off. */}
      <div className="print-only" data-print-area>
        <h2 style={{ fontSize: 24, margin: "0 0 12px" }}>Selling-time arithmetic</h2>
        {summary.split("\n").map((line, i) =>
          line ? (
            <p key={i} style={{ fontSize: 13, lineHeight: 1.5, margin: "0 0 8px", color: INK }}>
              {line}
            </p>
          ) : null,
        )}
      </div>
    </div>
  );
}
