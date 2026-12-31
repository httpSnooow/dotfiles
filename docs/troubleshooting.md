# Troubleshooting & Common Gotchas

Run the built-in runtime health check first whenever something feels off:

```powershell
dots-doctor            # Checks 9 daemon modules, LIFO order, ACLs, RAM, SSH signing
dots-doctor -Deep      # Extended probes (external binaries, theme sync state, hooks)
dots-status            # Safe 3-way chezmoi status (filters active local palette/corner overlays)
```

---

## 1. CopyQ theme or shortcuts did not apply

**Cause:** CopyQ skips theme synchronization when `chezmoi apply` runs inside an elevated (Administrator) PowerShell session to prevent UIPI / token mismatch with the user-space CopyQ instance.

**Fix:** Open a regular **non-elevated** PowerShell window and run:

```powershell
& "$HOME\.config\copyq\apply.ps1"
```

---

## 2. Windhawk visual sync fails or prompts for UAC

**Cause:** Daily palette (`Alt+Shift+T`), Light/Dark (`Ctrl+L`), and corner (`Ctrl+B`) toggles write to Windhawk's per-mod registry keys under `HKLM\SOFTWARE\Windhawk\Engine\Mods`. Without the one-time narrow ACL, non-elevated updates are denied (fail-closed by design).

**Fix:** Run the one-time Admin ACL setup inside the repo root:

```powershell
# Elevated PowerShell (1x only)
& "$HOME\.local\share\chezmoi\extras\windhawk\setup-windhawk-ctl-acl.ps1"
```

Verify afterwards in a normal terminal with `dots-doctor`. Note that security-sensitive mods (DWM, LockApp) and `C:\ProgramData\Windhawk` remain Admin-only intentionally.

---

## 3. `chezmoi status` shows modified files after switching palettes or corners

**Cause:** Live switches (`Alt+Shift+T`, `Ctrl+L`, `Ctrl+B`) intentionally render overlays directly into `$HOME` while keeping Git clean. Raw `chezmoi status` compares `$HOME` against the canonical baseline in `home/`, so it sees those runtime overlays as differences.

**Fix:** Use the overlay-aware wrappers instead of raw `chezmoi status` / `chezmoi apply`:

```powershell
dots-status   # Filters out expected palette & corner overlays; shows only genuine manual drift
dots-apply    # Runs chezmoi apply cleanly, then re-applies local palette & corner overlays
```

Local state lives strictly outside Git in `~/.config/colors/palette.local.json`, `~/.config/colors/corners.local.json`, and `~/.config/colors/wallpapers.local.json`.

---

## 4. GlazeWM daemon, animations, or `Alt+W` overview stopped responding

**Cause:** An Explorer restart, display hot-plug, or orphaned helper process can occasionally desync IPC handles.

**Fix:** Inspect and restart the unified `glazewm-daemon` host:

```powershell
dots-doctor
# Or trigger a clean GlazeWM reload:
# Alt + Shift + R
```

If you edited any `.cs`/`.c` source under `tools/glzr/`, recompile cleanly with `dots-apply` (or run `tools/glzr/<module>/build.ps1`).

---

## 5. `tacky-borders` shows duplicate or stale corners after toggling `Ctrl+B`

**Cause:** Windows 11 DWM rounded corners and `tacky-borders` radius settings reload in two phases.

**Fix:** Re-apply the active corner overlay explicitly:

```powershell
python "$HOME\.local\share\chezmoi\scripts\sync_corners.py" --apply
```

---

## 6. Kanata `Caps Lock` / `Meh` (`Right Shift`) remaps not intercepting keys

**Cause:** `kanata_windows_gui_winIOv2_x64.exe` requires the WinIOv2 / Interception hook or elevated input access for elevated target windows (UIPI).

**Fix:**
1. Confirm `jtroo.kanata_gui` is installed (`winget list --id jtroo.kanata_gui`) and `%APPDATA%\kanata\kanata.kbd` exists.
2. Launch Kanata via the Start Menu shortcut (`Kanata.lnk`, created by `bootstrap.ps1`) or let GlazeWM autostart it.
3. For a quick sanity check without rebooting, run Kanata directly in a terminal with `--cfg "$env:APPDATA\kanata\kanata.kbd" --check`.

---

## 7. Zen Browser profile didn't receive Nebula CSS or mods

