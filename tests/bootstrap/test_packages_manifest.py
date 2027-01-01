"""Tests for declarative package manifests, CI hardening, and community health invariants."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def isolated_bootstrap(tmp_path):
    repo = tmp_path / ".local/share/chezmoi"
    (repo / ".git").mkdir(parents=True)
    (repo / "scripts/bootstrap").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "scripts/bootstrap/resolve-components.ps1", repo / "scripts/bootstrap")
    shutil.copy2(REPO_ROOT / "scripts/resolve-components.ps1", repo / "scripts")
    (repo / "home/.chezmoitemplates").mkdir(parents=True)
    catalog = json.loads((REPO_ROOT / "home/.chezmoitemplates/components.json").read_text(encoding="utf-8"))
    catalog["components"]["glazewm"]["winget"] = ["Demo.App"]
    (repo / "home/.chezmoitemplates/components.json").write_text(json.dumps(catalog))
    manifest = repo / "home/dot_config/scoop/packages.json"
    manifest.parent.mkdir(parents=True)
    apps = json.loads((REPO_ROOT / "home/dot_config/scoop/packages.json").read_text(encoding="utf-8"))["apps"]
    manifest.write_text(json.dumps({"apps": [a for a in apps if a["Name"] in ("7zip", "vencord-installer-cli")]}))
    for shell in ("WindowsPowerShell", "PowerShell"):
        (tmp_path / "Documents" / shell / "Modules/PSFzf").mkdir(parents=True)
    (tmp_path / "Discord").mkdir()
    mouse = tmp_path / ".local/bin/AutoHideMouseCursor/AutoHideMouseCursor.exe"
    mouse.parent.mkdir(parents=True)
    mouse.touch()
    (tmp_path / "chezmoi.ps1").write_text(r"""
