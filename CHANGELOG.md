# Changelog

All notable changes to this repository are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Conventional Commits](https://www.conventionalcommits.org/).

## [Unreleased]

### Changed
- Grouped maintenance scripts and tests by domain, preserving existing command paths and Python imports. See the [domain map](./docs/architecture.md#maintenance-by-domain).

### Added
- Saved component choices and terminal and desktop presets across bootstrap, chezmoi, the package hook and locked package recovery.
- [Generated application catalog](./docs/applications.md) with package versions, configuration paths and dependencies, plus a [fork and customization guide](./docs/fork-and-customize.md).
- Optional `bootstrap.ps1 -LockedPackages` for exact Scoop and WinGet versions, with a read-only audit and recovery instructions.
- Hashed Python development dependencies and explicit CI versions for chezmoi, Neovim and PSScriptAnalyzer.
- Isolated checks for repeat application of both machine profiles and retries of the package hook.

### Fixed
- Bootstrap verifies the Scoop installer and AutoHideMouseCursor archive before use. Failed package installations now leave hook 05 eligible for retry.

## [1.1.1] - 2026-12-30

### Fixed
- `dots-status` and `dots-apply` now detect pending hooks when only external configuration or native source files change. The two always-run overlays still allow a clean no-op.
- Zen profiles, Flow Launcher’s KeybindCheatsheet, mpv and Sioyek now track nested file contents and names when deciding whether to redeploy.
- The `work` profile skips Vencord installation, Discord patching, settings and runtime theme updates. Existing installations are left in place.
- Bootstrap stops before optional setup when `chezmoi apply` fails and returns its exit code.
- Optional age encryption is configured at the TOML root. Existing users of `DOTFILES_AGE_RECIPIENT` should check their local chezmoi configuration and move `encryption = "age"` above the first section if it appears under `[diff]`.
- Windows Git now accepts the Scoop Delta pager path. The isolated apply test checks that Git can parse the rendered configuration.

## [1.1.0] - 2026-12-30

### Added
- Declarative WinGet DSC configuration (`home/dot_config/packages/configuration.dsc.yaml`), operational runbook (`docs/troubleshooting.md`), and ADR 0001 (`docs/adr/0001-native-csc-glzr-monorepo.md`).
- Automated SHA-pinned GitHub Release workflow (`.github/workflows/release.yml`) generating `SHA256SUMS.txt` and extracting release notes from `CHANGELOG.md`.
- Parallel 3-job GitHub Actions CI (`lint-and-security` on Ubuntu with SHA-256 verified `gitleaks`/`actionlint` + offline `lychee` link check; `verify-powershell-and-csharp` with cached `PSScriptAnalyzer`; `verify-python-and-e2e`).
- Orphan `media` branch hosting showcase WebP screenshots & animated demo (`scripts/publish_media.py`, `just publish-media`) to keep `main` clones lightweight.
- Active `profile` (`personal`/`work`) conditioning across `.chezmoiignore` (Vencord skip on `work`), `dot_gitconfig.tmpl` (`~/.gitconfig.work`), and `10_deploy-extras.ps1.tmpl` (Wallpaper Engine skip on `work`), verified E2E.
- `just setup-hooks` recipe and automatic `git config core.hooksPath .githooks` wiring in `bootstrap.ps1`.
- Quick navigation bar in `README.md`.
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
- Moved `tacky-borders` (`v1.6.0`) and `mousemaster` (`96`) from unpinned imperative downloads in `bootstrap.ps1` to SHA-256 verified declarative entries in `home/.chezmoiexternal.toml.tmpl`.
- Parameterized remaining personal identity handles in `home/dot_config/fastfetch/config.jsonc.tmpl` and `home/dot_config/zen/startpage/index.html.tmpl` using `prompt_user` and `github_user`.
- Aligned daemon/test counts (`15` native daemons, `42` total test suites) across `CONTRIBUTING.md`, `scripts/generate_assets.py`, SVG/PNG assets, and GitHub repository metadata.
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
