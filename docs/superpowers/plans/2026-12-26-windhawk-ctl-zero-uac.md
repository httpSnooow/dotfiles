# Windhawk Zero-UAC Control (`windhawk-ctl` + Fail-Closed ACLs) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable zero-UAC management of all installed non-critical Windhawk mods (settings, enable/disable, per-mod filters, global engine exclusions, snapshots, canary rollback, and backups) via one-time fail-closed Registry ACLs and a unified PowerShell CLI.

**Architecture:** Extract shared policy, DACL canonicalization, and Registry/watchdog helpers into `extras/windhawk/windhawk-common.ps1`; implement a one-time elevated ACL manager (`extras/windhawk/setup-windhawk-ctl-acl.ps1`) and a unified zero-UAC CLI (`extras/windhawk/windhawk-ctl.ps1`); adapt existing `apply-hyprland-mod-profile.ps1` and `apply-performance-exclusions.ps1` to open keys with least-privilege `QueryValues | SetValue` rights; validate everything hermetically against disposable `HKCU` trees before the single elevated `HKLM` rollout.

**Tech Stack:** PowerShell 5.1 / 7 (`Microsoft.Win32.Registry`, `System.Security.AccessControl`), Python `pytest` (`scripts/test_windhawk_ctl.py`), `chezmoi`.

