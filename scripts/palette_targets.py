"""Targets and patch primitives for sync_palette.py.

``TARGETS`` is the registry iterated by the CLI. Each task appends its own targets.
Renderers receive the current file text (LF-normalized, BOM stripped) and the
resolved palette, and return the new text. BOM / EOL are re-applied on write.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from palette_lib import PaletteError


class JsonSpanError(PaletteError):
    """Key path not found in JSON/JSONC text."""


@dataclass
class Target:
    rel: str
    render: Callable[[str, dict[str, Any]], str]
    create: bool = False  # generated file that may not exist yet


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
