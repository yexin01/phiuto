import type { Metadata } from "next";
import Link from "next/link";
import { Section } from "@/components/Section";
import { routes, pageMetadata } from "@/lib/site";

export const metadata: Metadata = pageMetadata({ title: "Lead Engine", description: "The operating workspace for turning verified intelligence into coordinated sales action.", path: "/product/lead-engine" });

export default function ProductLeadEnginePage() {
  return <Section label="Product · Lead Engine" rule={false} padding="clamp(48px, 7vw, 104px) var(--page-pad) clamp(88px, 10vw, 144px)">
    <div style={{ display: "grid", gap: 28, maxWidth: 900 }}>
      <h1 style={{ margin: 0, maxWidth: "14ch", fontSize: "clamp(44px, 7vw, 88px)", lineHeight: 0.98, letterSpacing: "-0.045em", fontWeight: 540 }}>From signal to sales motion.</h1>
      <p style={{ margin: 0, maxWidth: "58ch", fontFamily: "var(--font-serif)", fontSize: "clamp(19px, 2vw, 25px)", lineHeight: 1.5, color: "var(--color-ink-2)" }}>Lead Engine is the workspace around the scout: account intelligence, buying committees, territory whitespace, sequences, pipeline, and exports prepared around evidence.</p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}><Link href={routes.leadEngineDemo} className="btn btn-ink">Open the workspace demo</Link><Link href={routes.demos} className="btn btn-quiet">Browse all demos</Link></div>
      <div data-cols style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 14, marginTop: 24 }}>
        {["Account intelligence", "Territory whitespace", "Action-ready workflows"].map((title, i) => <article key={title} className="sheet" style={{ padding: 22, minHeight: 150 }}><span className="stamp">0{i + 1}</span><h2 style={{ margin: "22px 0 0", fontSize: 21, fontWeight: 600 }}>{title}</h2></article>)}
      </div>
    </div>
  </Section>;
}
