"""Hermetic tests for zero-UAC Windhawk control (windhawk-ctl + fail-closed ACLs)."""

from __future__ import annotations

import json
import subprocess
import uuid
import winreg
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WINDHAWK_DIR = REPO / "extras" / "windhawk"
SETUP_CTL_ACL_SCRIPT = WINDHAWK_DIR / "setup-windhawk-ctl-acl.ps1"
CTL_SCRIPT = WINDHAWK_DIR / "windhawk-ctl.ps1"
HYPRLAND_PROFILE_SCRIPT = WINDHAWK_DIR / "apply-hyprland-mod-profile.ps1"
PERF_EXCLUSIONS_SCRIPT = WINDHAWK_DIR / "apply-performance-exclusions.ps1"


def _run_pwsh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _create_isolated_engine_tree(root_subpath: str, *, grant_user_write: bool = False) -> None:
    """Create a disposable HKCU Windhawk Engine tree with isolated ACLs (no inherited FullControl)."""
    ps = r"""
$ErrorActionPreference = 'Stop'
$rootSub = '__ROOT__'
$grantWrite = __GRANT__
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User

function Set-IsolatedReadOnlyAcl {
    param([string]$SubPath, [bool]$AllowWrite)
    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
        $SubPath,
        [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
        ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
    )
    try {
        $acl = New-Object System.Security.AccessControl.RegistrySecurity
        $acl.SetAccessRuleProtection($true, $false)
        $rights = [System.Security.AccessControl.RegistryRights]::ReadKey `
            -bor [System.Security.AccessControl.RegistryRights]::ReadPermissions `
            -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions
        if ($AllowWrite) {
            $rights = $rights `
                -bor [System.Security.AccessControl.RegistryRights]::SetValue `
                -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey
        }
        $rule = New-Object System.Security.AccessControl.RegistryAccessRule(
            $me,
            $rights,
            [System.Security.AccessControl.InheritanceFlags]::None,
            [System.Security.AccessControl.PropagationFlags]::None,
            [System.Security.AccessControl.AccessControlType]::Allow
        )
        $acl.AddAccessRule($rule)
        $k.SetAccessControl($acl)
    } finally {
        $k.Close()
    }
}

$mods = @(
    @{ Name = 'translucent-windows'; Disabled = 0; Include = '*'; Version = '1.8.2'; HasSettings = $true; Critical = $false; Settings = @{ 'ImmersiveDarkTitle' = 1; 'BackgroundEffects.type' = 'acrylicblur' } },
    @{ Name = 'alt-tab-flip-3d'; Disabled = 0; Include = 'windhawk.exe|explorer.exe'; Version = '1.8.0'; HasSettings = $true; Critical = $false; Settings = @{ 'angle' = 35; 'theme' = 'dark' } },
    @{ Name = 'prevent-focus-stealing'; Disabled = 0; Include = '*'; Version = '1.0.0'; HasSettings = $true; Critical = $false; Settings = @{} },
    @{ Name = 'local@custom-mod'; Disabled = 1; Include = 'explorer.exe'; Version = '0.1.0'; HasSettings = $false; Critical = $false; Settings = @{} },
    @{ Name = 'volu-macos-volume-hud'; Disabled = 0; Include = 'windhawk.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $false; Settings = @{} },
    @{ Name = 'macos-minimize-animation'; Disabled = 0; Include = '*'; Version = '1.0.0'; HasSettings = $true; Critical = $false; Settings = @{} },
    @{ Name = 'taskbar-dock-animation-plus'; Disabled = 0; Include = 'explorer.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $false; Settings = @{} },
    @{ Name = 'uxtheme-hook'; Disabled = 0; Include = 'winlogon.exe|explorer.exe|logonui.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{ 'foo' = 'bar' } },
    @{ Name = 'lock-screen-clock-styler'; Disabled = 0; Include = 'LockApp.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} },
    @{ Name = 'custom-corner-radius'; Disabled = 1; Include = 'dwm.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} },
    @{ Name = 'wobbly-windows'; Disabled = 1; Include = 'dwm.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} },
    @{ Name = 'synth-dwm-upper'; Disabled = 0; Include = 'DWM.EXE'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} },
    @{ Name = 'synth-winlogon-path'; Disabled = 0; Include = 'C:\Windows\System32\winlogon.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} },
    @{ Name = 'synth-lockapp-custom'; Disabled = 0; Include = 'explorer.exe'; IncludeCustom = 'explorer.exe|LockApp.exe'; Version = '1.0.0'; HasSettings = $true; Critical = $true; Settings = @{} }
)

$baseKey = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($rootSub)
$settingsKey = $baseKey.CreateSubKey('Settings')
$settingsKey.SetValue('Exclude', 'pwsh.exe|git.exe', [Microsoft.Win32.RegistryValueKind]::String)
$settingsKey.SetValue('Include', 'winlogon.exe|logonui.exe', [Microsoft.Win32.RegistryValueKind]::String)
$settingsKey.SetValue('InjectIntoCriticalProcesses', 0, [Microsoft.Win32.RegistryValueKind]::DWord)
$settingsKey.Close()

$modsKey = $baseKey.CreateSubKey('Mods')
foreach ($m in $mods) {
    $mk = $modsKey.CreateSubKey($m.Name)
    $mk.SetValue('Disabled', [int]$m.Disabled, [Microsoft.Win32.RegistryValueKind]::DWord)
    $mk.SetValue('Include', [string]$m.Include, [Microsoft.Win32.RegistryValueKind]::String)
    $mk.SetValue('Exclude', '', [Microsoft.Win32.RegistryValueKind]::String)
    if ($m.ContainsKey('IncludeCustom')) {
        $mk.SetValue('IncludeCustom', [string]$m.IncludeCustom, [Microsoft.Win32.RegistryValueKind]::String)
    }
    $mk.SetValue('Version', [string]$m.Version, [Microsoft.Win32.RegistryValueKind]::String)
    $mk.SetValue('LibraryFileName', "$($m.Name)_1.0.0.dll", [Microsoft.Win32.RegistryValueKind]::String)
    $mk.SetValue('SettingsChangeTime', 1700000000, [Microsoft.Win32.RegistryValueKind]::DWord)
    if ($m.HasSettings) {
        $sk = $mk.CreateSubKey('Settings')
        foreach ($kv in $m.Settings.GetEnumerator()) {
            if ($kv.Value -is [int]) {
                $sk.SetValue($kv.Key, [int]$kv.Value, [Microsoft.Win32.RegistryValueKind]::DWord)
            } else {
                $sk.SetValue($kv.Key, [string]$kv.Value, [Microsoft.Win32.RegistryValueKind]::String)
            }
        }
        $sk.Close()
    }
    $mk.Close()
}
$modsKey.Close()
$baseKey.Close()

# Lock down child ACLs (no inherited FullControl)
Set-IsolatedReadOnlyAcl -SubPath "$rootSub\Settings" -AllowWrite $grantWrite
foreach ($m in $mods) {
    $allow = $grantWrite -and (-not $m.Critical)
    Set-IsolatedReadOnlyAcl -SubPath "$rootSub\Mods\$($m.Name)" -AllowWrite $allow
    if ($m.HasSettings) {
        Set-IsolatedReadOnlyAcl -SubPath "$rootSub\Mods\$($m.Name)\Settings" -AllowWrite $allow
    }
}
""".replace("__ROOT__", root_subpath).replace("__GRANT__", "$true" if grant_user_write else "$false")
    res = _run_pwsh(["-Command", ps])
    assert res.returncode == 0, f"Fixture setup failed:\n{res.stderr}\n{res.stdout}"


