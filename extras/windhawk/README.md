# Windhawk — Config Backup

O Windhawk armazena:
- **Lista de mods e versões:** `C:\ProgramData\Windhawk\userprofile.json`
- **Configurações, temas e estado (ativo/desativado) de cada mod:** Registro do Windows em `HKLM\SOFTWARE\Windhawk\Engine\Mods`

Como ambos ficam fora do `%USERPROFILE%`, são mantidos aqui como backup manual.

## Mods salvos (53 mods — 30 ativos, 23 desativados)
- `alt-tab-flip-3d` *(palette-synced; snappy: `showDelay=0`, `animationDuration=200`, `blur`/`wallpaper` + `dimOpacity`)*
- `cursor-motion-blur` *(desativado)*
- `custom-corner-radius` *(desativado)*
- `dark-menus` *(`AppMode=AllowDark`, segue `AppsUseLightTheme` para menus Win32)*
- `desktop-snowfall` *(desativado)*
- `explorer-context-menu-classic` *(desativado — substituído por Nilesoft Shell temado via SSOT)*
- `explorer-details-better-file-sizes` *(`everything` + IEC `KiB/MiB/GiB`)*
- `explorer-hide-focus-border` *(remove borda de foco branca no Explorer)*
- `explorer-treeline-killer` *(sidebar compacto sem linhas divisórias)*
- `file-explorer-content-animation` *(transições de conteúdo no Explorer)*
- `fix-explorer-white-flash`
- `hide-start-button`
- `hide-titlebar-elements`
- `icon-resource-redirect` *(palette-synced)*
- `invisible-borders` *(desativado)*
- `local@komorebi-async-animations` *(desativado — legado Komorebi)*
- `lock-screen-clock-styler` *(Admin-only)*
- `macos-minimize-animation` *(desativado)*
- `modern-run-dialog-ui` *(palette + corner-synced, Spotlight centered `fluent` + `Ctrl+Enter` Admin)*
- `modernize-folder-picker-dialog`
- `mond-desktop-clock` *(palette-synced, fonte `Inter` 24h minimalista no desktop vazio)*
- `no-focus-rectangle` *(remove `DrawFocusRect` pontilhado)*
- `overhaulded-alt-tab` *(desativado)*
- `pointer-afterimage-motion-blur` *(desativado)*
- `prevent-focus-stealing` *(desativado)*
- `radial-window-switcher` *(desativado)*
- `shell-flyout-positions` *(Notificações `center`, Action Center `right`, Start `center/bottom`)*
- `simple-window-switcher` *(desativado)*
- `taskbar-auto-hide-keyboard-only` *(sem reveal acidental por hover — YASB como barra principal)*
- `taskbar-autohide-instant-show` *(`showDuration=110`, `hideDuration=110`)*
- `taskbar-button-click` *(middle-click para fechar na taskbar)*
- `taskbar-dock-animation` *(desativado)*
- `taskbar-dock-animation-plus` *(desativado)*
- `taskbar-elastic-pill` *(corner-synced `PillRadius`)*
- `taskbar-icon-size` *(desativado)*
- `taskbar-start-button-position` *(desativado)*
- `taskbar-thumbnails` *(desativa previews de hover na taskbar)*
- `taskbar-tray-system-icon-tweaks` *(enxuto: oculta volume/bateria/idioma/recall/studio/geo)*
- `taskbar-vertical` *(desativado)*
- `translucent-taskmgr` *(desativado)*
- `translucent-windows` *(palette-synced)*
- `uxtheme-hook` *(Admin-only)*
- `volu-macos-volume-hud` *(desativado)*
- `win11-accent-border` *(desativado)*
- `windows-11-file-explorer-styler` *(palette + corner-synced `TintedGlass` + `NoCommandBar`)*
- `windows-11-notification-center-styler` *(palette + corner-synced `TintedGlass`)*
- `windows-11-settings-styler` *(palette + corner-synced)*
- `windows-11-start-menu-buttons` *(desativado)*
- `windows-11-start-menu-styler` *(palette + corner-synced `TintedGlass`)*
- `windows-11-taskbar-styler` *(palette + corner-synced `WindowGlass`)*
- `windows-animations` *(perfil Hyprland: `swell` 220ms GPU + `launch=1` + `close=0` + `switch` 160ms)*
- `winui-context-menu-animation` *(`167ms` + ComboBox + corner-synced)*
- `wobbly-windows` *(desativado — Admin-only)*

## Como restaurar em uma nova máquina

1. Instale o Windhawk: https://windhawk.net
2. Feche o Windhawk (inclusive no tray) e abra o PowerShell como **Administrador**:

```powershell
# Restaurar lista de mods
Copy-Item ".\extras\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force

# Restaurar configurações, temas e estados de todos os mods
reg import ".\extras\windhawk\mods-settings.reg"
```

