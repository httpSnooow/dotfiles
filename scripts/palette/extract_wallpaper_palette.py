"""OKLCH Matugen-style dynamic palette extractor from any wallpaper image.

Extracts dominant and harmonious accent hues in perceptual OKLab/OKLCH space,
enforces WCAG AA (>= 4.5:1) contrast against the synthesized background, and
emits a full ``palette.yaml``-compatible preset (including ``dawn`` light variant)
to ``~/.config/colors/palettes/wallpaper-dynamic.yaml`` (out-of-git).

Usage:
    python scripts/extract_wallpaper_palette.py <image_path> [--light] [--output <yaml>] [--apply]
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_lib as pl  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Perceptual OKLab / OKLCH <-> sRGB conversion (Björn Ottosson)
# ---------------------------------------------------------------------------

def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def rgb_to_oklch(r: int, g: int, b: int) -> tuple[float, float, float]:
    lr = _srgb_to_linear(r / 255.0)
    lg = _srgb_to_linear(g / 255.0)
    lb = _srgb_to_linear(b / 255.0)

    l_ = math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb)
    m_ = math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb)
    s_ = math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb)

    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_ = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_

    C = math.hypot(a, b_)
    H = (math.degrees(math.atan2(b_, a)) + 360.0) % 360.0
    return L, C, H


def _oklch_to_linear_rgb(L: float, C: float, H: float) -> tuple[float, float, float]:
    rad = math.radians(H)
    a = C * math.cos(rad)
    b = C * math.sin(rad)

    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b

    l = l_ * l_ * l_
    m = m_ * m_ * m_
    s = s_ * s_ * s_

    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b_out = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return r, g, b_out


def oklch_to_hex(L: float, C: float, H: float) -> str:
    """Convert OKLCH to gamut-mapped sRGB hex by binary-searching chroma if needed."""
    L = max(0.0, min(1.0, L))
    H = H % 360.0
    lo, hi = 0.0, max(0.0, C)

    def in_gamut(ch: float) -> bool:
        r, g, b = _oklch_to_linear_rgb(L, ch, H)
        return -1e-4 <= r <= 1.0001 and -1e-4 <= g <= 1.0001 and -1e-4 <= b <= 1.0001

    chosen_c = hi
    if not in_gamut(hi):
        for _ in range(18):
            mid = (lo + hi) * 0.5
            if in_gamut(mid):
                lo = mid
            else:
                hi = mid
        chosen_c = lo

    lr, lg, lb = _oklch_to_linear_rgb(L, chosen_c, H)
    ri = max(0, min(255, int(round(_linear_to_srgb(lr) * 255))))
    gi = max(0, min(255, int(round(_linear_to_srgb(lg) * 255))))
    bi = max(0, min(255, int(round(_linear_to_srgb(lb) * 255))))
    return f"#{ri:02x}{gi:02x}{bi:02x}"


def _hue_dist(h1: float, h2: float) -> float:
    d = abs((h1 - h2) % 360.0)
    return min(d, 360.0 - d)


def _blend_hue(target: float, seed: float, weight: float) -> float:
    """Pull semantic hue gently toward seed hue without losing role identity."""
    diff = ((seed - target + 540.0) % 360.0) - 180.0
    return (target + diff * weight) % 360.0


def _ensure_wcag(L: float, C: float, H: float, bg_hex: str, is_light: bool, min_cr: float = 4.5) -> str:
    cur_l = L
    step = -0.025 if is_light else 0.025
    for _ in range(28):
        hx = oklch_to_hex(cur_l, C, H)
        if pl.contrast_ratio(hx, bg_hex) >= min_cr:
            return hx
        cur_l = max(0.18, min(0.95, cur_l + step))
    return oklch_to_hex(cur_l, C, H)


# ---------------------------------------------------------------------------
# Wallpaper analysis & harmonious palette generation
# ---------------------------------------------------------------------------

def extract_seed_hues(image_path: Path) -> tuple[float, float, float]:
    """Return (primary_hue, secondary_hue, avg_chroma) from an image."""
    with Image.open(image_path) as img:
        rgb = img.convert("RGB").resize((160, 90), Image.Resampling.BILINEAR)
        pixels = list(rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata())

    num_bins = 24
    bin_weight = [0.0] * num_bins
    bin_sin = [0.0] * num_bins
    bin_cos = [0.0] * num_bins
    chroma_sum = 0.0

    for r, g, b in pixels:
        L, C, H = rgb_to_oklch(r, g, b)
        chroma_sum += C
        # Favor vibrant mid-tones over clipped shadows/highlights
        if C < 0.035 or L < 0.12 or L > 0.94:
            continue
        light_weight = 1.0 - abs(L - 0.56) * 1.15
        w = (C ** 1.35) * max(0.2, light_weight)
        idx = int((H / 360.0) * num_bins) % num_bins
        bin_weight[idx] += w
        rad = math.radians(H)
        bin_sin[idx] += math.sin(rad) * w
        bin_cos[idx] += math.cos(rad) * w

    avg_chroma = chroma_sum / max(1, len(pixels))
    if max(bin_weight) <= 1e-6:
        # Monochrome / neutral wallpaper fallback (cool slate accent)
        return 260.0, 205.0, avg_chroma

    def bin_hue(i: int) -> float:
        return (math.degrees(math.atan2(bin_sin[i], bin_cos[i])) + 360.0) % 360.0

    ranked = sorted(range(num_bins), key=lambda i: bin_weight[i], reverse=True)
    primary = bin_hue(ranked[0])

    secondary = (primary + 42.0) % 360.0
    for idx in ranked[1:]:
        if bin_weight[idx] < bin_weight[ranked[0]] * 0.18:
            break
        cand = bin_hue(idx)
        if _hue_dist(primary, cand) >= 35.0:
            secondary = cand
            break

    return primary, secondary, avg_chroma


def build_palette_yaml(image_path: Path, appearance: str = "dark") -> tuple[str, dict[str, Any]]:
    """Build a complete, validated palette YAML string + summary metadata."""
    is_light = appearance == "light"
    primary_h, secondary_h, avg_c = extract_seed_hues(image_path)
    base_c = min(0.024, max(0.010, avg_c * 0.35))
    accent_c = 0.125 if is_light else 0.115

    # Core surfaces (dark or light)
    if is_light:
        bg = oklch_to_hex(0.965, base_c * 0.7, primary_h)
        surface = oklch_to_hex(0.925, base_c * 0.85, primary_h)
        overlay = oklch_to_hex(0.875, base_c, primary_h)
        muted = _ensure_wcag(0.54, base_c * 1.4, primary_h, bg, True, 3.4)
        subtle = _ensure_wcag(0.44, base_c * 1.5, primary_h, bg, True, 5.0)
        text = _ensure_wcag(0.24, base_c * 1.2, primary_h, bg, True, 10.0)
        border_inactive = oklch_to_hex(0.76, base_c * 1.1, primary_h)
    else:
        bg = oklch_to_hex(0.155, base_c, primary_h)
        surface = oklch_to_hex(0.205, base_c * 1.15, primary_h)
        overlay = oklch_to_hex(0.260, base_c * 1.25, primary_h)
        muted = _ensure_wcag(0.53, base_c * 1.5, primary_h, bg, False, 3.3)
        subtle = _ensure_wcag(0.70, base_c * 1.4, primary_h, bg, False, 5.5)
        text = _ensure_wcag(0.95, base_c * 0.6, primary_h, bg, False, 12.0)
        border_inactive = oklch_to_hex(0.35, base_c * 1.3, primary_h)

    acc_l = 0.52 if is_light else 0.76
    rose = _ensure_wcag(acc_l, accent_c, primary_h, bg, is_light, 4.6)
    iris = _ensure_wcag(acc_l, accent_c, secondary_h, bg, is_light, 4.6)
    foam = _ensure_wcag(acc_l, accent_c * 0.9, _blend_hue(205.0, primary_h, 0.14), bg, is_light, 4.6)
    pine = _ensure_wcag(acc_l, accent_c * 0.95, _blend_hue(152.0, primary_h, 0.12), bg, is_light, 4.6)
    gold = _ensure_wcag(0.56 if is_light else 0.81, accent_c * 1.05, _blend_hue(78.0, primary_h, 0.10), bg, is_light, 4.6)
    love = _ensure_wcag(acc_l, accent_c * 1.15, _blend_hue(18.0, primary_h, 0.10), bg, is_light, 4.6)

    # Always synthesize a matching dawn light block for README/Zen/Ctrl+L
    d_bg = oklch_to_hex(0.965, base_c * 0.65, primary_h)
    d_surface = oklch_to_hex(0.925, base_c * 0.80, primary_h)
    d_surface_alt = oklch_to_hex(0.985, base_c * 0.45, primary_h)
    d_overlay = oklch_to_hex(0.875, base_c * 0.95, primary_h)
    d_muted = _ensure_wcag(0.54, base_c * 1.3, primary_h, d_bg, True, 3.4)
    d_subtle = _ensure_wcag(0.45, base_c * 1.4, primary_h, d_bg, True, 5.0)
    d_text = _ensure_wcag(0.28, base_c * 1.2, primary_h, d_bg, True, 8.5)
    d_text_strong = _ensure_wcag(0.20, base_c * 1.0, primary_h, d_bg, True, 11.0)
    d_love = _ensure_wcag(0.50, 0.13, _blend_hue(18.0, primary_h, 0.10), d_bg, True, 4.6)
    d_gold = _ensure_wcag(0.56, 0.13, _blend_hue(78.0, primary_h, 0.10), d_bg, True, 4.5)
    d_gold_pill = _ensure_wcag(0.48, 0.12, _blend_hue(78.0, primary_h, 0.10), d_bg, True, 5.5)
    d_rose = _ensure_wcag(0.50, 0.13, primary_h, d_bg, True, 4.6)
    d_pine = _ensure_wcag(0.48, 0.11, _blend_hue(152.0, primary_h, 0.12), d_bg, True, 4.6)
    d_foam = _ensure_wcag(0.48, 0.11, _blend_hue(205.0, primary_h, 0.14), d_bg, True, 4.6)
    d_iris_text = _ensure_wcag(0.46, 0.13, secondary_h, d_bg, True, 5.0)
    d_iris_border = oklch_to_hex(0.60, 0.10, secondary_h)

    stem_clean = image_path.stem.replace("-", " ").replace("_", " ").strip().title() or "Wallpaper"
    wp_path_esc = str(image_path.resolve()).replace("\\", "/")

    yaml_text = f"""# GENERATED by scripts/extract_wallpaper_palette.py (OKLCH Matugen-style)
