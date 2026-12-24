# PowerToys — Config Backup

As configurações do PowerToys ficam em `%LOCALAPPDATA%\Microsoft\PowerToys\`.
Estes arquivos são restaurados automaticamente pelo `bootstrap.ps1` ou manualmente abaixo.

## Conteúdo versionado
- `settings.json` (configurações gerais e módulos habilitados)
- `PowerToys Run/settings.json` + `PowerToys Run/Settings/PowerToysRunSettings.json`
- `Keyboard Manager/settings.json`
- `FancyZones/settings.json`
- `ColorPicker/settings.json`
- `AltWindowCycle/settings.json`
- `AutoHideCursor/settings.json`
- `GrabAndMove/settings.json`
- `MouseButtonLock/settings.json`
- `PowerDisplay/settings.json`

## Como restaurar manualmente

1. Instale o PowerToys via Scoop ou Winget:
   ```powershell
   scoop install extras/powertoys
   ```
2. Feche o PowerToys se estiver rodando.
3. Copie os arquivos de backup (excluindo o README):
   ```powershell
   Get-ChildItem ".\extras\powertoys" -Exclude "README.md" | Copy-Item -Destination "$env:LOCALAPPDATA\Microsoft\PowerToys\" -Recurse -Force
   ```
4. Inicie o PowerToys.
