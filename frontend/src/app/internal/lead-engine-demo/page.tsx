import type { Metadata } from "next";

import { LeadEngineDemo } from "./LeadEngineDemo";

/**
 * Internal-only preview of the Lead Engine concept — not part of the two-page
 * product surface AGENTS.md names, deliberately unlisted: it is not in
 * `lib/site.ts`'s `routes` (so it is absent from `sitemap.ts`, which derives
 * from that object alone) and not in `navItems` or `footerColumns`. This
 * `robots` block is the second, independent line of defence against it being
 * indexed even if someone links it externally.
 *
 * The root layout's title template appends " — Phiuto", so the title itself
 * carries no dash of its own.
 */
export const metadata: Metadata = {
  title: "Lead Engine internal preview",
  description: "Internal preview only. Not part of the public site.",
  robots: { index: false, follow: false },
};

export default function LeadEngineDemoPage() {
  return <LeadEngineDemo />;
}
