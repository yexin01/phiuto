---
name: Phiuto
description: A fact-checked galley proof for a goal-driven lead-generation product
colors:
  ink: "#112824"
  ink-2: "#2d4842"
  paper: "#ffffff"
  board: "#f3f6f9"
  board-soft: "#f9fafb"
  graphite: "#54716b"
  pencil: "#2152cc"
  pencil-deep: "#173c9c"
  pencil-wash: "#e8effb"
  pencil-wash-strong: "#d3e1f8"
  pencil-on-ink: "#9fbef5"
  cut: "#b8291a"
  cut-wash: "#fbeae7"
  highlight: "#ffe357"
  nonphoto: "#9fcdef"
  brand: "#1a5048"
typography:
  display:
    fontFamily: "Literata, Georgia, 'Times New Roman', serif"
    fontSize: "clamp(2.75rem, 6.1vw, 5.5rem)"
    fontWeight: 540
    lineHeight: 0.98
    letterSpacing: "-0.032em"
  h1:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "clamp(2.375rem, 4.6vw, 3.875rem)"
    fontWeight: 540
    lineHeight: 1.02
    letterSpacing: "-0.028em"
  h2:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "clamp(1.9375rem, 3.5vw, 3rem)"
    fontWeight: 540
    lineHeight: 1.06
    letterSpacing: "-0.022em"
  lede:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "clamp(1.1875rem, 1.5vw, 1.375rem)"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
  ui:
    fontFamily: "'Schibsted Grotesk', system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "15px"
    fontWeight: 550
    lineHeight: 1.3
  note:
    fontFamily: "'Schibsted Grotesk', system-ui, sans-serif"
    fontSize: "13.5px"
    fontWeight: 400
    lineHeight: 1.45
  micro:
    fontFamily: "'Schibsted Grotesk', system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 650
    lineHeight: 1.3
rounded:
  sm: "2px"
  md: "2px"
  lg: "4px"
spacing:
  1: "4px"
  2: "8px"
  3: "12px"
  4: "16px"
  6: "24px"
  8: "32px"
  12: "48px"
  16: "64px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "0 26px"
    height: "50px"
  button-primary-hover:
    backgroundColor: "#3a3a38"
  button-primary-active:
    backgroundColor: "#000000"
  button-paper:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 20px"
    height: "44px"
  button-outline:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 20px"
    height: "44px"
  chip:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "34px"
  chip-pressed:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "10px 12px"
    height: "44px"
---

# Design System: Phiuto

## Overview

**Creative North Star: "The Checked Proof"**

Phiuto's product claim is that it shows its work: every fact about a lead traces to a source and a retrieval date, and what it cannot verify, it says so. The visual system makes that claim literal. Every surface is a fact-checked galley proof — set text with a checker's margin alongside it. Claims are typeset; the checking is drawn on top of them, in the fixed grammar of an editor's blue pencil: an underline where a public source confirms a claim, a dotted graphite line where it is only inferred, a red strike where nothing dated backs it up, and a highlighter pass on the one fact that is the reason to call today. The margin carries the source and the timestamp, the way a fact-checker's note does. Nothing here is decorative marginalia — the marks are the content.

This replaces the site's earlier "modernist poster" identity (Archivo, poster red, zero-radius Swiss grid), which was coherent but generic for the category: it shared its palette almost exactly with a direct competitor (Unify) and its type choice with half the AI-sales landing pages surveyed before this redesign. The category default is a centred grotesk headline over an AI-prompt-box or a browser-window screenshot with a data table inside it, warm off-white ground, one loud accent, soft-shadowed rounded cards. This system refuses all of it: a serif claim voice nothing else in the category uses, a white paper ground rather than warm cream or near-black, blue reserved entirely for "verified" rather than spent as a generic CTA colour, and evidence rendered as *marks on the claim itself* rather than a data table screenshotted into a browser chrome.

**Key Characteristics:**
- Two voices, not a palette of fonts: Literata sets every claim (headlines, prose, a lead as a proof); Schibsted Grotesk is the checker (margin notes, interface, tables, buttons).
- A strict palette law — pencil blue always means "checked against a public source," never decoration and never a plain button colour.
- The galley layout: a text column with a ruled margin at its right, where the checker's notes float beside the line they annotate, folding to endnotes below 1024px.
- One motion grammar: content never fades or slides in; the checker's pencil marks draw themselves, once, when their proof scrolls into view. The one place marks keep drawing is a live scout (`/scout/run` while its run is live): there they draw as the evidence arrives — see *The live scout* in Do's and Don'ts.
- Every illustrative figure is labelled "Illustrative" in the checker's own voice — the system will not let a demo number pass as a real one.

