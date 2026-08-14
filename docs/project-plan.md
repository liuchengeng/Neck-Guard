# Project Plan

## Current Goal

Finish a coherent desktop UI redesign that keeps the dual-camera workflow fast to read while preserving the stabilized monitoring behavior.

## Current Scope

- Preserve the documented dual-camera calibration and monitoring workflow.
- Keep live camera evidence as the primary preview object and posture action as the secondary object.
- Use one shared compact dark system across preview, settings, break coach, and desktop badge.
- Preserve calibration, continuous-alert, break reminder, settings, and metrics behavior.
- Validate normal, calibration, alert, break, and task-window states from the current revision.
- Keep MediaPipe model assets tracked under `utils/config/`.
- Keep local dependency, build, cache, and generated output folders ignored.
- Keep repository documentation, focused unit coverage, and validation commands current as features are added.

## Non-Goals For This Pass

- No posture threshold or calibration algorithm changes.
- No packaging script or dependency changes.
- No source-layout migration or cleanup deletion.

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

After the UI redesign passes review, validate the packaged desktop app with two cameras, then address dependency reproducibility in a separately verified change.
