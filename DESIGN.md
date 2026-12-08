---
name: ML Training Platform
description: A self-hosted data and ML workbench whose every dataset, run and job is identified like a wire in a harness.
colors:
  enamel-ground: "#e8ecf0"
  enamel-surface: "#f6f8fa"
  enamel-raised: "#fbfcfd"
  hairline: "#cbd3db"
  control-edge: "#6d7a87"
  ink: "#14202b"
  ink-muted: "#435260"
  ink-faint: "#55636f"
  rail-ink-blue: "#14232f"
  rail-active: "#2b4659"
  action-blue: "#1f4e79"
  selection-violet: "#5b3fc4"
  selection-tint: "#e8e3f9"
  state-ok: "#1b6e35"
  state-warn: "#7a4f00"
  state-err: "#a8261e"
  band-black: "#22272d"
  band-brown: "#8b5a3c"
  band-red: "#c4473a"
  band-orange: "#e08a2e"
  band-yellow: "#e3c23a"
  band-green: "#4c9a5b"
  band-blue: "#3c74c4"
  band-teal: "#2e9aa3"
  band-grey: "#8a949e"
  band-white: "#ffffff"
typography:
  headline:
    fontFamily: "Noto Sans Variable, Noto Sans Thai Variable, Noto Sans SC Variable, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.3
  title:
    fontFamily: "Noto Sans Variable, Noto Sans Thai Variable, Noto Sans SC Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontFamily: "Noto Sans Variable, Noto Sans Thai Variable, Noto Sans SC Variable, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Noto Sans Variable, Noto Sans Thai Variable, Noto Sans SC Variable, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 600
    lineHeight: 1.55
rounded:
  sm: "3px"
  md: "6px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.action-blue}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "36px"
  button-default:
    backgroundColor: "{colors.enamel-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "36px"
  nav-item-active:
    backgroundColor: "{colors.rail-active}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    height: "40px"
  table-row-selected:
    backgroundColor: "{colors.selection-tint}"
    textColor: "{colors.ink}"
---

# Design System: ML Training Platform

## Overview

**Creative North Star: "The Wire Harness"**

A factory team identifies every cable by a short number and a band of colours that never changes between the drawing, the panel and the maintenance sheet. This system gives every dataset version, run and job the same treatment: a permanent number such as DS-014, its plain name, and a three-band colour tag that follows it everywhere and becomes that run's colour in every chart. The product is a working tool for people who sit at it for hours, so the shell is standard and quiet and the identity system carries the personality.

The mood is an enamel-grey workbench under office light: cool, even, dense where data needs to be dense, and never decorative. Navigation, buttons, tables and inputs are the ones people already know. The world supplies four things only: type, palette, density and the identity bands.

**Key Characteristics:**
- Identity first: number, name and band tag travel together; the band is never the only carrier of meaning.
- Cool enamel ground with a deep ink-blue rail; colour is reserved for identity, state and the current selection.
- Dense tables with tabular figures aligned on the digit.
- Thai, English and Chinese are equal: one type family covers all three scripts and no text is set below 13px.

## Colors

A restrained cool-grey field with one committed rail colour, ten identity colours, one reserved selection violet and three state colours.

