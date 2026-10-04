"use client";

import { useRef, useEffect, type ElementType, type ReactNode, type CSSProperties } from "react";
import { ink, AQUA_GREEN, CHROME_WARM } from "@/lib/tokens";

export interface LiquidGlassCardProps {
  children: ReactNode;
  as?: ElementType;
  variant?: "standard" | "elevated" | "hero";
  className?: string;
  style?: CSSProperties;
  enableRefraction?: boolean;
}

export function LiquidGlassCard({
  children,
  as: Component = "div",
  variant = "standard",
  className = "",
  style,
  enableRefraction = true,
}: LiquidGlassCardProps) {
  const cardRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const card = cardRef.current;
    if (!card || !enableRefraction) return;

    // Check prefers-reduced-motion
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let rafId: number | null = null;
    let targetAngle = 135;
    let targetProximity = 0;
    let currentAngle = 135;
    let currentProximity = 0;

    const updateStyles = () => {
      // Smooth interpolation (lerp)
      currentAngle += (targetAngle - currentAngle) * 0.15;
      currentProximity += (targetProximity - currentProximity) * 0.15;

      if (card) {
        card.style.setProperty("--refract-angle", `${currentAngle.toFixed(1)}deg`);
        card.style.setProperty("--refract-intensity", currentProximity.toFixed(2));
      }

      if (Math.abs(targetAngle - currentAngle) > 0.1 || Math.abs(targetProximity - currentProximity) > 0.01) {
        rafId = requestAnimationFrame(updateStyles);
      } else {
        rafId = null;
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      const rect = card.getBoundingClientRect();
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;

      const dx = e.clientX - centerX;
      const dy = e.clientY - centerY;
      const distance = Math.hypot(dx, dy);
      const maxDistance = Math.hypot(rect.width, rect.height) / 1.5;

      // Calculate incidence angle
      const rad = Math.atan2(dy, dx);
      targetAngle = (rad * (180 / Math.PI) + 180) % 360;
      targetProximity = Math.max(0, Math.min(1, 1 - distance / maxDistance));

      if (!rafId) {
        rafId = requestAnimationFrame(updateStyles);
      }
    };

    const handlePointerLeave = () => {
      targetProximity = 0;
      if (!rafId) {
        rafId = requestAnimationFrame(updateStyles);
      }
    };

    card.addEventListener("pointermove", handlePointerMove, { passive: true });
    card.addEventListener("pointerleave", handlePointerLeave, { passive: true });

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      card.removeEventListener("pointermove", handlePointerMove);
      card.removeEventListener("pointerleave", handlePointerLeave);
    };
  }, [enableRefraction]);

  const variantStyles: CSSProperties = {
    standard: {
      background: "rgba(251, 251, 249, 0.75)",
      backdropFilter: "blur(16px) saturate(160%)",
      WebkitBackdropFilter: "blur(16px) saturate(160%)",
      borderRadius: "var(--radius-sm)",
      boxShadow: `0 4px 20px -2px ${ink(0.05)}, 0 1px 3px 0 ${ink(0.03)}`,
    },
    elevated: {
      background: "rgba(251, 251, 249, 0.85)",
      backdropFilter: "blur(24px) saturate(180%)",
      WebkitBackdropFilter: "blur(24px) saturate(180%)",
      borderRadius: "var(--radius-sm)",
      boxShadow: `0 12px 36px -4px ${ink(0.08)}, 0 2px 6px 0 ${ink(0.04)}`,
    },
    hero: {
      background: "rgba(251, 251, 249, 0.90)",
      backdropFilter: "blur(32px) saturate(200%)",
      WebkitBackdropFilter: "blur(32px) saturate(200%)",
      borderRadius: "var(--radius-sm)",
      boxShadow: `0 20px 48px -6px ${ink(0.12)}, 0 4px 12px 0 ${ink(0.06)}`,
    },
  }[variant];

  return (
    <Component
      ref={cardRef}
      className={`liquid-glass-card ${className}`}
      style={{
        position: "relative",
        border: `1px solid ${ink(0.12)}`,
        transition: "transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.25s ease",
        ...variantStyles,
        ...style,
      }}
    >
      {/* Specular border refraction sheen */}
      <div
        aria-hidden="true"
        style={{
          position: "absolute",
          inset: 0,
          borderRadius: "inherit",
          padding: 1,
          background: `conic-gradient(from var(--refract-angle, 135deg) at 50% 50%, ${AQUA_GREEN} 0%, ${CHROME_WARM} 25%, transparent 55%, ${AQUA_GREEN} 100%)`,
          WebkitMask: "linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0)",
          WebkitMaskComposite: "xor",
          maskComposite: "exclude",
          opacity: "calc(0.35 + var(--refract-intensity, 0) * 0.65)",
          pointerEvents: "none",
          transition: "opacity 0.2s ease",
        }}
      />
      <div style={{ position: "relative", zIndex: 1 }}>{children}</div>
    </Component>
  );
}
