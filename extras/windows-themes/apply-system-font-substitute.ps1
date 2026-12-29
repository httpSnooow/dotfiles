#Requires -Version 5.1
<#
.SYNOPSIS
    Idempotently substitutes Windows system UI fonts (Segoe UI / Segoe UI Variable /
    MS Shell Dlg 2) with Inter across HKLM Fonts, HKLM FontSubstitutes, and HKCU
    WindowMetrics, with full JSON backup and safe -Revert rollback.
.DESCRIPTION
    Windows ignores HKLM\...\FontSubstitutes entries while the original font remains
    registered in HKLM\...\Fonts. To make Inter take effect system-wide (Explorer body,
    Win32 dialogs, DirectUI, DirectWrite/WPF, WinUI):
      1. Installs Inter static TTF faces into C:\Windows\Fonts and registers them under
         HKLM\...\Fonts (verified on disk + registry BEFORE touching Segoe UI).
      2. Empties the 13 Segoe UI / Segoe UI Variable UI-text entries in HKLM\...\Fonts
         (never deletes .ttf files; NEVER touches icon/symbol/emoji fonts).
      3. Points Segoe UI*, Segoe UI Variable*, and MS Shell Dlg 2 -> Inter in
         HKLM\...\FontSubstitutes.
      4. Updates HKCU\Control Panel\Desktop\WindowMetrics (Caption, Icon, Menu, Message,
         SmCaption, Status) preserving exact DPI/size bytes and broadcasts WM_SETTINGCHANGE.

    Supports -WindowMetricsOnly for zero-UAC HKCU updates, -DryRun, -VerifyOnly, -Revert,
    and registry/directory path overrides for hermetic tests without Admin.
.EXAMPLE
    # Apply full system substitution (Administrator PowerShell):
    & ".\extras\windows-themes\apply-system-font-substitute.ps1"
    # Apply only HKCU WindowMetrics (no Admin required):
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -WindowMetricsOnly
    # Verify active state:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -VerifyOnly
    # Revert cleanly back to Segoe UI / Tahoma:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -Revert