## Colors

White paper, board-blue behind product figures, and one meaningful colour: the checker's pencil. Nothing else in the palette is decorative.

### Primary
- **Pencil** (`#2152cc`, `--color-pencil` / `PENCIL`): the one saturated colour in the system. Means, and only ever means, "checked against a public source" — underlines, ticks, verified states, a note's number. 6.68:1 on paper. Never used for a plain call-to-action or as unearned decoration.
- **Pencil Deep** (`#173c9c`, `PENCIL_DEEP`): pencil pressed hard — verified text set directly on a wash. 9.71:1 on paper.
- **Pencil On Ink** (`#9fbef5`, `PENCIL_ON_INK`): the only variant of pencil allowed on the ink field (the contact band, error stamps on dark). 8.25:1 on ink. Ordinary pencil on ink is ~2.5:1 and must not be used there.
- **Pencil Wash** / **Pencil Wash Strong** (`#e8effb` / `#d3e1f8`): the pale fill behind a verified row or a focused input.

### Secondary
- **Cut** (`#b8291a`, `CUT`): could not be verified, a gap, or an error. 6.23:1 on paper. Strikes a claim, marks a gap report, colours error text on its own wash (`CUT_WASH`, `#fbeae7`). Never used as a second accent or for anything that is not a failure to verify.
- **Highlight** (`#ffe357`, `HIGHLIGHT`): the single reason to call right now. A fill only, laid behind ink text — never itself the text colour. At most one highlighted fact per lead; more than one and it stops meaning anything.

### Neutral
- **Ink** (`#112824`, `INK`, pine): set type and the primary button. 15.5:1 on paper.
- **Ink 2** (`#2d4842`, `INK_2`): secondary prose. 9.9:1 on paper.
- **Graphite** (`#54716b`, `GRAPHITE`): inferred claims, captions, metadata, table headers. 5.31:1 on paper — the muted colour that still clears body-text AA, which is why nothing muted ever drops to a bare `ink()` alpha for text.
- **Paper** (`#ffffff`, `BG`): the page ground.
- **Board** (`#f3f6f9`, `SURFACE`, class `.board`): the pale non-photo-blue grid a paste-up artist worked on. Every interactive product figure (the plan, the lead inspector, the source graph, the run panel) sits on it, never directly on bare paper.
- **Non-photo Blue** (`#9fcdef`, `NONPHOTO`): the board's grid lines. Decoration only: it carries no meaning, and at 1.7:1 on paper it fails non-text contrast, so nothing a reader has to see (a node, a legend glyph, a line) is ever drawn in it. A mark that must be seen but is not a verdict, such as an unvisited source or a path taken, is ink at half strength (`ink(0.5)`, 3.3:1).

### Brand
- **Brand Seaglass** (`#1a5048`, `--color-brand` / `BRAND`): the tile behind the logo, and only that: the favicon, the intro, the OG card. It is a logo colour, not a verdict. Red as a verdict is Cut (`#b8291a`); the two are never mixed and nothing but the mark is drawn in seaglass.

### Named Rules
**The Logo Rule.** The logo is the pixel "gather" glyph on its deep-seaglass tile (`#1a5048`, `--color-brand` / `BRAND`, the only place seaglass appears; `components/PhiutoMark.tsx`), unchanged. The logo is flat: no gradient, glass or liquid effect, ever: scattered sources converging into one stream. It is never redrawn, recoloured, restyled or replaced by another mark, and the wordmark next to it is the only thing set in the site's type.

**The One Meaning Rule.** Pencil blue means "checked against a public source" everywhere it appears, on every surface — the marketing site, the product page, the internal demo, the client-facing engine app. It is never a generic brand colour, never a plain button fill, never spent on decoration. If something is blue, it has been checked.

**The Show-Your-Work Rule.** Any number that is not a live, measured figure is labelled "Illustrative" in graphite, next to the figure, not buried in a footnote. The system does not let a demo number pass as a real one.

## Typography

