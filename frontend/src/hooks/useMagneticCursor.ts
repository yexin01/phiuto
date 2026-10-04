"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";

export interface UseMagneticCursorOptions {
  radius?: number;
  strength?: number;
  maxDisplacement?: number;
}

export function useMagneticCursor<T extends HTMLElement = HTMLAnchorElement>({
  radius = 60,
  strength = 0.3,
  maxDisplacement = 20,
}: UseMagneticCursorOptions = {}) {
  const ref = useRef<T | null>(null);
  const [offset, setOffset] = useState({ x: 0, y: 0 });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    // Check prefers-reduced-motion
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }

    let rafId: number | null = null;
    let targetX = 0;
    let targetY = 0;
    let currentX = 0;
    let currentY = 0;

    const updatePhysics = () => {
      currentX += (targetX - currentX) * 0.2;
      currentY += (targetY - currentY) * 0.2;

      setOffset({
        x: Math.round(currentX * 100) / 100,
        y: Math.round(currentY * 100) / 100,
      });

      if (Math.abs(targetX - currentX) > 0.05 || Math.abs(targetY - currentY) > 0.05) {
        rafId = requestAnimationFrame(updatePhysics);
      } else {
        rafId = null;
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      const rect = el.getBoundingClientRect();
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;

      const dx = e.clientX - centerX;
      const dy = e.clientY - centerY;
      const dist = Math.hypot(dx, dy);

      if (dist < radius) {
        const factor = (1 - dist / radius) * strength;
        const rawX = dx * factor;
        const rawY = dy * factor;

        // Clamp to prevent layout distortion
        targetX = Math.max(-maxDisplacement, Math.min(maxDisplacement, rawX));
        targetY = Math.max(-maxDisplacement, Math.min(maxDisplacement, rawY));
      } else {
        targetX = 0;
        targetY = 0;
      }

      if (!rafId) {
        rafId = requestAnimationFrame(updatePhysics);
      }
    };

    const handlePointerLeave = () => {
      targetX = 0;
      targetY = 0;
      if (!rafId) {
        rafId = requestAnimationFrame(updatePhysics);
      }
    };

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    el.addEventListener("pointerleave", handlePointerLeave, { passive: true });

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", handlePointerMove);
      el.removeEventListener("pointerleave", handlePointerLeave);
    };
  }, [radius, strength, maxDisplacement]);

  const style: CSSProperties = (offset.x !== 0 || offset.y !== 0)
    ? {
        transform: `translate3d(${offset.x}px, ${offset.y}px, 0)`,
        transition: "transform 0.08s ease-out",
        willChange: "transform",
      }
    : {};

  return { ref, style };
}