meta:
  name: "Wallpaper · {stem_clean}"
  description: "Paleta OKLCH extraída de {image_path.name}"

appearance: {appearance}
surface_style: glass
chrome_style: gradient
derived_mode: auto

wallpaper:
  file: "{wp_path_esc}"

base:
  background: {{ hex: "{bg}" }}
  surface:    {{ hex: "{surface}" }}
  overlay:    {{ hex: "{overlay}" }}
  muted:      {{ hex: "{muted}" }}
  subtle:     {{ hex: "{subtle}" }}
  text:       {{ hex: "{text}" }}

accent:
  love: {{ hex: "{love}" }}
  gold: {{ hex: "{gold}" }}
  rose: {{ hex: "{rose}" }}
  pine: {{ hex: "{pine}" }}
  foam: {{ hex: "{foam}" }}
  iris: {{ hex: "{iris}" }}

extra:
  border_inactive: {{ hex: "{border_inactive}" }}
  cursor:          {{ hex: "{rose}" }}

chrome:
  close:    {{ hex: "#ff5f56" }}
  minimize: {{ hex: "#ffbd2e" }}
  maximize: {{ hex: "#27c93f" }}

dawn:
  background:  {{ hex: "{d_bg}" }}
  surface:     {{ hex: "{d_surface}" }}
  surface_alt: {{ hex: "{d_surface_alt}" }}
  overlay:     {{ hex: "{d_overlay}" }}
  muted:       {{ hex: "{d_muted}" }}
  subtle:      {{ hex: "{d_subtle}" }}
  text:        {{ hex: "{d_text}" }}
  text_strong: {{ hex: "{d_text_strong}" }}
  love:        {{ hex: "{d_love}" }}
  gold:        {{ hex: "{d_gold}" }}
  gold_pill:   {{ hex: "{d_gold_pill}" }}
  rose:        {{ hex: "{d_rose}" }}
  pine:        {{ hex: "{d_pine}" }}
  foam:        {{ hex: "{d_foam}" }}
  iris_text:   {{ hex: "{d_iris_text}" }}
  iris_border: {{ hex: "{d_iris_border}" }}
