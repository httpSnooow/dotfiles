#Requires -Version 5.1
<#
.SYNOPSIS
    Baixa (se necessário), registra e aplica o pacote de cursores Bibata-Modern (Ice ou Classic) no Windows.
.DESCRIPTION
    Script PowerShell puro (sem dependências externas e sem exigir elevação de privilégios).
    Instala os cursores em $HOME\.local\share\cursors\$Theme, registra os três
    tamanhos (Regular, Large, Extra-Large) em HKCU:\Control Panel\Cursors\Schemes, aplica o
    esquema selecionado e recarrega o ponteiro imediatamente via SPI_SETCURSORS.
    Se o esquema solicitado já estiver ativo e o arquivo Pointer.cur existir, pula a reaplicação
    sem flicker (a menos que -Force seja passado).
#>
param(
    [ValidateSet("Bibata-Modern-Ice", "Bibata-Modern-Classic")]
    [string]$Theme = "Bibata-Modern-Ice",
    [ValidateSet("Regular", "Large", "Extra-Large")]
    [string]$Variant = "Regular",
    [string]$Version = "v2.0.7",
    [string]$InstallDir = "",
    [switch]$SkipDownload,
    [switch]$NoRefresh,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if (-not $InstallDir) {
    $InstallDir = Join-Path $env:USERPROFILE ".local\share\cursors\$Theme"
}

$variants = @("Regular", "Large", "Extra-Large")
$cursorMap = [ordered]@{
    "Arrow"       = "Pointer.cur"
    "Help"        = "Help.cur"
    "AppStarting" = "Work.ani"
    "Wait"        = "Busy.ani"
    "Crosshair"   = "Cross.cur"
    "IBeam"       = "Text.cur"
    "NWPen"       = "Handwriting.cur"
    "No"          = "Unavailable.cur"
    "SizeNS"      = "Vert.cur"
    "SizeWE"      = "Horz.cur"
    "SizeNWSE"    = "Dgn1.cur"
    "SizeNESW"    = "Dgn2.cur"
    "SizeAll"     = "Move.cur"
    "UpArrow"     = "Alternate.cur"
    "Hand"        = "Link.cur"
    "Pin"         = "Pin.cur"
    "Person"      = "Person.cur"
}

$activeDir = Join-Path $InstallDir "$Theme-$Variant-Windows"
$pointerPath = Join-Path $activeDir "Pointer.cur"
$cursorsPath = "HKCU:\Control Panel\Cursors"
$schemesPath = "HKCU:\Control Panel\Cursors\Schemes"
$schemeName = "$Theme $Variant"

# Idempotency fast-path: skip redundant writes/refresh if already active and installed
if (-not $Force -and (Test-Path -LiteralPath $pointerPath)) {
    $curProps = Get-ItemProperty -Path $cursorsPath -ErrorAction SilentlyContinue
    if ($curProps -and $curProps.'(default)' -eq $schemeName -and $curProps.Arrow -eq $pointerPath) {
        return
    }
}

if (-not (Test-Path -LiteralPath $pointerPath)) {
    if ($SkipDownload) {
        throw "$Theme ($Variant) não encontrado em '$activeDir' e -SkipDownload foi especificado."
    }

    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    $zipUrl = "https://github.com/ful1e5/Bibata_Cursor/releases/download/$Version/$Theme-Windows.zip"
    $tempZip = Join-Path $env:TEMP ("$Theme-Windows-" + [Guid]::NewGuid().ToString("N") + ".zip")

    try {
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        } catch {
            # PowerShell 7+ gerencia TLS automaticamente
        }
        Invoke-WebRequest -Uri $zipUrl -OutFile $tempZip
        Expand-Archive -Path $tempZip -DestinationPath $InstallDir -Force
    } finally {
        if (Test-Path -LiteralPath $tempZip) {
            Remove-Item -Path $tempZip -Force -ErrorAction SilentlyContinue
        }
    }
}

foreach ($entry in $cursorMap.GetEnumerator()) {
    $filePath = Join-Path $activeDir $entry.Value
    if (-not (Test-Path -LiteralPath $filePath)) {
        throw "Arquivo de cursor ausente: $filePath"
    }
}

if (-not (Test-Path $cursorsPath)) {
    New-Item -Path $cursorsPath -Force | Out-Null
}
if (-not (Test-Path $schemesPath)) {
    New-Item -Path $schemesPath -Force | Out-Null
}

foreach ($v in $variants) {
    $vDir = Join-Path $InstallDir "$Theme-$v-Windows"
    if (Test-Path -LiteralPath (Join-Path $vDir "Pointer.cur")) {
        $schemeValue = ($cursorMap.Values | ForEach-Object { Join-Path $vDir $_ }) -join ","
        Set-ItemProperty -Path $schemesPath -Name "$Theme $v" -Value $schemeValue
    }
}

Set-ItemProperty -Path $cursorsPath -Name "(default)" -Value $schemeName
foreach ($entry in $cursorMap.GetEnumerator()) {
    Set-ItemProperty -Path $cursorsPath -Name $entry.Key -Value (Join-Path $activeDir $entry.Value)
}
Set-ItemProperty -Path $cursorsPath -Name "Scheme Source" -Value 1 -Type DWord

if (-not $NoRefresh) {
    if (-not ("BibataCursorNative" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class BibataCursorNative {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
    }
    # SPI_SETCURSORS (0x0057) com SPIF_SENDCHANGE (0x02) recarrega imediatamente os cursores
    $ok = [BibataCursorNative]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x02)
    if (-not $ok) {
        $err = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error()
        Write-Warning "SystemParametersInfo(SPI_SETCURSORS) retornou falso (Win32 error $err). Faça logoff/login se o cursor não atualizar."
    }
}
