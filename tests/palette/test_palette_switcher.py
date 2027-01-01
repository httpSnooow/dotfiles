"""Tests for scripts/switch_palette.ps1 and palette-switcher repo integration."""

from __future__ import annotations

import json
import os
import pathlib
import runpy
import shutil
import subprocess

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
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

    # Required ordered pipeline steps (out-of-git runtime overlay — no chezmoi apply!)
    steps = [
        "DRY-RUN PREFLIGHT: chezmoi status --exclude scripts",
        "DRY-RUN SYNC: python",
        "sync_palette.py",
        "--set gruvbox-dark --apply-runtime",
        "DRY-RUN RELOAD: tacky-borders.exe reload",
        "DRY-RUN RELOAD: glazewm command wm-reload-config",
        "DRY-RUN RELOAD: glazewm-window-animations",
        "DRY-RUN RELOAD: Flow.Launcher",
        "DRY-RUN RELOAD: CopyQ",
        "DRY-RUN WINTHEME: apply-windows-theme.ps1",
        "DRY-RUN WINDHAWK: apply-windhawk-theme.ps1",
    ]
    positions = [out.find(s) for s in steps]
    for s, pos in zip(steps, positions, strict=True):
        assert pos >= 0, f"Missing expected step {s!r} in:\n{out}"
    assert positions == sorted(positions), f"Steps out of order in:\n{out}"
    assert "chezmoi apply" not in out.lower(), f"Runtime switch must not invoke chezmoi apply:\n{out}"

    # Anti-goals: never kill GlazeWM, Kanata, mousemaster, or YASB
    low = out.lower()
    for forbidden in ("taskkill /im glazewm.exe", "kanata", "mousemaster", "yasb"):
        assert forbidden not in low, f"Forbidden process restart {forbidden!r} in:\n{out}"


def test_switch_palette_skip_windows_theme_flag(tmp_path):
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
            "-SkipWindowsTheme",
            "-DryRun",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res.returncode == 0, res.stderr
    assert "DRY-RUN WINTHEME:" not in res.stdout

    text = (REPO_ROOT / "scripts/palette/switch-palette.ps1").read_text(encoding="utf-8")
    assert "windows-theme.runtime.json" in text
    assert "Custom.runtime.theme" in text
    assert "windhawk-theme.runtime.json" in text
    assert "[switch]$SkipWindowsTheme" in text
    assert "[switch]$UseBaseVisualStyle" in text
    assert "RepoRoot" in text and "UseBaseVisualStyle" in text


def test_switch_palette_wintheme_forwards_warnings_errors_and_nonzero_exit(tmp_path):
    # Important #2 & #4: Step 8b must surface warning stream, non-zero exit codes, and missing script
    fake_repo = tmp_path / "repo"
    (fake_repo / "home" / "dot_config" / "colors" / "palettes").mkdir(parents=True)
    (fake_repo / "home" / "dot_config" / "colors" / "palettes" / "gruvbox-dark.yaml").write_text(
        "meta:\n  name: Gruvbox\n", encoding="utf-8"
    )
    (fake_repo / "scripts").mkdir(parents=True)
    (fake_repo / "scripts" / "sync_palette.py").write_text("import sys; sys.exit(0)\n", encoding="utf-8")

    wt_dir = fake_repo / "extras" / "windows-themes"
    wt_dir.mkdir(parents=True)
    (wt_dir / "windows-theme.json").write_text("{}", encoding="utf-8")
    (wt_dir / "Custom.theme").write_text("", encoding="utf-8")
    (wt_dir / "apply-windows-theme.ps1").write_text(
        'Write-Warning "synthetic ps warning"\nWrite-Output "WARN: synthetic explicit warn"\nexit 7\n',
        encoding="utf-8",
    )

    env = _make_clean_chezmoi_env(tmp_path)
    # Prepend a fake chezmoi.cmd so Step 4 succeeds without touching real $HOME
    fake_bin = tmp_path / "fake_bin"
    fake_bin.mkdir()
    (fake_bin / "chezmoi.cmd").write_text("@echo off\r\nexit /b 0\r\n", encoding="utf-8")
    env["PATH"] = f"{fake_bin};{env['PATH']}"

    res = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(fake_repo),
            "-Force",
            "-SkipWallpaper",
            "-SkipFlowRestart",
        ],
        env_extra=env,
    )
    assert res.returncode == 0, res.stderr
    assert "synthetic ps warning" in res.stdout
    assert "synthetic explicit warn" in res.stdout
    assert "exited with code 7" in res.stdout

    # Missing applier script must warn rather than silently skip
    (wt_dir / "apply-windows-theme.ps1").unlink()
    res_missing = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(fake_repo),
            "-Force",
            "-SkipWallpaper",
            "-SkipFlowRestart",
        ],
        env_extra=env,
    )
    assert res_missing.returncode == 0, res_missing.stderr
    assert "WARN:" in res_missing.stdout
    assert "apply-windows-theme.ps1" in res_missing.stdout


