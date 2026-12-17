# Windhawk — Config Backup

O Windhawk armazena:
- **Lista de mods e versões:** `C:\ProgramData\Windhawk\userprofile.json`
- **Configurações, temas e estado (ativo/desativado) de cada mod:** Registro do Windows em `HKLM\SOFTWARE\Windhawk\Engine\Mods`

Como ambos ficam fora do `%USERPROFILE%`, são mantidos aqui como backup manual.

## Mods salvos (33 mods — 22 ativos, 11 desativados)
- `custom-corner-radius` *(desativado)*
- `dark-menus` *(desativado)*
- `explorer-details-better-file-sizes`
- `fix-explorer-white-flash`
- `hide-start-button`
- `hide-titlebar-elements`
- `icon-resource-redirect` *(Catppuccin Blue)*
- `invisible-borders`
- `macos-minimize-animation` *(desativado)*
- `overhaulded-alt-tab` *(desativado)*
- `prevent-focus-stealing`
- `radial-window-switcher`
- `shell-flyout-positions`
- `simple-window-switcher` *(desativado)*
- `taskbar-autohide-instant-show`
- `taskbar-dock-animation` *(desativado)*
- `taskbar-dock-animation-plus`
- `taskbar-elastic-pill`
- `taskbar-icon-size` *(desativado)*
- `taskbar-start-button-position` *(desativado)*
- `taskbar-tray-system-icon-tweaks`
- `taskbar-vertical` *(desativado)*
- `translucent-taskmgr`
- `translucent-windows`
- `uxtheme-hook`
- `volu-macos-volume-hud`
- `windows-11-file-explorer-styler`
- `windows-11-notification-center-styler`
- `windows-11-settings-styler`
- `windows-11-start-menu-buttons` *(desativado)*
- `windows-11-start-menu-styler`
- `windows-11-taskbar-styler` *(WindowGlass)*
- `windows-animations` *(desativado)*

## Como restaurar em uma nova máquina

1. Instale o Windhawk: https://windhawk.net
2. Feche o Windhawk (inclusive no tray) e abra o PowerShell como **Administrador**:

```powershell
# Restaurar lista de mods
Copy-Item ".\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force

# Restaurar configurações, temas e estados de todos os mods
reg import ".\windhawk\mods-settings.reg"
```

3. Reinicie o Windhawk — todos os 33 mods e suas configurações/temas serão restaurados.

## Como atualizar este backup no futuro

```powershell
$chezmoi = chezmoi source-path
Copy-Item "C:\ProgramData\Windhawk\userprofile.json" "$chezmoi\windhawk\userprofile.json" -Force
reg export "HKLM\SOFTWARE\Windhawk\Engine\Mods" "$chezmoi\windhawk\mods-settings.reg" /y
```
