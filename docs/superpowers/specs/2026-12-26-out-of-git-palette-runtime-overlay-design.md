# Out-of-Git Palette Runtime Overlay — Design

**Date:** 2026-12-26
**Status:** Draft (pending approval)
**Repository:** `C:\Users\forro\.local\share\chezmoi`

## 1. Intent & Why

Switching themes via `Alt+Shift+T` ([glazewm-palette-switcher.exe](file:///C:/Users/forro/.local/share/chezmoi/home/dot_glzr/palette-switcher/src/Program.cs) → [switch_palette.ps1](file:///C:/Users/forro/.local/share/chezmoi/scripts/switch_palette.ps1)) currently runs `python scripts/sync_palette.py --use <preset>` directly against the Git working tree. That mutates **68 tracked files** (`home/dot_config/colors/palette.yaml`, 43 files in `home/`, 10 files in `extras/`, `README.md`, and 14 SVGs in `assets/` + `.github/assets/`) whenever the active desktop theme differs from the committed repo baseline (`gruvbox-dark`).

As a result, every real config commit requires a fragile workaround: switching the repo back to `gruvbox-dark`, committing the real change, and re-running `sync_palette.py --use <active-theme>` — leaving 68 dirty files permanently in `git status`.

This design moves the active local palette state **outside Git** into `~/.config/colors/palette.local.json` and renders themed runtime targets directly to their runtime destinations — mirroring the proven out-of-git pattern already used by [sync_corners.py](file:///C:/Users/forro/.local/share/chezmoi/scripts/sync_corners.py) (`corners.local.json`, commit `e5d6082`) and `wallpapers.local.json`.

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Zero Git dirt on theme switches:** Running `Alt+Shift+T` or `switch_palette.ps1` modifies **0 files** inside `C:\Users\forro\.local\share\chezmoi`.
- **Clean repo baseline:** The Git repository stays pinned to a canonical baseline palette (`gruvbox-dark`, including `palette.yaml`, `README.md`, and the 14 showcase SVGs). Updating the repo baseline remains an explicit, opt-in operation (`python scripts/sync_palette.py --use <preset>`).
- **Composable overlays (`palette.local.json` + `corners.local.json`):** Switching palettes preserves `square` corners; toggling corners (`Ctrl+B`) preserves the active local palette (never reverting runtime files to the repo's `gruvbox-dark` baseline).
- **Safe manual `chezmoi apply`:** Running `chezmoi apply --force` after editing a real config (e.g., `glazewm/config.yaml.tmpl`, `keybindings.json`) deploys the new config and automatically re-applies the active local palette + corner style on top without flashing or reverting the desktop.
- **Faster theme switches:** `switch_palette.ps1` writes runtime targets directly instead of invoking a full `chezmoi apply` pass and regenerating 14 SVGs / `README.md` on every switch.
- **Preserved safe-mode drift protection:** `switch_palette.ps1` still blocks (exit 2) when a user has genuinely hand-edited a file in `$HOME`, while ignoring diffs explained solely by `palette.local.json` and/or `corners.local.json`.

### Non-Goals
- Eliminating `MM` entries in raw `chezmoi status` when local palette/corner overrides differ from the repo baseline (explicitly accepted trade-off of Approach 1).
- Changing `palette_specs.json` format, `palette.yaml` schema, or renaming fixed `rose-pine-nebula.*` slot filenames.
- Changing how `wallpapers.local.json` or Windhawk snapshots work (both are already out-of-git).

### Anti-Goals
- Never use `git update-index --skip-worktree` or `.git/info/exclude` tricks on tracked files (breaks `git pull`/`rebase` and masks real config edits).
- Never convert `home/` theme files into `chezmoi` `modify_` scripts or inject Go template tags into pure CSS/JSON/YAML config files.
- Never break existing `sync_palette.py --check`, `--diff`, `--use`, or `--respec` contracts for repo-baseline validation and CI tests.

## 3. Constraints

- **Platform & runtimes:** Windows 11, Python 3 (stdlib only for core scripts; Pillow optional for `ghost-halfblock.txt`), PowerShell 5.1+, `.NET Framework 4.x` (`csc.exe` for `palette-switcher`), `chezmoi`.
- **8 `.tmpl` files in `home/` are also palette targets:**
  - `home/AppData/Roaming/yazi/config/theme.toml.tmpl`
  - `home/dot_gitconfig.tmpl`
  - `home/dot_glzr/glazewm/config.yaml.tmpl`
  - `home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/user.js.tmpl`
  - `home/AppData/Roaming/Code/User/settings.json.tmpl`
  - `home/AppData/Roaming/Antigravity IDE/User/settings.json.tmpl`
  - `home/AppData/Roaming/Cursor/User/settings.json.tmpl`
  - `home/AppData/Roaming/flameshot/flameshot.ini.tmpl`
  All 8 currently only use `{{ .chezmoi.homeDir }}` and `{{ .chezmoi.homeDir | replace `/` `\\` }}`.
- **Privilege boundaries:** CopyQ theme reload must be skipped in elevated sessions; Nilesoft Shell `C:\Program Files\Nilesoft Shell\imports\theme.nss` writes must degrade gracefully on `PermissionError` when ACL is not configured; Windhawk/Windows themes run zero-UAC.
- **Line endings & BOM:** All runtime file writes must preserve original EOL (`\r\n` vs `\n`) and UTF-8 BOM via `read_text_preserve` / `write_text_preserve`.

## 4. Approaches Considered

### Approach 1 (Selected): Out-of-Git Runtime Overlay (`~/.config/colors/palette.local.json`)
- Mirrors `corners.local.json` (`sync_corners.py`): Git holds the canonical baseline (`gruvbox-dark` + `rounded` + docs/SVGs); local active state lives in `~/.config/colors/palette.local.json`; runtime targets are rendered directly to `$HOME`, Scoop persist, MSIX LocalState, `%LOCALAPPDATA%\chezmoi-theme-sync\`, and Program Files.
- **Pros:** Zero Git dirt; faster theme switches (skips full `chezmoi apply` + 14 SVG rebuilds); preserves `palette_specs.json`, syntax highlighting, and existing tests; unified mental model with `corners.local.json` and `wallpapers.local.json`.
- **Cons:** Raw `chezmoi status` shows ~43 themed files as `MM` when active palette ≠ baseline, so manual apply uses `chezmoi apply --force` (with `run_after_98_apply-palette` + `run_after_99_apply-corners` restoring local state automatically).

### Approach 2 (Rejected): Native `chezmoi` Rendering (`modify_` scripts / templates)
- Have `chezmoi` itself render `palette.local.json` during `chezmoi diff`/`apply` so both `git status` and `chezmoi status` stay clean.
- **Why rejected:** Requires relocating or wrapping ~43 files in `home/` into `modify_` scripts (breaking `chezmoi edit`, natural file layout, and `palette_specs.json`), slows down `chezmoi diff`, and still cannot cover the 10 `extras/` targets (which still require an external runtime overlay).

### Discarded Weak Alternatives
- `git update-index --skip-worktree`: breaks `git pull`/`rebase` and silently hides real edits in themed configs.
- Only excluding `README.md` + 14 SVGs from switches: still leaves 54 tracked files dirty in Git.

## 5. Architecture & Component Design

### 5.1 Local State Contract (`~/.config/colors/palette.local.json`)
- **Path:** `<HOME>/.config/colors/palette.local.json` (untracked, alongside `corners.local.json` and `wallpapers.local.json`).
- **Schema:**
  ```json
  {
    "preset": "everforest-dark"
  }
  ```
- **Resolution precedence:**
  1. If `palette.local.json` exists and names a valid preset in `home/dot_config/colors/palettes/<preset>.yaml`, that preset is the active local palette.
  2. If `palette.local.json` is absent, fall back to the repo baseline (`home/dot_config/colors/palette.yaml`, matching preset stem if identifiable, else `None`).
  3. If `palette.local.json` is corrupt or references an unknown preset, raise a clear `PaletteError` in CLI operations (and fail safely to baseline in UI readers like `palette-switcher`).

### 5.2 Runtime Deployment Engine (`scripts/sync_palette.py` + `scripts/palette_runtime.py`)
Keep repo-baseline commands (`--write`, `--check`, `--diff`, `--use`, `--respec`) 100% backwards-compatible, and add out-of-git runtime CLI commands (mirroring `sync_corners.py`):

- `python scripts/sync_palette.py --status [--home DIR]` — print active local preset stem (or baseline stem).
- `python scripts/sync_palette.py --set <PRESET> --apply-runtime [--files-only] [--home DIR]` — validate preset, persist `~/.config/colors/palette.local.json`, and deploy all runtime targets without touching any file in `RepoRoot`.
- `python scripts/sync_palette.py --apply-runtime [--files-only] [--home DIR]` — re-apply currently active local preset to runtime destinations (no-op if no active override when `--only-if-override` is passed, or always renders active preset).
- `python scripts/sync_palette.py --filter-non-local-drift [--home DIR] [PATH ...]` — safe-mode pre-flight drift filter (see §5.4).
- `python scripts/sync_palette.py --list-presets [--home DIR]` — mark `*` on the active local preset (from `palette.local.json`, fallback to repo `palette.yaml`).

#### Runtime Target Mapping (53 runtime targets + `palette.yaml` + side-effects; 14 docs/SVGs skipped)
1. **Docs & showcase assets (14 targets — `README.md`, `assets/**/*.svg`, `.github/assets/social-preview.svg`):** **Skipped** in `--apply-runtime` mode. Never modified during runtime switches.
2. **Active palette YAML (`~/.config/colors/palette.yaml`):** Copy validated preset YAML (with refreshed `rgb:` metadata via `write_metadata` on the runtime copy) to `<HOME>/.config/colors/palette.yaml`.
3. **43 `home/` targets:**
   - Map `home/...` to `<HOME>/...` (handling `dot_` → `.`, `readonly_` → stripped, `executable_` → stripped, `.tmpl` → stripped).
   - Read source from `root / target.rel`, run `target.render(src_text, palette)` (or `target.render_root(root, cur_runtime_text, palette)` for `ghost-halfblock.txt`).
   - For `.tmpl` targets, expand template expressions after color rendering:
     - `{{ .chezmoi.homeDir | replace `/` `\\` }}` → `home_fwd.replace("/", "\\\\")` (matches Go template output used in JSON/TOML strings).
     - `{{ .chezmoi.homeDir }}` → `home_fwd` (`str(home_dir).replace("\\", "/")`).
     - Fallback: if `{{` still remains in output, invoke `chezmoi execute-template` with source context; fail clearly if unavailable.
   - Write to `<HOME>/...` only if content differs (preserving BOM/EOL).
   - **Home-adjacent mirrors:**
     - `home/dot_config/copyq/nebula-items.css` → also mirror to `<SCOOP>/apps/copyq/current/config/copyq/themes/nebula-items.css` when that directory exists.
     - `home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/{user.js.tmpl,chrome/*}` → also mirror updated files to any sibling `<HOME>/AppData/Roaming/zen/Profiles/*.Default*` profiles.
4. **10 `extras/` targets:**
   - `extras/btop/themes/rose-pine-nebula.theme` → write to all existing btop install dirs (Scoop `~/scoop/apps/btop/current/themes/`, WinGet `Packages/*btop*/btop4win/themes/`, WinGet `Links/themes/` if `btop.exe` exists there).
   - `extras/flow-launcher/Themes/Rose Pine Nebula.xaml` → `<SCOOP>/persist/flow-launcher/UserData/Themes/Rose Pine Nebula.xaml`.
   - `extras/windows-terminal/settings.json` → `<LOCALAPPDATA>/Packages/Microsoft.WindowsTerminal*/LocalState/settings.json`.
   - `extras/powertoys/CmdPal/settings.json` → `<LOCALAPPDATA>/Packages/Microsoft.CommandPalette*/LocalState/settings.json`.
   - `extras/mpv/mpv.conf` → `<SCOOP>/persist/mpv/portable_config/mpv.conf`.
   - `extras/sioyek/prefs_user.config` → `<SCOOP>/persist/sioyek/prefs_user.config`.
   - `extras/windows-themes/windows-theme.json` → `<LOCALAPPDATA>/chezmoi-theme-sync/windows-theme.runtime.json`.
   - `extras/windows-themes/Custom.theme` → `<LOCALAPPDATA>/chezmoi-theme-sync/Custom.runtime.theme`.
   - `extras/windhawk/windhawk-theme.json` → `<LOCALAPPDATA>/chezmoi-theme-sync/windhawk-theme.runtime.json`.
   - `extras/nilesoft-shell/imports/theme.nss` → `C:\Program Files\Nilesoft Shell\imports\theme.nss` (only when `home_dir == Path.home()`; silently skip on `PermissionError`).
5. **Runtime side-effects (when not `--files-only`, or selective):**
   - **Codex Desktop (`~/.codex/config.toml`):** Always update `[desktop.appearanceDarkChromeTheme]` and `[desktop.appearanceDarkChromeTheme.semanticColors]` in-place if `~/.codex/config.toml` exists.
   - **`bat` theme cache:** Run `bat cache --build` (with `BAT_CONFIG_DIR=<HOME>/.config/bat`) whenever `Rose-Pine-Nebula.tmTheme` changed (and not in `--files-only`? Actually `bat cache --build` is fast and side-effect-free on GUI; run it whenever `Rose-Pine-Nebula.tmTheme` changed and `home_dir is None`).

### 5.3 Single-Pass Composition (`palette.local.json` + `corners.local.json`) *(Builder-Review Call)*
**Critical invariant:** Palette and corner overlays must compose in a single pass with **zero double-write flicker** (e.g., never writing `rounded` `yasb/styles.css` and overwriting with `square` 200ms later, and never overwriting `windhawk-theme.runtime.json` with `rounded` before Windhawk applies).

- **When `sync_palette.py --apply-runtime` runs:**
  - `palette_runtime.py` reads the active corner style from `corners.local.json` (`rounded` | `square`).
  - For each of the 12 shared palette+corner targets (`glazewm/config.yaml.tmpl`, `tacky-borders/config.yaml`, `yasb/styles.css`, `window-animations/config.json`, `flow-launcher/.../Rose Pine Nebula.xaml`, `copyq/nebula-items.css`, `copyq/rose-pine-nebula.ini`, `windhawk/windhawk-theme.json`, `nilesoft-shell/imports/theme.nss`, `Vencord/themes/rose-pine-nebula.theme.css`, `vscode/custom.css`, `zen/.../rose-pine-nebula.css`), `palette_runtime.py` runs `palette_render` → (template expansion if `.tmpl`) → `corner_render(..., active_corner_style)` **in memory** and performs a **single write** to the runtime destination.
  - Because `home/dot_config/yasb/config.yaml` is the only corner-only target (not a palette target), `sync_palette.py --apply-runtime` never touches it; it stays on whatever `sync_corners.py` / `run_after_zz99` deployed.
  - Standalone `python scripts/sync_palette.py --set <preset> --apply-runtime` therefore preserves `square` corners automatically and produces a ready-to-apply `windhawk-theme.runtime.json`.
- **When `sync_corners.py --toggle/--set --apply` runs (`Ctrl+B`):**
  - Uses the shared `palette_runtime.render_active_palette_source(root, target.rel, home_dir)` helper so every shared target starts from the **active local palette** (`palette.local.json`, fallback: repo `palette.yaml`) before applying the requested corner transform (and `glazewm/config.yaml` continues patching deployed `$HOME/.glzr/glazewm/config.yaml` in-place).
  - Never reverts runtime files back to the repo's `gruvbox-dark` baseline.
- **No circular imports:** `palette_runtime.py` imports pure corner-renderer functions from `sync_corners` (or shares a small pure module/import-time lazy call inside `apply_runtime`) while `sync_corners.py` calls `palette_runtime.render_active_palette_source`.

### 5.4 Unified Safe-Mode Drift Filter (`--filter-non-local-drift`)
Used by `switch_palette.ps1` pre-flight (replaces `--filter-non-corner-drift`, while keeping `--filter-non-corner-drift` in `sync_corners.py` working for backwards-compatibility/tests):
- Given `chezmoi status --exclude scripts` drifted paths (relative to `$HOME`):
  - Compute the **expected currently-deployed content** for each path by rendering `root / src_rel` through:
    1. Active local palette from `palette.local.json` (or repo `palette.yaml` if no `palette.local.json` exists yet — and for `~/.config/colors/palette.yaml`, the active preset YAML with updated metadata).
    2. Chezmoi template expansion (for `.tmpl` targets).
    3. Active local corner style from `corners.local.json` (if the path is a corner target).
  - Compare disk content at `<HOME>/<path>` against expected content (LF-normalized).
  - If equal → drift is purely local palette/corner overlay → **filtered out**.
  - If different (or path is not a palette/corner target) → **genuine manual `$HOME` edit** → reported so `switch_palette.ps1` blocks with exit 2 unless `-Force` is passed.

### 5.5 Orchestrator (`scripts/switch_palette.ps1`)
Updated flow (keeping mutex, CLI parameters, `-DryRun`, `-Force`, `-Skip*` flags, and exit codes compatible):
1. Acquire mutex `Local\GlazeWMPaletteSwitch_ApplyLock`.
2. **Pre-flight drift check (unless `-Force`):** Run `chezmoi status --exclude scripts`; filter drifted paths with `sync_palette.py --root $RepoRoot --filter-non-local-drift`. If any genuine drift remains, abort with exit 2.
3. **Runtime palette apply (no repo writes, no `chezmoi apply`, single-pass palette+corners):**
   - Run `python scripts/sync_palette.py --root $RepoRoot --set $presetStem --apply-runtime` (writes `palette.local.json` + all 53 runtime targets already composed with active `corners.local.json` + `palette.yaml` + Codex + Zen mirrors + CopyQ stylesheet + `bat cache`).
4. **Surgical hot-reloads:**
   - `tacky-borders.exe reload`
   - `glazewm command wm-reload-config`
   - `glazewm-window-animations.exe --stop` & restart
   - `Flow.Launcher.exe` background restart (unless `-SkipFlowRestart`)
   - **CopyQ live theme reload + dynamic DWM border *(Builder-Review Call)*:**
     - Update `home/dot_config/copyq/copyq-geom.c` (and the C# fallback in `home/dot_config/copyq/apply.ps1`) to read `num_sel_fg=#RRGGBB` dynamically from `%USERPROFILE%\.config\copyq\rose-pine-nebula.ini` (falling back to `argv[3]` only if the file is missing/unreadable) — matching how `copyq-geom.c` already reads `corners.local.json` dynamically. That way CopyQ's stored `Alt+Shift+V`/`F8` commands always apply the active palette's DWM border color without needing to re-run `apply.ps1`.
     - In `switch_palette.ps1`, when `copyq.exe` is running and session is not elevated, run `copyq eval "loadTheme(arguments[1])" -- ~/.config/copyq/rose-pine-nebula.ini` and invoke `copyq-geom.exe 640 460` to refresh any existing CopyQ HWNDs immediately.
   - **Windows native theme** (unless `-SkipWindowsTheme`): call `extras\windows-themes\apply-windows-theme.ps1` with `-ConfigPath %LOCALAPPDATA%\chezmoi-theme-sync\windows-theme.runtime.json`, `-ThemePath %LOCALAPPDATA%\chezmoi-theme-sync\Custom.runtime.theme`, `-RepoRoot $RepoRoot`.
   - **Windhawk theme** (unless `-SkipWindhawkTheme`): call `extras\windhawk\apply-windhawk-theme.ps1` with `-ConfigPath %LOCALAPPDATA%\chezmoi-theme-sync\windhawk-theme.runtime.json`.
   - **Wallpaper Engine** (unless `-SkipWallpaper`): unchanged (`-control openProfile/openPlaylist/openWallpaper`).

### 5.6 Manual `chezmoi apply` Hooks (`zz98`, `zz99`, and `run_onchange_after`) *(Builder-Review Call)*
`chezmoi` sorts all `run_after_` and `run_onchange_after_` scripts alphabetically together by stripped target name (`'9' < 's' < 'z'`). Naming the runtime overlay hooks with `zz` guarantees deterministic execution order:
1. `run_onchange_after_sync-extra-themes.ps1.tmpl` (filename preserved — zero churn across existing tests and `scriptState`)
2. `home/run_after_zz98_apply-palette.ps1.tmpl` (new)
3. `home/run_after_zz99_apply-corners.ps1.tmpl` (replaces `home/run_after_99_apply-corners.ps1.tmpl`)

- **`home/run_onchange_after_sync-extra-themes.ps1.tmpl`:**
  - Keeps its filename and all existing component hashes unchanged.
  - When `~/.config/colors/palette.local.json` (or `corners.local.json == square`) is active, steps 16 (`wintheme`) and 16b (`windhawktheme`) first invoke `sync_palette.py --root $repoRoot --apply-runtime --files-only` (which produces palette+corner-composed `.runtime.*` files in `%LOCALAPPDATA%\chezmoi-theme-sync\`) and pass those `.runtime.*` paths to `apply-windows-theme.ps1` / `apply-windhawk-theme.ps1` so manual `chezmoi apply` never flashes the repo baseline (`gruvbox-dark`) on Windows/Windhawk.
  - Note: CopyQ's `copyq-geom.c` and `apply.ps1` are already hashed in step 10 (`copyq`), so editing them triggers `copyq-geom.exe` recompilation cleanly on apply.
- **New hook `home/run_after_zz98_apply-palette.ps1.tmpl`:**
  - Skips immediately if `$env:DOTFILES_SKIP_PALETTE -eq "1"`.
  - Reads `~/.config/colors/palette.local.json`. If missing or preset matches repo baseline, exits in `<10ms` (no-op).
  - Otherwise runs `python scripts/sync_palette.py --root $repoRoot --apply-runtime --files-only` (single-pass palette + active corners on all 53 runtime targets, `~/.config/colors/palette.yaml`, Zen mirrors, CopyQ stylesheet, and Codex — restoring every runtime file that `chezmoi` or `sync-extra-themes` just deployed from baseline).
- **Renamed hook `home/run_after_zz99_apply-corners.ps1.tmpl` (replaces `99`):**
  - Runs strictly after `sync-extra-themes` and `zz98`.
  - When `corners.local.json` is `square`: ensures corner-only `yasb/config.yaml` (and all corner targets when no palette override is active) are in `square` mode via `sync_corners.py --root $repoRoot --set square --apply --files-only`, and applies `windhawk-theme.runtime.json` if `DOTFILES_SKIP_WINDHAWK_THEME -ne "1"`.

### 5.7 Palette Switcher C# App (`home/dot_glzr/palette-switcher/src/PalettePreset.cs`)
- Update `PaletteCatalogLoader.LoadCatalog` to detect the active preset in this order:
  1. Read `~/.config/colors/palette.local.json` (`preset` field) and match by `preset.Id` (case-insensitive).
  2. Fallback: read `~/.config/colors/palette.yaml` (or repo `palette.yaml`) and match by `CoreSignature()` (preserving existing test & fallback behavior).
- Update/add C# unit test in `home/dot_glzr/palette-switcher/tests/RunTests.cs`.
- Rebuild happens automatically via `run_onchange_after_sync-extra-themes.ps1.tmpl` (which already hashes `PalettePreset.cs`).

### 5.8 Migration of Current Working Tree & Repo Cleanup
As part of rollout (explicitly coordinated after implementation):
- Preserve the user's current active theme (`everforest-dark`) by writing `~/.config/colors/palette.local.json` = `{"preset": "everforest-dark"}`.
- Reset all 68 palette-modified files in `C:\Users\forro\.local\share\chezmoi` back to the clean `gruvbox-dark` repo baseline (keeping `home/dot_gemini/antigravity-cli/keybindings.json` untouched so that real change is not lost!).
- Verify `python scripts/sync_palette.py --check`, `python scripts/sync_corners.py --check`, `pytest scripts/`, live theme switch + `git status` == 0 palette files modified.
- Update `windows-dotfiles-setup` skill (`SKILL.md` + `references/palettes.md` + `references/wm-and-input.md`) to document `palette.local.json` and the new runtime overlay workflow.

## 6. Left to the Builder

- Exact internal factoring between `scripts/sync_palette.py` and a helper module `scripts/palette_runtime.py` (keep `sync_palette.py` clean and avoid circular imports with `sync_corners.py`).
- Exact helper function names, PowerShell formatting, and pytest fixture layouts (covering runtime apply, `.tmpl` expansion parity with `chezmoi cat`, palette+corner composition in both orders, drift filtering with palette+corners+genuine edits, `switch_palette.ps1` dry-run & real-path tests, and `PalettePreset.cs` local-state resolution).
- Deciding whether `sync_palette.py --apply-runtime --files-only` skips `bat cache --build` or runs it only when `Rose-Pine-Nebula.tmTheme` actually changed (prefer running only on actual change when `not files_only`, and letting `switch_palette.ps1` / `run_after_98` rebuild `bat` cache when `tmTheme` changed).
