"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";

/**
 * The scout's shared primitives, set in the Checked Proof (DESIGN.md): sentence case everywhere,
 * Schibsted Grotesk for the interface, tabular figures only on an element that holds nothing but a
 * number, mono only for real data (a URL, a search query, JSON), no uppercase, no tracked labels.
 * Every colour is a `var(--…)` token; canvases and SVG attributes, which cannot resolve `var()`,
 * read the same tokens at runtime through `cssVar` (ledger Ruling 14).
 */

// ── type ─────────────────────────────────────────────────────────────────────

/** Mono is for real data only — a URL, a search query, JSON — never a label's costume. */
export const DATA_FONT = "var(--font-mono)";

/**
 * Read by assistive tech, not seen: the site's own pattern (`.proof-endnotes` on wide screens). For
 * words that stand in for something shown another way.
 */
export const VISUALLY_HIDDEN: CSSProperties = {
  position: "absolute",
  width: 1,
  height: 1,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
};

/** The checker's micro voice (DESIGN.md "Micro"): a figure's label, a table header, a caption. */
export const MICRO: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "var(--text-micro)",
  fontWeight: 650,
  lineHeight: 1.3,
  color: "var(--color-graphite)",
};

export function Micro({ children, id, style }: { children: ReactNode; id?: string; style?: CSSProperties }) {
  return (
    <span id={id} style={{ display: "block", ...MICRO, ...style }}>
      {children}
    </span>
  );
}

// ── the palette law, as tones ────────────────────────────────────────────────

/**
 * pencil = checked against a public source; graphite = inferred, or simply quiet; cut = could not
 * verify, refused, a gap, an error; highlight = the one reason to call (a fill behind ink words,
 * never a text colour); ink = everything else.
 */
export type Tone = "pencil" | "graphite" | "cut" | "highlight" | "ink";

const TONE_COLOR: Record<Tone, string> = {
  pencil: "var(--color-pencil)",
  graphite: "var(--color-graphite)",
  cut: "var(--color-cut)",
  highlight: "var(--color-text)",
  ink: "var(--color-text)",
};

/** A tone's text colour. */
export function toneColor(tone: Tone): string {
  return TONE_COLOR[tone];
}

/** The note voice (DESIGN.md "Note", the global `.hint`): the line under a field, a caption, a hint. */
export function Note({
  children,
  id,
  tone = "graphite",
  live,
  style,
}: {
  children: ReactNode;
  id?: string;
  tone?: Tone;
  /** For the one line that says what just happened (a field's error, a start in progress). */
  live?: "polite";
  style?: CSSProperties;
}) {
  return (
    <p id={id} className="hint" aria-live={live} style={{ margin: 0, color: TONE_COLOR[tone], ...style }}>
      {children}
    </p>
  );
}

const PILL_BORDER: Record<Tone, string> = {
  pencil: "var(--color-pencil)",
  graphite: "var(--color-divider)",
  cut: "var(--color-cut)",
  highlight: "var(--color-highlight)",
  ink: "var(--color-divider)",
};

/**
 * A short label set apart by a hairline, like the site's "Illustrative" tag. `highlight` lays the
 * yellow behind ink words: the one reason to call, at most one per lead.
 */
export function Pill({ children, tone = "ink", style }: { children: ReactNode; tone?: Tone; style?: CSSProperties }) {
  return (
    <span
      style={{
        display: "inline-block",
        ...MICRO,
        color: TONE_COLOR[tone],
        background: tone === "highlight" ? "var(--color-highlight)" : "transparent",
        border: `1px solid ${PILL_BORDER[tone]}`,
        borderRadius: "var(--radius-sm)",
        padding: "2px 7px",
        whiteSpace: "nowrap",
        ...style,
      }}
    >
      {children}
    </span>
  );
}

/** A status said in words, in the palette's colour — never a filled badge. */
export function StatusText({ children, tone = "ink", style }: { children: ReactNode; tone?: Tone; style?: CSSProperties }) {
  return (
    <span
      style={{
        fontFamily: "var(--font-sans)",
        fontSize: "var(--text-ui)",
        fontWeight: 600,
        lineHeight: 1.3,
        color: TONE_COLOR[tone],
        ...(tone === "highlight" ? { background: "var(--color-highlight)", padding: "1px 4px" } : null),
        ...style,
      }}
    >
      {children}
    </span>
  );
}

// ── actions ──────────────────────────────────────────────────────────────────

export type ButtonKind = "ink" | "outline" | "quiet" | "inline";

const BUTTON_CLASS: Record<ButtonKind, string> = {
  ink: "btn btn-ink",
  outline: "btn btn-outline",
  quiet: "btn btn-quiet",
  inline: "btn-quiet",
};

/**
 * The site's action classes (globals.css): hover, press, disabled and focus cannot be written
 * inline. `ink` is the one primary action on a screen — never blue, blue means "checked";
 * `outline` is secondary; `quiet` an underlined text action standing on its own; `inline` the same
 * underline inside a sentence, where it stays in the line of text.
 */
export function buttonClass(kind: ButtonKind): string {
  return BUTTON_CLASS[kind];
}

// ── engine-supplied addresses (ledger Ruling 34) ─────────────────────────────

/**
 * An address as an http(s) URL, or "" — anything else (javascript:, data:, a bare word) is never
 * made a link. Credentials are dropped: in "https://bank.example@evil.example" the host is
 * evil.example, and `ExternalLink` prints that host.
 */
export function safeHttpUrl(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "";
  try {
    const url = new URL(value.trim());
    if (url.protocol !== "https:" && url.protocol !== "http:") return "";
    url.username = "";
    url.password = "";
    return url.href;
  } catch {
    return "";
  }
}

