#!/usr/bin/env python3
"""Sync every managed config from dot_config/colors/palette.yaml or runtime overlay.

Repo-baseline commands (modify tracked repo files explicitly):
    python scripts/sync_palette.py                          # sync repo from palette.yaml
    python scripts/sync_palette.py --check                  # exit 1 if any repo target drifted
    python scripts/sync_palette.py --diff                   # show unified diff, write nothing
    python scripts/sync_palette.py --diff --auto-derived    # preview full auto derivation
    python scripts/sync_palette.py --use coastal-meadow     # update repo baseline to preset

Out-of-git runtime commands (never modify tracked repo files):
    python scripts/sync_palette.py --status                 # print active local preset stem
    python scripts/sync_palette.py --list-presets           # list presets (* = active local/repo)
    python scripts/sync_palette.py --set everforest-dark --apply-runtime
    python scripts/sync_palette.py --apply-runtime [--files-only] [--only-if-override]
    python scripts/sync_palette.py --filter-non-local-drift [PATH ...]
    python scripts/sync_palette.py --filter-palette-drift [PATH ...]
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import palette_lib as pl  # noqa: E402
import palette_runtime as pr  # noqa: E402
import palette_targets as pt  # noqa: E402

PRESET_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _presets_dir(root: Path) -> Path:
    return pr.presets_dir(root)


def list_presets(root: Path) -> list[Path]:
    return pr.list_presets(root)


def resolve_preset_path(root: Path, name: str) -> Path:
    return pr.resolve_preset_path(root, name)


def main(argv: list[str] | None = None, targets: list[pt.Target] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--home", type=Path, default=None, help="override $HOME for runtime deployments and local state")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="apply changes to repo baseline (default)")
    mode.add_argument("--check", action="store_true", help="exit 1 if any repo target is out of sync")
    mode.add_argument("--diff", action="store_true", help="print diff against repo baseline, write nothing")
    mode.add_argument("--status", action="store_true", help="print active local preset stem and exit")
    mode.add_argument(
        "--filter-non-local-drift",
        nargs="*",
        metavar="PATH",
        help="print only $HOME-relative paths whose drift is NOT purely local palette/corner overlay",
    )
    mode.add_argument(
        "--filter-palette-drift",
        nargs="*",
        metavar="PATH",
        help="print local conflicts only for managed files written by a palette switch",
    )
    mode.add_argument(
        "--classify-status",
        action="store_true",
        help="read `chezmoi status` lines from stdin and output JSON {conflicts, pending}",
    )
    mode.add_argument(
        "--prepare-switch",
        metavar="PRESET",
        help="fast single-process pre-flight drift check + accent/wallpaper metadata JSON",
    )
    ap.add_argument("--overrides", type=Path, default=None, help="optional wallpapers.local.json path for --prepare-switch")
    ap.add_argument("--skip-drift", action="store_true", help="skip local drift check in --prepare-switch")
    ap.add_argument("--auto-derived", action="store_true", help="preview with derived_mode=auto (only with --diff)")
    ap.add_argument("--respec", metavar="REL", help="regenerate the color spec of a target after a color was added/removed")
    ap.add_argument("--list-presets", action="store_true", help="list available presets under home/dot_config/colors/palettes/")
    ap.add_argument("--use", metavar="PRESET", help="activate preset in repo baseline (home/dot_config/colors/palette.yaml)")
    ap.add_argument("--set", dest="set_preset", metavar="PRESET", help="set out-of-git active preset in ~/.config/colors/palette.local.json")
    ap.add_argument("--variant", choices=pl.APPEARANCES, default=None, help="runtime appearance variant ('dark' or synthesized 'light' from preset dawn tokens)")
    ap.add_argument("--toggle-variant", action="store_true", help="toggle active runtime variant between dark and light")
    ap.add_argument("--apply-runtime", action="store_true", help="render and deploy active preset directly to runtime paths (never edits repo)")
    ap.add_argument("--files-only", action="store_true", help="with --apply-runtime: write runtime files only, skip cache rebuilds")
    ap.add_argument("--only-if-override", action="store_true", help="with --apply-runtime: no-op when no local override differs from repo baseline")
    args = ap.parse_args(argv)

    root: Path = args.root
    home_override: Path | None = args.home
    palette_path = root / "home" / "dot_config" / "colors" / "palette.yaml"

    if args.status:
        try:
            _, stem = pr.resolve_active_preset_path(root, home_override)
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"overlay error: {exc}", file=sys.stderr)
            return 1
        print(stem or "custom")
        return 0

    palette_only = args.filter_palette_drift is not None
    raw_paths = args.filter_palette_drift if palette_only else args.filter_non_local_drift
    if raw_paths is not None:
        if not raw_paths and not sys.stdin.isatty():
            raw_paths = [line.strip() for line in sys.stdin if line.strip()]
        try:
            filtered = pr.filter_non_local_drift(
                root, home_override or Path.home(), raw_paths, palette_only=palette_only
            )
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        for p in filtered:
            print(p)
        return 0

    if args.classify_status:
        raw_lines = [line.lstrip("\ufeff").rstrip("\r\n") for line in sys.stdin if line.lstrip("\ufeff").rstrip("\r\n")]
        try:
            classified = pr.classify_chezmoi_status(root, home_override or Path.home(), raw_lines)
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(classified, ensure_ascii=True))
        return 0

    if args.prepare_switch:
        try:
            info = pr.prepare_switch(
                root,
                home_override or Path.home(),
                args.prepare_switch,
                variant=args.variant,
                local_overrides_path=args.overrides,
                check_drift=not args.skip_drift,
            )
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(info, ensure_ascii=True))
        return 0

    if args.list_presets:
        presets = list_presets(root)
        active_stem: str | None = None
        active_core = None
        try:
            local_stem = pr.load_local_preset(home_override)
            if local_stem is not None:
                pr.resolve_preset_path(root, local_stem)
                active_stem = local_stem.lower()
            else:
                active_p = pl.load_palette(palette_path)
                active_core = (active_p["base"], active_p["accent"])
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        except OSError:
            pass
        for preset in presets:
            marker = " "
            if active_stem is not None:
                if preset.stem.lower() == active_stem:
                    marker = "*"
            elif active_core is not None:
                try:
                    p = pl.load_palette(preset)
                    if active_core == (p["base"], p["accent"]):
                        marker = "*"
                except (OSError, pl.PaletteError):
                    pass
            print(f"{marker} {preset.stem}")
        return 0

    if args.set_preset or args.apply_runtime or args.variant or args.toggle_variant:
        try:
            target_variant = args.variant
            if args.toggle_variant:
                cur_variant = pr.load_local_variant(home_override)
                target_variant = "light" if cur_variant != "light" else "dark"
            if args.apply_runtime:
                return pr.apply_runtime(
                    root,
                    args.set_preset,
                    variant=target_variant,
                    home_dir=home_override,
                    files_only=args.files_only,
                    write_state=bool(args.set_preset or target_variant),
                    only_if_override=args.only_if_override,
                    targets=targets,
                )
            # --set / --variant / --toggle-variant without --apply-runtime: validate and update palette.local.json only
            if args.set_preset:
                preset_path = resolve_preset_path(root, args.set_preset)
                active_stem = preset_path.stem
            else:
                preset_path, active_stem = pr.resolve_active_preset_path(root, home_override)
                active_stem = active_stem or preset_path.stem
            eff_variant = target_variant or pr.load_local_variant(home_override)
            pl.load_palette(preset_path, variant=eff_variant)
            pr.write_local_preset(active_stem, home_override, variant=eff_variant)
            suffix = f" ({eff_variant})" if eff_variant == "light" else ""
            print(f"OK: palette={active_stem}{suffix}")
            return 0
        except pl.PaletteError as exc:
            print(f"palette error: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"overlay error: {exc}", file=sys.stderr)
            return 1

    if args.respec:
        import palette_specgen as sg

        palette = pl.load_palette(palette_path)
        try:
            report = sg.respec_target(root, args.respec, palette)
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

    writing = not (args.check or args.diff)
    source_palette_path = palette_path
    try:
        if args.use:
            preset_path = resolve_preset_path(root, args.use)
            # Validate preset before touching palette.yaml
            pl.load_palette(preset_path, mode="auto" if args.auto_derived else None)
            if writing:
                preset_text, eol, bom = pt.read_text_preserve(preset_path)
                pt.write_text_preserve(palette_path, preset_text, eol, bom)
                print(f"PRESET   {preset_path.stem} -> home/dot_config/colors/palette.yaml")
            else:
                source_palette_path = preset_path
        if writing:
            pl.write_metadata(palette_path)
        palette = pl.load_palette(source_palette_path, mode="auto" if args.auto_derived else None)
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
