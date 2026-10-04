"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";

import { BG, CUT, INK, PENCIL, accent, cut, ink } from "@/lib/tokens";

/** Node states, in the order a source moves through them. */
const UNKNOWN = 0;
const PROBED = 1;
const HIT = 2;
const DEAD = 3;

const N = 130;
const AGENT_COUNT = 6;
const HIT_ODDS = 0.3;
const DEAD_ODDS = 0.14;
/** A run ends once this share of the territory is probed. */
const EXHAUSTED = N * 0.92;
/** Fixed, so the server and the browser build the same graph and the same settled counts. */
const SEED = 20260928;

/** Canvas padding, in CSS px. */
const PAD = 22;
/** How long the settled frame holds when the graph first comes into view, and after each run. */
const FIRST_HOLD_MS = 1800;
const END_HOLD_MS = 1400;
/** A run that finds nothing new for this long has stalled: it ends and starts over. */
const STALL_MS = 6000;
const STATS_MS = 400;

type Stats = { probed: number; hits: number; dead: number };
type Agent = { at: number; to: number; p: number; speed: number };

type Graph = {
  x: number[];
  y: number[];
  edges: [number, number][];
  adj: number[][];
  /** Edge index by `i * N + j`, both orders. */
  edgeAt: Map<number, number>;
  start: number;
};

/** A traversal frozen at a moment: what each node is, which edges were walked, where the agents stand. */
type Frame = {
  state: Uint8Array;
  walked: Uint8Array;
  agents: { at: number; to: number }[];
  stats: Stats;
};

/** mulberry32: a small seeded generator. Integer maths only, so every engine agrees. */
function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Probe a source: 30% name the right person, 14% of the rest are dead ends. */
function roll(rand: () => number): number {
  if (rand() < HIT_ODDS) return HIT;
  if (rand() < DEAD_ODDS) return DEAD;
  return PROBED;
}

function buildGraph(rand: () => number): Graph {
  const x: number[] = [];
  const y: number[] = [];
  // Best-candidate sampling: sources spread across the territory without clumps.
  for (let i = 0; i < N; i++) {
    let bx = 0;
    let by = 0;
    let best = -1;
    for (let c = 0; c < 6; c++) {
      const cx = rand();
      const cy = rand();
      let d = Infinity;
      for (let j = 0; j < i; j++) {
        const dx = x[j] - cx;
        const dy = y[j] - cy;
        d = Math.min(d, dx * dx + dy * dy);
      }
      if (d > best) {
        best = d;
        bx = cx;
        by = cy;
      }
    }
    x.push(bx);
    y.push(by);
  }

  const edges: [number, number][] = [];
  const adj: number[][] = Array.from({ length: N }, () => []);
  const edgeAt = new Map<number, number>();
  const addEdge = (i: number, j: number) => {
    if (i === j || edgeAt.has(i * N + j)) return;
    edgeAt.set(i * N + j, edges.length);
    edgeAt.set(j * N + i, edges.length);
    edges.push([i, j]);
    adj[i].push(j);
    adj[j].push(i);
  };
  // Plain products, not `**`: every engine rounds them identically, so the
  // server and the browser sort neighbours the same way.
  const d2 = (i: number, j: number) => (x[i] - x[j]) * (x[i] - x[j]) + (y[i] - y[j]) * (y[i] - y[j]);

  // Each source links to its two or three nearest neighbours.
  for (let i = 0; i < N; i++) {
    const near = Array.from({ length: N }, (_, j) => j)
      .filter((j) => j !== i)
      .sort((a, b) => d2(i, a) - d2(i, b));
    const k = 2 + (rand() < 0.25 ? 1 : 0);
    for (let m = 0; m < k; m++) addEdge(i, near[m]);
  }

  // One connected component, so no agent is ever stranded: union-find, then
  // bridge the nearest cross-component pair until a single root remains.
  const parent = Array.from({ length: N }, (_, i) => i);
  const find = (v: number): number => (parent[v] === v ? v : (parent[v] = find(parent[v])));
  for (const [i, j] of edges) parent[find(i)] = find(j);
  for (;;) {
    const rootA = find(0);
    let bridge: { i: number; j: number; d: number } | null = null;
    for (let i = 0; i < N; i++) {
      if (find(i) !== rootA) continue;
      for (let j = 0; j < N; j++) {
        if (find(j) === rootA) continue;
        const d = d2(i, j);
        if (!bridge || d < bridge.d) bridge = { i, j, d };
      }
    }
    if (!bridge) break;
    addEdge(bridge.i, bridge.j);
    parent[find(bridge.i)] = find(bridge.j);
  }

  // The crawl starts from the source nearest the middle, so it spreads outward.
  const fromMiddle = (i: number) => (x[i] - 0.5) * (x[i] - 0.5) + (y[i] - 0.5) * (y[i] - 0.5);
  let start = 0;
  for (let i = 1; i < N; i++) if (fromMiddle(i) < fromMiddle(start)) start = i;

  return { x, y, edges, adj, edgeAt, start };
}

