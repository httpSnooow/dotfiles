"""Windows OS theming renderers (Native Theme, .msstyles metadata, Windhawk, Nilesoft Shell)."""

from __future__ import annotations

import colorsys
import functools
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from palette_lib import parse_hex, to_hex

from .core import REPO_ROOT

_WINDOWS_MSSTYLES_DARK = r"%SystemRoot%\Resources\Themes\AYU\AYU - Dark (Night) NA.msstyles"
_WINDOWS_MSSTYLES_LIGHT = r"%SystemRoot%\Resources\Themes\AYU\AYU - Light NA.msstyles"
_WINDOWS_MSSTYLES_DARK_REL = "extras/windows-themes/AYU/AYU - Dark (Night) NA.msstyles"
_WINDOWS_MSSTYLES_LIGHT_REL = "extras/windows-themes/AYU/AYU - Light NA.msstyles"
RECOLOR_ALGORITHM_VERSION = 1


def _slugify_palette_name(name: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or "custom-palette"


_KNOWN_EXTERNAL_SHA256: dict[str, str] = {
    "extras/windows-themes/AYU/AYU - Dark (Night) NA.msstyles": (
        "fb5091d1c5cf27444b6463916fbb7130adc18760f1b25617632e0be2a2fda0d8"
    ),
    "extras/windows-themes/AYU/AYU - Light NA.msstyles": (
        "5174adb5ba0cf7ae94be7bd957d7bfc39ed1275310e94ea2085cca94324952a8"
    ),
}


@functools.lru_cache(maxsize=8)
def _repo_file_sha256(rel_path: str) -> str:
    full = REPO_ROOT / rel_path
    if full.is_file():
        return hashlib.sha256(full.read_bytes()).hexdigest()
    ext_ayu = Path.home() / ".local" / "share" / "chezmoi-assets" / "AYU" / Path(rel_path).name
    if ext_ayu.is_file():
        return hashlib.sha256(ext_ayu.read_bytes()).hexdigest()
    return _KNOWN_EXTERNAL_SHA256.get(rel_path, "missing")


@functools.lru_cache(maxsize=1)
def _load_wallpaper_profile_files() -> dict[str, str]:
    profiles_path = REPO_ROOT / "extras" / "wallpaper-engine" / "profiles.json"
    if not profiles_path.is_file():
        return {}
    try:
        data = json.loads(profiles_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[str, str] = {}
    for prof in data.get("profiles", []):
        name = str(prof.get("name") or "").strip().lower()
        sel = prof.get("selectedwallpapers") or {}
        m0 = sel.get("Monitor0") or {}
        fname = str(m0.get("file") or "").strip()
        if name and fname:
            out[name] = fname
    return out


_LOCK_SCREEN_ANSI_PRESETS: dict[str, str] = {
    "gruvbox-dark": "amber",
    "everforest-dark": "green",
    "tokyo-night": "cyan",
    "nord": "cyan",
    "coastal-meadow": "cyan",
    "kanagawa-wave": "cyan",
    "rose-pine-nebula": "white",
    "catppuccin-mocha": "white",
    "paper-minimal": "white",
}


def _resolve_static_wallpaper(p: dict[str, Any], slug: str) -> str:
    wp_dir = REPO_ROOT / "home" / "Pictures" / "wallpapers"
    home_wp_dir = Path.home() / "Pictures" / "wallpapers"
    wp_cfg = p.get("wallpaper") if isinstance(p.get("wallpaper"), dict) else {}
    prof_name = str(wp_cfg.get("profile") or "").strip().lower()
    profiles_map = _load_wallpaper_profile_files()
    managed_files = set(profiles_map.values())
    candidates: list[str] = []
    if prof_name and prof_name in profiles_map:
        candidates.append(profiles_map[prof_name])
    if slug in profiles_map:
        candidates.append(profiles_map[slug])
    short_slug = slug.split("-")[0]
    if short_slug in profiles_map:
        candidates.append(profiles_map[short_slug])
    for ext in (".jpg", ".png", ".jpeg"):
        candidates.append(f"{slug}{ext}")
        candidates.append(f"{short_slug}-0{ext}")
    for fname in candidates:
        if fname in managed_files or (wp_dir / fname).is_file() or (home_wp_dir / fname).is_file():
            return rf"%USERPROFILE%\Pictures\wallpapers\{fname}"
    return r"%SystemRoot%\Resources\Themes\AYU\Wallpapers\steve-johnson-unsplash.jpg"
_WINDOWS_CURSOR_ROLES: tuple[tuple[str, str], ...] = (
    ("AppStarting", "Work.ani"),
    ("Arrow", "Pointer.cur"),
    ("Crosshair", "Cross.cur"),
    ("Hand", "Link.cur"),
    ("Help", "Help.cur"),
    ("IBeam", "Text.cur"),
    ("No", "Unavailable.cur"),
    ("NWPen", "Handwriting.cur"),
    ("Person", "Person.cur"),
    ("Pin", "Pin.cur"),
    ("SizeAll", "Move.cur"),
    ("SizeNESW", "Dgn2.cur"),
    ("SizeNS", "Vert.cur"),
    ("SizeNWSE", "Dgn1.cur"),
    ("SizeWE", "Horz.cur"),
    ("UpArrow", "Alternate.cur"),
    ("Wait", "Busy.ani"),
)


def _relative_luminance(hexcolor: str) -> float:
    def lin(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(x) for x in parse_hex(hexcolor))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(c1: str, c2: str) -> float:
    l1 = _relative_luminance(c1)
    l2 = _relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _pick_contrast_text(bg_hex: str, candidates: tuple[str, ...]) -> str:
    return max(candidates, key=lambda c: _contrast_ratio(bg_hex, c))


def _hex_to_rgb_space(hexcolor: str) -> str:
    r, g, b = parse_hex(hexcolor)
    return f"{r} {g} {b}"


def _hex_to_abgr_uint32(hexcolor: str, alpha: int = 0xFF) -> int:
    r, g, b = parse_hex(hexcolor)
    return ((alpha & 0xFF) << 24) | (b << 16) | (g << 8) | r


def _hex_to_argb_uint32(hexcolor: str, alpha: int = 0xC4) -> int:
    r, g, b = parse_hex(hexcolor)
    return ((alpha & 0xFF) << 24) | (r << 16) | (g << 8) | b


def _hls_to_hex(h: float, l: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return to_hex((int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5)))


def _build_windows_accent_ramp(accent_hex: str, secondary_hex: str) -> list[str]:
    """Build 8-slot Windows AccentPalette hex ramp (Light3..Light1, Base, Dark1..Dark3, Secondary)."""
    r, g, b = (v / 255.0 for v in parse_hex(accent_hex))
    h, l, s = colorsys.rgb_to_hls(r, g, b)

    # Interpolate upward toward 0.94 and downward toward 0.03 so even dark accents
    # (e.g. #262626) maintain 7 strictly decreasing luminance stops.
    up_span = max(0.0, 0.94 - l)
    down_span = max(0.0, l - 0.03)
    light_stops = [
        _hls_to_hex(h, l + up_span * frac, s)
        for frac in (0.72, 0.48, 0.24)
    ]
    dark_stops = [
        _hls_to_hex(h, l - down_span * frac, s)
        for frac in (0.24, 0.52, 0.80)
    ]
    return [*light_stops, accent_hex.lower(), *dark_stops, secondary_hex.lower()]


def _windows_theme_data(p: dict[str, Any]) -> dict[str, Any]:
    appearance = p.get("appearance", "dark")
    surface_style = p.get("surface_style", "glass")
    is_light = appearance == "light"
    is_solid = surface_style == "solid"
    b = p["base"]
    a = p["accent"]
    border_inactive = p["extra"]["border_inactive"]

    accent_hex = a["rose"].lower()
    ramp_hex = _build_windows_accent_ramp(accent_hex, a["pine"])
    palette_bytes: list[int] = []
    for slot_hex in ramp_hex:
        r, g, bl = parse_hex(slot_hex)
        palette_bytes.extend([r, g, bl, 0])

    hilight_text = _pick_contrast_text(
        accent_hex,
        (b["background"], b["text"], "#ffffff", "#181818"),
    )
    win32_colors = {
        "Scrollbar": _hex_to_rgb_space(b["surface"]),
        "Background": _hex_to_rgb_space(b["background"]),
        "ActiveTitle": _hex_to_rgb_space(b["surface"]),
        "InactiveTitle": _hex_to_rgb_space(b["background"]),
        "Menu": _hex_to_rgb_space(b["surface"]),
        "Window": _hex_to_rgb_space(b["background"]),
        "WindowFrame": _hex_to_rgb_space(border_inactive),
        "MenuText": _hex_to_rgb_space(b["text"]),
        "WindowText": _hex_to_rgb_space(b["text"]),
        "TitleText": _hex_to_rgb_space(b["text"]),
        "ActiveBorder": _hex_to_rgb_space(accent_hex),
        "InactiveBorder": _hex_to_rgb_space(border_inactive),
        "AppWorkspace": _hex_to_rgb_space(b["background"]),
        "Hilight": _hex_to_rgb_space(accent_hex),
        "HilightText": _hex_to_rgb_space(hilight_text),
        "ButtonFace": _hex_to_rgb_space(b["surface"]),
        "ButtonShadow": _hex_to_rgb_space(b["overlay"]),
        "GrayText": _hex_to_rgb_space(b["muted"]),
        "ButtonText": _hex_to_rgb_space(b["text"]),
        "InactiveTitleText": _hex_to_rgb_space(b["muted"]),
        "ButtonHilight": _hex_to_rgb_space(border_inactive),
        "ButtonDkShadow": _hex_to_rgb_space(b["background"]),
        "ButtonLight": _hex_to_rgb_space(b["overlay"]),
        "InfoText": _hex_to_rgb_space(b["text"]),
        "InfoWindow": _hex_to_rgb_space(b["surface"]),
        "ButtonAlternateFace": _hex_to_rgb_space(b["surface"]),
        "HotTrackingColor": _hex_to_rgb_space(accent_hex),
        "GradientActiveTitle": _hex_to_rgb_space(b["surface"]),
        "GradientInactiveTitle": _hex_to_rgb_space(b["background"]),
        "MenuHilight": _hex_to_rgb_space(b["overlay"]),
        "MenuBar": _hex_to_rgb_space(b["surface"]),
    }

    dwm_accent_abgr = _hex_to_abgr_uint32(accent_hex, 0xFF)
    dwm_colorization_argb = _hex_to_argb_uint32(accent_hex, 0xC4)
    start_color_abgr = _hex_to_abgr_uint32(ramp_hex[4], 0xFF)

    meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    palette_name = str(meta.get("name") or "Custom Palette")
    slug = _slugify_palette_name(palette_name)
    base_repo_rel = _WINDOWS_MSSTYLES_LIGHT_REL if is_light else _WINDOWS_MSSTYLES_DARK_REL
    recolor_palette = {
        "appearance": appearance,
        "base": {k: b[k].lower() for k in ("background", "surface", "overlay", "muted", "subtle", "text")},
        "accent": {k: a[k].lower() for k in ("love", "gold", "rose", "pine", "foam", "iris")},
        "extra": {"border_inactive": border_inactive.lower()},
    }
    hash_input = json.dumps(
        {
            "alg": RECOLOR_ALGORITHM_VERSION,
            "base_sha256": _repo_file_sha256(base_repo_rel),
            "palette": recolor_palette,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    cache_key = f"{slug}-{hashlib.sha256(hash_input).hexdigest()[:8]}"
    # MUST live in %ProgramData% (NOT %LOCALAPPDATA%) so Window Manager\DWM-1 can read it without 0x80070005.
    recolor_output_path = rf"%ProgramData%\chezmoi-theme-sync\msstyles\{cache_key}.msstyles"

    static_wp = _resolve_static_wallpaper(p, slug)
    wp_ext = Path(static_wp).suffix or ".jpg"

    return {
        "schema_version": 1,
        "palette_name": palette_name,
        "appearance": appearance,
        "surface_style": surface_style,
        "system_uses_light_theme": 1 if is_light else 0,
        "apps_use_light_theme": 1 if is_light else 0,
        "enable_transparency": 0 if is_solid else 1,
        "color_prevalence": 0,
        "msstyles_dark": _WINDOWS_MSSTYLES_DARK,
        "msstyles_light": _WINDOWS_MSSTYLES_LIGHT,
        "msstyles_active": _WINDOWS_MSSTYLES_LIGHT if is_light else _WINDOWS_MSSTYLES_DARK,
        "msstyles_recolor": {
            "algorithm_version": RECOLOR_ALGORITHM_VERSION,
            "slug": slug,
            "cache_key": cache_key,
            "base_repo_rel": base_repo_rel,
            "output_path": recolor_output_path,
            "palette": recolor_palette,
        },
        "cursor_theme": "Bibata-Modern-Classic" if is_light else "Bibata-Modern-Ice",
        "cursor_variant": "Regular",
        "ui_font_family": "Inter",
        "wallpaper_static": static_wp,
        "lock_screen_hygiene": {
            "disable_spotlight_overlay": 1,
            "disable_lock_widgets": 1,
            "disable_lock_notifications": 1,
        },
        "lock_screen": {
            "wallpaper_cache_path": rf"%ProgramData%\chezmoi-theme-sync\lockscreen\{slug}{wp_ext}",
            "clock_style": "macos",
            "clock_alignment": "topCenter",
            "vertical_offset": 40,
            "show_seconds": "off",
            "show_date_capsule": 1,
            "hide_default_widgets": 1,
            "show_battery_status": 0,
            "ansi_color_preset": _LOCK_SCREEN_ANSI_PRESETS.get(slug, "white"),
            "minimalist_text_color": b["text"].lower(),
            "minimalist_font_family": "Inter",
            "minimalist_font_weight": "semibold",
            "minimalist_liquid_glass": 0 if is_solid else 82,
            "minimalist_show_shadow": 1,
            "minimalist_vertical_stretch": 175,
            "logon_disable_acrylic": 1 if is_solid else 0,
            "disable_lock_app_notifications": 1,
            "render": {
                "enabled": True,
                "blur_radius": 2.0 if is_solid else 5.5,
                "vignette_strength": 0.16 if is_light else 0.34,
                "top_scrim_strength": 0.42 if is_light else 0.24,
                "top_scrim_hex": "#101018" if is_light else b["background"].lower(),
                "tint_hex": b["background"].lower(),
                "tint_strength": 0.03 if is_light else 0.06,
            },
        },
        "accent": {
            "hex": accent_hex,
            "dwm_accent_abgr": dwm_accent_abgr,
            "dwm_colorization_argb": dwm_colorization_argb,
            "accent_color_menu_abgr": dwm_accent_abgr,
            "start_color_menu_abgr": start_color_abgr,
            "palette_hex": ramp_hex,
            "palette_bytes": palette_bytes,
        },
        "win32_colors": win32_colors,
        "window_metrics": {
            "BorderWidth": "-12",
            "PaddedBorderWidth": "0",
            "ScrollWidth": "-165",
            "ScrollHeight": "-165",
            "CaptionHeight": "-270",
            "SmCaptionHeight": "-255",
            "MenuHeight": "-255",
        },
        "explorer_compact_mode": 1,
    }


def render_windows_theme_json(_text: str, p: dict[str, Any]) -> str:
    return json.dumps(_windows_theme_data(p), indent=2, ensure_ascii=False) + "\n"


WINDHAWK_WHITELIST: tuple[str, ...] = (
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler",
    "taskbar-elastic-pill",
    "winui-context-menu-animation",
    "alt-tab-flip-3d",
    "modern-run-dialog-ui",
    "mond-desktop-clock",
    "icon-resource-redirect",
)

WINDHAWK_ICON_DEFAULTS: dict[str, str] = {
    "gruvbox-dark": "Gruvbox|themes/icons/niivu/Gruvbox.zip",
    "everforest-dark": "Everforest|themes/icons/niivu/everforest.zip",
    "rose-pine-nebula": "Rose Pine|themes/icons/niivu/Rose%20Pine.zip",
    "catppuccin-mocha": "Catppuccin Lavender|themes/icons/niivu/Catppuccin%20lavender.zip",
    "nord": "Nord Papirus|themes/icons/niivu/Nord%20Papirus.zip",
    "tokyo-night": "Tokyo Night Papirus|themes/icons/niivu/Tokyo%20Night%20Papirus.zip",
    "kanagawa-wave": "Catppuccin Blue|themes/icons/niivu/Catppuccin%20blue.zip",
    "coastal-meadow": "Catppuccin Sky|themes/icons/niivu/Catppuccin%20sky.zip",
    "paper-minimal": "Blanked LightMode|themes/icons/niivu/blanked%20light%20mode.zip",
}

_WINDHAWK_ICON_FALLBACK_DARK = "Pure Dark|themes/icons/niivu/Pure%20for%20dark%20or%20dark%20side%20panel%20themes.zip"
_WINDHAWK_ICON_FALLBACK_LIGHT = "Pure Light|themes/icons/niivu/Pure%20for%20light%20themes.zip"


def _windhawk_theme_data(p: dict[str, Any], corner_style: str = "rounded") -> dict[str, Any]:
    appearance = p.get("appearance", "dark")
    surface_style = p.get("surface_style", "glass")
    is_light = appearance == "light"
    is_solid = surface_style == "solid"
    is_square = corner_style == "square"
    r_tab = 0 if is_square else 8
    r_card = 0 if is_square else 10
    r_tb = 0 if is_square else 12
    r_tb_elem = 0 if is_square else 8
    r_pill = "0" if is_square else "2"
    r_ctx = 0 if is_square else 8
    r_ctx_small = 0 if is_square else 4
    r_run_outer = 0 if is_square else 10
    r_run_inner = "0" if is_square else "6"
    b = p["base"]
    a = p["accent"]
    vis = p.get("visual") if isinstance(p.get("visual"), dict) else {}
    meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    palette_name = str(meta.get("name") or "Custom Palette")
    slug = _slugify_palette_name(palette_name)

    bg = b["background"][1:].upper()
    surface = b["surface"][1:].upper()
    overlay = b["overlay"][1:].upper()
    text_col = b["text"][1:].upper()
    subtle_col = b["subtle"][1:].upper()
    rose = a["rose"][1:].upper()

    blur_hex = f"FF{bg}" if is_solid else f"A8{bg}"
    common_bg_brush = (
        f'<SolidColorBrush Color="#FF{bg}"/>'
        if is_solid
        else f'<WindhawkBlur BlurAmount="18" TintColor="#CC{bg}"/>'
    )
    fe_bg_brush = (
        f'<SolidColorBrush Color="#FF{bg}"/>'
        if is_solid
        else f'<SolidColorBrush Color="#00{bg}"/>'
    )
    overlay_brush = (
        f'<SolidColorBrush Color="#FF{surface}"/>'
        if is_solid
        else f'<WindhawkBlur BlurAmount="18" TintColor="#D9{surface}"/>'
    )
    border_col = f"#88{overlay}"
    sep_col = f"#66{overlay}"
    xaml_font_vars = [
        "ContentControlThemeFontFamily=Inter, Segoe Fluent Icons",
        "TextControlThemeFontFamily=Inter, Segoe Fluent Icons",
    ]

    explicit_icon = vis.get("icon_theme")
    if isinstance(explicit_icon, str) and explicit_icon.strip():
        icon_theme = explicit_icon.strip()
    elif slug in WINDHAWK_ICON_DEFAULTS:
        icon_theme = WINDHAWK_ICON_DEFAULTS[slug]
    else:
        icon_theme = _WINDHAWK_ICON_FALLBACK_LIGHT if is_light else _WINDHAWK_ICON_FALLBACK_DARK

    start_border_styles = [
        f"CornerRadius={r_card}",
        "BorderThickness=1",
        f"BorderBrush={border_col}",
    ]
    if is_solid:
        start_border_styles.append(f'Background:=<SolidColorBrush Color="#FF{bg}"/>')

    mods: dict[str, Any] = {
        "translucent-windows": {
            "strings": {
                "BackgroundEffects.type": "none" if is_solid else "acrylicblur",
                "BackgroundEffects.AccentBlurBehind": blur_hex,
                "AccentBlurBehind": blur_hex,
                "RuledPrograms[0].target": "yasb.exe",
                "RuledPrograms[0].type": "none",
                "RuledPrograms[0].BackgroundEffects.type": "none",
                "RuledPrograms[0].BackgroundEffects.AccentBlurBehind": "00000000",
            },
            "dwords": {
                "RenderingMod.ThemeBackground": 0 if is_solid else 1,
                "RenderingMod.SysColors": 0,
                "RenderingMod.AccentColorControls": 1,
                "FlyoutsEffects": 0 if is_solid else 1,
                "ImmersiveDarkTitle": 0 if is_light else 1,
                "RuledPrograms[0].RenderingMod.ThemeBackground": 0,
                "RuledPrograms[0].RenderingMod.AccentColorControls": 0,
                "RuledPrograms[0].ImmersiveDarkTitle": 0,
                "RuledPrograms[0].ExtendFrame": 0,
            },
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "windows-11-file-explorer-styler": {
            "strings": {
                "theme": "TintedGlass" if is_solid else "Translucent Explorer11",
                "backgroundTranslucentEffect": "none",
                "backgroundTranslucentEffectRegion": "",
            },
            "dwords": {
                "explorerFrameContainerHeight": 87,
            },
            "styleConstants": [
                f"CommonBgBrush={fe_bg_brush}",
            ],
            "controlStyles": [
                {
                    "target": "FileExplorerExtensions.CommandBarControl_Wave1, FileExplorerExtensions.CommandBarControl",
                    "styles": [
                        "Visibility=Collapsed",
                    ],
                },
                {
                    "target": "TabViewItem > Grid#LayoutRoot",
                    "styles": [
                        f"CornerRadius={r_tab}",
                    ],
                },
                {
                    "target": "FileExplorerExtensions.NavigationBarControl",
                    "styles": [
                        "Grid.RowSpan=2",
                        "Margin=0,0,0,1",
                        "BorderThickness=0,0,0,1",
                        f"BorderBrush={sep_col}",
                    ],
                },
            ],
            "themeResourceVariables": [
                f"SolidBackgroundFillColorBase=#FF{bg}",
                f"LayerFillColorDefault={'#FF' + surface if is_solid else '#B8' + surface}",
                f"CardStrokeColorDefault={border_col}",
                *xaml_font_vars,
            ],
        },
        "windows-11-settings-styler": {
            "strings": {
                "theme": "",
            },
            "dwords": {},
            "styleConstants": [],
            "controlStyles": [
                {
                    "target": "SystemSettings.View.RootPage > Grid#RootPageGrid",
                    "styles": [
                        f"Background:={common_bg_brush}",
                    ],
                },
                {
                    "target": "SystemSettings.View.SettingsExpander > Grid > SystemSettings.View.ExpanderToggleButton#ContainerButton > ContentPresenter#ContentPresenter",
                    "styles": [
                        f"CornerRadius={r_card}",
                        f"BorderBrush={border_col}",
                        "BorderThickness=1",
                    ],
                },
                {
                    "target": "SystemSettings.View.SpacingStackPanel > ContentPresenter > SystemSettings.View.EntityItem > Grid",
                    "styles": [
                        f"CornerRadius={r_card}",
                        f"BorderBrush={border_col}",
                        "BorderThickness=1",
                    ],
                },
            ],
            "themeResourceVariables": [
                f"SolidBackgroundFillColorBase=#FF{bg}",
                f"SolidBackgroundFillColorSecondary=#FF{surface}",
                f"LayerFillColorDefault={'#FF' + surface if is_solid else '#B8' + surface}",
                f"CardBackgroundFillColorDefault={'#FF' + surface if is_solid else '#A8' + surface}",
                f"CardStrokeColorDefault={border_col}",
                f"ApplicationPageBackgroundThemeBrush={'#FF' + bg if is_solid else '#00000000'}",
                *xaml_font_vars,
            ],
        },
        "windows-11-notification-center-styler": {
            "strings": {
                "theme": "TintedGlass",
            },
            "dwords": {},
            "styleConstants": [
                f"Base={common_bg_brush}",
                f"Overlay={overlay_brush}",
                f"Radius={r_card}",
                f'Accent=<SolidColorBrush Color="#FF{rose}" Opacity="1"/>',
            ],
            "controlStyles": [
                {
                    "target": "Grid#NotificationCenterGrid",
                    "styles": ["BorderThickness=1", f"BorderBrush={border_col}"],
                },
                {
                    "target": "Grid#CalendarCenterGrid",
                    "styles": ["BorderThickness=1", f"BorderBrush={border_col}"],
                },
                {
                    "target": "Grid#ControlCenterRegion",
                    "styles": ["BorderThickness=1", f"BorderBrush={border_col}"],
                },
                {
                    "target": "Grid#MediaTransportControlsRegion",
                    "styles": ["BorderThickness=1", f"BorderBrush={border_col}"],
                },
                {
                    "target": "Border#ToastBackgroundBorder, Border#ToastBackgroundBorder2",
                    "styles": ["BorderThickness=1", f"BorderBrush={border_col}"],
                },
            ],
            "themeResourceVariables": list(xaml_font_vars),
        },
        "windows-11-start-menu-styler": {
            "strings": {
                "theme": "" if is_solid else "TintedGlass",
                "disableNewStartMenuLayout": "1",
            },
            "dwords": {},
            "styleConstants": [] if is_solid else [f"CommonBgBrush={common_bg_brush}"],
            "controlStyles": [
                {
                    "target": "Border#AcrylicBorder",
                    "styles": start_border_styles,
                },
            ],
            "themeResourceVariables": (
                [
                    f"SolidBackgroundFillColorBase=#FF{bg}",
                    f"LayerFillColorDefault=#FF{surface}",
                    f"CardStrokeColorDefault={border_col}",
                    *xaml_font_vars,
                ]
                if is_solid
                else list(xaml_font_vars)
            ),
        },
        "windows-11-taskbar-styler": {
            "strings": {
                "theme": "WindowGlass",
            },
            "dwords": {},
            "styleConstants": [
                f"Background={common_bg_brush}",
                f'BorderBrush=<SolidColorBrush Color="{border_col}"/>',
                f"CornerRadius={r_tb}",
                f"ElementCornerRadius={r_tb_elem}",
            ],
            "controlStyles": [],
            "themeResourceVariables": list(xaml_font_vars),
        },
        "taskbar-elastic-pill": {
            "strings": {
                "Pill.PillRadius": r_pill,
            },
            "dwords": {},
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "winui-context-menu-animation": {
            "strings": {},
            "dwords": {
                "cornerRadius.enabled": 1,
                "cornerRadius.radius": r_ctx,
                "cornerRadius.smallRadius": r_ctx_small,
            },
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "alt-tab-flip-3d": {
            "strings": {
                "background": "wallpaper" if is_solid else "blur",
            },
            "dwords": {
                "blurAmount": 0 if is_solid else 18,
                "dimOpacity": 12 if is_light else 25,
            },
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "modern-run-dialog-ui": {
            "strings": {
                "appearanceGroup.themePreset": "fluent_solid" if is_solid else "windows_blur",
                "appearanceGroup.colorMode": "light" if is_light else "dark",
                "appearanceGroup.customBgColor": f"#{bg}",
                "appearanceGroup.innerCornerRadius": r_run_inner,
                "windowBordersGroup.customBorderColor": f"#{overlay}",
                "windowBordersGroup.windowBorderMode": "default",
                "layoutGroup.dialogPosition": "center",
                "layoutGroup.dialogLayout": "fluent",
            },
            "dwords": {
                "appearanceGroup.customCornerRadius": r_run_outer,
                "historyBehaviorGroup.closeOnClickOutside": 1,
                "historyBehaviorGroup.ctrlEnterSwitchesPrivileges": 1,
            },
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "mond-desktop-clock": {
            "strings": {
                "mainHeading": "time",
                "alignment": "center",
                "monitorMode": "primary",
                "dayFontFamily": "custom",
                "dayCustomFontFamily": "Inter",
                "dateFontFamily": "custom",
                "dateCustomFontFamily": "Inter",
                "timeFontFamily": "custom",
                "timeCustomFontFamily": "Inter",
                "dayTextColor": f"#{text_col}",
                "dateTextColor": f"#{subtle_col}",
                "timeTextColor": f"#{text_col}",
                "dayShadowColor": f"#{bg}",
                "dateShadowColor": f"#{bg}",
                "timeShadowColor": f"#{bg}",
                "dayShadowOffset": "0" if is_solid else "2",
                "dateShadowOffset": "0" if is_solid else "2",
                "timeShadowOffset": "0" if is_solid else "2",
            },
            "dwords": {
                "timeFormat24": 1,
                "showSeconds": 0,
                "showWeekday": 1,
                "showDate": 1,
                "showTime": 1,
                "dayFontSize": 48,
                "dateFontSize": 15,
                "timeFontSize": 18,
                "dayLetterSpacing": 16,
                "dateLetterSpacing": 3,
                "timeLetterSpacing": 3,
                "gapDayToDate": 18,
                "gapDateToTime": 12,
                "lockWidgetPosition": 1,
            },
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
        "icon-resource-redirect": {
            "strings": {
                "iconTheme": icon_theme,
            },
            "dwords": {},
            "styleConstants": [],
            "controlStyles": [],
            "themeResourceVariables": [],
        },
    }

    return {
        "schema_version": 1,
        "palette_name": palette_name,
        "appearance": appearance,
        "surface_style": surface_style,
        "apply_order": list(WINDHAWK_WHITELIST),
        "mods": mods,
    }


def render_windhawk_theme_json(_text: str, p: dict[str, Any], corner_style: str = "rounded") -> str:
    return json.dumps(_windhawk_theme_data(p, corner_style), indent=2, ensure_ascii=False) + "\n"


def render_nilesoft_theme_nss(_text: str, p: dict[str, Any], corner_style: str = "rounded") -> str:
    b, a = p["base"], p["accent"]
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    is_square = corner_style == "square"
    meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    palette_name = str(meta.get("name") or "Custom Palette")
    border_radius = 0 if is_square else 2
    item_radius = 0 if is_square else 2
    bg_opacity = 100 if is_solid else 88
    bg_effect = 0 if is_solid else 3
    shadow_opacity = 22 if is_light else 48
    dark_bool = "false" if is_light else "true"

    lines = [
        f"// Auto-generated by scripts/sync_palette.py ({palette_name})",
        "theme",
        "{",
        '    name = "modern"',
        "    view = view.small",
        f"    dark = {dark_bool}",
        "    background",
        "    {",
        f"        color = {b['surface']}",
        f"        opacity = {bg_opacity}",
        f"        effect = {bg_effect}",
        "    }",
        "    item",
        "    {",
        "        prefix = 1",
        "        padding",
        "        {",
        "            left = 10",
        "            top = 4",
        "            right = 10",
        "            bottom = 4",
        "        }",
        "        margin",
        "        {",
        "            left = 4",
        "            top = 1",
        "            right = 4",
        "            bottom = 1",
        "        }",
        "        text",
        "        {",
        f"            normal = {b['text']}",
        f"            select = {b['text']}",
        f"            normal-disabled = {b['muted']}",
        f"            select-disabled = {b['muted']}",
        "        }",
        "        back",
        "        {",
        f"            select = {b['overlay']}",
        f"            select-disabled = {b['surface']}",
        "        }",
        "        border",
        "        {",
        f"            select = {a['rose']}",
        "        }",
        f"        radius = {item_radius}",
        "    }",
        "    border",
        "    {",
        "        enabled = true",
        "        size = 1",
        f"        color = {b['overlay']}",
        "        opacity = 85",
        f"        radius = {border_radius}",
        "    }",
        "    separator",
        "    {",
        "        size = 1",
        f"        color = {b['overlay']}",
        "    }",
        "    symbol",
        "    {",
        f"        normal = {a['rose']}",
        f"        select = {a['rose']}",
        f"        normal-disabled = {b['muted']}",
        "    }",
        "    font",
        "    {",
        '        name = "Inter"',
        "        size = 13",
        "        weight = 5",
        "    }",
        "    shadow",
        "    {",
        "        enabled = true",
        "        size = 5",
        f"        opacity = {shadow_opacity}",
        "        color = #000000",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


def render_windows_custom_theme(_text: str, p: dict[str, Any]) -> str:
    cfg = _windows_theme_data(p)
    is_light = cfg["appearance"] == "light"
    mode_label = "Light" if is_light else "Dark"
    icon_name = "AYU - Light.ico" if is_light else "AYU - Dark.ico"
    cursor_theme = cfg["cursor_theme"]
    cursor_variant = cfg["cursor_variant"]
    cursor_dir = rf"%USERPROFILE%\.local\share\cursors\{cursor_theme}\{cursor_theme}-{cursor_variant}-Windows"
    colorization_hex = f"0X{cfg['accent']['dwm_colorization_argb']:08X}"

    cursor_lines = [f"{role}={cursor_dir}\\{filename}" for role, filename in _WINDOWS_CURSOR_ROLES]
    color_lines = [f"{k}={v}" for k, v in cfg["win32_colors"].items()]

    lines = [
        f"; Auto-generated by scripts/sync_palette.py ({cfg['palette_name']})",
        "",
        "[Theme]",
        f"DisplayName={cfg['palette_name']} (Hyprland NA)",
        "ThemeId={AC30477F-9134-4035-A06A-EDBD1FE2746D}",
        "",
        "; Computer - SHIDI_SERVER",
        r"[CLSID\{20D04FE0-3AEA-1069-A2D8-08002B30309D}\DefaultIcon]",
        rf"DefaultValue=%SystemRoot%\Resources\Themes\AYU\Icons\{icon_name}",
        "",
        "; UsersFiles - SHIDI_USERFILES",
        r"[CLSID\{59031A47-3F72-44A7-89C5-5595FE6B30EE}\DefaultIcon]",
        r"DefaultValue=%SystemRoot%\System32\imageres.dll,-123",
        "",
        "; Network - SHIDI_MYNETWORK",
        r"[CLSID\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}\DefaultIcon]",
        r"DefaultValue=%SystemRoot%\System32\imageres.dll,-25",
        "",
        "; Recycle Bin - SHIDI_RECYCLERFULL SHIDI_RECYCLER",
        r"[CLSID\{645FF040-5081-101B-9F08-00AA002F954E}\DefaultIcon]",
        r"Full=%SystemRoot%\System32\imageres.dll,-54",
        r"Empty=%SystemRoot%\System32\imageres.dll,-55",
        "",
        r"[Control Panel\Cursors]",
        *cursor_lines,
        f"DefaultValue={cursor_theme} {cursor_variant}",
        "",
        r"[Control Panel\Desktop]",
        f"Wallpaper={cfg['wallpaper_static']}",
        "Pattern=",
        "MultimonBackgrounds=0",
        "PicturePosition=4",
        "",
        "[VisualStyles]",
        f"Path={cfg['msstyles_active']}",
        "ColorStyle=NormalColor",
        "Size=NormalSize",
        "AutoColorization=0",
        f"SystemMode={mode_label}",
        f"AppMode={mode_label}",
        f"ColorizationColor={colorization_hex}",
        "VisualStyleVersion=10",
        "",
        "[boot]",
        "SCRNSAVE.EXE=",
        "",
        "[MasterThemeSelector]",
        "MTSM=RJSPBS",
        "",
        "[Sounds]",
        "; IDS_SCHEME_DEFAULT",
        "SchemeName=@mmres.dll,-800",
        "",
        r"[Control Panel\Colors]",
        *color_lines,
        "",
    ]
    return "\n".join(lines)

