import type { Metadata } from "next";
import { Section } from "@/components/Section";
import { pageMetadata } from "@/lib/site";
import { DemoHub } from "./DemoHub";

export const metadata: Metadata = pageMetadata({
  title: "Demos",
  description: "Explore Phiuto's prepared Scout and Lead Engine demos with mock data, staged loading, and evidence-led workflows.",
  path: "/demos",
});

export default function DemosPage() {
  return <Section label="Demos" rule={false} padding="clamp(48px, 7vw, 104px) var(--page-pad) clamp(88px, 10vw, 144px)"><DemoHub /></Section>;
}
