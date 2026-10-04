import { Mark, Tick } from "@/components/Proof";

import type { Evidence, Signal } from "../types";
import { ExternalLink, VISUALLY_HIDDEN, plural } from "../ui";
import { newsroomSignalsOf, siteTimelineOf } from "./data";
import { arr, cap, count, dateOf, hostOf, isoDay, link, record, str } from "./read";
import { CLAIM, LIST, Panel, ReadFrom, Small, SUPPORT, Vacant, type PanelProps } from "./shared";
import type { NewsroomFact, SiteTimelineEvent } from "./types";

/**
 * "News and site changes": what the company itself published in its newsroom and what its own site
 * dates, newest first, each with its date and the honest basis for that date.
 *
 * Two kinds of line, told apart by the mark and the words:
 *  - a newsroom event (blue tick): an item the company's own newsroom feed or page carries, dated,
 *    from a page the scout read. Its headline is the company's words, so it sits in a frame labelled
 *    with the host (ledger Rulings 34 and 45); the sentence around it is Phiuto's own, said from the
 *    event type and where it was read, never pasted from the engine.
 *  - a site change (dotted graphite): a last-modified date in the site's own sitemap, or the day the
 *    Internet Archive first captured a page. A date says when a page was touched or first seen,
 *    never when something began, so the wording never says "launched", "published" or "new" for a
 *    sitemap line, and a locale section is never "they entered Germany" (INTEGRATION-timeline).
 *    `detail`, which says what the date is and is not, is the small print of every such line.
 *
 * `signals` is `Lead.signals`: the newsroom's events are signals whose summary is Phiuto's fixed
 * newsroom sentence, and only those are picked out (the others belong to the dossier's Timing). They
 * are shown here as well as there, because this is the one place the company's own dated record sits
 * whole. `newsroom` is `Lead.newsroom`, the fact that says which newsroom was read and how much of it.
 *
 * Client tree only (it calls ui.tsx helpers): mount it from the lead dossier.
 */

/** The four sentences newsroom.py `_BASIS` can say, checked exactly so nothing else is ever printed. */
const NEWSROOM_BASIS = new Set([
  "Read from the company's own news page",
  "Read from the company's own newsroom feed",
  "Read from the company's own website feed",
  "Read from the company's newsroom on Mynewsdesk, linked from their own website",
]);

/** newsroom.py `_SUMMARY`, by its opening words, in Phiuto's own labels. */
const NEWS_KINDS: readonly (readonly [RegExp, string])[] = [
  [/^Funding announced/, "Funding announced"],
  [/^Expansion \(a new market or office\) announced/, "Expansion announced"],
  [/^Product launch announced/, "Product launch announced"],
  [/^Partnership announced/, "Partnership announced"],
  [/^Contract or customer win announced/, "Contract or customer win announced"],
  [/^Leadership change announced/, "Leadership change announced"],
  [/^News published/, "News published"],
];

/** newsroom.py `_WHERE`: where a newsroom event was read. */
const NEWS_WHERE: Record<string, string> = {
  "their newsroom on Mynewsdesk": "in their newsroom on Mynewsdesk",
  "their own newsroom": "in their own newsroom",
  "their own website": "on their own website",
};

type Item =
  | { kind: "news"; day: string; key: string; label: string; where: string; quote: string; host: string; url: string; read: string; checked: boolean }
  | { kind: "site"; day: string; key: string; label: string; basis: string; detail: string; host: string; url: string; from: "sitemap" | "archive" };

function newsItem(signal: Signal, index: number): Item | null {
  const day = isoDay(signal.date);
  const summary = str(signal.summary, 400);
  if (!day) return null;
  const label = NEWS_KINDS.find(([pattern]) => pattern.test(summary))?.[1] ?? "News from the company";
  const where = NEWS_WHERE[/\(([^)]*)\)\.?\s*$/.exec(summary)?.[1] ?? ""] ?? "";
  const evidence = arr<Evidence>(signal.evidence)[0];
  const url = link(evidence?.url);
  const grounded = evidence?.grounded === true;
  const read = dateOf(evidence?.fetched_at);
  return {
    kind: "news",
    day,
    key: `news-${index}-${day}`,
    label,
    where,
    // the headline counts only where it sits on the page the scout read
    quote: grounded ? str(evidence?.quote, 240) : "",
    host: hostOf(url),
    url,
    read,
    checked: signal.verified === true && grounded && hostOf(url) !== "" && read !== "",
  };
}

/** The module writes its small print as a fragment ("a last-modified date from …"): set it as a sentence. */
function sentence(words: string): string {
  return words ? `${cap(words)}${/[.!?]$/.test(words) ? "" : "."}` : "";
}

/** The line a site change says, from its structured fields: the date is what the source states, and no more. */
function siteBasis(event: SiteTimelineEvent, when: string): string {
  if (event.source === "archive") {
    return event.is_new === true
      ? `First archived by the Internet Archive on ${when}.`
      : `First archived by the Internet Archive on ${when}, but not read as a change.`;
  }
  return event.kind === "market"
    ? `Every page of it is dated within the last 18 months by their own sitemap, the earliest on ${when}.`
    : `Last changed ${when}, per their own sitemap.`;
}