def _cleanup_isolated_engine_tree(root_subpath: str) -> None:
    """Restore FullControl on isolated HKCU keys and delete the disposable tree."""
    ps = r"""
$rootSub = '__ROOT__'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$fullRule = New-Object System.Security.AccessControl.RegistryAccessRule(
    $me,
    [System.Security.AccessControl.RegistryRights]::FullControl,
    [System.Security.AccessControl.InheritanceFlags]::ContainerInherit,
    [System.Security.AccessControl.PropagationFlags]::None,
    [System.Security.AccessControl.AccessControlType]::Allow
)
function Restore-TreeAcl([string]$Sub) {
    $k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
        $Sub,
        [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
        ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions -bor [System.Security.AccessControl.RegistryRights]::EnumerateSubKeys)
    )
    if ($null -eq $k) { return }
    try {
        $acl = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
        $acl.SetAccessRuleProtection($false, $false)
        $acl.AddAccessRule($fullRule)
        $k.SetAccessControl($acl)
        foreach ($child in @($k.GetSubKeyNames())) {
            Restore-TreeAcl "$Sub\$child"
        }
    } finally {
        $k.Close()
    }
}
$parentSub = Split-Path -Parent $rootSub
Restore-TreeAcl $parentSub
$parent = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software', $true)
if ($parent) {
    try {
        $leaf = Split-Path -Leaf $parentSub
        $parent.DeleteSubKeyTree($leaf, $false)
    } finally {
        $parent.Close()
    }
}
""".replace("__ROOT__", root_subpath)
    _run_pwsh(["-Command", ps])


