"""Validation tests for the Zebar syszebar Rose Pine x Nebula preset and restore script."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ZEBAR_DIR = REPO_ROOT / "zebar"
PRESET_PATH = ZEBAR_DIR / "syszebar-preset.json"
SCRIPT_PATH = ZEBAR_DIR / "apply-syszebar-preset.ps1"
PALETTE_PATH = REPO_ROOT / "dot_config" / "colors" / "palette.yaml"


def _palette_hexes() -> set[str]:
    text = PALETTE_PATH.read_text(encoding="utf-8")
    return {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}


def test_syszebar_preset_uses_strict_palette_and_glazewm_gaps():
    text = PRESET_PATH.read_text(encoding="utf-8")
    preset = json.loads(text)

    allowed = _palette_hexes()
    used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
    assert used, "syszebar-preset.json must define explicit palette.yaml hex colors"
    assert used.issubset(allowed), f"Non-palette hex colors in syszebar preset: {used - allowed}"

    assert preset["syszebar-theme"] == "custom"
    assert preset["syszebar-custom-color"].lower() == "#1a1720"
    assert preset["syszebar-bar-style"] == "modular"
    assert preset["syszebar-bar-margins"]["modular"]["x"] == 10
    assert preset["syszebar-bar-margins"]["modular"]["top"] == 10
    assert preset["syszebar-typography"]["fontFamily"] == "JetBrains Mono"
    assert preset["syszebar-typography"]["textColor"].lower() == "#f8f2f5"


def test_apply_syszebar_preset_ps1_parses_and_is_wired():
    # Validate PowerShell syntax cleanly via AST parser
    ps_cmd = (
        "$errs = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{SCRIPT_PATH}', [ref]$null, [ref]$errs); "
        "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    proc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"PowerShell syntax error in apply-syszebar-preset.ps1: {proc.stderr}"

    ign = (REPO_ROOT / ".chezmoiignore").read_text(encoding="utf-8")
    assert "zebar/**" in ign

    bs = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "apply-syszebar-preset.ps1" in bs
