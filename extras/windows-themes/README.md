# Windows Themes & Cursors

Tema ativo do Windows 11 (**Niivu AYU — Dark (Night) mac-gray NA**, com botões de semáforo em cinza grafite) + pacote de cursores **Bibata-Modern-Ice** (`v2.0.7`, padrão dos principais dotfiles Hyprland).

> O visual style AYU requer o mod `uxtheme-hook` ativo no **Windhawk** (já incluído em `../windhawk/`). O cursor **Bibata-Modern-Ice** é instalado e aplicado automaticamente via `bootstrap.ps1` e `chezmoi apply` sem precisar de elevação.

## Conteúdo

- `apply-bibata-cursor.ps1` — baixa `Bibata-Modern-Ice-Windows.zip` (`ful1e5/Bibata_Cursor`) em `%USERPROFILE%\.local\share\cursors\Bibata-Modern-Ice`, registra os esquemas `Regular`, `Large` e `Extra-Large` no Registro e aplica imediatamente via `SPI_SETCURSORS`.
- `AYU - Dark (Night) mac-gray NA.theme` + `AYU - Dark (Night) mac NA.theme` + `AYU/` — visual styles (`.msstyles` com botões cinza e original colorido), `shellstyle.dll`, ícone e wallpaper.
- `Custom.theme` — tema combinado apontando para `AYU - Dark (Night) mac-gray NA.msstyles` e cursores `%USERPROFILE%\.local\share\cursors\Bibata-Modern-Ice\Bibata-Modern-Ice-Regular-Windows`.
- `cursors/windows-11-concept-light/` — pacote legado mantido como fallback offline.

## Aplicar ou alternar tamanho do cursor (sem Administrador)

```powershell
# Regular (padrão)
& ".\extras\windows-themes\apply-bibata-cursor.ps1"

# Outras variantes disponíveis: Large ou Extra-Large
& ".\extras\windows-themes\apply-bibata-cursor.ps1" -Variant Large
```

## Restaurar o visual style AYU em uma nova máquina (PowerShell como Administrador)

```powershell
# 1. Instalar o tema AYU no Windows
Copy-Item ".\extras\windows-themes\AYU - Dark (Night) mac NA.theme" "C:\Windows\Resources\Themes\" -Force
Copy-Item ".\extras\windows-themes\AYU" "C:\Windows\Resources\Themes\AYU" -Recurse -Force

# 2. Garantir o cursor Bibata-Modern-Ice instalado e aplicado
& ".\extras\windows-themes\apply-bibata-cursor.ps1"

# 3. Copiar e aplicar o Custom.theme (com Windhawk + uxtheme-hook já ativos)
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Microsoft\Windows\Themes" | Out-Null
Copy-Item ".\extras\windows-themes\Custom.theme" "$env:LOCALAPPDATA\Microsoft\Windows\Themes\Custom.theme" -Force
Start-Process "$env:LOCALAPPDATA\Microsoft\Windows\Themes\Custom.theme"
```
