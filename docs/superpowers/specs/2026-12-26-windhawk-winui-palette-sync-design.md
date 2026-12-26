# Windhawk WinUI 3 / XAML + DWM Tint + Icon Redirect Palette Sync (Bloco 1 / Fase 2B) — Design

**Data:** 2026-12-26
**Escopo:** Bloco 1 de 3 (seguido de Bloco 2: YASB Waybar + limpeza macOS/LiquidGlass; Bloco 3: auditoria Windhawk + `lock-screen-clock-styler` isolado).
**Tamanho:** Projeto (1 novo target JSON no `sync_palette.py`, mapeamento de `icon_theme` nos 9 presets, 1 script elevado one-time de ACL aditiva + backup, 1 aplicador PowerShell zero-UAC com modo canário/watchdog e rollback automático, integração em `switch_palette.ps1` / `run_onchange_after` / `bootstrap.ps1`, e suíte `pytest` hermética).

---

## 1. Intenção e Por Quê

As Fases 1 (`a2b5aba`) e 2A (`a0f4a23`) integraram a camada nativa Win32 do Windows (`.msstyles` recolorido em `%ProgramData%`, `AccentPalette` 8-stops, Dark/Light, `EnableTransparency`, 31 cores Win32, `WindowMetrics`, cursor Bibata) ao SSOT [palette.yaml](file:///C:/Users/forro/.local/share/chezmoi/home/dot_config/colors/palette.yaml).

Porém, no Windows 11 25H2 (`10.0.26200`), o usuário quase não enxerga a troca de paleta no uso diário do OS porque a camada visível moderna (**File Explorer, Settings, Notification Center, Start Menu, Taskbar, acrílico global das janelas e ícones de pasta**) é desenhada por **WinUI 3 / XAML + Windhawk**, e hoje está congelada:

1. **`translucent-windows`** aplica `BackgroundEffects.AccentBlurBehind = "3A232323"` (cinza neutro fixo) por cima das janelas, mantém `RenderingMod.SysColors = 1` (sobrescrevendo `SetSysColors` com cores próprias), permanece translúcido mesmo em presets sólidos (`paper-minimal`), e ainda carrega regra órfã `RuledPrograms[0].target = "zebar.exe"` (legado removido).
2. **Os 5 stylers XAML** (`file-explorer-styler`, `settings-styler`, `notification-center-styler`, `start-menu-styler`, `taskbar-styler`) usam temas fixos de terceiros (`Translucent Explorer11`, `Translucent_Settings11`, `TranslucentShell`, `LiquidGlass`, `WindowGlass`) com `styleConstants`, `controlStyles` e `themeResourceVariables` vazios.
3. **`icon-resource-redirect`** está fixo em `Catppuccin Blue`, mantendo pastas azuis em todos os 9 presets (incluindo Gruvbox laranja, Everforest verde, Rosé Pine e Paper Minimal claro).

O objetivo do **Bloco 1 (Fase 2B)** é plugar esses **7 mods visuais do Windhawk** no SSOT (`palette.yaml`) usando a **Abordagem C (Híbrida)** — sobrescrevendo apenas constantes/recursos nativos sobre bases limpas (`TintedGlass` / `Translucent_Settings11`) + 2–4 `controlStyles` cirúrgicos de borda `1px` e `CornerRadius=10` alinhados à YASB/Hyprland — com **troca ao vivo sem UAC no `Alt+Shift+T`** e **protocolo rígido anti-crash** herdado do post-mortem da sessão anterior.

---

## 2. Objetivos, Não-Objetivos e Anti-Objetivos

### Objetivos
- **Gerar contrato declarativo `extras/windhawk/windhawk-theme.json`** via `scripts/sync_palette.py` contendo as configurações exatas para os 7 mods visuais:
  1. `translucent-windows`
  2. `windows-11-file-explorer-styler`
  3. `windows-11-settings-styler`
  4. `windows-11-notification-center-styler`
  5. `windows-11-start-menu-styler`
  6. `windows-11-taskbar-styler`
  7. `icon-resource-redirect`
- **Respeitar `appearance` (`dark | light`) e `surface_style` (`glass | solid`):**
  - Presets `glass` (8 presets escuros): superfícies translúcidas tintadas com `base.background` / `base.surface` + bordas sutis `1px` em `base.overlay` + `CornerRadius=10` coerente com YASB.
  - Presets `solid` (`paper-minimal`): fundo sólido branco/claro (`SolidColorBrush`, `BackgroundEffects.type = "none"`, `backgroundTranslucentEffect = "none"`, `RenderingMod.ThemeBackground = 0`, `theme = ""` em Settings e Start Menu) sem acrílico cinza residual.
- **Ícones sincronizados por paleta (`icon-resource-redirect`):** usa os packs nativos `niivu` embutidos no catálogo do mod; entra na troca ao vivo (`Alt+Shift+T`) **por último no lote**, deixando o diálogo nativo *"Resource Redirect - Windhawk"* (Sim/Não para limpar cache e reiniciar o Explorer) aparecer para decisão consciente do usuário.
- **Aplicação ao vivo sem UAC no dia a dia (`Alt+Shift+T`):** via permissão aditiva one-time (1x como Admin) **apenas** nas 7 subchaves alvo em `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` (e `\Settings`), acionando `Wh_ModSettingsChanged` via atualização do DWORD `SettingsChangeTime`.
- **Segurança máxima contra crash de shell/DWM:**
  - Ponto de Restauração novo + backup `.reg` + `userprofile.json` timestamped antes de qualquer teste nativo.
  - Validação estática contra o schema real de `C:\ProgramData\Windhawk\ModsSource\*.wh.cpp` + testes `pytest` herméticos antes de tocar no Registro.
  - Modo **canário (`-Canary` / `-Mod <nome>`) com watchdog automático**: aplica 1 mod por vez, verifica PID de `dwm.exe` e `explorer.exe` + Event Log (`Application Error` ID `1000` para `dwm.exe`, `explorer.exe`, `SystemSettings.exe`, `ShellExperienceHost.exe`, `StartMenuExperienceHost.exe`) e **faz rollback automático** a partir do snapshot `.reg` se qualquer anomalia for detectada.

### Não-Objetivos (Bloco 1)
- Não adicionar widgets na YASB nem desativar mods macOS/3D (`volu-macos-volume-hud`, `alt-tab-flip-3d`, `macos-minimize-animation`, `taskbar-dock-animation-plus`) nem alterar `UseCompactMode` no Explorer — tudo isso é o **Bloco 2**.
- Não tocar em `lock-screen-clock-styler` (`LockApp.exe` / tela de bloqueio) nem auditar os 29 mods ativos — isso é o **Bloco 3**.
- Não modificar `uxtheme-hook`, `LibraryFileName`, `Disabled`, `Include`, `Exclude` ou `ExcludeCustom` de nenhum mod no aplicador de tema.
- Não baixar/construir packs de ícones customizados fora do catálogo oficial do `icon-resource-redirect`.

### Anti-Objetivos (O que configura falha crítica mesmo se "funcionar")
- **Nunca** substituir ou remover ACLs existentes (`SYSTEM`, `Administrators`, `Users`, `Everyone`, `S-1-15-2-1`, `S-1-15-2-2`) ao conceder permissão ao usuário em `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>`.
- **Nunca** gravar caminhos de arquivo ou recursos de tema dentro de `%USERPROFILE%` / `%LOCALAPPDATA%` para processos isolados (`DWM-1` / AppContainer).
- **Nunca** reiniciar `explorer.exe` ou `dwm.exe` silenciosamente por conta própria durante `switch_palette.ps1` *(o único reinício possível do Explorer ocorre se o próprio usuário clicar "Sim" no popup interativo nativo do `icon-resource-redirect`)*.
- **Nunca** pedir UAC durante `Alt+Shift+T` ou `chezmoi apply`. Se a ACL one-time ainda não tiver sido aplicada (ex.: máquina nova), o script deve emitir `WARN:` e encerrar com exit `0` sem quebrar o restante da troca de paleta.
- **Nunca** deixar entradas antigas residuais de arrays indexados do Windhawk (`styleConstants[k]`, `controlStyles[k].*`, `themeResourceVariables[k]`) ao trocar de um preset com mais entradas para um com menos entradas (limpeza exata de índices sobressalentes).

---

## 3. Restrições, Invariantes Técnicos e Post-Mortem

Todos os detalhes abaixo foram verificados diretamente no código-fonte C++ instalado em `C:\ProgramData\Windhawk\ModsSource\*.wh.cpp`:

1. **Precedência de `styleConstants` (verificado em `LoadStyleConstants` / `ApplyStyleConstants`):**
   - Os 5 stylers XAML carregam primeiro as `themeStyleConstants` do tema embutido e depois `styleConstants[0..N]` do Registro, inserindo com `std::lower_bound` (comprimento decrescente, ordem reversa para nomes iguais) e parando no primeiro match em `ApplyStyleConstants`.
   - Portanto, `styleConstants[i]` gravados no Registro **sobrescrevem de forma limpa e oficial** qualquer constante do tema embutido (ex.: `CommonBgBrush`, `Base`, `Overlay`, `Radius`, `Accent`, `OutRadius`, `InRadius`).
2. **Formato de cor em `translucent-windows` (verificado em `GetColorSetting`):**
   - Exige string de **6 ou 8 caracteres hexadecimais SEM `#`** (`AARRGGBB`, ex.: `"CC1D2021"`). Passar `#` gera comprimento 9 → `Wh_Log("[ERROR] Invalid color length")` e retorna `FALSE` (`0x00000000`).
   - `RenderingMod.Syscolors` (case-insensitive no Registro: `RenderingMod.SysColors`) aciona `ColorizeSysColors()` quando `1` + `ThemeBackground = 1`, sobrescrevendo nossas cores Win32 da Fase 1. Deve ser mantido em **`0`**.
3. **Formato de cor em XAML (`WindhawkBlur`, `SolidColorBrush`, `themeResourceVariables`):**
   - Exige `#AARRGGBB` (com `#`, 8 dígitos hex após `#`, ex.: `#CC1D2021`, `#FFEBDBB2`).
   - Em `windows-11-file-explorer-styler`, `TintedGlass` usa `BackgroundTranslucentEffect::kAcrylic` quando `backgroundTranslucentEffect = ""`. Para `surface_style: solid`, definimos `backgroundTranslucentEffect = "none"` explicitamente para suprimir o acrílico subjacente.
4. **Hot-reload do Windhawk (`Wh_ModSettingsChanged`):**
   - Todos os 7 mods implementam `Wh_ModSettingsChanged` (verificado no `.wh.cpp`).
   - O engine do Windhawk monitora a chave de cada mod em `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` e dispara recarga quando o DWORD `SettingsChangeTime` (timestamp Unix em segundos, `uint32`) é incrementado após gravar os valores em `\Settings`.
   - **Nota operacional (`start-menu-styler`):** o usuário já tem `disableNewStartMenuLayout = "1"` (`REG_SZ`, **não** `REG_DWORD`, verificado no Registro e em `windows-11-start-menu-styler.wh.cpp`). O nome oficial da opção em `$options` é **`"TintedGlass"`** (o próprio mod seleciona `g_themeTintedGlass_variant_ClassicStartMenu` internamente quando `disableNewStartMenuLayout == "1"`). Em presets `solid` (`paper-minimal`), usamos `theme = ""` para evitar os 7 `WindhawkBlur` internos hardcoded desse tema.
   - **Nota operacional (`settings-styler`):** `g_themeTranslucent_Settings11` hardcoda `TintColor="#761E1E1E"` e `Foreground=#FFFFFF` em mais de 10 contêineres. Portanto, usamos **`theme = ""`** em todos os 9 presets + `themeResourceVariables` da paleta + apenas 3 `controlStyles` cirúrgicos (fundo tintado/sólido + `CornerRadius=10` nos cards).
5. **Escopo mínimo de escrita no Registro (Princípio do Menor Privilégio):**
   - A chave `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` contém metadados de execução (`LibraryFileName`, `Include`, `Exclude`). O script `apply-windhawk-theme.ps1` **só grava**:
     - Valores gerenciados dentro de `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>\Settings` (e limpa apenas índices sobressalentes de `styleConstants[*]`, `controlStyles[*].*` e `themeResourceVariables[*]`);
     - O DWORD `SettingsChangeTime` na chave `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>`.
   - A ACL aditiva one-time é aplicada **exclusivamente** nessas 7 chaves de mod de estilo (nunca na raiz `HKLM\SOFTWARE\Windhawk\Engine\Mods` nem em mods críticos como `uxtheme-hook` ou `lock-screen-clock-styler`), sempre via `RegistrySecurity.AddAccessRule(...)` preservando 100% das ACEs existentes.
6. **Segurança do `icon-resource-redirect`:**
   - O mod baixa e extrai automaticamente `https://ramensoftware.github.io/resource-redirect-themes/<relativeUrl>` na primeira ativação de cada pack e reutiliza o cache local nas trocas seguintes.
   - Se a máquina estiver offline na primeira troca para um pack novo, o mod registra o erro internamente sem crashar o Explorer. A string gravada em `iconTheme` deve corresponder **exatamente** a uma opção listada no `// ==WindhawkModSettings==` de `icon-resource-redirect.wh.cpp` (validado em teste unitário).

---

## 4. Abordagens Consideradas

1. **Abordagem A — Apenas `themeResourceVariables` + `translucent-windows` tint + `icon-resource-redirect`:**
   - Menor superfície XAML possível, mantendo 100% da geometria dos temas embutidos.
   - *Trade-off:* Não remove os temas macOS/vidro (`LiquidGlass` / `WindowGlass`) nem alinha raios (`10px`) e bordas `1px` estilo Hyprland/YASB.
2. **Abordagem B — Temas XAML 100% escritos do zero em `controlStyles` (`theme = ""`):**
   - Controle absoluto de cada elemento XAML de Explorer, Settings, Notification Center, Start e Taskbar.
   - *Trade-off:* Dezenas de seletores XAML frágeis a updates do Windows 11 25H2 (`26200+`) e alto risco de regressão/alerta XAML em `explorer.exe`.
3. **Abordagem C — Híbrida sobre bases `TintedGlass` (glass) / `theme = ""` (Settings e Start solid) + `controlStyles` cirúrgicos mínimos *(escolhida)*:**
   - Migra Explorer, Notification Center, Start Menu (`glass`) e Taskbar para a família embutida `TintedGlass` — já preparada pelos autores do Windhawk com constantes de cor (`$CommonBgBrush`, `$Base`, `$Overlay`, `$Radius`, `$Accent`) — e usa `theme = ""` no Settings (todos os presets) e no Start Menu (`solid`) para fugir dos `AcrylicBrush`/`WindhawkBlur` hardcoded em `#761E1E1E` / `#FFFFFF`.
   - Sobrescreve essas constantes + `themeResourceVariables` essenciais a partir de `palette.yaml` (com bifurcação limpa `glass` vs `solid` e `dark` vs `light`), e adiciona **apenas 1–5 `controlStyles` cirúrgicos por mod** para alinhar `CornerRadius=10` e bordas `1px` em `base.overlay` (padrão YASB/Hyprland).
   - *Trade-off:* Une fidelidade estética Hyprland + adaptação total às 9 paletas (incluindo `paper-minimal` claro sólido) com superfície XAML mínima e testável.

---

## 5. Decisões de Implementação

### 5.1 Novo campo opcional `visual.icon_theme` em `palette.yaml` + Mapeamento dos 9 presets

Cada preset em `home/dot_config/colors/palettes/*.yaml` define (ou cai no mapa padrão determinístico em `palette_targets.py`) sua string exata de `iconTheme` do catálogo `icon-resource-redirect`:

| Preset | `appearance` / `surface_style` | `iconTheme` (verificado em `icon-resource-redirect.wh.cpp`) |
| :--- | :--- | :--- |
| `gruvbox-dark` | `dark` / `glass` | `Gruvbox\|themes/icons/niivu/Gruvbox.zip` |
| `everforest-dark` | `dark` / `glass` | `Everforest\|themes/icons/niivu/everforest.zip` |
| `rose-pine-nebula` | `dark` / `glass` | `Rose Pine\|themes/icons/niivu/Rose%20Pine.zip` |
| `catppuccin-mocha` | `dark` / `glass` | `Catppuccin Lavender\|themes/icons/niivu/Catppuccin%20lavender.zip` |
| `nord` | `dark` / `glass` | `Nord Papirus\|themes/icons/niivu/Nord%20Papirus.zip` |
| `tokyo-night` | `dark` / `glass` | `Tokyo Night Papirus\|themes/icons/niivu/Tokyo%20Night%20Papirus.zip` |
| `kanagawa-wave` | `dark` / `glass` | `Catppuccin Blue\|themes/icons/niivu/Catppuccin%20blue.zip` |
| `coastal-meadow` | `dark` / `glass` | `Catppuccin Sky\|themes/icons/niivu/Catppuccin%20sky.zip` |
| `paper-minimal` | `light` / `solid` | `Blanked LightMode\|themes/icons/niivu/blanked%20light%20mode.zip` |

Fallback caso um preset futuro não defina `visual.icon_theme`: `Pure Light|themes/icons/niivu/Pure%20for%20light%20themes.zip` para `light`, `Pure Dark|themes/icons/niivu/Pure%20for%20dark%20or%20dark%20side%20panel%20themes.zip` para `dark`.

### 5.2 Novo Target no `scripts/palette_targets.py`: `extras/windhawk/windhawk-theme.json` (`create=True`)

Gerado por `render_windhawk_theme_json(_text, p)` com `schema_version: 1` e entradas explícitas para os 7 mods (cores derivadas de `base.background`, `base.surface`, `base.overlay`, `base.text`, `accent.rose`, respeitando `appearance` e `surface_style`):

1. **`translucent-windows`:**
   - `RenderingMod.ThemeBackground`: `1` (`glass`) / `0` (`solid`)
   - `RenderingMod.SysColors`: `0` *(sempre 0 — impede sobrescrever nossas cores Win32)*
   - `RenderingMod.AccentColorControls`: `1`
   - `BackgroundEffects.type`: `"acrylicblur"` (`glass`) / `"none"` (`solid`)
   - `BackgroundEffects.AccentBlurBehind` e `AccentBlurBehind` *(chave legada para compatibilidade)*: `"A8<BG_HEX>"` (8 chars hex uppercase sem `#`, ex.: `"A81D2021"` no Gruvbox; `"FF<BG_HEX>"` em `solid`)
   - `FlyoutsEffects`: `1` (`glass`) / `0` (`solid`)
   - `ImmersiveDarkTitle`: `1` (`dark`) / `0` (`light`)
   - `RuledPrograms[0].target`: `"yasb.exe"` *(substitui o órfão `"zebar.exe"` usando o schema exato do `translucent-windows` v1.8.2: `RuledPrograms[0].RenderingMod.ThemeBackground = 0`, `RuledPrograms[0].RenderingMod.AccentColorControls = 0`, `RuledPrograms[0].BackgroundEffects.type = "none"`, `RuledPrograms[0].BackgroundEffects.AccentBlurBehind = "00000000"`, além dos campos legados `RuledPrograms[0].type = "none"` / `ImmersiveDarkTitle = 0` / `ExtendFrame = 0`)*
2. **`windows-11-file-explorer-styler`:**
   - `theme`: `"TintedGlass"`
   - `backgroundTranslucentEffect`: `"acrylic"` (`glass`) / `"none"` (`solid`)
   - `backgroundTranslucentEffectRegion`: `"entireWindow"`
   - `styleConstants`:
     - `glass`: `CommonBgBrush=<WindhawkBlur BlurAmount="18" TintColor="#CC<BG>"/>`
     - `solid`: `CommonBgBrush=<SolidColorBrush Color="#FF<BG>"/>`
   - `controlStyles` *(cirúrgico Hyprland)*:
     - `FileExplorerExtensions.CommandBarControl_Wave1 > Grid, Grid#CommandBarControlRootGrid`: `BorderThickness=0,0,0,1`, `BorderBrush=#66<OVERLAY>`
     - `TabViewItem > Grid#LayoutRoot`: `CornerRadius=8`
   - `themeResourceVariables`:
     - `SolidBackgroundFillColorBase@Dark=#FF<BG>`, `SolidBackgroundFillColorBase@Light=#FF<BG>`
     - `LayerFillColorDefault@Dark=#B8<SURFACE>`, `LayerFillColorDefault@Light=#FF<SURFACE>`
     - `CardStrokeColorDefault@Dark=#88<OVERLAY>`, `CardStrokeColorDefault@Light=#88<OVERLAY>`
3. **`windows-11-settings-styler`:**
   - `theme`: `""` *(evita `#761E1E1E` e ícones `#FFFFFF` hardcoded do `Translucent_Settings11`; respeita nativamente `AppsUseLightTheme` e `EnableTransparency`)*
   - `styleConstants`: `[]`
   - `controlStyles` *(3 regras cirúrgicas Hyprland)*:
     - `SystemSettings.View.RootPage > Grid#RootPageGrid`: `Background:=<WindhawkBlur BlurAmount="18" TintColor="#CC<BG>"/>` (`glass`) ou `Background:=<SolidColorBrush Color="#FF<BG>"/>` (`solid`)
     - `SystemSettings.View.SettingsExpander > Grid > SystemSettings.View.ExpanderToggleButton#ContainerButton > ContentPresenter#ContentPresenter`: `CornerRadius=10`, `BorderBrush=#88<OVERLAY>`, `BorderThickness=1`
     - `SystemSettings.View.SpacingStackPanel > ContentPresenter > SystemSettings.View.EntityItem > Grid`: `CornerRadius=10`, `BorderBrush=#88<OVERLAY>`, `BorderThickness=1`
   - `themeResourceVariables`:
     - `SolidBackgroundFillColorBase@Dark=#FF<BG>`, `SolidBackgroundFillColorBase@Light=#FF<BG>`
     - `SolidBackgroundFillColorSecondary@Dark=#FF<SURFACE>`, `SolidBackgroundFillColorSecondary@Light=#FF<SURFACE>`
     - `LayerFillColorDefault@Dark=#B8<SURFACE>`, `LayerFillColorDefault@Light=#FF<SURFACE>`
     - `CardBackgroundFillColorDefault@Dark=#A8<SURFACE>`, `CardBackgroundFillColorDefault@Light=#FF<SURFACE>`
     - `CardStrokeColorDefault@Dark=#88<OVERLAY>`, `CardStrokeColorDefault@Light=#88<OVERLAY>`
     - `ApplicationPageBackgroundThemeBrush@Dark=#00000000` (`glass`) / `#FF<BG>` (`solid`), `ApplicationPageBackgroundThemeBrush@Light=#FF<BG>`
4. **`windows-11-notification-center-styler`:**
   - `theme`: `"TintedGlass"`
   - `styleConstants`:
     - `Base`: `<WindhawkBlur BlurAmount="18" TintColor="#CC<BG>"/>` (`glass`) ou `<SolidColorBrush Color="#FF<BG>"/>` (`solid`)
     - `Overlay`: `<WindhawkBlur BlurAmount="18" TintColor="#D9<SURFACE>"/>` (`glass`) ou `<SolidColorBrush Color="#FF<SURFACE>"/>` (`solid`)
     - `Radius=10`
     - `Accent=<SolidColorBrush Color="#FF<ROSE>" Opacity="1"/>`
   - `controlStyles` *(cirúrgico Hyprland — borda `1px` estilo YASB)*:
     - `Grid#NotificationCenterGrid`: `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
     - `Grid#CalendarCenterGrid`: `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
     - `Grid#ControlCenterRegion`: `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
     - `Grid#MediaTransportControlsRegion`: `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
     - `Border#ToastBackgroundBorder, Border#ToastBackgroundBorder2`: `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
5. **`windows-11-start-menu-styler`:**
   - `theme`: `"TintedGlass"` (`glass`) / `""` (`solid`, evitando os 7 `WindhawkBlur` internos hardcoded)
   - `disableNewStartMenuLayout`: `"1"` *(`REG_SZ`, preserva layout clássico atual)*
   - `styleConstants`:
     - `glass`: `CommonBgBrush=<WindhawkBlur BlurAmount="18" TintColor="#CC<BG>"/>`
     - `solid`: `[]`
   - `controlStyles` *(cirúrgico Hyprland)*:
     - `Border#AcrylicBorder`: `CornerRadius=10`, `BorderThickness=1`, `BorderBrush=#88<OVERLAY>` *(e em `solid`: `Background:=<SolidColorBrush Color="#FF<BG>"/>`)*
   - `themeResourceVariables` *(em `solid`)*: `SolidBackgroundFillColorBase@Light=#FF<BG>`, `LayerFillColorDefault@Light=#FF<SURFACE>`, `CardStrokeColorDefault@Light=#88<OVERLAY>`
6. **`windows-11-taskbar-styler`:**
   - `theme`: `"TintedGlass"`
   - `styleConstants`:
     - `CommonBgBrush`: `<WindhawkBlur BlurAmount="18" TintColor="#CC<BG>"/>` (`glass`) ou `<SolidColorBrush Color="#FF<BG>"/>` (`solid`)
   - `controlStyles` *(cirúrgico Hyprland)*:
     - `Rectangle#BackgroundStroke`: `Fill=#88<OVERLAY>`
     - `MenuFlyoutPresenter > Border`: `CornerRadius=10`, `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
     - `Border#OverflowFlyoutBackgroundBorder`: `CornerRadius=10`, `BorderThickness=1`, `BorderBrush=#88<OVERLAY>`
7. **`icon-resource-redirect`:**
   - `iconTheme`: string exata da tabela 5.1.

### 5.3 Script One-Time Elevado (`extras/windhawk/setup-palette-sync-acl.ps1`)

Executado **uma única vez como Administrador** (antes do rollout canário e documentado em `bootstrap.ps1` / `extras/windhawk/README.md`):
1. Opcionalmente cria um **Ponto de Restauração do Windows** (`Checkpoint-Computer -Description "Pre-Windhawk-PaletteSync-Phase2B" -RestorePointType MODIFY_SETTINGS`, controlado por `-CreateRestorePoint`, padrão `$true` com aviso se o cooldown de 24h do Windows bloquear).
2. Exporta backup completo timestamped em `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups\<timestamp>\` (`mods-settings.reg` + `userprofile.json`).
3. Para cada um dos **7 mods permitidos** (whitelist fixa no script):
   - Abre `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` e `\Settings` com `RegistryRights.ChangePermissions`.
   - Verifica que as ACEs de sistema (`SYSTEM`, `Administrators`, `Users`, `Everyone`, `S-1-15-2-1`) estão presentes antes e depois.
   - Adiciona via `.AddAccessRule(...)` (estritamente aditivo, nunca substitui ACL) uma regra `Allow` com `SetValue, QueryValues, EnumerateSubKeys, CreateSubKey, Delete` para o SID do usuário atual (ou `-TargetUser`).
4. Suporta `-VerifyOnly` (modo somente leitura que checa se todas as 7 chaves estão graváveis e com ACEs de sistema intactas) e `-DryRun`.

### 5.4 Aplicador Zero-UAC + Watchdog Canário (`extras/windhawk/apply-windhawk-theme.ps1`)

Parâmetros: `-ConfigPath`, `-Mod <string[]>` (filtra 1 ou mais mods da whitelist), `-DryRun`, `-Canary`, `-WatchdogSeconds <int>` (padrão `3`), `-SnapshotDir`, `-Force`.

Fluxo de execução:
1. Carrega `extras/windhawk/windhawk-theme.json` e valida `schema_version == 1` e que todos os nomes de mod estão dentro da whitelist dos 7 mods.
2. **Guarda de segurança pré-escrita (por mod):**
   - Verifica se `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` existe e está ativo (`Disabled -ne 1`); se não instalado ou desativado, pula com log informativo (nunca habilita um mod desativado).
   - Testa permissão de escrita em `Mods\<mod>` e `Mods\<mod>\Settings` via abertura `OpenSubKey(..., $true)`. Se falhar (`UnauthorizedAccessException`), imprime `WARN: Windhawk ACL not configured for <mod> (run setup-palette-sync-acl.ps1 as Admin once)` e pula graciosamente sem erro fatal.
3. **Detecção de idempotência:**
   - Compara cada valor desejado com os valores atuais em `\Settings` (incluindo detecção de índices sobressalentes `styleConstants[k]`, `controlStyles[k].*`, `themeResourceVariables[k]`). Se nada mudou e `-Force` não foi passado, não grava nem incrementa `SettingsChangeTime` (evita reload desnecessário).
4. **Snapshot pré-alteração (sempre no modo `-Canary`, e salvo em `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-backups\last-before-apply\`):**
   - Serializa todos os valores existentes de `\Settings` + `SettingsChangeTime` em JSON estruturado antes de gravar, permitindo rollback cirúrgico sem UAC (pois o usuário já tem permissão exatamente nessas chaves!).
5. **Escrita atômica por mod + limpeza de índices antigos + trigger de reload:**
   - Grava cada valor escalar (`String` ou `DWord`) e cada array indexado (`styleConstants[0..n-1]`, `controlStyles[i].target`, `controlStyles[i].styles[j]`, `themeResourceVariables[0..m-1]`).
   - Remove qualquer valor residual `styleConstants[k]` / `controlStyles[k].*` / `themeResourceVariables[k]` acima dos novos limites.
   - Atualiza `SettingsChangeTime` (DWORD Unix epoch `+1` se igual ao atual) em `HKLM\SOFTWARE\Windhawk\Engine\Mods\<mod>` para disparar `Wh_ModSettingsChanged`.
6. **Ordem de aplicação & Watchdog automático (quando `-Canary` estiver ativo):**
   - Em execução em lote (todos os 7 mods), `icon-resource-redirect` é aplicado **sempre por último**, para que o diálogo modal *"Resource Redirect - Windhawk"* não bloqueie a atualização dos outros 6 mods.
   - Antes de aplicar, registra PIDs de `dwm.exe` e `explorer.exe` + timestamp UTC `t0`.
   - Após aplicar o mod, aguarda `WatchdogSeconds` e checa:
     - `dwm.exe` PID inalterado;
     - `explorer.exe` PIDs inalterados *(exceto quando o alvo é exclusivamente `icon-resource-redirect`, onde o usuário pode ter clicado "Sim" para reiniciar o Explorer intencionalmente)*;
     - `Get-WinEvent` (`Application`, ID `1000`, `StartTime >= t0`) sem falhas em `dwm.exe`, `explorer.exe`, `SystemSettings.exe`, `ShellExperienceHost.exe`, `StartMenuExperienceHost.exe`.
   - Se **qualquer** check falhar: restaura imediatamente os valores originais de `\Settings` a partir do snapshot JSON, incrementa `SettingsChangeTime` novamente para recarregar o estado anterior e retorna exit code `1` com diagnóstico detalhado.

### 5.5 Integração com `chezmoi`, `switch_palette.ps1` e `bootstrap.ps1`

Segue exatamente o padrão validado da Fase 1/2A (`wintheme` → novo componente paralelo `windhawktheme`):
- **`home/run_onchange_after_sync-extra-themes.ps1.tmpl`:**
  - Novo componente `windhawktheme` rastreando hashes SHA-256 de `extras/windhawk/windhawk-theme.json` e `extras/windhawk/apply-windhawk-theme.ps1`.
  - Respeita `$env:DOTFILES_SKIP_WINDHAWK_THEME -eq "1"` (mesma semântica enxuta de `DOTFILES_SKIP_WINTHEME` já presente no script).
- **`scripts/switch_palette.ps1`:**
  - Novo switch `-SkipWindhawkTheme`.
  - Suprime o hook durante o `chezmoi apply` (Step 4) e executa `apply-windhawk-theme.ps1` no **Step 8c** (logo após Step 8b `apply-windows-theme.ps1`, antes do Wallpaper Engine), tratando warnings/erros como não-fatais (`WARN:`) no fluxo normal.
- **`extras/windhawk/README.md` & `bootstrap.ps1`:**
  - Documentar execução one-time de `setup-palette-sync-acl.ps1` após restaurar o Windhawk em máquina limpa.

---

## 6. Validação e Rollout Canário (Obrigatórios)

1. **Testes herméticos (`scripts/test_windhawk_theme.py` + suíte existente):**
   - Valida `render_windhawk_theme_json` para **todos os 9 presets** (`dark/glass` + `paper-minimal` `light/solid`).
   - Valida contra os arquivos reais `C:\ProgramData\Windhawk\ModsSource\*.wh.cpp` (quando presentes no host):
     - Cada `theme` escolhido existe nos `$options` do respectivo `.wh.cpp`;
     - Cada `iconTheme` dos 9 presets existe literalmente nos `$options` de `icon-resource-redirect.wh.cpp`;
     - Cada `AccentBlurBehind` tem exatamente 8 chars hex sem `#`;
     - Cada constante em `styleConstants` e variável em `themeResourceVariables` tem sintaxe XAML válida (`#AARRGGBB`, tags balanceadas).
   - Testa `apply-windhawk-theme.ps1 -DryRun` e testes de unidade da lógica de diff/limpeza de índices sobressalentes e rollback em uma subchave temporária `HKCU:\Software\chezmoi-test-windhawk\` (100% isolada de `HKLM`).
   - Testa `-SkipWindhawkTheme` e `-DryRun` em `switch_palette.ps1`.
   - `python scripts/sync_palette.py --check` + `pytest scripts/` verdes.
2. **Rollout nativo escalonado (1 mod por vez, sempre com `-Canary`):**
   - Passo 0: rodar `setup-palette-sync-acl.ps1` como Admin (cria Ponto de Restauração + backup completo + ACL aditiva nas 7 chaves) e validar com `-VerifyOnly`.
   - Ordem crescente de risco no canário:
     1. `icon-resource-redirect`
     2. `windows-11-settings-styler` (abrir `Win+I` para verificar)
     3. `windows-11-notification-center-styler` (abrir `Win+N` / `Win+A`)
     4. `windows-11-start-menu-styler` (abrir `Win`)
     5. `windows-11-taskbar-styler`
     6. `windows-11-file-explorer-styler` (abrir Explorer)
     7. `translucent-windows` *(por último por injetar em `*`)*
   - Só após os 7 passarem limpos (PIDs estáveis + 0 erros no Event Log) testar troca real `gruvbox-dark` → `paper-minimal` → `gruvbox-dark` via `switch_palette.ps1`.

---

## 7. O Que Fica Para o Builder / Plano de Implementação

- Definir os valores exatos de alfa (ex.: `A8` vs `CC` vs `D9`) se o teste visual canário mostrar necessidade de ajuste de legibilidade/contraste em `glass` (fácil de ajustar em constante única no `render_windhawk_theme_json`).
- Verificar empiricamente no teste canário de `windows-11-file-explorer-styler` se `TintedGlass` no Explorer 25H2 precisa de algum `themeResourceVariables` extra para a barra de navegação lateral (Navigation Pane) ou se `translucent-windows` + `TintedGlass` já cobrem 100% da janela.
- Atualizar `README.md` e a skill `windows-dotfiles-setup` ao concluir o Bloco 1.
