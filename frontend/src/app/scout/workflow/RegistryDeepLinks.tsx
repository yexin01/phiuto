"use client";

import type { Lead } from "../types";
import { getRegistryLinks } from "./registryLinks";
import { DEEP_SEAGLASS, ink } from "@/lib/tokens";

interface RegistryDeepLinksProps {
  lead: Lead;
}

export function RegistryDeepLinks({ lead }: RegistryDeepLinksProps) {
  const links = getRegistryLinks(lead);

  if (links.length === 0) return null;

  return (
    <div
      style={{
        marginTop: 16,
        padding: "14px 16px",
        background: "rgba(255, 255, 255, 0.65)",
        borderRadius: "var(--radius-sm)",
        border: `1px solid ${ink(0.1)}`,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
        <span aria-hidden="true">🏛</span>
        <span
          style={{
            fontSize: 11,
            fontWeight: 700,
            textTransform: "uppercase",
            letterSpacing: "0.06em",
            color: DEEP_SEAGLASS,
          }}
        >
          Official National Register Verification
        </span>
      </div>

      <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--color-ink-2)" }}>
        Cross-reference {lead.company.name} directly in national corporate registers:
      </p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {links.map((link) => (
          <a
            key={link.url}
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              padding: "5px 10px",
              borderRadius: 6,
              fontSize: 12,
              fontWeight: 600,
              fontFamily: "var(--font-sans)",
              border: `1px solid ${link.primary ? DEEP_SEAGLASS : ink(0.14)}`,
              background: link.primary ? "rgba(26, 80, 72, 0.08)" : "transparent",
              color: DEEP_SEAGLASS,
              textDecoration: "none",
              transition: "all 0.15s ease",
            }}
          >
            <span>{link.label}</span>
            <span aria-hidden="true" style={{ fontSize: 11, opacity: 0.7 }}>
              ↗
            </span>
          </a>
        ))}
      </div>
    </div>
  );
}