if ($args[0] -eq 'execute-template') {
    if ($args[1] -match 'components') { $env:TEST_COMPONENTS } else { $env:TEST_PROFILE }
} elseif ($args[0] -eq 'init') {
    Set-Content "$env:USERPROFILE\selection" $env:DOTFILES_COMPONENTS
} elseif ($args[0] -eq 'apply') {
    Set-Content "$env:USERPROFILE\applied" 'ok'
    exit $env:TEST_EXIT
}
exit 0
""")
    for cmd in ("git", "VencordInstallerCli"):
        (tmp_path / f"{cmd}.cmd").write_text('@echo off\necho %~n0 %* >> "%USERPROFILE%\\calls.txt"\nexit /b 0\n')
    (tmp_path / "scoop.cmd").write_text(
        '@echo off\nif "%1"=="export" echo {"apps":[]}\necho scoop %* >> "%USERPROFILE%\\calls.txt"\nexit /b 0\n'
    )
    return {
        **os.environ, "PATH": str(tmp_path), "USERPROFILE": str(tmp_path), "LOCALAPPDATA": str(tmp_path),
        "APPDATA": str(tmp_path), "DOTFILES_PROFILE": "", "TEST_PROFILE": "work", "TEST_EXIT": "0",
        "DOTFILES_COMPONENTS": "", "TEST_COMPONENTS": "full",
    }


@pytest.mark.parametrize("profile", ["personal", "work"])
def test_bootstrap_respects_persisted_profile(tmp_path, isolated_bootstrap, profile):
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1", "-SkipExtensions"],
        env={**isolated_bootstrap, "TEST_PROFILE": profile}, capture_output=True, timeout=25,
    )
    assert res.returncode == 0, res.stderr
    calls = (tmp_path / "calls.txt").read_text().lower()
    assert "scoop install main/7zip" in calls
    assert ("vencord-installer-cli" in calls) == (profile == "personal")
    assert ("vencordinstallercli -install" in calls) == (profile == "personal")
    assert (tmp_path / "Vencord/settings/settings.json").exists() == (profile == "personal")


def test_bootstrap_stops_on_apply_failure(tmp_path, isolated_bootstrap):
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1", "-SkipPackages", "-SkipExtensions"],
        env={**isolated_bootstrap, "TEST_PROFILE": "personal", "TEST_EXIT": "7"}, capture_output=True, timeout=15,
    )
    assert res.returncode == 7
    assert b"Bootstrap complete" not in res.stdout
    assert not (tmp_path / "Vencord").exists()


def test_bootstrap_filters_personal_packages_and_extras_by_saved_selection(tmp_path, isolated_bootstrap):
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1"],
        env={**isolated_bootstrap, "TEST_PROFILE": "personal", "TEST_COMPONENTS": "git,neovim"},
        capture_output=True, timeout=25,
    )
    assert res.returncode == 0, res.stderr
    calls = (tmp_path / "calls.txt").read_text().lower()
    assert "scoop install main/7zip" in calls
    assert "vencord" not in calls
    assert not (tmp_path / "Vencord").exists()
    assert (tmp_path / "applied").exists()
    assert b"Windhawk" not in res.stdout and b"extensions" not in res.stdout


@pytest.mark.parametrize("requested", ["typo", "full,git", "git,,neovim", "git"])
def test_bootstrap_refuses_invalid_or_conflicting_selection_before_changes(tmp_path, isolated_bootstrap, requested):
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1",
         "-Components", requested],
        env=isolated_bootstrap, capture_output=True, timeout=25,
    )
    assert res.returncode != 0
    assert b"components" in (res.stdout + res.stderr).lower()
    assert not (tmp_path / "calls.txt").exists()
    assert not (tmp_path / "applied").exists()


def test_first_init_receives_selection_and_uses_it_for_apply(tmp_path, isolated_bootstrap):
    (tmp_path / ".local/share/chezmoi/.git").rmdir()
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1",
         "-Components", "git,neovim", "-SkipPackages"],
        env={**isolated_bootstrap, "TEST_COMPONENTS": "git,neovim"}, capture_output=True, timeout=25,
    )
    assert res.returncode == 0, res.stderr
    assert (tmp_path / "selection").read_text().strip() == "git,neovim"
    assert (tmp_path / "applied").exists()


def test_component_resolution_expands_dependencies_and_csv_arrays():
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command",
         "& ./scripts/resolve-components.ps1 -Components ' Neovim ,git', 'git' | ConvertTo-Json"],
        cwd=REPO_ROOT, capture_output=True, check=True, timeout=15,
    )
    plan = json.loads(res.stdout)
    assert plan["Requested"] == "neovim,git"
    assert set(plan["Names"]) == {"core", "neovim", "cli", "git"}
    assert {"7zip", "chezmoi", "neovim", "bat", "gh"} <= set(plan["Scoop"])
    assert "glazewm" not in plan["Scoop"] and not plan["Winget"]


def test_terminal_dry_run_expands_dependencies_without_install(tmp_path, isolated_bootstrap):
    res = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1",
         "-DryRun", "-Components", "terminal"],
        env=isolated_bootstrap, capture_output=True, timeout=25,
    )
    assert res.returncode == 0, res.stderr
    assert all(item in res.stdout.lower() for item in (b"powershell", b"wezterm", b"starship", b"core"))
    assert b"Windhawk" not in res.stdout and b"Vencord" not in res.stdout
    assert not (tmp_path / "calls.txt").exists()
    assert not (tmp_path / "applied").exists()


def test_dry_run_honors_saved_work_policy(tmp_path, isolated_bootstrap):
    result = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", REPO_ROOT / "bootstrap.ps1", "-DryRun"],
        env=isolated_bootstrap, capture_output=True, timeout=20, check=True,
    )
    assert b"discord" not in result.stdout.lower()
    assert not (tmp_path / "applied").exists()


def test_windows_lock_covers_exact_manifest_set():
    config = REPO_ROOT / "home/dot_config"
    lock = json.loads((config / "packages/windows.lock.json").read_text(encoding="utf-8"))
    scoop = json.loads((config / "scoop/packages.json").read_text(encoding="utf-8"))
    winget = json.loads((config / "packages/winget.json").read_text(encoding="utf-8"))
    assert set(lock["scoop"]) == {f"{app['Source']}/{app['Name']}" for app in scoop["apps"]}
    assert set(lock["winget"]) == {pkg["PackageIdentifier"] for src in winget["Sources"] for pkg in src["Packages"]}
    for manager in ("scoop", "winget"):
        assert all(re.fullmatch(r"[0-9][A-Za-z0-9._+-]*", version) for version in lock[manager].values())


@pytest.fixture
def locked_machine(tmp_path, isolated_bootstrap):
    repo = tmp_path / ".local/share/chezmoi"
    shutil.copy2(REPO_ROOT / "bootstrap.ps1", repo)
    packages = repo / "home/dot_config/packages"
    packages.mkdir()
    script = REPO_ROOT / "scripts/restore-packages.ps1"
    if script.exists():
        shutil.copy2(script, repo / "scripts")
        shutil.copy2(REPO_ROOT / "scripts/bootstrap/restore-packages.ps1", repo / "scripts/bootstrap")
    lock = {"scoop": {"main/7zip": "26.00", "main/vencord-installer-cli": "1.5.2"}, "winget": {"Demo.App": "1.2.3"}}
    (packages / "windows.lock.json").write_text(json.dumps(lock))
    (packages / "winget.json").write_text(json.dumps({"Sources": [{"Packages": [{"PackageIdentifier": "Demo.App"}]}]}))
    (tmp_path / "scoop.cmd").unlink()
    (tmp_path / "scoop.ps1").write_text(r"""
