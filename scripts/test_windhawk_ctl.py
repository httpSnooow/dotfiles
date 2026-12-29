"""Hermetic tests for zero-UAC Windhawk control (windhawk-ctl + fail-closed ACLs)."""

from __future__ import annotations

import ctypes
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

    # Revoke without -IncludePaletteMods: keeps palette mods (translucent-windows, alt-tab-flip-3d), revokes prevent-focus-stealing and Settings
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
    assert has_write(r"Mods\alt-tab-flip-3d") is True
    assert has_write(r"Mods\prevent-focus-stealing") is False
    assert has_write("Settings") is False

    # Revoke with -IncludePaletteMods: revokes palette mods too
    rev2 = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root,
        "-Revoke",
        "-IncludePaletteMods",
    ])
    assert rev2.returncode == 0, rev2.stderr + rev2.stdout
    assert has_write(r"Mods\translucent-windows") is False
    assert has_write(r"Mods\alt-tab-flip-3d") is False


# ---------------------------------------------------------------------------
# Task 2: windhawk-ctl.ps1
# ---------------------------------------------------------------------------

def _read_reg_value(subpath: str, name: str):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subpath, 0, winreg.KEY_READ) as k:
        return winreg.QueryValueEx(k, name)


def test_ctl_list_and_get_json_and_local_at_mod(hkcu_engine_writable):
    reg_root, _ = hkcu_engine_writable
    res = _run_pwsh(["-File", str(CTL_SCRIPT), "list", "-RegistryRoot", reg_root, "-Json"])
    assert res.returncode == 0, res.stderr + res.stdout
    items = json.loads(res.stdout)
    by_name = {item["Mod"]: item for item in items}

    assert "local@custom-mod" in by_name
    assert by_name["local@custom-mod"]["Critical"] is False
    assert by_name["local@custom-mod"]["Writable"] is True
    assert by_name["local@custom-mod"]["Disabled"] == 1

    assert by_name["uxtheme-hook"]["Critical"] is True
    assert by_name["uxtheme-hook"]["Writable"] is False
    assert by_name["synth-dwm-upper"]["Critical"] is True
    assert by_name["synth-lockapp-custom"]["Critical"] is True
    assert by_name["alt-tab-flip-3d"]["Critical"] is False
    assert by_name["alt-tab-flip-3d"]["Writable"] is True

    active_res = _run_pwsh(["-File", str(CTL_SCRIPT), "list", "-ActiveOnly", "-RegistryRoot", reg_root, "-Json"])
    assert active_res.returncode == 0, active_res.stderr + active_res.stdout
    active_items = json.loads(active_res.stdout)
    assert all(i["Disabled"] == 0 for i in active_items)
    assert not any(i["Mod"] == "local@custom-mod" for i in active_items)

    # Read-only get must work even on critical mods
    get_crit = _run_pwsh(["-File", str(CTL_SCRIPT), "get", "-Mod", "uxtheme-hook", "-RegistryRoot", reg_root, "-Json"])
    assert get_crit.returncode == 0, get_crit.stderr + get_crit.stdout
    crit_obj = json.loads(get_crit.stdout)
    assert crit_obj["Mod"] == "uxtheme-hook"
    assert crit_obj["Critical"] is True
    assert any(s["Name"] == "foo" and s["Value"] == "bar" for s in crit_obj["Settings"])

    get_mod = _run_pwsh(["-File", str(CTL_SCRIPT), "get", "-Mod", "alt-tab-flip-3d", "-RegistryRoot", reg_root, "-Json"])
    assert get_mod.returncode == 0, get_mod.stderr + get_mod.stdout
    mod_obj = json.loads(get_mod.stdout)
    assert mod_obj["Disabled"] == 0
    assert mod_obj["Version"] == "1.8.0"
    assert any(s["Name"] == "angle" and s["Value"] == 35 for s in mod_obj["Settings"])


