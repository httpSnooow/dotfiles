"""Targets and patch primitives for sync_palette.py.

``TARGETS`` is the registry iterated by the CLI. Each task appends its own targets.
Renderers receive the current file text (LF-normalized, BOM stripped) and the
resolved palette, and return the new text. BOM / EOL are re-applied on write.
"""

from __future__ import annotations

import colorsys
import functools
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import generate_assets as ga
from palette_lib import PaletteError, contrast_ratio, delta_e, fmt_argb_obj, mix, parse_hex, shift_lightness, to_hex


class JsonSpanError(PaletteError):
    """Key path not found in JSON/JSONC text."""


@dataclass
class Target:
    rel: str
    render: Callable[[str, dict[str, Any]], str]
    create: bool = False  # generated file that may not exist yet
    render_root: Callable[[Path, str, dict[str, Any]], str] | None = None


REPO_ROOT = Path(__file__).resolve().parent.parent
SPECS_PATH = Path(__file__).resolve().parent / "palette_specs.json"
VIRTUAL_SPEC_KEYS = frozenset({
    "ide.colorCustomizations",
    "ide.webviewStylesheet",
    "windows-terminal.scheme",
    "vimium.css",
})

TARGETS: list[Target] = []


# ---------------------------------------------------------------------------
# Text IO preserving BOM and line endings
# ---------------------------------------------------------------------------

def read_text_preserve(path: Path) -> tuple[str, str, bool]:
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        raw = raw[3:]
    text = raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), eol, bom


def write_text_preserve(path: Path, text: str, eol: str, bom: bool) -> None:
    data = text.replace("\n", eol).encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


# ---------------------------------------------------------------------------
# Fenced blocks
# ---------------------------------------------------------------------------

def replace_fenced(text: str, start: str, end: str, new_body: str) -> str:
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines) if start in l]
    ends = [i for i, l in enumerate(lines) if end in l]
    if len(starts) != 1 or len(ends) != 1:
        raise PaletteError(f"expected exactly one {start!r}/{end!r} pair, found {len(starts)}/{len(ends)}")
    if starts[0] >= ends[0]:
        raise PaletteError(f"{start!r} must come before {end!r}")
    body = new_body.split("\n") if new_body != "" else []
    return "\n".join(lines[: starts[0] + 1] + body + lines[ends[0] :])


# ---------------------------------------------------------------------------
# JSONC value span replacement
# ---------------------------------------------------------------------------

def _skip_ws(t: str, i: int) -> int:
    n = len(t)
    while i < n:
        c = t[i]
        if c in " \t\r\n":
            i += 1
        elif t.startswith("//", i):
            j = t.find("\n", i)
            i = n if j < 0 else j + 1
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            if j < 0:
                raise JsonSpanError("unterminated block comment")
            i = j + 2
        else:
            break
    return i


def _skip_string(t: str, i: int) -> int:
    assert t[i] == '"'
    i += 1
    while i < len(t):
        if t[i] == "\\":
            i += 2
        elif t[i] == '"':
            return i + 1
        else:
            i += 1
    raise JsonSpanError("unterminated string")


def _skip_value(t: str, i: int) -> int:
    i = _skip_ws(t, i)
    c = t[i]
    if c == '"':
        return _skip_string(t, i)
    if c in "{[":
        close = "}" if c == "{" else "]"
        i += 1
        while True:
            i = _skip_ws(t, i)
            if t[i] == close:
                return i + 1
            if t[i] == ",":
                i += 1
                continue
            if c == "{":
                i = _skip_string(t, i)
                i = _skip_ws(t, i)
                if t[i] != ":":
                    raise JsonSpanError("expected ':'")
                i += 1
            i = _skip_value(t, i)
    j = i
    while j < len(t) and t[j] not in ",}] \t\r\n" and not t.startswith(("//", "/*"), j):
        j += 1
    return j


def _find_span(t: str, i: int, path: list[str]) -> tuple[int, int]:
    i = _skip_ws(t, i)
    if t[i] != "{":
        raise JsonSpanError(f"expected object while looking for {path[0]!r}")
    i += 1
    while True:
        i = _skip_ws(t, i)
        if t[i] == "}":
            raise JsonSpanError(f"key {path[0]!r} not found")
        if t[i] == ",":
            i += 1
            continue
        k_end = _skip_string(t, i)
        key = t[i + 1 : k_end - 1]
        i = _skip_ws(t, k_end)
        if t[i] != ":":
            raise JsonSpanError("expected ':'")
        v_start = _skip_ws(t, i + 1)
        v_end = _skip_value(t, v_start)
        if key == path[0]:
            return (v_start, v_end) if len(path) == 1 else _find_span(t, v_start, path[1:])
        i = v_end


def replace_jsonc_value(text: str, key_path: list[str], new_value_json: str) -> str:
    start, end = _find_span(text, 0, key_path)
    return text[:start] + new_value_json + text[end:]


def extract_jsonc_value(text: str, key_path: list[str]) -> str:
    start, end = _find_span(text, 0, key_path)
    return text[start:end]


# ---------------------------------------------------------------------------
# Ordered-spec recoloring (pure theme files)
# ---------------------------------------------------------------------------

COLOR_PATTERNS = {
    "hex6": re.compile(r"#[0-9a-fA-F]{6}(?![0-9a-fA-F])"),
    "argb": re.compile(r"#(?:[0-9a-fA-F]{2})?[0-9a-fA-F]{6}(?![0-9a-fA-F])"),  # WPF #AARRGGBB
    "rgba": re.compile(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?(?![0-9a-fA-F])"),  # CSS/VS Code #RRGGBBAA
    "ansi": re.compile(r"[34]8;2;\d{1,3};\d{1,3};\d{1,3}"),  # ANSI truecolor 48;2;r;g;b
    "triplet": re.compile(r"\[\s*\d{1,3},\s*\d{1,3},\s*\d{1,3}\s*\]"),  # JS [r, g, b]
    "css_rgba": re.compile(r"rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}(?:\s*,\s*[^)]+)?\)"),  # CSS rgb/rgba()
    "badge": re.compile(r"(?<=Color=)[0-9a-fA-F]{6}|(?<=-)[0-9a-fA-F]{6}(?=\?style)"),  # shields.io (no '#')
}


def literal_rgb(lit: str, mode: str) -> str:
    """Return the literal's color as lowercase ``#rrggbb``."""
    if mode == "css_rgba":
        r, g, b = [int(x) for x in re.findall(r"\d+", lit)[:3]]
        return f"#{r:02x}{g:02x}{b:02x}"
    if mode in ("ansi", "triplet"):
        r, g, b = [int(x) for x in re.findall(r"\d+", lit[4:] if mode == "ansi" else lit)][-3:]
        return f"#{r:02x}{g:02x}{b:02x}"
    if mode == "badge":
        return "#" + lit.lower()
    return "#" + split_literal(lit, mode)[1].lower()


def format_literal(lit: str, mode: str, hexcolor: str) -> str:
    r, g, b = (int(hexcolor[i : i + 2], 16) for i in (1, 3, 5))
    if mode == "css_rgba":
        inner = lit[lit.find("(") + 1 : -1]
        parts = [p.strip() for p in inner.split(",")]
        return f"rgba({r}, {g}, {b}, {parts[3]})" if len(parts) == 4 else f"rgb({r}, {g}, {b})"
    if mode == "ansi":
        return f"{lit[:5]}{r};{g};{b}"
    if mode == "triplet":
        return f"[{r}, {g}, {b}]"
    if mode == "badge":
        return hexcolor[1:].upper() if lit != lit.lower() else hexcolor[1:]
    pre, rgb, suf = split_literal(lit, mode)
    new = hexcolor[1:].upper() if rgb != rgb.lower() else hexcolor[1:]
    return "#" + pre + new + suf


def split_literal(lit: str, mode: str) -> tuple[str, str, str]:
    """Return (alpha_prefix, rgb, alpha_suffix) hex digit strings (without '#')."""
    d = lit[1:]
    if mode == "argb" and len(d) == 8:
        return d[:2], d[2:], ""
    if mode == "rgba" and len(d) == 8:
        return "", d[:6], d[6:]
    return "", d, ""


def lookup(palette: dict[str, Any], token: str) -> str:
    section, _, name = token.partition(".")
    try:
        return palette[section][name]
    except KeyError:
        raise PaletteError(f"unknown palette token {token!r}") from None


def recolor(text: str, mode: str, spec: str, palette: dict[str, Any]) -> str:
    """Replace the RGB of each color literal (file order) with the spec's token.

    ``=`` keeps the literal verbatim. Alpha bytes and hex letter case are preserved.
    Raises PaletteError if the number of literals differs from the spec.
    """
    tokens = spec.split()
    matches = list(COLOR_PATTERNS[mode].finditer(text))
    if len(matches) != len(tokens):
        raise PaletteError(
            f"color literal count {len(matches)} != spec length {len(tokens)} "
            f"(a color was added/removed: run `python scripts/sync_palette.py --respec <path>`)"
        )
    out, pos = [], 0
    for m, tok in zip(matches, tokens, strict=True):
        out.append(text[pos : m.start()])
        lit = m.group(0)
        if tok == "=":
            out.append(lit)
        else:
            out.append(format_literal(lit, mode, lookup(palette, tok)))
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)


