"""Hermetic tests for scripts/msstyles_recolor.py (NEVER calls SetSystemVisualStyle)."""

from __future__ import annotations

import colorsys
import io
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
WIN_THEMES = REPO_ROOT / "extras" / "windows-themes"
PALETTES_DIR = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"
def _resolve_ayu_asset(filename: str) -> Path:
    for cand in (
        WIN_THEMES / "AYU" / filename,
        Path.home() / ".local" / "share" / "chezmoi-assets" / "AYU" / filename,
        Path(os.path.expandvars(r"%SystemRoot%\Resources\Themes\AYU")) / filename,
    ):
        if cand.is_file():
            return cand
    return WIN_THEMES / "AYU" / filename


AYU_DARK = _resolve_ayu_asset("AYU - Dark (Night) NA.msstyles")
AYU_LIGHT = _resolve_ayu_asset("AYU - Light NA.msstyles")

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import msstyles_recolor as mr
import palette_lib as pl
import palette_targets as pt


def _palette_spec_from_loaded(p: dict) -> dict:
    return {
        "appearance": p["appearance"],
        "base": dict(p["base"]),
        "accent": dict(p["accent"]),
        "extra": {"border_inactive": p["extra"]["border_inactive"]},
    }


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _png_bytes(pixels: list[tuple[int, int, int, int]]) -> bytes:
    im = Image.new("RGBA", (len(pixels), 1))
    im.putdata(pixels)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


_REQUIRES_AYU = pytest.mark.skipif(
    not (AYU_DARK.is_file() and AYU_LIGHT.is_file()),
    reason="External AYU .msstyles not fetched locally (managed via home/.chezmoiexternal.toml.tmpl)",
)


@_REQUIRES_AYU
def test_variant_normal_parses_100_percent_and_recolors_dark_and_light():
    assert mr.RECOLOR_ALGORITHM_VERSION == 1

    raw_dark = mr.read_variant_normal_bytes(AYU_DARK)
    assert len(raw_dark) == 365592
    assert len(mr.parse_variant_normal(raw_dark)) == 9054

    p_ef = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    rem_ef = mr.PaletteRemapper(_palette_spec_from_loaded(p_ef))
    patched_dark, count_dark = mr.recolor_variant_normal(raw_dark, rem_ef)
    assert len(patched_dark) == len(raw_dark)
    assert count_dark == 1239
    assert len(mr.parse_variant_normal(patched_dark)) == 9054

    assert rem_ef.remap_rgb(0x0F, 0x14, 0x19) == (0x27, 0x2E, 0x33)
    assert rem_ef.remap_rgb(0xE6, 0xE1, 0xCF) == (0xD3, 0xC6, 0xAA)
    ro, go, bo = rem_ef.remap_rgb(0xF2, 0x97, 0x18)
    h_out, _, s_out = colorsys.rgb_to_hls(ro / 255.0, go / 255.0, bo / 255.0)
    h_rose, _, _ = colorsys.rgb_to_hls(0x83 / 255.0, 0xC0 / 255.0, 0x92 / 255.0)
    assert abs(h_out - h_rose) < 0.03 and s_out > 0.2

    pos = 0
    while pos + 32 <= len(raw_dark):
        nid, tid, cid, pid, sid, sf, res, sz = struct.unpack_from("<8i", raw_dark, pos)
        assert patched_dark[pos : pos + 32] == raw_dark[pos : pos + 32]
        if sf != 0:
            pos += 32
            continue
        step = 32 + max(0, sz)
        if step % 8:
            step += 8 - (step % 8)
        if not (tid == 204 and sz == 4):
            assert patched_dark[pos + 32 : pos + step] == raw_dark[pos + 32 : pos + step]
        pos += step

    raw_light = mr.read_variant_normal_bytes(AYU_LIGHT)
    assert len(raw_light) == 364840
    assert len(mr.parse_variant_normal(raw_light)) == 9035

    p_paper = pl.load_palette(PALETTES_DIR / "paper-minimal.yaml")
    rem_paper = mr.PaletteRemapper(_palette_spec_from_loaded(p_paper))
    patched_light, count_light = mr.recolor_variant_normal(raw_light, rem_paper)
    assert len(patched_light) == len(raw_light)
    assert count_light == 1222
    assert len(mr.parse_variant_normal(patched_light)) == 9035
    assert rem_paper.remap_rgb(0xFA, 0xFA, 0xFA) == (0xFF, 0xFF, 0xFF)

    with pytest.raises(ValueError):
        mr.parse_variant_normal(raw_dark[:500])
    corrupt = bytearray(raw_dark[:64])
    struct.pack_into("<i", corrupt, 4, 9999)
    with pytest.raises(ValueError):
        mr.parse_variant_normal(bytes(corrupt))


