# PowerShell 7 (pwsh) — reutiliza o profile compartilhado de WindowsPowerShell
# (Anterior: pwsh não estava instalado; remova este arquivo para desativar)
$sharedProfile = "$env:USERPROFILE\Documents\WindowsPowerShell\profile.ps1"
if (Test-Path $sharedProfile) {
    . $sharedProfile
}
