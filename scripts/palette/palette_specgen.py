#!/usr/bin/env python3
"""Maintain scripts/palette_specs.json (ordered palette token per color literal).

    python scripts/palette_specgen.py add <rel> <mode>[,<mode>...]   # (re)create a spec from the file's current colors
    python scripts/palette_specgen.py respec <rel>                   # regenerate keeping the existing modes

Each color literal (file order) is reverse-mapped to the palette token that holds that exact
RGB; ``=`` marks a color that is not in the palette (kept verbatim). Modes: hex6, argb, rgba,
ansi, triplet, badge. After a color is added/removed in a target, run ``respec`` and then sync.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402

PRIORITY = ("base", "accent", "ansi", "terminal", "derived", "diff", "chrome", "extra", "dawn")


def reverse_map(p: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for sec in PRIORITY:
        for name, value in p[sec].items():
            out.setdefault(value, f"{sec}.{name}")
    return out


def spec_for(text: str, mode: str, p: dict) -> tuple[str, list[str]]:
    rev = reverse_map(p)
    toks, unknown = [], []
    for m in pt.COLOR_PATTERNS[mode].finditer(text):
        rgb = pt.literal_rgb(m.group(0), mode)
        tok = rev.get(rgb)
        if tok is None:
            toks.append("=")
            unknown.append(rgb)
        else:
            toks.append(tok)
    return " ".join(toks), unknown


def _write_spec_text(spec_key: str, text: str, modes: list[str], p: dict) -> dict[str, list[str]]:
    specs = json.loads(pt.SPECS_PATH.read_text(encoding="utf-8")) if pt.SPECS_PATH.exists() else {}
    entry, report = [], {}
    for mode in modes:
        spec, unknown = spec_for(text, mode, p)
        entry.append([mode, spec])
        report[mode] = sorted(set(unknown))
    specs[spec_key] = entry
    pt.SPECS_PATH.write_text(
        json.dumps(specs, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return report


def write_spec(root: Path, rel: str, modes: list[str], p: dict) -> dict[str, list[str]]:
    text, _, _ = pt.read_text_preserve(root / rel)
    return _write_spec_text(rel, text, modes, p)


IDE_SHARED_REL = "home/.chezmoitemplates/ide-shared-settings.json.tmpl"
IDE_SETTINGS_RELS = frozenset(
    {IDE_SHARED_REL, *(f"home/AppData/Roaming/{ide}/User/settings.json.tmpl" for ide in ("Code", "Antigravity IDE", "Cursor"))}
)


def respec_target(root: Path, rel: str, p: dict) -> dict[str, dict[str, list[str]]]:
    """Regenerate specs for either a direct file target or a virtual-backed JSON/JSONC target."""
    specs = json.loads(pt.SPECS_PATH.read_text(encoding="utf-8"))
    if rel in IDE_SETTINGS_RELS:
        src_rel = IDE_SHARED_REL if (root / IDE_SHARED_REL).is_file() else rel
        text, _, _ = pt.read_text_preserve(root / src_rel)
        cc_text = pt.extract_jsonc_value(text, ["workbench.colorCustomizations"])
        ws_text = pt.extract_jsonc_value(text, ["custom-ui-style.webview.stylesheet"])
        return {
            "ide.colorCustomizations": _write_spec_text(
                "ide.colorCustomizations",
                cc_text,
                [m for m, _ in specs["ide.colorCustomizations"]],
                p,
            ),
            "ide.webviewStylesheet": _write_spec_text(
                "ide.webviewStylesheet",
                ws_text,
                [m for m, _ in specs["ide.webviewStylesheet"]],
                p,
            ),
        }
    if rel == "extras/windows-terminal/settings.json":
        text, _, _ = pt.read_text_preserve(root / rel)
        scheme_text = pt.extract_windows_terminal_scheme(text)
        return {
            "windows-terminal.scheme": _write_spec_text(
                "windows-terminal.scheme",
                scheme_text,
                [m for m, _ in specs["windows-terminal.scheme"]],
                p,
            )
        }
    if rel == "home/dot_config/zen/vimium-options.json":
        text, _, _ = pt.read_text_preserve(root / rel)
        css_text = json.loads(text)["userDefinedLinkHintCss"]
        return {
            "vimium.css": _write_spec_text(
                "vimium.css",
                css_text,
                [m for m, _ in specs["vimium.css"]],
                p,
            )
        }
    if rel in specs and rel not in pt.VIRTUAL_SPEC_KEYS:
        modes = [m for m, _ in specs[rel]]
        return {rel: write_spec(root, rel, modes, p)}
    raise KeyError(rel)


def main():
    action, rel = sys.argv[1], sys.argv[2]
    root = Path(__file__).resolve().parents[2]
    palette = pl.load_palette(root / "home/dot_config/colors/palette.yaml")
    if action == "add":
        modes = sys.argv[3].split(",")
        print(rel, write_spec(root, rel, modes, palette))
    else:
        print(rel, respec_target(root, rel, palette))


if __name__ == "__main__":
    main()
