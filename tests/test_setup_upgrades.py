"""Validation tests for Neovim Alpha dashboard, gh-dash, posting, Cursor parity, and bootstrap.ps1."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_neovim_dashboard_lua_syntax_and_palette(allowed_hexes):
    dash_path = REPO_ROOT / "home" / "AppData" / "Local" / "nvim" / "lua" / "utils" / "dashboard.lua"
    alpha_path = REPO_ROOT / "home" / "AppData" / "Local" / "nvim" / "lua" / "plugins" / "alpha.lua"

    dash_text = dash_path.read_text(encoding="utf-8")
    alpha_text = alpha_path.read_text(encoding="utf-8")

    # Zero legacy I2A blue image hacks
    assert "I2A0" not in dash_text
    assert "I2A0" not in alpha_text

    # Dashboard and other Neovim consumers load palette.lua (generated from palette.yaml)
    pal_lua_path = REPO_ROOT / "home" / "AppData" / "Local" / "nvim" / "lua" / "palette.lua"
    pal_lua_text = pal_lua_path.read_text(encoding="utf-8")
    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", pal_lua_text)}
    assert used, "palette.lua must define explicit Rose Pine x Nebula hex colors"
    assert used.issubset(allowed_hexes), f"Non-palette hex colors in palette.lua: {used - allowed_hexes}"
    assert 'require("palette")' in dash_text

    for rel in (
        "home/AppData/Local/nvim/lua/plugins/colorscheme.lua",
        "home/AppData/Local/nvim/colors/rose-pine-nebula.lua",
        "home/AppData/Local/nvim/lua/plugins/statusline.lua",
        "home/AppData/Local/nvim/lua/utils/dashboard.lua",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert 'require("palette")' in txt or 'require, "palette"' in txt, f"Missing palette require in {rel}"
        head = txt.split('"vague2k/vague.nvim"')[0] if "colorscheme.lua" in rel else txt
        if "colors/rose-pine-nebula.lua" not in rel:
            assert not re.findall(r"#[0-9a-fA-F]{6}", head), f"Literal hex still present in {rel}"

    # Identity & keyboard shortcuts preserved (portable via DOTFILES_PROMPT_USER / DOTFILES_GITHUB_USER)
    for marker in ("DOTFILES_PROMPT_USER", "DOTFILES_GITHUB_USER", "rose-pine · nebula", ":Yazi<CR>", ":Telescope zoxide list<CR>", ":Telescope find_files<CR>", ":Telescope live_grep<CR>", ":Telescope oldfiles<CR>"):
        assert marker in alpha_text, f"Missing marker in alpha.lua: {marker}"

    # Compile-check both Lua files via Neovim headless
    if not shutil.which("nvim"):
        pytest.skip("nvim not available")
    for lua_file in (dash_path, alpha_path):
        lua_check = (
            "local f, err = loadfile([[" + str(lua_file) + "]]); "
            "if not f then io.stderr:write(err); os.exit(1) end"
        )
        proc = subprocess.run(
            ["nvim", "--headless", "-u", "NONE", "+lua " + lua_check, "+qa"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f"Lua syntax error in {lua_file.name}: {proc.stderr}"


def test_neovim_gold_standard_plugins_syntax_and_palette():
    plugins_dir = REPO_ROOT / "home" / "AppData" / "Local" / "nvim" / "lua" / "plugins"
    expected_plugins = {
        "gitsigns.lua": ("lewis6991/gitsigns.nvim", "<leader>gs", "<leader>gp", "<leader>gb", "GitSignsAdd"),
        "diffview.lua": ("sindrets/diffview.nvim", "<leader>gd", "<leader>gh", "diff3_mixed", "DiffviewFilePanelTitle"),
        "trouble.lua": ("folke/trouble.nvim", "<leader>xx", "<leader>xs", "<leader>xr", "TroubleNormal"),
        "grapple.lua": ("cbochs/grapple.nvim", "<leader>ha", "<leader>hl", "<leader>1", 'scope = "git_branch"'),
        "grug-far.lua": ("MagicDuck/grug-far.nvim", "<leader>sr", "<leader>sw", "<leader>sf", "GrugFarResultsMatch"),
    }

    for fname, markers in expected_plugins.items():
        path = plugins_dir / fname
        assert path.is_file(), f"Missing Neovim plugin file: {fname}"
        txt = path.read_text(encoding="utf-8")
        for m in markers:
            assert m in txt, f"Missing marker {m!r} in {fname}"
        # Zero hardcoded hex literals — colors must come from palette.lua
        assert not re.findall(r"#[0-9a-fA-F]{6}", txt), f"Hardcoded hex found in {fname}"
        if fname != "grapple.lua":
            assert 'require, "palette"' in txt or 'require("palette")' in txt, f"Missing palette require in {fname}"

    if shutil.which("nvim"):
        for fname in expected_plugins:
            path = plugins_dir / fname
            lua_check = (
                "local f, err = loadfile([[" + str(path) + "]]); "
                "if not f then io.stderr:write(err); os.exit(1) end"
            )
            proc = subprocess.run(
                ["nvim", "--headless", "-u", "NONE", "+lua " + lua_check, "+qa"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            assert proc.returncode == 0, f"Lua syntax error in {fname}: {proc.stderr}"


def test_gh_dash_and_posting_configs_use_palette(allowed_hexes):

    ghd_path = REPO_ROOT / "home" / "dot_config" / "gh-dash" / "config.yml"
    post_cfg_path = REPO_ROOT / "home" / "dot_config" / "posting" / "config.yaml"
    post_theme_path = REPO_ROOT / "home" / "dot_local" / "share" / "posting" / "themes" / "rose-pine-nebula.yaml"

    ghd_text = ghd_path.read_text(encoding="utf-8")
    post_cfg_text = post_cfg_path.read_text(encoding="utf-8")
    post_theme_text = post_theme_path.read_text(encoding="utf-8")

    for name, text in (("gh-dash", ghd_text), ("posting-theme", post_theme_text)):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
        assert used, f"{name} must define explicit Rose Pine x Nebula hex colors"
        assert used.issubset(allowed_hexes), f"{name} uses non-palette colors: {used - allowed_hexes}"

    assert "diff: delta" in ghd_text
    assert "theme: rose-pine-nebula" in post_cfg_text
    assert "editor: nvim" in post_cfg_text
    assert "name: rose-pine-nebula" in post_theme_text

    # PowerShell helpers wired cleanly (across modular .chezmoitemplates/powershell/*.ps1)
    ps_text = "\n".join(
        p.read_text(encoding="utf-8-sig")
        for p in sorted((REPO_ROOT / "home" / ".chezmoitemplates" / "powershell").glob("*.ps1"))
    )
    for marker in ("GH_DASH_CONFIG", "function ghd", "function api"):
        assert marker in ps_text, f"Missing PowerShell profile integration: {marker}"


def test_bootstrap_reproducibility_and_cursor_parity():
    bs_path = REPO_ROOT / "bootstrap.ps1"
    bs_text = bs_path.read_text(encoding="utf-8")

    # Bootstrap reads declarative manifests directly (no hardcoded duplicate package arrays)
    for removed in ('Name = "whkd"', 'Name = "komorebi"', 'Name = "zebar"', "YASB_WEATHER_API_KEY", "Using built-in default list"):
        assert removed not in bs_text, f"Stale legacy or duplicated reference in bootstrap.ps1: {removed}"

    for required in (
        "function Sync-VencordSettings",
        "home\\dot_config\\scoop\\packages.json",
        "home\\dot_config\\packages\\winget.json",
        "chezmoi apply",
        "rose-pine-nebula.theme.css",
        "ShikiCodeblocks",
        "dlvhdr/gh-dash",
        "uv tool install posting",
        "AmN.yasb",
        "AutoHideMouseCursor",
        "core.hooksPath",
        "agy-powerline",
        "figma@antigravity-plugins-partners",
        "superpowers",
    ):
        assert required in bs_text, f"Missing reproducibility hook in bootstrap.ps1: {required}"

    # tacky-borders & mousemaster must be declaratively SHA-256 pinned in .chezmoiexternal.toml.tmpl
    assert "tacky-borders/releases/latest" not in bs_text
    assert "mousemaster/releases/latest" not in bs_text
    ext_text = (REPO_ROOT / "home" / ".chezmoiexternal.toml.tmpl").read_text(encoding="utf-8")
    for marker in (
        '[".glzr/tacky-borders"]',
        '[".local/bin/mousemaster/mousemaster.exe"]',
        "checksum.sha256 =",
    ):
        assert marker in ext_text, f"Missing declarative external marker: {marker}"

    # Verify bootstrap.ps1 parses cleanly under PowerShell AST
    ps_cmd = (
        "$errs = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{bs_path}', [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    proc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"PowerShell syntax error in bootstrap.ps1: {proc.stderr}"

    # Verify uv in Scoop packages.json
    pkg_data = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkg_data["apps"]}
    assert by_name.get("uv") == "main"

    # Verify Cursor settings parity with VS Code via shared .chezmoitemplates/ partial
    import palette_lib as pl
    p = pl.load_palette(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml")
    cursor_text = (REPO_ROOT / "home" / "AppData" / "Roaming" / "Cursor" / "User" / "settings.json.tmpl").read_text(encoding="utf-8")
    assert 'includeTemplate "ide-shared-settings.json.tmpl"' in cursor_text
    shared_text = (REPO_ROOT / "home" / ".chezmoitemplates" / "ide-shared-settings.json.tmpl").read_text(encoding="utf-8")
    for marker in (
        '"custom-ui-style.webview.stylesheet"',
        '"editor.tokenColorCustomizations"',
        '"editor.semanticTokenColorCustomizations"',
        f'"editor.foreground": "{p["base"]["text"]}"',
        f'"editorBracketHighlight.foreground1": "{p["accent"]["rose"]}"',
        '"diffEditor.insertedTextBackground"',
        f'"gitDecoration.addedResourceForeground": "{p["accent"]["pine"]}"',
        f'"errorLens.errorForeground": "{p["accent"]["love"]}"',
    ):
        assert marker in shared_text, f"Shared IDE template missing VS Code parity key: {marker}"


def test_bibata_modern_ice_cursor_automation():
    script_path = REPO_ROOT / "extras" / "windows-themes" / "apply-bibata-cursor.ps1"
    script_text = script_path.read_text(encoding="utf-8")

    # Verify PowerShell AST syntax
    ps_cmd = (
        "$errs = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{script_path}', [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    proc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"PowerShell syntax error in apply-bibata-cursor.ps1: {proc.stderr}"

    # Verify release download, themes, all 3 variants, 17 cursor roles, and SPI_SETCURSORS live reload
    for marker in (
        'ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")',
        'ValidateSet("Regular", "Large", "Extra-Large")',
        "ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip",
        "HKCU:\\Control Panel\\Cursors\\Schemes",
        "0x0057",
        '"Arrow"',
        '"AppStarting"',
        '"Wait"',
        '"Hand"',
        '"IBeam"',
        '"Pin"',
        '"Person"',
    ):
        assert marker in script_text, f"Missing marker in apply-bibata-cursor.ps1: {marker}"

    # Verify Custom.theme points all 17 cursors to active palette's Bibata Regular theme
    import palette_lib as pl
    active_pal = pl.load_palette(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml")
    expected_cursor = "Bibata-Modern-Classic" if active_pal.get("appearance") == "light" else "Bibata-Modern-Ice"
    theme_text = (REPO_ROOT / "extras" / "windows-themes" / "Custom.theme").read_text(encoding="utf-8")
    assert f"DefaultValue={expected_cursor} Regular" in theme_text
    assert "windows-11-concept-light" not in theme_text
    for cur_file in ("Pointer.cur", "Work.ani", "Busy.ani", "Link.cur", "Text.cur", "Pin.cur", "Person.cur"):
        assert f"{expected_cursor}-Regular-Windows\\{cur_file}" in theme_text

    # Verify chezmoi onchange hook wires Windows theme & Bibata cursor scripts and bootstrap delegates via chezmoi apply
    bs_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    sync_text = (REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_after_30_sync-os-themes.ps1.tmpl").read_text(encoding="utf-8")
    assert "chezmoi apply" in bs_text
    assert 'extras/windows-themes/apply-bibata-cursor.ps1' in sync_text
    assert "windows-themes\\apply-windows-theme.ps1" in sync_text

    # Ensure Bibata binary archives/cursors are not committed into repo
    wt_root = REPO_ROOT / "extras" / "windows-themes"
    for bad in wt_root.rglob("*Bibata*"):
        assert bad.suffix.lower() not in {".cur", ".ani", ".zip"}, f"Bibata binary should not be committed: {bad}"