**Spec:** [2026-12-26-windhawk-ctl-zero-uac-design.md](file:///C:/Users/forro/.local/share/chezmoi/docs/superpowers/specs/2026-12-26-windhawk-ctl-zero-uac-design.md)

## Global Constraints

- PowerShell 5.1 and 7 compatible; use direct `.NET` `Microsoft.Win32.Registry` APIs (no reliance on `PSModulePath` or Registry provider ACL cmdlets); use `[switch]` flags (never `[bool]$Foo = $true`) so `powershell -File` and `&` behave identically.
- Least-privilege Registry open in non-elevated code: always `RegistryKeyPermissionCheck.ReadWriteSubTree` with `QueryValues | SetValue` (adding `CreateSubKey` only when creating missing `\Settings`), never `OpenSubKey($sub, $true)`.
- Fail-closed critical-mod protection: static blocklist `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows` **plus** dynamic regex `(?i)(^|[|;,\s\\])(winlogon|logonui|lockapp|dwm|csrss|lsass|services|smss|wininit|svchost|fontdrvhost|consent)(\.exe)?($|[|;,\s])` on `Include` and `IncludeCustom`.
- Additive Registry ACE grants ONLY `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey` (`InheritanceFlags.None`, `PropagationFlags.None`, `Allow`) — never key-level `Delete`, never `C:\ProgramData\Windhawk`.
- All 6 required system SIDs (`S-1-5-18`, `S-1-5-32-544`, `S-1-5-32-545`, `S-1-1-0`, `S-1-15-2-1`, `S-1-15-2-2`) must be verified intact before and after any `HKLM` ACL edit; DACLs must be canonicalized (explicit Deny → explicit Allow → inherited Deny → inherited Allow) before calling `AddAccessRule` or `RemoveAccessRule`.
- Never modify `setup-palette-sync-acl.ps1` or `apply-windhawk-theme.ps1` behavior; existing `scripts/test_windhawk_theme.py` and `python scripts/sync_palette.py --check` must stay 100% green.
- Permission-denied writes in `windhawk-ctl.ps1` must exit with code `2` and reference `extras\windhawk\setup-windhawk-ctl-acl.ps1`.
- Never edit deployed `$HOME` files directly; edit chezmoi sources in `C:\Users\forro\.local\share\chezmoi\` and deploy via `chezmoi apply -v`.

## Review Focus

1. **Mod-name path traversal & `@` local mods:** `..\Settings` or `foo/bar` must be rejected with non-zero exit before opening any key, while `local@custom-mod` must be accepted intact in both `setup-windhawk-ctl-acl.ps1` and `windhawk-ctl.ps1`. *(Pinned in Task 2)*
2. **Type preservation when `-Type` is omitted in `set-setting`:** updating an existing `REG_DWORD` setting without `-Type` must keep `RegistryValueKind.DWord` (never silently convert it to `REG_SZ`), while new settings default to `String`. *(Pinned in Task 2)*
3. **Subtle critical-process bypasses:** mixed-case (`DWM.EXE`), full paths (`C:\Windows\System32\winlogon.exe`), or `IncludeCustom = "explorer.exe|LockApp.exe"` must trigger fail-closed blocking in both ACL setup and `set-mod-filter`. *(Pinned in Tasks 1 & 2)*
4. **Unsigned 32-bit `REG_DWORD` high-bit values (`0xFFFFFFFF` / `>= 2147483648`):** `set-setting` and `rollback` must round-trip high-bit `DWord` values via `0xFFFFFFFFL` without overflow or false idempotency diffs. *(Pinned in Task 2)*
5. **Negative ACE verification & selective `-Revoke`:** `setup-windhawk-ctl-acl.ps1 -VerifyOnly` must FAIL if a critical mod has a user write ACE (tested on an HKCU tree with inheritance disabled on the test root), and `-Revoke` must remove only non-palette explicit user ACEs while keeping the 6 palette mods intact unless `-IncludePaletteMods` is passed. *(Pinned in Task 1)*

---

## File Structure

- **Create:** `extras/windhawk/windhawk-common.ps1` — Shared constants, critical-mod classifier, DACL canonicalizer, SID/ACE verifiers, DWORD converter, and Canary watchdog helpers.
- **Create:** `extras/windhawk/setup-windhawk-ctl-acl.ps1` — One-time elevated ACL setup, `-DryRun`, `-VerifyOnly` (positive + negative checks), and `-Revoke`.
- **Create:** `extras/windhawk/windhawk-ctl.ps1` — Unified zero-UAC CLI (`list`, `get`, `enable`, `disable`, `set-setting`, `delete-setting`, `set-mod-filter`, `get-engine-exclude`, `set-engine-exclude`, `rollback`, `export-backup`).
- **Modify:** `extras/windhawk/apply-hyprland-mod-profile.ps1` — Least-privilege non-elevated registry writes with clear ACL error message.
- **Modify:** `extras/windhawk/apply-performance-exclusions.ps1` — Remove `#Requires -RunAsAdministrator`, add `-RegistryRoot` and `-DryRun`, least-privilege registry writes, graceful Defender warning when non-admin.
- **Create:** `scripts/test_windhawk_ctl.py` — Complete hermetic pytest test suite against disposable `HKCU` trees.
- **Modify:** `extras/windhawk/README.md`, `README.md`, `home/dot_gemini/config/skills/windows-dotfiles-setup/references/wm-and-input.md` — Document zero-UAC workflow and agent discovery.

---

### Task 1: Shared Helpers (`windhawk-common.ps1`) & Fail-Closed ACL Setup (`setup-windhawk-ctl-acl.ps1`)

**Files:**
- Create: `extras/windhawk/windhawk-common.ps1`
- Create: `extras/windhawk/setup-windhawk-ctl-acl.ps1`
- Test: `scripts/test_windhawk_ctl.py`

**Interfaces:**
- Consumes: .NET `Microsoft.Win32.Registry`, `System.Security.AccessControl`.
- Produces (dot-sourced from `extras/windhawk/windhawk-common.ps1`):
  - Variables: `$script:WindhawkCriticalMods` (`string[]`), `$script:WindhawkCriticalProcessRegex` (`string`), `$script:WindhawkPaletteWhitelist` (`string[]`), `$script:WindhawkRequiredSystemSids` (`string[]`), `$script:WindhawkForbiddenModValues` (`string[]`)
  - Functions:
    - `Split-WindhawkRegistryPath([string]$Path) -> hashtable @{ Hive; SubPath; IsHklm }`
    - `Test-WindhawkIsAdministrator() -> bool`
    - `Resolve-WindhawkTargetSid([string]$AccountName) -> SecurityIdentifier`
    - `Assert-WindhawkSafeModName([string]$ModName) -> void` (throws if empty, contains `\`, `/`, `..`, or null char; allows `@`)
    - `Test-WindhawkCriticalProcessList([string]$ProcessList) -> bool`
    - `Get-WindhawkModCriticalReason([string]$ModName, [Microsoft.Win32.RegistryKey]$ModKey) -> string` (returns `""` if eligible, or reason string if critical)
    - `ConvertTo-WindhawkRegDwordInt32([int64]$Value) -> int32`
    - `ConvertTo-WindhawkUnsignedDwordInt64($RawValue) -> int64`
    - `ConvertTo-WindhawkCanonicalRegistrySecurity([RegistrySecurity]$Acl) -> RegistrySecurity`
    - `Test-WindhawkSystemAcesIntact([hashtable]$RootInfo, [string]$SubPath) -> string[]` (missing SIDs)
    - `Test-WindhawkUserWriteAce([hashtable]$RootInfo, [string]$SubPath, [SecurityIdentifier]$UserSid) -> bool`
    - `Test-WindhawkSubKeyExists([hashtable]$RootInfo, [string]$SubPath) -> bool`
    - `Get-WindhawkProcessPidSet([string]$ProcessName) -> int[]`
    - `Test-WindhawkInitialPidsSurvived([int[]]$BeforeIds, [int[]]$AfterIds) -> bool`
    - `Get-WindhawkRecentShellCrashEvents([datetime]$SinceUtc) -> string[]`

- [ ] **Step 1: Write failing hermetic tests for `setup-windhawk-ctl-acl.ps1` in `scripts/test_windhawk_ctl.py`**

Create `scripts/test_windhawk_ctl.py` with a pytest fixture `hkcu_windhawk_engine` that builds a disposable `HKCU:\Software\ChezmoiWindhawkCtlTest_<uuid>\Engine` tree (with `SetAccessRuleProtection($true, $false)` + explicit `FullControl` for the current user ONLY on the root during setup, then explicit `ReadKey`-only or stripped write on child keys to test ACL grants accurately, cleaned up in `finally`) containing:
- Eligible mods: `translucent-windows` (palette mod), `alt-tab-flip-3d`, `prevent-focus-stealing`, `local@custom-mod` (each with `\Settings` and `Include`/`Disabled`/`Version` values)
- Static critical mods: `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows`
- Dynamic critical mods: `synth-dwm-upper` (`Include = "DWM.EXE"`), `synth-winlogon-path` (`Include = "C:\\Windows\\System32\\winlogon.exe"`), `synth-lockapp-custom` (`Include = "explorer.exe"`, `IncludeCustom = "explorer.exe|LockApp.exe"`)
- `Engine\Settings` with `Exclude = "pwsh.exe|git.exe"`, `Include = "winlogon.exe|logonui.exe"`, `InjectIntoCriticalProcesses = 0`

Add failing tests:
- `test_setup_acl_dry_run_classifies_eligible_and_critical`: runs `setup-windhawk-ctl-acl.ps1 -RegistryRoot <hkcu> -DryRun`, asserts exit `0`, asserts `DRY-RUN ACL:` for eligible mods + `Settings`, asserts `SKIP-CRITICAL:` for all 4 static critical mods AND all 3 synthetic dynamic critical mods.
- `test_setup_acl_apply_canonicalizes_non_canonical_dacl_and_verifies`: injects a non-canonical DACL (explicit Allow after inherited Allow) on one eligible mod, runs `setup-windhawk-ctl-acl.ps1 -RegistryRoot <hkcu> -SkipRestorePoint -SkipBackup`, asserts exit `0` and `AreAccessRulesCanonical == True`, asserts `-VerifyOnly` exits `0`, asserts all eligible mods + `Settings` have `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey` (and NO `Delete`), and asserts none of the 7 critical mods have user write ACE.
- `test_setup_acl_verify_fails_if_critical_mod_has_write_ace`: adds an explicit `SetValue` ACE for current user onto `uxtheme-hook` in the isolated HKCU tree, runs `-VerifyOnly`, asserts exit `1` and `FAIL:` mentioning `uxtheme-hook`.
- `test_setup_acl_revoke_preserves_palette_mods_by_default_and_revokes_all_with_flag`: runs `-Revoke` (without `-IncludePaletteMods`), asserts `translucent-windows` keeps user write ACE while `alt-tab-flip-3d` and `Settings` lose it; then runs `-Revoke -IncludePaletteMods` and asserts `translucent-windows` also loses it.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py -v`
Expected: FAIL because `setup-windhawk-ctl-acl.ps1` does not exist yet.

- [ ] **Step 3: Implement `extras/windhawk/windhawk-common.ps1`**

Implement all shared constants and functions declared in the Interfaces block above. Use exact constants from Global Constraints (`$WindhawkCriticalMods`, `$WindhawkCriticalProcessRegex`, `$WindhawkPaletteWhitelist`, `$WindhawkRequiredSystemSids`, `$WindhawkForbiddenModValues`). Implement `ConvertTo-WindhawkCanonicalRegistrySecurity` with the 5-bucket ordering (`expDeny`, `expAllow`, `inhDeny`, `inhAllow`, `other`) matching `setup-palette-sync-acl.ps1`. Implement `ConvertTo-WindhawkRegDwordInt32` using `0xFFFFFFFFL` bitmask + `BitConverter.ToInt32`.

- [ ] **Step 4: Implement `extras/windhawk/setup-windhawk-ctl-acl.ps1`**

Dot-source `Join-Path $PSScriptRoot "windhawk-common.ps1"`. Implement parameters:
- `[string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine"`
- `[string]$TargetUser = ""`
- `[string]$BackupDir = ""`
- `[switch]$SkipRestorePoint`
- `[switch]$SkipBackup`
- `[switch]$VerifyOnly`
- `[switch]$DryRun`
- `[switch]$Revoke`
- `[switch]$IncludePaletteMods`

Implement:
- Dynamic enumeration of `$RegistryRoot\Mods\*` sorted alphabetically, skipping invalid names and classifying critical vs eligible via `Get-WindhawkModCriticalReason`.
- `-DryRun` (no Admin required, prints `DRY-RUN ACL:` and `SKIP-CRITICAL:`).
- `-VerifyOnly` (no Admin required; checks positive ACE + system SIDs on eligible mods + `Settings`, AND negative check failing if any critical mod has user write ACE via `Test-WindhawkUserWriteAce`).
- Apply mode (Admin required for HKLM; optional restore point `Pre-Windhawk-Ctl-ACL` with graceful `WARN:`; timestamped backup `ctl-acl-<timestamp>\{mods-settings.reg,engine-settings.reg,userprofile.json}`; before/after `Test-WindhawkSystemAcesIntact` on HKLM; canonicalize DACL; additive `RegistryAccessRule` with `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey`, `InheritanceFlags.None`, `PropagationFlags.None`, `Allow`).
- `-Revoke` mode (Admin required for HKLM; canonicalize DACL; remove ONLY non-inherited explicit Allow ACEs matching `$targetSid` from `Engine\Settings` and eligible mods excluding `$WindhawkPaletteWhitelist` unless `-IncludePaletteMods` is set; re-verify system ACEs on HKLM).

- [ ] **Step 5: Run Task 1 tests and verify they pass**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py -v`
Expected: PASS (all 4 ACL tests green).

- [ ] **Step 6: Commit Task 1**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windhawk/windhawk-common.ps1 extras/windhawk/setup-windhawk-ctl-acl.ps1 scripts/test_windhawk_ctl.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(windhawk): add shared policy helpers and fail-closed windhawk-ctl ACL setup"
```

---

### Task 2: Unified Zero-UAC CLI (`extras/windhawk/windhawk-ctl.ps1`)

**Files:**
- Create: `extras/windhawk/windhawk-ctl.ps1`
- Test: `scripts/test_windhawk_ctl.py`

**Interfaces:**
- Consumes: `extras/windhawk/windhawk-common.ps1` (all helpers from Task 1).
- Produces: CLI `extras/windhawk/windhawk-ctl.ps1` with positional `[ValidateSet("list","get","enable","disable","set-setting","delete-setting","set-mod-filter","get-engine-exclude","set-engine-exclude","rollback","export-backup")][string]$Action` and parameters:
  - `-Mod [string]`, `-Name [string]`, `-Value [object]`, `-Type [ValidateSet("","String","DWord","QWord","ExpandString","MultiString")][string]`, `-Include [string]`, `-Exclude [string]`, `-IncludeCustom [string]`, `-ExcludeCustom [string]`, `-Processes [string[]]`, `-Add [string[]]`, `-Remove [string[]]`, `-EngineSettings [switch]`, `-ActiveOnly [switch]`, `-Force [switch]`, `-OutputDir [string]`, `-RegistryRoot [string]`, `-SnapshotDir [string]`, `-DryRun [switch]`, `-Json [switch]`, `-Canary [switch]`, `-WatchdogSeconds [int]`, `-SimulateWatchdogFailure [switch]`.

- [ ] **Step 1: Write failing hermetic tests for `windhawk-ctl.ps1` in `scripts/test_windhawk_ctl.py`**

Add tests covering every action and Review Focus item:
- `test_ctl_list_and_get_json_and_local_at_mod`: verifies `list -Json` returns all mods with accurate `Critical`, `CriticalReason`, `Writable`, `Disabled`, including `local@custom-mod`, and `list -ActiveOnly -Json` filters `Disabled == 0`; verifies `get -Mod uxtheme-hook -Json` works read-only on critical mods and `get -Mod alt-tab-flip-3d -Json` returns metadata + settings.
- `test_ctl_rejects_path_traversal_and_critical_mods`: verifies `-Mod ..\Settings` and `-Mod foo/bar` exit non-zero; verifies `enable`, `disable`, `set-setting`, `delete-setting`, `set-mod-filter`, and `rollback` all reject `uxtheme-hook`, `custom-corner-radius`, `synth-dwm-upper`, and `synth-lockapp-custom` with non-zero exit without modifying registry.
- `test_ctl_enable_disable_idempotent_and_rollback`: toggles `alt-tab-flip-3d` `disable` → verifies `Disabled=1` + snapshot saved → second `disable` outputs `SKIP:` → `rollback -Mod alt-tab-flip-3d` restores `Disabled=0` → `enable` outputs `SKIP:`.
- `test_ctl_set_and_delete_setting_types_high_bit_dword_and_preserve_kind`:
  - `set-setting` on existing `REG_DWORD` value with `-Type` omitted preserves `DWord` (NOT `String`).
  - `set-setting` with `-Type DWord -Value 4294967295` (`0xFFFFFFFF`) writes valid `REG_DWORD`, bumps `SettingsChangeTime`, second identical call outputs `SKIP:` without bumping `SettingsChangeTime`, `-Force` bumps it.
  - `set-setting` on a mod lacking `\Settings` creates `\Settings` and writes `String` by default.
  - `set-setting` with `MultiString` and `ExpandString` works and round-trips through `rollback`.
  - `delete-setting` removes value, bumps `SettingsChangeTime`, second call outputs `SKIP:`, `rollback` restores deleted value verbatim (including `0xFFFFFFFF` `DWord`).
- `test_ctl_set_mod_filter_and_blocks_critical_and_forbidden`: updates `ExcludeCustom` and `IncludeCustom` on `prevent-focus-stealing`, verifies idempotency and rollback; verifies `-Include "C:\Windows\System32\winlogon.exe"` and `-IncludeCustom "explorer.exe|DWM.EXE"` are rejected with non-zero exit.
- `test_ctl_engine_exclude_modes_and_rollback`: tests `get-engine-exclude -Json`, `set-engine-exclude -Add @("mpv.exe", "GIT.EXE")` (deduplicates case-insensitively), `-Remove @("pwsh.exe")`, `-Processes @("a.exe", "b.exe")`, rejects invalid entry containing `|` or empty string, never alters `Engine\Settings\Include` or `InjectIntoCriticalProcesses`, and `rollback -EngineSettings` restores original `Exclude`.
- `test_ctl_canary_rollback_on_simulated_failure`: tests both `set-setting -Canary -WatchdogSeconds 0 -SimulateWatchdogFailure` and `disable -Canary -WatchdogSeconds 0 -SimulateWatchdogFailure` — asserts exit `1`, `ROLLBACK:` output, original value/`Disabled` restored, and `SettingsChangeTime` bumped.
- `test_ctl_dry_run_makes_no_changes_or_snapshots`: tests `disable`, `set-setting`, `set-engine-exclude` with `-DryRun` — asserts exit `0`, `DRY-RUN`, zero registry writes, and empty snapshot dir.
- `test_ctl_permission_denied_exits_2`: strips write ACE from one eligible mod in the isolated HKCU tree and attempts `disable` — asserts exit code `2` and output mentioning `setup-windhawk-ctl-acl.ps1`.
- `test_ctl_export_backup`: runs `export-backup -RegistryRoot <hkcu> -OutputDir <tmp_dir>` and verifies `mods-settings.reg` is generated and non-empty (skipping `userprofile.json` copy gracefully if absent or copying when present).

- [ ] **Step 2: Run new tests to verify they fail**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py -k "test_ctl_" -v`
Expected: FAIL because `windhawk-ctl.ps1` does not exist yet.

- [ ] **Step 3: Implement `extras/windhawk/windhawk-ctl.ps1`**

Dot-source `windhawk-common.ps1`. Implement:
- Helper `Open-ModKeyLeastPrivilege` (`QueryValues | SetValue`, optional `CreateSubKey`) translating `UnauthorizedAccessException`/`SecurityException` into `Write-Output "ERR: Permission denied ... Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once."` and `exit 2`.
- Full mod snapshot capture/restore (`Disabled`, `Include`, `Exclude`, `IncludeCustom`, `ExcludeCustom`, `SettingsChangeTime`, and full `\Settings` entries with Base64 for `Binary` and unsigned `int64` for `DWord`) saved to `$SnapshotDir\<safe-mod-file>.json`, plus engine snapshot `$SnapshotDir\_engine-settings.json`.
- Canary watchdog helper shared by `enable`, `disable`, `set-setting`, `delete-setting` (skipping `explorer.exe` PID check only when `$Mod -eq "icon-resource-redirect"`, matching `apply-windhawk-theme.ps1`).
- All 11 actions per Spec Section 5.3, enforcing `Assert-WindhawkSafeModName`, `Get-WindhawkModCriticalReason`, `Test-WindhawkCriticalProcessList`, and rejecting any forbidden mod value names.
- In `set-setting`: if `$Type` is empty and `$Name` already exists in `\Settings`, read `$settingsKey.GetValueKind($Name)` and preserve it; otherwise default to `String`.
- In `export-backup`: derive `reg.exe export` path cleanly from `$RegistryRoot` (`HKLM\...` or `HKCU\...`) so hermetic `HKCU` tests work identically to `HKLM`, and copy `C:\ProgramData\Windhawk\userprofile.json` only when `$rootInfo.IsHklm` and the file exists.

- [ ] **Step 4: Run all tests in `scripts/test_windhawk_ctl.py` and verify they pass**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py -v`
Expected: PASS (all Task 1 + Task 2 tests green).

- [ ] **Step 5: Commit Task 2**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windhawk/windhawk-ctl.ps1 scripts/test_windhawk_ctl.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "feat(windhawk): add unified zero-UAC windhawk-ctl CLI with snapshots and canary rollback"
```

---

### Task 3: Adapt Existing Scripts for Zero-UAC (`apply-hyprland-mod-profile.ps1` & `apply-performance-exclusions.ps1`)

**Files:**
- Modify: `extras/windhawk/apply-hyprland-mod-profile.ps1`
- Modify: `extras/windhawk/apply-performance-exclusions.ps1`
- Test: `scripts/test_windhawk_ctl.py` (add tests) & `scripts/test_windhawk_theme.py` (regression)

**Interfaces:**
- Consumes: `extras/windhawk/windhawk-common.ps1` (optional dot-source or self-contained least-privilege open) + existing `apply-hyprland-mod-profile.ps1` CLI contract (`-RegistryRoot`, `-BackupDir`, `-SkipBackup`, `-VerifyOnly`, `-DryRun`).
- Produces:
  - `apply-hyprland-mod-profile.ps1`: works without Admin when user has `QueryValues | SetValue` ACE on target mods; opens keys with least-privilege rights; fails with clear guidance referencing `setup-windhawk-ctl-acl.ps1` on `UnauthorizedAccessException`.
  - `apply-performance-exclusions.ps1`: removes `#Requires -RunAsAdministrator`; adds `[string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine"` and `[switch]$DryRun`; updates `Engine\Settings\Exclude` and `Engine\Mods\prevent-focus-stealing\Include` with least-privilege rights; emits clean `WARN:` for Defender exclusions when non-elevated and `-SkipDefender` is omitted.

- [ ] **Step 1: Write failing tests for zero-UAC adapted scripts in `scripts/test_windhawk_ctl.py`**

Add tests:
- `test_apply_hyprland_mod_profile_has_no_hard_admin_gate_and_uses_least_privilege`: asserts `apply-hyprland-mod-profile.ps1` does NOT throw on non-admin pre-check, works on the isolated HKCU tree (`-SkipBackup`), sets `Disabled = 1` on the 3 macOS mods, and `-VerifyOnly` exits `0`.
- `test_apply_performance_exclusions_zero_uac_hkcu`: runs `apply-performance-exclusions.ps1 -RegistryRoot <hkcu> -SkipDefender` without Admin, asserts exit `0`, asserts `Engine\Settings\Exclude` contains `glazewm-palette-switcher.exe`, `mpv.exe`, `sioyek.exe` and NOT `zebar.exe`, asserts `prevent-focus-stealing\Include == "electron.exe|brave.exe|chrome.exe"`, and tests `-DryRun` makes no changes.
- `test_apply_performance_exclusions_warns_cleanly_on_defender_without_admin`: runs `apply-performance-exclusions.ps1 -RegistryRoot <hkcu>` (without `-SkipDefender`) from non-elevated shell, asserts exit `0` and output contains `WARN:` mentioning Defender/Admin while still updating Windhawk exclusions.

- [ ] **Step 2: Run new tests to verify they fail**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py -k "test_apply_" -v`
Expected: FAIL (`apply-performance-exclusions.ps1` fails `#Requires -RunAsAdministrator` / missing `-RegistryRoot`).

- [ ] **Step 3: Update `extras/windhawk/apply-hyprland-mod-profile.ps1`**

Replace `if ($isHklm -and -not (Test-IsAdministrator))` hard gate with least-privilege `OpenSubKey($sub, ReadWriteSubTree, QueryValues | SetValue)` wrapped in `try/catch [UnauthorizedAccessException],[SecurityException]` throwing a clear message pointing to `extras\windhawk\setup-windhawk-ctl-acl.ps1`. Preserve all existing parameters, outputs (`OK:`, `SKIP:`, `DRY-RUN`), and behavior so `scripts/test_windhawk_theme.py` stays 100% green.

- [ ] **Step 4: Update `extras/windhawk/apply-performance-exclusions.ps1`**

Remove `#Requires -RunAsAdministrator`. Add `param([switch]$SkipDefender, [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine", [switch]$DryRun)`. Dot-source `windhawk-common.ps1`, open `Settings` and `Mods\prevent-focus-stealing` with `QueryValues | SetValue`, handle `UnauthorizedAccessException` with clear guidance to run `setup-windhawk-ctl-acl.ps1`, and guard the Defender `Add-MpPreference` block with `if (-not (Test-WindhawkIsAdministrator))` emitting `WARN:` instead of failing when non-elevated.

- [ ] **Step 5: Run tests + regression suite**

Run: `pytest C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_ctl.py C:\Users\forro\.local\share\chezmoi\scripts\test_windhawk_theme.py -v`
Expected: PASS (100% of new and existing Windhawk tests green).

- [ ] **Step 6: Commit Task 3**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windhawk/apply-hyprland-mod-profile.ps1 extras/windhawk/apply-performance-exclusions.ps1 scripts/test_windhawk_ctl.py
git -C C:\Users\forro\.local\share\chezmoi commit -m "refactor(windhawk): enable zero-UAC least-privilege writes in hyprland profile and exclusions scripts"
```

---

### Task 4: Documentation, Skill Update & Full Pre-Rollout Validation

**Files:**
- Modify: `extras/windhawk/README.md`
- Modify: `README.md`
- Modify: `home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md`
- Modify: `home/dot_gemini/config/skills/windows-dotfiles-setup/references/wm-and-input.md`

- [ ] **Step 1: Update documentation and agent skill**

Update:
- `extras/windhawk/README.md`: document `setup-windhawk-ctl-acl.ps1` (one-time Admin setup + `-VerifyOnly` + `-Revoke`), `windhawk-ctl.ps1` subcommands/guardrails, critical-mod blocklist (4 mods + dynamic process check), and zero-UAC execution of `apply-hyprland-mod-profile.ps1` / `apply-performance-exclusions.ps1`.
- `README.md`: brief note in the Windhawk section mentioning `setup-windhawk-ctl-acl.ps1` + `windhawk-ctl.ps1` (preserving all hex color values untouched so `sync_palette.py --check` stays exit `0`).
- `home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md` & `references/wm-and-input.md`: update the Windhawk row in `SKILL.md` and Section 7 (`Windhawk`) in `wm-and-input.md` so future agent sessions know to use `extras/windhawk/windhawk-ctl.ps1` directly without asking the user for Admin PowerShell on any non-critical mod or `Engine\Settings\Exclude`.

- [ ] **Step 2: Run full validation suite**

Run:
```powershell
Set-Location C:\Users\forro\.local\share\chezmoi
python scripts/sync_palette.py --check
pytest scripts/test_windhawk_ctl.py scripts/test_windhawk_theme.py scripts/test_windows_theme.py scripts/test_sync_palette.py scripts/test_yasb_setup.py -q
```
Expected: `sync_palette.py --check` exit `0`, all pytest suites PASS.

- [ ] **Step 3: Commit Task 4**

```powershell
git -C C:\Users\forro\.local\share\chezmoi add extras/windhawk/README.md README.md home/dot_gemini/config/skills/windows-dotfiles-setup/SKILL.md home/dot_gemini/config/skills/windows-dotfiles-setup/references/wm-and-input.md docs/superpowers/specs/2026-12-26-windhawk-ctl-zero-uac-design.md docs/superpowers/plans/2026-12-26-windhawk-ctl-zero-uac.md
git -C C:\Users\forro\.local\share\chezmoi commit -m "docs(windhawk): document zero-UAC windhawk-ctl workflow and update dotfiles skill"
```

---

### Task 5: Whole-Branch Review, One-Time Admin ACL Rollout & Live Zero-UAC Verification

**Files:**
- Runtime: `HKLM\SOFTWARE\Windhawk\Engine` (via 1x user Admin run of `setup-windhawk-ctl-acl.ps1`)
- Deploy: `chezmoi apply -v` (deploys updated `windows-dotfiles-setup` skill)

- [ ] **Step 1: Dispatch independent whole-branch review before touching `HKLM`**

Review all diffs in `extras/windhawk/` and `scripts/test_windhawk_ctl.py` for ACL safety, DACL canonicalization, critical-mod bypasses, Registry type handling, and rollback correctness. Fix any critical/important issues with RED→GREEN tests before proceeding.

- [ ] **Step 2: Dry-run against live `HKLM` (read-only, zero-UAC)**

Run:
```powershell
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-windhawk-ctl-acl.ps1" -TargetUser "DESKTOP-T091PRK\forro" -DryRun
```
Expected: Lists all ~41 eligible mods + `Engine\Settings` and `SKIP-CRITICAL:` for `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows`.

- [ ] **Step 3: User runs the one-time elevated ACL setup**

Ask user to run ONCE in an elevated PowerShell:
```powershell
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-windhawk-ctl-acl.ps1" -TargetUser "DESKTOP-T091PRK\forro" -SkipRestorePoint
```
Expected: Timestamped backup saved + `OK: Windhawk ctl ACL setup complete`.

- [ ] **Step 4: Live zero-UAC verification (agent runs without Admin)**

Run:
```powershell
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\setup-windhawk-ctl-acl.ps1" -TargetUser "DESKTOP-T091PRK\forro" -VerifyOnly
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\windhawk-ctl.ps1" list
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\apply-performance-exclusions.ps1" -SkipDefender
& "C:\Users\forro\.local\share\chezmoi\extras\windhawk\windhawk-ctl.ps1" get-engine-exclude
chezmoi apply -v --no-tty
```
Also verify Event Log (`Application Error ID 1000` count = `0`) and confirm `windhawk-ctl.ps1 disable -Mod uxtheme-hook` is rejected fail-closed.

- [ ] **Step 5: Merge/push and report completion**

Ensure working tree is clean, all tests pass, and push to `origin/main` when ready.
