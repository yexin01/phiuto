"use client";

import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect } from "react";

const EASE = "cubic-bezier(0.16,1,0.3,1)";

/** useLayoutEffect warns when a client component is rendered on the server. */
const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

/**
 * Scroll reveal, ported from the prototype's `setupFx()`.
 *
 * Elements opt in with `data-reveal="<n>"`, where n stages the entrance
 * (n * 110ms). Anything below the fold rises 26px as it scrolls into view.
 * `data-reveal="auto"` derives its stagger from sibling order instead.
 *
 * Two things differ from the prototype, both deliberate:
 *
 * 1. On a hard load, content already in the viewport is left alone rather than
 *    faded in. The prototype hides it and fades it up, which on a server-
 *    rendered page means the largest element — the hero heading — is invisible
 *    until hydration, and Largest Contentful Paint waits for JS. Painting it
 *    immediately is worth more than a 0.3s fade.
 * 2. It re-runs on navigation. The prototype is one page per file, so mounting
 *    once was enough; here the layout persists across routes and a run-once
 *    effect would leave every page after the first with no entrance at all.
 *    On navigation the work happens before paint, so the fade is free.
 */
export function RevealController() {
  const pathname = usePathname();

  useIsomorphicLayoutEffect(() => {
    // The first run is a hard load, whose first paint has already happened; any
    // later run is a client navigation, which has not painted yet. That is what
    // makes fading in above-the-fold content safe on navigation but not on load.
    const isNavigation = Boolean(document.body.dataset.phiutoRevealed);
    document.body.dataset.phiutoRevealed = "1";

    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const els = Array.from(document.querySelectorAll<HTMLElement>("[data-reveal]"));

    if (reduced) {
      els.forEach((el) => {
        el.style.opacity = "";
        el.style.transform = "";
        el.style.transitionDelay = "";
        el.style.transition = "";
      });
      return;
    }

    const vh = innerHeight;
    const below: HTMLElement[] = [];

    els.forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.top < vh * 0.92) {
        el.style.transform = "";
        el.style.transitionDelay = "0ms";
        if (!isNavigation) {
          // Already painted and visible — leave it that way.
          el.style.opacity = "";
          el.style.transition = "";
          return;
        }
        el.style.transition = "opacity 0.3s ease-out";
        el.style.opacity = "0";
        requestAnimationFrame(() =>
          requestAnimationFrame(() => {
            el.style.opacity = "1";
          }),
        );
        return;
      }
      el.style.opacity = "0";
      el.style.transform = "translateY(26px)";
      el.style.transition = `opacity 0.65s ${EASE}, transform 0.65s ${EASE}`;
      below.push(el);
    });

    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (!e.isIntersecting) return;
          const el = e.target as HTMLElement;
          const v = el.getAttribute("data-reveal");
          let d: number;
          if (v === "auto") {
            const sibs = Array.from(el.parentElement?.children ?? []).filter((c) =>
              c.hasAttribute("data-reveal"),
            );
            d = Math.max(0, sibs.indexOf(el)) * 90;
          } else {
            d = (Number(v) || 0) * 110;
          }
          el.style.transitionDelay = `${d}ms`;
          el.style.opacity = "1";
          el.style.transform = "translateY(0)";
          io.unobserve(el);
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -60px 0px" },
    );

    below.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [pathname]);

  return null;
}
