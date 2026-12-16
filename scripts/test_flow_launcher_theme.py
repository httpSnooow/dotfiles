"""Validation tests for Flow Launcher Rose Pine x Nebula VS Code Ctrl+P theme and setup."""

from __future__ import annotations

import json
import pathlib
import re
import xml.etree.ElementTree as ET

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
FLOW_DIR = REPO_ROOT / "flow-launcher"
THEME_PATH = FLOW_DIR / "Themes" / "Rose Pine Nebula.xaml"
SETTINGS_PATH = FLOW_DIR / "Settings" / "Settings.json"
SHELL_PATH = FLOW_DIR / "Settings" / "Plugins" / "Flow.Launcher.Plugin.Shell" / "Settings.json"
EXPLORER_PATH = FLOW_DIR / "Settings" / "Plugins" / "Flow.Launcher.Plugin.Explorer" / "Settings.json"
WEBSEARCH_PATH = FLOW_DIR / "Settings" / "Plugins" / "Flow.Launcher.Plugin.WebSearch" / "Settings.json"
PALETTE_PATH = REPO_ROOT / "dot_config" / "colors" / "palette.yaml"


def _palette_hexes() -> set[str]:
    text = PALETTE_PATH.read_text(encoding="utf-8")
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}


def test_flow_launcher_xaml_valid_and_strict_palette():
    text = THEME_PATH.read_text(encoding="utf-8")

    # Must parse as valid XML/XAML
    root = ET.fromstring(text)
    assert root.tag.endswith("ResourceDictionary")

    # Theme metadata header required by Flow Launcher 2.x
    for header in ("Name: Rose Pine Nebula", "IsDark: True", "HasBlur: True"):
        assert header in text, f"Missing XAML theme header: {header}"

    # Every 6-digit RGB or 8-digit ARGB color's RGB suffix must come strictly from palette.yaml
    allowed = _palette_hexes()
    raw_colors = re.findall(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6})\b", text)
    assert raw_colors, "Theme XAML must define explicit colors"
    rgb_used = {f"#{c[-6:].lower()}" for c in raw_colors}
    unexpected = rgb_used - allowed
    assert not unexpected, f"Flow Launcher theme uses non-palette colors: {unexpected}"

    # Key VS Code Ctrl+P parity colors & structure must be present
    for expected_rgb in ("#0c0b0f", "#1a1720", "#26222f", "#6e6a86", "#908caa", "#f8f2f5", "#bea3c7"):
        assert expected_rgb in rgb_used, f"Missing expected palette RGB in theme: {expected_rgb}"

    for key in (
        'x:Key="ThemeBlurEnabled"',
        'x:Key="WindowBorderStyle"',
        'x:Key="QueryBoxBgStyle"',
        'x:Key="QueryBoxStyle"',
        'x:Key="HighlightStyle"',
        'x:Key="ItemSelectedBackgroundColor"',
        'x:Key="ItemBulletSelectedStyle"',
    ):
        assert key in text, f"Missing required Flow Launcher XAML key: {key}"


def test_flow_launcher_settings_and_plugins_parity():
    cfg = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))

    assert cfg["Hotkey"] == "Alt + Space"
    assert cfg["Theme"] == "Rose Pine Nebula"
    assert cfg["ColorScheme"] == "Dark"
    assert cfg["BackdropType"] == 1  # Acrylic
    assert cfg["QueryBoxFont"] == "JetBrainsMono NFP"
    assert cfg["ResultFont"] == "JetBrainsMono NFP"
    assert cfg["ResultSubFont"] == "JetBrainsMono NF"
    assert cfg["SelectNextItemHotkey2"] == "Ctrl + J"
    assert cfg["SelectPrevItemHotkey2"] == "Ctrl + K"
    assert cfg["SearchWindowScreen"] == "Cursor"
    assert cfg["SearchWindowAlign"] == "Center"
    assert cfg["LastQueryMode"] == "Empty"
    assert cfg["UseClock"] is False
    assert cfg["UseSound"] is False
    assert cfg["ShowHomePage"] is False

    shell_cfg = json.loads(SHELL_PATH.read_text(encoding="utf-8"))
    assert shell_cfg["Shell"] == 3  # Pwsh

    exp_cfg = json.loads(EXPLORER_PATH.read_text(encoding="utf-8"))
    assert exp_cfg["EditorPath"] == "code"
    assert exp_cfg["FolderEditorPath"] == "code"
    assert exp_cfg["ShellPath"] == "pwsh"
    assert exp_cfg["IndexSearchEngine"] == 1  # Everything
    assert exp_cfg["EverythingEnabled"] is True
    assert exp_cfg["WarnWindowsSearchServiceOff"] is False

    plugins = cfg["PluginSettings"]["Plugins"]
    assert plugins["525995402BEF4A8CA860D92F6D108092"]["ActionKeywords"] == ["{", "code"]
    assert plugins["F737A9223560B3C6833B5FFB8CDF78E5"]["ActionKeywords"] == ["*", "<"]
    assert "*" not in plugins["565B73353DBF4806919830B9202EE3BF"]["ActionKeywords"]

    ws_cfg = json.loads(WEBSEARCH_PATH.read_text(encoding="utf-8"))
    assert all(src["ActionKeyword"] != "*" for src in ws_cfg["SearchSources"]), (
        "WebSearch should not pollute global (*) queries"
    )


def test_flow_launcher_ecosystem_integration():
    # Scoop packages.json tracks extras/flow-launcher and extras/everything
    pkgs = json.loads((REPO_ROOT / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkgs["apps"]}
    assert by_name.get("flow-launcher") == "extras"
    assert by_name.get("everything") == "extras"

    # GlazeWM ignores Flow.Launcher floating palette and tracks cursor monitor focus
    # so apps spawned via Alt+Space or Alt+Enter land on the monitor under the cursor
    glaze = (REPO_ROOT / "dot_glzr" / "glazewm" / "config.yaml").read_text(encoding="utf-8")
    assert 'window_process: {equals: "Flow.Launcher"}' in glaze
    assert "focus_follows_cursor: true" in glaze

    # PowerToys Run disabled to avoid Alt+Space hotkey conflict
    pt = json.loads((REPO_ROOT / "powertoys" / "settings.json").read_text(encoding="utf-8"))
    assert pt["enabled"]["PowerToys Run"] is False

    # .chezmoiignore and bootstrap.ps1 handle flow-launcher/ cleanly
    ign = (REPO_ROOT / ".chezmoiignore").read_text(encoding="utf-8")
    assert "flow-launcher/**" in ign

    bs = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert 'Name = "flow-launcher"' in bs
    assert 'Name = "everything"' in bs
    assert "flow-launcher\\UserData" in bs
