import { useEffect, useRef, useState, type RefObject } from "react";

import { BG, CUT, INK, PENCIL, ink } from "@/lib/tokens";

/** How long a run takes, in run time (paused time does not count). */
export const RUN_DURATION_MS = 8200;

/** Stats reach React at most this often: about 10Hz, not once a frame. */
const STATS_EVERY_MS = 100;

export type RunStats = { probed: number; hits: number; dead: number; progress: number };

type Node = { x: number; y: number; state: number };
type Agent = { at: number; to: number; p: number; speed: number };

/**
 * A bounded canvas territory-probe, painted for the light board: the same
 * grammar as the product page's source graph, run to completion in
 * `RUN_DURATION_MS` of run time.
 *
 *   not yet probed   non-photo outline   (the board's own blue: not in the proof yet)
 *   probed           ink square          (set, simply read)
 *   hit              pencil square       (a signal checked against its source)
 *   dead end         red cross           (nothing there that could be verified)
 *   scout            ink ring
 *
 * The loop pauses while the canvas is offscreen or the tab is hidden, and the
 * clock pauses with it, so a run is never finished out of sight. Under
 * `prefers-reduced-motion` the territory settles at once to its end state.
 * React hears about progress at ~10Hz; the canvas repaints every frame.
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
  /** Repaints the last frame at the current size; survives the run so a finished board redraws on resize. */
  const repaintRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    const onResize = () => repaintRef.current?.();
    addEventListener("resize", onResize, { passive: true });
    return () => removeEventListener("resize", onResize);
  }, []);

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
    const px = (n: { x: number }) => PAD + n.x * (W - PAD * 2);
    const py = (n: { y: number }) => PAD + n.y * (H - PAD * 2);

    const draw = () => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      // The sheet is painted, never assumed from whatever sits behind the canvas.
      ctx.fillStyle = BG;
      ctx.fillRect(0, 0, W, H);

      ctx.lineWidth = 1;
      for (const [i, j] of edges) {
        const a = nodes[i];
        const b = nodes[j];
        if (!a || !b) continue;
        ctx.strokeStyle = a.state && b.state ? ink(0.16) : ink(0.08);
        ctx.beginPath();
        ctx.moveTo(px(a), py(a));
        ctx.lineTo(px(b), py(b));
        ctx.stroke();
      }
      for (const n of nodes) {
        const x = px(n);
        const y = py(n);
        if (n.state === 2) {
          ctx.fillStyle = PENCIL;
          ctx.fillRect(x - 3.5, y - 3.5, 7, 7);
        } else if (n.state === 1) {
          ctx.fillStyle = INK;
          ctx.fillRect(x - 2, y - 2, 4, 4);
        } else if (n.state === 3) {
          ctx.strokeStyle = CUT;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.moveTo(x - 3, y - 3);
          ctx.lineTo(x + 3, y + 3);
          ctx.moveTo(x + 3, y - 3);
          ctx.lineTo(x - 3, y + 3);
          ctx.stroke();
          ctx.lineWidth = 1;
        } else {
          ctx.strokeStyle = ink(0.5);
          ctx.strokeRect(x - 2.5, y - 2.5, 5, 5);
        }
      }
      for (const ag of agents) {
        const a = nodes[ag.at];
        const b = nodes[ag.to];
        if (!a || !b) continue;
        const x = px(a) + (px(b) - px(a)) * ag.p;
        const y = py(a) + (py(b) - py(a)) * ag.p;
        ctx.fillStyle = BG;
        ctx.beginPath();
        ctx.arc(x, y, 6, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 1.8;
        ctx.stroke();
        ctx.fillStyle = INK;
        ctx.beginPath();
        ctx.arc(x, y, 1.8, 0, Math.PI * 2);
        ctx.fill();
        ctx.lineWidth = 1;
      }
    };

    const repaint = () => {
      resize();
      draw();
    };
    repaintRef.current = repaint;
    repaint();

    const probe = (n: Node) => {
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
    };

    const settle = () => {
      const order = [start];
      for (let head = 0; head < order.length && probed < targetProbed; head++) {
        for (const j of adj[order[head] as number] ?? []) {
          const n = nodes[j];
          if (!n || n.state !== 0) continue;
          probe(n);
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
      draw();
      setStats({ probed, hits, dead, progress: 1 });
      doneRef.current();
      return;
    }

    setStats({ probed, hits, dead, progress: 0 });

    let raf = 0;
    let looping = false;
    let finished = false;
    let visible = true;
    let elapsed = 0;
    let last = 0;
    let lastEmit = -Infinity;

    const step = (now: number) => {
      if (finished) return;
      if (!visible || document.hidden) {
        looping = false;
        return;
      }
      // A long gap (a dropped frame, a resumed tab) counts as one frame.
      const dt = Math.max(0, Math.min(64, now - last));
      last = now;
      elapsed += dt;
      const progress = Math.min(1, elapsed / RUN_DURATION_MS);
      const frames = dt / 16.667;

      for (const ag of agents) {
        ag.p += ag.speed * frames;
        if (ag.p >= 1) {
          const arrived = ag.to;
          const n = nodes[arrived];
          if (n && n.state === 0 && probed < targetProbed) probe(n);
          const opts = (adj[arrived] ?? []).filter((j) => nodes[j]?.state === 0);
          ag.to = opts.length
            ? (opts[Math.floor(Math.random() * opts.length)] as number)
            : ((adj[arrived] ?? [arrived])[Math.floor(Math.random() * (adj[arrived]?.length || 1))] as number);
          ag.at = arrived;
          ag.p = 0;
        }
      }

      draw();

      if (progress >= 1) {
        finished = true;
        looping = false;
        setStats({ probed, hits, dead, progress: 1 });
        doneRef.current();
        return;
      }
      if (now - lastEmit >= STATS_EVERY_MS) {
        lastEmit = now;
        setStats({ probed, hits, dead, progress });
      }
      raf = requestAnimationFrame(step);
    };

    const kick = () => {
      if (looping || finished || !visible || document.hidden) return;
      looping = true;
      last = performance.now();
      raf = requestAnimationFrame(step);
    };

    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) visible = e.isIntersecting;
        kick();
      },
      { threshold: 0.15 },
    );
    io.observe(cv);
    const onVisibility = () => kick();
    document.addEventListener("visibilitychange", onVisibility);
    kick();

    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [active, canvas, targetHits]);

  return stats;
}
