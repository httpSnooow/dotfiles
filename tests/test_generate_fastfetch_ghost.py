"""Unit tests for Fastfetch pixel-art ghost PNG + Rosé Pine half-block generator."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest
from PIL import Image

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "scripts"
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import generate_fastfetch_ghost as gen  # noqa: E402
import palette_lib as pl  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
RGB_RE = re.compile(r"(?:38|48);2;(\d+);(\d+);(\d+)")


def _load_palette_rgbs() -> set[tuple[int, int, int]]:
    p = pl.load_palette(REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml")
    return {pl.parse_hex(h) for h in pl.flat_hexes(p)}


def test_remove_outer_black_background_preserves_interior_eyes():
    img = Image.new("RGBA", (7, 7), (0, 0, 0, 255))
    # Draw an opaque white ring at x,y in 1..5, leaving center (3,3) black (like an eye)
    for y in range(1, 6):
        for x in range(1, 6):
            if (x, y) != (3, 3):
                img.putpixel((x, y), (255, 255, 255, 255))

    cleaned = gen.remove_outer_black_background(img, threshold=32)

    assert cleaned.getpixel((0, 0))[3] == 0
    assert cleaned.getpixel((6, 6))[3] == 0
    assert cleaned.getpixel((1, 1))[3] == 255
    # Interior dark eye pixel must stay opaque
    assert cleaned.getpixel((3, 3))[3] == 255


def test_remove_outer_black_background_cleans_jpeg_halo():
    img = Image.new("RGBA", (5, 5), (18, 18, 18, 255))
    img.putpixel((2, 2), (240, 240, 240, 255))

    cleaned = gen.remove_outer_black_background(img, threshold=32)

    assert cleaned.getpixel((0, 0))[3] == 0
    assert cleaned.getpixel((1, 2))[3] == 0
    assert cleaned.getpixel((2, 2))[3] == 255


def test_render_halfblocks_transparent_cells_emit_no_bg_escape():
    c1 = (248, 242, 245)  # #f8f2f5
    c2 = (144, 140, 170)  # #908caa
    grid = [
        [None, c1, None, c1],
        [None, None, c2, c2],
    ]

    output = gen.render_halfblocks(grid)
    lines = output.splitlines()
    assert len(lines) == 1
    line = lines[0]

    # Visible chars must be space, upper half, lower half, upper half (paired)
    visible = ANSI_RE.sub("", line)
    assert visible == " ▀▄▀"
    # Every line resets ANSI at the end
    assert line.endswith("\x1b[0m")
    # Background escape (48;2;) must appear ONLY once (for the 4th column where both pixels are opaque)
    assert line.count("48;2;") == 1


def test_generated_assets_exist_and_meet_dimensions():
    png_path = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
    hb_path = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "ghost-halfblock.txt"

    assert png_path.exists(), "ghost.png was not generated"
    assert hb_path.exists(), "ghost-halfblock.txt was not generated"

    png = Image.open(png_path)
    assert png.mode == "RGBA"
    w, h = png.size
    # Corners of cropped sprite must remain transparent
    assert png.getpixel((0, 0))[3] == 0
    assert png.getpixel((w - 1, 0))[3] == 0

    hb_text = hb_path.read_text(encoding="utf-8")
    lines = hb_text.splitlines()
    assert 8 <= len(lines) <= 14
    max_width = max(len(ANSI_RE.sub("", line)) for line in lines)
    assert max_width <= 26

    palette_rgbs = _load_palette_rgbs()
    used_rgbs = {(int(r), int(g), int(b)) for r, g, b in RGB_RE.findall(hb_text)}
    assert used_rgbs, "half-block output should contain ANSI truecolor codes"
    assert used_rgbs.issubset(palette_rgbs), f"Non-palette RGBs found: {used_rgbs - palette_rgbs}"


def _strip_jsonc_comments(raw: str) -> str:
    return re.sub(r"(?m)^\s*//.*$", "", raw)


def _render_fastfetch_config(tmp_path: pathlib.Path) -> pathlib.Path:
    raw = (REPO_ROOT / "home" / "dot_config" / "fastfetch" / "config.jsonc.tmpl").read_text(encoding="utf-8")
    rendered = raw.replace(
        "{{ get . `prompt_user` | default .chezmoi.username }}", "tester"
    ).replace(
        "{{ get . `github_user` | default .chezmoi.hostname }}", "dotfiles"
    )
    out = tmp_path / "config.jsonc"
    out.write_text(rendered, encoding="utf-8")
    return out


def test_fastfetch_config_valid_and_palette_compliant(allowed_hexes):
    cfg_path = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "config.jsonc.tmpl"
    raw = cfg_path.read_text(encoding="utf-8")
    data = json.loads(_strip_jsonc_comments(raw))

    logo = data["logo"]
    assert logo["type"] in {"iterm", "kitty", "kitty-direct"}
    assert logo["source"].endswith("ghost.png")
    assert logo.get("width") == 20
    assert logo.get("height") == 11
    assert logo.get("preserveAspectRatio") is True

    assert "prompt_user" in raw and "github_user" in raw

    used_hex = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", raw)}
    assert used_hex, "config.jsonc.tmpl should use explicit Rosé Pine hex colors"
    assert used_hex.issubset(allowed_hexes), f"Non-palette hex colors: {used_hex - allowed_hexes}"

    # No emojis allowed
    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
    assert not emoji_re.search(raw), "Emojis are forbidden in fastfetch config"


def test_fastfetch_live_telemetry_clean_and_fits_80_cols(tmp_path):
    if not shutil.which("fastfetch"):
        pytest.skip("fastfetch not available")
    cfg_path = _render_fastfetch_config(tmp_path)
    proc = subprocess.run(
        ["fastfetch", "-c", str(cfg_path), "--logo-type", "none", "--pipe", "false"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"fastfetch failed: {proc.stderr}"
    out = ANSI_RE.sub("", proc.stdout)

    assert "Error:" not in out and "Error:" not in proc.stderr, f"Fastfetch error in output: {out}\n{proc.stderr}"
    assert "{?" not in out and "{#" not in out, f"Unexpanded fastfetch format token in output:\n{out}"
    assert "tester@dotfiles" in out
    assert "Windows 11" in out
    assert "DESKTOP-T091PRK" not in out
    assert "VJFE69B" not in out
    assert "- NTS" not in out
    assert "- NTFS" not in out
    # No noisy WezTerm timestamp hash
    assert not re.search(r"2024\d{4}-\d{6}", out)

    lines = [line.rstrip() for line in out.splitlines() if line.strip()]
    assert lines, "Expected non-empty telemetry output"
    too_wide = [line for line in lines if len(line) > 52]
    assert not too_wide, f"Telemetry lines exceed 52 cols (risk wrapping at 80 cols): {too_wide}"


def test_fastfetch_halfblock_fallback_alignment_and_no_osc1337(tmp_path):
    if not shutil.which("fastfetch"):
        pytest.skip("fastfetch not available")
    cfg_path = _render_fastfetch_config(tmp_path)
    hb_path = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "ghost-halfblock.txt"
    proc = subprocess.run(
        [
            "fastfetch",
            "-c",
            str(cfg_path),
            "--logo-type",
            "file-raw",
            "--logo",
            str(hb_path),
            "--logo-width",
            "0",
            "--logo-height",
            "0",
            "--logo-padding-top",
            "1",
            "--logo-padding-left",
            "2",
            "--logo-padding-right",
            "3",
            "--pipe",
            "false",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"fallback fastfetch failed: {proc.stderr}"
    assert "\x1b]1337;" not in proc.stdout, "Fallback mode must not emit iTerm2 image escapes"
    assert "▀" in proc.stdout and "█" in proc.stdout

    # Verify logo column offset stays compact (<= 28 cols) and does not double-count config width=20.
    # Older fastfetch versions emit cursor-right (\x1b[NC); newer versions print the logo inline per row
    # and align module values via CHA (\x1b[NG). Support both representations cleanly.
    offsets = [int(m) for m in re.findall(r"\x1b\[(\d+)C", proc.stdout)]
    if offsets:
        assert max(offsets) <= 28, f"Fallback offset too wide (logo width likely double-counted): {offsets}"
    else:
        plain_lines = [ANSI_RE.sub("", ln) for ln in proc.stdout.splitlines()]
        title_line = next((ln for ln in plain_lines if "tester@dotfiles" in ln), None)
        assert title_line is not None, "Expected telemetry title line alongside fallback logo"
        col = title_line.index("tester@dotfiles")
        assert 18 <= col <= 28, f"Fallback logo column offset out of expected compact range (18..28): got {col}"


def test_profile_ps1_dispatches_png_and_halfblock_fallback():
    profile_path = REPO_ROOT / "home" / "readonly_Documents" / "WindowsPowerShell" / "profile.ps1"
    text = profile_path.read_text(encoding="utf-8-sig")
    assert "function fetch" in text
    assert "$env:TERM_PROGRAM -eq 'WezTerm'" in text
    assert "-not $env:WT_SESSION" in text
    assert "ghost-halfblock.txt" in text
    assert "--logo-type file-raw" in text
    assert "--logo-width 0 --logo-height 0" in text


def test_ghost_png_has_no_dark_jpeg_fringe_pixels():
    png_path = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
    img = Image.open(png_path).convert("RGBA")
    w, h = img.size
    px = img.load()

    fringe = []
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            touches_transparent = any(
                0 <= nx < w and 0 <= ny < h and px[nx, ny][3] == 0
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            )
            if touches_transparent and max(r, g, b) <= 65:
                fringe.append((x, y, (r, g, b, a)))

    assert not fringe, f"Found {len(fringe)} dark JPEG fringe pixels on exterior contour, e.g. {fringe[:5]}"


def test_profile_ps1_does_not_autorun_fastfetch_on_startup():
    profile_path = REPO_ROOT / "home" / "readonly_Documents" / "WindowsPowerShell" / "profile.ps1"
    text = profile_path.read_text(encoding="utf-8-sig")
    before_fetch = text.split("function fetch", 1)[0]
    code_lines = [line for line in before_fetch.splitlines() if not line.lstrip().startswith("#")]
    assert "fastfetch" not in "\n".join(code_lines).lower(), (
        "Fastfetch should only run on-demand via `fetch`, not on shell startup"
    )


