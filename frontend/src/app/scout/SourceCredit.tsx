"use client";

import type { CSSProperties } from "react";

import type { Company } from "./types";
import { ExternalLink, VISUALLY_HIDDEN, buttonClass, safeHttpUrl } from "./ui";

/**
 * Where a company from an open dataset came from, shown beside the company wherever it is listed:
 * the licences of those datasets ask for it. The engine sends the three fields only for a source that
 * has a licence, and the words are the source's own: none is written here. `full` adds the licence
 * line; `focusable` false takes the link out of the tab order, for a row of a roving table.
 */
export function SourceCredit({
  company,
  full = false,
  focusable = true,
  style,
}: {
  company: Company;
  full?: boolean;
  focusable?: boolean;
  style?: CSSProperties;
}) {
  if (!company.licence) return null;
  const name = company.source_name || "an open dataset";
  const url = safeHttpUrl(company.source_url);
  return (
    <span style={{ display: "block", ...style }}>
      Found through{" "}
      {url && full ? (
        // the hostname is printed beside the words, as for every address the engine supplies
        <ExternalLink href={url} className={buttonClass("inline")}>
          {name}
        </ExternalLink>
      ) : url ? (
        <a href={url} target="_blank" rel="noopener noreferrer nofollow ugc" tabIndex={focusable ? undefined : -1}>
          {name}
          <span style={VISUALLY_HIDDEN}> (opens in a new tab)</span>
        </a>
      ) : (
        name
      )}
      {full ? `. Licence: ${company.licence}` : null}
    </span>
  );
}
