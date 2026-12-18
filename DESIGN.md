---
version: alpha
name: Fumbo
description: A dark, dense, square interface for an AI agent that turns documents and web pages into linked data tables, and for exploring those tables as charts, tables and plain-language answers.
colors:
  primary: "#EFEFEF"
  on-primary: "#0B0B0B"
  primary-hover: "#FFFFFF"
  accent: "#338CED"
  on-accent: "#0B0B0B"
  accent-tint: "#338CED26"
  surface: "#0B0B0B"
  surface-panel: "#111111"
  surface-inset: "#121212"
  surface-row-hover: "#141414"
  surface-card: "#171717"
  surface-card-hover: "#1A1A1A"
  surface-control-hover: "#1D1D1D"
  on-surface: "#EFEFEF"
  on-surface-muted: "#B4B4B4"
  on-surface-subtle: "#8A8A8A"
  line-faint: "#1C1C1C"
  line: "#262626"
  line-strong: "#3A3A3A"
  axis: "#474747"
  gridline: "#222222"
  baseline: "#2A2A2A"
  control-off: "#333333"
  scrim: "#000000B3"
  series-1: "#338CED"
  series-2: "#E76624"
  series-3: "#00A888"
  series-4: "#D28E05"
  series-5: "#E24D8B"
  series-6: "#0AAC23"
  series-7: "#9887EF"
  series-8: "#EB6263"
  ramp-1: "#1757AC"
  ramp-2: "#2370CD"
  ramp-3: "#338CED"
  ramp-4: "#6AABF1"
  ramp-5: "#9DC8F7"
  up: "#338CED"
  down: "#EB6263"
  good: "#0AAC23"
  warning: "#FBB315"
  on-warning: "#0B0B0B"
  warning-tint: "#FBB31526"
  serious: "#F18A59"
  critical: "#DC3C3D"
  critical-strong: "#D13839"
  on-critical: "#FFFFFF"
typography:
  headline-display:
    fontFamily: Geist
    fontSize: 28px
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Geist
    fontSize: 24px
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: -0.025em
  headline-md:
    fontFamily: Geist
    fontSize: 16px
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: -0.01em
  title-sm:
    fontFamily: Geist
    fontSize: 14px
    fontWeight: 600
    lineHeight: 1.4
  body-md:
    fontFamily: Geist
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: Geist
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
  label-md:
    fontFamily: Geist
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.5
  caption:
    fontFamily: Geist
    fontSize: 12px
    fontWeight: 400
    lineHeight: 1.45
  label-sm:
    fontFamily: Geist
    fontSize: 11px
    fontWeight: 500
    lineHeight: 1.4
  table-header:
    fontFamily: Geist
    fontSize: 11px
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: 0.04em
  eyebrow:
    fontFamily: Geist Mono
    fontSize: 11px
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: 0.08em
  figure-lg:
    fontFamily: Geist Mono
    fontSize: 24px
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: -0.02em
    fontFeature: '"zero" 1, "tnum" 1'
  figure-md:
    fontFamily: Geist Mono
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: '"zero" 1, "tnum" 1'
  figure-sm:
    fontFamily: Geist Mono
    fontSize: 11px
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: '"zero" 1, "tnum" 1'
  axis-tick:
    fontFamily: Geist Mono
    fontSize: 10px
    fontWeight: 400
    lineHeight: 1.2
    fontFeature: '"zero" 1, "tnum" 1'
rounded:
  none: 0px
  sm: 2px
  md: 4px
  full: 9999px