def test_switch_palette_preserves_unrelated_local_edits(tmp_path):
    home = tmp_path / "home"
    settings = home / ".gemini/antigravity-cli/settings.json"
    settings.parent.mkdir(parents=True)
    original = b'{"model":"local"}'
    settings.write_bytes(original)
    res = _run_switch(
        [
            "-Preset", "rose-pine-nebula", "-HomeDir", str(home),
            "-SkipWindowsTheme", "-SkipWindhawkTheme", "-SkipWallpaper", "-SkipFlowRestart",
        ],
        env_extra=_make_clean_chezmoi_env(
            tmp_path, "MM .gemini/antigravity-cli/settings.json\nMM AppData/Roaming/kanata/kanata.kbd"
        ),
    )
    assert res.returncode == 0, res.stderr
    assert settings.read_bytes() == original
    assert (home / ".gemini/antigravity-cli/themes/palette-sync.json").is_file()
    state = home / ".config/colors/palette.local.json"
    assert json.loads(state.read_text(encoding="utf-8"))["preset"] == "rose-pine-nebula"


def test_switch_palette_safe_mode_aborts_before_sync_on_palette_drift(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".wezterm.lua").write_text("return {}", encoding="utf-8")
    env_override = _make_clean_chezmoi_env(
        tmp_path, "MM .gemini/antigravity-cli/settings.json\nMM .wezterm.lua\nDA .config/colors/palette.yaml"
    )

    # Safe mode (default): MUST abort with exit code 2 BEFORE sync_palette.py
    res = _run_switch(
        ["-Preset", "gruvbox-dark", "-HomeDir", str(home), "-DryRun"],
        env_extra=env_override,
    )
    assert res.returncode == 2, f"Expected exit 2 on drift, got {res.returncode}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    assert ".wezterm.lua" in res.stderr
    assert ".gemini/antigravity-cli/settings.json" not in res.stderr
    assert ".config/colors/palette.yaml" in res.stderr
    assert "DRY-RUN SYNC:" not in res.stdout

    # With -Force: skips pre-flight and proceeds straight to runtime sync
    forced = _run_switch(
        ["-Preset", "gruvbox-dark", "-RepoRoot", str(REPO_ROOT), "-Force", "-SkipWallpaper", "-DryRun"],
        env_extra=env_override,
    )
    assert forced.returncode == 0, forced.stderr
    assert "DRY-RUN PREFLIGHT:" not in forced.stdout
    assert "DRY-RUN SYNC:" in forced.stdout
    assert "chezmoi apply" not in forced.stdout.lower()


def test_switch_palette_never_modifies_repo_files(tmp_path):
    fake_repo = tmp_path / "repo"
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    (fake_repo / "home" / "dot_config" / "colors" / "palettes").mkdir(parents=True)
    shutil.copy2(
        REPO_ROOT / "home" / "dot_config" / "colors" / "palettes" / "gruvbox-dark.yaml",
        fake_repo / "home" / "dot_config" / "colors" / "palette.yaml",
    )
    shutil.copy2(
        REPO_ROOT / "home" / "dot_config" / "colors" / "palettes" / "everforest-dark.yaml",
        fake_repo / "home" / "dot_config" / "colors" / "palettes" / "everforest-dark.yaml",
    )
    (fake_repo / "scripts").mkdir(parents=True)
    # Stub sync_palette.py verifies --set everforest-dark --apply-runtime --home <fake_home>
    (fake_repo / "scripts" / "sync_palette.py").write_text(
        "import json, pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "assert '--set' in args and 'everforest-dark' in args and '--apply-runtime' in args, args\n"
        "assert '--home' in args, args\n"
        "h = pathlib.Path(args[args.index('--home') + 1])\n"
        "p = h / '.config' / 'colors' / 'palette.local.json'\n"
        "p.parent.mkdir(parents=True, exist_ok=True)\n"
        "p.write_text(json.dumps({'preset': 'everforest-dark'}), encoding='utf-8')\n",
        encoding="utf-8",
    )
    snapshot = {p.relative_to(fake_repo): p.read_bytes() for p in fake_repo.rglob("*") if p.is_file()}

    res = _run_switch(
        [
            "-Preset", "everforest-dark",
            "-RepoRoot", str(fake_repo),
            "-HomeDir", str(fake_home),
            "-Force",
            "-SkipWallpaper",
            "-SkipFlowRestart",
            "-SkipWindowsTheme",
            "-SkipWindhawkTheme",
        ],
        env_extra=_make_clean_chezmoi_env(tmp_path),
    )
    assert res.returncode == 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    assert json.loads((fake_home / ".config" / "colors" / "palette.local.json").read_text(encoding="utf-8")) == {
        "preset": "everforest-dark"
    }
    for rel, before in snapshot.items():
        assert (fake_repo / rel).read_bytes() == before, f"Repo file {rel} modified by switch_palette.ps1!"


