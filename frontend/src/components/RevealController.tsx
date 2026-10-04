"use client";

import { usePathname } from "next/navigation";
import { useEffect, useLayoutEffect } from "react";

/** useLayoutEffect warns when a client component is rendered on the server. */
const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

const SCROLL = '[data-proof="scroll"]';

/**
 * Draws the checker's marks when a proof scrolls into view.
 *
 * The page's content never animates in: sections are there on first paint.
 * What arrives is the checking — a galley marked `data-proof="scroll"` has
 * its pencil marks drawn, in order, the first time it enters the viewport.
 * That is the site's one motion grammar below the hero.
 *
 * The contract, for any component that wants it:
 *   data-proof="scroll"   on a container of .mk-* marks, notes, stamps.
 * Server-rendered, the attribute matches no hiding rule, so without
 * JavaScript every mark is simply drawn. This controller arms containers
 * that have not been seen yet ("wait": marks hidden) and plays them on
 * intersection ("play"). A container already in view on a hard load has
 * painted fully checked and is left alone; hiding it now would flash.
 *
 * Proofs mounted after load (the internal demo mounts stages on click) are
 * caught by a MutationObserver, whose callback runs before the next paint,
 * so they are armed without a flash.
 *
 * `data-reveal` is accepted and ignored: sections no longer fade in.
 */
export function RevealController() {
  const pathname = usePathname();

  useIsomorphicLayoutEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    // A hard load has already painted; a client navigation has not.
    const painted = !document.body.dataset.phiutoRevealed;
    document.body.dataset.phiutoRevealed = "1";

    if (typeof IntersectionObserver === "undefined") return;

    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.setAttribute("data-proof", "play");
          io.unobserve(e.target);
        }
      },
      // Trigger when the proof's top edge crosses a line 18% up from the bottom
      // of the viewport. A ratio threshold (30% visible) can never be met by a
      // proof taller than about three viewports, which would leave its marks
      // and notes hidden for good; an edge crossing has no such failure.
      { threshold: 0, rootMargin: "0px 0px -18% 0px" },
    );

    const arm = (el: HTMLElement, hasPainted: boolean) => {
      // Armed by an earlier run of this effect (React's dev double-invoke, or a
      // route change that kept the element): its observer is gone, so watch it again.
      if (el.getAttribute("data-proof") === "wait") {
        io.observe(el);
        return;
      }
      if (el.dataset.proofArmed) return;
      el.dataset.proofArmed = "1";
      const r = el.getBoundingClientRect();
      const inView = r.top < innerHeight * 0.92 && r.bottom > 0;
      if (inView && hasPainted) return;
      if (inView) {
        el.setAttribute("data-proof", "play");
        return;
      }
      el.setAttribute("data-proof", "wait");
      io.observe(el);
    };

    // A proof near the very end of a page can be scrolled into view but never
    // above the trigger line, because there is nothing below it to scroll past.
    // At the bottom of the document, anything armed and on screen at all plays.
    let queued = false;
    const flushAtBottom = () => {
      queued = false;
      if (innerHeight + scrollY < document.documentElement.scrollHeight - 4) return;
      document.querySelectorAll<HTMLElement>('[data-proof="wait"]').forEach((el) => {
        const r = el.getBoundingClientRect();
        if (r.top >= innerHeight || r.bottom <= 0) return;
        el.setAttribute("data-proof", "play");
        io.unobserve(el);
      });
    };
    const checkBottom = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(flushAtBottom);
    };
    addEventListener("scroll", checkBottom, { passive: true });

    document.querySelectorAll<HTMLElement>(`${SCROLL},[data-proof="wait"]`).forEach((el) => arm(el, painted));

    const mo = new MutationObserver((records) => {
      for (const r of records) {
        r.addedNodes.forEach((node) => {
          if (!(node instanceof HTMLElement)) return;
          if (node.matches(SCROLL)) arm(node, false);
          node.querySelectorAll<HTMLElement>(SCROLL).forEach((el) => arm(el, false));
        });
      }
      // A short page may already be scrolled to its end when a proof mounts.
      checkBottom();
    });
    mo.observe(document.body, { childList: true, subtree: true });
    checkBottom();

    return () => {
      io.disconnect();
      mo.disconnect();
      removeEventListener("scroll", checkBottom);
    };
  }, [pathname]);

  return null;
}
