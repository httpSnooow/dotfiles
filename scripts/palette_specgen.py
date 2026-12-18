#!/usr/bin/env python3
"""Dev tool: print the ordered token spec for a file's color literals.

    python scripts/palette_specgen.py <rel-path> <mode>      mode: hex6 | argb | rgba

Each color literal (in file order) is reverse-mapped to the palette token holding that
exact RGB today ("=" when it is not a palette color and must be kept verbatim).
"""

from __future__ import annotations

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
        rgb = pt.split_literal(m.group(0), mode)[1].lower()
        tok = rev.get("#" + rgb)
        if tok is None:
            toks.append("=")
            unknown.append("#" + rgb)
        else:
            toks.append(tok)
    return " ".join(toks), unknown


if __name__ == "__main__":
    rel, mode = sys.argv[1], sys.argv[2]
    root = Path(__file__).resolve().parent.parent
    text, _, _ = pt.read_text_preserve(root / rel)
    spec, unknown = spec_for(text, mode, pl.load_palette())
    print(spec)
    if unknown:
        print("# kept verbatim:", sorted(set(unknown)), file=sys.stderr)
