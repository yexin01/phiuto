"use client";

import { useEffect, useRef, useState } from "react";

import { CUT, GRAPHITE, INK, PENCIL, ink } from "@/lib/tokens";

/**
 * The three steps as one moving picture: a stream of pixels, each standing in
 * for a source. The brief narrows the stream into a channel. The plan is a gate
 * that opens on a beat: nothing passes until it does. Then the agents check
 * each pixel: the ones that hold up turn pencil blue and stack in the pipeline,
 * the ones that could only be inferred stay grey and drift off, the ones that
 * fail are cut, turn red and fall.
 *
 * The same story as the intro and the logo (scattered sources converging into
 * one stream), told as a process. Labelled illustrative; the ordered list under
 * it carries the content, so the canvas is decorative (`aria-hidden`). It loops,
 * so it has a Pause control (WCAG 2.2.2), pauses offscreen and in a hidden tab,
 * and under `prefers-reduced-motion` it shows one settled frame and never runs.
 */

/** Stations, as fractions of the width. */
const BRIEF = 0.2;
const GATE = 0.47;
const CHECK = 0.74;
const COLLECT = 0.865;
const LANES = 5;
const COLS = 3;
const ROWS = 6;
const STEP = 1 / 60;

const LABELS: { x: number; n: string; text: string }[] = [
  { x: BRIEF, n: "1", text: "Brief" },
  { x: GATE, n: "2", text: "Watch" },
  { x: 0.72, n: "3", text: "Work" },
];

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

/** 0 held up, 1 could only be inferred, 2 failed a check. */
type Fate = 0 | 1 | 2;
/** 0 raw, 1 through the gate, 2 checked, 3 settled in the pipeline, 4 clearing. */
type Stage = 0 | 1 | 2 | 3 | 4;

type Px = {
  x: number;
  y: number;
  jit: number;
  ph: number;
  lane: number;
  fate: Fate;
  stage: Stage;
  /** How far behind the gate it queues while it is shut. */
  q: number;
  a: number;
  vy: number;
  slot: number;
  /** Sim time it was checked, for the flash. */
  ck: number;
  dead: boolean;
};

type Sim = {
  W: number;
  H: number;
  t: number;
  spawn: number;
  rnd: () => number;
  ps: Px[];
  slots: boolean[];
  clearAt: number;
};

const makeSim = (W: number, H: number): Sim => ({
  W,
  H,
  t: 0,
  spawn: 0,
  rnd: mulberry32(23),
  ps: [],
  slots: Array.from({ length: COLS * ROWS }, () => false),
  clearAt: -1,
});

const laneY = (H: number, l: number) => H * (0.2 + (0.6 / (LANES - 1)) * l);
const slotPos = (W: number, H: number, i: number) => ({
  x: W * COLLECT + 9 + (i % COLS) * 11,
  y: H - 11 - Math.floor(i / COLS) * 11,
});

function step(s: Sim, dt: number) {
  const { W, H, rnd } = s;
  const gx = W * GATE;
  const bx = W * BRIEF;
  const cx = W * CHECK;
  const v1 = W * 0.06;
  const v2 = W * 0.15;
  s.t += dt;
  s.spawn += dt;
  while (s.spawn > 0.15) {
    s.spawn -= 0.15;
    const r = rnd();
    s.ps.push({
      x: -6,
      y: H * (0.14 + rnd() * 0.72),
      jit: rnd() * 2 - 1,
      ph: rnd() * 6.28,
      lane: Math.floor(rnd() * LANES),
      fate: r < 0.6 ? 0 : r < 0.78 ? 1 : 2,
      stage: 0,
      q: rnd() * 16,
      a: 0,
      vy: 0,
      slot: -1,
      ck: -9,
      dead: false,
    });
  }
  const open = s.t % 2.6 >= 1.0;

  for (const p of s.ps) {
    if (p.stage < 2 && p.a < 1) p.a = Math.min(1, p.a + dt * 5);
    if (p.stage === 0) {
      let vx = v1;
      if (p.x < bx - W * 0.1) p.y += Math.sin(s.t * 2.2 + p.ph) * 9 * dt;
      if (p.x > bx - W * 0.12) p.y += (H / 2 + p.jit * H * 0.05 - p.y) * Math.min(1, dt * 3.2);
      if (p.x >= gx - 8 - p.q) {
        if (open) p.stage = 1;
        else {
          vx = 0;
          p.x = Math.min(p.x, gx - 8 - p.q);
        }
      }
      p.x += vx * dt;
    } else if (p.stage === 1) {
      p.x += v2 * dt;
      p.y += (laneY(H, p.lane) - p.y) * Math.min(1, dt * 2.4);
      if (p.x >= cx) {
        p.stage = 2;
        p.ck = s.t;
        if (p.fate === 0) {
          const i = s.slots.indexOf(false);
          if (i >= 0) {
            s.slots[i] = true;
            p.slot = i;
          }
        } else if (p.fate === 2) p.vy = -50;
      }
    } else if (p.stage === 2) {
      if (p.fate === 0 && p.slot >= 0) {
        const t = slotPos(W, H, p.slot);
        p.x += (t.x - p.x) * Math.min(1, dt * 4.5);
        p.y += (t.y - p.y) * Math.min(1, dt * 4.5);
        if (Math.hypot(t.x - p.x, t.y - p.y) < 0.6) {
          p.x = t.x;
          p.y = t.y;
          p.stage = 3;
        }
      } else if (p.fate === 2) {
        p.vy += 560 * dt;
        p.y += p.vy * dt;
        p.a -= dt * 1.4;
        if (p.a <= 0) p.dead = true;
      } else {
        p.x += v2 * dt;
        if (p.x > W * 0.93) p.a -= dt * 3;
        if (p.x > W + 8 || p.a <= 0) p.dead = true;
      }
    } else if (p.stage === 4) {
      p.a -= dt * 3;
      if (p.a <= 0) p.dead = true;
    }
  }

  // The pipeline fills, holds a beat, and clears: an illustration of throughput, not a counter.
  if (s.clearAt < 0 && s.slots.every(Boolean)) s.clearAt = s.t + 1.4;
  if (s.clearAt >= 0 && s.t >= s.clearAt) {
    s.clearAt = -1;
    s.slots.fill(false);
    for (const p of s.ps) if (p.stage === 3) p.stage = 4;
  }
  if (s.ps.some((p) => p.dead)) s.ps = s.ps.filter((p) => !p.dead);
}

