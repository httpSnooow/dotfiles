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
DERIVED_NAMES = ("glass", "pine_bright", "pine_dark", "rose_bright", "rose_dark", "iris_dark", "text_strong")
DIFF_NAMES = ("add", "add_emph", "delete", "delete_emph")
MODES = ("explicit", "auto")
CHROME_STYLES = ("gradient", "mono")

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
    return h.lower() + "{:02x}".format(_alpha_byte(alpha))


def fmt_argb(h: str, alpha: float) -> str:
    """WPF/XAML ``#AARRGGBB`` (uppercase)."""
    return "#{:02X}{}".format(_alpha_byte(alpha), h[1:].upper())


def fmt_ansi_fg(h: str) -> str:
    return "38;2;{};{};{}".format(*parse_hex(h))


def fmt_ansi_bg(h: str) -> str:
    return "48;2;{};{};{}".format(*parse_hex(h))


def fmt_argb_obj(h: str, a: int = 255) -> dict[str, int]:
    r, g, b = parse_hex(h)
    return {"A": a, "R": r, "G": g, "B": b}


def mix(c1: str, c2: str, t: float) -> str:
    a, b = parse_hex(c1), parse_hex(c2)
    return to_hex(tuple(int(x * (1 - t) + y * t + 0.5) for x, y in zip(a, b)))  # type: ignore[arg-type]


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


# ---------------------------------------------------------------------------
# Derivation (spec: "Deterministic auto derivation rules")
# ---------------------------------------------------------------------------

def derive(p: dict[str, Any], name: str) -> str:
    b, a = p["base"], p["accent"]
    ansi = p.get("ansi", {})
    mono = p.get("chrome_style", "gradient") == "mono"
    rules = {
        "derived.glass": lambda: mix(b["background"], b["surface"], 0.55),
        "derived.pine_bright": lambda: shift_lightness(a["pine"], +0.09),
        "derived.pine_dark": lambda: shift_lightness(a["pine"], -0.07),
        "derived.rose_bright": lambda: mix(a["rose"], b["text"], 0.38),
        "derived.rose_dark": lambda: shift_lightness(a["rose"], -0.32),
        "derived.iris_dark": lambda: shift_lightness(a["iris"], -0.40),
        "derived.text_strong": lambda: mix(b["text"], a["iris"], 0.22),
        "diff.add": lambda: mix(b["background"], a["pine"], 0.25),
        "diff.add_emph": lambda: mix(b["background"], a["pine"], 0.50),
        "diff.delete": lambda: mix(b["background"], a["love"], 0.15),
        "diff.delete_emph": lambda: mix(b["background"], a["love"], 0.28),
        "extra.cursor": lambda: a["rose"],
        "extra.border_active_start": lambda: a["rose"],
        "extra.border_active_end": lambda: a["rose"] if mono else a["iris"],
        "bar.clock": lambda: a["rose"] if mono else b["subtle"],
        "bar.memory": lambda: a["rose"] if mono else a["iris"],
        "bar.cpu": lambda: a["rose"] if mono else a["foam"],
        "bar.battery": lambda: a["rose"] if mono else a["pine"],
        "bar.weather": lambda: a["rose"] if mono else a["gold"],
        "ansi.black": lambda: b["overlay"],
        "ansi.red": lambda: a["love"],
        "ansi.green": lambda: a["pine"],
        "ansi.yellow": lambda: a["gold"],
        "ansi.blue": lambda: mix(a["foam"], a["iris"], 0.45),
        "ansi.magenta": lambda: a["iris"],
        "ansi.cyan": lambda: a["foam"],
        "ansi.white": lambda: b["subtle"],
        "ansi.bright_black": lambda: b["muted"],
        "ansi.bright_red": lambda: shift_lightness(ansi.get("red", a["love"]), +0.08),
        "ansi.bright_green": lambda: shift_lightness(ansi.get("green", a["pine"]), +0.08),
        "ansi.bright_yellow": lambda: shift_lightness(ansi.get("yellow", a["gold"]), +0.08),
        "ansi.bright_blue": lambda: shift_lightness(ansi.get("blue", mix(a["foam"], a["iris"], 0.45)), +0.08),
        "ansi.bright_magenta": lambda: shift_lightness(ansi.get("magenta", a["iris"]), +0.08),
        "ansi.bright_cyan": lambda: shift_lightness(ansi.get("cyan", a["foam"]), +0.08),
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


def load_palette(path: Path | str = DEFAULT_PATH, mode: str | None = None) -> dict[str, Any]:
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

    p: dict[str, Any] = {"derived_mode": active, "chrome_style": chrome_style}
    for section in ("base", "accent", "extra", "ansi", "bar", "derived", "diff", "chrome", "dawn"):
        p[section] = _hexes(data.get(section), section)

    missing_base = [k for k in REQUIRED_BASE if k not in p["base"] or p["base"][k] == "auto"]
    missing_accent = [k for k in REQUIRED_ACCENT if k not in p["accent"] or p["accent"][k] == "auto"]
    if missing_base or missing_accent:
        raise PaletteError(f"missing core tokens — base: {missing_base}, accent: {missing_accent}")

    def resolve(section: str, names: tuple[str, ...]) -> None:
        for name in names:
            value = p[section].get(name, "auto")
            if active == "auto" or value == "auto":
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

    cursor = p["extra"].get("cursor", "auto")
    p["extra"]["cursor"] = derive(p, "extra.cursor") if (active == "auto" or cursor == "auto") else cursor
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


def flat_hexes(p: dict[str, Any], sections: tuple[str, ...] = ("base", "accent", "extra", "ansi", "bar", "derived", "diff", "chrome")) -> set[str]:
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
    return "hsl({}, {}%, {}%)".format(round(hue * 360) % 360, round(sat * 100), round(light * 100))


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
