"""Validation tests for YASB Reborn status bar configuration and ecosystem integration."""

from __future__ import annotations

import json
import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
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
        assert f'  {widget_id}:' in cfg, f"Missing widget in bar layout: {widget_id}"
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


def test_yasb_nebula_classic_layout_and_borderless_workspaces():
    classic_dir = REPO_ROOT / "extras" / "yasb" / "classic"
    cfg = (classic_dir / "config.yaml").read_text(encoding="utf-8")
    css = (classic_dir / "styles.css").read_text(encoding="utf-8")

    left_match = re.search(r"      left:\n((?:        - .+\n)+)", cfg)
    center_match = re.search(r"      center:\n((?:        - .+\n)+)", cfg)
    right_match = re.search(r"      right:\n((?:        - .+\n)+)", cfg)
    assert left_match and center_match and right_match

    left_widgets = re.findall(r'- "([^"]+)"', left_match.group(1))
    center_widgets = re.findall(r'- "([^"]+)"', center_match.group(1))
    right_widgets = re.findall(r'- "([^"]+)"', right_match.group(1))

    assert left_widgets == ["glazewm_workspaces", "glazewm_tiling_direction", "glazewm_binding_mode", "media", "cava"]
    assert center_widgets == ["clock", "compact_clock", "compact_battery"]
    assert right_widgets == ["systray", "wifi", "volume", "memory", "cpu", "battery", "open_meteo"]
    assert "    layouts:\n" in cfg
    assert '      center:\n        alignment: "center"\n        stretch: false\n' in cfg

    ws_section = css.split("/* Workspaces GlazeWM", 1)[1].split("/* Ícones semânticos", 1)[0]
    assert "border: 1px" not in ws_section
    assert ws_section.count("border: none;") >= 4


def test_yasb_accelerator_layout():
    cfg = CONFIG_PATH.read_text(encoding="utf-8")

    left_match = re.search(r"      left:\n((?:        - .+\n)+)", cfg)
    center_match = re.search(r"      center:\n((?:        - .+\n)+)", cfg)
    assert left_match and center_match

    left_widgets = re.findall(r'- "([^"]+)"', left_match.group(1))
    center_widgets = re.findall(r'- "([^"]+)"', center_match.group(1))

    assert left_widgets == ["media", "palette"]
    assert center_widgets == ["clock", "compact_battery", "glazewm_workspaces"]
    right = cfg.split("      right:\n", 1)[1].split("\nwidgets:", 1)[0]
    assert re.findall(r'- "([^"]+)"', right) == ["volume", "battery", "bluetooth", "wifi"]
    assert 'on_left: "exec pythonw %USERPROFILE%/.config/yasb/toggle_mode.py"' in cfg
    assert 'on_right: "toggle_calendar"' in cfg

    media_menu_match = re.search(r"      media_menu:\n((?:        .+\n)+)", cfg)
    assert media_menu_match and 'alignment: "left"' in media_menu_match.group(1)


def test_yasb_app_icons_thumbnail_and_status_badges(tmp_path):
    import importlib.util

    cfg = CONFIG_PATH.read_text(encoding="utf-8")
    css = STYLES_PATH.read_text(encoding="utf-8")

    assert "enabled_populated: false" in cfg
    assert "enabled_active: false" in cfg
    assert "show_thumbnail: false" in cfg
    assert "  status_badges:" in cfg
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


def test_yasb_toggle_round_trip(tmp_path):
    import runpy

    toggle = runpy.run_path(str(YASB_DIR / "toggle_mode.py"))["toggle"]
    mode = tmp_path / "mode.css"
    toggle(mode)
    assert mode.read_bytes() == (YASB_DIR / "minimal.css").read_bytes()
    toggle(mode)
    assert mode.read_bytes() == (YASB_DIR / "create_mode.css").read_bytes()