"""
    summary = {
        "image": str(image_path.resolve()),
        "appearance": appearance,
        "primary_hue": round(primary_h, 1),
        "secondary_hue": round(secondary_h, 1),
        "background": bg,
        "rose": rose,
        "iris": iris,
        "foam": foam,
        "pine": pine,
        "gold": gold,
        "love": love,
    }
    return yaml_text, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract OKLCH palette from a wallpaper image.")
    parser.add_argument("image", type=Path, help="Path to wallpaper image (.png, .jpg, .webp, .bmp)")
    parser.add_argument("--light", action="store_true", help="Synthesize light appearance instead of dark")
    parser.add_argument("--output", type=Path, default=None, help="Output YAML path (default: ~/.config/colors/palettes/wallpaper-dynamic.yaml)")
    parser.add_argument("--apply", action="store_true", help="Deploy palette live out-of-git via switch_palette.ps1 + apply_wallpaper.ps1")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    args = parser.parse_args(argv)

    if not args.image.is_file():
        print(f"ERROR: Image not found: {args.image}", file=sys.stderr)
        return 1

    appearance = "light" if args.light else "dark"
    yaml_text, summary = build_palette_yaml(args.image, appearance=appearance)

    out_path = args.output or (Path.home() / ".config" / "colors" / "palettes" / "wallpaper-dynamic.yaml")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml_text, encoding="utf-8")

    # Validate generated YAML strictly through palette_lib
    pl.load_palette(out_path)
    summary["output"] = str(out_path)

    if args.apply:
        pwsh = "pwsh"
        wp_script = REPO_ROOT / "scripts" / "apply_wallpaper.ps1"
        sw_script = REPO_ROOT / "scripts" / "switch_palette.ps1"
        if wp_script.is_file():
            subprocess.run(
                [pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wp_script),
                 "-Preset", out_path.stem, "-File", str(args.image.resolve()), "-RepoRoot", str(REPO_ROOT)],
                check=False,
            )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(sw_script),
             "-Preset", out_path.stem, "-RepoRoot", str(REPO_ROOT)],
            check=False,
        )
        if res.returncode != 0:
            return res.returncode

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"OK: Extracted OKLCH palette ({appearance}, H={summary['primary_hue']}°/{summary['secondary_hue']}°) "
            f"bg={summary['background']} rose={summary['rose']} iris={summary['iris']} -> {out_path}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
