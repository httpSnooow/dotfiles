"""Tests for scripts/palette_lib.py (palette schema, derivation, color formats)."""

from __future__ import annotations

import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import palette_lib as pl  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PALETTE_PATH = REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml"
PRESETS_DIR = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"
ROSE_PINE_PRESET = PRESETS_DIR / "rose-pine-nebula.yaml"

CORE_BASE = ("background", "surface", "overlay", "muted", "subtle", "text")
CORE_ACCENT = ("love", "gold", "rose", "pine", "foam", "iris")


def test_load_palette_current_core_tokens():
    p = pl.load_palette(PALETTE_PATH)
    for k in CORE_BASE:
        assert re.fullmatch(r"#[0-9a-f]{6}", p["base"][k])
    for k in CORE_ACCENT:
        assert re.fullmatch(r"#[0-9a-f]{6}", p["accent"][k])
    assert re.fullmatch(r"#[0-9a-f]{6}", p["extra"]["border_inactive"])
    assert p["derived_mode"] in pl.MODES


def test_all_presets_load_and_have_consistent_metadata():
    presets = sorted(PRESETS_DIR.glob("*.yaml"))
    assert len(presets) >= 8
    for preset in presets:
        p = pl.load_palette(preset)
        for k in CORE_BASE:
            assert re.fullmatch(r"#[0-9a-f]{6}", p["base"][k]), (preset.name, k)
        for k in CORE_ACCENT:
            assert re.fullmatch(r"#[0-9a-f]{6}", p["accent"][k]), (preset.name, k)
        for k in pl.ANSI_NAMES:
            assert re.fullmatch(r"#[0-9a-f]{6}", p["ansi"][k]), (preset.name, k)
        assert re.fullmatch(r"#[0-9a-f]{6}", p["extra"]["border_inactive"]), preset.name


def test_explicit_mode_preserves_rose_pine_derived_values():
    p = pl.load_palette(ROSE_PINE_PRESET)
    assert p["base"]["background"] == "#0c0b0f"
    assert p["accent"]["rose"] == "#bea3c7"
    assert p["extra"]["border_inactive"] == "#403d52"
    assert p["derived_mode"] == "explicit"
    assert p["derived"]["pine_bright"] == "#3e8fb0"
    assert p["derived"]["pine_dark"] == "#285d73"
    assert p["derived"]["rose_bright"] == "#d4bddb"
    assert p["derived"]["rose_dark"] == "#6f4b7c"
    assert p["derived"]["iris_dark"] == "#5c2a98"
    assert p["derived"]["text_strong"] == "#e0def4"
    assert p["derived"]["glass"] == "#141219"
    assert p["diff"] == {
        "add": "#16262f",
        "add_emph": "#214050",
        "delete": "#2d1a26",
        "delete_emph": "#4a2238",
    }
    assert p["chrome"] == {"close": "#ff5f56", "minimize": "#ffbd2e", "maximize": "#27c93f"}
    assert p["dawn"]["background"] == "#faf4ed"
    assert p["dawn"]["iris_border"] == "#907aa9"


def test_invalid_hex_raises_palette_error(tmp_path):
    bad = tmp_path / "palette.yaml"
    bad.write_text("base:\n  background:\n    hex: not-a-hex\n", encoding="utf-8")
    with pytest.raises(pl.PaletteError):
        pl.load_palette(bad)


def test_missing_core_token_raises_palette_error(tmp_path):
    bad = tmp_path / "palette.yaml"
    bad.write_text('derived_mode: explicit\nbase:\n  background:\n    hex: "#000000"\n', encoding="utf-8")
    with pytest.raises(pl.PaletteError):
        pl.load_palette(bad)


def test_invalid_derived_mode_raises(tmp_path):
    text = ROSE_PINE_PRESET.read_text(encoding="utf-8").replace("derived_mode: explicit", "derived_mode: bogus")
    bad = tmp_path / "palette.yaml"
    bad.write_text(text, encoding="utf-8")
    with pytest.raises(pl.PaletteError):
        pl.load_palette(bad)