/**
 * Run the traversal to its settled state in one pass, without animating: the
 * frontier spreads outward from the start and every source it reaches is
 * probed on the agents' own odds, until the territory is as exhausted as a
 * live run gets before it starts over. The agents are parked on the last
 * sources reached, a stopped frontier. This is the first frame everyone sees,
 * the frame reduced motion keeps, and where the server-rendered counts come from.
 */
function settle(g: Graph, rand: () => number): Frame {
  const state = new Uint8Array(N);
  const walked = new Uint8Array(g.edges.length);
  state[g.start] = PROBED;
  const stats: Stats = { probed: 1, hits: 0, dead: 0 };
  const order = [g.start];

  expand: for (let head = 0; head < order.length; head++) {
    const from = order[head];
    for (const j of g.adj[from]) {
      if (state[j] !== UNKNOWN) continue;
      const s = roll(rand);
      state[j] = s;
      stats.probed++;
      if (s === HIT) stats.hits++;
      else if (s === DEAD) stats.dead++;
      walked[g.edgeAt.get(from * N + j) ?? 0] = 1;
      order.push(j);
      if (stats.probed > EXHAUSTED) break expand;
    }
  }

  const agents = Array.from({ length: AGENT_COUNT }, (_, a) => {
    const at = order[Math.max(0, order.length - 1 - a)];
    const onward = g.adj[at].find((j) => state[j] === UNKNOWN) ?? g.adj[at][0];
    return { at, to: onward };
  });

  return { state, walked, agents, stats };
}

let MODEL: { graph: Graph; settled: Frame } | null = null;

/** Built once per module, identically on the server and in the browser. */
function model() {
  if (!MODEL) {
    const rand = seeded(SEED);
    const graph = buildGraph(rand);
    MODEL = { graph, settled: settle(graph, rand) };
  }
  return MODEL;
}

/**
 * The source-intelligence graph: 130 sources as nodes, linked to their nearest
 * neighbours, with six agents crawling outward from one start node. Reaching a
 * source probes it: some name the right person (a hit), some are dead ends,
 * the rest are simply probed. Agents prefer unvisited neighbours, so the
 * frontier spreads rather than thrashing; once the territory is nearly
 * exhausted, or the crawl stalls, it holds and starts over.
 *
 * First paint is the settled traversal, in the canvas and in the counts, so
 * nothing reads zero. The loop pauses offscreen and in a hidden tab, steps by
 * elapsed time rather than by frame, and reduced motion keeps the settled frame.
 */
