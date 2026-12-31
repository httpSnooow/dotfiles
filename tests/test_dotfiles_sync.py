"""Tests for safe-mode dotfiles wrapper (scripts/dotfiles-sync.ps1) and 3-way status classifier."""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import palette_runtime as pr  # noqa: E402
import palette_targets as pt  # noqa: E402
import sync_corners as sc  # noqa: E402
import sync_palette as sp  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SYNC_PS1 = REPO_ROOT / "scripts" / "dotfiles-sync.ps1"
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def _setup_sandbox(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    repo = tmp_path / "repo"
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)

    palettes_src = REPO_ROOT / "home" / "dot_config" / "colors" / "palettes"
    shutil.copytree(palettes_src, repo / "home" / "dot_config" / "colors" / "palettes")
    shutil.copy2(palettes_src / "gruvbox-dark.yaml", repo / "home" / "dot_config" / "colors" / "palette.yaml")

    subset = [
        "home/dot_wezterm.lua",
        "home/dot_config/yasb/styles.css",
        "home/dot_config/yasb/config.yaml",
        "home/dot_glzr/glazewm/config.yaml.tmpl",
    ]
    for rel in subset:
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, dst)

    sub_targets = [t for t in pt.TARGETS if t.rel in set(subset)]
    assert sp.main(["--root", str(repo), "--use", "gruvbox-dark"], targets=sub_targets) == 0
    return repo, fake_home