**Cause:** `10_deploy-extras.ps1.tmpl` syncs `extras/zen/profile/` to every existing `%APPDATA%\zen\Profiles\*.Default*` directory. If Zen Browser was installed *after* `bootstrap.ps1`, no profile directory existed during the initial apply.

**Fix:** Launch Zen Browser once so it creates its `*.Default*` profile, close Zen, and run:

```powershell
dots-apply -Force
```

---

## 8. `gitleaks` pre-commit hook did not run on commit

**Cause:** Fresh Git clones do not inherit `core.hooksPath` automatically for security reasons.

**Fix:** Run once from the repository root (`bootstrap.ps1` does this automatically):

```powershell
just setup-hooks
# Equivalent to: git config core.hooksPath .githooks
```

---

## 9. Restore a Windows package snapshot

Use this procedure when rebuilding a machine or checking a known revision. The [Windows lock](../home/dot_config/packages/windows.lock.json) specifies the direct Scoop and WinGet versions for the two package manifests. The ordinary bootstrap and opt-in package hook still follow the current catalogs.

### Start on a clean Windows 11 machine

1. Use a disposable machine or take a system snapshot first. Back up local settings, keys and application data separately. Use a normal PowerShell session with WinGet available. Check the source agreements with `winget source list` and run `winget list --source winget` interactively once if needed.
2. Download and extract the complete source archive from the repository into a temporary directory outside the chezmoi source tree. Review the bootstrap script and lock there. Use the same revision for installation and verification. A standalone copy of the script lacks the lock.
3. Run the following from the extracted directory. Choose `work` instead of `personal` for a work machine. If you use a fork, pass its Git URL with `-RepoUrl`. The dry run prints the plan. The next command installs prerequisites, initializes chezmoi, checks versions, installs missing packages and applies the dotfiles.

```powershell
$env:DOTFILES_PROFILE = "personal"
.\bootstrap.ps1 -LockedPackages -DryRun
.\bootstrap.ps1 -LockedPackages
```

For a partial installation, add the same component list to both bootstrap commands. For example, use `-Components 'terminal,neovim'` with `-LockedPackages`. See the [selection guide](./fork-and-customize.md) before switching.

### Verify or repair an initialized checkout

From `$HOME\.local\share\chezmoi`, select the saved profile. The standalone restore reads the saved selection in the default initialized checkout. For a custom checkout, pass `-Components 'terminal,neovim'` or your chosen IDs to both audit and installation. Without an initialized checkout the default is `full`. WinGet checks run when the selection includes WinGet packages. For installation, also enable the `main`, `extras`, `nerd-fonts` and `versions` Scoop buckets. Bootstrap configures them automatically.

```powershell
.\scripts\restore-packages.ps1 -ProfileName personal
$LASTEXITCODE
```

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | All selected versions match | Inspect `chezmoi diff` and `dots-status` for pending configuration changes. |
| 2 | The check found missing packages only | Review the list. Use the command below to install just those packages. |
| 1 | A version differs, a lookup failed or a package is incomplete | Check `scoop list` and `winget list --source winget`. Repair the reported package or select a compatible revision before retrying. |

```powershell
.\scripts\restore-packages.ps1 -ProfileName personal -Install
```

The installer checks the entire selected set before installing missing packages and checks it again afterward. It leaves successful installs in place on failure. Rerun the same command after fixing the cause. For an interrupted bootstrap, rerun `bootstrap.ps1 -LockedPackages` from the initialized checkout. For an interrupted opt-in package hook, rerun `chezmoi apply` with package sync enabled.

If bootstrap reports different copies of `windows.lock.json`, compare the extracted archive with the initialized checkout. Choose the intended revision, then run the script from that checkout.

**Recovery limits.** There is no automatic downgrade, removal or rollback. Upstream catalogs may retire older versions. The lock excludes transitive dependencies, PowerShell modules, extensions and plugins. For a full rollback, restore your system snapshot and local data. To recover only the configuration, back up local edits, select the last known good Git revision, inspect `chezmoi diff` and apply only the changes you intend to keep.

**Download failures.** Bootstrap stops if it cannot verify the Scoop installer. It skips the optional AutoHideMouseCursor archive on failure. Check connectivity and compare the vendor's current SHA-256 with the pinned value before updating a download. Keep verification enabled.