spacing:
  xxs: 2px
  xs: 4px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
  2xl: 24px
  3xl: 32px
  gutter: 8px
  section-gap: 18px
  card-padding: 16px
  page-padding-x: 28px
  page-padding-top: 22px
  page-padding-bottom: 56px
  header-padding-x: 24px
  sidebar-width: 224px
  sidebar-collapsed-width: 56px
  search-width: 300px
  control-height: 32px
  input-height: 36px
  row-height: 36px
  row-height-dense: 30px
  design-width: 1440px
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 180ms
    delay: 0ms
    timingFunction: ease-out
  scrim-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: ease-out
  content-enter:
    duration: 500ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
  content-stagger:
    duration: 500ms
    delay: 50ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
  chart-draw:
    duration: 1400ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0.6, 0.2, 1)
  chart-grow:
    duration: 600ms
    delay: 20ms
    timingFunction: cubic-bezier(0.2, 0.7, 0.2, 1)
  figure-count:
    duration: 1100ms
    delay: 0ms
    timingFunction: cubic-bezier(0.33, 1, 0.68, 1)
  live-pulse:
    duration: 1600ms
    delay: 0ms
    timingFunction: ease-in-out
  working-dots:
    duration: 1200ms
    delay: 150ms
    timingFunction: ease-in-out
  progress-sweep:
    duration: 1800ms
    delay: 0ms
    timingFunction: ease-in-out
  skeleton-shimmer:
    duration: 1400ms
    delay: 0ms
    timingFunction: linear
  spinner:
    duration: 900ms
    delay: 0ms
    timingFunction: linear
