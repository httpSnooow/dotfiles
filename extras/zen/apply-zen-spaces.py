"""Safely seed Zen Browser Spaces (Dev, Work, Study, Personal) sharing default logins.

All 4 Spaces use the default container (containerTabId: 0) so existing cookies
and logged-in sessions work seamlessly across Spaces. Isolated containers from
containers.json remain available on demand per tab or Space.

Run while Zen Browser is closed (so zen-sessions.jsonlz4 is not locked/overwritten):
    python zen/apply-zen-spaces.py
    python zen/apply-zen-spaces.py --dry-run
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
from typing import Any

MOZLZ4_MAGIC = b"mozLz40\0"

def _discover_default_profile() -> pathlib.Path:
    profiles_root = (
        pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home() / "AppData" / "Roaming"))
        / "zen"
        / "Profiles"
    )
    if profiles_root.is_dir():
        candidates = sorted(
            p for p in profiles_root.iterdir() if p.is_dir() and ".Default" in p.name
        )
        if candidates:
            return candidates[0]
        any_dirs = sorted(p for p in profiles_root.iterdir() if p.is_dir())
        if any_dirs:
            return any_dirs[0]
    return profiles_root / "default"


DEFAULT_PROFILE = _discover_default_profile()

SMOKED_THEME: dict[str, Any] = {
    "type": "gradient",
    "gradientColors": [
        {
            "c": [0, 0, 0],
            "isCustom": False,
            "algorithm": "",
            "isPrimary": True,
            "lightness": 50,
            "position": {"x": 180, "y": 180},
            "type": "explicit-black-white",
        }
    ],
    "opacity": 0.9,
    "texture": 0,
    "textureType": "grain",
}

TARGET_SPACES: list[dict[str, Any]] = [
    {
        "uuid": "{8b103cb8-ccbc-413e-8e5d-0c3a5ab8d2f5}",
        "name": "Dev",
        "containerTabId": 0,
    },
    {
        "uuid": "{f4d1a002-7c9e-4b3a-9c2d-000000000002}",
        "name": "Work",
        "containerTabId": 0,
    },
    {
        "uuid": "{f4d1a003-7c9e-4b3a-9c2d-000000000003}",
        "name": "Study",
        "containerTabId": 0,
    },
    {
        "uuid": "{f4d1a004-7c9e-4b3a-9c2d-000000000004}",
        "name": "Personal",
        "containerTabId": 0,
    },
]

DEFAULT_EXTERNAL_ROUTE = "most-recent-space"

# Native Zen URL bar search shortcuts (loaded as UserSearchEngine via search.json.mozlz4)
# Triggered directly in Ctrl+T / floating URL bar: e.g. "yt lofi", "tw gaules", "gh nestjs", "lc two sum"
_GITHUB_USER = os.environ.get("DOTFILES_GITHUB_USER", "httpSnooow")

CUSTOM_SEARCH_ENGINES: list[tuple[str, str, str]] = [
    ("gh", "GitHub", "https://github.com/search?q={searchTerms}"),
    ("ghs", "My GitHub Repos", f"https://github.com/{_GITHUB_USER}?tab=repositories&q={{searchTerms}}"),
    ("ghr", "GitHub Repo", "https://github.com/{searchTerms}"),
    ("lc", "LeetCode", "https://leetcode.com/problemset/?search={searchTerms}"),
    ("cf", "Codeforces", "https://codeforces.com/problemset?tags={searchTerms}"),
    ("kt", "Kotlin Docs", "https://kotlinlang.org/docs/home.html?q={searchTerms}"),
    ("sb", "Spring Boot Docs", "https://docs.spring.io/spring-boot/index.html?q={searchTerms}"),
    ("pg", "PostgreSQL Docs", "https://www.postgresql.org/search/?q={searchTerms}"),
    ("n4j", "Neo4j Docs", "https://neo4j.com/docs/search/?q={searchTerms}"),
    ("cve", "NVD CVE", "https://nvd.nist.gov/vuln/search/results?query={searchTerms}"),
    ("htb", "Hack The Box", "https://app.hackthebox.com/machines?search={searchTerms}"),
    ("dd", "DevDocs", "https://devdocs.io/#q={searchTerms}"),
    ("mdn", "MDN Web Docs", "https://developer.mozilla.org/en-US/search?q={searchTerms}"),
    ("npm", "npm", "https://www.npmjs.com/search?q={searchTerms}"),
    ("sc", "Scoop", "https://scoop.sh/#/apps?q={searchTerms}"),
    ("yt", "YouTube", "https://www.youtube.com/results?search_query={searchTerms}"),
    ("tw", "Twitch", "https://www.twitch.tv/{searchTerms}"),
    ("r", "Reddit", "https://www.reddit.com/search/?q={searchTerms}"),
    ("tr", "Google Translate", "https://translate.google.com/?sl=auto&tl=pt&text={searchTerms}"),
]


def lz4_block_decompress(src: bytes, expected_size: int) -> bytes:
    """Decompress a raw LZ4 block (stdlib-only)."""
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]
        i += 1
        lit_len = token >> 4
        if lit_len == 15:
            while True:
                b = src[i]
                i += 1
                lit_len += b
                if b != 255:
                    break
        out.extend(src[i : i + lit_len])
        i += lit_len
        if i >= n:
            break
        offset = src[i] | (src[i + 1] << 8)
        i += 2
        match_len = (token & 0x0F) + 4
        if match_len == 19:
            while True:
                b = src[i]
                i += 1
                match_len += b
                if b != 255:
                    break
        start = len(out) - offset
        for j in range(match_len):
            out.append(out[start + j])
    if len(out) != expected_size:
        raise ValueError(f"LZ4 size mismatch: decoded {len(out)} != expected {expected_size}")
    return bytes(out)


def lz4_block_compress_literals(data: bytes) -> bytes:
    """Encode bytes as a spec-compliant literal-only LZ4 block (stdlib-only)."""
    n = len(data)
    out = bytearray()
    if n < 15:
        out.append(n << 4)
    else:
        out.append(0xF0)
        rem = n - 15
        while rem >= 255:
            out.append(255)
            rem -= 255
        out.append(rem)
    out.extend(data)
    return bytes(out)


def read_mozlz4(path: pathlib.Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if not raw.startswith(MOZLZ4_MAGIC):
        raise ValueError(f"Not a valid mozLz40 file: {path}")
    expected_size = struct.unpack("<I", raw[8:12])[0]
    payload = lz4_block_decompress(raw[12:], expected_size)
    return json.loads(payload.decode("utf-8"))


def write_mozlz4(path: pathlib.Path, data: dict[str, Any]) -> None:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = lz4_block_compress_literals(payload)
    header = MOZLZ4_MAGIC + struct.pack("<I", len(payload))
    path.write_bytes(header + compressed)


def is_zen_running() -> bool:
    if sys.platform != "win32":
        return False
    proc = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq zen.exe", "/NH"],
        capture_output=True,
        text=True,
        check=False,
    )
    return "zen.exe" in proc.stdout.lower()


def merge_spaces(session: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Idempotently align Zen spaces (Dev / Work / Study / Personal) on default container 0."""
    updated = json.loads(json.dumps(session))
    existing: list[dict[str, Any]] = updated.get("spaces", [])
    changes: list[str] = []

    # Preserve existing first generic "Space" UUID by upgrading it in-place to "Dev"
    if len(existing) == 1 and existing[0].get("name") == "Space":
        first_uuid = existing[0]["uuid"]
        existing[0]["name"] = "Dev"
        existing[0]["containerTabId"] = 0
        existing[0]["theme"] = json.loads(json.dumps(SMOKED_THEME))
        changes.append(f"Upgraded default Space ({first_uuid}) -> Dev (default container)")

    by_name = {s.get("name", "").lower(): s for s in existing}

    for spec in TARGET_SPACES:
        cid = spec["containerTabId"]
        name_key = spec["name"].lower()
        if name_key in by_name:
            target = by_name[name_key]
            if target.get("containerTabId", 0) != cid:
                target["containerTabId"] = cid
                changes.append(f"Updated Space '{target.get('name')}' -> default container ({cid})")
            continue
        new_space = {
            "uuid": spec["uuid"],
            "name": spec["name"],
            "theme": json.loads(json.dumps(SMOKED_THEME)),
            "containerTabId": cid,
            "hasCollapsedPinnedTabs": False,
        }
        existing.append(new_space)
        changes.append(f"Added Space '{spec['name']}' (default container)")

    updated["spaces"] = existing
    return updated, changes


