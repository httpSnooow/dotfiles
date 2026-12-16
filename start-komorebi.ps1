# Inicia Komorebi (nightly se instalado, senao estavel) + whkd + Zebar + Rounded Corners
# Uso: pwsh -File C:\Users\forro\start-komorebi.ps1

$ErrorActionPreference = 'Continue'

# Usa Komorebi Nightly em %LOCALAPPDATA%\komorebi-nightly quando disponivel
# (facil de reverter: basta remover ou renomear essa pasta)
$KomorebiNightlyDir = Join-Path $env:LOCALAPPDATA 'komorebi-nightly'
$KomorebiStableDir  = 'C:\Program Files\komorebi\bin'
if (Test-Path (Join-Path $KomorebiNightlyDir 'komorebi.exe')) {
    $KomorebiBinDir = $KomorebiNightlyDir
} else {
    $KomorebiBinDir = $KomorebiStableDir
}

# Garante que whkd e scripts filhos resolvam o mesmo komorebic da versao ativa
$env:PATH = "$KomorebiBinDir;$env:PATH"

# Fecha GlazeWM com segurança se estiver rodando
if (Get-Process -Name glazewm -ErrorAction SilentlyContinue) {
    glazewm command wm-exit | Out-Null
    Start-Sleep -Milliseconds 500
}

# Inicia komorebi com komorebi.json e --ffm (focus-follows-mouse)
if (-not (Get-Process -Name komorebi -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath (Join-Path $KomorebiBinDir 'komorebi.exe') `
        -ArgumentList '--config="C:\Users\forro\komorebi.json"', '--ffm' `
        -WindowStyle Hidden
    Start-Sleep -Milliseconds 1200
}

# Inicia whkd em segundo plano (herda PATH com o komorebic correspondente)
if (-not (Get-Process -Name whkd -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath 'C:\Program Files\whkd\bin\whkd.exe' `
        -WindowStyle Hidden
}

# Inicia helper nativo que aplica DWMWCP_ROUND no WezTerm borderless (NONE)
$RoundedCornersExe = Join-Path $env:USERPROFILE '.config\komorebi\rounded-corners\komorebi-rounded-corners.exe'
if ((Test-Path $RoundedCornersExe) -and (-not (Get-Process -Name komorebi-rounded-corners -ErrorAction SilentlyContinue))) {
    Start-Process -FilePath $RoundedCornersExe -WindowStyle Hidden
}

# Inicia Zebar (se não estiver rodando)
if (-not (Get-Process -Name zebar -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath 'C:\Program Files\glzr.io\Zebar\zebar.exe'
}
