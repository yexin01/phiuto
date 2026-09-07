"use client";

import { useEffect, useRef, useState } from "react";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/** Node states, in the order a source moves through them. */
const UNKNOWN = 0;
const PROBED = 1;
const HIT = 2;
const DEAD = 3;

type Node = { x: number; y: number; state: number; t: number };
type Agent = { at: number; to: number; p: number; speed: number };

type Stats = { probed: number; hits: number; dead: number };

const N = 130;
const AGENT_COUNT = 6;
const PAD = 30;

/**
 * The source-intelligence graph: 130 sources as nodes, linked to their nearest
 * neighbours, with six agents crawling outward from one start node. Reaching a
 * node probes it — 30% become hits, 14% dead ends, the rest merely probed — and
 * agents prefer unvisited neighbours, so the frontier spreads rather than
 * thrashing. Once the territory is nearly exhausted it resets and runs again.
 *
 * Ported from the prototype's `graphMount()`; home and product share the same
 * simulation and differ only in the chrome around it.
 */
function useSourceGraph(canvas: React.RefObject<HTMLCanvasElement | null>) {
  const [stats, setStats] = useState<Stats>({ probed: 1, hits: 0, dead: 0 });

  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;

    const rand = (a: number, b: number) => a + Math.random() * (b - a);
    const nodes: Node[] = [];
    const edges: [number, number][] = [];
    const adj: number[][] = [];

    for (let i = 0; i < N; i++) {
      nodes.push({ x: Math.random(), y: Math.random(), state: UNKNOWN, t: 0 });
      adj.push([]);
    }
    const addEdge = (i: number, j: number) => {
      if (i !== j && !adj[i].includes(j)) {
        adj[i].push(j);
        adj[j].push(i);
        edges.push([i, j]);
      }
    };
    for (let i = 0; i < N; i++) {
      const dists = nodes
        .map((n, j) => ({ j, d: (n.x - nodes[i].x) ** 2 + (n.y - nodes[i].y) ** 2 }))
        .filter((o) => o.j !== i)
        .sort((a, b) => a.d - b.d);
      const k = 2 + (Math.random() < 0.25 ? 1 : 0);
      for (let m = 0; m < k; m++) addEdge(i, dists[m].j);
    }

    // One connected component, so no agent can be stranded: union-find, then
    // bridge the nearest cross-component pair until a single root remains.
    {
      const pr = Array.from({ length: N }, (_, i) => i);
      const find = (x: number): number => (pr[x] === x ? x : (pr[x] = find(pr[x])));
      for (const [i, j] of edges) pr[find(i)] = find(j);
      for (;;) {
        const roots = new Set<number>();
        for (let i = 0; i < N; i++) roots.add(find(i));
        if (roots.size === 1) break;
        const [rootA] = roots;
        let best: { i: number; j: number; d: number } | null = null;
        for (let i = 0; i < N; i++) {
          if (find(i) !== rootA) continue;
          for (let j = 0; j < N; j++) {
            if (find(j) === rootA) continue;
            const d = (nodes[i].x - nodes[j].x) ** 2 + (nodes[i].y - nodes[j].y) ** 2;
            if (!best || d < best.d) best = { i, j, d };
          }
        }
        if (!best) break;
        addEdge(best.i, best.j);
        pr[find(best.i)] = find(best.j);
      }
    }

    const start = Math.floor(Math.random() * N);
    nodes[start].state = PROBED;
    const agents: Agent[] = Array.from({ length: AGENT_COUNT }, (_, a) => ({
      at: start,
      to: adj[start][a % adj[start].length],
      p: Math.random(),
      speed: rand(0.006, 0.013),
    }));

    let probed = 1;
    let hits = 0;
    let dead = 0;
    let statTick = 0;
    let lastProbed = 0;
    let stall = 0;

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

    let visible = false;
    const io = new IntersectionObserver((en) => (visible = en[0].isIntersecting), {
      threshold: 0.05,
    });
    io.observe(cv);

    const ctx = cv.getContext("2d");
    if (!ctx) return;

    let W = 0;
    let H = 0;
    let dpr = 1;
    const resize = () => {
      dpr = Math.min(devicePixelRatio || 1, 2);
      const r = cv.getBoundingClientRect();
      W = r.width;
      H = r.height;
      cv.width = W * dpr;
      cv.height = H * dpr;
    };
    resize();
    addEventListener("resize", resize, { passive: true });

    const px = (n: Node) => PAD + n.x * (W - PAD * 2);
    const py = (n: Node) => PAD + n.y * (H - PAD * 2);

    let raf = 0;
    const step = () => {
      raf = requestAnimationFrame(step);
      if (!visible || W === 0) return;

      for (const ag of agents) {
        ag.p += ag.speed * (reduced ? 0.35 : 1);
        if (ag.p >= 1) {
          const arrived = ag.to;
          const n = nodes[arrived];
          if (n.state === UNKNOWN) {
            probed++;
            if (Math.random() < 0.3) {
              n.state = HIT;
              hits++;
            } else if (Math.random() < 0.14) {
              n.state = DEAD;
              dead++;
            } else {
              n.state = PROBED;
            }
            n.t = 1;
          }
          const opts = adj[arrived].filter((j) => nodes[j].state === UNKNOWN);
          ag.to = opts.length
            ? opts[Math.floor(Math.random() * opts.length)]
            : adj[arrived][Math.floor(Math.random() * adj[arrived].length)];
          ag.at = arrived;
          ag.p = 0;
        }
      }

      statTick++;
      if (statTick % 30 === 0) setStats({ probed, hits, dead });

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.lineWidth = 1;

      for (const [i, j] of edges) {
        const a = nodes[i];
        const b = nodes[j];
        ctx.strokeStyle =
          a.state > UNKNOWN && b.state > UNKNOWN ? "rgba(32,30,29,0.3)" : "rgba(32,30,29,0.1)";
        ctx.beginPath();
        ctx.moveTo(px(a), py(a));
        ctx.lineTo(px(b), py(b));
        ctx.stroke();
      }

      for (const n of nodes) {
        const x = px(n);
        const y = py(n);
        if (n.t > 0) {
          // the probe pulse: a square expanding out of the node as it resolves
          ctx.strokeStyle = `rgba(236,48,19,${0.5 * n.t})`;
          ctx.lineWidth = 1.5;
          const r = 5 + (1 - n.t) * 14;
          ctx.strokeRect(x - r, y - r, r * 2, r * 2);
          n.t = Math.max(0, n.t - 0.03);
          ctx.lineWidth = 1;
        }
        if (n.state === HIT) {
          ctx.fillStyle = ACCENT;
          ctx.fillRect(x - 3.5, y - 3.5, 7, 7);
        } else if (n.state === PROBED) {
          ctx.fillStyle = INK;
          ctx.fillRect(x - 2.5, y - 2.5, 5, 5);
        } else if (n.state === DEAD) {
          ctx.strokeStyle = "rgba(32,30,29,0.55)";
          ctx.beginPath();
          ctx.moveTo(x - 3, y - 3);
          ctx.lineTo(x + 3, y + 3);
          ctx.moveTo(x + 3, y - 3);
          ctx.lineTo(x - 3, y + 3);
          ctx.stroke();
        } else {
          ctx.strokeStyle = "rgba(32,30,29,0.35)";
          ctx.strokeRect(x - 2.5, y - 2.5, 5, 5);
        }
      }

      for (const ag of agents) {
        const a = nodes[ag.at];
        const b = nodes[ag.to];
        const x = px(a) + (px(b) - px(a)) * ag.p;
        const y = py(a) + (py(b) - py(a)) * ag.p;
        ctx.strokeStyle = ACCENT;
        ctx.lineWidth = 2;
        ctx.strokeRect(x - 5, y - 5, 10, 10);
        ctx.fillStyle = ACCENT;
        ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
        ctx.lineWidth = 1;
      }

      if (statTick % 90 === 0) {
        if (probed === lastProbed) stall++;
        lastProbed = probed;
      }
      if (probed > N * 0.92 || stall > 8) {
        stall = 0;
        for (const n of nodes) {
          n.state = UNKNOWN;
          n.t = 0;
        }
        nodes[start].state = PROBED;
        probed = 1;
        hits = 0;
        dead = 0;
        for (const ag of agents) {
          ag.at = start;
          ag.to = adj[start][Math.floor(Math.random() * adj[start].length)];
          ag.p = 0;
        }
      }
    };

    raf = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      removeEventListener("resize", resize);
    };
  }, [canvas]);

  return stats;
}

