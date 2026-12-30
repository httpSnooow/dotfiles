"""Discover and run all C# unit test suites (build.ps1 -Test) for GlazeWM daemons/helpers."""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def find_glzr_roots() -> list[pathlib.Path]:
    """Return directories containing GlazeWM daemon/helper projects."""
    candidates = [
        REPO_ROOT / "tools" / "glzr",
        REPO_ROOT / "home" / "dot_glzr",
    ]
    return [p for p in candidates if p.is_dir()]


def discover_test_projects() -> list[pathlib.Path]:
    """Return sorted project directories that have both build.ps1 and tests/RunTests.cs."""
    projects: list[pathlib.Path] = []
    seen: set[str] = set()
    for root in find_glzr_roots():
        for build_ps1 in sorted(root.glob("*/build.ps1")):
            proj = build_ps1.parent
            if proj.name in seen:
                continue
            if (proj / "tests" / "RunTests.cs").is_file():
                seen.add(proj.name)
                projects.append(proj)
    return projects


def cleanup_test_artifacts(proj: pathlib.Path) -> None:
    """Remove temporary compiled test binaries so the source tree stays spotless."""
    tests_dir = proj / "tests"
    for pattern in ("*.exe", "*.pdb"):
        for artifact in tests_dir.glob(pattern):
            artifact.unlink(missing_ok=True)


def main() -> int:
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        print("ERROR: PowerShell (pwsh/powershell) not found in PATH.", file=sys.stderr)
        return 1

    csc = pathlib.Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    if not csc.is_file():
        print(f"ERROR: .NET Framework csc.exe not found at {csc}", file=sys.stderr)
        return 1

    projects = discover_test_projects()
    if not projects:
        print("ERROR: No C# test projects discovered.", file=sys.stderr)
        return 1

    failed: list[str] = []
    print(f"Running {len(projects)} C# test suite(s)...")
    for proj in projects:
        build_script = proj / "build.ps1"
        try:
            res = subprocess.run(
                [pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(build_script), "-Test"],
                cwd=str(proj),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        finally:
            cleanup_test_artifacts(proj)

        if res.returncode == 0:
            summary = next((line.strip() for line in reversed(res.stdout.splitlines()) if line.strip()), "passed")
            print(f"  [PASS] {proj.name:<22} ({summary})")
        else:
            failed.append(proj.name)
            print(f"  [FAIL] {proj.name} (exit {res.returncode})", file=sys.stderr)
            if res.stdout.strip():
                print(res.stdout, file=sys.stderr)
            if res.stderr.strip():
                print(res.stderr, file=sys.stderr)

    if failed:
        print(f"\nFAILED {len(failed)}/{len(projects)} C# suite(s): {', '.join(failed)}", file=sys.stderr)
        return 1

    print(f"\nOK: All {len(projects)}/{len(projects)} C# test suites passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
