"""Status bar preset catalog, palette token synthesis, and corner metadata for YASB Reborn."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import palette_lib as pl
from desktop import focus_yasb

BAR_YAML_REL = "home/dot_config/yasb/config.yaml"
BAR_CSS_REL = "home/dot_config/yasb/styles.css"
DEFAULT_BAR = "accelerator"

PRESETS: dict[str, str] = {
    "classic": "Nebula Classic",
    "accelerator": "Accelerator",
    "islands": "Adaptive Islands",
    "glass": "Frosted Glass",
    "macos": "macOS Menu Bar",
    "catelier": "Catelier Command",
    "tonal": "Hyprland Tonal",
    "dwm": "Suckless / i3",
    "fluent": "WinUI 11 Fluent",
}

CSS_PRESET_MARKER_RE = re.compile(r"^/\*\s*@bar-preset:\s*([a-z0-9_-]+)\s*\*/")
YAML_PRESET_MARKER_RE = re.compile(r"^#\s*@bar-preset:\s*([a-z0-9_-]+)\s*$")

# Presets whose bar-level blur_effect uses round_corners: true in rounded mode
BAR_BLUR_ROUNDED_PRESETS: frozenset[str] = frozenset({"glass", "catelier"})

# Shared popup/tooltip/widget radius rules used across all custom presets
_POPUP_RULES: tuple[tuple[str, str], ...] = (
    (r"\.tooltip", "8px"),
    (r"\.calendar,\s*\.weather-card", "10px"),
    (r"\.calendar \.calendar-table::item:selected", "8px"),
    (r"\.systray \.button", "6px"),
    (
        r"\.audio-menu,\s*\.microphone-menu,\s*\.media-menu,\s*\.wifi-menu,\s*\.notification-menu,\s*\.systray-popup",
        "10px",
    ),
)

# Per-preset CSS border-radius rules (selector_re, rounded_value) for lossless rounded <-> square sync
PRESET_RADIUS_RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "islands": (
        (r"\.widget \.widget-container", "10px"),
        (r"\.glazewm-workspaces \.ws-btn", "8px"),
        (r"\.glazewm-tiling-direction \.btn", "8px"),
        *_POPUP_RULES,
    ),
    "glass": (
        (r"\.yasb-bar", "14px"),
        (r"\.widget \.widget-container", "10px"),
        (r"\.glazewm-workspaces \.ws-btn", "10px"),
        (r"\.glazewm-tiling-direction \.btn", "10px"),
        *_POPUP_RULES,
    ),
    "macos": (
        (r"\.widget \.widget-container", "6px"),
        (r"\.glazewm-workspaces \.ws-btn", "6px"),
        (r"\.glazewm-tiling-direction \.btn", "6px"),
        *_POPUP_RULES,
    ),
    "catelier": (
        (r"\.yasb-bar", "12px"),
        (r"\.grouper \.container", "10px"),
        (r"\.widget \.widget-container", "8px"),
        (r"\.glazewm-workspaces \.ws-btn", "8px"),
        (r"\.glazewm-tiling-direction \.btn", "8px"),
        *_POPUP_RULES,
    ),
    "tonal": (
        (r"\.widget \.widget-container", "14px"),
        (r"\.glazewm-workspaces \.ws-btn", "9px"),
        (r"\.glazewm-tiling-direction \.btn", "12px"),
        *_POPUP_RULES,
    ),
    "dwm": (
        (r"\.tooltip", "4px"),
        (r"\.calendar,\s*\.weather-card", "4px"),
        (r"\.calendar \.calendar-table::item:selected", "2px"),
        (r"\.systray \.button", "2px"),
        (
            r"\.audio-menu,\s*\.microphone-menu,\s*\.media-menu,\s*\.wifi-menu,\s*\.notification-menu,\s*\.systray-popup",
            "4px",
        ),
    ),
    "fluent": (
        (r"\.widget \.widget-container", "6px"),
        (r"\.glazewm-workspaces \.ws-btn", "5px"),
        (r"\.glazewm-tiling-direction \.btn", "5px"),
        *_POPUP_RULES,
    ),
}

# Per-preset Qt -qproperty-* radius overrides (for YASB adaptive islands)
PRESET_QPROP_RADIUS: dict[str, tuple[tuple[str, str], ...]] = {
    "islands": (
        ("-qproperty-islandradius", "14"),
        ("-qproperty-edgeradius", "8"),
    ),
}


def active_bar(home: Path) -> str:
    state = home / ".config/yasb/bar.local"
    if state.is_file():
        name = state.read_text(encoding="utf-8").strip()
        if name in PRESETS:
            return name
    return DEFAULT_BAR


def detect_css_preset(text: str) -> str | None:
    first = text.split("\n", 1)[0].strip()
    m = CSS_PRESET_MARKER_RE.match(first)
    return m.group(1) if m and m.group(1) in PRESET_RADIUS_RULES else None


def detect_yaml_preset(text: str) -> str | None:
    first = text.split("\n", 1)[0].strip()
    m = YAML_PRESET_MARKER_RE.match(first)
    return m.group(1) if m and m.group(1) in PRESETS else None


def _rgba(hex_color: str, alpha: float) -> str:
    r, g, b = pl.parse_hex(hex_color)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def _ink(bg_hex: str, preferred: str) -> str:
    if pl.contrast_ratio(preferred, bg_hex) >= 4.5:
        return preferred
    return max(("#000000", "#ffffff"), key=lambda c: pl.contrast_ratio(c, bg_hex))


def palette_css_vars(palette: dict[str, Any]) -> str:
    base = palette["base"]
    accent = palette["accent"]
    is_light = palette.get("appearance", "dark") == "light"
    is_solid = palette.get("surface_style", "glass") == "solid"

    def pick(dark_glass: float, light_glass: float, solid: float) -> float:
        if is_solid:
            return solid
        return light_glass if is_light else dark_glass

    bg = base["background"]
    surface = base["surface"]
    overlay = base["overlay"]
    muted = base["muted"]
    subtle = base["subtle"]
    text = base["text"]
    rose = accent["rose"]
    foam = accent["foam"]
    gold = accent["gold"]
    love = accent["love"]
    iris = accent["iris"]
    pine = accent["pine"]

    ink_rose = _ink(rose, bg)
    ink_iris = _ink(iris, bg)
    ink_foam = _ink(foam, bg)

    bar_bg = _rgba(surface, pick(0.84, 0.88, 0.98))
    bar_glass = _rgba(surface, pick(0.56, 0.68, 0.95))
    bar_solid = _rgba(bg, pick(0.92, 0.94, 0.99))
    pill_bg = _rgba(surface, pick(0.82, 0.88, 0.98))
    pill_alt = _rgba(overlay, pick(0.52, 0.58, 0.86))
    pill_hover = _rgba(overlay, pick(0.78, 0.82, 0.94))
    pill_border = _rgba(overlay if not is_light else muted, pick(0.65, 0.45, 0.85))
    hairline = _rgba(text if not is_light else muted, pick(0.12, 0.16, 0.18))
    popup_bg = _rgba(surface, pick(0.94, 0.96, 0.99))
    popup_card = _rgba(overlay, pick(0.55, 0.62, 0.85))
    popup_border = _rgba(rose, pick(0.24, 0.28, 0.30))
    accent_soft = _rgba(rose, pick(0.18, 0.22, 0.22))
    accent_border = _rgba(iris, pick(0.45, 0.48, 0.52))

    return "\n".join(
        [
            ":root {",
            f"  --bg: {bg};",
            f"  --surface: {surface};",
            f"  --overlay: {overlay};",
            f"  --muted: {muted};",
            f"  --subtle: {subtle};",
            f"  --text: {text};",
            f"  --rose: {rose};",
            f"  --foam: {foam};",
            f"  --gold: {gold};",
            f"  --love: {love};",
            f"  --iris: {iris};",
            f"  --pine: {pine};",
            f"  --ink-rose: {ink_rose};",
            f"  --ink-iris: {ink_iris};",
            f"  --ink-foam: {ink_foam};",
            f"  --bar-bg: {bar_bg};",
            f"  --bar-glass: {bar_glass};",
            f"  --bar-solid: {bar_solid};",
            f"  --pill-bg: {pill_bg};",
            f"  --pill-alt: {pill_alt};",
            f"  --pill-hover: {pill_hover};",
            f"  --pill-border: {pill_border};",
            f"  --hairline: {hairline};",
            f"  --popup-bg: {popup_bg};",
            f"  --popup-card: {popup_card};",
            f"  --popup-border: {popup_border};",
            f"  --accent-soft: {accent_soft};",
            f"  --accent-border: {accent_border};",
            f"  --icon-rose: {rose};",
            f"  --icon-foam: {foam};",
            f"  --icon-gold: {gold};",
            f"  --icon-love: {love};",
            f"  --icon-iris: {iris};",
            "}",
        ]
    )


def render(
    root: Path,
    home: Path,
    rel: str,
    text: str,
    preset: str | None = None,
    palette: dict[str, Any] | None = None,
) -> str:
    if rel not in (BAR_YAML_REL, BAR_CSS_REL):
        return text
    name = preset or active_bar(home)
    if name not in PRESETS:
        raise ValueError(f"Invalid YASB preset: {name!r}")

    if name == "classic":
        source = root / "extras/yasb/classic" / Path(rel).name
        classic = source.read_text(encoding="utf-8")
        if rel.endswith(".css"):
            classic += text[text.index(":root {") :]
        text = classic
    elif name != "accelerator":
        source = root / "extras/yasb" / name / Path(rel).name
        raw = source.read_text(encoding="utf-8")
        if palette is None:
            import palette_runtime as pr

            active_path, _ = pr.resolve_active_preset_path(root, home)
            palette = pl.load_palette(active_path, variant=pr.load_local_variant(home))
        if rel.endswith(".css"):
            if "/* @palette-vars */" not in raw:
                raise ValueError(f"Missing /* @palette-vars */ marker in {source}")
            text = raw.replace("/* @palette-vars */", palette_css_vars(palette), 1)
        else:
            dark_mode = "true" if palette.get("appearance", "dark") == "dark" else "false"
            accent = palette["accent"]
            text = (
                raw.replace("{{DARK_MODE}}", dark_mode)
                .replace("{{CAVA_FG}}", accent["rose"])
                .replace("{{CAVA_C1}}", accent["foam"])
                .replace("{{CAVA_C2}}", accent["rose"])
                .replace("{{CAVA_C3}}", accent["iris"])
            )

    if rel.endswith(".yaml") and focus_yasb.enabled(home):
        return focus_yasb.render(text, True)
    return text