const CAPS: React.CSSProperties = {
  fontWeight: 800,
  letterSpacing: "0.12em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.55)",
};

/** Compact panel for the home page: one live counter above the canvas. */
export function HomeSourceGraph() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { probed, hits } = useSourceGraph(canvas);

  return (
    <div data-reveal="2" style={{ border: `2px solid ${INK}`, background: "#f7f6f6" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          padding: "10px 16px",
          borderBottom: "1px solid rgba(32,30,29,0.3)",
        }}
      >
        <span style={{ ...CAPS, fontSize: 11.5 }}>Source graph — live</span>
        <span style={{ fontSize: 12.5, fontWeight: 600, color: "rgba(32,30,29,0.65)" }}>
          <span style={{ color: ACCENT, fontWeight: 800 }}>{hits}</span> hits · {probed} probed
        </span>
      </div>
      <canvas
        ref={canvas}
        role="img"
        aria-label={`Live source graph: ${hits} hits across ${probed} probed sources.`}
        style={{ display: "block", width: "100%", height: "min(48vh,400px)" }}
      />
    </div>
  );
}

const LEGEND: { label: string; swatch: React.CSSProperties }[] = [
  { label: "hit", swatch: { background: ACCENT } },
  { label: "probed", swatch: { background: INK } },
  { label: "unknown", swatch: { border: "1px solid rgba(32,30,29,0.45)", boxSizing: "border-box" } },
];

