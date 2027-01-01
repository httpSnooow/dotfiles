"""Palette single-source-of-truth library (stdlib only).

Loads ``dot_config/colors/palette.yaml``, validates it, resolves derived tokens
(explicit hex or ``"auto"`` formulas) and converts colors to every serialization
format used by the dotfiles (hex, hex+alpha, WPF ARGB, rgba(), ANSI, JSON object).
"""

from __future__ import annotations

import colorsys
import json
import math
import re
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "home" / "dot_config" / "colors" / "palette.yaml"

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
RGB_LINE_RE = re.compile(r'^(\s*)rgb:\s*"rgb\((\d+),\s*(\d+),\s*(\d+)\)"\s*$')

REQUIRED_BASE = ("background", "surface", "overlay", "muted", "subtle", "text")
REQUIRED_ACCENT = ("love", "gold", "rose", "pine", "foam", "iris")
ANSI_NORMAL_NAMES = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
ANSI_BRIGHT_NAMES = (
    "bright_black", "bright_red", "bright_green", "bright_yellow",
    "bright_blue", "bright_magenta", "bright_cyan", "bright_white",
)
ANSI_NAMES = ANSI_NORMAL_NAMES + ANSI_BRIGHT_NAMES
BAR_NAMES = ("clock", "memory", "cpu", "battery", "weather")
TERMINAL_NAMES = ("background", "surface", "overlay")
DERIVED_NAMES = ("glass", "pine_bright", "pine_dark", "rose_bright", "rose_dark", "iris_dark", "text_strong")
DIFF_NAMES = ("add", "add_emph", "delete", "delete_emph")
MODES = ("explicit", "auto")
CHROME_STYLES = ("gradient", "mono")
APPEARANCES = ("dark", "light")
SURFACE_STYLES = ("glass", "solid")
PROMPT_STYLES = ("default", "minimal")

DEFAULT_CHROME = {"close": "#ff5f56", "minimize": "#ffbd2e", "maximize": "#27c93f"}


class PaletteError(ValueError):
    """Invalid or incomplete palette.yaml."""


# ---------------------------------------------------------------------------
# Minimal YAML subset reader (block maps, inline maps, quoted/plain scalars)
# ---------------------------------------------------------------------------

def _strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _split_top(text: str, sep: str) -> list[str]:
    parts, buf, quote = [], [], None
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch == sep:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _scalar(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


def _inline_map(raw: str) -> dict[str, str]:
    inner = raw.strip()[1:-1]
    out: dict[str, str] = {}
    for part in _split_top(inner, ","):
        if not part.strip():
            continue
        key, _, value = part.partition(":")
        out[key.strip()] = _scalar(value)
    return out


def _parse_yaml(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(-1, root)]
    for raw_line in text.splitlines():
        line = _strip_comment(raw_line).rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, sep, value = line.strip().partition(":")
        if not sep:
            continue
        key = _scalar(key.strip())
        value = value.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if value == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        elif value.startswith("{"):
            parent[key] = _inline_map(value)
        else:
            parent[key] = _scalar(value)
    return root


# ---------------------------------------------------------------------------
# Color math / formats
# ---------------------------------------------------------------------------

def parse_hex(value: str) -> tuple[int, int, int]:
    if not HEX_RE.match(value):
        raise PaletteError(f"invalid hex color: {value!r}")
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def _alpha_byte(alpha: float) -> int:
    return max(0, min(255, int(alpha * 255 + 0.5)))


def fmt_rgb_triplet(h: str) -> str:
    return "{}, {}, {}".format(*parse_hex(h))


def fmt_rgba(h: str, alpha: float) -> str:
    return "rgba({}, {})".format(fmt_rgb_triplet(h), format(alpha, "g"))


def fmt_hex_alpha(h: str, alpha: float) -> str:
    """CSS/VS Code ``#rrggbbaa``."""
    return h.lower() + f"{_alpha_byte(alpha):02x}"


def fmt_argb(h: str, alpha: float) -> str:
    """WPF/XAML ``#AARRGGBB`` (uppercase)."""
    return f"#{_alpha_byte(alpha):02X}{h[1:].upper()}"


def fmt_ansi_fg(h: str) -> str:
    return "38;2;{};{};{}".format(*parse_hex(h))


def fmt_ansi_bg(h: str) -> str:
    return "48;2;{};{};{}".format(*parse_hex(h))


def fmt_argb_obj(h: str, a: int = 255) -> dict[str, int]:
    r, g, b = parse_hex(h)
    return {"A": a, "R": r, "G": g, "B": b}


def mix(c1: str, c2: str, t: float) -> str:
    a, b = parse_hex(c1), parse_hex(c2)
    return to_hex(tuple(int(x * (1 - t) + y * t + 0.5) for x, y in zip(a, b, strict=True)))  # type: ignore[arg-type]


def shift_lightness(c: str, delta: float) -> str:
    r, g, b = (v / 255 for v in parse_hex(c))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.05, min(0.95, l + delta))
    nr, ng, nb = colorsys.hls_to_rgb(h, l, s)
    return to_hex((int(nr * 255 + 0.5), int(ng * 255 + 0.5), int(nb * 255 + 0.5)))


