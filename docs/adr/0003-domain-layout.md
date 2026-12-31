# ADR 0003: Organize maintenance code by responsibility

- **Status** Accepted
- **Date** 2026-12-31
- **Scope** Media commands, pytest discovery and native Windows Forms

## Context

Users invoke scripts through both `just` and saved paths. Some tests used roadmap phase numbers, and three Windows Forms mixed input handling with calculations that could be tested independently.

## Decision

Move related implementations together when they share an operational purpose. [Media scripts](../../scripts/media/) own showcase capture, recording, audio and publishing. The original command paths forward calls to the new files. Recipes use the canonical paths directly. Python modules use snake_case and PowerShell media scripts use kebab-case.

Group pytest files by the behavior under test. Run one domain with `pytest -q tests/media`, or run the whole tree with `just test`. Keep shared fixtures in `tests/conftest.py`. Native C# tests stay beside the sources they compile, following [ADR 0001](./0001-native-csc-glzr-monorepo.md).

WinForms classes own event handling, UI dispatch and native resources. The palette switcher shares a single thumbnail request path and delegates image loading and cropping to `WallpaperThumbnail`. Workspace Overview uses the same geometry for rendering and pointer selection. Control Center computes keyboard and pointer values in its model before applying changes through the system bridge.

## Consequences

The old media paths add a small forwarding layer. Compatibility tests exercise the CLI and Python exports. Other scripts can migrate independently as their callers are identified. The native test suites can cover calculation boundaries without launching windows. Changes to painting, focus or animation still require interactive verification.
