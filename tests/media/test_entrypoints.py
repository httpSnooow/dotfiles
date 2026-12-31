"""CLI compatibility for scripts moved to scripts/media/."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


@pytest.mark.parametrize(
    ("script", "options", "expected"),
    [
        ("capture-showcase.ps1", ["-Shot", "editor", "-Format", "png"], "DRY-RUN CAPTURE: editor ->"),
        ("record-showcase.ps1", ["-Preset", "free", "-Format", "webm"], "DRY-RUN RECORD: preset=free format=webm"),
    ],
)
def test_legacy_showcase_forwards_named_options_and_switches(script, options, expected):
    result = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS / script), "-DryRun", *options],
        cwd=SCRIPTS,
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert expected in result.stdout


@pytest.mark.parametrize("script", ["generate_showcase_audio.py", "publish_media.py"])
def test_python_cli_help_matches_legacy_entrypoint(script):
    def help_text(path):
        return subprocess.run(
            [sys.executable, str(path), "--help"],
            cwd=SCRIPTS,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout

    assert help_text(SCRIPTS / "media" / script) == help_text(SCRIPTS / script)


def test_publish_media_resolves_sources_from_repo_root():
    import publish_media
    from media import publish_media as publisher

    assert publisher.REPO_ROOT == SCRIPTS.parent
    assert publish_media.publish_media is publisher.publish_media


def test_legacy_audio_exports():
    import generate_showcase_audio as legacy
    from media import generate_showcase_audio as audio

    assert legacy.CHORDS is audio.CHORDS
    assert legacy.SAMPLE_RATE == audio.SAMPLE_RATE
    assert legacy.synthesize_showcase_wav is audio.synthesize_showcase_wav
