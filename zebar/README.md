# Zebar — `joarieldev.syszebar` Preset (Rosé Pine × Nebula)

O pack de marketplace `joarieldev.syszebar` armazena suas configurações no `localStorage` (LevelDB do WebView2 em `%APPDATA%\zebar\webview-cache\joarieldev.syszebar`), fora do escopo do `chezmoi`.

Este diretório versiona o preset em JSON legível ([`syszebar-preset.json`](./syszebar-preset.json)) e o script PowerShell puro ([`apply-syszebar-preset.ps1`](./apply-syszebar-preset.ps1)) para restaurá-lo de forma determinística e sem corrupção de WAL.

## Preset aplicado
- **Superfície:** `Custom` `#1a1720` (`palette.yaml` `surface`) com `Transparent: 68%` (`alpha: 0.68`)
- **Layout:** `Modular`, margens `top: 10, bottom: 2, x: 10` (alinhadas ao `outer_gap: 10px` do GlazeWM), `radius: 10`, `width: 0`
- **Tipografia:** `JetBrains Mono` `12px`, ícones `15px`, texto `#f8f2f5`
- **Módulos:** `glazewm` (esq.), `clock` `#f8f2f5` (centro), `memory` `#c4a7e7` · `cpu` `#9ccfd8` · `battery` `#f6c177` · `weather` `#bea3c7` (dir.)

## Como restaurar manualmente
1. Instale e abra o pack `joarieldev.syszebar` pelo Marketplace do Zebar (para inicializar o WebView2).
2. Execute:
   ```powershell
   .\zebar\apply-syszebar-preset.ps1
   ```