# ---------------------------------------------------------------------------
# Task 3 — pure theme targets
# ---------------------------------------------------------------------------


def load_specs() -> dict[str, list[list[str]]]:
    return json.loads(SPECS_PATH.read_text(encoding="utf-8"))


SPECS = load_specs()


def _spec_renderer(rel: str) -> Callable[[str, dict[str, Any]], str]:
    def render(text: str, p: dict[str, Any]) -> str:
        for mode, spec in load_specs()[rel]:
            text = recolor(text, mode, spec, p)
        return text

    return render


LUA_KEYS = ("base", "surface", "overlay", "muted", "subtle", "text", "love", "gold", "rose", "pine", "foam", "iris")


def render_palette_lua(_text: str, p: dict[str, Any]) -> str:
    rows = []
    for k in LUA_KEYS:
        section = "base" if k in ("surface", "overlay", "muted", "subtle", "text") else "accent"
        value = p["base"]["background"] if k == "base" else p[section][k]
        rows.append(f'  {k} = "{value}",')
    rows.append(f'  diff_add = "{p["diff"]["add"]}",')
    rows.append(f'  diff_delete = "{p["diff"]["delete"]}",')
    rows.append(f'  appearance = "{p.get("appearance", "dark")}",')
    transparent = "false" if p.get("surface_style", "glass") == "solid" else "true"
    rows.append(f"  transparent = {transparent},")
    return (
        "-- GENERATED by scripts/sync_palette.py from dot_config/colors/palette.yaml — do not edit.\n"
        "return {\n" + "\n".join(rows) + "\n}\n"
    )


def render_power_menu_theme(_text: str, p: dict[str, Any]) -> str:
    data = {
        "base": p["base"]["background"],
        "surface": p["base"]["surface"],
        "overlay": p["base"]["overlay"],
        "muted": p["base"]["muted"],
        "subtle": p["base"]["subtle"],
        "text": p["base"]["text"],
        "rose": p["accent"]["rose"],
        "lock": p["accent"]["foam"],
        "sleep": p["accent"]["iris"],
        "reboot": p["accent"]["gold"],
        "shutdown": p["accent"]["love"],
        "exitWm": p["accent"]["rose"],
    }
    return json.dumps(data, indent=2) + "\n"


MICRO_POSTIT = {
    "bg": "#fff49a",
    "surface": "#f3e67c",
    "overlay": "#e6d45c",
    "text": "#181818",
    "subtle": "#4a4a4a",
    "muted": "#6e6850",
    "rose": "#262626",
    "love": "#c42b1c",
    "gold": "#8a5a00",
    "pine": "#116329",
    "foam": "#0969da",
    "iris": "#6e40c9",
}


def _uses_micro_postit(p: dict[str, Any]) -> bool:
    term_bg = p.get("terminal", {}).get("background", "").lower()
    base_bg = p["base"]["background"].lower()
    return bool(term_bg) and term_bg != base_bg


def pick_micro_selection(p: dict[str, Any]) -> tuple[str, str]:
    """Choose a high-contrast ``(fg, bg)`` pair for micro/pad text selection.

    Guarantees WCAG AA+ separation against both the editor background (even under
    62% Acrylic translucency) and selected text, while keeping the blinking cursor
    (``extra.cursor``) and search highlights (``accent.gold``) clearly distinct.
    """
    if _uses_micro_postit(p):
        return "#ffffff", MICRO_POSTIT["foam"]

    bg = p["base"]["background"]
    text = p["base"]["text"]
    cursor = p["extra"]["cursor"]
    acc = p["accent"]
    hl_bg = acc["gold"]

    accent_order = (acc["iris"], acc["foam"], acc["rose"])
    shifts = (0.0, -0.05, 0.05, -0.10, 0.10, -0.16, 0.16, -0.22, 0.22)
    for shift in shifts:
        for base_col in accent_order:
            col = base_col if shift == 0.0 else shift_lightness(base_col, shift)
            fg = max((bg, text), key=lambda c: contrast_ratio(c, col))
            if (
                contrast_ratio(bg, col) >= 4.5
                and contrast_ratio(fg, col) >= 4.5
                and delta_e(cursor, col) >= 24.0
                and delta_e(hl_bg, col) >= 20.0
            ):
                return fg, col

    return bg, text


