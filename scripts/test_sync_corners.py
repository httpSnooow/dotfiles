"""Validation tests for square/rounded corner toggle (scripts/sync_corners.py)."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys
import xml.etree.ElementTree as ET

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_corners as sc  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _copy_minimal_repo(dst: pathlib.Path) -> None:
    """Copy every file needed by sync_corners.py and sync_palette.py into tmp_path."""
    rels = [sc.STATE_REL, "home/dot_config/colors/palette.yaml"]
    rels.extend(t.rel for t in sc.TARGETS)
    for rel in dict.fromkeys(rels):
        src = REPO_ROOT / rel
        if src.is_file():
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out)


def test_corners_state_valid_and_in_sync():
    style = sc.load_corner_style(REPO_ROOT)
    assert style in sc.VALID_STYLES
    assert sc.main(["--root", str(REPO_ROOT), "--check"]) == 0


def test_corners_square_rounded_byte_for_byte_roundtrip(tmp_path: pathlib.Path):
    _copy_minimal_repo(tmp_path)

    # Normalize starting point to rounded
    assert sc.main(["--root", str(tmp_path), "--set", "rounded"]) == 0
    assert sc.load_corner_style(tmp_path) == "rounded"
    assert sc.main(["--root", str(tmp_path), "--check"]) == 0
    rounded_snapshot = {t.rel: (tmp_path / t.rel).read_bytes() for t in sc.TARGETS}

    # Toggle to square
    assert sc.main(["--root", str(tmp_path), "--toggle"]) == 0
    assert sc.load_corner_style(tmp_path) == "square"
    assert sc.main(["--root", str(tmp_path), "--check"]) == 0

    # Assert every single target transformed to square cleanly
    glaze = (tmp_path / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    assert glaze.count('style: "square"') == 2
    assert 'style: "rounded"' not in glaze

    tacky = (tmp_path / "home/dot_config/tacky-borders/config.yaml").read_text(encoding="utf-8")
    assert "\n  border_radius: Square\n" in tacky
    assert tacky.count("\n    border_radius: Square\n") == 2

    yasb_css = (tmp_path / "home/dot_config/yasb/styles.css").read_text(encoding="utf-8")
    assert "border-radius: 10px;" not in yasb_css
    assert "border-radius: 8px;" not in yasb_css
    assert yasb_css.count("border-radius: 0px;") == 7

    yasb_cfg = (tmp_path / "home/dot_config/yasb/config.yaml").read_text(encoding="utf-8")
    assert "round_corners: true" not in yasb_cfg
    assert yasb_cfg.count("        round_corners: false") == 4

    winanim = json.loads((tmp_path / "home/dot_glzr/window-animations/config.json").read_text(encoding="utf-8"))
    assert winanim["roundedCorners"] is False

    flow_text = (tmp_path / "extras/flow-launcher/Themes/Rose Pine Nebula.xaml").read_text(encoding="utf-8")
    assert ET.fromstring(flow_text).tag.endswith("ResourceDictionary")
    assert '<CornerRadius x:Key="ItemRadius">0</CornerRadius>' in flow_text
    assert 'Property="CornerRadius" Value="12"' not in flow_text
    assert 'Property="CornerRadius" Value="8"' not in flow_text
    assert 'Property="CornerRadius" Value="10"' not in flow_text

    copyq_css = (tmp_path / "home/dot_config/copyq/nebula-items.css").read_text(encoding="utf-8")
    assert copyq_css.count("border-radius: 0px;") == 5

    copyq_ini = (tmp_path / "home/dot_config/copyq/rose-pine-nebula.ini").read_text(encoding="utf-8")
    assert "border-radius: 6px" not in copyq_ini
    assert "border-radius: 8px" not in copyq_ini
    main_win = re.search(r"QMainWindow#MainWindow\s*\{([^}]*)\}", copyq_ini)
    assert main_win and "border-radius" not in main_win.group(1)

    wh = json.loads((tmp_path / "extras/windhawk/windhawk-theme.json").read_text(encoding="utf-8"))
    assert "Radius=0" in wh["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-start-menu-styler"]["controlStyles"][0]["styles"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-settings-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=0" in wh["mods"]["windows-11-settings-styler"]["controlStyles"][2]["styles"]

    vencord = (tmp_path / "home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css").read_text(encoding="utf-8")
    assert "--rp-radius-scale: 0;" in vencord
    assert "border-radius: 50% !important;" in vencord

    vscode = (tmp_path / "home/dot_config/vscode/custom.css").read_text(encoding="utf-8")
    assert "--rp-radius-scale: 0;" in vscode
    assert "border-radius: 50% !important;" in vscode

    zen = (tmp_path / "home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-nebula.css").read_text(encoding="utf-8")
    assert "--rpn-radius-scale: 0;" in zen

    # Palette engine MUST stay in sync with every shared target while in square mode
    shared_palette_targets = [t for t in pt.TARGETS if (tmp_path / t.rel).is_file()]
    assert shared_palette_targets
    assert sp.main(["--root", str(tmp_path), "--check"], targets=shared_palette_targets) == 0

    # Toggle back to rounded -> exact byte-for-byte restoration on every file
    assert sc.main(["--root", str(tmp_path), "--toggle"]) == 0
    assert sc.load_corner_style(tmp_path) == "rounded"
    assert sc.main(["--root", str(tmp_path), "--check"]) == 0
    for target in sc.TARGETS:
        assert (tmp_path / target.rel).read_bytes() == rounded_snapshot[target.rel], (
            f"Roundtrip byte drift on {target.rel}"
        )


def test_windhawk_renderer_respects_square_and_rounded():
    p = pl.load_palette(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml")
    sq = json.loads(pt.render_windhawk_theme_json("", p, corner_style="square"))
    rd = json.loads(pt.render_windhawk_theme_json("", p, corner_style="rounded"))
    assert "Radius=0" in sq["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "Radius=10" in rd["mods"]["windows-11-notification-center-styler"]["styleConstants"]
    assert "CornerRadius=0" in sq["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]
    assert "CornerRadius=8" in rd["mods"]["windows-11-file-explorer-styler"]["controlStyles"][1]["styles"]


def test_palette_switcher_and_native_helpers_wired():
    glaze = (REPO_ROOT / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    assert 'bindings: ["alt+ctrl+t"]' not in glaze
    assert "glazewm-palette-switcher.exe" in glaze

    switcher = (REPO_ROOT / "home/dot_glzr/palette-switcher/src/SwitcherForm.cs").read_text(encoding="utf-8")
    for marker in ("sync_corners.py", "ToggleCornersAsync", "_cornerToggleRect", "Keys.B"):
        assert marker in switcher, f"SwitcherForm.cs missing corner toggle wiring: {marker}"

    for helper_rel in (
        "home/dot_glzr/power-menu/src/PowerMenuForm.cs",
        "home/dot_glzr/palette-switcher/src/SwitcherForm.cs",
        "home/dot_config/copyq/copyq-geom.c",
    ):
        src = (REPO_ROOT / helper_rel).read_text(encoding="utf-8")
        assert "corners.json" in src, f"{helper_rel} missing corners.json corner preference hook"


def test_deploy_home_glazewm_preserves_rendered_template_paths(tmp_path: pathlib.Path):
    _copy_minimal_repo(tmp_path)
    fake_home = tmp_path / "fake_home"
    glaze_dst = fake_home / ".glzr" / "glazewm" / "config.yaml"
    glaze_dst.parent.mkdir(parents=True, exist_ok=True)
    tmpl = (tmp_path / "home/dot_glzr/glazewm/config.yaml.tmpl").read_text(encoding="utf-8")
    rendered = tmpl.replace("{{ .chezmoi.homeDir }}", "C:/Users/tester").replace(
        "{{ .chezmoi.workingTree }}", "C:/Users/tester/.local/share/chezmoi"
    )
    glaze_dst.write_text(rendered, encoding="utf-8")

    sc._deploy_target(tmp_path, sc.TARGETS[0], "square", fake_home)
    out = glaze_dst.read_text(encoding="utf-8")
    assert "C:/Users/tester/.glzr" in out
    assert "{{ .chezmoi" not in out
    assert out.count('style: "square"') == 2
