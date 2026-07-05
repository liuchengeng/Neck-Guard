# NeckGuard

NeckGuard is a Windows daily-use dual-camera posture reminder for shoulder and neck strain risk.

The current version is no longer a simple landmark demo. It runs as a tray-based desktop app that:

- Uses front-view and side-view cameras at the same time.
- Starts monitoring only after a manual upright-posture calibration.
- Tracks shoulder and neck posture deviations against your personal baseline.
- Shows coaching guidance before a full alert is triggered.
- Sends lightweight tray notifications and short sounds when posture stays outside the threshold.

## Current Scope

This repository is now a daily-use desktop app rather than the original pose monitor MVP.

Main entry points:

- `app.py`: single-instance startup entry.
- `runtime/`: tray controller, preview renderer, monitoring state machine, and settings window.
- `vision/posture_monitor.py`: fused Pose + Face analysis.
- `camera/capture.py`: dual-camera capture and backend fallback.
- `utils/`: settings, logging, paths, and Windows integration.
- `utils/config/`: bundled MediaPipe model files used by packaged builds.

## Features

- Dual-camera health checks and automatic reconnection.
- Manual upright-posture calibration.
- Dedicated front-view and side-view posture landmarks.
- Coaching-style preview window.
- Actionable posture adjustment guidance.
- Configurable alert trigger duration.
- Tray residency, global hotkey, and optional startup launch.
- Windows one-folder build output.

## Project Structure

```text
Neck-Guard/
|-- .github/
|-- docs/
|-- app.py
|-- requirements.txt
|-- build_windows.ps1
|-- .env.example
|-- camera/
|   `-- capture.py
|-- runtime/
|   |-- app_controller.py
|   |-- monitoring_session.py
|   |-- preview_renderer.py
|   |-- settings_window.py
|   |-- tray_controller.py
|   `-- guidance.py
|-- utils/
|   |-- app_paths.py
|   |-- logging_setup.py
|   |-- settings_store.py
|   |-- single_instance.py
|   |-- windows_integration.py
|   |-- windows_ui.py
|   `-- config/
|-- tests/
`-- vision/
    `-- posture_monitor.py
```

## Requirements

- Windows 11 preferred.
- Python 3.12 recommended.
- Two available cameras.

## Run Locally

1. Create a virtual environment.

```powershell
python -m venv .venv
```

2. Activate it.

```powershell
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies.

```powershell
pip install -r requirements.txt
```

4. Start the app.

```powershell
python app.py
```

If you do not want to activate the environment, run:

```powershell
.\.venv\Scripts\python.exe app.py
```

## Build

Windows packaging script:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

Output directory:

```text
dist/NeckGuard/
```

## Usage

- The app starts in the system tray by default.
- Use the tray menu to start calibration, pause monitoring, show the preview, or open alert settings.
- The default full-alert trigger duration is `3.0` seconds.
- The preview window prioritizes coaching guidance over raw debug output.

## Local Settings And Data

- Settings file: `%APPDATA%\NeckGuard\settings.json`
- Log directory: `%LOCALAPPDATA%\NeckGuard\logs`
- Model cache: `%LOCALAPPDATA%\NeckGuard\models`
- Bundled model files: `utils/config/*.task`

The posture baseline is kept only in the current process memory. Restarting the app requires recalibration.

No environment variables are required now. `.env.example` records the current local configuration policy.

## Validation

Run unit tests for pure logic:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Compile validation after Python changes:

```powershell
.\.venv\Scripts\python.exe -m compileall app.py camera runtime utils vision
```

Packaging validation after model or build changes:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

Full runtime validation needs a Windows desktop session and two cameras.

## Branching

Recommended branch policy:

- `main`: runnable, documented, and basically validated versions only.
- `feat/*`: larger UI, alert logic, algorithm, or tray interaction changes.
- `fix/*`: focused bug fixes.
- `chore/*`: build, dependency, documentation, and repository maintenance.

For a change to land directly on `main`, it should not require extra explanation about which entry point to use, which old files are obsolete, or how to package the app.
