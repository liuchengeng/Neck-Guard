# Project Plan

## Current Goal

Keep NeckGuard runnable, packageable, and easy to continue as a local Windows dual-camera tray application.

## Current Scope

- Preserve the documented dual-camera calibration and monitoring workflow.
- Keep MediaPipe model assets tracked under `utils/config/`.
- Keep local dependency, build, cache, and generated output folders ignored.
- Improve repository documentation, baseline unit coverage, and validation clarity before feature work.

## Non-Goals For This Pass

- No posture algorithm changes.
- No UI or tray behavior changes.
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

- Expand focused unit tests for deviation evaluation and preview rendering helpers that can run without cameras.
- Decide whether to add linting or type checking as explicit development dependencies.
- Review packaging output and decide whether generated `NeckGuard.spec` should remain ignored or become a maintained build input.

## Risks

- Full runtime validation needs Windows desktop APIs, two cameras, and MediaPipe dependencies.
- Packaging validation can be slow and writes large ignored output to `build/` and `dist/`.
- The current repository has ignored local build and cache artifacts that should not be moved or deleted without approval.

## Next Decision

Confirm whether the next work should focus on broader tests, packaging reproducibility, runtime behavior, or UI polish.
