# Project Plan

## Current Goal

Stabilize NeckGuard's calibration, continuous-alert, break-reminder, and local-state behavior while keeping each responsibility in a focused module.

## Current Scope

- Preserve the documented dual-camera calibration and monitoring workflow.
- Count calibration samples only from new paired analysis frames.
- Keep calibration state separate from deviation and continuous-alert state.
- Provide fixed-interval micro-break reminders as a non-detection feature.
- Keep user settings recoverable and metrics logs bounded.
- Keep MediaPipe model assets tracked under `utils/config/`.
- Keep local dependency, build, cache, and generated output folders ignored.
- Keep repository documentation, focused unit coverage, and validation commands current as features are added.

## Non-Goals For This Pass

- No posture detection UI redesign.
- No packaging script changes.
- No file moves or cleanup deletion.

## First Useful Workflow

1. Create or activate `.venv`.
2. Install `requirements.txt`.
3. Run `python app.py`.
4. Use the tray menu to start calibration.
5. Monitor front and side camera posture.
6. Build with `build_windows.ps1` when packaging validation is needed.

## Near-Term Work Candidates

- Add a small usage history view from existing metrics logs.
- Decide whether to add linting or type checking as explicit development dependencies.
- Review packaging output and decide whether generated `NeckGuard.spec` should remain ignored or become a maintained build input.
- Pin build dependencies after the running packaged app can be closed and a clean packaging validation can be performed.

## Risks

- Full runtime validation needs Windows desktop APIs, two cameras, and MediaPipe dependencies.
- Packaging validation can be slow and writes large ignored output to `build/` and `dist/`.
- The current repository has ignored local build and cache artifacts that should not be moved or deleted without approval.

## Next Decision

After this stabilization round, validate the packaged desktop app with two cameras, then address dependency reproducibility in a separately verified change.
