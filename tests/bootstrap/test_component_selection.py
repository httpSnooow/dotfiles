"""Render real chezmoi selections without touching the user's destination."""

import json
import os
import pathlib
import subprocess
import tomllib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOME = ROOT / "home"


def render(source, data=None, selection=""):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("DOTFILES_")}
    env.update(DOTFILES_COMPONENTS=selection, DOTFILES_GITHUB_USER="fork-test")
    return subprocess.run(
        ["chezmoi", "execute-template", "--init", "--source", ROOT, "--working-tree", ROOT,
         "--override-data", json.dumps(data or {})],
        input=source, capture_output=True, text=True, encoding="utf-8", env=env, timeout=15,
    )


def test_saved_selection_survives_init_and_can_be_changed():
    template = (HOME / ".chezmoi.toml.tmpl").read_text(encoding="utf-8")
    for saved, request, expected in [(None, "", "full"), ("git", "", "git"), ("git", "terminal,neovim", "terminal,neovim")]:
        result = render(template, {"components": saved} if saved else {}, request)
        assert result.returncode == 0, result.stderr
        assert tomllib.loads(result.stdout)["data"]["components"] == expected
    assert render(template, selection="full,git").returncode != 0


@pytest.mark.parametrize("selection", ["invalid", "full,git", "git,,cli", "git,", " ", "core-only", "git;other"])
def test_typo_never_expands_to_a_full_install(selection):
    result = render((HOME / ".chezmoiignore").read_text(encoding="utf-8"), {"components": selection})
    assert result.returncode != 0
    assert "component" in result.stderr.lower()


def test_work_overrides_discord_even_if_explicit():
    result = render('{{ includeTemplate "selected-components" . }}', {"profile": "work", "components": "discord,git"})
    assert result.returncode == 0, result.stderr
    assert set(json.loads(result.stdout)) == {"core", "git"}


@pytest.mark.parametrize("selection", ["git", "terminal", "desktop", "neovim,zen", "full"])
def test_external_downloads_are_scoped(selection):
    result = render((HOME / ".chezmoiexternal.toml.tmpl").read_text(encoding="utf-8"), {"components": selection})
    assert result.returncode == 0, result.stderr
    targets = tomllib.loads(result.stdout)
    assert (".glzr/tacky-borders" in targets) == (selection in {"desktop", "full"})
    assert ("Pictures/wallpapers" in targets) == (selection == "full")
    if selection in {"git", "terminal", "neovim,zen"}:
        assert not targets


def test_noninteractive_reinitialization_keeps_machine_choices():
    source = (HOME / ".chezmoi.toml.tmpl").read_text(encoding="utf-8")
    saved = {"components": "git", "profile": "work", "git_name": "Fork Tester",
             "git_email": "test@example.invalid", "auto_sync_packages": True, "include_personal_ai_rules": False}
    result = render(source, saved, " Terminal,neovim,terminal ")
    assert result.returncode == 0, result.stderr
    data = tomllib.loads(result.stdout)["data"]
    assert data.items() >= {**saved, "components": "terminal,neovim"}.items()
    assert render(source, {"profile": "typo"}).returncode != 0


def test_powershell_presets_include_the_cli_alias_dependencies():
    for choice in ("powershell", "wezterm", "starship"):
        result = render('{{ includeTemplate "selected-components" . }}', {"components": choice})
        assert result.returncode == 0, result.stderr
        assert {"core", "powershell", "cli"}.issubset(json.loads(result.stdout))
