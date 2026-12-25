"use client";

import { useId, useState } from "react";

import { LIST, SUPPORT, items, text } from "./LeadDossier";
import { RejectionsSummary } from "./rejections/RejectionsSummary";
import type { RejectReason, Rejected } from "./types";
import { DATA_FONT, domainOf } from "./ui";

/**
 * The companies the scout set aside, grouped by why, in its own plain words: each group a line
 * with its count and a sentence saying what the reason means, opening to the companies' names and
 * domains, and nothing else about them. The engine's own `reason` sentences are not shown: they
 * are written about one company for a key holder, and a closed code map says the same thing to a
 * visitor. `person_not_publicly_identifiable` gets no words of its own: a public scout does not
 * look for people (ledger Ruling 15), so it falls into "another reason".
 */

type Group = { key: RejectReason | "other"; title: string; meaning: string };

const GROUPS: readonly Group[] = [
  {
    key: "failed_hard_criterion",
    title: "Missed a must-have",
    meaning: "Each misses at least one thing a buyer of yours must have, going by its own public pages.",
  },
  { key: "excluded_by_seller", title: "Left out on purpose", meaning: "Each is on the list of companies to leave out." },
  {
    key: "unresolvable_entity",
    title: "Couldn't tell which company it is",
    meaning: "The scout couldn't match the name to one company with a website of its own.",
  },
  {
    key: "not_attempted",
    title: "Not checked in this scout",
    meaning: "Found, but the scout reached its limit before it could check them.",
  },
  { key: "duplicate", title: "Already on the list", meaning: "The same company, found more than once." },
  { key: "other", title: "Set aside for another reason", meaning: "Set aside before the scout wrote them up." },
];

function groupOf(code: unknown): Group["key"] {
  return typeof code === "string" && code !== "other" && GROUPS.some((g) => g.key === code) ? (code as RejectReason) : "other";
}

/** The commonest reason with words of its own for setting companies aside, and how many it covers, or null. */
export function mainRejection(rejected: Rejected[]): { title: string; n: number; total: number } | null {
  const all = items<Rejected>(rejected);
  let best: { title: string; n: number; total: number } | null = null;
  for (const group of GROUPS) {
    const n = group.key === "other" ? 0 : all.filter((r) => groupOf(r.reason_code) === group.key).length;
    if (n > 0 && (best === null || n > best.n)) best = { title: group.title, n, total: all.length };
  }
  return best;
}

export function RejectedSet({ rejected }: { rejected: Rejected[] }) {
  void RejectionsSummary;
  const base = useId();
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set());
  const all = items<Rejected>(rejected);
  const by = new Map<Group["key"], Rejected[]>();
  for (const r of all) {
    const key = groupOf(r.reason_code);
    by.set(key, [...(by.get(key) ?? []), r]);
  }
  const groups = GROUPS.filter((g) => by.has(g.key));
  if (!groups.length) return null;

  const toggle = (key: string) =>
    setOpen((was) => {
      const next = new Set(was);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div>
      <RejectionsSummary rejected={rejected} onSelectGroup={(key) => toggle(key)} />
      <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
      {groups.map((group) => {
        const companies = by.get(group.key) ?? [];
        const expanded = open.has(group.key);
        const listId = `${base}-${group.key}`;
        return (
          <li key={group.key} style={{ padding: "var(--space-3) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 }}>
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={listId}
              onClick={() => toggle(group.key)}
              className="row-hover"
              style={{
                appearance: "none",
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) auto",
                alignItems: "baseline",
                gap: "var(--space-4)",
                width: "100%",
                minHeight: 44,
                margin: 0,
                padding: "var(--space-2) 0",
                border: 0,
                // no inline background: `button.row-hover` rests transparent, so its hover wash can still win
                color: "var(--color-text)",
                font: "inherit",
                textAlign: "left",
                cursor: "pointer",
              }}
            >
              <span style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 600 }}>
                {group.title}
                <span style={{ fontWeight: 400, color: "var(--color-graphite)" }}>{expanded ? ", hide the companies" : ", show the companies"}</span>
              </span>
              <span data-num style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 }}>
                {companies.length}
              </span>
            </button>
            <p style={SUPPORT}>{group.meaning}</p>
            <ul id={listId} hidden={!expanded} style={{ ...LIST, margin: "var(--space-2) 0 0", display: "grid", gap: 4 }}>
              {companies.map((company, i) => {
                const name = text(company.company_name);
                const domain = domainOf(text(company.domain));
                return (
                  <li key={`${i}-${name}-${domain}`} style={{ ...SUPPORT, color: "var(--color-text)", paddingLeft: "var(--space-4)" }}>
                    {name || domain || "A company"}
                    {name && domain ? (
                      <span style={{ fontFamily: DATA_FONT, color: "var(--color-graphite)", fontSize: "0.92em" }}> {domain}</span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </li>
        );
      })}
    </ul>
  </div>
  );
}