### Primary
- **Rail Ink Blue** (#14232f): the full-height navigation rail. It is the one large committed field on the screen.
- **Action Blue** (#1f4e79): the single primary action on a screen, such as Upload CSV.

### Secondary
- **Selection Violet** (#5b3fc4): reserved for what the user has selected, keyboard focus and the caret. Nothing else may use it.

### Tertiary
- **Identity Bands** (black #22272d, brown #8b5a3c, red #c4473a, orange #e08a2e, yellow #e3c23a, green #4c9a5b, blue #3c74c4, teal #2e9aa3, grey #8a949e, white #ffffff): the ten insulation colours. Each digit of an item's number is one band, so DS-014 reads black, brown, yellow.

### Neutral
- **Enamel Ground** (#e8ecf0): the page behind everything.
- **Enamel Surface** (#f6f8fa): panels and the top bar.
- **Enamel Raised** (#fbfcfd): buttons and inputs.
- **Hairline** (#cbd3db): decorative rules between rows.
- **Control Edge** (#6d7a87): borders of buttons and inputs, 3.9:1 on the surface.
- **Ink** (#14202b), **Ink Muted** (#435260), **Ink Faint** (#55636f): text at 15.5, 7.5 and 5.8 to 1 on the surface.

### State
- **OK Green** (#1b6e35), **Warning Amber** (#7a4f00), **Error Red** (#a8261e): always paired with an icon and text, never alone.

### Named Rules
**The Reserved Violet Rule.** Violet means "this is yours right now": selection, focus, caret. It never decorates.
**The Band Is Never Alone Rule.** A colour tag always sits beside its printed number and name. Someone who cannot tell the bands apart loses nothing.
**The Not-A-State Rule.** Identity colours and state colours are never mixed: a band does not mean success, and a green state is never used as an identity.

A dark theme exists with the same roles on a deep blue-black ground (#0e1821); every pair was checked for contrast in both themes.

## Typography

**Font family:** Noto Sans Variable, with Noto Sans Thai Variable and Noto Sans SC Variable, falling back to the system UI font. All three are bundled in the app, so nothing is fetched from the internet.

**Character:** A neutral workhorse with full Latin, Thai and Simplified Chinese coverage, so a mixed-language screen stays one voice. Numerals are tabular everywhere.

### Hierarchy
- **Headline** (600, 1.5rem, 1.3): the page title, one per screen.
- **Title** (600, 1rem, 1.3): panel and section headings.
- **Body** (400, 0.875rem, 1.55): table cells, descriptions. Line length stays under 68ch.
- **Label** (600, 0.8125rem, 1.55): column headers and identity numbers. 13px is the floor for any text, because Thai vowel and tone marks and Chinese strokes collapse below it.

### Named Rules
**The Thirteen Pixel Rule.** No text, in any language, is set smaller than 0.8125rem.

## Layout

A fixed left rail (232px, collapsible to 56px) beside a column made of a 48px top bar and a scrolling main area. The main area uses the full width, so wide tables are never boxed in. The first screen divides into the dataset list (about 65%) and a "Running now" panel (about 35%). Spacing follows a 4px scale; the shell holds at 1024px and mobile is out of scope for v1. Tables use a fixed layout with the name column taking the remaining width, so long names truncate with an ellipsis and show in full on hover.

## Elevation & Depth

Flat by default. Depth comes from tone: ground, surface and raised surface step by a few lightness points, and hairlines separate rows. The only shadow is the pop-over shadow (`0 8px 20px -6px rgb(20 32 43 / 0.3), 0 1px 3px rgb(20 32 43 / 0.2)`) for menus and the skip link.

## Shapes

Small, practical corners: 3px for tags and 6px for buttons, inputs and panels. Borders are always full rectangles. Identity bands are square-ended bars 6px wide and 16px tall with a faint inner outline so the white band is visible on a light ground.

## Components

### Buttons
- **Shape:** 6px corners, 36px high, 16px side padding.
- **Primary:** Action Blue with white text, used once per screen.
- **Default:** raised surface with a Control Edge border; hover darkens to the ground tone.
- **Disabled:** dashed border, faint text and a tooltip saying why ("Not available yet in this build").

### Navigation
A dark rail of five items with a 20px line icon and a label. The active item sits on a lighter blue field with white bold text and `aria-current`. Collapsed, only icons remain and labels become tooltips.

### Tables
Header row in Label style over a strong rule; body rows divided by hairlines; numbers right-aligned in tabular figures. A selected row takes the Selection Tint fill and a one-pixel violet outline.

### Identity Band (signature component)
Three vertical bars followed by the printed number and the name. The bars are a reversible encoding of the number, hidden from assistive technology because the text carries the same information. See `frontend/src/lib/idcode.ts`.

### Empty states
A dashed outline, a line icon, a plain title and one sentence of guidance. They say what will appear here and what to do, never a mascot or a decoration.

## Do's and Don'ts

### Do:
- **Do** show the printed number and name with every identity band.
- **Do** pair every state colour with an icon and text.
- **Do** use Selection Violet only for selection, focus and the caret.
- **Do** write all user-facing text in `frontend/src/lib/i18n/*.json` and keep the three languages in step.
- **Do** keep text at 0.8125rem or larger, and tabular figures in every number column.

### Don't:
- **Don't** use a dark notebook or IDE shell with a single accent colour as the default look.
- **Don't** let identity colours stand alone as the only way to tell two items apart.
- **Don't** add decoration to the shell: no gradients, no glow, no card grids as page structure.
- **Don't** use hard offset shadows or a bar down one side of a box.
- **Don't** invent a logo or mascot; the name is set in text.
