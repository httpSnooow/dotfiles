# Windows Theme Hyprland Style & Palette Sync (Fase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Align the native Windows 11 theme (buttonless `.msstyles`, live 8-stop accent palette, Dark/Light & Glass/Solid modes, Win32 colors, slim `WindowMetrics`, and adaptive Bibata cursor) with the Hyprland/Linux ricing standard and synchronize it automatically on every `palette.yaml` switch without UAC or Settings popups.

**Architecture:** `scripts/palette_targets.py` generates two deterministic artifacts from `palette.yaml` — `extras/windows-themes/windows-theme.json` (machine-readable contract, Phase-2 ready via `msstyles_active`) and `extras/windows-themes/Custom.theme`. A pure PowerShell/C# P/Invoke applier (`extras/windows-themes/apply-windows-theme.ps1`) applies all `HKCU` values, broadcasts `ImmersiveColorSet`/`WM_DWMCOLORIZATIONCOLORCHANGED`, invokes `SetUserColorPreference` (`#122`), `SetSysColors`, and `SetSystemVisualStyle` (`#65`, only on `.msstyles` change), and delegates cursor switching to `apply-bibata-cursor.ps1`. Standalone `chezmoi apply` triggers it via `run_onchange_after`, while `scripts/switch_palette.ps1` suppresses the hook during its internal apply and invokes the applier directly as Step 8b so `-Force` and same-preset re-applies always work without duplicate execution.

**Tech Stack:** Python 3 (stdlib only, `pytest`), PowerShell 5.1+, C# P/Invoke via `Add-Type` (`uxtheme.dll`, `user32.dll`), `chezmoi`, Windows 11 25H2 (`10.0.26200`) with Windhawk `uxtheme-hook`.

**Spec:** [docs/superpowers/specs/2026-12-25-windows-theme-palette-sync-design.md](../specs/2026-12-25-windows-theme-palette-sync-design.md)

## Global Constraints

- Edit source files only under `C:\Users\forro\.local\share\chezmoi\` (never only deployed `$HOME` files).
- Zero UAC elevation required during `switch_palette.ps1` or `chezmoi apply` (all live writes under `HKCU` and `%LOCALAPPDATA%` / `%USERPROFILE%`).
- Never open the Windows Settings app (`Start-Process *.theme`), never restart `explorer.exe`, and always keep `DWM\ColorPrevalence = 0` and `Personalize\ColorPrevalence = 0`.
- Exact Windows 11 25H2 byte formats:
  - `AccentPalette` (`REG_BINARY`, 32 bytes): 8 × `[R, G, B, 0x00]` (RGB order, slots 0..2 Light3..Light1, slot 3 base `accent.rose`, slots 4..6 Dark1..Dark3, slot 7 `accent.pine`).
  - `DWM\AccentColor`, `AccentColorMenu`, `StartColorMenu` (`REG_DWORD`): `0xFFBBGGRR` (ABGR).
  - `DWM\ColorizationColor`, `DWM\ColorizationAfterglow`, `[VisualStyles] ColorizationColor`: `0xC4RRGGBB` (ARGB).
- Keep legacy `AYU - Dark (Night) mac-gray NA.msstyles` and `AYU - Dark (Night) mac NA.msstyles` intact in `extras/windows-themes/AYU/` for rollback; never commit Bibata `.cur`/`.ani`/`.zip` binaries into the repo.
- Every new/modified file under `extras/windows-themes/` used at apply time must have its SHA-256 hash registered in `home/run_onchange_after_sync-extra-themes.ps1.tmpl`.
- Mandatory validation before completion: `python scripts/sync_palette.py --check`, `pytest scripts/`, and `chezmoi apply -v`.

## Review Focus

1. **Very dark or very light `accent.rose` (e.g., `paper-minimal` `#262626`) collapsing `AccentPalette` ramp or making `HilightText` unreadable:** `AccentPalette` slots 0..2 must stay strictly brighter than slot 3 and slots 4..6 strictly darker without clamping into identical duplicates, and `HilightText` must maintain WCAG contrast >= 4.5:1 against `Hilight` across all 9 presets. -> Pinned in Task 2.
2. **Missing `.msstyles` file on a fresh machine (before Admin theme copy):** `apply-windows-theme.ps1` must emit a `WARN:` and exit `0` while still applying Registry colors, Dark/Light mode, and cursor, never aborting `switch_palette.ps1`. -> Pinned in Task 4.
3. **Unnecessary flicker when switching between two dark presets:** `apply-windows-theme.ps1` must compare normalized `HKCU:\...\ThemeManager\DllName` against expanded `msstyles_active` and skip `SetSystemVisualStyle` (`#65`) when unchanged (unless `-ForceVisualStyle` is passed). -> Pinned in Task 4.
4. **Offline / pre-installed Bibata cursor idempotency & backward compatibility:** Calling `apply-bibata-cursor.ps1` without `-Theme` must default to `Bibata-Modern-Ice` `Regular`, and when the requested scheme is already active with `Pointer.cur` present it must skip redundant writes/refresh unless `-Force` is set. -> Pinned in Task 3.
5. **No double execution during `switch_palette.ps1` AND reliable re-apply after `-SkipWindowsTheme`:** `switch_palette.ps1` must set `DOTFILES_SKIP_WINTHEME=1` + `DOTFILES_WINTHEME_MANAGED=1` during `chezmoi apply` (normal switch) or `DOTFILES_SKIP_WINTHEME=1` only (when `-SkipWindowsTheme` is passed), and run Step 8b directly unless skipped — restoring env vars in `finally`. -> Pinned in Task 5.