def render_micro_theme(_text: str, p: dict[str, Any]) -> str:
    """Render Post-it yellow theme for Paper Minimal (custom terminal.background) or terminal-synced theme otherwise."""
    sel_fg, sel_bg = pick_micro_selection(p)
    if _uses_micro_postit(p):
        term = p["terminal"]
        c = {
            **MICRO_POSTIT,
            "bg": term["background"],
            "surface": term["surface"],
            "overlay": term["overlay"],
        }
        bg = c["bg"]
        links = [
            ("default", f"{c['text']},{bg}"),
            ("symbol", f"{c['subtle']},{bg}"),
            ("comment", f"{c['muted']},{bg}"),
            ("identifier", f"{c['foam']},{bg}"),
            ("constant", f"{c['iris']},{bg}"),
            ("constant.string", f"{c['gold']},{bg}"),
            ("constant.string.char", f"{c['gold']},{bg}"),
            ("constant.specialChar", f"{c['rose']},{bg}"),
            ("statement", f"bold {c['rose']},{bg}"),
            ("preproc", f"{c['pine']},{bg}"),
            ("type", f"{c['foam']},{bg}"),
            ("special", f"bold {c['rose']},{bg}"),
            ("underlined", f"underline {c['foam']},{bg}"),
            ("error", f"bold {c['love']},{bg}"),
            ("todo", f"bold {c['gold']},{bg}"),
            ("ignore", f"{c['muted']},{bg}"),
            ("statusline", f"{c['subtle']},{c['surface']}"),
            ("statusline.inactive", f"{c['muted']},{c['surface']}"),
            ("tabbar", f"{c['subtle']},{c['surface']}"),
            ("indent-char", f"{c['overlay']},{bg}"),
            ("line-number", f"{c['muted']},{bg}"),
            ("current-line-number", f"bold {c['text']},{bg}"),
            ("cursor-line", f"{c['text']},{c['surface']}"),
            ("color-column", f",{c['surface']}"),
            ("gutter-error", f"{c['love']},{bg}"),
            ("gutter-warning", f"{c['gold']},{bg}"),
            ("selection", f"{sel_fg},{sel_bg}"),
            ("hlsearch", f"{bg},{c['gold']}"),
            ("divider", f"{c['overlay']},{bg}"),
            ("message", f"{c['text']},{bg}"),
            ("error-message", f"bold {c['love']},{bg}"),
            ("match-brace", f"bold {c['text']},{c['overlay']}"),
            ("diff-added", f"{c['pine']},{bg}"),
            ("diff-modified", f"{c['gold']},{bg}"),
            ("diff-deleted", f"{c['love']},{bg}"),
        ]
        rows = [f'color-link {group} "{value}"' for group, value in links]
        return (
            "# GENERATED by scripts/sync_palette.py (Post-it sticky-note theme for micro/pad) — do not edit.\n"
            f"# osc-override: bg={bg} fg={c['text']} cursor={c['rose']}\n"
            + "\n".join(rows)
            + "\n"
        )

    base = p["base"]
    acc = p["accent"]
    links = [
        ("default", base["text"]),
        ("symbol", base["subtle"]),
        ("comment", base["muted"]),
        ("identifier", acc["foam"]),
        ("constant", acc["iris"]),
        ("constant.string", acc["gold"]),
        ("constant.string.char", acc["gold"]),
        ("constant.specialChar", acc["rose"]),
        ("statement", f"bold {acc['rose']}"),
        ("preproc", acc["pine"]),
        ("type", acc["foam"]),
        ("special", acc["rose"]),
        ("underlined", f"underline {acc['foam']}"),
        ("error", f"bold {acc['love']}"),
        ("todo", f"bold {acc['gold']}"),
        ("ignore", base["muted"]),
        ("statusline", f"{base['subtle']},{base['surface']}"),
        ("statusline.inactive", f"{base['muted']},{base['surface']}"),
        ("tabbar", f"{base['subtle']},{base['surface']}"),
        ("indent-char", base["overlay"]),
        ("line-number", base["muted"]),
        ("current-line-number", acc["rose"]),
        ("cursor-line", f",{base['surface']}"),
        ("color-column", f",{base['surface']}"),
        ("gutter-error", acc["love"]),
        ("gutter-warning", acc["gold"]),
        ("selection", f"{sel_fg},{sel_bg}"),
        ("hlsearch", f"{base['background']},{acc['gold']}"),
        ("divider", base["overlay"]),
        ("message", base["text"]),
        ("error-message", acc["love"]),
        ("match-brace", f"bold {base['text']},{base['overlay']}"),
        ("diff-added", acc["pine"]),
        ("diff-modified", acc["gold"]),
        ("diff-deleted", acc["love"]),
    ]
    rows = [f'color-link {group} "{value}"' for group, value in links]
    return (
        "# GENERATED by scripts/sync_palette.py from dot_config/colors/palette.yaml — do not edit.\n"
        + "\n".join(rows)
        + "\n"
    )


def render_cava_config(_text: str, p: dict[str, Any]) -> str:
    a = p["accent"]
    mono = p.get("chrome_style", "gradient") == "mono"
    c1 = a["rose"] if mono else a["foam"]
    c2 = a["rose"]
    c3 = a["rose"] if mono else a["iris"]
    lines = [
        "# GENERATED by scripts/sync_palette.py from dot_config/colors/palette.yaml — do not edit.",
        "[general]",
        "framerate = 60",
        "autosens = 1",
        "bars = 0",
        "bar_width = 2",
        "bar_spacing = 1",
        "",
        "[smoothing]",
        "monstercat = 1",
        "waves = 0",
        "noise_reduction = 77",
        "",
        "[color]",
        "gradient = 1",
        "gradient_count = 3",
        f"gradient_color_1 = '{c1}'",
        f"gradient_color_2 = '{c2}'",
        f"gradient_color_3 = '{c3}'",
        "",
    ]
    return "\n".join(lines)


def render_yasb_config(text: str, p: dict[str, Any]) -> str:
    a = p["accent"]
    mono = p.get("chrome_style", "gradient") == "mono"
    c1 = a["rose"] if mono else a["foam"]
    c2 = a["rose"]
    c3 = a["rose"] if mono else a["iris"]
    body = "\n".join([
        f'      foreground: "{a["rose"]}"',
        f'      gradient_color_1: "{c1}"',
        f'      gradient_color_2: "{c2}"',
        f'      gradient_color_3: "{c3}"',
    ])
    return replace_fenced(text, "# @palette:start", "# @palette:end", body)