function siteItem(event: SiteTimelineEvent, index: number): Item | null {
  const day = isoDay(event.date);
  const label = str(event.label, 100);
  const from = event.source === "sitemap" || event.source === "archive" ? event.source : null;
  if (!day || !label || from === null) return null;
  const url = link(event.url);
  return {
    kind: "site",
    day,
    key: `site-${index}-${day}-${label}`,
    label,
    basis: siteBasis(event, dateOf(day)),
    detail: sentence(str(event.detail, 400)),
    host: hostOf(url),
    url,
    from,
  };
}

export function CompanyTimeline({
  events,
  newsroom,
  signals,
  limit = 12,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `Lead.site_timeline` (a list, or the module's `{ events }`). */
  events?: readonly SiteTimelineEvent[] | { events: readonly SiteTimelineEvent[] } | null | undefined;
  /** `Lead.newsroom`. */
  newsroom?: NewsroomFact | null | undefined;
  /** `Lead.signals`: the company's newsroom events are picked out of them. */
  signals?: readonly Signal[] | null | undefined;
  /** How many lines to show, newest first. */
  limit?: number | undefined;
}) {
  const items: Item[] = [
    ...newsroomSignalsOf(signals).flatMap((s, i) => newsItem(s, i) ?? []),
    ...siteTimelineOf(events).flatMap((e, i) => siteItem(e, i) ?? []),
  ].sort((a, b) => (a.day === b.day ? (a.kind === b.kind ? 0 : a.kind === "news" ? -1 : 1) : a.day < b.day ? 1 : -1));

  const room = record<NewsroomFact>(newsroom);
  const itemsRead = count(room?.items_read) ?? 0;
  const kept = count(room?.events_kept) ?? 0;
  const roomLine = room && (itemsRead > 0 || kept > 0);

  if (!items.length && !roomLine) return <Vacant title="News and site changes" level={headingLevel} bare={bare} message={whenEmpty} />;

  const most = Math.max(1, Math.floor(limit));
  const shown = items.slice(0, most);
  const roomBasis = NEWSROOM_BASIS.has(str(room?.basis, 200)) ? str(room?.basis, 200) : "Read from the company's own pages";
  const roomChecked = dateOf(room?.checked_at);
  const roomLatest = dateOf(room?.latest);

  return (
    <Panel title="News and site changes" level={headingLevel} bare={bare}>
      {room && roomLine ? (
        <Small style={{ marginBottom: "var(--space-2)" }}>
          {roomBasis}
          {roomChecked ? ` on ${roomChecked}` : ""}: {plural(itemsRead, "item")} read, {kept} kept as {kept === 1 ? "an event" : "events"}
          {roomLatest ? `, the newest dated ${roomLatest}` : ""}. {hostOf(room.url) ? <ExternalLink href={link(room.url)} /> : null}
        </Small>
      ) : null}

      {shown.length ? (
        <ol style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
          {shown.map((item) => (
            <li
              key={item.key}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 7.5rem) minmax(0, 1fr)",
                columnGap: "var(--space-4)",
                padding: "var(--space-2) 0",
                borderBottom: "1px solid var(--color-hairline)",
              }}
            >
              <time dateTime={item.day} style={{ ...SUPPORT, color: "var(--color-ink-2)", paddingTop: 2 }}>
                {dateOf(item.day)}
              </time>
              <div style={{ minWidth: 0 }}>
                {item.kind === "news" ? (
                  <>
                    <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "baseline" }}>
                      {item.checked ? (
                        <span aria-hidden="true" style={{ display: "flex", flex: "none", paddingTop: 4 }}>
                          <Tick size={16} kind="check" />
                        </span>
                      ) : null}
                      <p style={CLAIM}>
                        {item.checked ? <span style={VISUALLY_HIDDEN}>Read from their newsroom. </span> : null}
                        {item.label}
                      </p>
                    </div>
                    <Small>Published by the company{item.where ? ` ${item.where}` : ""}.</Small>
                    {item.quote ? (
                      <ReadFrom host={item.host}>
                        <p style={{ ...CLAIM, fontSize: 15.5, color: "var(--color-ink-2)" }}>&ldquo;{item.quote}&rdquo;</p>
                      </ReadFrom>
                    ) : null}
                    {item.url ? (
                      <Small>
                        Source: <ExternalLink href={item.url} />
                        {item.read ? `, read ${item.read}` : ""}
                      </Small>
                    ) : null}
                  </>
                ) : (
                  <>
                    <p style={CLAIM}>
                      <Mark kind="infer">{item.label}</Mark>
                    </p>
                    <Small>{item.basis}</Small>
                    {item.detail ? <Small>{item.detail}</Small> : null}
                    {item.url ? (
                      <Small>
                        <ExternalLink href={item.url}>{item.from === "archive" ? "Internet Archive capture" : "Their page"}</ExternalLink>
                      </Small>
                    ) : null}
                  </>
                )}
              </div>
            </li>
          ))}
        </ol>
      ) : null}

      {items.length > shown.length ? (
        <Small style={{ marginTop: "var(--space-2)" }}>
          Showing the newest {shown.length} of {items.length}.
        </Small>
      ) : null}
    </Panel>
  );
}
