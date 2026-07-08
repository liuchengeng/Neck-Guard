# Architecture

## Overview

NeckGuard is a Python Windows desktop app. `app.py` starts a single-instance process, creates `AppController`, and hands control to a system tray loop. The controller starts capture, analysis, monitoring, preview, settings, hotkey, logging, and Windows startup integration.

## Entry Point

- `app.py`: creates `SingleInstanceGuard`, starts `AppController.run()`, and stops the controller during shutdown.

## Main Modules

- `runtime/app_controller.py`: application lifecycle, tray callbacks, preview thread, hotkey, settings window, logging, and Windows startup synchronization.
- `runtime/monitoring_session.py`: camera capture workers, analysis workers, calibration state, monitoring state, break reminder state, deviation thresholds, guidance selection, and notification events.
- `runtime/metrics_logger.py`: local JSONL diagnostics for posture metrics, deviations, alerts, break reminders, settings changes, and calibration outcomes without frame data.
- `runtime/preview_renderer.py`: OpenCV/Pillow preview canvas with stream cards and posture guidance.
- `runtime/tray_controller.py`: Pystray icon, default preview-open action, menu, status updates, and notifications.
- `runtime/settings_window.py`: Tkinter settings window for startup launch, alert timing, sensitivity, side camera visible side, and break reminders.
- `runtime/guidance.py`: posture guidance templates and hint construction.
- `camera/capture.py`: OpenCV camera opening, backend fallback, capture configuration, and frame reads.
- `vision/posture_monitor.py`: MediaPipe Pose and Face analysis, model acquisition, landmark extraction, smoothing, metric computation, and overlay drawing.
- `utils/`: app paths, settings persistence, logging, single-instance guard, Windows startup integration, and DPI awareness.

## Control Flow

1. `app.py` acquires a Windows mutex through `SingleInstanceGuard`.
2. `AppController` configures DPI, logging, settings, startup state, session, tray, preview thread, sync thread, hotkey, and settings window.
3. `MonitoringSession.start()` starts capture and analysis workers for front and side streams, then starts the control loop.
4. Capture workers read frames through `CameraCapture`.
5. Analysis workers process new frames through `PostureAnalyzer`.
6. The control loop waits for both streams, handles arming and calibration, stores an in-memory `PostureBaseline`, updates fixed-interval break reminders, evaluates sensitivity-scaled deviations, selects guidance, records metrics diagnostics, and queues notification events.
7. The app sync thread updates the tray and dispatches notifications.
8. Double-clicking the tray icon invokes the default `Open Preview` action without hiding an already visible preview.
9. The preview thread renders annotated frames and guidance through OpenCV.

## State And Data Flow

- User settings are stored at `%APPDATA%\NeckGuard\settings.json`.
- Logs are written under `%LOCALAPPDATA%\NeckGuard\logs`.
- Metrics diagnostics are appended to `%LOCALAPPDATA%\NeckGuard\logs\metrics.jsonl` and contain numeric metrics, deviations, break reminder events, settings changes, and calibration outcomes only.
- Downloaded or copied model cache is stored under `%LOCALAPPDATA%\NeckGuard\models`.
- Bundled MediaPipe model assets live in `utils/config/`.
- The posture baseline is in process memory only. Restarting the app requires recalibration.
- Break reminder countdown state is in process memory only. Restarting the app resets the next break timer.
- Changing the side camera visible side clears the in-memory baseline and requires recalibration. The default `auto` mode selects the side-view landmarks from per-frame geometry.
- PyInstaller output is generated under `build/`, `dist/`, and `NeckGuard.spec`.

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
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

Full runtime validation requires a Windows desktop session and two cameras.
