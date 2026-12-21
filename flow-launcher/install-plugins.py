#!/usr/bin/env python3
"""Install official Flow Launcher C# plugins and deploy local custom plugins."""

from __future__ import annotations

import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

OFFICIAL_PLUGINS = [
    {
        "dir": "Colors-3.0.0",
        "id": "9B36CE6181FC47FBB597AA2C29CD9B0A",
        "name": "Colors",
        "url": "https://github.com/Flow-Launcher/Flow.Launcher.Plugin.Color/releases/download/v3.0.0/Color-3.0.0.zip",
    },
    {
        "dir": "Audio Device Selector-1.0.3",
        "id": "C04175CF5284406DAA9E30A85EC7DA76",
        "name": "Audio Device Selector",
        "url": "https://github.com/attilakapostyak/Flow.Launcher.Plugin.AudioDeviceSelector/releases/download/v1.0.3/Flow.Launcher.Plugin.AudioDeviceSelector.zip",
    },
    {
        "dir": "Search Unicode - Emoji-1.0.4",
        "id": "BB55C11CB9FB4AAF81B670D9FF0BFBEE",
        "name": "Search Unicode – Emoji",
        "url": "https://github.com/blueset/flow-search-unicode/releases/download/v1.0.4/SearchUnicode.Emoji.zip",
    },
    {
        "dir": "Unit converter-2.0.6",
        "id": "D87F82F1-5A19-46CC-B5CC-50430B2F77AB",
        "name": "Unit converter",
        "url": "https://github.com/gissehel/BarLauncher-UnitConverter/releases/download/v2.0.6/BarLauncher.UnitConverter.Flow.Launcher-2.0.6.zip",
    },
]


def extract_plugin_zip(zip_bytes: bytes, dest: Path) -> str:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        plugin_jsons = [m for m in zf.namelist() if m.endswith("plugin.json")]
        if not plugin_jsons:
            raise ValueError("plugin.json not found in archive")
        prefix = plugin_jsons[0][: -len("plugin.json")]
        dest.mkdir(parents=True, exist_ok=True)
        for info in zf.infolist():
            if not info.filename.startswith(prefix):
                continue
            rel = info.filename[len(prefix) :].lstrip("/")
            if not rel:
                continue
            target = (dest / rel).resolve()
            if not str(target).startswith(str(dest.resolve())):
                raise ValueError(f"unsafe zip member: {rel}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))
    meta = json.loads((dest / "plugin.json").read_text(encoding="utf-8-sig"))
    return str(meta.get("Name", dest.name))


def main() -> int:
    home = Path.home()
    repo_plugins = Path(__file__).resolve().parent / "Plugins"
    dst_plugins = home / "scoop" / "persist" / "flow-launcher" / "UserData" / "Plugins"
    dst_plugins.mkdir(parents=True, exist_ok=True)

    # 1. Deploy local custom plugins (e.g. KeybindCheatsheet)
    if repo_plugins.is_dir():
        for src_dir in sorted(repo_plugins.iterdir()):
            if not src_dir.is_dir() or not (src_dir / "plugin.json").is_file():
                continue
            dst_dir = dst_plugins / src_dir.name
            shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
            print(f"DEPLOYED {src_dir.name} -> {dst_dir}")

    # 2. Install official C# plugins if missing
    if "--local-only" in sys.argv:
        return 0

    for item in OFFICIAL_PLUGINS:
        dest = dst_plugins / item["dir"]
        if (dest / "plugin.json").is_file():
            print(f"SKIP     {item['name']} (already installed)")
            continue
        req = urllib.request.Request(item["url"], headers={"User-Agent": "dotfiles-flow-setup/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        installed_name = extract_plugin_zip(data, dest)
        print(f"INSTALL  {installed_name} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
