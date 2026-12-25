"use client";

import { Fragment, useState, type CSSProperties, type ReactNode } from "react";

import { HonestyLabel } from "./HonestyLabel";
import { CLAIM_TEXT, LABEL, LIST, QuoteFrame, SUPPORT, hostOf, items, text } from "./LeadDossier";
import type { Studies, Study, StudyPost, StudyTheme } from "./types";
import { ExternalLink, plural, relativeTime } from "./ui";

/**
 * What buyers say, as the run's studies found it (ledger Rulings 9 and 13): the Reddit and Hacker
 * News studies' themes, each with the posts it cites, and the LinkedIn company pages seen in search
 * results. A study the run did not make renders nothing. Every study says how it was read, in the
 * frontend contract's exact honesty copy.
 *
 * Roles only (Ruling 46): a post is its title as link text and its community, score and age:
 * never an author, never a body. Themes are a model's reading of those posts, so they sit in the
 * labelled frame (Ruling 34), and every address goes through `ExternalLink`.
 *
 * "use client" for one reason: the posts' ages are read against the clock once, on mount.
 */

const RULED: CSSProperties = { ...LIST, borderTop: "1px solid var(--color-divider)" };
const ITEM: CSSProperties = { padding: "var(--space-3) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 };

function study(value: unknown): Study | null {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Study) : null;
}

function count(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 ? Math.floor(value) : null;
}

/**
 * A post or page worth a line: an http(s) address to link (its host is printed), or at least a
 * title. An address that is not http(s) is never printed as text (Addendum 5): its title stands alone.
 */
function postShown(post: StudyPost): boolean {
  return hostOf(post.url) !== "" || text(post.title) !== "";
}

/**
 * Whether one study has anything to show, judged by what its view renders: Reddit and Hacker News
 * their posts or a named theme, LinkedIn its company pages (it shows no themes). A study with
 * nothing to show gets no section and no heading.
 */
export function studyShown(studies: Studies | undefined, which: keyof Studies): boolean {
  const one = study(studies?.[which]);
  if (one === null) return false;
  return items<StudyPost>(one.top).some(postShown) || (which !== "linkedin" && items<StudyTheme>(one.themes).some((t) => text(t.theme)));
}

/** Whether the run made a study worth a section. */
export function hasStudies(studies: Studies | undefined): boolean {
  return studyShown(studies, "reddit") || studyShown(studies, "hackernews") || studyShown(studies, "linkedin");
}

export function StudiesPanel({ studies }: { studies: Studies | undefined }) {
  // the clock is read once: an age that ticked while it was read would be a number nobody asked for
  const [now] = useState(() => Date.now());
  const reddit = studyShown(studies, "reddit") ? study(studies?.reddit) : null;
  const hackernews = studyShown(studies, "hackernews") ? study(studies?.hackernews) : null;
  const linkedin = studyShown(studies, "linkedin") ? study(studies?.linkedin) : null;
  if (!reddit && !hackernews && !linkedin) return null;
  return (
    <div style={{ display: "grid", gap: "var(--space-8)", minWidth: 0 }}>
      {reddit ? <RedditStudy study={reddit} now={now} /> : null}
      {hackernews ? <HackerNewsStudy study={hackernews} now={now} /> : null}
      {linkedin ? <LinkedInStudy study={linkedin} /> : null}
    </div>
  );
}

function Tally({ hits, queries, one, many }: { hits: unknown; queries: unknown; one: string; many: string }) {
  const h = count(hits);
  const q = count(queries);
  if (h === null) return null;
  return (
    <p style={{ ...SUPPORT, marginTop: 2 }}>
      {plural(h, one, many)}
      {q ? ` from ${plural(q, "search", "searches")}` : ""}.
    </p>
  );
}

function RedditStudy({ study, now }: { study: Study; now: number }) {
  const source = study.source === "api" || study.source === "search" ? study.source : "search";
  return (
    <ThemedStudy
      title="On Reddit"
      label={<HonestyLabel label={{ kind: "lane", lane: "reddit", redditSource: source }} />}
      frame={source === "api" ? "Read from Reddit" : "Read from search results"}
      one="post"
      many="posts"
      study={study}
      now={now}
    />
  );
}

/** Hacker News is asked through its public search and never opened: titles, points and dates only. */
function HackerNewsStudy({ study, now }: { study: Study; now: number }) {
  return (
    <ThemedStudy
      title="On Hacker News"
      label={<HonestyLabel label={{ kind: "lane", lane: "hackernews" }} />}
      frame="Read from Hacker News search results"
      one="story"
      many="stories"
      study={study}
      now={now}
    />
  );
}

