"""Unit tests for Fastfetch pixel-art ghost PNG + Rosé Pine half-block generator."""

from __future__ import annotations

import pathlib
import re
import sys

from PIL import Image

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import generate_fastfetch_ghost as gen  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
RGB_RE = re.compile(r"(?:38|48);2;(\d+);(\d+);(\d+)")


def _load_palette_rgbs() -> set[tuple[int, int, int]]:
    palette_text = (REPO_ROOT / "dot_config" / "colors" / "palette.yaml").read_text(encoding="utf-8")
    hexes = set(re.findall(r"#([0-9a-fA-F]{6})", palette_text))
    return {(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)) for h in hexes}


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
    png_path = REPO_ROOT / "dot_config" / "fastfetch" / "images" / "ghost.png"
    hb_path = REPO_ROOT / "dot_config" / "fastfetch" / "ghost-halfblock.txt"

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