def _run_dotfiles_sync(args: list[str], env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    assert PWSH, "pwsh or powershell is required"
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    cmd = [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SYNC_PS1), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def _make_chezmoi_shim(tmp_path: pathlib.Path, status_lines: list[str]) -> tuple[dict[str, str], pathlib.Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    marker = tmp_path / "chezmoi_apply_called.txt"
    lines = [
        "@echo off",
        'if "%1"=="status" (',
    ]
    for ln in status_lines:
        guard = 'if not "%3"=="scripts" ' if ln.startswith(" R ") else ""
        lines.append(f"  {guard}echo {ln}")
    lines += [
        "  exit /b 0",
        ")",
        'if "%1"=="apply" (',
        f'  echo %* > "{marker}"',
        "  exit /b 0",
        ")",
        "exit /b 0",
    ]
    (bin_dir / "chezmoi.cmd").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return {"PATH": f"{bin_dir};{os.environ['PATH']}"}, marker


def test_runtime_hashes_distinguish_repo_edit_from_manual_home_edit(tmp_path: pathlib.Path):
    repo, fake_home = _setup_sandbox(tmp_path)
    subset = {"home/dot_wezterm.lua", "home/dot_config/yasb/styles.css", "home/dot_glzr/glazewm/config.yaml.tmpl"}
    sub_targets = [t for t in pt.TARGETS if t.rel in subset]

    # 1. Apply everforest-dark + square at runtime -> records runtime-hashes.json
    sc.write_corner_style("square", fake_home)
    assert pr.apply_runtime(repo, "everforest-dark", home_dir=fake_home, files_only=True, write_state=True, targets=sub_targets) == 0
    # Also deploy corner-only yasb/config.yaml in square mode
    yasb_cor_targets = tuple(t for t in sc.TARGETS if t.rel == "home/dot_config/yasb/config.yaml")
    assert sc.apply_runtime(repo, "square", home_dir=fake_home, files_only=True, write_state=False, targets=yasb_cor_targets) == 0

    hashes_file = pr.runtime_hashes_path(fake_home)
    assert hashes_file.is_file()
    recorded = pr.load_runtime_hashes(fake_home)
    assert ".wezterm.lua" in recorded
    assert ".config/yasb/config.yaml" in recorded

    # 2. Clean state (including UTF-8 BOM on line 0 from Windows PowerShell 5.1): 0 conflicts, 0 pending
    res_clean = pr.classify_chezmoi_status(
        repo,
        fake_home,
        [
            "\ufeffMM .wezterm.lua",
            "MM .config/yasb/styles.css",
            "MM .config/yasb/config.yaml",
            "MM .glzr/glazewm/config.yaml",
            "MM .config/colors/palette.yaml",
        ],
    )
    assert res_clean == {"conflicts": [], "pending": []}

    # 3. Edit repo source of a THEMED file (.wezterm.lua) -> must classify as PENDING, NOT conflict!
    repo_wez = repo / "home/dot_wezterm.lua"
    repo_wez.write_text(repo_wez.read_text(encoding="utf-8") + "\n-- repo tweak\n", encoding="utf-8")
    res_repo_edit = pr.classify_chezmoi_status(
        repo,
        fake_home,
        ["MM .wezterm.lua", " M .gemini/antigravity-cli/keybindings.json"],
    )
    assert res_repo_edit["conflicts"] == []
    assert res_repo_edit["pending"] == [".wezterm.lua", ".gemini/antigravity-cli/keybindings.json"]

    # 4. Hand-edit a file directly in $HOME -> must classify as CONFLICT!
    home_yasb = fake_home / ".config/yasb/styles.css"
    home_yasb.write_text(home_yasb.read_text(encoding="utf-8") + "\n/* manual home edit */\n", encoding="utf-8")
    res_conflict = pr.classify_chezmoi_status(
        repo,
        fake_home,
        ["MM .config/yasb/styles.css", "MM AppData/Roaming/kanata/kanata.kbd"],
    )
    assert res_conflict["conflicts"] == [".config/yasb/styles.css", "AppData/Roaming/kanata/kanata.kbd"]


def test_dotfiles_sync_ps1_status_noop_apply_and_conflict_block(tmp_path: pathlib.Path):
    assert SYNC_PS1.is_file(), "scripts/dotfiles-sync.ps1 missing"
    repo, fake_home = _setup_sandbox(tmp_path)
    subset = {"home/dot_wezterm.lua"}
    sub_targets = [t for t in pt.TARGETS if t.rel in subset]
    # Copy real sync_palette.py & helpers into sandbox? No, point -RepoRoot at REPO_ROOT or test with fake_home against REPO_ROOT!
    # Deploy real repo's .wezterm.lua in everforest-dark into fake_home
    real_wez_target = [t for t in pt.TARGETS if t.rel == "home/dot_wezterm.lua"]
    assert pr.apply_runtime(REPO_ROOT, "everforest-dark", home_dir=fake_home, files_only=True, write_state=True, targets=real_wez_target) == 0

    # 1. Clean synced state: Status reports clean, Apply is a fast no-op (does not invoke chezmoi apply)
    env_clean, marker = _make_chezmoi_shim(tmp_path, ["MM .wezterm.lua"])
    st_res = _run_dotfiles_sync(["-Action", "Status", "-RepoRoot", str(REPO_ROOT), "-HomeDir", str(fake_home)], env_extra=env_clean)
    assert st_res.returncode == 0, st_res.stderr
    assert "OK:" in st_res.stdout

    ap_noop = _run_dotfiles_sync(["-Action", "Apply", "-RepoRoot", str(REPO_ROOT), "-HomeDir", str(fake_home)], env_extra=env_clean)
    assert ap_noop.returncode == 0, ap_noop.stderr
    assert not marker.exists(), "No-op apply should skip chezmoi apply when nothing is pending"

    # 2. Pending repo change (column 0 space): Apply runs chezmoi apply --force automatically
    env_pending, marker2 = _make_chezmoi_shim(tmp_path, ["MM .wezterm.lua", " M .gemini/antigravity-cli/keybindings.json"])
    ap_ok = _run_dotfiles_sync(["-Action", "Apply", "-RepoRoot", str(REPO_ROOT), "-HomeDir", str(fake_home)], env_extra=env_pending)
    assert ap_ok.returncode == 0, f"stdout={ap_ok.stdout}\nstderr={ap_ok.stderr}"
    assert marker2.is_file() and "--force" in marker2.read_text(encoding="utf-8")

    # 3. Genuine $HOME conflict: Apply aborts with exit 2 without invoking chezmoi apply
    marker2.unlink()
    env_conflict, marker3 = _make_chezmoi_shim(tmp_path, ["MM AppData/Roaming/kanata/kanata.kbd"])
    ap_block = _run_dotfiles_sync(["-Action", "Apply", "-RepoRoot", str(REPO_ROOT), "-HomeDir", str(fake_home)], env_extra=env_conflict)
    assert ap_block.returncode == 2, f"Expected exit 2 on conflict, got {ap_block.returncode}\nstdout={ap_block.stdout}\nstderr={ap_block.stderr}"
    assert "kanata.kbd" in (ap_block.stderr + ap_block.stdout)
    assert not marker3.exists()

    # 4. With -Force: overrides conflict and runs chezmoi apply --force
    ap_forced = _run_dotfiles_sync(["-Action", "Apply", "-Force", "-RepoRoot", str(REPO_ROOT), "-HomeDir", str(fake_home)], env_extra=env_conflict)
    assert ap_forced.returncode == 0, ap_forced.stderr
    assert marker3.is_file() and "--force" in marker3.read_text(encoding="utf-8")


def test_script_only_apply_ignores_always_run_overlays_but_runs_changed_hooks(tmp_path):
    overlays = [" R .chezmoiscripts/zz98_apply-palette.ps1", r" R .chezmoiscripts\zz99_apply-corners.ps1"]
    args = ["-Action", "Apply", "-HomeDir", str(tmp_path)]
    env, marker = _make_chezmoi_shim(tmp_path, overlays)
    assert _run_dotfiles_sync(args, env).returncode == 0
    assert not marker.exists()

    hook = " R .chezmoiscripts/20_build-glzr.ps1"
    env, marker = _make_chezmoi_shim(tmp_path, [*overlays, hook])
    status = _run_dotfiles_sync(["-Action", "Status", "-HomeDir", str(tmp_path)], env)
    assert status.returncode == 0
    assert "20_build-glzr.ps1" in status.stdout and "zz98" not in status.stdout
    assert _run_dotfiles_sync(args, env).returncode == 0
    assert marker.is_file()
    marker.unlink()
    env, marker = _make_chezmoi_shim(tmp_path, [hook, "MM .gitconfig"])
    assert _run_dotfiles_sync(args, env).returncode == 2
    assert not marker.exists()


def test_powershell_profile_wires_dots_helpers():
    profile_path = REPO_ROOT / "home" / "readonly_Documents" / "WindowsPowerShell" / "profile.ps1"
    raw = profile_path.read_text(encoding="utf-8-sig")
    assert "function dots-status" in raw
    assert "function dots-apply" in raw
    assert "function dots-doctor" in raw
    assert "dotfiles-sync.ps1" in raw
    assert "dots-doctor.ps1" in raw

    doctor_ps1 = REPO_ROOT / "scripts" / "dots-doctor.ps1"
    signing_ps1 = REPO_ROOT / "scripts" / "setup-git-signing.ps1"
    assert doctor_ps1.is_file()
    assert signing_ps1.is_file()

    if PWSH:
        ps_check = (
            "$errs = $null; "
            "$raw = [Console]::In.ReadToEnd(); "
            "[void][System.Management.Automation.Language.Parser]::ParseInput($raw, [ref]$null, [ref]$errs); "
            "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        for p in (profile_path, SYNC_PS1, doctor_ps1, signing_ps1):
            res = subprocess.run([PWSH, "-NoProfile", "-Command", ps_check], input=p.read_text(encoding="utf-8-sig"), capture_output=True, text=True, check=False)
            assert res.returncode == 0, f"PS AST error in {p.name}:\n{res.stderr}"


def test_block_d_ssh_config_git_signing_and_chezmoi_template():
    import tomllib

    ssh_cfg = (REPO_ROOT / "home" / "private_dot_ssh" / "config").read_text(encoding="utf-8")
    for token in ("Include config.local", "Host github.com", "IdentitiesOnly yes", "AddKeysToAgent yes", "HashKnownHosts yes"):
        assert token in ssh_cfg

    git_cfg = (REPO_ROOT / "home" / "dot_gitconfig.tmpl").read_text(encoding="utf-8")
    assert "[include]" in git_cfg and "path = ~/.gitconfig.local" in git_cfg

    chez_tmpl = REPO_ROOT / "home" / ".chezmoi.toml.tmpl"
    assert chez_tmpl.is_file()
    if shutil.which("chezmoi"):
        proc = subprocess.run(
            ["chezmoi", "execute-template", "--init"],
            input=chez_tmpl.read_text(encoding="utf-8"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f".chezmoi.toml.tmpl render error: {proc.stderr}"
        parsed = tomllib.loads(proc.stdout)
        assert parsed["diff"]["pager"] == "delta"
        assert parsed["git"]["autoCommit"] is False
        assert parsed["data"]["profile"] == "personal"


def test_dots_doctor_detects_stale_daemon_pid(tmp_path):
    if not PWSH:
        pytest.skip("pwsh not available")
    stale_status = tmp_path / "status.json"
    stale_status.write_text(
        json.dumps(
            {
                "running": True,
                "pid": 999999,
                "updatedUtc": "2026-01-01T00:00:00Z",
                "modules": {
                    m: {"status": "running", "restarts": 0, "lastError": ""}
                    for m in (
                        "focus-trail",
                        "auto-tiling",
                        "smart-focus",
                        "scratchpad",
                        "window-animations",
                        "osd",
                        "inactive-dim",
                        "idle-daemon",
                        "workspace-overview",
                    )
                },
            }
        ),
        encoding="utf-8",
    )
    doctor_ps1 = REPO_ROOT / "scripts" / "dots-doctor.ps1"
    proc = subprocess.run(
        [PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(doctor_ps1), "-Json", "-StatusPath", str(stale_status)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    data = json.loads(proc.stdout)
    mod_check = next(c for c in data["checks"] if c["category"] == "Daemon" and c["name"] == "9 Modules")
    assert mod_check["status"] == "FAIL"
    assert "stale status.json" in mod_check["detail"]
    assert "999999" in mod_check["detail"]

