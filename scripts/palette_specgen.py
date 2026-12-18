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

sys.path.insert(0, str(Path(__file__).resolve().parent))

import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402

PRIORITY = ("base", "accent", "derived", "diff", "chrome", "extra", "dawn")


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


def write_spec(root: Path, rel: str, modes: list[str], p: dict) -> dict[str, list[str]]:
    text, _, _ = pt.read_text_preserve(root / rel)
    specs = json.loads(pt.SPECS_PATH.read_text(encoding="utf-8")) if pt.SPECS_PATH.exists() else {}
    entry, report = [], {}
    for mode in modes:
        spec, unknown = spec_for(text, mode, p)
        entry.append([mode, spec])
        report[mode] = sorted(set(unknown))
    specs[rel] = entry
    pt.SPECS_PATH.write_text(json.dumps(specs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    action, rel = sys.argv[1], sys.argv[2]
    root = Path(__file__).resolve().parent.parent
    palette = pl.load_palette(root / "dot_config/colors/palette.yaml")
    if action == "add":
        modes = sys.argv[3].split(",")
    else:
        modes = [m for m, _ in json.loads(pt.SPECS_PATH.read_text(encoding="utf-8"))[rel]]
    print(rel, write_spec(root, rel, modes, palette))
