# Out-of-Git Palette Runtime Overlay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep the dotfiles Git repository clean on the canonical `gruvbox-dark` baseline when switching themes by storing active local palette state in `~/.config/colors/palette.local.json` and deploying all 53 themed runtime targets directly to runtime paths with single-pass corner composition.

**Architecture:** Extract an out-of-git runtime engine (`scripts/palette_runtime.py`) wired into `scripts/sync_palette.py` (`--status`, `--set`, `--apply-runtime`, `--files-only`, `--filter-non-local-drift`), composed in a single pass with `scripts/sync_corners.py` (`corners.local.json`). Update `scripts/switch_palette.ps1` to skip repo writes and `chezmoi apply`, add ordered `chezmoi` hooks (`zz98` / `zz99`) after `run_onchange_after_sync-extra-themes.ps1.tmpl`, make CopyQ's `copyq-geom.c` read its DWM border color dynamically, and update `PalettePreset.cs` to read `palette.local.json`.

**Tech Stack:** Python 3 (stdlib + pytest), PowerShell 5.1+, C (Win32/GCC for `copyq-geom.c`), C# (.NET Framework 4.x `csc.exe` for `glazewm-palette-switcher.exe`), `chezmoi`.

**Spec:** `docs/superpowers/specs/2026-12-26-out-of-git-palette-runtime-overlay-design.md`

## Global Constraints

- Windows 11 environment; Python core scripts use stdlib only (`Pillow` optional only for `ghost-halfblock.txt`).
- Fixed theme slot filenames (`rose-pine-nebula.*` / `Rose Pine Nebula.*`) and `palette_specs.json` schema remain unchanged.
- Existing repo-baseline CLI commands (`sync_palette.py --check`, `--diff`, `--use`, `--write`, `--respec`) remain 100% backwards-compatible.
- All runtime file writes preserve original UTF-8 BOM and EOL (`\r\n` vs `\n`) via `read_text_preserve` / `write_text_preserve`.
- Privilege boundaries: skip CopyQ reload in elevated sessions; ignore `PermissionError` on `C:\Program Files\Nilesoft Shell\imports\theme.nss`; keep Windows/Windhawk theme sync zero-UAC.
- Preserve existing uncommitted real change in `home/dot_gemini/antigravity-cli/keybindings.json` throughout migration and verification.

## Review Focus

- **Corrupt or unknown preset in `~/.config/colors/palette.local.json`:** CLI (`sync_palette.py --status/--apply-runtime`) raises/exits non-zero with a clear `PaletteError`; UI (`PalettePreset.cs`) degrades gracefully to fallback without crashing the modal. (Pinned in Task 1 & Task 6.)
- **Template expansion parity for all 8 `.tmpl` files in `home/`:** Expanding `{{ .chezmoi.homeDir }}` and `{{ .chezmoi.homeDir | replace `/` `\\` }}` in Python produces valid JSON/TOML/YAML/JS matching `chezmoi` output with zero leftover `{{` tokens. (Pinned in Task 1.)
- **Bidirectional palette + corner composition without baseline regression:** Switching palette while `square` is active writes `palette + square` in a single pass; toggling corners (`Ctrl+B`) while `everforest-dark` is active preserves `everforest-dark` colors and never reverts to `gruvbox-dark`. (Pinned in Task 1 & Task 2.)
- **First-run / absent `palette.local.json` drift filtering:** When `palette.local.json` does not exist yet (fresh machine or pre-migration), `--filter-non-local-drift` falls back cleanly to repo baseline (`palette.yaml`) + `corners.local.json` and still catches genuine manual `$HOME` edits. (Pinned in Task 1 & Task 4.)
- **Missing or read-only optional runtime destinations (no Scoop/MSIX/Nilesoft/Codex installed):** `--apply-runtime` skips non-existent optional app directories without error and catches `PermissionError` on Program Files (`Nilesoft Shell`). (Pinned in Task 1.)

---

### Task 1: Out-of-Git Palette Runtime Engine (`palette_runtime.py` + `sync_palette.py`)

