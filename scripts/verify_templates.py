"""Verify all chezmoi Go templates render cleanly and rendered PowerShell hooks parse cleanly."""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME_ROOT = REPO_ROOT / "home"


def find_templates() -> list[pathlib.Path]:
    """Find all renderable templates under home/ and extras/ (excluding reusable template partials)."""
    templates: list[pathlib.Path] = []
    chezmoiignore = HOME_ROOT / ".chezmoiignore"
    if chezmoiignore.is_file():
        templates.append(chezmoiignore)
    for tmpl in sorted(HOME_ROOT.rglob("*.tmpl")):
        rel_parts = tmpl.relative_to(HOME_ROOT).parts
        if rel_parts and rel_parts[0] == ".chezmoitemplates":
            continue
        templates.append(tmpl)
    extras_root = REPO_ROOT / "extras"
    if extras_root.is_dir():
        templates.extend(sorted(extras_root.rglob("*.tmpl")))
    return templates


def render_template(chezmoi: str, tmpl: pathlib.Path, extra_args: list[str] | None = None) -> tuple[int, str, str]:
    cmd = [
        chezmoi,
        "execute-template",
        "--source",
        str(REPO_ROOT),
        "--working-tree",
        str(REPO_ROOT),
        *(extra_args or []),
    ]
    res = subprocess.run(
        cmd,
        input=tmpl.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return res.returncode, res.stdout, res.stderr


def check_ps1_syntax(pwsh: str, rendered: str, label: str) -> str | None:
    with tempfile.NamedTemporaryFile("w", suffix=".ps1", encoding="utf-8", delete=False) as tmp:
        tmp.write(rendered)
        tmp_path = pathlib.Path(tmp.name)
    try:
        escaped = str(tmp_path).replace("'", "''")
        cmd = (
            "$e = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{escaped}', [ref]$null, [ref]$e); "
            "if ($e.Count -gt 0) { $e | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        res = subprocess.run(
            [pwsh, "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            return f"PowerShell syntax error in rendered {label}:\n{res.stderr}{res.stdout}"
        return None
    finally:
        tmp_path.unlink(missing_ok=True)


def main() -> int:
    chezmoi = shutil.which("chezmoi")
    if not chezmoi:
        print("ERROR: chezmoi not found in PATH.", file=sys.stderr)
        return 1
    pwsh = shutil.which("pwsh") or shutil.which("powershell")

    templates = find_templates()
    if not templates:
        print("ERROR: No .tmpl files found under home/.", file=sys.stderr)
        return 1

    failures: list[str] = []
    print(f"Validating {len(templates)} chezmoi template(s)...")
    for tmpl in templates:
        rel = tmpl.relative_to(REPO_ROOT).as_posix()
        extra = ["--init"] if tmpl.name == ".chezmoi.toml.tmpl" else []
        code, stdout, stderr = render_template(chezmoi, tmpl, extra)
        if code != 0:
            failures.append(f"{rel}: {stderr.strip()}")
            print(f"  [FAIL] {rel}: {stderr.strip()}", file=sys.stderr)
            continue

        if tmpl.name.endswith(".ps1.tmpl") and pwsh:
            ps_err = check_ps1_syntax(pwsh, stdout, rel)
            if ps_err:
                failures.append(ps_err)
                print(f"  [FAIL] {rel}: {ps_err}", file=sys.stderr)
                continue

        print(f"  [PASS] {rel}")

    if failures:
        print(f"\nFAILED {len(failures)}/{len(templates)} template(s).", file=sys.stderr)
        return 1

    print(f"\nOK: All {len(templates)}/{len(templates)} chezmoi templates rendered cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