if ($args[0] -in 'list', 'export') {
    $apps = @()
    if (Test-Path "$env:USERPROFILE\seven") {
        $apps += [pscustomobject]@{ Name = '7zip'; Version = (Get-Content "$env:USERPROFILE\seven"); Info = $env:TEST_INFO }
    }
    if ($args[0] -eq 'list') {
        if (-not $apps) { exit 1 }
        $apps
    } else { @{ apps = $apps } | ConvertTo-Json -Depth 4 -Compress }
} elseif ($args[0] -eq 'install') {
    Add-Content "$env:USERPROFILE\calls.txt" "scoop $args"
    if ($args[1] -eq 'main/7zip@26.00') { Set-Content "$env:USERPROFILE\seven" '26.00' }
}
exit 0
""")
    (tmp_path / "winget.ps1").write_text(r"""
if ($args[0] -eq 'list') {
    if (-not (Test-Path "$env:USERPROFILE\demo")) { exit -1978335212 }
    Write-Output 'App Demo.App 1.2.3'
    exit 0
}
Add-Content "$env:USERPROFILE\calls.txt" "winget $args"
if ($env:TEST_FAIL_WINGET) { exit 5 }
Set-Content "$env:USERPROFILE\demo" 'ok'
exit 0
""")

    def run(checkout=repo, **env):
        return subprocess.run(
            [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", checkout / "bootstrap.ps1", "-LockedPackages", "-SkipExtras", "-SkipExtensions"],
            env={**isolated_bootstrap, **env}, capture_output=True, timeout=25,
        )

    return run


def test_standalone_restore_uses_saved_partial_selection(tmp_path, locked_machine, isolated_bootstrap):
    repo = tmp_path / ".local/share/chezmoi"
    result = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", repo / "scripts/restore-packages.ps1",
         "-ProfileName", "work"],
        env={**isolated_bootstrap, "TEST_COMPONENTS": "git"}, capture_output=True, timeout=20,
    )
    assert result.returncode == 2, result.stderr
    assert b"7zip" in result.stdout and b"Demo.App" not in result.stdout
    assert not (tmp_path / "calls.txt").exists()


def test_locked_bootstrap_filters_persisted_components(tmp_path, locked_machine):
    result = locked_machine(TEST_COMPONENTS="git", TEST_PROFILE="personal")
    assert result.returncode == 0, result.stderr
    calls = (tmp_path / "calls.txt").read_text()
    assert "main/7zip@26.00" in calls
    assert "Demo.App" not in calls and "vencord" not in calls.lower()


def test_locked_bootstrap_retries_partial_install_and_preserves_versions(tmp_path, locked_machine):
    first = locked_machine(TEST_FAIL_WINGET="1")
    assert first.returncode != 0
    assert b"Bootstrap complete" not in first.stdout
    calls = tmp_path / "calls.txt"
    assert calls.exists(), first.stderr
    initial = calls.read_text()
    assert "scoop install main/7zip@26.00" in initial
    assert "vencord" not in initial.lower()
    assert "winget install --id Demo.App" in initial and "--version 1.2.3" in initial
    retry = locked_machine()
    assert retry.returncode == 0, retry.stderr
    assert locked_machine().returncode == 0
    assert calls.read_text().count("scoop install") == 1
    assert calls.read_text().count("winget install") == 2


def test_locked_bootstrap_installs_7zip_before_git(tmp_path, locked_machine):
    lock = tmp_path / ".local/share/chezmoi/home/dot_config/packages/windows.lock.json"
    data = json.loads(lock.read_text())
    data["scoop"]["main/git"] = "2.56.1.2"
    lock.write_text(json.dumps(data))
    (tmp_path / "git.cmd").unlink()
    result = locked_machine()
    assert result.returncode == 0, result.stderr
    calls = (tmp_path / "calls.txt").read_text().splitlines()
    assert calls[:2] == ["scoop install main/7zip@26.00", "scoop install main/git@2.56.1.2"]
    assert len(calls) == 3


def test_locked_bootstrap_rejects_a_different_checkout_lock(tmp_path, locked_machine):
    archive = tmp_path / "archive"
    shutil.copytree(tmp_path / ".local/share/chezmoi", archive)
    lock = archive / "home/dot_config/packages/windows.lock.json"
    data = json.loads(lock.read_text())
    data["scoop"]["main/7zip"] = "25.00"
    lock.write_text(json.dumps(data))
    result = locked_machine(checkout=archive)
    assert result.returncode != 0
    assert b"windows.lock.json" in result.stdout + result.stderr
    assert not (tmp_path / "calls.txt").exists()


def test_locked_bootstrap_refuses_partial_scoop_package(tmp_path, locked_machine):
    (tmp_path / "seven").write_text("26.00")
    result = locked_machine(TEST_INFO="Install failed")
    assert result.returncode != 0
    assert not (tmp_path / "calls.txt").exists()


def test_locked_bootstrap_refuses_drift_before_install(tmp_path, locked_machine):
    (tmp_path / "seven").write_text("25.00")
    result = locked_machine()
    assert result.returncode != 0
    assert b"7zip" in result.stdout + result.stderr
    assert not (tmp_path / "calls.txt").exists()


def test_locked_bootstrap_refuses_incomplete_lock(tmp_path, locked_machine):
    lock = tmp_path / ".local/share/chezmoi/home/dot_config/packages/windows.lock.json"
    lock.write_text('{"scoop":{"main/7zip":"26.00"},"winget":{}}')
    result = locked_machine()
    assert result.returncode != 0
    assert b"Demo.App" in result.stdout + result.stderr
    assert not (tmp_path / "calls.txt").exists()


@pytest.mark.parametrize("profile", ["personal", "work"])
def test_package_hook_respects_profile(tmp_path, isolated_bootstrap, profile):
    hook = REPO_ROOT / "home/.chezmoiscripts/run_onchange_before_05_install-packages.ps1.tmpl"
    script = tmp_path / "packages.ps1"
    rendered = subprocess.run(
        ["chezmoi", "execute-template", "--source", REPO_ROOT, "--working-tree", REPO_ROOT,
         "--override-data", json.dumps({"auto_sync_packages": True, "profile": profile}), "--file", hook],
        capture_output=True, timeout=10, check=True,
    )
    script.write_bytes(rendered.stdout)
    env = {**isolated_bootstrap, "DOTFILES_SKIP_PACKAGES": ""}
    subprocess.run([shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", script],
                   env=env, capture_output=True, check=True, timeout=25)
    calls = (tmp_path / "calls.txt").read_text().lower()
    assert "scoop install main/7zip" in calls
    assert ("vencord-installer-cli" in calls) == (profile == "personal")


def test_recursive_deploy_hashes_include_nested_changes_and_renames(tmp_path):
    for name in ("home", "extras"):
        shutil.copytree(REPO_ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(REPO_ROOT / ".chezmoiroot", tmp_path)
    shutil.copytree(REPO_ROOT / "tools/copyq", tmp_path / "tools/copyq")
    hook = tmp_path / "home/.chezmoiscripts/run_onchange_after_10_deploy-extras.ps1.tmpl"

    def render():
        return subprocess.run(
            ["chezmoi", "execute-template", "--source", tmp_path, "--working-tree", tmp_path, "--file", hook],
            capture_output=True, check=True, timeout=10,
        ).stdout

    before = render()
    css = tmp_path / "extras/zen/profile/chrome/Nebula/Nebula.css"
    css.write_bytes(css.read_bytes() + b"\n")
    after = render()
    assert after != before
    for folder in ("zen/profile/chrome", "mpv", "sioyek", "flow-launcher/Plugins/KeybindCheatsheet"):
        new = tmp_path / "extras" / folder / "nested/deeper/new.txt"
        new.parent.mkdir(parents=True)
        new.write_bytes(b"test")
        added = render()
        assert added != after
        new.rename(new.with_name("renamed.txt"))
        after = render()
        assert after != added
        assert after == render()


def test_scoop_and_winget_manifests_are_valid_and_deduplicated():
    scoop_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    scoop_data = json.loads(scoop_path.read_text(encoding="utf-8"))
    names = [app["Name"] for app in scoop_data["apps"]]
    assert len(names) == len(set(names)), "Duplicate package names in scoop/packages.json"
    assert len(names) >= 50

    winget_path = REPO_ROOT / "home" / "dot_config" / "packages" / "winget.json"
    wg_data = json.loads(winget_path.read_text(encoding="utf-8"))
    assert "winget-packages.schema.2.0.json" in wg_data["$schema"]
    ids = [pkg["PackageIdentifier"] for src in wg_data["Sources"] for pkg in src["Packages"]]
    assert len(ids) == len(set(ids)), "Duplicate PackageIdentifier in packages/winget.json"
    for required in ("AmN.yasb", "karlstav.cava", "jtroo.kanata_gui"):
        assert required in ids

    dsc_path = REPO_ROOT / "home" / "dot_config" / "packages" / "configuration.dsc.yaml"
    assert dsc_path.is_file(), "Missing declarative WinGet DSC manifest"
    dsc_text = dsc_path.read_text(encoding="utf-8")
    assert "configuration-dsc-schema/0.2" in dsc_text
    assert "Microsoft.Windows.Developer/DeveloperMode" in dsc_text
    for pkg_id in ids:
        assert f"id: {pkg_id}" in dsc_text, f"WinGet DSC manifest missing package {pkg_id}"


def test_package_sync_hook_renders_and_validates_opt_in():
    hook = REPO_ROOT / "home" / ".chezmoiscripts" / "run_onchange_before_05_install-packages.ps1.tmpl"
    assert hook.is_file()
    raw = hook.read_text(encoding="utf-8")
    assert "dot_config/scoop/packages.json" in raw
    assert "dot_config/packages/winget.json" in raw

    chezmoi = shutil.which("chezmoi")
    if not chezmoi:
        return

    for flag, expected in ((False, "$autoSyncEnabled = $false"), (True, "$autoSyncEnabled = $true")):
        res = subprocess.run(
            [
                chezmoi,
                "execute-template",
                "--source",
                str(REPO_ROOT),
                "--working-tree",
                str(REPO_ROOT),
                "--override-data",
                json.dumps({"auto_sync_packages": flag}),
            ],
            input=raw,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert res.returncode == 0, res.stderr
        assert expected in res.stdout


def test_chezmoiignore_excludes_personal_ai_rules_for_forks_only():
    chezmoi = shutil.which("chezmoi")
    if not chezmoi:
        return

    raw = (REPO_ROOT / "home" / ".chezmoiignore").read_text(encoding="utf-8")

    def render(override: dict) -> str:
        res = subprocess.run(
            [
                chezmoi,
                "execute-template",
                "--source",
                str(REPO_ROOT),
                "--working-tree",
                str(REPO_ROOT),
                "--override-data",
                json.dumps(override),
            ],
            input=raw,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert res.returncode == 0, res.stderr
        return res.stdout

    assert ".gemini/config/rules/**" not in render({"github_user": "httpSnooow"})
    assert ".github/copilot/**" not in render({"github_user": "httpSnooow"})
    assert ".gemini/config/rules/**" in render({"github_user": "fork-user"})
    assert ".github/copilot/**" in render({"github_user": "fork-user"})
    assert ".gemini/config/rules/**" not in render({"github_user": "fork-user", "include_personal_ai_rules": True})
    assert ".github/copilot/**" not in render({"github_user": "fork-user", "include_personal_ai_rules": True})
    assert ".gemini/config/rules/**" in render({"github_user": "httpSnooow", "include_personal_ai_rules": False})
    assert ".github/copilot/**" in render({"github_user": "httpSnooow", "include_personal_ai_rules": False})
    assert "AppData/Roaming/Vencord/**" in render({"profile": "work"})
    assert "AppData/Roaming/Vencord/**" not in render({"profile": "personal"})
    assert not (REPO_ROOT / "home" / "dot_claude" / "settings.json").exists(), (
        "Ignored machine-local .claude/settings.json should not be tracked under home/"
    )


def test_ci_hardening_and_community_health_files():
    assert (REPO_ROOT / "SECURITY.md").is_file()
    assert (REPO_ROOT / "CODE_OF_CONDUCT.md").is_file()
    assert (REPO_ROOT / ".PSScriptAnalyzerSettings.psd1").is_file()
    assert (REPO_ROOT / "scripts" / "lint_powershell.ps1").is_file()
    assert (REPO_ROOT / "docs" / "troubleshooting.md").is_file()
    assert (REPO_ROOT / "docs" / "adr" / "0001-native-csc-glzr-monorepo.md").is_file()

    ci = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read" in ci
    assert "scripts/lint_powershell.ps1" in ci
    assert "scripts/verify_e2e_apply.py" in ci
    assert "lint-and-security:" in ci
    assert "verify-powershell-and-csharp:" in ci
    assert "verify-python-and-e2e:" in ci
    assert (REPO_ROOT / "scripts" / "verify_e2e_apply.py").is_file()

    release_wf = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "permissions:\n  contents: read" in release_wf

    # Every `uses:` action across all workflows must be pinned to a full 40-char commit SHA
    for wf_name, wf_text in (("ci.yml", ci), ("release.yml", release_wf)):
        uses_refs = re.findall(r"uses:\s*([^\s#]+)", wf_text)
        assert uses_refs, f"No actions found in {wf_name}"
        for ref in uses_refs:
            assert re.match(r"^[^@]+@[0-9a-f]{40}$", ref), f"{wf_name} action not pinned to 40-char SHA: {ref}"

    dep = (REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert 'package-ecosystem: "github-actions"' in dep
    assert 'package-ecosystem: "pip"' in dep