## File Structure

- `extras/windows-themes/AYU/AYU - Dark (Night) NA.msstyles` *(copy/version)* — Buttonless Hyprland-style dark visual style.
- `extras/windows-themes/AYU/AYU - Light NA.msstyles` *(copy/version)* — Buttonless Hyprland-style light visual style.
- `extras/windows-themes/AYU/Icons/AYU - Light.ico` *(copy/version)* — Light desktop computer icon for light presets.
- `extras/windows-themes/AYU - Dark (Night) NA.theme` & `AYU - Light NA.theme` *(copy/version)* — Reference `.theme` manifests for fresh machine install.
- `scripts/palette_targets.py` *(modify)* — Add `render_windows_theme_json` (`extras/windows-themes/windows-theme.json`, `create=True`) and `render_windows_custom_theme` (`extras/windows-themes/Custom.theme`).
- `extras/windows-themes/windows-theme.json` *(generated by `sync_palette.py`)* — Deterministic Windows theme payload consumed by `apply-windows-theme.ps1` (Phase-2 ready).
- `extras/windows-themes/Custom.theme` *(generated by `sync_palette.py`)* — Synchronized Windows `.theme` file with active visual style, cursors, and 31 Win32 colors.
- `extras/windows-themes/apply-bibata-cursor.ps1` *(modify)* — Support `-Theme Bibata-Modern-Ice|Bibata-Modern-Classic`, `-Force`, and idempotent active-scheme skip.
- `extras/windows-themes/apply-windows-theme.ps1` *(create)* — Zero-UAC native Windows theme applier (Registry + P/Invoke + silent `.msstyles` switch + cursor + `WindowMetrics`).
- `home/run_onchange_after_sync-extra-themes.ps1.tmpl` *(modify)* — Replace `cursor` step 16 with unified `wintheme` step honoring `DOTFILES_SKIP_WINTHEME` and `DOTFILES_WINTHEME_MANAGED`.
- `scripts/switch_palette.ps1` *(modify)* — Add `-SkipWindowsTheme`, suppress `wintheme` hook around `chezmoi apply`, and add explicit Step 8b calling `apply-windows-theme.ps1`.
- `scripts/test_windows_theme.py` *(create)* — Comprehensive `pytest` suite covering all renderers, byte orders, contrast, cursor script, applier `-DryRun`/missing-msstyles, and all 9 presets.
- `scripts/test_setup_upgrades.py` & `scripts/test_palette_switcher.py` *(modify)* — Align cursor/theme/switcher integration assertions with the new `wintheme` pipeline.
- `bootstrap.ps1`, `extras/windows-themes/README.md`, `README.md`, and `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\` *(modify)* — Keep restore instructions and operational docs in sync.

---

### Task 1: Version Buttonless `AYU NA` Visual Styles (Dark + Light)

**Files:**
- Create: `extras/windows-themes/AYU/AYU - Dark (Night) NA.msstyles`
- Create: `extras/windows-themes/AYU/AYU - Light NA.msstyles`
- Create: `extras/windows-themes/AYU/Icons/AYU - Light.ico`
- Create: `extras/windows-themes/AYU - Dark (Night) NA.theme`
- Create: `extras/windows-themes/AYU - Light NA.theme`
- Test: `scripts/test_windows_theme.py`

**Interfaces:**
- Consumes: Installed system visual styles under `C:\Windows\Resources\Themes\AYU\` and `C:\Windows\Resources\Themes\`.
- Produces: Versioned buttonless `.msstyles` and `.theme` assets under `extras/windows-themes/` alongside untouched `mac-gray`/`mac` rollback files.

- [ ] **Step 1: Write the failing test in `scripts/test_windows_theme.py`**

Create `scripts/test_windows_theme.py` with `test_versioned_buttonless_visual_styles_and_rollback_exist`:
```python
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WIN_THEMES = REPO_ROOT / "extras" / "windows-themes"


