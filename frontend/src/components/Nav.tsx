"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Wordmark } from "./Logo";
import { PhiutoMark } from "./PhiutoMark";
import {
  CONTACT_LABEL,
  CTA_LABEL,
  LINKEDIN_URL,
  navItems,
  routes,
  TAGLINE_A,
  TAGLINE_B,
} from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

/**
 * Sticky masthead. Carries three behaviours from the prototype:
 * a read-progress rule pinned to the top edge, a shadow that appears once
 * the page has moved, and a full-screen menu below 1024px.
 */
export function Nav() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [progress, setProgress] = useState(0);
  const [scrolled, setScrolled] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const burger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onScroll = () => {
      const h = document.documentElement;
      const max = h.scrollHeight - h.clientHeight;
      setProgress(max > 0 ? (h.scrollTop / max) * 100 : 0);
      setScrolled(h.scrollTop > 8);
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => removeEventListener("scroll", onScroll);
  }, []);

  // While the menu covers the page, Escape closes it and Tab stays inside it —
  // otherwise focus walks off into the content sitting behind the overlay.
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
    // Move focus into the panel so the next Tab starts there, not at the top.
    panel.current?.querySelector<HTMLElement>("button, a")?.focus();
    return () => removeEventListener("keydown", onKey);
  }, [open]);

  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  // A route change closes the menu; the overlay would otherwise survive it.
  useEffect(() => setOpen(false), [pathname]);

  const isCurrent = useCallback(
    (href: string) => (href === routes.home ? pathname === href : pathname.startsWith(href)),
    [pathname],
  );

  return (
    // The sticky element must be a direct child of <body>, as it is in the
    // prototypes. Wrapping it in a block box only as tall as the bar itself
    // gives it zero travel and it scrolls away on the first flick.
    <header style={{ position: "sticky", top: 0, zIndex: 60 }}>
      <div
        style={{
          position: "relative",
          background: "#f3f2f2",
          borderBottom: "2px solid rgba(32,30,29,0.4)",
          fontFamily: "var(--font-heading)",
          transition: "box-shadow 0.3s",
          boxShadow: scrolled ? "0 3px 10px rgba(45,43,43,0.16)" : "none",
        }}
      >
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            height: 3,
            width: `${progress}%`,
            background: ACCENT,
            zIndex: 2,
          }}
        />
        <div
          style={{
            maxWidth: 1280,
            margin: "0 auto",
            display: "flex",
            alignItems: "center",
            gap: 28,
            padding: "11px clamp(20px,4vw,32px)",
          }}
        >
          <Link
            href={routes.home}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 9,
              color: INK,
              textDecoration: "none",
              marginRight: "auto",
            }}
          >
            <Wordmark />
          </Link>

          <div data-nav-links style={{ display: "flex", alignItems: "center", gap: 32 }}>
            {navItems.map((item) => {
              const current = isCurrent(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={current ? "page" : undefined}
                  className="link-accent-hover"
                  style={{
                    fontSize: 15,
                    fontWeight: 600,
                    color: current ? ACCENT : INK,
                    textDecoration: "none",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>

          <a
            data-nav-cta
            href={LINKEDIN_URL}
            target="_blank"
            rel="noopener"
            className="btn btn-accent"
            style={{ fontSize: 15, padding: "10px 20px" }}
          >
            {CONTACT_LABEL}
          </a>

          <button
            data-nav-burger
            ref={burger}
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-label="Menu"
            aria-expanded={open}
            style={{
              display: "none",
              flexDirection: "column",
              justifyContent: "center",
              alignItems: "center",
              gap: 5,
              width: 42,
              height: 42,
              background: "transparent",
              border: "1px solid rgba(32,30,29,0.4)",
              cursor: "pointer",
              padding: 0,
            }}
          >
            <span style={{ display: "block", width: 18, height: 2, background: INK }} />
            <span style={{ display: "block", width: 18, height: 2, background: INK }} />
            <span style={{ display: "block", width: 18, height: 2, background: INK }} />
          </button>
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
              background: "#f3f2f2",
              display: "flex",
              flexDirection: "column",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "15px 20px",
                borderBottom: "2px solid rgba(32,30,29,0.4)",
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 9 }}>
                <PhiutoMark />
                <span style={{ fontWeight: 800, fontSize: 20, letterSpacing: "0.02em" }}>
                  PHIUTO
                </span>
              </span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close menu"
                style={{
                  width: 42,
                  height: 42,
                  background: "transparent",
                  border: "1px solid rgba(32,30,29,0.4)",
                  cursor: "pointer",
                  fontSize: 17,
                  fontWeight: 800,
                  color: INK,
                }}
              >
                ✕
              </button>
            </div>

            <div
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "stretch",
                padding: "12px 20px",
              }}
            >
              {navItems.map((item) => {
                const current = isCurrent(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={current ? "page" : undefined}
                    onClick={() => setOpen(false)}
                    style={{
                      fontSize: 32,
                      fontWeight: 800,
                      letterSpacing: "-0.01em",
                      color: current ? ACCENT : INK,
                      textDecoration: "none",
                      padding: "18px 0",
                      borderBottom: "1px solid rgba(32,30,29,0.25)",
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
                onClick={() => setOpen(false)}
                className="btn btn-accent-press"
                style={{ alignSelf: "flex-start", marginTop: 28, fontSize: 17, padding: "14px 24px" }}
              >
                {CONTACT_LABEL}
              </a>
              <Link
                href={routes.waitlist}
                onClick={() => setOpen(false)}
                className="btn"
                style={{
                  alignSelf: "flex-start",
                  marginTop: 14,
                  border: `2px solid ${INK}`,
                  color: INK,
                  fontSize: 17,
                  padding: "12px 22px",
                }}
              >
                {CTA_LABEL}
              </Link>
            </div>

            <div
              style={{
                marginTop: "auto",
                padding: 20,
                borderTop: "1px solid rgba(32,30,29,0.25)",
                fontSize: 14,
                lineHeight: 1.5,
                color: "rgba(32,30,29,0.6)",
              }}
            >
              <span style={{ display: "block" }}>{TAGLINE_A}</span>
              <span style={{ display: "block" }}>{TAGLINE_B}</span>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