/**
 * The ONLY way to render a URL the engine supplied. Anyone can submit a website whose pages say
 * anything, so the link opens a new tab with no opener, no referrer and no endorsement
 * (`nofollow ugc`), and the real hostname is printed beside whatever words it carries (without
 * words, the hostname is the link). An address that is not http(s) is shown as text, never linked.
 * Never pass engine data to an `<img>`, a CSS `url()` or a `<link>`, and never auto-link a URL
 * found inside free text.
 */
export function ExternalLink({ href, children, style, className }: { href: string; children?: ReactNode; style?: CSSProperties; className?: string }) {
  const url = safeHttpUrl(href);
  if (!url) return <span style={{ overflowWrap: "anywhere", ...style }}>{children ?? href}</span>;
  const host = new URL(url).hostname;
  return (
    <span style={{ overflowWrap: "anywhere", ...style }}>
      <a href={url} target="_blank" rel="noopener noreferrer nofollow ugc" className={className}>
        {children ?? host}
        <span style={VISUALLY_HIDDEN}> (opens in a new tab)</span>
      </a>
      {children === undefined ? null : (
        <span style={{ fontFamily: DATA_FONT, fontSize: "0.86em", color: "var(--color-graphite)" }}> {host}</span>
      )}
    </span>
  );
}

// ── numbers ──────────────────────────────────────────────────────────────────

/**
 * Running text whose numbers must not jitter as they count (an elapsed time, a countdown): each run
 * of digits gets tabular figures on an element of its own, never the whole line — under `tnum` this
 * face gives a comma or a period a digit's width (globals.css).
 */
export function Digits({ text }: { text: string }) {
  return <>{text.split(/(\d+)/).map((part, i) => (i % 2 === 1 ? <span key={i} data-num>{part}</span> : part))}</>;
}

/** Rolls from the last shown value to `target` over ~600 ms; lands at once under reduced motion. */
function useRollingNumber(target: number): number {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState(target);
  const from = useRef(target);

  useEffect(() => {
    if (reduced) {
      from.current = target;
      setShown(target);
      return;
    }
    const start = from.current;
    if (start === target) return;
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / 600);
      const eased = 1 - Math.pow(1 - p, 3);
      const value = Math.round(start + (target - start) * eased);
      from.current = value;
      setShown(value);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, reduced]);

  return reduced ? target : shown;
}

/**
 * A counter: the number in Schibsted Grotesk tabular figures, its label below in the micro voice.
 * It moves only because the run moved it, and lands at once under reduced motion.
 */
export function Stat({
  label,
  value,
  tone = "ink",
  format = formatCount,
}: {
  label: string;
  value: number;
  tone?: Exclude<Tone, "highlight">;
  format?: (n: number) => string;
}) {
  const shown = useRollingNumber(value);
  return (
    <div style={{ minWidth: 0 }}>
      <div
        data-num
        style={{ fontFamily: "var(--font-sans)", fontSize: "clamp(24px, 2.4vw, 32px)", fontWeight: 600, lineHeight: 1.1, color: TONE_COLOR[tone] }}
      >
        {format(shown)}
      </div>
      <Micro style={{ marginTop: 6 }}>{label}</Micro>
    </div>
  );
}

// ── runtime tokens, motion, timers ───────────────────────────────────────────

/**
 * A design token's current value, for surfaces that cannot resolve `var()` (a 2D canvas, an SVG
 * presentation attribute). `fallback` is used on the server and when the token is not defined.
 */
export function cssVar(name: string, fallback: string): string {
  if (typeof document === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

function subscribeReducedMotion(onChange: () => void): () => void {
  const query = matchMedia(REDUCED_MOTION);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** Follows the OS setting live. The server renders with motion; the client corrects before any animation starts. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribeReducedMotion,
    () => matchMedia(REDUCED_MOTION).matches,
    () => false,
  );
}

/** `setInterval` that always calls the latest callback; `delayMs = null` pauses it. */
export function useInterval(callback: () => void, delayMs: number | null): void {
  const saved = useRef(callback);
  useEffect(() => {
    saved.current = callback;
  }, [callback]);
  useEffect(() => {
    if (delayMs === null) return;
    const id = setInterval(() => saved.current(), delayMs);
    return () => clearInterval(id);
  }, [delayMs]);
}

// ── formatters ───────────────────────────────────────────────────────────────

export function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}

/** `plural(1, "result")` → "1 result"; `plural(3, "company", "companies")` → "3 companies". */
export function plural(n: number, one: string, many: string = `${one}s`): string {
  return `${formatCount(n)} ${n === 1 ? one : many}`;
}

/** A span of seconds in words a person reads at a glance: "45 s", "3 min 20 s", "2 h 5 min". */
export function formatDuration(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  if (s < 60) return `${s} s`;
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return s % 60 ? `${minutes} min ${s % 60} s` : `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return minutes % 60 ? `${hours} h ${minutes % 60} min` : `${hours} h`;
}

/** "just now", "12 s ago", "3 min ago", "2 h ago", "4 d ago". `now` is passed in so rendering stays pure. */
export function relativeTime(iso: string, now: number): string {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "";
  const s = Math.max(0, Math.round((now - then) / 1000));
  if (s < 5) return "just now";
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

/** The host of a URL (or of a bare "example.com/path"), without "www.". */
export function domainOf(url: string): string {
  const trimmed = url.trim();
  if (!trimmed) return "";
  try {
    const parsed = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`);
    return parsed.hostname.replace(/^www\./, "");
  } catch {
    return trimmed.replace(/^[a-z][a-z0-9+.-]*:\/\//i, "").split(/[/?#]/)[0] ?? trimmed;
  }
}
