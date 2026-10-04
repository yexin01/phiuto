"use client";

import { useEffect, useRef, type CSSProperties } from "react";

import { FAR, MID, PhiutoMark, SOLID } from "./PhiutoMark";
import { BG, BRAND, GRAPHITE, INK, bg } from "@/lib/tokens";

/**
 * The entrance. Pixels appear all over the screen and gather into the Phiuto
 * logo: the glyph's own cells (`SOLID`, `MID`, `FAR` from `PhiutoMark`) travel
 * in from the edges, dust drifts in and is absorbed, and once the glyph is
 * whole the red tile floods in behind it and the pixels switch to white: the
 * real logo, cell for cell. The name rises letter by letter, then the logo
 * flies into the nav's own copy as the page takes over.
 *
 * It is the logo's own story ("scattered sources converging into a single
 * stream") played once, at large scale.
 *
 * Whether it plays is decided before first paint by the script in
 * `lib/intro.ts` (`data-intro` on <html>); with that attribute absent the
 * overlay is `display: none` and this component does nothing. Once per browser
 * session, never under `prefers-reduced-motion`, skippable by click, Escape or
 * the button. While it plays the page is `inert`, paused and scroll-locked;
 * when it lets go the page's own first animations (the hero's check) begin.
 */

const NAME = "Phiuto";

/** Milliseconds from the first frame. */
const T_TILE = 1750; // the red tile floods in, the pixels turn white
const T_SWAP = 2150; // the crisp logo takes over from the canvas
const T_NAME = 2150; // the name rises
const T_EXIT = 3150; // the logo flies to the nav, the overlay clears

type Rgb = readonly [number, number, number];
const rgb = (h: string): Rgb => [
  parseInt(h.slice(1, 3), 16),
  parseInt(h.slice(3, 5), 16),
  parseInt(h.slice(5, 7), 16),
];
const G = rgb(GRAPHITE);
const K = rgb(INK);
const W = rgb(BG);
const mix = (a: Rgb, b: Rgb, k: number, alpha = 1) =>
  `rgba(${Math.round(a[0] + (b[0] - a[0]) * k)},${Math.round(a[1] + (b[1] - a[1]) * k)},${Math.round(
    a[2] + (b[2] - a[2]) * k,
  )},${alpha})`;
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const easeOut = (k: number) => 1 - Math.pow(1 - k, 3);
const easeInOut = (k: number) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);

/** A small deterministic PRNG: the intro is choreographed, so it plays identically every time. */
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** One cell of the logo, on its way in. */
type Cell = {
  sx: number;
  sy: number;
  tx: number;
  ty: number;
  /** Side length, and the strength it ends at (the mark's own 1 / 0.6 / 0.3). */
  s: number;
  a: number;
  t0: number;
  go: number;
  dur: number;
  ph: number;
};

/** A speck of dust: appears, is drawn toward the glyph, and is absorbed. */
type Dust = { sx: number; sy: number; tx: number; ty: number; s: number; t0: number; dur: number; ph: number };

/** The tile's edges and the glyph's bounding box, in the mark's own 4..116 units. */
const TILE = [4, 4, 116, 116] as const;
const GLYPH = [16, 30, 102, 89] as const;

