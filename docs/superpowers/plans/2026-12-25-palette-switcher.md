# Palette Switcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Hyprland/`rofi`-style native C# WinForms palette switcher (`Alt+Shift+T`) with live border preview, safe-mode `chezmoi` + `sync_palette.py` orchestration, surgical hot-reload, and Wallpaper Engine integration.

**Architecture:** Preset `.yaml` files gain optional `meta:` and `wallpaper:` blocks (overridable by untracked `~/.config/colors/wallpapers.local.json`). A native C# WinForms modal (`home/dot_glzr/palette-switcher/`) renders a compact searchable list + swatch/wallpaper preview on the focused monitor, sending debounced `tacky-borders set-color` IPC previews while navigating and invoking `scripts/switch_palette.ps1` on confirm to execute safe-mode drift check → `sync_palette.py --use` → `chezmoi apply --no-tty` → surgical hot-reload → `wallpaper64.exe -control`.

**Tech Stack:** C# 5 (.NET Framework 4.x `csc.exe`, WinForms + GDI+, `System.Web.Extensions`), Python 3.12+ (stdlib), PowerShell 5.1/7, `chezmoi`, `pytest`, `tacky-borders` IPC, GlazeWM IPC, Wallpaper Engine CLI (`wallpaper64.exe`).

**Spec:** `docs/superpowers/specs/2026-12-25-palette-switcher-design.md`

## Global Constraints

