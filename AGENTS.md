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
- Keep calibration setup quality checks scoped to calibration gating. During active monitoring, do not treat failed setup quality as landmark loss when required landmarks and metrics are still available.
- Preserve the in-memory baseline when the user temporarily leaves the camera view. Reacquire landmarks and resume monitoring when they return instead of forcing recalibration.
- Do not delete ignored local artifacts such as `.venv/`, `build/`, `dist/`, `__pycache__/`, or generated `*.spec` files unless explicitly approved.
- Use `docs/project-charter.md` for purpose, scope, and decision rules.
- Use `docs/project-structure.md` before adding, moving, or deleting project files.
- Keep temporary experiments or scratch work in ignored `.tmp/` or `scratch/`, not in the repository root.
- Run unit tests after pure logic changes:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

- Run compile validation after Python changes:

```powershell
.\.venv\Scripts\python.exe -m compileall app.py camera runtime utils vision
```

- Run packaging validation after model or build changes:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -SkipDesktopPublish
```

- When a task delivers a new user-facing version, commit the validated project state, run `build_windows.ps1` without `-SkipDesktopPublish`, and verify that `Desktop\NeckGuard\release.txt` names the current commit and `Desktop\NeckGuard\NeckGuard.exe` starts successfully. The script owns the managed desktop package, keeps `Desktop\NeckGuard.lnk` pointed at it, and updates the Windows startup entry when auto-start is already enabled. Use `-SkipDesktopPublish` only for packaging checks that are not releases.
- Before calling a desktop release usable, exercise the packaged primary flow through two-camera readiness and a real calibration request. If required camera hardware is unavailable, report that runtime verification as blocked instead of treating process startup as sufficient.
