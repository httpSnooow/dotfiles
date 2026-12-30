# Changelog

All notable changes to this repository are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Conventional Commits](https://www.conventionalcommits.org/).

## [Unreleased]

### Added
- End-to-end verification (`scripts/verify_e2e_apply.py`, `just e2e`, and CI step) testing `bootstrap.ps1 -DryRun` and real `chezmoi init --apply` in isolated fork-default and opt-in sandboxes.
- Expanded `PSScriptAnalyzer` (`scripts/lint_powershell.ps1`) to cover `tools/glzr/*/build.ps1` and rendered `home/.chezmoiscripts/*.ps1.tmpl` hooks.
- Security & community governance files (`SECURITY.md`, `CODE_OF_CONDUCT.md`), least-privilege `permissions: contents: read`, SHA-pinned GitHub Actions, `PSScriptAnalyzer` linting (`.PSScriptAnalyzerSettings.psd1`, `scripts/lint_powershell.ps1`, `just lint-ps`), and `pip` Dependabot monitoring.
- Declarative WinGet manifest (`home/dot_config/packages/winget.json`) and opt-in `home/.chezmoiscripts/run_onchange_before_05_install-packages.ps1.tmpl` hook (`auto_sync_packages`).
- Template-aware opt-in exclusion for personal Portuguese AI rules/skills & Copilot instructions (`.gemini/config/**`, `.github/copilot/**`) in `home/.chezmoiignore` (`include_personal_ai_rules`) for cleaner community forks.
- Inspect-before-running `bootstrap.ps1` instructions in `README.md`.
- Dynamic OpenGraph social preview PNG generator (`.github/assets/social-preview.png`) compositing real desktop captures (`tiling.webp` + `switcher.webp`).
- Dedicated **Native GlazeWM Suite** and **Customization and Cherry-Pick** sections in `README.md`, promoting live desktop screenshots above the fold.
- Interactive `promptStringOnce` onboarding in `home/.chezmoi.toml.tmpl` for portable forks (with non-interactive env var fallbacks for CI).
- Modular flags in `bootstrap.ps1` (`-DryRun`, `-SkipPackages`, `-SkipExtras`, `-SkipExtensions`, `-RepoUrl`).
- Community health files: `CONTRIBUTING.md`, `CHANGELOG.md`, GitHub YAML Issue Forms, Discussions routing, and PR template.

### Changed
- Eliminated DRY duplication in `bootstrap.ps1`: removed the hardcoded 59-package Scoop fallback array and duplicated `extras/` deployment blocks by initializing the chezmoi repo first, reading `packages.json`/`winget.json` directly, and delegating all `extras/`, daemon builds, and OS theme syncs to `chezmoi apply`.
- Enforced Config-vs.-Code separation by moving `home/dot_config/copyq/copyq-geom.c` to `tools/copyq/copyq-geom.c`, removing the retired legacy `tools/glzr/wezterm-launcher/` project, dead ignored `home/dot_claude/settings.json`, and legacy `extras/windows-themes/cursors/windows-11-concept-light/` binaries, and making `home/dot_gitconfig.tmpl` `delta` pager resolution portable (`stat` + `lookPath` fallback).
- Moved Zen Browser profile template out of `home/AppData/Roaming/zen/Profiles/<machine-id>/` into portable `extras/zen/profile/` deployed across all `*.Default*` profiles (eliminating phantom profile folders on other machines).
- Modularized the monolithic 1,058-line PowerShell profile into 6 focused templates under `home/.chezmoitemplates/powershell/` (inlined at `chezmoi apply` time with zero startup latency penalty) and refactored `scripts/palette_targets.py` into a modular `scripts/palette_targets/` package (`core`, `spec_apps`, `apps`, `windows_os`).
- Completed English standardization in `bootstrap.ps1` and replaced remaining personal username placeholders in test fixtures/docstrings.
- Standardized public CLI and Palette Switcher UI strings to English (`bootstrap.ps1`, `tools/glzr/palette-switcher`).
- Replaced macOS traffic lights in Hero/Social SVGs with authentic GlazeWM workspace indicator pills and synced package/mod counts (`59 packages`, `53 Windhawk mods`).
- Parameterized personal identity paths/handles across Git, Neovim Alpha, Espanso (`personal.yml.example`), Antigravity CLI, Zen Browser profile discovery, and PowerToys Run.
- Reorganized Python test suites from `scripts/test_*.py` into `tests/` and optimized GitHub Actions CI with official actions and pip caching.

## [1.0.0] - 2026-12-30

### Added
- Clean separation of config vs. code (`.chezmoiroot` → `home/`, 16 native C#/C GlazeWM helpers under `tools/glzr/`).
- Modular `home/.chezmoiscripts/` lifecycle hooks with dynamic Go template `glob` hashing and shared IDE templates in `home/.chezmoitemplates/`.
- Declarative external binary assets via `home/.chezmoiexternal.toml.tmpl` verified with SHA-256 against GitHub Release `assets-v1`.
- Out-of-git runtime palette & corner overlays (`Alt+Shift+T`, `Ctrl+L`, `Ctrl+B`, OKLCH `Ctrl+G`) across ~50 targets with zero-UAC daily operations.
- Full Windows CI pipeline (`gitleaks`, `ruff`, palette parity, chezmoi template + PowerShell AST verification, 16 C# test suites, and 25 `pytest` suites).
- `justfile`, `pyproject.toml`, MIT `LICENSE`, `docs/architecture.md`, `dots-doctor` runtime diagnostics, and Dependabot.