def test_switch_palette_surfaces_corrupt_local_palette_error(tmp_path):
    fake_home = tmp_path / "home"
    corrupt_state = fake_home / ".config" / "colors" / "palette.local.json"
    corrupt_state.parent.mkdir(parents=True, exist_ok=True)
    corrupt_state.write_text("{corrupt json", encoding="utf-8")

    env = _make_clean_chezmoi_env(tmp_path, status_stdout="MM .wezterm.lua")
    res = _run_switch(
        [
            "-Preset", "gruvbox-dark",
            "-RepoRoot", str(REPO_ROOT),
            "-HomeDir", str(fake_home),
            "-SkipWallpaper",
            "-DryRun",
        ],
        env_extra=env,
    )
    assert res.returncode == 1, f"Expected exit 1 on corrupt palette.local.json, got {res.returncode}\nstdout={res.stdout}\nstderr={res.stderr}"
    assert "palette error:" in (res.stderr + res.stdout).lower()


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
    text = (REPO_ROOT / "scripts/palette/switch-palette.ps1").read_text(encoding="utf-8")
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

    kb_text = (REPO_ROOT / "extras" / "flow-launcher" / "Plugins" / "KeybindCheatsheet" / "main.py").read_text(encoding="utf-8")
    assert "glazewm-palette-switcher.exe" in kb_text


def test_settings_center_shortcuts_and_command_routes():
    home = REPO_ROOT / "home"
    parser = runpy.run_path(str(REPO_ROOT / "extras/flow-launcher/Plugins/KeybindCheatsheet/main.py"))
    entries = parser["parse_glazewm"](home / "dot_glzr/glazewm/config.yaml.tmpl")
    titles = {entry["keys"]: entry["title"] for entry in entries}
    assert "Settings Center" in titles["alt+oem_comma"]
    assert "Status Bar" in titles["alt+shift+b"]
    assert "palette switcher" in titles["alt+shift+t"]
    assert "yasb_bar.py next" in titles["alt+ctrl+b"]
    for command, page in (("settings", "settings"), ("starprompt", "prompt"), ("bar", "bar")):
        launcher = (home / f"dot_local/bin/{command}.cmd.tmpl").read_text(encoding="utf-8")
        assert f'glazewm-palette-switcher.exe" --{page}' in launcher
        if command != "settings":
            assert 'if not exist' in launcher
            assert '.py" "%~1"' in launcher


