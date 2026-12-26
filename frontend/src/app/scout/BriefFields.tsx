"use client";

import { CompanyFields } from "./CompanyFields";
import type { CompanyDraft } from "./companyInputs";
import type { SignalType } from "./types";
import { Note, VISUALLY_HIDDEN } from "./ui";

/** The fields of the brief a refusal can be about. */
export type BriefField = "website" | "offer" | "personas" | "market" | "signals" | "exclude";

/** A refusal in words and the fields it is about; it is shown under the last of them. */
export type BriefProblem = { fields: readonly BriefField[]; message: string };

/** The engine's own limits (`api/bodies.py`), said before it has to refuse. */
export const MAX_SIGNALS = 5;
const MAX_ROLES = 5;
const MAX_ROLE_CHARS = 80;
const MAX_OFFER_CHARS = 500;

/** The signals offered in a brief, from the engine's own list; a leadership change is not one the public scout reports. */
export const SIGNAL_CHOICES: readonly { value: SignalType; label: string }[] = [
  { value: "hiring_relevant_role", label: "Hiring for a relevant role" },
  { value: "regulatory_obligation", label: "Regulatory obligation" },
  { value: "funding", label: "Funding" },
  { value: "expansion", label: "Expansion" },
  { value: "product_launch", label: "Product launch" },
  { value: "news_mention", label: "News mention" },
  { value: "competitor_footprint", label: "Competitor footprint" },
];

/** Which fields a refusal's code is about: the engine names a code, never the field. */
export function refusedFields(code: string, brief: { offer?: string; personas: readonly string[] }): readonly BriefField[] {
  switch (code) {
    case "market_too_many":
    case "market_unknown":
      return ["market"];
    case "exclude_too_many":
    case "exclude_invalid":
      return ["exclude"];
    case "brief_too_many":
      return brief.personas.length > MAX_ROLES ? ["personas"] : ["signals"];
    case "brief_too_long":
      return (brief.offer?.length ?? 0) > MAX_OFFER_CHARS ? ["offer"] : ["personas"];
    case "brief_not_roles":
    // read from the offer and the roles too, never from the website
    case "acceptable_use": {
      // a role too long is the roles'; otherwise it is one of the two free-text fields the visitor filled
      if (brief.personas.some((role) => role.length > MAX_ROLE_CHARS) || !brief.offer) return ["personas"];
      return brief.personas.length ? ["offer", "personas"] : ["offer"];
    }
    default:
      return ["website"];
  }
}

type Labels = { offer: string; personas: string; market: string; signals: string };

/**
 * The brief's optional fields, under "Add context" and again in the plan: the same inputs, limits
 * and refusals, in the labels of the place they stand in.
 */
export function BriefFields({
  idPrefix,
  labels,
  marketNote,
  offer,
  personas,
  market,
  signals,
  company,
  problem,
  onOffer,
  onPersonas,
  onMarket,
  onSignals,
  onCompany,
}: {
  idPrefix: string;
  labels: Labels;
  marketNote: string;
  offer: string;
  personas: string;
  market: string;
  signals: readonly SignalType[];
  company: CompanyDraft;
  problem: BriefProblem | null;
  onOffer: (value: string) => void;
  onPersonas: (value: string) => void;
  onMarket: (value: string) => void;
  onSignals: (value: SignalType[]) => void;
  onCompany: (value: CompanyDraft) => void;
}) {
  const id = (field: BriefField) => `${idPrefix}-${field}`;
  const refused = (field: BriefField) => problem?.fields.includes(field) ?? false;
  const shownUnder = problem?.fields.at(-1);
  const described = (field: BriefField) => (refused(field) && shownUnder ? `${id(field)}-note ${id(shownUnder)}-error` : `${id(field)}-note`);
  // there with no words too: a refusal can arrive while the focus is already in the field, and only a
  // live region that was on the page before its words is announced
  const error = (field: BriefField) => {
    const message = problem && shownUnder === field ? problem.message : "";
    return (
      <Note id={`${id(field)}-error`} tone="cut" live="polite" style={message ? {} : VISUALLY_HIDDEN}>
        {message}
      </Note>
    );
  };
  const input = (field: "offer" | "personas" | "market", value: string, set: (v: string) => void, placeholder: string, max: number) => (
    <input
      id={id(field)}
      className="input"
      value={value}
      onChange={(event) => set(event.target.value)}
      placeholder={placeholder}
      maxLength={max}
      aria-invalid={refused(field) || undefined}
      aria-describedby={described(field)}
    />
  );
  const full = signals.length >= MAX_SIGNALS;

  return (
    <>
      <label className="label" htmlFor={id("offer")}>{labels.offer}</label>
      {input("offer", offer, onOffer, "A short description of the offer", MAX_OFFER_CHARS)}
      <p id={`${id("offer")}-note`} className="hint" style={{ margin: 0 }}>Up to {MAX_OFFER_CHARS} characters. No names, links or contact details.</p>
      {error("offer")}

      <label className="label" htmlFor={id("personas")}>{labels.personas}</label>
      {input("personas", personas, onPersonas, "Roles, separated by commas", 2500)}
      <p id={`${id("personas")}-note`} className="hint" style={{ margin: 0 }}>Up to five job titles or teams, {MAX_ROLE_CHARS} characters each. Never a person&apos;s name.</p>
      {error("personas")}

      <label className="label" htmlFor={id("market")}>{labels.market}</label>
      {input("market", market, onMarket, "Countries or regions, separated by commas", 200)}
      <p id={`${id("market")}-note`} className="hint" style={{ margin: 0 }}>{marketNote}</p>
      {error("market")}

      <div
        id={id("signals")}
        role="group"
        tabIndex={-1}
        aria-labelledby={`${id("signals")}-label`}
        aria-describedby={described("signals")}
        style={{ display: "grid", gap: "var(--space-2)", minWidth: 0 }}
      >
        <span id={`${id("signals")}-label`} className="label" style={{ margin: 0 }}>{labels.signals}</span>
        <div className="op-pick">
          {SIGNAL_CHOICES.map((choice) => {
            const on = signals.includes(choice.value);
            return (
              <button
                key={choice.value}
                type="button"
                className="chip"
                aria-pressed={on}
                disabled={full && !on}
                onClick={() => onSignals(on ? signals.filter((value) => value !== choice.value) : [...signals, choice.value])}
              >
                {choice.label}
              </button>
            );
          })}
        </div>
        <p id={`${id("signals")}-note`} className="hint" style={{ margin: 0 }}>
          Choose up to five.{full ? " Five are chosen: take one off to choose another." : ""}
        </p>
        {error("signals")}
      </div>

      <CompanyFields idPrefix={idPrefix} value={company} onChange={onCompany} problem={problem && shownUnder === "exclude" ? problem.message : ""} />
    </>
  );
}
