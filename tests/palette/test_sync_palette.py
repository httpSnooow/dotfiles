"""Sync tests: patch primitives and CLI of scripts/sync_palette.py."""

from __future__ import annotations

import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


# --- replace_fenced ---------------------------------------------------------

def test_replace_fenced_happy_path():
    text = "a\n# @palette:start\nold\n# @palette:end\nb\n"
    out = pt.replace_fenced(text, "@palette:start", "@palette:end", "new1\nnew2")
    assert out == "a\n# @palette:start\nnew1\nnew2\n# @palette:end\nb\n"


def test_replace_fenced_missing_marker():
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced("a\nb\n", "@palette:start", "@palette:end", "x")
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced("# @palette:start\nx\n", "@palette:start", "@palette:end", "x")


def test_replace_fenced_duplicate_and_reversed():
    dup = "# @palette:start\n# @palette:end\n# @palette:start\n# @palette:end\n"
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced(dup, "@palette:start", "@palette:end", "x")
    rev = "# @palette:end\n# @palette:start\n"
    with pytest.raises(pl.PaletteError):
        pt.replace_fenced(rev, "@palette:start", "@palette:end", "x")


# --- replace_jsonc_value ----------------------------------------------------

JSONC = """{
  // "a": "decoy in comment"
  "url": "http://x//y \\" \\"a\\": 1",
  /* "a": block decoy */
  "a": {
    "b": "old", // trailing
    "c": [1, {"b": "nested decoy"}]
  },
  "z": 1
}
"""


def test_replace_jsonc_value_nested_key_and_comments():
    out = pt.replace_jsonc_value(JSONC, ["a", "b"], '"new"')
    assert '"b": "new", // trailing' in out
    assert "nested decoy" in out and '"decoy in comment"' in out
    assert out.count("//") == JSONC.count("//")


def test_replace_jsonc_value_object_value():
    out = pt.replace_jsonc_value(JSONC, ["a"], '{"q": 1}')
    assert '"a": {"q": 1},' in out
    assert '"z": 1' in out


def test_replace_jsonc_value_missing_key():
    with pytest.raises(pt.JsonSpanError):
        pt.replace_jsonc_value(JSONC, ["nope"], "1")
    with pytest.raises(pt.JsonSpanError):
        pt.replace_jsonc_value(JSONC, ["a", "nope"], "1")


def test_jsonc_string_key_with_url_not_confused():
    out = pt.replace_jsonc_value(JSONC, ["z"], "2")
    assert out.endswith('"z": 2\n}\n')


# --- preserve bom/eol --------------------------------------------------------

@pytest.mark.parametrize("bom", [False, True])
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_read_write_preserve_roundtrip(tmp_path, bom, eol):
    raw = ("\ufeff" if bom else "") + "line1" + eol + "línea2" + eol
    f = tmp_path / "f.txt"
    f.write_bytes(raw.encode("utf-8"))
    text, e, b = pt.read_text_preserve(f)
    assert "\r" not in text and e == eol and b == bom
    pt.write_text_preserve(f, text, e, b)
    assert f.read_bytes() == raw.encode("utf-8")


# --- CLI ----------------------------------------------------------------------

@pytest.fixture()
def mini_repo(tmp_path):
    (tmp_path / "home" / "dot_config" / "colors").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml", tmp_path / "home" / "dot_config" / "colors" / "palette.yaml")
    (tmp_path / "t.txt").write_text("x\n# @palette:start\nold\n# @palette:end\ny\n", encoding="utf-8")
    return tmp_path


def _render(text, p):
    return pt.replace_fenced(text, "@palette:start", "@palette:end", "rose=" + p["accent"]["rose"])


def _targets():
    return [pt.Target("t.txt", _render)]


def test_check_write_idempotent(mini_repo):
    rose = pl.load_palette(mini_repo / "home" / "dot_config" / "colors" / "palette.yaml")["accent"]["rose"]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 1
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert f"rose={rose}" in (mini_repo / "t.txt").read_text(encoding="utf-8")
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 0
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before


def test_diff_does_not_write(mini_repo, capsys):
    rose = pl.load_palette(mini_repo / "home" / "dot_config" / "colors" / "palette.yaml")["accent"]["rose"]
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--diff"], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before
    assert f"rose={rose}" in capsys.readouterr().out


def test_auto_derived_requires_diff(mini_repo):
    assert sp.main(["--root", str(mini_repo), "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--check", "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--diff", "--auto-derived"], targets=_targets()) == 0