function useSourceGraph(canvas: RefObject<HTMLCanvasElement | null>) {
  const [stats, setStats] = useState<Stats>(() => model().settled.stats);
  const [paused, setPaused] = useState(false);
  /** False under reduced motion: nothing loops, so no pause control to show. */
  const [motion, setMotion] = useState(false);
  /**
   * Read inside the effect below without adding `paused` to its deps: the
   * effect keeps the whole simulation (state, walked, agents, phase) in local
   * closure variables, not React state, so re-running it on every pause
   * toggle would rebuild the graph from the settled frame and lose the walk
   * in progress. `toggle` sets this ref and calls the effect's own `sync`
   * (via `syncRef`) directly.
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
    if (!cv) return;
    const ctx = cv.getContext("2d");
    if (!ctx) return;

    const { graph, settled } = model();
    const { x: gx, y: gy, edges, adj, edgeAt, start } = graph;
    const edgeOf = (i: number, j: number) => edgeAt.get(i * N + j) ?? 0;

    // Mutable simulation state, starting from the settled frame.
    const state = Uint8Array.from(settled.state);
    const walked = Uint8Array.from(settled.walked);
    const pulse = new Float32Array(N);
    const speed = () => 0.006 + Math.random() * 0.007;
    const agents: Agent[] = settled.agents.map((a) => ({ ...a, p: 0, speed: speed() }));
    let { probed, hits, dead } = settled.stats;

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

    let W = 0;
    let H = 0;
    let dpr = 1;
    /** Glyph scale: 130 sources on a phone-width canvas need smaller marks to stay legible. */
    let sc = 1;
    const resize = () => {
      dpr = Math.min(devicePixelRatio || 1, 2);
      const r = cv.getBoundingClientRect();
      W = r.width;
      H = r.height;
      sc = Math.max(0.72, Math.min(1, W / 640));
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
    };

    const px = (i: number) => PAD + gx[i] * (W - PAD * 2);
    const py = (i: number) => PAD + gy[i] * (H - PAD * 2);
    const TAU = Math.PI * 2;

    /** Paint one frame: edges, the walked path, probe rings, sources, agents. */
    const draw = () => {
      if (W === 0 || H === 0) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.lineCap = "round";

      ctx.lineWidth = 1;
      ctx.strokeStyle = ink(0.07);
      ctx.beginPath();
      edges.forEach(([i, j], e) => {
        if (walked[e]) return;
        ctx.moveTo(px(i), py(i));
        ctx.lineTo(px(j), py(j));
      });
      ctx.stroke();

      // The path taken, including the stretch each agent is walking now.
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = ink(0.5);
      ctx.beginPath();
      edges.forEach(([i, j], e) => {
        if (!walked[e]) return;
        ctx.moveTo(px(i), py(i));
        ctx.lineTo(px(j), py(j));
      });
      for (const ag of agents) {
        if (ag.p <= 0 || walked[edgeOf(ag.at, ag.to)]) continue;
        ctx.moveTo(px(ag.at), py(ag.at));
        ctx.lineTo(px(ag.at) + (px(ag.to) - px(ag.at)) * ag.p, py(ag.at) + (py(ag.to) - py(ag.at)) * ag.p);
      }
      ctx.stroke();

      // A ring widening out of a source as it resolves.
      ctx.lineWidth = 1.2;
      for (let i = 0; i < N; i++) {
        const t = pulse[i];
        if (t <= 0) continue;
        const s = state[i];
        ctx.strokeStyle = s === HIT ? accent(0.55 * t) : s === DEAD ? cut(0.5 * t) : ink(0.35 * t);
        ctx.beginPath();
        ctx.arc(px(i), py(i), (4 + (1 - t) * 13) * sc, 0, TAU);
        ctx.stroke();
      }

      // Unvisited: a small hollow ring in ink at half strength (3.3:1 on the
      // sheet), lighter than a probed source and hollow where it is solid.
      ctx.lineWidth = 1.2;
      ctx.strokeStyle = ink(0.5);
      ctx.beginPath();
      for (let i = 0; i < N; i++) {
        if (state[i] !== UNKNOWN) continue;
        ctx.moveTo(px(i) + 2.8 * sc, py(i));
        ctx.arc(px(i), py(i), 2.8 * sc, 0, TAU);
      }
      ctx.stroke();

      // Probed: ink.
      ctx.fillStyle = INK;
      ctx.beginPath();
      for (let i = 0; i < N; i++) {
        if (state[i] !== PROBED) continue;
        ctx.moveTo(px(i) + 2.4 * sc, py(i));
        ctx.arc(px(i), py(i), 2.4 * sc, 0, TAU);
      }
      ctx.fill();

      // A hit, the right person named: the pencil.
      ctx.fillStyle = PENCIL;
      ctx.beginPath();
      for (let i = 0; i < N; i++) {
        if (state[i] !== HIT) continue;
        ctx.moveTo(px(i) + 4 * sc, py(i));
        ctx.arc(px(i), py(i), 4 * sc, 0, TAU);
      }
      ctx.fill();

      // A dead end: a small red cut.
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = CUT;
      ctx.beginPath();
      for (let i = 0; i < N; i++) {
        if (state[i] !== DEAD) continue;
        const cx = px(i);
        const cy = py(i);
        const a = 3 * sc;
        ctx.moveTo(cx - a, cy - a);
        ctx.lineTo(cx + a, cy + a);
        ctx.moveTo(cx + a, cy - a);
        ctx.lineTo(cx - a, cy + a);
      }
      ctx.stroke();

      // Agents: ink rings on paper, a point at the centre.
      for (const ag of agents) {
        const ax = px(ag.at) + (px(ag.to) - px(ag.at)) * ag.p;
        const ay = py(ag.at) + (py(ag.to) - py(ag.at)) * ag.p;
        ctx.beginPath();
        ctx.arc(ax, ay, 6.5 * sc, 0, TAU);
        ctx.fillStyle = BG;
        ctx.fill();
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = INK;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(ax, ay, 1.6 * sc, 0, TAU);
        ctx.fillStyle = INK;
        ctx.fill();
      }
    };

    resize();
    draw();

    // Debounced: the backing store is resized and repainted once the window settles.
    let resizeTimer: ReturnType<typeof setTimeout> | undefined;
    const onResize = () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        resize();
        draw();
      }, 150);
    };
    addEventListener("resize", onResize, { passive: true });

    // Reduced motion: no loop of any kind. The settled frame stays.
    if (reduced) {
      return () => {
        removeEventListener("resize", onResize);
        clearTimeout(resizeTimer);
      };
    }
    setMotion(true);

    let phase: "hold" | "run" = "hold";
    let holdUntil = -1;
    let lastGain = 0;
    let lastStats = 0;
    let last = 0;
    let resumed = true;
    let visible = false;
    let raf = 0;

    const pushStats = () =>
      setStats((p) =>
        p.probed === probed && p.hits === hits && p.dead === dead ? p : { probed, hits, dead },
      );

    const reset = (now: number) => {
      state.fill(UNKNOWN);
      walked.fill(0);
      pulse.fill(0);
      state[start] = PROBED;
      probed = 1;
      hits = 0;
      dead = 0;
      for (const ag of agents) {
        ag.at = start;
        ag.to = adj[start][Math.floor(Math.random() * adj[start].length)];
        ag.p = 0;
        ag.speed = speed();
      }
      lastGain = now;
      pushStats();
    };

    const advance = (dt: number, now: number) => {
      for (const ag of agents) {
        ag.p += ag.speed * dt;
        if (ag.p < 1) continue;
        const arrived = ag.to;
        walked[edgeOf(ag.at, arrived)] = 1;
        if (state[arrived] === UNKNOWN) {
          const s = roll(Math.random);
          state[arrived] = s;
          probed++;
          if (s === HIT) hits++;
          else if (s === DEAD) dead++;
          pulse[arrived] = 1;
          lastGain = now;
        }
        // Unvisited first; failing that, anywhere but a recorded dead end.
        const around = adj[arrived];
        const fresh = around.filter((j) => state[j] === UNKNOWN);
        const open = fresh.length ? fresh : around.filter((j) => state[j] !== DEAD);
        const pool = open.length ? open : around;
        ag.to = pool[Math.floor(Math.random() * pool.length)];
        ag.at = arrived;
        ag.p = 0;
      }
    };

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      // Step by elapsed time, normalised to 60fps, so a 120Hz screen is not twice as fast.
      const dt = last ? Math.min(3, (now - last) / (1000 / 60)) : 1;
      last = now;
      if (resumed) {
        resumed = false;
        lastGain = now;
        if (holdUntil >= 0) holdUntil = Math.max(holdUntil, now + 600);
      }

      if (phase === "hold") {
        if (holdUntil < 0) holdUntil = now + FIRST_HOLD_MS;
        if (now >= holdUntil) {
          reset(now);
          phase = "run";
        }
      } else {
        advance(dt, now);
        if (probed > EXHAUSTED || now - lastGain > STALL_MS) {
          phase = "hold";
          holdUntil = now + END_HOLD_MS;
        }
      }

      for (let i = 0; i < N; i++) if (pulse[i] > 0) pulse[i] = Math.max(0, pulse[i] - 0.035 * dt);
      if (now - lastStats > STATS_MS) {
        lastStats = now;
        pushStats();
      }
      draw();
    };

    const sync = () => {
      const go = visible && !document.hidden && !pausedRef.current;
      if (go && !raf) {
        last = 0;
        resumed = true;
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
      { threshold: 0.05 },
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
  }, [canvas]);

  return { stats, paused, toggle, motion };
}

