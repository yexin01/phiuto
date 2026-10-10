"use client";

import type { Ref } from "react";

import { VISUALLY_HIDDEN } from "../ui";
import { LAUNCHER_ANSWER, LAUNCHER_LABEL } from "./copy.ts";
import { DOCK_ID, LAYOUT_CSS } from "./dockShared.ts";

const WHY_ID = "agent-launcher-why";

export type LauncherProps = {
  open: boolean;
  /** The dock chunk is still loading: the launcher stays visible and says so. */
  busy?: boolean;
  /** A turn finished while the dock was closed. */
  unseen: boolean;
  /** Chat is not connected, or the dock could not load: grey, and it opens nothing. */
  disabled: boolean;
  /** Why it is grey, read by assistive technology (a visually hidden description); empty when enabled. */
  reason?: string;
  onToggle(): void;
  buttonRef: Ref<HTMLButtonElement>;
};

/**
 * The entry: a button with visible text, never opening itself (no tour, no first-visit modal). It
 * carries the static layout block so the prerendered page has no shift after hydration. Existing
 * `.btn` supplies the 44 px target, focus ring and the greyed `aria-disabled` look.
 */
export function Launcher({ open, busy = false, unseen, disabled, reason = "", onToggle, buttonRef }: LauncherProps) {
  return (
    <>
      <style>{LAYOUT_CSS}</style>
      <button
        ref={buttonRef}
        type="button"
        className="btn"
        data-agent-launcher
        aria-expanded={open}
        aria-busy={busy ? true : undefined}
        aria-controls={DOCK_ID}
        aria-disabled={disabled ? true : undefined}
        aria-describedby={disabled && reason !== "" ? WHY_ID : undefined}
        onClick={onToggle}
      >
        {unseen ? LAUNCHER_ANSWER : LAUNCHER_LABEL}
      </button>
      {disabled && reason !== "" ? (
        <span id={WHY_ID} style={VISUALLY_HIDDEN}>
          {reason}
        </span>
      ) : null}
    </>
  );
}
