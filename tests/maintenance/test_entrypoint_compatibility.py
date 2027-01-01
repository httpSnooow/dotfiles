import importlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("domain, name", [
    ("verification", "run_csharp_tests"),
    ("media", "generate_assets"),
    ("palette", "palette_lib"),
    ("desktop", "yasb_bar"),
])
def test_legacy_import_preserves_module_state(domain, name):
    assert importlib.import_module(name) is importlib.import_module(f"{domain}.{name}")


def test_public_catalog_check_from_another_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, ROOT / "scripts/generate_catalog.py", "--check"],
        cwd=tmp_path, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("selection, expected", [("git", 0), ("unknown", 1)])
def test_resolver_forwards_named_arguments_and_errors(tmp_path, selection, expected):
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell required")
    result = subprocess.run(
        [pwsh, "-NoProfile", "-File", ROOT / "scripts/resolve-components.ps1",
         "-ProfileName", "work", "-Components", selection],
        cwd=tmp_path, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == expected, result.stderr
    if not expected:
        assert "git" in result.stdout and "glazewm" not in result.stdout


def test_powershell_entry_points_keep_named_parameters():
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell required")
    command = r"""
    $ErrorActionPreference = 'Stop'
    foreach ($entry in Get-ChildItem ./scripts -File -Filter *.ps1) {
        $name = $entry.Name.Replace("_", "-")
        $target = @(Get-ChildItem ./scripts/*/*.ps1 -File | Where-Object Name -eq $name)
        if ($target.Count -ne 1) { throw $entry.Name }
        if ($target[0].Directory.Name -eq 'media') { continue }
        $public = (Get-Command $entry.FullName).Parameters
        $actual = (Get-Command $target[0].FullName).Parameters
        if (($public.Keys -join ',') -ne ($actual.Keys -join ',')) { throw $entry.Name }
        foreach ($key in $actual.Keys) {
            if ($actual[$key].ParameterType -ne $public[$key].ParameterType) { throw $key }
        }
    }
    """
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=ROOT, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