@pytest.fixture
def hkcu_engine_locked():
    tag = f"ChezmoiWindhawkCtlTest_{uuid.uuid4().hex[:10]}"
    sub = rf"Software\{tag}\Engine"
    _create_isolated_engine_tree(sub, grant_user_write=False)
    try:
        yield f"HKCU:\\{sub}", sub
    finally:
        _cleanup_isolated_engine_tree(sub)


@pytest.fixture
def hkcu_engine_writable():
    tag = f"ChezmoiWindhawkCtlTest_{uuid.uuid4().hex[:10]}"
    sub = rf"Software\{tag}\Engine"
    _create_isolated_engine_tree(sub, grant_user_write=True)
    try:
        yield f"HKCU:\\{sub}", sub
    finally:
        _cleanup_isolated_engine_tree(sub)


# ---------------------------------------------------------------------------
# Task 1: setup-windhawk-ctl-acl.ps1
# ---------------------------------------------------------------------------

def test_setup_acl_dry_run_classifies_eligible_and_critical(hkcu_engine_locked):
    reg_root, _ = hkcu_engine_locked
    res = _run_pwsh(["-File", str(SETUP_CTL_ACL_SCRIPT), "-RegistryRoot", reg_root, "-DryRun"])
    assert res.returncode == 0, res.stderr + res.stdout
    out = res.stdout

    for eligible in ("translucent-windows", "alt-tab-flip-3d", "prevent-focus-stealing", "local@custom-mod"):
        assert f"DRY-RUN ACL: {reg_root}\\Mods\\{eligible}" in out
    assert f"DRY-RUN ACL: {reg_root}\\Settings" in out

    for critical in (
        "uxtheme-hook",
        "lock-screen-clock-styler",
        "custom-corner-radius",
        "wobbly-windows",
        "synth-dwm-upper",
        "synth-winlogon-path",
        "synth-lockapp-custom",
    ):
        assert f"SKIP-CRITICAL: {critical}" in out
        assert f"DRY-RUN ACL: {reg_root}\\Mods\\{critical}" not in out


def test_setup_acl_apply_canonicalizes_non_canonical_dacl_and_verifies(hkcu_engine_locked):
    reg_root, sub = hkcu_engine_locked
    # Inject a non-canonical DACL (explicit Allow + explicit Deny appended after inherited/explicit) on alt-tab-flip-3d
    inject_ps = r"""
$ErrorActionPreference = 'Stop'
$sub = '__SUB__\Mods\alt-tab-flip-3d'
$capSid = 'S-1-15-3-1024-1065365936-1281604716-3511738428-1654721687-432734479-3232135806-4053264122-3456934681'
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
    $sub,
    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
    ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
)
try {
    $sd = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $raw = New-Object System.Security.AccessControl.RawSecurityDescriptor($sd.GetSecurityDescriptorBinaryForm(), 0)
    $capAce = New-Object System.Security.AccessControl.CommonAce(
        [System.Security.AccessControl.AceFlags]::None,
        [System.Security.AccessControl.AceQualifier]::AccessAllowed,
        0x00020019,
        (New-Object System.Security.Principal.SecurityIdentifier($capSid)),
        $false,
        $null
    )
    $denyAce = New-Object System.Security.AccessControl.CommonAce(
        [System.Security.AccessControl.AceFlags]::None,
        [System.Security.AccessControl.AceQualifier]::AccessDenied,
        0x00020019,
        (New-Object System.Security.Principal.SecurityIdentifier('S-1-5-7')),
        $false,
        $null
    )
    $raw.DiscretionaryAcl.InsertAce($raw.DiscretionaryAcl.Count, $capAce)
    $raw.DiscretionaryAcl.InsertAce($raw.DiscretionaryAcl.Count, $denyAce)
    $bytes = New-Object byte[] $raw.BinaryLength
    $raw.GetBinaryForm($bytes, 0)
    $newSd = New-Object System.Security.AccessControl.RegistrySecurity
    $newSd.SetSecurityDescriptorBinaryForm($bytes, [System.Security.AccessControl.AccessControlSections]::Access)
    if ($newSd.AreAccessRulesCanonical) { throw 'Expected non-canonical DACL' }
    $k.SetAccessControl($newSd)
} finally {
    $k.Close()
}
""".replace("__SUB__", sub)
    inj = _run_pwsh(["-Command", inject_ps])
    assert inj.returncode == 0, inj.stderr + inj.stdout

    apply_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-SkipRestorePoint",
        "-SkipBackup",
    ])
    assert apply_res.returncode == 0, apply_res.stderr + apply_res.stdout

    verify_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-VerifyOnly",
    ])
    assert verify_res.returncode == 0, verify_res.stderr + verify_res.stdout

    # Inspect canonicalization, capability SID preservation, and absence of Delete right
    check_ps = r"""
$ErrorActionPreference = 'Stop'
$sub = '__SUB__'
$capSid = 'S-1-15-3-1024-1065365936-1281604716-3511738428-1654721687-432734479-3232135806-4053264122-3456934681'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value

$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$sub\Mods\alt-tab-flip-3d", $false)
$sd = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
$k.Close()
if (-not $sd.AreAccessRulesCanonical) { throw 'DACL still non-canonical' }
$rules = $sd.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
$sids = @($rules | ForEach-Object { $_.IdentityReference.Value })
if ($sids -notcontains $capSid) { throw 'Capability SID lost' }
foreach ($r in $rules) {
    if ($r.IdentityReference.Value -eq $me -and ($r.RegistryRights -band [System.Security.AccessControl.RegistryRights]::Delete)) {
        throw 'Key-level Delete right must NOT be granted'
    }
}
Write-Output 'OK_CHECK'
""".replace("__SUB__", sub)
    chk = _run_pwsh(["-Command", check_ps])
    assert chk.returncode == 0 and "OK_CHECK" in chk.stdout, chk.stderr + chk.stdout