def test_versioned_buttonless_visual_styles_and_rollback_exist():
    required = [
        WIN_THEMES / "AYU" / "AYU - Dark (Night) NA.msstyles",
        WIN_THEMES / "AYU" / "AYU - Light NA.msstyles",
        WIN_THEMES / "AYU" / "Icons" / "AYU - Dark.ico",
        WIN_THEMES / "AYU" / "Icons" / "AYU - Light.ico",
        WIN_THEMES / "AYU - Dark (Night) NA.theme",
        WIN_THEMES / "AYU - Light NA.theme",
        # Rollback assets preserved
        WIN_THEMES / "AYU" / "AYU - Dark (Night) mac-gray NA.msstyles",
        WIN_THEMES / "AYU" / "AYU - Dark (Night) mac NA.msstyles",
    ]
    for path in required:
        assert path.is_file() and path.stat().st_size > 0, f"Missing or empty asset: {path}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_windows_theme.py::test_versioned_buttonless_visual_styles_and_rollback_exist -v`
Expected: FAIL on missing `AYU - Dark (Night) NA.msstyles`.

- [ ] **Step 3: Copy the buttonless `AYU NA` assets from `C:\Windows\Resources\Themes\` into `extras/windows-themes/`**

Run:
```powershell
Copy-Item "C:\Windows\Resources\Themes\AYU\AYU - Dark (Night) NA.msstyles" "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\AYU\" -Force
Copy-Item "C:\Windows\Resources\Themes\AYU\AYU - Light NA.msstyles" "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\AYU\" -Force
Copy-Item "C:\Windows\Resources\Themes\AYU\Icons\AYU - Light.ico" "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\AYU\Icons\" -Force
Copy-Item "C:\Windows\Resources\Themes\AYU - Dark (Night) NA.theme" "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\" -Force
Copy-Item "C:\Windows\Resources\Themes\AYU - Light NA.theme" "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\" -Force
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest scripts/test_windows_theme.py::test_versioned_buttonless_visual_styles_and_rollback_exist -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add docs/superpowers/specs/2026-12-25-windows-theme-palette-sync-design.md docs/superpowers/plans/2026-12-25-windows-theme-palette-sync.md extras/windows-themes/ scripts/test_windows_theme.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(windows-themes): version buttonless AYU NA dark/light visual styles"
```

---

### Task 2: Palette Renderers for `windows-theme.json` and `Custom.theme`

**Files:**
- Modify: `scripts/palette_targets.py` (add Windows theme helper functions, `render_windows_theme_json`, `render_windows_custom_theme`, and register both in `TARGETS`)
- Create (generated): `extras/windows-themes/windows-theme.json`
- Modify (generated): `extras/windows-themes/Custom.theme`
- Test: `scripts/test_windows_theme.py`

**Interfaces:**
- Consumes: `palette_lib.load_palette`, `palette_lib.parse_hex`, `palette_lib.shift_lightness`, `palette_lib.mix`, `palette_lib.to_hex`.
- Produces:
  - `palette_targets.render_windows_theme_json(_text: str, p: dict[str, Any]) -> str` registered at `Target("extras/windows-themes/windows-theme.json", render_windows_theme_json, create=True)`.
  - `palette_targets.render_windows_custom_theme(_text: str, p: dict[str, Any]) -> str` registered at `Target("extras/windows-themes/Custom.theme", render_windows_custom_theme)`.
  - JSON schema v1 in `extras/windows-themes/windows-theme.json` matching Spec Section 5.2 (keys: `schema_version`, `palette_name`, `appearance`, `surface_style`, `system_uses_light_theme`, `apps_use_light_theme`, `enable_transparency`, `color_prevalence`, `msstyles_dark`, `msstyles_light`, `msstyles_active`, `cursor_theme`, `cursor_variant`, `accent` (`hex`, `dwm_accent_abgr`, `dwm_colorization_argb`, `accent_color_menu_abgr`, `start_color_menu_abgr`, `palette_hex`, `palette_bytes`), `win32_colors` (31 keys), `window_metrics` (`PaddedBorderWidth`, `ScrollWidth`, `ScrollHeight`)).

- [ ] **Step 1: Write failing tests in `scripts/test_windows_theme.py`**

Append tests covering:
- `test_render_windows_theme_json_dark_preset_byte_orders_and_schema`: loads `everforest-dark.yaml` (`accent.rose = #83c092`, `accent.pine = #a7c080`), asserts `schema_version == 1`, `appearance == "dark"`, `system_uses_light_theme == 0`, `apps_use_light_theme == 0`, `enable_transparency == 1`, `color_prevalence == 0`, `cursor_theme == "Bibata-Modern-Ice"`, `msstyles_active.endswith("AYU - Dark (Night) NA.msstyles")`, `accent["dwm_accent_abgr"] == 0xFF92C083`, `accent["dwm_colorization_argb"] == 0xC483C092`, `accent["accent_color_menu_abgr"] == 0xFF92C083`, `len(accent["palette_bytes"]) == 32`, slot 3 bytes `[0x83, 0xC0, 0x92, 0x00]`, slot 7 bytes `[0xA7, 0xC0, 0x80, 0x00]`, `start_color_menu_abgr` equals ABGR of slot 4, all 31 `win32_colors` keys present as `"R G B"` strings, and `window_metrics == {"PaddedBorderWidth": "0", "ScrollWidth": "-180", "ScrollHeight": "-180"}`.
- `test_render_windows_theme_json_light_solid_and_all_presets_contrast_and_ramp`: iterates over every preset in `home/dot_config/colors/palettes/*.yaml` (including `paper-minimal.yaml`):
  - For `paper-minimal`: asserts `appearance == "light"`, `surface_style == "solid"`, `system_uses_light_theme == 1`, `apps_use_light_theme == 1`, `enable_transparency == 0`, `cursor_theme == "Bibata-Modern-Classic"`, `msstyles_active.endswith("AYU - Light NA.msstyles")`.
  - **Review Focus #1:** For **every** preset, checks relative luminance of slots 0..6 is strictly decreasing (`L(slot0) > L(slot1) > L(slot2) > L(slot3) > L(slot4) > L(slot5) > L(slot6)`) — even for `#262626`! — and WCAG contrast ratio between `win32_colors["Hilight"]` and `win32_colors["HilightText"]` is `>= 4.5`.
