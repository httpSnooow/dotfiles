# Changelog

All notable changes to this repository are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Conventional Commits](https://www.conventionalcommits.org/).

## [Unreleased]

### Added
- Dynamic OpenGraph social preview PNG generator (`.github/assets/social-preview.png`) compositing real desktop captures (`tiling.webp` + `switcher.webp`).
- Dedicated **Native GlazeWM Suite** and **Customization and Cherry-Pick** sections in `README.md`, promoting live desktop screenshots above the fold.
- Interactive `promptStringOnce` onboarding in `home/.chezmoi.toml.tmpl` for portable forks (with non-interactive env var fallbacks for CI).
- Modular flags in `bootstrap.ps1` (`-DryRun`, `-SkipPackages`, `-SkipExtras`, `-SkipExtensions`, `-RepoUrl`).
- Community health files: `CONTRIBUTING.md`, `CHANGELOG.md`, GitHub YAML Issue Forms, Discussions routing, and PR template.

### Changed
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
