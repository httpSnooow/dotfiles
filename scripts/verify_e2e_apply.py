"""End-to-end verification of `chezmoi init --apply` (fork & owner modes) and `bootstrap.ps1 -DryRun`."""

from __future__ import annotations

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
    )


def verify_bootstrap_dry_run(pwsh: str) -> None:
    res = run_cmd([pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(REPO_ROOT / "bootstrap.ps1"), "-DryRun"])
    if res.returncode != 0:
        raise RuntimeError(f"bootstrap.ps1 -DryRun failed (exit {res.returncode}):\n{res.stdout}\n{res.stderr}")
    for marker in ("Dry-run complete", "packages.json", "winget.json", "chezmoi apply"):
        if marker not in res.stdout:
            raise RuntimeError(f"Missing expected marker '{marker}' in bootstrap.ps1 -DryRun output:\n{res.stdout}")
    print("  [PASS] bootstrap.ps1 -DryRun")


def verify_chezmoi_apply_mode(chezmoi: str, label: str, extra_env: dict[str, str], expect_ai_rules: bool) -> None:
    with tempfile.TemporaryDirectory(prefix=f"chezmoi-e2e-{label}-") as tmp:
        root = pathlib.Path(tmp)
        dest = root / "home"
        cfg = root / "chezmoi.toml"
        state = root / "chezmoistate.boltdb"
        cache = root / "cache"
        dest.mkdir(parents=True, exist_ok=True)
        cache.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        # Clear any pre-existing DOTFILES_* overrides from the host environment
        for key in list(env):
            if key.startswith("DOTFILES_"):
                env.pop(key, None)
        env.update(extra_env)

        cmd = [
            chezmoi,
            "init",
            "--source",
            str(REPO_ROOT),
            "--destination",
            str(dest),
            "--config",
            str(cfg),
            "--persistent-state",
            str(state),
            "--cache",
            str(cache),
            "--apply",
            "--exclude",
            "scripts,externals",
            "--force",
        ]
        res = run_cmd(cmd, env=env)
        if res.returncode != 0:
            raise RuntimeError(f"chezmoi E2E apply ({label}) failed (exit {res.returncode}):\n{res.stdout}\n{res.stderr}")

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
            raise RuntimeError(f"E2E ({label}): .gitconfig did not render expected identity ({expected_name} / {expected_email})")
        git_exe = shutil.which("git")
        if git_exe:
            gc_res = run_cmd([git_exe, "config", "--file", str(dest / ".gitconfig"), "--list"])
            if gc_res.returncode != 0:
                raise RuntimeError(f"E2E ({label}): rendered .gitconfig failed git config parse:\n{gc_res.stderr}")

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

        print(f"  [PASS] chezmoi init --apply ({label}, ai_rules={expect_ai_rules})")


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
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("\nOK: E2E bootstrap -DryRun and chezmoi apply (fork & opt-in modes) passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
