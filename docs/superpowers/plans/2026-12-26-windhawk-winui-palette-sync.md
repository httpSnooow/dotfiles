# Windhawk WinUI 3 / XAML + DWM Tint + Icon Redirect Palette Sync (Bloco 1 / Fase 2B) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Synchronize the 7 visual Windhawk mods (`translucent-windows`, 5 `windows-11-*-styler` XAML mods, and `icon-resource-redirect`) with `palette.yaml` so modern WinUI 3 surfaces, DWM acrylic tint, Hyprland `10px`/`1px` borders, solid light mode (`paper-minimal`), and folder icons react live on `Alt+Shift+T` without UAC and with canary crash rollback.

**Architecture:** `scripts/sync_palette.py` generates a declarative `extras/windhawk/windhawk-theme.json` target from `palette.yaml`. A one-time elevated script (`setup-palette-sync-acl.ps1`) creates a Windows Restore Point, exports a full Windhawk backup, and adds non-destructive user write ACEs strictly on the 7 whitelisted mod keys in `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>`. A zero-UAC PowerShell applier (`apply-windhawk-theme.ps1`) diffs/applies values, prunes stale indexed entries, bumps `SettingsChangeTime` to trigger `Wh_ModSettingsChanged`, and supports `-Canary` with PID + Event Log watchdog rollback; `switch_palette.ps1` and `run_onchange_after_sync-extra-themes.ps1.tmpl` orchestrate it without duplicate runs.

**Tech Stack:** Python 3 (stdlib + `pytest`), PowerShell 5.1+, Windows Registry (`Microsoft.Win32.Registry` / `RegistrySecurity`), Windhawk mod C++ schemas (`C:\ProgramData\Windhawk\ModsSource\*.wh.cpp`), `chezmoi`.