/**
 * Which station the stream is at, read off the sim: the brief while the gate is
 * shut and the stream queues, the plan when it opens, the work while the
 * agents are marking pixels. One attribute flip per change, never one per frame.
 */
function light(s: Sim, els: (HTMLElement | null)[]) {
  const open = s.t % 2.6 >= 1.0;
  const work = s.ps.some((p) => p.stage === 2 && s.t - p.ck < 0.5);
  [!open, open, work].forEach((on, i) => {
    const el = els[i];
    if (el && el.hasAttribute("data-on") !== on) el.toggleAttribute("data-on", on);
  });
}

function draw(ctx: CanvasRenderingContext2D, s: Sim, dpr: number) {
  const { W, H } = s;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const px = Math.max(4, Math.min(7, W / 150));
  const rule = ink(0.14);

  // The brief narrows the stream into a channel.
  ctx.lineWidth = 1;
  ctx.strokeStyle = rule;
  ctx.beginPath();
  ctx.moveTo(W * 0.07, H * 0.1);
  ctx.lineTo(W * BRIEF, H / 2 - H * 0.07);
  ctx.moveTo(W * 0.07, H * 0.9);
  ctx.lineTo(W * BRIEF, H / 2 + H * 0.07);
  ctx.stroke();

  // The agents' lanes.
  ctx.strokeStyle = ink(0.07);
  ctx.beginPath();
  for (let l = 0; l < LANES; l++) {
    ctx.moveTo(W * GATE, laneY(H, l));
    ctx.lineTo(W * CHECK, laneY(H, l));
  }
  ctx.stroke();

  // The plan's gate: solid while shut, open in the middle on the beat.
  const open = s.t % 2.6 >= 1.0;
  ctx.strokeStyle = INK;
  ctx.lineWidth = 2;
  ctx.beginPath();
  const gx = Math.round(W * GATE);
  if (open) {
    ctx.moveTo(gx, H * 0.08);
    ctx.lineTo(gx, H * 0.36);
    ctx.moveTo(gx, H * 0.64);
    ctx.lineTo(gx, H * 0.92);
  } else {
    ctx.moveTo(gx, H * 0.08);
    ctx.lineTo(gx, H * 0.92);
  }
  ctx.stroke();

  // The check line.
  ctx.lineWidth = 1;
  ctx.strokeStyle = ink(0.3);
  ctx.setLineDash([3, 4]);
  ctx.beginPath();
  ctx.moveTo(Math.round(W * CHECK) + 0.5, H * 0.08);
  ctx.lineTo(Math.round(W * CHECK) + 0.5, H * 0.92);
  ctx.stroke();
  ctx.setLineDash([]);

  // The pipeline.
  ctx.strokeStyle = ink(0.28);
  const bw = COLS * 11 + 8;
  const bh = ROWS * 11 + 8;
  ctx.strokeRect(Math.round(W * COLLECT) + 0.5, H - bh - 2.5, bw, bh);

  for (const p of s.ps) {
    if (p.a <= 0) continue;
    const flash = p.stage === 2 ? Math.max(0, 1 - (s.t - p.ck) / 0.25) : 0;
    const sz = px * (1 + 0.7 * flash);
    const x = Math.round(p.x - sz / 2);
    const y = Math.round(p.y - sz / 2);
    ctx.globalAlpha = Math.max(0, Math.min(1, p.a));
    if (p.stage < 2) {
      ctx.fillStyle = GRAPHITE;
      ctx.fillRect(x, y, sz, sz);
    } else if (p.fate === 0) {
      ctx.fillStyle = PENCIL;
      ctx.fillRect(x, y, sz, sz);
    } else if (p.fate === 1) {
      ctx.strokeStyle = GRAPHITE;
      ctx.lineWidth = 1.2;
      ctx.strokeRect(x + 0.5, y + 0.5, sz - 1, sz - 1);
    } else {
      ctx.fillStyle = CUT;
      ctx.fillRect(x, y, sz, sz);
    }
  }
  ctx.globalAlpha = 1;
}