def render_eza_theme(_text: str, p: dict[str, Any]) -> str:
    b, a = p["base"], p["accent"]
    lines = [
        "# GENERATED by scripts/sync_palette.py from dot_config/colors/palette.yaml — do not edit.",
        "colourful: true",
        "",
        "filekinds:",
        f'  normal: {{foreground: "{b["text"]}"}}',
        f'  directory: {{foreground: "{a["foam"]}", is_bold: true}}',
        f'  symlink: {{foreground: "{a["iris"]}"}}',
        f'  pipe: {{foreground: "{b["muted"]}"}}',
        f'  block_device: {{foreground: "{a["gold"]}"}}',
        f'  char_device: {{foreground: "{a["gold"]}"}}',
        f'  socket: {{foreground: "{a["rose"]}"}}',
        f'  special: {{foreground: "{a["iris"]}"}}',
        f'  executable: {{foreground: "{a["pine"]}", is_bold: true}}',
        f'  mount_point: {{foreground: "{a["rose"]}", is_underline: true}}',
        "",
        "perms:",
        f'  user_read: {{foreground: "{b["text"]}"}}',
        f'  user_write: {{foreground: "{a["gold"]}"}}',
        f'  user_execute_file: {{foreground: "{a["pine"]}"}}',
        f'  user_execute_other: {{foreground: "{a["pine"]}"}}',
        f'  group_read: {{foreground: "{b["subtle"]}"}}',
        f'  group_write: {{foreground: "{a["gold"]}"}}',
        f'  group_execute: {{foreground: "{a["pine"]}"}}',
        f'  other_read: {{foreground: "{b["muted"]}"}}',
        f'  other_write: {{foreground: "{a["love"]}"}}',
        f'  other_execute: {{foreground: "{a["pine"]}"}}',
        f'  special_user_file: {{foreground: "{a["iris"]}"}}',
        f'  special_other: {{foreground: "{a["love"]}"}}',
        f'  attribute: {{foreground: "{b["muted"]}"}}',
        "",
        "size:",
        f'  major: {{foreground: "{b["subtle"]}"}}',
        f'  minor: {{foreground: "{a["foam"]}"}}',
        f'  number_byte: {{foreground: "{b["subtle"]}"}}',
        f'  number_kilo: {{foreground: "{b["text"]}"}}',
        f'  number_mega: {{foreground: "{a["foam"]}"}}',
        f'  number_giga: {{foreground: "{a["gold"]}"}}',
        f'  number_huge: {{foreground: "{a["love"]}"}}',
        f'  unit_byte: {{foreground: "{b["muted"]}"}}',
        f'  unit_kilo: {{foreground: "{b["subtle"]}"}}',
        f'  unit_mega: {{foreground: "{a["foam"]}"}}',
        f'  unit_giga: {{foreground: "{a["gold"]}"}}',
        f'  unit_huge: {{foreground: "{a["love"]}"}}',
        "",
        "users:",
        f'  user_you: {{foreground: "{a["rose"]}"}}',
        f'  user_root: {{foreground: "{a["love"]}"}}',
        f'  user_other: {{foreground: "{b["subtle"]}"}}',
        f'  group_yours: {{foreground: "{b["subtle"]}"}}',
        f'  group_other: {{foreground: "{b["muted"]}"}}',
        f'  group_root: {{foreground: "{a["love"]}"}}',
        "",
        "links:",
        f'  normal: {{foreground: "{a["foam"]}"}}',
        f'  multi_link_file: {{foreground: "{a["iris"]}"}}',
        "",
        "git:",
        f'  new: {{foreground: "{a["pine"]}"}}',
        f'  modified: {{foreground: "{a["gold"]}"}}',
        f'  deleted: {{foreground: "{a["love"]}"}}',
        f'  renamed: {{foreground: "{a["foam"]}"}}',
        f'  typechange: {{foreground: "{a["iris"]}"}}',
        f'  ignored: {{foreground: "{b["muted"]}"}}',
        f'  conflicted: {{foreground: "{a["love"]}", is_bold: true}}',
        "",
        "git_repo:",
        f'  branch_main: {{foreground: "{a["rose"]}"}}',
        f'  branch_other: {{foreground: "{a["iris"]}"}}',
        f'  git_clean: {{foreground: "{a["pine"]}"}}',
        f'  git_dirty: {{foreground: "{a["gold"]}"}}',
        "",
        "file_type:",
        f'  image: {{foreground: "{a["iris"]}"}}',
        f'  video: {{foreground: "{a["rose"]}"}}',
        f'  music: {{foreground: "{a["foam"]}"}}',
        f'  lossless: {{foreground: "{a["foam"]}"}}',
        f'  crypto: {{foreground: "{a["gold"]}"}}',
        f'  document: {{foreground: "{b["text"]}"}}',
        f'  compressed: {{foreground: "{a["love"]}"}}',
        f'  temp: {{foreground: "{b["muted"]}"}}',
        f'  compiled: {{foreground: "{b["muted"]}"}}',
        f'  build: {{foreground: "{a["pine"]}"}}',
        f'  source: {{foreground: "{a["rose"]}"}}',
        "",
        f'punctuation: {{foreground: "{b["muted"]}"}}',
        f'date: {{foreground: "{b["subtle"]}"}}',
        f'inode: {{foreground: "{b["muted"]}"}}',
        f'blocks: {{foreground: "{b["muted"]}"}}',
        f'header: {{foreground: "{a["rose"]}", is_underline: true}}',
        f'octal: {{foreground: "{a["foam"]}"}}',
        f'flags: {{foreground: "{a["iris"]}"}}',
        f'symlink_path: {{foreground: "{a["foam"]}"}}',
        f'control_char: {{foreground: "{a["love"]}"}}',
        f'broken_symlink: {{foreground: "{a["love"]}"}}',
        f'broken_path_overlay: {{foreground: "{b["muted"]}"}}',
        "",
    ]
    return "\n".join(lines)


def render_atuin_theme(_text: str, p: dict[str, Any]) -> str:
    b, a = p["base"], p["accent"]
    lines = [
        "# GENERATED by scripts/sync_palette.py from dot_config/colors/palette.yaml — do not edit.",
        "[theme]",
        'name = "palette-sync"',
        "",
        "[colors]",
        f'AlertInfo = "{a["pine"]}"',
        f'AlertWarn = "{a["gold"]}"',
        f'AlertError = "{a["love"]}"',
        f'Annotation = "{b["subtle"]}"',
        f'Base = "{b["text"]}"',
        f'Guidance = "{b["muted"]}"',
        f'Important = "{a["rose"]}"',
        f'Title = "{a["iris"]}"',
        "",
    ]
    return "\n".join(lines)


def render_antigravity_cli_theme(_text: str, p: dict[str, Any]) -> str:
    b, a, d, ex = p["base"], p["accent"], p["diff"], p["extra"]
    data = {
        "name": "Palette Sync",
        "base": "terminal",
        "light": p.get("appearance", "dark") == "light",
        "paintScreen": False,
        "cursor": ex["cursor"],
        "colors": {
            "fg": b["text"],
            "accent": a["rose"],
            "border": b["muted"],
            "userFg": a["rose"],
            "agentFg": a["pine"],
            "addFg": a["pine"],
            "addBg": d["add"],
            "addWordBg": d["add_emph"],
            "removeFg": a["love"],
            "removeBg": d["delete"],
            "removeWordBg": d["delete_emph"],
            "lineNumFg": b["muted"],
            "toolFg": a["gold"],
            "taskFg": a["iris"],
            "errorFg": a["love"],
            "warningFg": a["gold"],
            "linkFg": a["foam"],
            "mutedFg": b["subtle"],
            "dimFg": b["muted"],
            "hoverBg": b["surface"],
            "searchBg": b["overlay"],
            "searchActiveBg": mix(b["overlay"], a["rose"], 0.35),
        },
        "code": {
            "keyword": a["pine"],
            "string": a["gold"],
            "comment": b["muted"],
            "number": a["iris"],
            "type": a["foam"],
            "func": a["rose"],
            "atom": a["iris"],
            "variable": b["text"],
            "builtin": a["rose"],
            "operator": b["subtle"],
            "meta": a["love"],
            "property": a["foam"],
            "tag": a["love"],
        },
    }
    return json.dumps(data, indent=2) + "\n"


ZEN_STARTPAGE_REL = "home/dot_config/zen/startpage/index.html"
ZEN_STARTPAGE_LABEL_RE = re.compile(r'(<span id="palette-label">)([^<]*)(</span>)')
WEZTERM_REL = "home/dot_wezterm.lua"
STARSHIP_REL = "home/dot_config/starship.toml"
GITCONFIG_REL = "home/dot_gitconfig.tmpl"
LAZYGIT_REL = "home/AppData/Local/lazygit/config.yml"
POSTING_REL = "home/dot_local/share/posting/themes/rose-pine-nebula.yaml"
FLOW_XAML_REL = "extras/flow-launcher/Themes/Rose Pine Nebula.xaml"
ZEN_USERJS_REL = "home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/user.js.tmpl"
ZEN_NEBULA_CSS_REL = "home/AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-nebula.css"
VSCODE_CSS_REL = "home/dot_config/vscode/custom.css"
VENCORD_CSS_REL = "home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"
YASB_CSS_REL = "home/dot_config/yasb/styles.css"

STARSHIP_DEFAULT_FORMAT = (
    'format = """\n'
    '[┌\\\\[](bold frame)$username[\\\\]](bold frame)$git_branch$git_status$cmd_duration\n'
    '[└\\\\[](bold frame)$directory[\\\\]](bold frame)$character"""'
)
STARSHIP_MINIMAL_FORMAT = 'format = """$directory$git_branch$git_status$cmd_duration$character"""'
STARSHIP_DEFAULT_CHARACTER = (
    "[character]\n"
    'success_symbol = " [λ](bold pine)"\n'
    'error_symbol = " [λ](bold love)"\n'
    'vimcmd_symbol = " [❮](bold rose)"'
)
STARSHIP_MINIMAL_CHARACTER = (
    "[character]\n"
    'success_symbol = " [$](bold text) "\n'
    'error_symbol = " [$](bold love) "\n'
    'vimcmd_symbol = " [❮](bold rose) "'
)


