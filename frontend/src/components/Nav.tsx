"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Wordmark } from "./Logo";
import { CONTACT_LABEL, LINKEDIN_URL, navItems, routes, scoutActionLabel, scoutActionLabelShort, TAGLINE_A } from "@/lib/site";
import { SCOUT_OPEN } from "@/app/scout/live";
import { BG, INK, ink } from "@/lib/tokens";

/** Two drawn strokes; a glyph would render in whatever font the OS picks. */
function MenuIcon({ open }: { open: boolean }) {
  return (
    <svg width={20} height={20} viewBox="0 0 20 20" aria-hidden="true">
      <g stroke={INK} strokeWidth={1.8} strokeLinecap="round" fill="none">
        {open ? (
          <>
            <path d="M4.5 4.5L15.5 15.5" />
            <path d="M15.5 4.5L4.5 15.5" />
          </>
        ) : (
          <>
            <path d="M3 7h14" />
            <path d="M3 13h14" />
          </>
        )}
      </g>
    </svg>
  );
}

/**
 * The slug line: the strip across the top of a galley that names the job.
 * Sticky, a hairline beneath it that firms up once the page has moved, and a
 * full-screen sheet below 1024px.
 */
export function Nav() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const burger = useRef<HTMLButtonElement>(null);

  // One state change per threshold crossing, not one per scroll event.
  useEffect(() => {
    let last = false;
    const onScroll = () => {
      const next = scrollY > 8;
      if (next !== last) {
        last = next;
        setScrolled(next);
      }
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => removeEventListener("scroll", onScroll);
  }, []);

  // While the sheet covers the page, Escape closes it and Tab stays inside it.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        burger.current?.focus();
        return;
      }
      if (e.key !== "Tab" || !panel.current) return;
      const stops = panel.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input, textarea, select, [tabindex]:not([tabindex="-1"])',
      );
      if (!stops.length) return;
      const first = stops[0];
      const last = stops[stops.length - 1];
      const active = document.activeElement;
      if (e.shiftKey && (active === first || !panel.current.contains(active))) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && active === last) {
        e.preventDefault();
        first.focus();
      }
    };
    addEventListener("keydown", onKey);
    panel.current?.querySelector<HTMLElement>("button, a")?.focus();
    return () => removeEventListener("keydown", onKey);
  }, [open]);

  // The sheet is modal: the page behind it is inert (no focus, no clicks, not read out).
  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    const held: Element[] = [];
    if (open) {
      for (const el of Array.from(document.body.children)) {
        if (el.tagName === "HEADER" || el.tagName === "SCRIPT" || el.hasAttribute("inert")) continue;
        el.setAttribute("inert", "");
        held.push(el);
      }
    }
    return () => {
      document.body.style.overflow = "";
      for (const el of held) el.removeAttribute("inert");
    };
  }, [open]);

  // Widening past the breakpoint (a rotated tablet, a resized window) hides the burger; an open
  // sheet would then cover a desktop header with no visible way to reach its close button.
  useEffect(() => {
    if (!open) return;
    const wide = window.matchMedia("(min-width: 1024px)");
    const onChange = () => {
      if (wide.matches) setOpen(false);
    };
    wide.addEventListener("change", onChange);
    return () => wide.removeEventListener("change", onChange);
  }, [open]);

  // A route change closes the sheet; the overlay would otherwise survive it.
  useEffect(() => setOpen(false), [pathname]);

  const isCurrent = useCallback(
    (href: string) =>
      href === routes.home ? pathname === href : pathname === href || pathname.startsWith(`${href}/`),
    [pathname],
  );

  return (
    // The sticky element must be a direct child of <body>: wrapped in a box
    // only as tall as itself, it has no travel and scrolls away.
    <header style={{ position: "sticky", top: 0, zIndex: 60 }}>
      <div
        style={{
          background: "var(--color-bg)",
          borderBottom: `1px solid ${scrolled ? "rgba(17, 40, 36, 0.16)" : "rgba(17, 40, 36, 0.08)"}`,
          transition: "border-color 240ms ease",
        }}
      >
        <div
          style={{
            maxWidth: "var(--page-max)",
            height: "var(--nav-h)",
            margin: "0 auto",
            display: "flex",
            alignItems: "center",
            gap: "clamp(12px, 3vw, 32px)",
            padding: "0 var(--page-pad)",
          }}
        >
          <Link
            href={routes.home}
            aria-label="Phiuto, home"
            style={{ display: "inline-flex", alignItems: "center", color: INK, textDecoration: "none", marginRight: "auto" }}
          >
            <Wordmark />
          </Link>

          <nav data-nav-links aria-label="Main" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {navItems.map((item) => {
              const active = isCurrent(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className="nav-in"
                  style={{
                    fontSize: 14.5,
                    fontWeight: active ? 600 : 500,
                                        padding: "6px 6px",
                    color: active ? INK : "var(--color-ink-2)",
                    textDecoration: active ? "underline" : "none",
                    textDecorationThickness: "2px",
                    textUnderlineOffset: "0.4em",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              className="nav-in"
              style={{ fontSize: 14.5, fontWeight: 500, padding: "6px 6px", color: "var(--color-ink-2)", textDecoration: "none" }}
            >
              {CONTACT_LABEL}
              <span className="sr-only"> (opens LinkedIn in a new tab)</span>
            </a>
          </nav>

          <Link
            data-nav-cta
            href={routes.scout}
            className="btn btn-ink nav-in"
            style={{ minHeight: 38, padding: "0 18px", fontSize: 14 }}
          >
            <span className="nav-cta-long">{scoutActionLabel(SCOUT_OPEN)}</span>
            <span className="nav-cta-short">{scoutActionLabelShort(SCOUT_OPEN)}</span>
          </Link>

          <button
            data-nav-burger
            ref={burger}
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-label={open ? "Close menu" : "Menu"}
            aria-expanded={open}
            style={{
              display: "none",
              alignItems: "center",
              justifyContent: "center",
              flex: "none",
              width: 44,
              height: 44,
              marginRight: -10,
              background: "transparent",
              border: "none",
              cursor: "pointer",
              padding: 0,
            }}
          >
            <MenuIcon open={false} />
          </button>
        </div>

      </div>

      {open && (
        <div
          ref={panel}
          role="dialog"
          aria-modal="true"
          aria-label="Menu"
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 80,
            background: BG,
            display: "flex",
            flexDirection: "column",
            animation: "phiuto-rise 260ms var(--ease-out) both",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              height: "var(--nav-h)",
              padding: "0 var(--page-pad)",
              borderBottom: `1px solid ${ink(0.1)}`,
            }}
          >
            <Wordmark />
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                burger.current?.focus();
              }}
              aria-label="Close menu"
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: 44,
                height: 44,
                marginRight: -10,
                background: "transparent",
                border: "none",
                cursor: "pointer",
                padding: 0,
              }}
            >
              <MenuIcon open />
            </button>
          </div>

          <nav aria-label="Main" style={{ display: "flex", flexDirection: "column", padding: "12px var(--page-pad)" }}>
            {navItems.map((item) => {
              const current = isCurrent(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={current ? "page" : undefined}
                  onClick={() => setOpen(false)}
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: 40,
                    fontWeight: 540,
                    letterSpacing: "-0.02em",
                    color: INK,
                    textDecoration: current ? "underline" : "none",
                    textDecorationThickness: 2,
                    textUnderlineOffset: "0.18em",
                    padding: "16px 0",
                    borderBottom: `1px solid ${ink(0.1)}`,
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
            <Link
              href={routes.scout}
              onClick={() => setOpen(false)}
              className="btn btn-ink"
              style={{ alignSelf: "flex-start", marginTop: 28, minHeight: 50, padding: "0 24px", fontSize: 16 }}
            >
              {scoutActionLabel(SCOUT_OPEN)}
            </Link>
            <a
              href={LINKEDIN_URL}
              target="_blank"
              rel="noopener"
              onClick={() => setOpen(false)}
              style={{ alignSelf: "flex-start", marginTop: 18, padding: "10px 0", fontSize: 16, color: "var(--color-ink-2)" }}
            >
              {CONTACT_LABEL}
              <span className="sr-only"> (opens LinkedIn in a new tab)</span>
            </a>
          </nav>

          <p
            style={{
              marginTop: "auto",
              marginBottom: 0,
              padding: "20px var(--page-pad) 28px",
              borderTop: `1px solid ${ink(0.1)}`,
              fontFamily: "var(--font-serif)",
              fontSize: 17,
              lineHeight: 1.45,
              color: "var(--color-ink-2)",
            }}
          >
            {TAGLINE_A}
          </p>
        </div>
      )}
    </header>
  );
}
