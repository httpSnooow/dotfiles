"""Hermetic tests for scripts/record-showcase.ps1 (AST syntax & dry-run presets/formats)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "record-showcase.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def test_record_showcase_parses_cleanly():
    assert SCRIPT.is_file()
    escaped = str(SCRIPT).replace("'", "''")
    cmd = (
        "$e = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{escaped}', [ref]$null, [ref]$e); "
        "if ($e.Count -gt 0) { $e | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    res = subprocess.run([PWSH, "-NoProfile", "-Command", cmd], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr + res.stdout


def test_record_showcase_dry_run_presets_and_formats():
    # Automated demo choreography (MP4)
    res_demo = subprocess.run(
        [
            PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
            "-Preset", "demo", "-AutoStage", "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_demo.returncode == 0, res_demo.stderr + res_demo.stdout
    out = res_demo.stdout
    assert "DRY-RUN RECORD: preset=demo format=mp4 fps=30" in out
    assert "DRY-RUN AUTOSTAGE:" in out
    assert "workspace-overview (Alt+W)" in out
    assert "-f gdigrab" in out
    assert "-movflags +faststart" in out

    # Palette-reel preset with 2-pass GIF encoder
    res_gif = subprocess.run(
        [
            PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
            "-Preset", "palette-reel", "-AutoStage", "-Format", "gif", "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_gif.returncode == 0, res_gif.stderr + res_gif.stdout
    assert "format=gif fps=15" in res_gif.stdout
    assert "palettegen=stats_mode=diff" in res_gif.stdout
    assert "dawn light" in res_gif.stdout

    # Free preset with VP9 WebM encoder
    res_webm = subprocess.run(
        [
            PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
            "-Preset", "free", "-Format", "webm", "-DurationSeconds", "12", "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_webm.returncode == 0, res_webm.stderr + res_webm.stdout
    assert "format=webm fps=30 duration=12s" in res_webm.stdout
    assert "libvpx-vp9" in res_webm.stdout
