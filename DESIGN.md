---
name: NeckGuard Focus Console
description: A compact dark Windows posture workspace where live camera evidence and the next action carry the hierarchy.
design_source: "Approved local neckguard-simple-ui reference, implemented as a native OpenCV/Pillow desktop surface"
colors:
  canvas: "#090C10"
  surface: "#0F141A"
  surface_elevated: "#151B22"
  surface_active: "#151B22"
  border: "#28323D"
  border_strong: "#3A4653"
  text: "#F3F6F8"
  text_body: "#C8D0D8"
  text_muted: "#8793A0"
  text_disabled: "#62707E"
  action: "#FFFFFF"
  action_text: "#06090D"
  stable: "#55D69B"
  warning: "#F4BC43"
  alert: "#FF6161"
  active: "#62B8FF"
  inactive: "#62707E"
typography:
  family: "Segoe UI, Microsoft YaHei UI, sans-serif"
  title: "28px/1.15 semibold"
  heading: "20px/1.25 semibold"
  body: "16px/1.45 regular"
  label: "14px/1.35 semibold"
  caption: "13px/1.4 regular"
spacing:
  xs: 4
  sm: 8
  md: 12
  lg: 16
  xl: 24
  xxl: 32
rounded:
  control: 8
  panel: 10
  workspace: 16
  status: 999
components:
  primary_button: "white 36px action with dark label and 8px radius"
  command_bar: "flat dark header with one status line and camera health"
  camera_workspace: "live frame on a dark surface with a compact title rail and metric footer"
  status_badge: "short text and a semantic dot on a neutral dark surface"
  action_dock: "neutral dark surface with a 4px semantic rail, one instruction, and the calibration action"
  settings_section: "flat grouped fields separated by hairlines rather than cards"
  break_step: "single task row; only the current row receives an active surface"
---

## Overview

NeckGuard is a focused Windows instrument, not a dashboard or marketing page. The selected Raycast source fits its frequent, compact workflow: a continuous near-black canvas, quiet surface steps, hairline boundaries, concise status labels, and one white primary action. Raycast branding, red hero stripes, promotional composition, and extension imagery are rejected.

Visual thesis: a near-black posture console where the two live camera views are the dominant object and color appears only where state must be recognized quickly.

## Design Principles

- Put camera evidence first, current posture action second, and diagnostics third.
- Keep one clear primary action per surface. In the preview this is calibration.
- Use semantic color as a dot, rail, progress indicator, or short label. Do not flood large panels with state color.
- Keep controls compact, but maintain at least 36px button height and readable Windows text.
- Use the same dark surface ladder across preview, settings, break coach, and status overlay.

## Surface Rules

- The preview has one flat command bar, one dual-camera workspace, and one action dock.
- Camera frames receive most of the available area. Their labels and metrics stay in narrow rails.
- Settings use grouped rows and dividers, not stacked cards.
- The break coach uses one timer, one progress line, and three task rows. Only the active task is elevated.
- The desktop badge stays small and readable. It must display a text cue as well as state color.
- Offline, loading, calibration, monitoring, warning, alert, break, and paused states require distinct text.

## Color

The dark surface ladder carries hierarchy: canvas, surface, elevated surface, then active surface. White is reserved for the primary action and strongest text. Green, amber, red, and blue are semantic accents only. Each semantic color must be paired with a label or instruction.

## Typography

Use Segoe UI first for native Windows rhythm and Microsoft YaHei UI as the CJK-capable fallback. Use semibold only for the product name, section title, current action, and button labels. Metrics and helper text use the body or caption tier. Do not use oversized display typography.

## Layout And Density

- Use the 4, 8, 12, 16, 24, and 32 pixel spacing scale.
- Use the approved 1440 x 900 logical-pixel preview grid: 32px side gutters, a 78px command bar, a 610px dual-camera workspace, and a 118px action dock.
- Keep the preview close to a 16:9 desktop footprint and reduce unused chrome around frames.
- Align the two camera rails, frame edges, and metric baselines.
- Keep primary and secondary actions on the same bottom edge in task windows.
- Long status and recovery text must clip or wrap before reaching controls.
- Fixed-size windows must remain usable at Windows display scaling above 100 percent.
- Scale the preview canvas, typography, and pointer hit targets together using the active Windows DPI. Do not leave the OpenCV preview at raw 96-DPI dimensions.

## Components

- Command bar: product name, compact state sentence, and camera health.
- Camera workspace: title and backend, state badge, live image, then no more than two metric lines.
- Action dock: semantic rail, short state label, one instruction, and the single calibration action.
- Primary button: white rounded rectangle. Do not use a pill or a colored fill.
- Status badge: dark rounded square with a semantic top rail and centered text label.
- Settings section: heading, optional one-line explanation, aligned controls, and a divider.
- Break coach: timer, progress, active-step row, snooze, and dismiss.

## Motion

- Do not add decorative animation.
- Status transitions update in place without flashing or moving the layout.
- The break timer and progress line advance steadily.
- The active break step changes surface and label weight without shifting row geometry.

## Accessibility

- Pair every semantic color with text.
- Reserve green for a ready or stable state. Waiting and offline states use amber; calibration uses blue.
- Preserve visible keyboard focus in Tk controls.
- Keep primary controls at least 36px high and avoid text below 13px.
- Do not place essential instructions only inside camera imagery.
- Preserve contrast on dark surfaces and at common Windows scaling settings.

## Forbidden Patterns

- Full-width green, amber, red, or blue header and guidance blocks.
- Large-radius dashboard cards, repeated boxed summaries, and decorative shadows.
- Marketing headlines, hero sections, gradients, or promotional copy.
- Raw metrics taking priority over the corrective action.
- Multiple white primary buttons on one surface.
- Light Tk windows that visually detach from the dark preview.