#>
param(
    [string]$FontFamily = "Inter",
    [string]$RegistryPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontSubstitutes",
    [string]$FontsRegistryPath = "",
    [string]$SystemFontsDir = "",
    [string]$UserFontsDir = "",
    [string]$WindowMetricsPath = "",
    [string]$BackupPath = "",
    [switch]$SkipFontCheck,
    [switch]$SkipFontsClear,
    [switch]$SkipWindowMetrics,
    [switch]$WindowMetricsOnly,
    [switch]$VerifyOnly,
    [switch]$Revert,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$ManagedSubstitutes = @(
    "Segoe UI",
    "Segoe UI Light",
    "Segoe UI Semilight",
    "Segoe UI Semibold",
    "Segoe UI Bold",
    "Segoe UI Variable",
    "Segoe UI Variable Display",
    "Segoe UI Variable Text",
    "Segoe UI Variable Small",
    "MS Shell Dlg 2"
)

# Standard Windows 11 Segoe UI text registrations (NEVER icon/symbol/emoji/historic/script)
$DefaultSegoeFontFiles = [ordered]@{
    "Segoe UI (TrueType)"                  = "segoeui.ttf"
    "Segoe UI Black (TrueType)"            = "seguibl.ttf"
    "Segoe UI Black Italic (TrueType)"     = "seguibli.ttf"
    "Segoe UI Bold (TrueType)"             = "segoeuib.ttf"
    "Segoe UI Bold Italic (TrueType)"      = "segoeuiz.ttf"
    "Segoe UI Italic (TrueType)"           = "segoeuii.ttf"
    "Segoe UI Light (TrueType)"            = "segoeuil.ttf"
    "Segoe UI Light Italic (TrueType)"     = "seguili.ttf"
    "Segoe UI Semibold (TrueType)"         = "seguisb.ttf"
    "Segoe UI Semibold Italic (TrueType)"  = "seguisbi.ttf"
    "Segoe UI Semilight (TrueType)"        = "segoeuisl.ttf"
    "Segoe UI Semilight Italic (TrueType)" = "seguisli.ttf"
    "Segoe UI Variable (TrueType)"         = "SegUIVar.ttf"
}
$ManagedFontEntries = @($DefaultSegoeFontFiles.Keys)

$InterSystemFaces = [ordered]@{
    "Inter Light (TrueType)"       = "Inter-Light.ttf"
    "Inter (TrueType)"             = "Inter-Regular.ttf"
    "Inter Italic (TrueType)"      = "Inter-Italic.ttf"
    "Inter Medium (TrueType)"      = "Inter-Medium.ttf"
    "Inter SemiBold (TrueType)"    = "Inter-SemiBold.ttf"
    "Inter Bold (TrueType)"        = "Inter-Bold.ttf"
    "Inter Bold Italic (TrueType)" = "Inter-BoldItalic.ttf"
}

$WindowMetricFontKeys = @(
    "CaptionFont",
    "IconFont",
    "MenuFont",
    "MessageFont",
    "SmCaptionFont",
    "StatusFont"
)

# Guardrail: NEVER touch icon/symbol/emoji/historic/decorative fonts
$ForbiddenFontPatterns = @(
    "Icons",
    "MDL2",
    "Symbol",
    "Emoji",
    "Historic",
    "Print",
    "Script",
    "Marlett",
    "Webdings",
    "Wingdings"
)

$ProtectedIconFontEntries = @(
    "Segoe Fluent Icons (TrueType)",
    "Segoe MDL2 Assets (TrueType)",
    "Segoe UI Symbol (TrueType)",
    "Segoe UI Emoji (TrueType)"
)

function Assert-SafeFontName([string]$Name) {
    foreach ($pat in $ForbiddenFontPatterns) {
        if ($Name -match [regex]::Escape($pat)) {
            throw "Refusing to modify protected icon/symbol font entry: $Name"
        }
    }
}

foreach ($name in $ManagedSubstitutes) { Assert-SafeFontName $name }
foreach ($name in $ManagedFontEntries) { Assert-SafeFontName $name }

function Test-IsElevated {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]::new($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-IsHklmPath([string]$Path) {
    return ($Path -match '^(HKLM|HKEY_LOCAL_MACHINE):?\\')
}

$DefaultSubstitutesPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontSubstitutes"
$DefaultFontsRegPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
$DefaultWindowMetricsPath = "HKCU:\Control Panel\Desktop\WindowMetrics"

$isRealHklmRun = (Test-IsHklmPath $RegistryPath) -and (-not $WindowMetricsOnly)

if (-not $FontsRegistryPath -and $isRealHklmRun -and (-not $SkipFontsClear)) {
    $FontsRegistryPath = $DefaultFontsRegPath
}
if (-not $SystemFontsDir -and $FontsRegistryPath -and (Test-IsHklmPath $FontsRegistryPath)) {
    $SystemFontsDir = Join-Path $env:WINDIR "Fonts"
}
if (-not $UserFontsDir) {
    $UserFontsDir = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Fonts"
}
if (-not $WindowMetricsPath -and (-not $SkipWindowMetrics) -and ($isRealHklmRun -or $WindowMetricsOnly)) {
    $WindowMetricsPath = $DefaultWindowMetricsPath
}
if (-not $BackupPath) {
    $BackupPath = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\font-substitutes-backup.json"
}

$useFontsReg = (-not $WindowMetricsOnly) -and (-not $SkipFontsClear) -and [bool]$FontsRegistryPath
$useSubstitutes = (-not $WindowMetricsOnly)
$useWindowMetrics = (-not $SkipWindowMetrics) -and [bool]$WindowMetricsPath
$isRealWindowMetrics = $useWindowMetrics -and ($WindowMetricsPath.TrimEnd('\').Equals($DefaultWindowMetricsPath, [System.StringComparison]::OrdinalIgnoreCase))

function Ensure-Win32FontBroadcastType {
    if (-not ("SystemFontSubNative" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class SystemFontSubNative {
    [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
    public static extern int AddFontResourceW(string lpszFilename);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult
    );

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct LOGFONTW {
        public int lfHeight;
        public int lfWidth;
        public int lfEscapement;
        public int lfOrientation;
        public int lfWeight;
        public byte lfItalic;
        public byte lfUnderline;
        public byte lfStrikeOut;
        public byte lfCharSet;
        public byte lfOutPrecision;
        public byte lfClipPrecision;
        public byte lfQuality;
        public byte lfPitchAndFamily;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
        public string lfFaceName;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct NONCLIENTMETRICSW {
        public int cbSize;
        public int iBorderWidth;
        public int iScrollWidth;
        public int iScrollHeight;
        public int iCaptionWidth;
        public int iCaptionHeight;
        public LOGFONTW lfCaptionFont;
        public int iSmCaptionWidth;
        public int iSmCaptionHeight;
        public LOGFONTW lfSmCaptionFont;
        public int iMenuWidth;
        public int iMenuHeight;
        public LOGFONTW lfMenuFont;
        public LOGFONTW lfStatusFont;
        public LOGFONTW lfMessageFont;
        public int iPaddedBorderWidth;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool SystemParametersInfoW(uint uiAction, uint uiParam, ref NONCLIENTMETRICSW pvParam, uint fWinIni);

    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool SystemParametersInfoW(uint uiAction, uint uiParam, ref LOGFONTW pvParam, uint fWinIni);

    public static void BroadcastFontAndSettingChange() {
        UIntPtr res;
        SendMessageTimeout(new IntPtr(0xFFFF), 0x001D, UIntPtr.Zero, null, 0x0002, 2000, out res);
        SendMessageTimeout(new IntPtr(0xFFFF), 0x001A, UIntPtr.Zero, "WindowMetrics", 0x0002, 2000, out res);
    }

    public static void ApplyLiveWindowMetricsFont(string caption, string smCaption, string menu, string status, string message, string icon) {
        const uint SPI_GETNONCLIENTMETRICS = 0x0029;
        const uint SPI_SETNONCLIENTMETRICS = 0x002A;
        const uint SPI_GETICONTITLELOGFONT = 0x001F;
        const uint SPI_SETICONTITLELOGFONT = 0x0022;
        const uint SPIF_FLAGS = 0x0001 | 0x0002; // UPDATEINIFILE | SENDCHANGE

        NONCLIENTMETRICSW ncm = new NONCLIENTMETRICSW();
        ncm.cbSize = Marshal.SizeOf(typeof(NONCLIENTMETRICSW));
        if (SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, (uint)ncm.cbSize, ref ncm, 0)) {
            if (!string.IsNullOrEmpty(caption))   ncm.lfCaptionFont.lfFaceName = caption;
            if (!string.IsNullOrEmpty(smCaption)) ncm.lfSmCaptionFont.lfFaceName = smCaption;
            if (!string.IsNullOrEmpty(menu))      ncm.lfMenuFont.lfFaceName = menu;
            if (!string.IsNullOrEmpty(status))    ncm.lfStatusFont.lfFaceName = status;
            if (!string.IsNullOrEmpty(message))   ncm.lfMessageFont.lfFaceName = message;
            SystemParametersInfoW(SPI_SETNONCLIENTMETRICS, (uint)ncm.cbSize, ref ncm, SPIF_FLAGS);
        }

        LOGFONTW iconLf = new LOGFONTW();
        int lfSize = Marshal.SizeOf(typeof(LOGFONTW));
        if (SystemParametersInfoW(SPI_GETICONTITLELOGFONT, (uint)lfSize, ref iconLf, 0)) {
            if (!string.IsNullOrEmpty(icon)) {
                iconLf.lfFaceName = icon;
                SystemParametersInfoW(SPI_SETICONTITLELOGFONT, (uint)lfSize, ref iconLf, SPIF_FLAGS);
            }
        }
    }
}
"@
    }
}

function Test-InterFontAvailable([string]$Family) {
    if ($Family -ne "Inter") { return $true }
    foreach ($dir in @($UserFontsDir, $SystemFontsDir)) {
        if ($dir -and (Test-Path -LiteralPath $dir) -and (Get-ChildItem -LiteralPath $dir -Filter "Inter-*.ttf" -ErrorAction SilentlyContinue | Select-Object -First 1)) {
            return $true
        }
    }
    return $false
}

function Get-RegStringValues([string]$RegPath, [string[]]$Names) {
    $map = [ordered]@{}
    if (-not $RegPath -or -not (Test-Path -LiteralPath $RegPath)) {
        return $map
    }
    $item = Get-Item -LiteralPath $RegPath
    foreach ($name in $Names) {
        $val = $item.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        if ($null -ne $val) {
            $map[$name] = [string]$val
        }
    }
    return $map
}

function Get-LogFontFaceName([byte[]]$Bytes) {
    if (-not $Bytes -or $Bytes.Length -lt 30) { return "" }
    $raw = [System.Text.Encoding]::Unicode.GetString($Bytes, 28, $Bytes.Length - 28)
    $nul = $raw.IndexOf([char]0)
    if ($nul -ge 0) { return $raw.Substring(0, $nul) }
    return $raw
}

function Set-LogFontFaceName([byte[]]$Bytes, [string]$FaceName) {
    if (-not $Bytes -or $Bytes.Length -lt 92) {
        throw "Invalid LOGFONTW byte array (expected >= 92 bytes)"
    }
    if ($FaceName.Length -gt 31) {
        throw "Font face name '$FaceName' exceeds LOGFONTW 31-char limit"
    }
    $out = New-Object byte[] $Bytes.Length
    [Array]::Copy($Bytes, 0, $out, 0, 28)
    $encoded = [System.Text.Encoding]::Unicode.GetBytes($FaceName)
    [Array]::Copy($encoded, 0, $out, 28, [Math]::Min($encoded.Length, 62))
    return $out
}

function Get-WindowMetricFaces([string]$RegPath) {
    $map = [ordered]@{}
    if (-not $RegPath -or -not (Test-Path -LiteralPath $RegPath)) {
        return $map
    }
    $props = Get-ItemProperty -LiteralPath $RegPath -ErrorAction SilentlyContinue
    foreach ($k in $WindowMetricFontKeys) {
        $b = $props.$k
        if ($b -is [byte[]] -and $b.Length -ge 92) {
            $map[$k] = Get-LogFontFaceName $b
        }
    }
    return $map
}

function Read-BackupState([string]$Path) {
    $state = [ordered]@{
        schema_version          = 2
        captured_utc            = (Get-Date).ToUniversalTime().ToString("o")
        registry_path           = $RegistryPath
        fonts_registry_path     = $FontsRegistryPath
        window_metrics_path     = $WindowMetricsPath
        original_values         = [ordered]@{}
        original_fonts          = [ordered]@{}
        original_window_metrics = [ordered]@{}
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        return @{ Exists = $false; Data = $state }
    }
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($raw) {
        if ($raw.captured_utc) { $state["captured_utc"] = [string]$raw.captured_utc }
        if ($raw.original_values) {
            foreach ($prop in $raw.original_values.PSObject.Properties) {
                $state["original_values"][$prop.Name] = [string]$prop.Value
            }
        }
        if ($raw.original_fonts) {
            foreach ($prop in $raw.original_fonts.PSObject.Properties) {
                $state["original_fonts"][$prop.Name] = [string]$prop.Value
            }
        }
        if ($raw.original_window_metrics) {
            foreach ($prop in $raw.original_window_metrics.PSObject.Properties) {
                $state["original_window_metrics"][$prop.Name] = [string]$prop.Value
            }
        }
    }
    return @{ Exists = $true; Data = $state }
}

function Save-BackupState([string]$Path, $State) {
    $bDir = Split-Path -Parent $Path
    if ($bDir -and -not (Test-Path -LiteralPath $bDir)) {
        New-Item -ItemType Directory -Path $bDir -Force | Out-Null
    }
    ($State | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $Path -Encoding UTF8
}

# ---------------------------------------------------------------------------
# VERIFY ONLY
# ---------------------------------------------------------------------------
if ($VerifyOnly) {
    $issues = @()

    if ($useSubstitutes) {
        $curSubs = Get-RegStringValues $RegistryPath $ManagedSubstitutes
        foreach ($name in $ManagedSubstitutes) {
            if (-not $curSubs.Contains($name) -or $curSubs[$name] -ne $FontFamily) {
                $got = if ($curSubs.Contains($name)) { $curSubs[$name] } else { "<absent>" }
                $issues += "FontSubstitutes[$name]='$got' (expected '$FontFamily')"
            }
        }
    }

    if ($useFontsReg) {
        if ($FontFamily -eq "Inter" -and (-not $SkipFontCheck)) {
            $curInter = Get-RegStringValues $FontsRegistryPath @($InterSystemFaces.Keys)
            foreach ($entry in $InterSystemFaces.GetEnumerator()) {
                if (-not $curInter.Contains($entry.Key) -or [string]::IsNullOrWhiteSpace($curInter[$entry.Key])) {
                    $issues += "Fonts[$($entry.Key)] missing in $FontsRegistryPath"
                }
                if ($SystemFontsDir) {
                    $sysPath = Join-Path $SystemFontsDir $entry.Value
                    if (-not (Test-Path -LiteralPath $sysPath)) {
                        $issues += "System font file missing: $sysPath"
                    }
                }
            }
        }
        $curSegoe = Get-RegStringValues $FontsRegistryPath $ManagedFontEntries
        foreach ($entry in $curSegoe.GetEnumerator()) {
            if ($entry.Value -ne "") {
                $issues += "Fonts[$($entry.Key)]='$($entry.Value)' (must be empty for FontSubstitutes to activate)"
            }
        }
        $curIcons = Get-RegStringValues $FontsRegistryPath $ProtectedIconFontEntries
        foreach ($entry in $curIcons.GetEnumerator()) {
            if ([string]::IsNullOrWhiteSpace($entry.Value)) {
                $issues += "Protected icon font Fonts[$($entry.Key)] is empty!"
            }
        }
    }

    if ($useWindowMetrics) {
        $curWm = Get-WindowMetricFaces $WindowMetricsPath
        foreach ($k in $WindowMetricFontKeys) {
            if ($curWm.Contains($k) -and $curWm[$k] -ne $FontFamily) {
                $issues += "WindowMetrics[$k]='$($curWm[$k])' (expected '$FontFamily')"
            }
        }
    }

    if ($issues.Count -gt 0) {
        Write-Output ("FAIL: Font substitution mismatches: " + ($issues -join "; "))
        exit 1
    }
    Write-Output "OK: System font substitution verified for '$FontFamily' (Substitutes=$useSubstitutes, FontsCleared=$useFontsReg, WindowMetrics=$useWindowMetrics; icon fonts untouched)."
    exit 0
}

# ---------------------------------------------------------------------------
# ELEVATION CHECK
# ---------------------------------------------------------------------------
$needsAdmin = (-not $DryRun) -and (
    ($useSubstitutes -and (Test-IsHklmPath $RegistryPath)) -or
    ($useFontsReg -and (Test-IsHklmPath $FontsRegistryPath))
)
if ($needsAdmin -and -not (Test-IsElevated)) {
    throw "Modifying HKLM font keys requires an elevated (Administrator) PowerShell. (Tip: use -WindowMetricsOnly for zero-UAC HKCU update.)"
}

# ---------------------------------------------------------------------------
# REVERT
# ---------------------------------------------------------------------------
if ($Revert) {
    $bk = Read-BackupState $BackupPath
    $saved = $bk.Data

    if ($DryRun) {
        Write-Output "DRY-RUN REVERT: restore Substitutes=$useSubstitutes, Fonts=$useFontsReg, WindowMetrics=$useWindowMetrics (backup=$($bk.Exists))"
        exit 0
    }

    if ($useSubstitutes -and (Test-Path -LiteralPath $RegistryPath)) {
        foreach ($name in $ManagedSubstitutes) {
            if ($saved["original_values"].Contains($name)) {
                Set-ItemProperty -LiteralPath $RegistryPath -Name $name -Value $saved["original_values"][$name] -Type String
            } elseif ($name -eq "MS Shell Dlg 2") {
                Set-ItemProperty -LiteralPath $RegistryPath -Name $name -Value "Tahoma" -Type String
            } else {
                Remove-ItemProperty -LiteralPath $RegistryPath -Name $name -ErrorAction SilentlyContinue
            }
        }
    }

    if ($useFontsReg -and (Test-Path -LiteralPath $FontsRegistryPath)) {
        foreach ($name in $ManagedFontEntries) {
            $restoreVal = $null
            if ($saved["original_fonts"].Contains($name) -and -not [string]::IsNullOrWhiteSpace($saved["original_fonts"][$name])) {
                $restoreVal = $saved["original_fonts"][$name]
            } elseif ($DefaultSegoeFontFiles.Contains($name)) {
                $restoreVal = $DefaultSegoeFontFiles[$name]
            }
            if ($restoreVal) {
                $curItem = Get-Item -LiteralPath $FontsRegistryPath
                $existing = $curItem.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                if ($null -ne $existing -or $saved["original_fonts"].Contains($name)) {
                    Set-ItemProperty -LiteralPath $FontsRegistryPath -Name $name -Value $restoreVal -Type String
                }
            }
        }
    }

    if ($useWindowMetrics -and (Test-Path -LiteralPath $WindowMetricsPath)) {
        $wmProps = Get-ItemProperty -LiteralPath $WindowMetricsPath -ErrorAction SilentlyContinue
        $restoreFaces = @{}
        foreach ($k in $WindowMetricFontKeys) {
            $origFace = if ($saved["original_window_metrics"].Contains($k) -and $saved["original_window_metrics"][$k]) {
                $saved["original_window_metrics"][$k]
            } else {
                "Segoe UI"
            }
            $restoreFaces[$k] = $origFace
            $b = $wmProps.$k
            if ($b -is [byte[]] -and $b.Length -ge 92) {
                $updated = Set-LogFontFaceName $b $origFace
                Set-ItemProperty -LiteralPath $WindowMetricsPath -Name $k -Value $updated -Type Binary
            }
        }
        if ($isRealWindowMetrics) {
            Ensure-Win32FontBroadcastType
            [SystemFontSubNative]::ApplyLiveWindowMetricsFont(
                $restoreFaces["CaptionFont"],
                $restoreFaces["SmCaptionFont"],
                $restoreFaces["MenuFont"],
                $restoreFaces["StatusFont"],
                $restoreFaces["MessageFont"],
                $restoreFaces["IconFont"]
            )
            [SystemFontSubNative]::BroadcastFontAndSettingChange()
        }
    } elseif ($isRealHklmRun) {
        Ensure-Win32FontBroadcastType
        [SystemFontSubNative]::BroadcastFontAndSettingChange()
    }

    Write-Output "OK: System font substitution reverted cleanly (sign out/in or reboot to complete full Segoe UI restore)."
    exit 0
}

# ---------------------------------------------------------------------------
# PRE-FLIGHT FONT CHECK
# ---------------------------------------------------------------------------
if (-not $SkipFontCheck -and -not (Test-InterFontAvailable $FontFamily)) {
    throw "Font '$FontFamily' not found in '$UserFontsDir' or '$SystemFontsDir'. Run apply-inter-font.ps1 first."
}

if ($DryRun) {
    Write-Output "DRY-RUN APPLY: Font='$FontFamily' | Substitutes=$useSubstitutes ($($ManagedSubstitutes.Count) keys in $RegistryPath) | SystemFonts=$useFontsReg ($($ManagedFontEntries.Count) Segoe entries in $FontsRegistryPath) | WindowMetrics=$useWindowMetrics ($WindowMetricsPath)"
    exit 0
}

# ---------------------------------------------------------------------------
# BACKUP CAPTURE / V1->V2 UPGRADE (BEFORE ANY MUTATION)
# ---------------------------------------------------------------------------
$bkState = Read-BackupState $BackupPath
$backupObj = $bkState.Data
$backupDirty = -not $bkState.Exists

if ($useSubstitutes) {
    $curSubsBefore = Get-RegStringValues $RegistryPath $ManagedSubstitutes
    foreach ($name in $ManagedSubstitutes) {
        if (-not $backupObj["original_values"].Contains($name) -and $curSubsBefore.Contains($name) -and $curSubsBefore[$name] -ne $FontFamily) {
            $backupObj["original_values"][$name] = $curSubsBefore[$name]
            $backupDirty = $true
        }
    }
}

if ($useFontsReg) {
    $curFontsBefore = Get-RegStringValues $FontsRegistryPath $ManagedFontEntries
    foreach ($name in $ManagedFontEntries) {
        if (-not $backupObj["original_fonts"].Contains($name)) {
            if ($curFontsBefore.Contains($name) -and -not [string]::IsNullOrWhiteSpace($curFontsBefore[$name])) {
                $backupObj["original_fonts"][$name] = $curFontsBefore[$name]
                $backupDirty = $true
            } elseif ($curFontsBefore.Contains($name) -and $DefaultSegoeFontFiles.Contains($name)) {
                $backupObj["original_fonts"][$name] = $DefaultSegoeFontFiles[$name]
                $backupDirty = $true
            }
        }
    }
}

if ($useWindowMetrics) {
    $curWmBefore = Get-WindowMetricFaces $WindowMetricsPath
    foreach ($k in $WindowMetricFontKeys) {
        if (-not $backupObj["original_window_metrics"].Contains($k) -and $curWmBefore.Contains($k) -and $curWmBefore[$k] -ne $FontFamily) {
            $backupObj["original_window_metrics"][$k] = $curWmBefore[$k]
            $backupDirty = $true
        }
    }
}

if ($backupDirty) {
    Save-BackupState $BackupPath $backupObj
}

# ---------------------------------------------------------------------------
# STEP 1: INSTALL INTER SYSTEM-WIDE (C:\Windows\Fonts + HKLM\...\Fonts)
#         Verified BEFORE clearing any Segoe UI registration!
# ---------------------------------------------------------------------------
$sysInstalled = 0
$clearedFonts = 0
if ($useFontsReg) {
    if (-not (Test-Path -LiteralPath $FontsRegistryPath)) {
        New-Item -Path $FontsRegistryPath -Force | Out-Null
    }
    if ($FontFamily -eq "Inter" -and (-not $SkipFontCheck)) {
        if ($SystemFontsDir -and -not (Test-Path -LiteralPath $SystemFontsDir)) {
            New-Item -ItemType Directory -Force -Path $SystemFontsDir | Out-Null
        }
        $curInterReg = Get-RegStringValues $FontsRegistryPath @($InterSystemFaces.Keys)
        foreach ($entry in $InterSystemFaces.GetEnumerator()) {
            $regName = $entry.Key
            $fileName = $entry.Value
            if ($SystemFontsDir) {
                $dstPath = Join-Path $SystemFontsDir $fileName
                if (-not (Test-Path -LiteralPath $dstPath)) {
                    $srcPath = Join-Path $UserFontsDir $fileName
                    if (-not (Test-Path -LiteralPath $srcPath)) {
                        throw "Missing source font file '$srcPath' required for system-wide install. Run apply-inter-font.ps1 first."
                    }
                    Copy-Item -LiteralPath $srcPath -Destination $dstPath -Force
                    $sysInstalled++
                }
                if (-not (Test-Path -LiteralPath $dstPath)) {
                    throw "Failed to stage system font file: $dstPath"
                }
            }
            if (-not $curInterReg.Contains($regName) -or -not $curInterReg[$regName].Equals($fileName, [System.StringComparison]::OrdinalIgnoreCase)) {
                Set-ItemProperty -LiteralPath $FontsRegistryPath -Name $regName -Value $fileName -Type String
                if ($SystemFontsDir -and (Test-IsHklmPath $FontsRegistryPath)) {
                    Ensure-Win32FontBroadcastType
                    [void][SystemFontSubNative]::AddFontResourceW((Join-Path $SystemFontsDir $fileName))
                }
            }
        }

        # Hard pre-clear invariant: verify ALL Inter faces exist & are registered before clearing Segoe UI
        $verifyInter = Get-RegStringValues $FontsRegistryPath @($InterSystemFaces.Keys)
        foreach ($entry in $InterSystemFaces.GetEnumerator()) {
            if (-not $verifyInter.Contains($entry.Key) -or [string]::IsNullOrWhiteSpace($verifyInter[$entry.Key])) {
                throw "Aborting before clearing Segoe UI: '$($entry.Key)' is not registered in $FontsRegistryPath."
            }
            if ($SystemFontsDir -and -not (Test-Path -LiteralPath (Join-Path $SystemFontsDir $entry.Value))) {
                throw "Aborting before clearing Segoe UI: '$(Join-Path $SystemFontsDir $entry.Value)' is missing."
            }
        }
    }

    # STEP 2: CLEAR SEGOE UI TEXT REGISTRATIONS (so FontSubstitutes activates in GDI + DirectWrite)
    $clearedFonts = 0
    $curSegoe = Get-RegStringValues $FontsRegistryPath $ManagedFontEntries
    foreach ($name in $ManagedFontEntries) {
        if ($curSegoe.Contains($name) -and $curSegoe[$name] -ne "") {
            Set-ItemProperty -LiteralPath $FontsRegistryPath -Name $name -Value "" -Type String
            $clearedFonts++
        }
    }
}

# ---------------------------------------------------------------------------
# STEP 3: APPLY HKLM FontSubstitutes
# ---------------------------------------------------------------------------
$writtenSubs = 0
if ($useSubstitutes) {
    if (-not (Test-Path -LiteralPath $RegistryPath)) {
        New-Item -Path $RegistryPath -Force | Out-Null
    }
    $curSubs = Get-RegStringValues $RegistryPath $ManagedSubstitutes
    foreach ($name in $ManagedSubstitutes) {
        if (-not $curSubs.Contains($name) -or $curSubs[$name] -ne $FontFamily) {
            Set-ItemProperty -LiteralPath $RegistryPath -Name $name -Value $FontFamily -Type String
            $writtenSubs++
        }
    }
}

# ---------------------------------------------------------------------------
# STEP 4: APPLY HKCU WindowMetrics (LOGFONTW face names; immediate Win32 effect)
# ---------------------------------------------------------------------------
$updatedMetrics = 0
if ($useWindowMetrics -and (Test-Path -LiteralPath $WindowMetricsPath)) {
    $wmProps = Get-ItemProperty -LiteralPath $WindowMetricsPath -ErrorAction SilentlyContinue
    foreach ($k in $WindowMetricFontKeys) {
        $b = $wmProps.$k
        if ($b -is [byte[]] -and $b.Length -ge 92) {
            $curFace = Get-LogFontFaceName $b
            if ($curFace -ne $FontFamily) {
                $newBytes = Set-LogFontFaceName $b $FontFamily
                Set-ItemProperty -LiteralPath $WindowMetricsPath -Name $k -Value $newBytes -Type Binary
                $updatedMetrics++
            }
        }
    }
    if ($isRealWindowMetrics) {
        Ensure-Win32FontBroadcastType
        [SystemFontSubNative]::ApplyLiveWindowMetricsFont($FontFamily, $FontFamily, $FontFamily, $FontFamily, $FontFamily, $FontFamily)
        [SystemFontSubNative]::BroadcastFontAndSettingChange()
    }
} elseif ($isRealHklmRun) {
    Ensure-Win32FontBroadcastType
    [SystemFontSubNative]::BroadcastFontAndSettingChange()
}

Write-Output "OK: System font '$FontFamily' applied (sysFontsCopied=$sysInstalled, segoeFontsCleared=$clearedFonts, substitutesUpdated=$writtenSubs, windowMetricsUpdated=$updatedMetrics; sign out/in or reboot to refresh Explorer & DirectWrite)."
exit 0
