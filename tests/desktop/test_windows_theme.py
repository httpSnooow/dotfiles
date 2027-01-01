"""Tests for Windows theme palette sync, buttonless AYU NA assets, Bibata cursor, and applier."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

PWSH = shutil.which("pwsh") or shutil.which("powershell")

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
WIN_THEMES = REPO_ROOT / "extras" / "windows-themes"
PALETTES_DIR = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import palette_lib as pl
import palette_targets as pt

WIN32_COLOR_KEYS = (
    "Scrollbar",
    "Background",
    "ActiveTitle",
    "InactiveTitle",
    "Menu",
    "Window",
    "WindowFrame",
    "MenuText",
    "WindowText",
    "TitleText",
    "ActiveBorder",
    "InactiveBorder",
    "AppWorkspace",
    "Hilight",
    "HilightText",
    "ButtonFace",
    "ButtonShadow",
    "GrayText",
    "ButtonText",
    "InactiveTitleText",
    "ButtonHilight",
    "ButtonDkShadow",
    "ButtonLight",
    "InfoText",
    "InfoWindow",
    "ButtonAlternateFace",
    "HotTrackingColor",
    "GradientActiveTitle",
    "GradientInactiveTitle",
    "MenuHilight",
    "MenuBar",
)

CURSOR_ROLES = (
    ("AppStarting", "Work.ani"),
    ("Arrow", "Pointer.cur"),
    ("Crosshair", "Cross.cur"),
    ("Hand", "Link.cur"),
    ("Help", "Help.cur"),
    ("IBeam", "Text.cur"),
    ("No", "Unavailable.cur"),
    ("NWPen", "Handwriting.cur"),
    ("Person", "Person.cur"),
    ("Pin", "Pin.cur"),
    ("SizeAll", "Move.cur"),
    ("SizeNESW", "Dgn2.cur"),
    ("SizeNS", "Vert.cur"),
    ("SizeNWSE", "Dgn1.cur"),
    ("SizeWE", "Horz.cur"),
    ("UpArrow", "Alternate.cur"),
    ("Wait", "Busy.ani"),
)


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(rgb1: tuple[int, int, int], rgb2: tuple[int, int, int]) -> float:
    l1 = _rel_luminance(rgb1)
    l2 = _rel_luminance(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _parse_rgb_space(val: str) -> tuple[int, int, int]:
    parts = [int(x) for x in val.split()]
    assert len(parts) == 3
    for c in parts:
        assert 0 <= c <= 255
    return parts[0], parts[1], parts[2]


def test_versioned_buttonless_visual_styles_and_rollback_exist():
    # .theme descriptors remain tracked in git; binary AYU .msstyles/icons live in GitHub Release assets-v1
    for theme_file in (
        WIN_THEMES / "AYU - Dark (Night) NA.theme",
        WIN_THEMES / "AYU - Light NA.theme",
    ):
        assert theme_file.is_file() and theme_file.stat().st_size > 0, f"Missing theme file: {theme_file}"

    ext_toml = (REPO_ROOT / "home" / ".chezmoiexternal.toml.tmpl").read_text(encoding="utf-8")
    assert '[".local/share/chezmoi-assets/AYU"]' in ext_toml
    assert "ayu-msstyles-v1.zip" in ext_toml
    assert "checksum.sha256" in ext_toml

    local_ayu = Path.home() / ".local" / "share" / "chezmoi-assets" / "AYU"
    if local_ayu.is_dir():
        for rel in (
            "AYU - Dark (Night) NA.msstyles",
            "AYU - Light NA.msstyles",
            "Icons/AYU - Dark.ico",
            "Icons/AYU - Light.ico",
            "AYU - Dark (Night) mac-gray NA.msstyles",
            "AYU - Dark (Night) mac NA.msstyles",
        ):
            p = local_ayu / rel
            assert p.is_file() and p.stat().st_size > 0, f"Missing local AYU asset: {p}"


def test_render_windows_theme_json_dark_preset_byte_orders_and_schema():
    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    raw = pt.render_windows_theme_json("", p)
    data = json.loads(raw)

    assert data["schema_version"] == 1
    assert data["palette_name"] == "Everforest Dark"
    assert data["appearance"] == "dark"
    assert data["surface_style"] == "glass"
    assert data["system_uses_light_theme"] == 0
    assert data["apps_use_light_theme"] == 0
    assert data["enable_transparency"] == 1
    assert data["color_prevalence"] == 0
    assert data["cursor_theme"] == "Bibata-Modern-Ice"
    assert data["cursor_variant"] == "Regular"
    assert data["ui_font_family"] == "Inter"
    assert data["wallpaper_static"].endswith(r"\Pictures\wallpapers\everforest-0.jpg")
    assert data["lock_screen_hygiene"] == {
        "disable_spotlight_overlay": 1,
        "disable_lock_widgets": 1,
        "disable_lock_notifications": 1,
    }
    assert data["msstyles_dark"].endswith("AYU - Dark (Night) NA.msstyles")
    assert data["msstyles_light"].endswith("AYU - Light NA.msstyles")
    assert data["msstyles_active"] == data["msstyles_dark"]

    acc = data["accent"]
    # #83c092 -> R=0x83, G=0xC0, B=0x92
    assert acc["hex"] == "#83c092"
    assert acc["dwm_accent_abgr"] == 0xFF92C083
    assert acc["accent_color_menu_abgr"] == 0xFF92C083
    assert acc["dwm_colorization_argb"] == 0xC483C092

    # AccentPalette is 32 bytes: 8 x [R, G, B, 0x00]
    pb = acc["palette_bytes"]
    assert len(pb) == 32
    assert pb[12:16] == [0x83, 0xC0, 0x92, 0x00]  # slot 3 = accent.rose
    assert pb[28:32] == [0xA7, 0xC0, 0x80, 0x00]  # slot 7 = accent.pine (#a7c080)

    # start_color_menu_abgr equals ABGR of slot 4
    s4_r, s4_g, s4_b, s4_a = pb[16:20]
    assert s4_a == 0
    assert acc["start_color_menu_abgr"] == (0xFF000000 | (s4_b << 16) | (s4_g << 8) | s4_r)

    assert set(data["win32_colors"].keys()) == set(WIN32_COLOR_KEYS)
    for val in data["win32_colors"].values():
        _parse_rgb_space(val)

    assert data["window_metrics"] == {
        "BorderWidth": "-12",
        "PaddedBorderWidth": "0",
        "ScrollWidth": "-165",
        "ScrollHeight": "-165",
        "CaptionHeight": "-270",
        "SmCaptionHeight": "-255",
        "MenuHeight": "-255",
    }
    assert data["lock_screen"]["wallpaper_cache_path"].endswith(r"\lockscreen\everforest-dark.jpg")
    assert data["lock_screen"]["clock_style"] == "macos"
    assert data["lock_screen"]["clock_alignment"] == "topCenter"
    assert data["lock_screen"]["ansi_color_preset"] == "green"
    assert data["lock_screen"]["minimalist_font_family"] == "Inter"
    assert data["lock_screen"]["minimalist_liquid_glass"] == 82
    assert data["lock_screen"]["logon_disable_acrylic"] == 0
    assert data["lock_screen"]["disable_lock_app_notifications"] == 1
    assert data["lock_screen"]["render"]["enabled"] is True
    assert data["lock_screen"]["render"]["blur_radius"] == 5.5


def test_render_windows_theme_json_light_solid_and_all_presets_contrast_and_ramp():
    preset_files = sorted(PALETTES_DIR.glob("*.yaml"))
    assert len(preset_files) >= 9

    for preset in preset_files:
        p = pl.load_palette(preset)
        data = json.loads(pt.render_windows_theme_json("", p))
        acc = data["accent"]
        pb = acc["palette_bytes"]
        assert len(pb) == 32
        assert len(acc["palette_hex"]) == 8

        # Review Focus #1: slots 0..6 must have strictly decreasing relative luminance
        lums = [_rel_luminance((pb[i * 4], pb[i * 4 + 1], pb[i * 4 + 2])) for i in range(7)]
        for i in range(6):
            assert lums[i] > lums[i + 1], (
                f"{preset.name}: AccentPalette slot {i} ({acc['palette_hex'][i]}, L={lums[i]:.4f}) "
                f"must be brighter than slot {i + 1} ({acc['palette_hex'][i + 1]}, L={lums[i + 1]:.4f})"
            )

        # Review Focus #1: Hilight vs HilightText must satisfy WCAG AA >= 4.5
        hi_rgb = _parse_rgb_space(data["win32_colors"]["Hilight"])
        hi_txt_rgb = _parse_rgb_space(data["win32_colors"]["HilightText"])
        ratio = _contrast_ratio(hi_rgb, hi_txt_rgb)
        assert ratio >= 4.5, f"{preset.name}: Hilight/HilightText contrast {ratio:.2f} < 4.5"

        if preset.stem == "paper-minimal":
            assert data["appearance"] == "light"
            assert data["surface_style"] == "solid"
            assert data["system_uses_light_theme"] == 1
            assert data["apps_use_light_theme"] == 1
            assert data["enable_transparency"] == 0
            assert data["cursor_theme"] == "Bibata-Modern-Classic"
            assert data["msstyles_active"] == data["msstyles_light"]


def test_render_windows_custom_theme_dark_and_light():
    # Dark preset
    p_dark = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    t_dark = pt.render_windows_custom_theme("", p_dark)
    assert r"Path=%SystemRoot%\Resources\Themes\AYU\AYU - Dark (Night) NA.msstyles" in t_dark
    assert "SystemMode=Dark" in t_dark
    assert "AppMode=Dark" in t_dark
    assert "AutoColorization=0" in t_dark
    assert "ColorizationColor=0XC483C092" in t_dark
    assert r"Wallpaper=%USERPROFILE%\Pictures\wallpapers\everforest-0.jpg" in t_dark
    assert "DefaultValue=Bibata-Modern-Ice Regular" in t_dark
    assert r"DefaultValue=%SystemRoot%\Resources\Themes\AYU\Icons\AYU - Dark.ico" in t_dark
    assert "windows-11-concept-light" not in t_dark
    for role, filename in CURSOR_ROLES:
        assert f"{role}=%USERPROFILE%\\.local\\share\\cursors\\Bibata-Modern-Ice\\Bibata-Modern-Ice-Regular-Windows\\{filename}" in t_dark
    for key in WIN32_COLOR_KEYS:
        assert f"\n{key}=" in t_dark

    # Light preset
    p_light = pl.load_palette(PALETTES_DIR / "paper-minimal.yaml")
    t_light = pt.render_windows_custom_theme("", p_light)
    assert r"Path=%SystemRoot%\Resources\Themes\AYU\AYU - Light NA.msstyles" in t_light
    assert "SystemMode=Light" in t_light
    assert "AppMode=Light" in t_light
    assert "ColorizationColor=0XC4262626" in t_light
    assert r"Wallpaper=%USERPROFILE%\Pictures\wallpapers\paper-minimal.png" in t_light
    assert "DefaultValue=Bibata-Modern-Classic Regular" in t_light
    assert r"DefaultValue=%SystemRoot%\Resources\Themes\AYU\Icons\AYU - Light.ico" in t_light
    for role, filename in CURSOR_ROLES:
        assert f"{role}=%USERPROFILE%\\.local\\share\\cursors\\Bibata-Modern-Classic\\Bibata-Modern-Classic-Regular-Windows\\{filename}" in t_light


def _assert_pwsh_syntax(script_path: Path) -> None:
    assert PWSH is not None, "PowerShell executable not found"
    escaped = str(script_path).replace("'", "''")
    ps_cmd = (
        f"$t = $null; $e = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{escaped}', [ref]$t, [ref]$e); "
        f"if ($e.Count -gt 0) {{ $e | ForEach-Object {{ Write-Error $_.Message }}; exit 1 }}"
    )
    proc = subprocess.run([PWSH, "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, encoding="utf-8", check=False)
    assert proc.returncode == 0, f"PowerShell syntax error in {script_path.name}: {proc.stderr}"


def test_nilesoft_theme_nss_generated_and_respects_corners():
    p_dark = pl.load_palette(PALETTES_DIR / "gruvbox-dark.yaml")
    nss_round = pt.render_nilesoft_theme_nss("", p_dark, corner_style="rounded")
    nss_sq = pt.render_nilesoft_theme_nss("", p_dark, corner_style="square")
    assert 'name = "Inter"' in nss_round
    assert "dark = true" in nss_round
    assert "effect = 3" in nss_round
    assert "radius = 2" in nss_round
    assert "radius = 0" in nss_sq

    p_light = pl.load_palette(PALETTES_DIR / "paper-minimal.yaml")
    nss_light = pt.render_nilesoft_theme_nss("", p_light)
    assert "dark = false" in nss_light
    assert "effect = 0" in nss_light
    assert "opacity = 100" in nss_light


def test_nilesoft_curated_menu_files_and_hooks():
    ns_dir = REPO_ROOT / "extras" / "nilesoft-shell"
    shell_nss = (ns_dir / "shell.nss").read_text(encoding="utf-8")
    modify_nss = (ns_dir / "imports" / "modify.nss").read_text(encoding="utf-8")
    actions_nss = (ns_dir / "imports" / "hyprland-actions.nss").read_text(encoding="utf-8")

    assert "import 'imports/theme.nss'" in shell_nss
    assert "import 'imports/modify.nss'" in shell_nss
    assert "import 'imports/hyprland-actions.nss'" in shell_nss
    for removed in ("develop.nss", "goto.nss", "taskbar.nss", "file-manage.nss", "terminal.nss"):
        assert removed not in shell_nss, f"Bloat import {removed} should not be in curated shell.nss"

    assert "id.open_powershell_window_here" in modify_nss
    for pattern in ("open git*", "*treesize*", "*amd software*", "abrir com code"):
        assert pattern in modify_nss, f"modify.nss missing third-party declutter rule: {pattern}"
    assert "Open in WezTerm" in actions_nss
    assert "Open in Yazi" in actions_nss
    assert "Edit in Neovim" in actions_nss
    assert "Open in Antigravity IDE" in actions_nss
    assert "Open in VS Code" in actions_nss
    assert "Copy Path" in actions_nss

    setup_txt = (WIN_THEMES / "setup-phase3-admin.ps1").read_text(encoding="utf-8")
    for rel in ("shell.nss", "modify.nss", "hyprland-actions.nss"):
        assert rel in setup_txt, f"setup-phase3-admin.ps1 missing deployment/ACL for {rel}"

    hook_txt = (REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_after_30_sync-os-themes.ps1.tmpl").read_text(encoding="utf-8")
    assert "nilesoftmenu" in hook_txt
    assert "extras/nilesoft-shell/shell.nss" in hook_txt
    assert "extras/nilesoft-shell/imports/hyprland-actions.nss" in hook_txt


def test_apply_system_font_substitute_roundtrip_and_icon_guard(tmp_path):
    script = WIN_THEMES / "apply-system-font-substitute.ps1"
    assert script.is_file()
    _assert_pwsh_syntax(script)

    backup = tmp_path / "font-sub-backup.json"
    user_fonts = tmp_path / "user-fonts"
    sys_fonts = tmp_path / "sys-fonts"
    user_fonts.mkdir()
    sys_fonts.mkdir()
    for fname in (
        "Inter-Light.ttf",
        "Inter-Regular.ttf",
        "Inter-Italic.ttf",
        "Inter-Medium.ttf",
        "Inter-SemiBold.ttf",
        "Inter-Bold.ttf",
        "Inter-BoldItalic.ttf",
    ):
        (user_fonts / fname).write_bytes(b"TTF-DUMMY-" + fname.encode("ascii"))

    probe = r"""