- `test_render_windows_custom_theme_dark_and_light`: renders `Custom.theme` for `everforest-dark` and `paper-minimal`, asserting `[VisualStyles]` (`Path=...AYU - Dark (Night) NA.msstyles` / `AYU - Light NA.msstyles`, `SystemMode=Dark` / `Light`, `AppMode=Dark` / `Light`, `AutoColorization=0`, `ColorizationColor=0XC483C092` / `0XC4262626`), `[Control Panel\Cursors]` (`DefaultValue=Bibata-Modern-Ice Regular` / `Bibata-Modern-Classic Regular`, all 17 cursor entries pointing to the matching folder, zero `windows-11-concept-light`), icon `AYU - Dark.ico` / `AYU - Light.ico`, and all 31 `[Control Panel\Colors]` entries matching `win32_colors`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_windows_theme.py -v`
Expected: FAIL (`AttributeError: module 'palette_targets' has no attribute 'render_windows_theme_json'`).

- [ ] **Step 3: Implement Windows theme renderers in `scripts/palette_targets.py`**

Add pure helpers and renderers in `scripts/palette_targets.py`:
- `_relative_luminance(hexcolor: str) -> float` and `_contrast_ratio(c1: str, c2: str) -> float` (standard sRGB WCAG formula).
- `_pick_contrast_text(bg_hex: str, candidates: tuple[str, ...]) -> str` choosing the candidate with highest contrast ratio against `bg_hex` (candidates: `p["base"]["background"]`, `p["base"]["text"]`, `"#ffffff"`, `"#181818"`).
- `_build_windows_accent_ramp(accent_hex: str, secondary_hex: str) -> list[str]`:
  - Uses `colorsys.rgb_to_hls` on `accent_hex` (`h, l, s`):
    - Light slots 0, 1, 2 interpolate `l` upward toward `0.94` using fractions `(0.72, 0.48, 0.24)` of `(0.94 - l)` (with minimum step `>= 0.04` so even high-L accents stay strictly decreasing).
    - Slot 3 is exact `accent_hex`.
    - Dark slots 4, 5, 6 interpolate `l` downward toward `0.03` using fractions `(0.24, 0.52, 0.80)` of `(l - 0.03)` so even dark `#262626` (`l ≈ 0.149`) produces 3 distinct strictly darker stops (`~#1e1e1e`, `~#141414`, `~#0b0b0b`) without collapsing!
    - Slot 7 is `secondary_hex` (`accent.pine`).
- `_hex_to_abgr_uint32(hexcolor: str, alpha: int = 0xFF) -> int` and `_hex_to_argb_uint32(hexcolor: str, alpha: int = 0xC4) -> int`.
- `_windows_theme_data(p: dict[str, Any]) -> dict[str, Any]` building the exact Spec Section 5.2 dictionary.
- `render_windows_theme_json(_text: str, p: dict[str, Any]) -> str`: returns `json.dumps(_windows_theme_data(p), indent=2, ensure_ascii=False) + "\n"`.
- `render_windows_custom_theme(_text: str, p: dict[str, Any]) -> str`: renders complete `.theme` INI with `[Theme]`, Desktop CLSID icons, all 17 `[Control Panel\Cursors]` entries, `[Control Panel\Desktop]`, `[VisualStyles]`, `[boot]`, `[MasterThemeSelector]`, `[Sounds]`, and all 31 `[Control Panel\Colors]` entries.
- Register both targets in `TARGETS`:
  - `Target("extras/windows-themes/windows-theme.json", render_windows_theme_json, create=True)`
  - `Target("extras/windows-themes/Custom.theme", render_windows_custom_theme)`

- [ ] **Step 4: Run `sync_palette.py` and verify all tests pass**

Run:
```powershell
python scripts/sync_palette.py
python scripts/sync_palette.py --check
pytest scripts/test_windows_theme.py scripts/test_sync_palette.py -v
```
Expected: All tests PASS and `--check` exits `0`.

