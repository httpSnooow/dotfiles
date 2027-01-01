"""Exercise generated lifecycle hooks without touching the current desktop."""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def render_hook(number, components, profile="personal"):
    template = next((ROOT / "home/.chezmoiscripts").glob(f"*{number}_*.ps1.tmpl"))
    result = subprocess.run(
        ["chezmoi", "execute-template", "--source", ROOT, "--working-tree", ROOT,
         "--override-data", json.dumps({"components": components, "profile": profile}), "--file", template],
        capture_output=True, check=True, timeout=15,
    )
    return result.stdout.decode("utf-8")


@pytest.mark.parametrize(("number", "selected"), [("20", "glazewm"), ("30", "themes"), ("96", "glazewm"), ("97", "starship"), ("98", "full"), ("99", "full")])
def test_unselected_hook_has_no_executable_body(number, selected):
    def commands(selection):
        return [line for line in render_hook(number, selection).splitlines() if line.strip() and not line.startswith("#")]

    assert not commands("neovim")
    assert commands(selected)
    if number in {"98", "99"}:
        assert not commands("desktop")


def test_extras_only_deploy_selected_configs(tmp_path):
    user = tmp_path / "user"
    mpv = user / "scoop/persist/mpv"
    btop = user / "scoop/apps/btop/current"
    for directory in (mpv, btop):
        directory.mkdir(parents=True)
    script = tmp_path / "extras.ps1"
    script.write_text(render_hook("10", "cli"), encoding="utf-8")
    env = {
        **os.environ, "PATH": str(tmp_path), "USERPROFILE": str(user), "LOCALAPPDATA": str(tmp_path),
        "APPDATA": str(user), "SCOOP": str(user / "scoop"), "HOME": str(user),
    }
    subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", script],
        env=env, cwd=tmp_path, capture_output=True, check=True, timeout=20,
    )
    assert (btop / "btop.conf").read_bytes() == (ROOT / "extras/btop/btop.conf").read_bytes()
    assert not (mpv / "portable_config").exists()


def test_partial_extras_ignore_unrelated_changes_and_personal_overrides():
    terminal = render_hook("10", "terminal")
    for excluded in ("apply-zen-spaces.py", "sync-profiles.ps1", "flameshot.exe", "config.toml", "flow-launcher"):
        assert excluded not in terminal
    assert "sync-profiles.ps1" not in render_hook("10", "full", "work")
    assert "sync-profiles.ps1" in render_hook("10", "full")


def test_partial_themes_never_render_the_global_palette_overlay():
    assert "--apply-runtime" in render_hook("30", "full")
    partial = render_hook("30", "themes")
    assert "--apply-runtime" not in partial
    assert "windows-theme.runtime.json" not in partial
    assert "apply-windows-theme.ps1" in partial