def merge_search_engines(search_data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Idempotently add native URL bar search shortcuts (UserSearchEngine) to search.json.mozlz4."""
    updated = json.loads(json.dumps(search_data))
    engines: list[dict[str, Any]] = updated.get("engines", [])
    changes: list[str] = []

    # Add convenient 'g' alias to built-in Google engine if unset
    for eng in engines:
        if eng.get("id") == "google":
            meta = eng.setdefault("_metaData", {})
            if not meta.get("alias"):
                meta["alias"] = "g"
                changes.append("Bound built-in Google engine alias -> 'g'")
            break

    by_id = {e.get("id"): e for e in engines if e.get("id")}
    by_alias = {
        (e.get("_metaData") or {}).get("alias"): e
        for e in engines
        if (e.get("_metaData") or {}).get("alias")
    }

    for alias, name, template in CUSTOM_SEARCH_ENGINES:
        engine_id = f"rpn-{alias}"
        expected_entry = {
            "id": engine_id,
            "_name": name,
            "_loadPath": "[user]",
            "_metaData": {"alias": alias},
            "_urls": [{"params": [], "rels": [], "template": template}],
            "_definedAliases": [],
        }

        existing = by_id.get(engine_id) or by_alias.get(alias)
        if existing is not None:
            if existing != expected_entry and existing.get("_loadPath") == "[user]":
                existing.clear()
                existing.update(expected_entry)
                changes.append(f"Updated URL bar shortcut '{alias}' -> {name}")
            continue

        engines.append(expected_entry)
        changes.append(f"Added URL bar shortcut '{alias}' -> {name}")

    updated["engines"] = engines
    return updated, changes


def merge_space_routing(
    routing_data: dict[str, Any] | None,
    default_external: str = DEFAULT_EXTERNAL_ROUTE,
) -> tuple[dict[str, Any], list[str]]:
    """Idempotently configure Zen Space Routing so external links open in an existing window."""
    base = routing_data if isinstance(routing_data, dict) else {}
    updated = json.loads(json.dumps(base))
    changes: list[str] = []

    if not isinstance(updated.get("routes"), list):
        updated["routes"] = []
        if routing_data is not None:
            changes.append("Initialized Space Routing routes list")

    current_default = updated.get("defaultRouteExternal")
    if current_default != default_external:
        updated["defaultRouteExternal"] = default_external
        prev_label = current_default if isinstance(current_default, str) else "little-window (default)"
        changes.append(f"Set defaultRouteExternal: {prev_label} -> {default_external}")

    return updated, changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed Zen Browser Spaces (default logins), native URL bar shortcuts, and external link routing"
    )
    parser.add_argument("--profile", type=pathlib.Path, default=DEFAULT_PROFILE)
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files")
    parser.add_argument(
        "--routing-only",
        action="store_true",
        help="Only update zen-space-routing.jsonlz4 (safe even while Zen is running; takes effect on next restart)",
    )
    args = parser.parse_args(argv)

    session_file = args.profile / "zen-sessions.jsonlz4"
    search_file = args.profile / "search.json.mozlz4"
    routing_file = args.profile / "zen-space-routing.jsonlz4"

    if not args.routing_only:
        if not session_file.exists():
            print(f"[ERROR] Session file not found: {session_file}", file=sys.stderr)
            return 1

        if not args.dry_run and is_zen_running():
            print("[BLOCKED] Zen Browser is running. Close Zen completely before running this script.", file=sys.stderr)
            return 2
    elif not args.profile.exists():
        print(f"[ERROR] Profile directory not found: {args.profile}", file=sys.stderr)
        return 1

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = args.profile / "zen-sessions-backup"

    # 1. Spaces
    space_changes: list[str] = []
    merged_spaces: dict[str, Any] | None = None
    if not args.routing_only:
        session = read_mozlz4(session_file)
        merged_spaces, space_changes = merge_spaces(session)

    # 2. Native URL Bar Search Shortcuts
    search_changes: list[str] = []
    merged_search: dict[str, Any] | None = None
    if not args.routing_only and search_file.exists():
        search_data = read_mozlz4(search_file)
        merged_search, search_changes = merge_search_engines(search_data)

    # 3. Space Routing (open external links in most recent space instead of Little Zen)
    existing_routing = read_mozlz4(routing_file) if routing_file.exists() else None
    merged_routing, routing_changes = merge_space_routing(existing_routing)

    all_changes = space_changes + search_changes + routing_changes
    if not all_changes:
        print("[OK] Zen Spaces, URL bar search shortcuts, and Space Routing are already up to date.")
        return 0

    for line in all_changes:
        print(f"  - {line}")

    if args.dry_run:
        print("[DRY-RUN] No files written.")
        return 0

    backup_dir.mkdir(parents=True, exist_ok=True)

    if space_changes and merged_spaces is not None:
        space_backup = backup_dir / f"zen-sessions.pre-spaces.{ts}.jsonlz4"
        shutil.copy2(session_file, space_backup)
        write_mozlz4(session_file, merged_spaces)
        verified_spaces = read_mozlz4(session_file)
        names = [s.get("name") for s in verified_spaces.get("spaces", [])]
        print(f"[OK] Saved {len(names)} Spaces ({', '.join(names)}). Backup: {space_backup}")

    if search_changes and merged_search is not None:
        search_backup = backup_dir / f"search.pre-shortcuts.{ts}.jsonlz4"
        shutil.copy2(search_file, search_backup)
        write_mozlz4(search_file, merged_search)
        verified_search = read_mozlz4(search_file)
        print(f"[OK] Saved {len(verified_search.get('engines', []))} search engines. Backup: {search_backup}")

    if routing_changes:
        if routing_file.exists():
            routing_backup = backup_dir / f"zen-space-routing.pre-routing.{ts}.jsonlz4"
            shutil.copy2(routing_file, routing_backup)
        write_mozlz4(routing_file, merged_routing)
        verified_routing = read_mozlz4(routing_file)
        print(f"[OK] Saved Space Routing (defaultRouteExternal={verified_routing.get('defaultRouteExternal')}).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