**Display / Claim Font:** Literata (variable, optical-size axis), with Georgia / Times New Roman as fallback.
**Body / Checker Font:** Schibsted Grotesk (variable), with system-ui / -apple-system / Segoe UI as fallback.
**Label / Mono Font:** the system mono stack (`ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`) — used only for genuine data (JSON, CSV cells, org numbers, error digests), never as a "technical" costume for a label.

**Character:** Literata is a serif built for setting long text at any size, so it carries the claims — headlines and prose alike are "the same kind of statement," just at different scale. Schibsted Grotesk was drawn for a Scandinavian newsroom; here it plays exactly that role, as the voice of the person doing the checking. The pairing is the argument: a claim, and the check on it, are visually two different speech acts.

### Hierarchy
- **Display** (540, `clamp(2.75rem,6.1vw,5.5rem)`, line-height 0.98): the hero headline only, one per site.
- **H1** (540, `clamp(2.375rem,4.6vw,3.875rem)`, line-height 1.02): the page-level claim on `/product` and error pages.
- **H2** (540, `clamp(1.9375rem,3.5vw,3rem)`, line-height 1.06): section headings. No eyebrow or kicker ever precedes one — the heading carries its own weight.
- **Lede** (400, `clamp(1.1875rem,1.5vw,1.375rem)`, line-height 1.55, colour ink-2): the paragraph directly under a heading.
- **Body** (400, 17px, line-height 1.55): set prose and galley text, 60–72ch measure.
- **UI** (Schibsted Grotesk 550, 15px): buttons, tabs, controls.
- **Note** (Schibsted Grotesk 400, 13.5px): margin notes, endnotes, hints.
- **Micro** (Schibsted Grotesk 650, 12.5px): table headers, captions, "Illustrative" labels — always sentence case.

### Named Rules
**The No-Kicker Rule.** No tracked, uppercase eyebrow label sits above a heading anywhere in the system. It is banned outright, not merely discouraged: delete the label and let the heading speak. Where a real sequence exists (three onboarding steps, five demo stages), it gets a small graphite numeral in the margin beside the heading — never a label above it.
**The Sentence-Case Rule.** `text-transform: uppercase` appears exactly once in the system: the checker's rubber stamp (`.stamp`), which is a physical artifact and reads as one. Everywhere else — labels, table headers, nav, buttons — is sentence case.

## Layout

The page column is capped at `--page-max` (1320px) with fluid side padding (`--page-pad`, `clamp(20px,4.5vw,40px)`) and a section rhythm of `--section-pad` (`clamp(88px,10.5vw,152px)`). A `<Section>` draws one hairline rule (`ink(0.12)`) along its top edge; nothing is boxed in a card by default.

**The galley** is the system's one structural idea: prose sits in a left text column, and a ruled margin to its right (`--galley-margin`, `clamp(250px,31cqw,400px)`, measured against the galley's own container width via CSS `container-type: inline-size` so it resolves correctly at any nesting depth) carries the checker's notes, each floated beside the exact line it annotates (the Tufte sidenote technique). Below 1024px the margin folds away entirely and the same notes reflow as a numbered endnote list under the text.

Responsive collapse runs on data-attribute hooks rather than bespoke media queries: `[data-cols]` (1 column ≤1023px), `[data-stack-sm]` (≤719px), `[data-scroll-x]` (a focusable, keyboard-reachable scroll region for a wide table), `[data-fluid-h]` (releases a fixed height on the narrowest phones). Every grid track is `minmax(0, …)` or `min(Npx, 100%)`; the site is clean at 320px, including `/product`, which carried a known ~13px overflow before this system.

## Elevation & Depth

Mostly flat, on purpose: paper sits directly on paper, separated by a 1px hairline (`ink(0.12)`) rather than a shadow. Depth is reserved for one real relationship — a sheet of content genuinely sitting above the board — and even there it is quiet: a tight contact shadow plus a soft, wide fall, never a single soft grey blob under every card.

### Shadow Vocabulary
- **sm** (`0 1px 1px rgba(27,27,27,.04), 0 1px 3px rgba(27,27,27,.06)`): a control resting a hair off the page.
- **md** (`0 1px 2px rgba(27,27,27,.05), 0 10px 28px -10px rgba(27,27,27,.16)`): a `.sheet` — a figure genuinely lifted off the board.
- **lg** (`0 2px 4px rgba(27,27,27,.05), 0 28px 56px -20px rgba(27,27,27,.22)`): reserved for a modal-weight overlay; none exists in the current build.