components:
  app-sidebar:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.body-sm}"
    width: "{spacing.sidebar-width}"
    padding: 10px
  app-header:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.body-sm}"
    height: 52px
    padding: "{spacing.header-padding-x}"
  nav-item:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    height: 32px
    padding: 9px
  nav-item-active:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
  nav-section-label:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.eyebrow}"
  page-title:
    textColor: "{colors.on-surface}"
    typography: "{typography.headline-lg}"
  page-subtitle:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.body-sm}"
  section-eyebrow:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.eyebrow}"
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.sm}"
    height: "{spacing.control-height}"
    padding: 12px
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
    textColor: "{colors.on-primary}"
  button-secondary:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    height: "{spacing.control-height}"
    padding: 12px
  button-secondary-hover:
    backgroundColor: "{colors.surface-control-hover}"
    textColor: "{colors.on-surface}"
  button-ghost:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    height: "{spacing.control-height}"
    padding: 12px
  button-ghost-hover:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
  button-accent:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    typography: "{typography.label-md}"
    rounded: "{rounded.sm}"
    height: "{spacing.control-height}"
    padding: 12px
  button-danger:
    backgroundColor: "{colors.critical-strong}"
    textColor: "{colors.on-critical}"
    typography: "{typography.label-md}"
    rounded: "{rounded.sm}"
    height: "{spacing.control-height}"
    padding: 12px
  button-small:
    typography: "{typography.caption}"
    height: 26px
    padding: 9px
  input:
    backgroundColor: "{colors.surface-inset}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    height: "{spacing.input-height}"
    padding: 10px
  input-placeholder:
    textColor: "{colors.on-surface-subtle}"
  field-label:
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.label-md}"
  field-hint:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.caption}"
  search-field:
    backgroundColor: "{colors.surface-inset}"
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    width: "{spacing.search-width}"
    height: 30px
    padding: 9px
  toggle-on:
    backgroundColor: "{colors.accent}"
    rounded: "{rounded.full}"
    width: 34px
    height: 20px
  toggle-off:
    backgroundColor: "{colors.control-off}"
    rounded: "{rounded.full}"
    width: 34px
    height: 20px
  segmented-option:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.caption}"
    rounded: "{rounded.sm}"
    height: 26px
    padding: 9px
  segmented-option-selected:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
  chip:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.sm}"
    padding: 7px
  count-badge:
    backgroundColor: "{colors.warning}"
    textColor: "{colors.on-warning}"
    typography: "{typography.figure-sm}"
    rounded: "{rounded.sm}"
    padding: 6px
  card:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    padding: "{spacing.card-padding}"
  card-hover:
    backgroundColor: "{colors.surface-card-hover}"
  card-title:
    textColor: "{colors.on-surface}"
    typography: "{typography.title-sm}"
  stat-tile:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
    typography: "{typography.figure-lg}"
    rounded: "{rounded.md}"
    padding: 14px
  stat-tile-label:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.caption}"
  delta-up:
    textColor: "{colors.up}"
    typography: "{typography.figure-sm}"
  delta-down:
    textColor: "{colors.down}"
    typography: "{typography.figure-sm}"
  table-header-cell:
    backgroundColor: "{colors.surface-inset}"
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.table-header}"
    height: 30px
    padding: 12px
  table-cell:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-sm}"
    height: "{spacing.row-height}"
    padding: 12px
  table-cell-number:
    textColor: "{colors.on-surface}"
    typography: "{typography.figure-md}"
  table-cell-dense:
    typography: "{typography.caption}"
    height: "{spacing.row-height-dense}"
    padding: 12px
  table-row-hover:
    backgroundColor: "{colors.surface-row-hover}"
  cell-changed:
    backgroundColor: "{colors.warning-tint}"
    textColor: "{colors.on-surface}"
  cell-selected:
    backgroundColor: "{colors.accent-tint}"
    textColor: "{colors.on-surface}"
  status-running:
    backgroundColor: "{colors.accent}"
    rounded: "{rounded.full}"
    size: 7px
  status-waiting-for-approval:
    backgroundColor: "{colors.warning}"
    rounded: "{rounded.sm}"
    size: 7px
  status-completed:
    backgroundColor: "{colors.good}"
    rounded: "{rounded.sm}"
    size: 7px
  status-failed:
    backgroundColor: "{colors.critical}"
    rounded: "{rounded.sm}"
    size: 7px
  status-timed-out:
    textColor: "{colors.serious}"
    rounded: "{rounded.sm}"
    size: 7px
  status-waiting-to-start:
    textColor: "{colors.on-surface-subtle}"
    rounded: "{rounded.full}"
    size: 7px
  status-label:
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.body-sm}"
  tooltip:
    backgroundColor: "{colors.surface-panel}"
    textColor: "{colors.on-surface}"
    typography: "{typography.caption}"
    rounded: "{rounded.md}"
    padding: 10px
  popover:
    backgroundColor: "{colors.surface-panel}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    width: 380px
  dialog:
    backgroundColor: "{colors.surface-panel}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-md}"
    rounded: "{rounded.md}"
    width: 480px
    padding: 16px
  dialog-title:
    textColor: "{colors.on-surface}"
    typography: "{typography.headline-md}"
  dialog-scrim:
    backgroundColor: "{colors.scrim}"
  toast:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.md}"
    padding: 12px
  avatar:
    backgroundColor: "{colors.line}"
    textColor: "{colors.on-surface}"
    typography: "{typography.label-sm}"
    rounded: "{rounded.full}"
    size: 24px
  ask-question:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-md}"
    rounded: "{rounded.md}"
    padding: 12px
  ask-answer:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    typography: "{typography.body-md}"
  ask-trace-step:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.caption}"
  run-log-line:
    textColor: "{colors.on-surface-muted}"
    typography: "{typography.figure-sm}"
  run-log-time:
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.figure-sm}"
  chart-surface:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.on-surface-subtle}"
    typography: "{typography.axis-tick}"
  chart-gridline:
    backgroundColor: "{colors.gridline}"
    size: 1px
  chart-baseline:
    backgroundColor: "{colors.baseline}"
    size: 1px
  chart-crosshair:
    backgroundColor: "{colors.axis}"
    size: 1px
  chart-series-1:
    backgroundColor: "{colors.series-1}"
  chart-series-2:
    backgroundColor: "{colors.series-2}"
  chart-series-3:
    backgroundColor: "{colors.series-3}"
  chart-series-4:
    backgroundColor: "{colors.series-4}"
  chart-series-5:
    backgroundColor: "{colors.series-5}"
  chart-series-6:
    backgroundColor: "{colors.series-6}"
  chart-series-7:
    backgroundColor: "{colors.series-7}"
  chart-series-8:
    backgroundColor: "{colors.series-8}"
  chart-ordered-1:
    backgroundColor: "{colors.ramp-1}"
  chart-ordered-2:
    backgroundColor: "{colors.ramp-2}"
  chart-ordered-3:
    backgroundColor: "{colors.ramp-3}"
  chart-ordered-4:
    backgroundColor: "{colors.ramp-4}"
  chart-ordered-5:
    backgroundColor: "{colors.ramp-5}"
  chart-bar:
    backgroundColor: "{colors.series-1}"
    rounded: "{rounded.sm}"
  divider:
    backgroundColor: "{colors.line}"
    size: 1px
  divider-faint:
    backgroundColor: "{colors.line-faint}"
    size: 1px
  border-hover:
    backgroundColor: "{colors.line-strong}"
    size: 1px
  status-serious-text:
    textColor: "{colors.serious}"
    typography: "{typography.caption}"
  status-critical-text:
    textColor: "{colors.down}"
    typography: "{typography.caption}"
