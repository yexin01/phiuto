# thinking-orbs: provenance

Vendored, not installed. The repo's dependency freeze (2026-09-09) allows no new npm package, so the source is copied here and
owned like any other component.

- **Upstream:** https://github.com/Jakubantalik/thinking-orbs, version 0.3.1, branch `main`, fetched 2026-10-07.
- **Licence:** MIT, Copyright (c) 2026 Jakub Antalik. The full text is `LICENSE.thinking-orbs.txt` and must stay beside the code.
- **What was copied:** `src/**` of the upstream package (the React component `ThinkingOrb`, the nine canvas engines, the presets,
  the theme hooks). Not copied: the demo, the React Native port, the build and publish tooling, the golden spec data.
- **Reviewed before use:** every file was scanned for network access (`fetch`, `XMLHttpRequest`, `WebSocket`, `sendBeacon`), storage,
  `eval` or `new Function`, `innerHTML`, dynamic `import()` and URL literals: none. It imports only `react`. It draws on a plain
  Canvas 2D context, pauses offscreen and in hidden tabs, and paints one static frame under `prefers-reduced-motion`.
- **Changes from upstream (the whole list):**
  1. `ThinkingOrb.tsx`: a `"use client"` directive and a provenance comment at the top (the component uses hooks and a canvas).
  2. `engine/core.ts`: the unused fourth parameter `rMin` of `paint()` was removed (nothing passes it; the frontend's
     `noUnusedParameters` and ESLint reject it).
- **Our own files here (not upstream):** `loadingStages.ts` (the stage to animation mapping and the screen-reader labels),
  `PhiutoOrb.tsx` (a thin wrapper), this file.
- **Updating:** re-copy `src/**` from a newer upstream tag, re-apply the two changes above, run `npm run typecheck` and `npm run lint`.
- **Placement decision (2026-10-07, the recommended option accepted):** the orb goes in the Ask Phiuto dock only, in its
  checking, researching and writing states, with the Pause control; the existing scout screens (`/scout`, `/scout/run`) are not
  touched, because the design session owns them. The dock is built by the FE0b plan; wiring the orb there is a follow-up after FE0b.
- **Not wired anywhere yet.** DESIGN.md ("The live scout") says no looping idle animation while waiting for an event and asks a
  visible Pause control for any looping figure; an orb loops. Where it appears is a decision for the founder and the design session.
