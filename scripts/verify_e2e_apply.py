"""Verify bootstrap dry-run, profile idempotency and the isolated package hook with chezmoi."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def run_cmd(cmd: list[str], env: dict[str, str] | None = None, cwd: pathlib.Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=60,
    )


def verify_bootstrap_dry_run(pwsh: str) -> None:
    res = run_cmd([pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(REPO_ROOT / "bootstrap.ps1"), "-DryRun"])
    if res.returncode != 0:
        raise RuntimeError(f"bootstrap.ps1 -DryRun failed (exit {res.returncode})")
    for marker in ("Dry-run complete", "packages.json", "winget.json", "chezmoi apply"):
        if marker not in res.stdout:
            raise RuntimeError(f"Missing expected marker '{marker}' in bootstrap.ps1 -DryRun output")
    print("  [PASS] bootstrap.ps1 -DryRun")


def profile_env(root: pathlib.Path) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith(("DOTFILES_", "CHEZMOI_"))}
    env.update(
        USERPROFILE=str(root / "home"),
        HOME=str(root / "home"),
        LOCALAPPDATA=str(root / "local"),
        APPDATA=str(root / "roaming"),
        TEMP=str(root),
        TMP=str(root),
    )
    return env


def chezmoi_args(root: pathlib.Path, source: pathlib.Path) -> list[str]:
    return [
        "--source", str(source),
        "--destination", str(root / "home"),
        "--config", str(root / "chezmoi.toml"),
        "--persistent-state", str(root / "chezmoistate.boltdb"),
        "--cache", str(root / "cache"),
        "--no-tty",
    ]


def snapshot(dest: pathlib.Path) -> dict[pathlib.Path, bytes]:
    return {path.relative_to(dest): hashlib.sha256(path.read_bytes()).digest() for path in dest.rglob("*") if path.is_file()}


def verify_chezmoi_apply_mode(chezmoi: str, label: str, extra_env: dict[str, str], expect_ai_rules: bool) -> None:
    with tempfile.TemporaryDirectory(prefix=f"chezmoi-e2e-{label}-") as tmp:
        root = pathlib.Path(tmp)
        dest = root / "home"
        dest.mkdir()
        env = profile_env(root)
        env.update(extra_env)
        args = [*chezmoi_args(root, REPO_ROOT), "--exclude", "scripts,externals"]
        res = run_cmd([chezmoi, "init", "--apply", "--force", *args], env=env)
        if res.returncode != 0:
            raise RuntimeError(f"chezmoi E2E apply ({label}) failed (exit {res.returncode})")

        required_files = [
            ".wezterm.lua",
            ".gitconfig",
            ".gitignore_global",
            ".ssh/config",
            ".glzr/glazewm/config.yaml",
            ".config/yasb/config.yaml",
            ".config/starship.toml",
            ".config/colors/palette.yaml",
            "Documents/PowerShell/Microsoft.PowerShell_profile.ps1",
            "Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1",
        ]
        for rel in required_files:
            if not (dest / rel).is_file():
                raise RuntimeError(f"E2E ({label}): expected materialized file missing: {rel}")

        gitconfig = (dest / ".gitconfig").read_text(encoding="utf-8")
        expected_name = extra_env["DOTFILES_GIT_NAME"]
        expected_email = extra_env["DOTFILES_GIT_EMAIL"]
        if f"name = {expected_name}" not in gitconfig or f"email = {expected_email}" not in gitconfig:
            raise RuntimeError(f"E2E ({label}): .gitconfig did not render expected identity")
        git_exe = shutil.which("git")
        if git_exe:
            gc_res = run_cmd([git_exe, "config", "--file", str(dest / ".gitconfig"), "--list"])
            if gc_res.returncode != 0:
                raise RuntimeError(f"E2E ({label}): rendered .gitconfig failed git config parse (exit {gc_res.returncode})")

        # Machine profile (personal vs work) gating
        profile = extra_env.get("DOTFILES_PROFILE", "personal")
        vencord_theme = dest / "AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"
        if profile == "work":
            if ".gitconfig.work" not in gitconfig:
                raise RuntimeError(f"E2E ({label}): work profile missing ~/.gitconfig.work include")
            if vencord_theme.exists():
                raise RuntimeError(f"E2E ({label}): Vencord theme should be excluded on work profile")
        else:
            if ".gitconfig.work" in gitconfig:
                raise RuntimeError(f"E2E ({label}): personal profile unexpectedly included ~/.gitconfig.work")
            if not vencord_theme.is_file():
                raise RuntimeError(f"E2E ({label}): Vencord theme missing on personal profile")

        # Parameterized Fastfetch & Zen Startpage identity
        expected_prompt_user = extra_env["DOTFILES_PROMPT_USER"]
        expected_github_user = extra_env["DOTFILES_GITHUB_USER"]
        fastfetch_cfg = (dest / ".config/fastfetch/config.jsonc").read_text(encoding="utf-8")
        if f"{expected_prompt_user}" not in fastfetch_cfg or f"{expected_github_user}" not in fastfetch_cfg:
            raise RuntimeError(f"E2E ({label}): fastfetch config did not render expected identity")
        zen_startpage = (dest / ".config/zen/startpage/index.html").read_text(encoding="utf-8")
        if f"~/zen — {expected_github_user}" not in zen_startpage or f">{expected_prompt_user}<" not in zen_startpage:
            raise RuntimeError(f"E2E ({label}): zen startpage did not render expected identity")

        # Ignored files must never materialize into destination $HOME
        for ignored_rel in (
            "AppData/Roaming/Code/User/extensions.json",
            "AppData/Roaming/Antigravity IDE/User/extensions.json",
            ".claude/settings.json",
        ):
            if (dest / ignored_rel).exists():
                raise RuntimeError(f"E2E ({label}): ignored file unexpectedly materialized: {ignored_rel}")

        # Personal AI rules & Copilot instructions gating
        ai_paths = [
            dest / ".gemini/config/rules/seguranca.md",
            dest / ".gemini/config/skills/windows-dotfiles-setup/SKILL.md",
            dest / ".github/copilot/copilot-instructions.md",
        ]
        for p in ai_paths:
            if expect_ai_rules and not p.is_file():
                raise RuntimeError(f"E2E ({label}): expected personal AI file missing when opt-in enabled: {p.relative_to(dest)}")
            if not expect_ai_rules and p.exists():
                raise RuntimeError(f"E2E ({label}): personal AI file leaked into fork destination: {p.relative_to(dest)}")

        before = snapshot(dest)
        res = run_cmd([chezmoi, "apply", *args], env=env)
        if res.returncode != 0:
            raise RuntimeError(f"E2E ({label}): reapply failed (exit {res.returncode})")
        after = snapshot(dest)
        if before != after:
            changed = sorted(str(key) for key in before.keys() | after.keys() if before.get(key) != after.get(key))
            raise RuntimeError(f"E2E ({label}): content drift on second apply: {changed[:10]}")
        res = run_cmd([chezmoi, "verify", *args], env=env)
        if res.returncode != 0:
            raise RuntimeError(f"E2E ({label}): chezmoi verify failed after second apply (exit {res.returncode})")
        print(f"  [PASS] chezmoi init --apply, apply & verify ({label}, ai_rules={expect_ai_rules}, {len(after)} files)")


def verify_component_selection(chezmoi: str) -> None:
    with tempfile.TemporaryDirectory(prefix="chezmoi-e2e-components-") as tmp:
        root = pathlib.Path(tmp)
        dest = root / "home"
        dest.mkdir()
        env = profile_env(root)
        args = [*chezmoi_args(root, REPO_ROOT), "--exclude", "scripts,externals"]

        def run(*command: str, **overrides: str) -> None:
            result = run_cmd([chezmoi, *command, *args], env={**env, **overrides})
            if result.returncode:
                raise RuntimeError(f"Selective install failed during {command[0]} (exit {result.returncode})")

        run("init", "--apply", "--force", DOTFILES_PROFILE="work", DOTFILES_COMPONENTS="git,discord",
            DOTFILES_GITHUB_USER="fork-test", DOTFILES_GIT_NAME="Component Test", DOTFILES_GIT_EMAIL="test@example.invalid")
        before = snapshot(dest)
        for path in (".gitconfig", ".gitignore_global", ".config/scoop/packages.json"):
            if not (dest / path).is_file():
                raise RuntimeError(f"Selective apply omitted {path}")
        allowed = (".config/scoop/", ".config/packages/", ".config/gh-dash/", "AppData/Local/lazygit/", "AppData/Roaming/GitHub CLI/")
        for path in before:
            if path.as_posix() not in {".gitconfig", ".gitignore_global"} and not path.as_posix().startswith(allowed):
                raise RuntimeError(f"Unexpected destination in Git selection: {path.as_posix()}")

        run("init", "--force")
        run("apply", "--force")
        if before != snapshot(dest) or ".gitconfig.work" not in (dest / ".gitconfig").read_text(encoding="utf-8"):
            raise RuntimeError("A second init changed the saved work profile or Git selection")
        run("init", "--force", DOTFILES_COMPONENTS="terminal,neovim")
        run("apply", "--force")
        expanded = snapshot(dest)
        wanted = [".wezterm.lua", ".config/starship.toml", "AppData/Local/nvim/init.lua",
                  "Documents/PowerShell/Microsoft.PowerShell_profile.ps1"]
        for path in wanted:
            if not (dest / path).is_file():
                raise RuntimeError(f"Terminal and Neovim selection omitted {path}")
        if any((dest / path).exists() for path in (".glzr", ".config/yasb", ".config/zen", "Pictures", ".gemini")):
            raise RuntimeError("Partial apply wrote unselected desktop or personal settings")
        run("apply", "--force")
        run("verify")
        if expanded != snapshot(dest):
            raise RuntimeError("Reapplying the saved terminal selection changed file contents")
        print(f"  [PASS] selective work profile (Git {len(before)} files, terminal + Neovim {len(expanded)} files)")


PACKAGE_STUBS = r"""
param([string]$Hook)
$ErrorActionPreference = "Stop"
function scoop {
    $global:LASTEXITCODE = 0
    if ("$args" -eq "bucket list") {
        return "extras","nerd-fonts","versions" | ForEach-Object { [pscustomobject]@{ Name = $_ } }
    }
    if ("$args" -eq "export") {
        if ($env:FAIL_INSTALL -eq "inventory") { $global:LASTEXITCODE = 1; return }
        $apps = @([pscustomobject]@{ Name = "git"; Version = "1.0"; Info = "Held package" })
        if ($env:FAIL_INSTALL -eq "incomplete") {
            $apps += [pscustomobject]@{ Name = "7zip"; Version = "1.0"; Info = "Install failed" }
        } elseif (Test-Path -LiteralPath $env:SCOOP_7ZIP) {
            $apps += [pscustomobject]@{ Name = "7zip"; Version = "1.0"; Info = "" }
        }
        return @{ apps = $apps } | ConvertTo-Json -Depth 4 -Compress
    }
    if ($args[0] -eq "install") {
        Add-Content $env:PACKAGE_LOG "scoop $($args[1])"
        if ($env:FAIL_INSTALL -eq "scoop") { $global:LASTEXITCODE = 1 }
        elseif ($args[1] -eq "main/7zip") { Set-Content $env:SCOOP_7ZIP "1.0" }
        return
    }
    throw "Unexpected Scoop invocation"
}
function winget {
    $global:LASTEXITCODE = 0
    if ($args[0] -eq "list") { return }
    if ($args[0] -ne "install") { throw "Unexpected WinGet invocation" }
    Add-Content $env:PACKAGE_LOG "winget $($args[2])"
    if ($env:FAIL_INSTALL -eq "winget") { $global:LASTEXITCODE = 1 }
}
Add-Content $env:PACKAGE_LOG "hook"
& $Hook
if (-not $?) { exit 1 }
"""


def verify_package_hook(chezmoi: str, pwsh: str) -> None:
    with tempfile.TemporaryDirectory(prefix="chezmoi-e2e-packages-") as tmp:
        root = pathlib.Path(tmp)
        source = root / "source"
        scripts = source / ".chezmoiscripts"
        scripts.mkdir(parents=True)
        hook = "run_onchange_before_05_install-packages.ps1.tmpl"
        shutil.copyfile(REPO_ROOT / "home" / ".chezmoiscripts" / hook, scripts / hook)
        templates = source / ".chezmoitemplates"
        templates.mkdir()
        for name in ("components.json", "selected-components"):
            shutil.copyfile(REPO_ROOT / "home/.chezmoitemplates" / name, templates / name)
        scoop = source / "dot_config/scoop/packages.json"
        winget = source / "dot_config/packages/winget.json"
        scoop.parent.mkdir(parents=True)
        winget.parent.mkdir(parents=True)
        scoop.write_text(
            '{"apps":[{"Name":"git","Source":"main"},{"Name":"7zip","Source":"main"},'
            '{"Name":"bat","Source":"main","Profile":"work"}]}',
            encoding="utf-8",
        )
        winget.write_text('{"Sources":[{"Packages":[]}]}', encoding="utf-8")
        wrapper = root / "packages.ps1"
        wrapper.write_text(PACKAGE_STUBS, encoding="utf-8")
        interpreter_args = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)]
        cfg = root / "chezmoi.toml"
        interpreter = f"[interpreters.ps1]\ncommand = {json.dumps(pwsh)}\nargs = {json.dumps(interpreter_args)}\n"
        cfg.write_text(interpreter, encoding="utf-8")
        log = root / "packages.log"
        env = profile_env(root)
        env.update(PATH=str(root), PACKAGE_LOG=str(log), SCOOP_7ZIP=str(root / "7zip-installed"))
        (root / "home").mkdir()
        cmd = [chezmoi, "apply", *chezmoi_args(root, source)]

        def apply(step: str, expected: list[str], fail: str = "") -> None:
            log.write_text("", encoding="utf-8")
            res = run_cmd(cmd, env={**env, "FAIL_INSTALL": fail}, cwd=root)
            events = log.read_text(encoding="utf-8").splitlines()
            if bool(res.returncode) != bool(fail):
                raise RuntimeError(f"Hook 05 ({step}): unexpected exit {res.returncode}")
            if events != expected:
                raise RuntimeError(f"Hook 05 ({step}): events {events}, expected {expected}")

        apply("default opt-out", ["hook"])
        cfg.write_text(interpreter + "[data]\nauto_sync_packages = true\n", encoding="utf-8")
        apply("incomplete Scoop package", ["hook"], fail="incomplete")
        apply("failed Scoop inventory", ["hook"], fail="inventory")
        apply("failed Scoop install", ["hook", "scoop main/7zip"], fail="scoop")
        apply("retry Scoop", ["hook", "scoop main/7zip"])
        apply("unchanged", [])
        winget.write_text('{"Sources":[{"Packages":[{"PackageIdentifier":"AmN.yasb"}]}]}', encoding="utf-8")
        changed = ["hook", "winget AmN.yasb"]
        apply("changed manifest, failed WinGet install", changed, fail="winget")
        apply("retry WinGet", changed)
        apply("unchanged after recovery", [])
        work = interpreter + '[data]\nauto_sync_packages = true\nprofile = "work"\n'
        cfg.write_text(work + 'components = "git"\n', encoding="utf-8")
        apply("selection excludes WinGet and bat", ["hook"])
        apply("unchanged selection", [])
        cfg.write_text(work + 'components = "cli"\n', encoding="utf-8")
        apply("selection enables bat", ["hook", "scoop main/bat"])
        print("  [PASS] run_onchange 05 (isolated Scoop & WinGet, opt-in, skip, failure, retry)")


def main() -> int:
    chezmoi = shutil.which("chezmoi")
    if not chezmoi:
        print("ERROR: chezmoi not found in PATH.", file=sys.stderr)
        return 1
    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        print("ERROR: pwsh/powershell not found in PATH.", file=sys.stderr)
        return 1

    print("Running E2E bootstrap & chezmoi apply verification...")
    try:
        verify_bootstrap_dry_run(pwsh)
        verify_chezmoi_apply_mode(
            chezmoi,
            label="fork-default",
            extra_env={
                "DOTFILES_PROFILE": "personal",
                "DOTFILES_GIT_NAME": "Fork Tester",
                "DOTFILES_GIT_EMAIL": "fork@example.com",
                "DOTFILES_PROMPT_USER": "fork",
                "DOTFILES_GITHUB_USER": "fork-user",
            },
            expect_ai_rules=False,
        )
        verify_chezmoi_apply_mode(
            chezmoi,
            label="opt-in-ai-rules",
            extra_env={
                "DOTFILES_PROFILE": "work",
                "DOTFILES_GIT_NAME": "Owner Tester",
                "DOTFILES_GIT_EMAIL": "owner@example.com",
                "DOTFILES_PROMPT_USER": "owner",
                "DOTFILES_GITHUB_USER": "fork-user",
                "DOTFILES_INCLUDE_PERSONAL_AI_RULES": "true",
            },
            expect_ai_rules=True,
        )
        verify_component_selection(chezmoi)
        verify_package_hook(chezmoi, pwsh)
    except subprocess.TimeoutExpired:
        print("ERROR: E2E command timed out.", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("\nOK: bootstrap dry-run, idempotent profiles, selective installs and package hook lifecycle passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
