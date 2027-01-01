"""Programmatic Windows 11 .msstyles recolorer (Phase 2A — ProgramData DWM-safe).

Parses and patches VARIANT/NORMAL TMT_COLOR entries, IMAGE PNG sprites, and
chromatic-only pixels of DWM STREAM/1374 using Win32 PE resource APIs (ctypes)
and Pillow — zero Admin/UAC required after one-time ProgramData folder ACL setup.

CRITICAL SAFETY INVARIANT:
  dwm.exe runs as Window Manager\\DWM-1 and CANNOT read files inside %LOCALAPPDATA%
  (triggers 0x80070005 E_ACCESSDENIED crash loop). Recolored .msstyles MUST live
  in C:\\ProgramData\\chezmoi-theme-sync\\msstyles\\ (created via shutil.copyfile so
  files inherit Everyone + ALL APPLICATION PACKAGES ReadAndExecute ACLs).
"""

from __future__ import annotations

import argparse
import colorsys
import ctypes
import io
import json
import math
import os
import shutil
import struct
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from palette_lib import mix, parse_hex  # noqa: E402

RECOLOR_ALGORITHM_VERSION = 1
DEFAULT_CACHE_DIR = r"%ProgramData%\chezmoi-theme-sync\msstyles"

_LOAD_LIBRARY_AS_DATAFILE = 0x00000002
_TMT_COLOR = 204
_DEFAULT_LANG_ID = 1033
_DWM_CHROMATIC_STREAM_ID = 1374
_HEADER_STRUCT = struct.Struct("<8i")

_ENUMRESNAMEPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_ENUMRESLANGPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p
)

_AYU_DARK_NEUTRAL_ANCHORS: tuple[tuple[int, int, int], ...] = (
    (0x0F, 0x14, 0x19),  # bg0
    (0x25, 0x33, 0x40),  # surface/selection
    (0x56, 0x5B, 0x66),  # muted
    (0xE6, 0xE1, 0xCF),  # text
    (0xB1, 0xB7, 0xBB),  # subtle
)

_AYU_LIGHT_NEUTRAL_ANCHORS: tuple[tuple[int, int, int], ...] = (
    (0xFA, 0xFA, 0xFA),  # bg
    (0xF0, 0xF1, 0xF5),  # surface
    (0xAA, 0xB0, 0xB6),  # border/overlay
    (0x5C, 0x67, 0x73),  # text/subtle
    (0x01, 0x16, 0x27),  # deep ink
    (0x77, 0x77, 0x5C),  # muted
)


def _setup_kernel32() -> Any:
    k32 = ctypes.windll.kernel32
    k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    k32.LoadLibraryExW.restype = wintypes.HMODULE
    k32.FreeLibrary.argtypes = [wintypes.HMODULE]
    k32.FreeLibrary.restype = wintypes.BOOL
    k32.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    k32.FindResourceW.restype = wintypes.HRSRC
    k32.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HRSRC]
    k32.LoadResource.restype = wintypes.HGLOBAL
    k32.LockResource.argtypes = [wintypes.HGLOBAL]
    k32.LockResource.restype = ctypes.c_void_p
    k32.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HRSRC]
    k32.SizeofResource.restype = wintypes.DWORD
    k32.EnumResourceNamesW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, _ENUMRESNAMEPROC, ctypes.c_void_p]
    k32.EnumResourceNamesW.restype = wintypes.BOOL
    k32.EnumResourceLanguagesW.argtypes = [
        wintypes.HMODULE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        _ENUMRESLANGPROC,
        ctypes.c_void_p,
    ]
    k32.EnumResourceLanguagesW.restype = wintypes.BOOL
    k32.FindResourceExW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD]
    k32.FindResourceExW.restype = wintypes.HRSRC
    k32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k32.BeginUpdateResourceW.restype = wintypes.HANDLE
    k32.UpdateResourceW.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.WORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    k32.UpdateResourceW.restype = wintypes.BOOL
    k32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    k32.EndUpdateResourceW.restype = wintypes.BOOL
    return k32


def _rgb_dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t + 0.5),
        int(c1[1] + (c2[1] - c1[1]) * t + 0.5),
        int(c1[2] + (c2[2] - c1[2]) * t + 0.5),
    )