def test_color_formats():
    assert pl.parse_hex("#BEA3C7") == (190, 163, 199)
    assert pl.to_hex((190, 163, 199)) == "#bea3c7"
    assert pl.fmt_rgb_triplet("#bea3c7") == "190, 163, 199"
    assert pl.fmt_rgba("#bea3c7", 0.16) == "rgba(190, 163, 199, 0.16)"
    assert pl.fmt_hex_alpha("#bea3c7", 0.16) == "#bea3c729"
    assert pl.fmt_argb("#bea3c7", 0.16) == "#29BEA3C7"
    assert pl.fmt_ansi_bg("#26222f") == "48;2;38;34;47"
    assert pl.fmt_ansi_fg("#26222f") == "38;2;38;34;47"
    assert pl.fmt_argb_obj("#1a1720") == {"A": 255, "R": 26, "G": 23, "B": 32}


def test_alpha_formats_match_current_repo_values():
    # existing repo values: #bea3c729 (0.16), #26222f88 (0.53), #E01A1720 (0.88), #B30C0B0F (0.70)
    assert pl.fmt_hex_alpha("#bea3c7", 0.16) == "#bea3c729"
    assert pl.fmt_hex_alpha("#26222f", 0x88 / 255) == "#26222f88"
    assert pl.fmt_argb("#1a1720", 0xE0 / 255) == "#E01A1720"
    assert pl.fmt_argb("#0c0b0f", 0xB3 / 255) == "#B30C0B0F"


def test_auto_mode_yields_valid_hexes():
    p = pl.load_palette(PALETTE_PATH, mode="auto")
    for name in ("glass", "pine_bright", "pine_dark", "rose_bright", "rose_dark", "iris_dark", "text_strong"):
        assert re.fullmatch(r"#[0-9a-f]{6}", p["derived"][name])
    for name in ("add", "add_emph", "delete", "delete_emph"):
        assert re.fullmatch(r"#[0-9a-f]{6}", p["diff"][name])
    assert p["derived_mode"] == "auto"
    # chrome/dawn are never derived
    assert p["chrome"]["close"] == "#ff5f56"


def test_per_token_auto_in_explicit_mode(tmp_path):
    text = ROSE_PINE_PRESET.read_text(encoding="utf-8")
    text = re.sub(r'(  glass:\s*\{ hex: )"#141219"', r'\1"auto"', text)
    f = tmp_path / "palette.yaml"
    f.write_text(text, encoding="utf-8")
    p = pl.load_palette(f)
    assert p["derived"]["glass"] == pl.derive(p, "derived.glass")
    assert p["derived"]["pine_bright"] == "#3e8fb0"  # untouched


def test_derive_extreme_palettes_stay_in_range():
    for bg, tx in (("#000000", "#ffffff"), ("#ffffff", "#000000")):
        core = {
            "base": {"background": bg, "surface": bg, "text": tx},
            "accent": {"love": tx, "pine": bg, "rose": tx, "iris": bg},
        }
        for name in (
            "derived.glass", "derived.pine_bright", "derived.pine_dark", "derived.rose_bright",
            "derived.rose_dark", "derived.iris_dark", "derived.text_strong", "diff.add", "diff.add_emph", "diff.delete", "diff.delete_emph",
        ):
            out = pl.derive(core, name)
            assert re.fullmatch(r"#[0-9a-f]{6}", out), (name, out)


def test_mix_and_shift_lightness():
    assert pl.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert pl.mix("#102030", "#102030", 0.7) == "#102030"
    assert pl.shift_lightness("#808080", 0.1) != "#808080"
    assert pl.shift_lightness("#ffffff", 0.5) == pl.shift_lightness("#ffffff", 0.9)  # clamped


def test_delta_e_known_distances():
    assert pl.delta_e("#0e0d12", "#0c0b0f") < 1.1
    assert pl.delta_e("#bea3c7", "#bea3c7") == 0
    assert pl.delta_e("#000000", "#ffffff") > 90


def test_write_metadata_is_idempotent_and_syncs_rgb(tmp_path):
    f = tmp_path / "palette.yaml"
    text = ROSE_PINE_PRESET.read_text(encoding="utf-8")
    f.write_text(text, encoding="utf-8")
    pl.write_metadata(f)
    assert f.read_text(encoding="utf-8") == text  # current metadata already consistent
    changed = text.replace('hex: "#0c0b0f"', 'hex: "#112233"', 1)
    f.write_text(changed, encoding="utf-8")
    pl.write_metadata(f)
    out = f.read_text(encoding="utf-8")
    assert 'rgb: "rgb(17, 34, 51)"' in out
    pl.write_metadata(f)
    assert f.read_text(encoding="utf-8") == out


