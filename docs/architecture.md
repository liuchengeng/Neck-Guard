# Architecture

## Overview

NeckGuard is a Python Windows desktop app. `app.py` starts a single-instance process, creates `AppController`, and hands control to a system tray loop. The controller starts capture, analysis, monitoring, preview, desktop status overlay, break coach popup, settings, hotkey, logging, and Windows startup integration.

## Entry Point

- `app.py`: creates `SingleInstanceGuard`, starts `AppController.run()`, and stops the controller during shutdown.

## Main Modules

- `runtime/app_controller.py`: application lifecycle, tray callbacks, preview thread, hotkey, settings window, logging, and Windows startup synchronization.
- `runtime/monitoring_session.py`: camera capture and analysis workers, top-level session state, break reminder state, guidance selection, and notification events.
- `runtime/calibration.py`: arming and calibration sessions, unique analyzed-frame sampling, readiness checks, and baseline construction.
- `runtime/posture_alerts.py`: sensitivity-scaled deviation thresholds, severity classification, and continuous-alert tracking.
- `runtime/metrics_logger.py`: bounded local JSONL diagnostics for posture metrics, deviations, alerts, break reminders, settings changes, and calibration outcomes without frame data.
- `runtime/preview_renderer.py`: OpenCV/Pillow preview canvas with stream cards, a calibration button, and posture guidance.
- `runtime/status_overlay.py`: Win32 layered always-on-top desktop status badge with color-coded monitoring state.
- `runtime/break_window.py`: Tkinter follow-along break coach popup with countdown, highlighted actions, and snooze.
- `runtime/tray_controller.py`: Pystray icon, default preview-open action, menu, status updates, and notifications.
- `runtime/settings_window.py`: Tkinter settings window for startup launch, front and side camera indices, alert timing, sensitivity, side camera visible side, and break reminders.
- `runtime/guidance.py`: posture guidance templates and hint construction.
- `runtime/ui_theme.py`: shared color, typography, Pillow font, and Tk theme tokens for all custom desktop surfaces.
- `camera/capture.py`: OpenCV camera opening, backend fallback, capture configuration, and frame reads.
- `vision/posture_monitor.py`: MediaPipe Pose and Face analysis, model acquisition, landmark extraction, smoothing, calibration setup quality checks, metric computation, and overlay drawing.
- `utils/`: app paths, settings persistence, logging, single-instance guard, Windows startup integration, and DPI awareness.

## Control Flow

1. `app.py` acquires a Windows mutex through `SingleInstanceGuard`.
2. `AppController` configures DPI, logging, settings, startup state, session, tray, preview thread, desktop status overlay, break coach popup, sync thread, hotkey, and settings window. The preview is opened by default on each app start.
3. `MonitoringSession.start()` starts capture and analysis workers for front and side streams, then starts the control loop.
4. Capture workers read frames through `CameraCapture`.
5. Analysis workers process new frames through `PostureAnalyzer`, including required landmark checks and calibration setup quality checks for camera angle, framing, and upright pose.
6. The control loop waits for both streams, handles arming and calibration only after both analyses are calibration-ready, and records a calibration sample only when both analyzed frame IDs have advanced. It stores an in-memory `PostureBaseline`, updates fixed-interval break reminders, evaluates sensitivity-scaled deviations, selects guidance, records metrics diagnostics, and queues notification events.
7. During active monitoring, temporary landmark loss pauses posture evaluation and keeps the in-memory baseline so monitoring can resume when the user returns to both camera views. The gap resets continuous-alert timing so time spent without tracking cannot complete an alert.
8. The app sync thread updates the tray, desktop status overlay, break coach popup, and dispatches notifications.
9. The desktop status overlay stays topmost as a draggable status badge, shows without taking focus, periodically refreshes its topmost layer for desktop and borderless-window apps, and maps session state to gray, blue, green, yellow, or red.
10. When a micro break is due, the break coach popup opens automatically, starts the configured break countdown without a second system notification, highlights the current action, and closes after the break is dismissed, snoozed, completed, or no longer active. Dismissal is remembered until that reminder state resets.
11. Double-clicking the tray icon invokes the default `Open Preview` action without hiding an already visible preview.
12. Clicking the preview action-bar button or pressing `C` in the focused preview window requests calibration only when both cameras are online. Otherwise the disabled control names the missing prerequisite.
13. The preview thread renders annotated frames and guidance through OpenCV on the approved 1440 x 900 logical-pixel grid. The session snapshot supplies camera indices plus calibration duration and remaining time so the command bar, duration-labelled action, and progress line reflect runtime state. Canvas, typography, and pointer hit targets scale together with the active Windows DPI. Preview, settings, break coach, and desktop badge styling share the tokens in `runtime/ui_theme.py`.

## State And Data Flow

- User settings are stored at `%APPDATA%\NeckGuard\settings.json`.
- Logs are written under `%LOCALAPPDATA%\NeckGuard\logs`.
- Metrics diagnostics are appended to `%LOCALAPPDATA%\NeckGuard\logs\metrics.jsonl` and contain numeric metrics, deviations, calibration quality results, break reminder events, settings changes, and calibration outcomes only. The file rotates at 10 MB and keeps three backups.
- Downloaded or copied model cache is stored under `%LOCALAPPDATA%\NeckGuard\models`.
- Bundled MediaPipe model assets live in `utils/config/`.
- The posture baseline is in process memory only. Restarting the app or moving cameras requires recalibration. Temporary absence from the camera view does not clear the baseline.
- Break reminder countdown state is in process memory only. Restarting the app resets the next break timer.
- Changing a camera index, capture configuration, or the side camera visible side restarts both streams, clears the in-memory baseline, and requires recalibration. The default `auto` mode selects the side-view landmarks from per-frame geometry.
- PyInstaller work files are generated under `%LOCALAPPDATA%\NeckGuard\build` to avoid OneDrive locks; distributable output remains under `dist/` and `NeckGuard.spec` remains generated at the repository root. A completed user-facing version is then copied to the managed `Desktop\NeckGuard\` folder, stamped with its Git revision in `release.txt`, and exposed through `Desktop\NeckGuard.lnk`. When auto-start is enabled, publication also updates the existing Windows startup entry to the desktop executable.

## External Dependencies

- Python packages from `requirements.txt`: `opencv-python`, `mediapipe`, `numpy`, `pystray`, `pillow`, `pynput`, and `pyinstaller`.
- Windows APIs: tray backend, registry startup key, mutex, DPI APIs, message box, sound notification, and file explorer.
- Hardware: two available cameras.

## Validation

- Unit tests for pure logic:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

- Compile validation after Python changes:

```powershell
.\.venv\Scripts\python.exe -m compileall app.py camera runtime utils vision
```

- Packaging validation after model or build changes:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -SkipDesktopPublish
```

Full runtime validation requires a Windows desktop session and two cameras.
