"""Validation tests for YASB Reborn status bar configuration and ecosystem integration."""

from __future__ import annotations

import json
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
YASB_DIR = REPO_ROOT / "home" / "dot_config" / "yasb"
CONFIG_PATH = YASB_DIR / "config.yaml"
STYLES_PATH = YASB_DIR / "styles.css"


def test_yasb_config_and_styles_exist_and_balanced():
    cfg = CONFIG_PATH.read_text(encoding="utf-8")
    css = STYLES_PATH.read_text(encoding="utf-8")

    assert "glazewm_workspaces" in cfg
    assert "glazewm.workspaces.GlazewmWorkspacesWidget" in cfg
    assert "yasb-bar" in cfg

    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert stripped.count("{") == stripped.count("}") and stripped.count("{") > 5


def test_yasb_replaces_zebar_across_glazewm_tacky_scoop_and_bootstrap():
    glaze = (REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl").read_text(encoding="utf-8")
    assert "YASB/yasb.exe" in glaze
    assert "taskkill /IM yasb.exe /F" in glaze
    assert 'window_process: {equals: "yasb"}' in glaze

    tacky = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    assert 'name: "yasb"' in tacky

    pkgs = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    names = {app["Name"] for app in pkgs["apps"]}
    assert "zebar" not in names

    bs = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "AmN.yasb" in bs
    assert "winget.json" in bs
    assert "apply-syszebar-preset.ps1" not in bs
    assert 'Name = "zebar"' not in bs


def test_yasb_waybar_lean_widgets_and_styles():
    cfg = CONFIG_PATH.read_text(encoding="utf-8")
    css = STYLES_PATH.read_text(encoding="utf-8")

    for widget_id, widget_type in (
        ("glazewm_tiling_direction", "glazewm.tiling_direction.GlazewmTilingDirectionWidget"),
        ("glazewm_binding_mode", "glazewm.binding_mode.GlazewmBindingModeWidget"),
        ("media", "yasb.media.MediaWidget"),
        ("cava", "yasb.cava.CavaWidget"),
        ("systray", "yasb.systray.SystrayWidget"),
        ("notifications", "yasb.notifications.NotificationsWidget"),
        ("dnd", "yasb.dnd.DndWidget"),
        ("wifi", "yasb.wifi.WifiWidget"),
        ("microphone", "yasb.microphone.MicrophoneWidget"),
        ("volume", "yasb.volume.VolumeWidget"),
    ):
        assert f'- "{widget_id}"' in cfg, f"Missing widget in bar layout: {widget_id}"
        assert widget_type in cfg, f"Missing widget type: {widget_type}"

    assert "hide_if_no_active: true" in cfg
    assert "hide_empty: true" in cfg
    assert "controls_hide: true" in cfg
    assert "show_in_popup: true" in cfg
    assert "show_unpinned: false" in cfg
    assert 'keys: "alt+n"' in cfg
    assert "{ethernet_icon}" not in cfg, "YASB WifiWidget uses {wifi_icon} placeholder inside ethernet_label"

    for selector in (
        ".glazewm-tiling-direction",
        ".glazewm-binding-mode",
        ".media-widget",
        ".cava-widget",
        ".systray",
        ".systray-popup",
        ".notification-widget",
        ".notification-menu",
        ".dnd-widget",
        ".wifi-widget",
        ".wifi-menu",
        ".microphone-widget",
        ".microphone-menu",
        ".volume-widget",
        ".audio-menu",
        ".media-menu",
    ):
        assert selector in css, f"Missing CSS selector: {selector}"


def test_yasb_media_positioned_left_after_workspaces():
    cfg = CONFIG_PATH.read_text(encoding="utf-8")

    left_match = re.search(r"      left:\n((?:        - .+\n)+)", cfg)
    center_match = re.search(r"      center:\n((?:        - .+\n)+)", cfg)
    assert left_match and center_match

    left_widgets = re.findall(r'- "([^"]+)"', left_match.group(1))
    center_widgets = re.findall(r'- "([^"]+)"', center_match.group(1))

    assert "media" in left_widgets
    assert left_widgets.index("media") > left_widgets.index("glazewm_workspaces")
    assert center_widgets == ["clock"]

    media_menu_match = re.search(r"      media_menu:\n((?:        .+\n)+)", cfg)
    assert media_menu_match and 'alignment: "left"' in media_menu_match.group(1)


def test_yasb_app_icons_thumbnail_and_status_badges(tmp_path):
    import importlib.util

    cfg = CONFIG_PATH.read_text(encoding="utf-8")
    css = STYLES_PATH.read_text(encoding="utf-8")

    assert "enabled_populated: false" in cfg
    assert "enabled_active: false" in cfg
    assert "show_thumbnail: true" in cfg
    assert '- "status_badges"' in cfg
    assert 'type: "yasb.custom.CustomWidget"' in cfg
    assert ".status-badges-widget" in css

    badges_py = YASB_DIR / "status_badges.py"
    assert badges_py.is_file()
    spec = importlib.util.spec_from_file_location("yasb_status_badges", badges_py)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    # Empty state -> empty output (YASB hide_empty hides pill completely)
    assert mod.format_badges(mod.collect_state(tmp_path)) == ""

    # Toggle caffeine ON -> CAFF pill appears; toggle OFF -> disappears
    assert mod.toggle_caffeine(tmp_path) is True
    assert "CAFF" in mod.format_badges(mod.collect_state(tmp_path))
    assert mod.toggle_caffeine(tmp_path) is False
    assert mod.format_badges(mod.collect_state(tmp_path)) == ""

    # Deep Work + Pomodoro countdown + Night Light active -> all rendered
    import datetime as dt
    now = dt.datetime(2026, 12, 30, 15, 0, 0, tzinfo=dt.timezone.utc)
    end_future = (now + dt.timedelta(minutes=24)).isoformat()
    (tmp_path / ".glzr" / "flow").mkdir(parents=True)
    (tmp_path / ".glzr" / "flow" / "deep-work-state.json").write_text(
        json.dumps({"Active": True, "PomodoroEndUtc": end_future}), encoding="utf-8"
    )
    (tmp_path / ".config" / "colors").mkdir(parents=True)
    (tmp_path / ".config" / "colors" / "nightlight.local.json").write_text('{"enabled": true, "kelvin": 4200}', encoding="utf-8")
    rendered = mod.format_badges(mod.collect_state(tmp_path, now_utc=now))
    assert "FOCUS 24m" in rendered and "4200K" in rendered

    # Standalone Pomodoro completed -> DONE badge
    end_past = (now - dt.timedelta(minutes=1)).isoformat()
    (tmp_path / ".glzr" / "flow" / "pomodoro-state.json").write_text(
        json.dumps({"Active": True, "EndUtc": end_past, "Notified": True}), encoding="utf-8"
    )
    done_txt = mod.format_badges(mod.collect_state(tmp_path, now_utc=now))
    assert "DONE" in done_txt

