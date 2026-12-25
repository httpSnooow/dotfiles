"""Tests for scripts/switch_palette.ps1 and palette-switcher repo integration."""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SWITCH_SCRIPT = REPO_ROOT / "scripts" / "switch_palette.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def _run_switch(
    args: list[str],
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert PWSH, "pwsh or powershell is required"
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    cmd = [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SWITCH_SCRIPT), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def _make_clean_chezmoi_env(tmp_path: pathlib.Path, status_stdout: str = "", status_stderr: str = "") -> dict[str, str]:
    bin_dir = tmp_path / "chezmoi_bin"
    bin_dir.mkdir(exist_ok=True)
    lines = ["@echo off", 'if "%1"=="status" (']
    if status_stdout:
        for ln in status_stdout.splitlines():
            lines.append(f"  echo {ln}")
    if status_stderr:
        for ln in status_stderr.splitlines():
            lines.append(f"  echo {ln} 1>&2")
    lines.append("  exit /b 0")
    lines.append(")")
    lines.append("exit /b 0")
    (bin_dir / "chezmoi.cmd").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return {"PATH": f"{bin_dir};{os.environ['PATH']}"}


def test_switch_palette_dry_run_default_safe_mode_plan(tmp_path):
    fake_we = tmp_path / "wallpaper64.exe"
    fake_we.write_text("", encoding="utf-8")
    empty_ov = tmp_path / "wallpapers.local.json"
    empty_ov.write_text("{}", encoding="utf-8")

    res = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(empty_ov),
            "-WallpaperEngineExe", str(fake_we),
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res.returncode == 0, res.stderr
    out = res.stdout

    # Required ordered pipeline steps
    steps = [
        "DRY-RUN PREFLIGHT: chezmoi status --exclude scripts",
        "DRY-RUN SYNC: python",
        "sync_palette.py",
        "--use gruvbox-dark",
        "DRY-RUN APPLY: chezmoi apply --no-tty",
        "DRY-RUN RELOAD: tacky-borders.exe reload",
        "DRY-RUN RELOAD: glazewm command wm-reload-config",
        "DRY-RUN RELOAD: glazewm-window-animations",
        "DRY-RUN RELOAD: Flow.Launcher",
    ]
    positions = [out.find(s) for s in steps]
    for s, pos in zip(steps, positions):
        assert pos >= 0, f"Missing expected step {s!r} in:\n{out}"
    assert positions == sorted(positions), f"Steps out of order in:\n{out}"

    # Anti-goals: never kill GlazeWM, Kanata, mousemaster, or YASB
    low = out.lower()
    for forbidden in ("taskkill /im glazewm.exe", "kanata", "mousemaster", "yasb"):
        assert forbidden not in low, f"Forbidden process restart {forbidden!r} in:\n{out}"


def test_switch_palette_safe_mode_aborts_before_sync_on_home_drift(tmp_path):
    # Create a fake chezmoi.cmd earlier on PATH that reports destination drift in column 0
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    chezmoi_shim = bin_dir / "chezmoi.cmd"
    chezmoi_shim.write_text(
        "@echo off\r\n"
        "if \"%1\"==\"status\" (\r\n"
        "  echo MM AppData/Roaming/Code/User/settings.json\r\n"
        "  exit /b 0\r\n"
        ")\r\n"
        "exit /b 0\r\n",
        encoding="utf-8",
    )
    env_override = {"PATH": f"{bin_dir};{os.environ['PATH']}"}

    # Safe mode (default): MUST abort with exit code 2 BEFORE sync_palette.py
    res = _run_switch(
        ["-Preset", "gruvbox-dark", "-RepoRoot", str(REPO_ROOT), "-DryRun"],
        env_extra=env_override,
    )
    assert res.returncode == 2, f"Expected exit 2 on drift, got {res.returncode}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    assert "AppData/Roaming/Code/User/settings.json" in (res.stderr + res.stdout)
    assert "DRY-RUN SYNC:" not in res.stdout

    # With -Force: skips pre-flight and plans chezmoi apply --force
    forced = _run_switch(
        ["-Preset", "gruvbox-dark", "-RepoRoot", str(REPO_ROOT), "-Force", "-SkipWallpaper", "-DryRun"],
        env_extra=env_override,
    )
    assert forced.returncode == 0, forced.stderr
    assert "DRY-RUN PREFLIGHT:" not in forced.stdout
    assert "DRY-RUN APPLY: chezmoi apply --force" in forced.stdout


