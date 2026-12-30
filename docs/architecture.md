# Architecture Overview

This repository manages a reproducible, keyboard-first **Windows 11** environment using **chezmoi**, **Scoop**, **WinGet**, a single-source-of-truth (SSOT) color/corner engine, and a native C#/C daemon host for GlazeWM.

## Repository Layout

```text
dotfiles/
├── home/                         # chezmoi source root (.chezmoiroot) -> deployed into $HOME
│   ├── .chezmoi.toml.tmpl        # Portable machine data (profile, git_name, git_email, optional age)
│   ├── .chezmoiexternal.toml.tmpl# Declarative SHA-256 external archives (wallpapers + AYU .msstyles)
│   ├── .chezmoiignore            # Machine-local / credential files excluded from apply
│   ├── .chezmoiscripts/          # Modular lifecycle hooks (10 extras, 20 glzr build, 30 OS themes, zz98/zz99 overlays)
│   ├── .chezmoitemplates/        # Reusable partials (shared IDE settings for VS Code / Antigravity / Cursor)
│   ├── dot_config/               # XDG-style configs (palette.yaml, yasb, tacky-borders, starship, bat, copyq, ...)
│   ├── dot_glzr/                 # Runtime WM configs only (GlazeWM config.yaml.tmpl + daemon JSON configs)
│   └── AppData/                  # Windows AppData configs (Neovim, IDEs, Zen Browser, Kanata, Vencord, ...)
├── tools/
│   └── glzr/                     # 16 native C#/C GlazeWM daemon & modal projects (src/, tests/, build.ps1)
├── extras/                       # Configs deployed outside $HOME (Scoop persist, MSIX, ProgramData, Registry)
├── scripts/                      # Palette/corner sync engines, msstyles recolorer, doctor & sync wrapper
├── tests/                        # 25 pytest verification suites (configured in pyproject.toml)
├── assets/                       # Auto-generated dark/light SVGs + WebP showcase screenshots
├── .github/                      # Windows CI, Dependabot, YAML Issue Forms, PR template & social preview
├── CONTRIBUTING.md               # Contribution & new palette guide
├── CHANGELOG.md                  # Release history (Keep a Changelog)
├── bootstrap.ps1                 # Modular user-space bootstrap (-DryRun, -SkipPackages, -RunAdminSetup)
└── justfile                      # Task runner (`just check`, `just test`, `just test-cs`, `just apply`, `just doctor`)
```

## Core Architectural Invariants

1. **Clean Separation of Config vs. Code**
   - `home/` (the `.chezmoiroot`) contains only declarative dotfiles and runtime configs — never compilable C#/C sources or unit tests.
   - All 16 native GlazeWM helpers live in `tools/glzr/<project>/` and compile into `$HOME\.glzr\<project>\*.exe` automatically on `chezmoi apply` via `home/.chezmoiscripts/run_onchange_after_20_build-glzr.ps1.tmpl` (using dynamic Go template `glob` hashing so new `.cs`/`.c` files are tracked automatically).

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
   - Run `just check` locally (or via GitHub Actions on `windows-latest`):
     1. `gitleaks` secret scan (also enforced on every commit via `.githooks/pre-commit`)
     2. `ruff check scripts/ tests/`
     3. `python scripts/sync_palette.py --check`
     4. `python scripts/verify_templates.py` (renders every `.tmpl` and parses rendered PowerShell hooks via AST)
     5. `python scripts/run_csharp_tests.py` (compiles and executes all 16 C# unit test suites)
     6. `pytest -q` (25 Python verification suites)