def test_palette_remapper_monotonic_neutrals_and_stream1374_mask_protection():
    preset_files = sorted(PALETTES_DIR.glob("*.yaml"))
    assert len(preset_files) >= 9

    for preset in preset_files:
        p = pl.load_palette(preset)
        rem = mr.PaletteRemapper(_palette_spec_from_loaded(p))

        grays = [20, 51, 94, 128, 181, 219]
        lums = [_rel_luminance(rem.remap_rgb(g, g, g)) for g in grays]
        for i in range(len(lums) - 1):
            assert lums[i] < lums[i + 1], f"{preset.name}: non-monotonic neutral ramp {lums}"

        assert rem.remap_chromatic_only(255, 255, 255) == (255, 255, 255)
        assert rem.remap_chromatic_only(0, 0, 0) == (0, 0, 0)
        assert rem.remap_chromatic_only(128, 128, 128) == (128, 128, 128)
        assert rem.remap_chromatic_only(0xF2, 0x97, 0x18) != (0xF2, 0x97, 0x18)


def test_recolor_png_preserves_alpha_and_skips_unchanged():
    p_ef = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    rem = mr.PaletteRemapper(_palette_spec_from_loaded(p_ef))

    src_pixels = [
        (0x0F, 0x14, 0x19, 255),
        (0xF2, 0x97, 0x18, 128),
        (0xE6, 0xE1, 0xCF, 0),
        (0x00, 0x00, 0x00, 255),
    ]
    raw = _png_bytes(src_pixels)
    out_bytes, changed = mr.recolor_png_bytes(raw, rem)
    assert changed is True
    out_im = Image.open(io.BytesIO(out_bytes)).convert("RGBA")
    out_pixels = list(out_im.get_flattened_data()) if hasattr(out_im, "get_flattened_data") else list(out_im.getdata())
    assert [px[3] for px in out_pixels] == [255, 128, 0, 255]
    assert out_pixels[0][:3] == (0x27, 0x2E, 0x33)
    assert out_pixels[2] == (0xE6, 0xE1, 0xCF, 0)

    trans_raw = _png_bytes([(10, 20, 30, 0), (40, 50, 60, 0)])
    t_out, t_changed = mr.recolor_png_bytes(trans_raw, rem)
    assert t_changed is False
    assert t_out == trans_raw

    mask_raw = _png_bytes([(255, 255, 255, 255), (0, 0, 0, 255), (0xF2, 0x97, 0x18, 255)])
    m_out, m_changed = mr.recolor_png_bytes(mask_raw, rem, chromatic_only=True)
    assert m_changed is True
    m_im = Image.open(io.BytesIO(m_out)).convert("RGBA")
    m_px = list(m_im.get_flattened_data()) if hasattr(m_im, "get_flattened_data") else list(m_im.getdata())
    assert m_px[0] == (255, 255, 255, 255)
    assert m_px[1] == (0, 0, 0, 255)
    assert m_px[2][:3] != (0xF2, 0x97, 0x18)


@_REQUIRES_AYU
def test_build_msstyles_end_to_end_dark_and_light_and_cache_hit(tmp_path):
    cache_dir = tmp_path / "cache"
    p_ef = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    out_dark = cache_dir / "everforest-dark-11111111.msstyles"
    res_dark = mr.build_msstyles(AYU_DARK, out_dark, _palette_spec_from_loaded(p_ef))
    assert res_dark == out_dark
    assert out_dark.is_file()
    assert not list(cache_dir.glob("*.tmp"))

    v_dark = mr.read_variant_normal_bytes(out_dark)
    assert len(mr.parse_variant_normal(v_dark)) == 9054
    assert bytes([0x27, 0x2E, 0x33, 0x00]) in v_dark

    src_streams = mr.read_resource_map(AYU_DARK, "STREAM")
    out_streams = mr.read_resource_map(out_dark, "STREAM")
    assert out_streams[1375][0] == src_streams[1375][0]
    assert out_streams[1376][0] == src_streams[1376][0]
    im_s_src = Image.open(io.BytesIO(src_streams[1374][0])).convert("RGBA")
    im_s_out = Image.open(io.BytesIO(out_streams[1374][0])).convert("RGBA")
    assert im_s_src.size == im_s_out.size
    assert im_s_src.getchannel("A").tobytes() == im_s_out.getchannel("A").tobytes()

    shell_dst = cache_dir / "Shell" / "NormalColor" / "shellstyle.dll"
    shell_src = AYU_DARK.parent / "Shell" / "NormalColor" / "shellstyle.dll"
    assert shell_dst.is_file()
    assert shell_dst.read_bytes() == shell_src.read_bytes()

    mtime1 = out_dark.stat().st_mtime_ns
    res_hit = mr.build_msstyles(AYU_DARK, out_dark, _palette_spec_from_loaded(p_ef))
    assert res_hit == out_dark
    assert out_dark.stat().st_mtime_ns == mtime1

    p_paper = pl.load_palette(PALETTES_DIR / "paper-minimal.yaml")
    out_light = cache_dir / "paper-minimal-22222222.msstyles"
    mr.build_msstyles(AYU_LIGHT, out_light, _palette_spec_from_loaded(p_paper))
    assert len(mr.parse_variant_normal(mr.read_variant_normal_bytes(out_light))) == 9035