def test_switch_palette_wallpaper_modes_and_precedence(tmp_path):
    fake_we = tmp_path / "wallpaper64.exe"
    fake_we.write_text("", encoding="utf-8")
    workshop_dir = tmp_path / "workshop" / "431960"
    item_dir = workshop_dir / "3575762846"
    item_dir.mkdir(parents=True)
    proj_file = item_dir / "project.json"
    proj_file.write_text('{"title": "Test"}', encoding="utf-8")

    unicode_img = tmp_path / "【哲风壁纸】小屋 晴空.jpg"
    unicode_img.write_bytes(b"fakejpg")

    # 1. Monitors mode (Unicode local path + numeric Workshop ID)
    ov = tmp_path / "wallpapers.local.json"
    ov.write_text(
        json.dumps({
            "gruvbox-dark": {
                "monitors": {
                    "0": str(unicode_img).replace("\\", "/"),
                    "1": "3575762846",
                }
            }
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    res_mon = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(fake_we),
            "-WorkshopDir", str(workshop_dir),
            "-SkipFlowRestart",
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res_mon.returncode == 0, res_mon.stderr
    assert "DRY-RUN RELOAD: Flow.Launcher" not in res_mon.stdout
    assert "-control openWallpaper -file" in res_mon.stdout
    assert "【哲风壁纸】小屋 晴空.jpg" in res_mon.stdout
    assert "-monitor 0" in res_mon.stdout
    assert "3575762846" in res_mon.stdout and "project.json" in res_mon.stdout
    assert "-monitor 1" in res_mon.stdout

    # 2. Precedence: profile > playlist > monitors > file
    ov.write_text(
        json.dumps({
            "gruvbox-dark": {
                "profile": "My Gruvbox Profile",
                "playlist": "ignored-list",
                "file": "3575762846",
                "monitors": {"0": "3575762846"},
            }
        }),
        encoding="utf-8",
    )
    res_prof = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(fake_we),
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res_prof.returncode == 0, res_prof.stderr
    assert '-control openProfile -profile "My Gruvbox Profile"' in res_prof.stdout
    assert "openPlaylist" not in res_prof.stdout
    assert "openWallpaper" not in res_prof.stdout

    # 3. Playlist mode
    ov.write_text(json.dumps({"gruvbox-dark": {"playlist": "Night Shift"}}), encoding="utf-8")
    res_pl = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(fake_we),
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res_pl.returncode == 0, res_pl.stderr
    assert '-control openPlaylist -playlist "Night Shift"' in res_pl.stdout

    # 4. File mode + -SkipWallpaper suppresses all WE calls
    ov.write_text(json.dumps({"gruvbox-dark": {"file": "3575762846"}}), encoding="utf-8")
    res_file = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(fake_we),
            "-WorkshopDir", str(workshop_dir),
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res_file.returncode == 0, res_file.stderr
    assert "-control openWallpaper -file" in res_file.stdout
    assert "-monitor" not in res_file.stdout

    res_skip = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(fake_we),
            "-SkipWallpaper",
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res_skip.returncode == 0, res_skip.stderr
    assert "DRY-RUN WALLPAPER:" not in res_skip.stdout


def test_switch_palette_missing_wallpaper_engine_is_non_fatal(tmp_path):
    ov = tmp_path / "wallpapers.local.json"
    ov.write_text(json.dumps({"gruvbox-dark": {"profile": "gruvbox-dark"}}), encoding="utf-8")
    missing_we = tmp_path / "does-not-exist" / "wallpaper64.exe"
    res = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(ov),
            "-WallpaperEngineExe", str(missing_we),
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res.returncode == 0, res.stderr
    assert "WARN" in (res.stdout + res.stderr)


def test_switch_palette_ignores_chezmoi_status_stderr_warnings(tmp_path):
    empty_ov = tmp_path / "wallpapers.local.json"
    empty_ov.write_text("{}", encoding="utf-8")
    env = _make_clean_chezmoi_env(tmp_path, status_stdout="", status_stderr="chezmoi: warning: some benign notice")
    res = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-LocalWallpapersPath", str(empty_ov),
            "-SkipWallpaper",
            "-DryRun",
        ],
        env_extra=env,
    )
    assert res.returncode == 0, f"Stderr warning should not trigger exit 2 conflict:\nstdout={res.stdout}\nstderr={res.stderr}"
    assert "DRY-RUN SYNC:" in res.stdout


def test_switch_palette_uses_ascii_safe_python_json_bridge():
    text = SWITCH_SCRIPT.read_text(encoding="utf-8")
    assert "ensure_ascii=True" in text, "Python->PS1 JSON bridge must use ensure_ascii=True for PS 5.1 Unicode safety"


def test_switch_palette_invalid_preset_exits_nonzero():
    res = _run_switch(["-Preset", "nonexistent-preset-xyz", "-RepoRoot", str(REPO_ROOT), "-DryRun"])
    assert res.returncode == 1
    assert "not found" in (res.stderr + res.stdout).lower()


def test_palette_switcher_wired_in_wm_borders_chezmoi_and_cheatsheet():
    glaze_text = (REPO_ROOT / "home" / "dot_glzr" / "glazewm" / "config.yaml.tmpl").read_text(encoding="utf-8")
    assert 'window_process: {equals: "glazewm-palette-switcher"}' in glaze_text
    assert "glazewm-palette-switcher.exe" in glaze_text
    assert 'bindings: ["alt+shift+t"]' in glaze_text

    tb_text = (REPO_ROOT / "home" / "dot_config" / "tacky-borders" / "config.yaml").read_text(encoding="utf-8")
    assert 'name: "glazewm-palette-switcher"' in tb_text

    hook_text = (REPO_ROOT / "home" / "run_onchange_after_sync-extra-themes.ps1.tmpl").read_text(encoding="utf-8")
    for rel in (
        "dot_glzr/palette-switcher/build.ps1",
        "dot_glzr/palette-switcher/src/Program.cs",
        "dot_glzr/palette-switcher/src/PalettePreset.cs",
        "dot_glzr/palette-switcher/src/WallpaperPreviewResolver.cs",
        "dot_glzr/palette-switcher/src/SwitcherModel.cs",
        "dot_glzr/palette-switcher/src/BorderPreviewClient.cs",
        "dot_glzr/palette-switcher/src/SwitcherForm.cs",
    ):
        assert hook_text.count(rel) >= 2, f"Expected hash in header and $hashes for {rel}"
    assert 'Build-GlazeHelperViaScript -Key "paletteswitcher"' in hook_text

    kb_text = (REPO_ROOT / "extras" / "flow-launcher" / "Plugins" / "KeybindCheatsheet" / "main.py").read_text(encoding="utf-8")
    assert "glazewm-palette-switcher.exe" in kb_text

