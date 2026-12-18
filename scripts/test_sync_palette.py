"""Sync tests: patch primitives and CLI of scripts/sync_palette.py."""

from __future__ import annotations

import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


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
    (tmp_path / "dot_config" / "colors").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "dot_config" / "colors" / "palette.yaml", tmp_path / "dot_config" / "colors" / "palette.yaml")
    (tmp_path / "t.txt").write_text("x\n# @palette:start\nold\n# @palette:end\ny\n", encoding="utf-8")
    return tmp_path


def _render(text, p):
    return pt.replace_fenced(text, "@palette:start", "@palette:end", "rose=" + p["accent"]["rose"])


def _targets():
    return [pt.Target("t.txt", _render)]


def test_check_write_idempotent(mini_repo):
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 1
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert "rose=#bea3c7" in (mini_repo / "t.txt").read_text(encoding="utf-8")
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--check"], targets=_targets()) == 0
    assert sp.main(["--root", str(mini_repo)], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before


def test_diff_does_not_write(mini_repo, capsys):
    before = (mini_repo / "t.txt").read_bytes()
    assert sp.main(["--root", str(mini_repo), "--diff"], targets=_targets()) == 0
    assert (mini_repo / "t.txt").read_bytes() == before
    assert "rose=#bea3c7" in capsys.readouterr().out


def test_auto_derived_requires_diff(mini_repo):
    assert sp.main(["--root", str(mini_repo), "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--check", "--auto-derived"], targets=_targets()) == 2
    assert sp.main(["--root", str(mini_repo), "--diff", "--auto-derived"], targets=_targets()) == 0


def test_missing_target_file_is_clear_error(mini_repo, capsys):
    t = [pt.Target("missing/nope.txt", _render)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert "missing/nope.txt" in capsys.readouterr().out


def test_new_target_file_is_created_on_write(mini_repo):
    t = [pt.Target("gen/out.txt", lambda text, p: "rose=" + p["accent"]["rose"] + "\n", create=True)]
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 1
    assert sp.main(["--root", str(mini_repo)], targets=t) == 0
    assert (mini_repo / "gen" / "out.txt").read_text(encoding="utf-8") == "rose=#bea3c7\n"
    assert sp.main(["--root", str(mini_repo), "--check"], targets=t) == 0


# --- Task 3: pure theme targets ---------------------------------------------

import re  # noqa: E402

from palette_specs import SPECS  # noqa: E402

SWAP = {
    "base": {"background": "#2e3440", "surface": "#3b4252", "overlay": "#434c5e", "muted": "#616e88",
             "subtle": "#d8dee9", "text": "#eceff4"},
    "accent": {"love": "#bf616a", "gold": "#ebcb8b", "rose": "#b48ead", "pine": "#a3be8c",
               "foam": "#88c0d0", "iris": "#81a1c1"},
}


def _swapped_palette(tmp_path):
    src = (REPO_ROOT / "dot_config/colors/palette.yaml").read_text(encoding="utf-8")
    lines = src.replace("derived_mode: explicit", "derived_mode: auto").split("\n")
    section = token = None
    for i, line in enumerate(lines):
        if re.match(r"^[a-z_]+:", line):
            section, token = line.split(":")[0], None
        elif re.match(r"^  [a-z_]+:\s*$", line):
            token = line.strip().rstrip(":")
        elif line.strip().startswith("hex:") and token and token in SWAP.get(section, {}):
            lines[i] = re.sub(r'"#[0-9a-fA-F]{6}"', f'"{SWAP[section][token]}"', line)
    text = "\n".join(lines)
    f = tmp_path / "palette.yaml"
    f.write_text(text, encoding="utf-8")
    return pl.load_palette(f)


@pytest.mark.parametrize("rel", sorted(SPECS))
def test_pure_theme_parity_with_repo(rel):
    p = pl.load_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    assert target.render(text, p) == text


@pytest.mark.parametrize("rel", sorted(SPECS))
def test_pure_theme_swap_leaves_no_old_core_hex(rel, tmp_path):
    cur = pl.load_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
    swapped = _swapped_palette(tmp_path)
    assert swapped["base"]["background"] == "#2e3440"
    target = next(t for t in pt.TARGETS if t.rel == rel)
    text, _, _ = pt.read_text_preserve(REPO_ROOT / rel)
    out = target.render(text, swapped)
    old = pl.flat_hexes(cur, ("base", "accent"))
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", out.lower()) if h in old}


def test_generated_palette_lua_and_power_menu_theme():
    p = pl.load_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
    lua = next(t for t in pt.TARGETS if t.rel.endswith("lua/palette.lua")).render("", p)
    assert 'base = "#0c0b0f"' in lua and 'rose = "#bea3c7"' in lua and 'diff_delete = "#2d1a26"' in lua
    import json
    theme = json.loads(next(t for t in pt.TARGETS if t.rel.endswith("power-menu/theme.json")).render("", p))
    assert theme["lock"] == "#9ccfd8" and theme["shutdown"] == "#eb6f92" and theme["exitWm"] == "#bea3c7"
    assert theme["base"] == "#0c0b0f"


def test_recolor_count_mismatch_fails_loudly():
    p = pl.load_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
    with pytest.raises(pl.PaletteError):
        pt.recolor("#aabbcc #ddeeff", "hex6", "base.text", p)


def test_recolor_preserves_alpha_and_case():
    p = pl.load_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
    assert pt.recolor("#E01A1720 #bea3c7", "argb", "base.surface accent.rose", p) == "#E01A1720 #bea3c7"
    swapped = dict(p, base=dict(p["base"], surface="#3b4252"))
    assert pt.recolor("#E01A1720", "argb", "base.surface", swapped) == "#E03B4252"
