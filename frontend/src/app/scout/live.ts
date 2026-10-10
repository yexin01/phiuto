/**
 * The scout's build-time switches (ledger Rulings 24 and 36), and the only module that reads the
 * environment for /scout. Next inlines every `process.env.NEXT_PUBLIC_*` read into the client
 * bundle AND into the prerendered HTML when the site is built, so each value here is a constant of
 * one deploy: change the variable, rebuild the site.
 *
 *   NEXT_PUBLIC_ENGINE_URL            the scout API: the lead engine in `PHIUTO_MODE=public`, on its
 *                                     own origin. https in a production build (plain http only for
 *                                     localhost); unset or unusable, the scout is not live.
 *   NEXT_PUBLIC_PRIVACY_URL           the operator's privacy notice, https only. /scout shows it
 *                                     beside the button before anything is typed; unset, the button
 *                                     stays disabled.
 *   NEXT_PUBLIC_SCOUT_RETENTION_DAYS  how many days the engine keeps a scout: set it to the engine's
 *                                     `PHIUTO_ANON_RETENTION_DAYS` when that is not the default. A
 *                                     positive whole number; anything else means the default, 30.
 *   NEXT_PUBLIC_AGENT                "on" builds the Ask Phiuto dock into /scout (`agent/flags.ts`); anything
 *                                     else, the default, builds none. Set it only once the privacy notice has its chat section.
 *
 * No "use client": the server page reads `SCOUT_LIVE` for its robots tag, and the client modules
 * read the same constants.
 */

/** Hosts where plain http never leaves the machine, so it carries no token past anyone. */
const LOOPBACK = new Set(["localhost", "127.0.0.1", "[::1]"]);

const PRODUCTION = process.env.NODE_ENV === "production";

/** An absolute http(s) URL as the engine's base — or "" — before the production http rule. */
function parsedBase(raw: string | undefined): URL | null {
  const text = (raw ?? "").trim();
  if (!text) return null;
  try {
    const url = new URL(text);
    return url.protocol === "https:" || url.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}

/**
 * The engine's base address, or "" when there is none to use. Only an absolute http(s) URL counts:
 * "api.phiuto.com" without a scheme would resolve against the site itself and every call would 404
 * as if the visitor were at fault, and an unparsable value would make `new EventSource` throw.
 * A production build takes plain http only for a loopback host: from an https page every call
 * would be blocked as mixed content while the page still called itself live, and where it was not
 * blocked the share token and the delete token would cross the network in the clear.
 * Query, fragment and credentials are dropped (fetch refuses a URL with credentials) and trailing
 * slashes trimmed. F5's CSP takes the engine's origin the same way.
 */
export function engineBase(raw: string | undefined, production: boolean = PRODUCTION): string {
  const url = parsedBase(raw);
  if (url === null) return "";
  if (url.protocol === "http:" && production && !LOOPBACK.has(url.hostname)) return "";
  return `${url.origin}${url.pathname}`.replace(/\/+$/, "");
}

export const ENGINE_URL = engineBase(process.env.NEXT_PUBLIC_ENGINE_URL);

/**
 * The scout has an engine to talk to. Without one, /scout builds noindex and nothing links to it
 * (Ruling 24): a deploy of this tree without the backend must not publish a dead third page. It is
 * the validated address, not merely a set variable, so a value the client would refuse to call
 * cannot make the page indexable. `lib/site.ts` should import this constant for the nav, footer
 * and sitemap entry rather than re-derive it, so the page and its links can never disagree.
 */
export const SCOUT_LIVE = ENGINE_URL !== "";

function httpsUrl(raw: string | undefined): string {
  try {
    const url = new URL((raw ?? "").trim());
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}

/** The privacy notice a visitor reads before posting anything, or "" (Ruling 36). */
export const PRIVACY_URL = httpsUrl(process.env.NEXT_PUBLIC_PRIVACY_URL);

/** The engine's default `PHIUTO_ANON_RETENTION_DAYS`. */
const DEFAULT_RETENTION_DAYS = 30;

function retentionDays(raw: string | undefined): number {
  const text = (raw ?? "").trim();
  const days = /^[1-9]\d*$/.test(text) ? Number(text) : NaN;
  return Number.isSafeInteger(days) ? days : DEFAULT_RETENTION_DAYS;
}

/**
 * How many days a scout lives before the engine deletes it, as the notice beside the button and the
 * deletion note say it (frontend contract, Addendum 4). Configured, never invented: the site cannot
 * ask the engine at build time, so the operator states it here when it differs from the default.
 */
export const RETENTION_DAYS = retentionDays(process.env.NEXT_PUBLIC_SCOUT_RETENTION_DAYS);

// Said while the site is built (the server evaluates this module to prerender /scout), never in a
// visitor's console: each mistake produces a build that looks green and a scout that cannot run.
if (typeof window === "undefined" && PRODUCTION) {
  const raw = process.env.NEXT_PUBLIC_ENGINE_URL;
  if (raw && !SCOUT_LIVE) {
    console.warn(
      engineBase(raw, false)
        ? "[phiuto] NEXT_PUBLIC_ENGINE_URL is plain http on a host other than localhost, so /scout is " +
            "built as not connected: noindex, and its button says the scout isn't connected. Serve the " +
            "engine over https: an https page cannot call it, and the scout's tokens would travel in the clear."
        : "[phiuto] NEXT_PUBLIC_ENGINE_URL is set but is not an absolute http(s) URL, so /scout is built " +
            "as not connected: noindex, and its button says the scout isn't connected.",
    );
  }
  if (SCOUT_LIVE && !PRIVACY_URL) {
    console.warn(
      "[phiuto] NEXT_PUBLIC_PRIVACY_URL is not an https URL, so /scout is built with its button " +
        "disabled: a visitor must be able to read the privacy notice before posting a website.",
    );
  }
  const days = process.env.NEXT_PUBLIC_SCOUT_RETENTION_DAYS;
  if (days !== undefined && days.trim() !== "" && String(RETENTION_DAYS) !== days.trim()) {
    console.warn(
      `[phiuto] NEXT_PUBLIC_SCOUT_RETENTION_DAYS is not a positive whole number, so /scout says scouts ` +
        `are deleted after ${DEFAULT_RETENTION_DAYS} days, the engine's default.`,
    );
  }
}

/**
 * Whether a visitor can actually run a scout from this build: an engine to talk to AND a privacy
 * notice to show beside the button (ScoutEntry keeps the button disabled without one). The site's
 * marketing copy reads this so it never says "open" while /scout is a dead end.
 */
export const SCOUT_OPEN = SCOUT_LIVE && PRIVACY_URL !== "";

/**
 * Ask Phiuto, the dock in `app/scout/agent/`, is built into this deploy: `NEXT_PUBLIC_AGENT=on` at
 * build time. Off by default. The dock mounts only when the scout is open as well
 * (`AGENT_OPEN` in `agent/flags.ts`), so this flag alone opens nothing. No `agent/` module reads
 * the environment; this is the one read.
 */
export const AGENT_FLAG = process.env.NEXT_PUBLIC_AGENT === "on";
