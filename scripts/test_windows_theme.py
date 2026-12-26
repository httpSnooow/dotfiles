"""Tests for Windows theme palette sync, buttonless AYU NA assets, Bibata cursor, and applier."""

from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
WIN_THEMES = REPO_ROOT / "extras" / "windows-themes"


def test_versioned_buttonless_visual_styles_and_rollback_exist():
    required = [
        WIN_THEMES / "AYU" / "AYU - Dark (Night) NA.msstyles",
        WIN_THEMES / "AYU" / "AYU - Light NA.msstyles",
        WIN_THEMES / "AYU" / "Icons" / "AYU - Dark.ico",
        WIN_THEMES / "AYU" / "Icons" / "AYU - Light.ico",
        WIN_THEMES / "AYU - Dark (Night) NA.theme",
        WIN_THEMES / "AYU - Light NA.theme",
        # Rollback assets preserved
        WIN_THEMES / "AYU" / "AYU - Dark (Night) mac-gray NA.msstyles",
        WIN_THEMES / "AYU" / "AYU - Dark (Night) mac NA.msstyles",
    ]
    for path in required:
        assert path.is_file() and path.stat().st_size > 0, f"Missing or empty asset: {path}"
