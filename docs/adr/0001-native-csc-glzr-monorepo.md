# ADR 0001: Native GlazeWM Helpers in Monorepo Compiled via Inbox `csc.exe`

- **Status:** Accepted
- **Date:** 2026-12-30
- **Scope:** `tools/glzr/*`, `tools/copyq/copyq-geom.c`, `home/.chezmoiscripts/run_onchange_after_20_build-glzr.ps1.tmpl`

## Context

To bring Hyprland-class ergonomics (`hyprexpo` workspace overview, `swayosd`, `hyprsunset`, `hypridle`, `slidefade` window animations, `rofi`-style palette switcher, and named `special:` scratchpads) to Windows 11, this repository ships **15 native C#/C modules** hosted inside a single-CLR crash-recovering `glazewm-daemon` plus `<5ms` C IPC triggers.

Two structural questions arose as the suite matured:

1. **Repository topology:** Keep `tools/glzr/` inside the dotfiles monorepo (outside `.chezmoiroot` `home/`) vs. extract into a separate repository distributed via Scoop/WinGet.
2. **C# toolchain:** Compile against Windows' inbox .NET Framework 4.x compiler (`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`) vs. require the modern `.NET 8/9 SDK` (`dotnet build` / NativeAOT / `.sln`).

## Decision

1. **Monorepo with strict Config-vs.-Code separation:** Keep `tools/glzr/` and `tools/copyq/` at the repository root — completely outside `.chezmoiroot` (`home/`). `20_build-glzr.ps1.tmpl` hashes `tools/glzr/<project>/src/*` dynamically via Go template `glob` and compiles artifacts into `$HOME\.glzr\<project>\*.exe` on `chezmoi apply`.
2. **Zero-SDK inbox `csc.exe`:** Compile all 15 C# daemon/modal projects and their unit test suites (`scripts/run_csharp_tests.py`) using Windows' built-in .NET Framework 4.x `csc.exe`, avoiding any `.NET SDK` installation prerequisite.

## Consequences

### Positive
- **Zero extra bootstrap dependencies:** Any clean Windows 11 machine compiles all 15 daemons out of the box without downloading a ~700 MB `.NET SDK`.
- **Single-PR atomic parity:** Theme schemas (`theme.json`), corner overlays (`corners.local.json`), GlazeWM bindings, Python tests, and C# consumers evolve atomically in one commit and are verified together by `just check` and CI.
- **Fast incremental rebuilds:** `20_build-glzr.ps1.tmpl` only recompiles projects whose `src/` hash actually changed.
- **Tiny runtime footprint:** A single shared CLR host (`glazewm-daemon.exe`) runs 9 continuous modules with idle memory trimming and `<5ms` C IPC trigger latency.

### Trade-offs & Costs
- **Older C# language surface:** `.NET Framework 4.x` `csc.exe` lacks C# 12/13 syntax, nullable reference type analysis, Roslyn analyzers, and `dotnet test` / xUnit integration.
- **IDE ergonomics:** Without a `.csproj`/`.sln`, editors provide lighter C# IntelliSense out of the box.
- **Coupled adoption:** External users who want only `workspace-overview` or `palette-switcher` must clone the repository and run `build.ps1` rather than running `scoop install glazewm-overview`.

## Revisit Triggers

Re-evaluate extracting `tools/glzr/` into a standalone `.NET 9` / NativeAOT repository (published to Scoop/WinGet) if:
- External community adoption or PR volume on the daemons outgrows personal dotfiles maintenance, **or**
- A new module strictly requires modern WinRT / WinUI 3 / NativeAOT APIs unavailable from .NET Framework 4.x P/Invoke.