**Spec:** [2026-12-26-windhawk-winui-palette-sync-design.md](file:///C:/Users/forro/.local/share/chezmoi/docs/superpowers/specs/2026-12-26-windhawk-winui-palette-sync-design.md)

## Global Constraints

- Only these 7 mods are in scope (hardcoded whitelist): `translucent-windows`, `windows-11-file-explorer-styler`, `windows-11-settings-styler`, `windows-11-notification-center-styler`, `windows-11-start-menu-styler`, `windows-11-taskbar-styler`, `icon-resource-redirect`. Never touch `lock-screen-clock-styler`, `uxtheme-hook`, `LibraryFileName`, `Disabled`, `Include`, `Exclude`, or `ExcludeCustom`.
- `translucent-windows` color values (`BackgroundEffects.AccentBlurBehind`, `AccentBlurBehind`, `RuledPrograms[0].BackgroundEffects.AccentBlurBehind`) MUST be 8 uppercase hex chars WITHOUT `#` (`AARRGGBB`); `RenderingMod.SysColors` MUST always be `0`.
- `windows-11-start-menu-styler`: `disableNewStartMenuLayout` MUST be `REG_SZ` (`"1"`), never `REG_DWORD`; `theme` MUST be `"TintedGlass"` for `glass` and `""` for `solid`.
- `windows-11-settings-styler`: `theme` MUST be `""` across all 9 presets (never `Translucent_Settings11`).
- XAML colors (`TintColor`, `Color`, `BorderBrush`, `Fill`, `themeResourceVariables`) MUST use `#AARRGGBB` (9 chars with `#`).
- ACL setup MUST be strictly additive (`AddAccessRule`), verifying existing system ACEs (`S-1-5-18` SYSTEM, `S-1-5-32-544` Administrators, `S-1-5-32-545` Users, `S-1-1-0` Everyone, `S-1-15-2-1` ALL APPLICATION PACKAGES) remain intact before and after.
- Runtime apply MUST be zero-UAC: if a mod is missing, disabled (`Disabled == 1`), or lacks writable ACL, emit `WARN:` / `SKIP:` and exit `0` without breaking `switch_palette.ps1`.
- In batch runs, `icon-resource-redirect` MUST run last so its interactive modal (`"Resource Redirect - Windhawk"`) never blocks the other 6 mods.
- Never write any external file path inside `%USERPROFILE%` / `%LOCALAPPDATA%` for isolated system processes (`DWM-1` / AppContainer).
- All PowerShell scripts MUST be PowerShell 5.1+ compatible (no PS7-only syntax like `??` or ternary `?:`).

## Review Focus

- **Stale indexed Registry keys on shrink:** Switching from `glass` (e.g., 5 `controlStyles` or 6 `themeResourceVariables`) to `solid` (fewer entries) leaves leftover `styleConstants[k]`, `controlStyles[k].target`, `controlStyles[k].styles[j]`, or `themeResourceVariables[k]` unless explicitly pruned — pinned by Task 3's `test_apply_prunes_stale_indexed_values`.
- **Disabled or uninstalled mod in Registry:** If the user disabled one of the 7 mods (`Disabled = 1`) or hasn't installed it yet, `apply-windhawk-theme.ps1` must skip it without re-enabling it or throwing — pinned by Task 3's `test_apply_skips_disabled_and_missing_mods`.
- **Idempotency (`SettingsChangeTime` churn):** Re-applying the same palette without `-Force` must NOT bump `SettingsChangeTime` (otherwise `icon-resource-redirect` pops its modal and all 6 mods reload unnecessarily) — pinned by Task 3's `test_apply_is_idempotent_without_force`.
- **Rollback restores exact deleted/original values and bumps `SettingsChangeTime`:** When `-Canary` detects a simulated crash (e.g. via injectable watchdog failure hook), rollback must restore deleted keys, delete newly added keys, and bump `SettingsChangeTime` so Windhawk reloads the safe state — pinned by Task 3's `test_canary_rollback_restores_exact_previous_state`.
- **Unmapped custom preset fallback:** A custom `palette.yaml` without `visual.icon_theme` and with an unknown `meta.name` must still render valid `windhawk-theme.json` falling back to `Pure Dark` / `Pure Light` — pinned by Task 1's `test_windhawk_theme_unknown_preset_fallback`.

---

### Task 1: Palette SSOT Renderer (`windhawk-theme.json`) + Preset `icon_theme` Contract

**Files:**
- Modify: `scripts/palette_lib.py:290-355`
- Modify: `scripts/palette_targets.py:1255-1305`
- Modify: `home/dot_config/colors/palettes/*.yaml` (9 preset files: optional `visual.icon_theme`)
- Create: `scripts/test_windhawk_theme.py`

**Interfaces:**
- Consumes: `palette_lib.load_palette()`, `palette_lib.parse_hex()`, `palette_targets._slugify_palette_name()`, `palette_targets.Target`, `palette_targets.TARGETS`
- Produces:
  - `palette_lib._resolve_visual(...)` adding `"icon_theme": str | None`
  - `palette_targets.WINDHAWK_WHITELIST: tuple[str, ...]` (the 7 mod names in exact application order, with `icon-resource-redirect` last)
  - `palette_targets.WINDHAWK_ICON_DEFAULTS: dict[str, str]` (slug -> exact `iconTheme` string)
  - `palette_targets.render_windhawk_theme_json(_text: str, p: dict[str, Any]) -> str`
  - Registered `Target("extras/windhawk/windhawk-theme.json", render_windhawk_theme_json, create=True)` in `TARGETS`

- [ ] **Step 1: Write failing tests in `scripts/test_windhawk_theme.py`**

```python
import json
import re
from pathlib import Path
import pytest
import palette_lib as pl
import palette_targets as pt

REPO = Path(__file__).resolve().parent.parent
PALETTES_DIR = REPO / "home" / "dot_config" / "colors" / "palettes"
WH_MODS_SRC = Path(r"C:\ProgramData\Windhawk\ModsSource")

EXPECTED_MODS = (
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler",
    "icon-resource-redirect",
)

def test_windhawk_theme_target_registered_and_whitelisted():
    assert pt.WINDHAWK_WHITELIST == EXPECTED_MODS
    assert any(t.rel == "extras/windhawk/windhawk-theme.json" and t.create for t in pt.TARGETS)

@pytest.mark.parametrize("preset_path", sorted(PALETTES_DIR.glob("*.yaml")), ids=lambda p: p.stem)
def test_windhawk_theme_schema_all_presets(preset_path: Path):
    p = pl.load_palette(preset_path)
    cfg = json.loads(pt.render_windhawk_theme_json("", p))
    assert cfg["schema_version"] == 1
    assert cfg["apply_order"] == list(EXPECTED_MODS)
    assert list(cfg["mods"].keys()) == list(EXPECTED_MODS)
    assert "lock-screen-clock-styler" not in cfg["mods"]
    assert "uxtheme-hook" not in cfg["mods"]

    is_solid = p["surface_style"] == "solid"
    is_light = p["appearance"] == "light"
    bg_hex = p["base"]["background"][1:].upper()

    tw = cfg["mods"]["translucent-windows"]
    assert tw["dwords"]["RenderingMod.SysColors"] == 0
    assert tw["dwords"]["RenderingMod.ThemeBackground"] == (0 if is_solid else 1)
    assert tw["dwords"]["ImmersiveDarkTitle"] == (0 if is_light else 1)
    assert tw["strings"]["BackgroundEffects.type"] == ("none" if is_solid else "acrylicblur")
    blur_hex = tw["strings"]["BackgroundEffects.AccentBlurBehind"]
    assert re.fullmatch(r"[0-9A-F]{8}", blur_hex)
    assert blur_hex.endswith(bg_hex)
    assert tw["strings"]["AccentBlurBehind"] == blur_hex
    assert tw["strings"]["RuledPrograms[0].target"] == "yasb.exe"
    assert tw["strings"]["RuledPrograms[0].BackgroundEffects.type"] == "none"
    assert tw["dwords"]["RuledPrograms[0].RenderingMod.ThemeBackground"] == 0

    fe = cfg["mods"]["windows-11-file-explorer-styler"]
    assert fe["strings"]["theme"] == "TintedGlass"
    assert fe["strings"]["backgroundTranslucentEffect"] == ("none" if is_solid else "acrylic")
    assert any(s.startswith("CommonBgBrush=") for s in fe["styleConstants"])

    ss = cfg["mods"]["windows-11-settings-styler"]
    assert ss["strings"]["theme"] == ""
    assert len(ss["controlStyles"]) == 3
    assert any(v.startswith("SolidBackgroundFillColorBase@Dark=#FF") for v in ss["themeResourceVariables"])

    nc = cfg["mods"]["windows-11-notification-center-styler"]
    assert nc["strings"]["theme"] == "TintedGlass"
    assert "Radius=10" in nc["styleConstants"]
    assert len(nc["controlStyles"]) == 5

    sm = cfg["mods"]["windows-11-start-menu-styler"]
    assert sm["strings"]["theme"] == ("" if is_solid else "TintedGlass")
    assert sm["strings"]["disableNewStartMenuLayout"] == "1"
    assert "disableNewStartMenuLayout" not in sm.get("dwords", {})

    tb = cfg["mods"]["windows-11-taskbar-styler"]
    assert tb["strings"]["theme"] == "TintedGlass"
    assert len(tb["controlStyles"]) == 3

    ir = cfg["mods"]["icon-resource-redirect"]
    assert "|themes/icons/" in ir["strings"]["iconTheme"]

def test_windhawk_theme_unknown_preset_fallback():
    p = pl.load_palette(PALETTES_DIR / "gruvbox-dark.yaml")
    p["meta"]["name"] = "My Custom Dark Theme"
    p["visual"]["icon_theme"] = None
    cfg_dark = json.loads(pt.render_windhawk_theme_json("", p))
    assert cfg_dark["mods"]["icon-resource-redirect"]["strings"]["iconTheme"] == "Pure Dark|themes/icons/niivu/Pure%20for%20dark%20or%20dark%20side%20panel%20themes.zip"

    p["appearance"] = "light"
    cfg_light = json.loads(pt.render_windhawk_theme_json("", p))
    assert cfg_light["mods"]["icon-resource-redirect"]["strings"]["iconTheme"] == "Pure Light|themes/icons/niivu/Pure%20for%20light%20themes.zip"

@pytest.mark.skipif(not WH_MODS_SRC.is_dir(), reason="Windhawk ModsSource not installed on host")
@pytest.mark.parametrize("preset_path", sorted(PALETTES_DIR.glob("*.yaml")), ids=lambda p: p.stem)
def test_windhawk_theme_matches_installed_wh_cpp_options(preset_path: Path):
    p = pl.load_palette(preset_path)
    cfg = json.loads(pt.render_windhawk_theme_json("", p))
    for mod in (
        "windows-11-file-explorer-styler",
        "windows-11-settings-styler",
        "windows-11-notification-center-styler",
        "windows-11-start-menu-styler",
        "windows-11-taskbar-styler",
    ):
        theme_val = cfg["mods"][mod]["strings"]["theme"]
        if theme_val:
            src = (WH_MODS_SRC / f"{mod}.wh.cpp").read_text(encoding="utf-8", errors="ignore")
            assert f"- {theme_val}:" in src, f"Theme {theme_val!r} not in {mod}.wh.cpp"
        for sc in cfg["mods"][mod]["styleConstants"]:
            assert "=" in sc
            assert sc.count("<") == sc.count(">")
        for var in cfg["mods"][mod]["themeResourceVariables"]:
            assert re.match(r"^[A-Za-z0-9_]+(@(Dark|Light))?=#([0-9A-F]{8}|[0-9a-f]{8})$", var)
    ir_src = (WH_MODS_SRC / "icon-resource-redirect.wh.cpp").read_text(encoding="utf-8", errors="ignore")
    icon_val = cfg["mods"]["icon-resource-redirect"]["strings"]["iconTheme"]
    assert f"- {icon_val}:" in ir_src, f"iconTheme {icon_val!r} not in icon-resource-redirect.wh.cpp"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_windhawk_theme.py -v`
Expected: FAIL (`AttributeError: module 'palette_targets' has no attribute 'WINDHAWK_WHITELIST'`)

- [ ] **Step 3: Implement `visual.icon_theme` in `scripts/palette_lib.py` and `render_windhawk_theme_json` in `scripts/palette_targets.py`**

- In `scripts/palette_lib.py` (`_resolve_visual`): parse optional `visual.icon_theme` via `_clean_opt_str(vis.get("icon_theme"))` (returning `str | None`) and include `"icon_theme": icon_theme` in the returned dict.
- In `scripts/palette_targets.py`:
  - Define `WINDHAWK_WHITELIST` (the 7 mods with `icon-resource-redirect` last) and `WINDHAWK_ICON_DEFAULTS` matching Spec §5.1 (keyed by slug: `gruvbox-dark`, `everforest-dark`, `rose-pine-nebula`, `catppuccin-mocha`, `nord`, `tokyo-night`, `kanagawa-wave`, `coastal-meadow`, `paper-minimal`) plus fallback constants for `dark`/`light`.
  - Implement `render_windhawk_theme_json(_text: str, p: dict[str, Any]) -> str` returning deterministic 2-space JSON with `schema_version: 1`, `palette_name`, `appearance`, `surface_style`, `apply_order: list(WINDHAWK_WHITELIST)`, and `mods` containing per-mod `strings`, `dwords`, `styleConstants`, `controlStyles` (`[{"target": ..., "styles": [...]}]`), and `themeResourceVariables` matching Spec §5.2 exactly.
  - Register `Target("extras/windhawk/windhawk-theme.json", render_windhawk_theme_json, create=True)` in `TARGETS`.
- Add `icon_theme:` under `visual:` in all 9 presets in `home/dot_config/colors/palettes/*.yaml` (and in `home/dot_config/colors/palette.yaml` when synced).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_windhawk_theme.py scripts/test_palette_lib.py scripts/test_sync_palette.py -v`
Expected: PASS (all tests including `.wh.cpp` contract validation)

- [ ] **Step 5: Commit**

```bash
git add scripts/palette_lib.py scripts/palette_targets.py scripts/test_windhawk_theme.py home/dot_config/colors/palettes/
git commit -m "feat(palette): generate windhawk-theme.json for WinUI stylers, translucent-windows, and icons"
```

---

### Task 2: One-Time Elevated ACL & Backup Script (`setup-palette-sync-acl.ps1`)

**Files:**
- Create: `extras/windhawk/setup-palette-sync-acl.ps1`
- Test: `scripts/test_windhawk_theme.py` (append PowerShell tests using an isolated `HKCU:\Software\chezmoi-test-windhawk-acl` root)

**Interfaces:**
- Consumes: Whitelist of 7 mod names from Spec §2
- Produces: `extras/windhawk/setup-palette-sync-acl.ps1` with parameters:
  - `-RegistryRoot <string>` (default `HKLM:\SOFTWARE\Windhawk\Engine\Mods`, injectable for isolated `HKCU` tests)
  - `-TargetUser <string>` (default current user `DOMAIN\User`)
  - `-BackupDir <string>` (default `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups`)
  - `-CreateRestorePoint` (bool, default `$true` when targeting `HKLM`, skipped when targeting `HKCU` or `-DryRun` or `-VerifyOnly`)
  - `-SkipBackup` (switch)
  - `-VerifyOnly` (switch — read-only check returning exit `0` iff all installed whitelisted keys grant target user write + preserve required system SIDs)
  - `-DryRun` (switch)

- [ ] **Step 1: Append failing tests for `setup-palette-sync-acl.ps1` to `scripts/test_windhawk_theme.py`**

```python
import subprocess

SETUP_ACL_SCRIPT = REPO / "extras" / "windhawk" / "setup-palette-sync-acl.ps1"

def _run_pwsh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *args],
        capture_output=True, text=True, check=False,
    )

