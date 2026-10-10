import type { Metadata } from "next";
import { MockScoutRun } from "../MockScoutRun";
import { pageMetadata, routes } from "@/lib/site";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Sample run",
    description: "Watch a prepared Scout run move from discovery to a checked shortlist.",
    path: `${routes.demoScout}/run`,
  }),
  robots: { index: false, follow: false },
};

export default function ScoutDemoRunPage() {
  return (
    <MockScoutRun />
  );
}
