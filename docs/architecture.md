# Architecture Overview

This repository manages a reproducible, keyboard-first **Windows 11** environment using **chezmoi**, **Scoop**, **WinGet**, a single-source-of-truth (SSOT) color/corner engine, and a native C#/C daemon host for GlazeWM.

## Repository Layout

```text
dotfiles/
├── home/                         # chezmoi source root (.chezmoiroot) -> deployed into $HOME
│   ├── .chezmoi.toml.tmpl        # Portable machine data (profile personal/work, git_name, git_email, opt-in flags, optional age)
│   ├── .chezmoiexternal.toml.tmpl# Declarative SHA-256 external binaries & archives (wallpapers, AYU .msstyles, tacky-borders, mousemaster)
│   ├── .chezmoiignore            # Template-aware exclusions (machine-local files, work-profile Vencord skip & opt-in AI rules for forks)
│   ├── .chezmoiscripts/          # Modular lifecycle hooks (05 packages, 10 extras, 20 glzr build, 30 OS themes, zz98/zz99 overlays)
│   ├── .chezmoitemplates/        # Reusable partials (shared IDE settings + 6 modular PowerShell profile segments)
│   ├── dot_config/               # XDG-style configs (palette.yaml, packages/{winget.json,configuration.dsc.yaml}, scoop/packages.json, ...)
│   ├── dot_glzr/                 # Runtime WM configs only (GlazeWM config.yaml.tmpl + daemon JSON configs)
│   └── AppData/                  # Windows AppData configs (Neovim, IDEs, Kanata, Vencord, Yazi, ...)
├── tools/
│   ├── copyq/                    # Native Win32 CopyQ geometry & DWM rounded-corner helper (`copyq-geom.c`)
│   └── glzr/                     # 15 native C#/C GlazeWM daemon & modal projects (src/, tests/, build.ps1 — see ADR 0001)
├── extras/                       # Configs deployed outside $HOME (Zen profile template, Flow Launcher, PowerToys, Windhawk, Themes, ...)
├── scripts/                      # Public commands and domain implementations (see below)
├── tests/                        # Domain suites with shared fixtures in conftest.py
├── requirements-dev.txt          # Exact Python verification dependencies and wheel hashes
├── assets/                       # Auto-generated dark/light SVGs (showcase WebP captures live on the orphan `media` branch)
├── docs/                         # Architecture overview, troubleshooting runbook & ADRs (`docs/adr/`)
├── .github/                      # Parallel SHA-pinned CI + automated Release workflow, Dependabot (actions + pip), YAML Issue Forms & PR template
├── SECURITY.md                   # Vulnerability disclosure policy & security design principles
├── CODE_OF_CONDUCT.md            # Contributor Covenant v2.1
├── CONTRIBUTING.md               # Contribution & new palette guide
├── CHANGELOG.md                  # Release history (Keep a Changelog)
├── bootstrap.ps1                 # User-space bootstrap (-DryRun, -LockedPackages, -SkipPackages, -RunAdminSetup)
└── justfile                      # Task runner (`just check`, `just lint`, `just lint-ps`, `just test`, `just test-cs`, `just doctor`)
```

## Maintenance by domain

Saved commands, scheduled tasks and hooks can keep calling the entry points in `scripts/`. Edit the implementation in the domain directory. PowerShell entry points forward bound arguments and propagate explicit exit codes. Python entry points share module state with their implementation. For example, `scripts/switch_palette.ps1` calls [switch-palette.ps1](../scripts/palette/switch-palette.ps1).

| Domain | Implementation | Tests |
| --- | --- | --- |
| Installation and package recovery | [bootstrap](../scripts/bootstrap/) and [bootstrap.ps1](../bootstrap.ps1) | [bootstrap](../tests/bootstrap/) |
| Desktop integration, wallpapers and YASB | [desktop](../scripts/desktop/) and [extras](../extras/) | [desktop](../tests/desktop/) |
| Configuration sync, diagnosis and cleanup | [maintenance](../scripts/maintenance/) | [maintenance](../tests/maintenance/) |
| Showcase and generated assets | [media](../scripts/media/) | [media](../tests/media/) |
| Palettes and corners | [palette](../scripts/palette/), [targets](../scripts/palette_targets/) and [specifications](../scripts/palette_specs.json) | [palette](../tests/palette/) |
| Secrets, backups and signing | [security](../scripts/security/) | [security](../tests/security/) |
| Terminal workflows | [PowerShell profile](../home/.chezmoitemplates/powershell/) | [terminal](../tests/terminal/) |
| Native helpers | [GlazeWM projects](../tools/glzr/) | [integration](../tests/glzr/) and per-project C# suites |
| CI and local verification | [verification](../scripts/verification/) | [just check](../justfile) |

Run a single domain with `pytest -q tests/palette`. See the [contribution guide](../CONTRIBUTING.md) for naming and compatibility rules.

## Core Architectural Invariants

1. **Clean Separation of Config vs. Code**
   - [ADR 0002](./adr/0002-glzr-component-catalog.md) describes how the build hook, daemon, health checks and tests consume [the GlazeWM catalog](../tools/glzr/components.json). [ADR 0003](./adr/0003-domain-layout.md) covers script entry points, test discovery and WinForms responsibilities.
   - `home/` (the `.chezmoiroot`) contains only declarative dotfiles and runtime configs — never compilable C#/C sources or unit tests.
   - All native GlazeWM helpers live in `tools/glzr/<project>/` (and the CopyQ Win32 helper in `tools/copyq/copyq-geom.c`), compiling into `$HOME\.glzr\<project>\*.exe` automatically on `chezmoi apply` via `home/.chezmoiscripts/run_onchange_after_20_build-glzr.ps1.tmpl` (using dynamic Go template `glob` hashing so new `.cs`/`.c` files are tracked automatically).

