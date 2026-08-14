---
name: NeckGuard Desktop UI
description: Compact Windows posture-coaching surfaces for preview, status, settings, and micro breaks.
design_source: "Local catalog raycast/DESIGN.md, adapted for an existing Windows desktop utility"
colors:
  canvas: "#0D1117"
  panel: "#141A22"
  panel_elevated: "#1B2028"
  border: "#2A3240"
  text: "#F5F7FA"
  text_muted: "#9DB2BF"
  action: "#F5F7FA"
  action_text: "#0D1117"
  stable: "#23663F"
  warning: "#7A4A18"
  alert: "#8D2C2C"
  active: "#1E4F91"
  inactive: "#355C7D"
typography:
  family: "Microsoft YaHei UI, Segoe UI, sans-serif"
  title: "34px regular"
  heading: "22px regular"
  body: "19px regular"
  caption: "16px regular"
spacing:
  xs: 4
  sm: 8
  md: 12
  lg: 16
  xl: 24
rounded:
  control: 18
  panel: 24
  guidance: 26
  status: 999
components:
  primary_button: "light action surface, dark label, 18px radius"
  panel: "dark lifted surface with a 1px border"
  status_badge: "semantic fill with short state label"
  guidance: "one primary instruction followed by optional supporting text"
---

## Overview

NeckGuard is a compact Windows utility, not a marketing surface. Its UI keeps camera views and the next posture action primary. The local Raycast reference supplies the dark surface ladder, hairline borders, compact controls, and scarce semantic accents. Raycast branding, promotional layouts, gradients, and decorative hero composition are not used.

The preview is the primary workspace. The status badge is a persistent glanceable surface. Settings and the break coach are focused utility windows with only the controls needed for their task.

## Design Principles

- Show current posture state and the next corrective action before diagnostic detail.
- Use color semantically: green stable, amber warning, red alert, blue calibration or break, gray unavailable or paused.
- Keep desktop surfaces compact enough to remain useful beside other applications.
- Preserve real camera imagery as the primary object in the preview.
- Prefer one clear action over multiple competing controls.

## Surface Rules

- The preview uses a near-black canvas, lifted stream panels, and thin borders. This is observed in the current renderer.
- Settings and break windows may use native Windows controls, but their spacing, labels, and state colors must remain consistent with the preview.
- Offline, waiting, calibration, monitoring, warning, alert, break-due, and paused states require distinct text as well as color.
- Do not introduce marketing sections, decorative statistics, gradients, or unrelated cards.

## Color

Use the front-matter roles rather than raw colors when adding UI. Semantic fills must keep readable light text. Warning and alert colors must not be the only indication of state. Existing preview colors are treated as observed constraints; future consolidation should preserve their meanings.

## Typography

Use `Microsoft YaHei UI` first because it is already used by the Windows windows and handles the target environment reliably. Fall back to `Segoe UI`. Titles identify the current task; body text gives the action; captions contain backend or timing detail. Avoid display typography and excessive bold weight.

## Layout And Density

- Use the 4, 8, 12, 16, and 24 pixel spacing scale.
- Keep related controls together and align their labels.
- Camera cards may share the available width equally; guidance spans the preview width below them.
- Long status and guidance text must wrap or clip without overlapping controls.
- Fixed-size utility windows must be checked at Windows display scaling above 100 percent.

## Components

- Primary button: one light high-contrast action such as `Start Calibration`.
- Stream panel: camera title, short status, image area, then one recovery message.
- Status badge: short state label with matching semantic color and a non-color cue.
- Guidance panel: primary instruction, concrete action, optional secondary note.
- Break coach: countdown, current step, three short actions, and an explicit snooze or dismiss action.

## Motion

Use no decorative animation. Timers and progress indicators may update at a steady rate. Status changes should not flash rapidly when tracking is temporarily unstable.

## Accessibility

- Pair every semantic color with text.
- Keep controls keyboard reachable where the host toolkit supports it.
- Preserve visible focus for native controls.
- Do not place essential instructions only inside camera imagery.
- Keep body copy readable at Windows scaling settings used by the target user.

## Forbidden Patterns

- Marketing hero layouts, decorative gradients, or promotional copy inside the app.
- Color-only status communication.
- Large empty dashboard regions or repeated summary cards.
- Raw metrics replacing a concrete posture action.
- Controls whose labels promise behavior they do not perform.
