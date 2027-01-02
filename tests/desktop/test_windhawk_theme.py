"""Hermetic tests for Windhawk WinUI 3 / XAML + DWM tint + icon redirect palette sync."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

import palette_lib as pl
import palette_targets as pt

REPO = Path(__file__).resolve().parents[2]
PALETTES_DIR = REPO / "home" / "dot_config" / "colors" / "palettes"
WH_MODS_SRC = Path(r"C:\ProgramData\Windhawk\ModsSource")
SETUP_ACL_SCRIPT = REPO / "extras" / "windhawk" / "setup-palette-sync-acl.ps1"


def _run_pwsh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *args],
        capture_output=True,
        text=True,
        check=False,
    )

EXPECTED_MODS = (
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler",
    "taskbar-elastic-pill",
    "winui-context-menu-animation",
    "alt-tab-flip-3d",
    "modern-run-dialog-ui",
    "mond-desktop-clock",
    "icon-resource-redirect",
)


def test_windhawk_theme_target_registered_and_whitelisted():
    assert pt.WINDHAWK_WHITELIST == EXPECTED_MODS
    assert any(t.rel == "extras/windhawk/windhawk-theme.json" and t.create for t in pt.TARGETS)


@pytest.mark.parametrize("preset_path", sorted(PALETTES_DIR.glob("*.yaml")), ids=lambda p: p.stem)
def test_windhawk_theme_schema_all_presets(preset_path: Path):
    p = pl.load_palette(preset_path)
    cfg = json.loads(pt.render_windhawk_theme_json("", p, corner_style="rounded"))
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
    assert fe["strings"]["theme"] == ("TintedGlass" if is_solid else "Translucent Explorer11")
    assert fe["strings"]["backgroundTranslucentEffect"] == "none"
    assert fe["dwords"]["explorerFrameContainerHeight"] == 87
    assert any(s.startswith("CommonBgBrush=") for s in fe["styleConstants"])
    assert fe["controlStyles"][0]["styles"] == ["Visibility=Collapsed"]
    assert len(fe["controlStyles"]) == 3

    ss = cfg["mods"]["windows-11-settings-styler"]
    assert ss["strings"]["theme"] == ""
    assert len(ss["controlStyles"]) == 3
    assert any(v == f"SolidBackgroundFillColorBase=#FF{bg_hex}" for v in ss["themeResourceVariables"])
    assert fe["strings"]["backgroundTranslucentEffectRegion"] == ""
    for mod in (
        "windows-11-file-explorer-styler",
        "windows-11-settings-styler",
        "windows-11-notification-center-styler",
        "windows-11-start-menu-styler",
        "windows-11-taskbar-styler",
    ):
        assert "ContentControlThemeFontFamily=Inter, Segoe Fluent Icons" in cfg["mods"][mod]["themeResourceVariables"]
        assert "TextControlThemeFontFamily=Inter, Segoe Fluent Icons" in cfg["mods"][mod]["themeResourceVariables"]
        for var in cfg["mods"][mod]["themeResourceVariables"]:
            assert "@Dark" not in var and "@Light" not in var, f"Built-in themeResourceVariable must not use @Dark/@Light: {var}"

    nc = cfg["mods"]["windows-11-notification-center-styler"]
    assert nc["strings"]["theme"] == "TintedGlass"
    assert "Radius=10" in nc["styleConstants"]
    assert len(nc["controlStyles"]) == 5

    sm = cfg["mods"]["windows-11-start-menu-styler"]
    assert sm["strings"]["theme"] == ("" if is_solid else "TintedGlass")
    assert sm["strings"]["disableNewStartMenuLayout"] == "1"
    assert "disableNewStartMenuLayout" not in sm.get("dwords", {})

    tb = cfg["mods"]["windows-11-taskbar-styler"]
    assert tb["strings"]["theme"] == "WindowGlass"
    assert any(s.startswith("Background=") for s in tb["styleConstants"])
    assert any(s.startswith("BorderBrush=") for s in tb["styleConstants"])
    assert "CornerRadius=12" in tb["styleConstants"]
    assert "ElementCornerRadius=8" in tb["styleConstants"]

    ep = cfg["mods"]["taskbar-elastic-pill"]
    assert ep["strings"]["Pill.PillRadius"] == "2"

    cm = cfg["mods"]["winui-context-menu-animation"]
    assert cm["dwords"]["cornerRadius.enabled"] == 1
    assert cm["dwords"]["cornerRadius.radius"] == 8
    assert cm["dwords"]["cornerRadius.smallRadius"] == 4

    at = cfg["mods"]["alt-tab-flip-3d"]
    assert at["strings"]["background"] == ("wallpaper" if is_solid else "blur")
    assert at["dwords"]["blurAmount"] == (0 if is_solid else 18)
    assert at["dwords"]["dimOpacity"] == (12 if is_light else 25)

    rd = cfg["mods"]["modern-run-dialog-ui"]
    assert rd["strings"]["appearanceGroup.themePreset"] == ("fluent_solid" if is_solid else "windows_blur")
    assert rd["strings"]["appearanceGroup.colorMode"] == ("light" if is_light else "dark")
    assert rd["strings"]["appearanceGroup.customBgColor"] == f"#{bg_hex}"
    assert rd["strings"]["appearanceGroup.innerCornerRadius"] == "6"
    assert rd["dwords"]["appearanceGroup.customCornerRadius"] == 10
    assert rd["strings"]["layoutGroup.dialogPosition"] == "center"
    assert rd["dwords"]["historyBehaviorGroup.ctrlEnterSwitchesPrivileges"] == 1

    mc = cfg["mods"]["mond-desktop-clock"]
    assert mc["strings"]["dayCustomFontFamily"] == "Inter"
    assert mc["strings"]["timeCustomFontFamily"] == "Inter"
    assert mc["strings"]["dayTextColor"] == f"#{p['base']['text'][1:].upper()}"
    assert mc["strings"]["dayShadowOffset"] == ("0" if is_solid else "2")
    assert mc["dwords"]["timeFormat24"] == 1

    ir = cfg["mods"]["icon-resource-redirect"]
    assert "|themes/icons/" in ir["strings"]["iconTheme"]


def test_windhawk_theme_unknown_preset_fallback():
    p = pl.load_palette(PALETTES_DIR / "gruvbox-dark.yaml")
    p["meta"]["name"] = "My Custom Dark Theme"
    p["visual"]["icon_theme"] = None
    cfg_dark = json.loads(pt.render_windhawk_theme_json("", p))
    assert (
        cfg_dark["mods"]["icon-resource-redirect"]["strings"]["iconTheme"]
        == "Pure Dark|themes/icons/niivu/Pure%20for%20dark%20or%20dark%20side%20panel%20themes.zip"
    )

    p["appearance"] = "light"
    cfg_light = json.loads(pt.render_windhawk_theme_json("", p))
    assert (
        cfg_light["mods"]["icon-resource-redirect"]["strings"]["iconTheme"]
        == "Pure Light|themes/icons/niivu/Pure%20for%20light%20themes.zip"
    )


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
            assert (
                re.match(r"^[A-Za-z0-9_]+=#([0-9A-F]{8}|[0-9a-f]{8})$", var)
                or var in (
                    "ContentControlThemeFontFamily=Inter, Segoe Fluent Icons",
                    "TextControlThemeFontFamily=Inter, Segoe Fluent Icons",
                )
            ), f"Unexpected themeResourceVariable: {var}"
    ir_src = (WH_MODS_SRC / "icon-resource-redirect.wh.cpp").read_text(encoding="utf-8", errors="ignore")
    icon_val = cfg["mods"]["icon-resource-redirect"]["strings"]["iconTheme"]
    assert f"- {icon_val}:" in ir_src, f"iconTheme {icon_val!r} not in icon-resource-redirect.wh.cpp"


def test_setup_acl_script_dry_run_lists_only_7_whitelisted_mods():
    assert SETUP_ACL_SCRIPT.is_file()
    res = _run_pwsh(["-File", str(SETUP_ACL_SCRIPT), "-DryRun", "-SkipBackup"])
    assert res.returncode == 0, res.stderr + res.stdout
    for mod in EXPECTED_MODS:
        assert mod in res.stdout
    assert "lock-screen-clock-styler" not in res.stdout
    assert "uxtheme-hook" not in res.stdout


def test_setup_acl_additive_preserves_existing_aces_in_isolated_hkcu():
    assert SETUP_ACL_SCRIPT.is_file()
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-acl'
$sub = 'Software\chezmoi-test-windhawk-acl\translucent-windows'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\translucent-windows\Settings" -Force | Out-Null
    $k1 = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $false)
    $beforeCount = $k1.GetAccessControl().GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]).Count
    $k1.Close()
    & '__SCRIPT__' -RegistryRoot $root -SkipBackup -CreateRestorePoint:$false
    if ($LASTEXITCODE -ne 0) { throw "setup exit $LASTEXITCODE" }
    $k2 = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $false)
    $afterCount = $k2.GetAccessControl().GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]).Count
    $k2.Close()
    if ($afterCount -lt $beforeCount) { throw "ACE count shrank: $beforeCount -> $afterCount" }
    & '__SCRIPT__' -RegistryRoot $root -VerifyOnly -SkipBackup
    exit $LASTEXITCODE
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(SETUP_ACL_SCRIPT))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


APPLY_SCRIPT = REPO / "extras" / "windhawk" / "apply-windhawk-theme.ps1"


def _write_preset_windhawk_json(tmp_path: Path, preset_name: str) -> Path:
    p = pl.load_palette(PALETTES_DIR / f"{preset_name}.yaml")
    out = tmp_path / f"windhawk-{preset_name}.json"
    out.write_text(pt.render_windhawk_theme_json("", p), encoding="utf-8")
    return out


def test_apply_dry_run_orders_icon_redirect_last_and_rejects_unknown(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    res = _run_pwsh(["-File", str(APPLY_SCRIPT), "-ConfigPath", str(cfg_path), "-DryRun"])
    assert res.returncode == 0, res.stderr + res.stdout
    positions = [res.stdout.index(m) for m in EXPECTED_MODS]
    assert positions == sorted(positions), res.stdout

    bad = _run_pwsh(
        ["-File", str(APPLY_SCRIPT), "-ConfigPath", str(cfg_path), "-Mod", "lock-screen-clock-styler", "-DryRun"]
    )
    assert bad.returncode != 0


def test_apply_writes_types_correctly_in_isolated_hkcu(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-types'
$subRoot = 'Software\chezmoi-test-windhawk-types'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    foreach ($m in @('translucent-windows','windows-11-file-explorer-styler','windows-11-settings-styler','windows-11-notification-center-styler','windows-11-start-menu-styler','windows-11-taskbar-styler','taskbar-elastic-pill','winui-context-menu-animation','alt-tab-flip-3d','modern-run-dialog-ui','mond-desktop-clock','icon-resource-redirect')) {
        New-Item "$root\$m\Settings" -Force | Out-Null
        Set-ItemProperty "$root\$m" -Name Disabled -Value 0 -Type DWord
        Set-ItemProperty "$root\$m" -Name SettingsChangeTime -Value 100 -Type DWord
    }
    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__'
    if ($LASTEXITCODE -ne 0) { throw "apply exit $LASTEXITCODE" }

    $tw = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\translucent-windows\Settings", $false)
    if ($tw.GetValueKind('RenderingMod.SysColors') -ne [Microsoft.Win32.RegistryValueKind]::DWord) { throw "SysColors not DWord" }
    if ($tw.GetValue('RenderingMod.SysColors') -ne 0) { throw "SysColors != 0" }
    if ($tw.GetValue('RuledPrograms[0].target') -ne 'yasb.exe') { throw "RuledPrograms target != yasb.exe" }
    $tw.Close()

    $sm = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\windows-11-start-menu-styler\Settings", $false)
    if ($sm.GetValueKind('disableNewStartMenuLayout') -ne [Microsoft.Win32.RegistryValueKind]::String) { throw "disableNewStartMenuLayout not String" }
    if ($sm.GetValue('disableNewStartMenuLayout') -ne '1') { throw "disableNewStartMenuLayout != '1'" }
    $sm.Close()

    $fe = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\windows-11-file-explorer-styler\Settings", $false)
    if ($fe.GetValue('styleConstants[0]') -notlike 'CommonBgBrush=*1D2021*') { throw "missing CommonBgBrush" }
    if ($fe.GetValue('explorerFrameContainerHeight') -ne 87) { throw "missing explorerFrameContainerHeight=87" }
    if ($fe.GetValue('controlStyles[0].target') -notlike '*CommandBarControl*') { throw "missing controlStyles[0].target" }
    if ($fe.GetValue('themeResourceVariables[0]') -notlike 'SolidBackgroundFillColorBase=#FF1D2021') { throw "missing themeResourceVariables[0]" }
    $fe.Close()

    $tb = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\windows-11-taskbar-styler\Settings", $false)
    if ($tb.GetValue('theme') -ne 'WindowGlass') { throw "taskbar theme != WindowGlass" }
    if ($tb.GetValue('styleConstants[0]') -notlike 'Background=*1D2021*') { throw "taskbar missing palette Background" }
    if ($tb.GetValue('styleConstants[2]') -ne 'CornerRadius=12') { throw "taskbar missing CornerRadius=12" }
    $tb.Close()

    $ep = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\taskbar-elastic-pill\Settings", $false)
    if ($ep.GetValue('Pill.PillRadius') -ne '2') { throw "elastic-pill PillRadius != '2'" }
    $ep.Close()

    $cm = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\winui-context-menu-animation\Settings", $false)
    if ($cm.GetValue('cornerRadius.radius') -ne 8) { throw "context-menu cornerRadius.radius != 8" }
    $cm.Close()

    $at = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\alt-tab-flip-3d\Settings", $false)
    if ($at.GetValue('background') -ne 'blur') { throw "alt-tab background != blur" }
    if ($at.GetValue('blurAmount') -ne 18) { throw "alt-tab blurAmount != 18" }
    if ($at.GetValue('dimOpacity') -ne 25) { throw "alt-tab dimOpacity != 25" }
    $at.Close()

    $rd = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\modern-run-dialog-ui\Settings", $false)
    if ($rd.GetValue('appearanceGroup.customBgColor') -ne '#1D2021') { throw "run-dialog customBgColor != #1D2021" }
    if ($rd.GetValue('appearanceGroup.customCornerRadius') -ne 10) { throw "run-dialog customCornerRadius != 10" }
    if ($rd.GetValue('appearanceGroup.innerCornerRadius') -ne '6') { throw "run-dialog innerCornerRadius != 6" }
    $rd.Close()

    $feMod = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\windows-11-file-explorer-styler", $false)
    if ([int64]$feMod.GetValue('SettingsChangeTime') -le 100) { throw "SettingsChangeTime not incremented" }
    $feMod.Close()
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__CFG__", str(cfg_path)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_apply_prunes_stale_indexed_values(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    gruv = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    paper = _write_preset_windhawk_json(tmp_path, "paper-minimal")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-prune'
$subRoot = 'Software\chezmoi-test-windhawk-prune'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\windows-11-start-menu-styler\Settings" -Force | Out-Null
    Set-ItemProperty "$root\windows-11-start-menu-styler" -Name Disabled -Value 0 -Type DWord
    Set-ItemProperty "$root\windows-11-start-menu-styler\Settings" -Name 'styleConstants[5]' -Value 'Stale=1' -Type String
    Set-ItemProperty "$root\windows-11-start-menu-styler\Settings" -Name 'controlStyles[4].target' -Value 'StaleGrid' -Type String
    Set-ItemProperty "$root\windows-11-start-menu-styler\Settings" -Name 'controlStyles[4].styles[0]' -Value 'Opacity=0' -Type String
    Set-ItemProperty "$root\windows-11-start-menu-styler\Settings" -Name 'themeResourceVariables[9]' -Value 'Stale=#FF000000' -Type String

    & '__SCRIPT__' -ConfigPath '__GRUV__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-start-menu-styler
    if ($LASTEXITCODE -ne 0) { throw "gruv apply failed" }
    & '__SCRIPT__' -ConfigPath '__PAPER__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-start-menu-styler
    if ($LASTEXITCODE -ne 0) { throw "paper apply failed" }

    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$subRoot\windows-11-start-menu-styler\Settings", $false)
    $names = $k.GetValueNames()
    $k.Close()
    foreach ($stale in @('styleConstants[5]','controlStyles[4].target','controlStyles[4].styles[0]','themeResourceVariables[9]')) {
        if ($names -contains $stale) { throw "Stale key not pruned: $stale" }
    }
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__GRUV__", str(gruv)).replace("__PAPER__", str(paper)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_apply_skips_disabled_and_missing_mods(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-skip'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\translucent-windows\Settings" -Force | Out-Null
    Set-ItemProperty "$root\translucent-windows" -Name Disabled -Value 1 -Type DWord
    Set-ItemProperty "$root\translucent-windows" -Name SettingsChangeTime -Value 555 -Type DWord
    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__'
    if ($LASTEXITCODE -ne 0) { throw "apply exit $LASTEXITCODE" }
    $p = Get-ItemProperty "$root\translucent-windows"
    if ($p.Disabled -ne 1) { throw "Disabled changed!" }
    if ($p.SettingsChangeTime -ne 555) { throw "SettingsChangeTime changed for disabled mod!" }
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__CFG__", str(cfg_path)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_apply_is_idempotent_without_force(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-idem'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\windows-11-notification-center-styler\Settings" -Force | Out-Null
    Set-ItemProperty "$root\windows-11-notification-center-styler" -Name Disabled -Value 0 -Type DWord
    Set-ItemProperty "$root\windows-11-notification-center-styler" -Name SettingsChangeTime -Value 100 -Type DWord

    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-notification-center-styler
    $t1 = (Get-ItemProperty "$root\windows-11-notification-center-styler").SettingsChangeTime
    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-notification-center-styler
    $t2 = (Get-ItemProperty "$root\windows-11-notification-center-styler").SettingsChangeTime
    if ($t2 -ne $t1) { throw "Second apply bumped SettingsChangeTime: $t1 -> $t2" }
    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-notification-center-styler -Force
    $t3 = (Get-ItemProperty "$root\windows-11-notification-center-styler").SettingsChangeTime
    if ($t3 -le $t2) { throw "Forced apply did not bump SettingsChangeTime: $t2 -> $t3" }
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__CFG__", str(cfg_path)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_canary_rollback_restores_exact_previous_state(tmp_path: Path):
    assert APPLY_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-rollback'
$sub = 'Software\chezmoi-test-windhawk-rollback\windows-11-file-explorer-styler'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\windows-11-file-explorer-styler\Settings" -Force | Out-Null
    Set-ItemProperty "$root\windows-11-file-explorer-styler" -Name Disabled -Value 0 -Type DWord
    Set-ItemProperty "$root\windows-11-file-explorer-styler" -Name SettingsChangeTime -Value 200 -Type DWord
    Set-ItemProperty "$root\windows-11-file-explorer-styler\Settings" -Name theme -Value 'Translucent Explorer11' -Type String
    Set-ItemProperty "$root\windows-11-file-explorer-styler\Settings" -Name 'styleConstants[0]' -Value 'Orig=1' -Type String
    Set-ItemProperty "$root\windows-11-file-explorer-styler\Settings" -Name 'explorerFrameContainerHeight' -Value 0 -Type DWord

    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-file-explorer-styler -Canary -WatchdogSeconds 0 -SimulateWatchdogFailure
    if ($LASTEXITCODE -eq 0) { throw "Canary failure unexpectedly exited 0" }

    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$sub\Settings", $false)
    if ($k.GetValue('theme') -ne 'Translucent Explorer11') { throw "theme not restored: $($k.GetValue('theme'))" }
    if ($k.GetValue('styleConstants[0]') -ne 'Orig=1') { throw "styleConstants[0] not restored" }
    if ($k.GetValue('explorerFrameContainerHeight') -ne 0) { throw "dword not restored" }
    if ($k.GetValueNames() -contains 'controlStyles[0].target') { throw "new key not removed on rollback" }
    $k.Close()

    $m = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $false)
    if ([int64]$m.GetValue('SettingsChangeTime') -le 200) { throw "SettingsChangeTime not bumped on rollback" }
    $m.Close()
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__CFG__", str(cfg_path)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


SWITCH_SCRIPT = REPO / "scripts" / "switch_palette.ps1"
HOOK_TMPL = REPO / "home" / ".chezmoiscripts" / "run_onchange_after_30_sync-os-themes.ps1.tmpl"


def test_switch_palette_dry_run_includes_and_skips_windhawk_theme():
    res_on = _run_pwsh(["-File", str(SWITCH_SCRIPT), "-Preset", "gruvbox-dark", "-Force", "-DryRun"])
    assert res_on.returncode == 0, res_on.stderr + res_on.stdout
    assert "DRY-RUN WINDHAWK: apply-windhawk-theme.ps1" in res_on.stdout

    res_off = _run_pwsh(
        ["-File", str(SWITCH_SCRIPT), "-Preset", "gruvbox-dark", "-Force", "-DryRun", "-SkipWindhawkTheme"]
    )
    assert res_off.returncode == 0, res_off.stderr + res_off.stdout
    assert "DRY-RUN WINDHAWK:" not in res_off.stdout


def test_run_onchange_tracks_windhawk_theme_hashes_and_guard():
    text = HOOK_TMPL.read_text(encoding="utf-8")
    assert "windhawktheme" in text
    assert "extras/windhawk/windhawk-theme.json" in text
    assert "extras/windhawk/apply-windhawk-theme.ps1" in text
    assert "DOTFILES_SKIP_WINDHAWK_THEME" in text
    assert "windhawkexcl" in text
    assert "extras/windhawk/apply-performance-exclusions.ps1" in text
    assert "DOTFILES_SKIP_WINDHAWK_EXCL" in text


def test_setup_acl_does_not_grant_key_delete_and_checks_restricted_packages():
    text = SETUP_ACL_SCRIPT.read_text(encoding="utf-8")
    assert "S-1-15-2-2" in text
    assert "RegistryRights]::Delete" not in text


def test_canary_rollback_handles_bit31_negative_dword_and_multi_mod_batch(tmp_path: Path):
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")
    snap_dir = tmp_path / "snaps"
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-dword31'
$sub = 'Software\chezmoi-test-windhawk-dword31'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    foreach ($m in @('windows-11-settings-styler', 'windows-11-file-explorer-styler')) {
        New-Item "$root\$m\Settings" -Force | Out-Null
        Set-ItemProperty "$root\$m" -Name Disabled -Value 0 -Type DWord
        Set-ItemProperty "$root\$m" -Name SettingsChangeTime -Value ([int]-2147483640) -Type DWord
        Set-ItemProperty "$root\$m\Settings" -Name theme -Value 'OrigTheme' -Type String
        Set-ItemProperty "$root\$m\Settings" -Name 'bit31Flag' -Value ([int]-2147483647) -Type DWord
    }

    & '__SCRIPT__' -ConfigPath '__CFG__' -RegistryRoot $root -SnapshotDir '__SNAP__' -Mod windows-11-settings-styler,windows-11-file-explorer-styler -Canary -WatchdogSeconds 0 -SimulateWatchdogFailure
    if ($LASTEXITCODE -eq 0) { throw "Expected failure exit code" }

    foreach ($m in @('windows-11-settings-styler', 'windows-11-file-explorer-styler')) {
        $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$sub\$m\Settings", $false)
        if ($k.GetValue('theme') -ne 'OrigTheme') { throw "$m theme not restored" }
        if ([int]$k.GetValue('bit31Flag') -ne -2147483647) { throw "$m bit31Flag not restored" }
        $k.Close()
    }
    exit 0
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(APPLY_SCRIPT)).replace("__CFG__", str(cfg_path)).replace("__SNAP__", str(snap_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_run_onchange_only_marks_windhawktheme_synced_on_clean_apply():
    text = HOOK_TMPL.read_text(encoding="utf-8")
    assert "DOTFILES_WINDHAWK_THEME_MANAGED" in text
    assert "Windhawk ACL not configured" in text


def test_setup_acl_canonicalizes_non_canonical_dacl_preserving_all_aces():
    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-noncanon'
$sub = 'Software\chezmoi-test-windhawk-noncanon\translucent-windows'
$capSid = 'S-1-15-3-1024-1065365936-1281604716-3511738428-1654721687-432734479-3232135806-4053264122-3456934681'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item "$root\translucent-windows\Settings" -Force | Out-Null
    $openRights = [System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions
    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree, $openRights)
    $sd = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $raw = New-Object System.Security.AccessControl.RawSecurityDescriptor($sd.GetSecurityDescriptorBinaryForm(), 0)
    # Build a persisted non-canonical DACL: Explicit Allow followed by Explicit Deny (Windows preserves explicit order)
    $capAce = New-Object System.Security.AccessControl.CommonAce(
        [System.Security.AccessControl.AceFlags]::ContainerInherit,
        [System.Security.AccessControl.AceQualifier]::AccessAllowed,
        0x00020019,
        (New-Object System.Security.Principal.SecurityIdentifier($capSid)),
        $false,
        $null
    )
    $denyAce = New-Object System.Security.AccessControl.CommonAce(
        [System.Security.AccessControl.AceFlags]::None,
        [System.Security.AccessControl.AceQualifier]::AccessDenied,
        0x00020019,
        (New-Object System.Security.Principal.SecurityIdentifier('S-1-5-7')),
        $false,
        $null
    )
    $raw.DiscretionaryAcl.InsertAce($raw.DiscretionaryAcl.Count, $capAce)
    $raw.DiscretionaryAcl.InsertAce($raw.DiscretionaryAcl.Count, $denyAce)
    $bytes = New-Object byte[] $raw.BinaryLength
    $raw.GetBinaryForm($bytes, 0)
    $newSd = New-Object System.Security.AccessControl.RegistrySecurity
    $newSd.SetSecurityDescriptorBinaryForm($bytes, [System.Security.AccessControl.AccessControlSections]::Access)
    if ($newSd.AreAccessRulesCanonical) { throw "Test setup failed: DACL is unexpectedly canonical" }
    $k.SetAccessControl($newSd)
    $k.Close()

    $kCheck = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $false)
    $sdCheck = $kCheck.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $kCheck.Close()
    if ($sdCheck.AreAccessRulesCanonical) { throw "Test setup failed: persisted DACL became canonical" }

    & '__SCRIPT__' -RegistryRoot $root -SkipBackup -CreateRestorePoint:$false
    if ($LASTEXITCODE -ne 0) { throw "setup exit $LASTEXITCODE" }

    $k2 = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $false)
    $sd2 = $k2.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $sids = @($sd2.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]) | ForEach-Object { $_.IdentityReference.Value })
    $k2.Close()
    if (-not $sd2.AreAccessRulesCanonical) { throw "DACL still not canonical after setup" }
    if ($sids -notcontains $capSid) { throw "Lost capability SID $capSid after canonicalization!" }

    & '__SCRIPT__' -RegistryRoot $root -VerifyOnly -SkipBackup
    exit $LASTEXITCODE
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(SETUP_ACL_SCRIPT))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


HYPRLAND_PROFILE_SCRIPT = REPO / "extras" / "windhawk" / "apply-hyprland-mod-profile.ps1"


def test_hyprland_mod_profile_disables_only_3_macos_mods_and_keeps_alttab():
    assert HYPRLAND_PROFILE_SCRIPT.is_file()
    res = _run_pwsh(["-File", str(HYPRLAND_PROFILE_SCRIPT), "-DryRun", "-SkipBackup"])
    assert res.returncode == 0, res.stderr + res.stdout
    for disabled_mod in ("volu-macos-volume-hud", "macos-minimize-animation", "taskbar-dock-animation-plus"):
        assert disabled_mod in res.stdout
    for kept_mod in ("alt-tab-flip-3d", "windows-11-taskbar-styler", "uxtheme-hook", "lock-screen-clock-styler"):
        assert f"DISABLE: {kept_mod}" not in res.stdout

    probe = r"""
