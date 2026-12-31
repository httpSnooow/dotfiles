#!/usr/bin/env python3
"""Generate a pleasant, wide-spectrum lo-fi ambient WAV loop for showcase Cava captures.

Uses only the Python standard library (math, struct, wave). Excites bass, mid, and
treble frequency bands dynamically so both terminal `cava` and YASB `CavaWidget`
display smooth, lively spectrum bars without harsh noise.
"""

from __future__ import annotations

import argparse
import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44100

# Four warm lo-fi maj7/min9 chord voicings (Hz) spanning bass -> high shimmer
CHORDS: list[tuple[float, ...]] = [
    (65.41, 130.81, 196.00, 246.94, 329.63, 493.88, 659.25, 987.77, 1567.98),  # Cmaj9
    (55.00, 110.00, 164.81, 220.00, 261.63, 392.00, 523.25, 783.99, 1318.51),  # Am9
    (69.30, 138.59, 220.00, 261.63, 329.63, 440.00, 659.25, 1046.50, 1760.00), # Fmaj7#11-ish
    (73.42, 146.83, 220.00, 293.66, 349.23, 523.25, 698.46, 1174.66, 1975.53), # Dm9
]


def synthesize_showcase_wav(out_path: Path, duration_s: float = 12.0, volume: float = 0.28) -> Path:
    """Synthesize a seamless looping wide-spectrum ambient track into out_path."""
    total_samples = max(1, int(SAMPLE_RATE * duration_s))
    chord_len = duration_s / len(CHORDS)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    frames = bytearray()
    two_pi = 2.0 * math.pi

    for i in range(total_samples):
        t = i / SAMPLE_RATE
        chord_idx = min(len(CHORDS) - 1, int(t / chord_len))
        local_t = t - chord_idx * chord_len
        chord = CHORDS[chord_idx]

        # Smooth crossfade envelope per chord (avoids clicks)
        fade = 1.0
        if local_t < 0.08:
            fade = local_t / 0.08
        elif local_t > chord_len - 0.08:
            fade = max(0.0, (chord_len - local_t) / 0.08)

        # Gentle 120 BPM lo-fi pulse for bass bars (2 beats/sec)
        beat_phase = (t * 2.0) % 1.0
        kick_env = math.exp(-beat_phase * 7.5)
        kick_freq = 48.0 + 42.0 * math.exp(-beat_phase * 22.0)
        sample = 0.34 * kick_env * math.sin(two_pi * kick_freq * beat_phase)

        # Warm chord harmonics with per-band LFO motion so every Cava bar breathes
        for band_idx, freq in enumerate(chord):
            lfo = 0.55 + 0.45 * math.sin(two_pi * (0.35 + band_idx * 0.19) * t + band_idx * 0.9)
            weight = 0.15 / (1.0 + 0.22 * band_idx)
            sample += weight * lfo * math.sin(two_pi * freq * t)

        # Soft melodic shimmer pluck on off-beats to animate upper-mid/treble bars
        arp_step = int(t * 4.0) % len(chord)
        arp_phase = (t * 4.0) % 1.0
        arp_env = math.exp(-arp_phase * 5.0)
        arp_freq = chord[max(2, arp_step)] * 2.0
        sample += 0.12 * arp_env * math.sin(two_pi * arp_freq * t)

        # Soft-clip & apply global fade-in/out on the overall loop
        loop_fade = 1.0
        if t < 0.05:
            loop_fade = t / 0.05
        elif t > duration_s - 0.05:
            loop_fade = max(0.0, (duration_s - t) / 0.05)

        val = math.tanh(sample * 1.15) * volume * fade * loop_fade
        pcm = max(-32767, min(32767, int(val * 32767)))
        frames += struct.pack("<hh", pcm, pcm)

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))

    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ambient WAV audio for Cava showcase captures.")
    parser.add_argument("--out", required=True, help="Destination .wav path")
    parser.add_argument("--duration", type=float, default=12.0, help="Loop duration in seconds (default: 12)")
    parser.add_argument("--volume", type=float, default=0.28, help="Output volume 0..1 (default: 0.28)")
    args = parser.parse_args()
    out = synthesize_showcase_wav(Path(args.out), duration_s=args.duration, volume=args.volume)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
