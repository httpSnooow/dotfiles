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
