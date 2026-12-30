# Dotfiles Repository (`chezmoi`)

This repository manages a reproducible, keyboard-first **Windows 11** environment using **chezmoi** (`.chezmoiroot` → `home/`), **Scoop**, **WinGet**, a single-source-of-truth color/corner engine (`scripts/sync_palette.py`), and 16 native C#/C GlazeWM helpers under `tools/glzr/`.

## Architecture & Context

- **Architecture overview:** [`docs/architecture.md`](./docs/architecture.md)
- **Public inventory & keybindings:** [`README.md`](./README.md)
- **Full operational runbooks (agent skill):** `home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md` (and `references/`)

## Editing Rules

1. **Source vs. runtime:** Always edit files under `home/`, `tools/glzr/`, or `extras/` — never only the deployed copy in `$HOME` or `scoop\persist`.
2. **Modular lifecycle hooks (`home/.chezmoiscripts/`):**
   - `10_deploy-extras.ps1.tmpl` — deploys `extras/` configs (update `$hashes` if adding new `extras/` files)
   - `20_build-glzr.ps1.tmpl` — builds `tools/glzr/*` into `$HOME\.glzr\*` (uses dynamic Go template `glob` on `src/*`, so new `.cs`/`.c` files are tracked automatically)
   - `30_sync-os-themes.ps1.tmpl` — zero-UAC OS theme, Windhawk & Nilesoft sync
   - `zz98_apply-palette.ps1.tmpl` & `zz99_apply-corners.ps1.tmpl` — re-apply active local out-of-git overlays
3. **Shared IDE settings:** Edit shared keys once in `home/.chezmoitemplates/ide-shared-settings.json.tmpl`; IDE-specific deltas live in `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/settings.json.tmpl`.
4. **Palettes (`palette.yaml`):** If adding/removing color literals in a file listed in `scripts/palette_specs.json`, run `python scripts/sync_palette.py --respec <rel_path>`.
5. **Verification before finishing:**
   ```powershell
   just check       # palette parity + 25 pytest suites (tests/) + 16 C# suites + templates + gitleaks
   just lint        # ruff check scripts/ tests/
   dots-status      # safe 3-way chezmoi status
   ```
