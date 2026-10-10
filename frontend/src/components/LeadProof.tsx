"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

/**
 * The hero's proof: one illustrative lead set as a paragraph, then checked in
 * front of the reader. Blue pencil under what a public source confirms, a
 * dotted line under what is inferred, a highlighter on the reason to call, a red
 * strike through the one claim nothing dated backs, a stamp last.
 *
 * Wide (a sheet of 900px or more) it is a galley: each note sits in the margin
 * beside the line its claim starts on. Narrow, the notes fold into a list under
 * the text and a tap on a claim opens the source lens beside it.
 *
 * Every fact is the illustrative lead the product page already shows (the same
 * words the hero showed before the redesign); the company is invented and the lead names a
 * role, never a person. Excerpts in the lens are illustrations of what a source
 * shows and say so. Sequencing is CSS (`.lp[data-state]`); the text is visible
 * from the first frame and every mark is drawn without JavaScript. Galley or narrow is a container
 * query on the sheet's width (globals.css), so the prerender is already laid out right; `mode` below
 * only drives what the script does (roles, the lens, the notes' offsets).
 */

type Kind = "check" | "infer" | "signal" | "cut";

type Item = {
  n: number;
  kind: Kind;
  /** Delay of the claim's mark after the pass starts, in ms. */
  at: number;
  claim: string;
  verdict: string;
  src: string;
  when?: string;
  /** What the lens shows in place of the source line, when there is an excerpt. */
  quote?: { before: string; hit: string; after: string };
  lens?: string;
};

const ITEMS: Item[] = [
  { n: 1, kind: "infer", at: 800, claim: "head of sustainability", verdict: "From your playbook.", src: "The role that owns CSRD reporting at a company like this.", lens: "No source. This is your playbook's reading, not a finding." },
  {
    n: 2,
    kind: "check",
    at: 1450,
    claim: "inside CSRD scope from its 2026 financial year",
    verdict: "Checked.",
    src: "Bolagsverket register and the annual filing.",
    when: "Retrieved 14 Jun 2026",
    quote: { before: "… will report under the Corporate Sustainability Reporting Directive from ", hit: "the financial year 2026", after: " …" },
  },
  {
    n: 3,
    kind: "signal",
    at: 2100,
    claim: "advertised for an ESG analyst",
    verdict: "Reason to call.",
    src: "Job post, eleven days old.",
    when: "Retrieved 14 Jun 2026",
    quote: { before: "", hit: "ESG analyst", after: ", Nordpump Industri AB. Published eleven days ago." },
  },
  { n: 4, kind: "infer", at: 2750, claim: "No reporting tool is visible", verdict: "Inferred.", src: "Absence recorded on four sources. Confidence 0.71.", lens: "Four pages checked. None names a reporting tool. Confidence 0.71." },
  { n: 5, kind: "cut", at: 3300, claim: "It already works with a reporting consultancy.", verdict: "Can't verify.", src: "No dated source for it. Cut before delivery.", lens: "Nothing dated backs this claim. Cut before delivery." },
];

const GLYPH: Partial<Record<Kind, string>> = {
  check: "M3.5 10.8 L8 15.2 L16.5 5",
  infer: "M3.5 15.5 L10 5 L16.5 15.5",
  cut: "M4 6.5 C7 2.5 14 3 13.6 7.2 C13.2 11.4 6.2 10.6 7.6 7 C8.6 4.4 13.4 5.4 16.4 15",
};

type State = "wait" | "play" | "done";

