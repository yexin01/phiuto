"use client";

import {
  useEffect,
  useId,
  useRef,
  useSyncExternalStore,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
} from "react";

import {
  HONESTY,
  HonestyLabel,
  SourceMark,
  blankReason,
  bucketTone,
  engineLabel,
  fetchOutcome,
  isKnownEngine,
  isSearchLimit,
  mayBeResultOf,
  neverOpened,
  readHowLabel,
  resultOrigin,
  searchTierLabel,
  snippetBlankReason,
  CAPPED_SEARCH,
  SEARCH_LIMIT,
} from "./HonestyLabel";
import { Site, filedUnder, hostOf, type DrawerEntry } from "./SourceLane";
import { DATA_FONT, Digits, ExternalLink, MICRO, buttonClass, formatCount, plural, safeHttpUrl, toneColor } from "./ui";
import { LANE_LABEL, type SourceItem } from "./types";

/**
 * One source row in full, as a modal side sheet (a bottom sheet at 719 px and below): the lane and
 * its honesty label, the search wording (or why it is not kept), the address as its hostname
 * through ExternalLink, where it ended up, what the result or page said — as TEXT, inside a frame
 * labelled with where it came from ("Read from …", "From the company register"), never as markup
 * and never in Phiuto's voice (Ruling 34) — the outcome in words, when, and how. The native
 * `<dialog>` in modal mode keeps the rest of the page inert; Tab is also kept inside the sheet, Esc
 * and a click outside close it, and focus goes back to the row that opened it. `--shadow-lg` is
 * reserved for exactly this overlay (DESIGN.md).
 */

const NARROW = "(max-width: 719px)";

function subscribeNarrow(onChange: () => void): () => void {
  const query = matchMedia(NARROW);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

const SHEET_BASE: CSSProperties = {
  position: "fixed",
  margin: 0,
  padding: 0,
  border: 0,
  background: "var(--color-bg)",
  color: "var(--color-text)",
  boxShadow: "var(--shadow-lg)",
  overflowY: "auto",
  overscrollBehavior: "contain",
};

const SIDE_SHEET: CSSProperties = {
  ...SHEET_BASE,
  inset: "0 0 0 auto",
  width: "min(480px, 100%)",
  maxWidth: "100%",
  height: "100%",
  maxHeight: "none",
  borderLeft: "1px solid var(--color-hairline)",
};

const BOTTOM_SHEET: CSSProperties = {
  ...SHEET_BASE,
  inset: "auto 0 0 0",
  width: "100%",
  maxWidth: "100%",
  height: "auto",
  maxHeight: "85%",
  borderTop: "1px solid var(--color-hairline)",
};

const H: CSSProperties = { fontSize: "var(--text-h3)", fontWeight: 520, lineHeight: 1.18, margin: 0 };
const UI_TEXT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.45, color: "var(--color-text)", margin: 0 };
const NOTE_TEXT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", lineHeight: 1.45, color: "var(--color-graphite)", margin: 0 };
const DATA_TEXT: CSSProperties = { fontFamily: DATA_FONT, fontSize: "14px", lineHeight: 1.45, overflowWrap: "anywhere", margin: 0 };
/** A part's heading in the micro voice: sentence case, untracked. */
const SUBHEAD: CSSProperties = { ...MICRO, margin: 0, letterSpacing: 0 };

// ── formatting ───────────────────────────────────────────────────────────────

