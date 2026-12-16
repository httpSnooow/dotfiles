# Inicia Komorebi + whkd + Zebar (compatível com syszebar-komorebi)
# Uso: pwsh -File C:\Users\forro\start-komorebi.ps1

$ErrorActionPreference = 'Continue'

# Fecha GlazeWM com segurança se estiver rodando
if (Get-Process -Name glazewm -ErrorAction SilentlyContinue) {
    glazewm command wm-exit | Out-Null
    Start-Sleep -Milliseconds 500
}

# Inicia komorebi com komorebi.json e --ffm (focus-follows-mouse)
if (-not (Get-Process -Name komorebi -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath 'C:\Program Files\komorebi\bin\komorebi.exe' `
        -ArgumentList '--config="C:\Users\forro\komorebi.json"', '--ffm' `
        -WindowStyle Hidden
    Start-Sleep -Milliseconds 1200
}

# Inicia whkd em segundo plano
if (-not (Get-Process -Name whkd -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath 'C:\Program Files\whkd\bin\whkd.exe' `
        -WindowStyle Hidden
}

# Inicia Zebar (se não estiver rodando)
if (-not (Get-Process -Name zebar -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath 'C:\Program Files\glzr.io\Zebar\zebar.exe'
}
