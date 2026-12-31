"""Hermetic tests for scripts/media/capture-showcase.ps1 (syntax, guided & -AutoStage dry-run)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "media" / "capture-showcase.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def test_capture_showcase_parses_cleanly():
    assert SCRIPT.is_file()
    escaped = str(SCRIPT).replace("'", "''")
    cmd = (
        "$e = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{escaped}', [ref]$null, [ref]$e); "
        "if ($e.Count -gt 0) { $e | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    res = subprocess.run([PWSH, "-NoProfile", "-Command", cmd], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr + res.stdout


def test_capture_showcase_dry_run_and_autostage_plan():
    res = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Shot", "all", "-AutoStage", "-DryRun"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr + res.stdout
    out = res.stdout
    assert "DRY-RUN AUTOSTAGE:" in out
    assert "DRY-RUN CLEANUP:" in out
    assert str(REPO_ROOT / "assets" / "screenshots" / "desktop.webp") in out
    for shot in (
        "desktop",
        "terminal",
        "tiling",
        "browser",
        "editor",
        "switcher",
        "light",
        "overview",
        "control-center",
        "explorer",
    ):
        assert f"DRY-RUN CAPTURE: {shot} ->" in out

    res_core = subprocess.run(
        [
            PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
            "-Shot", "core", "-AutoStage", "-RefreshAssets", "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_core.returncode == 0, res_core.stderr + res_core.stdout
    assert "DRY-RUN REFRESH-ASSETS: python scripts/generate_assets.py" in res_core.stdout
    assert "DRY-RUN CAPTURE: overview ->" not in res_core.stdout

    res_paper = subprocess.run(
        [
            PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
            "-Shot", "light", "-AutoStage", "-LightMode", "paper-minimal", "-DryRun",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_paper.returncode == 0, res_paper.stderr + res_paper.stdout
    assert "light_mode=paper-minimal" in res_paper.stdout
    assert "switch_palette (paper-minimal)" in res_paper.stdout
