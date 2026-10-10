"use client";

import type { Lead } from "../types";
import { ALLOWED_REGISTRY_HOSTS, getRegistryLinks, type RegistryLink } from "./registryLinks";

interface RegistryDeepLinksProps {
  lead: Lead;
}

/**
 * What may be linked: https, and a host on the allow-list, checked here at render time. The build-output check that
 * enforces the same list does not see a protocol-relative literal, and the company name that ends up in a link's
 * query string comes from a stranger's page (security plan fe-05). A link that fails either test is simply not shown.
 */
function linkable(link: RegistryLink): RegistryLink[] {
  try {
    const url = new URL(link.url.startsWith("//") ? `https:${link.url}` : link.url);
    return url.protocol === "https:" && ALLOWED_REGISTRY_HOSTS.has(url.hostname) ? [{ ...link, url: url.href }] : [];
  } catch {
    return [];
  }
}

export function RegistryDeepLinks({ lead }: RegistryDeepLinksProps) {
  const links = getRegistryLinks(lead).flatMap(linkable);

  if (links.length === 0) return null;

  return (
    <div className="op-panel">
      <h4 className="op-panel-title">Official national register verification</h4>

      <p className="op-panel-note">Cross-reference {lead.company.name} directly in national corporate registers:</p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {links.map((link) => (
          <a
            key={link.url}
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            className={`btn op-tool ${link.primary ? "btn-ink" : "btn-outline"}`}
          >
            {link.label}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ))}
      </div>
    </div>
  );
}
