# Security Policy

## Supported Versions

This repository tracks the `main` branch and tagged releases (starting from `v1.0.0`). Security fixes are applied to `main`.

## Reporting a Vulnerability

If you discover a security issue — such as:

- Accidental secret or credential exposure
- Unsafe privilege escalation or overly broad ACLs in privileged setup scripts (`extras/windhawk/setup-windhawk-ctl-acl.ps1`, `extras/windows-themes/setup-phase3-admin.ps1`)
- Command injection or untrusted path execution in PowerShell hooks, Python scripts, or native C#/C GlazeWM helpers (`tools/glzr/`)
- Supply-chain / checksum integrity issues in `.chezmoiexternal.toml.tmpl` or `bootstrap.ps1`

Please **do not** open a public Issue. Instead:

1. Use **[GitHub Private Vulnerability Reporting](https://github.com/httpSnooow/dotfiles/security/advisories/new)** on this repository.
2. Include the affected file path, reproduction steps, and potential impact.

You can expect an initial response within 72 hours.

## Security Design Principles

This repository enforces several safeguards by default:

- **Secret scanning:** `gitleaks` runs both locally on every commit (`.githooks/pre-commit`) and in CI (`.github/workflows/ci.yml`).
- **Zero-UAC daily operations:** `bootstrap.ps1` runs in user-space; elevation is opt-in (`-RunAdminSetup`) and scoped to narrowly restricted ACLs while keeping security-sensitive targets (DWM, LockApp, `C:\ProgramData\Windhawk`) Admin-only.
- **Verified external assets:** External binary archives in `home/.chezmoiexternal.toml.tmpl` require matching SHA-256 checksums.
- **Safe bootstrap option:** Users are encouraged to download and inspect `bootstrap.ps1` before running it rather than piping directly to `iex` (see [`README.md`](./README.md#bootstrap)).
