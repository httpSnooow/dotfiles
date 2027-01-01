#!/usr/bin/env python3
"""Generate transparent pixel-art ghost PNG and Rosé Pine half-block fallback for Fastfetch."""

from __future__ import annotations

import argparse
import pathlib
import sys
import urllib.request
from collections import deque

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import palette_lib as pl  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
PALETTE_PATH = REPO_ROOT / "home" / "dot_config" / "colors" / "palette.yaml"
DEFAULT_AVATAR_URL = "https://avatars.githubusercontent.com/u/172220963?v=4"
DEFAULT_PNG_OUT = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
DEFAULT_HALFBLOCK_OUT = REPO_ROOT / "home" / "dot_config" / "fastfetch" / "ghost-halfblock.txt"

RGB = tuple[int, int, int]


def _hex_to_rgb(hex_code: str) -> RGB:
    cleaned = hex_code.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def shades_from_palette(p: dict) -> dict[str, RGB]:
    """Extract RGB shades from an already-loaded palette_lib dict."""
    return {
        "base": pl.parse_hex(p["base"]["background"]),
        "surface": pl.parse_hex(p["base"]["surface"]),
        "overlay": pl.parse_hex(p["base"]["overlay"]),
        "muted": pl.parse_hex(p["base"]["muted"]),
        "subtle": pl.parse_hex(p["base"]["subtle"]),
        "text": pl.parse_hex(p["base"]["text"]),
        "rose": pl.parse_hex(p["accent"]["rose"]),
    }


def load_rose_pine_shades(palette_path: pathlib.Path = PALETTE_PATH) -> dict[str, RGB]:
    """Read exact Rosé Pine × Nebula neutral shades from palette.yaml via palette_lib."""
    return shades_from_palette(pl.load_palette(palette_path))


