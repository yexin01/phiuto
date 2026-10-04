/**
 * Decides, before first paint, whether this visit gets the intro.
 *
 * It runs as an inline script in <head> so the overlay is either there from the
 * first frame or never: a client component alone would paint the site first and
 * cover it a beat later. It sets `data-intro="play"` on <html> only when all of
 * these hold, and does nothing (site fully visible) otherwise:
 *   - the visitor lands on `/` or `/product`
 *   - no #hash deep link (they came for a section, not the brand moment)
 *   - `prefers-reduced-motion` is not set
 *   - it has not played in this browser session (`sessionStorage`)
 * `?intro=replay` forces it again, for review.
 *
 * `data-intro` states: "play" (overlay shown, page paused and inert, scroll
 * locked) then "exit" (overlay fading, page running) then removed. The 7s
 * timer is a failsafe: if the client component never runs, the overlay cannot
 * cover the site for good.
 *
 * `data-handoff` is set beside it and marks a load where the intro played: it
 * is what lets the hero's words and the nav items answer the intro (`.rise-w`,
 * `.nav-in`). The Intro component removes it once they have finished, so a
 * later client-side navigation does not replay them. On every other load the
 * page does not animate in, as the design contract has it.
 *
 * A tab opened in the background never plays it (`document.hidden`): rAF does
 * not run there, and the intro would play unseen, or be cut by the failsafe.
 * "Once per session" is per tab: `sessionStorage` is not shared between tabs.
 */
export const INTRO_BOOT =
  '(function(){try{var d=document.documentElement,l=location,s=sessionStorage,' +
  'f=/[?&]intro=replay/.test(l.search);' +
  'if(document.hidden||(l.pathname!=="/"&&l.pathname!=="/product")||(l.hash&&!f)||' +
  'matchMedia("(prefers-reduced-motion: reduce)").matches||(!f&&s.getItem("phiuto-intro")))return;' +
  's.setItem("phiuto-intro","1");d.setAttribute("data-intro","play");d.setAttribute("data-handoff","");' +
  'setTimeout(function(){d.removeAttribute("data-intro")},7000)}catch(e){}})()';