**Files:**
- Create: `scripts/palette_runtime.py`
- Modify: `scripts/sync_palette.py`
- Test: `scripts/test_palette_runtime.py`

**Interfaces:**
- Consumes: `palette_lib.{load_palette, write_metadata, PaletteError}`, `palette_targets.{TARGETS, read_text_preserve, write_text_preserve}`, `sync_corners.{TARGETS as CORNER_TARGETS, load_corner_style}`
- Produces in `scripts/palette_runtime.py`:
  - `local_state_path(home_dir: Path | None = None) -> Path`
  - `runtime_sync_dir(home_dir: Path | None = None) -> Path` (returns `<LOCALAPPDATA>/chezmoi-theme-sync` or `<home_dir>/AppData/Local/chezmoi-theme-sync`)
  - `load_local_preset(home_dir: Path | None = None) -> str | None`
  - `write_local_preset(preset: str, home_dir: Path | None = None) -> Path`
  - `resolve_active_preset_path(root: Path, home_dir: Path | None = None) -> tuple[Path, str | None]`
  - `render_active_palette_source(root: Path, rel: str, home_dir: Path | None = None) -> tuple[str, str, bool]`
  - `apply_runtime(root: Path, preset: str | None = None, *, home_dir: Path | None = None, files_only: bool = False, write_state: bool = False, targets: list[pt.Target] | None = None) -> int`
  - `filter_non_local_drift(root: Path, home_dir: Path, drifted_paths: list[str]) -> list[str]`
- Produces CLI flags in `scripts/sync_palette.py`:
  - `--home DIR`, `--status`, `--set PRESET`, `--apply-runtime`, `--files-only`, `--only-if-override`, `--filter-non-local-drift [PATH ...]`
  - `--list-presets [--home DIR]` marks `*` on active local preset (fallback to repo `palette.yaml`).

- [ ] **Step 1: Write failing tests in `scripts/test_palette_runtime.py`**

Create `scripts/test_palette_runtime.py` with tests:
1. `test_local_state_roundtrip_and_corrupt_json(tmp_path)`: missing file returns `None`; `write_local_preset("everforest-dark", tmp_path)` writes `{"preset": "everforest-dark"}`; `load_local_preset` returns `"everforest-dark"`; corrupt JSON or unknown preset raises `PaletteError`.
2. `test_apply_runtime_zero_repo_dirt_and_deploys_home_extras_codex(tmp_path)`: builds isolated sandbox repo (`gruvbox-dark` baseline) + fake `$HOME` (with Scoop Flow Launcher/CopyQ/mpv/sioyek/btop, fake MSIX WT/CmdPal dirs, 2 Zen `*.Default*` profiles, `.codex/config.toml`). Runs `sync_palette.main(["--root", str(repo), "--home", str(fake_home), "--set", "everforest-dark", "--apply-runtime", "--files-only"])`. Asserts:
   - exit 0;
   - every file inside `repo` is byte-for-byte untouched (0 repo dirt, including `README.md`, SVGs, `palette.yaml`, `home/`, `extras/`);
   - `~/.config/colors/palette.local.json` == `{"preset": "everforest-dark"}` and `~/.config/colors/palette.yaml` has Everforest's `accent.rose`;
   - all 43 `home/` targets deployed to `<fake_home>` with Everforest colors and all 8 `.tmpl` files have zero `{{` tokens (and JSON/TOML/YAML parse cleanly);
   - all 10 `extras/` targets deployed to Scoop/MSIX/`AppData/Local/chezmoi-theme-sync/{windows-theme.runtime.json,Custom.runtime.theme,windhawk-theme.runtime.json}` with Everforest colors;
   - CopyQ `nebula-items.css` mirrored to Scoop themes, Zen secondary profile mirrored, and `.codex/config.toml` updated to Everforest `accent`/`ink`/`surface`.
