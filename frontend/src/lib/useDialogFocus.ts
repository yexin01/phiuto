import { useEffect, useRef, type RefObject } from "react";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * The control that was last clicked. Safari does not focus a button on click, so at the moment an
 * overlay opens `document.activeElement` is the body, and focus would have nowhere to return to.
 */
let lastClicked: HTMLElement | null = null;
if (typeof document !== "undefined") {
  document.addEventListener(
    "click",
    (e) => {
      const target = e.target instanceof Element ? e.target.closest<HTMLElement>("button, a[href], [role='button']") : null;
      lastClicked = target;
    },
    true,
  );
}

/**
 * Focus management for an `aria-modal` overlay, in one place.
 *
 * While `active`: focus moves into the overlay (the element marked
 * `data-autofocus`, else the first control, else the overlay itself), Tab and
 * Shift+Tab cycle inside it, Escape calls `onClose`, and when it closes focus
 * returns to whatever held it before. Put the returned ref on the element that
 * carries `role="dialog"`.
 *
 * A hook, not a library: the site has no runtime dependency beyond next and
 * react. The Nav's phone menu keeps its own copy because it also makes the
 * page behind it inert.
 */
export function useDialogFocus<T extends HTMLElement = HTMLDivElement>(
  active: boolean,
  onClose: () => void,
): RefObject<T | null> {
  const ref = useRef<T>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const root = ref.current;
    if (!active || !root) return;
    const held = document.activeElement;
    const trigger = held instanceof HTMLElement && held !== document.body ? held : lastClicked;

    const stops = () =>
      Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.getClientRects().length > 0);

    const first = root.querySelector<HTMLElement>("[data-autofocus]") ?? stops()[0];
    if (first) first.focus();
    else {
      root.tabIndex = -1;
      root.focus();
    }

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        close.current();
        return;
      }
      if (e.key !== "Tab") return;
      const list = stops();
      if (!list.length) {
        e.preventDefault();
        return;
      }
      // Cycle by hand instead of leaving it to the browser: Safari's Tab skips buttons, so the native order
      // can walk out of the overlay from a field before the last button.
      e.preventDefault();
      const at = list.indexOf(document.activeElement as HTMLElement);
      const next = e.shiftKey ? (at <= 0 ? list[list.length - 1] : list[at - 1]) : at === -1 || at === list.length - 1 ? list[0] : list[at + 1];
      next.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      if (trigger?.isConnected) trigger.focus();
    };
  }, [active]);

  return ref;
}