def test_write_metadata_preserves_crlf(tmp_path):
    f = tmp_path / "palette.yaml"
    text = ROSE_PINE_PRESET.read_text(encoding="utf-8").replace('hex: "#0c0b0f"', 'hex: "#112233"', 1)
    crlf = text.replace("\r\n", "\n").replace("\n", "\r\n")
    f.write_bytes(crlf.encode("utf-8"))
    assert pl.write_metadata(f) is True
    raw = f.read_bytes()
    assert b"\r\n" in raw
    assert raw.replace(b"\r\n", b"").find(b"\n") == -1
    assert b'rgb: "rgb(17, 34, 51)"' in raw


def test_rose_pine_preset_matches_baseline():
    """Pin the baseline Rosé Pine x Nebula preset so any accidental drift is caught."""
    p = pl.load_palette(ROSE_PINE_PRESET)
    assert p["base"] == {
        "background": "#0c0b0f",
        "surface": "#1a1720",
        "overlay": "#26222f",
        "muted": "#6e6a86",
        "subtle": "#908caa",
        "text": "#f8f2f5",
    }
    assert p["accent"] == {
        "love": "#eb6f92",
        "gold": "#f6c177",
        "rose": "#bea3c7",
        "pine": "#31748f",
        "foam": "#9ccfd8",
        "iris": "#c4a7e7",
    }


def test_gruvbox_dark_preset_matches_baseline():
    """Pin the Gruvbox Dark Hard preset so any accidental drift is caught."""
    p = pl.load_palette(PRESETS_DIR / "gruvbox-dark.yaml")
    assert p["derived_mode"] == "auto"
    assert p["base"] == {
        "background": "#1d2021",
        "surface": "#282828",
        "overlay": "#3c3836",
        "muted": "#928374",
        "subtle": "#bdae93",
        "text": "#ebdbb2",
    }
    assert p["accent"] == {
        "love": "#fb4934",
        "gold": "#fabd2f",
        "rose": "#fe8019",
        "pine": "#b8bb26",
        "foam": "#83a598",
        "iris": "#d3869b",
    }
    assert p["extra"]["border_inactive"] == "#665c54"
    assert p["extra"]["cursor"] == "#fe8019"
    # Canonical Gruvbox ANSI decouples cyan (#689d6a/#8ec07c) from UI orange accent (#fe8019)
    assert p["ansi"]["red"] == "#cc241d"
    assert p["ansi"]["bright_red"] == "#fb4934"
    assert p["ansi"]["cyan"] == "#689d6a"
    assert p["ansi"]["bright_cyan"] == "#8ec07c"
    assert p["ansi"]["cyan"] != p["accent"]["rose"]
    assert p["ansi"]["white"] != p["ansi"]["bright_white"]


def test_ansi_auto_derives_all_16_colors_without_section(tmp_path):
    text = re.sub(r"(?ms)^ansi:\n(?:[ \t]+[^\n]*\n|\n)*", "", ROSE_PINE_PRESET.read_text(encoding="utf-8"))
    f = tmp_path / "palette.yaml"
    f.write_text(text, encoding="utf-8")
    p = pl.load_palette(f)
    for key in pl.ANSI_NAMES:
        assert re.fullmatch(r"#[0-9a-f]{6}", p["ansi"][key]), key
    assert p["ansi"]["black"] == p["base"]["overlay"]
    assert p["ansi"]["bright_black"] == p["base"]["muted"]
    assert p["ansi"]["white"] == p["base"]["subtle"]
    assert p["ansi"]["bright_white"] == p["base"]["text"]
    assert p["ansi"]["cyan"] == p["accent"]["foam"]
    assert p["ansi"]["cyan"] != p["accent"]["rose"]
    assert p["ansi"]["bright_red"] != p["ansi"]["red"]


def test_chrome_style_mono_vs_gradient():
    for mono_name in ("gruvbox-dark.yaml", "everforest-dark.yaml", "nord.yaml"):
        p = pl.load_palette(PRESETS_DIR / mono_name)
        assert p["chrome_style"] == "mono", mono_name
        assert p["extra"]["border_active_start"] == p["accent"]["rose"]
        assert p["extra"]["border_active_end"] == p["accent"]["rose"]
        for role in pl.BAR_NAMES:
            assert p["bar"][role] == p["accent"]["rose"], (mono_name, role)

    for grad_name in ("catppuccin-mocha.yaml", "tokyo-night.yaml", "kanagawa-wave.yaml", "rose-pine-nebula.yaml", "coastal-meadow.yaml"):
        p = pl.load_palette(PRESETS_DIR / grad_name)
        assert p["chrome_style"] == "gradient", grad_name
        assert p["extra"]["border_active_start"] == p["accent"]["rose"]
        assert p["extra"]["border_active_end"] == p["accent"]["iris"]
        assert p["bar"]["clock"] == p["base"]["subtle"]
        assert p["bar"]["memory"] == p["accent"]["iris"]
        assert p["bar"]["cpu"] == p["accent"]["foam"]
        assert p["bar"]["battery"] == p["accent"]["pine"]
        assert p["bar"]["weather"] == p["accent"]["gold"]


