# AGENTS.md

## Project Intent

NeckGuard is a local Windows desktop tray application for dual-camera shoulder and neck posture reminders. The current product flow stays as documented in `README.md`: run the app, keep both cameras online, calibrate upright posture, monitor posture drift, and package a Windows one-folder build.

## Current Scope

- First user: Windows users.
- Dual-camera requirement: required. Do not add a one-camera fallback unless the user asks for that scope.
- Model strategy: MediaPipe `.task` model files under `utils/config/` are project assets and should be tracked in Git.
- Current priority: preserve the existing workflow and make it reproducible.

## Repository Rules

- Keep source in the current flat package layout unless a refactor is explicitly approved.
- Do not change posture thresholds, calibration behavior, UI flow, or packaging behavior as part of repository cleanup.
- Do not delete ignored local artifacts such as `.venv/`, `build/`, `dist/`, `__pycache__/`, or generated `*.spec` files unless explicitly approved.
- Run compile validation after Python changes:

```powershell
.\.venv\Scripts\python.exe -m compileall app.py camera runtime utils vision
```

- Run packaging validation after model or build changes:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```
