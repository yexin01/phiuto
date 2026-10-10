import type { ReactNode } from "react";
import { ModeStrip } from "@/components/ModeStrip";

/** Every page under Examples is sample data, and says so in the same place. */
export default function DemosLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <ModeStrip mode="sample" />
      {children}
    </>
  );
}
