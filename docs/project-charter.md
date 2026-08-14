# Project Charter

## Purpose

NeckGuard is a local Windows desktop tray application for dual-camera shoulder and neck posture reminders. It helps a Windows user calibrate an upright sitting posture, monitor posture drift against that personal baseline, receive coaching guidance, and package the app as a Windows one-folder build.

## Confirmed Intent

- First user: Windows users who want local posture reminders.
- First useful workflow: run `app.py`, keep both front and side cameras online, calibrate upright posture, monitor posture drift, and receive tray or sound alerts when posture stays outside configured thresholds.
- Runtime surface: Windows system tray app with optional OpenCV preview window, Tkinter settings window, global hotkey, and Windows startup integration.
- Model strategy: MediaPipe `.task` model files in `utils/config/` are project assets and are tracked in Git for reproducible local and packaged runs.
- Current quality priority: preserve the existing workflow with automated pure-logic regression tests, bounded local diagnostics, and focused runtime modules.

## Boundaries

- Do not add a one-camera fallback unless explicitly requested.
- Change posture thresholds, calibration behavior, UI flow, or packaging behavior only as an explicit, tested product change rather than incidental cleanup.
- Do not delete ignored local artifacts such as `.venv/`, `build/`, `dist/`, `__pycache__/`, or generated `*.spec` files without explicit approval.
- Keep the current flat package layout unless a refactor is explicitly approved.

## Placement Profile

- Project type: local Windows tray desktop app with computer vision analysis and Windows packaging.
- Source layout: flat Python package directories at the repository root.
- Runtime data: user settings, logs, and model cache live outside the repository under Windows app data directories.
- Packaged output: PyInstaller one-folder output under `dist/NeckGuard/`.

## Open Decisions

- Whether to formalize CI, linting, or type checking beyond local compile validation.
- Whether packaging output should ever be attached to releases outside Git.
- Whether to maintain a locked dependency set for repeatable packaging.