def test_missing_target_file_is_clear_error(mini_repo, capsys):
    t = [pt.Target("missing/nope.txt", _render)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert "missing/nope.txt" in capsys.readouterr().out


def test_new_target_file_is_created_on_write(mini_repo):
    rose = pl.load_palette(mini_repo / "home" / "dot_config" / "colors" / "palette.yaml")["accent"]["rose"]
    t = [pt.Target("gen/out.txt", lambda text, p: "rose=" + p["accent"]["rose"] + "\n", create=True)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert sp.main(["--root", str(mini_repo)], targets=t) == 0
    assert (mini_repo / "gen" / "out.txt").read_text(encoding="utf-8") == f"rose={rose}\n"
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 0


def test_presets_list_preview_and_switch(mini_repo, capsys):
    presets_dst = mini_repo / "home" / "dot_config" / "colors" / "palettes"
    shutil.copytree(REPO_ROOT / "home" / "dot_config" / "colors" / "palettes", presets_dst)

    assert sp.main(["--root", str(mini_repo), "--list-presets"]) == 0
    listed = capsys.readouterr().out
    assert "rose-pine-nebula" in listed and "coastal-meadow" in listed and "gruvbox-dark" in listed

    # --diff --use previews without modifying palette.yaml or target
    before_pal = (mini_repo / "home" / "dot_config" / "colors" / "palette.yaml").read_bytes()
    before_t = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--diff", "--use", "coastal-meadow"], targets=_targets()) == 0
    diff_out = capsys.readouterr().out
    cm_rose = pl.load_palette(presets_dst / "coastal-meadow.yaml")["accent"]["rose"]
    assert f"rose={cm_rose}" in diff_out
    assert (mini_repo / "home" / "dot_config" / "colors" / "palette.yaml").read_bytes() == before_pal
    assert (mini_repo / "t.txt").read_bytes() == before_t

    # --use writes palette.yaml and syncs targets
    assert sp.main(["--root", str(mini_repo), "--use", "coastal-meadow"], targets=_targets()) == 0
    assert f"rose={cm_rose}" in (mini_repo / "t.txt").read_text(encoding="utf-8")
    assert pl.load_palette(mini_repo / "home" / "dot_config" / "colors" / "palette.yaml")["accent"]["rose"] == cm_rose

    # Reject unknown / path-traversal presets cleanly
    assert sp.main(["--root", str(mini_repo), "--use", "../palette"], targets=_targets()) == 1
    assert sp.main(["--root", str(mini_repo), "--use", "does-not-exist"], targets=_targets()) == 1


# --- Task 3: pure theme targets ---------------------------------------------

import re  # noqa: E402

SPECS = {k: v for k, v in pt.SPECS.items() if k not in getattr(pt, "VIRTUAL_SPEC_KEYS", set())}

SWAP = {
    "base": {"background": "#2e3440", "surface": "#3b4252", "overlay": "#434c5e", "muted": "#616e88",
             "subtle": "#d8dee9", "text": "#eceff4"},
    "accent": {"love": "#bf616a", "gold": "#ebcb8b", "rose": "#b48ead", "pine": "#a3be8c",
               "foam": "#88c0d0", "iris": "#81a1c1"},
}

# Disjoint synthetic palette guaranteed not to collide with any tracked preset (incl. Nord)
SWAP_DISJOINT = {
    "base": {"background": "#10131a", "surface": "#1c212c", "overlay": "#2a3140", "muted": "#5c677d",
             "subtle": "#a4afc2", "text": "#e4ebf5"},
    "accent": {"love": "#e05263", "gold": "#e6b85c", "rose": "#5ccfe6", "pine": "#66c27a",
               "foam": "#5c9ce6", "iris": "#b07ce6"},
}


def _build_swapped_yaml_text(swap_map: dict[str, dict[str, str]] | None = None) -> str:
    target_map = swap_map or SWAP
    src = (REPO_ROOT / "home/dot_config/colors/palettes/rose-pine-nebula.yaml").read_text(encoding="utf-8")
    # Strip preset-specific ansi block so ANSI 16 colors auto-derive from swapped core tokens
    src = re.sub(r"(?ms)^ansi:\n(?:[ \t]+[^\n]*\n|\n)*", "", src)
    lines = src.replace("derived_mode: explicit", "derived_mode: auto").split("\n")
    section = token = None
    for i, line in enumerate(lines):
        if re.match(r"^[a-z_]+:", line):
            section, token = line.split(":")[0], None
        elif re.match(r"^  [a-z_]+:\s*$", line):
            token = line.strip().rstrip(":")
        elif line.strip().startswith("hex:") and token and token in target_map.get(section, {}):
            lines[i] = re.sub(r'"#[0-9a-fA-F]{6}"', f'"{target_map[section][token]}"', line)
    return "\n".join(lines)


def _swapped_palette(tmp_path, swap_map: dict[str, dict[str, str]] | None = None):
    f = tmp_path / "palette.yaml"
    f.write_text(_build_swapped_yaml_text(swap_map), encoding="utf-8")
    return pl.load_palette(f)


@pytest.mark.parametrize("rel", sorted(SPECS))
def test_pure_theme_parity_with_repo(rel):
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    assert target.render(text, p) == text


@pytest.mark.parametrize("rel", sorted(SPECS))
def test_pure_theme_swap_leaves_no_old_core_hex(rel, tmp_path):
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    swapped = _swapped_palette(tmp_path, SWAP_DISJOINT)
    assert swapped["base"]["background"] == "#10131a"
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = target.render(text, swapped)
    if rel.endswith("yasb/styles.css"):
        out = out.split(":root {", 1)[1]
        assert len(re.findall(r"--icon-[a-z]+:", out)) == 5
    old = pl.flat_hexes(cur, ("base", "accent"))
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", out.lower()) if h in old}


def test_generated_palette_lua_and_power_menu_theme():
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    lua = next(t for t in pt.TARGETS if t.rel.endswith("lua/palette.lua")).render("", p)
    assert f'base = "{p["base"]["background"]}"' in lua
    assert f'rose = "{p["accent"]["rose"]}"' in lua
    assert f'diff_delete = "{p["diff"]["delete"]}"' in lua
    import json
    theme = json.loads(next(t for t in pt.TARGETS if t.rel.endswith("power-menu/theme.json")).render("", p))
    assert theme["lock"] == p["accent"]["foam"]
    assert theme["shutdown"] == p["accent"]["love"]
    assert theme["exitWm"] == p["accent"]["rose"]
    assert theme["base"] == p["base"]["background"]


def test_generated_micro_theme_postit_only_in_paper_minimal(tmp_path):
    target = next(t for t in pt.TARGETS if t.rel == "home/dot_config/micro/colorschemes/rose-pine-nebula.micro")

    # Non-Post-it presets (e.g. baseline, swapped palette, and synthesized light variants)
    # must follow the active terminal palette with transparent default background and no OSC override,
    # using a high-contrast adaptive selection pair from pick_micro_selection().
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    cur_sel_fg, cur_sel_bg = pt.pick_micro_selection(cur)
    out_cur = target.render("", cur)
    assert "# osc-override:" not in out_cur
    assert f'color-link default "{cur["base"]["text"]}"' in out_cur
    assert f'color-link selection "{cur_sel_fg},{cur_sel_bg}"' in out_cur
    assert f'color-link statusline "{cur["base"]["subtle"]},{cur["base"]["surface"]}"' in out_cur
    assert f'color-link special "{cur["accent"]["rose"]}"' in out_cur
    assert "#fff49a" not in out_cur

    swapped = _swapped_palette(tmp_path, SWAP_DISJOINT)
    out_swap = target.render("", swapped)
    assert "# osc-override:" not in out_swap
    assert f'color-link default "{swapped["base"]["text"]}"' in out_swap
    assert out_swap != out_cur

    cur_light = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml", variant="light")
    out_cur_light = target.render("", cur_light)
    assert "# osc-override:" not in out_cur_light
    assert f'color-link default "{cur_light["base"]["text"]}"' in out_cur_light
    assert "#fff49a" not in out_cur_light

    # Paper Minimal (minimal white with Post-it terminal.background) gets yellow Post-it + OSC override
    # and high-contrast blue highlight selection (#ffffff,#0969da) distinct from the #262626 cursor.
    paper = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/paper-minimal.yaml")
    out_paper = target.render("", paper)
    assert "# osc-override: bg=#fff49a fg=#181818 cursor=#262626" in out_paper
    assert 'color-link default "#181818,#fff49a"' in out_paper
    assert 'color-link selection "#ffffff,#0969da"' in out_paper
    assert 'color-link statusline "#4a4a4a,#f3e67c"' in out_paper
    assert 'color-link special "bold #262626,#fff49a"' in out_paper


def test_micro_selection_contrast_across_all_presets_and_light_variants():
    """Every tracked preset (dark + synthesized light/dawn + Post-it) must have WCAG AA+ selection visibility."""
    target = next(t for t in pt.TARGETS if t.rel == "home/dot_config/micro/colorschemes/rose-pine-nebula.micro")
    presets_dir = REPO_ROOT / "home/dot_config/colors/palettes"
    presets = sorted(presets_dir.glob("*.yaml"))
    assert len(presets) >= 9

    for preset in presets:
        for variant in (None, "light"):
            if variant == "light" and preset.stem == "paper-minimal":
                continue
            p = pl.load_palette(preset, variant=variant)
            rendered = target.render("", p)
            m = re.search(r'color-link selection "(#[0-9a-f]{6}),(#[0-9a-f]{6})"', rendered)
            assert m, f"Missing selection color-link for {preset.stem} ({variant})"
            sel_fg, sel_bg = m.group(1), m.group(2)

            is_postit = pt._uses_micro_postit(p)
            bg = p["terminal"]["background"] if is_postit else p["base"]["background"]
            cursor = pt.MICRO_POSTIT["rose"] if is_postit else p["extra"]["cursor"]
            hl_bg = pt.MICRO_POSTIT["gold"] if is_postit else p["accent"]["gold"]

            assert pl.contrast_ratio(bg, sel_bg) >= 4.5, f"Low bg-vs-selection CR for {preset.stem} ({variant})"
            assert pl.contrast_ratio(sel_fg, sel_bg) >= 4.5, f"Low fg-vs-selection CR for {preset.stem} ({variant})"
            assert pl.delta_e(cursor, sel_bg) >= 24.0, f"Selection too close to cursor for {preset.stem} ({variant})"
            assert pl.delta_e(hl_bg, sel_bg) >= 20.0, f"Selection too close to hlsearch for {preset.stem} ({variant})"


def test_generated_eza_cava_and_yasb_config_targets():
    p_grad = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/rose-pine-nebula.yaml")
    p_mono = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/gruvbox-dark.yaml")

    eza_t = next(t for t in pt.TARGETS if t.rel == "home/dot_config/eza/theme.yml")
    eza_out = eza_t.render("", p_grad)
    assert "colourful: true" in eza_out
    assert p_grad["accent"]["foam"] in eza_out
    assert p_grad["accent"]["rose"] in eza_out
    assert p_grad["accent"]["pine"] in eza_out

    cava_t = next(t for t in pt.TARGETS if t.rel == "home/dot_config/cava/config")
    cava_grad = cava_t.render("", p_grad)
    assert f"gradient_color_1 = '{p_grad['accent']['foam']}'" in cava_grad
    assert f"gradient_color_3 = '{p_grad['accent']['iris']}'" in cava_grad
    cava_mono = cava_t.render("", p_mono)
    assert f"gradient_color_1 = '{p_mono['accent']['rose']}'" in cava_mono
    assert f"gradient_color_3 = '{p_mono['accent']['rose']}'" in cava_mono

    yasb_t = next(t for t in pt.TARGETS if t.rel == "home/dot_config/yasb/config.yaml")
    yasb_src = (REPO_ROOT / yasb_t.rel).read_text(encoding="utf-8")
    yasb_out = yasb_t.render(yasb_src, p_mono)
    assert yasb_out == yasb_src


def test_oklch_wallpaper_palette_extractor_wcag_aa(tmp_path):
    from PIL import Image

    import extract_wallpaper_palette as ewp

    img_path = tmp_path / "sunset_forest.png"
    img = Image.new("RGB", (160, 90), (24, 34, 58))
    for x in range(160):
        for y in range(45):
            img.putpixel((x, y), (220, 115, 70))
    img.save(img_path)

    for appearance in ("dark", "light"):
        yaml_text, summary = ewp.build_palette_yaml(img_path, appearance=appearance)
        out_yaml = tmp_path / f"dyn-{appearance}.yaml"
        out_yaml.write_text(yaml_text, encoding="utf-8")
        loaded = pl.load_palette(out_yaml)
        bg = loaded["base"]["background"]
        for role in ("rose", "iris", "foam", "pine", "gold", "love"):
            cr = pl.contrast_ratio(loaded["accent"][role], bg)
            assert cr >= 4.5, f"WCAG AA failed for {appearance} {role}: CR={cr:.2f}"
        assert summary["appearance"] == appearance


def test_generated_atuin_theme_is_valid_toml_and_palette_synced():
    import tomllib

    target = next(t for t in pt.TARGETS if t.rel == "home/dot_atuin/themes/palette-sync.toml")
    for preset_name in ("rose-pine-nebula", "paper-minimal"):
        p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes" / f"{preset_name}.yaml")
        out = target.render("", p)
        data = tomllib.loads(out)
        assert data["theme"]["name"] == "palette-sync"
        colors = data["colors"]
        assert colors["AlertInfo"] == p["accent"]["pine"]
        assert colors["AlertWarn"] == p["accent"]["gold"]
        assert colors["AlertError"] == p["accent"]["love"]
        assert colors["Annotation"] == p["base"]["subtle"]
        assert colors["Base"] == p["base"]["text"]
        assert colors["Guidance"] == p["base"]["muted"]
        assert colors["Important"] == p["accent"]["rose"]
        assert colors["Title"] == p["accent"]["iris"]


def test_generated_antigravity_cli_theme_transparent_and_palette_synced(tmp_path):
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == "home/dot_gemini/antigravity-cli/themes/palette-sync.json")
    out = target.render("", cur)
    data = json.loads(out)

    assert data["name"] == "Palette Sync"
    assert data["base"] == "terminal"
    assert data["light"] is (cur.get("appearance") == "light")
    assert data["paintScreen"] is False
    assert data["cursor"] == cur["extra"]["cursor"]

    # Primary bg must be omitted so WezTerm background transparency is preserved
    colors = data["colors"]
    assert "bg" not in colors
    assert len(colors) == 22
    assert colors["fg"] == cur["base"]["text"]
    assert colors["accent"] == cur["accent"]["rose"]
    assert colors["border"] == cur["base"]["muted"]
    assert colors["userFg"] == cur["accent"]["rose"]
    assert colors["agentFg"] == cur["accent"]["pine"]
    assert colors["addBg"] == cur["diff"]["add"]
    assert colors["removeBg"] == cur["diff"]["delete"]
    assert colors["toolFg"] == cur["accent"]["gold"]
    assert colors["taskFg"] == cur["accent"]["iris"]
    assert colors["linkFg"] == cur["accent"]["foam"]
    assert colors["errorFg"] == cur["accent"]["love"]

    code = data["code"]
    assert len(code) == 13
    assert code["keyword"] == cur["accent"]["pine"]
    assert code["string"] == cur["accent"]["gold"]
    assert code["comment"] == cur["base"]["muted"]
    assert code["func"] == cur["accent"]["rose"]
    assert code["type"] == cur["accent"]["foam"]

    # Swapping palette must leave zero old core hex colors
    swapped = _swapped_palette(tmp_path, SWAP_DISJOINT)
    out_swapped = target.render("", swapped)
    old = pl.flat_hexes(cur, ("base", "accent"))
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", out_swapped.lower()) if h in old}


def test_recolor_count_mismatch_fails_loudly():
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    with pytest.raises(pl.PaletteError):
        pt.recolor("#aabbcc #ddeeff", "hex6", "base.text", p)


def test_recolor_preserves_alpha_and_case():
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/rose-pine-nebula.yaml")
    assert pt.recolor("#E01A1720 #bea3c7", "argb", "base.surface accent.rose", p) == "#E01A1720 #bea3c7"
    swapped = dict(p, base=dict(p["base"], surface="#3b4252"))
    assert pt.recolor("#E01A1720", "argb", "base.surface", swapped) == "#E03B4252"


# --- Task 5: JSON / JSONC targets ------------------------------------------

import json  # noqa: E402


def _strip_jsonc(text: str) -> str:
    out, i, n = [], 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


JSON_TARGETS = [
    "home/.chezmoitemplates/ide-shared-settings.json.tmpl",
    "extras/windows-terminal/settings.json",
    "extras/powertoys/CmdPal/settings.json",
    "home/dot_config/zen/vimium-options.json",
    "home/dot_glzr/focus-trail/config.json",
    "home/dot_glzr/window-animations/config.json",
    "home/dot_agy-powerline/statusline.config.json",
    "home/dot_config/fastfetch/config.jsonc.tmpl",
]


@pytest.mark.parametrize("rel", JSON_TARGETS)
def test_json_targets_registered_and_valid_after_render(rel):
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = target.render(text, p)
    parsed = json.loads(_strip_jsonc(out))
    assert isinstance(parsed, dict)
    assert out.count("//") == text.count("//")


@pytest.mark.parametrize("rel", [
    "home/.chezmoitemplates/ide-shared-settings.json.tmpl",
    "extras/windows-terminal/settings.json",
    "extras/powertoys/CmdPal/settings.json",
    "home/dot_glzr/window-animations/config.json",
    "home/dot_agy-powerline/statusline.config.json",
    "home/dot_config/fastfetch/config.jsonc.tmpl",
])
def test_json_targets_exact_parity(rel):
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    assert target.render(text, p) == text


def test_ide_trio_share_identical_color_customizations(tmp_path):
    import palette_runtime as pr

    swapped = _swapped_palette(tmp_path)
    shared_rel = "home/.chezmoitemplates/ide-shared-settings.json.tmpl"
    target = next(t for t in pt.TARGETS if t.rel == shared_rel)
    shared_text, _, _ = pt.read_text_preserve(REPO_ROOT / shared_rel)
    rendered_shared = target.render(shared_text, swapped)
    blocks = []
    token_blocks = []
    semantic_blocks = []
    for ide in ("Code", "Antigravity IDE", "Cursor"):
        ide_rel = f"home/AppData/Roaming/{ide}/User/settings.json.tmpl"
        ide_text, _, _ = pt.read_text_preserve(REPO_ROOT / ide_rel)
        assert 'includeTemplate "ide-shared-settings.json.tmpl"' in ide_text
        expanded = pr._expand_chezmoi_template(
            ide_text,
            REPO_ROOT,
            tmp_path,
            template_overrides={"ide-shared-settings.json.tmpl": rendered_shared},
        )
        data = json.loads(_strip_jsonc(expanded))
        blocks.append(data["workbench.colorCustomizations"])
        token_blocks.append(data["editor.tokenColorCustomizations"])
        semantic_blocks.append(data["editor.semanticTokenColorCustomizations"])
    assert blocks[0] == blocks[1] == blocks[2]
    assert token_blocks[0] == token_blocks[1] == token_blocks[2]
    assert semantic_blocks[0] == semantic_blocks[1] == semantic_blocks[2]
    assert blocks[0]["editor.background"] == "#2e3440"
    assert blocks[0]["editor.foreground"] == "#eceff4"
    assert token_blocks[0]["functions"] == "#b48ead"
    assert semantic_blocks[0]["rules"]["keyword"] == "#a3be8c"


def test_windows_terminal_preserves_campbell_and_swaps_nebula(tmp_path):
    swapped = _swapped_palette(tmp_path)
    rel = "extras/windows-terminal/settings.json"
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = target.render(text, swapped)
    data = json.loads(_strip_jsonc(out))
    campbell = next(s for s in data["schemes"] if s["name"] == "Campbell")
    nebula = next(s for s in data["schemes"] if s["name"] == "Rose Pine Nebula")
    assert campbell["background"] == "#0C0C0C"
    assert nebula["background"] == "#2e3440"
    assert data["profiles"]["defaults"]["cursorColor"] == "#b48ead"


def test_focus_trail_and_vimium_approved_unifications():
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    ft = next(t for t in pt.TARGETS if t.rel == "home/dot_glzr/focus-trail/config.json")
    ft_out = json.loads(ft.render((REPO_ROOT / ft.rel).read_text(encoding="utf-8"), p))
    assert ft_out["color"] == p["extra"]["cursor"]
    assert ft_out["coreColor"] == p["extra"]["cursor"]
    assert ft_out["glintColor"] == p["extra"]["cursor"]

    vm = next(t for t in pt.TARGETS if t.rel == "home/dot_config/zen/vimium-options.json")
    vm_out = json.loads(vm.render((REPO_ROOT / vm.rel).read_text(encoding="utf-8"), p))
    assert "rgba(18, 17, 22" not in vm_out["userDefinedLinkHintCss"]
    assert f"rgba({pl.fmt_rgb_triplet(p['derived']['glass'])}, 0.94)" in vm_out["userDefinedLinkHintCss"]


def test_cmdpal_custom_theme_color_updates_from_surface(tmp_path):
    swapped = _swapped_palette(tmp_path)
    rel = "extras/powertoys/CmdPal/settings.json"
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = json.loads(target.render(text, swapped))
    assert out["CustomThemeColor"] == {"A": 255, "R": 59, "G": 66, "B": 82}
    assert out["DockSettings"]["CustomThemeColor"] == {"A": 0, "R": 255, "G": 255, "B": 255}


# --- Task 6: CSS / HTML targets ---------------------------------------------

CSS_TARGETS = [
    "home/dot_config/vscode/custom.css",
    "home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css",
    "extras/zen/profile/chrome/userChrome.css",
    "extras/zen/profile/chrome/rose-pine-nebula.css",
    "extras/zen/profile/chrome/userContent.css",
    "extras/zen/profile/chrome/rose-pine-devtools.css",
    "extras/zen/profile/chrome/rose-pine-web.css",
    "home/dot_config/zen/startpage/index.html.tmpl",
    "home/dot_config/yasb/styles.css",
]


@pytest.mark.parametrize("rel", CSS_TARGETS)
def test_css_targets_registered_and_swap_cleanly(rel, tmp_path):
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    swapped = _swapped_palette(tmp_path, SWAP_DISJOINT)
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = target.render(text, swapped)
    if rel.endswith("yasb/styles.css"):
        assert out != text
        pattern = r"(?m)^  --icon-[a-z]+: #[0-9a-fA-F]{6};$"
        assert re.sub(pattern, "", out) == re.sub(pattern, "", text)
        assert swapped["accent"]["rose"] in out
        return
    old = pl.flat_hexes(cur, ("base", "accent"))
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", out.lower()) if h in old}


def test_css_approved_unifications_applied():
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    vc = next(t for t in pt.TARGETS if t.rel.endswith("rose-pine-nebula.theme.css"))
    vc_out = vc.render((REPO_ROOT / vc.rel).read_text(encoding="utf-8"), p)
    assert "22, 19, 28" not in vc_out
    assert pl.fmt_rgb_triplet(p["base"]["surface"]) in vc_out

    rpn = next(t for t in pt.TARGETS if t.rel.endswith("chrome/rose-pine-nebula.css"))
    rpn_out = rpn.render((REPO_ROOT / rpn.rel).read_text(encoding="utf-8"), p)
    assert "14, 13, 18" not in rpn_out
    assert "18, 17, 22" not in rpn_out
    assert pl.fmt_rgb_triplet(p["derived"]["glass"]) in rpn_out


def test_zen_startpage_syncs_palette_badge_label(tmp_path):
    rel = "home/dot_config/zen/startpage/index.html.tmpl"
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)

    presets_dir = REPO_ROOT / "home/dot_config/colors/palettes"
    for preset_name, expected in (
        ("everforest-dark.yaml", "everforest · dark"),
        ("rose-pine-nebula.yaml", "rose-pine · nebula"),
        ("gruvbox-dark.yaml", "gruvbox · dark"),
        ("nord.yaml", "nord · polar"),
    ):
        p = pl.load_palette(presets_dir / preset_name)
        out = target.render(text, p)
        assert f'<span id="palette-label">{expected}</span>' in out

    disjoint = _swapped_palette(tmp_path, SWAP_DISJOINT)
    assert '<span id="palette-label">palette · dark</span>' in target.render(text, disjoint)

    with pytest.raises(pl.PaletteError):
        target.render(text.replace('id="palette-label"', 'id="missing"'), disjoint)


