import type { Metadata } from "next";
import { LeadEngineDemo } from "@/app/internal/lead-engine-demo/LeadEngineDemo";
import { DemoNav } from "../DemoNav";

export const metadata: Metadata = {
  title: "Lead Engine demo",
  description: "A prepared Phiuto Lead Engine workspace with fictional pipeline, account, and territory data.",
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
