import type { Metadata } from "next";
import { MockScoutDemo } from "./MockScoutDemo";
import { pageMetadata, routes } from "@/lib/site";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Sample run",
    description: "A prepared sample scout run on fictional data. Pick a seller and watch a brief become a checked shortlist.",
    path: routes.demoScout,
  }),
  robots: { index: false, follow: false },
};

export default function ScoutDemoPage() {
  return <MockScoutDemo />;
}
