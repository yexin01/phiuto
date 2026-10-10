"use client";

import { ORB_FOR_STAGE, ORB_LABEL, type LoadingStage } from "./loadingStages";
import { ThinkingOrb } from "./ThinkingOrb";
import type { OrbSize } from "./types";

/**
 * The orb for one Phiuto loading stage. A thin wrapper: the animation, its reduced-motion still frame, its pause while
 * offscreen or in a hidden tab, and its `role="img"` all come from the vendored `ThinkingOrb`; this adds the stage to
 * animation mapping and the sentence a screen reader hears. `size` is 20 (inline with text) or 64 (a chat-avatar scale).
 * `paused` freezes the current frame: the hook for the Pause control DESIGN.md asks of any looping figure.
 */
export function PhiutoOrb({
  stage,
  size = 20,
  paused = false,
  label,
}: {
  stage: LoadingStage;
  size?: OrbSize;
  paused?: boolean;
  label?: string;
}) {
  return <ThinkingOrb state={ORB_FOR_STAGE[stage]} size={size} paused={paused} aria-label={label ?? ORB_LABEL[stage]} />;
}