# --- Task 9: asset generators on palette_lib --------------------------------

def test_generate_assets_reads_dawn_chrome_and_text_strong_from_palette_lib():
    import generate_assets as ga
    p = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    assert hasattr(ga, "load_full_palette")
    full = ga.load_full_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    assert full["dawn"] == p["dawn"]
    assert full["chrome"] == p["chrome"]
    assert full["derived"]["text_strong"] == p["derived"]["text_strong"]


# --- Task 11: chezmoi post-deploy script -------------------------------------

import shutil as _shutil  # noqa: E402
import subprocess  # noqa: E402


def test_extra_themes_script_parses():
    scripts_dir = REPO_ROOT / "home" / ".chezmoiscripts"
    hooks = sorted(scripts_dir.glob("run_onchange_after_*.ps1.tmpl"))
    assert len(hooks) >= 3
    if not _shutil.which("chezmoi") or not _shutil.which("pwsh"):
        pytest.skip("chezmoi or pwsh not available")
    ps_cmd = (
        "$errs = $null; "
        "$raw = [Console]::In.ReadToEnd(); "
        "[void][System.Management.Automation.Language.Parser]::ParseInput($raw, [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    for tmpl in hooks:
        proc = subprocess.run(
            ["chezmoi", "execute-template", "--source", str(REPO_ROOT), "--working-tree", str(REPO_ROOT), "--file", str(tmpl)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f"chezmoi execute-template failed for {tmpl.name}: {proc.stderr}"
        rendered = proc.stdout
        assert "sha256sum" not in rendered
        assert "ConvertTo-Json" in rendered
        ps = subprocess.run(
            ["pwsh", "-NoProfile", "-Command", ps_cmd],
            input=rendered,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert ps.returncode == 0, f"PowerShell AST error in rendered {tmpl.name}: {ps.stderr}"


# --- Task 12: e2e drift gate, theme swap & toggle ----------------------------

import tomllib  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402


def test_repo_is_in_sync_with_palette_yaml():
    assert sp.main(["--root", str(REPO_ROOT), "--check"]) == 0


def test_theme_swap_in_tmp_repo(tmp_path):
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    old_core = pl.flat_hexes(cur, ("base", "accent"))

    # Copy palette.yaml (swapped to Nord, derived_mode: auto) and all registered targets
    (tmp_path / "home" / "dot_config" / "colors").mkdir(parents=True)
    (tmp_path / "home" / "dot_config" / "colors" / "palette.yaml").write_text(_build_swapped_yaml_text(SWAP_DISJOINT), encoding="utf-8")

    for t in pt.TARGETS:
        src_file = REPO_ROOT / t.rel
        dst_file = tmp_path / t.rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        if src_file.exists():
            shutil.copy2(src_file, dst_file)
    ghost_png = REPO_ROOT / "home/dot_config/fastfetch/images/ghost.png"
    dst_png = tmp_path / "home/dot_config/fastfetch/images/ghost.png"
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ghost_png, dst_png)

    assert sp.main(["--root", str(tmp_path)]) == 0
    assert sp.main(["--root", str(tmp_path), "--check"]) == 0

    dawn_hexes = set(cur["dawn"].values())
    for t in pt.TARGETS:
        out_path = tmp_path / t.rel
        raw = out_path.read_bytes()
        if t.rel.endswith(".ps1"):
            assert raw.startswith(b"\xef\xbb\xbf"), "BOM must be preserved on PowerShell profile"
        text = raw.decode("utf-8-sig")

        # No old Rosé Pine core hexes remain in any dark target
        # (windows-terminal has other built-in schemes; light SVGs use Dawn whose dawn.subtle == #6e6a86)
        check_text = text
        if t.rel == "extras/windows-terminal/settings.json":
            check_text = pt.extract_windows_terminal_scheme(text)
        if t.rel.endswith("yasb/styles.css"):
            check_text = text.split(":root {", 1)[1]
        forbidden = old_core - dawn_hexes if t.rel.endswith("-light.svg") else old_core
        leftovers = {h for h in re.findall(r"#[0-9a-fA-F]{6}", check_text.lower()) if h in forbidden}
        assert not leftovers, f"Old core hexes left in {t.rel}: {leftovers}"

        # Format validity checks
        if t.rel.endswith((".json", ".jsonc", ".json.tmpl")):
            assert isinstance(json.loads(_strip_jsonc(text)), dict)
        elif t.rel.endswith(".toml"):
            assert isinstance(tomllib.loads(text), dict)
        elif t.rel.endswith((".xaml", ".tmTheme", ".svg")):
            ET.fromstring(text)
        elif t.rel.endswith(".css"):
            stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            assert stripped.count("{") == stripped.count("}")


def test_derived_mode_toggle_restores_current(tmp_path):
    (tmp_path / "home" / "dot_config" / "colors").mkdir(parents=True)
    orig_yaml = (REPO_ROOT / "home/dot_config/colors/palette.yaml").read_text(encoding="utf-8")
    (tmp_path / "home/dot_config/colors/palette.yaml").write_text(orig_yaml, encoding="utf-8")

    for t in pt.TARGETS:
        src_file = REPO_ROOT / t.rel
        dst_file = tmp_path / t.rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        if src_file.exists():
            shutil.copy2(src_file, dst_file)
    ghost_png = REPO_ROOT / "home/dot_config/fastfetch/images/ghost.png"
    if ghost_png.exists():
        dst_png = tmp_path / "home/dot_config/fastfetch/images/ghost.png"
        dst_png.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ghost_png, dst_png)

    # Toggle to auto, sync, then toggle back to explicit and sync
    (tmp_path / "home/dot_config/colors/palette.yaml").write_text(
        orig_yaml.replace("derived_mode: explicit", "derived_mode: auto"), encoding="utf-8"
    )
    assert sp.main(["--root", str(tmp_path)]) == 0
    (tmp_path / "home/dot_config/colors/palette.yaml").write_text(orig_yaml, encoding="utf-8")
    assert sp.main(["--root", str(tmp_path)]) == 0

    for t in pt.TARGETS:
        if (REPO_ROOT / t.rel).exists():
            assert (tmp_path / t.rel).read_bytes() == (REPO_ROOT / t.rel).read_bytes(), f"Mismatch after toggle: {t.rel}"


# --- Final review regression tests ------------------------------------------

def test_all_expected_targets_registered():
    rels = [t.rel for t in pt.TARGETS]
    assert len(rels) == len(set(rels)), "Duplicate target registrations found"
    # Root-level targets must never be silently dropped
    assert "home/dot_wezterm.lua" in rels
    assert "home/dot_gitconfig.tmpl" in rels
    assert "README.md" in rels
    # Virtual spec keys must never be registered as file paths
    for virtual in ("ide.colorCustomizations", "ide.webviewStylesheet", "windows-terminal.scheme", "vimium.css"):
        assert virtual not in rels
    # All 13 SVGs + ghost-halfblock must be registered
    expected_svgs = [
        "assets/hero-dark.svg",
        "assets/hero-light.svg",
        "assets/palette-dark.svg",
        "assets/palette-light.svg",
        "assets/layers/terminal-shell-dark.svg",
        "assets/layers/terminal-shell-light.svg",
        "assets/layers/editors-ai-dark.svg",
        "assets/layers/editors-ai-light.svg",
        "assets/layers/wm-desktop-dark.svg",
        "assets/layers/wm-desktop-light.svg",
        "assets/layers/browser-chat-dark.svg",
        "assets/layers/browser-chat-light.svg",
        ".github/assets/social-preview.svg",
    ]
    for svg in expected_svgs:
        assert svg in rels, f"Missing SVG target: {svg}"
    assert "home/dot_config/fastfetch/ghost-halfblock.txt" in rels
    assert "home/dot_config/copyq/rose-pine-nebula.ini" in rels
    assert "home/dot_config/copyq/nebula-items.css" in rels
    assert "home/dot_codex/themes/palette-sync.tmTheme" in rels
    assert "home/dot_config/yasb/styles.css" in rels
    assert "home/dot_config/mousemaster/mousemaster.properties" in rels
    assert "home/dot_config/vscode/executable_smear-cursor.js" in rels
    assert "home/dot_glzr/window-animations/config.json" in rels
    assert "home/AppData/Roaming/flameshot/flameshot.ini.tmpl" in rels
    assert "extras/mpv/mpv.conf" in rels
    assert "extras/sioyek/prefs_user.config" in rels
    assert "home/dot_config/micro/colorschemes/rose-pine-nebula.micro" in rels
    assert "home/dot_config/eza/theme.yml" in rels
    assert "home/dot_config/cava/config" in rels
    assert "home/dot_config/yasb/config.yaml" in rels
    assert "home/dot_atuin/themes/palette-sync.toml" in rels
    assert "home/dot_gemini/antigravity-cli/themes/palette-sync.json" in rels
    assert "extras/windows-themes/windows-theme.json" in rels
    assert "extras/windows-themes/Custom.theme" in rels
    assert "extras/windhawk/windhawk-theme.json" in rels
    assert "home/dot_glzr/osd/theme.json" in rels
    assert "home/dot_glzr/workspace-overview/theme.json" in rels
    assert "extras/nilesoft-shell/imports/theme.nss" in rels
    # 32 spec files + 9 generated (palette.lua, power-menu, osd, overview, micro, eza, cava, atuin, agy cli) + 9 JSON/JSONC/fenced (shared IDE template + WT + CmdPal + focus-trail + win-anim + agy-powerline + vimium + vimium-c + yasb/config.yaml) + 3 Hyprland tools (flameshot, mpv, sioyek) + 2 Windows theme files + 1 Windhawk theme JSON + 1 Nilesoft theme.nss + 13 SVGs + 1 ghost-halfblock = 71
    assert "home/.chezmoitemplates/ide-shared-settings.json.tmpl" in rels
    assert "home/dot_config/zen/vimium-c-options.json" in rels
    assert len(rels) == 71


def test_ghost_halfblock_swaps_offline_from_local_png(tmp_path):
    swapped = _swapped_palette(tmp_path)
    target = next(t for t in pt.TARGETS if t.rel == "home/dot_config/fastfetch/ghost-halfblock.txt")
    cur_text = (REPO_ROOT / target.rel).read_text(encoding="utf-8")
    out = target.render(cur_text, swapped)
    # Nord background (#2e3440 -> 46;52;64) and text (#eceff4 -> 236;239;244) must appear
    assert "46;52;64" in out
    assert "236;239;244" in out
    # Old Rosé Pine background (12;11;15) and text (248;242;245) must be gone
    assert "12;11;15" not in out
    assert "248;242;245" not in out


def test_windows_terminal_handles_braces_in_comments_and_strings(tmp_path):
    swapped = _swapped_palette(tmp_path)
    rel = "extras/windows-terminal/settings.json"
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    # Inject a comment containing '}' inside the Rose Pine Nebula scheme
    injected = text.replace('"name": "Rose Pine Nebula",', '"name": "Rose Pine Nebula", // decoy } brace', 1)
    out = pt.render_windows_terminal(injected, swapped)
    data = json.loads(_strip_jsonc(out))
    nebula = next(s for s in data["schemes"] if s["name"] == "Rose Pine Nebula")
    assert nebula["background"] == "#2e3440"
    assert nebula["red"] == "#bf616a"


def test_respec_supports_root_and_virtual_targets_and_rejects_unknown(tmp_path, monkeypatch, capsys):
    # Copy specs and target files into tmp_path so repo files are untouched
    specs_copy = tmp_path / "palette_specs.json"
    shutil.copy2(pt.SPECS_PATH, specs_copy)
    monkeypatch.setattr(pt, "SPECS_PATH", specs_copy)
    (tmp_path / "home" / "dot_config" / "colors").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "home/dot_config/colors/palette.yaml", tmp_path / "home/dot_config/colors/palette.yaml")
    for rel in (
        "home/dot_gitconfig.tmpl",
        "extras/windows-terminal/settings.json",
        "home/dot_config/zen/vimium-options.json",
        "home/.chezmoitemplates/ide-shared-settings.json.tmpl",
    ):
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, dst)

    assert sp.main(["--root", str(tmp_path), "--respec", "home/dot_gitconfig.tmpl"]) == 0
    assert sp.main(["--root", str(tmp_path), "--respec", "extras/windows-terminal/settings.json"]) == 0
    assert sp.main(["--root", str(tmp_path), "--respec", "home/dot_config/zen/vimium-options.json"]) == 0
    assert sp.main(["--root", str(tmp_path), "--respec", "home/.chezmoitemplates/ide-shared-settings.json.tmpl"]) == 0
    # Ensure specs file stays LF-only
    assert b"\r\n" not in specs_copy.read_bytes()
    # Unknown target exits cleanly with 1 (no unhandled KeyError)
    assert sp.main(["--root", str(tmp_path), "--respec", "does/not/exist.txt"]) == 1
    assert "unknown" in capsys.readouterr().err.lower()


