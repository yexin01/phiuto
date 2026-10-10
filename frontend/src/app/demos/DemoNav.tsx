import Link from "next/link";
import { routes } from "@/lib/site";

export function DemoNav({ active }: { active: "hub" | "scout" | "lead-engine" }) {
  const items = [
    { key: "hub", label: "All examples", href: routes.demos },
    { key: "scout", label: "Sample run", href: routes.demoScout },
    { key: "lead-engine", label: "Workspace preview", href: routes.leadEngineDemo },
  ] as const;

  return (
    <nav aria-label="Demo navigation" style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: "clamp(28px, 4vw, 52px)" }}>
      {items.map((item) => (
        <Link key={item.key} href={item.href} className={item.key === active ? "chip" : "btn btn-quiet"} aria-current={item.key === active ? "page" : undefined}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