---

# Fumbo

This file guides every screen of the Fumbo web app. The tokens above are the exact values; the sections below say when and how to use them. The design was worked out in a clickable prototype: pictures of the main screens are in `@design/screens/home.png` and the other files in `design/screens/`, and the logo files and their rules are in `@design/brand/README.md`.

## Overview

Fumbo is a tool for people who work with figures: analysts and the admins who feed them data. An AI agent reads documents and web pages, stores what it finds in linked tables, and asks an admin before it changes anything that matters. Explorers then browse the tables on dashboards and ask questions in plain language.

The interface should feel like a **financial terminal that anyone can read**: dark, dense and precise, but never cryptic.

- **Dense, not cramped.** Show a lot at once: four to six stat tiles in a row, tables with 36 px rows, charts packed into a grid with 8 px gutters. Whitespace comes from consistent gaps, not from large empty areas.
- **Square and quiet.** Near-black neutrals with no tint, hairline borders, 2 px and 4 px corners, no gradients on surfaces and almost no shadow. The data supplies the colour.
- **Figures first.** Every number is set in Geist Mono with tabular figures and a slashed zero, so columns line up and 0 is never mistaken for O.
- **Plain language everywhere.** No screen shows SQL, column types, IDs or code-style names, not even to admins. Fumbo describes what it is about to do in words.
- **Alive where work happens.** Runs show their progress as it happens: what the agent is doing now, the values it has read, a running log. Everything else is still.
- **People stay in control.** Approvals, rollback and provenance are part of the design, not hidden settings. A person can always see what changed, where a value came from, and undo it.

Desktop first, designed at 1440 px wide. The app is dark only.

## Colors

The palette has four jobs, and a colour never crosses from one job to another.

**Ground and text: neutral greys with no tint.**

