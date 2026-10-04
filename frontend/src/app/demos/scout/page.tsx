import type { Metadata } from "next";
import { MockScoutDemo } from "./MockScoutDemo";
import { pageMetadata, routes } from "@/lib/site";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Scout demo",
    description: "Explore a prepared Phiuto Scout run with fictional data and staged evidence gathering.",
    path: routes.demoScout,
  }),
  robots: { index: false, follow: false },
};

export default function ScoutDemoPage() {
  return <MockScoutDemo />;
}
