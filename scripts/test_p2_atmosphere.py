"""Hermetic tests for P2 atmosphere script: apply_wallpaper.ps1."""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

PWSH = shutil.which("pwsh") or shutil.which("powershell")
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APPLY_WP_SCRIPT = REPO_ROOT / "scripts" / "apply_wallpaper.ps1"
CIRCADIAN_SCRIPT = REPO_ROOT / "scripts" / "circadian_theme.ps1"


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
    _assert_pwsh_syntax(APPLY_WP_SCRIPT)
    _assert_pwsh_syntax(CIRCADIAN_SCRIPT)


def test_circadian_theme_dry_run_day_and_night(tmp_path: pathlib.Path):
    fake_home = tmp_path / "home"
    colors = fake_home / ".config" / "colors"
    colors.mkdir(parents=True)
    (colors / "palette.local.json").write_text(
        json.dumps({"preset": "catppuccin-mocha", "appearance": "dark"}),
        encoding="utf-8",
    )

    # Daytime (10:00) while active is dark -> recommends switching to light & Night Light off
    res_day = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CIRCADIAN_SCRIPT),
         "-Apply", "-DryRun", "-Now", "2026-12-30 10:00",
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT)],
        capture_output=True, text=True, check=False,
    )
    assert res_day.returncode == 0, res_day.stderr
    assert "Would switch 'catppuccin-mocha' from 'dark' to 'light'" in res_day.stdout
    assert "Night Light enabled=False" in res_day.stdout

    # Nighttime (21:00) while active is dark -> no palette switch, Night Light on
    res_night = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CIRCADIAN_SCRIPT),
         "-Apply", "-DryRun", "-Now", "2026-12-30 21:00",
         "-HomeDir", str(fake_home), "-RepoRoot", str(REPO_ROOT)],
        capture_output=True, text=True, check=False,
    )
    assert res_night.returncode == 0, res_night.stderr
    assert "appearance already 'dark'" in res_night.stdout
    assert "Night Light enabled=True" in res_night.stdout

    # Install / Uninstall DryRun
    res_inst = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CIRCADIAN_SCRIPT), "-Install", "-DryRun"],
        capture_output=True, text=True, check=False,
    )
    assert res_inst.returncode == 0 and "Dotfiles-Circadian-Theme" in res_inst.stdout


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