2. **Single-Source-of-Truth Palette + Out-of-Git Runtime Overlays**
   - `home/dot_config/colors/palette.yaml` and `home/dot_config/colors/palettes/*.yaml` define all 9 presets (plus dynamic `dawn` Light synthesis and OKLCH wallpaper extraction).
   - Live switches (`Alt+Shift+T`, `Ctrl+L`, `Ctrl+B`) write state strictly to untracked `~/.config/colors/{palette,corners}.local.json` and deploy rendered overlays directly to `$HOME` / Scoop / `%LOCALAPPDATA%\chezmoi-theme-sync\` — keeping `git status` 100% clean.
   - `home/.chezmoiscripts/run_after_zz98_apply-palette.ps1.tmpl` and `run_after_zz99_apply-corners.ps1.tmpl` re-apply active local overlays automatically after full-profile `chezmoi apply`.
   - `scripts/dotfiles-sync.ps1` (`dots-status` / `dots-apply`) distinguishes manual edits, local overlays and pending updates. Conditional hooks count as pending even when they are the only changes. The always-run `zz98` and `zz99` overlays do not trigger an apply by themselves.
   - The extras hook uses `home/.chezmoitemplates/tree-hash` to track file names and contents recursively in the Zen profile, KeybindCheatsheet plugin, mpv and Sioyek directories. The hook copies updated files and leaves obsolete destination files in place.

3. **Declarative External Binaries & Lean `main` Branch**
   - Bootstrap verifies the SHA-256 of the Scoop installer before running it and of the optional AutoHideMouseCursor ZIP before extraction. The [locked restore](./troubleshooting.md#9-restore-a-windows-package-snapshot) uses exact versions from `home/dot_config/packages/windows.lock.json`. The profile manifests determine membership.
   - Heavy binary archives (`wallpapers`, base Niivu AYU `.msstyles`) and standalone Windows binaries (`tacky-borders`, `mousemaster`) are fetched declaratively by `home/.chezmoiexternal.toml.tmpl` with pinned URLs and SHA-256 checksums.
   - Multi-MB showcase WebP screenshots & animated demos are published to the orphan `media` branch via `just publish-media` (`scripts/media/publish_media.py`), keeping `main` clones lightweight.

4. **Selective adoption and machine policy**
   - [components.json](../home/.chezmoitemplates/components.json) maps packages and destinations to components. [The generated catalog](./applications.md) lists ownership and locked versions. CI checks that each managed file has one owner.
   - Bootstrap and locked restore use [resolve-components.ps1](../scripts/resolve-components.ps1). Chezmoi renders [selected-components](../home/.chezmoitemplates/selected-components) from saved data. Partial selections start with an empty target set, then expose selected paths, their parents and applicable hooks. Machine exclusions and local ignore rules run last.
   - Automatic global palette and corner updates require the full preset. The partial theme installer uses its own settings. [The fork guide](./fork-and-customize.md) explains selection changes and local overrides.

   **Machine Profile (`personal` vs. `work`)**
   - `home/.chezmoi.toml.tmpl` prompts for `profile` (`personal`/`work`, or `DOTFILES_PROFILE` env var).
   - Both bootstrap and the package hook honor the optional `Profile` field in the Scoop manifest. Packages without that field are shared. The `work` profile skips the Vencord installer, Discord patching, settings and themes. Palette and corner updates read the profile from `~/.config/chezmoi/chezmoi.toml` and leave existing Vencord files untouched on work machines.
   - The `work` profile also skips Wallpaper Engine profile sync and adds an optional `[include] path = ~/.gitconfig.work` block to `~/.gitconfig`.

5. **Zero-UAC Daily Operations**
   - `bootstrap.ps1` runs in user-space (and wires `git config core.hooksPath .githooks`) so Scoop, chezmoi, CopyQ, and editor extensions never inherit elevated tokens.
   - One-time Admin scripts (`extras/windhawk/setup-windhawk-ctl-acl.ps1`, `extras/windows-themes/setup-phase3-admin.ps1`) grant narrowly scoped ACLs so daily palette/corner/theme/lockscreen/menu switches run 100% zero-UAC while keeping security-sensitive targets (DWM, LockApp, `C:\ProgramData\Windhawk`) Admin-only.

6. **Parallel Verification Pipeline**
   - Run `just check` / `just lint` / `just lint-ps` locally, or rely on the 3-job parallel, least-privilege, SHA-pinned GitHub Actions workflow:
     - **`lint-and-security` (`ubuntu-latest`, fail-fast):** SHA-256 verified `gitleaks` & `actionlint`, `ruff check`, `sync_palette.py --check`, and offline `lychee` Markdown link checks.
     - **`verify-powershell-and-csharp` (`windows-latest`)** loads the specified PSScriptAnalyzer version, checks templates and PowerShell syntax and runs all registered C# suites.
     - **`verify-python-and-e2e` (`windows-latest`)** runs pytest and a bootstrap dry run. It applies each profile twice in a temporary home with scripts and externals excluded, compares file hashes and runs `chezmoi verify`. A separate source tree exercises hook 05 with simulated installers and a real chezmoi state database, including failures and retries.
   - See [ADR 0001](./adr/0001-native-csc-glzr-monorepo.md) for the rationale behind the `tools/glzr/` monorepo & zero-SDK `csc.exe` toolchain, and [`docs/troubleshooting.md`](./troubleshooting.md) for operational runbooks.
