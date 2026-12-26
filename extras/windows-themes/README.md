# Windows Themes & Cursors (Hyprland Style + Palette Sync)

Tema nativo do Windows 11 alinhado ao padrão **Hyprland / Linux ricing** e sincronizado automaticamente com `palette.yaml` (`Alt+Shift+T` / `scripts/switch_palette.ps1` / `chezmoi apply`):

- **Visual Styles base (buttonless — zero botões na titlebar) + recoloração programática por paleta:**
  - Dark (`appearance: dark`): **Niivu AYU — Dark (Night) NA** (`AYU - Dark (Night) NA.msstyles`)
  - Light (`appearance: light`, ex.: `paper-minimal`): **Niivu AYU — Light NA** (`AYU - Light NA.msstyles`)
  - **Recoloração automática (`scripts/msstyles_recolor.py`):** gera sob demanda um `.msstyles` tintado com `base.*` e `accent.*` da paleta ativa (`VARIANT/NORMAL` + PNGs `IMAGE` + pixels cromáticos de `STREAM/1374` preservando sombras/máscaras DWM) em `C:\ProgramData\chezmoi-theme-sync\msstyles\<slug>-<hash8>.msstyles` (com espelho de `Shell\NormalColor\shellstyle.dll`, cache hit instantâneo, trava obrigatória de ACL para `Window Manager\DWM-1` e fallback automático para o `AYU NA` base ou `-UseBaseVisualStyle`).
  - *(Os arquivos legados `AYU - Dark (Night) mac-gray NA.msstyles` e `mac NA.msstyles` permanecem preservados em `AYU/` para rollback simples.)*
- **Sincronização automática sem UAC (`apply-windows-theme.ps1`):**
  - Rampa real de 8 tons em `AccentPalette` + `DWM\AccentColor` + `AccentColorMenu` + `StartColorMenu` + `ColorizationColor`, propagada ao vivo via `uxtheme.dll #122` (`SetUserColorPreference`) e broadcasts `ImmersiveColorSet` / `WM_DWMCOLORIZATIONCOLORCHANGED`.
  - Alternância automática de `AppsUseLightTheme`, `SystemUsesLightTheme` e `EnableTransparency` conforme `appearance` (`dark | light`) e `surface_style` (`glass | solid`).
  - 31 cores Win32 em `HKCU:\Control Panel\Colors` + `SetSysColors` ao vivo + `Custom.theme` persistido sem abrir Configurações.
  - Troca silenciosa de `.msstyles` Dark ↔ Light via `uxtheme.dll #65` (`SetSystemVisualStyle`) somente quando o visual style ativo mudar.
  - Métricas Win32 enxutas (`BorderWidth=-12`, `PaddedBorderWidth=0`, `ScrollWidth/Height=-165`, `CaptionHeight=-270`, `SmCaptionHeight/MenuHeight=-255`).
  - Fonte GUI padrão Hyprland (**`Inter` v4.1**) instalada per-user sem UAC (`apply-inter-font.ps1`) + wallpaper nativo estático via `SPI_SETDESKWALLPAPER` + higiene da Lock Screen (`RotatingLockScreenOverlayEnabled=0`, `AutoSelectWidgetsOnLockScreen=0`) e sync de wallpaper da Lock Screen (`apply-lockscreen-theme.ps1`).
  - Cursor adaptativo **Bibata-Modern-Ice** (dark) ↔ **Bibata-Modern-Classic** (light) via `apply-bibata-cursor.ps1`.