def _hls_to_rgb_bytes(h: float, l: float, s: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return (
        max(0, min(255, int(r * 255 + 0.5))),
        max(0, min(255, int(g * 255 + 0.5))),
        max(0, min(255, int(b * 255 + 0.5))),
    )


class PaletteRemapper:
    """Maps AYU NA visual style colors perceptually onto a resolved palette.yaml."""

    def __init__(self, palette_spec: dict[str, Any]) -> None:
        self.appearance: str = str(palette_spec.get("appearance", "dark")).lower()
        b = palette_spec["base"]
        a = palette_spec["accent"]
        border_inactive = palette_spec.get("extra", {}).get("border_inactive", b["overlay"])

        bg = parse_hex(b["background"])
        surf = parse_hex(b["surface"])
        over = parse_hex(b["overlay"])
        muted = parse_hex(b["muted"])
        subtle = parse_hex(b["subtle"])
        text = parse_hex(b["text"])
        border = parse_hex(border_inactive)

        if self.appearance == "light":
            self._anchors = _AYU_LIGHT_NEUTRAL_ANCHORS
            self._neutral_sat_cutoff = 0.24
            self._ramp: list[tuple[float, tuple[int, int, int]]] = [
                (0.08, text),
                (0.41, subtle),
                (0.52, muted),
                (0.69, border),
                (0.82, over),
                (0.95, surf),
                (0.98, bg),
                (1.00, bg),
            ]
        else:
            text_bright = parse_hex(mix(b["text"], "#ffffff", 0.55))
            self._anchors = _AYU_DARK_NEUTRAL_ANCHORS
            self._neutral_sat_cutoff = 0.28
            self._ramp = [
                (0.08, bg),
                (0.20, surf),
                (0.37, over),
                (0.50, muted),
                (0.71, subtle),
                (0.857, text),
                (1.00, text_bright),
            ]

        self._accents_hls: dict[str, tuple[float, float, float]] = {}
        for role in ("love", "gold", "rose", "pine", "foam", "iris"):
            ar, ag, ab = parse_hex(a[role])
            self._accents_hls[role] = colorsys.rgb_to_hls(ar / 255.0, ag / 255.0, ab / 255.0)

        self._rgb_cache: dict[tuple[int, int, int], tuple[int, int, int]] = {}
        self._chroma_cache: dict[tuple[int, int, int], tuple[int, int, int]] = {}

    def _eval_neutral_ramp(self, lum: float) -> tuple[int, int, int]:
        ramp = self._ramp
        if lum <= ramp[0][0]:
            return ramp[0][1]
        if lum >= ramp[-1][0]:
            return ramp[-1][1]
        for i in range(len(ramp) - 1):
            l0, c0 = ramp[i]
            l1, c1 = ramp[i + 1]
            if l0 <= lum <= l1:
                if l1 <= l0:
                    return c1
                return _lerp_rgb(c0, c1, (lum - l0) / (l1 - l0))
        return ramp[-1][1]

    def _is_neutral(self, rgb: tuple[int, int, int], l: float, s: float) -> bool:
        if s < self._neutral_sat_cutoff or l < 0.10 or l > 0.90:
            return True
        for anchor in self._anchors:
            if _rgb_dist(rgb, anchor) <= 18.0:
                return True
        return False

    def _map_chromatic(self, h: float, l: float, s: float) -> tuple[int, int, int]:
        deg = (h * 360.0) % 360.0
        if deg >= 330.0 or deg < 18.0:
            role = "love"
        elif deg < 42.0:
            role = "rose"
        elif deg < 64.0:
            role = "gold"
        elif deg < 86.0:
            role = "rose"
        elif deg < 165.0:
            role = "pine"
        elif deg < 205.0:
            role = "foam"
        elif deg < 255.0:
            role = "rose"
        else:
            role = "iris"

        th, tl, ts = self._accents_hls[role]
        adjusted_l = max(0.15, min(0.88, tl + 0.55 * (l - 0.50)))
        return _hls_to_rgb_bytes(th, adjusted_l, ts)

    def remap_rgb(self, r: int, g: int, b: int) -> tuple[int, int, int]:
        key = (r, g, b)
        cached = self._rgb_cache.get(key)
        if cached is not None:
            return cached
        h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        if self._is_neutral(key, l, s):
            out = self._eval_neutral_ramp(l)
        else:
            out = self._map_chromatic(h, l, s)
        self._rgb_cache[key] = out
        return out

    def remap_chromatic_only(self, r: int, g: int, b: int) -> tuple[int, int, int]:
        """Remap only high-chroma accent pixels (used for DWM STREAM/1374 to preserve masks/shadows)."""
        key = (r, g, b)
        cached = self._chroma_cache.get(key)
        if cached is not None:
            return cached
        h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        if s >= 0.30 and 0.15 < l < 0.88:
            out = self._map_chromatic(h, l, s)
        else:
            out = key
        self._chroma_cache[key] = out
        return out


def read_variant_normal_bytes(msstyles_path: Path | str) -> bytes:
    """Read raw VARIANT/NORMAL resource bytes from an .msstyles PE file."""
    k32 = _setup_kernel32()
    path_str = str(Path(msstyles_path))
    hmod = k32.LoadLibraryExW(path_str, None, _LOAD_LIBRARY_AS_DATAFILE)
    if not hmod:
        raise OSError(f"LoadLibraryExW failed for {path_str}")
    try:
        hrsrc = k32.FindResourceW(hmod, ctypes.c_wchar_p("NORMAL"), ctypes.c_wchar_p("VARIANT"))
        if not hrsrc:
            raise ValueError(f"VARIANT/NORMAL resource not found in {path_str}")
        size = k32.SizeofResource(hmod, hrsrc)
        hglob = k32.LoadResource(hmod, hrsrc)
        ptr = k32.LockResource(hglob)
        if not ptr or size <= 0:
            raise ValueError(f"Empty or unreadable VARIANT/NORMAL in {path_str}")
        return ctypes.string_at(ptr, size)
    finally:
        k32.FreeLibrary(hmod)


def parse_variant_normal(raw: bytes) -> list[tuple[int, int, int, int, int, int, int, int]]:
    """Validate and walk 100% of libmsstyle PropertyHeader entries in VARIANT/NORMAL."""
    total = len(raw)
    if total < 32:
        raise ValueError(f"VARIANT/NORMAL too small: {total} bytes")
    pos = 0
    entries: list[tuple[int, int, int, int, int, int, int, int]] = []
    while pos + 32 <= total:
        hdr = _HEADER_STRUCT.unpack_from(raw, pos)
        name_id, type_id, _cls_id, _part_id, _state_id, short_flag, _res, size = hdr
        if name_id < 0 or type_id < 0 or type_id > 300:
            raise ValueError(f"Invalid PropertyHeader at offset {pos}: name={name_id}, type={type_id}")
        entries.append(hdr)
        if short_flag != 0:
            pos += 32
            continue
        if size < 0 or pos + 32 + size > total:
            raise ValueError(f"Truncated PropertyHeader payload at offset {pos}: size={size}, total={total}")
        step = 32 + size
        if step % 8 != 0:
            step += 8 - (step % 8)
        if pos + step > total:
            raise ValueError(f"Truncated aligned entry at offset {pos}: step={step}, total={total}")
        pos += step
    if pos != total:
        raise ValueError(f"Unparsed trailing bytes in VARIANT/NORMAL: pos={pos}, total={total}")
    return entries


def recolor_variant_normal(raw: bytes, remapper: PaletteRemapper) -> tuple[bytes, int]:
    """Recolor all TMT_COLOR (typeID=204, size=4) entries in VARIANT/NORMAL."""
    parse_variant_normal(raw)
    buf = bytearray(raw)
    total = len(buf)
    pos = 0
    recolored = 0
    while pos + 32 <= total:
        _name_id, type_id, _cls_id, _part_id, _state_id, short_flag, _res, size = _HEADER_STRUCT.unpack_from(buf, pos)
        if short_flag != 0:
            pos += 32
            continue
        if type_id == _TMT_COLOR and size == 4:
            r, g, b, a = buf[pos + 32 : pos + 36]
            nr, ng, nb = remapper.remap_rgb(r, g, b)
            buf[pos + 32] = nr
            buf[pos + 33] = ng
            buf[pos + 34] = nb
            buf[pos + 35] = a
            recolored += 1
        step = 32 + size
        if step % 8 != 0:
            step += 8 - (step % 8)
        pos += step
    return bytes(buf), recolored


def _res_arg(ident: int | str) -> ctypes.c_void_p | ctypes.c_wchar_p:
    return ctypes.c_void_p(ident) if isinstance(ident, int) else ctypes.c_wchar_p(ident)


def _decode_res_ptr(ptr: int | None) -> int | str:
    if ptr is None:
        raise ValueError("Null resource identifier pointer")
    if ptr < 0x10000:
        return int(ptr)
    return ctypes.wstring_at(ptr)


def read_resource_map(msstyles_path: Path | str, rtype_name: str) -> dict[int | str, tuple[bytes, int]]:
    """Read all resources of type ``rtype_name`` -> ``{res_id_or_name: (raw_bytes, lang_id)}``."""
    k32 = _setup_kernel32()
    path_str = str(Path(msstyles_path))
    hmod = k32.LoadLibraryExW(path_str, None, _LOAD_LIBRARY_AS_DATAFILE)
    if not hmod:
        raise OSError(f"LoadLibraryExW failed for {path_str}")
    try:
        names: list[int | str] = []

        @_ENUMRESNAMEPROC
        def _on_name(_h, _t, n, _lp):
            names.append(_decode_res_ptr(n))
            return True

        t_arg = _res_arg(rtype_name)
        k32.EnumResourceNamesW(hmod, t_arg, _on_name, 0)

        out: dict[int | str, tuple[bytes, int]] = {}
        for name in names:
            langs: list[int] = []

            @_ENUMRESLANGPROC
            def _on_lang(_h, _t, _n, lang_id, _lp):
                langs.append(int(lang_id))
                return True

            n_arg = _res_arg(name)
            k32.EnumResourceLanguagesW(hmod, t_arg, n_arg, _on_lang, 0)
            lang = langs[0] if langs else _DEFAULT_LANG_ID
            hrsrc = k32.FindResourceExW(hmod, t_arg, n_arg, lang)
            if not hrsrc:
                hrsrc = k32.FindResourceW(hmod, n_arg, t_arg)
            if not hrsrc:
                continue
            size = k32.SizeofResource(hmod, hrsrc)
            hglob = k32.LoadResource(hmod, hrsrc)
            ptr = k32.LockResource(hglob)
            if ptr and size > 0:
                out[name] = (ctypes.string_at(ptr, size), lang)
        return out
    finally:
        k32.FreeLibrary(hmod)


def recolor_png_bytes(
    blob: bytes,
    remapper: PaletteRemapper,
    *,
    chromatic_only: bool = False,
) -> tuple[bytes, bool]:
    """Recolor a PNG image preserving alpha bit-for-bit; returns (bytes, changed)."""
    if not blob.startswith(b"\x89PNG"):
        return blob, False

    from PIL import Image

    im = Image.open(io.BytesIO(blob)).convert("RGBA")
    raw = bytearray(im.tobytes())
    remap_fn = remapper.remap_chromatic_only if chromatic_only else remapper.remap_rgb
    changed = False

    for i in range(0, len(raw), 4):
        if raw[i + 3] == 0:
            continue
        r, g, b = raw[i], raw[i + 1], raw[i + 2]
        nr, ng, nb = remap_fn(r, g, b)
        if nr != r or ng != g or nb != b:
            raw[i] = nr
            raw[i + 1] = ng
            raw[i + 2] = nb
            changed = True

    if not changed:
        return blob, False

    out_im = Image.frombytes("RGBA", im.size, bytes(raw))
    buf = io.BytesIO()
    out_im.save(buf, format="PNG", compress_level=3)
    return buf.getvalue(), True


def ensure_shellstyle_mirror(base_msstyles: Path, cache_dir: Path) -> Path | None:
    """Mirror AYU Shell\\NormalColor\\shellstyle.dll alongside cached .msstyles files."""
    src = Path(base_msstyles).parent / "Shell" / "NormalColor" / "shellstyle.dll"
    if not src.is_file():
        return None
    dst = Path(cache_dir) / "Shell" / "NormalColor" / "shellstyle.dll"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size == src.stat().st_size:
        return dst
    try:
        # Use copyfile (NOT copy2) so the new file inherits ProgramData's DWM-readable ACL
        shutil.copyfile(src, dst)
    except PermissionError:
        if dst.is_file():
            return dst
        raise
    return dst


def prune_cache(cache_dir: Path, keep: int = 12, *, protect: set[Path] | None = None) -> int:
    """Remove oldest top-level *.msstyles files beyond ``keep``; never touches subdirs or fails on locked files."""
    cdir = Path(cache_dir)
    if not cdir.is_dir():
        return 0
    protected = {p.resolve() for p in (protect or set())}
    candidates = sorted(
        (p for p in cdir.glob("*.msstyles") if p.is_file()),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    removed = 0
    kept = 0
    for path in candidates:
        if path.resolve() in protected:
            continue
        kept += 1
        if kept <= keep:
            continue
        try:
            path.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def build_msstyles(
    base_path: Path | str,
    out_path: Path | str,
    palette_spec: dict[str, Any],
    *,
    force: bool = False,
    prune: bool = True,
    max_cached: int = 12,
    recolor_images: bool = True,
) -> Path:
    """Build (or reuse cached) recolored .msstyles atomically in ``out_path``."""
    base = Path(os.path.expandvars(str(base_path)))
    target = Path(os.path.expandvars(str(out_path)))
    if not base.is_file():
        raise FileNotFoundError(f"Base visual style not found: {base}")

    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_shellstyle_mirror(base, target.parent)

    if target.is_file() and not force:
        try:
            read_variant_normal_bytes(target)
            return target
        except (OSError, ValueError):
            pass

    remapper = PaletteRemapper(palette_spec)
    variant_map = read_resource_map(base, "VARIANT")
    if "NORMAL" not in variant_map:
        raise ValueError(f"VARIANT/NORMAL missing in {base}")
    variant_raw, variant_lang = variant_map["NORMAL"]
    patched_variant, _ = recolor_variant_normal(variant_raw, remapper)

    updates: list[tuple[str, int | str, int, bytes]] = [
        ("VARIANT", "NORMAL", variant_lang, patched_variant),
    ]

    if recolor_images:
        image_map = read_resource_map(base, "IMAGE")
        stream_map = read_resource_map(base, "STREAM")

        for res_id, (blob, lang) in image_map.items():
            new_blob, changed = recolor_png_bytes(blob, remapper, chromatic_only=False)
            if changed:
                updates.append(("IMAGE", res_id, lang, new_blob))

        # DWM STREAM/1374 has AYU accents mixed with white/black masks -> recolor chromatic pixels only;
        # STREAM/1375 and 1376 are DWM masks/shadows and stay untouched.
        if _DWM_CHROMATIC_STREAM_ID in stream_map:
            s_blob, s_lang = stream_map[_DWM_CHROMATIC_STREAM_ID]
            new_s_blob, s_changed = recolor_png_bytes(s_blob, remapper, chromatic_only=True)
            if s_changed:
                updates.append(("STREAM", _DWM_CHROMATIC_STREAM_ID, s_lang, new_s_blob))

    tmp_path = target.with_suffix(".msstyles.tmp")
    if tmp_path.exists():
        tmp_path.unlink(missing_ok=True)

    k32 = _setup_kernel32()
    try:
        # IMPORTANT: Use copyfile (NOT copy2) so tmp_path inherits target.parent's ACL (Everyone/DWM-1 RX).
        shutil.copyfile(base, tmp_path)
        hupd = k32.BeginUpdateResourceW(str(tmp_path), False)
        if not hupd:
            raise OSError(f"BeginUpdateResourceW failed for {tmp_path}")
        committed = False
        try:
            for rtype, rname, rlang, payload in updates:
                ok = k32.UpdateResourceW(
                    hupd,
                    _res_arg(rtype),
                    _res_arg(rname),
                    rlang,
                    payload,
                    len(payload),
                )
                if not ok:
                    raise OSError(f"UpdateResourceW failed for {rtype}/{rname}")
            if not k32.EndUpdateResourceW(hupd, False):
                raise OSError(f"EndUpdateResourceW failed for {tmp_path}")
            committed = True
        finally:
            if not committed:
                k32.EndUpdateResourceW(hupd, True)

        # Mandatory post-build integrity check before atomic rename
        check_raw = read_variant_normal_bytes(tmp_path)
        parse_variant_normal(check_raw)

        try:
            os.replace(tmp_path, target)
        except PermissionError as exc:
            raise PermissionError(
                f"Cannot overwrite active visual style '{target}' (currently mapped by uxtheme.dll)"
            ) from exc
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    if prune:
        prune_cache(target.parent, keep=max_cached, protect={target})
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build/ensure palette-recolored Windows .msstyles in ProgramData cache.")
    parser.add_argument("--config", required=True, help="Path to extras/windows-themes/windows-theme.json")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Path to dotfiles repository root containing extras/windows-themes/AYU",
    )
    parser.add_argument("--force", action="store_true", help="Force rebuild even if cached file exists")
    parser.add_argument("--no-prune", action="store_true", help="Skip pruning old cached .msstyles files")
    args = parser.parse_args(argv)

    cfg_path = Path(args.config)
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    rec = data.get("msstyles_recolor")
    if not isinstance(rec, dict):
        raise ValueError(f"Missing 'msstyles_recolor' block in {cfg_path}")

    repo_root = Path(args.repo_root)
    base_rel = str(rec["base_repo_rel"])
    base_name = Path(base_rel).name
    candidates = [
        repo_root / base_rel,
        Path.home() / ".local" / "share" / "chezmoi-assets" / "AYU" / base_name,
    ]
    fallback = data.get("msstyles_active")
    if fallback:
        candidates.append(Path(os.path.expandvars(str(fallback))))
    base_path = next((c for c in candidates if c.is_file()), candidates[0])

    out_path = Path(os.path.expandvars(str(rec["output_path"])))
    built = build_msstyles(
        base_path,
        out_path,
        rec["palette"],
        force=args.force,
        prune=not args.no_prune,
    )
    print(str(built))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
