"""Targets and patch primitives for sync_palette.py.

``TARGETS`` is the registry iterated by the CLI. Each task appends its own targets.
Renderers receive the current file text (LF-normalized, BOM stripped) and the
resolved palette, and return the new text. BOM / EOL are re-applied on write.
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable

import generate_assets as ga
from palette_lib import PaletteError, fmt_argb_obj, mix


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
        return "#{:02x}{:02x}{:02x}".format(r, g, b)
    if mode in ("ansi", "triplet"):
        r, g, b = [int(x) for x in re.findall(r"\d+", lit[4:] if mode == "ansi" else lit)][-3:]
        return "#{:02x}{:02x}{:02x}".format(r, g, b)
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
    for m, tok in zip(matches, tokens):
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


def render_micro_theme(_text: str, p: dict[str, Any]) -> str:
    base = p["base"]
    acc = p["accent"]
    links = [
        ("default", base["text"]),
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
        ("selection", f"{base['text']},{base['overlay']}"),
        ("hlsearch", f"{base['background']},{acc['gold']}"),
        ("divider", base["overlay"]),
        ("message", base["text"]),
        ("error-message", acc["love"]),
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


def render_antigravity_cli_theme(_text: str, p: dict[str, Any]) -> str:
    b, a, d, ex = p["base"], p["accent"], p["diff"], p["extra"]
    data = {
        "name": "Palette Sync",
        "base": "terminal",
        "light": False,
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


def render_zen_startpage(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_STARTPAGE_REL, p)
    _, dark_label, _ = ga._palette_identity(p)
    new_text, count = ZEN_STARTPAGE_LABEL_RE.subn(rf"\g<1>{html.escape(dark_label)}\g<3>", text)
    if count != 1:
        raise PaletteError(
            f"expected exactly one #palette-label span in {ZEN_STARTPAGE_REL}, found {count}"
        )
    return new_text


TARGETS.extend(
    Target(rel, render_zen_startpage if rel == ZEN_STARTPAGE_REL else _spec_renderer(rel))
    for rel in SPECS
    if rel not in VIRTUAL_SPEC_KEYS
)
TARGETS.append(Target("home/AppData/Local/nvim/lua/palette.lua", render_palette_lua, create=True))
TARGETS.append(Target("home/dot_glzr/power-menu/theme.json", render_power_menu_theme, create=True))
TARGETS.append(Target("home/dot_config/micro/colorschemes/rose-pine-nebula.micro", render_micro_theme, create=True))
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
    text = replace_jsonc_value(text, ["profiles", "defaults", "cursorColor"], json.dumps(p["extra"]["cursor"]))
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


for _ide in ("Code", "Antigravity IDE", "Cursor"):
    TARGETS.append(Target(f"home/AppData/Roaming/{_ide}/User/settings.json.tmpl", render_ide_settings))
TARGETS.extend([
    Target("extras/windows-terminal/settings.json", render_windows_terminal),
    Target("extras/powertoys/CmdPal/settings.json", render_cmdpal),
    Target("home/dot_glzr/focus-trail/config.json", render_focus_trail),
    Target("home/dot_glzr/window-animations/config.json", render_window_animations),
    Target("home/dot_agy-powerline/statusline.config.json", render_agy_powerline),
    Target("home/dot_config/zen/vimium-options.json", render_vimium),
    Target("home/AppData/Roaming/flameshot/flameshot.ini.tmpl", render_flameshot_ini),
    Target("extras/mpv/mpv.conf", render_mpv_conf),
    Target("extras/sioyek/prefs_user.config", render_sioyek_prefs),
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