def test_prune_cache_preserves_shellstyle_and_survives_permission_error(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    shell_dll = cache_dir / "Shell" / "NormalColor" / "shellstyle.dll"
    shell_dll.parent.mkdir(parents=True)
    shell_dll.write_bytes(b"shellstyle")

    files = []
    for i in range(15):
        f = cache_dir / f"preset-{i:02d}.msstyles"
        f.write_bytes(b"msstyles")
        t = 1_700_000_000 + i * 10
        os.utime(f, (t, t))
        files.append(f)

    locked = files[0]
    real_unlink = Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self == locked:
            raise PermissionError("locked by uxtheme")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)
    removed = mr.prune_cache(cache_dir, keep=12, protect={files[1]})
    assert removed == 1
    assert locked.exists()
    assert files[1].exists()
    assert not files[2].exists()
    assert shell_dll.exists()


@_REQUIRES_AYU
def test_build_msstyles_cleans_up_tmp_on_validation_error(tmp_path, monkeypatch):
    p_ef = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    out_file = tmp_path / "broken.msstyles"

    calls = {"n": 0}
    real_parse = mr.parse_variant_normal

    def fail_on_second_call(raw: bytes):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise ValueError("synthetic post-build validation error")
        return real_parse(raw)

    monkeypatch.setattr(mr, "parse_variant_normal", fail_on_second_call)
    with pytest.raises(ValueError, match="synthetic post-build validation error"):
        mr.build_msstyles(AYU_DARK, out_file, _palette_spec_from_loaded(p_ef))

    assert not out_file.exists()
    assert not list(tmp_path.glob("*.tmp"))


@_REQUIRES_AYU
def test_cli_builds_from_config_json(tmp_path):
    p_ef = pl.load_palette(PALETTES_DIR / "everforest-dark.yaml")
    out_path = tmp_path / "cli_cache" / "everforest-dark-deadbeef.msstyles"
    cfg_path = tmp_path / "windows-theme.json"
    cfg = {
        "msstyles_recolor": {
            "algorithm_version": 1,
            "slug": "everforest-dark",
            "cache_key": "everforest-dark-deadbeef",
            "base_repo_rel": "extras/windows-themes/AYU/AYU - Dark (Night) NA.msstyles",
            "output_path": str(out_path),
            "palette": _palette_spec_from_loaded(p_ef),
        }
    }
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "msstyles_recolor.py"), "--config", str(cfg_path), "--repo-root", str(REPO_ROOT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().splitlines()[-1] == str(out_path)
    assert out_path.is_file()


def test_windows_theme_json_uses_programdata_not_localappdata_and_copyfile_for_acl():
    # Hard safety invariant: .msstyles must live in %ProgramData% (never %LOCALAPPDATA%/%USERPROFILE%)
    # and msstyles_recolor.py must use shutil.copyfile (not copy2) to inherit ProgramData DWM-1 ACLs.
    src_text = (SCRIPTS_DIR / "desktop" / "msstyles_recolor.py").read_text(encoding="utf-8")
    assert "shutil.copyfile(" in src_text
    assert "shutil.copy2(" not in src_text

    preset_files = sorted(PALETTES_DIR.glob("*.yaml"))
    assert len(preset_files) >= 9
    seen_keys: set[str] = set()

    for preset in preset_files:
        p = pl.load_palette(preset)
        raw1 = pt.render_windows_theme_json("", p)
        raw2 = pt.render_windows_theme_json("", p)
        assert raw1 == raw2, f"{preset.name}: non-deterministic render_windows_theme_json"

        data = json.loads(raw1)
        assert data["schema_version"] == 1
        assert data["msstyles_active"].startswith("%SystemRoot%\\Resources\\Themes\\AYU\\")

        rec = data["msstyles_recolor"]
        assert rec["algorithm_version"] == mr.RECOLOR_ALGORITHM_VERSION
        assert re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", rec["slug"])
        assert re.match(r"^[a-z0-9-]+-[0-9a-f]{8}$", rec["cache_key"])
        assert rec["cache_key"].startswith(f"{rec['slug']}-")
        assert rec["base_repo_rel"] in pt._KNOWN_EXTERNAL_SHA256
        assert (REPO_ROOT / "home" / ".chezmoiexternal.toml.tmpl").is_file()
        assert rec["output_path"] == rf"%ProgramData%\chezmoi-theme-sync\msstyles\{rec['cache_key']}.msstyles"
        assert "%LOCALAPPDATA%" not in rec["output_path"].upper()
        assert "%USERPROFILE%" not in rec["output_path"].upper()

        pal = rec["palette"]
        assert pal["appearance"] == p["appearance"]
        assert set(pal["base"].keys()) == {"background", "surface", "overlay", "muted", "subtle", "text"}
        assert set(pal["accent"].keys()) == {"love", "gold", "rose", "pine", "foam", "iris"}
        assert pal["extra"]["border_inactive"] == p["extra"]["border_inactive"]
        seen_keys.add(rec["cache_key"])

    assert len(seen_keys) == len(preset_files)
