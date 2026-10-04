/**
 * Shared page content.
 *
 * This file used to carry the site's cited market facts — the figures the
 * company/investors pages argued from, each with its primary source. Those
 * pages are gone, and the rule they existed to honour still stands: we are
 * pre-launch with no customers, so the site publishes nobody's first-party
 * performance claims, least of all our own. If a figure ever returns here it
 * comes back with its source attached, or it does not ship. The removed facts
 * are recoverable from git history.
 */

/**
 * The strip under the hero: the classes of public source a scouting run
 * walks, set as the checker's index of where it looks. `SourcesMarquee` reads
 * them as one sentence, so they are lower case and in reading order. The name
 * is kept from the scrolling band this replaced.
 */
export const MARQUEE_SOURCES = [
  "company registers",
  "websites",
  "press",
  "filings",
  "job posts",
  "public reports",
  "event pages",
  "tender notices",
];
