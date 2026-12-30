# Dotfiles Repository (`chezmoi`)

This repository manages a reproducible, keyboard-first **Windows 11** environment using **chezmoi** (`.chezmoiroot` → `home/`), **Scoop**, **WinGet**, a single-source-of-truth color/corner engine (`scripts/sync_palette.py`), and 15 native C#/C GlazeWM helpers under `tools/glzr/` (plus `tools/copyq/copyq-geom.c`).

## Architecture & Context

- **Architecture overview:** [`docs/architecture.md`](./docs/architecture.md)
- **Public inventory & keybindings:** [`README.md`](./README.md)
- **Full operational runbooks (agent skill):** `home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md` (and `references/`)

## Editing Rules

1. **Source vs. runtime:** Always edit files under `home/`, `tools/glzr/`, or `extras/` — never only the deployed copy in `$HOME` or `scoop\persist`.
2. **Modular lifecycle hooks (`home/.chezmoiscripts/`):**
   - `05_install-packages.ps1.tmpl` — opt-in declarative Scoop (`packages.json`) + WinGet (`winget.json`) package sync (`auto_sync_packages`)
   - `10_deploy-extras.ps1.tmpl` — deploys `extras/` configs (including portable `extras/zen/profile/` to every `*.Default*` profile; update `$hashes` if adding new `extras/` files)
   - `20_build-glzr.ps1.tmpl` — builds `tools/glzr/*` into `$HOME\.glzr\*` (uses dynamic Go template `glob` on `src/*`, so new `.cs`/`.c` files are tracked automatically)
   - `30_sync-os-themes.ps1.tmpl` — zero-UAC OS theme, Windhawk & Nilesoft sync
   - `zz98_apply-palette.ps1.tmpl` & `zz99_apply-corners.ps1.tmpl` — re-apply active local out-of-git overlays
3. **Reusable `.chezmoitemplates/`:**
   - IDE shared keys live in `home/.chezmoitemplates/ide-shared-settings.json.tmpl`; IDE-specific deltas live in `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/settings.json.tmpl`.
   - Modular PowerShell profile segments live in `home/.chezmoitemplates/powershell/{10..60}-*.ps1` (inlined with zero startup overhead into both PS 5.1 and PS 7 profiles).
4. **Palettes (`palette.yaml` & `scripts/palette_targets/`):** If adding/removing color literals in a file listed in `scripts/palette_specs.json`, run `python scripts/sync_palette.py --respec <rel_path>`.
5. **Verification before finishing:**
   ```powershell
   just check       # palette parity + 27 pytest suites (tests/) + 15 C# suites + templates + E2E apply + gitleaks
   just lint        # ruff check scripts/ tests/
   just lint-ps     # PSScriptAnalyzer across PowerShell scripts & templates
   dots-status      # safe 3-way chezmoi status
   ```