$regSub = 'HKCU:\Software\chezmoi-test-font-substitutes'
$regFnt = 'HKCU:\Software\chezmoi-test-fonts'
$regWm  = 'HKCU:\Software\chezmoi-test-windowmetrics'
Remove-Item $regSub, $regFnt, $regWm -Recurse -Force -ErrorAction SilentlyContinue
try {
    New-Item $regSub -Force | Out-Null
    Set-ItemProperty $regSub -Name 'Segoe UI' -Value 'OrigUI' -Type String
    Set-ItemProperty $regSub -Name 'MS Shell Dlg 2' -Value 'Tahoma' -Type String
    Set-ItemProperty $regSub -Name 'Segoe Fluent Icons' -Value 'Segoe Fluent Icons' -Type String

    New-Item $regFnt -Force | Out-Null
    Set-ItemProperty $regFnt -Name 'Segoe UI (TrueType)' -Value 'segoeui.ttf' -Type String
    Set-ItemProperty $regFnt -Name 'Segoe UI Variable (TrueType)' -Value 'SegUIVar.ttf' -Type String
    Set-ItemProperty $regFnt -Name 'Segoe Fluent Icons (TrueType)' -Value 'SegoeIcons.ttf' -Type String
    Set-ItemProperty $regFnt -Name 'Segoe UI Emoji (TrueType)' -Value 'seguiemj.ttf' -Type String

    New-Item $regWm -Force | Out-Null
    # Construct valid 92-byte LOGFONTW with lfHeight=-15 and face='Segoe UI'
    $lf = New-Object byte[] 92
    [Array]::Copy([BitConverter]::GetBytes(-15), 0, $lf, 0, 4)
    $faceBytes = [System.Text.Encoding]::Unicode.GetBytes('Segoe UI')
    [Array]::Copy($faceBytes, 0, $lf, 28, $faceBytes.Length)
    foreach ($k in @('CaptionFont','IconFont','MenuFont','MessageFont','SmCaptionFont','StatusFont')) {
        Set-ItemProperty $regWm -Name $k -Value $lf -Type Binary
    }

    & '__SCRIPT__' -RegistryPath $regSub -FontsRegistryPath $regFnt -SystemFontsDir '__SYSFONTS__' -UserFontsDir '__USERFONTS__' -WindowMetricsPath $regWm -BackupPath '__BACKUP__'
    if ($LASTEXITCODE -ne 0) { throw "apply failed: $LASTEXITCODE" }

    & '__SCRIPT__' -RegistryPath $regSub -FontsRegistryPath $regFnt -SystemFontsDir '__SYSFONTS__' -UserFontsDir '__USERFONTS__' -WindowMetricsPath $regWm -BackupPath '__BACKUP__' -VerifyOnly
    if ($LASTEXITCODE -ne 0) { throw "verify failed: $LASTEXITCODE" }

    $pSub = Get-ItemProperty $regSub
    if ($pSub.'Segoe UI' -ne 'Inter') { throw "Segoe UI != Inter" }
    if ($pSub.'Segoe UI Variable' -ne 'Inter') { throw "Segoe UI Variable != Inter" }
    if ($pSub.'MS Shell Dlg 2' -ne 'Inter') { throw "MS Shell Dlg 2 != Inter" }
    if ($pSub.'Segoe Fluent Icons' -ne 'Segoe Fluent Icons') { throw "Icon font substitute was modified!" }

    $pFnt = Get-ItemProperty $regFnt
    if ($pFnt.'Segoe UI (TrueType)' -ne '') { throw "Segoe UI (TrueType) was not cleared!" }
    if ($pFnt.'Segoe UI Variable (TrueType)' -ne '') { throw "Segoe UI Variable (TrueType) was not cleared!" }
    if ($pFnt.'Inter (TrueType)' -ne 'Inter-Regular.ttf') { throw "Inter (TrueType) not registered in Fonts!" }
    if ($pFnt.'Segoe Fluent Icons (TrueType)' -ne 'SegoeIcons.ttf') { throw "Icon font registration was modified!" }
    if ($pFnt.'Segoe UI Emoji (TrueType)' -ne 'seguiemj.ttf') { throw "Emoji font registration was modified!" }
    if (-not (Test-Path (Join-Path '__SYSFONTS__' 'Inter-Regular.ttf'))) { throw "Inter-Regular.ttf not copied to SystemFontsDir!" }

    $pWm = Get-ItemProperty $regWm
    $msgBytes = $pWm.MessageFont
    if ([BitConverter]::ToInt32($msgBytes, 0) -ne -15) { throw "LOGFONTW lfHeight corrupted!" }
    $msgFace = ([System.Text.Encoding]::Unicode.GetString($msgBytes, 28, 64) -split [char]0)[0]
    if ($msgFace -ne 'Inter') { throw "WindowMetrics.MessageFont != Inter (got '$msgFace')" }

    & '__SCRIPT__' -RegistryPath $regSub -FontsRegistryPath $regFnt -SystemFontsDir '__SYSFONTS__' -UserFontsDir '__USERFONTS__' -WindowMetricsPath $regWm -BackupPath '__BACKUP__' -Revert
    if ($LASTEXITCODE -ne 0) { throw "revert failed: $LASTEXITCODE" }

    $pSub2 = Get-ItemProperty $regSub
    if ($pSub2.'Segoe UI' -ne 'OrigUI') { throw "Segoe UI not restored to OrigUI" }
    if ($pSub2.'MS Shell Dlg 2' -ne 'Tahoma') { throw "MS Shell Dlg 2 not restored to Tahoma" }
    if ($null -ne $pSub2.PSObject.Properties['Segoe UI Variable']) { throw "Added substitute not removed on revert" }
    if ($pSub2.'Segoe Fluent Icons' -ne 'Segoe Fluent Icons') { throw "Icon font changed on revert" }

    $pFnt2 = Get-ItemProperty $regFnt
    if ($pFnt2.'Segoe UI (TrueType)' -ne 'segoeui.ttf') { throw "Segoe UI (TrueType) not restored!" }
    if ($pFnt2.'Segoe UI Variable (TrueType)' -ne 'SegUIVar.ttf') { throw "Segoe UI Variable (TrueType) not restored!" }

    $pWm2 = Get-ItemProperty $regWm
    $msgFace2 = ([System.Text.Encoding]::Unicode.GetString($pWm2.MessageFont, 28, 64) -split [char]0)[0]
    if ($msgFace2 -ne 'Segoe UI') { throw "WindowMetrics.MessageFont not restored to Segoe UI (got '$msgFace2')" }
    exit 0
} finally {
    Remove-Item $regSub, $regFnt, $regWm -Recurse -Force -ErrorAction SilentlyContinue
}
""".replace("__SCRIPT__", str(script)).replace("__BACKUP__", str(backup)).replace("__SYSFONTS__", str(sys_fonts)).replace("__USERFONTS__", str(user_fonts))
    proc = subprocess.run([PWSH, "-NoProfile", "-Command", probe], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_apply_bibata_cursor_supports_ice_and_classic_and_idempotency(tmp_path):
    script = WIN_THEMES / "apply-bibata-cursor.ps1"
    _assert_pwsh_syntax(script)
    _assert_pwsh_syntax(WIN_THEMES / "apply-inter-font.ps1")
    _assert_pwsh_syntax(WIN_THEMES / "apply-lockscreen-theme.ps1")
    _assert_pwsh_syntax(WIN_THEMES / "setup-phase3-admin.ps1")
    text = script.read_text(encoding="utf-8")

    for marker in (
        'ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")',
        'ValidateSet("Regular", "Large", "Extra-Large")',
        "ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip",
        "[switch]$Force",
        "HKCU:\\Control Panel\\Cursors",
    ):
        assert marker in text, f"Missing marker in apply-bibata-cursor.ps1: {marker}"

    # Review Focus #4: -Theme Bibata-Modern-Classic with empty dir and -SkipDownload fails cleanly naming the theme
    empty_dir = tmp_path / "classic"
    proc = subprocess.run(
        [
            PWSH,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Theme",
            "Bibata-Modern-Classic",
            "-InstallDir",
            str(empty_dir),
            "-SkipDownload",
            "-NoRefresh",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode != 0
    combined = proc.stdout + proc.stderr
    assert "Bibata-Modern-Classic" in combined


def _run_applier(args: list[str]) -> subprocess.CompletedProcess[str]:
    assert PWSH is not None
    script = WIN_THEMES / "apply-windows-theme.ps1"
    return subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_apply_windows_theme_syntax_and_safety_invariants():
    script = WIN_THEMES / "apply-windows-theme.ps1"
    assert script.is_file(), "apply-windows-theme.ps1 missing"
    _assert_pwsh_syntax(script)
    text = script.read_text(encoding="utf-8")

    # Never open Settings app via Start-Process *.theme or kill explorer.exe
    assert "Start-Process" not in text
    assert "explorer" not in text.lower() or "explorer\\accent" in text.lower()
    assert "stop-process" not in text.lower()

    for marker in (
        "SetUserColorPreference",
        "#122",
        "SetSystemVisualStyle",
        "#65",
        "SetSysColors",
        "ImmersiveColorSet",
        "0x0320",
        "ColorPrevalence",
    ):
        assert marker in text, f"Missing marker in apply-windows-theme.ps1: {marker}"


def test_apply_windows_theme_dry_run_dark_and_light(tmp_path):
    for preset_name, expected_cursor, expected_light, expected_trans in (
        ("everforest-dark.yaml", "Bibata-Modern-Ice", "0", "1"),
        ("paper-minimal.yaml", "Bibata-Modern-Classic", "1", "0"),
    ):
        p = pl.load_palette(PALETTES_DIR / preset_name)
        cfg_file = tmp_path / f"{preset_name}.json"
        theme_file = tmp_path / f"{preset_name}.theme"
        data = json.loads(pt.render_windows_theme_json("", p))
        # Point msstyles_active at a synthetic local file so dry-run stays 100% hermetic
        # on clean CI runners without C:\Windows\Resources\Themes\AYU or ProgramData ACLs.
        stub_msstyles = tmp_path / Path(data["msstyles_active"]).name
        stub_msstyles.write_bytes(b"stub-msstyles")
        data["msstyles_active"] = str(stub_msstyles)
        cfg_file.write_text(json.dumps(data), encoding="utf-8")
        theme_file.write_text(pt.render_windows_custom_theme("", p), encoding="utf-8")

        res = _run_applier(["-ConfigPath", str(cfg_file), "-ThemePath", str(theme_file), "-DryRun", "-ForceVisualStyle"])
        assert res.returncode == 0, f"{preset_name} dry-run failed: {res.stderr}\n{res.stdout}"
        out = res.stdout
        assert f"DRY-RUN PERSONALIZE: AppsUseLightTheme={expected_light} SystemUsesLightTheme={expected_light} EnableTransparency={expected_trans}" in out
        assert "DRY-RUN ACCENT:" in out
        assert "DRY-RUN SYSCOLORS:" in out
        assert "DRY-RUN VISUALSTYLE:" in out
        assert f"DRY-RUN CURSOR: {expected_cursor}" in out
        assert "DRY-RUN METRICS:" in out
        # SetSystemVisualStyle resets DWM\ColorizationColor & Win32 colors, so it must run BEFORE Accent & SysColors
        assert out.find("DRY-RUN VISUALSTYLE:") < out.find("DRY-RUN ACCENT:")
        assert out.find("DRY-RUN VISUALSTYLE:") < out.find("DRY-RUN SYSCOLORS:")


def test_apply_windows_theme_missing_msstyles_warns_non_fatally(tmp_path):
    # Review Focus #2: missing .msstyles warns non-fatally and exits 0
    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    data = json.loads(pt.render_windows_theme_json("", p))
    data["msstyles_active"] = str(tmp_path / "DoesNotExist.msstyles")
    cfg_file = tmp_path / "missing.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    res = _run_applier(["-ConfigPath", str(cfg_file), "-DryRun", "-ForceVisualStyle", "-UseBaseVisualStyle"])
    assert res.returncode == 0, f"Expected exit 0 on missing msstyles, got {res.returncode}: {res.stderr}"
    combined = res.stdout + res.stderr
    assert "WARN:" in combined
    assert "DoesNotExist.msstyles" in combined


def test_apply_windows_theme_skips_visual_style_when_dllname_matches(tmp_path):
    # Review Focus #3: identical normalized DllName skips SetSystemVisualStyle
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\ThemeManager") as k:
            current_dll, _ = winreg.QueryValueEx(k, "DllName")
    except OSError:
        return  # Skip on hosts without ThemeManager registry key

    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    data = json.loads(pt.render_windows_theme_json("", p))
    data["msstyles_active"] = str(current_dll).swapcase()
    cfg_file = tmp_path / "same_dll.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    res = _run_applier(["-ConfigPath", str(cfg_file), "-DryRun", "-UseBaseVisualStyle"])
    assert res.returncode == 0, f"Dry-run failed: {res.stderr}"
    assert "SKIP VISUALSTYLE:" in res.stdout
    assert "DRY-RUN VISUALSTYLE:" not in res.stdout


def test_apply_windows_theme_rejects_userprofile_path_and_falls_back_to_base(tmp_path):
    # Hard DWM-1 safety guard: any recolored path inside %USERPROFILE% / %LOCALAPPDATA% MUST be rejected
    # and fall back to msstyles_active with WARN: (prevents dwm.exe 0x80070005 crash loop).
    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    data = json.loads(pt.render_windows_theme_json("", p))
    unsafe_path = tmp_path / "unsafe-in-userprofile.msstyles"
    unsafe_path.write_bytes(b"dummy")
    data["msstyles_recolor"]["output_path"] = str(unsafe_path)
    cfg_file = tmp_path / "unsafe.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    res = _run_applier(["-ConfigPath", str(cfg_file), "-RepoRoot", str(REPO_ROOT), "-DryRun", "-ForceVisualStyle"])
    assert res.returncode == 0, res.stderr
    assert "WARN:" in res.stdout
    assert "DWM-1" in res.stdout
    assert "DRY-RUN RECOLOR:" not in res.stdout
    assert "AYU - Dark (Night) NA.msstyles" in res.stdout


def test_apply_windows_theme_programdata_recolor_and_use_base_flag(tmp_path):
    # Verify ProgramData path triggers DRY-RUN RECOLOR (when ACL configured) and -UseBaseVisualStyle bypasses it
    prog_dir = Path(r"C:\ProgramData\chezmoi-theme-sync\msstyles")
    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    data = json.loads(pt.render_windows_theme_json("", p))
    fake_miss = prog_dir / "nonexistent-test-00000000.msstyles"
    data["msstyles_recolor"]["output_path"] = str(fake_miss)
    cfg_file = tmp_path / "progdata.json"
    cfg_file.write_text(json.dumps(data), encoding="utf-8")

    # -UseBaseVisualStyle always skips recolor regardless of ProgramData setup
    res_base = _run_applier(
        ["-ConfigPath", str(cfg_file), "-RepoRoot", str(REPO_ROOT), "-DryRun", "-ForceVisualStyle", "-UseBaseVisualStyle"]
    )
    assert res_base.returncode == 0, res_base.stderr
    assert "DRY-RUN RECOLOR:" not in res_base.stdout
    assert "AYU - Dark (Night) NA.msstyles" in res_base.stdout

    # When ProgramData cache dir is configured with DWM-1 ACLs, cache miss logs DRY-RUN RECOLOR
    if prog_dir.is_dir():
        res_miss = _run_applier(["-ConfigPath", str(cfg_file), "-RepoRoot", str(REPO_ROOT), "-DryRun", "-ForceVisualStyle"])
        assert res_miss.returncode == 0, res_miss.stderr
        assert "DRY-RUN RECOLOR:" in res_miss.stdout
        assert f"DRY-RUN VISUALSTYLE: {fake_miss}" in res_miss.stdout

        # Missing msstyles_recolor.py falls back non-fatally to base visual style
        fake_repo = tmp_path / "empty_repo"
        fake_repo.mkdir()
        res_fallback = _run_applier(
            ["-ConfigPath", str(cfg_file), "-RepoRoot", str(fake_repo), "-DryRun", "-ForceVisualStyle"]
        )
        assert res_fallback.returncode == 0, res_fallback.stderr
        assert "WARN:" in res_fallback.stdout
        assert "msstyles_recolor.py" in res_fallback.stdout
        assert "AYU - Dark (Night) NA.msstyles" in res_fallback.stdout


def test_chezmoi_onchange_hook_wires_wintheme_hashes_and_env_guards():
    hook = (REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_after_30_sync-os-themes.ps1.tmpl").read_text(encoding="utf-8")
    for rel in (
        "extras/windows-themes/windows-theme.json",
        "extras/windows-themes/Custom.theme",
        "extras/windows-themes/apply-windows-theme.ps1",
        "extras/windows-themes/apply-bibata-cursor.ps1",
        "extras/windows-themes/apply-lockscreen-theme.ps1",
        "scripts/msstyles_recolor.py",
        "scripts/render_lockscreen_wallpaper.py",
        "scripts/desktop/msstyles_recolor.py",
        "scripts/desktop/render_lockscreen_wallpaper.py",
    ):
        assert rel in hook, f"{rel} must appear in $hashes['wintheme']"
    assert 'Test-ComponentChanged "wintheme"' in hook
    assert "windows-themes\\apply-windows-theme.ps1" in hook
    assert "DOTFILES_SKIP_WINTHEME" in hook
    assert "DOTFILES_WINTHEME_MANAGED" not in hook


def test_apply_windows_theme_uses_zero_flags_for_set_system_visual_style():
    # Critical #1: dwFlags=65 triggers async SYSMETRICS overwrite of HKCU:\Control Panel\Colors
    text = (WIN_THEMES / "apply-windows-theme.ps1").read_text(encoding="utf-8")
    assert 'SetSystemVisualStyle($targetMsstyles, "NormalColor", "NormalSize", 0)' in text
    assert 'SetSystemVisualStyle($targetMsstyles, "NormalColor", "NormalSize", 65)' not in text


def test_ayu_install_docs_avoid_nested_ayu_directory():
    # Important #3: Copy-Item AYU -> Themes\AYU nests AYU\AYU\ when destination exists
    for doc_path in (REPO_ROOT / "bootstrap.ps1", WIN_THEMES / "README.md"):
        text = doc_path.read_text(encoding="utf-8")
        assert "AYU' 'C:\\Windows\\Resources\\Themes\\AYU'" not in text, f"Nested Copy-Item in {doc_path}"
        assert 'AYU" "C:\\Windows\\Resources\\Themes\\AYU"' not in text, f"Nested Copy-Item in {doc_path}"
        assert "AYU\\*" in text, f"Expected AYU\\* wildcard copy in {doc_path}"





def test_windows_theme_includes_explorer_compact_mode(tmp_path: Path):
    p = pl.load_palette(PALETTES_DIR / "gruvbox-dark.yaml")
    cfg = json.loads(pt.render_windows_theme_json("", p))
    assert cfg["explorer_compact_mode"] == 1

    cfg_path = tmp_path / "windows-theme.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    proc = subprocess.run(
        [
            PWSH,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(WIN_THEMES / "apply-windows-theme.ps1"),
            "-ConfigPath",
            str(cfg_path),
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "DRY-RUN EXPLORER: UseCompactMode=1" in proc.stdout


def test_render_lockscreen_wallpaper_preserves_source_and_supports_overrides(tmp_path: Path):
    from PIL import Image

    import render_lockscreen_wallpaper as rlw

    src_dir = tmp_path / "pictures"
    out_dir = tmp_path / "lockscreen_cache"
    src_dir.mkdir()
    out_dir.mkdir()

    desktop_wp = src_dir / "desktop.jpg"
    custom_lock = src_dir / "custom-lock.png"
    Image.new("RGB", (640, 360), (180, 120, 160)).save(desktop_wp, format="JPEG", quality=95)
    Image.new("RGB", (640, 360), (40, 80, 140)).save(custom_lock, format="PNG")
    desktop_bytes_before = desktop_wp.read_bytes()

    p = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    cfg = json.loads(pt.render_windows_theme_json("", p))
    cfg["wallpaper_static"] = str(desktop_wp)
    cfg_path = tmp_path / "wt.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    # 1. Default render uses desktop_wp as read-only input, never modifies it
    stale = out_dir / "everforest-dark-ls-00000000.jpg"
    stale.write_bytes(b"stale")
    rc = rlw.main(["--config", str(cfg_path), "--overrides", str(tmp_path / "none.json"), "--output-dir", str(out_dir)])
    assert rc == 0
    assert desktop_wp.read_bytes() == desktop_bytes_before  # Alt+Tab source wallpaper untouched
    assert not stale.exists()
    rendered = list(out_dir.glob("everforest-dark-ls-*.jpg"))
    assert len(rendered) == 1
    with Image.open(rendered[0]) as im:
        assert im.size == (640, 360)
        # Vignette + top scrim darkens corners more than center
        center_luma = sum(im.getpixel((320, 220)))
        corner_luma = sum(im.getpixel((5, 5)))
        assert corner_luma < center_luma

    # 2. Per-preset lockscreen override in wallpapers.local.json takes precedence
    ov_path = tmp_path / "wallpapers.local.json"
    ov_path.write_text(json.dumps({"everforest-dark": {"lockscreen": str(custom_lock)}}), encoding="utf-8")
    resolved = rlw.resolve_lockscreen_source(cfg, overrides_path=ov_path)
    assert resolved == custom_lock

    # 3. Global _lockscreen override acts as fallback when preset has no explicit lockscreen
    ov_path.write_text(json.dumps({"_lockscreen": str(custom_lock)}), encoding="utf-8")
    resolved_global = rlw.resolve_lockscreen_source(cfg, overrides_path=ov_path)
    assert resolved_global == custom_lock

    # 4. Light preset uses dark top_scrim_hex so white Liquid Glass clock stays legible
    p_light = pl.load_palette(PALETTES_DIR / "paper-minimal.yaml")
    cfg_light = json.loads(pt.render_windows_theme_json("", p_light))
    assert cfg_light["lock_screen"]["render"]["top_scrim_hex"] == "#101018"
    assert cfg_light["lock_screen"]["render"]["top_scrim_strength"] >= 0.40
    light_src = src_dir / "bright-lock.png"
    light_dst = out_dir / "light-test.jpg"
    Image.new("RGB", (640, 360), (240, 240, 240)).save(light_src, format="PNG")
    rlw.render_lockscreen_image(light_src, light_dst, cfg_light["lock_screen"]["render"])
    with Image.open(light_dst) as im_l:
        top_band_luma = sum(im_l.getpixel((320, 15)))
        center_luma_l = sum(im_l.getpixel((320, 220)))
        assert top_band_luma < center_luma_l - 60, "Light mode top scrim must darken clock band for white clock legibility"


def test_apply_lockscreen_theme_dry_run_clock_and_policies(tmp_path: Path):
    script = WIN_THEMES / "apply-lockscreen-theme.ps1"
    for preset_name, expected_glass, expected_acrylic in (
        ("everforest-dark.yaml", "82", "follow HKCU EnableTransparency"),
        ("paper-minimal.yaml", "0", "DisableAcrylicBackgroundOnLogon=1"),
    ):
        p = pl.load_palette(PALETTES_DIR / preset_name)
        cfg = json.loads(pt.render_windows_theme_json("", p))
        cfg_path = tmp_path / f"{preset_name}.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

        proc = subprocess.run(
            [
                PWSH,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-ConfigPath",
                str(cfg_path),
                "-RepoRoot",
                str(REPO_ROOT),
                "-ApplyClockStyler",
                "-ApplyLogonPolicies",
                "-DryRun",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, proc.stderr + proc.stdout
        assert "DRY-RUN LOCKSCREEN-WP (RENDER):" in proc.stdout
        assert "style=macos align=topCenter offset=40 sec=off font=Inter/semibold" in proc.stdout
        assert f"glass={expected_glass}" in proc.stdout
        assert "DisableLockScreenAppNotifications=1" in proc.stdout
        assert expected_acrylic in proc.stdout
