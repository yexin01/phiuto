"use client";

import { useMagneticCursor } from "@/hooks/useMagneticCursor";
import { type ReactNode } from "react";

export interface MagneticCTAButtonProps {
  href: string;
  className?: string;
  children: ReactNode;
  rel?: string;
  target?: string;
}

export function MagneticCTAButton({
  href,
  className = "btn-premium-seaglass",
  children,
  rel = "noopener",
  target = "_blank",
}: MagneticCTAButtonProps) {
  const { ref, style } = useMagneticCursor<HTMLAnchorElement>({
    radius: 70,
    strength: 0.32,
    maxDisplacement: 16,
  });

  return (
    <a
      ref={ref}
      href={href}
      target={target}
      rel={rel}
      className={className}
      style={style}
    >
      {children}
    </a>
  );
}
