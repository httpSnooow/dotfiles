"""Validation tests for the Vencord Rose Pine x Nebula Discord theme."""

from __future__ import annotations

import pathlib
import re

import palette_lib as pl  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
THEME_PATH = REPO_ROOT / "home" / "AppData" / "Roaming" / "Vencord" / "themes" / "rose-pine-nebula.theme.css"
VSCODE_CSS_PATH = REPO_ROOT / "home" / "dot_config" / "vscode" / "custom.css"


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_discord_theme_syntax_import_and_switches():
    css = THEME_PATH.read_text(encoding="utf-8")
    stripped = _strip_comments(css)

    assert stripped.lstrip().startswith("@import "), "@import must precede all CSS rules"
    assert "https://cdn.jsdelivr.net/npm/@fontsource-variable/inter/index.css" in css

    opens = stripped.count("{")
    closes = stripped.count("}")
    assert opens == closes and opens > 20, f"Unbalanced braces: {{={opens}, }}={closes}"
    assert stripped.count("(") == stripped.count(")"), "Unbalanced parentheses in CSS"

    for token in (
        "--rp-ultra-minimal:",
        "--rp-traffic-lights:",
        "@container style(--rp-ultra-minimal: on)",
        "@container style(--rp-traffic-lights: on)",
    ):
        assert token in css, f"Missing expected layout toggle token: {token}"


def test_discord_theme_palette_and_vscode_parity(palette, allowed_hexes):
    css = THEME_PATH.read_text(encoding="utf-8")
    vscode_css = VSCODE_CSS_PATH.read_text(encoding="utf-8")

    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", css)}

    # All 12 core Rosé Pine x Nebula tokens must be present
    core_palette = pl.flat_hexes(palette, ("base", "accent"))
    missing = core_palette - used
    assert not missing, f"Discord theme missing core palette.yaml colors: {missing}"

    # Only palette colors (incl. derived, chrome, etc.) allowed
    unexpected = used - allowed_hexes
    assert not unexpected, f"Discord theme uses unexpected hex colors: {unexpected}"

    # Verify Discord traffic lights use chrome tokens (VS Code uses neutral graphite gray)
    for hex_code in palette["chrome"].values():
        assert hex_code in css.lower()
    for gray_hex in ("#82878f", "#aab0b8", "#787d84"):
        assert gray_hex in vscode_css.lower()

    # Verify hybrid typography, Raycast Ctrl+K, Shiki styling, and de-bloat rules
    for marker in (
        '"Inter Variable"',
        '"JetBrainsMono NF"',
        '[class*="quickswitcher_"]',
        ".vc-shiki-root",
        'a[href="/store"]',
        'a[href="/shop"]',
        'a[href="/quest-home"]',
    ):
        assert marker in css, f"Missing expected theme rule marker: {marker}"