def test_extra_themes_script_safe_native_commands_and_focus_trail_restart():
    scripts_dir = REPO_ROOT / "home" / ".chezmoiscripts"
    extras_raw = (scripts_dir / "run_onchange_after_10_deploy-extras.ps1.tmpl").read_text(encoding="utf-8")
    glzr_raw = (scripts_dir / "run_onchange_after_20_build-glzr.ps1.tmpl").read_text(encoding="utf-8")
    os_raw = (scripts_dir / "run_onchange_after_30_sync-os-themes.ps1.tmpl").read_text(encoding="utf-8")
    for name, raw in (("10_deploy-extras", extras_raw), ("20_build-glzr", glzr_raw), ("30_sync-os-themes", os_raw)):
        assert "2>&1 | Out-Null" not in raw, f"Unsafe native pipe in {name}"
        assert "Write-Warning" in raw, f"Missing Write-Warning in {name}"
    # Build-GlazeHelperViaScript guards daemon restart with try/finally so a failed compile never leaves focus-trail dead
    assert "try {" in glzr_raw and "finally {" in glzr_raw
    assert "Start-Process $mainExe" in glzr_raw[glzr_raw.index("finally {") :]
    # Must deploy btop config/themes to WinGet\Links when btop.exe is symlinked there
    assert r"Microsoft\WinGet\Links\btop.exe" in extras_raw
    # Must sync Codex Desktop chrome theme in ~/.codex/config.toml from palette.yaml
    assert "desktop.appearanceDarkChromeTheme" in extras_raw