> Os visual styles AYU exigem o mod `uxtheme-hook` ativo no **Windhawk** (incluído em `../windhawk/`). Depois de copiar a pasta `AYU/` uma única vez como Admin para `C:\Windows\Resources\Themes\`, todas as trocas de paleta rodam **100% sem Admin / sem UAC**.

## Conteúdo

- `windows-theme.json` — contrato gerado por `scripts/sync_palette.py` com toda a paleta resolvida para o Windows (pronto para a Fase 2 via `msstyles_active`).
- `Custom.theme` — arquivo `.theme` gerado por `scripts/sync_palette.py` com visual style ativo, cursores e 31 cores Win32.
- `apply-windows-theme.ps1` — aplicador nativo PowerShell/C# P/Invoke sem UAC (suporta `-DryRun`, `-ForceVisualStyle`, `-UseBaseVisualStyle`, `-SkipVisualStyle`, `-SkipCursor`, `-SkipMetrics`).
- `apply-bibata-cursor.ps1` — baixa (se necessário), registra e aplica **Bibata-Modern-Ice** ou **Bibata-Modern-Classic** (`v2.0.7`, `ful1e5/Bibata_Cursor`) com fast-path idempotente e reload imediato via `SPI_SETCURSORS`.
- `apply-inter-font.ps1` — baixa e instala **Inter v4.1** (7 faces estáticas TTF) em `%LOCALAPPDATA%\Microsoft\Windows\Fonts` sem UAC (legível por WinUI/AppContainer).
- `apply-lockscreen-theme.ps1` — sincroniza wallpaper da Lock Screen via `C:\ProgramData\chezmoi-theme-sync\lockscreen\` + `PersonalizationCSP` (zero-UAC após setup one-time) e opcionalmente `lock-screen-clock-styler` quando executado como Admin.
- `setup-phase3-admin.ps1` — setup one-time como Administrador que instala **Nilesoft Shell** (concede ACL zero-UAC em `theme.nss`), provisiona a pasta/ACL da Lock Screen e ajusta `lock-screen-clock-styler` preservando a blindagem `LockApp.exe`.
- `AYU/` — visual styles buttonless (`AYU - Dark (Night) NA.msstyles`, `AYU - Light NA.msstyles`), variantes de rollback (`mac-gray NA`, `mac NA`), `shellstyle.dll`, ícones Dark/Light e wallpaper.
- `cursors/windows-11-concept-light/` — pacote legado mantido como fallback offline.

## Aplicar manualmente ou alternar tamanho do cursor (sem Administrador)

```powershell
# Reaplicar o tema completo do Windows a partir da paleta ativa
& ".\extras\windows-themes\apply-windows-theme.ps1" -ForceVisualStyle

# Alternar tamanho/sabor do cursor Bibata manualmente
& ".\extras\windows-themes\apply-bibata-cursor.ps1" -Theme Bibata-Modern-Ice -Variant Regular
& ".\extras\windows-themes\apply-bibata-cursor.ps1" -Theme Bibata-Modern-Classic -Variant Large -Force
```

## Instalar os visual styles em uma máquina nova (1 vez como Administrador)

```powershell
# 1. Instalar os visual styles AYU NA (Dark + Light) no Windows
Copy-Item ".\extras\windows-themes\AYU - Dark (Night) NA.theme", ".\extras\windows-themes\AYU - Light NA.theme" "C:\Windows\Resources\Themes\" -Force
New-Item -ItemType Directory -Force "C:\Windows\Resources\Themes\AYU" | Out-Null
Copy-Item ".\extras\windows-themes\AYU\*" "C:\Windows\Resources\Themes\AYU\" -Recurse -Force

# 2. Criar cache ProgramData com ACL de leitura para DWM-1 (S-1-1-0 + App Packages) e escrita sem UAC para seu usuário
$dir = "C:\ProgramData\chezmoi-theme-sync\msstyles"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
icacls $dir /grant "${env:USERNAME}:(OI)(CI)M" /grant "*S-1-1-0:(OI)(CI)RX" /grant "*S-1-15-2-1:(OI)(CI)RX" /grant "*S-1-15-2-2:(OI)(CI)RX"

# 3. Em PowerShell normal (sem Admin, com Windhawk + uxtheme-hook já ativos):
& ".\extras\windows-themes\apply-windows-theme.ps1" -ForceVisualStyle
```
