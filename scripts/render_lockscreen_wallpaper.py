#!/usr/bin/env python3
"""Render hyprlock-style Lock Screen wallpaper copies into ProgramData cache.

Safety invariant:
    NEVER modifies, renames, or deletes any source wallpaper under
    ``%USERPROFILE%\\Pictures\\wallpapers`` or ``HKCU\\Control Panel\\Desktop\\WallPaper``
    (which are used by desktop Mica/Acrylic sampling and Windhawk ``alt-tab-flip-3d``).
    Only writes processed copies into the dedicated ``lockscreen`` cache directory.

Supports optional out-of-git dedicated Lock Screen wallpaper overrides in
``~/.config/colors/wallpapers.local.json``:
    {
      "rose-pine-nebula": {
        "lockscreen": "C:\\\\Users\\\\forro\\\\Pictures\\\\wallpapers\\\\my-lock.jpg"
      },
      "_lockscreen": "C:\\\\Users\\\\forro\\\\Pictures\\\\wallpapers\\\\fallback-lock.jpg"
    }
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

RENDER_ALGORITHM_VERSION = 1


def _expand_path(raw: str | None) -> Path | None:
    if not raw or not isinstance(raw, str):
        return None
    s = os.path.expandvars(raw.strip())
    if not s:
        return None
    return Path(s).expanduser()


def _parse_hex(hexcolor: str) -> tuple[int, int, int]:
    h = hexcolor.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"invalid hex color: {hexcolor!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def resolve_lockscreen_source(
    cfg: dict[str, Any],
    overrides_path: Path | None = None,
) -> Path | None:
    """Resolve source wallpaper for the Lock Screen without mutating desktop wallpaper."""
    ls = cfg.get("lock_screen") if isinstance(cfg.get("lock_screen"), dict) else {}
    recolor = cfg.get("msstyles_recolor") if isinstance(cfg.get("msstyles_recolor"), dict) else {}
    slug = str(recolor.get("slug") or "").strip().lower()

    # 1. Optional out-of-git override in ~/.config/colors/wallpapers.local.json
    if overrides_path is not None and overrides_path.is_file():
        try:
            loaded = json.loads(overrides_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            loaded = None
        if isinstance(loaded, dict):
            candidates: list[str] = []
            if slug and isinstance(loaded.get(slug), dict):
                v = loaded[slug].get("lockscreen")
                if isinstance(v, str) and v.strip():
                    candidates.append(v.strip())
            global_ls = loaded.get("_lockscreen")
            if isinstance(global_ls, str) and global_ls.strip():
                candidates.append(global_ls.strip())
            for raw in candidates:
                p = _expand_path(raw)
                if p is not None and p.is_file():
                    return p

    # 2. Explicit lock_screen.source_wallpaper in config, else wallpaper_static
    for raw in (ls.get("source_wallpaper"), cfg.get("wallpaper_static")):
        p = _expand_path(raw if isinstance(raw, str) else None)
        if p is not None and p.is_file():
            return p
    return None


def compute_render_signature(src: Path, render_cfg: dict[str, Any]) -> str:
    st = src.stat()
    payload = {
        "alg": RENDER_ALGORITHM_VERSION,
        "src_name": src.name.lower(),
        "src_size": st.st_size,
        "src_mtime_ns": st.st_mtime_ns,
        "render": render_cfg,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:8]


def _build_radial_mask(
    width: int,
    height: int,
    radial_strength: float,
) -> "Any":
    """Build a smooth elliptical radial vignette alpha mask at compact resolution."""
    from PIL import Image

    mw = 320
    mh = max(120, int(round(mw * (height / max(1, width)))))
    buf = bytearray(mw * mh)
    cx = (mw - 1) * 0.5
    cy = (mh - 1) * 0.54
    inv_cx = 1.0 / max(1.0, cx)
    inv_cy = 1.0 / max(1.0, cy)

    idx = 0
    for y in range(mh):
        dy = (y - cy) * inv_cy
        dy2 = dy * dy
        for x in range(mw):
            dx = (x - cx) * inv_cx
            dist = math.sqrt(dx * dx + dy2)
            r_norm = max(0.0, min(1.0, (dist - 0.45) / 0.96))
            rad_a = radial_strength * (r_norm * r_norm)
            buf[idx] = max(0, min(255, int(rad_a * 255.0 + 0.5)))
            idx += 1

    small = Image.frombytes("L", (mw, mh), bytes(buf))
    return small.resize((width, height), Image.Resampling.BICUBIC)


def _build_top_scrim_mask(
    width: int,
    height: int,
    top_scrim_strength: float,
) -> "Any":
    """Build a smooth top-band gradient alpha mask for Lock Screen clock legibility."""
    from PIL import Image

    mh = max(120, min(320, height))
    buf = bytearray(mh)
    for y in range(mh):
        yn = y / max(1, mh - 1)
        if yn < 0.45 and top_scrim_strength > 0.0:
            t = 1.0 - (yn / 0.45)
            top_a = top_scrim_strength * (t * t)
        else:
            top_a = 0.0
        buf[y] = max(0, min(255, int(top_a * 255.0 + 0.5)))

    strip = Image.frombytes("L", (1, mh), bytes(buf))
    return strip.resize((width, height), Image.Resampling.BICUBIC)


def _build_vignette_mask(
    width: int,
    height: int,
    radial_strength: float,
    top_scrim_strength: float,
) -> "Any":
    """Build a smooth radial + top-weighted vignette alpha mask at reduced res then upscale."""
    from PIL import Image

    # Compute smoothly at compact grid (320px wide) then bicubic-upscale -> <10ms on 4K images
    mw = 320
    mh = max(120, int(round(mw * (height / max(1, width)))))
    buf = bytearray(mw * mh)
    cx = (mw - 1) * 0.5
    cy = (mh - 1) * 0.54  # slightly below center so the top-center clock band gets extra contrast
    inv_cx = 1.0 / max(1.0, cx)
    inv_cy = 1.0 / max(1.0, cy)

    idx = 0
    for y in range(mh):
        yn = y / max(1, mh - 1)
        # Smooth top scrim (strongest at y=0..0.18, fading to 0 by y=0.45) for clock legibility
        if yn < 0.45 and top_scrim_strength > 0.0:
            t = 1.0 - (yn / 0.45)
            top_a = top_scrim_strength * (t * t)
        else:
            top_a = 0.0

        dy = (y - cy) * inv_cy
        dy2 = dy * dy
        for x in range(mw):
            dx = (x - cx) * inv_cx
            dist = math.sqrt(dx * dx + dy2)
            # Gentle elliptical falloff starting at r=0.45 out to corners (~1.41)
            r_norm = max(0.0, min(1.0, (dist - 0.45) / 0.96))
            rad_a = radial_strength * (r_norm * r_norm)
            # Combine via screen/over-like union
            alpha = 1.0 - (1.0 - rad_a) * (1.0 - top_a)
            buf[idx] = max(0, min(255, int(alpha * 255.0 + 0.5)))
            idx += 1

    small = Image.frombytes("L", (mw, mh), bytes(buf))
    return small.resize((width, height), Image.Resampling.BICUBIC)


def render_lockscreen_image(
    src: Path,
    dst: Path,
    render_cfg: dict[str, Any],
) -> Path:
    """Process ``src`` into ``dst`` with subtle hyprlock-style blur, tint, and vignette."""
    from PIL import Image, ImageFilter

    blur_radius = float(render_cfg.get("blur_radius", 5.5))
    vignette_strength = max(0.0, min(0.85, float(render_cfg.get("vignette_strength", 0.34))))
    top_scrim_strength = max(0.0, min(0.85, float(render_cfg.get("top_scrim_strength", 0.22))))
    tint_strength = max(0.0, min(0.5, float(render_cfg.get("tint_strength", 0.06))))
    tint_hex = str(render_cfg.get("tint_hex", "#181818"))
    top_scrim_hex = str(render_cfg.get("top_scrim_hex") or tint_hex)
    tint_rgb = _parse_hex(tint_hex)
    top_scrim_rgb = _parse_hex(top_scrim_hex)

    with Image.open(src) as im:
        img = im.convert("RGB")
        # Scale blur radius gently to image resolution (tuned for 1920px baseline)
        scale = max(0.5, min(2.0, img.width / 1920.0))
        eff_blur = max(0.0, blur_radius * scale)
        if eff_blur > 0.05:
            img = img.filter(ImageFilter.GaussianBlur(radius=eff_blur))

        if tint_strength > 0.0:
            tint_layer = Image.new("RGB", img.size, tint_rgb)
            img = Image.blend(img, tint_layer, tint_strength)

        if top_scrim_rgb == tint_rgb:
            if vignette_strength > 0.0 or top_scrim_strength > 0.0:
                mask = _build_vignette_mask(img.width, img.height, vignette_strength, top_scrim_strength)
                vignette_layer = Image.new("RGB", img.size, tint_rgb)
                img.paste(vignette_layer, (0, 0), mask)
        else:
            if vignette_strength > 0.0:
                rad_mask = _build_radial_mask(img.width, img.height, vignette_strength)
                img.paste(Image.new("RGB", img.size, tint_rgb), (0, 0), rad_mask)
            if top_scrim_strength > 0.0:
                top_mask = _build_top_scrim_mask(img.width, img.height, top_scrim_strength)
                img.paste(Image.new("RGB", img.size, top_scrim_rgb), (0, 0), top_mask)

        dst.parent.mkdir(parents=True, exist_ok=True)
        # Atomic-ish temp write in same dir so ProgramData ACL inheritance is preserved cleanly
        tmp = dst.with_name(f".{dst.name}.tmp")
        try:
            ext = dst.suffix.lower()
            if ext == ".png":
                img.save(tmp, format="PNG", optimize=True)
            else:
                img.save(tmp, format="JPEG", quality=92, subsampling=0)
            os.replace(tmp, dst)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
    return dst


def cleanup_stale_rendered(cache_dir: Path, slug: str, keep: Path) -> None:
    """Remove stale hashed renders for the same palette slug inside cache_dir only."""
    if not slug or not cache_dir.is_dir():
        return
    prefix = f"{slug}-ls-"
    keep_resolved = keep.resolve()
    for entry in cache_dir.iterdir():
        if not entry.is_file():
            continue
        if entry.name.lower().startswith(prefix.lower()):
            try:
                if entry.resolve() != keep_resolved:
                    entry.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True, type=Path, help="path to windows-theme.json")
    ap.add_argument("--overrides", type=Path, default=None, help="path to wallpapers.local.json")
    ap.add_argument("--output-dir", type=Path, default=None, help="override destination cache directory")
    ap.add_argument("--dry-run", action="store_true", help="print target output path without writing")
    ap.add_argument("--force", action="store_true", help="re-render even if cache hit exists")
    args = ap.parse_args(argv)

    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    ls = cfg.get("lock_screen") if isinstance(cfg.get("lock_screen"), dict) else {}
    render_cfg = ls.get("render") if isinstance(ls.get("render"), dict) else {}

    overrides = args.overrides
    if overrides is None:
        overrides = Path.home() / ".config" / "colors" / "wallpapers.local.json"

    src = resolve_lockscreen_source(cfg, overrides_path=overrides)
    if src is None:
        print("WARN: No valid lock screen source wallpaper found", file=sys.stderr)
        return 2

    cache_path = _expand_path(ls.get("wallpaper_cache_path"))
    if args.output_dir is not None:
        out_dir = args.output_dir
    elif cache_path is not None:
        out_dir = cache_path.parent
    else:
        print("WARN: No lock screen cache directory configured", file=sys.stderr)
        return 2

    recolor = cfg.get("msstyles_recolor") if isinstance(cfg.get("msstyles_recolor"), dict) else {}
    slug = str(recolor.get("slug") or src.stem).strip().lower()
    ext = ".png" if src.suffix.lower() == ".png" else ".jpg"

    enabled = bool(render_cfg.get("enabled", True))
    if not enabled:
        dst = out_dir / f"{slug}{ext}"
        if not args.dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
            import shutil

            shutil.copyfile(src, dst)
        print(str(dst))
        return 0

    sig = compute_render_signature(src, render_cfg)
    dst = out_dir / f"{slug}-ls-{sig}{ext}"
    if args.dry_run:
        print(str(dst))
        return 0

    if args.force or not dst.is_file():
        render_lockscreen_image(src, dst, render_cfg)
        cleanup_stale_rendered(out_dir, slug, dst)
    print(str(dst))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
