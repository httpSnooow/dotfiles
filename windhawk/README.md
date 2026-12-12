# Windhawk — Config Backup

O Windhawk armazena:
- **Lista de mods e versões:** `C:\ProgramData\Windhawk\userprofile.json`
- **Configurações, temas e estado (ativo/desativado) de cada mod:** Registro do Windows em `HKLM\SOFTWARE\Windhawk\Engine\Mods`

Como ambos ficam fora do `%USERPROFILE%`, são mantidos aqui como backup manual.

## Mods salvos (26 mods)
- `custom-corner-radius`
- `dark-menus`
- `explorer-details-better-file-sizes`
- `fix-explorer-white-flash`
- `hide-start-button`
- `icon-resource-redirect` *(Catppuccin Blue)*
- `invisible-borders`
- `macos-minimize-animation`
- `shell-flyout-positions`
- `simple-window-switcher`
- `taskbar-dock-animation`
- `taskbar-dock-animation-plus`
- `taskbar-elastic-pill`
- `taskbar-icon-size`
- `taskbar-start-button-position`
- `taskbar-tray-system-icon-tweaks`
- `taskbar-vertical`
- `translucent-windows`
- `uxtheme-hook`
- `windows-11-file-explorer-styler`
- `windows-11-notification-center-styler`
- `windows-11-settings-styler`
- `windows-11-start-menu-buttons`
- `windows-11-start-menu-styler`
- `windows-11-taskbar-styler` *(WindowGlass)*
- `windows-animations`

## Como restaurar em uma nova máquina

1. Instale o Windhawk: https://windhawk.net
2. Feche o Windhawk (inclusive no tray) e abra o PowerShell como **Administrador**:

```powershell
# Restaurar lista de mods
Copy-Item ".\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force

# Restaurar configurações, temas e estados de todos os mods
reg import ".\windhawk\mods-settings.reg"
```

3. Reinicie o Windhawk — todos os 26 mods e suas configurações/temas serão restaurados.

## Como atualizar este backup no futuro

```powershell
$chezmoi = chezmoi source-path
Copy-Item "C:\ProgramData\Windhawk\userprofile.json" "$chezmoi\windhawk\userprofile.json" -Force
reg export "HKLM\SOFTWARE\Windhawk\Engine\Mods" "$chezmoi\windhawk\mods-settings.reg" /y
```