def _sub_rgba_alpha_in_block(text: str, selector_re: str, prop_re: str, alpha: str) -> str:
    """Replace only the alpha component of an ``rgba(r, g, b, a)`` inside a CSS rule block."""
    block_pat = re.compile(rf"({selector_re}\s*\{{[^}}]*?{prop_re}[^;\n]*?rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)([0-9.]+)(\))", re.S)
    return block_pat.sub(rf"\g<1>{alpha}\g<3>", text, count=1)


def _sub_css_var_rgba_alpha(text: str, var_name: str, alpha: str) -> str:
    pat = re.compile(rf"({re.escape(var_name)}\s*:[^;\n]*?rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)([0-9.]+)(\))")
    return pat.sub(rf"\g<1>{alpha}\g<3>", text, count=1)


def render_zen_startpage(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_STARTPAGE_REL, p)
    _, dark_label, _ = ga._palette_identity(p)
    new_text, count = ZEN_STARTPAGE_LABEL_RE.subn(rf"\g<1>{html.escape(dark_label)}\g<3>", text)
    if count != 1:
        raise PaletteError(
            f"expected exactly one #palette-label span in {ZEN_STARTPAGE_REL}, found {count}"
        )
    appearance = p.get("appearance", "dark")
    surface = p.get("surface_style", "glass")
    new_text = re.sub(
        r'(<meta name="color-scheme" content=")(?:dark|light)(" />)',
        rf"\g<1>{appearance}\g<2>",
        new_text,
        count=1,
    )
    new_text = re.sub(
        r'(<body\s+data-surface=")(?:glass|solid)("\s+data-appearance=")(?:dark|light)(">)',
        rf"\g<1>{surface}\g<2>{appearance}\g<3>",
        new_text,
        count=1,
    )
    return new_text


def render_wezterm(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, WEZTERM_REL, p)
    vis = p.get("visual") or {}
    is_solid = p.get("surface_style", "glass") == "solid"
    opacity = vis.get("wezterm_opacity", 1.0 if is_solid else 0.62)
    opacity_str = f"{opacity:g}" if "." in f"{opacity:g}" else f"{opacity:.1f}"
    backdrop = "Disable" if is_solid else "Acrylic"
    text = re.sub(
        r"(?m)^(config\.window_background_opacity\s*=\s*)[0-9.]+",
        rf"\g<1>{opacity_str}",
        text,
        count=1,
    )
    return re.sub(
        r'(?m)^(config\.win32_system_backdrop\s*=\s*)"[^"]+"',
        rf'\g<1>"{backdrop}"',
        text,
        count=1,
    )


def render_starship(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, STARSHIP_REL, p)
    style = (p.get("visual") or {}).get("prompt_style", "default")
    fmt = STARSHIP_MINIMAL_FORMAT if style == "minimal" else STARSHIP_DEFAULT_FORMAT
    char_block = STARSHIP_MINIMAL_CHARACTER if style == "minimal" else STARSHIP_DEFAULT_CHARACTER
    text = re.sub(r'(?ms)^format = """.*?"""', lambda _m: fmt, text, count=1)
    text = re.sub(
        r'(?ms)^\[character\]\nsuccess_symbol = [^\n]+\nerror_symbol = [^\n]+\nvimcmd_symbol = [^\n]+',
        lambda _m: char_block,
        text,
        count=1,
    )
    return text


def render_gitconfig(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, GITCONFIG_REL, p)
    delta_mode = "light = true" if p.get("appearance", "dark") == "light" else "dark = true"
    return re.sub(r"(?m)^(\t)(?:dark|light) = true$", rf"\g<1>{delta_mode}", text, count=1)


def render_lazygit(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, LAZYGIT_REL, p)
    flag = "--light" if p.get("appearance", "dark") == "light" else "--dark"
    return re.sub(r"\bdelta --(?:dark|light)\b", f"delta {flag}", text, count=1)


def render_posting_theme(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, POSTING_REL, p)
    val = "false" if p.get("appearance", "dark") == "light" else "true"
    return re.sub(r"(?m)^dark:\s*(?:true|false)$", f"dark: {val}", text, count=1)


def render_flow_launcher_xaml(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, FLOW_XAML_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = re.sub(r"(?m)^(\s*IsDark:\s*)(?:True|False)$", rf"\g<1>{'False' if is_light else 'True'}", text, count=1)
    text = re.sub(r"(?m)^(\s*HasBlur:\s*)(?:True|False)$", rf"\g<1>{'False' if is_solid else 'True'}", text, count=1)
    text = re.sub(
        r'(<system:Boolean x:Key="ThemeBlurEnabled">)(?:True|False)(</system:Boolean>)',
        rf"\g<1>{'False' if is_solid else 'True'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(<system:String x:Key="SystemBG">)(?:Dark|Light)(</system:String>)',
        rf"\g<1>{'Light' if is_light else 'Dark'}\g<2>",
        text,
        count=1,
    )
    shell_alpha = "FF" if is_solid else "E0"
    query_alpha = "FF" if is_solid else "B3"
    text = re.sub(r'(<Color x:Key="LightBG">#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}</Color>)', rf"\g<1>{shell_alpha}\g<2>", text, count=1)
    text = re.sub(r'(<Color x:Key="DarkBG">#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}</Color>)', rf"\g<1>{shell_alpha}\g<2>", text, count=1)
    text = re.sub(
        r'(x:Key="WindowBorderStyle"[\s\S]*?<Setter Property="Background" Value="#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}")',
        rf"\g<1>{shell_alpha}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(x:Key="QueryBoxBgStyle"[\s\S]*?<Setter Property="Background" Value="#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}")',
        rf"\g<1>{query_alpha}\g<2>",
        text,
        count=1,
    )
    return text


def render_zen_user_js(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_USERJS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = re.sub(
        r'(user_pref\("layout\.css\.prefers-color-scheme\.content-override",\s*)[01](\);)',
        rf"\g<1>{'1' if is_light else '0'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("zen\.theme\.acrylic-sidebar",\s*)(?:true|false)(\);)',
        rf"\g<1>{'false' if is_solid else 'true'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("nebula\.theme\.force-dark-shadows",\s*)(?:true|false)(\);)',
        rf"\g<1>{'false' if is_light else 'true'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("devtools\.theme",\s*")[^"]+("\);)',
        rf"\g<1>{'light' if is_light else 'dark'}\g<2>",
        text,
        count=1,
    )
    return text


def render_zen_nebula_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_NEBULA_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rpn-shadow-lg", "0.14" if is_light else "0.72")
    text = _sub_css_var_rgba_alpha(text, "--rpn-shadow-md", "0.09" if is_light else "0.62")
    text = _sub_rgba_alpha_in_block(text, r"#navigator-toolbox \.zen-toolbar-background", r"background:", "0.98" if is_solid else "0.80")
    text = _sub_rgba_alpha_in_block(text, r"#urlbar\[open\] #urlbar-background", r"background:", "0.99" if is_solid else "0.92")
    text = _sub_rgba_alpha_in_block(text, r"\.zen-glance-background", r"background:", "0.18" if is_light else "0.56")
    return text


