"""Hermetic tests for P2 atmosphere scripts: auto_appearance.ps1 & apply_wallpaper.ps1."""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

PWSH = shutil.which("pwsh") or shutil.which("powershell")
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
AUTO_APP_SCRIPT = REPO_ROOT / "scripts" / "auto_appearance.ps1"
APPLY_WP_SCRIPT = REPO_ROOT / "scripts" / "apply_wallpaper.ps1"


def _assert_pwsh_syntax(script_path: pathlib.Path) -> None:
    assert PWSH is not None
    escaped = str(script_path).replace("'", "''")
    cmd = (
        f"$t = $null; $e = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{escaped}', [ref]$t, [ref]$e); "
        f"if ($e.Count -gt 0) {{ $e | ForEach-Object {{ Write-Error $_.Message }}; exit 1 }}"
    )
    proc = subprocess.run([PWSH, "-NoProfile", "-Command", cmd], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_p2_scripts_syntax():
    _assert_pwsh_syntax(AUTO_APP_SCRIPT)
    _assert_pwsh_syntax(APPLY_WP_SCRIPT)


def test_auto_appearance_day_night_noop_and_paper_guard(tmp_path: pathlib.Path):
    fake_home = tmp_path / "home"
    colors = fake_home / ".config" / "colors"
    colors.mkdir(parents=True)
    (colors / "palette.local.json").write_text(
        json.dumps({"preset": "catppuccin-mocha", "variant": "dark"}), encoding="utf-8"
    )

    # Daytime (12h) while dark -> requests switch to light
    res_day = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AUTO_APP_SCRIPT),
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT), "-NowHour", "12", "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_day.returncode == 0, res_day.stderr
    assert "DRY-RUN: Would switch catppuccin-mocha from 'dark' -> 'light'" in res_day.stdout

    # Nighttime (21h) while already dark -> NOOP
    res_night = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AUTO_APP_SCRIPT),
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT), "-NowHour", "21", "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_night.returncode == 0, res_night.stderr
    assert "NOOP: catppuccin-mocha already in 'dark'" in res_night.stdout

    # paper-minimal is light-only -> SKIP at night
    (colors / "palette.local.json").write_text(
        json.dumps({"preset": "paper-minimal", "variant": "light"}), encoding="utf-8"
    )
    res_paper = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AUTO_APP_SCRIPT),
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT), "-NowHour", "22", "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_paper.returncode == 0, res_paper.stderr
    assert "SKIP: paper-minimal is light-only" in res_paper.stdout


def test_apply_wallpaper_dry_run_set_and_reset(tmp_path: pathlib.Path):
    fake_home = tmp_path / "home"
    colors = fake_home / ".config" / "colors"
    colors.mkdir(parents=True)
    local_wp = colors / "wallpapers.local.json"
    img = tmp_path / "custom-wall.jpg"
    img.write_bytes(b"\xff\xd8\xff\xd9")

    # DryRun set
    res_set = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(APPLY_WP_SCRIPT),
         "-File", str(img), "-Preset", "catppuccin-mocha",
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT),
         "-LocalWallpapersPath", str(local_wp), "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_set.returncode == 0, res_set.stderr
    assert "DRY-RUN: Would set wallpaper override for 'catppuccin-mocha'" in res_set.stdout
    assert not local_wp.exists()

    # DryRun reset
    local_wp.write_text(json.dumps({"catppuccin-mocha": {"file": str(img)}}), encoding="utf-8")
    res_reset = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(APPLY_WP_SCRIPT),
         "-Reset", "-Preset", "catppuccin-mocha",
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT),
         "-LocalWallpapersPath", str(local_wp), "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_reset.returncode == 0, res_reset.stderr
    assert "DRY-RUN: Would remove wallpaper override for 'catppuccin-mocha'" in res_reset.stdout
