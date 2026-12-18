"""Validation tests for Neovim Alpha dashboard, gh-dash, posting, Cursor parity, and bootstrap.ps1."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _palette_hexes() -> set[str]:
    text = (REPO_ROOT / "dot_config" / "colors" / "palette.yaml").read_text(encoding="utf-8")
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}


def test_neovim_dashboard_lua_syntax_and_palette():
    allowed = _palette_hexes()
    dash_path = REPO_ROOT / "AppData" / "Local" / "nvim" / "lua" / "utils" / "dashboard.lua"
    alpha_path = REPO_ROOT / "AppData" / "Local" / "nvim" / "lua" / "plugins" / "alpha.lua"

    dash_text = dash_path.read_text(encoding="utf-8")
    alpha_text = alpha_path.read_text(encoding="utf-8")

    # Zero legacy I2A blue image hacks
    assert "I2A0" not in dash_text
    assert "I2A0" not in alpha_text

    # Dashboard and other Neovim consumers load palette.lua (generated from palette.yaml)
    pal_lua_path = REPO_ROOT / "AppData" / "Local" / "nvim" / "lua" / "palette.lua"
    pal_lua_text = pal_lua_path.read_text(encoding="utf-8")
    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", pal_lua_text)}
    assert used, "palette.lua must define explicit Rose Pine x Nebula hex colors"
    assert used.issubset(allowed), f"Non-palette hex colors in palette.lua: {used - allowed}"
    assert 'require("palette")' in dash_text

    for rel in (
        "AppData/Local/nvim/lua/plugins/colorscheme.lua",
        "AppData/Local/nvim/colors/rose-pine-nebula.lua",
        "AppData/Local/nvim/lua/plugins/statusline.lua",
        "AppData/Local/nvim/lua/utils/dashboard.lua",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert 'require("palette")' in txt or 'require, "palette"' in txt, f"Missing palette require in {rel}"
        head = txt.split('"vague2k/vague.nvim"')[0] if "colorscheme.lua" in rel else txt
        if "colors/rose-pine-nebula.lua" not in rel:
            assert not re.findall(r"#[0-9a-fA-F]{6}", head), f"Literal hex still present in {rel}"

    # Identity & keyboard shortcuts preserved
    for marker in ("httpSnooow", "rose-pine · nebula", ":Yazi<CR>", ":Telescope zoxide list<CR>", ":Telescope find_files<CR>", ":Telescope live_grep<CR>", ":Telescope oldfiles<CR>"):
        assert marker in alpha_text, f"Missing marker in alpha.lua: {marker}"

    # Compile-check both Lua files via Neovim headless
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


def test_gh_dash_and_posting_configs_use_palette():
    allowed = _palette_hexes()

    ghd_path = REPO_ROOT / "dot_config" / "gh-dash" / "config.yml"
    post_cfg_path = REPO_ROOT / "dot_config" / "posting" / "config.yaml"
    post_theme_path = REPO_ROOT / "dot_local" / "share" / "posting" / "themes" / "rose-pine-nebula.yaml"

    ghd_text = ghd_path.read_text(encoding="utf-8")
    post_cfg_text = post_cfg_path.read_text(encoding="utf-8")
    post_theme_text = post_theme_path.read_text(encoding="utf-8")

    for name, text in (("gh-dash", ghd_text), ("posting-theme", post_theme_text)):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
        assert used, f"{name} must define explicit Rose Pine x Nebula hex colors"
        assert used.issubset(allowed), f"{name} uses non-palette colors: {used - allowed}"

    assert "diff: delta" in ghd_text
    assert "theme: rose-pine-nebula" in post_cfg_text
    assert "editor: nvim" in post_cfg_text
    assert "name: rose-pine-nebula" in post_theme_text

    # PowerShell helpers wired cleanly
    ps_text = (REPO_ROOT / "readonly_Documents" / "WindowsPowerShell" / "Microsoft.PowerShell_profile.ps1").read_text(encoding="utf-8-sig")
    for marker in ("GH_DASH_CONFIG", "function ghd", "function api"):
        assert marker in ps_text, f"Missing PowerShell profile integration: {marker}"


def test_bootstrap_reproducibility_and_cursor_parity():
    bs_path = REPO_ROOT / "bootstrap.ps1"
    bs_text = bs_path.read_text(encoding="utf-8")

    # Fallback Scoop list pruned of legacy packages and synced with uv / lazygit / lazydocker / flow-launcher
    for removed in ('Name = "whkd"', 'Name = "komorebi"', 'Name = "yasb"', "YASB_WEATHER_API_KEY"):
        assert removed not in bs_text, f"Stale legacy reference still in bootstrap.ps1: {removed}"

    for required in (
        "function Sync-VencordSettings",
        "rose-pine-nebula.theme.css",
        "ShikiCodeblocks",
        "dlvhdr/gh-dash",
        "uv tool install posting",
        'Name = "uv"',
        "agy-powerline",
        "figma@antigravity-plugins-partners",
        "superpowers",
    ):
        assert required in bs_text, f"Missing reproducibility hook in bootstrap.ps1: {required}"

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
    pkg_data = json.loads((REPO_ROOT / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkg_data["apps"]}
    assert by_name.get("uv") == "main"

    # Verify Cursor settings parity with VS Code
    cursor_text = (REPO_ROOT / "AppData" / "Roaming" / "Cursor" / "User" / "settings.json").read_text(encoding="utf-8")
    for marker in (
        '"custom-ui-style.webview.stylesheet"',
        '"editorBracketHighlight.foreground1": "#bea3c7"',
        '"diffEditor.insertedTextBackground"',
        '"gitDecoration.addedResourceForeground": "#9ccfd8"',
        '"errorLens.errorForeground": "#eb6f92"',
    ):
        assert marker in cursor_text, f"Cursor settings missing VS Code parity key: {marker}"
