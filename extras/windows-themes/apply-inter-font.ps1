#Requires -Version 5.1
<#
.SYNOPSIS
    Downloads and installs Inter static TTF faces per-user (zero-UAC) into
    %LOCALAPPDATA%\Microsoft\Windows\Fonts for Hyprland-style WinUI/XAML typography.
.DESCRIPTION
    Idempotent fast-path: if all required Inter TTF files exist in the user Fonts
    directory and are registered under HKCU\...\Fonts, exits immediately (<50ms)
    without network access.
    Uses %LOCALAPPDATA%\Microsoft\Windows\Fonts which inherits ALL APPLICATION PACKAGES
    (S-1-15-2-1) ReadAndExecute ACLs on Windows 11, making Inter readable by WinUI/XAML
    hosts (explorer.exe, SystemSettings.exe, ShellExperienceHost.exe, StartMenuExperienceHost.exe).
#>
param(
    [string]$Version = "4.1",
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$FontsDir = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Fonts"
$RegPath = "HKCU:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"

$Faces = [ordered]@{
    "Inter Light (TrueType)"       = "extras/ttf/Inter-Light.ttf"
    "Inter (TrueType)"             = "extras/ttf/Inter-Regular.ttf"
    "Inter Italic (TrueType)"      = "extras/ttf/Inter-Italic.ttf"
    "Inter Medium (TrueType)"      = "extras/ttf/Inter-Medium.ttf"
    "Inter SemiBold (TrueType)"    = "extras/ttf/Inter-SemiBold.ttf"
    "Inter Bold (TrueType)"        = "extras/ttf/Inter-Bold.ttf"
    "Inter Bold Italic (TrueType)" = "extras/ttf/Inter-BoldItalic.ttf"
}

function Test-InterInstalled {
    if (-not (Test-Path -LiteralPath $FontsDir)) { return $false }
    if (-not (Test-Path -LiteralPath $RegPath)) { return $false }
    $regProps = Get-ItemProperty -Path $RegPath -ErrorAction SilentlyContinue
    foreach ($entry in $Faces.GetEnumerator()) {
        $fileName = [System.IO.Path]::GetFileName($entry.Value)
        $dstPath = Join-Path $FontsDir $fileName
        if (-not (Test-Path -LiteralPath $dstPath)) { return $false }
        $regVal = if ($regProps) { [string]$regProps.$($entry.Key) } else { "" }
        if (-not $regVal -or -not ($regVal.Equals($dstPath, [System.StringComparison]::OrdinalIgnoreCase))) {
            return $false
        }
    }
    return $true
}

if (-not $Force -and (Test-InterInstalled)) {
    if ($DryRun) {
        Write-Output "SKIP FONT: Inter v$Version already installed in $FontsDir"
    }
    exit 0
}

if ($DryRun) {
    Write-Output "DRY-RUN FONT: install Inter v$Version ($($Faces.Count) faces) into $FontsDir"
    exit 0
}

$zipUrl = "https://github.com/rsms/inter/releases/download/v$Version/Inter-$Version.zip"
$zipCache = Join-Path $env:TEMP "Inter-$Version.zip"

if (-not (Test-Path -LiteralPath $zipCache)) {
    Invoke-WebRequest -Uri $zipUrl -OutFile $zipCache -UseBasicParsing
}

New-Item -ItemType Directory -Force -Path $FontsDir | Out-Null
if (-not (Test-Path -LiteralPath $RegPath)) {
    New-Item -Path $RegPath -Force | Out-Null
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
if (-not ("InterFontNative" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class InterFontNative {
    [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
    public static extern int AddFontResourceW(string lpszFilename);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd, uint Msg, UIntPtr wParam, IntPtr lParam,
        uint fuFlags, uint uTimeout, out UIntPtr lpdwResult
    );

    public static void BroadcastFontChange() {
        UIntPtr res;
        SendMessageTimeout(new IntPtr(0xFFFF), 0x001D, UIntPtr.Zero, IntPtr.Zero, 0x0002, 2000, out res);
    }
}
"@
}

$arc = [System.IO.Compression.ZipFile]::OpenRead($zipCache)
$installed = 0
try {
    foreach ($entry in $Faces.GetEnumerator()) {
        $zipEntry = $arc.GetEntry($entry.Value)
        if (-not $zipEntry) {
            throw "Missing font entry '$($entry.Value)' in $zipCache"
        }
        $fileName = [System.IO.Path]::GetFileName($entry.Value)
        $dstPath = Join-Path $FontsDir $fileName
        if ($Force -or -not (Test-Path -LiteralPath $dstPath)) {
            $tmpPath = "$dstPath.tmp"
            $inStream = $zipEntry.Open()
            try {
                $outStream = [System.IO.File]::Create($tmpPath)
                try {
                    $inStream.CopyTo($outStream)
                } finally {
                    $outStream.Dispose()
                }
            } finally {
                $inStream.Dispose()
            }
            Move-Item -LiteralPath $tmpPath -Destination $dstPath -Force
        }
        Set-ItemProperty -Path $RegPath -Name $entry.Key -Value $dstPath -Type String
        [void][InterFontNative]::AddFontResourceW($dstPath)
        $installed++
    }
} finally {
    $arc.Dispose()
}

[InterFontNative]::BroadcastFontChange()
Write-Output "OK: Inter v$Version installed ($installed faces in $FontsDir)"
exit 0
