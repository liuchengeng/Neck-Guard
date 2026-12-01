# Project Structure

## Placement Profile

- Project type: local Windows tray desktop app with computer vision, user settings, and PyInstaller packaging.
- Runtime surfaces: system tray icon and menu, OpenCV preview window, Tkinter settings window, global hotkey, Windows startup registry integration, notifications, and sound.
- Source convention: flat Python package directories at the repository root. Do not introduce a `src/` migration without explicit refactor approval.

## File Roles

| Role | Path | Git policy |
| --- | --- | --- |
| App entry point | `app.py` | Commit |
| Runtime orchestration and UI | `runtime/` | Commit |
| Camera capture | `camera/` | Commit |
| Vision analysis | `vision/` | Commit |
| Utilities and platform integration | `utils/` | Commit |
| Bundled MediaPipe models | `utils/config/*.task` | Commit |
| Automated tests | `tests/` | Commit |
| Project documentation and UI rules | `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `DESIGN.md`, `docs/` | Commit |
| GitHub templates | `.github/` | Commit |
| Dependency list | `requirements.txt` | Commit |
| Packaging script | `build_windows.ps1` | Commit |
| Virtual environment | `.venv/`, `venv/` | Ignore |
| Python caches | `__pycache__/`, `*.pyc` | Ignore |
| Packaging work files | `%LOCALAPPDATA%\NeckGuard\build` | Generated, local-only, and outside the repository |
| Packaging outputs | `dist/`, `build/`, `*.spec` | Ignore unless explicitly promoted |
| Desktop release | `Desktop\NeckGuard\`, `Desktop\NeckGuard.lnk` | Externally managed by `build_windows.ps1`; do not commit |
| Tool caches and coverage output | `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `.coverage`, `coverage/`, `htmlcov/` | Ignore |
| Local scratch | `.tmp/`, `scratch/`, `artifacts/`, `*.tmp` | Ignore |
| Logs | `logs/`, `*.log` | Ignore |
| Local metrics diagnostics | `%LOCALAPPDATA%\NeckGuard\logs\metrics.jsonl` | Outside repo |
| Local secrets | `.env`, `.env.*`, keys | Ignore |

## Current Top-Level Layout

```text
Neck-Guard/
|-- .github/
|-- camera/
|-- docs/
|-- runtime/
|-- tests/
|-- utils/
|   `-- config/
|-- vision/
|-- app.py
|-- build_windows.ps1
|-- requirements.txt
|-- README.md
|-- CONTRIBUTING.md
|-- AGENTS.md
`-- DESIGN.md
```

## Placement Rules

- Keep source files in the existing package directories unless a refactor is approved.
- Put repeatable project documentation in `docs/`.
- Put automated tests in `tests/`, using standard `unittest` unless a test runner dependency is explicitly added.
- Keep committed model assets in `utils/config/`; do not move them without updating packaging and model lookup paths.
- Keep runtime settings, logs, and downloaded model cache outside the repository through `utils/app_paths.py`.
- Keep generated packaging output out of Git by default.
- Do not create root-level throwaway scripts, experiments, notes, or generated files.
- Put temporary experiments in `.tmp/` or `scratch/`; keep generated packages or external release assets outside Git unless explicitly approved.

## Approval-Needed Moves Or Deletes

- Deleting local `.venv/`, `build/`, `dist/`, `__pycache__/`, or `NeckGuard.spec`.
- Moving model assets out of `utils/config/`.
- Changing package layout or adding a `src/` structure.
- Promoting `NeckGuard.spec` from generated ignored output to maintained build input.