export function LeadProof() {
  const sheet = useRef<HTMLElement>(null);
  const lead = useRef<HTMLParagraphElement>(null);
  const notesEl = useRef<HTMLOListElement>(null);
  const lens = useRef<HTMLDivElement>(null);
  const claimRefs = useRef<(HTMLSpanElement | null)[]>([]);
  const noteRefs = useRef<(HTMLLIElement | null)[]>([]);
  const [mode, setMode] = useState<"narrow" | "galley">("narrow");
  const [state, setState] = useState<State>("done");
  const [open, setOpen] = useState(-1);
  const [lit, setLit] = useState(-1);
  const [lensPos, setLensPos] = useState({ left: 8, top: 0 });

  /** Notes sit beside the line their claim starts on; one that would overlap moves down. */
  const layout = useCallback(() => {
    const ol = notesEl.current;
    const p = lead.current;
    if (!ol || !p) return;
    if (mode !== "galley") {
      noteRefs.current.forEach((n) => n && (n.style.top = ""));
      ol.style.minHeight = "";
      return;
    }
    const base = ol.getBoundingClientRect().top;
    let cursor = 0;
    noteRefs.current.forEach((n, i) => {
      const rect = claimRefs.current[i]?.getClientRects()[0];
      if (!n || !rect) return;
      const top = Math.max(rect.top - base - 8, cursor);
      n.style.top = `${top}px`;
      cursor = top + n.offsetHeight + 8;
    });
    ol.style.minHeight = `${Math.max(p.offsetHeight, cursor - 8)}px`;
  }, [mode]);

  // Mode follows the sheet's own width, not the viewport's. A layout effect, so the first paint
  // already has the right layout instead of the narrow one jumping to the galley.
  useLayoutEffect(() => {
    const el = sheet.current;
    if (!el) return;
    const measure = () => setMode(el.getBoundingClientRect().width >= 900 ? "galley" : "narrow");
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useLayoutEffect(() => {
    layout();
    const ro = new ResizeObserver(layout);
    if (lead.current) ro.observe(lead.current);
    document.fonts?.ready.then(layout);
    return () => ro.disconnect();
  }, [layout]);

  // The pass plays once, after fonts, and only where nothing has been shown yet: while the intro plays
  // (`html[data-intro]`, set before first paint by lib/intro.ts) or when this page is mounted by a client
  // navigation (RevealController has run, so `body[data-phiuto-revealed]` is set and no paint of this
  // page exists). On any other hard load the prerendered hero is already drawn and checked, and arming
  // it here would flash it blank and replay it (RevealController's contract). Not under reduced motion:
  // the check is drawn. A layout effect, so the marks are undrawn before the first paint.
  useLayoutEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const introPlaying = document.documentElement.hasAttribute("data-intro");
    const clientNavigation = Boolean(document.body.dataset.phiutoRevealed);
    if (!introPlaying && !clientNavigation) return;
    setState("wait");
    let raf = 0;
    const start = () => {
      raf = requestAnimationFrame(() => setState("play"));
    };
    if (document.fonts?.ready) document.fonts.ready.then(start);
    else start();
    return () => cancelAnimationFrame(raf);
  }, []);

  const replay = () => {
    setOpen(-1);
    setState("wait");
    requestAnimationFrame(() => requestAnimationFrame(() => setState("play")));
  };

  // The lens opens beside the tapped claim's last line.
  useLayoutEffect(() => {
    if (open < 0 || !sheet.current || !lens.current) return;
    const rects = claimRefs.current[open]?.getClientRects();
    if (!rects || !rects.length) return;
    const last = rects[rects.length - 1];
    const sr = sheet.current.getBoundingClientRect();
    const lw = lens.current.offsetWidth;
    setLensPos({
      left: Math.min(Math.max(last.left - sr.left - 10, 8), sr.width - lw - 8),
      top: last.bottom - sr.top + 12,
    });
  }, [open, mode]);

  useEffect(() => {
    if (open < 0) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(-1);
    const onDown = (e: MouseEvent) => {
      const t = e.target as Element;
      if (!lens.current?.contains(t) && !t.closest?.(".lp-claim")) setOpen(-1);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [open]);

  const item = open >= 0 ? ITEMS[open] : null;
  const narrow = mode === "narrow";

  return (
    <div className="lp-frame">
      <span className="crop crop--tl" aria-hidden="true" />
      <span className="crop crop--tr" aria-hidden="true" />
      <span className="crop crop--bl" aria-hidden="true" />
      <span className="crop crop--br" aria-hidden="true" />
      <article ref={sheet} className="lp" data-state={state} data-mode={mode}>
        <div className="lp-grid">
          <p className="lp-cap">
            <strong>Illustrative lead.</strong> Invented company. A public scout names the role to reach, never the person.
            <button type="button" className="btn-quiet lp-replay" onClick={replay}>
              Replay the check
            </button>
          </p>
          <div className="lp-stamp-cell" aria-hidden="true">
            <span className="lp-stamp">
              Checked <small>14 Jun 2026</small>
            </span>
          </div>

          <p ref={lead} className="lp-lead">
            At Nordpump Industri AB, the role to reach is the{" "}
            {ITEMS.map((it, i) => (
              <span key={it.n}>
                {i === 2 && "Eleven days ago it "}
                {i === 3 && <>{" "}</>}
                <span
                  ref={(el) => {
                    claimRefs.current[i] = el;
                  }}
                  className={`lp-claim${lit === i ? " is-lit" : ""}`}
                  data-kind={it.kind}
                  style={{ ["--d" as string]: `${it.at}ms` }}
                  tabIndex={0}
                  role={narrow ? "button" : undefined}
                  aria-expanded={narrow ? open === i : undefined}
                  aria-describedby={narrow ? undefined : `lp-n${it.n}`}
                  onMouseEnter={() => !narrow && setLit(i)}
                  onMouseLeave={() => setLit(-1)}
                  onFocus={() => !narrow && setLit(i)}
                  onBlur={() => setLit(-1)}
                  onClick={() => narrow && setOpen(open === i ? -1 : i)}
                  onKeyDown={(e) => {
                    if (narrow && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      setOpen(open === i ? -1 : i);
                    }
                  }}
                >
                  {it.claim}
                </span>
                <sup className="lp-ref" data-kind={it.kind} style={{ ["--d" as string]: `${it.at}ms` }}>
                  {it.n}
                </sup>
                {i === 0 && ", and the company falls "}
                {i === 1 && ". "}
                {i === 2 && ". "}
                {i === 3 && " anywhere on its site. "}
              </span>
            ))}
          </p>

          <ol ref={notesEl} className="lp-notes" aria-label="The checker's notes">
            {ITEMS.map((it, i) => (
              <li
                key={it.n}
                id={`lp-n${it.n}`}
                ref={(el) => {
                  noteRefs.current[i] = el;
                }}
                className={`lp-note${lit === i ? " is-lit" : ""}`}
                data-kind={it.kind}
                style={{ ["--d" as string]: `${it.at}ms` }}
                onMouseEnter={() => !narrow && setLit(i)}
                onMouseLeave={() => setLit(-1)}
              >
                <span className="lp-note-n">{it.n}</span>
                <p>
                  {GLYPH[it.kind] && (
                    <svg className="lp-glyph" viewBox="0 0 20 20" aria-hidden="true">
                      <path pathLength={1} d={GLYPH[it.kind]} />
                    </svg>
                  )}
                  <span className="lp-verdict">{it.verdict}</span> <span className="lp-src">{it.src}</span>
                  {it.when && <> <span className="lp-when">{it.when}</span></>}
                </p>
              </li>
            ))}
          </ol>
        </div>

        <div
          ref={lens}
          className="lp-lens"
          role="region"
          aria-live="polite"
          aria-label="Source for this claim"
          data-kind={item?.kind}
          hidden={!item}
          style={{ left: lensPos.left, top: lensPos.top }}
        >
          {item && (
            <>
              <p className="lp-lens-verdict">{item.verdict}</p>
              <p className="lp-lens-src">{item.quote ? item.src : item.lens}</p>
              {item.quote && (
                <p className="lp-lens-quote">
                  {"“"}
                  {item.quote.before}
                  <mark>{item.quote.hit}</mark>
                  {item.quote.after}
                  {"”"}
                </p>
              )}
              <p className="lp-lens-meta">{item.quote ? `${item.when ?? ""}. Illustrative excerpt.` : item.when}</p>
            </>
          )}
        </div>
      </article>
    </div>
  );
}