def test_window_animations_and_agy_powerline_custom_theme(tmp_path):
    swapped = _swapped_palette(tmp_path)

    wa = next(t for t in pt.TARGETS if t.rel == "home/dot_glzr/window-animations/config.json")
    wa_out = json.loads(wa.render((REPO_ROOT / wa.rel).read_text(encoding="utf-8"), swapped))
    assert wa_out["border"]["activeColors"] == [swapped["extra"]["border_active_start"], swapped["extra"]["border_active_end"]]
    assert wa_out["border"]["inactiveColor"] == f"{swapped['extra']['border_inactive']}88"

    ap = next(t for t in pt.TARGETS if t.rel == "home/dot_agy-powerline/statusline.config.json")
    ap_out = json.loads(ap.render((REPO_ROOT / ap.rel).read_text(encoding="utf-8"), swapped))
    assert ap_out["theme"] == "custom"
    assert ap_out["customTheme"]["colors"]["text"] == swapped["base"]["text"]
    assert ap_out["customTheme"]["colors"]["track"] == swapped["base"]["overlay"]
    assert ap_out["customTheme"]["colors"]["model"] == swapped["accent"]["iris"]
    assert ap_out["customTheme"]["colors"]["weekly"] == swapped["accent"]["rose"]
    assert ap_out["customTheme"]["colors"]["caution"] == swapped["accent"]["gold"]
    assert ap_out["customTheme"]["colors"]["warn"] == swapped["accent"]["love"]
    assert ap_out["gradient"] == f"{swapped['accent']['iris']}-{swapped['accent']['foam']}"