def test_setup_acl_script_dry_run_lists_only_7_whitelisted_mods():
    assert SETUP_ACL_SCRIPT.is_file()
    res = _run_pwsh(["-File", str(SETUP_ACL_SCRIPT), "-DryRun", "-SkipBackup"])
    assert res.returncode == 0, res.stderr + res.stdout
    for mod in EXPECTED_MODS:
        assert mod in res.stdout
    assert "lock-screen-clock-styler" not in res.stdout
    assert "uxtheme-hook" not in res.stdout

def test_setup_acl_additive_preserves_existing_aces_in_isolated_hkcu():
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-acl'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\translucent-windows\Settings" -Force | Out-Null
    $beforeCount = (Get-Acl "$root\translucent-windows").Access.Count
    & '__SCRIPT__' -RegistryRoot $root -SkipBackup -CreateRestorePoint:$false
    if ($LASTEXITCODE -ne 0) { throw "setup exit $LASTEXITCODE" }
    $after = (Get-Acl "$root\translucent-windows").Access
    if ($after.Count -lt $beforeCount) { throw "ACE count shrank: $beforeCount -> $($after.Count)" }
    & '__SCRIPT__' -RegistryRoot $root -VerifyOnly -SkipBackup
    exit $LASTEXITCODE
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(SETUP_ACL_SCRIPT))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_windhawk_theme.py -k setup_acl -v`
Expected: FAIL (`AssertionError: assert False` because `setup-palette-sync-acl.ps1` does not exist yet)

- [ ] **Step 3: Implement `extras/windhawk/setup-palette-sync-acl.ps1`**

- Require PowerShell 5.1+ (`#Requires -Version 5.1`).
- Hardcode the 7-mod whitelist (`translucent-windows`, `windows-11-file-explorer-styler`, `windows-11-settings-styler`, `windows-11-notification-center-styler`, `windows-11-start-menu-styler`, `windows-11-taskbar-styler`, `icon-resource-redirect`).
- When not `-DryRun` and not `-VerifyOnly` and targeting `HKLM`: verify Administrator privileges (`WindowsPrincipal.IsInRole(Administrator)`), else throw a clear message.
- When `-CreateRestorePoint` and targeting `HKLM` and not `-DryRun` and not `-VerifyOnly`: run `Checkpoint-Computer -Description "Pre-Windhawk-PaletteSync-Phase2B" -RestorePointType MODIFY_SETTINGS` inside `try/catch` (log warning if 24h cooldown or System Restore policy declines, without losing backup).
- Unless `-SkipBackup` or `-DryRun` or `-VerifyOnly`: create `$BackupDir\<yyyyMMdd-HHmmss>\`, run `reg export "HKLM\SOFTWARE\Windhawk\Engine\Mods" <dir>\mods-settings.reg /y` and copy `C:\ProgramData\Windhawk\userprofile.json` if present.
- For each whitelisted mod that exists under `$RegistryRoot`:
  - Check both `<mod>` and `<mod>\Settings`.
  - When targeting `HKLM`, require that `S-1-5-18`, `S-1-5-32-544`, `S-1-5-32-545`, `S-1-1-0`, and `S-1-15-2-1` hold `ReadKey` (or `FullControl`) before and after mutation; abort if any system ACE is missing.
  - Use strictly additive `RegistryAccessRule($targetSid, "SetValue, QueryValues, EnumerateSubKeys, CreateSubKey, Delete", "None", "None", "Allow")` via `$acl.AddAccessRule($rule)` + `Set-Acl` (never calling `SetAccessRuleProtection` or `RemoveAccessRule`).
- In `-VerifyOnly`: test that every existing whitelisted `<mod>` and `<mod>\Settings` has an explicit/inherited `Allow` rule for `$targetSid` covering `SetValue` + `Delete` (and required system SIDs intact when on `HKLM`), printing `OK:` / `FAIL:` per key and returning exit `0` or `1`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_windhawk_theme.py -k setup_acl -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add extras/windhawk/setup-palette-sync-acl.ps1 scripts/test_windhawk_theme.py
git commit -m "feat(windhawk): add one-time additive ACL, backup, and restore-point setup script"
```

