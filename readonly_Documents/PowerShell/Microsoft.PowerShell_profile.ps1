# PowerShell 7 (pwsh) — reutiliza o Microsoft.PowerShell_profile.ps1 compartilhado
# (Anterior: pwsh não estava instalado; remova este arquivo para desativar)
$sharedHostProfile = "$env:USERPROFILE\Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1"
if (Test-Path $sharedHostProfile) {
    . $sharedHostProfile
}
