import { useEffect, useRef, useState, type RefObject } from "react";

import { ACCENT } from "@/lib/tokens";

const RUN_DURATION_MS = 8200;

export type RunStats = { probed: number; hits: number; dead: number; progress: number };

type Node = { x: number; y: number; state: number };
type Agent = { at: number; to: number; p: number; speed: number };

/**
 * A bounded canvas territory-probe: the same visual grammar the product
 * page's source graph already uses (probed / hit / dead-end squares,
 * travelling agent cursors) but running to completion in `RUN_DURATION_MS`
 * instead of looping forever, and settling instantly under
 * `prefers-reduced-motion` per this repo's established convention.
 */
export function useRunTerritory(
  canvas: RefObject<HTMLCanvasElement | null>,
  active: boolean,
  targetHits: number,
  onDone: () => void,
): RunStats {
  const [stats, setStats] = useState<RunStats>({ probed: 0, hits: 0, dead: 0, progress: 0 });
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    if (!active) return;
    const cv = canvas.current;
    if (!cv) return;
    const ctx = cv.getContext("2d");
    if (!ctx) return;

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const N = 140;
    const AGENTS = 5;
    const PAD = 24;

    const nodes: Node[] = Array.from({ length: N }, () => ({ x: Math.random(), y: Math.random(), state: 0 }));
    const adj: number[][] = nodes.map(() => []);
    const edges: [number, number][] = [];
    const addEdge = (i: number, j: number) => {
      if (i !== j && !adj[i]?.includes(j)) {
        adj[i]?.push(j);
        adj[j]?.push(i);
        edges.push([i, j]);
      }
    };
    for (let i = 0; i < N; i++) {
      const ni = nodes[i];
      if (!ni) continue;
      const dists = nodes
        .map((n, j) => ({ j, d: (n.x - ni.x) ** 2 + (n.y - ni.y) ** 2 }))
        .filter((o) => o.j !== i)
        .sort((a, b) => a.d - b.d);
      const k = 2 + (Math.random() < 0.3 ? 1 : 0);
      for (let m = 0; m < k; m++) {
        const d = dists[m];
        if (d) addEdge(i, d.j);
      }
    }

    const start = Math.floor(Math.random() * N);
    const startNode = nodes[start];
    if (startNode) startNode.state = 1;
    const agents: Agent[] = Array.from({ length: AGENTS }, (_, a) => ({
      at: start,
      to: (adj[start] ?? [start])[a % (adj[start]?.length || 1)] ?? start,
      p: Math.random(),
      speed: 0.02 + Math.random() * 0.014,
    }));

    let probed = 1;
    let hits = 0;
    let dead = 0;
    const targetProbed = Math.round(N * 0.9);
    const hitRatio = Math.min(0.85, targetHits / targetProbed);

    let W = 0;
    let H = 0;
    let dpr = 1;
    const resize = () => {
      dpr = Math.min(devicePixelRatio || 1, 2);
      const r = cv.getBoundingClientRect();
      W = r.width;
      H = r.height;
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
    };
    resize();
    const px = (n: { x: number }) => PAD + n.x * (W - PAD * 2);
    const py = (n: { y: number }) => PAD + n.y * (H - PAD * 2);

    const draw = () => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.lineWidth = 1;
      for (const [i, j] of edges) {
        const a = nodes[i];
        const b = nodes[j];
        if (!a || !b) continue;
        ctx.strokeStyle = a.state && b.state ? "rgba(243,242,242,0.16)" : "rgba(243,242,242,0.05)";
        ctx.beginPath();
        ctx.moveTo(px(a), py(a));
        ctx.lineTo(px(b), py(b));
        ctx.stroke();
      }
      for (const n of nodes) {
        const x = px(n);
        const y = py(n);
        if (n.state === 2) {
          ctx.fillStyle = ACCENT;
          ctx.fillRect(x - 3.5, y - 3.5, 7, 7);
        } else if (n.state === 1) {
          ctx.fillStyle = "#f3f2f2";
          ctx.fillRect(x - 2.5, y - 2.5, 5, 5);
        } else if (n.state === 3) {
          ctx.strokeStyle = "rgba(243,242,242,0.4)";
          ctx.beginPath();
          ctx.moveTo(x - 3, y - 3);
          ctx.lineTo(x + 3, y + 3);
          ctx.moveTo(x + 3, y - 3);
          ctx.lineTo(x - 3, y + 3);
          ctx.stroke();
        } else {
          ctx.strokeStyle = "rgba(243,242,242,0.22)";
          ctx.strokeRect(x - 2.5, y - 2.5, 5, 5);
        }
      }
      for (const ag of agents) {
        const a = nodes[ag.at];
        const b = nodes[ag.to];
        if (!a || !b) continue;
        const x = px(a) + (px(b) - px(a)) * ag.p;
        const y = py(a) + (py(b) - py(a)) * ag.p;
        ctx.strokeStyle = ACCENT;
        ctx.lineWidth = 2;
        ctx.strokeRect(x - 5, y - 5, 10, 10);
        ctx.fillStyle = ACCENT;
        ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
        ctx.lineWidth = 1;
      }
    };

    const settle = () => {
      const order = [start];
      for (let head = 0; head < order.length && probed < targetProbed; head++) {
        for (const j of adj[order[head] as number] ?? []) {
          const n = nodes[j];
          if (!n || n.state !== 0) continue;
          probed++;
          if (Math.random() < hitRatio) {
            n.state = 2;
            hits++;
          } else if (Math.random() < 0.12) {
            n.state = 3;
            dead++;
          } else {
            n.state = 1;
          }
          order.push(j);
          if (probed >= targetProbed) break;
        }
      }
      agents.forEach((ag, a) => {
        const at = order[Math.max(0, order.length - 1 - a)] ?? start;
        ag.at = at;
        ag.to = (adj[at] ?? [at])[0] ?? at;
        ag.p = 0;
      });
    };

    if (reduced) {
      settle();
      setStats({ probed, hits, dead, progress: 1 });
      draw();
      doneRef.current();
      return;
    }

    const onResize = () => {
      resize();
      draw();
    };
    addEventListener("resize", onResize, { passive: true });

    let raf = 0;
    let finished = false;
    const startedAt = performance.now();
    const step = () => {
      raf = requestAnimationFrame(step);
      if (!W || finished) return;
      const elapsed = performance.now() - startedAt;
      const progress = Math.min(1, elapsed / RUN_DURATION_MS);

      for (const ag of agents) {
        ag.p += ag.speed;
        if (ag.p >= 1) {
          const arrived = ag.to;
          const n = nodes[arrived];
          if (n && n.state === 0 && probed < targetProbed) {
            probed++;
            if (Math.random() < hitRatio) {
              n.state = 2;
              hits++;
            } else if (Math.random() < 0.12) {
              n.state = 3;
              dead++;
            } else {
              n.state = 1;
            }
          }
          const opts = (adj[arrived] ?? []).filter((j) => nodes[j]?.state === 0);
          ag.to = opts.length
            ? (opts[Math.floor(Math.random() * opts.length)] as number)
            : ((adj[arrived] ?? [arrived])[Math.floor(Math.random() * (adj[arrived]?.length || 1))] as number);
          ag.at = arrived;
          ag.p = 0;
        }
      }

      draw();
      setStats({ probed, hits, dead, progress });

      if (progress >= 1 && !finished) {
        finished = true;
        cancelAnimationFrame(raf);
        setStats({ probed, hits, dead, progress: 1 });
        doneRef.current();
      }
    };
    raf = requestAnimationFrame(step);

    return () => {
      cancelAnimationFrame(raf);
      removeEventListener("resize", onResize);
    };
  }, [active, canvas, targetHits]);

  return stats;
}
