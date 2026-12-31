#!/usr/bin/env python3
"""Compatibility entry point for scripts/media/publish_media.py."""

if __package__:
    from .media.publish_media import REPO_ROOT, main, publish_media
else:
    from media.publish_media import REPO_ROOT, main, publish_media

__all__ = ["REPO_ROOT", "main", "publish_media"]


if __name__ == "__main__":
    raise SystemExit(main())