### Named Rules
**The Board-and-Sheet Rule.** A product figure (the plan, the lead inspector, the source graph, the run panel) sits on `.board` — the pale non-photo-blue grid — as a `.sheet`: paper, with the `md` shadow. It never floats loose on bare white paper, and it is never itself the page's ground colour.

## Shapes

Nearly square: 2px radius on every button, input, and chip (`--radius-sm`/`--radius-md`); 4px only on the rare larger block (`--radius-lg`, currently only the checker's stamp border). Borders are hairlines (`ink(0.1)`–`ink(0.28)`), never a heavier "card" border. The one deliberately non-rectangular form is the checker's marks themselves — the underline, the strike, the highlighter pass, the stamp — drawn as SVG or CSS background paths, never as a clip-path or geometric mask standing in for something organic.

## Components

### Buttons
- **Shape:** 2px radius, 44–50px min height (44px enforced everywhere `pointer: coarse`).
- **Primary (`.btn-ink`, aliased from `.btn-accent`):** ink fill, paper text. This is the one and only primary button colour in the system — pencil blue is never used for a button, because blue means "verified," not "click me."
- **On an ink field (`.btn-paper`):** paper fill, ink text — the contact band's call to action.
- **Outline (`.btn-outline`):** transparent, ink text, a divider-weight border.
- **Quiet (`.btn-quiet`):** an underlined text action, for a secondary link-style CTA ("See the product").
- **Hover / Focus:** background steps one tone darker/lighter on hover (`hover: hover` gated); a 2px pencil-blue focus ring at 3px offset, everywhere, including on the ink field where it switches to `PENCIL_ON_INK` so it still clears 3:1.

### Chips / Tabs
- **Chip (`.chip`):** paper, hairline border, `aria-pressed="true"` inverts to ink fill.
- **Tabs (`.tabs` / `.tab`):** an underline that scales in from the left on the selected tab (`transform: scaleX`, not a layout property) — the same gesture as a checker's pencil marking the tab in use.

### Cards / Containers
Phiuto deliberately has almost no card component. Content is ruled lists, galleys, and sheets on the board — never a grid of identical bordered boxes with an icon, a heading, and a line of body text. Where the old system used a repeating card grid (the demo's team roster, the pipeline's plan options), this system uses a ruled list or a proof table instead.

### Inputs / Fields
- **Style:** paper fill, hairline border, 2px radius, 16px text (never smaller, to avoid iOS zoom).
- **Focus:** border darkens to ink, a `pencil-wash-strong` glow ring.
- **Labels:** always a real `<label>`, sentence case, graphite, never a placeholder standing in for a label.

### Navigation
The slug line: a sticky header, wordmark (the logo, then "Phiuto" in Literata) at left, plain sentence-case links, the primary CTA at ink, a two-stroke SVG menu icon on mobile (never a Unicode ✕ or ☰ glyph). The current page is underlined, not recoloured. Below 1024px it opens as a full-screen sheet with the tagline set large in Literata at its foot.

### The Checker's Marks (signature component)
The system's one true signature: `Mark` / `Claim` / `SideNote` / `Endnotes` / `Stamp` / `Tick` in `components/Proof.tsx`. A claim in set text can be marked `check` (blue pencil underline, source and date in the margin), `infer` (dotted graphite underline), `cut` (red strike, dims to graphite, a red margin note), or `signal` (a highlighter fill — at most one per proof). A `Stamp` is the checker's rubber stamp, rotated a few degrees, always the one component allowed capitals. All of it renders fully drawn with no JavaScript and under `prefers-reduced-motion`; where JavaScript is available, `RevealController` draws each mark once, in sequence, the first time its proof scrolls into view.

## Do's and Don'ts

### Do:
- **Do** treat pencil blue as meaning "checked against a public source" on every surface, with no exception.
- **Do** put a product figure on `.board` as a `.sheet`; never float it loose on paper.
- **Do** label every illustrative or invented figure "Illustrative" in graphite, beside the number.
- **Do** use the galley (`<Galley>` / `<Claim>` / `<SideNote>` / `<Endnotes>`) for any content that makes a checkable claim.
- **Do** keep every grid track `minmax(0, …)` or `min(Npx, 100%)`; the system is 320px-clean and should stay that way.
- **Do** draw an icon as an inline SVG stroke (the menu icon, the drawn check tick) rather than a Unicode glyph or an icon-font character.
- **Do** show a process as it happens, once, as it comes into view: the rules between steps, a timeline's connectors and a funnel's bars draw themselves (`.flow-rule`, `.flow-vline`, `.flow-bar` under `data-proof="scroll"`), and a stream of pixels (`ProcessFlow`) narrows, waits at the plan's gate and is checked. Pixels stand in for sources: blue held up, grey inferred, red cut.
- **Do** give any figure that loops or auto-plays once it scrolls into view (the plan, the desk, the source graph) a visible "Pause the …" / "Play the …" control (`.btn-quiet`, beside its "Illustrative" label) — WCAG 2.2.2. It renders only when motion actually applies (absent under `prefers-reduced-motion` or before hydration).

### Don't:
- **Don't** put a tracked, uppercase eyebrow label above a heading. This is a hard ban, not a style choice.
- **Don't** use pencil blue, or any accent colour, as a plain call-to-action fill. Primary buttons are ink.
- **Don't** build a page from a grid of identical bordered cards (icon + heading + body). Use a ruled list or a proof table.
- **Don't** animate a section into view on scroll, or fade/slide content in on load. Motion is one grammar: the checker's marks and process lines draw themselves once, per proof, on first view (on a live scout: as each event arrives, above). The two exceptions are deliberate: the entrance (below) and a tab panel fading in when its tab is chosen (feedback for a click).
- **Don't** let the entrance run more than once per session (per tab), at all under `prefers-reduced-motion`, in a background tab, on a deep link, or without a skip. It plays on the first visit to `/` or `/product`: pixels gather into the logo, the red tile floods in, "Phiuto" rises letter by letter, and the logo flies into the nav.
- **Do** let the page answer the entrance, and only on a load where it played (`data-handoff` on `<html>`, set by `lib/intro.ts`, cleared by `Intro` once done): the headline's words rise from a clipped line in turn (`RiseText`, `.rise-w`, the same gesture as the intro's own name), and the nav items settle in behind the landing mark (`.nav-in`). Both are held while the intro plays and run as it lets go, so the intro and the page are one motion, not a splash and then a site. Nothing else fades or slides in.
- **Do** let a process's labels follow it: `ProcessFlow`'s station labels read in ink, with a rule drawn along the strip above, while the stream is at that station. Ink, never the pencil: nothing there is checked against a source.
- **Do**, on a live scout only (*The live scout*, adopted 2026-09-29 as the answer to "a futuristic tool with animations"): draw as the evidence arrives. While a run is live, each real event draws one mark — a pipeline cell lights (an ink rule strokes across it) when its stage starts, a lane's trace extends by one tick per fetch, search or study, a node is drawn on the source map when a page is read (blue only once a source has checked a claim, red when it was refused), counters step in tabular figures, and a `Stamp` lands once when the run is done. Every mark comes from an engine event, never from a timer or `Math.random()`; nothing fades or slides in; a finished or reopened run renders fully drawn and still; under `prefers-reduced-motion` everything renders drawn and the counters simply update. The live feed and the drawing carry one visible "Pause the scout's feed" / "Play" control (WCAG 2.2.2). Everywhere else the once-on-first-view rule stands.
- **Don't** let the live scout's motion leak: no looping idle animation while waiting for an event (a single quiet "waiting for the engine" line instead), no motion on the results once the run is done, and no borrowed "futuristic" styling — dark panels, glow, neon, gradients or glassmorphism — to stand in for liveness. The liveness is the evidence drawing itself.
- **Don't** append a "→" or other glyph to a link or button, join a caption with middle dots ("A · B · C"), or write a "WORD — fragment" label.
- **Don't** use `ink(alpha)` below about 0.62 as a text colour — it fails AA. Muted text is `INK_2` or `GRAPHITE`, never a low ink alpha.


## Proofing-room furniture (2026-10-06)

The hero proof (`components/LeadProof.tsx`) adds: crop marks at the proof's corners (`.crop`, hidden in narrow containers), the board's SVG grid, proofreader's glyphs (tick = checked, caret = inferred, delete sign = cut), galley margin notes aligned to the claim line, and a CSS-only source lens at narrow widths. One authored check pass plays once; reduced motion renders it drawn. No WebGL on the site until an optional completion seal is approved, and then at most one canvas. Contrast and ink values above are the shipped ones; see `docs/PRODUCT-DESIGN-REBUILD-PLAN.md`.
