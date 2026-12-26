# Windows Theme Hyprland Style & Palette Sync (Fase 1) — Design

**Data:** 2026-12-25
**Tamanho:** Projeto enxuto (2 novos targets no `sync_palette.py`, 1 aplicador nativo PowerShell/C# sem UAC, extensão do script de cursor Bibata, versionamento dos `.msstyles` buttonless, integração com `chezmoi` / `switch_palette.ps1` / `bootstrap.ps1` e testes `pytest`).

---

## 1. Intenção e Por Quê

Hoje, toda a camada de aplicativos do setup (GlazeWM, YASB, tacky-borders, WezTerm, Neovim, IDEs, Zen Browser, Discord, Flow Launcher, CopyQ, TUIs e Wallpaper Engine) segue o padrão visual **Hyprland / Linux ricing** e reage automaticamente às trocas de paleta (`Alt+Shift+T` / `palette.yaml`).

A camada nativa do **tema do Windows** (`.msstyles`, `.theme`, `AccentPalette`, modo Dark/Light, transparência do sistema, cores Win32, métricas de janela e cursor) ainda está congelada:
- Usa `AYU - Dark (Night) mac-gray NA.msstyles` (estética macOS com bolinhas, fixo no escuro).
- Mantém `AccentColor` / `AccentPalette` travados em cinza neutro (`#484a4c`), bloqueando a propagação da cor de acento em controles WinUI/UWP, Explorer moderno, Settings, Notification Center e componentes que leem o accent do sistema.
- Mantém `AppsUseLightTheme = 0`, `SystemUsesLightTheme = 0`, `EnableTransparency = 1` e cursor claro mesmo em presets claros/sólidos como `paper-minimal`.
- Mantém métricas Win32 padrão (`PaddedBorderWidth = -60`, `ScrollWidth/Height = -252`).

O objetivo da **Fase 1** é alinhar o tema nativo do Windows ao padrão **Hyprland / Linux ricing** e integrá-lo como cidadão de primeira classe ao SSOT (`palette.yaml`), sem exigir UAC no dia a dia e deixando a arquitetura pronta para a **Fase 2** (recoloração programática de `.msstyles` por paleta).

---

## 2. Objetivos, Não-Objetivos e Anti-Objetivos

### Objetivos
- **Visual style estilo Hyprland (buttonless):** migrar o tema base do Windows para `AYU - Dark (Night) NA.msstyles` (escuro) e `AYU - Light NA.msstyles` (claro) — janelas arredondadas **sem botões de título** (combinando com GlazeWM keyboard-first e `hide-titlebar-elements` já ativo), versionados em `extras/windows-themes/AYU/`.
- **Accent color dinâmico real (sem UAC e sem restrição do Settings):** derivar a rampa de 8 tons em `AccentPalette` + `DWM\AccentColor` + `AccentColorMenu` + `StartColorMenu` + `ColorizationColor` a partir de `accent.rose` e aplicar ao vivo via `SetUserColorPreference` (`uxtheme.dll #122`) + broadcast `WM_SETTINGCHANGE ("ImmersiveColorSet")` / `WM_DWMCOLORIZATIONCOLORCHANGED`.
- **Dark/Light e Glass/Solid automáticos:** sincronizar `AppsUseLightTheme`, `SystemUsesLightTheme` e `EnableTransparency` a partir de `appearance` (`dark | light`) e `surface_style` (`glass | solid`) da paleta ativa.
- **Troca silenciosa de `.msstyles`:** alternar Dark ↔ Light via `SetSystemVisualStyle` (`uxtheme.dll #65`) **sem abrir o app Configurações**, disparando somente quando o caminho ativo do `.msstyles` mudar (zero flicker ao trocar entre duas paletas escuras).
- **Cores Win32 + `Custom.theme` sincronizados:** gerar as 31 cores de `[Control Panel\Colors]` e o arquivo `extras/windows-themes/Custom.theme` via `sync_palette.py` e aplicar ao vivo com `SetSysColors`.
- **Cursor adaptativo por `appearance`:** alternar automaticamente entre **Bibata-Modern-Ice** (claro, para presets `dark`) e **Bibata-Modern-Classic** (escuro com borda branca, para presets `light` como `paper-minimal`), sem UAC.
- **Métricas Win32 enxutas (`HKCU`):** aplicar `PaddedBorderWidth = 0` e scrollbars mais finas (`ScrollWidth = -180`, `ScrollHeight = -180`, ~12px).
- **Arquitetura pronta para a Fase 2:** o contrato intermediário (`windows-theme.json`) carrega `msstyles_active` resolvido pelo `sync_palette.py`; na Fase 2, bastará apontá-lo para um `.msstyles` gerado/recolorido por paleta sem alterar o aplicador.

### Não-Objetivos (Fase 1)
- Não modificar nem reconfigurar mods do Windhawk (`HKLM\SOFTWARE\Windhawk\Engine\Mods`).
- Não gerar/recolorir `.msstyles` binários por paleta ainda (isso é explicitamente a **Fase 2**).
- Não substituir a fonte global `Segoe UI` via `HKLM\...\FontSubstitutes` (exige Admin, logoff e pode quebrar glifos WinUI).
- Não instalar processos residentes adicionais de terceiros (ex.: `AccentColorizer`).

### Anti-Objetivos
- Nunca abrir a janela de Configurações do Windows (`Start-Process *.theme`) durante uma troca de paleta.
- Nunca solicitar prompt UAC durante `Alt+Shift+T` (`switch_palette.ps1`) ou `chezmoi apply`.
- Nunca ativar `DWM\ColorPrevalence = 1` (chapar cor sólida nas titlebars), evitando conflito visual com `tacky-borders` e `translucent-windows`.
- Nunca quebrar ou abortar o `switch_palette.ps1` se um `.msstyles` ainda não tiver sido instalado em `C:\Windows\Resources\Themes\` em uma máquina nova (deve logar `WARN` e aplicar o restante normalmente).
- Nunca reiniciar `explorer.exe` automaticamente no switch de paleta (evita matar janelas abertas e piscar o shell).

---

## 3. Restrições e Invariantes Técnicos

1. **SSOT (`palette.yaml`):** toda cor de tema Windows nasce em `scripts/palette_targets.py` a partir da paleta resolvida por `palette_lib.py`. Nenhum hex manual nos arquivos gerados.
2. **Formatos de byte verificados no Windows 11 25H2 (`10.0.26200`):**
   - `HKCU\...\Explorer\Accent\AccentPalette` (`REG_BINARY`, 32 bytes): **8 slots × `[R, G, B, 0x00]`** (ordem RGB, *não* BGR):
     - Slot 0: `AccentLight3` (mais claro)
     - Slot 1: `AccentLight2` (claro — muito usado por controles WinUI no modo escuro)
     - Slot 2: `AccentLight1`
     - Slot 3: `Accent` base (`accent.rose`)
     - Slot 4: `AccentDark1` (usado em `StartColorMenu`)
     - Slot 5: `AccentDark2`
     - Slot 6: `AccentDark3` (mais escuro)
     - Slot 7: cor auxiliar (derivada de `accent.pine`)
   - `HKCU\...\DWM\AccentColor`, `Explorer\Accent\AccentColorMenu`, `Explorer\Accent\StartColorMenu` (`REG_DWORD`): **ABGR (`0xFFBBGGRR`)**.
   - `HKCU\...\DWM\ColorizationColor`, `DWM\ColorizationAfterglow` e `[VisualStyles] ColorizationColor` no `.theme`: **ARGB (`0xC4RRGGBB`)**.
3. **Execução única sem duplicidade *(decisão de arquitetura)*:**
   - Em `chezmoi apply` avulso, `run_onchange_after_sync-extra-themes.ps1.tmpl` executa `apply-windows-theme.ps1` quando qualquer hash do componente `wintheme` muda.
   - Durante `switch_palette.ps1`, o próprio orquestrador assume a execução de `apply-windows-theme.ps1` como passo explícito (Step 8b), suprimindo o hook durante seu `chezmoi apply` interno via variáveis de ambiente (`DOTFILES_SKIP_WINTHEME=1` + `DOTFILES_WINTHEME_MANAGED=1`). Assim não há execução duplicada, e re-aplicar o mesmo preset (ex.: `-Force` ou retry após `-SkipWindowsTheme`) funciona sempre.
4. **Compatibilidade com o ecossistema existente:**
   - Manter `extras/windows-themes/AYU/AYU - Dark (Night) mac-gray NA.msstyles` e `AYU - Dark (Night) mac NA.msstyles` no repositório para rollback simples.
   - Copiar e versionar `AYU - Dark (Night) NA.msstyles` e `AYU - Light NA.msstyles` (já presentes em `C:\Windows\Resources\Themes\AYU\`) dentro de `extras/windows-themes/AYU/`.
   - Manter `apply-bibata-cursor.ps1` retrocompatível quando chamado sem argumentos (padrão `Bibata-Modern-Ice`, `Regular`).
5. **Validação obrigatória:** `python scripts/sync_palette.py --check`, `pytest scripts/` e `chezmoi apply -v`.

---

## 4. Abordagens Consideradas

1. **Abordagem 1 — Motor Nativo de Tema Windows (`HKCU` + `.theme` + troca silenciosa Dark/Light) *(escolhida para Fase 1)*:**
   - Gera `windows-theme.json` + `Custom.theme` a partir de `palette.yaml` e aplica via PowerShell/C# P/Invoke sem UAC (`AccentPalette` 8-stops, `SetUserColorPreference`, `AppsUseLightTheme`/`SystemUsesLightTheme`, `EnableTransparency`, `SetSysColors`, `SetSystemVisualStyle` Dark ↔ Light usando `AYU NA` buttonless, cursor Bibata Ice ↔ Classic e `WindowMetrics` enxutos).
   - *Trade-off:* Instantâneo (~150ms), zero processo residente novo, resiliente a updates do Windows 11 25H2 e 100% versionável no `chezmoi`. Limitação: superfícies internas Win32 do `.msstyles` ficam em dark neutro / light neutro até a Fase 2.
2. **Abordagem 2 — Motor Nativo + Recoloração Programática de `.msstyles` por Paleta *(reservada para Fase 2)*:**
   - Estende a Abordagem 1 gerando um `.msstyles` com `base.background`/`surface`/`overlay`/`text`/`accent.rose` recoloridos dentro de `VARIANT/NORMAL` e PNG atlases.
   - *Trade-off:* Fidelidade total de superfícies Win32 (nível GTK/Hyprland), mas exige manipulação binária não-documentada de PE/`VARIANT` com maior risco de artefatos de contraste; só faz sentido construir sobre uma Fase 1 já validada.
3. **Abordagem 3 — Motor Nativo + `AccentColorizer` in-memory *(descartada)*:**
   - Adiciona utilitário residente de terceiros (`krlvm/AccentColorizer`) para recolorir controles Win32/glyphs do Explorer em memória.
   - *Trade-off:* Mais um processo em background sensível a builds `26200+` e recoloriza apenas o accent (não os fundos da paleta).

---

## 5. Decisões de Implementação

### 5.1 Visual Styles Base (Hyprland / Buttonless)
- **Dark (`appearance: dark`):** `%SystemRoot%\Resources\Themes\AYU\AYU - Dark (Night) NA.msstyles`
- **Light (`appearance: light`):** `%SystemRoot%\Resources\Themes\AYU\AYU - Light NA.msstyles`
- **Motivo:** Ambos têm cantos arredondados coerentes com YASB (`10px`) e `tacky-borders`, zero botões de janela na barra de título (paridade com fluxo keyboard-first estilo Hyprland), cabeçalho claro real no modo Light (compatível com `paper-minimal`, diferentemente do `DRK 25 Light` que mantém barra superior preta) e já estão instalados na máquina.
- **Versionamento:** copiar `AYU - Dark (Night) NA.msstyles`, `AYU - Light NA.msstyles`, `AYU - Dark (Night) NA.theme` e `AYU - Light NA.theme` + `Icons\AYU - Light.ico` para `extras/windows-themes/AYU/` (e atualizar instruções em `extras/windows-themes/README.md` e `bootstrap.ps1`).

### 5.2 Novos Targets no `scripts/palette_targets.py`

#### A. `extras/windows-themes/windows-theme.json` (`create=True`)
Gerado por `render_windows_theme_json(_text, p)` com schema explícito e determinístico:
```json
{
  "schema_version": 1,
  "palette_name": "Everforest Dark",
  "appearance": "dark",
  "surface_style": "glass",
  "system_uses_light_theme": 0,
  "apps_use_light_theme": 0,
  "enable_transparency": 1,
  "color_prevalence": 0,
  "msstyles_dark": "%SystemRoot%\\Resources\\Themes\\AYU\\AYU - Dark (Night) NA.msstyles",
  "msstyles_light": "%SystemRoot%\\Resources\\Themes\\AYU\\AYU - Light NA.msstyles",
  "msstyles_active": "%SystemRoot%\\Resources\\Themes\\AYU\\AYU - Dark (Night) NA.msstyles",
  "cursor_theme": "Bibata-Modern-Ice",
  "cursor_variant": "Regular",
  "accent": {
    "hex": "#83c092",
    "dwm_accent_abgr": 4287807619,
    "dwm_colorization_argb": 3296968850,
    "accent_color_menu_abgr": 4287807619,
    "start_color_menu_abgr": 4285505644,
    "palette_hex": ["#...", "#...", "#...", "#83c092", "#...", "#...", "#...", "#a7c080"],
    "palette_bytes": [0, "... 32 ints ..."]
  },
  "win32_colors": {
    "Background": "39 46 51",
    "Window": "39 46 51",
    "WindowText": "211 198 170",
    "Menu": "46 56 60",
    "MenuText": "211 198 170",
    "MenuBar": "46 56 60",
    "Hilight": "131 192 146",
    "HilightText": "39 46 51",
    "MenuHilight": "55 65 69",
    "HotTrackingColor": "131 192 146",
    "ButtonFace": "46 56 60",
    "ButtonText": "211 198 170",
    "ButtonShadow": "55 65 69",
    "ButtonDkShadow": "39 46 51",
    "ButtonLight": "55 65 69",
    "ButtonHilight": "73 81 86",
    "ButtonAlternateFace": "46 56 60",
    "ActiveTitle": "46 56 60",
    "InactiveTitle": "39 46 51",
    "GradientActiveTitle": "46 56 60",
    "GradientInactiveTitle": "39 46 51",
    "TitleText": "211 198 170",
    "InactiveTitleText": "133 146 137",
    "ActiveBorder": "131 192 146",
    "InactiveBorder": "73 81 86",
    "WindowFrame": "73 81 86",
    "Scrollbar": "46 56 60",
    "AppWorkspace": "39 46 51",
    "GrayText": "133 146 137",
    "InfoWindow": "46 56 60",
    "InfoText": "211 198 170"
  },
  "window_metrics": {
    "PaddedBorderWidth": "0",
    "ScrollWidth": "-180",
    "ScrollHeight": "-180"
  }
}
```
- **Derivação da rampa `AccentPalette` (8 slots):**
  - Slots 0..2 (`Light3`, `Light2`, `Light1`): `shift_lightness(accent.rose, +0.28 / +0.18 / +0.09)` (garantindo visibilidade em modo escuro mesmo para cores escuras como `#262626` do `paper-minimal`, onde a rampa clara sobe de fato).
  - Slot 3 (`Accent`): `accent.rose` exato.
  - Slots 4..6 (`Dark1`, `Dark2`, `Dark3`): `shift_lightness(accent.rose, -0.09 / -0.18 / -0.28)` (com piso seguro para não colapsar tudo em preto quando `accent.rose` já é escuro).
  - Slot 7: `accent.pine`.
- **Contraste de `HilightText`:** escolhido automaticamente entre `base.background` e `base.text` (ou `#ffffff`/`#181818`) por luminância relativa de `accent.rose` para garantir legibilidade em listas selecionadas em todos os 9 presets.

#### B. `extras/windows-themes/Custom.theme`
Gerado por `render_windows_custom_theme(_text, p)` com:
- `[VisualStyles]` apontando para `msstyles_active`, `SystemMode=Dark|Light`, `AppMode=Dark|Light`, `ColorizationColor=0xC4RRGGBB`, `AutoColorization=0`.
- `[Control Panel\Cursors]` apontando para `Bibata-Modern-Ice` (dark) ou `Bibata-Modern-Classic` (light).
- `[Control Panel\Colors]` com as 31 chaves geradas de `win32_colors`.
- Ícone de computador (`AYU - Dark.ico` ou `AYU - Light.ico`).

### 5.3 Aplicador Nativo (`extras/windows-themes/apply-windows-theme.ps1`)
Script PowerShell 5.1+ puro com P/Invoke C# embutido (`Add-Type`), zero UAC, suportando `-ConfigPath`, `-ThemePath`, `-DryRun`, `-ForceVisualStyle`, `-SkipVisualStyle`, `-SkipCursor`, `-SkipMetrics`:

1. **Personalize & DWM & Explorer\Accent (`HKCU`):**
   - Atualiza `AppsUseLightTheme`, `SystemUsesLightTheme`, `EnableTransparency`, `ColorPrevalence=0`.
   - Atualiza `DWM\AccentColor`, `DWM\ColorizationColor`, `DWM\ColorizationAfterglow`, `DWM\ColorPrevalence=0`.
   - Atualiza `Explorer\Accent\AccentPalette` (`Binary`, 32 bytes), `AccentColorMenu`, `StartColorMenu`.
2. **Propagação ao vivo:**
   - Chama `uxtheme.dll` ordinal `#122` (`SetUserColorPreference`) dentro de `try/catch` (falha não-fatal caso a assinatura mude em build futura).
   - Dispara `SendMessageTimeout(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "ImmersiveColorSet", SMTO_ABORTIFHUNG, 2000)` e `SendMessageTimeout(HWND_BROADCAST, WM_DWMCOLORIZATIONCOLORCHANGED, colorizationArgb, 1, SMTO_ABORTIFHUNG, 2000)`.
3. **Cores Win32 (`Control Panel\Colors` + `SetSysColors`):**
   - Grava as 31 chaves em `HKCU:\Control Panel\Colors`.
   - Chama `user32.dll::SetSysColors` com o mapeamento dos índices `COLOR_*` (ex.: `COLOR_HIGHLIGHT`, `COLOR_HIGHLIGHTTEXT`, `COLOR_WINDOW`, `COLOR_WINDOWTEXT`, `COLOR_MENU`, `COLOR_MENUTEXT`, `COLOR_BTNFACE`, `COLOR_BTNTEXT`, `COLOR_HOTLIGHT`, `COLOR_GRAYTEXT`, etc.) para refletir imediatamente em janelas Win32 abertas.
4. **Troca silenciosa de `.msstyles` (`SetSystemVisualStyle`):**
   - Expande variáveis de ambiente (`%SystemRoot%`) em `msstyles_active`.
   - Compara (case-insensitive, normalizado) com `(Get-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager).DllName`.
   - Só invoca `uxtheme.dll` ordinal `#65` (`SetSystemVisualStyle(path, "NormalColor", "NormalSize", 65)`) se o caminho diferir (ou se `-ForceVisualStyle` for passado) **e** o arquivo existir em disco. Se não existir em disco, registra `Write-Warning` sem interromper o resto.
5. **Persistência de `Custom.theme`:**
   - Copia `extras/windows-themes/Custom.theme` para `%LOCALAPPDATA%\Microsoft\Windows\Themes\Custom.theme` (sem nunca executar `Start-Process`).
6. **Cursor adaptativo (`apply-bibata-cursor.ps1`):**
   - Estende `apply-bibata-cursor.ps1` com parâmetro `-Theme` (`Bibata-Modern-Ice` | `Bibata-Modern-Classic`, padrão `Bibata-Modern-Ice`) e suporte a pular reaplicação se o esquema ativo em `HKCU:\Control Panel\Cursors` (`(default)`) já for `"$Theme $Variant"` e o arquivo `Pointer.cur` existir (a menos que `-Force` seja passado).
   - Baixa automaticamente `Bibata-Modern-Classic-Windows.zip` (`ful1e5/Bibata_Cursor` `v2.0.7`) na primeira vez que uma paleta clara for ativada, em `%USERPROFILE%\.local\share\cursors\Bibata-Modern-Classic`.
7. **Métricas Win32 (`WindowMetrics`):**
   - Escreve `PaddedBorderWidth`, `ScrollWidth`, `ScrollHeight` em `HKCU:\Control Panel\Desktop\WindowMetrics` de forma idempotente (só grava se diferente do valor atual).

### 5.4 Integração com `chezmoi` e `switch_palette.ps1` *(decisão de arquitetura)*
- **`home/run_onchange_after_sync-extra-themes.ps1.tmpl`:**
  - Substitui o passo 16 (`cursor`) por um passo unificado `wintheme` rastreando os hashes de `windows-theme.json`, `Custom.theme`, `apply-windows-theme.ps1` e `apply-bibata-cursor.ps1` (evitando rodar o cursor duas vezes).
  - Quando `$env:DOTFILES_SKIP_WINTHEME -eq "1"`:
    - Não executa `apply-windows-theme.ps1`.
    - Se `$env:DOTFILES_WINTHEME_MANAGED -eq "1"` (sinalizando que `switch_palette.ps1` executará o aplicador diretamente no Step 8b), atualiza `$state["wintheme"] = $hashes["wintheme"]` para evitar reaplicação redundante em um `chezmoi apply` posterior não relacionado.
    - Caso contrário (ex.: `-SkipWindowsTheme` explícito), mantém `$state["wintheme"]` intacto.
- **`scripts/switch_palette.ps1`:**
  - Adiciona switch `-SkipWindowsTheme`.
  - Sempre envolve o `chezmoi apply` (Step 4) em `try/finally` definindo `$env:DOTFILES_SKIP_WINTHEME = "1"` (e `$env:DOTFILES_WINTHEME_MANAGED = "1"` quando `-SkipWindowsTheme` **não** estiver ativo), restaurando o ambiente ao sair.
  - Adiciona passo explícito **Step 8b** (antes do Wallpaper Engine), executado quando `-SkipWindowsTheme` não for passado:
    - Em `-DryRun`: imprime `DRY-RUN WINTHEME: apply-windows-theme.ps1`.
    - Em execução normal: invoca `extras\windows-themes\apply-windows-theme.ps1` diretamente (falha tratada como `WARN:` não-fatal, seguindo o padrão de `tacky-borders` / `Flow.Launcher`).
  - Isso garante que re-aplicar o mesmo preset, usar `-Force` ou recuperar de um `-SkipWindowsTheme` anterior sempre aplique o tema do Windows de forma determinística.
- **`bootstrap.ps1` & `extras/windows-themes/README.md`:**
  - Atualiza as instruções de restore manual (Admin) para copiar a pasta `extras/windows-themes/AYU` completa (incluindo `AYU - Dark (Night) NA.msstyles` e `AYU - Light NA.msstyles`) e executar `apply-windows-theme.ps1` em vez de `Start-Process Custom.theme`.

---

## 6. O Que Fica Para a Implementação (e Validação Prática)

- Validar empiricamente na máquina atual (`Windows 11 25H2 build 26200` + Windhawk `uxtheme-hook`) o comportamento real de:
  1. `SetUserColorPreference` (`uxtheme.dll #122`) + broadcast `ImmersiveColorSet` em Settings, Explorer e `taskbar-elastic-pill`.
  2. `SetSystemVisualStyle` (`uxtheme.dll #65`) na transição `everforest-dark` → `paper-minimal` → `everforest-dark` (verificar ausência de janela Settings e preservação do cursor/wallpaper).
  3. Interação entre `SetSysColors` e apps Win32 abertos sob `AYU NA` / `translucent-windows` (se algum índice `COLOR_*` causar artefato visual, ajustar a lista de índices aplicados ao vivo mantendo o restante no `.theme`).
- Criar suíte dedicada `scripts/test_windows_theme.py` (schema de `windows-theme.json`, byte order de `AccentPalette`/ABGR/ARGB, contraste de `HilightText`, geração de `Custom.theme` para presets dark e light, testes em `-DryRun` do `apply-windows-theme.ps1` e `-SkipWindowsTheme` no `switch_palette.ps1`).
- Atualizar `README.md` e a skill `windows-dotfiles-setup` ao concluir.
- **Próximo passo pós-Fase 1 (Fase 2):** spike de recoloração programática de `AYU - Dark (Night) NA.msstyles` / `AYU - Light NA.msstyles` alimentando diretamente o campo `msstyles_active` de `windows-theme.json`.
