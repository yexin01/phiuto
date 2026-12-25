"use client";

import { useId, useState } from "react";

import { LIST, SUPPORT, items, text } from "./LeadDossier";
import { GROUPS, groupOf, mainRejection as commonestGroup, type GroupKey } from "./rejections/groups.ts";
import { RejectionsSummary } from "./rejections/RejectionsSummary";
import type { Rejected } from "./types";
import { DATA_FONT, domainOf } from "./ui";

/**
 * The companies the scout set aside, grouped by why, in its own plain words: each group a line
 * with its count and a sentence saying what the reason means, opening to the companies' names and
 * domains, and nothing else about them. The engine's own `reason` sentences are not shown: they
 * are written about one company for a key holder, and a closed code map (rejections/groups.ts)
 * says the same thing to a visitor. `person_not_publicly_identifiable` gets no words of its own: a
 * public scout does not look for people (ledger Ruling 15), so it falls into "another reason".
 */

export function mainRejection(rejected: Rejected[], unlisted = 0): { title: string; n: number; total: number } | null {
  return commonestGroup(items<Rejected>(rejected), unlisted);
}

/** `unlisted`: rows the view leaves out, so the figure above the list is not read as all that was set aside. */
export function RejectedSet({ rejected, unlisted }: { rejected: Rejected[]; unlisted: number }) {
  const base = useId();
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set());
  const all = items<Rejected>(rejected);
  const by = new Map<GroupKey, Rejected[]>();
  for (const r of all) {
    const key = groupOf(r);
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
      <RejectionsSummary rejected={rejected} unlisted={unlisted} onSelectGroup={(key) => toggle(key)} />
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