def test_switch_bar_preserves_mode_and_palette(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    import palette_runtime as pr
    import sync_corners as sc
    import yasb_bar as bar

    dst = tmp_path / ".config/yasb"
    dst.mkdir(parents=True)
    mode = dst / "mode.css"
    mode.write_bytes((YASB_DIR / "minimal.css").read_bytes())
    assert pr.active_bar(tmp_path) == "accelerator"
    bar.switch("classic", tmp_path)
    assert pr.active_bar(tmp_path) == "classic"
    assert '        - "systray"' in (dst / "config.yaml").read_text(encoding="utf-8")
    for name in ("config.yaml", "styles.css"):
        rel = f"home/dot_config/yasb/{name}"
        source = pr.render_active_palette_source(REPO_ROOT, rel, tmp_path)[0]
        assert source == (dst / name).read_text(encoding="utf-8")
        corners = sc.render_yasb_config if name == "config.yaml" else sc.render_yasb_styles
        assert corners(corners(source, "square"), "rounded") == source
    assert pr.filter_non_local_drift(REPO_ROOT, tmp_path, [".config/yasb/config.yaml", ".config/yasb/styles.css"]) == []
    targets = [t for t in pr.pt.TARGETS if t.rel.startswith("home/dot_config/yasb/")]
    assert pr.apply_runtime(REPO_ROOT, "gruvbox-dark", home_dir=tmp_path, targets=targets, files_only=True, write_state=True) == 0
    assert '        - "systray"' in (dst / "config.yaml").read_text(encoding="utf-8")
    assert "--icon-rose: #fe8019" in (dst / "styles.css").read_text(encoding="utf-8")
    classic = (dst / "config.yaml").read_bytes()
    (dst / "config.yaml").write_bytes(CONFIG_PATH.read_bytes())
    (dst / "styles.css").write_bytes(STYLES_PATH.read_bytes())
    bar.switch("restore", tmp_path)
    assert (dst / "config.yaml").read_bytes() == classic
    assert "--icon-rose: #fe8019" in (dst / "styles.css").read_text(encoding="utf-8")
    bar.switch("next", tmp_path)
    assert pr.active_bar(tmp_path) == "accelerator"
    assert '        - "palette"' in (dst / "config.yaml").read_text(encoding="utf-8")
    assert mode.read_bytes() == (YASB_DIR / "minimal.css").read_bytes()


def test_bar_menu_tracks_local_palette_variant_and_corners(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    import palette_lib as pl
    import palette_runtime as pr
    import sync_corners as sc
    import yasb_bar as bar

    presets = pr.list_presets(REPO_ROOT)
    assert presets
    (tmp_path / ".config/colors").mkdir(parents=True)
    for preset in presets:
        for variant in ("dark", "light"):
            pr.write_local_preset(preset.stem, tmp_path, variant=variant)
            palette = pl.load_palette(preset, variant=variant)
            for style in ("rounded", "square"):
                sc.write_corner_style(style, tmp_path)
                theme = bar.menu_theme(tmp_path)
                assert theme.rounded == (style == "rounded")
                assert theme.background == palette["base"]["background"]
                assert theme.surface == palette["base"]["surface"]
                for bg in (theme.background, theme.surface):
                    assert pl.contrast_ratio(theme.text, bg) >= 4.5
                    assert pl.contrast_ratio(theme.accent, bg) >= 4.5
                assert pl.contrast_ratio(theme.hint, theme.background) >= 4.5
                rose = palette["accent"]["rose"]
                if min(pl.contrast_ratio(rose, bg) for bg in (theme.background, theme.surface)) >= 4.5:
                    assert theme.accent == rose


def test_focus_widget_round_trip_preserves_existing_config(tmp_path):
    from desktop import focus_yasb

    config = tmp_path / ".config/yasb/config.yaml"
    config.parent.mkdir(parents=True)
    original = b"\xef\xbb\xbf" + CONFIG_PATH.read_text(encoding="utf-8").replace("\n", "\r\n").encode() + b"# local\r\n"
    config.write_bytes(original)
    for _ in range(2):
        focus_yasb.apply(tmp_path, True)
    content = config.read_text(encoding="utf-8")
    assert content.count('        - "focus_window"') == 1
    assert content.count("yasb.active_window.ActiveWindowWidget") == 1
    assert 'label: "{win[app_name]' in content
    assert 'label_alt: "{win[title]}"' in content
    assert "monitor_exclusive: true" in content
    assert "label_icon: true" in content
    assert "max_length: " in content
    assert 'on_left: "toggle_label"' in content.split("  focus_window:\n")[1].split("\n\n")[0]
    assert not config.with_name("bar.local").exists()
    focus_yasb.apply(tmp_path, False)
    assert config.read_bytes() == original


def test_focus_widget_tracks_local_preference_and_drift_across_presets(tmp_path):
    import palette_runtime as pr
    import yasb_bar as bar

    config = tmp_path / ".config/yasb/config.yaml"
    config.parent.mkdir(parents=True)
    state = tmp_path / ".config/focus.local.json"
    state.write_text('{"Yasb":true}', encoding="utf-8-sig")
    targets = [t for t in pr.pt.TARGETS if t.rel.startswith("home/dot_config/yasb/")]
    for style in bar.PRESETS:
        bar.switch(style, tmp_path)
        assert '"focus_window"' in config.read_text(encoding="utf-8")
        assert pr.apply_runtime(REPO_ROOT, "gruvbox-dark", home_dir=tmp_path, targets=targets, files_only=True, write_state=True) == 0
        assert config.read_text(encoding="utf-8").count('"focus_window"') == 1
        assert pr.filter_non_local_drift(REPO_ROOT, tmp_path, [".config/yasb/config.yaml"]) == []
    for malformed in ('{"Yasb":false}', '{"Yasb":"false"}', "[]", "{", '{"Yasb":true}' + " " * 4096):
        state.write_text(malformed, encoding="utf-8")
        bar.switch("restore", tmp_path)
        assert "focus_window" not in config.read_text(encoding="utf-8")


def test_focus_widget_rejects_conflicting_edits(tmp_path):
    import pytest

    from desktop import focus_yasb

    config = tmp_path / ".config/yasb/config.yaml"
    config.parent.mkdir(parents=True)
    original = CONFIG_PATH.read_bytes() + b"\n  focus_window: {}\n"
    config.write_bytes(original)
    with pytest.raises(ValueError):
        focus_yasb.apply(tmp_path, True)
    assert config.read_bytes() == original


def test_focus_widget_ignores_missing_config_when_disabled(tmp_path):
    from desktop import focus_yasb

    focus_yasb.apply(tmp_path, False)
    assert not (tmp_path / ".config/yasb/config.yaml").exists()


def test_all_bar_presets_render_valid_palette_corners_and_zero_drift(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    import palette_lib as pl
    import palette_runtime as pr
    import sync_corners as sc
    import yasb_bar as bar
    import yaml

    assert len(bar.PRESETS) >= 9
    expected_new = {"islands", "glass", "macos", "catelier", "tonal", "dwm", "fluent"}
    assert expected_new.issubset(bar.PRESETS)

    dst = tmp_path / ".config/yasb"
    dst.mkdir(parents=True)
    (tmp_path / ".config/colors").mkdir(parents=True)
    pr.write_local_preset("gruvbox-dark", tmp_path)
    gruvbox = pl.load_palette(pr.resolve_preset_path(REPO_ROOT, "gruvbox-dark"))

    for key in bar.PRESETS:
        bar.switch(key, tmp_path)
        assert pr.active_bar(tmp_path) == key

        cfg_text = (dst / "config.yaml").read_text(encoding="utf-8")
        css_text = (dst / "styles.css").read_text(encoding="utf-8")

        # Valid YAML with no unresolved placeholders and required callbacks
        parsed = yaml.safe_load(cfg_text)
        assert isinstance(parsed, dict) and "bars" in parsed and "widgets" in parsed
        assert "syszebar-bar" in parsed["bars"]
        assert "{{" not in cfg_text and "}}" not in cfg_text
        assert "glazewm_workspaces" in parsed["widgets"]
        assert "glazewm-control-center.exe" in cfg_text
        assert "toggle_mode.py" in cfg_text

        # Valid balanced CSS with active palette colors and mode.css import
        stripped = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
        assert stripped.count("{") == stripped.count("}") and stripped.count("{") > 10
        assert "/* @palette-vars */" not in css_text
        assert '@import "mode.css";' in css_text
        assert gruvbox["accent"]["rose"].lower() in css_text.lower()
        focused_blocks = re.findall(r"\.glazewm-workspaces \.ws-btn\.focused[^{]*\{[^}]*\}", css_text)
        assert focused_blocks and any("var(--rose)" in b or "var(--icon-rose)" in b for b in focused_blocks)

        # Lossless rounded <-> square corner round-trip on both files
        for name, renderer in (("config.yaml", sc.render_yasb_config), ("styles.css", sc.render_yasb_styles)):
            rel = f"home/dot_config/yasb/{name}"
            source = pr.render_active_palette_source(REPO_ROOT, rel, tmp_path)[0]
            assert source == (dst / name).read_text(encoding="utf-8")
            squared = renderer(source, "square")
            assert renderer(squared, "rounded") == source

        # Zero false drift in rounded mode
        assert pr.filter_non_local_drift(REPO_ROOT, tmp_path, [".config/yasb/config.yaml", ".config/yasb/styles.css"]) == []

        # Zero false drift in square mode as well
        sc.write_corner_style("square", tmp_path)
        bar.switch("restore", tmp_path)
        assert pr.filter_non_local_drift(REPO_ROOT, tmp_path, [".config/yasb/config.yaml", ".config/yasb/styles.css"]) == []
        sc.write_corner_style("rounded", tmp_path)

    # Full `next` cycle visits every preset in order and wraps cleanly
    keys = list(bar.PRESETS)
    bar.switch(keys[0], tmp_path)
    visited = [pr.active_bar(tmp_path)]
    for _ in range(len(keys) - 1):
        visited.append(bar.switch("next", tmp_path))
    assert visited == keys
    assert bar.switch("next", tmp_path) == keys[0]

    # Invalid bar.local falls back cleanly to default ("accelerator")
    (dst / "bar.local").write_text("nonexistent-bar\n", encoding="utf-8")
    assert pr.active_bar(tmp_path) == "accelerator"


def test_new_bar_presets_adapt_to_light_variant(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    import palette_runtime as pr
    import yasb_bar as bar

    (tmp_path / ".config/yasb").mkdir(parents=True)
    (tmp_path / ".config/colors").mkdir(parents=True)
    pr.write_local_preset("rose-pine-nebula", tmp_path, variant="light")

    bar.switch("glass", tmp_path)
    cfg = (tmp_path / ".config/yasb/config.yaml").read_text(encoding="utf-8")
    assert "dark_mode: false" in cfg