- [ ] **Step 5: Commit**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add scripts/palette_targets.py scripts/test_windows_theme.py extras/windows-themes/windows-theme.json extras/windows-themes/Custom.theme
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(palette): generate windows-theme.json and synced Custom.theme"
```

---

### Task 3: Adaptive Bibata Cursor (`Bibata-Modern-Ice` ↔ `Bibata-Modern-Classic`)

**Files:**
- Modify: `extras/windows-themes/apply-bibata-cursor.ps1`
- Modify: `scripts/test_windows_theme.py`
- Modify: `scripts/test_setup_upgrades.py:165-208`

**Interfaces:**
- Consumes: GitHub release `ful1e5/Bibata_Cursor` `v2.0.7` (`Bibata-Modern-Ice-Windows.zip` and `Bibata-Modern-Classic-Windows.zip`).
- Produces: `apply-bibata-cursor.ps1` accepting:
  - `-Theme` (`ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")`, default `"Bibata-Modern-Ice"`)
  - `-Variant` (`ValidateSet("Regular", "Large", "Extra-Large")`, default `"Regular"`)
  - `-Version` (default `"v2.0.7"`)
  - `-InstallDir` (default `Join-Path $env:USERPROFILE ".local\share\cursors\$Theme"` when omitted/empty)
  - `-SkipDownload`, `-NoRefresh`, `-Force`

- [ ] **Step 1: Write failing tests in `scripts/test_windows_theme.py`**

