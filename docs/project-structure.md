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
| Environment example | `.env.example` | Commit |
| Virtual environment | `.venv/`, `venv/` | Ignore |
| Python caches | `__pycache__/`, `*.pyc` | Ignore |
| Packaging work files | `%LOCALAPPDATA%\NeckGuard\build` | Generated, local-only, and outside the repository |
| Packaging outputs | `dist/`, `*.spec`; legacy `build/` | Ignore unless explicitly promoted |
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
|-- DESIGN.md
`-- .env.example
```

Ignored local artifacts currently present on this machine include `.venv/`, `build/`, `dist/`, `__pycache__/`, nested `__pycache__/` folders, and `NeckGuard.spec`.

## Placement Rules

- Keep source files in the existing package directories unless a refactor is approved.
- Put repeatable project documentation in `docs/`.
- Put automated tests in `tests/`, using standard `unittest` unless a test runner dependency is explicitly added.
- Keep committed model assets in `utils/config/`; do not move them without updating packaging and model lookup paths.
- Keep runtime settings, logs, and downloaded model cache outside the repository through `utils/app_paths.py`.
- Keep generated packaging output out of Git by default.
- Do not create root-level throwaway scripts, experiments, notes, or generated files.
- Put temporary experiments in `.tmp/` or `scratch/`; keep generated packages or external release assets outside Git unless explicitly approved.

## Physical Organization Ledger

| Path | Current role | Decision | Status | Reason |
| --- | --- | --- | --- | --- |
| `app.py` | Startup entry point | keep | already correct | Documented entry point and import paths depend on the current root-level startup file. |
| `camera/` | Camera capture package | keep | already correct | Source package used by `runtime/monitoring_session.py`. |
| `runtime/` | Runtime orchestration and UI package | keep | already correct | Contains app controller, session orchestration, tray, preview, settings, guidance, calibration, and alert state. |
| `runtime/calibration.py` | Calibration state and sampling | keep | already correct | Counts unique paired analysis frames and constructs the in-memory baseline. |
| `runtime/posture_alerts.py` | Deviation and alert state | keep | already correct | Owns thresholds, severity classification, and continuous-alert tracking. |
| `runtime/ui_theme.py` | Shared desktop UI tokens | keep | already correct | Keeps Pillow, Tk, and Win32-rendered surfaces on one visual system. |
| `runtime/break_window.py` | Break coach popup | keep | already correct | Shows the configured follow-along countdown and supports dismiss or snooze behavior. |
| `runtime/metrics_logger.py` | Local metrics diagnostics writer | keep | already correct | Writes bounded rotating JSONL diagnostics outside the repository and drops image/video payload keys. |
| `runtime/status_overlay.py` | Always-on-top desktop status badge | keep | fixed now | Provides a clear color-coded posture state surface independent of the tray and preview window. |
| `utils/` | Shared utilities and Windows integration | keep | already correct | Contains paths, settings, logging, single-instance guard, and Windows helpers. |
| `utils/config/*.task` | Bundled MediaPipe model assets | keep | already correct | Tracked assets required by local and packaged runs. |
| `vision/` | Posture analysis package | keep | already correct | Contains MediaPipe analyzers and posture metrics. |
| `tests/` | Automated test suite | create | fixed now | Holds standard-library tests for pure logic that can run without cameras or a desktop session. |
| `docs/` | Durable project documentation | create | fixed now | Required for project charter, plan, architecture, and structure rules. |
| `.env.example` | Environment policy example | create | fixed now | Records that no environment variables are currently required. |
| `DESIGN.md` | Desktop UI rules | keep | already correct | Defines the compact utility-app visual language and accessibility constraints. |
| `.github/` | Pull request and issue templates | keep | already correct | Project collaboration metadata. |
| `.venv/` | Local dependency environment | ignore | already correct | Machine-local dependency directory. |
| `%LOCALAPPDATA%\NeckGuard\build` | PyInstaller work files | external | fixed now | Generated outside the repository to avoid OneDrive locks. |
| `dist/`, `NeckGuard.spec`, legacy `build/` | PyInstaller generated output | ignore | already correct | Repository-local build artifacts are reproducible outputs and should not be committed by default. |
| `__pycache__/` and nested cache folders | Python runtime cache | ignore | already correct | Generated caches; deletion needs approval because they are local artifacts. |
| `.tmp/`, `scratch/`, `artifacts/` | Local scratch or generated output holding areas | ignore | fixed now | Prevents future temporary work from polluting Git status. |

## Approval-Needed Moves Or Deletes

- Deleting local `.venv/`, `build/`, `dist/`, `__pycache__/`, or `NeckGuard.spec`.
- Moving model assets out of `utils/config/`.
- Changing package layout or adding a `src/` structure.
- Promoting `NeckGuard.spec` from generated ignored output to maintained build input.
