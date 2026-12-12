# Windows Themes & Cursors

Tema ativo do Windows 11 (**Niivu AYU — Dark (Night) mac NA**) + pacote de cursores (**Windows 11 Cursors Concept — Light**).

> Requer o mod `uxtheme-hook` ativo no **Windhawk** (já incluído em `../windhawk/`).

## Conteúdo

- `AYU - Dark (Night) mac NA.theme` + `AYU/` — visual style (`.msstyles`), `shellstyle.dll`, ícone e wallpaper.
- `cursors/windows-11-concept-light/` — pacote completo de cursores (`.cur` / `.ani`).
- `Custom.theme` — tema combinado apontando os cursores para `%USERPROFILE%\.config\cursors\windows-11-concept-light`.

## Restaurar em uma nova máquina (PowerShell como Administrador)

```powershell
# 1. Instalar o tema AYU no Windows
Copy-Item ".\windows-themes\AYU - Dark (Night) mac NA.theme" "C:\Windows\Resources\Themes\" -Force
Copy-Item ".\windows-themes\AYU" "C:\Windows\Resources\Themes\AYU" -Recurse -Force

# 2. Instalar os cursores em local permanente (fora da pasta Downloads)
New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\cursors\windows-11-concept-light" | Out-Null
Copy-Item ".\windows-themes\cursors\windows-11-concept-light\*" "$env:USERPROFILE\.config\cursors\windows-11-concept-light\" -Force

# 3. Copiar e aplicar o Custom.theme (com Windhawk + uxtheme-hook já ativos)
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Microsoft\Windows\Themes" | Out-Null
Copy-Item ".\windows-themes\Custom.theme" "$env:LOCALAPPDATA\Microsoft\Windows\Themes\Custom.theme" -Force
Start-Process "$env:LOCALAPPDATA\Microsoft\Windows\Themes\Custom.theme"
```
