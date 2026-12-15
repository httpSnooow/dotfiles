# Flow Launcher — Rosé Pine × Nebula (VS Code `Ctrl+P` Style)

Configuração e tema XAML do **Flow Launcher** alinhados 1:1 com o `.quick-input-widget` do VS Code (`~/.config/vscode/custom.css`) e a paleta única `~/.config/colors/palette.yaml`.

Restaurado automaticamente pelo `bootstrap.ps1` em `~\scoop\persist\flow-launcher\UserData\`.

## Conteúdo versionado
- `Themes/Rose Pine Nebula.xaml` — vidro fumê `#1a1720` (88%), input `#0c0b0f` (70%, `CornerRadius: 8`), borda `#bea3c7` 16%, cantos `12px`, seleção `#26222f`, highlight `#bea3c7` e barra lateral de seleção `2px`.
- `Settings/Settings.json` — `Alt+Space`, `BackdropType: Acrylic`, `Center`, `JetBrainsMono NFP` + `JetBrainsMono NF`, navegação `Ctrl+J`/`Ctrl+K` (+ `Tab`/`Shift+Tab`), zero relógio/som/home page.
- `Settings/Plugins/Flow.Launcher.Plugin.Shell/Settings.json` — prefixo `>` executando em `pwsh` (PowerShell 7).
- `Settings/Plugins/Flow.Launcher.Plugin.Explorer/Settings.json` — editor `code`, shell `pwsh`.
- `Settings/Plugins/Flow.Launcher.Plugin.WebSearch/Settings.json` — busca web limpa sob demanda (`g`, `gh`, `so`, `wiki`, `yt`, `tr`, `maps`), sem poluir resultados globais.

## Plugins comunitários opcionais (via `pm` dentro do próprio Flow Launcher)
- `pm install VS Code Workspaces` — abrir projetos/workspaces do VS Code direto pelo launcher
- `pm install Window Walker` — alternar entre janelas abertas
- `scoop install extras/everything` — busca instantânea de arquivos em todo o disco (ativar em Settings → Explorer → Everything)