---

### Task 3: Zero-UAC Applier & Canary Watchdog (`apply-windhawk-theme.ps1`)

**Files:**
- Create: `extras/windhawk/apply-windhawk-theme.ps1`
- Test: `scripts/test_windhawk_theme.py` (append hermetic `HKCU` unit tests covering diff, stale-key pruning, disabled/missing mod skip, idempotency, batch ordering, and canary rollback)

**Interfaces:**
- Consumes: `extras/windhawk/windhawk-theme.json` schema from Task 1
- Produces: `extras/windhawk/apply-windhawk-theme.ps1` with parameters:
  - `-ConfigPath <string>` (default `$PSScriptRoot\windhawk-theme.json`)
  - `-Mod <string[]>` (optional subset filter; every name must be in whitelist)
  - `-RegistryRoot <string>` (default `HKLM:\SOFTWARE\Windhawk\Engine\Mods`, injectable for hermetic `HKCU` tests)
  - `-SnapshotDir <string>` (default `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups\last-before-apply`)
  - `-DryRun` (switch)
  - `-Canary` (switch — enables PID + Event Log watchdog with automatic rollback)
  - `-WatchdogSeconds <int>` (default `3`)
  - `-Force` (switch — forces write & `SettingsChangeTime` bump even when values match)
  - `-SimulateWatchdogFailure` (switch — test-only trigger that forces the watchdog to fail after write so rollback is unit-tested hermetically)

