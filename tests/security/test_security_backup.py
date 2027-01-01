"""Tests for secret management (age/sops), encrypted restic backup & opt-in multi-machine sync."""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import tomllib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_age_encryption_is_opt_in_at_toml_root():
    tmpl = (REPO_ROOT / "home/.chezmoi.toml.tmpl").read_bytes()
    for recipient in ("", "dummy-public-recipient"):
        result = subprocess.run(
            ["chezmoi", "execute-template", "--init", "--source", REPO_ROOT, "--working-tree", REPO_ROOT],
            input=tmpl, capture_output=True, timeout=10, check=True,
            env={**os.environ, "DOTFILES_AGE_RECIPIENT": recipient},
        )
        config = tomllib.loads(result.stdout.decode("utf-8-sig"))
        assert config.get("encryption") == ("age" if recipient else None)
        assert config["diff"] == {"pager": "delta"}
        assert config.get("age", {}).get("recipient", "") == recipient


def test_security_tools_tracked_across_manifests_and_doctor():
    pkgs = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkgs["apps"]}
    assert by_name.get("age") == "extras"
    assert by_name.get("sops") == "main"
    assert by_name.get("restic") == "main"

    bs = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "home\\dot_config\\scoop\\packages.json" in bs

    doc = (REPO_ROOT / "scripts" / "maintenance" / "dots-doctor.ps1").read_text(encoding="utf-8")
    for tool in ('"age"', '"sops"', '"restic"'):
        assert tool in doc

    profile = "\n".join(
        p.read_text(encoding="utf-8-sig")
        for p in sorted((REPO_ROOT / "home" / ".chezmoitemplates" / "powershell").glob("*.ps1"))
    )
    for fn in ("secret-init", "secret-status", "secret-edit", "secret-run", "dots-backup", "dots-sync-tools"):
        assert f"function {fn}" in profile


def test_age_and_sops_real_encrypt_decrypt_roundtrip(tmp_path):
    if not shutil.which("age-keygen") or not shutil.which("sops"):
        return

    script = REPO_ROOT / "scripts" / "secret_tools.ps1"
    key_file = tmp_path / "keys.txt"
    plain = tmp_path / "demo.yaml"
    enc = tmp_path / "demo.enc.yaml"
    plain.write_text("sample_key: hello-world-demo\n", encoding="utf-8")

    r_init = subprocess.run(
        ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Action", "Init", "-KeyPath", str(key_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_init.returncode == 0, r_init.stdout + r_init.stderr
    assert key_file.is_file()
    assert "AGE-SECRET-KEY-" not in r_init.stdout, "Private key must never be printed to stdout"

    r_enc = subprocess.run(
        [
            "pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
            "-Action", "Encrypt", "-KeyPath", str(key_file), "-File", str(plain), "-OutFile", str(enc),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_enc.returncode == 0, r_enc.stdout + r_enc.stderr
    enc_text = enc.read_text(encoding="utf-8")
    assert "hello-world-demo" not in enc_text
    assert "sops:" in enc_text

    r_dec = subprocess.run(
        [
            "pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
            "-Action", "Decrypt", "-KeyPath", str(key_file), "-File", str(enc),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_dec.returncode == 0, r_dec.stdout + r_dec.stderr
    assert "sample_key: hello-world-demo" in r_dec.stdout


def test_restic_backup_and_restore_roundtrip(tmp_path):
    if not shutil.which("restic"):
        return

    script = REPO_ROOT / "scripts" / "backup_dots.ps1"
    fake_home = tmp_path / "home"
    (fake_home / "Documents").mkdir(parents=True)
    (fake_home / "Documents" / "scratchpad.md").write_text("# Test\n- etapa8 restic ok\n", encoding="utf-8")
    (fake_home / ".config" / "colors").mkdir(parents=True)
    (fake_home / ".config" / "colors" / "palette.local.json").write_text('{"preset":"catppuccin-mocha"}', encoding="utf-8")

    repo_dir = tmp_path / "restic-repo"
    cfg_file = tmp_path / "restic.local.json"
    restore_dir = tmp_path / "restored"

    r_init = subprocess.run(
        [
            "pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
            "-Init", "-Repo", str(repo_dir), "-ConfigPath", str(cfg_file), "-HomeDir", str(fake_home),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_init.returncode == 0, r_init.stdout + r_init.stderr
    assert (repo_dir / "config").is_file()
    assert cfg_file.is_file()

    r_run = subprocess.run(
        [
            "pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
            "-Run", "-ConfigPath", str(cfg_file), "-HomeDir", str(fake_home),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_run.returncode == 0, r_run.stdout + r_run.stderr

    r_rest = subprocess.run(
        [
            "pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
            "-Restore", "latest", "-Target", str(restore_dir), "-ConfigPath", str(cfg_file), "-HomeDir", str(fake_home),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_rest.returncode == 0, r_rest.stdout + r_rest.stderr
    restored_pads = list(restore_dir.rglob("scratchpad.md"))
    assert restored_pads, "scratchpad.md was not restored from encrypted restic snapshot"
    assert "etapa8 restic ok" in restored_pads[0].read_text(encoding="utf-8")


def test_multi_machine_status_runs_cleanly(tmp_path):
    script = REPO_ROOT / "scripts" / "multi_machine.ps1"
    r = subprocess.run(
        ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Action", "Status", "-HomeDir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[age/sops]" in r.stdout
    assert "[restic]" in r.stdout
    assert "[Atuin]" in r.stdout
    assert "[Syncthing]" in r.stdout
    assert "[Tailscale]" in r.stdout