- **C# 5 syntax only:** Compiles with `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` using only built-in .NET 4.x refs (`System.dll`, `System.Core.dll`, `System.Drawing.dll`, `System.Windows.Forms.dll`, `System.Web.Extensions.dll`). No C# 6+ syntax (`$""`, `?.`, `nameof()`, pattern matching, expression-bodied members).
- **Python stdlib only:** `scripts/palette_lib.py` and `scripts/sync_palette.py` must remain stdlib-only. YAML extensions (`meta:`, `wallpaper:`) must use only block maps, inline maps, and scalars (no YAML `- ` lists).
- **No tracked binaries or logs in chezmoi source:** Never leave `*.exe`, `*.pdb`, or `*.log` inside `C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\`. Production `.exe` builds into `$HOME\.glzr\palette-switcher\`.
- **Focused-monitor placement & single-instance toggle:** Modal uses `GetForegroundWindow()` + `Screen.FromHandle(...)`, `WS_EX_TOOLWINDOW`, mutex `Local\GlazeWMPaletteSwitcher_Instance`, and close event `Local\GlazeWMPaletteSwitcher_CloseSignal`.
- **Safe-mode & invariants:** Never restart GlazeWM, `Kanata`, `mousemaster`, or `YASB`. Safe mode checks `chezmoi status --exclude scripts` column 0 before mutating the repo. All color syncs keep `python scripts/sync_palette.py --check` green.
- **Explicit SHA-256 hashes:** Every new `.cs`/`.ps1` source in `home/dot_glzr/palette-switcher/` must be registered in both the header comment and `$hashes` hashtable of `home/run_onchange_after_sync-extra-themes.ps1.tmpl`.

## Review Focus

1. **Unsynced destination drift in `$HOME` before apply:** If any managed file has non-space column 0 in `chezmoi status --exclude scripts`, `switch_palette.ps1` (without `-Force`) must abort *before* calling `sync_palette.py --use` and print the drifted path(s) cleanly. *(Pinned in Task 2)*
2. **Idempotent border restore on every cancel path:** Navigating to another preset marks `BorderPreviewClient` dirty; closing via `Esc`, `Alt+Shift+T` toggle, or `OnDeactivate` must invoke `tacky-borders.exe reload` once—never when clean and never after a confirmed apply. *(Pinned in Task 4)*
3. **Corrupt/missing `wallpapers.local.json`, missing Workshop preview, or missing Wallpaper Engine:** Malformed JSON, deleted image paths, or absent `wallpaper64.exe` must never crash the modal or abort a color switch; modal falls back to the GDI+ mini-desktop preview and `switch_palette.ps1` emits a non-fatal warning. *(Pinned in Tasks 1, 2, 3)*
4. **Unicode and spaces in wallpaper paths / Wallpaper Engine profiles:** Non-ASCII filenames (e.g., `【哲风壁纸】小屋-晴空-海洋.jpg`) and paths/profiles with spaces must round-trip cleanly through YAML/JSON parsing, PowerShell argument arrays, and C# preview resolution. *(Pinned in Tasks 1, 2, 3)*
5. **Rapid key repeat & apply-in-progress lockout:** Fast `Ctrl+J`/`Down` repeat must coalesce `BorderPreviewClient` calls (latest-wins debounce ~80 ms), and once `Enter` starts applying, `SwitcherModel` must ignore navigation/re-submit/Esc until apply finishes with exit code `0` or transitions to the inline error state. *(Pinned in Task 4)*

---

### Task 1: Preset Metadata & Wallpaper Schema (`palette_lib.py`, Presets, Local Override)

**Files:**
- Modify: `scripts/palette_lib.py`
- Modify: `home/dot_config/colors/palettes/gruvbox-dark.yaml`
- Modify: `home/dot_config/colors/palettes/coastal-meadow.yaml`
- Modify: `home/dot_config/colors/palettes/rose-pine-nebula.yaml`
- Modify: `home/dot_config/colors/palette.yaml` (via `sync_palette.py --use gruvbox-dark` so active palette stays synced)
- Create (machine-local, untracked outside repo): `C:\Users\forro\.config\colors\wallpapers.local.json`
- Test: `scripts/test_palette_lib.py`

**Interfaces:**
- Consumes: `palette_lib._parse_yaml(text: str) -> dict[str, Any]`
- Produces:
  - `palette_lib.load_preset_metadata(path: Path | str, local_overrides_path: Path | str | None = None) -> dict[str, Any]` returning:
    ```python
    {
        "id": "<stem>",
        "name": "<meta.name or title-cased stem>",
        "description": "<meta.description or ''>",
        "wallpaper": {
            "profile": str | None,
            "playlist": str | None,
            "file": str | None,
            "monitors": dict[str, str],  # e.g. {"0": "...", "1": "..."}
            "preview": str | None,
        },
    }
    ```
  - `meta:` blocks in all 3 tracked presets under `home/dot_config/colors/palettes/`.
  - Local `C:\Users\forro\.config\colors\wallpapers.local.json` mapping `"gruvbox-dark"` to Monitor 0 `C:/Users/forro/Downloads/wallpaperflare.com_wallpaper.jpg` and Monitor 1 `3575762846`.

- [ ] **Step 1: Write failing tests in `scripts/test_palette_lib.py`**

Add tests pinning:
- `test_load_preset_metadata_reads_meta_and_fallback`: verifies `meta.name`/`meta.description` are loaded from YAML and title-cased stem fallback (`my-cool-theme` → `"My Cool Theme"`, `description == ""`) works when `meta:` is absent.
- `test_load_preset_metadata_wallpaper_modes_and_local_override`: verifies `profile`, `playlist`, `file`, `monitors` (`{"0": ..., "1": ...}`), `preview` parse from YAML, and that `local_overrides_path` overrides the preset's `wallpaper` section when the preset `id` is present while leaving other presets untouched.
- `test_load_preset_metadata_handles_corrupt_override_and_unicode_paths`: verifies malformed JSON in `local_overrides_path` returns YAML wallpaper (or empty wallpaper dict) without raising, and Unicode path `C:/Users/forro/Downloads/【哲风壁纸】小屋-晴空-海洋.jpg` round-trips intact.
- `test_tracked_presets_define_meta_without_local_wallpaper_paths`: verifies all 3 tracked presets under `home/dot_config/colors/palettes/*.yaml` define non-empty `meta.name` and `meta.description`, still pass `load_palette()`, and contain no machine-local `C:/` wallpaper paths.

- [ ] **Step 2: Run new tests to verify they fail**

Run: `pytest scripts/test_palette_lib.py -k "metadata or tracked_presets" -v`
Expected: FAIL with `AttributeError: module 'palette_lib' has no attribute 'load_preset_metadata'`.

- [ ] **Step 3: Implement `load_preset_metadata` in `scripts/palette_lib.py`**

Implement `load_preset_metadata(path: Path | str, local_overrides_path: Path | str | None = None) -> dict[str, Any]` using `_parse_yaml` and `json.loads` (catching `(OSError, ValueError, TypeError)` on `local_overrides_path` so corrupt/missing local overrides degrade gracefully). Normalize `wallpaper` keys (`profile`, `playlist`, `file`, `preview` as stripped non-empty `str | None`; `monitors` as `dict[str, str]` with string keys sorted naturally).

- [ ] **Step 4: Add `meta:` blocks to the 3 tracked presets and initialize local `wallpapers.local.json`**

Add `meta:` (`name`, `description`) to:
- `home/dot_config/colors/palettes/gruvbox-dark.yaml`: `"Gruvbox Dark"` / `"Gruvbox Dark Hard — acento laranja"`
- `home/dot_config/colors/palettes/coastal-meadow.yaml`: `"Coastal Meadow"` / `"Oceano profundo e acentos costeiros"`
- `home/dot_config/colors/palettes/rose-pine-nebula.yaml`: `"Rosé Pine Nebula"` / `"Rosé Pine escuro com vidro Nebula"`

Re-sync `palette.yaml` via `python scripts/sync_palette.py --use gruvbox-dark` and write `C:\Users\forro\.config\colors\wallpapers.local.json` with:
```json
{
  "gruvbox-dark": {
    "monitors": {
      "0": "C:/Users/forro/Downloads/wallpaperflare.com_wallpaper.jpg",
      "1": "3575762846"
    }
  }
}
```

- [ ] **Step 5: Run tests and verify palette sync**

Run: `pytest scripts/test_palette_lib.py scripts/test_sync_palette.py -v && python scripts/sync_palette.py --check`
Expected: All PASS, exit code 0.

- [ ] **Step 6: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add scripts/palette_lib.py scripts/test_palette_lib.py home/dot_config/colors/palette.yaml home/dot_config/colors/palettes/
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette): add preset metadata and wallpaper schema support"
```

---

### Task 2: Deterministic Switch Orchestrator (`scripts/switch_palette.ps1`)

**Files:**
- Create: `scripts/switch_palette.ps1`
- Create: `scripts/test_palette_switcher.py`

**Interfaces:**
- Consumes: `scripts/sync_palette.py --use <preset>`, `scripts/palette_lib.py:load_preset_metadata` (or inline YAML/JSON reader in PS1 matching the same contract), `chezmoi status --exclude scripts`, `chezmoi apply`, `tacky-borders.exe reload`, `glazewm command wm-reload-config`, `glazewm-window-animations.exe`, `Flow.Launcher.exe`, `wallpaper64.exe -control ...`.
- Produces:
  - CLI `scripts/switch_palette.ps1`:
    ```powershell
    param(
        [Parameter(Mandatory = $true)][string]$Preset,
        [string]$RepoRoot = "",
        [string]$LocalWallpapersPath = "",
        [string]$WallpaperEngineExe = "",
        [string]$WorkshopDir = "",
        [switch]$Force,
        [switch]$SkipWallpaper,
        [switch]$SkipFlowRestart,
        [switch]$DryRun
    )
    ```
  - Exit codes: `0` on success (including non-fatal reload/wallpaper warnings), `1` on validation/sync/apply error, `2` on safe-mode destination drift conflict (with drifted paths listed on stderr).

- [ ] **Step 1: Write failing tests in `scripts/test_palette_switcher.py`**

Write pytest tests invoking `pwsh -NoProfile -File scripts/switch_palette.ps1 ... -DryRun` (and mocking `chezmoi` via a temporary `PATH` shim for drift/error cases):
- `test_switch_palette_dry_run_default_safe_mode_plan`: verifies `-DryRun` prints planned steps in order: pre-flight drift check (`chezmoi status --exclude scripts`), `sync_palette.py --use gruvbox-dark`, `chezmoi apply --no-tty`, `tacky-borders.exe reload`, `glazewm command wm-reload-config`, `window-animations` restart, `Flow.Launcher` background restart, and does NOT mention killing `glazewm.exe`, `kanata`, `mousemaster`, or `yasb`.
- `test_switch_palette_safe_mode_aborts_before_sync_on_home_drift`: uses a temp shim `chezmoi.cmd` returning `MM AppData/Roaming/Code/User/settings.json`; verifies exit code `2`, stderr mentions the drifted path, and `sync_palette.py` is NEVER invoked. Verifies passing `-Force` bypasses pre-flight and plans `chezmoi apply --force`.
- `test_switch_palette_wallpaper_modes_and_precedence`: tests `profile`, `playlist`, `monitors` (including numeric Workshop ID `3575762846` → `<WorkshopDir>\3575762846\project.json` + local Unicode path with spaces `C:/Users/forro/Downloads/【哲风壁纸】小屋 晴空.jpg`), and `file` modes, plus precedence `profile > playlist > monitors > file`, and `-SkipWallpaper` / `-SkipFlowRestart`.
- `test_switch_palette_missing_wallpaper_engine_is_non_fatal`: points `-WallpaperEngineExe` to a nonexistent file with a bound wallpaper; verifies warning emitted and exit code remains `0`.
- `test_switch_palette_invalid_preset_exits_nonzero`: verifies unknown preset name exits `1` before touching `chezmoi`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_palette_switcher.py -v`
Expected: FAIL because `scripts/switch_palette.ps1` does not exist.

- [ ] **Step 3: Implement `scripts/switch_palette.ps1`**

Implement the orchestrator in PowerShell 5.1/7 compatible syntax:
- Validate preset exists at `<RepoRoot>\home\dot_config\colors\palettes\<Preset>.yaml`.
- Acquire named mutex `Local\GlazeWMPaletteSwitch_ApplyLock` (15 s timeout, released in `finally`).
- Safe-mode pre-flight (unless `-Force`): run `chezmoi status --exclude scripts`; any line matching `^[^ ]` (non-space column 0) triggers exit `2` with actionable stderr listing up to 5 drifted paths before touching the repo.
- Run `python <RepoRoot>\scripts\sync_palette.py --use <Preset>` (fail fast exit `1` on non-zero).
- Run `chezmoi apply --no-tty` (or `--force` when `-Force`), fail fast exit `1` on non-zero.
- Surgical hot-reload (all non-fatal warnings on failure):
  - `tacky-borders.exe reload` (if process running)
  - `glazewm command wm-reload-config` (if process running)
  - `glazewm-window-animations.exe --stop`, wait up to 500 ms for exit, relaunch hidden (if process running)
  - Unless `-SkipFlowRestart`: stop `Flow.Launcher` and relaunch hidden/minimized via `Start-Process` (if process running)
- Wallpaper Engine dispatch (unless `-SkipWallpaper`):
  - Resolve effective wallpaper config via `python -c` calling `palette_lib.load_preset_metadata(...)` (single source of parsing logic — DRY, zero duplicated YAML parser in PS1!).
  - Discover `wallpaper64.exe` (`-WallpaperEngineExe` → default Steam path → `HKCU:\Software\Valve\Steam\SteamPath` + `libraryfolders.vdf`) and Workshop `431960` dir.
  - Dispatch using PowerShell native argument arrays (safe for spaces and Unicode) for `profile` > `playlist` > `monitors` > `file`. Log warning and continue (exit `0`) if `wallpaper64.exe` or resolved target file is missing.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_palette_switcher.py -v`
Expected: All PASS.

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add scripts/switch_palette.ps1 scripts/test_palette_switcher.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette): add safe-mode switch_palette.ps1 orchestrator with hot-reload and Wallpaper Engine"
```

---

### Task 3: C# Preset Loader, HLS Derivation & Wallpaper Preview Resolver

**Files:**
- Create: `home/dot_glzr/palette-switcher/build.ps1`
- Create: `home/dot_glzr/palette-switcher/src/PalettePreset.cs`
- Create: `home/dot_glzr/palette-switcher/src/WallpaperPreviewResolver.cs`
- Create: `home/dot_glzr/palette-switcher/tests/RunTests.cs`

**Interfaces:**
- Consumes: `home/dot_config/colors/palette.yaml`, `home/dot_config/colors/palettes/*.yaml`, `~/.config/colors/wallpapers.local.json`, Steam Workshop `project.json`, Wallpaper Engine `config.json`.
- Produces (namespace `GlazePaletteSwitcher`):
  - `WallpaperBinding` (`Profile`, `Playlist`, `File`, `Monitors` `Dictionary<string, string>`, `Preview`, `HasBinding`, `SummaryLabel()`).
  - `PalettePreset` (`Id`, `Name`, `Description`, `FilePath`, `IsActive`, core hex/Color properties `Background`, `Surface`, `Overlay`, `Muted`, `Subtle`, `Text`, `Love`, `Gold`, `Rose`, `Pine`, `Foam`, `Iris`, `RoseDarkHex`, `IrisDarkHex`, `WallpaperBinding Wallpaper`).
  - `PaletteCatalogLoader.LoadCatalog(string repoRoot, string localOverridesPath)` → `List<PalettePreset>` (active preset first or sorted alphabetically with `IsActive` flagged; gracefully skips broken YAML files without crashing).
  - `PaletteColorMath.ShiftLightness(string hex, double delta)` → `string` (exact RGB↔HLS parity with `palette_lib.py:shift_lightness`).
  - `WallpaperPreviewResolver.ResolvePreviewPath(WallpaperBinding binding, string workshopDir, string weConfigPath)` → `string` (path to existing image file or `null` if none/missing).

- [ ] **Step 1: Scaffold `build.ps1` and write failing C# tests in `tests/RunTests.cs`**

Create `home/dot_glzr/palette-switcher/build.ps1` mirroring `home/dot_glzr/power-menu/build.ps1` (`csc.exe`, `.NET 4.x` refs, `param([switch]$Test, [string]$OutDir = "")` defaulting to `$PSScriptRoot`; `-Test` compiles logic files excluding `Program.cs` & `SwitcherForm.cs` into `$env:TEMP\glazewm-palette-switcher-tests.exe` so no `.exe` is ever left inside the chezmoi source tree!).

Write tests in `tests/RunTests.cs`:
- `Test_ShiftLightness_MatchesPythonPaletteLib`: asserts `PaletteColorMath.ShiftLightness("#fe8019", -0.32) == "#733401"` and `ShiftLightness("#d3869b", -0.40) == "#672638"` (exact `gruvbox-dark` values from `palette.yaml`).
- `Test_LoadCatalog_LoadsRealRepoPresetsAndMarksActive`: loads the 3 real presets from repo, confirms `Name`, `Description`, 6 accents, `RoseDarkHex`/`IrisDarkHex` (both `explicit` mode on `rose-pine-nebula` and `auto` mode on `gruvbox-dark`/`coastal-meadow`), and exactly 1 `IsActive == true`.
- `Test_LoadCatalog_AppliesLocalWallpaperOverrideAndSurvivesCorruptJson`: tests valid override JSON (including Unicode path `【哲风壁纸】小屋-晴空-海洋.jpg`) and malformed JSON (must not throw).
- `Test_WallpaperPreviewResolver_HandlesExplicitLocalWorkshopAndProfile`: uses temp dirs to test precedence: explicit `preview` → local `.jpg` → Workshop ID `3575762846` reading `project.json` `"preview": "preview.jpg"` → Wallpaper Engine `config.json` profile lookup → `null` when missing.

- [ ] **Step 2: Run `-Test` to verify failure**

Run: `& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test`
Expected: FAIL (missing `PalettePreset.cs` / `WallpaperPreviewResolver.cs`).

- [ ] **Step 3: Implement `PalettePreset.cs` and `WallpaperPreviewResolver.cs` (C# 5)**

- Implement minimal indented YAML reader matching `palette_lib.py`'s block-map/inline-map/scalar subset, `PaletteColorMath.ShiftLightness` using standard RGB↔HLS (`max(0.05, min(0.95, l + delta))` with half-up `Math.Floor(v * 255.0 + 0.5)` matching Python), `explicit` vs `auto` handling for `derived.rose_dark`/`derived.iris_dark`, and `JavaScriptSerializer` merge for `wallpapers.local.json`.
- Implement `WallpaperPreviewResolver` checking `File.Exists` on resolved paths and parsing `project.json` / WE `config.json` safely with `JavaScriptSerializer` inside `try/catch`.

- [ ] **Step 4: Run C# tests to verify they pass**

Run: `& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test`
Expected: All `PASS:`, exit code `0`.

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/dot_glzr/palette-switcher/build.ps1 home/dot_glzr/palette-switcher/src/PalettePreset.cs home/dot_glzr/palette-switcher/src/WallpaperPreviewResolver.cs home/dot_glzr/palette-switcher/tests/RunTests.cs
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette-switcher): add C# preset loader, HLS math, and wallpaper preview resolver"
```

---

### Task 4: C# Switcher State Machine & Debounced Live Border Preview

**Files:**
- Create: `home/dot_glzr/palette-switcher/src/SwitcherModel.cs`
- Create: `home/dot_glzr/palette-switcher/src/BorderPreviewClient.cs`
- Modify: `home/dot_glzr/palette-switcher/tests/RunTests.cs`

**Interfaces:**
- Consumes: `PalettePreset` (from Task 3).
- Produces (namespace `GlazePaletteSwitcher`):
  - `enum SwitcherOutcomeKind { None, SelectionChanged, ApplyRequested, Close }`
  - `enum SwitcherMode { Browsing, Applying, Error }`
  - `SwitcherController(IList<PalettePreset> presets)`:
    - Properties: `Mode`, `Query`, `FilteredPresets`, `SelectedIndex`, `SelectedPreset`, `StatusMessage`, `ErrorMessage`.
    - Methods: `HandleKey(string keyName)`, `HandleChar(char ch)`, `HandleClick(int filteredIndex)`, `BeginApply(PalettePreset preset)`, `CompleteApplySuccess()`, `CompleteApplyFailure(string error)`.
  - `interface IBorderCommandRunner { void RunAsync(string exePath, string arguments); }`
  - `BorderPreviewClient(string tackyBordersExePath, IBorderCommandRunner runner = null, int debounceMs = 80)`:
    - Properties: `IsDirty`, `Confirmed`.
    - Methods: `RequestPreview(PalettePreset preset)`, `FlushPending()`, `MarkConfirmed()`, `RestoreIfDirty()`, `Dispose()`.
    - Exact `tacky-borders` command format: `set-color --active "{\"colors\":[\"<roseDark>\",\"<irisDark>\"],\"direction\":\"45deg\"}" --inactive "{\"colors\":[\"<roseDark>\",\"<irisDark>\"],\"direction\":\"45deg\"}"` (and `reload` on restore).

- [ ] **Step 1: Add failing tests to `tests/RunTests.cs`**

Add tests pinning:
- `Test_SwitcherController_FuzzySearchRanking`: verifies prefix match ranks above substring match, which ranks above ordered subsequence (`"gd"` matches `"gruvbox-dark"`), case-insensitive across `Id`, `Name`, and `Description`.
- `Test_SwitcherController_NavigationWrapAroundAndEscTwoStep`: verifies `Down`/`CtrlJ`/`Tab` and `Up`/`CtrlK`/`ShiftTab` wrap around; typing `"gruv"` narrows list; first `Escape` clears non-empty query (`OutcomeKind.SelectionChanged`); second `Escape` returns `OutcomeKind.Close`.
- `Test_SwitcherController_ApplyingLocksInputAndErrorAllowsRetryOrClose`: verifies in `SwitcherMode.Applying`, `Down`/`Escape`/`Enter`/`HandleChar` all return `None` without changing state; `CompleteApplyFailure("drift")` enters `Error` mode with message; `Enter` retries (`ApplyRequested`), `Escape` closes (`Close`).
- `Test_BorderPreviewClient_DebounceCoalescesAndRestoreIsIdempotent`: uses a fake `IBorderCommandRunner`; rapid calls to `RequestPreview(A)`, `RequestPreview(B)`, `RequestPreview(C)` + `FlushPending()` emit only `C`'s gradient (`--active` and `--inactive`); calling `RestoreIfDirty()` twice runs `reload` exactly once; calling `RestoreIfDirty()` when clean or after `MarkConfirmed()` runs zero commands.

- [ ] **Step 2: Run `-Test` to verify failure**

Run: `& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test`
Expected: FAIL (missing `SwitcherModel.cs` / `BorderPreviewClient.cs`).

- [ ] **Step 3: Implement `SwitcherModel.cs` and `BorderPreviewClient.cs` (C# 5)**

- `SwitcherController`: starts with active preset selected (`SelectedIndex` pointing to `IsActive` preset, fallback `0`). Fuzzy matcher scores: exact prefix (`3`) > substring (`2`) > ordered subsequence (`1`) > no match (`0`), tie-breaking by original catalog order.
- `BorderPreviewClient`: uses `System.Threading.Timer` for latest-wins debounce (`debounceMs`), thread-safe lock around `_pendingPreset` / `_isDirty` / `_confirmed`, skips sending preview if selected preset matches initial active preset while `!_isDirty`, and uses hidden `ProcessStartInfo` (`CreateNoWindow = true`, `UseShellExecute = false`) in default `ProcessBorderCommandRunner`.

- [ ] **Step 4: Run C# tests to verify they pass**

Run: `& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test`
Expected: All `PASS:`, exit code `0`.

- [ ] **Step 5: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/dot_glzr/palette-switcher/src/SwitcherModel.cs home/dot_glzr/palette-switcher/src/BorderPreviewClient.cs home/dot_glzr/palette-switcher/tests/RunTests.cs
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette-switcher): add switcher state machine and debounced tacky-borders live preview"
```

---

### Task 5: C# Compact `rofi`/`walker` Modal UI & Entry Point

**Files:**
- Create: `home/dot_glzr/palette-switcher/src/SwitcherForm.cs`
- Create: `home/dot_glzr/palette-switcher/src/Program.cs`

**Interfaces:**
- Consumes: `PaletteCatalogLoader`, `WallpaperPreviewResolver`, `SwitcherController`, `BorderPreviewClient` (Tasks 3–4), and `scripts/switch_palette.ps1` (Task 2).
- Produces:
  - Executable `$HOME\.glzr\palette-switcher\glazewm-palette-switcher.exe` (when compiled by `build.ps1` / `run_onchange_after`).
  - CLI options: `--dry-run`, `--auto-close-ms <int>`, `--repo-root <path>`, `--skip-wallpaper`, `--skip-flow-restart`.

- [ ] **Step 1: Implement `Program.cs` (C# 5)**

Mirror `home/dot_glzr/power-menu/src/Program.cs`:
- Per-Monitor DPI V2 (`SetProcessDpiAwarenessContext(-4)` with `SetProcessDPIAware()` fallback).
- Single-instance toggle via `Mutex("Local\\GlazeWMPaletteSwitcher_Instance")` + `EventWaitHandle("Local\\GlazeWMPaletteSwitcher_CloseSignal")`.
- Fast repo root resolution: `--repo-root` flag → `%USERPROFILE%\.local\share\chezmoi` if `scripts\switch_palette.ps1` exists → fallback `chezmoi source-path` parent.
- Load `PaletteCatalogLoader.LoadCatalog(...)`, wire `SwitcherController` + `BorderPreviewClient`, run `SwitcherForm`, and ensure `BorderPreviewClient.RestoreIfDirty()` runs in `finally` on any non-confirmed exit.

- [ ] **Step 2: Implement `SwitcherForm.cs` (C# 5, GDI+ 8px grid)**

Compact centered floating modal (`760 × 460` logical px scaled by DPI, clamped to 85% of active monitor `WorkingArea`, placed via `GetForegroundWindow()` + `Screen.FromHandle`):
- `FormBorderStyle.None`, `TopMost = true`, `ShowInTaskbar = false`, `WS_EX_TOOLWINDOW`, `DoubleBuffered = true`, smooth fade-in (`Opacity 0 → 0.96`), rounded window region (`16px` radius) with 2px live-rethemed accent border (`Rose` → `Iris` gradient).
- **Live re-theming:** paints background/surface/overlay/text/subtle/accent using `SelectedPreset` colors (or active preset when filter yields 0 results).
- **Top Search Bar (`48px`):** magnifying glass vector icon, query text + subtle blinking caret, placeholder `"Buscar paleta..."`, count pill (`"3 temas"` / `"1/3"`).
- **Left Column (`44%` width, scrollable with mouse wheel + auto-scroll-into-view on keyboard nav):** `56px` rows with 8px gap, `● ativo` pill on active preset, 6 accent swatch chips (`Love`, `Gold`, `Rose`, `Pine`, `Foam`, `Iris`) + bg chip, selected row with `Overlay` fill + `Rose` left bar.
- **Right Preview Pane (`56%` width):**
  - Top `16:9` rounded frame: cached background-loaded thumbnail from `WallpaperPreviewResolver` (aspect-fill center-crop) **or** crisp GDI+ **mini-desktop preview** (mini YASB bar + 2 tiled windows with `RoseDark → IrisDark` border + terminal lines painted in `SelectedPreset` colors).
  - Bottom metadata: `Name`, `Description`, hex summary (`bg` · `surface` · `accent`), 8-color swatch bar, wallpaper binding label (`Wallpaper.SummaryLabel()`).
- **Footer (`36px`):** normal keybind hints; in `Applying` mode, animated horizontal progress bar + `"Aplicando <Name>..."`; in `Error` mode, `Love`-tinted error message + `"Enter tentar novamente · Esc fechar"`.
- **Async Apply Runner:** spawns `pwsh` (falling back to `powershell.exe`) with `-NoProfile -ExecutionPolicy Bypass -File <repo>\scripts\switch_palette.ps1 -Preset <id>` (plus `-DryRun` / `-SkipWallpaper` / `-SkipFlowRestart` if passed), `CreateNoWindow = true`, redirected stderr/stdout, running on background thread and marshaling completion via `BeginInvoke` (`CompleteApplySuccess` → `BorderPreviewClient.MarkConfirmed()` → close; failure → `CompleteApplyFailure(stderr)` keeping modal open).
- **Deactivate behavior:** `OnDeactivate` closes modal *only* when `Mode != SwitcherMode.Applying` (prevents accidental close while `Flow.Launcher` or `glazewm` reloads during apply!).

- [ ] **Step 3: Compile to temp path and run C# unit tests**

Run:
```powershell
& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test
& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -OutDir "$env:TEMP\palette-switcher-build-check"
```
*(Add optional `-OutDir` parameter to `build.ps1`, defaulting to `$PSScriptRoot`, so CI/tests can compile-verify without ever writing an `.exe` into the chezmoi source tree!)*
Expected: Both exit `0`, zero warnings/errors, and `Get-ChildItem home/dot_glzr/palette-switcher -Recurse -Include *.exe,*.pdb,*.log` is empty.

- [ ] **Step 4: Commit**

```bash
git -C C:\Users\forro\.local\share\chezmoi add home/dot_glzr/palette-switcher/
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette-switcher): implement compact rofi-style C# WinForms modal UI"
```

---

### Task 6: Repo Wiring, `chezmoi` Automation, Docs & Full Verification

**Files:**
- Modify: `home/dot_glzr/glazewm/config.yaml.tmpl`
- Modify: `home/dot_config/tacky-borders/config.yaml`
- Modify: `home/run_onchange_after_sync-extra-themes.ps1.tmpl`
- Modify: `extras/flow-launcher/Plugins/KeybindCheatsheet/main.py`
- Modify: `README.md`
- Modify: `scripts/test_hyprland_wm_setup.py`
- Modify: `scripts/test_palette_switcher.py`
- Modify (skill maintenance): `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\SKILL.md`, `references/palettes.md`, `references/wm-and-input.md`

**Interfaces:**
- Consumes: `home/dot_glzr/palette-switcher/` (Tasks 3–5), `scripts/switch_palette.ps1` (Task 2).
- Produces: Live compiled `$HOME\.glzr\palette-switcher\glazewm-palette-switcher.exe` bound to `Alt+Shift+T`, ignored by GlazeWM & `tacky-borders`, auto-rebuilt on source hash change by `chezmoi apply`.

- [ ] **Step 1: Add failing wiring assertions in `scripts/test_hyprland_wm_setup.py` and `scripts/test_palette_switcher.py`**

Add tests verifying:
- `glazewm/config.yaml.tmpl` contains `glazewm-palette-switcher` ignore rule and `alt+shift+t` binding to `glazewm-palette-switcher.exe`.
- `tacky-borders/config.yaml` contains `name: "glazewm-palette-switcher"` with `enabled: False`.
- `home/dot_glzr/palette-switcher/` has all required tracked `.cs`/`build.ps1`/`tests/RunTests.cs` files and ZERO `*.exe`, `*.pdb`, `*.log`.
- `home/run_onchange_after_sync-extra-themes.ps1.tmpl` hashes `build.ps1` and every `src/*.cs` file under `dot_glzr/palette-switcher/` in both header comments and `$hashes`, and invokes `Build-GlazeHelperViaScript` (or `$csc` build) into `$HOME\.glzr\palette-switcher\glazewm-palette-switcher.exe`.
- `extras/flow-launcher/Plugins/KeybindCheatsheet/main.py` humanizes `glazewm-palette-switcher.exe`.

- [ ] **Step 2: Run wiring tests to verify they fail**

Run: `pytest scripts/test_hyprland_wm_setup.py scripts/test_palette_switcher.py -v`
Expected: FAIL on missing wiring assertions.

- [ ] **Step 3: Wire GlazeWM, `tacky-borders`, `run_onchange_after`, Flow cheatsheet, and `README.md`**

- `home/dot_glzr/glazewm/config.yaml.tmpl`: add `- window_process: {equals: "glazewm-palette-switcher"}` to `ignore` rules and bind `alt+shift+t` to `shell-exec --hide-window {{ .chezmoi.homeDir }}/.glzr/palette-switcher/glazewm-palette-switcher.exe`.
- `home/dot_config/tacky-borders/config.yaml`: add `- match: Process` / `name: "glazewm-palette-switcher"` / `enabled: False`.
- `home/run_onchange_after_sync-extra-themes.ps1.tmpl`: add `paletteswitcher` hash entry covering `build.ps1` and all 6 `src/*.cs` files in both comment header and `$hashes`, and call `Build-GlazeHelperViaScript -Key "paletteswitcher" -DirName "palette-switcher" -Outputs @("glazewm-palette-switcher.exe")`.
- `extras/flow-launcher/Plugins/KeybindCheatsheet/main.py`: add `if "glazewm-palette-switcher.exe" in c: return "Open palette switcher (theme picker)"`.
- `README.md`: add `Alt + Shift + T` (Palette Switcher) to the keybinds table.

- [ ] **Step 4: Run full automated test suites & apply via `chezmoi`**

Run:
```powershell
& "C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test
python C:\Users\forro\.local\share\chezmoi\scripts\sync_palette.py --check
pytest C:\Users\forro\.local\share\chezmoi\scripts\
chezmoi apply -v
```
Expected: All C# tests PASS, `--check` exits `0`, all `pytest` suites PASS, `chezmoi apply -v` compiles `$HOME\.glzr\palette-switcher\glazewm-palette-switcher.exe`.

- [ ] **Step 5: Live smoke test & round-trip verification**

Run:
```powershell
# 1. Reload GlazeWM config and tacky-borders so Alt+Shift+T and ignore rules are live
glazewm command wm-reload-config
& "$HOME\.glzr\tacky-borders\tacky-borders.exe" reload

# 2. Launch modal smoke test (auto-closes cleanly after 1.5s)
& "$HOME\.glzr\palette-switcher\glazewm-palette-switcher.exe" --dry-run --auto-close-ms 1500

# 3. Real end-to-end switch round-trip (coastal-meadow -> gruvbox-dark) via switch_palette.ps1
pwsh -NoProfile -File C:\Users\forro\.local\share\chezmoi\scripts\switch_palette.ps1 -Preset coastal-meadow -SkipFlowRestart
pwsh -NoProfile -File C:\Users\forro\.local\share\chezmoi\scripts\switch_palette.ps1 -Preset gruvbox-dark -SkipFlowRestart
python C:\Users\forro\.local\share\chezmoi\scripts\sync_palette.py --check
```
Expected: Modal opens cleanly on active monitor without errors and exits `0`; round-trip switches themes and Wallpaper Engine cleanly; final `--check` exits `0` with `gruvbox-dark` active.

- [ ] **Step 6: Update `windows-dotfiles-setup` skill references & commit repo changes**

Update `SKILL.md`, `references/palettes.md`, and `references/wm-and-input.md` with the new `palette-switcher` helper, `switch_palette.ps1`, `Alt+Shift+T`, and `wallpapers.local.json`.
Commit all repo changes:
```bash
git -C C:\Users\forro\.local\share\chezmoi status
git -C C:\Users\forro\.local\share\chezmoi add home/dot_glzr/glazewm/config.yaml.tmpl home/dot_config/tacky-borders/config.yaml home/run_onchange_after_sync-extra-themes.ps1.tmpl extras/flow-launcher/Plugins/KeybindCheatsheet/main.py README.md scripts/test_hyprland_wm_setup.py scripts/test_palette_switcher.py docs/superpowers/
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette-switcher): wire GlazeWM, tacky-borders, chezmoi build, and docs"
```