def render_vscode_custom_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, VSCODE_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-glass", "0.98" if is_solid else "0.88")
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-solid", "1" if is_solid else "0.95")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-lg", "0.14" if is_light else "0.72")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-md", "0.09" if is_light else "0.62")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-workbench::after", r"background:", "0.14" if is_light else "0.52")
    text = _sub_rgba_alpha_in_block(text, r"\.quick-input-widget \.quick-input-filter \.monaco-inputbox", r"background-color:", "0.98" if is_solid else "0.7")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-editor \.find-widget \.monaco-inputbox", r"background-color:", "0.98" if is_solid else "0.7")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-editor \.suggest-widget \.suggest-status-bar", r"background-color:", "0.95" if is_solid else "0.55")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-hover \.hover-row\.status-bar", r"background-color:", "0.95" if is_solid else "0.55")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-hover \.hover-contents pre", r"background-color:", "0.96" if is_solid else "0.72")
    return text


def render_vencord_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, VENCORD_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-glass", "0.98" if is_solid else "0.9")
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-solid", "1" if is_solid else "0.96")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-lg", "0.14" if is_light else "0.74")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-md", "0.09" if is_light else "0.62")
    return text


def render_yasb_styles(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, YASB_CSS_REL, p)
    is_solid = p.get("surface_style", "glass") == "solid"
    is_light = p.get("appearance", "dark") == "light"
    pill_bg = "0.98" if is_solid else ("0.88" if is_light else "0.78")
    pill_border = "0.95" if is_solid else ("0.78" if is_light else "0.65")
    ws_border = "0.95" if is_solid else ("0.72" if is_light else "0.55")
    hover_bg = "1" if is_solid else ("0.95" if is_light else "0.88")
    active_bg = "1" if is_solid else ("0.96" if is_light else "0.90")
    text = _sub_rgba_alpha_in_block(text, r"\.widget \.widget-container", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.widget \.widget-container", r"border:", pill_border)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn", r"border:", ws_border)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn:hover", r"background-color:", hover_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn\.active_populated,\s*\.glazewm-workspaces \.ws-btn\.active_empty", r"background-color:", active_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-tiling-direction \.btn", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-tiling-direction \.btn", r"border:", ws_border)
    text = _sub_rgba_alpha_in_block(text, r"\.tooltip", r"background-color:", "0.99" if is_solid else "0.94")
    text = _sub_rgba_alpha_in_block(text, r"\.calendar,\s*\.weather-card", r"background-color:", "0.99" if is_solid else "0.94")
    return text


CUSTOM_SPEC_RENDERERS: dict[str, Callable[[str, dict[str, Any]], str]] = {
    ZEN_STARTPAGE_REL: render_zen_startpage,
    WEZTERM_REL: render_wezterm,
    STARSHIP_REL: render_starship,
    GITCONFIG_REL: render_gitconfig,
    LAZYGIT_REL: render_lazygit,
    POSTING_REL: render_posting_theme,
    FLOW_XAML_REL: render_flow_launcher_xaml,
    ZEN_USERJS_REL: render_zen_user_js,
    ZEN_NEBULA_CSS_REL: render_zen_nebula_css,
    VSCODE_CSS_REL: render_vscode_custom_css,
    VENCORD_CSS_REL: render_vencord_css,
    YASB_CSS_REL: render_yasb_styles,
}


TARGETS.extend(
    Target(rel, CUSTOM_SPEC_RENDERERS.get(rel, _spec_renderer(rel)))
    for rel in SPECS
    if rel not in VIRTUAL_SPEC_KEYS
)
TARGETS.append(Target("home/AppData/Local/nvim/lua/palette.lua", render_palette_lua, create=True))
TARGETS.append(Target("home/dot_glzr/power-menu/theme.json", render_power_menu_theme, create=True))
TARGETS.append(Target("home/dot_config/micro/colorschemes/rose-pine-nebula.micro", render_micro_theme, create=True))
TARGETS.append(Target("home/dot_config/eza/theme.yml", render_eza_theme, create=True))
TARGETS.append(Target("home/dot_config/cava/config", render_cava_config, create=True))
TARGETS.append(Target("home/dot_config/yasb/config.yaml", render_yasb_config))
TARGETS.append(Target("home/dot_atuin/themes/palette-sync.toml", render_atuin_theme, create=True))
TARGETS.append(Target("home/dot_gemini/antigravity-cli/themes/palette-sync.json", render_antigravity_cli_theme, create=True))


# ---------------------------------------------------------------------------
# Task 5 — JSON / JSONC targets
# ---------------------------------------------------------------------------


def _recolor_with_key(text: str, spec_key: str, p: dict[str, Any]) -> str:
    for mode, spec in load_specs()[spec_key]:
        text = recolor(text, mode, spec, p)
    return text


def _ide_token_color_customizations(p: dict[str, Any]) -> dict[str, Any]:
    b, a = p["base"], p["accent"]
    return {
        "comments": b["muted"],
        "strings": a["gold"],
        "keywords": a["pine"],
        "functions": a["rose"],
        "types": a["foam"],
        "numbers": a["iris"],
        "variables": b["text"],
        "textMateRules": [
            {
                "scope": ["comment", "punctuation.definition.comment"],
                "settings": {"foreground": b["muted"], "fontStyle": "italic"},
            },
            {
                "scope": ["keyword", "storage", "storage.type", "storage.modifier"],
                "settings": {"foreground": a["pine"]},
            },
            {
                "scope": ["keyword.operator", "punctuation"],
                "settings": {"foreground": b["subtle"]},
            },
            {
                "scope": ["entity.name.function", "meta.function-call", "support.function"],
                "settings": {"foreground": a["rose"]},
            },
            {
                "scope": ["entity.name.type", "entity.name.class", "support.type", "support.class", "entity.other.inherited-class"],
                "settings": {"foreground": a["foam"]},
            },
            {
                "scope": ["string", "string.quoted", "constant.other.symbol"],
                "settings": {"foreground": a["gold"]},
            },
            {
                "scope": ["constant.numeric", "constant.language", "constant.character", "constant.other"],
                "settings": {"foreground": a["iris"]},
            },
            {
                "scope": ["variable", "variable.other.readwrite"],
                "settings": {"foreground": b["text"]},
            },
            {
                "scope": ["variable.parameter", "variable.other.property", "meta.object-literal.key", "entity.other.attribute-name", "support.type.property-name"],
                "settings": {"foreground": a["foam"]},
            },
            {
                "scope": ["entity.name.tag", "meta.decorator", "invalid"],
                "settings": {"foreground": a["love"]},
            },
            {
                "scope": ["markup.heading", "entity.name.section"],
                "settings": {"foreground": a["rose"], "fontStyle": "bold"},
            },
            {
                "scope": ["markup.inserted"],
                "settings": {"foreground": a["pine"]},
            },
            {
                "scope": ["markup.deleted"],
                "settings": {"foreground": a["love"]},
            },
            {
                "scope": ["markup.changed"],
                "settings": {"foreground": a["gold"]},
            },
        ],
    }


def _ide_semantic_token_customizations(p: dict[str, Any]) -> dict[str, Any]:
    b, a = p["base"], p["accent"]
    return {
        "enabled": True,
        "rules": {
            "comment": b["muted"],
            "keyword": a["pine"],
            "function": a["rose"],
            "method": a["rose"],
            "type": a["foam"],
            "class": a["foam"],
            "interface": a["foam"],
            "enum": a["foam"],
            "property": a["foam"],
            "variable": b["text"],
            "parameter": a["iris"],
            "string": a["gold"],
            "number": a["iris"],
            "operator": b["subtle"],
            "decorator": a["love"],
        },
    }


