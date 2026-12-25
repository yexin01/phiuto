"use client";

import type { ReactNode } from "react";

import { COUNT_CHOICES, NOT_FOR_CHOICES, SIZE_CHOICES, type CompanyDraft } from "./companyInputs";
import { Note, VISUALLY_HIDDEN } from "./ui";

/**
 * The brief's company inputs: a short list of websites to leave out, and choices from fixed lists.
 * Nothing here takes a sentence, a name or an address; the engine refuses anything that is not a bare
 * domain or one of its own codes.
 */
export function CompanyFields({
  idPrefix,
  value,
  problem,
  onChange,
}: {
  idPrefix: string;
  value: CompanyDraft;
  /** The refusal of the domain list, or "". */
  problem: string;
  onChange: (value: CompanyDraft) => void;
}) {
  const id = `${idPrefix}-exclude`;
  return (
    <>
      <label className="label" htmlFor={id}>
        Companies to leave out (websites)
      </label>
      <input
        id={id}
        className="input"
        value={value.exclude}
        onChange={(event) => onChange({ ...value, exclude: event.target.value })}
        placeholder="company.com, another-company.com"
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        maxLength={2000}
        aria-invalid={problem ? true : undefined}
        aria-describedby={problem ? `${id}-note ${id}-error` : `${id}-note`}
      />
      <p id={`${id}-note`} className="hint" style={{ margin: 0 }}>
        Up to 20 websites, separated by commas. No e-mail addresses. Kept with this scout and deleted with it.
      </p>
      {/* always there, so that its words are announced (BriefFields) */}
      <Note id={`${id}-error`} tone="cut" live="polite" style={problem ? {} : VISUALLY_HIDDEN}>
        {problem}
      </Note>

      <Choices label="Not for" hint="Kinds of company you do not sell to.">
        {NOT_FOR_CHOICES.map((choice) => {
          const on = value.notFor.includes(choice.value);
          return (
            <Chip
              key={choice.value}
              on={on}
              onClick={() => onChange({ ...value, notFor: on ? value.notFor.filter((code) => code !== choice.value) : [...value.notFor, choice.value] })}
            >
              {choice.label}
            </Chip>
          );
        })}
      </Choices>

      <Choices label="Company size (employees)" hint="Choose one, or leave it to what your site says.">
        {SIZE_CHOICES.map((choice) => {
          const on = value.sizeBand === choice.value;
          return (
            <Chip key={choice.value} on={on} onClick={() => onChange({ ...value, sizeBand: on ? "" : choice.value })}>
              {choice.label}
            </Chip>
          );
        })}
      </Choices>

      <Choices label="How many companies to aim for" hint="Choose one, or leave the usual number. The list can end up shorter or a little longer.">
        {COUNT_CHOICES.map((count) => {
          const on = value.count === count;
          return (
            <Chip key={count} on={on} onClick={() => onChange({ ...value, count: on ? null : count })}>
              {count}
            </Chip>
          );
        })}
      </Choices>
    </>
  );
}

function Choices({ label, hint, children }: { label: string; hint: string; children: ReactNode }) {
  return (
    <fieldset style={{ display: "grid", gap: "var(--space-2)", minWidth: 0, margin: 0, padding: 0, border: 0 }}>
      <legend className="label" style={{ margin: "0 0 var(--space-2)", padding: 0 }}>
        {label}
      </legend>
      <div className="op-pick">{children}</div>
      <p className="hint" style={{ margin: 0 }}>
        {hint}
      </p>
    </fieldset>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className="chip" aria-pressed={on} onClick={onClick}>
      {children}
    </button>
  );
}