def _lab(h: str) -> tuple[float, float, float]:
    def lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(v) for v in parse_hex(h))
    x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(h1: str, h2: str) -> float:
    return math.dist(_lab(h1), _lab(h2))


def relative_luminance(h: str) -> float:
    """WCAG 2.1 relative luminance in ``[0.0, 1.0]``."""
    def lin(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(v) for v in parse_hex(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(h1: str, h2: str) -> float:
    """WCAG 2.1 contrast ratio in ``[1.0, 21.0]``."""
    l1, l2 = relative_luminance(h1), relative_luminance(h2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# Derivation (spec: "Deterministic auto derivation rules")
# ---------------------------------------------------------------------------

def derive(p: dict[str, Any], name: str) -> str:
    b, a = p["base"], p["accent"]
    ansi = p.get("ansi", {})
    term = p.get("terminal", {})
    mono = p.get("chrome_style", "gradient") == "mono"
    light = p.get("appearance", "dark") == "light"
    bright_delta = -0.08 if light else +0.08
    term_bg = term.get("background", b["background"])
    has_custom_term_bg = term_bg not in ("auto", b["background"])
    rules = {
        "derived.glass": lambda: mix(b["background"], b["surface"], 0.55),
        "derived.pine_bright": lambda: shift_lightness(a["pine"], -0.07 if light else +0.09),
        "derived.pine_dark": lambda: shift_lightness(a["pine"], -0.14 if light else -0.07),
        "derived.rose_bright": lambda: mix(a["rose"], b["text"], 0.25 if light else 0.38),
        "derived.rose_dark": lambda: shift_lightness(a["rose"], +0.18 if light else -0.32),
        "derived.iris_dark": lambda: shift_lightness(a["iris"], +0.15 if light else -0.40),
        "derived.text_strong": lambda: mix(b["text"], a["iris"], 0.22),
        "diff.add": lambda: mix(b["background"], a["pine"], 0.14 if light else 0.25),
        "diff.add_emph": lambda: mix(b["background"], a["pine"], 0.28 if light else 0.50),
        "diff.delete": lambda: mix(b["background"], a["love"], 0.12 if light else 0.15),
        "diff.delete_emph": lambda: mix(b["background"], a["love"], 0.24 if light else 0.28),
        "extra.cursor": lambda: a["rose"],
        "extra.border_active_start": lambda: a["rose"],
        "extra.border_active_end": lambda: a["rose"] if mono else a["iris"],
        "bar.clock": lambda: a["rose"] if mono else b["subtle"],
        "bar.memory": lambda: a["rose"] if mono else a["iris"],
        "bar.cpu": lambda: a["rose"] if mono else a["foam"],
        "bar.battery": lambda: a["rose"] if mono else a["pine"],
        "bar.weather": lambda: a["rose"] if mono else a["gold"],
        "terminal.background": lambda: b["background"],
        "terminal.surface": lambda: mix(term_bg, b["text"], 0.06) if has_custom_term_bg else b["surface"],
        "terminal.overlay": lambda: mix(term_bg, b["text"], 0.12) if has_custom_term_bg else b["overlay"],
        "ansi.black": lambda: b["overlay"],
        "ansi.red": lambda: a["love"],
        "ansi.green": lambda: a["pine"],
        "ansi.yellow": lambda: a["gold"],
        "ansi.blue": lambda: mix(a["foam"], a["iris"], 0.45),
        "ansi.magenta": lambda: a["iris"],
        "ansi.cyan": lambda: a["foam"],
        "ansi.white": lambda: b["subtle"],
        "ansi.bright_black": lambda: b["muted"],
        "ansi.bright_red": lambda: shift_lightness(ansi.get("red", a["love"]), bright_delta),
        "ansi.bright_green": lambda: shift_lightness(ansi.get("green", a["pine"]), bright_delta),
        "ansi.bright_yellow": lambda: shift_lightness(ansi.get("yellow", a["gold"]), bright_delta),
        "ansi.bright_blue": lambda: shift_lightness(ansi.get("blue", mix(a["foam"], a["iris"], 0.45)), bright_delta),
        "ansi.bright_magenta": lambda: shift_lightness(ansi.get("magenta", a["iris"]), bright_delta),
        "ansi.bright_cyan": lambda: shift_lightness(ansi.get("cyan", a["foam"]), bright_delta),
        "ansi.bright_white": lambda: b["text"],
    }
    if name not in rules:
        raise PaletteError(f"no auto rule for {name!r}")
    return rules[name]()


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def _hexes(section: Any, where: str) -> dict[str, str]:
    """Flatten ``token: {hex: ...}`` entries into ``token: '#rrggbb' | 'auto'``."""
    out: dict[str, str] = {}
    if not isinstance(section, dict):
        return out
    for token, body in section.items():
        if not isinstance(body, dict) or "hex" not in body:
            continue
        value = body["hex"].strip()
        if value.lower() == "auto":
            out[token] = "auto"
        elif HEX_RE.match(value):
            out[token] = value.lower()
        else:
            raise PaletteError(f"invalid hex for {where}.{token}: {value!r}")
    return out


def _parse_bool(raw: Any, default: bool, key: str) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in ("true", "yes", "1"):
        return True
    if s in ("false", "no", "0"):
        return False
    raise PaletteError(f"invalid boolean for {key}: {raw!r}")


def _resolve_visual(raw: Any, appearance: str, surface_style: str) -> dict[str, Any]:
    vis = raw if isinstance(raw, dict) else {}
    is_light = appearance == "light"
    is_solid = surface_style == "solid"

    raw_wez = vis.get("wezterm_opacity")
    try:
        wezterm_opacity = float(raw_wez) if raw_wez is not None else (1.0 if is_solid else 0.8)
    except ValueError as exc:
        raise PaletteError(f"invalid visual.wezterm_opacity: {raw_wez!r}") from exc
    if not (0.2 <= wezterm_opacity <= 1.0):
        raise PaletteError(f"visual.wezterm_opacity must be in [0.2, 1.0], got {wezterm_opacity}")

    raw_wt = vis.get("wt_opacity")
    try:
        wt_opacity = int(raw_wt) if raw_wt is not None else (100 if is_solid else 70)
    except ValueError as exc:
        raise PaletteError(f"invalid visual.wt_opacity: {raw_wt!r}") from exc
    if not (20 <= wt_opacity <= 100):
        raise PaletteError(f"visual.wt_opacity must be in [20, 100], got {wt_opacity}")

    wt_acrylic = _parse_bool(vis.get("wt_acrylic"), not is_solid, "visual.wt_acrylic")

    raw_theme = vis.get("ide_color_theme")
    ide_color_theme = str(raw_theme).strip() if raw_theme is not None and str(raw_theme).strip() else (
        "Light Modern" if is_light else "Rosé Pine"
    )

    if "ide_icon_theme" in vis:
        raw_icon = str(vis["ide_icon_theme"]).strip()
        ide_icon_theme: str | None = None if raw_icon.lower() in ("", "none", "null") else raw_icon
    else:
        ide_icon_theme = "material-icon-theme"

    raw_alpha = vis.get("ide_glassit_alpha")
    try:
        ide_glassit_alpha = int(raw_alpha) if raw_alpha is not None else (255 if is_solid else 200)
    except ValueError as exc:
        raise PaletteError(f"invalid visual.ide_glassit_alpha: {raw_alpha!r}") from exc
    if not (50 <= ide_glassit_alpha <= 255):
        raise PaletteError(f"visual.ide_glassit_alpha must be in [50, 255], got {ide_glassit_alpha}")

    prompt_style = str(vis.get("prompt_style", "default")).strip().lower()
    if prompt_style not in PROMPT_STYLES:
        raise PaletteError(f"visual.prompt_style must be one of {PROMPT_STYLES}, got {prompt_style!r}")

    icon_theme = _clean_opt_str(vis.get("icon_theme"))
    wezterm_background = _clean_opt_str(vis.get("wezterm_background"))
    if wezterm_background:
        parse_hex(wezterm_background)
    elif not is_light and not is_solid:
        wezterm_background = "#080f14"

    return {
        **({"wezterm_background": wezterm_background} if wezterm_background else {}),
        "wezterm_opacity": wezterm_opacity,
        "wt_opacity": wt_opacity,
        "wt_acrylic": wt_acrylic,
        "ide_color_theme": ide_color_theme,
        "ide_icon_theme": ide_icon_theme,
        "ide_glassit_alpha": ide_glassit_alpha,
        "prompt_style": prompt_style,
        "icon_theme": icon_theme,
    }


def _resolve_derived_sections(p: dict[str, Any], active_mode: str) -> dict[str, Any]:
    def resolve(section: str, names: tuple[str, ...]) -> None:
        for name in names:
            value = p[section].get(name, "auto")
            if active_mode == "auto" or value == "auto":
                value = derive(p, f"{section}.{name}")
            p[section][name] = value

    resolve("derived", DERIVED_NAMES)
    resolve("diff", DIFF_NAMES)

    for name in ANSI_NORMAL_NAMES + ANSI_BRIGHT_NAMES:
        value = p["ansi"].get(name, "auto")
        if value == "auto":
            value = derive(p, f"ansi.{name}")
        p["ansi"][name] = value

    for name in BAR_NAMES:
        value = p["bar"].get(name, "auto")
        if value == "auto":
            value = derive(p, f"bar.{name}")
        p["bar"][name] = value

    for name in TERMINAL_NAMES:
        value = p["terminal"].get(name, "auto")
        if value == "auto":
            value = derive(p, f"terminal.{name}")
        p["terminal"][name] = value

    cursor = p["extra"].get("cursor", "auto")
    p["extra"]["cursor"] = derive(p, "extra.cursor") if (active_mode == "auto" or cursor == "auto") else cursor
    for bname in ("border_active_start", "border_active_end"):
        bval = p["extra"].get(bname, "auto")
        if bval == "auto":
            bval = derive(p, f"extra.{bname}")
        p["extra"][bname] = bval
    if "border_inactive" in p["extra"] and p["extra"]["border_inactive"] == "auto":
        raise PaletteError("extra.border_inactive cannot be auto")

    for name, value in DEFAULT_CHROME.items():
        p["chrome"].setdefault(name, value)
    return p


def synthesize_light_variant(p: dict[str, Any]) -> dict[str, Any]:
    """Synthesize a full ``appearance: light`` palette from a dark preset's ``dawn`` block.

    Presets that are already natively ``appearance: light`` (e.g. ``paper-minimal``)
    are returned as a shallow-cloned copy without modifying their tokens.
    """
    if p.get("appearance", "dark") == "light":
        return json.loads(json.dumps(p))

    dawn = p.get("dawn")
    if not isinstance(dawn, dict):
        raise PaletteError("cannot synthesize light variant: palette has no 'dawn' section")

    required_dawn = ("background", "surface", "overlay", "muted", "subtle", "text", "love", "gold", "rose", "pine", "foam")
    missing = [k for k in required_dawn if not dawn.get(k)]
    iris_val = dawn.get("iris_text") or dawn.get("iris_border") or dawn.get("iris")
    if not iris_val:
        missing.append("iris_text")
    if missing:
        raise PaletteError(f"cannot synthesize light variant: missing dawn tokens {missing}")

    surface_style = p.get("surface_style", "glass")
    is_solid = surface_style == "solid"
    orig_vis = p.get("visual") if isinstance(p.get("visual"), dict) else {}
    vis_light = dict(orig_vis)
    vis_light.pop("wezterm_background", None)
    vis_light["ide_color_theme"] = "Default Light Modern"
    vis_light["icon_theme"] = None
    if not is_solid:
        vis_light["wezterm_opacity"] = max(float(orig_vis.get("wezterm_opacity", 0.7)), 0.90)
        vis_light["wt_opacity"] = max(int(orig_vis.get("wt_opacity", 82)), 90)
        vis_light["ide_glassit_alpha"] = max(int(orig_vis.get("ide_glassit_alpha", 200)), 245)

    orig_meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
    orig_name = str(orig_meta.get("name") or "").strip()
    light_name = f"{orig_name} (Light)" if orig_name and "(Light)" not in orig_name else (orig_name or "Light")

    out: dict[str, Any] = {
        "derived_mode": "auto",
        "chrome_style": p.get("chrome_style", "gradient"),
        "appearance": "light",
        "surface_style": surface_style,
        "visual": vis_light,
        "meta": {
            "name": light_name,
            "description": str(orig_meta.get("description") or ""),
        },
        "base": {
            "background": dawn["background"],
            "surface": dawn["surface"],
            "overlay": dawn["overlay"],
            "muted": dawn["muted"],
            "subtle": dawn["subtle"],
            "text": dawn["text"],
        },
        "accent": {
            "love": dawn["love"],
            "gold": dawn["gold"],
            "rose": dawn["rose"],
            "pine": dawn["pine"],
            "foam": dawn["foam"],
            "iris": iris_val,
        },
        "extra": {
            "border_inactive": dawn["overlay"],
            "cursor": "auto",
            "border_active_start": "auto",
            "border_active_end": "auto",
        },
        "ansi": {},
        "bar": {},
        "terminal": {},
        "derived": {},
        "diff": {},
        "chrome": dict(p.get("chrome", DEFAULT_CHROME)),
        "dawn": dict(dawn),
    }
    return _resolve_derived_sections(out, "auto")


def load_palette(path: Path | str = DEFAULT_PATH, mode: str | None = None, variant: str | None = None) -> dict[str, Any]:
    if variant is not None and variant not in APPEARANCES:
        raise PaletteError(f"variant must be one of {APPEARANCES}, got {variant!r}")
    data = _parse_yaml(Path(path).read_text(encoding="utf-8"))
    file_mode = str(data.get("derived_mode", "explicit"))
    if file_mode not in MODES:
        raise PaletteError(f"derived_mode must be one of {MODES}, got {file_mode!r}")
    if mode is not None and mode not in MODES:
        raise PaletteError(f"mode must be one of {MODES}, got {mode!r}")
    active = mode or file_mode

    chrome_style = str(data.get("chrome_style", "gradient")).strip().lower()
    if chrome_style not in CHROME_STYLES:
        raise PaletteError(f"chrome_style must be one of {CHROME_STYLES}, got {chrome_style!r}")

    appearance = str(data.get("appearance", "dark")).strip().lower()
    if appearance not in APPEARANCES:
        raise PaletteError(f"appearance must be one of {APPEARANCES}, got {appearance!r}")

    surface_style = str(data.get("surface_style", "glass")).strip().lower()
    if surface_style not in SURFACE_STYLES:
        raise PaletteError(f"surface_style must be one of {SURFACE_STYLES}, got {surface_style!r}")

    visual = _resolve_visual(data.get("visual"), appearance, surface_style)
    raw_meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    meta_name = _clean_opt_str(raw_meta.get("name"))
    meta_desc = _clean_opt_str(raw_meta.get("description"))

    p: dict[str, Any] = {
        "derived_mode": active,
        "chrome_style": chrome_style,
        "appearance": appearance,
        "surface_style": surface_style,
        "visual": visual,
        "meta": {
            "name": meta_name or "",
            "description": meta_desc or "",
        },
    }
    for section in ("base", "accent", "extra", "ansi", "bar", "terminal", "derived", "diff", "chrome", "dawn"):
        p[section] = _hexes(data.get(section), section)

    missing_base = [k for k in REQUIRED_BASE if k not in p["base"] or p["base"][k] == "auto"]
    missing_accent = [k for k in REQUIRED_ACCENT if k not in p["accent"] or p["accent"][k] == "auto"]
    if missing_base or missing_accent:
        raise PaletteError(f"missing core tokens — base: {missing_base}, accent: {missing_accent}")

    _resolve_derived_sections(p, active)
    if variant == "light":
        return synthesize_light_variant(p)
    return p


def flat_hexes(p: dict[str, Any], sections: tuple[str, ...] = ("base", "accent", "extra", "ansi", "bar", "terminal", "derived", "diff", "chrome")) -> set[str]:
    return {v for s in sections for v in p[s].values()}


def _clean_opt_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    s = value.strip()
    return s if s else None


def _normalize_wallpaper(raw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "profile": None,
        "playlist": None,
        "file": None,
        "monitors": {},
        "preview": None,
    }
    if not isinstance(raw, dict):
        return out
    for key in ("profile", "playlist", "file", "preview"):
        out[key] = _clean_opt_str(raw.get(key))
    raw_monitors = raw.get("monitors")
    if isinstance(raw_monitors, dict):
        monitors: dict[str, str] = {}
        for k, v in raw_monitors.items():
            ks = str(k).strip()
            vs = _clean_opt_str(str(v) if (isinstance(v, (int, float)) and not isinstance(v, bool)) else v)
            if ks and vs:
                monitors[ks] = vs
        out["monitors"] = dict(sorted(monitors.items(), key=lambda kv: (int(kv[0]) if kv[0].isdigit() else 9999, kv[0])))
    return out


def _humanize_stem(stem: str) -> str:
    return " ".join(part.capitalize() for part in re.split(r"[-_.]+", stem) if part)


def load_preset_metadata(path: Path | str, local_overrides_path: Path | str | None = None) -> dict[str, Any]:
    """Load optional ``meta:`` and ``wallpaper:`` sections from a preset YAML.

    If ``local_overrides_path`` points to a valid JSON mapping ``{preset_id: {wallpaper...}}``,
    the matching preset entry replaces the YAML's ``wallpaper`` block. Corrupt or missing
    override files are ignored gracefully.
    """
    preset_path = Path(path)
    preset_id = preset_path.stem
    data = _parse_yaml(preset_path.read_text(encoding="utf-8"))

    raw_meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    name = _clean_opt_str(raw_meta.get("name")) or _humanize_stem(preset_id)
    description = _clean_opt_str(raw_meta.get("description")) or ""
    wallpaper = _normalize_wallpaper(data.get("wallpaper"))

    if local_overrides_path is not None:
        ov_path = Path(local_overrides_path)
        if ov_path.is_file():
            try:
                loaded = json.loads(ov_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get(preset_id), dict):
                    wallpaper = _normalize_wallpaper(loaded[preset_id])
            except (OSError, ValueError, TypeError):
                pass

    return {
        "id": preset_id,
        "name": name,
        "description": description,
        "wallpaper": wallpaper,
    }


# ---------------------------------------------------------------------------
# rgb:/hsl: metadata maintenance
# ---------------------------------------------------------------------------

def _hsl_string(h: str) -> str:
    r, g, b = (v / 255 for v in parse_hex(h))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    return f"hsl({round(hue * 360) % 360}, {round(sat * 100)}%, {round(light * 100)}%)"


def write_metadata(path: Path | str) -> bool:
    """Rewrite ``rgb:``/``hsl:`` lines of block-style tokens whose rgb disagrees with ``hex:``.

    Entries already consistent are left byte-identical. Preserves original BOM and EOL.
    Returns True if the file changed.
    """
    path = Path(path)
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = (raw[3:] if bom else raw).decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    cur_hex: str | None = None
    stale = False
    changed = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("hex:"):
            value = _scalar(_strip_comment(stripped.partition(":")[2]))
            cur_hex = value.lower() if HEX_RE.match(value) else None
            stale = False
            continue
        if cur_hex is None:
            continue
        m = RGB_LINE_RE.match(line)
        if m:
            current = tuple(int(m.group(k)) for k in (2, 3, 4))
            if current != parse_hex(cur_hex):
                r, g, b = parse_hex(cur_hex)
                lines[i] = f'{m.group(1)}rgb: "rgb({r}, {g}, {b})"'
                stale = True
                changed = True
        elif stripped.startswith("hsl:") and stale:
            indent = line[: len(line) - len(line.lstrip(" "))]
            lines[i] = f'{indent}hsl: "{_hsl_string(cur_hex)}"'
            cur_hex = None
    if changed:
        out = "\n".join(lines).replace("\n", eol).encode("utf-8")
        if bom:
            out = b"\xef\xbb\xbf" + out
        path.write_bytes(out)
    return changed
