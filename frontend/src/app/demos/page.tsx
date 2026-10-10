import type { Metadata } from "next";
import { Section } from "@/components/Section";
import { pageMetadata } from "@/lib/site";
import { DemoHub } from "./DemoHub";

export const metadata: Metadata = pageMetadata({
  title: "Examples",
  description: "A sample scout run and a workspace preview, both on fictional data, so you can see how Phiuto works before you try it on your own site.",
  path: "/demos",
});

export default function DemosPage() {
  return <Section label="Examples" rule={false} padding="clamp(48px, 7vw, 104px) var(--page-pad) clamp(88px, 10vw, 144px)"><DemoHub /></Section>;
}
