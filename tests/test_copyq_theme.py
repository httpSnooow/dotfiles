"""Validation tests for CopyQ Rose Pine x Nebula Hyprland theme and chezmoi integration."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
COPYQ_DIR = REPO_ROOT / "home" / "dot_config" / "copyq"
INI_PATH = COPYQ_DIR / "rose-pine-nebula.ini"
CSS_PATH = COPYQ_DIR / "nebula-items.css"
APPLY_PATH = COPYQ_DIR / "apply.ps1"


def _extract_all_rgb_hexes(text: str) -> set[str]:
    hexes = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", text)}
    for r, g, b in re.findall(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})", text):
        hexes.add(f"#{int(r):02x}{int(g):02x}{int(b):02x}")
    return hexes


def test_copyq_theme_uses_strict_palette_and_no_text_clipping_traps(palette, allowed_hexes):
    ini_text = INI_PATH.read_text(encoding="utf-8")
    css_text = CSS_PATH.read_text(encoding="utf-8")

    for label, text in (("rose-pine-nebula.ini", ini_text), ("nebula-items.css", css_text)):
        used = _extract_all_rgb_hexes(text)
        assert used, f"{label} must define explicit palette colors"
        unexpected = used - allowed_hexes
        assert not unexpected, f"{label} uses non-palette colors: {unexpected}"

    # Deep obsidian canvas + elevated surface search + iris match + rose accent
    assert f"bg={palette['base']['background']}" in ini_text
    assert f"alt_bg={palette['base']['background']}" in ini_text
    assert f"sel_bg={palette['base']['overlay']}" in ini_text
    assert f"edit_bg={palette['base']['surface']}" in ini_text
    assert f"find_fg={palette['accent']['iris']}" in ini_text
    assert f"num_fg={palette['base']['muted']}" in ini_text
    assert f"num_sel_fg={palette['accent']['rose']}" in ini_text
    assert f"notes_bg={palette['derived']['glass']}" in ini_text
    assert f"notes_fg={palette['base']['subtle']}" in ini_text
    assert "show_number=true" in ini_text
    assert "item_spacing=4" in ini_text
    assert "css_template_items=nebula-items" in ini_text

    # Guard against bare QTextEdit styling (ItemText inherits QTextEdit — breaks sizing & clips text!)
    assert "QTextEdit" not in ini_text, "Never style bare QTextEdit in CopyQ INI (breaks ItemText height)"
    assert "QTextEdit" not in css_text, "Never style bare QTextEdit in CopyQ items CSS"

    # Avoid opaque-HWND corner artifacts on QMainWindow#MainWindow (DWM rounds the HWND natively)
    main_win = re.search(r"QMainWindow#MainWindow\s*\{([^}]*)\}", ini_text)
    assert main_win, "Missing QMainWindow#MainWindow rule in rose-pine-nebula.ini"
    assert "border-radius" not in main_win.group(1), "QMainWindow#MainWindow should not set border-radius on opaque Windows HWND"

    # Balanced CSS braces and required item + preview dock selectors (dock receives nebula-items.css)
    stripped = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    assert stripped.count("{") == stripped.count("}")
    for selector in (
        "QListView#ClipboardBrowser",
        "QListView#ClipboardBrowser::item",
        "QListView#ClipboardBrowser::item:hover:!selected",
        "QListView#ClipboardBrowser::item:selected",
        "QDockWidget#dockWidgetItemPreview",
        "QDockWidget#dockWidgetItemPreview::title",
        "QDockWidget#dockWidgetItemPreview::close-button",
        "#item_preview",
        "ItemPinned",
    ):
        assert selector in css_text, f"Missing selector {selector} in nebula-items.css"

    # Item rows must keep padding: 0px so ItemDelegate sizeHint never clips ItemText
    item_rule = re.search(r"QListView#ClipboardBrowser::item\s*\{(.*?)\n\}", css_text, re.S)
    assert item_rule and "padding: 0px" in item_rule.group(1)


def test_copyq_apply_script_parses_and_sets_ergonomic_defaults():
    raw = APPLY_PATH.read_text(encoding="utf-8")
    for expected in (
        "'style', 'Fusion'",
        "'navigation_style', 1",
        "'frameless_window', true",
        "'transparency', 14",
        "'transparency_focused', 6",
        "Plugins/itemtext/use_rich_text', false",
        "Plugins/itemtext/max_height', 0",
        "copyq-geom.c",
        "Alt+Shift+V",
    ):
        assert expected in raw, f"Missing expected CopyQ setting in apply.ps1: {expected}"

    # Hotkey command must use compiled native helper, never cold PowerShell + Add-Type per press
    assert "WindowsPowerShell" not in raw, "Alt+Shift+V must not spawn powershell.exe on every press"
    assert (REPO_ROOT / "tools" / "copyq" / "copyq-geom.c").is_file()
    assert not list(COPYQ_DIR.rglob("*.c")), "Compilable C sources must live under tools/, not home/"
    assert not list(COPYQ_DIR.rglob("*.exe")), "Compiled binaries must not be stored inside chezmoi source"

    if not shutil.which("pwsh"):
        pytest.skip("pwsh not available")
    ps_cmd = (
        "$errs = $null; "
        "$raw = [Console]::In.ReadToEnd(); "
        "[void][System.Management.Automation.Language.Parser]::ParseInput($raw, [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    res = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", ps_cmd],
        input=raw,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"PowerShell AST error in apply.ps1: {res.stderr}"


def test_copyq_ecosystem_integration():
    glaze = (REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl").read_text(encoding="utf-8")
    assert 'window_process: {equals: "copyq"}' in glaze

    tacky = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    assert 'name: "copyq"' in tacky

    pkgs = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkgs["apps"]}
    assert by_name.get("copyq") == "extras"

    bs = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "packages.json" in bs

    tmpl = (REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_after_10_deploy-extras.ps1.tmpl").read_text(encoding="utf-8")
    assert 'dot_config/copyq/rose-pine-nebula.ini' in tmpl
    assert 'Test-ComponentChanged "copyq"' in tmpl


def test_copyq_geom_reads_border_color_dynamically_from_runtime_ini(tmp_path: pathlib.Path):
    copyq_c = REPO_ROOT / "tools" / "copyq" / "copyq-geom.c"
    c_src = copyq_c.read_text(encoding="utf-8")
    assert "resolve_border_color" in c_src
    assert r"\\.config\\copyq\\rose-pine-nebula.ini" in c_src
    assert "num_sel_fg=#" in c_src
    assert "(size_t)((buf + read) - hx) >= 6" in c_src
    assert "ctx.borderColorRef = resolve_border_color(" in c_src

    apply_src = APPLY_PATH.read_text(encoding="utf-8")
    # C# fallback inside apply.ps1 must also read num_sel_fg dynamically from rose-pine-nebula.ini
    fallback_idx = apply_src.index("copyq-geom-fallback.cs")
    fallback_block = apply_src[fallback_idx : apply_src.index("'@ | Set-Content", fallback_idx)]
    assert "rose-pine-nebula.ini" in fallback_block
    assert "num_sel_fg=#" in fallback_block

    gcc = shutil.which("gcc")
    if gcc:
        out_exe = tmp_path / "copyq-geom-test.exe"
        res = subprocess.run(
            [gcc, "-O2", "-mwindows", str(copyq_c), "-o", str(out_exe),
             "-luser32", "-lkernel32", "-ldwmapi", "-lws2_32"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, f"gcc failed:\n{res.stderr}"
        assert out_exe.is_file()
