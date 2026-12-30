"""Core types, IO, JSONC helpers, and spec-driven recoloring for palette_targets."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from palette_lib import PaletteError


class JsonSpanError(PaletteError):
    """Key path not found in JSON/JSONC text."""


@dataclass
class Target:
    rel: str
    render: Callable[[str, dict[str, Any]], str]
    create: bool = False  # generated file that may not exist yet
    render_root: Callable[[Path, str, dict[str, Any]], str] | None = None


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SPECS_PATH = Path(__file__).resolve().parent.parent / "palette_specs.json"
VIRTUAL_SPEC_KEYS = frozenset({
    "ide.colorCustomizations",
    "ide.webviewStylesheet",
    "windows-terminal.scheme",
    "vimium.css",
})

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



def _recolor_with_key(text: str, spec_key: str, p: dict[str, Any]) -> str:
    for mode, spec in load_specs()[spec_key]:
        text = recolor(text, mode, spec, p)
    return text