def test_load_preset_metadata_reads_meta_and_fallback(tmp_path):
    with_meta = tmp_path / "gruvbox-dark.yaml"
    with_meta.write_text(
        'meta:\n  name: "Gruvbox Dark"\n  description: "Gruvbox Dark Hard"\nderived_mode: auto\n',
        encoding="utf-8",
    )
    meta = pl.load_preset_metadata(with_meta)
    assert meta["id"] == "gruvbox-dark"
    assert meta["name"] == "Gruvbox Dark"
    assert meta["description"] == "Gruvbox Dark Hard"
    assert meta["wallpaper"] == {
        "profile": None,
        "playlist": None,
        "file": None,
        "monitors": {},
        "preview": None,
    }

    without_meta = tmp_path / "my-cool-theme.yaml"
    without_meta.write_text("derived_mode: auto\n", encoding="utf-8")
    fallback = pl.load_preset_metadata(without_meta)
    assert fallback["id"] == "my-cool-theme"
    assert fallback["name"] == "My Cool Theme"
    assert fallback["description"] == ""


def test_load_preset_metadata_wallpaper_modes_and_local_override(tmp_path):
    preset = tmp_path / "coastal-meadow.yaml"
    preset.write_text(
        'meta:\n'
        '  name: "Coastal Meadow"\n'
        'wallpaper:\n'
        '  profile: "coastal-profile"\n'
        '  playlist: "coastal-list"\n'
        '  file: "3575762846"\n'
        '  preview: "C:/imgs/coastal.png"\n'
        '  monitors:\n'
        '    0: "C:/imgs/m0.jpg"\n'
        '    1: "3575762846"\n',
        encoding="utf-8",
    )
    meta = pl.load_preset_metadata(preset)
    assert meta["wallpaper"] == {
        "profile": "coastal-profile",
        "playlist": "coastal-list",
        "file": "3575762846",
        "monitors": {"0": "C:/imgs/m0.jpg", "1": "3575762846"},
        "preview": "C:/imgs/coastal.png",
    }

    override_file = tmp_path / "wallpapers.local.json"
    override_file.write_text(
        '{"coastal-meadow": {"monitors": {"0": "D:/local/custom.jpg", "1": "9999"}}, "other": {"profile": "x"}}',
        encoding="utf-8",
    )
    overridden = pl.load_preset_metadata(preset, local_overrides_path=override_file)
    assert overridden["wallpaper"] == {
        "profile": None,
        "playlist": None,
        "file": None,
        "monitors": {"0": "D:/local/custom.jpg", "1": "9999"},
        "preview": None,
    }


def test_load_preset_metadata_handles_corrupt_override_and_unicode_paths(tmp_path):
    unicode_path = "C:/Users/dev/Downloads/【哲风壁纸】小屋-晴空-海洋.jpg"
    preset = tmp_path / "gruvbox-dark.yaml"
    preset.write_text(
        f'wallpaper:\n  file: "{unicode_path}"\n',
        encoding="utf-8",
    )
    corrupt_override = tmp_path / "wallpapers.local.json"
    corrupt_override.write_text("{not valid json", encoding="utf-8")

    meta = pl.load_preset_metadata(preset, local_overrides_path=corrupt_override)
    assert meta["wallpaper"]["file"] == unicode_path

    good_override = tmp_path / "good.json"
    good_override.write_text(
        f'{{"gruvbox-dark": {{"monitors": {{"0": "{unicode_path}"}}}}}}',
        encoding="utf-8",
    )
    meta2 = pl.load_preset_metadata(preset, local_overrides_path=good_override)
    assert meta2["wallpaper"]["monitors"] == {"0": unicode_path}


