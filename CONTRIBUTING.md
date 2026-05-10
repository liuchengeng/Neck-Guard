# Contributing Guide

This repository is now a Windows tray application, not the original single-file posture detection prototype. Contributions should prioritize runnable, packageable, and maintainable changes.

## Branch Policy

- `main`: current stable line only. It must start successfully, match the documentation, and have at least basic local runtime or packaging validation.
- `feat/*`: new features, significant UI work, alert logic changes, state machine changes, or analysis pipeline changes.
- `fix/*`: focused bug fixes.
- `chore/*`: build, dependency, repository, and documentation maintenance.

Recommended workflow:

1. Pull the latest main branch.

```bash
git pull --rebase origin main
```

2. Create a branch from main.

```bash
git switch -c feat/<topic>
```

3. Validate locally.

Run at least one of the following, depending on the change:

```bash
python app.py
python -m py_compile app.py runtime/*.py camera/*.py utils/*.py vision/*.py
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

4. Commit in small, reviewable steps.

Commit message format:

```text
type(scope): summary
```

Examples:

```text
feat(runtime): add tray-based coaching preview
fix(capture): improve dual-camera backend fallback
docs(readme): update app architecture and usage
```

5. Push the branch and open a pull request.

## Pre-Push Checklist

Before pushing to `main`, confirm:

- The app can start.
- The dual-camera state machine has no obvious regression.
- `README.md` matches the current app structure.
- Packaging scripts still work when the change affects packaging.
- Generated artifacts such as `dist/`, `build/`, `.venv/`, logs, cached models, and generated `.spec` files are not committed.

## Documentation Requirements

Update documentation when changing:

- Startup entry points.
- Packaging flow.
- Settings file locations.
- Major user interactions.
- Branching or release policy.

Primary files to update:

- `README.md`
- `CONTRIBUTING.md`

## Code Conventions

- Keep the Windows desktop use case first.
- Avoid coupling UI, app lifecycle, monitoring state, and posture analysis in one file.
- Keep user-visible text in English.
- Keep generated artifacts separate from source code.

## Main Merge Bar

Use `feat/*` first for large work. Merge into `main` after self-testing, documentation updates, and basic runtime or packaging validation.

If a version still needs extra explanation about where to start it, which old files still matter, or how to package it, it usually should not go directly to `main`.