def remove_outer_black_background(img: Image.Image, threshold: int = 65) -> Image.Image:
    """Flood-fill dark exterior pixels from all 4 borders to alpha=0, preserving interior eyes/mouth."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    pixels = rgba.load()

    visited = [[False] * w for _ in range(h)]
    queue: deque[tuple[int, int]] = deque()

    def is_bg(x: int, y: int) -> bool:
        r, g, b, a = pixels[x, y]
        return a == 0 or max(r, g, b) <= threshold

    for x in range(w):
        for y in (0, h - 1):
            if not visited[y][x] and is_bg(x, y):
                visited[y][x] = True
                queue.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not visited[y][x] and is_bg(x, y):
                visited[y][x] = True
                queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        pixels[cx, cy] = (0, 0, 0, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx] and is_bg(nx, ny):
                visited[ny][nx] = True
                queue.append((nx, ny))

    return rgba


def crop_with_padding(img: Image.Image, pad: int = 4) -> Image.Image:
    """Tightly crop to non-transparent pixels and add transparent margin."""
    bbox = img.getbbox()
    if bbox is None:
        return img
    cropped = img.crop(bbox)
    w, h = cropped.size
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    canvas.paste(cropped, (pad, pad))
    return canvas


def quantize_to_palette(
    img: Image.Image,
    target_height: int = 22,
    palette_path: pathlib.Path = PALETTE_PATH,
    shades: dict[str, RGB] | None = None,
) -> list[list[RGB | None]]:
    """Downsample transparent sprite to a crisp pixel grid mapped strictly to palette.yaml."""
    if shades is None:
        shades = load_rose_pine_shades(palette_path)
    w, h = img.size
    even_h = target_height if target_height % 2 == 0 else target_height + 1
    target_w = max(1, min(24, round((w / max(h, 1)) * even_h)))
    small = img.resize((target_w, even_h), Image.Resampling.BOX)
    px = small.load()

    grid: list[list[RGB | None]] = []
    for y in range(even_h):
        row: list[RGB | None] = []
        for x in range(target_w):
            r, g, b, a = px[x, y]
            if a < 128:
                row.append(None)
                continue
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum >= 225:
                row.append(shades["text"])
            elif lum >= 155:
                row.append(shades["subtle"])
            elif lum >= 65:
                row.append(shades["muted"])
            else:
                row.append(shades["base"])
        grid.append(row)
    return grid


def render_halfblocks(grid: list[list[RGB | None]]) -> str:
    """Render an RGB/None pixel grid as UTF-8 half-blocks with transparent background support."""
    if not grid:
        return ""
    height = len(grid)
    width = len(grid[0])
    padded = list(grid)
    if height % 2 == 1:
        padded.append([None] * width)

    lines: list[str] = []
    for y in range(0, len(padded), 2):
        top_row = padded[y]
        bot_row = padded[y + 1]
        parts: list[str] = []
        styled = False

        for x in range(width):
            top = top_row[x]
            bot = bot_row[x]

            if top is None and bot is None:
                if styled:
                    parts.append("\x1b[0m")
                    styled = False
                parts.append(" ")
            elif top is not None and bot is None:
                if styled:
                    parts.append("\x1b[0m")
                parts.append(f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m▀")
                styled = True
            elif top is None and bot is not None:
                if styled:
                    parts.append("\x1b[0m")
                parts.append(f"\x1b[38;2;{bot[0]};{bot[1]};{bot[2]}m▄")
                styled = True
            else:
                assert top is not None and bot is not None
                if top == bot:
                    if styled:
                        parts.append("\x1b[0m")
                    parts.append(f"\x1b[38;2;{top[0]};{top[1]};{top[2]}m█")
                else:
                    parts.append(
                        f"\x1b[38;2;{top[0]};{top[1]};{top[2]};48;2;{bot[0]};{bot[1]};{bot[2]}m▀"
                    )
                styled = True

        parts.append("\x1b[0m")
        lines.append("".join(parts))

    return "\n".join(lines) + "\n"


def render_halfblock_from_png(
    png_path: pathlib.Path,
    palette: dict,
    target_height: int = 22,
) -> str:
    """Render the half-block fallback string offline from a local ghost PNG and resolved palette."""
    with Image.open(png_path) as raw:
        cleaned = remove_outer_black_background(raw, threshold=65)
        grid = quantize_to_palette(
            crop_with_padding(cleaned, pad=0),
            target_height=target_height,
            shades=shades_from_palette(palette),
        )
    return render_halfblocks(grid)


def generate_assets(
    source_path: pathlib.Path,
    png_out: pathlib.Path = DEFAULT_PNG_OUT,
    halfblock_out: pathlib.Path = DEFAULT_HALFBLOCK_OUT,
    palette_path: pathlib.Path = PALETTE_PATH,
) -> tuple[pathlib.Path, pathlib.Path]:
    """Produce transparent PNG and half-block text fallback from source avatar."""
    raw = Image.open(source_path)
    cleaned = remove_outer_black_background(raw, threshold=65)
    cropped = crop_with_padding(cleaned, pad=6)

    # Save crisp transparent PNG (preserving sharp pixel-art look)
    png_out.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(png_out, format="PNG", optimize=True)

    # Generate Rosé Pine half-block fallback (22px tall => 11 terminal lines)
    grid = quantize_to_palette(crop_with_padding(cleaned, pad=0), target_height=22, palette_path=palette_path)
    halfblock_text = render_halfblocks(grid)
    halfblock_out.parent.mkdir(parents=True, exist_ok=True)
    halfblock_out.write_text(halfblock_text, encoding="utf-8", newline="\n")

    return png_out, halfblock_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Fastfetch ghost PNG and half-block fallback.")
    parser.add_argument("--source", type=pathlib.Path, help="Local source avatar image path.")
    parser.add_argument("--png-out", type=pathlib.Path, default=DEFAULT_PNG_OUT)
    parser.add_argument("--halfblock-out", type=pathlib.Path, default=DEFAULT_HALFBLOCK_OUT)
    args = parser.parse_args()

    src = args.source
    tmp_file: pathlib.Path | None = None
    if src is None:
        if DEFAULT_PNG_OUT.is_file():
            src = DEFAULT_PNG_OUT
        else:
            tmp_file = REPO_ROOT / ".superpowers" / "avatar-download.img"
            tmp_file.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(DEFAULT_AVATAR_URL, tmp_file)
            src = tmp_file

    try:
        png_path, hb_path = generate_assets(src, args.png_out, args.halfblock_out)
        print(f"Generated {png_path} and {hb_path}")
    finally:
        if tmp_file and tmp_file.exists():
            tmp_file.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
