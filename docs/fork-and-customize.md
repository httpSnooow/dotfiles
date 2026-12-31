# Adopt dotfiles on your own Windows machine

Start with a normal PowerShell session. Choose a [component or preset](./applications.md) and a machine policy. Use a disposable account to try a desktop setup first. Back up existing files and review the scripts in the revision you plan to install.

## Try a fork with Git settings only

1. Fork the repository on GitHub. Keep the default branch and review the code, including the [lifecycle hooks](../home/.chezmoiscripts/). Decide which upstream updates you want to merge. The fork can continue to use the original checksummed release assets. To self-host them, change the URLs and verified hashes in [the external manifest](../home/.chezmoiexternal.toml.tmpl).
2. With Git, Scoop and chezmoi available, start from a clean account. Substitute your fork URL below. Enter your own Git identity during initialization. Use an email address that you intend to publish with commits.
3. Initialize the configuration, preview the result and apply only the Git configuration. The complete source tree stays in the checkout. Chezmoi resolves dependencies and renders templates before writing the selected targets.

```powershell
$fork = 'https://github.com/YOUR-ACCOUNT/dotfiles.git'
$env:DOTFILES_PROFILE = 'work'
$env:DOTFILES_COMPONENTS = 'git'
$env:DOTFILES_INCLUDE_PERSONAL_AI_RULES = 'false'
$env:DOTFILES_AUTO_SYNC_PACKAGES = 'false'
chezmoi init $fork
if ($LASTEXITCODE) { throw 'Check the fork URL and selection.' }
chezmoi managed
chezmoi diff --exclude scripts,externals
chezmoi apply --exclude scripts,externals
```

This files-only path assumes the tools are already installed. It skips the package hook, app plugins, external archives and native builds. A Git selection also manages global ignore rules, GitHub CLI and lazygit settings and the core package manifests. To inspect or apply one rendered file, use its destination path.

```powershell
chezmoi diff --exclude scripts,externals "$HOME\.gitconfig"
chezmoi apply --exclude scripts,externals "$HOME\.gitconfig"
```

## Install the selected packages

After initialization, check the origin in your own terminal. Review the plan before running the second bootstrap command. Bootstrap uses the saved checkout under your user profile.

```powershell
$repo = Split-Path -Parent (chezmoi source-path)
git -C $repo remote -v
& "$repo\bootstrap.ps1" -RepoUrl $fork -DryRun
& "$repo\bootstrap.ps1" -RepoUrl $fork
```

On a clean machine without chezmoi, download the complete source archive from the fork, extract it outside the default checkout and inspect it. Run these commands in that directory. A first run installs prerequisites and initializes the checkout from the supplied URL.

```powershell
.\bootstrap.ps1 -RepoUrl $fork -Components 'terminal,neovim' -DryRun
.\bootstrap.ps1 -RepoUrl $fork -Components 'terminal,neovim'
```

`-DryRun` previews the requested components and dependencies. A real installation stops when the requested selection conflicts with the saved selection. Use the same fork revision for preview and installation. The script sets up the repository's Git hooks and applies the selected settings. Review hook 10 before applying, since it may update installed applications outside the home directory. The `desktop` preset also builds native helpers and manages keyboard remapping. The `themes` component can change Windows settings and fetch wallpaper archives. Global palette and corner overlays run only with `full`.

## Change the saved selection

Machine policy and component choice are independent. The default selection for an existing configuration without a component field is `full`. The `work` policy always excludes Discord customization and Wallpaper Engine profile sync. Personal AI rules require the `ai` component and the corresponding opt-in on forks.

For an existing checkout, run `chezmoi edit-config`. In the existing `[data]` section, set the following keys once. Keep the other settings, including identity, encryption and any custom paths.

```toml
[data]
    profile = "work"
    components = "terminal,neovim"
    include_personal_ai_rules = false
    auto_sync_packages = false
```

Choose one or more component IDs or presets separated by commas. Use `full` alone to restore the full selection. Typos stop rendering. Narrowing a selection stops managing excluded destinations and leaves previously installed packages and files in place. Review `chezmoi managed` and `chezmoi diff` before applying. With a partial selection, use the same IDs when auditing package versions.

```powershell
.\scripts\restore-packages.ps1 -ProfileName work -Components 'terminal,neovim'
.\bootstrap.ps1 -LockedPackages -DryRun
```

The `DOTFILES_*` inputs configure initialization. Remove temporary values from the current PowerShell session after setup. A later `chezmoi init` regenerates the local configuration from its template. Back up custom sections first. Supply `DOTFILES_AGE_RECIPIENT` again when regenerating an age-enabled setup.

## Keep local settings outside the fork

| Setting | Where to change it |
| --- | --- |
| Per-machine profile, selection, shell prompt, Git identity and sync preferences | `chezmoi edit-config` under `[data]` |
| Personal Git options | `~/.gitconfig.local` |
| Work Git overrides | `~/.gitconfig.work`, loaded after the local include on work machines |
| Palette and corner preferences on full machines | `~/.config/colors/palette.local.json` and `~/.config/colors/corners.local.json` via the [theme workflow](./troubleshooting.md) |
| Private keys and credentials | Local secret storage. Keep keys and access tokens out of the Git tree and the catalog. |

For example, set the default Git editor on a machine with VS Code installed.

```powershell
git config --file "$HOME\.gitconfig.local" core.editor "code --wait"
git config --show-origin --get core.editor
```

For changes shared by all your machines, edit the fork's sources and review `chezmoi diff`. Add an upstream remote once, fetch it, then inspect the change list before merging.

```powershell
git -C $repo remote add upstream https://github.com/httpSnooow/dotfiles.git
git -C $repo fetch upstream
git -C $repo diff --stat HEAD...upstream/main
```

When adding a package or a managed destination, update [components.json](../home/.chezmoitemplates/components.json), the corresponding package manifest and the Windows lock. Run `python scripts/generate_catalog.py` and `just check` before publishing. The catalog check rejects duplicate ownership and stale generated documentation.
