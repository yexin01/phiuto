import type { StackSummaryRow } from "../types";
import { plural } from "../ui";
import { arr, cap, categoryLabel, count, str } from "./read";
import { CLAIM, LIST, Panel, Row, Small, Vacant, type PanelProps } from "./shared";

/**
 * "Loaded on their sites": the products the listed companies' own pages load, counted across the
 * companies in this result (`RunResult.stack_summary`, so it counts no company the result does not
 * show). What a page loads is the company's own choice and may be left over, so it is never ticked:
 * each dossier says where a product was seen.
 */
export function StackSummary({
  rows,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `RunResult.stack_summary`: most shared first. */
  rows?: readonly StackSummaryRow[] | null | undefined;
}) {
  const shown = arr<StackSummaryRow>(rows).flatMap((raw) => {
    const vendor = str(raw.vendor, 80);
    const n = count(raw.n_companies);
    return vendor && n ? [{ vendor, category: categoryLabel(raw.category), n }] : [];
  });
  if (!shown.length) return <Vacant title="Loaded on their sites" level={headingLevel} bare={bare} message={whenEmpty} />;
  const top = shown.slice(0, 10);
  return (
    <Panel title="Loaded on their sites" level={headingLevel} bare={bare}>
      <Small style={{ marginBottom: "var(--space-2)" }}>
        Products the listed companies&apos; own pages load. Open a company to see where each one was seen.
      </Small>
      <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
        {top.map((row) => (
          <Row key={row.vendor}>
            <p style={CLAIM}>
              {row.vendor}: {plural(row.n, "company", "companies")}
            </p>
            {row.category ? <Small>{cap(row.category)}.</Small> : null}
          </Row>
        ))}
      </ul>
      {shown.length > top.length ? <Small style={{ marginTop: "var(--space-2)" }}>Showing the {top.length} most shared of {shown.length}.</Small> : null}
    </Panel>
  );
}
