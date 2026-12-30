# Architecture Overview

This repository manages a reproducible, keyboard-first **Windows 11** environment using **chezmoi**, **Scoop**, **WinGet**, a single-source-of-truth (SSOT) color/corner engine, and a native C#/C daemon host for GlazeWM.

## Repository Layout

```text
dotfiles/
├── home/                         # chezmoi source root (.chezmoiroot) -> deployed into $HOME
│   ├── .chezmoi.toml.tmpl        # Portable machine data (profile, git_name, git_email, opt-in flags, optional age)
│   ├── .chezmoiexternal.toml.tmpl# Declarative SHA-256 external archives (wallpapers + AYU .msstyles)
│   ├── .chezmoiignore            # Template-aware exclusions (machine-local files & opt-in personal AI rules for forks)
│   ├── .chezmoiscripts/          # Modular lifecycle hooks (05 packages, 10 extras, 20 glzr build, 30 OS themes, zz98/zz99 overlays)
│   ├── .chezmoitemplates/        # Reusable partials (shared IDE settings + 6 modular PowerShell profile segments)
│   ├── dot_config/               # XDG-style configs (palette.yaml, packages/winget.json, scoop/packages.json, yasb, starship, ...)
│   ├── dot_glzr/                 # Runtime WM configs only (GlazeWM config.yaml.tmpl + daemon JSON configs)
│   └── AppData/                  # Windows AppData configs (Neovim, IDEs, Kanata, Vencord, Yazi, ...)
├── tools/
│   ├── copyq/                    # Native Win32 CopyQ geometry & DWM rounded-corner helper (`copyq-geom.c`)
│   └── glzr/                     # 15 native C#/C GlazeWM daemon & modal projects (src/, tests/, build.ps1)
├── extras/                       # Configs deployed outside $HOME (Zen profile template, Flow Launcher, PowerToys, Windhawk, Themes, ...)
├── scripts/                      # Palette/corner sync engines (palette_targets/ package), PowerShell linter, E2E verifier, doctor & sync wrapper
├── tests/                        # 27 pytest verification suites (configured in pyproject.toml)
├── assets/                       # Auto-generated dark/light SVGs + WebP showcase screenshots
├── .github/                      # SHA-pinned Windows CI, Dependabot (actions + pip), YAML Issue Forms, PR template & social preview
├── SECURITY.md                   # Vulnerability disclosure policy & security design principles
├── CODE_OF_CONDUCT.md            # Contributor Covenant v2.1
├── CONTRIBUTING.md               # Contribution & new palette guide
├── CHANGELOG.md                  # Release history (Keep a Changelog)
├── bootstrap.ps1                 # Modular user-space bootstrap (-DryRun, -SkipPackages, -RunAdminSetup)
└── justfile                      # Task runner (`just check`, `just lint`, `just lint-ps`, `just test`, `just test-cs`, `just doctor`)
```

## Core Architectural Invariants

1. **Clean Separation of Config vs. Code**
   - `home/` (the `.chezmoiroot`) contains only declarative dotfiles and runtime configs — never compilable C#/C sources or unit tests.
   - All 15 native GlazeWM helpers live in `tools/glzr/<project>/` (and the CopyQ Win32 helper in `tools/copyq/copyq-geom.c`), compiling into `$HOME\.glzr\<project>\*.exe` automatically on `chezmoi apply` via `home/.chezmoiscripts/run_onchange_after_20_build-glzr.ps1.tmpl` (using dynamic Go template `glob` hashing so new `.cs`/`.c` files are tracked automatically).

2. **Single-Source-of-Truth Palette + Out-of-Git Runtime Overlays**
   - `home/dot_config/colors/palette.yaml` and `home/dot_config/colors/palettes/*.yaml` define all 9 presets (plus dynamic `dawn` Light synthesis and OKLCH wallpaper extraction).
   - Live switches (`Alt+Shift+T`, `Ctrl+L`, `Ctrl+B`) write state strictly to untracked `~/.config/colors/{palette,corners}.local.json` and deploy rendered overlays directly to `$HOME` / Scoop / `%LOCALAPPDATA%\chezmoi-theme-sync\` — keeping `git status` 100% clean.
   - `home/.chezmoiscripts/run_after_zz98_apply-palette.ps1.tmpl` and `run_after_zz99_apply-corners.ps1.tmpl` re-apply active local overlays automatically after any `chezmoi apply`.
   - `scripts/dotfiles-sync.ps1` (`dots-status` / `dots-apply`) performs 3-way drift classification to distinguish genuine manual edits from active local overlays.

3. **Declarative External Binary Assets**
   - Heavy binary assets (wallpapers and base Niivu AYU `.msstyles`) are published in GitHub Release `assets-v1` and fetched declaratively by `home/.chezmoiexternal.toml.tmpl` with SHA-256 verification.

4. **Zero-UAC Daily Operations**
   - `bootstrap.ps1` runs in user-space so Scoop, chezmoi, CopyQ, and editor extensions never inherit elevated tokens.
   - One-time Admin scripts (`extras/windhawk/setup-windhawk-ctl-acl.ps1`, `extras/windows-themes/setup-phase3-admin.ps1`) grant narrowly scoped ACLs so daily palette/corner/theme/lockscreen/menu switches run 100% zero-UAC while keeping security-sensitive targets (DWM, LockApp, `C:\ProgramData\Windhawk`) Admin-only.

5. **Verification Pipeline**
   - Run `just check` / `just lint` / `just lint-ps` locally (or via least-privilege, SHA-pinned GitHub Actions on `windows-latest`):
     1. `gitleaks` secret scan (also enforced on every commit via `.githooks/pre-commit`)
     2. `PSScriptAnalyzer` (`scripts/lint_powershell.ps1` + `.PSScriptAnalyzerSettings.psd1`, including `tools/glzr/*/build.ps1` and rendered `.chezmoiscripts/*.ps1.tmpl`)
     3. `ruff check scripts/ tests/`
     4. `python scripts/sync_palette.py --check`
     5. `python scripts/verify_templates.py` (renders every `.tmpl` + `.chezmoiignore` and parses rendered PowerShell hooks via AST)
     6. `python scripts/verify_e2e_apply.py` (executes `bootstrap.ps1 -DryRun` and full `chezmoi init --apply` in isolated fork & opt-in sandboxes)
     7. `python scripts/run_csharp_tests.py` (compiles and executes all 15 C# unit test suites)
     8. `pytest -q` (27 Python verification suites)
