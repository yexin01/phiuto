import { Mark, Tick } from "@/components/Proof";

import { ExternalLink, VISUALLY_HIDDEN, plural } from "../ui";
import { count, countryName, link, record, str } from "./read";
import { CLAIM, Small } from "./shared";
import type { CorporateGroup, GroupParent } from "./types";

/**
 * The group line: whether the company belongs to a corporate group, from its GLEIF LEI record, and
 * how many sister companies were merged into this account at delivery. One claim and its small
 * print, no heading: it belongs under the company's name and registration number in the dossier's
 * header, not in a section of its own.
 *
 * What it will not say (INTEGRATION-gleif §7, and the honest limit of the source):
 *  - `parent_known` false means UNKNOWN. It is never worded as "has no parent", and with nothing else
 *    to say (no merged sisters) the note renders nothing at all: absence in an LEI register proves
 *    nothing, since LEI records cover mostly larger or finance-active companies;
 *  - a parent whose name the engine withheld is "ultimate parent registered in {country}", with the
 *    record link only when the engine kept one;
 *  - the link reads "GLEIF LEI record" (the licence is CC0): nothing here implies GLEIF endorses Phiuto.
 *
 * The palette: the parent is a company's own report to its LEI issuer, so it wears the blue tick only
 * when the issuer FULLY corroborated it; otherwise the parent's name takes the dotted graphite
 * underline of a declared fact, and the small print says who supplied it. The sentence is composed
 * from the fields, never pasted from the engine's `basis`. Client tree only (it calls ui.tsx
 * helpers): mount it from the lead dossier's header.
 */

const CORROBORATION: Record<string, string> = {
  FULLY_CORROBORATED: "The LEI issuer has corroborated it.",
  PARTIALLY_CORROBORATED: "The LEI issuer has partly corroborated it.",
  ENTITY_SUPPLIED_ONLY: "Only the company itself supplied it.",
};

export function GroupNote({ group }: { group?: CorporateGroup | null | undefined }) {
  const g = record<CorporateGroup>(group);
  const merged = count(g?.merged) ?? 0;
  const parent = g && g.parent_known === true ? record<GroupParent>(g.parent) : null;
  if (!g || (!parent && merged === 0)) return null;

  const name = str(parent?.name, 160);
  const country = countryName(parent?.country);
  const recordLink = <ExternalLink href={link(parent?.record_url)}>GLEIF LEI record</ExternalLink>;
  const corroboration = str(parent?.corroboration, 40);
  const checked = corroboration === "FULLY_CORROBORATED";
  const sister = merged > 0 ? `${plural(merged, "sister company", "sister companies")} ${merged === 1 ? "was" : "were"} merged into this account.` : "";
  const fromSite = g.number_source === "site";

  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "baseline" }}>
        {parent && checked ? (
          <span aria-hidden="true" style={{ display: "flex", flex: "none", paddingTop: 4 }}>
            <Tick size={16} kind="check" />
          </span>
        ) : null}
        <p style={{ ...CLAIM, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)" }}>
          {parent && checked ? <span style={VISUALLY_HIDDEN}>Checked against the GLEIF record. </span> : null}
          {parent ? (
            <>
              Part of a group
              {name ? (
                <>
                  : ultimate parent {checked ? <span style={{ fontWeight: 600 }}>{name}</span> : <Mark kind="infer">{name}</Mark>}
                  {country ? ` (${country})` : ""}
                </>
              ) : country ? (
                `: ultimate parent registered in ${country}`
              ) : null}
              , per its {recordLink}.{" "}
            </>
          ) : null}
          {sister}
        </p>
      </div>
      {parent ? (
        <Small>
          {[
            CORROBORATION[corroboration] ?? "",
            parent.lei_status === "LAPSED" ? "The parent's LEI has lapsed." : "",
            fromSite
              ? "Matched on the organisation number printed on the company's own website, which is self-declared."
              : "Matched on its organisation number from the company register.",
            "LEI records cover mostly larger or finance-active companies, so a company without a reported parent may still belong to a group.",
            `Source: GLEIF, ${str(g.licence, 40) || "CC0 1.0"}.`,
          ]
            .filter(Boolean)
            .join(" ")}
        </Small>
      ) : null}
    </div>
  );
}