function dateTime(ts: string): string {
  const at = Date.parse(ts);
  return Number.isNaN(at) ? "" : new Date(at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" });
}

function dateOnly(at: number): string {
  return new Date(at).toLocaleDateString(undefined, { dateStyle: "medium" });
}

/** A published date as sent: formatted when it parses, else the engine's own text. */
function published(value: string): string {
  const at = Date.parse(value);
  return Number.isNaN(at) ? value : dateOnly(at);
}

function size(bytes: number): string {
  if (bytes < 1024) return plural(bytes, "byte");
  if (bytes < 1024 * 1024) return `${formatCount(Math.round(bytes / 1024))} kB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** An http(s) address as the page it names: the host as shown (no "www."), the path without a trailing "/", the query. */
function pageOf(url: string): { host: string; path: string; search: string } | null {
  const safe = safeHttpUrl(url);
  if (!safe) return null;
  const parsed = new URL(safe);
  return { host: parsed.host.replace(/^www\./, ""), path: parsed.pathname.replace(/\/+$/, ""), search: parsed.search };
}

/**
 * Where a fetch ended, when that is another page than the one asked for, or null. A move from http
 * to https, to or from "www.", or to add or drop a trailing "/" ends on the same page. `note` is set
 * only when the site is the same and the path changed: "another page on the same site".
 */
function redirectOf(url: string, finalUrl: string): { url: string; note: boolean } | null {
  if (!finalUrl || finalUrl === url) return null;
  const from = pageOf(url);
  const to = pageOf(finalUrl);
  if (!from || !to) return { url: finalUrl, note: false };
  if (from.host === to.host && from.path === to.path && from.search === to.search) return null;
  return { url: finalUrl, note: from.host === to.host && from.path !== to.path };
}

// ── pieces ───────────────────────────────────────────────────────────────────

function Field({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div data-stack-sm style={{ display: "grid", gridTemplateColumns: "minmax(0, 8.5em) minmax(0, 1fr)", gap: "var(--space-1) var(--space-4)" }}>
      <dt style={{ ...MICRO, paddingTop: 2 }}>{term}</dt>
      <dd style={{ ...UI_TEXT, margin: 0, minWidth: 0, overflowWrap: "anywhere" }}>{children}</dd>
    </div>
  );
}

/** A search's wording, or why there is none: a person's search keeps none, the run's search-limit marker says so. */
function Wording({ item }: { item: SourceItem }) {
  if (item.meta.redacted) return <HonestyLabel label={{ kind: "redacted" }} />;
  if (isSearchLimit(item)) return <p style={UI_TEXT}>{SEARCH_LIMIT}</p>;
  if (!item.query) return <p style={NOTE_TEXT}>The wording of this search isn&apos;t reported.</p>;
  return <p style={{ ...DATA_TEXT, color: "var(--color-text)" }}>{item.query}</p>;
}

/**
 * The search a result was found by, or null. The list hands the drawer the search it filed the
 * result under; the rule (`filedUnder`) is checked again here, so the drawer never credits a search
 * with another source's row, whoever built the entry.
 */
function searchOf(entry: DrawerEntry): SourceItem | null {
  return entry.query && filedUnder(entry.item, entry.query) ? entry.query : null;
}

/**
 * The row that names a result's engine: the result itself when the explorer has a word for its
 * engine, else its search when that search's engine can have produced it (an open web search's
 * results name the upstream engines it merged; a result may name none), else the result.
 */
function namedBy(entry: DrawerEntry): SourceItem {
  const search = searchOf(entry);
  return search && !isKnownEngine(entry.item.engine) && mayBeResultOf(entry.item.engine, search.engine) ? search : entry.item;
}

/** A frame for words the scout found elsewhere, ruled off from the drawer's own. */
const FRAME: CSSProperties = {
  margin: 0,
  padding: "var(--space-1) 0 var(--space-1) var(--space-4)",
  borderLeft: "2px solid var(--color-hairline)",
  display: "grid",
  gap: "var(--space-2)",
};

/**
 * What a result or a page said, as plain text in a frame labelled with where it was read: words
 * from a site anyone can submit, never Phiuto's own. `caption` is the words before `host`, or the
 * whole label when `host` is "". A blank field says why it is blank.
 */
function QuoteFrame({ item, now, caption, host }: { item: SourceItem; now: number; caption: string; host: string }) {
  const reason = HONESTY[blankReason(item, now)];
  const snippetReason = snippetBlankReason(item, now);
  return (
    <figure style={FRAME}>
      <figcaption style={MICRO}>
        {caption}
        {host ? " " : null}
        {host ? <span style={{ fontFamily: DATA_FONT, fontWeight: 400 }}>{host}</span> : null}
      </figcaption>
      <blockquote style={{ margin: 0, display: "grid", gap: "var(--space-2)" }}>
        {item.title ? (
          <p style={{ ...UI_TEXT, fontWeight: 600, overflowWrap: "anywhere" }}>{item.title}</p>
        ) : (
          <p style={NOTE_TEXT}>{reason}</p>
        )}
        {item.snippet ? (
          <p style={{ fontFamily: "var(--font-serif)", fontSize: "var(--text-body)", lineHeight: 1.55, color: "var(--color-ink-2)", margin: 0, overflowWrap: "anywhere" }}>
            {item.snippet}
          </p>
        ) : item.title && snippetReason ? (
          <p style={NOTE_TEXT}>{HONESTY[snippetReason]}</p>
        ) : null}
      </blockquote>
    </figure>
  );
}

/**
 * A result in a lane whose site is never opened (LinkedIn, Reddit: `neverOpened`, F3 review R2-1):
 * nothing was read at its address, so no frame here says "Read from" its host. The caption says where
 * it was found ("Found in search results", or Reddit's API label), and the result's title is shown
 * only as the text of its link, with the host printed beside it as data (ExternalLink). No snippet:
 * the public view serves none in these lanes (Ruling 22). A blank title says why, beside the address.
 */
function FoundFrame({ item, now, caption }: { item: SourceItem; now: number; caption: string }) {
  return (
    <figure style={FRAME}>
      <figcaption style={MICRO}>{caption}</figcaption>
      {item.title ? (
        <p style={{ ...UI_TEXT, fontWeight: 600, overflowWrap: "anywhere" }}>
          <ExternalLink href={item.url}>{item.title}</ExternalLink>
        </p>
      ) : (
        <div style={{ display: "grid", gap: "var(--space-1)", minWidth: 0 }}>
          <Site url={item.url} />
          <p style={NOTE_TEXT}>{HONESTY[blankReason(item, now)]}</p>
        </div>
      )}
    </figure>
  );
}

/** One of a search's results in its details: the site and the title, or in a lane never opened the title as its link's text. */
function ResultLine({ hit, now }: { hit: SourceItem; now: number }) {
  if (neverOpened(hit.lane) && hit.title) {
    return (
      <span style={{ ...NOTE_TEXT, color: "var(--color-ink-2)", overflowWrap: "anywhere" }}>
        <ExternalLink href={hit.url}>{hit.title}</ExternalLink>
      </span>
    );
  }
  return (
    <>
      <Site url={hit.url} />
      <span style={{ ...NOTE_TEXT, color: hit.title ? "var(--color-ink-2)" : "var(--color-graphite)", overflowWrap: "anywhere" }}>
        {hit.title || HONESTY[blankReason(hit, now)]}
      </span>
    </>
  );
}

function Meta({ item }: { item: SourceItem }) {
  const { meta } = item;
  return (
    <>
      {meta.cited ? <Field term="Cited">The search cited this page in its answer.</Field> : null}
      {meta.published ? (
        <Field term="Published">
          <Digits text={published(meta.published)} />
        </Field>
      ) : null}
      {/* a post on a user's profile has the "subreddit" u_<username>: a username, never shown (Rulings 9, 15) */}
      {meta.subreddit && !/^u_/i.test(meta.subreddit) ? <Field term="Community">r/{meta.subreddit}</Field> : null}
      {meta.score !== undefined ? (
        <Field term="Score">
          <span data-num>{formatCount(meta.score)}</span>
        </Field>
      ) : null}
      {meta.num_comments !== undefined ? (
        <Field term="Comments">
          <span data-num>{formatCount(meta.num_comments)}</span>
        </Field>
      ) : null}
      {meta.created_utc !== undefined ? (
        <Field term="Posted">
          <Digits text={dateOnly(meta.created_utc * 1000)} />
        </Field>
      ) : null}
    </>
  );
}

// ── the three kinds of row ───────────────────────────────────────────────────

function SearchDetails({ entry, now }: { entry: DrawerEntry; now: number }) {
  const { item, results } = entry;
  const capped = item.outcome === "capped";
  // the run's own marker is no search that went unsent: its sentence says what happened
  const limit = isSearchLimit(item);
  const tier = searchTierLabel(item.engine, item.tier);
  return (
    <>
      <section style={{ display: "grid", gap: "var(--space-2)" }}>
        <h3 style={SUBHEAD}>{limit ? "What happened" : "What was searched"}</h3>
        <Wording item={item} />
        {capped && !limit ? <p style={NOTE_TEXT}>{CAPPED_SEARCH}</p> : null}
      </section>
      <dl style={{ margin: 0, display: "grid", gap: "var(--space-3)" }}>
        {/* a search that was never sent has a time, not a time it was searched */}
        <Field term={capped ? "When" : "Searched"}>
          <Digits text={dateTime(item.ts)} />
        </Field>
        <Field term="Found with">{engineLabel(item.engine)}</Field>
        {tier ? <Field term="Search tier">{tier}</Field> : null}
      </dl>
      {capped ? null : (
        <section style={{ display: "grid", gap: "var(--space-2)" }}>
          <h3 style={SUBHEAD}>{results.length ? `Its ${plural(results.length, "result")}` : "Its results"}</h3>
          {results.length ? (
            <ul role="list" style={{ listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid var(--color-hairline)" }}>
              {results.map((hit) => (
                <li key={hit.seq} style={{ display: "grid", gap: 2, padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 }}>
                  <ResultLine hit={hit} now={now} />
                </li>
              ))}
            </ul>
          ) : (
            <p style={NOTE_TEXT}>This search returned no results.</p>
          )}
        </section>
      )}
    </>
  );
}

function ResultDetails({ entry, now }: { entry: DrawerEntry; now: number }) {
  const { item } = entry;
  const search = searchOf(entry);
  // the engine that produced the result: its own, or its search's (namedBy); with neither, "another source"
  const by = namedBy(entry);
  // a blank tier is the search's only when the search ran on the same engine
  const tier = searchTierLabel(by.engine, by.tier || (search?.engine === by.engine ? search.tier : ""));
  const origin = resultOrigin(by.engine, hostOf(item.url), item.lane);
  return (
    <>
      {neverOpened(item.lane) ? (
        // the link carries the address: no separate address field, and nothing "read from" it
        <FoundFrame item={item} now={now} caption={origin.caption} />
      ) : (
        <>
          <dl style={{ margin: 0, display: "grid", gap: "var(--space-3)" }}>
            <Field term="Address">
              <Site url={item.url} />
            </Field>
          </dl>
          <QuoteFrame item={item} now={now} caption={origin.caption} host={origin.host} />
        </>
      )}
      {search ? (
        <section style={{ display: "grid", gap: "var(--space-2)" }}>
          <h3 style={SUBHEAD}>Found by the search</h3>
          <Wording item={search} />
        </section>
      ) : null}
      <dl style={{ margin: 0, display: "grid", gap: "var(--space-3)" }}>
        <Field term="Found">
          <Digits text={dateTime(item.ts)} />
        </Field>
        <Field term="Found with">{engineLabel(by.engine)}</Field>
        {tier ? <Field term="Search tier">{tier}</Field> : null}
        <Meta item={item} />
      </dl>
    </>
  );
}

function PageDetails({ entry, now }: { entry: DrawerEntry; now: number }) {
  const { item } = entry;
  const host = hostOf(item.url);
  const outcome = fetchOutcome(item.outcome, item.meta.seam);
  const redirect = redirectOf(item.url, item.meta.final_url ?? "");
  const how = outcome.bucket === "read" ? readHowLabel(item.tier) : "";
  return (
    <>
      {/* a refused page says so in the contract's own words, through its HonestyLabel */}
      {outcome.bucket === "refused" ? (
        <HonestyLabel label={{ kind: "outcome", outcome: item.outcome, seam: item.meta.seam }} lead={`${outcome.words}.`} />
      ) : (
        <p className="hint" style={{ margin: 0, display: "flex", alignItems: "baseline", gap: "var(--space-2)", color: toneColor(bucketTone(outcome.bucket)) }}>
          <span style={{ display: "inline-flex", alignSelf: "center" }}>
            <SourceMark kind={outcome.bucket} size={13} />
          </span>
          <span style={{ minWidth: 0 }}>
            <span style={{ fontWeight: 650 }}>{outcome.words}. </span>
            {outcome.explanation}
          </span>
        </p>
      )}
      <dl style={{ margin: 0, display: "grid", gap: "var(--space-3)" }}>
        <Field term="Address">
          <Site url={item.url} />
        </Field>
        {redirect ? (
          <Field term="Ended at">
            <Site url={redirect.url} />
            {redirect.note ? <span style={NOTE_TEXT}> (another page on the same site)</span> : null}
          </Field>
        ) : null}
        <Field term={outcome.bucket === "read" ? "Retrieved" : "Tried"}>
          <Digits text={dateTime(item.ts)} />
        </Field>
        {how ? <Field term="Read">{how}</Field> : null}
        {outcome.bucket === "read" && item.bytes > 0 ? (
          <Field term="Size">
            <Digits text={size(item.bytes)} />
          </Field>
        ) : null}
        <Meta item={item} />
      </dl>
      {/* in a lane whose site is never opened, no caption names a host "read from", whatever the row says (F3 review R2-1) */}
      {item.title || item.snippet ? (
        <QuoteFrame item={item} now={now} caption={host && !neverOpened(item.lane) ? "Read from" : "Read from the page"} host={neverOpened(item.lane) ? "" : host} />
      ) : null}
    </>
  );
}

/** The sheet's title: a search, a page, or a result named by what produced it (`resultOrigin`). */
function titleOf(entry: DrawerEntry): string {
  if (entry.item.kind === "query") return isSearchLimit(entry.item) ? "The search limit" : "A search";
  if (entry.item.kind === "fetch") return "A page";
  return resultOrigin(namedBy(entry).engine, hostOf(entry.item.url), entry.item.lane).title;
}

// ── the sheet ────────────────────────────────────────────────────────────────

export function EvidenceDrawer({
  entry,
  now,
  onClose,
  returnFocus,
}: {
  /** The row to show; null closes the sheet. */
  entry: DrawerEntry | null;
  now: number;
  onClose: () => void;
  /** The row that opened it: focus goes back there on close. */
  returnFocus: HTMLElement | null;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const narrow = useSyncExternalStore(subscribeNarrow, () => matchMedia(NARROW).matches, () => false);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog || !entry) return;
    if (!dialog.open) {
      try {
        dialog.showModal();
      } catch {
        // a browser without modal dialogs: shown in place, and the key handler below still traps Tab
        dialog.setAttribute("open", "");
      }
    }
    closeRef.current?.focus();
    // the page behind a modal sheet does not scroll under it
    const root = document.documentElement;
    const overflow = root.style.overflow;
    root.style.overflow = "hidden";
    return () => {
      root.style.overflow = overflow;
      if (dialog.open) dialog.close();
      else dialog.removeAttribute("open");
      returnFocus?.focus();
    };
  }, [entry, returnFocus]);

  // Esc on a modal dialog fires `cancel`: close through state, so React owns open and shut
  const entryRef = useRef(entry);
  useEffect(() => {
    entryRef.current = entry;
  }, [entry]);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const cancel = (e: Event) => {
      e.preventDefault();
      onClose();
    };
    // The browser may also shut a modal without a cancelable `cancel` (Chrome's close-watcher rule,
    // e.g. a second back gesture): state follows, so the page scrolls again and focus goes back.
    // `close` is queued, so it also arrives after React's own close; the entry is null by then.
    const closed = () => {
      if (entryRef.current && !dialog.open) onClose();
    };
    dialog.addEventListener("cancel", cancel);
    dialog.addEventListener("close", closed);
    return () => {
      dialog.removeEventListener("cancel", cancel);
      dialog.removeEventListener("close", closed);
    };
  }, [onClose]);

  const onKeyDown = (e: KeyboardEvent<HTMLDialogElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
      return;
    }
    if (e.key !== "Tab") return;
    const focusable = [
      ...e.currentTarget.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'),
    ].filter((el) => el.getClientRects().length > 0);
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && (document.activeElement === first || !e.currentTarget.contains(document.activeElement))) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  // a click on the backdrop lands on the dialog element itself, outside its box
  const onClick = (e: MouseEvent<HTMLDialogElement>) => {
    if (e.target !== e.currentTarget) return;
    const box = e.currentTarget.getBoundingClientRect();
    const inside = e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom;
    if (!inside) onClose();
  };

  const item = entry?.item ?? null;
  // B5 names the engine on Reddit's query rows; a post says the same through the search it is filed
  // under, which takes a post whose own engine is `reddit_api` or blank (any other id reads "search")
  const redditApi = entry !== null && namedBy(entry).engine === "reddit_api";
  return (
    // the title exists only while a row is shown, so the reference is set only then (closed, the id would dangle)
    <dialog ref={ref} aria-labelledby={entry && item ? titleId : undefined} onKeyDown={onKeyDown} onClick={onClick} style={narrow ? BOTTOM_SHEET : SIDE_SHEET}>
      {entry && item ? (
        <div style={{ padding: "clamp(16px, 3vw, 28px)", display: "grid", gap: "var(--space-6)", minWidth: 0 }}>
          <header style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "space-between", gap: "var(--space-2) var(--space-4)" }}>
            <h2 id={titleId} style={H}>
              {titleOf(entry)}
            </h2>
            <button ref={closeRef} type="button" className={buttonClass("quiet")} onClick={onClose}>
              Close
            </button>
          </header>
          <div style={{ display: "grid", gap: "var(--space-2)" }}>
            <p style={{ ...UI_TEXT, fontWeight: 600 }}>{LANE_LABEL[item.lane]}</p>
            <HonestyLabel
              label={{
                kind: "lane",
                lane: item.lane,
                redditSource: redditApi ? "api" : "search",
              }}
            />
          </div>
          {item.kind === "query" ? (
            <SearchDetails entry={entry} now={now} />
          ) : item.kind === "hit" ? (
            <ResultDetails entry={entry} now={now} />
          ) : (
            <PageDetails entry={entry} now={now} />
          )}
        </div>
      ) : null}
    </dialog>
  );
}