def _format_indented_json(obj: Any, base_indent: int = 4) -> str:
    pad = " " * base_indent
    return "\n".join(
        line if i == 0 else pad + line
        for i, line in enumerate(json.dumps(obj, indent=4).splitlines())
    )


def render_ide_settings(text: str, p: dict[str, Any]) -> str:
    vis = p.get("visual") or {}
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    color_theme = vis.get("ide_color_theme", "Light Modern" if is_light else "Rosé Pine")
    icon_theme = vis.get("ide_icon_theme", "material-icon-theme")
    glassit_alpha = vis.get("ide_glassit_alpha", 255 if is_solid else 200)
    text = replace_jsonc_value(text, ["workbench.colorTheme"], json.dumps(color_theme, ensure_ascii=False))
    text = replace_jsonc_value(text, ["workbench.iconTheme"], json.dumps(icon_theme, ensure_ascii=False))
    text = replace_jsonc_value(text, ["glassit.alpha"], str(glassit_alpha))
    cc = _recolor_with_key(extract_jsonc_value(text, ["workbench.colorCustomizations"]), "ide.colorCustomizations", p)
    text = replace_jsonc_value(text, ["workbench.colorCustomizations"], cc)
    text = replace_jsonc_value(
        text,
        ["editor.tokenColorCustomizations"],
        _format_indented_json(_ide_token_color_customizations(p)),
    )
    text = replace_jsonc_value(
        text,
        ["editor.semanticTokenColorCustomizations"],
        _format_indented_json(_ide_semantic_token_customizations(p)),
    )
    ws = _recolor_with_key(extract_jsonc_value(text, ["custom-ui-style.webview.stylesheet"]), "ide.webviewStylesheet", p)
    return replace_jsonc_value(text, ["custom-ui-style.webview.stylesheet"], ws)


def _find_windows_terminal_scheme_span(schemes: str) -> tuple[int, int]:
    """Return (start, end) span of the 'Rose Pine Nebula' object inside the schemes JSONC array."""
    i = _skip_ws(schemes, 0)
    if i >= len(schemes) or schemes[i] != "[":
        raise PaletteError("schemes value is not a JSON array in windows-terminal/settings.json")
    i += 1
    while i < len(schemes):
        i = _skip_ws(schemes, i)
        if schemes[i] == "]":
            break
        if schemes[i] == ",":
            i += 1
            continue
        obj_start = i
        obj_end = _skip_value(schemes, obj_start)
        obj_text = schemes[obj_start:obj_end]
        if schemes[obj_start] == "{":
            try:
                name_raw = extract_jsonc_value(obj_text, ["name"])
                if json.loads(name_raw) == "Rose Pine Nebula":
                    return obj_start, obj_end
            except (JsonSpanError, json.JSONDecodeError):
                pass
        i = obj_end
    raise PaletteError("Rose Pine Nebula scheme not found in windows-terminal/settings.json")


def extract_windows_terminal_scheme(text: str) -> str:
    schemes = extract_jsonc_value(text, ["schemes"])
    obj_start, obj_end = _find_windows_terminal_scheme_span(schemes)
    return schemes[obj_start:obj_end]


def render_windows_terminal(text: str, p: dict[str, Any]) -> str:
    vis = p.get("visual") or {}
    is_solid = p.get("surface_style", "glass") == "solid"
    wt_opacity = vis.get("wt_opacity", 100 if is_solid else 70)
    wt_acrylic = vis.get("wt_acrylic", not is_solid)
    text = replace_jsonc_value(text, ["profiles", "defaults", "cursorColor"], json.dumps(p["extra"]["cursor"]))
    text = replace_jsonc_value(text, ["profiles", "defaults", "opacity"], str(wt_opacity))
    text = replace_jsonc_value(text, ["profiles", "defaults", "useAcrylic"], "true" if wt_acrylic else "false")
    schemes = extract_jsonc_value(text, ["schemes"])
    obj_start, obj_end = _find_windows_terminal_scheme_span(schemes)
    new_scheme = _recolor_with_key(schemes[obj_start:obj_end], "windows-terminal.scheme", p)
    new_schemes = schemes[:obj_start] + new_scheme + schemes[obj_end:]
    return replace_jsonc_value(text, ["schemes"], new_schemes)


def render_cmdpal(text: str, p: dict[str, Any]) -> str:
    obj = fmt_argb_obj(p["base"]["surface"])
    formatted = "\n".join(
        line if i == 0 else "  " + line
        for i, line in enumerate(json.dumps(obj, indent=2).splitlines())
    )
    return replace_jsonc_value(text, ["CustomThemeColor"], formatted)


def render_osd_theme(_text: str, p: dict[str, Any]) -> str:
    b, a = p["base"], p["accent"]
    data = {
        "base": b["background"],
        "surface": b["surface"],
        "overlay": b["overlay"],
        "muted": b["muted"],
        "subtle": b["subtle"],
        "text": b["text"],
        "rose": a["rose"],
        "love": a["love"],
        "gold": a["gold"],
        "pine": a["pine"],
        "iris": a["iris"],
        "surfaceStyle": p.get("surface_style", "glass"),
    }
    return json.dumps(data, indent=2) + "\n"


def render_overview_theme(_text: str, p: dict[str, Any]) -> str:
    b, a = p["base"], p["accent"]
    data = {
        "base": b["background"],
        "surface": b["surface"],
        "overlay": b["overlay"],
        "muted": b["muted"],
        "subtle": b["subtle"],
        "text": b["text"],
        "rose": a["rose"],
        "love": a["love"],
        "gold": a["gold"],
        "pine": a["pine"],
        "foam": a["foam"],
        "iris": a["iris"],
        "surfaceStyle": p.get("surface_style", "glass"),
    }
    return json.dumps(data, indent=2) + "\n"


def render_focus_trail(text: str, p: dict[str, Any]) -> str:
    data = json.loads(text)
    data["color"] = p["extra"]["cursor"]
    data["coreColor"] = p["extra"]["cursor"]
    data["outlineColor"] = p["accent"]["rose"]
    data["pulseColor"] = p["accent"]["rose"]
    data["glintColor"] = p["extra"]["cursor"]
    return json.dumps(data, indent=2) + "\n"


def render_window_animations(text: str, p: dict[str, Any]) -> str:
    data = json.loads(text)
    border = data.setdefault("border", {})
    border["activeColors"] = [p["extra"]["border_active_start"], p["extra"]["border_active_end"]]
    old_inactive = str(border.get("inactiveColor", ""))
    alpha = old_inactive[7:9] if len(old_inactive) == 9 and old_inactive.startswith("#") else "88"
    inactive = p["extra"].get("border_inactive", p["base"]["overlay"])
    border["inactiveColor"] = f"{inactive}{alpha}"
    return json.dumps(data, indent=2) + "\n"


def render_agy_powerline(text: str, p: dict[str, Any]) -> str:
    data = json.loads(text)
    data["theme"] = "custom"
    data["customTheme"] = {
        "base": "dark-rose-pine",
        "name": "Palette Sync",
        "description": "Synced from ~/.config/colors/palette.yaml",
        "colors": {
            "text": p["base"]["text"],
            "track": p["base"]["overlay"],
            "model": p["accent"]["iris"],
            "fiveHour": p["accent"]["foam"],
            "weekly": p["accent"]["rose"],
            "thirdParty": p["accent"]["pine"],
            "context": p["accent"]["foam"],
            "git": p["accent"]["pine"],
            "gitDirty": p["accent"]["rose"],
            "meta": p["base"]["subtle"],
            "caution": p["accent"]["gold"],
            "warn": p["accent"]["love"],
        },
    }
    data["gradient"] = f"{p['accent']['iris']}-{p['accent']['foam']}"
    return json.dumps(data, indent=2) + "\n"


