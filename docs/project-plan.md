# Project Plan

## Current Goal

Deliver the coherent desktop UI redesign as a verified Windows package and keep future completed versions available through the managed desktop release.

## Current Scope

- Preserve the documented dual-camera calibration and monitoring workflow.
- Keep live camera evidence as the primary preview object and posture action as the secondary object.
- Use one shared compact dark system across preview, settings, break coach, and desktop badge.
- Preserve calibration, continuous-alert, break reminder, settings, and metrics behavior.
- Validate normal, calibration, alert, break, and task-window states from the current revision.
- Keep MediaPipe model assets tracked under `utils/config/`.
- Keep local dependency, build, cache, and generated output folders ignored.
- Keep repository documentation, focused unit coverage, and validation commands current as features are added.
- Publish completed versions to `Desktop\NeckGuard\` and keep `Desktop\NeckGuard.lnk` pointed at the verified package.

## Non-Goals For This Pass

- No posture threshold or calibration algorithm changes.
- No dependency pinning or promotion of generated `NeckGuard.spec` in this pass.
- No source-layout migration or cleanup deletion.

## First Useful Workflow

1. Create or activate `.venv`.
2. Install `requirements.txt`.
3. Run `python app.py`.
4. Use the tray menu to start calibration.
5. Monitor front and side camera posture.
6. Build and publish the committed version with `build_windows.ps1`.

## Near-Term Work Candidates

- Add a small usage history view from existing metrics logs.
- Decide whether to add linting or type checking as explicit development dependencies.
- Review packaging output and decide whether generated `NeckGuard.spec` should remain ignored or become a maintained build input.
- Pin build dependencies after the packaged desktop workflow is verified with both cameras.

## Risks

- Full runtime validation needs Windows desktop APIs, two cameras, and MediaPipe dependencies.
- Packaging validation can be slow and writes generated work files outside the repository to `%LOCALAPPDATA%\NeckGuard\build`, plus ignored distributable output to `dist/`.
- The current repository has ignored local build and cache artifacts that should not be moved or deleted without approval.

## Next Decision

Validate the published desktop app with both cameras, then address dependency reproducibility in a separately verified change.
