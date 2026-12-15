"""Validation tests for WezTerm, lazygit, lazydocker, PowerShell profile, and Scoop packages."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _palette_hexes() -> set[str]:
    text = (REPO_ROOT / "dot_config" / "colors" / "palette.yaml").read_text(encoding="utf-8")
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}


def test_scoop_packages_pruned_legacy_and_added_tui_tools():
    pkg_path = REPO_ROOT / "dot_config" / "scoop" / "packages.json"
    data = json.loads(pkg_path.read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in data["apps"]}

    for removed in ("komorebi", "whkd", "yasb", "flow-launcher"):
        assert removed not in by_name, f"Legacy package still in packages.json: {removed}"

    assert by_name.get("lazygit") == "extras"
    assert by_name.get("lazydocker") == "main"


def test_lazygit_and_lazydocker_configs_use_palette_and_delta():
    allowed = _palette_hexes()

    lg_path = REPO_ROOT / "AppData" / "Local" / "lazygit" / "config.yml"
    ld_path = REPO_ROOT / "AppData" / "Roaming" / "lazydocker" / "config.yml"

    lg_text = lg_path.read_text(encoding="utf-8")
    ld_text = ld_path.read_text(encoding="utf-8")

    for name, text in (("lazygit", lg_text), ("lazydocker", ld_text)):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
        assert used, f"{name} config must define explicit palette hex colors"
        assert used.issubset(allowed), f"{name} uses non-palette colors: {used - allowed}"
        assert "border: rounded" in text

    assert "delta --dark" in lg_text
    assert 'syntax-theme="Rose-Pine-Nebula"' in lg_text
    assert "editPreset: nvim" in lg_text


def test_wezterm_config_syntax_and_nebula_frosted_upgrades():
    wt_path = REPO_ROOT / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")

    assert "config.animation_fps = 60" in text
    assert "config.use_fancy_tab_bar = false" in text
    assert 'wezterm.on("format-tab-title"' in text
    assert 'overrides.win32_system_backdrop = "Acrylic"' in text
    assert "config.quick_select_patterns" in text
    assert "Zenburn" not in text.split('wezterm.on("toggle-colorscheme"', 1)[1]

    # Parse dot_wezterm.lua using Neovim's embedded Lua parser (compile-only, no execution)
    lua_check = (
        "local f, err = loadfile([[" + str(wt_path) + "]]); "
        "if not f then io.stderr:write(err); os.exit(1) end"
    )
    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", "+lua " + lua_check, "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"Lua syntax error in dot_wezterm.lua: {proc.stderr}"


def test_powershell_profile_parses_cleanly_and_exposes_helpers():
    ps_path = REPO_ROOT / "readonly_Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
    text = ps_path.read_text(encoding="utf-8-sig")

    for token in ("function lg", "function ld", "function ff", "gh completion -s powershell"):
        assert token in text

    ps_cmd = (
        "$errs = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{ps_path}', [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    proc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"PowerShell syntax error: {proc.stderr}"


def test_chezmoiignore_excludes_volatile_runtime_configs():
    ign = (REPO_ROOT / ".chezmoiignore").read_text(encoding="utf-8")
    assert ".config/scoop/config.json" in ign
    assert "AppData/Roaming/Vencord/settings/settings.json" in ign
