"""Validation tests for WezTerm, lazygit, lazydocker, PowerShell profile, and Scoop packages."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import tomllib

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_scoop_packages_pruned_legacy_and_added_tui_tools():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    data = json.loads(pkg_path.read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in data["apps"]}

    for removed in ("komorebi", "whkd", "zebar", "yasb"):
        assert removed not in by_name, f"Legacy package still in packages.json: {removed}"

    assert by_name.get("lazygit") == "extras"
    assert by_name.get("lazydocker") == "main"


def test_lazygit_and_lazydocker_configs_use_palette_and_delta(palette, allowed_hexes):

    lg_path = REPO_ROOT / "home" / "AppData" / "Local" / "lazygit" / "config.yml"
    ld_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "lazydocker" / "config.yml"

    lg_text = lg_path.read_text(encoding="utf-8")
    ld_text = ld_path.read_text(encoding="utf-8")

    for name, text in (("lazygit", lg_text), ("lazydocker", ld_text)):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
        assert used, f"{name} config must define explicit palette hex colors"
        assert used.issubset(allowed_hexes), f"{name} uses non-palette colors: {used - allowed_hexes}"
        assert "border: rounded" in text

    expected_flag = "delta --light" if palette.get("appearance") == "light" else "delta --dark"
    assert expected_flag in lg_text
    assert 'syntax-theme="Rose-Pine-Nebula"' in lg_text
    assert "editPreset: nvim" in lg_text


def test_wezterm_config_syntax_and_nebula_frosted_upgrades():
    wt_path = REPO_ROOT / "home" / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")

    assert "config.animation_fps = 60" in text
    assert "config.use_fancy_tab_bar = false" in text
    assert 'wezterm.on("format-tab-title"' in text
    assert 'overrides.win32_system_backdrop = "Acrylic"' in text
    assert "config.quick_select_patterns" in text
    assert "Zenburn" not in text.split('wezterm.on("toggle-colorscheme"', 1)[1]

    # Parse dot_wezterm.lua using Neovim's embedded Lua parser (compile-only, no execution)
    if not shutil.which("nvim"):
        pytest.skip("nvim not available")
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
    ps_path = REPO_ROOT / "home" / "readonly_Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1"
    text = ps_path.read_text(encoding="utf-8-sig")

    for token in (
        "function lg",
        "function ld",
        "function ff",
        "function pad",
        "MICRO_CONFIG_HOME",
        "MICRO_TRUECOLOR",
        "WT_SESSION",
        "scratchpad.md",
        "completion -s powershell",
    ):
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
    ign = (REPO_ROOT / "home" / ".chezmoiignore").read_text(encoding="utf-8")
    assert ".config/scoop/config.json" in ign
    assert "AppData/Roaming/Vencord/settings/settings.json" in ign


def test_micro_notepad_settings_and_scoop_package():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    apps = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    assert apps.get("micro") == "main"

    cfg_path = REPO_ROOT / "home" / "dot_config" / "micro" / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["colorscheme"] == "rose-pine-nebula"
    assert cfg["autosave"] == 2
    assert cfg["ruler"] is False
    assert cfg["scrollbar"] is False
    assert cfg["softwrap"] is True
    assert cfg["wordwrap"] is True
    assert cfg["saveundo"] is True
    assert cfg["savecursor"] is True
    assert cfg["mkparents"] is True
    assert cfg["statusline"] is True


def test_bootstrap_fallback_and_readme_include_micro():
    pkg_count = len(json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))["apps"])
    bootstrap_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    assert 'Name = "micro"' in bootstrap_text
    assert f"all {pkg_count} CLI/desktop packages" in readme_text
    assert f"({pkg_count} packages)" in readme_text


def test_yazi_openers_use_unified_placeholders():
    yazi_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "yazi" / "config" / "yazi.toml"
    cfg = tomllib.loads(yazi_path.read_text(encoding="utf-8"))

    opener = cfg["opener"]
    edit_runs = [entry["run"] for entry in opener["edit"]]
    open_runs = [entry["run"] for entry in opener["open"]]

    assert "nvim %s" in edit_runs
    assert "code %s" in edit_runs
    assert 'start "" %s1' in open_runs

    for group_entries in opener.values():
        for entry in group_entries:
            cmd = entry["run"]
            assert "%*" not in cmd, f"Legacy Windows placeholder %* breaks Yazi 26+: {cmd}"
            assert "%1" not in cmd, f"Legacy Windows placeholder %1 breaks Yazi 26+: {cmd}"
            assert '"%s' not in cmd, f"Do not quote Yazi %s/%s1 placeholders manually: {cmd}"