function ThemedStudy({
  title,
  label,
  frame,
  one,
  many,
  study,
  now,
}: {
  title: string;
  label: ReactNode;
  frame: string;
  one: string;
  many: string;
  study: Study;
  now: number;
}) {
  const top = items<StudyPost>(study.top);
  const themes = items<StudyTheme>(study.themes).filter((t) => text(t.theme));
  return (
    <section style={{ minWidth: 0 }}>
      <h3 style={{ ...LABEL, marginBottom: 2 }}>{title}</h3>
      {label}
      <Tally hits={study.n_hits} queries={study.n_queries} one={one} many={many} />
      <QuoteFrame label={frame} style={{ marginTop: "var(--space-4)" }}>
        {themes.length ? (
          <ol style={RULED}>
            {themes.map((theme, i) => {
              const cited = citedPosts(theme, top);
              return (
                <li key={`${i}-${theme.theme}`} style={ITEM}>
                  <h4 style={{ ...CLAIM_TEXT, fontSize: 17.5, fontWeight: 520 }}>{text(theme.theme)}</h4>
                  {cited.length ? (
                    <ul style={{ ...LIST, marginTop: "var(--space-2)", display: "grid", gap: "var(--space-2)" }}>
                      {cited.map((post, j) => (
                        <li key={`${j}-${post.url}`} style={{ minWidth: 0 }}>
                          <PostLine post={post} now={now} />
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p style={{ ...SUPPORT, marginTop: 3 }}>No {one} is cited for this theme.</p>
                  )}
                </li>
              );
            })}
          </ol>
        ) : (
          <>
            {/* "found", not "read": from search results the scout never opens these pages */}
            <p style={{ ...SUPPORT, color: "var(--color-text)", fontWeight: 650 }}>{many.charAt(0).toUpperCase() + many.slice(1)} the scout found</p>
            <ul style={{ ...RULED, marginTop: "var(--space-2)" }}>
              {top.filter(postShown).map((post, j) => (
                <li key={`${j}-${post.url}`} style={ITEM}>
                  <PostLine post={post} now={now} />
                </li>
              ))}
            </ul>
          </>
        )}
      </QuoteFrame>
    </section>
  );
}

/**
 * The posts a theme cites: indexes into `top`, each once; an index past the end is ignored (Ruling
 * 13). The indexes point into the list as sent, so a post with nothing to show is dropped after.
 */
function citedPosts(theme: StudyTheme, top: StudyPost[]): StudyPost[] {
  const at = Array.isArray(theme.posts) ? theme.posts : [];
  const picked = new Set<number>();
  for (const i of at) if (Number.isInteger(i) && i >= 0 && i < top.length) picked.add(i);
  return [...picked].map((i) => top[i]).filter(postShown);
}

/** A post's age, or "" when its time is missing or past what a date can hold (8.64e15 ms). */
function ageOf(createdUtc: unknown, now: number): string {
  const created = count(createdUtc);
  if (!created) return "";
  const date = new Date(created * 1000);
  return Number.isFinite(date.getTime()) ? relativeTime(date.toISOString(), now) : "";
}

/** A post: its title as the link (the host printed beside it), then its community, score and age. */
function PostLine({ post, now }: { post: StudyPost; now: number }) {
  const community = text(post.subreddit).replace(/^r\//i, "");
  const score = count(post.score);
  const age = ageOf(post.created_utc, now);
  const meta: ReactNode[] = [];
  if (community) meta.push(`r/${community}`);
  if (score !== null)
    meta.push(
      <>
        <span data-num>{score}</span> {score === 1 ? "point" : "points"}
      </>,
    );
  if (age) meta.push(age);
  return (
    <>
      <span style={{ ...CLAIM_TEXT, fontSize: 15.5, display: "block" }}>
        <PostTitle post={post} />
      </span>
      {meta.length ? (
        <span style={{ ...SUPPORT, display: "block", marginTop: 2 }}>
          {meta.map((part, i) => (
            <Fragment key={i}>
              {i ? ", " : null}
              {part}
            </Fragment>
          ))}
        </span>
      ) : null}
    </>
  );
}

/** The title as the link, the host printed beside it; without an http(s) address, the title alone. */
function PostTitle({ post }: { post: StudyPost }) {
  const title = text(post.title);
  return hostOf(post.url) ? <ExternalLink href={post.url}>{title || undefined}</ExternalLink> : <>{title}</>;
}

function LinkedInStudy({ study }: { study: Study }) {
  const pages = items<StudyPost>(study.top).filter(postShown);
  return (
    <section style={{ minWidth: 0 }}>
      <h3 style={{ ...LABEL, marginBottom: 2 }}>LinkedIn company pages</h3>
      <HonestyLabel label={{ kind: "lane", lane: "linkedin" }} />
      <Tally hits={study.n_hits} queries={study.n_queries} one="result" many="results" />
      <ul style={{ ...RULED, marginTop: "var(--space-4)" }}>
        {pages.map((page, i) => (
          <li key={`${i}-${page.url}`} style={ITEM}>
            <span style={{ ...CLAIM_TEXT, fontSize: 15.5 }}>
              <PostTitle post={page} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