/** Full panel for the product page: legend above, four counters below. */
export function ProductSourceGraph() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { probed, hits, dead } = useSourceGraph(canvas);

  const tiles: { label: string; value: number; accent?: boolean }[] = [
    { label: "Agents", value: AGENT_COUNT },
    { label: "Sources probed", value: probed },
    { label: "Hits", value: hits, accent: true },
    { label: "Dead ends mapped", value: dead },
  ];

  return (
    <div
      data-reveal="3"
      style={{ border: `2px solid ${INK}`, background: "#f7f6f6", position: "relative" }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          flexWrap: "wrap",
          padding: "12px 18px",
          borderBottom: "1px solid rgba(32,30,29,0.3)",
        }}
      >
        <span style={{ ...CAPS, fontSize: 12 }}>Source intelligence graph — live traversal</span>
        <span style={{ display: "inline-flex", gap: 16, flexWrap: "wrap" }}>
          {LEGEND.map((l) => (
            <span
              key={l.label}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                fontSize: 12.5,
                fontWeight: 600,
                color: "rgba(32,30,29,0.65)",
              }}
            >
              <span style={{ width: 9, height: 9, display: "inline-block", ...l.swatch }} />
              {l.label}
            </span>
          ))}
        </span>
      </div>
      <canvas
        ref={canvas}
        role="img"
        aria-label={`Live source graph traversal: ${hits} hits and ${dead} dead ends across ${probed} probed sources.`}
        style={{ display: "block", width: "100%", height: "min(58vh,520px)" }}
      />
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(4,minmax(0,1fr))",
          borderTop: "1px solid rgba(32,30,29,0.3)",
        }}
      >
        {tiles.map((t, i) => (
          <div
            key={t.label}
            style={{
              padding: "12px 18px",
              borderRight: i < tiles.length - 1 ? "1px solid rgba(32,30,29,0.2)" : undefined,
            }}
          >
            <div style={{ ...CAPS, fontSize: 11, letterSpacing: "0.1em", color: "rgba(32,30,29,0.5)" }}>
              {t.label}
            </div>
            <div
              style={{ fontSize: 19, fontWeight: 800, ...(t.accent ? { color: ACCENT } : null) }}
            >
              {t.value}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