def test_tracked_wallpapers_manifest_and_sync_profiles(tmp_path):
    import sys

    manifest_path = REPO_ROOT / "extras" / "wallpaper-engine" / "profiles.json"
    sync_py = REPO_ROOT / "extras" / "wallpaper-engine" / "sync_profiles.py"
    sync_ps1 = REPO_ROOT / "extras" / "wallpaper-engine" / "sync-profiles.ps1"
    ext_toml = REPO_ROOT / "home" / ".chezmoiexternal.toml.tmpl"

    assert manifest_path.is_file()
    assert sync_py.is_file()
    assert sync_ps1.is_file()
    assert ext_toml.is_file()
    ext_text = ext_toml.read_text(encoding="utf-8")
    assert '["Pictures/wallpapers"]' in ext_text
    assert "wallpapers-v1.zip" in ext_text
    assert "checksum.sha256" in ext_text

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_name = {p["name"]: p for p in manifest["profiles"]}

    # Every tracked palette preset must have its wallpaper.profile declared in profiles.json
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import palette_lib as pl

    for preset_yaml in sorted((REPO_ROOT / "home" / "dot_config" / "colors" / "palettes").glob("*.yaml")):
        prof = pl.load_preset_metadata(preset_yaml)["wallpaper"]["profile"]
        assert prof in by_name, f"Preset {preset_yaml.stem} profile {prof!r} missing from profiles.json"

    # Populate a hermetic wallpapers dir (and check local ~/Pictures/wallpapers if fetched)
    walls_dir = tmp_path / "wallpapers"
    walls_dir.mkdir(parents=True, exist_ok=True)
    live_walls = pathlib.Path.home() / "Pictures" / "wallpapers"
    for prof in manifest["profiles"]:
        assert prof["selectedwallpapers"], f"Empty selectedwallpapers in {prof['name']}"
        for mon, info in prof["selectedwallpapers"].items():
            (walls_dir / info["file"]).write_bytes(b"stub")
            if live_walls.is_dir():
                assert (live_walls / info["file"]).is_file(), f"Missing deployed wallpaper {info['file']} for {prof['name']}/{mon}"

    # End-to-end test of sync-profiles.ps1 against a temporary config.json
    fake_cfg = tmp_path / "config.json"
    fake_cfg.write_text(
        json.dumps(
            {
                "testuser": {
                    "general": {
                        "browser": {"sort": "name"},
                        "profiles": [
                            {
                                "layout": 2,
                                "name": "nord",
                                "profile": {},
                                "selectedwallpapers": {"Monitor0": {"file": "C:/Old/Downloads/nord.jpg"}},
                            },
                            {
                                "layout": 2,
                                "name": "my-custom-profile",
                                "profile": {},
                                "selectedwallpapers": {"Monitor0": {"file": "C:/Custom/keep-me.jpg"}},
                            },
                        ],
                    }
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    assert PWSH, "pwsh or powershell is required"
    cmd = [
        PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(sync_ps1),
        "-ManifestPath", str(manifest_path),
        "-WallpapersDir", str(walls_dir),
        "-ConfigPath", str(fake_cfg),
        "-UserKey", "testuser",
        "-NoRestart",
    ]
    r1 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
    assert r1.returncode == 0, f"First sync failed: {r1.stdout}\n{r1.stderr}"
    assert "SYNCED:" in r1.stdout
    assert fake_cfg.with_suffix(".json.bak").is_file()

    merged = json.loads(fake_cfg.read_text(encoding="utf-8"))
    # Unrelated WE settings and unrelated user profiles must be preserved intact
    assert merged["testuser"]["general"]["browser"] == {"sort": "name"}
    profs = {p["name"]: p for p in merged["testuser"]["general"]["profiles"]}
    assert profs["my-custom-profile"]["selectedwallpapers"]["Monitor0"]["file"] == "C:/Custom/keep-me.jpg"
    assert profs["nord"]["selectedwallpapers"]["Monitor0"]["file"].endswith("/nord.jpg")
    assert "\\" not in profs["nord"]["selectedwallpapers"]["Monitor0"]["file"]
    assert profs["everforest"]["layout"] == 0
    assert "Monitor1" in profs["everforest"]["selectedwallpapers"]

    # Managed wallpapers must be registered in general.localfiles and wproperties migrated
    localfiles = merged["testuser"]["general"]["localfiles"]
    assert any(fp.endswith("/gruvbox-dark.jpg") for fp in localfiles)
    assert any(fp.endswith("/nord.jpg") for fp in localfiles)
    wprops = merged["testuser"]["wproperties"]
    gruv_key = next(k for k in wprops if k.endswith("/gruvbox-dark.jpg"))
    assert wprops[gruv_key]["Monitor0"]["alignment"] == 4
    assert wprops[gruv_key]["Monitor0"]["alignmentz"] == 82

    # Second run must be a no-op (idempotent)
    r2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
    assert r2.returncode == 0, f"Second sync failed: {r2.stdout}\n{r2.stderr}"
    assert "already up to date" in r2.stdout.lower()

    # Hook and bootstrap wiring
    hook_text = (REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_after_10_deploy-extras.ps1.tmpl").read_text(encoding="utf-8")
    for rel in (
        "extras/wallpaper-engine/profiles.json",
        "extras/wallpaper-engine/sync_profiles.py",
        "extras/wallpaper-engine/sync-profiles.ps1",
    ):
        assert rel in hook_text, f"Expected hash in $hashes for {rel}"
    assert "wallpaper-engine\\sync-profiles.ps1" in hook_text

    bs_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "chezmoi apply" in bs_text

    # Anti-hang & anti-crash-popup regression guards
    sync_ps1_text = sync_ps1.read_text(encoding="utf-8")
    assert "Stop-Process -Name \"wallpaper64\"" not in sync_ps1_text
    assert "taskkill /IM $procName /F" not in sync_ps1_text
    assert "-WorkingDirectory $weDir" in sync_ps1_text

    switch_text = (REPO_ROOT / "scripts/palette/switch-palette.ps1").read_text(encoding="utf-8")
    we_block = switch_text[switch_text.index("# Step 9: Wallpaper Engine CLI dispatch") :]
    assert "Start-Process -FilePath $weExe" in we_block
    assert "Invoke-Native -Exe $weExe" not in we_block

    form_text = (REPO_ROOT / "tools" / "glzr" / "palette-switcher" / "src" / "SwitcherForm.cs").read_text(encoding="utf-8")
    assert "proc.BeginOutputReadLine();" in form_text
    assert "proc.WaitForExit(60000);" in form_text
    assert "proc.StandardOutput.ReadToEnd()" not in form_text