def test_theme_swap_checks_non_hex_color_formats(tmp_path):
    """Ensure rgb()/rgba(), ANSI 38;2/48;2, JS [r, g, b], and README badges leave zero old core colors."""
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    old_core = pl.flat_hexes(cur, ("base", "accent"))
    old_rgbs = {pl.parse_hex(h) for h in old_core}
    old_badges = {h[1:].lower() for h in old_core}

    (tmp_path / "home" / "dot_config" / "colors").mkdir(parents=True)
    (tmp_path / "home" / "dot_config" / "colors" / "palette.yaml").write_text(_build_swapped_yaml_text(SWAP_DISJOINT), encoding="utf-8")

    for t in pt.TARGETS:
        src_file = REPO_ROOT / t.rel
        dst_file = tmp_path / t.rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        if src_file.exists():
            shutil.copy2(src_file, dst_file)
    ghost_png = REPO_ROOT / "home/dot_config/fastfetch/images/ghost.png"
    dst_png = tmp_path / "home/dot_config/fastfetch/images/ghost.png"
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ghost_png, dst_png)

    assert sp.main(["--root", str(tmp_path)]) == 0

    # Check non-hex formats on all targets that use them
    dawn_rgbs = {pl.parse_hex(h) for h in cur["dawn"].values()}
    for rel in (
        "home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css",
        "extras/zen/profile/chrome/rose-pine-nebula.css",
        "home/dot_config/copyq/rose-pine-nebula.ini",
        "home/dot_config/copyq/nebula-items.css",
        "home/dot_config/vscode/custom.css",
        "home/dot_config/zen/startpage/index.html.tmpl",
        "home/dot_config/zen/vimium-options.json",
        "home/dot_config/mousemaster/mousemaster.properties",
        "home/dot_config/vscode/executable_smear-cursor.js",
    ):
        text = (tmp_path / rel).read_text(encoding="utf-8")
        forbidden_rgbs = old_rgbs - dawn_rgbs if rel.endswith("chrome/rose-pine-nebula.css") else old_rgbs
        for m in pt.COLOR_PATTERNS["css_rgba"].finditer(text):
            rgb = pl.parse_hex(pt.literal_rgb(m.group(0), "css_rgba"))
            assert rgb not in forbidden_rgbs, f"Old core rgb() {m.group(0)} left in {rel}"

    ps1 = (tmp_path / "home/.chezmoitemplates/powershell/10-env-and-theme.ps1").read_text(encoding="utf-8-sig")
    for m in pt.COLOR_PATTERNS["ansi"].finditer(ps1):
        rgb = pl.parse_hex(pt.literal_rgb(m.group(0), "ansi"))
        assert rgb not in old_rgbs, f"Old core ANSI {m.group(0)} left in PS1 profile"

    mjs = (tmp_path / "home/dot_gemini/antigravity-cli/statusline.mjs").read_text(encoding="utf-8")
    for m in pt.COLOR_PATTERNS["triplet"].finditer(mjs):
        rgb = pl.parse_hex(pt.literal_rgb(m.group(0), "triplet"))
        assert rgb not in old_rgbs, f"Old core triplet {m.group(0)} left in statusline.mjs"

    smear = (tmp_path / "home/dot_config/vscode/executable_smear-cursor.js").read_text(encoding="utf-8")
    for m in pt.COLOR_PATTERNS["triplet"].finditer(smear):
        rgb = pl.parse_hex(pt.literal_rgb(m.group(0), "triplet"))
        assert rgb not in old_rgbs, f"Old core triplet {m.group(0)} left in executable_smear-cursor.js"

    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    for m in pt.COLOR_PATTERNS["badge"].finditer(readme):
        assert m.group(0).lower() not in old_badges, f"Old core badge {m.group(0)} left in README.md"

    # Dark SVGs must have zero old dark core hexes; palette-light.svg uses Dawn chrome
    # (where dawn.subtle == #6e6a86) while displaying all 12 swapped dark swatches.
    for rel in (
        "assets/hero-dark.svg",
        "assets/palette-dark.svg",
        "assets/layers/terminal-shell-dark.svg",
        "assets/layers/editors-ai-dark.svg",
        "assets/layers/wm-desktop-dark.svg",
        "assets/layers/browser-chat-dark.svg",
        ".github/assets/social-preview.svg",
    ):
        text = (tmp_path / rel).read_text(encoding="utf-8")
        leftovers = {h for h in re.findall(r"#[0-9a-fA-F]{6}", text.lower()) if h in old_core}
        assert not leftovers, f"Old core hexes left in SVG {rel}: {leftovers}"

    pl_light = (tmp_path / "assets/palette-light.svg").read_text(encoding="utf-8").lower()
    for sec in ("base", "accent"):
        for hx in SWAP_DISJOINT[sec].values():
            assert hx in pl_light, f"Swapped hex {hx} missing from assets/palette-light.svg"
    dawn_hexes = set(cur["dawn"].values())
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", pl_light) if h in (old_core - dawn_hexes)}


