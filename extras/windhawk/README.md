# Windhawk — Config Backup

O Windhawk armazena:
- **Lista de mods e versões:** `C:\ProgramData\Windhawk\userprofile.json`
- **Configurações, temas e estado (ativo/desativado) de cada mod:** Registro do Windows em `HKLM\SOFTWARE\Windhawk\Engine\Mods`

Como ambos ficam fora do `%USERPROFILE%`, são mantidos aqui como backup manual.

## Mods salvos (45 mods — 22 ativos, 23 desativados)
- `alt-tab-flip-3d`
- `cursor-motion-blur` *(desativado)*
- `custom-corner-radius` *(desativado)*
- `dark-menus` *(desativado)*
- `desktop-snowfall` *(desativado)*
- `explorer-details-better-file-sizes`
- `fix-explorer-white-flash`
- `hide-start-button`
- `hide-titlebar-elements`
- `icon-resource-redirect` *(Catppuccin Blue)*
- `invisible-borders`
- `lock-screen-clock-styler`
- `macos-minimize-animation` *(desativado)*
- `modern-run-dialog-ui` *(desativado)*
- `modernize-folder-picker-dialog`
- `mond-desktop-clock` *(desativado)*
- `overhaulded-alt-tab` *(desativado)*
- `pointer-afterimage-motion-blur`
- `prevent-focus-stealing`
- `radial-window-switcher` *(desativado)*
- `shell-flyout-positions`
- `simple-window-switcher` *(desativado)*
- `taskbar-autohide-instant-show`
- `taskbar-dock-animation` *(desativado)*
- `taskbar-dock-animation-plus` *(desativado)*
- `taskbar-elastic-pill`
- `taskbar-icon-size` *(desativado)*
- `taskbar-start-button-position` *(desativado)*
- `taskbar-tray-system-icon-tweaks`
- `taskbar-vertical` *(desativado)*
- `translucent-taskmgr`
- `translucent-windows`
- `uxtheme-hook`
- `volu-macos-volume-hud` *(desativado)*
- `win11-accent-border`
- `windows-11-file-explorer-styler`
- `windows-11-notification-center-styler`
- `windows-11-settings-styler`
- `windows-11-start-menu-buttons` *(desativado)*
- `windows-11-start-menu-styler`
- `windows-11-taskbar-styler` *(WindowGlass)*
- `windows-animations` *(desativado)*
- `winui-context-menu-animation`
- `wobbly-windows`

## Como restaurar em uma nova máquina

1. Instale o Windhawk: https://windhawk.net
2. Feche o Windhawk (inclusive no tray) e abra o PowerShell como **Administrador**:

```powershell
# Restaurar lista de mods
Copy-Item ".\extras\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force

# Restaurar configurações, temas e estados de todos os mods
reg import ".\extras\windhawk\mods-settings.reg"
```

3. Reinicie o Windhawk — todos os 44 mods e suas configurações/temas serão restaurados.

4. **(One-time como Administrador)** Habilite a sincronia de paletas sem UAC (`Alt+Shift+T`) para os 6 mods visuais (`translucent-windows`, os 4 `windows-11-*-styler` de Explorer/Settings/Notificações/Start e `icon-resource-redirect`; `windows-11-taskbar-styler` permanece em `WindowGlass`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ".\extras\windhawk\setup-palette-sync-acl.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File ".\extras\windhawk\setup-palette-sync-acl.ps1" -VerifyOnly
```

Depois disso, o `apply-windhawk-theme.ps1` (acionado automaticamente pelo `switch_palette.ps1` / `chezmoi apply`) aplica `windhawk-theme.json` sem UAC e suporta modo `-Canary` com rollback automático por mod.

> **Nota de segurança (workstation single-user):** O Windhawk exige atualizar `SettingsChangeTime` na chave pai `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` para disparar `Wh_ModSettingsChanged`. A ACL aditiva concede apenas `QueryValues | SetValue | EnumerateSubKeys | CreateSubKey` (sem `Delete` de chave) exclusivamente nesses 6 mods visuais, preservando integralmente `SYSTEM`, `Administrators`, `Users`, `Everyone`, `S-1-15-2-1` e `S-1-15-2-2`. Em máquina multiusuário não-confiável, use `-SkipWindhawkTheme` e aplique elevado.

5. **(Opcional — Perfil Hyprland, como Administrador)** Desative os 3 mods com estética macOS (`volu-macos-volume-hud`, `macos-minimize-animation`, `taskbar-dock-animation-plus`), preservando `alt-tab-flip-3d` e a Taskbar `WindowGlass`:

```powershell
& ".\extras\windhawk\apply-hyprland-mod-profile.ps1"
& ".\extras\windhawk\apply-hyprland-mod-profile.ps1" -VerifyOnly
```

## Como atualizar este backup no futuro

```powershell
$chezmoi = chezmoi source-path
Copy-Item "C:\ProgramData\Windhawk\userprofile.json" "$chezmoi\extras\windhawk\userprofile.json" -Force
reg export "HKLM\SOFTWARE\Windhawk\Engine\Mods" "$chezmoi\extras\windhawk\mods-settings.reg" /y
```
