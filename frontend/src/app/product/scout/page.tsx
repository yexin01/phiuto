import type { Metadata } from "next";
import Link from "next/link";
import { Section } from "@/components/Section";
import { ScoutExample } from "@/components/ScoutExample";
import { routes, pageMetadata } from "@/lib/site";

export const metadata: Metadata = pageMetadata({ title: "Scout", description: "A grounded discovery and verification workflow for finding the companies that fit.", path: "/product/scout" });

export default function ProductScoutPage() {
  return <Section label="Product · Scout" rule={false} padding="clamp(48px, 7vw, 104px) var(--page-pad) clamp(88px, 10vw, 144px)">
    <div style={{ display: "grid", gap: 28, maxWidth: 820 }}>
      <h1 style={{ margin: 0, maxWidth: "14ch", fontSize: "clamp(44px, 7vw, 88px)", lineHeight: 0.98, letterSpacing: "-0.045em", fontWeight: 540 }}>A scout that shows its work.</h1>
      <p style={{ margin: 0, fontFamily: "var(--font-serif)", fontSize: "clamp(19px, 2vw, 25px)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>Scout turns a seller&apos;s brief into a checked shortlist: discovery, verification, evidence, and the reason to reach out.</p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}><Link href={routes.scout} className="btn btn-ink">Run the Scout demo</Link><Link href={routes.product} className="btn btn-quiet">See the full product</Link></div>
      <ScoutExample />
    </div>
  </Section>;
}
