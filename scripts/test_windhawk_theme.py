"""Hermetic tests for Windhawk WinUI 3 / XAML + DWM tint + icon redirect palette sync."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

import palette_lib as pl
import palette_targets as pt

REPO = Path(__file__).resolve().parent.parent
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
            assert re.match(r"^[A-Za-z0-9_]+(@(Dark|Light))?=#([0-9A-F]{8}|[0-9a-f]{8})$", var)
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