- **Surface (#0B0B0B):** the page, the sidebar and the header.
- **Panel (#111111):** layers that float: popovers, dialogs, menus, tooltips.
- **Inset (#121212):** inputs, the search field and table header rows; slightly darker than the card they sit in.
- **Card (#171717):** cards, charts and tables. Hover lifts a clickable card to #1A1A1A, a control to #1D1D1D, and a table row to #141414.
- **Lines:** #262626 for borders and dividers, #1C1C1C for the faint lines that separate the sidebar and header from the page, #3A3A3A for the border of a hovered card. Chart grid lines are #222222, dashed, over a solid #2A2A2A baseline; the axis and crosshair are #474747.
- **Text:** #EFEFEF for primary text (15.6:1 on a card), #B4B4B4 for secondary text and inactive navigation, #8A8A8A for hints, labels, axis ticks and timestamps (5.2:1 on a card, the lowest contrast text may have).
- **Primary (#EFEFEF on #0B0B0B):** the main action is a near-white button, brightening to pure white on hover. There is one primary button per view.

**Accent: blue (#338CED).** Blue marks what is live or selected: a running task, the current step, the toggle that is on, the focus ring, a selected cell (with a 15% blue tint). It is also chart series 1 and the colour for "up". It is never decoration.

**Chart series: eight hues in a fixed order.** Blue #338CED, orange #E76624, aqua #00A888, yellow #D28E05, magenta #E24D8B, green #0AAC23, violet #9887EF, red #EB6263. Series take colours in this order, by the entity they show, not by rank: a filter that hides a series never recolours the others. Every neighbouring pair is distinguishable for colour-blind readers on the card colour. A ninth series is never a new colour; fold the rest into "Other" or split into small multiples.

**Ordered series: one hue, dark to light.** When the categories have an order, such as Treasury bill tenors from 91 days to 20 years, use the blue ramp #1757AC, #2370CD, #338CED, #6AABF1, #9DC8F7 instead of the series colours.

**Change: blue up, red down.** Gains are #338CED and losses are #EB6263, always with an arrow (↗ ↘) and a sign (+ or −), so the direction never depends on colour alone. Red here means "down", not "bad".

**Status: kept apart, always with a word.** Good #0AAC23, warning #FBB315, serious #F18A59, critical #DC3C3D. Status colours mark run states, approvals waiting (the amber count badge in the sidebar), failures and timeouts. A status colour always comes with a shape and a word. Good shares its green with series 6; that is the only overlap between the two sets. A changed value waiting for approval sits on a 15% amber tint. The danger button uses a slightly deeper red, #D13839, so its white label passes AA.

## Typography

One family in two cuts: **Geist** for words and **Geist Mono** for every figure. Self-host both; don't rely on a font CDN in production.

- **Page title (headline-lg):** 24 px semibold, tight tracking. One per page, with a 13 px subtitle in hint grey beneath it that says what the page holds.
- **Display (headline-display):** 28 px, only on the sign-in and setup pages.
- **Section and dialog titles (headline-md):** 16 px semibold. Card titles (title-sm) are 14 px semibold.
- **Body:** 14 px is the base for reading text, answers and dialogs (body-md). 13 px is the workhorse for tables, navigation, buttons and forms (body-sm, label-md for button and field labels).
- **Small text:** 12 px for captions, hints and dense tables; 11 px medium for chips and labels.
- **Eyebrows (eyebrow):** Geist Mono 11 px, uppercase, 0.08 em tracking, in hint grey, for section labels such as "ADMIN" in the sidebar or "NOW" on a live run.
- **Table headers (table-header):** 11 px medium, uppercase, 0.04 em tracking, on the inset colour.
- **Figures:** Geist Mono with `font-feature-settings: "zero" 1, "tnum" 1` everywhere a number appears: 24 px medium for stat tiles (figure-lg), 13 px in tables (figure-md), 11 px for deltas, log times and counts (figure-sm), 10 px for axis ticks (axis-tick). Numbers in tables are right-aligned so decimals line up.

Three weights only: 400 for reading, 500 for labels, buttons and figures, 600 for titles. No italics, no all-caps sentences.

## Layout

**The shell.** A left sidebar 224 px wide holds the logo, the explorer links (Home, Data tables, Dashboards, Ask), then, for admins, an "ADMIN" eyebrow and Tasks, Runs, Approvals, Access and Settings; the superuser also sees Users. The signed-in person sits at the bottom with a sign-out button. Explorers never see the admin links. When space is short, the sidebar collapses to 56 px and shows the mark alone. A header row runs along the top of the content: breadcrumbs on the left; on the right, a 300 px search field, the notifications bell and an "Ask" button.

**The page.** Content is padded 22 px at the top, 28 px at the sides and 56 px at the bottom. Sections are 18 px apart. Card grids use an 8 px gutter and reflow by minimum width rather than fixed columns. Data screens use the full width; forms and settings sit in a single column no wider than 720 px.

**Spacing.** A tight scale in 2 px steps at the small end (2, 4, 6, 8) and 4 px steps above (12, 16, 24, 32). Inside components, gaps of 6 to 10 px between an icon and its label or between related items are normal. Cards are padded 16 px; stat tiles 14 px.

**Sizes.** Buttons are 32 px tall (26 px small), inputs 36 px, table rows 36 px (30 px dense), table header rows 30 px.

## Elevation & Depth

The design is flat. Hierarchy comes from three tonal steps (surface, panel, card) and 1 px lines, not from shadow.

Shadows appear only on layers that float above the page, and they are dark and soft:

- **Tooltips:** `0 8px 24px rgba(0,0,0,.5)`.
- **Popovers, menus and toasts:** `0 16px 40px rgba(0,0,0,.6)`.
- **Dialogs:** `0 24px 64px rgba(0,0,0,.7)`, with a 70% black scrim behind them and a #2E2E2E border.

In charts, overlapping marks such as dots on a line get a 2 px ring in the card colour so they stay separate.

## Shapes

**Architectural and tight.** Controls (buttons, inputs, chips, badges, navigation items, the top corners of bars) use a 2 px radius. Containers (cards, panels, dialogs, popovers, toasts, tooltips) use 4 px. Nothing is rounder, with three exceptions that are full circles: avatars, toggle switches and dot-shaped status marks.

Borders are 1 px. Icons are line icons on a 24 px grid with a 2 px stroke and round caps and joins, shown at 14 to 15 px.

The logo is the ∫± mark with the name fumbo beside it; in a square space (the collapsed sidebar, avatars, the favicon) the mark stands alone. Use the files in `design/brand/` and follow `@design/brand/README.md`.

## Motion & Micro-interaction

Motion has one job: to show that something is happening or has changed. It is quick everywhere except where the agent is working, and every animation stops when `prefers-reduced-motion` is set.

- **Feedback:** hover and pressed states change colour in 150 ms (state-change). Toggles slide in the same time.
- **Floating layers:** popovers, menus, toasts and dialogs enter in 180 ms from 4 px above and 98% scale (surface-enter); the scrim fades in over 200 ms. They leave without animation.
- **Page content:** on first load, sections rise 8 px and fade in over 500 ms, each 50 ms after the last (content-enter, content-stagger). Not on every update.
- **Charts:** lines draw from left to right over 1.4 s (chart-draw); bars grow from the baseline over 600 ms, 20 ms apart (chart-grow). Stat-tile figures count up over 1.1 s, easing out (figure-count).
- **Live work only:** a running task's blue dot pulses every 1.6 s with an expanding ring (live-pulse); three small dots bounce after "Running" (working-dots); progress bars carry a blue sweep (progress-sweep); loading placeholders shimmer (skeleton-shimmer); spinners turn once every 900 ms. The live run screen types out the current action with a blinking caret and fills in one dot for every value the agent reads from each page.

Animate only `transform` and `opacity` (and colour for state changes). With reduced motion on, show the end state at once; the live run shows a still snapshot and a "Play the run" button.

## Voice & Content Strategy

- **Tone of voice:** plain, precise and calm. Write the way a careful analyst would explain something to a colleague. No exclamation marks, no hype, no apologies, no jokes.
- **Plain language, always:** never show SQL, queries, column types, IDs, table or column names in code style, or error stack traces. Describe a column by what it holds and how it is written ("number, 4 decimals", "the day it applies to"). Name tables as people say them: "Exchange rates", not `exchange_rates`.
- **Capitalisation:** sentence case for every heading, button, label, menu item and table header (headers are then set in capitals by style, not typed that way). British English spelling: colour, organise, cancelled.
- **Terminology:** *data table* (not dataset, entity or schema); *task* is what to read and when; a *run* is one go of a task; an *approval* is a change waiting for an admin; a *source* is the document or page a task reads; the *watched folder* is where new files arrive. Roles are *superuser*, *admin* and *explorer*. The agent is called *Fumbo* in the interface ("Fumbo wants to create a table"), never "the AI", "the bot" or "the model". *Roll back* is the verb and *rollback* the noun; *re-run* has a hyphen.
- **Run states, exactly these words:** Waiting to start, Running, Waiting for approval, Completed, Failed, Rolled back, Cancelled, Timed out.
- **Button and action labels:** a verb phrase naming the outcome: "Run now", "Re-run", "Edit task", "Roll back run", "Approve", "Reject", "Give feedback", "Pin to dashboard", "Create task". Never "OK", "Submit" or "Yes".
- **Approvals:** the title says what will happen in words: "Create a table: Exchange rates", "Correct 4 exchange rates for 11 December", "Remove the Notes column from Domestic debt". The body shows the values as they are stored now beside what the source says, names the page they came from, and says what happens if the approval times out.
- **Empty, loading and error states:** say what belongs here and how to get it ("No runs yet. Runs appear here when a task starts."). Errors say what failed and what to do next ("The source page could not be reached. Re-run when the site is back."), never just "Something went wrong".
- **Numbers, dates and units:** a currency code, a space, then the figure: "KES 129.41". Commas for thousands, a real minus sign (−), a plus sign on positive changes, and a fixed number of decimals per column. Percentages take no space ("7.910%"); changes in a rate are in percentage points. Dates are day, month, year: "18 Dec 2026", with the weekday and a 24-hour time in East Africa Time where timing matters ("Fri 18 Dec 2026, 15:30 EAT"). Relative times for things in motion ("42 min left", "Updated 10:42"). Full timestamps (2026-12-12 15:30 EAT) only in provenance details.

## Components

Each component below has tokens in the front matter; the notes cover what tokens cannot say. Borders are 1 px in the line colour unless stated.

**Buttons.** Primary (near-white, one per view), secondary (card colour with a line border), ghost (no fill, muted text; for toolbars and low-priority actions), accent (blue; only for "Run now"-type actions on live work, rarely) and danger (deep red; for "Roll back run" and "Delete" in a confirming dialog only). 13 px text, 12 px side padding, an optional 14 px icon 7 px before the label. Disabled buttons drop to 40% opacity and keep their label.

**Inputs and forms.** Inputs sit on the inset colour with a line border and a 2 px radius. Labels are above the field in muted 13 px medium; hints below in 12 px hint grey. Focus shows a 2 px blue ring offset by 2 px on every interactive element; never remove the focus outline without replacing it. Errors put a critical-red border on the field and a sentence below it saying what to fix. Switches are real buttons with `aria-pressed`: a blue track with a near-black knob when on, a #333333 track with a grey knob when off.

**Navigation.** Sidebar items are 32 px tall with a 15 px icon and 13 px label, muted until hovered or current; the current page has the card fill and full-brightness text. Badges at the end of an item: an amber count for approvals waiting, and a pulsing blue dot with "1 live" on Runs while a run is going.

**Cards and stat tiles.** Cards hold one thing each: a chart, a table, a list. A card title (14 px semibold) and an optional hint-grey subtitle sit at the top left; actions at the top right as small ghost buttons. Stat tiles show a label (12 px hint), the figure (Geist Mono 24 px), a delta with an arrow and sign, and a one-line context in hint grey ("Mean rate · CBK bulletin").

**Tables.** Full width inside a card, header row on the inset colour, rows divided by 1 px lines, no zebra stripes, a #141414 hover. Text columns align left, figures align right in Geist Mono, codes (USD, KE0000001234) in muted mono before the name. Changed values awaiting approval sit on the amber tint; selected cells on the blue tint. Long tables get a sticky header; wide tables scroll inside the card.

**Run status.** A 7 px mark, then the word, never colour alone. Running: a blue circle that pulses, followed by three bouncing dots. Waiting for approval: an amber square. Completed: a green square. Failed: a red square. Timed out: a square outlined in serious orange. Waiting to start: a circle outlined in hint grey. Cancelled: a short grey dash. Rolled back: the ↺ glyph.

**Provenance.** Hovering any stored value opens a tooltip with the data table and column, whether the value was revised, the source and its date, when it was retrieved, and the run that stored it. Every figure in the app can be traced this way.

**Approvals.** An approval card has a kind label (New table, Revised figures, Remove data), the plain-language title, the countdown until it times out, the change itself (a column list for a new table; stored and new values side by side for revised figures), then "Give feedback", "Reject" and "Approve" at the bottom right.

**The live run.** The busiest screen. A "Now" card shows the current action typed out, with the page being read and a dot wave beneath it; a chart fills one dot per value found on each page of the source (blue new, grey already stored, amber revised, amber ring needs approval); the agent's plan ticks off step by step; a log scrolls with a mono timestamp and a glyph per line (› reading, ✓ done, ! retrying, ⏸ waiting); counters show rows added, already stored, revised and needing approval.

**Ask.** The question sits in a card-coloured bubble on the right. The answer comes back on the page ground: first the trace of what Fumbo looked at, as hint-grey lines ("› Looked in Treasury bill auctions", "› Read 27 rows"), then the answer in 14 px text, then any stat, chart or table it produced, each with "Pin to dashboard". Suggested follow-ups are chips. The prompt input can mention a data table with @.

**Overlays.** Tooltips, popovers and menus use the panel colour with a line border; dialogs add a header row with the title and a close button, and a footer row with the actions on the right. Toasts are inverted (near-white with dark text) at the top right and disappear after about 4 s.

### Charts

- One axis only. Never a dual-axis chart; two measures of different scale get two charts or small multiples.
- Lines are 2 px with round joins; an area chart fills beneath its line at 12% opacity of the series colour. The latest value is labelled at the end of the line.
- Bars have 2 px rounded tops and a flat base, take 56% of their slot when there are 14 bars or fewer and the full slot less a 2 px gap when there are more. To highlight the latest bar, show the earlier bars at 60% opacity.
- Grid lines are dashed #222222 over a solid #2A2A2A baseline; axis ticks are Geist Mono 10 px in hint grey. Keep grid lines few, about four.
- Every chart has a hover layer: a 1 px #474747 crosshair and a tooltip on line and area charts, a per-mark tooltip on bars and dots.
- Two or more series always get a legend above the plot (a 10 × 2 px line or 8 px square per series); up to four series may also be labelled directly at the end of their lines.
- Prefer bars, lines and tables. No pie charts, 3D or gradients in data marks.
- Every chart can be shown as a table.

## Do's and Don'ts

- Do use one primary button per view, and make it the action the person most likely came to take.
- Do set every figure in Geist Mono with tabular figures and a slashed zero.
- Do pair every status colour with a shape and a word.
- Do describe every change Fumbo proposes in plain words, with the values before and after.
- Do keep blue for what is live, selected or going up; let the data supply the rest of the colour.
- Do show focus with the 2 px blue ring on everything a keyboard can reach.
- Don't show SQL, column types, IDs or code-style names anywhere, admins included.
- Don't tint the ground or the greys, and don't put gradients or pictures behind content; the ground is neutral near-black.
- Don't round anything more than 4 px, except avatars, toggles and dot marks.
- Don't use the amber, orange or red status colours as chart series, or series colours as status marks (the green shared by series 6 and "good" is the one exception).
- Don't animate anything that isn't loading, live or just changed, and don't animate when reduced motion is on.
- Don't use the name fumbo without the mark, or type it in Geist instead of using the logo.
