#!/usr/bin/env python3
"""Publish local showcase WebP screenshots from assets/screenshots/ to the orphan `media` branch.

Keeps `main` lean (no multi-MB binary churn in the primary clone) while serving
README showcase media directly from `raw.githubusercontent.com/<user>/dotfiles/media/screenshots/...`.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def publish_media(repo_root: pathlib.Path, *, push: bool = False) -> str:
    shots = sorted((repo_root / "assets" / "screenshots").glob("*.webp"))
    if not shots:
        raise RuntimeError("No .webp files found under assets/screenshots/. Run `just screenshots` first.")

    with tempfile.TemporaryDirectory(prefix="dotfiles-media-") as td:
        idx = pathlib.Path(td) / "media.index"
        env = os.environ.copy()
        env["GIT_INDEX_FILE"] = str(idx)
        for shot in shots:
            blob = subprocess.check_output(
                ["git", "-C", str(repo_root), "hash-object", "-w", str(shot)],
                text=True,
            ).strip()
            subprocess.check_call(
                [
                    "git",
                    "-C",
                    str(repo_root),
                    "update-index",
                    "--add",
                    "--cacheinfo",
                    f"100644,{blob},screenshots/{shot.name}",
                ],
                env=env,
            )
        tree = subprocess.check_output(["git", "-C", str(repo_root), "write-tree"], env=env, text=True).strip()
        commit = subprocess.check_output(
            [
                "git",
                "-C",
                str(repo_root),
                "commit-tree",
                tree,
                "-m",
                "chore(media): publish showcase WebP screenshots & animated demo",
            ],
            text=True,
        ).strip()
        subprocess.check_call(["git", "-C", str(repo_root), "update-ref", "refs/heads/media", commit])

    if push:
        subprocess.check_call(["git", "-C", str(repo_root), "push", "--force-with-lease", "origin", "media"])
    return commit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish assets/screenshots/*.webp to orphan `media` branch.")
    parser.add_argument("--push", action="store_true", help="Push updated `media` branch to origin.")
    args = parser.parse_args(argv)
    try:
        sha = publish_media(REPO_ROOT, push=args.push)
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Updated orphan branch `media` -> {sha}" + (" (pushed to origin)" if args.push else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
