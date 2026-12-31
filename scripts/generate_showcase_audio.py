#!/usr/bin/env python3
"""Compatibility entry point for scripts/media/generate_showcase_audio.py."""

if __package__:
    from .media.generate_showcase_audio import CHORDS, SAMPLE_RATE, main, synthesize_showcase_wav
else:
    from media.generate_showcase_audio import CHORDS, SAMPLE_RATE, main, synthesize_showcase_wav

__all__ = ["CHORDS", "SAMPLE_RATE", "main", "synthesize_showcase_wav"]


if __name__ == "__main__":
    raise SystemExit(main())