def test_setup_acl_verify_fails_if_critical_mod_has_write_ace(hkcu_engine_locked):
    reg_root, sub = hkcu_engine_locked
    apply_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-SkipRestorePoint",
        "-SkipBackup",
    ])
    assert apply_res.returncode == 0, apply_res.stderr + apply_res.stdout

    # Manually tamper: grant SetValue on uxtheme-hook
    tamper_ps = r"""
$ErrorActionPreference = 'Stop'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
    '__SUB__\Mods\uxtheme-hook',
    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
    ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
)
try {
    $acl = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $rule = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        ([System.Security.AccessControl.RegistryRights]::QueryValues -bor [System.Security.AccessControl.RegistryRights]::SetValue),
        [System.Security.AccessControl.InheritanceFlags]::None,
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Allow
    )
    $acl.AddAccessRule($rule)
    $k.SetAccessControl($acl)
} finally {
    $k.Close()
}
""".replace("__SUB__", sub)
    t = _run_pwsh(["-Command", tamper_ps])
    assert t.returncode == 0, t.stderr + t.stdout

    verify_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-VerifyOnly",
    ])
    assert verify_res.returncode == 1
    assert "FAIL:" in verify_res.stdout and "uxtheme-hook" in verify_res.stdout


def test_setup_acl_revoke_preserves_palette_mods_by_default_and_revokes_all_with_flag(hkcu_engine_locked):
    reg_root, sub = hkcu_engine_locked
    apply_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-SkipRestorePoint",
        "-SkipBackup",
    ])
    assert apply_res.returncode == 0, apply_res.stderr + apply_res.stdout

    # Revoke without -IncludePaletteMods: keeps translucent-windows, revokes alt-tab-flip-3d and Settings
    rev1 = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-Revoke",
    ])
    assert rev1.returncode == 0, rev1.stderr + rev1.stdout

    def has_write(rel_sub: str) -> bool:
        probe = r"""
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('__TARGET__', $false)
$acl = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
$k.Close()
$need = [System.Security.AccessControl.RegistryRights]::SetValue
$hit = $false
foreach ($r in $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])) {
    if ($r.AccessControlType -eq 'Allow' -and $r.IdentityReference.Value -eq $me -and (($r.RegistryRights -band $need) -eq $need)) {
        $hit = $true
    }
}
Write-Output $hit
""".replace("__TARGET__", f"{sub}\\{rel_sub}")
        r = _run_pwsh(["-Command", probe])
        assert r.returncode == 0, r.stderr + r.stdout
        return r.stdout.strip() == "True"

    assert has_write(r"Mods\translucent-windows") is True
    assert has_write(r"Mods\alt-tab-flip-3d") is False
    assert has_write("Settings") is False

    # Revoke with -IncludePaletteMods: revokes translucent-windows too
    rev2 = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-Revoke",
        "-IncludePaletteMods",
    ])
    assert rev2.returncode == 0, rev2.stderr + rev2.stdout
    assert has_write(r"Mods\translucent-windows") is False
