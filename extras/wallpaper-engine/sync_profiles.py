#!/usr/bin/env python3
"""Merge managed Wallpaper Engine profiles into config.json safely (stdlib only).

Resolves relative image filenames from ``profiles.json`` against ``--wallpapers-dir``
(default ``~/Pictures/wallpapers``) using forward slashes (Wallpaper Engine convention).
Preserves all unrelated user profiles and all other Wallpaper Engine settings untouched.

Exit codes:
    0 — already up to date (with --check) or successfully synced
    1 — error
    2 — drift detected (only with --check)
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


def _resolve_file_path(raw: str, wallpapers_dir: Path) -> str:
    s = raw.strip()
    if not s:
        return s
    p = Path(s)
    if p.is_absolute():
        return str(p).replace("\\", "/")
    return str(wallpapers_dir / s).replace("\\", "/")


def _find_user_section(root: dict[str, Any], preferred_user: str | None) -> str:
    if preferred_user and isinstance(root.get(preferred_user), dict):
        return preferred_user
    if preferred_user:
        for k, v in root.items():
            if k.lower() == preferred_user.lower() and isinstance(v, dict):
                return k
    for k, v in root.items():
        if isinstance(v, dict) and isinstance(v.get("general"), dict) and "profiles" in v["general"]:
            return k
    for k, v in root.items():
        if isinstance(v, dict) and isinstance(v.get("general"), dict):
            return k
    target = preferred_user or os.environ.get("USERNAME") or "user"
    root[target] = {"general": {"profiles": []}}
    return target


def merge_profiles(
    we_config: dict[str, Any],
    manifest: dict[str, Any],
    wallpapers_dir: Path,
    preferred_user: str | None = None,
) -> tuple[dict[str, Any], bool, list[str]]:
    """Return ``(updated_config, changed, touched_profile_names)``."""
    out = copy.deepcopy(we_config)
    user_key = _find_user_section(out, preferred_user)
    general = out.setdefault(user_key, {}).setdefault("general", {})
    profiles = general.get("profiles")
    if not isinstance(profiles, list):
        profiles = []
        general["profiles"] = profiles

    index_by_name: dict[str, int] = {}
    for idx, entry in enumerate(profiles):
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            index_by_name[entry["name"].lower()] = idx

    changed = False
    touched: list[str] = []

    for spec in manifest.get("profiles", []):
        name = str(spec["name"]).strip()
        layout = int(spec.get("layout", 2))
        sel_in = spec.get("selectedwallpapers", {})
        sel_out: dict[str, Any] = {}
        for mon_key, mon_val in sel_in.items():
            mon_copy = copy.deepcopy(mon_val) if isinstance(mon_val, dict) else {}
            if isinstance(mon_copy.get("file"), str):
                mon_copy["file"] = _resolve_file_path(mon_copy["file"], wallpapers_dir)
            sel_out[mon_key] = mon_copy

        key = name.lower()
        if key in index_by_name:
            existing = profiles[index_by_name[key]]
            new_entry = copy.deepcopy(existing)
            new_entry["name"] = name
            new_entry["layout"] = layout
            new_entry.setdefault("profile", {})
            new_entry["selectedwallpapers"] = sel_out
            if new_entry != existing:
                profiles[index_by_name[key]] = new_entry
                changed = True
                touched.append(name)
        else:
            profiles.append(
                {
                    "layout": layout,
                    "name": name,
                    "profile": copy.deepcopy(spec.get("profile", {})),
                    "selectedwallpapers": sel_out,
                }
            )
            index_by_name[key] = len(profiles) - 1
            changed = True
            touched.append(name)

    return out, changed, touched


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--wallpapers-dir", type=Path, required=True)
    ap.add_argument("--user", default=os.environ.get("USERNAME"))
    ap.add_argument("--check", action="store_true", help="exit 2 if changes are needed, 0 if up to date")
    args = ap.parse_args(argv)

    if not args.manifest.is_file():
        print(f"Manifest not found: {args.manifest}", file=sys.stderr)
        return 1
    if not args.config.is_file():
        print(f"Wallpaper Engine config not found: {args.config}", file=sys.stderr)
        return 1

    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    we_config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    updated, changed, touched = merge_profiles(we_config, manifest, args.wallpapers_dir, args.user)

    if args.check:
        if changed:
            print("DRIFT: " + ", ".join(touched))
            return 2
        print("UP_TO_DATE")
        return 0

    if not changed:
        print("UP_TO_DATE")
        return 0

    backup = args.config.with_suffix(".json.bak")
    shutil.copy2(args.config, backup)
    serialized = json.dumps(updated, indent=4, ensure_ascii=False) + "\n"
    tmp = args.config.with_suffix(".json.tmp")
    tmp.write_text(serialized, encoding="utf-8", newline="\n")
    tmp.replace(args.config)
    print("SYNCED: " + ", ".join(touched))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