/* ── the sheet around it ────────────────────────────────────────────────── */

const SANS = "var(--font-sans)";

/** The legend draws each glyph exactly as the canvas does, from the same tokens. */
const LEGEND: { label: string; glyph: ReactNode }[] = [
  {
    label: "Agent",
    glyph: (
      <>
        <circle cx={7} cy={7} r={5.2} fill={BG} stroke={INK} strokeWidth={1.5} />
        <circle cx={7} cy={7} r={1.4} fill={INK} />
      </>
    ),
  },
  { label: "Hit", glyph: <circle cx={7} cy={7} r={4} fill={PENCIL} /> },
  { label: "Probed", glyph: <circle cx={7} cy={7} r={2.4} fill={INK} /> },
  {
    label: "Dead end",
    glyph: <path d="M4 4L10 10M10 4L4 10" stroke={CUT} strokeWidth={1.6} strokeLinecap="round" fill="none" />,
  },
  {
    label: "Unvisited",
    glyph: <circle cx={7} cy={7} r={2.8} fill="none" stroke={ink(0.5)} strokeWidth={1.2} />,
  },
  {
    label: "Path taken",
    glyph: <path d="M1 7H13" stroke={ink(0.5)} strokeWidth={1.4} strokeLinecap="round" />,
  },
];