3. Reinicie o Windhawk — todos os 53 mods e suas configurações/temas serão restaurados.

4. **(One-time como Administrador — Recomendado)** Habilite o controle completo sem UAC (`windhawk-ctl.ps1`) para todos os mods **não-críticos** instalados + `Engine\Settings\Exclude` (também cobre os 11 mods visuais da sincronia de paletas/cantos `Alt+Shift+T` / `Ctrl+B`, mantendo `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows` e `C:\ProgramData\Windhawk` blindados como Admin-only):

```powershell
& ".\extras\windhawk\setup-windhawk-ctl-acl.ps1"
& ".\extras\windhawk\setup-windhawk-ctl-acl.ps1" -VerifyOnly
```

*(Perfil mínimo alternativo: se quiser liberar escrita apenas nos 11 mods visuais do `Alt+Shift+T`, use `.\extras\windhawk\setup-palette-sync-acl.ps1`. Para revogar a ACL expandida preservando os 11 mods de paleta, rode `.\extras\windhawk\setup-windhawk-ctl-acl.ps1 -Revoke` como Admin.)*

Depois disso:
- **`apply-windhawk-theme.ps1`** (acionado automaticamente pelo `switch_palette.ps1` / `chezmoi apply` / `sync_corners.py`) aplica `windhawk-theme.json` nos 12 mods visuais sem UAC (incluindo `WindowGlass` taskbar, `NoCommandBar` no Explorer, `taskbar-elastic-pill`, `winui-context-menu-animation`, `alt-tab-flip-3d`, `modern-run-dialog-ui` e `mond-desktop-clock`) e dispara em background (`approve-windhawk-prompts.ps1`, detached, janela de 20s) a auto-aprovação dos avisos de confirmação do Windhawk na troca de tema (`Resource Redirect` / `Taskbar Styler` / `File Explorer Styler`; desativável com `-NoAutoApprovePrompts` / `-NoAutoApproveWindhawkPrompts`).
- **`windhawk-ctl.ps1`** gerencia qualquer mod não-crítico sem UAC (`list`, `get`, `enable`, `disable`, `set-setting`, `delete-setting`, `set-mod-filter`, `get-engine-exclude`, `set-engine-exclude`, `rollback`, `export-backup`), com snapshot JSON automático, `-DryRun`, `-Canary` (watchdog + rollback automático) e bloqueio *fail-closed* contra `LibraryFileName`, `Engine\Settings\Include`, `InjectIntoCriticalProcesses` e processos críticos (`winlogon`, `logonui`, `LockApp`, `dwm`, `csrss`, `lsass`).
- **`apply-hyprland-mod-profile.ps1`** e **`apply-performance-exclusions.ps1 -SkipDefender`** também rodam sem UAC.

> **Nota de segurança (workstation single-user):** A ACL aditiva concede apenas `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey` (sem `Delete` de chave) exclusivamente em mods não-críticos e `Engine\Settings`, preservando integralmente `SYSTEM`, `Administrators`, `Users`, `Everyone`, `S-1-15-2-1` e `S-1-15-2-2`. Os 4 mods críticos (`uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows`), qualquer mod direcionado a processos críticos e a pasta de DLLs (`C:\ProgramData\Windhawk`) permanecem 100% Admin-only.

5. **(Opcional — Perfil Hyprland, zero-UAC após passo 4)** Desative os 3 mods com estética macOS (`volu-macos-volume-hud`, `macos-minimize-animation`, `taskbar-dock-animation-plus`), preservando `alt-tab-flip-3d` e a Taskbar `WindowGlass`:

```powershell
& ".\extras\windhawk\apply-hyprland-mod-profile.ps1"
& ".\extras\windhawk\apply-hyprland-mod-profile.ps1" -VerifyOnly
```

## Exemplos de uso do `windhawk-ctl.ps1` (sem UAC)

```powershell
& ".\extras\windhawk\windhawk-ctl.ps1" list
& ".\extras\windhawk\windhawk-ctl.ps1" get -Mod alt-tab-flip-3d -Json
& ".\extras\windhawk\windhawk-ctl.ps1" disable -Mod alt-tab-flip-3d -Canary
& ".\extras\windhawk\windhawk-ctl.ps1" set-setting -Mod translucent-windows -Name ImmersiveDarkTitle -Value 1 -Canary
& ".\extras\windhawk\windhawk-ctl.ps1" set-engine-exclude -Add "novo-cli.exe"
& ".\extras\windhawk\windhawk-ctl.ps1" rollback -Mod alt-tab-flip-3d
& ".\extras\windhawk\windhawk-ctl.ps1" export-backup
```

## Como atualizar este backup no futuro

```powershell
& ".\extras\windhawk\windhawk-ctl.ps1" export-backup
```
