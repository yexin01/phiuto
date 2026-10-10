/** What the launcher, the mount and the dock share. Pure. */

export const DOCK_ID = "agent-dock";

/** What the dock tells the mount: a turn ended (the launcher may say so while the dock is closed), or chat is not connected. */
export type DockSignal = "turn_ended" | "not_connected" | "ready";

export type DockProps = {
  open: boolean;
  onClose(): void;
  onSignal(signal: DockSignal): void;
};

/** "About this scout": on or off as the visitor left it, and the scout a 404 turned it off for (null when the visitor chose). */
export type ChipState = { readonly on: boolean; readonly goneFor: string | null };

/** The chip is on as the visitor left it, or again once a 404 turned it off and the link now holds another scout. */
export function chipIsOn(chip: ChipState, scoutId: string | null): boolean {
  return chip.on || (chip.goneFor !== null && scoutId !== null && scoutId !== chip.goneFor);
}

/**
 * The Tier 0 layout (frontend 6 and 9), replaced by the design peer's agent-* classes. Inline styles
 * cannot carry a media query, so the one block of layout rules is this static string, written with
 * attribute selectors only (no class may be added to globals.css). It holds no greater-than sign, no
 * quote and no ampersand: React escapes those in a style element's text and a browser does not decode
 * them back. Below 1200 px the launcher is a bar at the bottom edge (full width on phones, centred up
 * to 720 px from 768) and the page keeps `--agent-dock-h` of real bottom padding for it, because
 * scroll-padding does not extend the scroll range at the end of a document; the open dock is a sheet
 * of at most 70 dvh in the same place. From 1200 px the launcher is a button at the bottom right and
 * the open dock a 380 px panel under the header, which the page makes room for with a right margin on
 * main and footer (the header stays full width). No filter, transform or blur anywhere: a containing
 * block trap for the modal drawer.
 */
export const LAYOUT_CSS = [
  "[data-agent-launcher]{position:fixed;z-index:50;margin:0;background:var(--color-text);color:var(--color-bg);border:1px solid var(--color-text);border-radius:var(--radius-md)}",
  "[data-agent-launcher][aria-expanded=true]:not([aria-busy=true]){visibility:hidden}",
  "[data-agent-dock]{position:fixed;z-index:50;display:flex;flex-direction:column;min-width:0;max-width:100vw;margin:0;background:var(--color-bg);color:var(--color-text);border:1px solid var(--color-divider)}",
  "[data-agent-dock][hidden]{display:none}",
  "@media (max-width: 1199px){",
  "html{--agent-dock-h:48px;scroll-padding-bottom:var(--agent-dock-h)}",
  "html[data-agent-open]{--agent-dock-h:min(70dvh,560px)}",
  "body{padding-bottom:calc(var(--agent-dock-h) + env(safe-area-inset-bottom))}",
  "[data-agent-launcher]{left:0;right:0;bottom:0;width:100%;height:calc(48px + env(safe-area-inset-bottom));padding-bottom:env(safe-area-inset-bottom);background:var(--color-bg);color:var(--color-text);border-color:var(--color-divider);border-width:1px 0 0;border-radius:0}",
  "[data-agent-dock]{left:0;right:0;bottom:0;width:100%;height:min(70dvh,560px);padding-bottom:env(safe-area-inset-bottom);border-width:1px 0 0}",
  "}",
  "@media (min-width: 768px) and (max-width: 1199px){",
  "[data-agent-launcher],[data-agent-dock]{width:min(720px,100%);margin-left:auto;margin-right:auto;border-width:1px 1px 0}",
  "}",
  "@media (min-width: 1200px){",
  "[data-agent-launcher]{right:16px;bottom:16px}",
  "[data-agent-dock]{top:var(--nav-h);right:0;bottom:0;width:380px;border-width:0 0 0 1px}",
  "html[data-agent-open]{--agent-dock-w:380px}",
  "html[data-agent-open] main,html[data-agent-open] footer{margin-right:var(--agent-dock-w)}",
  "}",
  "@media (max-height: 420px) and (max-width: 1199px){",
  "[data-agent-dock]{height:100dvh;overflow-y:auto}",
  "[data-agent-body]{flex:none;overflow:visible}",
  "[data-agent-dock] form{position:sticky;bottom:0}",
  "}",
].join("");