def test_paper_minimal_light_solid_roundtrip_restores_dark_byte_for_byte(tmp_path):
    """Switching dark -> paper-minimal -> dark must apply full light/solid visuals and restore dark byte-for-byte."""
    colors_dir = tmp_path / "home" / "dot_config" / "colors"
    shutil.copytree(REPO_ROOT / "home/dot_config/colors/palettes", colors_dir / "palettes")
    shutil.copy2(colors_dir / "palettes/rose-pine-nebula.yaml", colors_dir / "palette.yaml")

    for t in pt.TARGETS:
        src_file = REPO_ROOT / t.rel
        dst_file = tmp_path / t.rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        if src_file.exists():
            shutil.copy2(src_file, dst_file)
    ghost_png = REPO_ROOT / "home/dot_config/fastfetch/images/ghost.png"
    dst_png = tmp_path / "home/dot_config/fastfetch/images/ghost.png"
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ghost_png, dst_png)

    # Establish clean dark baseline in tmp_path
    assert sp.main(["--root", str(tmp_path), "--use", "rose-pine-nebula"]) == 0
    assert sp.main(["--root", str(tmp_path), "--check"]) == 0
    dark_snapshot = {t.rel: (tmp_path / t.rel).read_bytes() for t in pt.TARGETS}

    # Switch to paper-minimal (light + solid + minimal prompt + iconless Explorer)
    assert sp.main(["--root", str(tmp_path), "--use", "paper-minimal"]) == 0
    assert sp.main(["--root", str(tmp_path), "--check"]) == 0

    wez = (tmp_path / "home/dot_wezterm.lua").read_text(encoding="utf-8")
    assert "config.window_background_opacity = 1.0" in wez
    assert 'config.win32_system_backdrop = "Disable"' in wez
    assert 'local PALETTE_BASE_BG = "#ffffff"' in wez
    assert 'local PALETTE_TERM_BG = "#fff49a"' in wez
    assert 'background = "#ffffff"' in wez
    assert 'selection_bg = "#e8e8e8"' in wez
    assert 'foreground = "#181818"' in wez

    wt = json.loads(_strip_jsonc((tmp_path / "extras/windows-terminal/settings.json").read_text(encoding="utf-8")))
    assert wt["profiles"]["defaults"]["opacity"] == 100
    assert wt["profiles"]["defaults"]["useAcrylic"] is False
    wt_scheme = next(s for s in wt["schemes"] if s["name"] == "Rose Pine Nebula")
    assert wt_scheme["background"] == "#ffffff"
    assert wt_scheme["selectionBackground"] == "#e8e8e8"

    ide_cfg = json.loads(
        _strip_jsonc((tmp_path / "home/.chezmoitemplates/ide-shared-settings.json.tmpl").read_text(encoding="utf-8"))
    )
    assert ide_cfg["workbench.colorTheme"] == "Light Modern"
    assert ide_cfg["workbench.iconTheme"] is None
    assert ide_cfg["glassit.alpha"] == 255
    assert ide_cfg["custom-ui-style.electron"]["transparent"] is False
    assert ide_cfg["custom-ui-style.electron"]["backgroundMaterial"] == "none"
    assert ide_cfg["custom-ui-style.electron"]["backgroundColor"] == "#ffffff"
    assert ide_cfg["workbench.colorCustomizations"]["editor.background"] == "#ffffff"

    vsc_css = (tmp_path / "home/dot_config/vscode/custom.css").read_text(encoding="utf-8")
    assert "--rp-base-glass: rgba(255, 255, 255, 1);" in vsc_css
    assert "rgba(0, 0, 0, 0.14)" in vsc_css
    assert "rgba(246, 246, 246, 0.98)" in vsc_css

    yasb_css = (tmp_path / "home/dot_config/yasb/styles.css").read_text(encoding="utf-8")
    assert "rgba(9, 13, 16, 0.94)" in yasb_css

    starship = (tmp_path / "home/dot_config/starship.toml").read_text(encoding="utf-8")
    assert 'format = """$directory$git_branch$git_status$cmd_duration$character"""' in starship
    assert 'success_symbol = " [$](bold text) "' in starship

    gitconfig = (tmp_path / "home/dot_gitconfig.tmpl").read_text(encoding="utf-8")
    assert "\tlight = true" in gitconfig

    lazygit = (tmp_path / "home/AppData/Local/lazygit/config.yml").read_text(encoding="utf-8")
    assert "delta --light" in lazygit

    posting = (tmp_path / "home/dot_local/share/posting/themes/rose-pine-nebula.yaml").read_text(encoding="utf-8")
    assert "dark: false" in posting

    flow = (tmp_path / "extras/flow-launcher/Themes/Rose Pine Nebula.xaml").read_text(encoding="utf-8")
    assert "IsDark: False" in flow and "HasBlur: False" in flow
    assert '<system:Boolean x:Key="ThemeBlurEnabled">False</system:Boolean>' in flow
    assert '<system:String x:Key="SystemBG">Light</system:String>' in flow

    zen_js = (tmp_path / "extras/zen/profile/user.js.tmpl").read_text(encoding="utf-8")
    assert 'user_pref("layout.css.prefers-color-scheme.content-override", 1);' in zen_js
    assert 'user_pref("zen.theme.acrylic-sidebar", false);' in zen_js
    assert 'user_pref("nebula.theme.force-dark-shadows", false);' in zen_js
    assert 'user_pref("devtools.theme", "light");' in zen_js

    lua_pal = (tmp_path / "home/AppData/Local/nvim/lua/palette.lua").read_text(encoding="utf-8")
    assert 'appearance = "light"' in lua_pal and "transparent = false" in lua_pal

    agy_cli = json.loads((tmp_path / "home/dot_gemini/antigravity-cli/themes/palette-sync.json").read_text(encoding="utf-8"))
    assert agy_cli["light"] is True

    startpage = (tmp_path / "home/dot_config/zen/startpage/index.html.tmpl").read_text(encoding="utf-8")
    assert '<span id="palette-label">paper · minimal</span>' in startpage

    # Switch back to rose-pine-nebula: EVERY target must match the dark snapshot
    # (normalizing hex literal case since all-digit hexes like #181818/#262626 carry no A-F case)
    def _norm_hex_case(raw: bytes) -> bytes:
        return re.sub(rb"#[0-9a-fA-F]{6,8}\b", lambda m: m.group(0).lower(), raw)

    assert sp.main(["--root", str(tmp_path), "--use", "rose-pine-nebula"]) == 0
    assert sp.main(["--root", str(tmp_path), "--check"]) == 0
    for t in pt.TARGETS:
        assert _norm_hex_case((tmp_path / t.rel).read_bytes()) == _norm_hex_case(dark_snapshot[t.rel]), (
            f"Roundtrip drift on {t.rel}"
        )