- [ ] **Step 1: Append failing tests for `apply-windhawk-theme.ps1` to `scripts/test_windhawk_theme.py`**

Add 6 focused tests targeting an isolated `HKCU:\Software\chezmoi-test-windhawk-apply` key (cleaned in `finally`):
1. `test_apply_dry_run_orders_icon_redirect_last` — runs `-DryRun` against generated Gruvbox JSON and asserts `icon-resource-redirect` appears after the other 6 mods and rejects any unknown mod name (`-Mod lock-screen-clock-styler` exits non-zero).
2. `test_apply_writes_types_correctly_in_isolated_hkcu` — applies Gruvbox JSON to fake `HKCU` mod keys and verifies `REG_DWORD` for `RenderingMod.SysColors = 0`, `REG_SZ` for `disableNewStartMenuLayout = "1"`, `styleConstants[0]`, `controlStyles[0].target`, `controlStyles[0].styles[0]`, `themeResourceVariables[0]`, and incremented `SettingsChangeTime` DWORD.
3. `test_apply_prunes_stale_indexed_values` — applies Gruvbox (`dark/glass`, 5 `controlStyles` in notification-center, `TintedGlass` in start-menu) then applies Paper Minimal (`light/solid`) and verifies leftover `styleConstants[k]` / `controlStyles[k].*` / `themeResourceVariables[k]` beyond the new array lengths are deleted from Registry.
4. `test_apply_skips_disabled_and_missing_mods` — creates `translucent-windows` with `Disabled = 1` and omits `windows-11-taskbar-styler`; verifies exit `0`, `Disabled` stays `1`, `SettingsChangeTime` untouched, and no error thrown.
5. `test_apply_is_idempotent_without_force` — applies Gruvbox twice without `-Force`; verifies `SettingsChangeTime` is unchanged on the second run; applies a third time with `-Force` and verifies `SettingsChangeTime` increments.
6. `test_canary_rollback_restores_exact_previous_state` — seeds initial values on `windows-11-file-explorer-styler\Settings` (including an extra custom value), runs `-Canary -Mod windows-11-file-explorer-styler -WatchdogSeconds 0 -SimulateWatchdogFailure`, verifies exit `1`, original values restored verbatim, newly added keys removed, and `SettingsChangeTime` bumped again after rollback.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_windhawk_theme.py -k "apply_ or canary_" -v`
Expected: FAIL (`apply-windhawk-theme.ps1` does not exist)

- [ ] **Step 3: Implement `extras/windhawk/apply-windhawk-theme.ps1`**

- Load & validate `windhawk-theme.json` (`schema_version -eq 1`, all requested `-Mod` values inside whitelist).
- Order mods from `cfg.apply_order` so `icon-resource-redirect` is always last in batch runs.
- Helper `Build-DesiredSettingsMap($modCfg)` flattens:
  - `strings` (`REG_SZ`), `dwords` (`REG_DWORD`)
  - `styleConstants[i]` (`REG_SZ`; if empty, write `styleConstants[0] = ""` to match Windhawk's default empty-array sentinel)
  - `controlStyles[i].target` + `controlStyles[i].styles[j]` (`REG_SZ`; if empty, write `controlStyles[0].target = ""` and `controlStyles[0].styles[0] = ""`)
  - `themeResourceVariables[i]` (`REG_SZ`; if empty, write `themeResourceVariables[0] = ""`)
- Stale-key pruning rule: any existing value name matching `^(styleConstants|themeResourceVariables)\[\d+\]$` or `^controlStyles\[\d+\]\.(target|styles\[\d+\])$` that is NOT in the desired map is queued for deletion.
- Pre-write guard: open `<RegistryRoot>\<mod>` and `<RegistryRoot>\<mod>\Settings` via `[Microsoft.Win32.RegistryKey]` with writable flag `$true`; on `UnauthorizedAccessException`/`SecurityException`, emit `WARN: Windhawk ACL not configured for <mod> ...` and continue cleanly (`exit 0`). Skip if missing or `Disabled -eq 1`.
- Idempotency check: compare current value + `RegistryValueKind` against desired map AND verify stale-delete list is empty; if identical and `-not $Force`, emit `SKIP: <mod> (up to date)` and do not bump `SettingsChangeTime`.
- Pre-apply snapshot: save exact pre-change values (name, kind, value) + `SettingsChangeTime` to `$SnapshotDir\<mod>.json`.
- Write values + delete stale indexed values + bump `SettingsChangeTime = [Math]::Max([int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds(), $curChangeTime + 1)` as `DWord`.
- Canary watchdog (`-Canary`):
  - Capture `dwm.exe` PID(s), `explorer.exe` PID(s), and UTC `t0` before writing.
  - Sleep `$WatchdogSeconds`; check `$SimulateWatchdogFailure`, `dwm.exe` PID stability, `explorer.exe` PID stability (skipped only when target mod is `icon-resource-redirect`), and `Get-WinEvent -FilterHashtable @{ LogName='Application'; Id=1000; StartTime=$t0 }` for `dwm.exe|explorer.exe|SystemSettings.exe|ShellExperienceHost.exe|StartMenuExperienceHost.exe`.
  - On failure: restore every value in `\Settings` from snapshot (deleting any keys added during the failed apply), bump `SettingsChangeTime` again, emit `ROLLBACK: <mod> ...`, and exit `1`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest scripts/test_windhawk_theme.py -v`
Expected: PASS (all tests green, zero writes to `HKLM`)

- [ ] **Step 5: Commit**

```bash
git add extras/windhawk/apply-windhawk-theme.ps1 scripts/test_windhawk_theme.py
git commit -m "feat(windhawk): add zero-UAC applier with stale-key pruning and canary watchdog rollback"
```

---

### Task 4: Orchestration & Docs (`run_onchange_after`, `switch_palette.ps1`, `bootstrap.ps1`, READMEs, Skill)

**Files:**
- Modify: `home/run_onchange_after_sync-extra-themes.ps1.tmpl` (add `windhawktheme` hash + step 16b guarded by `DOTFILES_SKIP_WINDHAWK_THEME`)
- Modify: `scripts/switch_palette.ps1` (add `-SkipWindhawkTheme`, suppress `DOTFILES_SKIP_WINDHAWK_THEME` in Step 4, add Step 8c invoking `apply-windhawk-theme.ps1`)
- Modify: `extras/windhawk/README.md`
- Modify: `bootstrap.ps1`
- Modify: `README.md`
- Modify: `home/dot_gemini/config/skills/windows-dotfiles-setup/references/wm-and-input.md`
- Modify: `home/dot_gemini/config/skills/windows-dotfiles-setup/references/palettes.md`
- Test: `scripts/test_windhawk_theme.py` (append integration tests for `switch_palette.ps1 -DryRun` / `-SkipWindhawkTheme` and `run_onchange_after` hash tracking)

**Interfaces:**
- Consumes: `extras/windhawk/apply-windhawk-theme.ps1`, `extras/windhawk/windhawk-theme.json`
- Produces:
  - `switch_palette.ps1` switch `-SkipWindhawkTheme` and Step 8c (`DRY-RUN WINDHAWK: apply-windhawk-theme.ps1`)
  - `run_onchange_after_sync-extra-themes.ps1.tmpl` hash key `windhawktheme` and env guard `DOTFILES_SKIP_WINDHAWK_THEME`

- [ ] **Step 1: Append failing orchestration tests to `scripts/test_windhawk_theme.py`**

```python
SWITCH_SCRIPT = REPO / "scripts" / "switch_palette.ps1"
HOOK_TMPL = REPO / "home" / "run_onchange_after_sync-extra-themes.ps1.tmpl"

def test_switch_palette_dry_run_includes_and_skips_windhawk_theme():
    res_on = _run_pwsh(["-File", str(SWITCH_SCRIPT), "-Preset", "gruvbox-dark", "-Force", "-DryRun"])
    assert res_on.returncode == 0, res_on.stderr + res_on.stdout
    assert "DRY-RUN WINDHAWK: apply-windhawk-theme.ps1" in res_on.stdout

    res_off = _run_pwsh(["-File", str(SWITCH_SCRIPT), "-Preset", "gruvbox-dark", "-Force", "-DryRun", "-SkipWindhawkTheme"])
    assert res_off.returncode == 0, res_off.stderr + res_off.stdout
    assert "DRY-RUN WINDHAWK:" not in res_off.stdout

def test_run_onchange_tracks_windhawk_theme_hashes_and_guard():
    text = HOOK_TMPL.read_text(encoding="utf-8")
    assert "windhawktheme" in text
    assert "extras/windhawk/windhawk-theme.json" in text
    assert "extras/windhawk/apply-windhawk-theme.ps1" in text
    assert "DOTFILES_SKIP_WINDHAWK_THEME" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest scripts/test_windhawk_theme.py -k "switch_palette or run_onchange" -v`
Expected: FAIL

- [ ] **Step 3: Wire `run_onchange_after`, `switch_palette.ps1`, and update docs/skill**

- In `home/run_onchange_after_sync-extra-themes.ps1.tmpl`:
  - Add `#   windhawktheme:` SHA-256 header line + `$hashes["windhawktheme"]` tracking `extras/windhawk/windhawk-theme.json` and `extras/windhawk/apply-windhawk-theme.ps1`.
  - Add step `# 16b. Windhawk WinUI 3 / XAML + DWM Tint + Icon Redirect (zero-UAC)` guarded by `if ($env:DOTFILES_SKIP_WINDHAWK_THEME -ne "1")`, mirroring step 16 (`wintheme`) and updating `$state["windhawktheme"]` on success.
- In `scripts/switch_palette.ps1`:
  - Add `[switch]$SkipWindhawkTheme`.
  - In Step 4 (`chezmoi apply`), set/restore `$env:DOTFILES_SKIP_WINDHAWK_THEME = "1"` alongside `$env:DOTFILES_SKIP_WINTHEME = "1"`.
  - Add Step 8c right after Step 8b: if `-not $SkipWindhawkTheme`, print `DRY-RUN WINDHAWK: apply-windhawk-theme.ps1` on `-DryRun`, otherwise invoke `extras\windhawk\apply-windhawk-theme.ps1 -ConfigPath <json>` forwarding `WARN:` / errors non-fatally (exact same pattern as Step 8b).
- Update `extras/windhawk/README.md`, `bootstrap.ps1`, `README.md`, and `windows-dotfiles-setup` references (`wm-and-input.md`, `palettes.md`) with the one-time Admin `setup-palette-sync-acl.ps1` instruction and the new `windhawk-theme.json` SSOT target.

- [ ] **Step 4: Sync `gruvbox-dark` to generate `extras/windhawk/windhawk-theme.json` and run full hermetic test suite**

Run:
```powershell
python scripts/sync_palette.py
python scripts/sync_palette.py --check
pytest scripts/ -v
```
Expected: `sync_palette.py --check` exits `0` and all `pytest scripts/` tests pass.

- [ ] **Step 5: Commit**

```bash
git add extras/windhawk/windhawk-theme.json extras/windhawk/README.md home/run_onchange_after_sync-extra-themes.ps1.tmpl scripts/switch_palette.ps1 bootstrap.ps1 README.md home/dot_gemini/config/skills/windows-dotfiles-setup/references/ scripts/test_windhawk_theme.py
git commit -m "feat(windhawk): wire WinUI palette sync into switch_palette, chezmoi hook, and docs"
```

---

### Task 5: Escalated Native Canary Rollout & Live Round-Trip Verification (User-Supervised)

**Files:** None (live verification only; updates `extras/windhawk/mods-settings.reg` snapshot only if user approves final live state)

**Interfaces:**
- Consumes: `setup-palette-sync-acl.ps1`, `apply-windhawk-theme.ps1`, `switch_palette.ps1`

- [ ] **Step 1: One-time Admin setup (Restore Point + Full Backup + Additive ACL)**

Ask the user to run in an **elevated PowerShell (Admin)** and confirm completion:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-palette-sync-acl.ps1"
```
Then verify read-only (non-elevated):
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-palette-sync-acl.ps1" -VerifyOnly
```
Expected: Exit `0`, all 7 whitelisted mods report `OK:` with all system ACEs intact.

- [ ] **Step 2: Canary rollout 1 mod at a time in ascending risk order**

Run each command individually (non-elevated) and check exit code `0` + 0 Event ID `1000` errors before advancing to the next mod:
1. `apply-windhawk-theme.ps1 -Canary -Mod windows-11-settings-styler` (visually verify `Win+I`)
2. `apply-windhawk-theme.ps1 -Canary -Mod windows-11-notification-center-styler` (visually verify `Win+N` / `Win+A`)
3. `apply-windhawk-theme.ps1 -Canary -Mod windows-11-start-menu-styler` (visually verify `Win`)
4. `apply-windhawk-theme.ps1 -Canary -Mod windows-11-taskbar-styler`
5. `apply-windhawk-theme.ps1 -Canary -Mod windows-11-file-explorer-styler` (visually verify Explorer)
6. `apply-windhawk-theme.ps1 -Canary -Mod translucent-windows` (highest-reach mod last — verify `dwm.exe` PID intact & windows legible)
7. `apply-windhawk-theme.ps1 -Canary -Mod icon-resource-redirect` (user decides Sim/Não on modal)

- [ ] **Step 3: Live `chezmoi apply` + full round-trip palette test**

Run:
```powershell
chezmoi apply -v --no-tty
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/switch_palette.ps1 -Preset paper-minimal -Force -SkipWallpaper
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/switch_palette.ps1 -Preset gruvbox-dark -Force -SkipWallpaper
```
Verify:
- `dwm.exe` PID unchanged; 0 `Application Error` ID `1000` events in `Get-WinEvent`.
- In `paper-minimal`: Settings, Explorer, Start Menu, and Notification Center switch to solid white with zero gray acrylic residue.
- Back in `gruvbox-dark`: Explorer, Settings, Notification Center, Start Menu, Taskbar, and `translucent-windows` tint switch cleanly to warm `#1d2021`/`#282828` Gruvbox surfaces with `#fe8019` accent and `10px`/`1px` Hyprland borders.
