"""Validation tests for the Vencord Rose Pine x Nebula Discord theme."""

from __future__ import annotations

import pathlib
import re

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
THEME_PATH = REPO_ROOT / "AppData" / "Roaming" / "Vencord" / "themes" / "rose-pine-nebula.theme.css"
PALETTE_PATH = REPO_ROOT / "dot_config" / "colors" / "palette.yaml"
VSCODE_CSS_PATH = REPO_ROOT / "dot_config" / "vscode" / "custom.css"

TRAFFIC_LIGHT_HEXES = {"#ff5f56", "#ffbd2e", "#27c93f"}
PINE_SHADE_HEXES = {"#3e8fb0", "#285d73"}


def _palette_hexes() -> set[str]:
    text = PALETTE_PATH.read_text(encoding="utf-8")
    # Only core tokens (base/accent/extra); derived/diff/chrome/dawn sections are checked elsewhere.
    core = re.split(r"(?m)^derived:", text, maxsplit=1)[0]
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", core)}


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


def test_discord_theme_palette_and_vscode_parity():
    css = THEME_PATH.read_text(encoding="utf-8")
    vscode_css = VSCODE_CSS_PATH.read_text(encoding="utf-8")

    palette = _palette_hexes()
    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", css)}

    # All core Rosé Pine x Nebula tokens (excluding extra border_inactive #a1a1a1) must be present
    core_palette = palette - {"#a1a1a1"}
    missing = core_palette - used
    assert not missing, f"Discord theme missing core palette.yaml colors: {missing}"

    # Only palette colors, macOS traffic lights (shared with VS Code), and Pine button shades allowed
    allowed = palette | TRAFFIC_LIGHT_HEXES | PINE_SHADE_HEXES
    unexpected = used - allowed
    assert not unexpected, f"Discord theme uses unexpected hex colors: {unexpected}"

    # Verify traffic lights match VS Code custom.css
    for hex_code in TRAFFIC_LIGHT_HEXES:
        assert hex_code in vscode_css.lower()
        assert hex_code in css.lower()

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
