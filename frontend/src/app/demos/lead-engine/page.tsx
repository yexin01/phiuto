import type { Metadata } from "next";
import { LeadEngineDemo } from "@/app/internal/lead-engine-demo/LeadEngineDemo";

export const metadata: Metadata = {
  title: "Lead Engine demo",
  description: "A prepared Phiuto Lead Engine workspace with fictional pipeline, account, and territory data.",
  robots: { index: false, follow: false },
};

export default function LeadEngineDemoPage() {
  return <LeadEngineDemo />;
}