const FIGURE: CSSProperties = {
  display: "inline-block",
  minWidth: "3ch",
  fontFamily: "var(--font-serif)",
  fontSize: 22,
  fontWeight: 500,
  lineHeight: 1.1,
  letterSpacing: "-0.01em",
  fontVariantNumeric: "tabular-nums",
  color: "var(--color-text)",
  margin: 0,
};

const COUNT_LABEL: CSSProperties = {
  fontFamily: SANS,
  fontSize: "var(--text-note)",
  lineHeight: 1.3,
  color: "var(--color-ink-2)",
};

/**
 * The source graph as a sheet: the legend over the canvas and a ledger of
 * counts beneath it. It has no ground of its own: the caller sets it on the
 * layout board (`className="board"`), as the product page does.
 *
 * Export name and zero props are a contract: another route reuses this.
 */
export function ProductSourceGraph() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { stats, paused, toggle, motion } = useSourceGraph(canvas);
  const { probed, hits, dead } = stats;

  const counts: { label: string; value: number }[] = [
    { label: "Agents", value: AGENT_COUNT },
    { label: "Sources probed", value: probed },
    { label: "Hits", value: hits },
    { label: "Dead ends mapped", value: dead },
  ];

  return (
    <div className="sheet">
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: "12px 32px",
          padding: "16px clamp(14px, 2.2vw, 24px) 14px",
          borderBottom: "1px solid var(--color-hairline)",
        }}
      >
        <div style={{ minWidth: 0 }}>
          <p
            style={{
              margin: 0,
              fontFamily: SANS,
              fontSize: "var(--text-ui)",
              fontWeight: 650,
              lineHeight: 1.3,
              color: "var(--color-text)",
            }}
          >
            Source intelligence graph
          </p>
          <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "2px 16px", marginTop: 2 }}>
            <p
              style={{
                margin: 0,
                fontFamily: SANS,
                fontSize: "var(--text-micro)",
                lineHeight: 1.4,
                color: "var(--color-graphite)",
              }}
            >
              Illustrative. A simulated traversal.
            </p>
            {motion ? (
              <button
                type="button"
                className="btn btn-quiet"
                onClick={toggle}
                style={{ fontSize: "var(--text-note)", fontWeight: 550 }}
              >
                {paused ? "Play the graph" : "Pause the graph"}
              </button>
            ) : null}
          </div>
        </div>
        <ul
          aria-label="Legend"
          style={{
            listStyle: "none",
            margin: 0,
            padding: 0,
            display: "flex",
            flexWrap: "wrap",
            gap: "6px 18px",
          }}
        >
          {LEGEND.map((l) => (
            <li
              key={l.label}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 7,
                fontFamily: SANS,
                fontSize: 13,
                lineHeight: 1.3,
                color: "var(--color-ink-2)",
              }}
            >
              <svg width={14} height={14} viewBox="0 0 14 14" aria-hidden="true" style={{ flex: "none" }}>
                {l.glyph}
              </svg>
              {l.label}
            </li>
          ))}
        </ul>
      </div>

      <canvas
        ref={canvas}
        role="img"
        aria-label="A simulated graph of 130 sources. Six agents spread outward from one start node; each source they reach is marked probed, a hit or a dead end."
        style={{ display: "block", width: "100%", height: "clamp(280px, 44vw, 520px)" }}
      />

      <dl
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "baseline",
          gap: "10px clamp(24px, 3.4vw, 44px)",
          margin: 0,
          padding: "14px clamp(14px, 2.2vw, 24px) 16px",
          borderTop: "1px solid var(--color-hairline)",
        }}
      >
        {counts.map((c) => (
          <div key={c.label} style={{ display: "inline-flex", alignItems: "baseline", gap: 10 }}>
            <dt style={COUNT_LABEL}>{c.label}</dt>
            <dd style={FIGURE}>{c.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