3. `test_apply_runtime_composes_square_corners_single_pass(tmp_path)`: sets `corners.local.json` = `square` in fake `$HOME`, runs `--set tokyo-night --apply-runtime --files-only`, asserts `yasb/styles.css` has Tokyo Night colors AND `border-radius: 0px;`, `tacky-borders/config.yaml` has Tokyo Night colors AND `border_radius: Square`, `windhawk-theme.runtime.json` has Tokyo Night colors AND `Radius=0` / `CornerRadius=0`.
4. `test_apply_runtime_skips_missing_optional_dirs_gracefully(tmp_path)`: bare fake `$HOME` with no Scoop/MSIX/Codex dirs succeeds with exit 0 and deploys all `home/` + `chezmoi-theme-sync/*.runtime.*` files cleanly.
5. `test_filter_non_local_drift_handles_palette_corners_and_genuine_edits(tmp_path)`:
   - With `everforest-dark` + `square` applied, passing all 44 `$HOME` paths (43 targets + `.config/colors/palette.yaml` + `.config/yasb/config.yaml`) returns `[]`.
   - With no `palette.local.json` (fallback to repo baseline), baseline `$HOME` files return `[]` while a hand-edited `.wezterm.lua` is returned.
   - Hand-editing `.config/yasb/styles.css` returns `[".config/yasb/styles.css"]`; unrelated `.bashrc` is returned.
