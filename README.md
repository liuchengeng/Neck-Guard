# NeckGuard

NeckGuard is a Windows daily-use dual-camera posture reminder for shoulder and neck strain risk.

The current version is no longer a simple landmark demo. It runs as a tray-based desktop app that:

- Uses front-view and side-view cameras at the same time.
- Starts monitoring only after a manual upright-posture calibration.
- Tracks shoulder and neck posture deviations against your personal baseline.
- Shows coaching guidance before a full alert is triggered.
- Reminds you to take fixed-interval neck and shoulder micro breaks.
- Sends lightweight tray notifications and short sounds when posture stays outside the threshold.

## Current Scope

This repository is now a daily-use desktop app rather than the original pose monitor MVP.

Main entry points:

- `app.py`: single-instance startup entry.
- `runtime/monitoring_session.py`: camera workers and top-level session orchestration.
- `runtime/calibration.py`: calibration sample collection and baseline construction.
- `runtime/posture_alerts.py`: deviation thresholds and continuous-alert tracking.
- `runtime/`: tray controller, preview renderer, break coach, and settings window.
- `vision/posture_monitor.py`: fused Pose + Face analysis.
- `camera/capture.py`: dual-camera capture and backend fallback.
- `utils/`: settings, logging, paths, and Windows integration.
- `utils/config/`: bundled MediaPipe model files used by packaged builds.

## Features

- Dual-camera health checks and automatic reconnection.
- Manual upright-posture calibration.
- Dedicated front-view and side-view posture landmarks.
- Calibration setup quality checks for camera angle, framing, and upright pose.
- Coaching-style preview window that opens on app startup.
- Unified compact dark interface across preview, settings, break coach, and desktop status badge.
- Always-on-top desktop status badge with color-coded posture state.
- Actionable posture adjustment guidance.
- Configurable alert trigger duration.
- Configurable sensitivity and side-camera visible side.
- Fixed-interval micro-break coach with an automatic follow-along popup, countdown, and snooze action.
- Local metrics diagnostics for calibration and posture-alert tuning without saving images.
- Tray residency, double-click preview opening, global hotkey, and optional startup launch.
- Windows one-folder build output.

## Project Structure

```text
Neck-Guard/
|-- .github/
|-- docs/
|-- app.py
|-- DESIGN.md
|-- requirements.txt
|-- build_windows.ps1
|-- .env.example
|-- camera/
|   `-- capture.py
|-- runtime/
|   |-- app_controller.py
|   |-- break_window.py
|   |-- calibration.py
|   |-- monitoring_session.py
|   |-- metrics_logger.py
|   |-- posture_alerts.py
|   |-- preview_renderer.py
|   |-- settings_window.py
|   |-- status_overlay.py
|   |-- tray_controller.py
|   |-- guidance.py
|   `-- ui_theme.py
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

The command creates the reproducible build under the repository and publishes the current committed version to the Windows desktop:

```text
dist/NeckGuard/
Desktop/NeckGuard/
Desktop/NeckGuard.lnk
```

`Desktop/NeckGuard/release.txt` records the Git revision used for the package. Desktop publication requires a clean worktree and refreshes the Windows startup path when auto-start is enabled. For a packaging-only check that must not replace the desktop version, add `-SkipDesktopPublish`.

## Usage

- The app starts in the system tray by default.
- The preview window opens automatically when the app starts.
- A clear always-on-top desktop status badge stays near the right side of the screen: green is stable, amber means waiting, offline, or check posture, red means adjust now, blue means calibration or micro break, and gray means paused.
- Drag the status badge to move it. Double-click it to reopen the preview.
- The status badge periodically refreshes its topmost layer so it can stay visible over normal desktop apps and many borderless-window games. Exclusive fullscreen games can still hide desktop overlays; use borderless windowed mode when you need the badge during gameplay.
- Click the duration-labelled calibration action, such as `Start 5s calibration`, in the bottom action bar or press `C` while the preview window is focused. The action is available only when both cameras are online, and the dock shows the live remaining time and progress during calibration.
- Calibration starts only after both views pass landmark and camera setup checks. If a camera angle, framing, or upright pose is unreliable, the preview shows `Adjust setup` with a concrete fix.
- If you temporarily leave the camera view after calibration, monitoring waits for landmarks to return and keeps the current baseline.
- Double-click the tray icon to reopen the preview window after closing it.
- Use the tray menu to start calibration, start or snooze a micro break, pause monitoring, show or hide the preview, enable startup launch, or open settings.
- The default full-alert trigger duration is `3.0` seconds.
- Sensitivity supports `low`, `normal`, and `high`; `normal` is now more forgiving than the initial baseline, `high` is more sensitive, and `low` is the most conservative.
- The side camera visible side can be set to `auto`, `left`, or `right`; `auto` is the default. Changing it requires recalibration.
- Front and side camera indices can be changed in Settings. They must be different; saving restarts both camera streams and requires recalibration.
- Break reminders are enabled by default every `30` minutes. When due, a `NeckGuard Break` popup opens automatically, starts the configured countdown, highlights the three follow-along actions, and offers a `10` minute snooze. Dismissing the popup keeps it closed for that reminder; snoozing schedules the next reminder.
- The preview window prioritizes coaching guidance over raw debug output.

## Local Settings And Data

- Settings file: `%APPDATA%\NeckGuard\settings.json`
- Log directory: `%LOCALAPPDATA%\NeckGuard\logs`
- Metrics diagnostics file: `%LOCALAPPDATA%\NeckGuard\logs\metrics.jsonl`
- Model cache: `%LOCALAPPDATA%\NeckGuard\models`
- Bundled model files: `utils/config/*.task`

The posture baseline is kept only in the current process memory. Restarting the app, moving a camera, changing a camera index, or changing the side-view setting requires recalibration. Temporarily leaving the camera view does not clear the baseline.

Metrics diagnostics record timestamps, posture metrics, deviations, warning or alert causes, break reminder events, calibration quality issues, and calibration outcomes. They do not save images or video frames. The JSONL log rotates at 10 MB and keeps three backups.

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
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -SkipDesktopPublish
```

Full runtime validation needs a Windows desktop session and two cameras.

## Branching

Recommended branch policy:

- `main`: runnable, documented, and basically validated versions only.
- `feat/*`: larger UI, alert logic, algorithm, or tray interaction changes.
- `fix/*`: focused bug fixes.
- `chore/*`: build, dependency, documentation, and repository maintenance.

For a change to land directly on `main`, it should not require extra explanation about which entry point to use, which old files are obsolete, or how to package the app.