def render_vimium(text: str, p: dict[str, Any]) -> str:
    data = json.loads(text)
    data["userDefinedLinkHintCss"] = _recolor_with_key(data["userDefinedLinkHintCss"], "vimium.css", p)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _hex_to_sioyek_rgb(hexcolor: str) -> str:
    r, g, b = (int(hexcolor[i : i + 2], 16) / 255.0 for i in (1, 3, 5))
    return f"{r:.3f} {g:.3f} {b:.3f}"


def render_flameshot_ini(text: str, p: dict[str, Any]) -> str:
    user_colors = ", ".join(
        [
            p["accent"]["love"],
            p["accent"]["gold"],
            p["accent"]["rose"],
            p["accent"]["pine"],
            p["accent"]["foam"],
            p["accent"]["iris"],
            p["base"]["text"],
            p["base"]["background"],
        ]
    )
    replacements = {
        "uiColor": p["accent"]["rose"],
        "contrastUiColor": p["base"]["surface"],
        "drawColor": p["accent"]["love"],
        "userColors": user_colors,
    }
    for key, val in replacements.items():
        text = re.sub(rf"(?m)^{key}=.*$", f"{key}={val}", text)
    return text


def render_mpv_conf(text: str, p: dict[str, Any]) -> str:
    surf = p["base"]["surface"][1:]
    body = "\n".join(
        [
            f"background-color='{p['base']['background']}'",
            f"osd-color='{p['base']['text']}'",
            f"osd-border-color='{p['base']['background']}'",
            f"osd-back-color='#CC{surf}'",
            f"sub-color='{p['base']['text']}'",
            f"sub-border-color='{p['base']['background']}'",
        ]
    )
    return replace_fenced(text, "@palette:start", "@palette:end", body)


def render_sioyek_prefs(text: str, p: dict[str, Any]) -> str:
    bg = _hex_to_sioyek_rgb(p["base"]["background"])
    surface = _hex_to_sioyek_rgb(p["base"]["surface"])
    overlay = _hex_to_sioyek_rgb(p["base"]["overlay"])
    fg = _hex_to_sioyek_rgb(p["base"]["text"])
    gold = _hex_to_sioyek_rgb(p["accent"]["gold"])
    foam = _hex_to_sioyek_rgb(p["accent"]["foam"])
    iris = _hex_to_sioyek_rgb(p["accent"]["iris"])
    rose = _hex_to_sioyek_rgb(p["accent"]["rose"])
    body = "\n".join(
        [
            f"background_color {bg}",
            f"dark_mode_background_color {bg}",
            f"custom_background_color {bg}",
            f"custom_text_color {fg}",
            f"status_bar_color {surface}",
            f"status_bar_text_color {fg}",
            f"page_separator_color {overlay}",
            f"text_highlight_color {gold}",
            f"search_highlight_color {foam}",
            f"link_highlight_color {iris}",
            f"synctex_highlight_color {rose}",
            f"visual_mark_color {overlay} 0.35",
        ]
    )
    return replace_fenced(text, "@palette:start", "@palette:end", body)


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
                "theme": "TintedGlass",
                "backgroundTranslucentEffect": "none" if is_solid else "acrylicblur",
                "backgroundTranslucentEffectRegion": "",
            },
            "dwords": {
                "explorerFrameContainerHeight": 87,
            },
            "styleConstants": [
                f"CommonBgBrush={common_bg_brush}",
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


TARGETS.append(Target("home/.chezmoitemplates/ide-shared-settings.json.tmpl", render_ide_settings))
TARGETS.extend([
    Target("extras/windows-terminal/settings.json", render_windows_terminal),
    Target("extras/powertoys/CmdPal/settings.json", render_cmdpal),
    Target("home/dot_glzr/focus-trail/config.json", render_focus_trail),
    Target("home/dot_glzr/osd/theme.json", render_osd_theme, create=True),
    Target("home/dot_glzr/workspace-overview/theme.json", render_overview_theme, create=True),
    Target("home/dot_glzr/window-animations/config.json", render_window_animations),
    Target("home/dot_agy-powerline/statusline.config.json", render_agy_powerline),
    Target("home/dot_config/zen/vimium-options.json", render_vimium),
    Target("home/AppData/Roaming/flameshot/flameshot.ini.tmpl", render_flameshot_ini),
    Target("extras/mpv/mpv.conf", render_mpv_conf),
    Target("extras/sioyek/prefs_user.config", render_sioyek_prefs),
    Target("extras/windows-themes/windows-theme.json", render_windows_theme_json, create=True),
    Target("extras/windows-themes/Custom.theme", render_windows_custom_theme),
    Target("extras/windhawk/windhawk-theme.json", render_windhawk_theme_json, create=True),
    Target("extras/nilesoft-shell/imports/theme.nss", render_nilesoft_theme_nss, create=True),
])


# ---------------------------------------------------------------------------
# Generated visual assets (13 SVGs + offline Fastfetch half-block fallback)
# ---------------------------------------------------------------------------

def _svg_hero_renderer(mode: str) -> Callable[[str, dict[str, Any]], str]:
    return lambda _text, p: ga.render_hero(mode, p)


def _svg_layer_renderer(layer: dict[str, Any], mode: str) -> Callable[[str, dict[str, Any]], str]:
    return lambda _text, p: ga.render_layer_card(layer, mode, p)


def _svg_palette_renderer(mode: str) -> Callable[[str, dict[str, Any]], str]:
    return lambda _text, p: ga.render_palette_card(mode, p)


def _render_ghost_halfblock_for_root(root: Path, current: str, p: dict[str, Any]) -> str:
    png_path = root / "home" / "dot_config" / "fastfetch" / "images" / "ghost.png"
    if not png_path.is_file():
        print(f"WARN     home/dot_config/fastfetch/ghost-halfblock.txt: {png_path} not found; skipping", file=sys.stderr)
        return current
    try:
        import generate_fastfetch_ghost as gf
    except ImportError as exc:
        print(f"WARN     home/dot_config/fastfetch/ghost-halfblock.txt: Pillow unavailable ({exc}); skipping", file=sys.stderr)
        return current
    return gf.render_halfblock_from_png(png_path, p)


def render_ghost_halfblock(current: str, p: dict[str, Any]) -> str:
    return _render_ghost_halfblock_for_root(REPO_ROOT, current, p)


for _mode in ("dark", "light"):
    TARGETS.append(Target(f"assets/hero-{_mode}.svg", _svg_hero_renderer(_mode), create=True))
    for _layer in ga.LAYERS:
        TARGETS.append(
            Target(f"assets/layers/{_layer['slug']}-{_mode}.svg", _svg_layer_renderer(_layer, _mode), create=True)
        )
    TARGETS.append(Target(f"assets/palette-{_mode}.svg", _svg_palette_renderer(_mode), create=True))
TARGETS.append(Target(".github/assets/social-preview.svg", lambda _t, p: ga.render_social_preview(p), create=True))
TARGETS.append(
    Target(
        "home/dot_config/fastfetch/ghost-halfblock.txt",
        render_ghost_halfblock,
        create=True,
        render_root=_render_ghost_halfblock_for_root,
    )
)