def test_ctl_rejects_path_traversal_and_critical_mods(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    for bad_mod in (r"..\Settings", "foo/bar", "a\\b", ".."):
        r = _run_pwsh(["-File", str(CTL_SCRIPT), "disable", "-Mod", bad_mod, "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
        assert r.returncode != 0 and "Invalid mod name" in (r.stdout + r.stderr), f"Expected guardrail failure for bad mod {bad_mod}: {r.stdout}\n{r.stderr}"

    for crit in ("uxtheme-hook", "custom-corner-radius", "synth-dwm-upper", "synth-lockapp-custom"):
        for args in (
            ["enable", "-Mod", crit],
            ["disable", "-Mod", crit],
            ["set-setting", "-Mod", crit, "-Name", "k", "-Value", "v"],
            ["delete-setting", "-Mod", crit, "-Name", "foo"],
            ["set-mod-filter", "-Mod", crit, "-ExcludeCustom", "foo.exe"],
            ["rollback", "-Mod", crit],
        ):
            r = _run_pwsh(["-File", str(CTL_SCRIPT), *args, "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
            assert r.returncode != 0 and "critical" in (r.stdout + r.stderr).lower(), f"Expected critical rejection for {args} on {crit}: {r.stdout}\n{r.stderr}"

    # Verify uxtheme-hook was untouched
    val, _ = _read_reg_value(rf"{sub}\Mods\uxtheme-hook", "Disabled")
    assert val == 0


def test_ctl_enable_disable_idempotent_and_rollback(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    r1 = _run_pwsh(["-File", str(CTL_SCRIPT), "disable", "-Mod", "alt-tab-flip-3d", "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
    assert r1.returncode == 0 and "OK:" in r1.stdout, r1.stderr + r1.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "Disabled")[0] == 1

    # Second disable is idempotent
    r2 = _run_pwsh(["-File", str(CTL_SCRIPT), "disable", "-Mod", "alt-tab-flip-3d", "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
    assert r2.returncode == 0 and "SKIP:" in r2.stdout, r2.stderr + r2.stdout

    # Rollback restores Disabled=0
    rb = _run_pwsh(["-File", str(CTL_SCRIPT), "rollback", "-Mod", "alt-tab-flip-3d", "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
    assert rb.returncode == 0 and "OK:" in rb.stdout, rb.stderr + rb.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "Disabled")[0] == 0

    # Enable when already 0 is idempotent
    r3 = _run_pwsh(["-File", str(CTL_SCRIPT), "enable", "-Mod", "alt-tab-flip-3d", "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir])
    assert r3.returncode == 0 and "SKIP:" in r3.stdout, r3.stderr + r3.stdout


def test_ctl_set_and_delete_setting_types_high_bit_dword_and_preserve_kind(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    # 1. Omitting -Type on existing REG_DWORD preserves REG_DWORD
    r_pres = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "angle", "-Value", "45",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_pres.returncode == 0 and "OK:" in r_pres.stdout, r_pres.stderr + r_pres.stdout
    val, kind = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "angle")
    assert val == 45 and kind == winreg.REG_DWORD

    # 2. High-bit DWORD (0xFFFFFFFF = 4294967295) round-trips and bumps SettingsChangeTime monotonically
    sct_before = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0]
    r_hi = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "mask", "-Value", "4294967295", "-Type", "DWord",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_hi.returncode == 0 and "OK:" in r_hi.stdout, r_hi.stderr + r_hi.stdout
    hi_val, hi_kind = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "mask")
    assert (hi_val & 0xFFFFFFFF) == 0xFFFFFFFF and hi_kind == winreg.REG_DWORD
    sct_after = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0]
    assert sct_after > sct_before

    # Idempotent repeat does NOT bump SettingsChangeTime
    r_hi2 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "mask", "-Value", "4294967295", "-Type", "DWord",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_hi2.returncode == 0 and "SKIP:" in r_hi2.stdout, r_hi2.stderr + r_hi2.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0] == sct_after

    # -Force bumps SettingsChangeTime even when value matches
    r_force = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "mask", "-Value", "4294967295", "-Type", "DWord", "-Force",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_force.returncode == 0 and "OK:" in r_force.stdout, r_force.stderr + r_force.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0] > sct_after

    # 3. Mod lacking \Settings (local@custom-mod) creates \Settings and defaults to String
    r_new = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "local@custom-mod", "-Name", "greeting", "-Value", "hello",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_new.returncode == 0 and "OK:" in r_new.stdout, r_new.stderr + r_new.stdout
    gval, gkind = _read_reg_value(rf"{sub}\Mods\local@custom-mod\Settings", "greeting")
    assert gval == "hello" and gkind == winreg.REG_SZ

    # 4. ExpandString & MultiString + delete-setting + rollback
    r_exp = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "expPath", "-Value", "%USERPROFILE%\\test", "-Type", "ExpandString",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_exp.returncode == 0, r_exp.stderr + r_exp.stdout
    eval_, ekind = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "expPath")
    assert eval_ == "%USERPROFILE%\\test" and ekind == winreg.REG_EXPAND_SZ

    r_ms = _run_pwsh([
        "-Command",
        f"& '{CTL_SCRIPT}' set-setting -Mod 'alt-tab-flip-3d' -Name 'listVal' -Value @('one','two') -Type MultiString -RegistryRoot '{reg_root}' -SnapshotDir '{snap_dir}'",
    ])
    assert r_ms.returncode == 0, r_ms.stderr + r_ms.stdout
    mval, mkind = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "listVal")
    assert mval == ["one", "two"] and mkind == winreg.REG_MULTI_SZ

    # Delete high-bit DWORD mask, then rollback and verify 0xFFFFFFFF is restored verbatim
    r_del = _run_pwsh([
        "-File", str(CTL_SCRIPT), "delete-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "mask",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_del.returncode == 0 and "OK:" in r_del.stdout, r_del.stderr + r_del.stdout
    with pytest.raises(FileNotFoundError):
        _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "mask")

    r_del2 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "delete-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "mask",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_del2.returncode == 0 and "SKIP:" in r_del2.stdout, r_del2.stderr + r_del2.stdout

    rb = _run_pwsh([
        "-File", str(CTL_SCRIPT), "rollback",
        "-Mod", "alt-tab-flip-3d",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert rb.returncode == 0 and "OK:" in rb.stdout, rb.stderr + rb.stdout
    hi_restored, hi_rkind = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "mask")
    assert (hi_restored & 0xFFFFFFFF) == 0xFFFFFFFF and hi_rkind == winreg.REG_DWORD


def test_ctl_set_mod_filter_and_blocks_critical_and_forbidden(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    r_ok = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-mod-filter",
        "-Mod", "prevent-focus-stealing",
        "-Include", "electron.exe|brave.exe",
        "-ExcludeCustom", "code.exe",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_ok.returncode == 0 and "OK:" in r_ok.stdout, r_ok.stderr + r_ok.stdout
    assert _read_reg_value(rf"{sub}\Mods\prevent-focus-stealing", "Include")[0] == "electron.exe|brave.exe"
    assert _read_reg_value(rf"{sub}\Mods\prevent-focus-stealing", "ExcludeCustom")[0] == "code.exe"

    # Idempotent repeat
    r_skip = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-mod-filter",
        "-Mod", "prevent-focus-stealing",
        "-Include", "electron.exe|brave.exe",
        "-ExcludeCustom", "code.exe",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_skip.returncode == 0 and "SKIP:" in r_skip.stdout, r_skip.stderr + r_skip.stdout

    # Rejects critical process names in Include / IncludeCustom
    for args in (
        ["-Include", r"C:\Windows\System32\winlogon.exe"],
        ["-IncludeCustom", "explorer.exe|DWM.EXE"],
        ["-IncludeCustom", "LockApp.exe"],
    ):
        r_bad = _run_pwsh([
            "-File", str(CTL_SCRIPT), "set-mod-filter",
            "-Mod", "prevent-focus-stealing", *args,
            "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
        ])
        assert r_bad.returncode != 0, f"Expected critical filter rejection for {args}"

    # Rollback restores previous Include="*"
    rb = _run_pwsh([
        "-File", str(CTL_SCRIPT), "rollback",
        "-Mod", "prevent-focus-stealing",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert rb.returncode == 0, rb.stderr + rb.stdout
    assert _read_reg_value(rf"{sub}\Mods\prevent-focus-stealing", "Include")[0] == "*"


def test_ctl_engine_exclude_modes_and_rollback(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    r_get = _run_pwsh(["-File", str(CTL_SCRIPT), "get-engine-exclude", "-RegistryRoot", reg_root, "-Json"])
    assert r_get.returncode == 0, r_get.stderr + r_get.stdout
    assert json.loads(r_get.stdout) == ["pwsh.exe", "git.exe"]

    # Add with case-insensitive duplicate (GIT.EXE) + new (mpv.exe)
    r_add = _run_pwsh([
        "-Command",
        f"& '{CTL_SCRIPT}' set-engine-exclude -Add @('mpv.exe','GIT.EXE') -RegistryRoot '{reg_root}' -SnapshotDir '{snap_dir}'",
    ])
    assert r_add.returncode == 0 and "OK:" in r_add.stdout, r_add.stderr + r_add.stdout
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "pwsh.exe|git.exe|mpv.exe"

    # Remove pwsh.exe (case-insensitive)
    r_rem = _run_pwsh([
        "-Command",
        f"& '{CTL_SCRIPT}' set-engine-exclude -Remove @('PWSH.EXE') -RegistryRoot '{reg_root}' -SnapshotDir '{snap_dir}'",
    ])
    assert r_rem.returncode == 0 and "OK:" in r_rem.stdout, r_rem.stderr + r_rem.stdout
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "git.exe|mpv.exe"

    # Replace via -Processes
    r_rep = _run_pwsh([
        "-Command",
        f"& '{CTL_SCRIPT}' set-engine-exclude -Processes @('a.exe','b.exe','A.EXE') -RegistryRoot '{reg_root}' -SnapshotDir '{snap_dir}'",
    ])
    assert r_rep.returncode == 0 and "OK:" in r_rep.stdout, r_rep.stderr + r_rep.stdout
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "a.exe|b.exe"

    # Rejects pipe inside process entry
    r_bad = _run_pwsh([
        "-Command",
        f"& '{CTL_SCRIPT}' set-engine-exclude -Add @('bad|proc.exe') -RegistryRoot '{reg_root}' -SnapshotDir '{snap_dir}'",
    ])
    assert r_bad.returncode != 0

    # Protected Engine\Settings values remain untouched
    assert _read_reg_value(rf"{sub}\Settings", "Include")[0] == "winlogon.exe|logonui.exe"
    assert _read_reg_value(rf"{sub}\Settings", "InjectIntoCriticalProcesses")[0] == 0

    # Rollback restores previous Exclude ('git.exe|mpv.exe')
    rb = _run_pwsh([
        "-File", str(CTL_SCRIPT), "rollback", "-EngineSettings",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert rb.returncode == 0 and "OK:" in rb.stdout, rb.stderr + rb.stdout
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "git.exe|mpv.exe"


def test_ctl_canary_rollback_on_simulated_failure(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    sct0 = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0]
    r1 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "theme", "-Value", "broken",
        "-Canary", "-WatchdogSeconds", "0", "-SimulateWatchdogFailure",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r1.returncode == 1 and "ROLLBACK:" in r1.stdout, r1.stderr + r1.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "theme")[0] == "dark"
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0] > sct0

    r2 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "disable",
        "-Mod", "alt-tab-flip-3d",
        "-Canary", "-WatchdogSeconds", "0", "-SimulateWatchdogFailure",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r2.returncode == 1 and "ROLLBACK:" in r2.stdout, r2.stderr + r2.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "Disabled")[0] == 0


def test_ctl_dry_run_makes_no_changes_or_snapshots(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = tmp_path / "snaps"

    for cmd in (
        ["disable", "-Mod", "alt-tab-flip-3d"],
        ["set-setting", "-Mod", "alt-tab-flip-3d", "-Name", "theme", "-Value", "light"],
        ["set-engine-exclude", "-Add", "mpv.exe"],
    ):
        r = _run_pwsh([
            "-File", str(CTL_SCRIPT), *cmd, "-DryRun",
            "-RegistryRoot", reg_root, "-SnapshotDir", str(snap_dir),
        ])
        assert r.returncode == 0 and "DRY-RUN" in r.stdout, r.stderr + r.stdout

    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "Disabled")[0] == 0
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "theme")[0] == "dark"
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "pwsh.exe|git.exe"
    assert not snap_dir.exists() or not any(snap_dir.iterdir())


def test_ctl_permission_denied_exits_2(hkcu_engine_locked, tmp_path):
    reg_root, _ = hkcu_engine_locked
    snap_dir = str(tmp_path / "snaps")
    r = _run_pwsh([
        "-File", str(CTL_SCRIPT), "disable",
        "-Mod", "alt-tab-flip-3d",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r.returncode == 2, f"Expected exit 2, got {r.returncode}: {r.stdout}\n{r.stderr}"
    assert "setup-windhawk-ctl-acl.ps1" in (r.stdout + r.stderr)


def test_ctl_export_backup(hkcu_engine_writable, tmp_path):
    reg_root, _ = hkcu_engine_writable
    out_dir = tmp_path / "backup"
    r = _run_pwsh([
        "-File", str(CTL_SCRIPT), "export-backup",
        "-RegistryRoot", reg_root, "-OutputDir", str(out_dir),
    ])
    assert r.returncode == 0 and "OK:" in r.stdout, r.stderr + r.stdout
    reg_file = out_dir / "mods-settings.reg"
    assert reg_file.is_file() and reg_file.stat().st_size > 100


# ---------------------------------------------------------------------------
# Task 3: Adapted zero-UAC scripts (apply-hyprland-mod-profile & apply-performance-exclusions)
# ---------------------------------------------------------------------------

def test_apply_hyprland_mod_profile_zero_uac_least_privilege(hkcu_engine_writable, hkcu_engine_locked):
    src = HYPRLAND_PROFILE_SCRIPT.read_text(encoding="utf-8")
    assert "must be run as Administrator" not in src
    assert "setup-windhawk-ctl-acl.ps1" in src

    reg_w, sub_w = hkcu_engine_writable
    mods_root_w = f"{reg_w}\\Mods"
    res = _run_pwsh(["-File", str(HYPRLAND_PROFILE_SCRIPT), "-RegistryRoot", mods_root_w, "-SkipBackup"])
    assert res.returncode == 0, res.stderr + res.stdout
    for m in ("volu-macos-volume-hud", "macos-minimize-animation", "taskbar-dock-animation-plus"):
        assert _read_reg_value(rf"{sub_w}\Mods\{m}", "Disabled")[0] == 1
    assert _read_reg_value(rf"{sub_w}\Mods\alt-tab-flip-3d", "Disabled")[0] == 0

    ver = _run_pwsh(["-File", str(HYPRLAND_PROFILE_SCRIPT), "-RegistryRoot", mods_root_w, "-VerifyOnly"])
    assert ver.returncode == 0, ver.stderr + ver.stdout

    # Locked tree fails cleanly pointing to setup-windhawk-ctl-acl.ps1
    reg_l, _ = hkcu_engine_locked
    res_l = _run_pwsh(["-File", str(HYPRLAND_PROFILE_SCRIPT), "-RegistryRoot", f"{reg_l}\\Mods", "-SkipBackup"])
    assert res_l.returncode != 0
    assert "setup-windhawk-ctl-acl.ps1" in (res_l.stdout + res_l.stderr)


def test_apply_performance_exclusions_zero_uac_hkcu(hkcu_engine_writable):
    reg_root, sub = hkcu_engine_writable

    dry = _run_pwsh(["-File", str(PERF_EXCLUSIONS_SCRIPT), "-RegistryRoot", reg_root, "-SkipDefender", "-DryRun"])
    assert dry.returncode == 0 and "DRY-RUN" in dry.stdout, dry.stderr + dry.stdout
    assert _read_reg_value(rf"{sub}\Settings", "Exclude")[0] == "pwsh.exe|git.exe"

    res = _run_pwsh(["-File", str(PERF_EXCLUSIONS_SCRIPT), "-RegistryRoot", reg_root, "-SkipDefender"])
    assert res.returncode == 0, res.stderr + res.stdout
    excl = _read_reg_value(rf"{sub}\Settings", "Exclude")[0]
    entries = excl.split("|")
    for expected in (
        "glazewm-palette-switcher.exe", "mpv.exe", "sioyek.exe", "micro.exe", "pwsh.exe",
        "vgtray.exe", "cncmd.exe", "sihost.exe", "RuntimeBroker.exe",
        "wallpaper64.exe", "Discord.exe", "chezmoi.exe",
    ):
        assert expected in entries
    assert "zebar.exe" not in entries
    assert _read_reg_value(rf"{sub}\Mods\prevent-focus-stealing", "Include")[0] == "electron.exe|brave.exe|chrome.exe"


def _is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def test_apply_performance_exclusions_warns_cleanly_on_defender_without_admin(hkcu_engine_writable):
    src = PERF_EXCLUSIONS_SCRIPT.read_text(encoding="utf-8")
    assert "Test-WindhawkIsAdministrator" in src
    assert "WARN: Windows Defender exclusions skipped" in src
    if _is_admin():
        pytest.skip("Requires non-elevated session (elevated runner would execute Defender branch)")
    reg_root, sub = hkcu_engine_writable
    res = _run_pwsh(["-File", str(PERF_EXCLUSIONS_SCRIPT), "-RegistryRoot", reg_root])
    assert res.returncode == 0, res.stderr + res.stdout
    combined = res.stdout + res.stderr
    assert "WARN:" in combined and "Defender" in combined
    assert "glazewm-palette-switcher.exe" in _read_reg_value(rf"{sub}\Settings", "Exclude")[0]


# ---------------------------------------------------------------------------
# Final Review Fixes (6 Important findings — RED->GREEN regression tests)
# ---------------------------------------------------------------------------

def test_review_fix_1_critical_process_slashes_quotes_wildcards(hkcu_engine_writable, tmp_path):
    reg_root, _ = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    # Every slash, quote, and Windhawk wildcard targeting a critical process must be blocked
    for bad_filter in (
        "C:/Windows/System32/dwm.exe",
        '"C:\\Windows\\System32\\dwm.exe"',
        '"dwm.exe"',
        "dwm*",
        "winlog*.exe",
        "dwm?.exe",
        "*dwm.exe",
        "explorer.exe|dwm.exe/",
    ):
        r = _run_pwsh([
            "-File", str(CTL_SCRIPT), "set-mod-filter",
            "-Mod", "prevent-focus-stealing", "-IncludeCustom", bad_filter,
            "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
        ])
        assert r.returncode != 0 and "critical" in (r.stdout + r.stderr).lower(), (
            f"Expected critical rejection for '{bad_filter}', got rc={r.returncode}: {r.stdout}\n{r.stderr}"
        )

    # Legitimate bare '*' and non-critical names containing 'dwm' as substring must remain allowed
    for ok_filter in ("*", "my-dwm-helper.exe", "explorer.exe|not-winlogon-app.exe"):
        r = _run_pwsh([
            "-File", str(CTL_SCRIPT), "set-mod-filter",
            "-Mod", "prevent-focus-stealing", "-IncludeCustom", ok_filter, "-DryRun",
            "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
        ])
        assert r.returncode == 0, f"Expected '{ok_filter}' to be allowed: {r.stdout}\n{r.stderr}"


def test_review_fix_2_set_setting_rejects_omitted_value_and_empty_numeric(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    # Omitting -Value must fail without clobbering existing REG_DWORD 'angle' (35)
    r1 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "angle",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r1.returncode != 0 and "Value" in (r1.stdout + r1.stderr)
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "angle")[0] == 35

    # Empty string for DWord must fail instead of silently writing 0
    r2 = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "angle", "-Value", "", "-Type", "DWord",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r2.returncode != 0
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "angle")[0] == 35


def test_review_fix_3_ace_verify_respects_deny_and_inherit_only(hkcu_engine_locked):
    reg_root, sub = hkcu_engine_locked
    apply_res = _run_pwsh([
        "-File", str(SETUP_CTL_ACL_SCRIPT),
        "-RegistryRoot", reg_root, "-SkipRestorePoint", "-SkipBackup",
    ])
    assert apply_res.returncode == 0, apply_res.stderr + apply_res.stdout

    # Replace alt-tab-flip-3d's Allow write ACE with an InheritOnly Allow write ACE (grants zero write on key itself)
    ps_inh = r"""
$ErrorActionPreference = 'Stop'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
    '__SUB__\Mods\alt-tab-flip-3d',
    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
    ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
)
try {
    $acl = New-Object System.Security.AccessControl.RegistrySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $readRule = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        ([System.Security.AccessControl.RegistryRights]::ReadKey -bor [System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions),
        [System.Security.AccessControl.InheritanceFlags]::None,
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Allow
    )
    $inhOnlyWrite = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        ([System.Security.AccessControl.RegistryRights]::QueryValues -bor [System.Security.AccessControl.RegistryRights]::SetValue),
        [System.Security.AccessControl.InheritanceFlags]::ContainerInherit,
        [System.Security.AccessControl.PropagationFlags]::InheritOnly,
        [System.Security.AccessControl.AccessControlType]::Allow
    )
    $acl.AddAccessRule($readRule)
    $acl.AddAccessRule($inhOnlyWrite)
    $k.SetAccessControl($acl)
} finally {
    $k.Close()
}
""".replace("__SUB__", sub)
    assert _run_pwsh(["-Command", ps_inh]).returncode == 0

    ver1 = _run_pwsh(["-File", str(SETUP_CTL_ACL_SCRIPT), "-RegistryRoot", reg_root, "-VerifyOnly"])
    assert ver1.returncode == 1 and "alt-tab-flip-3d" in ver1.stdout

    # Now restore normal write ACE on alt-tab-flip-3d and add an explicit Deny SetValue ACE
    ps_deny = r"""
$ErrorActionPreference = 'Stop'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
    '__SUB__\Mods\alt-tab-flip-3d',
    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
    ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
)
try {
    $acl = $k.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    $allowW = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        ([System.Security.AccessControl.RegistryRights]::QueryValues -bor [System.Security.AccessControl.RegistryRights]::SetValue),
        [System.Security.AccessControl.InheritanceFlags]::None,
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Allow
    )
    $denyW = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        [System.Security.AccessControl.RegistryRights]::SetValue,
        [System.Security.AccessControl.InheritanceFlags]::None,
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Deny
    )
    $acl.AddAccessRule($allowW)
    $acl.AddAccessRule($denyW)
    $k.SetAccessControl($acl)
} finally {
    $k.Close()
}
""".replace("__SUB__", sub)
    assert _run_pwsh(["-Command", ps_deny]).returncode == 0

    ver2 = _run_pwsh(["-File", str(SETUP_CTL_ACL_SCRIPT), "-RegistryRoot", reg_root, "-VerifyOnly"])
    assert ver2.returncode == 1 and "alt-tab-flip-3d" in ver2.stdout


def test_review_fix_4_set_setting_rejects_existing_binary_cleanly(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{sub}\Mods\alt-tab-flip-3d\Settings", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "blob", 0, winreg.REG_BINARY, b"\x01\x02\x03")

    r = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "blob", "-Value", "abc",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r.returncode != 0
    assert "Binary" in (r.stdout + r.stderr) and "ArgumentException" not in (r.stdout + r.stderr)
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "blob")[0] == b"\x01\x02\x03"


def test_review_fix_5_dword_range_validation_and_sct_wrap(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    for bad_dword in ("4294967296", "-2", "not-a-number"):
        r = _run_pwsh([
            "-File", str(CTL_SCRIPT), "set-setting",
            "-Mod", "alt-tab-flip-3d", "-Name", "angle", "-Value", bad_dword, "-Type", "DWord",
            "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
        ])
        assert r.returncode != 0, f"Expected DWord range/parse failure for {bad_dword}"
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d\Settings", "angle")[0] == 35

    # Set SettingsChangeTime to 0xFFFFFFFF and confirm bump wraps cleanly without mismatch
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{sub}\Mods\alt-tab-flip-3d", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "SettingsChangeTime", 0, winreg.REG_DWORD, 0xFFFFFFFF)

    r_wrap = _run_pwsh([
        "-File", str(CTL_SCRIPT), "set-setting",
        "-Mod", "alt-tab-flip-3d", "-Name", "angle", "-Value", "50", "-Type", "DWord",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r_wrap.returncode == 0, r_wrap.stderr + r_wrap.stdout
    stored_sct = _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "SettingsChangeTime")[0] & 0xFFFFFFFF
    assert stored_sct != 0xFFFFFFFF and f"sct={stored_sct})" in r_wrap.stdout


def test_review_fix_6_disable_canary_rollback_works_when_settings_key_locked(hkcu_engine_writable, tmp_path):
    reg_root, sub = hkcu_engine_writable
    snap_dir = str(tmp_path / "snaps")

    # Lock ONLY \Settings subkey on alt-tab-flip-3d while keeping Mods\alt-tab-flip-3d writable
    ps_lock_settings = r"""
$ErrorActionPreference = 'Stop'
$me = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$k = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey(
    '__SUB__\Mods\alt-tab-flip-3d\Settings',
    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
    ([System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions)
)
try {
    $acl = New-Object System.Security.AccessControl.RegistrySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $readRule = New-Object System.Security.AccessControl.RegistryAccessRule(
        $me,
        ([System.Security.AccessControl.RegistryRights]::ReadKey -bor [System.Security.AccessControl.RegistryRights]::ReadPermissions -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions),
        [System.Security.AccessControl.InheritanceFlags]::None,
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Allow
    )
    $acl.AddAccessRule($readRule)
    $k.SetAccessControl($acl)
} finally {
    $k.Close()
}
""".replace("__SUB__", sub)
    assert _run_pwsh(["-Command", ps_lock_settings]).returncode == 0

    r = _run_pwsh([
        "-File", str(CTL_SCRIPT), "disable",
        "-Mod", "alt-tab-flip-3d",
        "-Canary", "-WatchdogSeconds", "0", "-SimulateWatchdogFailure",
        "-RegistryRoot", reg_root, "-SnapshotDir", snap_dir,
    ])
    assert r.returncode == 1 and "ROLLBACK:" in r.stdout, r.stderr + r.stdout
    assert _read_reg_value(rf"{sub}\Mods\alt-tab-flip-3d", "Disabled")[0] == 0
