"""Exercise bootstrap downloads with local bytes and an isolated user profile."""

import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import zipfile

import pytest

BOOTSTRAP = pathlib.Path(__file__).resolve().parents[2] / "bootstrap.ps1"
SCOOP = "Install-Scoop"
CURSOR = "Install-AutoHideMouseCursor"

PROBE = r"""
$ErrorActionPreference = 'Stop'
$env:PSModulePath = Join-Path $PSHOME 'Modules'
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    $env:BOOTSTRAP, [ref]$null, [ref]$null
)
foreach ($fn in $ast.EndBlock.Statements) {
    if ($fn -is [System.Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($fn.Extent.Text))
    }
}
function Set-ExecutionPolicy { Set-Content (Join-Path $env:USERPROFILE 'policy') 'called' }
if ($env:INSTALL_FUNCTION -eq 'Install-Scoop') {
    function Get-Command { Test-Path -LiteralPath (Join-Path $env:USERPROFILE 'installed') }
} elseif ($env:SCENARIO -ne 'valid') {
    function Expand-Archive { Set-Content (Join-Path $env:USERPROFILE 'expanded') 'called' }
}
function Invoke-RestMethod { throw 'Unexpected request' }
function Invoke-WebRequest {
    [CmdletBinding()]
    param([string]$Uri, [string]$OutFile, [int]$TimeoutSec, [int]$OperationTimeoutSeconds, [switch]$UseBasicParsing)
    if ($PSVersionTable.PSVersion -ge [version]'7.4' -and $OperationTimeoutSeconds -ne 10) {
        throw 'Missing operation timeout'
    }
    if ($TimeoutSec -ne 10 -or -not $UseBasicParsing -or $Uri -notmatch $env:EXPECTED_URI) {
        throw 'Invalid download request'
    }
    Copy-Item -LiteralPath $env:FIXTURE -Destination $OutFile
    if ($env:SCENARIO -eq 'timeout') { throw 'Timeout' }
}
$global:LASTEXITCODE = 42
& $env:INSTALL_FUNCTION
"""


@pytest.mark.parametrize("shell", ["pwsh", "powershell"])
@pytest.mark.parametrize("installer", [SCOOP, CURSOR])
@pytest.mark.parametrize("scenario", ["valid", "tampered", "timeout", "incomplete"])
def test_bootstrap_only_consumes_verified_downloads(tmp_path, shell, installer, scenario):
    executable = shutil.which(shell)
    if not executable:
        pytest.skip(f"{shell} unavailable")

    fixture = tmp_path / "fixture"
    if installer == SCOOP:
        fixture.write_bytes(b"return\n" if scenario == "incomplete" else b"Set-Content (Join-Path $env:USERPROFILE 'installed') 'OK'\n")
        expected_uri = r"^https://raw\.githubusercontent\.com/ScoopInstaller/Install/[0-9a-f]{40}/install\.ps1$"
        target = tmp_path / "installed"
    else:
        with zipfile.ZipFile(fixture, "w") as archive:
            archive.writestr("other.txt" if scenario == "incomplete" else "AutoHideMouseCursor_x64.exe", b"OK")
        expected_uri = r"^https://www\.softwareok\.com/Download/AutoHideMouseCursor_x64\.zip$"
        target = tmp_path / ".local/bin/AutoHideMouseCursor/AutoHideMouseCursor.exe"

    source = BOOTSTRAP.read_text(encoding="utf-8-sig")
    digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
    prefix, section = source.split(f"function {installer} {{", 1)
    section, replacements = re.subn(r"\b[a-fA-F0-9]{64}\b", digest, section, count=1)
    assert replacements == 1, "Download requires a pinned hash"
    source = prefix + f"function {installer} {{" + section
    if scenario == "tampered":
        with fixture.open("ab") as stream:
            stream.write(b"\n")

    sandbox = tmp_path / "bootstrap.ps1"
    sandbox.write_text(source, encoding="utf-8-sig")
    stage = tmp_path / "temp"
    stage.mkdir()
    env = {
        **os.environ,
        "PATH": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "TEMP": str(stage),
        "TMP": str(stage),
        "INSTALL_FUNCTION": installer,
        "SCENARIO": scenario,
        "EXPECTED_URI": expected_uri,
        "BOOTSTRAP": str(sandbox),
        "FIXTURE": str(fixture),
    }
    result = subprocess.run(
        [executable, "-NoProfile", "-NonInteractive", "-Command", PROBE],
        cwd=tmp_path, env=env, capture_output=True, timeout=20,
    )
    assert result.returncode == int(installer == SCOOP and scenario != "valid"), result.stdout
    if scenario == "valid":
        assert target.exists() and target.read_bytes().strip() == b"OK", result.stdout
    else:
        assert not target.exists()
        assert installer.removeprefix("Install-").encode() in result.stdout
    if scenario in {"tampered", "timeout"}:
        assert not (tmp_path / "expanded").exists()
        assert not (tmp_path / "policy").exists()
    assert not list(stage.iterdir())