$root = 'HKCU:\Software\chezmoi-test-windhawk-hyprprofile'
Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
try {
    foreach ($m in @('volu-macos-volume-hud','macos-minimize-animation','taskbar-dock-animation-plus','alt-tab-flip-3d')) {
        New-Item "$root\$m" -Force | Out-Null
        Set-ItemProperty "$root\$m" -Name Disabled -Value 0 -Type DWord
    }
    & '__SCRIPT__' -RegistryRoot $root -SkipBackup
    if ($LASTEXITCODE -ne 0) { throw "profile exit $LASTEXITCODE" }
    foreach ($m in @('volu-macos-volume-hud','macos-minimize-animation','taskbar-dock-animation-plus')) {
        if ((Get-ItemProperty "$root\$m").Disabled -ne 1) { throw "$m not disabled!" }
    }
    if ((Get-ItemProperty "$root\alt-tab-flip-3d").Disabled -ne 0) { throw "alt-tab-flip-3d was unexpectedly disabled!" }
    & '__SCRIPT__' -RegistryRoot $root -VerifyOnly -SkipBackup
    exit $LASTEXITCODE
} finally {
    Remove-Item $root -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(HYPRLAND_PROFILE_SCRIPT))
    res2 = _run_pwsh(["-Command", probe])
    assert res2.returncode == 0, res2.stderr + res2.stdout