export function Intro() {
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const logo = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = root.current;
    const cv = canvas.current;
    const box = logo.current;
    const d = document.documentElement;
    if (!el || !cv || !box || d.getAttribute("data-intro") !== "play") return;
    const ctx = cv.getContext("2d");
    // A background tab never runs rAF: play nothing there, and never let the
    // head script's failsafe uncover a page this effect would still hold inert.
    if (!ctx || document.hidden) {
      d.removeAttribute("data-intro");
      d.removeAttribute("data-handoff");
      return;
    }

    // ── geometry ─────────────────────────────────────────────────────────
    const VW = innerWidth;
    const VH = innerHeight;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    cv.width = Math.round(VW * dpr);
    cv.height = Math.round(VH * dpr);

    const S = Math.round(Math.min(VW * 0.5, VH * 0.4, 400));
    el.style.setProperty("--s", `${S}px`);
    const r = box.getBoundingClientRect();
    /** The mark's units (viewBox 4 4 112 112) to viewport px. */
    const u = S / 112;
    const X = (v: number) => r.left + (v - 4) * u;
    const Y = (v: number) => r.top + (v - 4) * u;

    // ── the cells ────────────────────────────────────────────────────────
    const rnd = mulberry32(11);
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const keepOut = S * 0.7;
    const scatter = () => {
      for (let i = 0; i < 40; i++) {
        const x = 10 + rnd() * (VW - 20);
        const y = 10 + rnd() * (VH - 20);
        if (Math.hypot(x - cx, y - cy) > keepOut) return [x, y] as const;
      }
      return [rnd() < 0.5 ? 10 : VW - 10, 10 + rnd() * (VH - 20)] as const;
    };

    const cells: Cell[] = [];
    // The body builds from the top down (the cap, then the stem: the stream).
    const body = [...SOLID].sort((p, q) => p[1] - q[1] || p[0] - q[0]);
    body.forEach(([x, y], i) => {
      const [sx, sy] = scatter();
      const t0 = rnd() * 420;
      cells.push({
        sx,
        sy,
        tx: X(x + 3),
        ty: Y(y + 3),
        s: 6 * u,
        a: 1,
        t0,
        go: 180 + (i / body.length) * 520 + rnd() * 70,
        dur: 620 + rnd() * 200,
        ph: rnd() * 6.28,
      });
    });
    // The scatter ring arrives last and settles where the logo keeps it, faint.
    ([[MID, 4, 0.6], [FAR, 3, 0.3]] as const).forEach(([group, w, a], gi) => {
      group.forEach(([x, y]) => {
        const [sx, sy] = scatter();
        const t0 = rnd() * 500;
        cells.push({
          sx,
          sy,
          tx: X(x + w / 2),
          ty: Y(y + w / 2),
          s: w * u,
          a,
          t0,
          go: 760 + gi * 120 + rnd() * 200,
          dur: 700 + rnd() * 200,
          ph: rnd() * 6.28,
        });
      });
    });

    const dust: Dust[] = Array.from({ length: 120 }, () => {
      const [sx, sy] = scatter();
      const target = SOLID[Math.floor(rnd() * SOLID.length)];
      const t0 = rnd() * 850;
      return {
        sx,
        sy,
        tx: X(target[0] + 3),
        ty: Y(target[1] + 3),
        s: 3 + rnd() * 3,
        t0,
        dur: 650 + rnd() * 320,
        ph: rnd() * 6.28,
      };
    });

    const put = (x: number, y: number, s: number, fill: string) => {
      ctx.fillStyle = fill;
      ctx.fillRect(Math.round((x - s / 2) * dpr) / dpr, Math.round((y - s / 2) * dpr) / dpr, s, s);
    };

    // ── the page waits ───────────────────────────────────────────────────
    const held = Array.from(document.body.children).filter(
      (n): n is HTMLElement => n instanceof HTMLElement && n !== el && n.tagName !== "SCRIPT",
    );
    held.forEach((n) => {
      n.inert = true;
    });

    // ── the run ──────────────────────────────────────────────────────────
    let raf = 0;
    let start = 0;
    let swapped = false;
    let exiting = false;
    let done = false;
    let handoff: ReturnType<typeof setTimeout> | undefined;
    const anims: Animation[] = [];

    /** Stop everything this effect started. Leaves <html> alone: unmounting is not the intro ending. */
    const release = () => {
      cancelAnimationFrame(raf);
      watch.disconnect();
      removeEventListener("keydown", onKey);
      removeEventListener("resize", onResize);
      el.removeEventListener("click", onClick);
      anims.forEach((a) => a.cancel());
      held.forEach((n) => {
        n.inert = false;
      });
    };

    /**
     * The one way out. Idempotent, because three things end the intro: its own
     * timeline, a skip, and the head script's failsafe removing the attribute.
     */
    const finish = () => {
      if (done) return;
      done = true;
      release();
      // The overlay stays in the DOM, display:none: give its bitmap back.
      cv.width = cv.height = 0;
      d.removeAttribute("data-intro");
      // The page's hand-off animations are still finishing; once they have, the
      // marker goes, so a client-side navigation later does not replay them.
      handoff = setTimeout(() => d.removeAttribute("data-handoff"), 1800);
    };

    // The attribute is the single source of truth: if anything else removes it
    // (the failsafe timer), the intro ends here too, page un-inerted, nothing
    // left to re-cover it a moment later.
    const watch = new MutationObserver(() => {
      if (!d.hasAttribute("data-intro")) finish();
    });
    watch.observe(d, { attributes: true, attributeFilter: ["data-intro"] });

    const exit = (quick: boolean) => {
      if (exiting) return;
      exiting = true;
      // The page starts its own animations now, under the clearing overlay.
      d.setAttribute("data-intro", "exit");
      held.forEach((n) => {
        n.inert = false;
      });
      const mark = document.querySelector<SVGElement>('header a[aria-label="Phiuto, home"] svg');
      const to = mark?.getBoundingClientRect();
      const from = box.getBoundingClientRect();
      // Only fly to a nav mark that is actually on screen; otherwise just fade.
      const fly =
        !quick && swapped && to && to.width > 0 && from.width > 0 && to.bottom > 0 && to.top < innerHeight;

      if (fly) {
        const k = to.width / from.width;
        const dx = to.left + to.width / 2 - (from.left + from.width / 2);
        const dy = to.top + to.height / 2 - (from.top + from.height / 2);
        const a = box.animate(
          [{ transform: "translate(0,0) scale(1)" }, { transform: `translate(${dx}px,${dy}px) scale(${k})` }],
          { duration: 650, easing: "cubic-bezier(0.65, 0, 0.35, 1)", fill: "forwards" },
        );
        anims.push(a);
        anims.push(
          el.animate([{ backgroundColor: bg(1) }, { backgroundColor: bg(0) }], {
            duration: 480,
            delay: 140,
            easing: "ease-out",
            fill: "forwards",
          }),
        );
        for (const [sel, duration] of [[".intro-name", 220], [".intro-skip", 120]] as const) {
          const fade = el.querySelector(sel)?.animate([{ opacity: 1 }, { opacity: 0 }], { duration, fill: "forwards" });
          if (fade) anims.push(fade);
        }
        a.onfinish = finish;
      } else {
        const a = el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 260, easing: "ease-out", fill: "forwards" });
        anims.push(a);
        a.onfinish = finish;
      }
    };

    const frame = (now: number) => {
      if (!d.hasAttribute("data-intro")) {
        finish();
        return;
      }
      if (!start) start = now;
      const t = now - start;

      if (!swapped) {
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, VW, VH);

        // Dust: appears, is drawn in, and is absorbed by the glyph.
        for (const p of dust) {
          const age = t - p.t0;
          if (age < 0) continue;
          const k = clamp01(age / p.dur);
          if (age > p.dur + 40) continue;
          const e = easeInOut(k);
          const x = p.sx + (p.tx - p.sx) * e + Math.sin(t / 240 + p.ph) * 5 * (1 - k);
          const y = p.sy + (p.ty - p.sy) * e + Math.cos(t / 210 + p.ph) * 5 * (1 - k);
          const alpha = 0.55 * clamp01(age / 120) * (1 - clamp01((k - 0.82) / 0.18));
          put(x, y, p.s * (1 - 0.4 * k), mix(G, G, 0, alpha));
        }

        // The tile floods in from the glyph's own bounds to the full mark.
        const tk = clamp01((t - T_TILE) / 380);
        if (tk > 0) {
          const e = easeOut(tk);
          const l = GLYPH[0] + (TILE[0] - GLYPH[0]) * e;
          const tp = GLYPH[1] + (TILE[1] - GLYPH[1]) * e;
          const rt = GLYPH[2] + (TILE[2] - GLYPH[2]) * e;
          const bt = GLYPH[3] + (TILE[3] - GLYPH[3]) * e;
          ctx.fillStyle = BRAND;
          ctx.fillRect(X(l), Y(tp), (rt - l) * u, (bt - tp) * u);
        }

        // The cells: graphite on the way, ink on arrival, white once the tile is behind them.
        for (const p of cells) {
          const age = t - p.t0;
          if (age < 0) continue;
          const pop = clamp01(age / 130);
          if (t < p.go) {
            put(p.sx + Math.sin(t / 300 + p.ph) * 3, p.sy + Math.cos(t / 260 + p.ph) * 3, Math.max(5, p.s * 0.55), mix(G, G, 0, 0.9 * pop));
            continue;
          }
          const k = clamp01((t - p.go) / p.dur);
          const e = easeOut(k);
          const grow = 0.55 + 0.45 * easeOut(clamp01((k - 0.4) / 0.6));
          const arrived = clamp01((k - 0.7) / 0.3);
          const toWhite = easeOut(tk);
          // ink → white as the tile arrives; the mark's own strength (1 / 0.6 / 0.3) applies at rest
          const fill = tk > 0 ? mix(K, W, toWhite, 1 - (1 - p.a) * toWhite) : mix(G, K, arrived, pop);
          put(p.sx + (p.tx - p.sx) * e, p.sy + (p.ty - p.sy) * e, Math.max(5, p.s * grow), fill);
        }

        if (t >= T_SWAP) {
          swapped = true;
          el.classList.add("is-resolved");
        }
      }

      if (t >= T_NAME && !el.classList.contains("is-name")) el.classList.add("is-name");
      if (t >= T_EXIT) exit(false);
      if (!exiting) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);

    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") exit(true);
    }
    function onClick() {
      exit(true);
    }
    // The canvas was sized once, to this viewport: a resize or a rotation would
    // stretch it, so the intro simply ends.
    function onResize() {
      exit(true);
    }
    addEventListener("keydown", onKey);
    addEventListener("resize", onResize);
    el.addEventListener("click", onClick);

    return () => {
      clearTimeout(handoff);
      release();
    };
  }, []);

  return (
    <div ref={root} className="intro" data-intro-root role="dialog" aria-modal="true" aria-label="Phiuto">
      <canvas ref={canvas} className="intro-canvas" aria-hidden="true" />
      <div className="intro-stage">
        <div ref={logo} className="intro-logo">
          <PhiutoMark size={400} />
        </div>
        <p className="intro-name" aria-hidden="true">
          {[...NAME].map((ch, i) => (
            <span key={i} className="intro-letter" style={{ ["--i" as string]: i } as CSSProperties}>
              {ch}
            </span>
          ))}
        </p>
      </div>
      <button type="button" className="intro-skip btn btn-quiet">
        Skip intro
      </button>
    </div>
  );
}
