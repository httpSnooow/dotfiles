#!/usr/bin/env python3
"""Sync every managed config from dot_config/colors/palette.yaml.

    python scripts/sync_palette.py            # write (default)
    python scripts/sync_palette.py --check    # exit 1 if any target drifted
    python scripts/sync_palette.py --diff     # show unified diff, write nothing
    python scripts/sync_palette.py --diff --auto-derived   # preview full auto derivation
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import palette_lib as pl  # noqa: E402
import palette_targets as pt  # noqa: E402


def main(argv: list[str] | None = None, targets: list[pt.Target] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="apply changes (default)")
    mode.add_argument("--check", action="store_true", help="exit 1 if any target is out of sync")
    mode.add_argument("--diff", action="store_true", help="print diff, write nothing")
    ap.add_argument("--auto-derived", action="store_true", help="preview with derived_mode=auto (only with --diff)")
    ap.add_argument("--respec", metavar="REL", help="regenerate the color spec of a target after a color was added/removed")
    args = ap.parse_args(argv)

    if args.respec:
        import palette_specgen as sg

        palette = pl.load_palette(args.root / "dot_config" / "colors" / "palette.yaml")
        try:
            report = sg.respec_target(args.root, args.respec, palette)
        except KeyError:
            print(f"error: unknown spec target {args.respec!r}", file=sys.stderr)
            return 1
        except (OSError, pl.PaletteError, ValueError) as exc:
            print(f"error: respec failed for {args.respec!r}: {exc}", file=sys.stderr)
            return 1
        print(args.respec, report)
        return 0

    if args.auto_derived and not args.diff:
        print("error: --auto-derived is only valid together with --diff", file=sys.stderr)
        return 2

    root: Path = args.root
    palette_path = root / "dot_config" / "colors" / "palette.yaml"
    writing = not (args.check or args.diff)
    try:
        if writing:
            pl.write_metadata(palette_path)
        palette = pl.load_palette(palette_path, mode="auto" if args.auto_derived else None)
    except pl.PaletteError as exc:
        print(f"palette error: {exc}", file=sys.stderr)
        return 1

    drifted: list[str] = []
    errors = 0
    for target in pt.TARGETS if targets is None else targets:
        path = root / target.rel
        if path.exists():
            current, eol, bom = pt.read_text_preserve(path)
        elif target.create:
            current, eol, bom = "", "\n", False
        else:
            print(f"MISSING  {target.rel}")
            errors += 1
            continue
        try:
            new = target.render_root(root, current, palette) if target.render_root else target.render(current, palette)
        except pl.PaletteError as exc:
            print(f"ERROR    {target.rel}: {exc}")
            errors += 1
            continue
        if new == current:
            continue
        drifted.append(target.rel)
        if args.diff:
            sys.stdout.writelines(
                difflib.unified_diff(
                    current.splitlines(True), new.splitlines(True), f"a/{target.rel}", f"b/{target.rel}"
                )
            )
        elif args.check:
            print(f"DRIFT    {target.rel}")
        else:
            pt.write_text_preserve(path, new, eol, bom)
            print(f"UPDATED  {target.rel}")

    if args.check:
        return 1 if (drifted or errors) else 0
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