6. `test_list_presets_and_status_reflect_local_override(tmp_path, capsys)`: `--status --home <fake_home>` prints `everforest-dark`; `--list-presets --home <fake_home>` marks `* everforest-dark`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_palette_runtime.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'palette_runtime'`

- [ ] **Step 3: Implement `scripts/palette_runtime.py` and wire CLI into `scripts/sync_palette.py`**

Implement `scripts/palette_runtime.py` with:
- State path `<home>/.config/colors/palette.local.json`, runtime sync dir `<LOCALAPPDATA>/chezmoi-theme-sync` (or `<home>/AppData/Local/chezmoi-theme-sync` when `home_dir` is overridden).
- Chezmoi path mapper `_home_relative_path(rel)` handling `dot_` → `.`, `readonly_` → stripped, `executable_` → stripped, `.tmpl` → stripped.
- Template expansion `_expand_chezmoi_template(text, root, home_dir)`: expands `{{ .chezmoi.homeDir | replace `/` `\\` }}` → `home_fwd.replace("/", "\\\\")` and `{{ .chezmoi.homeDir }}` → `home_fwd` (`str(home_dir).replace("\\", "/")`), falling back to `chezmoi execute-template` only if `{{` remains.
- Single-pass corner composition: loads `sync_corners.load_corner_style(home_dir)` and maps `sync_corners.TARGETS` by `rel`; when active corner style is `square` and `target.rel` is in corner targets, runs the corner renderer on the palette-rendered text before writing (handling `glazewm/config.yaml.tmpl` cleanly after template expansion).
- Deployment of all 43 `home/` targets, `~/.config/colors/palette.yaml` (with `pl.write_metadata` applied to the runtime copy), CopyQ Scoop stylesheet mirror, Zen `*.Default*` mirror, 10 `extras/` targets (btop Scoop+WinGet, Flow Launcher, WT MSIX, CmdPal MSIX, mpv, Sioyek, `windows-theme.runtime.json`, `Custom.runtime.theme`, `windhawk-theme.runtime.json`, Nilesoft with `PermissionError` guard), Codex `~/.codex/config.toml` chrome theme patch, and `bat cache --build` when `Rose-Pine-Nebula.tmTheme` changed (only when `not files_only` and `home_dir is None`).
- Skips docs/assets (`README.md`, `assets/**`, `.github/assets/**`).
- `filter_non_local_drift(root, home_dir, drifted_paths)` computing expected deployed content (active local palette + template expansion + active local corners) and returning only genuine non-local drifts.
- Wire `--home`, `--status`, `--set`, `--apply-runtime`, `--files-only`, `--only-if-override`, `--filter-non-local-drift`, and `--list-presets` local-override awareness in `scripts/sync_palette.py` while keeping all existing repo-baseline flags unchanged.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_palette_runtime.py scripts/test_sync_palette.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add scripts/palette_runtime.py scripts/sync_palette.py scripts/test_palette_runtime.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette): add out-of-git runtime overlay engine in palette_runtime.py"
```

---

### Task 2: Compose `scripts/sync_corners.py` ON TOP of `palette.local.json`

**Files:**
- Modify: `scripts/sync_corners.py`
- Modify: `scripts/test_sync_corners.py`

**Interfaces:**
- Consumes: `palette_runtime.render_active_palette_source(root, rel, home_dir)` from Task 1.
- Produces: `_apply_runtime_target` in `sync_corners.py` preserves active local palette colors when toggling corners (`square` ↔ `rounded`).

- [ ] **Step 1: Write failing test in `scripts/test_sync_corners.py`**

Add `test_corner_toggle_preserves_active_local_palette(tmp_path)`:
- Creates sandbox repo (`gruvbox-dark` baseline) + fake `$HOME` (with `palettes/everforest-dark.yaml` copied into sandbox repo).
- Calls `palette_runtime.apply_runtime(repo, "everforest-dark", home_dir=fake_home, files_only=True, write_state=True)` (so `$HOME` is `everforest-dark` + `rounded`).
- Toggles corners to `square` via `sc.main(["--root", str(repo), "--home", str(fake_home), "--toggle", "--apply", "--files-only"])`.
- Asserts runtime `yasb/styles.css`, `tacky-borders/config.yaml`, `flow-launcher/...xaml`, and `windhawk-theme.runtime.json` ALL have `square` corners AND Everforest's `accent.rose` (`#83c092`), NOT Gruvbox's `#fe8019`.
- Toggles back to `rounded` and asserts Everforest colors are STILL preserved while corners return to `rounded` (and repo remains byte-for-byte untouched).

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_sync_corners.py::test_corner_toggle_preserves_active_local_palette -v`
Expected: FAIL (currently overwrites runtime files with Gruvbox `#fe8019` from repo baseline).

- [ ] **Step 3: Update `_apply_runtime_target` in `scripts/sync_corners.py`**

In `scripts/sync_corners.py::_apply_runtime_target`, for all non-`glazewm/config.yaml.tmpl` targets, obtain `(src_text, eol, bom)` via `palette_runtime.render_active_palette_source(root, target.rel, home_dir)` instead of raw `read_text_preserve(src)`. Also update `_render_expected_baseline` if needed so `--filter-non-corner-drift` remains accurate when `palette.local.json` is absent.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_sync_corners.py scripts/test_palette_runtime.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add scripts/sync_corners.py scripts/test_sync_corners.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "fix(corners): compose corner runtime overlay on top of active local palette"
```

---

### Task 3: CopyQ Dynamic DWM Border Color (`copyq-geom.c` + `apply.ps1`)

**Files:**
- Modify: `home/dot_config/copyq/copyq-geom.c`
- Modify: `home/dot_config/copyq/apply.ps1`
- Modify: `scripts/test_copyq_theme.py`

**Interfaces:**
- Produces: `resolve_border_color(DWORD fallback)` in `copyq-geom.c` (and matching helper in `apply.ps1` C# fallback) reading `num_sel_fg=#RRGGBB` dynamically from `%USERPROFILE%\.config\copyq\rose-pine-nebula.ini` and converting to Win32 `COLORREF` (`0x00BBGGRR`), falling back to `argv[3]` (or `0x00C7A3BE`) if file is unreadable.

- [ ] **Step 1: Write failing test assertions in `scripts/test_copyq_theme.py`**

Add `test_copyq_geom_reads_border_color_dynamically_from_runtime_ini()` asserting:
- `copyq-geom.c` defines `resolve_border_color`, reads `.config\\copyq\\rose-pine-nebula.ini`, searches for `num_sel_fg=#`, and invokes it when setting `ctx.borderColorRef`.
- `apply.ps1` C# fallback also reads `rose-pine-nebula.ini` and parses `num_sel_fg=#` dynamically.
- If `gcc` is available on PATH, compile `copyq-geom.c` to a temp `.exe` (`-O2 -mwindows -luser32 -lkernel32 -ldwmapi -lws2_32`) to verify clean zero-error compilation.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_copyq_theme.py::test_copyq_geom_reads_border_color_dynamically_from_runtime_ini -v`
Expected: FAIL (`resolve_border_color` not found in `copyq-geom.c`).

- [ ] **Step 3: Implement dynamic border resolution in `copyq-geom.c` and `apply.ps1`**

Add `resolve_border_color(DWORD fallback)` to `home/dot_config/copyq/copyq-geom.c` right below `resolve_corner_preference()`: opens `%USERPROFILE%\.config\copyq\rose-pine-nebula.ini`, scans for `\nnum_sel_fg=#` (or start-of-file `num_sel_fg=#`), parses 6 hex digits into `((b << 16) | (g << 8) | r)`, and uses it for `ctx.borderColorRef` (falling back to CLI `argv[3]` / default `0x00C7A3BE`). Mirror the same lookup in the C# fallback inside `home/dot_config/copyq/apply.ps1`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_copyq_theme.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/dot_config/copyq/copyq-geom.c home/dot_config/copyq/apply.ps1 scripts/test_copyq_theme.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(copyq): read DWM border color dynamically from runtime rose-pine-nebula.ini"
```

---

### Task 4: Out-of-Git Orchestrator (`scripts/switch_palette.ps1`)

**Files:**
- Modify: `scripts/switch_palette.ps1`
- Modify: `scripts/test_palette_switcher.py`

**Interfaces:**
- Consumes: `sync_palette.py --root <repo> --filter-non-local-drift ...` and `sync_palette.py --root <repo> --set <preset> --apply-runtime` from Task 1; dynamic `copyq-geom.exe` from Task 3.
- Produces: `switch_palette.ps1` with zero repo writes, zero `chezmoi apply` calls, safe-mode pre-flight, CopyQ live reload, and runtime config paths (`%LOCALAPPDATA%\chezmoi-theme-sync\{windows-theme.runtime.json,Custom.runtime.theme,windhawk-theme.runtime.json}` with fallback to repo `extras/` when runtime files don't exist in stubbed tests).

- [ ] **Step 1: Update & add failing tests in `scripts/test_palette_switcher.py`**

Update `test_switch_palette_dry_run_default_safe_mode_plan`, `test_switch_palette_skip_windows_theme_flag`, and `test_switch_palette_safe_mode_aborts_before_sync_on_home_drift` to match the new out-of-git pipeline:
- Dry-run asserts ordered steps: `DRY-RUN PREFLIGHT: chezmoi status --exclude scripts`, `DRY-RUN SYNC: python ... sync_palette.py ... --set gruvbox-dark --apply-runtime`, `DRY-RUN RELOAD: tacky-borders.exe reload`, `DRY-RUN RELOAD: glazewm command wm-reload-config`, `DRY-RUN RELOAD: glazewm-window-animations`, `DRY-RUN RELOAD: Flow.Launcher`, `DRY-RUN RELOAD: CopyQ`, `DRY-RUN WINTHEME: apply-windows-theme.ps1`, `DRY-RUN WINDHAWK: apply-windhawk-theme.ps1`.
- Dry-run asserts `"chezmoi apply"` is **NOT** in stdout!
- Add `test_switch_palette_never_modifies_repo_files(tmp_path)`: runs `switch_palette.ps1` against a sandboxed repo + fake `$HOME` (`USERPROFILE`/`LOCALAPPDATA` env override or `-HomeDir` parameter if exposed, with `-Force -SkipWallpaper -SkipFlowRestart -SkipWindowsTheme -SkipWindhawkTheme`) and verifies every file in `fake_repo` is untouched while `<fake_home>/.config/colors/palette.local.json` is written!

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_palette_switcher.py -v`
Expected: FAIL (current `switch_palette.ps1` still emits `--use` and `DRY-RUN APPLY: chezmoi apply`).

- [ ] **Step 3: Refactor `scripts/switch_palette.ps1`**

Update `scripts/switch_palette.ps1`:
- Optional `[string]$HomeDir = ""` parameter (defaults to `$env:USERPROFILE`, useful for isolated tests and forwards `--home $HomeDir` to `sync_palette.py` when explicitly set).
- Pre-flight (Step 2): runs `chezmoi status --exclude scripts`, passes drifted paths to `python $syncScript --root $RepoRoot --filter-non-local-drift ...`; aborts with exit 2 if genuine drift remains.
- Step 3: invokes `python $syncScript --root $RepoRoot --set $presetStem --apply-runtime` (with `--home $HomeDir` if set) — writes `palette.local.json` and all 53 runtime targets already composed with `corners.local.json` in a single pass. No `chezmoi apply`, no repo edits.
- Steps 5–8: `tacky-borders reload`, `glazewm wm-reload-config`, `window-animations` restart, `Flow.Launcher` restart.
- Step 8a (new): CopyQ live theme reload (when not elevated and `copyq.exe` is running): `copyq eval "loadTheme(arguments[1])" -- <ini>` + `copyq-geom.exe 640 460`.
- Step 8b (`apply-windows-theme.ps1`): prefers `%LOCALAPPDATA%\chezmoi-theme-sync\windows-theme.runtime.json` and `Custom.runtime.theme` (falling back to `extras\windows-themes\...` if runtime file absent).
- Step 8c (`apply-windhawk-theme.ps1`): prefers `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-theme.runtime.json` (falling back to `extras\windhawk\windhawk-theme.json` if absent).
- Step 9: Wallpaper Engine CLI dispatch (unchanged).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_palette_switcher.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add scripts/switch_palette.ps1 scripts/test_palette_switcher.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "refactor(switcher): apply palettes via out-of-git runtime overlay in switch_palette.ps1"
```

---

### Task 5: Chezmoi `after`-Hooks (`zz98`, `zz99`, and `run_onchange_after`)

**Files:**
- Create: `home/run_after_zz98_apply-palette.ps1.tmpl`
- Create: `home/run_after_zz99_apply-corners.ps1.tmpl`
- Delete: `home/run_after_99_apply-corners.ps1.tmpl`
- Modify: `home/run_onchange_after_sync-extra-themes.ps1.tmpl`
- Modify: `scripts/test_sync_corners.py`
- Modify: `scripts/test_palette_runtime.py`

**Interfaces:**
- Consumes: `sync_palette.py --root <repo> --apply-runtime --files-only --only-if-override` (Task 1) and `sync_corners.py --root <repo> --set square --apply --files-only` (Task 2).
- Produces: Guaranteed `chezmoi` post-apply order: `sync-extra-themes.ps1` → `zz98_apply-palette.ps1` → `zz99_apply-corners.ps1`.

- [ ] **Step 1: Write failing tests in `scripts/test_palette_runtime.py` and update `scripts/test_sync_corners.py`**

Add `test_chezmoi_after_hooks_ordering_and_syntax()` in `scripts/test_palette_runtime.py`:
- Asserts `home/run_after_99_apply-corners.ps1.tmpl` does NOT exist.
- Asserts `home/run_after_zz98_apply-palette.ps1.tmpl` and `home/run_after_zz99_apply-corners.ps1.tmpl` exist, sort strictly after `sync-extra-themes.ps1` by stripped chezmoi target name (`sync-extra-themes.ps1 < zz98_apply-palette.ps1 < zz99_apply-corners.ps1`), contain `DOTFILES_SKIP_PALETTE` / `palette.local.json` and `DOTFILES_SKIP_CORNERS` / `corners.local.json` respectively, and parse cleanly with PowerShell AST (after replacing `{{ .chezmoi.workingTree | quote }}`).
- Asserts `home/run_onchange_after_sync-extra-themes.ps1.tmpl` checks `palette.local.json` / `corners.local.json` in steps 16 & 16b and uses `.runtime.` paths when active.
Update `scripts/test_sync_corners.py` line 196 to check `home/run_after_zz99_apply-corners.ps1.tmpl`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_palette_runtime.py::test_chezmoi_after_hooks_ordering_and_syntax scripts/test_sync_corners.py -v`
Expected: FAIL (`run_after_zz98_apply-palette.ps1.tmpl` missing).

- [ ] **Step 3: Create `zz98`, replace `99` with `zz99`, and guard steps 16/16b in `run_onchange_after_sync-extra-themes.ps1.tmpl`**

- Create `home/run_after_zz98_apply-palette.ps1.tmpl`: skips if `$env:DOTFILES_SKIP_PALETTE -eq "1"` or `~/.config/colors/palette.local.json` missing; otherwise calls `python $syncScript --root $repoRoot --apply-runtime --files-only --only-if-override`.
- Create `home/run_after_zz99_apply-corners.ps1.tmpl` (same logic as `99` plus clean handling when `palette.local.json` is active) and delete `home/run_after_99_apply-corners.ps1.tmpl`.
- In `home/run_onchange_after_sync-extra-themes.ps1.tmpl`: add a small helper function `Resolve-LocalRuntimeOverlay` that checks if `palette.local.json` or `corners.local.json == square` is active; when active and step 16 or 16b triggers, calls `sync_palette.py --root $repoRoot --apply-runtime --files-only` once and passes `%LOCALAPPDATA%\chezmoi-theme-sync\{windows-theme.runtime.json,Custom.runtime.theme,windhawk-theme.runtime.json}` to `apply-windows-theme.ps1` / `apply-windhawk-theme.ps1`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_palette_runtime.py scripts/test_sync_corners.py scripts/test_windows_theme.py scripts/test_windhawk_theme.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/run_after_zz98_apply-palette.ps1.tmpl home/run_after_zz99_apply-corners.ps1.tmpl home/run_onchange_after_sync-extra-themes.ps1.tmpl scripts/test_palette_runtime.py scripts/test_sync_corners.py
git -C C:\Users\forro\.local\share\chezmoi rm home/run_after_99_apply-corners.ps1.tmpl
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(chezmoi): add zz98 palette hook, rename corners hook to zz99, guard runtime overlays"
```

---

### Task 6: Palette Switcher C# Active-State Detection (`PalettePreset.cs` + `RunTests.cs`)

**Files:**
- Modify: `home/dot_glzr/palette-switcher/src/PalettePreset.cs`
- Modify: `home/dot_glzr/palette-switcher/tests/RunTests.cs`

**Interfaces:**
- Consumes: `~/.config/colors/palette.local.json` (`{"preset": "<id>"}`) from Task 1.
- Produces: `PaletteCatalogLoader.LoadCatalog(string repoRoot, string localOverridesPath, string localPaletteStatePath = null)` (backwards-compatible optional 3rd parameter; defaults to `%USERPROFILE%\.config\colors\palette.local.json`).

- [ ] **Step 1: Add failing C# tests in `home/dot_glzr/palette-switcher/tests/RunTests.cs`**

Add `Test_LoadCatalog_PrefersLocalPaletteStateAndSurvivesCorruptJson`:
- Valid `palette.local.json` (`{"preset": "everforest-dark"}`) marks `everforest-dark` as the sole `IsActive == true` preset even when repo `palette.yaml` is `gruvbox-dark`.
- Corrupt JSON (`{bad`) or unknown preset (`{"preset": "does-not-exist"}`) falls back cleanly to `palette.yaml` without throwing and marks exactly 1 active preset.

- [ ] **Step 2: Compile & run C# tests to verify failure**

Run:
```powershell
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$srcDir = "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\src"
$testFile = "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\tests\RunTests.cs"
$outExe = "$env:TEMP\palette-switcher-tests.exe"
& $csc /nologo /target:exe /out:$outExe /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll "$srcDir\PalettePreset.cs" "$srcDir\WallpaperPreviewResolver.cs" "$srcDir\SwitcherModel.cs" "$srcDir\BorderPreviewClient.cs" $testFile
```
Expected: FAIL to compile (`LoadCatalog` does not accept 3 arguments yet).

- [ ] **Step 3: Update `PaletteCatalogLoader.LoadCatalog` in `PalettePreset.cs`**

Add optional `string localPaletteStatePath = null` parameter (defaulting to `%USERPROFILE%\.config\colors\palette.local.json`). Read `preset` field via `JavaScriptSerializer` inside `try/catch`; if non-empty and matches an existing preset `Id` (case-insensitive), mark that preset `IsActive = true`; otherwise fall back to matching `CoreSignature()` against `%USERPROFILE%\.config\colors\palette.yaml` then repo `palette.yaml`.

- [ ] **Step 4: Compile & run C# tests to verify pass**

Run the compile command above followed by `& $outExe`.
Expected: `TOTAL: 11 passed, 0 failed` (exit 0).

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/dot_glzr/palette-switcher/src/PalettePreset.cs home/dot_glzr/palette-switcher/tests/RunTests.cs
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette-switcher): detect active preset from palette.local.json"
```

---

### Task 7: Live Migration, Repo Baseline Restore, Full Verification & Skill Docs

**Files:**
- Runtime state: `C:\Users\forro\.config\colors\palette.local.json` (untracked, `{"preset": "everforest-dark"}`)
- Repo baseline restore: 68 palette-modified files in `C:\Users\forro\.local\share\chezmoi` restored to `gruvbox-dark` (preserving `home/dot_gemini/antigravity-cli/keybindings.json`!)
- Modify skill docs:
  - `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\SKILL.md`
  - `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\references\palettes.md`
  - `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\references\wm-and-input.md`

- [ ] **Step 1: Persist active theme (`everforest-dark`) in `~/.config/colors/palette.local.json` and restore repo baseline**

1. Run `python scripts/sync_palette.py --set everforest-dark --apply-runtime --files-only` (writes `~/.config/colors/palette.local.json` and refreshes runtime files with `everforest-dark` + `square`).
2. Restore the 68 palette-modified repo files back to `HEAD` (`gruvbox-dark` baseline) via `git checkout HEAD -- <paths>`, explicitly **excluding** `home/dot_gemini/antigravity-cli/keybindings.json` and any files created/modified by Tasks 1–6.

- [ ] **Step 2: Apply via `chezmoi apply --force -v` to rebuild native helpers & test hooks end-to-end**

Run: `chezmoi apply --force -v`
Expected:
- `glazewm-palette-switcher.exe` and `copyq-geom.exe` rebuild cleanly.
- `zz98_apply-palette.ps1` + `zz99_apply-corners.ps1` run after `sync-extra-themes.ps1`, keeping the live desktop on `everforest-dark` + `square`.
- `git -C C:\Users\forro\.local\share\chezmoi status` shows ZERO palette files modified (only `home/dot_gemini/antigravity-cli/keybindings.json` if still uncommitted).

- [ ] **Step 3: Run full verification suite**

Run:
```powershell
python C:\Users\forro\.local\share\chezmoi\scripts\sync_palette.py --check
python C:\Users\forro\.local\share\chezmoi\scripts\sync_corners.py --check
python C:\Users\forro\.local\share\chezmoi\scripts\sync_palette.py --status
pytest C:\Users\forro\.local\share\chezmoi\scripts\ -k "not test_generate_fastfetch_ghost"
```
And run a live end-to-end smoke test of `switch_palette.ps1 -Preset everforest-dark -SkipWallpaper -SkipWindowsTheme -SkipWindhawkTheme` (fast safe-mode check with active `everforest-dark` + `square`) and confirm `git status` remains 100% free of palette diffs!

- [ ] **Step 4: Update `windows-dotfiles-setup` skill documentation**

Update `SKILL.md`, `references/palettes.md`, and `references/wm-and-input.md` to document `~/.config/colors/palette.local.json`, single-pass palette+corner runtime overlay, `zz98`/`zz99` hooks, and zero-Git-dirt theme switching.