Add tests in `scripts/test_windows_theme.py`:
- `test_apply_bibata_cursor_supports_ice_and_classic_and_idempotency`:
  - Validates PowerShell syntax via `[System.Management.Automation.Language.Parser]::ParseFile`.
  - Asserts `ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")`, `ValidateSet("Regular", "Large", "Extra-Large")`, `ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip`, `[switch]$Force`, and active-scheme idempotency check (`HKCU:\Control Panel\Cursors` `(default)` == `"$Theme $Variant"` + `Pointer.cur` exists).
  - **Review Focus #4:** Executes `apply-bibata-cursor.ps1 -Theme Bibata-Modern-Classic -InstallDir <tmp_empty> -SkipDownload -NoRefresh` and asserts non-zero exit with helpful error mentioning `Bibata-Modern-Classic` (proving `-Theme` resolves the classic directory cleanly without touching network or Registry).

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_windows_theme.py::test_apply_bibata_cursor_supports_ice_and_classic_and_idempotency -v`
Expected: FAIL (missing `-Theme` parameter).

- [ ] **Step 3: Update `extras/windows-themes/apply-bibata-cursor.ps1` and `scripts/test_setup_upgrades.py`**

- In `extras/windows-themes/apply-bibata-cursor.ps1`:
  - Add `[ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")][string]$Theme = "Bibata-Modern-Ice"` and `[switch]$Force`.
  - Resolve `$InstallDir = Join-Path $env:USERPROFILE ".local\share\cursors\$Theme"` when `$InstallDir` is empty.
  - Use `$Theme` in `$activeDir`, `$zipUrl` (`https://github.com/ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip`), scheme registration (`"$Theme $v"`), and `$schemeName` (`"$Theme $Variant"`).
  - Before writing Registry / calling `SPI_SETCURSORS`, if `-not $Force` and `(Get-ItemProperty -Path $cursorsPath -ErrorAction SilentlyContinue).'(default)' -eq $schemeName` and `(Test-Path $pointerPath)` and `((Get-ItemProperty -Path $cursorsPath -ErrorAction SilentlyContinue).Arrow -eq $pointerPath)`, return cleanly without redundant writes or cursor flicker.
- In `scripts/test_setup_upgrades.py`:
  - Update marker assertion to `ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip` and assert both `Bibata-Modern-Ice` and `Bibata-Modern-Classic`.
  - Make the `Custom.theme` cursor check appearance-aware (reading active `palette.yaml` via `palette_lib.load_palette()` to expect `Bibata-Modern-Classic` on `light` or `Bibata-Modern-Ice` on `dark`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_windows_theme.py scripts/test_setup_upgrades.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windows-themes/apply-bibata-cursor.ps1 scripts/test_windows_theme.py scripts/test_setup_upgrades.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(cursor): support Bibata-Modern-Ice and Classic with idempotent skip"
```

---

### Task 4: Zero-UAC Native Windows Theme Applier (`apply-windows-theme.ps1`)

**Files:**
- Create: `extras/windows-themes/apply-windows-theme.ps1`
- Test: `scripts/test_windows_theme.py`

**Interfaces:**
- Consumes: `extras/windows-themes/windows-theme.json`, `extras/windows-themes/Custom.theme`, and `extras/windows-themes/apply-bibata-cursor.ps1`.
- Produces: `extras/windows-themes/apply-windows-theme.ps1` with parameters:
  - `[string]$ConfigPath` (default `$PSScriptRoot\windows-theme.json`)
  - `[string]$ThemePath` (default `$PSScriptRoot\Custom.theme`)
  - `[switch]$DryRun`
  - `[switch]$ForceVisualStyle`
  - `[switch]$SkipVisualStyle`
  - `[switch]$SkipCursor`
  - `[switch]$SkipMetrics`

- [ ] **Step 1: Write failing tests in `scripts/test_windows_theme.py`**

Add tests in `scripts/test_windows_theme.py`:
- `test_apply_windows_theme_syntax_and_safety_invariants`:
  - Parses `extras/windows-themes/apply-windows-theme.ps1` with PowerShell AST parser (zero syntax errors).
  - Asserts safety invariants: does **not** invoke `Start-Process` on `.theme`, does **not** call `Stop-Process` on `explorer`, references `SetUserColorPreference` (`#122`), `SetSystemVisualStyle` (`#65`), `SetSysColors`, `ImmersiveColorSet`, `0x0320` (`WM_DWMCOLORIZATIONCOLORCHANGED`), and `ColorPrevalence`.
- `test_apply_windows_theme_dry_run_dark_and_light`:
  - Runs `apply-windows-theme.ps1 -ConfigPath <tmp_json> -ThemePath <tmp_theme> -DryRun` for both `everforest-dark` and `paper-minimal` payloads and asserts exit code `0` and stdout lines showing `DRY-RUN PERSONALIZE`, `DRY-RUN ACCENT`, `DRY-RUN SYSCOLORS`, `DRY-RUN VISUALSTYLE`, `DRY-RUN CURSOR` (`Bibata-Modern-Ice` vs `Bibata-Modern-Classic`), `DRY-RUN METRICS`.
- **Review Focus #2 (`test_apply_windows_theme_missing_msstyles_warns_non_fatally`):**
  - Creates a temporary `windows-theme.json` whose `msstyles_active` points to a non-existent path `C:\NonExistent\Missing.msstyles`, runs `apply-windows-theme.ps1 -ConfigPath <tmp_json> -DryRun -ForceVisualStyle`, and asserts exit code `0` and output contains `WARN:` mentioning the missing `.msstyles`.
- **Review Focus #3 (`test_apply_windows_theme_skips_visual_style_when_dllname_matches`):**
  - Reads current `HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager\DllName` (if present), sets `msstyles_active` in a temp JSON to that exact path (with mixed case), runs with `-DryRun`, and asserts output reports `SKIP` for visual style rather than calling `SetSystemVisualStyle`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_windows_theme.py -k apply_windows_theme -v`
Expected: FAIL (file does not exist).

- [ ] **Step 3: Implement `extras/windows-themes/apply-windows-theme.ps1`**

Implement `apply-windows-theme.ps1` with:
- Clean UTF-8 JSON loading from `$ConfigPath` and `[Environment]::ExpandEnvironmentVariables(...)` for `msstyles_active`.
- Single embedded C# P/Invoke class `WinThemeNative` (guarded by `if (-not ("WinThemeNative" -as [type]))`):
  - `uxtheme.dll` `#122` `SetUserColorPreference(ref IMMERSIVE_COLOR_PREFERENCE pref, bool force)` (`dwColor1 = background/accent`, `dwColor2 = dwm_accent_abgr`, `dwColor3 = start_color_menu_abgr`, `dwColorSet = 0`), wrapped in `try/catch` (non-fatal warning if HRESULT != 0 or entry point fails).
  - `uxtheme.dll` `#65` `SetSystemVisualStyle(string pszFilename, string pszColor, string pszSize, int dwReserved)` called with `("NormalColor", "NormalSize", 65)`.
  - `user32.dll` `SendMessageTimeout(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "ImmersiveColorSet", SMTO_ABORTIFHUNG, 2000, out _)` and `SendMessageTimeout(HWND_BROADCAST, WM_DWMCOLORIZATIONCOLORCHANGED, (IntPtr)colorizationArgb, (IntPtr)1, SMTO_ABORTIFHUNG, 2000, out _)`.
  - `user32.dll` `SetSysColors(int cElements, int[] lpaElements, uint[] lpaRgbValues)` mapping the standard Win32 `COLOR_*` indices (`0..30`) to `0x00BBGGRR` COLORREF values from `win32_colors`.
- Execution order:
  1. Write `HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize` (`AppsUseLightTheme`, `SystemUsesLightTheme`, `EnableTransparency`, `ColorPrevalence = 0`).
  2. Write `HKCU:\Software\Microsoft\Windows\DWM` (`AccentColor`, `ColorizationColor`, `ColorizationAfterglow`, `ColorPrevalence = 0`) and `HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent` (`AccentPalette` as `[byte[]]`, `AccentColorMenu`, `StartColorMenu`).
  3. Call `SetUserColorPreference` + broadcast `ImmersiveColorSet` + `WM_DWMCOLORIZATIONCOLORCHANGED`.
  4. Write all 31 values to `HKCU:\Control Panel\Colors` and call `SetSysColors`.
  5. Visual Style (unless `-SkipVisualStyle`): expand `msstyles_active`; check normalized `[IO.Path]::GetFullPath(...)` equality against current `HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager\DllName`. If equal and `-not $ForceVisualStyle`, emit `SKIP` (in `-DryRun`) and skip; else if target file missing on disk, emit `WARN: Visual style not found: <path>` and continue; else call `SetSystemVisualStyle` (or print `DRY-RUN VISUALSTYLE` in `-DryRun`).
  6. Copy `$ThemePath` to `%LOCALAPPDATA%\Microsoft\Windows\Themes\Custom.theme` when `$ThemePath` exists (never calling `Start-Process`).
  7. Cursor (unless `-SkipCursor`): invoke `apply-bibata-cursor.ps1 -Theme $cfg.cursor_theme -Variant $cfg.cursor_variant` (non-fatal `WARN:` on error; `DRY-RUN CURSOR` in `-DryRun`).
  8. Metrics (unless `-SkipMetrics`): idempotently write `PaddedBorderWidth`, `ScrollWidth`, `ScrollHeight` to `HKCU:\Control Panel\Desktop\WindowMetrics` only when current value differs.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_windows_theme.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windows-themes/apply-windows-theme.ps1 scripts/test_windows_theme.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(windows-themes): add zero-UAC native Windows theme applier"
```

---

### Task 5: Pipeline Integration (`chezmoi`, `switch_palette.ps1`, `bootstrap.ps1`, Docs & Live Validation)

**Files:**
- Modify: `home/run_onchange_after_sync-extra-themes.ps1.tmpl`
- Modify: `scripts/switch_palette.ps1`
- Modify: `bootstrap.ps1:500-512,669-676`
- Modify: `extras/windows-themes/README.md`
- Modify: `README.md`
- Modify: `scripts/test_palette_switcher.py`
- Modify: `scripts/test_setup_upgrades.py:198-205`
- Modify: `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\SKILL.md`, `references/wm-and-input.md`, `references/palettes.md`

**Interfaces:**
- Consumes: `extras/windows-themes/apply-windows-theme.ps1`, `extras/windows-themes/windows-theme.json`, `extras/windows-themes/Custom.theme`.
- Produces:
  - Unified `wintheme` hash/step in `home/run_onchange_after_sync-extra-themes.ps1.tmpl` obeying `DOTFILES_SKIP_WINTHEME` and `DOTFILES_WINTHEME_MANAGED`.
  - `-SkipWindowsTheme` switch + Step 8b in `scripts/switch_palette.ps1`.

- [ ] **Step 1: Write failing integration tests in `scripts/test_palette_switcher.py` and `scripts/test_windows_theme.py`**

- In `scripts/test_palette_switcher.py`:
  - Extend `test_switch_palette_dry_run_default_safe_mode_plan` to assert `DRY-RUN WINTHEME:` appears in default `-DryRun` output, and add `test_switch_palette_skip_windows_theme_flag` asserting `-SkipWindowsTheme` omits `DRY-RUN WINTHEME:` and verifying `DOTFILES_SKIP_WINTHEME` / `DOTFILES_WINTHEME_MANAGED` env var handling in `switch_palette.ps1` (**Review Focus #5**).
- In `scripts/test_windows_theme.py`:
  - Add `test_chezmoi_onchange_hook_wires_wintheme_hashes_and_env_guards` asserting `home/run_onchange_after_sync-extra-themes.ps1.tmpl` hashes all 4 files (`windows-theme.json`, `Custom.theme`, `apply-windows-theme.ps1`, `apply-bibata-cursor.ps1`) both in header comment and `$hashes["wintheme"]`, invokes `apply-windows-theme.ps1`, and checks both `DOTFILES_SKIP_WINTHEME` and `DOTFILES_WINTHEME_MANAGED`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_palette_switcher.py scripts/test_windows_theme.py -v`
Expected: FAIL on missing `DRY-RUN WINTHEME:` and missing `wintheme` hash in hook.

- [ ] **Step 3: Wire `run_onchange_after_sync-extra-themes.ps1.tmpl`, `switch_palette.ps1`, `bootstrap.ps1`, and docs**

- In `home/run_onchange_after_sync-extra-themes.ps1.tmpl`:
  - Replace `cursor` hash entry (header + `$hashes`) with `wintheme` hashing `extras/windows-themes/windows-theme.json`, `extras/windows-themes/Custom.theme`, `extras/windows-themes/apply-windows-theme.ps1`, and `extras/windows-themes/apply-bibata-cursor.ps1`.
  - Replace Step 16 (`cursor`) with Step 16 (`wintheme`):
    - If `$env:DOTFILES_SKIP_WINTHEME -eq "1"`: do not run `apply-windows-theme.ps1`; if `$env:DOTFILES_WINTHEME_MANAGED -eq "1"`, set `$state["wintheme"] = $hashes["wintheme"]`.
    - Otherwise, if `Test-ComponentChanged "wintheme"` (or active Bibata pointer missing), run `& $winThemeScript` inside `try/catch` and save `$state["wintheme"] = $hashes["wintheme"]` on success.
- In `scripts/switch_palette.ps1`:
  - Add `[switch]$SkipWindowsTheme` parameter.
  - Around Step 4 (`chezmoi apply`), save prior `$env:DOTFILES_SKIP_WINTHEME` and `$env:DOTFILES_WINTHEME_MANAGED`, set `DOTFILES_SKIP_WINTHEME = "1"` (and `DOTFILES_WINTHEME_MANAGED = "1"` when `-not $SkipWindowsTheme`), and restore both in `finally`.
  - Add Step 8b (before Step 9 Wallpaper Engine): when `-not $SkipWindowsTheme`, print `DRY-RUN WINTHEME: apply-windows-theme.ps1` in `-DryRun`, otherwise invoke `extras\windows-themes\apply-windows-theme.ps1` with `-ConfigPath` and `-ThemePath` inside `try/catch` emitting `WARN:` on failure.
- Update `scripts/test_setup_upgrades.py` line 203 to check `windows-themes\apply-windows-theme.ps1` in `run_onchange_after_sync-extra-themes.ps1.tmpl` (while still checking `extras/windows-themes/apply-bibata-cursor.ps1` hash inclusion and `bootstrap.ps1`).
- Update `bootstrap.ps1` (mention `AYU - Dark (Night) NA` / `AYU - Light NA` and `apply-windows-theme.ps1`), `extras/windows-themes/README.md`, `README.md`, and the `windows-dotfiles-setup` skill files (`SKILL.md`, `references/wm-and-input.md`, `references/palettes.md`).

- [ ] **Step 4: Run full automated test suite + `chezmoi diff` + `chezmoi apply -v`**

Run:
```powershell
python scripts/sync_palette.py --check
pytest scripts/ -v
chezmoi diff
chezmoi apply -v
```
Expected: All `pytest` tests PASS, `sync_palette.py --check` exits `0`, `chezmoi apply -v` succeeds cleanly with zero UAC prompt and zero Settings window opened.

- [ ] **Step 5: Run empirical live smoke test (Dark ↔ Light ↔ Dark)**

Run:
```powershell
# 1. Verify current preset (everforest-dark) applied to Registry + AYU NA
Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" | Select-Object AppsUseLightTheme, SystemUsesLightTheme, EnableTransparency, ColorPrevalence
Get-ItemProperty "HKCU:\Software\Microsoft\Windows\DWM" | Select-Object AccentColor, ColorizationColor, ColorPrevalence
Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager" | Select-Object DllName
Get-ItemProperty "HKCU:\Control Panel\Cursors" | Select-Object '(default)'

# 2. Switch to paper-minimal (light/solid) and verify live transition
& "C:\Users\forro\.local\share\chezmoi\scripts\switch_palette.ps1" -Preset paper-minimal -Force -SkipWallpaper
Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" | Select-Object AppsUseLightTheme, SystemUsesLightTheme, EnableTransparency
Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager" | Select-Object DllName
Get-ItemProperty "HKCU:\Control Panel\Cursors" | Select-Object '(default)'

# 3. Switch back to everforest-dark and verify restoration
& "C:\Users\forro\.local\share\chezmoi\scripts\switch_palette.ps1" -Preset everforest-dark -Force -SkipWallpaper
```
Expected:
- `everforest-dark`: `AppsUseLightTheme=0`, `SystemUsesLightTheme=0`, `EnableTransparency=1`, `DllName` ends with `AYU - Dark (Night) NA.msstyles`, `AccentColor=0xFF92C083`, cursor `Bibata-Modern-Ice Regular`.
- `paper-minimal`: `AppsUseLightTheme=1`, `SystemUsesLightTheme=1`, `EnableTransparency=0`, `DllName` ends with `AYU - Light NA.msstyles`, `AccentColor=0xFF262626`, cursor `Bibata-Modern-Classic Regular` (downloaded automatically on first use).
- Zero Settings window spawned, zero UAC prompt, `explorer.exe` PID unchanged.

- [ ] **Step 6: Final validation and commit**

Run:
```powershell
python scripts/sync_palette.py --check
pytest scripts/
git -C C:\Users\forro\.local\share\chezmoi status
git -C C:\Users\forro\.local\share\chezmoi add home/run_onchange_after_sync-extra-themes.ps1.tmpl scripts/switch_palette.ps1 bootstrap.ps1 extras/windows-themes/README.md README.md scripts/test_palette_switcher.py scripts/test_setup_upgrades.py scripts/test_windows_theme.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(windows-themes): integrate live palette-synced Hyprland Windows theme"
```
Expected: Clean working tree, all tests green.
