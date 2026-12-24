"""Validation tests for Flameshot, PowerToys (ColorPicker/OCR), QuickLook, mpv, yt-dlp, Sioyek & Flow Launcher cheatsheet."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _hex_to_rgb_floats(hexcolor: str) -> str:
    r, g, b = (int(hexcolor[i : i + 2], 16) / 255.0 for i in (1, 3, 5))
    return f"{r:.3f} {g:.3f} {b:.3f}"


def test_flameshot_ini_uses_strict_palette(palette, allowed_hexes):
    ini_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "flameshot" / "flameshot.ini.tmpl"
    text = ini_path.read_text(encoding="utf-8")

    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", text)}
    assert used, "flameshot.ini must define explicit palette colors"
    assert used.issubset(allowed_hexes), f"flameshot.ini uses non-palette colors: {used - allowed_hexes}"

    assert f"uiColor={palette['accent']['rose']}" in text
    assert f"contrastUiColor={palette['base']['surface']}" in text
    assert f"drawColor={palette['accent']['love']}" in text
    assert "copyOnDoubleClick=true" in text
    assert "checkForUpdates=false" in text


def test_mpv_and_ytdlp_configs_borderless_vim_and_palette(palette, allowed_hexes):
    mpv_conf = (REPO_ROOT / "extras" / "mpv" / "mpv.conf").read_text(encoding="utf-8")
    mpv_input = (REPO_ROOT / "extras" / "mpv" / "input.conf").read_text(encoding="utf-8")
    osc_conf = (REPO_ROOT / "extras" / "mpv" / "script-opts" / "osc.conf").read_text(encoding="utf-8")
    ytdlp_conf = (REPO_ROOT / "extras" / "yt-dlp" / "yt-dlp.conf").read_text(encoding="utf-8")

    assert "border=no" in mpv_conf
    assert "save-position-on-quit=yes" in mpv_conf
    assert "ytdl-format=" in mpv_conf
    assert f"background-color='{palette['base']['background']}'" in mpv_conf
    assert f"osd-color='{palette['base']['text']}'" in mpv_conf

    raw_hexes = re.findall(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6})\b", mpv_conf)
    rgb_used = {f"#{c[-6:].lower()}" for c in raw_hexes}
    assert rgb_used.issubset(allowed_hexes), f"mpv.conf uses non-palette colors: {rgb_used - allowed_hexes}"

    for bind in ("h seek -5", "l seek 5", "j add volume -5", "k add volume 5", "SPACE cycle pause", "f cycle fullscreen"):
        assert bind in mpv_input, f"Missing Vim bind in mpv/input.conf: {bind}"

    assert "layout=slimbox" in osc_conf
    assert "--js-runtimes node" in ytdlp_conf


def test_sioyek_zathura_like_config_and_palette(palette):
    prefs = (REPO_ROOT / "extras" / "sioyek" / "prefs_user.config").read_text(encoding="utf-8")
    keys = (REPO_ROOT / "extras" / "sioyek" / "keys_user.config").read_text(encoding="utf-8")

    assert "startup_commands toggle_custom_color" in prefs
    assert f"custom_background_color {_hex_to_rgb_floats(palette['base']['background'])}" in prefs
    assert f"custom_text_color {_hex_to_rgb_floats(palette['base']['text'])}" in prefs
    assert f"status_bar_color {_hex_to_rgb_floats(palette['base']['surface'])}" in prefs
    assert f"search_highlight_color {_hex_to_rgb_floats(palette['accent']['foam'])}" in prefs

    for bind in ("move_down j", "move_up k", "toggle_custom_color i", "goto_toc t", "quit q"):
        assert bind in keys, f"Missing Vim bind in sioyek/keys_user.config: {bind}"


def test_powertoys_colorpicker_and_ocr_enabled():
    pt = json.loads((REPO_ROOT / "extras" / "powertoys" / "settings.json").read_text(encoding="utf-8"))
    assert pt["enabled"]["ColorPicker"] is True
    assert pt["enabled"]["TextExtractor"] is True
    assert pt["enabled"]["PowerToys Run"] is False

    cp = json.loads((REPO_ROOT / "extras" / "powertoys" / "ColorPicker" / "settings.json").read_text(encoding="utf-8"))
    assert cp["properties"]["copiedcolorrepresentation"] == "HEX"
    te = json.loads((REPO_ROOT / "extras" / "powertoys" / "TextExtractor" / "settings.json").read_text(encoding="utf-8"))
    assert te["name"] == "TextExtractor"


def test_flow_launcher_cheatsheet_plugin_and_extra_plugins():
    settings = json.loads((REPO_ROOT / "extras" / "flow-launcher" / "Settings" / "Settings.json").read_text(encoding="utf-8"))
    plugins = settings["PluginSettings"]["Plugins"]
    for pid, kw in (
        ("9B36CE6181FC47FBB597AA2C29CD9B0A", "col"),
        ("C04175CF5284406DAA9E30A85EC7DA76", "audio"),
        ("BB55C11CB9FB4AAF81B670D9FF0BFBEE", ":"),
        ("D87F82F1-5A19-46CC-B5CC-50430B2F77AB", "conv"),
        ("E4B8A1F0-7C3D-4E9A-9B2F-1A8D6C5E3B70", "kb"),
    ):
        assert pid in plugins, f"Missing plugin {pid} in Flow Launcher Settings.json"
        assert kw in plugins[pid]["ActionKeywords"]

    plugin_dir = REPO_ROOT / "extras" / "flow-launcher" / "Plugins" / "KeybindCheatsheet"
    meta = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    assert meta["ID"] == "E4B8A1F0-7C3D-4E9A-9B2F-1A8D6C5E3B70"
    assert meta["ActionKeyword"] == "kb"
    assert (plugin_dir / "icon.png").is_file()

    # Run JSON-RPC query directly against main.py
    payload = json.dumps({"method": "query", "parameters": ["scratchpad"]})
    proc = subprocess.run(
        [sys.executable, str(plugin_dir / "main.py"), payload],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    resp = json.loads(proc.stdout)
    assert resp["result"], "KeybindCheatsheet returned empty results for 'scratchpad'"
    assert any("scratchpad" in item["Title"].lower() for item in resp["result"])


def test_ecosystem_packages_wm_and_chezmoi_wiring():
    pkgs = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkgs["apps"]}
    for name, source in (
        ("flameshot", "extras"),
        ("mpv", "extras"),
        ("yt-dlp", "main"),
        ("sioyek", "extras"),
        ("quicklook", "extras"),
    ):
        assert by_name.get(name) == source, f"Missing {source}/{name} in packages.json"

    glaze = (REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl").read_text(encoding="utf-8")
    for token in (
        'window_process: {equals: "flameshot"}',
        'window_process: {equals: "QuickLook"}',
        'window_process: {equals: "PowerToys.ColorPickerUI"}',
        'window_process: {equals: "PowerToys.TextExtractor"}',
        "shell-exec flameshot gui",
        'bindings: ["print_screen"]',
        'bindings: ["ctrl+print_screen"]',
    ):
        assert token in glaze, f"Missing GlazeWM token: {token}"
    assert 'bindings: ["print"]' not in glaze, "GlazeWM parses bare 'print' as letter 'p'!"

    tb = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    for token in ('name: "mpv"', 'name: "flameshot"', 'name: "QuickLook"'):
        assert token in tb, f"Missing tacky-borders rule: {token}"

    assert (REPO_ROOT / ".chezmoiroot").read_text(encoding="utf-8").strip() == "home"
    for folder in ("mpv", "sioyek", "yt-dlp"):
        assert (REPO_ROOT / "extras" / folder).is_dir()
