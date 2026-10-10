import type { Metadata } from "next";
import { LeadEngineDemo } from "@/app/internal/lead-engine-demo/LeadEngineDemo";
import { pageMetadata, routes } from "@/lib/site";
import { DemoNav } from "../DemoNav";

export const metadata: Metadata = {
  ...pageMetadata({
    title: "Workspace preview",
    description: "A preview of the Phiuto workspace around the scout, on fictional pipeline, account and territory data.",
    path: routes.leadEngineDemo,
  }),
  robots: { index: false, follow: false },
};

export default function LeadEngineDemoPage() {
  return (
    <>
      <div style={{ padding: "24px var(--page-pad) 0" }}>
        <DemoNav active="lead-engine" />
      </div>
      <LeadEngineDemo />
    </>
  );
}