def test_tracked_presets_define_meta_without_local_wallpaper_paths():
    presets = sorted(PRESETS_DIR.glob("*.yaml"))
    assert len(presets) >= 3
    for preset in presets:
        p = pl.load_palette(preset)
        assert p["base"]["background"].startswith("#")
        meta = pl.load_preset_metadata(preset)
        assert meta["name"] and meta["name"] != preset.stem
        assert meta["description"], f"Missing meta.description in {preset.name}"
        wp = meta["wallpaper"]
        for val in [wp["file"], wp["preview"], *wp["monitors"].values()]:
            if val:
                assert not re.match(r"^[A-Za-z]:[/\\]", val), f"Machine-local path tracked in {preset.name}: {val}"


def test_paper_minimal_light_solid_preset_and_dark_defaults():
    paper = pl.load_palette(PRESETS_DIR / "paper-minimal.yaml")
    assert paper["appearance"] == "light"
    assert paper["surface_style"] == "solid"
    assert paper["chrome_style"] == "mono"
    assert paper["base"]["background"] == "#ffffff"
    assert paper["base"]["text"] == "#181818"
    assert paper["terminal"] == {
        "background": "#fff49a",
        "surface": "#f3e67c",
        "overlay": "#e6d45c",
    }
    assert paper["visual"] == {
        "wezterm_opacity": 1.0,
        "wt_opacity": 100,
        "wt_acrylic": False,
        "ide_color_theme": "Light Modern",
        "ide_icon_theme": None,
        "ide_glassit_alpha": 255,
        "prompt_style": "minimal",
        "icon_theme": "Blanked LightMode|themes/icons/niivu/blanked%20light%20mode.zip",
    }

    # All existing dark presets must preserve their exact dark/glass visual defaults untouched
    dark_presets = [p for p in sorted(PRESETS_DIR.glob("*.yaml")) if p.stem != "paper-minimal"]
    assert len(dark_presets) >= 8
    for preset in dark_presets:
        p = pl.load_palette(preset)
        assert p["appearance"] == "dark", preset.name
        assert p["surface_style"] == "glass", preset.name
        assert p["terminal"] == {
            "background": p["base"]["background"],
            "surface": p["base"]["surface"],
            "overlay": p["base"]["overlay"],
        }, preset.name
        vis_no_icon = {k: v for k, v in p["visual"].items() if k != "icon_theme"}
        expected = {
            "wezterm_opacity": 0.62,
            "wt_opacity": 70,
            "wt_acrylic": True,
            "ide_color_theme": "Rosé Pine",
            "ide_icon_theme": "material-icon-theme",
            "ide_glassit_alpha": 200,
            "prompt_style": "default",
        }
        opacity = {"gruvbox-dark": 0.88, "kanagawa-wave": 0.70}.get(preset.stem)
        if opacity is not None:
            expected.update(wezterm_opacity=opacity, wezterm_background="#080808")
            assert "wezterm_background" not in pl.synthesize_light_variant(p)["visual"]
        assert vis_no_icon == expected, preset.name
        assert isinstance(p["visual"]["icon_theme"], str) and "|themes/icons/" in p["visual"]["icon_theme"], preset.name


def test_invalid_appearance_surface_and_visual_raise(tmp_path):
    base_yaml = re.sub(
        r"(?ms)^visual:\n(?:[ \t]+[^\n]*\n|\n)*",
        "",
        ROSE_PINE_PRESET.read_text(encoding="utf-8"),
    )
    for snippet in (
        "appearance: sepia\n",
        "surface_style: neon\n",
        "visual:\n  prompt_style: fancy\n",
        "visual:\n  wezterm_opacity: 1.5\n",
        "visual:\n  wezterm_background: invalid\n",
        "visual:\n  ide_glassit_alpha: 999\n",
    ):
        f = tmp_path / "bad.yaml"
        f.write_text(snippet + base_yaml, encoding="utf-8")
        with pytest.raises(pl.PaletteError):
            pl.load_palette(f)


def test_relative_luminance_and_contrast_ratio():
    assert pl.relative_luminance("#000000") == pytest.approx(0.0)
    assert pl.relative_luminance("#ffffff") == pytest.approx(1.0)
    assert pl.contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert pl.contrast_ratio("#ffffff", "#000000") == pytest.approx(21.0)
    assert pl.contrast_ratio("#1e1e2e", "#1e1e2e") == pytest.approx(1.0)
    assert pl.contrast_ratio("#0c0b0f", "#9ccfd8") > 10.0