export function ProcessFlow() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const labels = useRef<(HTMLSpanElement | null)[]>([]);
  const [paused, setPaused] = useState(false);
  /** False in server HTML and under reduced motion: nothing moves, so no pause control. */
  const [motion, setMotion] = useState(false);
  /**
   * Read inside the effect without adding `paused` to its deps: the simulation
   * lives in the effect's closure, so re-running it on every toggle would
   * restart the stream. The toggle sets this ref and calls the effect's own
   * `sync` through `syncRef`.
   */
  const pausedRef = useRef(false);
  const syncRef = useRef<() => void>(() => {});

  const toggle = () => {
    const next = !pausedRef.current;
    pausedRef.current = next;
    setPaused(next);
    syncRef.current();
  };

  useEffect(() => {
    const cv = canvas.current;
    const ctx = cv?.getContext("2d");
    if (!cv || !ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let sim = makeSim(1, 1);
    let dpr = 1;

    /** Size to the box and start from a stream already in flight, never an empty frame. */
    const setup = () => {
      const r = cv.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      dpr = Math.min(devicePixelRatio || 1, 2);
      cv.width = Math.round(r.width * dpr);
      cv.height = Math.round(r.height * dpr);
      sim = makeSim(r.width, r.height);
      for (let i = 0; i < 8 * 60; i++) step(sim, STEP);
      draw(ctx, sim, dpr);
    };
    setup();

    let resizeTimer: ReturnType<typeof setTimeout> | undefined;
    const onResize = () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(setup, 150);
    };
    addEventListener("resize", onResize, { passive: true });

    // Reduced motion: the settled frame stays, and nothing runs.
    if (reduced) {
      return () => {
        removeEventListener("resize", onResize);
        clearTimeout(resizeTimer);
      };
    }
    setMotion(true);

    let raf = 0;
    let last = 0;
    let acc = 0;
    let visible = false;
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      acc += last ? Math.min(0.1, (now - last) / 1000) : 0;
      last = now;
      while (acc >= STEP) {
        step(sim, STEP);
        acc -= STEP;
      }
      draw(ctx, sim, dpr);
      light(sim, labels.current);
    };
    const sync = () => {
      const go = visible && !document.hidden && !pausedRef.current;
      if (go && !raf) {
        last = 0;
        raf = requestAnimationFrame(frame);
      } else if (!go && raf) {
        cancelAnimationFrame(raf);
        raf = 0;
      }
    };
    syncRef.current = sync;
    const io = new IntersectionObserver(
      (entries) => {
        // Several entries can be queued; the last one is the current state.
        visible = entries[entries.length - 1].isIntersecting;
        sync();
      },
      { threshold: 0.1 },
    );
    io.observe(cv);
    document.addEventListener("visibilitychange", sync);

    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      document.removeEventListener("visibilitychange", sync);
      removeEventListener("resize", onResize);
      clearTimeout(resizeTimer);
      syncRef.current = () => {};
    };
  }, []);

  return (
    <figure style={{ margin: 0 }}>
      <div aria-hidden="true">
        <canvas
          ref={canvas}
          style={{ display: "block", width: "100%", height: "clamp(150px, 18vw, 210px)" }}
        />
        <div style={{ position: "relative", height: 30, borderTop: `1px solid ${ink(0.12)}` }}>
          {LABELS.map((l, i) => (
            <span
              key={l.n}
              ref={(el) => {
                labels.current[i] = el;
              }}
              className="flow-label"
              style={{
                position: "absolute",
                top: 8,
                left: `${l.x * 100}%`,
                transform: "translateX(-50%)",
                fontFamily: "var(--font-sans)",
                fontSize: "var(--text-micro)",
                fontWeight: 600,
                whiteSpace: "nowrap",
              }}
            >
              <span className="flow-label-n" style={{ marginRight: 6 }}>
                {l.n}
              </span>
              {l.text}
            </span>
          ))}
        </div>
      </div>
      <figcaption
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "4px 16px",
          margin: "6px 0 0",
          fontFamily: "var(--font-sans)",
          fontSize: "var(--text-micro)",
          lineHeight: 1.45,
          color: "var(--color-graphite)",
        }}
      >
        <span>
          <span style={{ fontWeight: 650 }}>Illustrative.</span> Each pixel stands in for a source:
          blue held up, grey stayed inferred, red was cut.
        </span>
        {motion ? (
          <button
            type="button"
            className="btn btn-quiet"
            onClick={toggle}
            style={{ fontSize: "var(--text-note)", fontWeight: 550, color: INK }}
          >
            {paused ? "Play the flow" : "Pause the flow"}
          </button>
        ) : null}
      </figcaption>
    </figure>
  );
}
