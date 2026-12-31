"""Tests for declarative package manifests, CI hardening, and community health invariants."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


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