APPROVER_SCRIPT = REPO / "extras" / "windhawk" / "approve-windhawk-prompts.ps1"


def test_apply_dry_run_reports_prompt_approver_and_tracks_hash(tmp_path: Path):
    assert APPROVER_SCRIPT.is_file()
    cfg_path = _write_preset_windhawk_json(tmp_path, "gruvbox-dark")

    res_on = _run_pwsh(["-File", str(APPLY_SCRIPT), "-ConfigPath", str(cfg_path), "-DryRun"])
    assert res_on.returncode == 0, res_on.stderr + res_on.stdout
    assert "DRY-RUN PROMPTS: approve-windhawk-prompts.ps1" in res_on.stdout

    res_off = _run_pwsh(
        ["-File", str(APPLY_SCRIPT), "-ConfigPath", str(cfg_path), "-DryRun", "-NoAutoApprovePrompts"]
    )
    assert res_off.returncode == 0, res_off.stderr + res_off.stdout
    assert "DRY-RUN PROMPTS:" not in res_off.stdout

    hook_text = HOOK_TMPL.read_text(encoding="utf-8")
    assert "extras/windhawk/approve-windhawk-prompts.ps1" in hook_text


def test_approve_prompts_clicks_yes_on_real_taskdialog(tmp_path: Path):
    assert APPROVER_SCRIPT.is_file()
    state_dir = tmp_path / "state"
    probe = r"""
$code = @"
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

public static class WhTaskDialogTestHost {
    [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
    struct ACTCTX {
        public int cbSize;
        public uint dwFlags;
        public string lpSource;
        public ushort wProcessorArchitecture;
        public ushort wLangId;
        public string lpAssemblyDirectory;
        public string lpResourceName;
        public string lpApplicationName;
        public IntPtr hModule;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CreateActCtx(ref ACTCTX pActCtx);
    [DllImport("kernel32.dll")] static extern bool ActivateActCtx(IntPtr hActCtx, out IntPtr lpCookie);
    [DllImport("kernel32.dll")] static extern bool DeactivateActCtx(uint dwFlags, IntPtr ulCookie);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern IntPtr LoadLibrary(string name);
    [DllImport("kernel32.dll", CharSet=CharSet.Ansi)] static extern IntPtr GetProcAddress(IntPtr hMod, string proc);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

    delegate int TaskDialogDelegate(IntPtr hwndOwner, IntPtr hInstance,
        [MarshalAs(UnmanagedType.LPWStr)] string pszWindowTitle,
        [MarshalAs(UnmanagedType.LPWStr)] string pszMainInstruction,
        [MarshalAs(UnmanagedType.LPWStr)] string pszContent,
        int dwCommonButtons, IntPtr pszIcon, out int pnButton);

    public static int Result = -1;
    private static Thread _t;
    private static string _manifest;

    public static void Start(string title) {
        _manifest = Path.Combine(Path.GetTempPath(), "wh_td_test_" + Guid.NewGuid().ToString("N") + ".manifest");
        File.WriteAllText(_manifest, "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><assembly xmlns=\"urn:schemas-microsoft-com:asm.v1\" manifestVersion=\"1.0\"><dependency><dependentAssembly><assemblyIdentity type=\"win32\" name=\"Microsoft.Windows.Common-Controls\" version=\"6.0.0.0\" processorArchitecture=\"*\" publicKeyToken=\"6595b64144ccf1df\" language=\"*\"/></dependentAssembly></dependency></assembly>");
        var ctx = new ACTCTX { cbSize = Marshal.SizeOf(typeof(ACTCTX)), lpSource = _manifest };
        IntPtr act = CreateActCtx(ref ctx);
        _t = new Thread(() => {
            IntPtr cookie;
            ActivateActCtx(act, out cookie);
            try {
                IntPtr mod = LoadLibrary("comctl32.dll");
                IntPtr p = GetProcAddress(mod, "TaskDialog");
                var fn = (TaskDialogDelegate)Marshal.GetDelegateForFunctionPointer(p, typeof(TaskDialogDelegate));
                int btn;
                fn(IntPtr.Zero, IntPtr.Zero, title, null, "Test clear icon cache prompt", 0x0002 | 0x0004, IntPtr.Zero, out btn);
                Result = btn;
            } finally {
                DeactivateActCtx(0, cookie);
            }
        });
        _t.SetApartmentState(ApartmentState.STA);
        _t.Start();
    }

    public static int Finish(string title) {
        if (_t != null && !_t.Join(4000)) {
            IntPtr h = FindWindow("#32770", title);
            if (h != IntPtr.Zero) PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero);
            _t.Join(1000);
        }
        try { if (_manifest != null) File.Delete(_manifest); } catch {}
        return Result;
    }
}
"@
Add-Type -TypeDefinition $code
$title = 'Resource Redirect - Windhawk'
[WhTaskDialogTestHost]::Start($title)
try {
    $out = & '__APPROVER__' -TimeoutSeconds 5 -PollMs 40 -AllowedProcessIds @($PID) -StateDir '__STATE__' -MutexName '' -ExitAfterFirst 2>&1
    $outText = (@($out) | ForEach-Object { "$_" }) -join "`n"
    Write-Output $outText
} finally {
    $btn = [WhTaskDialogTestHost]::Finish($title)
}
Write-Output "BTN=$btn"
if ($btn -ne 6) { throw "Expected IDYES (6), got $btn" }
if ($outText -notlike "*APPROVED: 'Resource Redirect - Windhawk' (kind=TaskDialog*") { throw "Missing APPROVED log: $outText" }
exit 0
""".replace("__APPROVER__", str(APPROVER_SCRIPT)).replace("__STATE__", str(state_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout


def test_approve_prompts_clicks_yes_on_messagebox_and_ignores_unlisted_title(tmp_path: Path):
    assert APPROVER_SCRIPT.is_file()
    state_dir = tmp_path / "state"
    probe = r"""
$code = @"
using System;
using System.Runtime.InteropServices;
using System.Threading;

public static class WhMsgBoxTestHost {
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

    public static int ListedResult = -1;
    public static int UnlistedResult = -1;
    private static Thread _tListed;
    private static Thread _tUnlisted;

    public static void StartBoth(string listedTitle, string unlistedTitle) {
        _tUnlisted = new Thread(() => { UnlistedResult = MessageBoxW(IntPtr.Zero, "Unlisted", unlistedTitle, 0x00000004); });
        _tUnlisted.Start();
        _tListed = new Thread(() => { ListedResult = MessageBoxW(IntPtr.Zero, "Listed", listedTitle, 0x00000004); });
        _tListed.Start();
    }

    public static bool IsUnlistedStillAlive() {
        return _tUnlisted != null && _tUnlisted.IsAlive;
    }

    public static void Cleanup(string listedTitle, string unlistedTitle) {
        foreach (string title in new[] { listedTitle, unlistedTitle }) {
            for (int i = 0; i < 10; i++) {
                IntPtr h = FindWindow("#32770", title);
                if (h == IntPtr.Zero) break;
                PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero);
                Thread.Sleep(50);
            }
        }
        if (_tListed != null) _tListed.Join(1500);
        if (_tUnlisted != null) _tUnlisted.Join(1500);
    }
}
"@
Add-Type -TypeDefinition $code
$listed = 'Windows 11 File Explorer Styler - Windhawk'
$unlisted = 'Unrelated Dialog Title - Do Not Click'
[WhMsgBoxTestHost]::StartBoth($listed, $unlisted)
try {
    $out = & '__APPROVER__' -TimeoutSeconds 3 -PollMs 40 -AllowedProcessIds @($PID) -StateDir '__STATE__' -MutexName '' -ExitAfterFirst 2>&1
    $outText = (@($out) | ForEach-Object { "$_" }) -join "`n"
    Write-Output $outText
    Start-Sleep -Milliseconds 150
    $unlistedAlive = [WhMsgBoxTestHost]::IsUnlistedStillAlive()
} finally {
    [WhMsgBoxTestHost]::Cleanup($listed, $unlisted)
}
$listedRes = [WhMsgBoxTestHost]::ListedResult
Write-Output "LISTED=$listedRes UNLISTED_ALIVE=$unlistedAlive"
if ($listedRes -ne 6) { throw "Expected listed MessageBox IDYES (6), got $listedRes" }
if (-not $unlistedAlive) { throw "Unlisted dialog was unexpectedly closed/clicked!" }
if ($outText -notlike "*APPROVED: 'Windows 11 File Explorer Styler - Windhawk' (kind=MessageBox*") { throw "Missing APPROVED log: $outText" }
exit 0
""".replace("__APPROVER__", str(APPROVER_SCRIPT)).replace("__STATE__", str(state_dir))
    res = _run_pwsh(["-Command", probe])
    assert res.returncode == 0, res.stderr + res.stdout
