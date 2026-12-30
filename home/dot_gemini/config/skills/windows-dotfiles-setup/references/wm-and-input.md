# Window Manager, Daemons, Input, Launcher & System Tweaks

Arquitetura estilo Hyprland rodando sobre Windows 11, focada em navegação 100% teclado e baixa latência.

## 1. GlazeWM 3.10.1

- **Fonte:** `home/dot_glzr/glazewm/config.yaml.tmpl` → `~/.glzr/glazewm/config.yaml`
- **Monitores e workspaces:**
  - Monitor `0` (`DISPLAY1`, 1920x1200): workspaces `1–5` (`1` com `keep_alive: true`)
  - Monitor `1` (`DISPLAY2`, 1920x1080): workspaces `6–9` (`6` com `keep_alive: true`)
  - Scratchpad: workspace `S` (`display_name: "✦"`, `keep_alive: false`)
- **Decisões de design críticas (não reverter sem motivo forte):**
  - `hide_method: "cloak"` (DWM cloak — sem flash de minimize/unminimize).
  - `focus_follows_cursor: false` e `cursor_jump.enabled: false` — evita que cursor parado/oculto (`AutoHideMouseCursor` + `mousemaster`) roube foco ou acorde o cursor ao trocar de monitor.
  - `window_effects.*.border.enabled: false` — bordas nativas do GlazeWM ficam **desligadas** porque o `tacky-borders` renderiza o gradiente ativo.
  - `window_effects.other_windows.transparency.enabled: false` — GlazeWM não tem evento `unfocus` em `window_rules`, então opacidade global escureceria vídeo no monitor 2 e empilharia sobre a opacidade do WezTerm.
  - `wezterm-gui` tem regra `set-tiling` (força tiling mesmo sem bordas nativas `NONE`).
- **Ordem de `startup_commands`:** sobe YASB, o host unificado **`glazewm-daemon.exe`** (que hospeda os 6 módulos contínuos `focus-trail`, `auto-tiling`, `smart-focus`, `scratchpad`, `window-animations` e `osd` em 1 CLR com supervisor resiliente), `tacky-borders`, `flameshot`, `Flow.Launcher`, `copyq`, `QuickLook`, `AutoHideMouseCursor -bg`, **`mousemaster` ANTES do `Kanata`** (ver seção 5).

## 2. Host Unificado `glazewm-daemon` + Helpers C#/C do GlazeWM

Todos moram em `home/dot_glzr/<nome>/` e são compilados automaticamente pelo `run_onchange_after_sync-extra-themes.ps1.tmpl` usando `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` (+ compilador C para os triggers `send.c` de `<5ms`), reiniciando o host se estiver rodando.

| Helper | Executáveis (`~/.glzr/<dir>/`) | Função e notas técnicas |
| :--- | :--- | :--- |
| **`daemon`** *(host unificado)* | `glazewm-daemon.exe` | Host 1-CLR que executa os 9 módulos contínuos (`focus-trail`, `auto-tiling`, `smart-focus`, `scratchpad`, `window-animations`, `osd`, `inactive-dim`, `idle-daemon`, `workspace-overview`) em threads STA dedicadas sob `ModuleSupervisor` com auto-restart exponencial, hot-reload de `window-animations/config.json`, `inactive-dim/config.json` e `idle-daemon/config.json`, trim automático de superfícies ociosas (`TrimIdleSurfaces` + `SetProcessWorkingSetSize` no próprio host e nos auxiliares `Flow.Launcher`, `mousemaster`, `copyq`, `flameshot`, `QuickLook`), `--stop`, `--status` (`status.json`) e `--only`/`--exclude`. |
| `focus-trail` | `glazewm-focus-trail.exe` | Rastro visual do foco em modo `"action"` (não depende de `cursor_jump`). Lê `config.json` (palette-synced) e recebe coordenadas do cursor do WezTerm. |
| `auto-tiling` | `glazewm-auto-tiling.exe` | Alterna direção de split automaticamente (espiral/proporção). |
| `smart-focus` | `glazewm-smart-focus.exe` + `glazewm-smart-focus-send.exe` | Foco direcional `Alt+HJKL` inteligente. Inclui guard de workspace vazio para não quebrar foco ao abrir apps via Flow Launcher (`920337a`). |
| `scratchpad` | `glazewm-scratchpad.exe --daemon` + `glazewm-scratchpad-send.exe` | Toggle/stash rápido (`Alt+~` / `Alt+Shift+~`) para workspace `S` + named scratchpads sob demanda (`Alt+Shift+Enter` `special:term`, `Alt+G` `special:pad`, `Alt+B` `special:btop`) via daemon residente + cliente C `<5ms`. |
| `window-animations` | `glazewm-window-animations.exe` + `glazewm-window-animations-send.exe` | Sprites suaves Cubic Bézier de troca/movimento de janelas (`Alt+Shift+HJKL`) e transição `slidefade` de workspace (`Alt+1–9`, `Alt+A/S/D`, `ws1..ws9`/`next`/`prev`/`recent`). Encerrado com `--stop` no shutdown do GlazeWM. |
| `osd` | `glazewm-osd.exe` | OSD minimalista estilo `swayosd`/`wob` (pílula top-center `Y=56` sob a YASB) para volume/mute, brilho (DDC/CI em monitores externos via `Ctrl+Alt+F11/F12` + fallback WMI), Night Light / `hyprsunset` (`Ctrl+Alt+N` toggle `4200K ↔ 6500K`, `Ctrl+Alt+F9/F10` `±300K` via hardware gamma ramp `SetDeviceGammaRamp` com persistência out-of-git em `nightlight.local.json`), mic mute (`Ctrl+Alt+M` + Core Audio Capture), Do Not Disturb (`Alt+Shift+N` via COM `IQuietHoursSettings`), CapsLock e GlazeWM binding modes (`RESIZE`/`PAUSE` via WebSocket). Lê `theme.json` (palette-synced) e `corners.local.json` via `FileSystemWatcher` com 0% CPU quando oculto. Encerrado com `--stop`. |
| `inactive-dim` | `glazewm-inactive-dim.exe` | Dimming inteligente (`dim_inactive`, padrão `0.90`) para janelas inativas ouvindo foco/eventos do GlazeWM via WebSocket, com hot-reload em `config.json` e denylist por processo (`wezterm-gui`, `mpv`, `obs`, overlays), palavras-chave de título de vídeo/calls (`YouTube`, `Twitch`, `Netflix`, `Meet`, etc.) e fullscreen. Coordena com `WindowHider` (`alpha==0`) e restaura 100% no foco/shutdown. |
| `idle-daemon` | `glazewm-idle-daemon.exe` | Daemon de inatividade estilo `hypridle` (dim em 4m via WMI/DDC/CI com fallback automático de véu escuro click-through `WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_NOACTIVATE` por monitor e polling rápido `150ms` para restauração instantânea → `LockWorkStation` em 7m → DPMS monitor off em 9m via `DefWindowProcW(SC_MONITORPOWER)` em HWND próprio), sincronizado com `SessionSwitch`/`PowerModeChanged`, hot-reload em `config.json`, log de transições/inibições em `idle-daemon.log` e inibição inteligente por áudio ativo (Core Audio peak meter), fullscreen, jogos/apresentação (`SHQueryUserNotificationState`) e mídia/calls. |
| `workspace-overview` | `glazewm-workspace-overview.exe` + `glazewm-workspace-overview-send.exe` | Overview fullscreen `Alt+W` residente no `glazewm-daemon.exe` (+ gatilho C `<5ms`, abertura em `~46ms`) estilo `hyprexpo` + `rofi -show window`: backdrop blur do wallpaper (zero ghosting), grade simétrica por monitor (`1–5` Mon 1, `6–9` Mon 2 + `✦` Scratchpad com slots vazios puláveis via `1–9` e `~`), aspect ratio exato (`16:10`/`16:9`), capturas assíncronas `960px` via `PrintWindow` (incl. janelas cloaked/scratchpad) + ícones reais HICON, arrastar-e-soltar janelas entre workspaces no Grid, e modo Lista Fuzzy (`Tab` ou digitar) com subsequência fuzzy + score + highlight dourado, `Enter` sem race condition, `^M` puxar, `^1–9` mover WS, `^S` scratchpad e `^X` fechar. Lê `theme.json` (incl. `surfaceStyle` glass/solid) e `corners.local.json`. |
| `power-menu` | `glazewm-power-menu.exe` | Menu visual `Alt+X` (Lock/Sleep/Reboot/Shutdown/Exit WM). Lê `theme.json` gerado pelo `sync_palette.py`. |
| `flow` | `glazewm-flow.exe` | Helper on-demand C# (`/target:winexe`) via WebSocket GlazeWM + COM `IQuietHoursSettings`: Run-or-Raise (`Alt+Shift+Z` Zen, `Alt+Shift+C` Code/IDE, `Alt+Shift+M` Discord) e toggle Deep Work Focus Mode (`Alt+Shift+X` — DND + stash/restore de chats para `S`). |
| `palette-switcher` | `glazewm-palette-switcher.exe` | Modal compacto `Alt+Shift+T` estilo `rofi`/`walker` (busca fuzzy, swatches, preview de wallpaper/mini-desktop, live preview `tacky-borders set-color`, modo **Wallpaper Picker `Ctrl+W`** estilo `swww` via `scripts/apply_wallpaper.ps1` com **`Ctrl+G`** extrator OKLCH estilo *Matugen* via `scripts/extract_wallpaper_palette.py` e `Ctrl+R` reset, toggle Dark/Light `Ctrl+L` sintetizando variante `dawn`, toggle de cantos `Ctrl+B` e troca via `scripts/switch_palette.ps1`). Suporte opcional a agendamento automático Dark/Light via `scripts/auto_appearance.ps1`. |
| `wezterm-launcher` | `glazewm-wezterm-launcher.exe` | Helper legado (`Alt+Enter` migrado para `wezterm-gui.exe start --always-new-process` direto em `glazewm/config.yaml.tmpl` para eliminar vazamento de ~12–20 MB Priv + VRAM/janela no ANGLE/EGL e ~110 ms do launcher .NET). |

> **Atenção ao editar daemons:** se criar/renomear qualquer `.cs`, `.c` ou `build.ps1`, atualize a lista de hashes em `home/run_onchange_after_sync-extra-themes.ps1.tmpl`.

## 3. Barra de Status — YASB Reborn

- **Fonte:** `home/dot_config/yasb/config.yaml` e `home/dot_config/yasb/styles.css` (palette-synced)
- **Executável:** `C:\Program Files\YASB\yasb.exe` (instalado via WinGet)
- **Layout Waybar enxuto (`10px` pílulas):** esquerda `glazewm_workspaces`, `glazewm_tiling_direction`, `glazewm_binding_mode` (`hide_if_no_active: true`), `media` (`hide_empty: true`, `controls_hide: true`, `media_menu.alignment: "left"`), `cava` (`yasb.cava.CavaWidget`, `hide_empty: true`, `sleep_timer: 3`, gradiente sincronizado via `@palette:start/@palette:end` + `karlstav.cava`); centro `clock`; direita `systray` (`show_in_popup: true`, `show_unpinned: false`), `notifications` (`swaync`-style drawer em `Alt+N`), `dnd` (Focus Assist via WNF), `wifi` (Ethernet/Wi-Fi + `menu_config`), `microphone` (sync com `Ctrl+Alt+M` + `mic_menu`), `volume` (`scroll_step: 2` + `audio_menu`), `memory`, `cpu`, `battery`, `open_meteo`. Opacidade adaptativa em `render_yasb_styles` (`0.78` dark glass / `0.88` light glass / `0.98` solid).
- **Histórico:** substituiu o **Zebar** (~824 MB em 14 processos WebView2 → ~110 MB em 1 processo).
- **Teste automatizado:** `scripts/test_yasb_setup.py`.

## 4. Bordas — tacky-borders v1.6.0

- **Fonte:** `home/dot_config/tacky-borders/config.yaml` (palette-synced)
- **Executável:** `~/.glzr/tacky-borders/tacky-borders.exe`
- **Configurações e fixes importantes:**
  - `rendering_backend: V2`, `border_width: 2`, `border_offset: -1`, `active_color`: gradiente `derived.rose_dark` → `derived.iris_dark`, `inactive_color` com alpha `44`.
  - `effects.enabled: False` — Glow contínuo consumia ~1120s de CPU em 3 dias; manter desligado.
  - **Fix de borda fantasma (`bb9d672`):** regra `match: Class`, `name: "Static"`, `enabled: False` — evita borda persistente sobre o canvas temporário do mod Windhawk `macos-minimize-animation`.
  - `wezterm-gui` e `mpv` usam `enabled: Auto` + `follow_native_border: False` + `border_radius: Round` (ou `Square` via `sync_corners.py`; preserva filtro de `WS_EX_TOOLWINDOW`/`WS_EX_NOACTIVATE`).
- **Switch global de cantos (no Palette Switcher `Alt+Shift+T` — `scripts/sync_corners.py`):**
  - **Estado local fora do git:** `~/.config/colors/corners.local.json` (`{"style": "rounded" | "square"}`, padrão `rounded` — igual ao `wallpapers.local.json`; o repo git permanece sempre limpo no baseline `rounded`).
  - **Ativação:** pill interativa no cabeçalho do Palette Switcher (`Alt+Shift+T`) — clicável ou via **`Ctrl+B`** dentro do modal — executa `sync_corners.py --set <square|rounded> --apply` em background (overlay apenas no runtime: `$HOME`, Scoop persist e `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-theme.runtime.json`; nunca suja `git status`).
  - **Integração com `switch_palette.ps1` e `chezmoi apply`:** `switch_palette.ps1` filtra diffs puramente de cantos via `--filter-non-corner-drift` (continuando a bloquear edições manuais reais no `$HOME`) e reaplica o overlay antes dos reloads; `home/run_after_99_apply-corners.ps1.tmpl` reaplica automaticamente após `chezmoi apply` manual (no-op em `<5ms` quando `rounded`).
  - **Fase 1 (instantânea):** GlazeWM (`corner_style.style`), tacky-borders (`global` + `wezterm-gui`/`mpv`), YASB (`styles.css` + 4 popups em `config.yaml`), `window-animations` (`roundedCorners`) + `wm-reload-config` / `tacky-borders reload` em paralelo.
  - **Fase 2 (paralela em background):** Flow Launcher XAML (+ restart minimizado), CopyQ CSS/INI (+ `loadTheme` + `copyq-geom.exe`), Windhawk runtime JSON (+ `apply-windhawk-theme.ps1` zero-UAC), Vencord (`--rp-radius-scale`), VS Code (`--rp-radius-scale`), Zen (`--rpn-radius-scale`) e restart cirúrgico do `window-animations`.
  - **Helpers nativos dinâmicos:** `power-menu`, `palette-switcher` e `copyq-geom.c` leem `~/.config/colors/corners.local.json` em runtime sem recompilar. Teste: `scripts/test_sync_corners.py`.

## 5. Pipeline de Input — Kanata + mousemaster + AutoHideMouseCursor

### Ordem obrigatória de inicialização (NUNCA inverter)
`mousemaster` **DEVE** iniciar **antes** do `Kanata` no `glazewm/config.yaml.tmpl`. Hooks `WH_KEYBOARD_LL` no Windows rodam em ordem **LIFO**: subindo por último, o Kanata intercepta primeiro o `RShift` físico e evita que o `mousemaster` enxergue um `+rightshift` fantasma (`ddafbb8`).

### Kanata
- **Fonte:** `home/AppData/Roaming/kanata/kanata.kbd` → `%APPDATA%\kanata\kanata.kbd`
- **Binário:** `%LOCALAPPDATA%\Microsoft\WinGet\Links\kanata_windows_gui_winIOv2_x64.exe` (WinGet `jtroo.kanata_gui`)
- **Mapeamentos:**
  - `Caps Lock`: tap (`<200ms`) → `Esc` · hold (`>=200ms`) → **`(layer-while-held nav)`** (Navigation Layer global: `h/j/k/l` setas, `u/o` Home/End, `i/p` PgDn/PgUp, `bspc` `C-bspc`, `d` `del`, `tab` `caps` toggle real)
  - `Right Shift`: `(layer-while-held meh)` — **layer dedicada** (não segura `LAlt` no Windows):
    - `f / spc / m / g / s / ;` → `f13`–`f18` para o `mousemaster`
    - `e / h / v` → `(macro C-A-S-e/h/v)` (chord atômico ~1ms para o WezTerm)
  - **Atalho de emergência para fechar Kanata:** `LCtrl + Espaço + Esc`

### Espanso (Global Text Expansion)
- **Instalação:** Scoop `main/espanso` (`espansod.exe service start --unmanaged` no startup do GlazeWM, antes do Kanata).
- **Fonte:** `extras/espanso/{config/default.yml,match/base.yml}` → deploy automático em `~/scoop/persist/espanso/.espanso/` via componente `espanso` de `run_onchange_after` e `bootstrap.ps1`.
- **Atalhos/Triggers:** `toggle_key: OFF`, busca fuzzy em `Ctrl+Alt+Space`, gatilhos com prefixo `:` (`:date`, `:dt`, `:hoje`, `:iso`, `:email`, `:gh`, `:li`, `:pr`, `:cb`, `:todo`, `:->`, `:check`, etc.). Ignorado no GlazeWM e `tacky-borders`.
- **Invariantes críticos (bugs resolvidos em `kanata.kbd`):**
  - `process-unmapped-keys no` — intercepta apenas `caps`, `rsft` e as 9 teclas da layer `meh`, evitando conflito com hooks do GlazeWM / PowerToys / Flow Launcher.
  - **Por que `layer-while-held meh` + `F13`–`F18` + `macro C-A-S-*` (em vez de segurar `(multi rctl lalt lsft)`):** o `mousemaster v96` tem um bug de bitmask em `WindowsPlatform.java:628` (`(info.flags & 0b10000)` testa `LLKHF_INJECTED` achando que é `LLKHF_ALTDOWN = 0b100000`), descartando todo `LAlt` injetado e disparando `Stuck key detected: leftalt -> injecting release` a cada 1s. Isso matava o `LAlt` no meio do `Meh` (quebrando `Meh+E/H/V` no WezTerm) e deixava `LAlt` dessincronizado (entrando em `SC_KEYMENU` modal no WezTerm sem barra de título até apertar `Esc`). Com a layer dedicada, `LAlt` nunca fica segurado e `windows-sync-keystates yes` volta a funcionar normalmente.
  - `FilterKeys` hotkey de 8s no `RShift` (`HKCU:\Control Panel\Accessibility\Keyboard Response` `Flags` sem bit `0x04`) desativada.

### mousemaster
- **Fonte:** `home/dot_config/mousemaster/mousemaster.properties` (palette-synced)
- **Binário:** `~/.local/bin/mousemaster/mousemaster.exe`
- **Modos via `Meh` (`RShift` → `F13`–`F18`, com fallback físico `LCtrl+LAlt+LShift`):** `Meh+F` (`f13`, Hint Grid), `Meh+Space` (`f14`, UI Hints), `Meh+M` (`f15`, Normal Mode HJKL, segurar `F1` mostra cheatsheet), `Meh+G` (`f16`, Bisection Grid), `Meh+S` (`f17`, trocar monitor), `Meh+;` (`f18`, histórico — protegido por `^{ispositionhistoryempty}` para nunca prender o teclado quando vazio).

### AutoHideMouseCursor
- **Binário:** `~/.local/bin/AutoHideMouseCursor/AutoHideMouseCursor.exe -bg`

## 6. Launcher, Clipboard & Captura

- **Flow Launcher (`Alt+Space`, `Ctrl+J/K`, `Ctrl+Alt+G` DialogJump):**
  - **Instalação:** Scoop (`~/scoop/apps/flow-launcher/current/Flow.Launcher.exe`).
  - **Runtime:** `~/scoop/persist/flow-launcher/UserData/` (`Themes/`, `Settings/`, `Plugins/`).
  - **Fonte:** `extras/flow-launcher/` — tema `Themes/Rose Pine Nebula.xaml` (palette-synced), `Settings/Settings.json` (`EnableDialogJump: true`, `Audio Device Selector`, `Search Unicode – Emoji`, `WezTerm + Yazi` em `CustomExplorerList`), plugin custom Python `Plugins/KeybindCheatsheet/` (prefixo `kb`).
  - **Sync:** automático via `run_onchange_after` (chave `flow`). Teste: `scripts/test_flow_launcher_theme.py`.
- **CopyQ (`Alt+Shift+V`):**
  - **Instalação:** Scoop (`~/scoop/apps/copyq/current/copyq.exe`).
  - **Fonte:** `home/dot_config/copyq/` (`rose-pine-nebula.ini`, `nebula-items.css`, `copyq-geom.c` que ancora perto do cursor, `apply.ps1`).
  - **Atenção:** `apply.ps1` precisa de sessão **não-elevada**; se `chezmoi apply` rodou como Admin, execute `& "$HOME\.config\copyq\apply.ps1"` manualmente. Teste: `scripts/test_copyq_theme.py`.
- **Flameshot (`PrintScreen` / `Ctrl+PrintScreen`):** Scoop (build portátil v15 lê `~/scoop/apps/flameshot/current/bin/flameshot.ini`), config `home/AppData/Roaming/flameshot/flameshot.ini.tmpl` (palette-synced) espelhada automaticamente para `bin\flameshot.ini` pelo componente `flameshot` em `run_onchange_after`.
- **QuickLook:** Scoop, ignorado no GlazeWM e tacky-borders.

## 7. PowerToys, Windhawk & Windows Themes

- **PowerToys:** fonte em `extras/powertoys/` (`settings.json`, `ColorPicker`, `TextExtractor`, `CmdPal`, `Keyboard Manager`, `FancyZones`, etc.). `settings.json`, `ColorPicker`, `TextExtractor` e `CmdPal` (MSIX `Microsoft.CommandPalette*`) são sincronizados automaticamente pelo `run_onchange_after`.
- **Windhawk (53 mods — 30 ativos, 23 desativados):**
  - **Controle zero-UAC (`extras/windhawk/windhawk-ctl.ps1`):** após 1x `setup-windhawk-ctl-acl.ps1` como Admin, o agente pode gerenciar **diretamente sem UAC** qualquer mod não-crítico e `Engine\Settings\Exclude` usando `windhawk-ctl.ps1` (`list`, `get`, `enable`, `disable`, `set-setting`, `delete-setting`, `set-mod-filter`, `get-engine-exclude`, `set-engine-exclude`, `rollback`, `export-backup`) com snapshot JSON automático, `-DryRun` e `-Canary` (watchdog + rollback). Nunca peça ao usuário para abrir PowerShell Admin para mexer em mods não-críticos ou exclusões — use `windhawk-ctl.ps1`, `apply-hyprland-mod-profile.ps1` ou `apply-performance-exclusions.ps1 -SkipDefender` diretamente.
  - **Blindagem *fail-closed* (Admin-only):** `uxtheme-hook`, `lock-screen-clock-styler`, `custom-corner-radius`, `wobbly-windows`, qualquer mod com `Include`/`IncludeCustom` mirando `winlogon`/`logonui`/`LockApp`/`dwm`/`csrss`/`lsass`, e `C:\ProgramData\Windhawk` (DLLs/source) permanecem 100% Admin-only; `LibraryFileName`, `Engine\Settings\Include` e `InjectIntoCriticalProcesses` são bloqueados na CLI.
  - **Backup:** `extras/windhawk/` (`userprofile.json`, `mods-settings.reg`, `apply-performance-exclusions.ps1`, `README.md`) — atualizar via `windhawk-ctl.ps1 export-backup` (sem UAC).
  - **Runtime:** `C:\ProgramData\Windhawk\userprofile.json` + Registro `HKLM\SOFTWARE\Windhawk\Engine\{Mods,Settings}`.
  - **Sincronia de paleta WinUI 3 / XAML + DWM Tint + Tipografia + Cantos + Ícones sem UAC (Fases 2B/3):** `sync_palette.py` gera `extras/windhawk/windhawk-theme.json` para os 12 mods visuais (`translucent-windows`, 5 `windows-11-*-styler` de Explorer `TintedGlass+NoCommandBar`, Settings, Notificações, Start e Taskbar `WindowGlass` — todos com `ContentControlThemeFontFamily=Inter, Segoe Fluent Icons`, `taskbar-elastic-pill`, `winui-context-menu-animation`, `alt-tab-flip-3d`, `modern-run-dialog-ui`, `mond-desktop-clock` e `icon-resource-redirect`); `apply-windhawk-theme.ps1` aplica ao vivo (via `SettingsChangeTime` + limpeza de índices antigos + modo `-Canary`), integrado ao Step 8c de `switch_palette.ps1` (`-SkipWindhawkTheme` / `-NoAutoApproveWindhawkPrompts`), ao `sync_corners.py` (`Ctrl+B` / Square ↔ Rounded) e ao componente `windhawktheme` de `run_onchange_after` (`DOTFILES_SKIP_WINDHAWK_THEME=1`). Quando aplica em `HKLM` com alterações, dispara de forma desacoplada (`Start-Process` oculto, sem segurar pipes) `extras/windhawk/approve-windhawk-prompts.ps1` (20s, singleton com Mutex + deadline compartilhado) para aprovar automaticamente (`IDYES`) os diálogos `#32770` (`TaskDialog` via `TDM_CLICK_BUTTON` / `MessageBox` via `WM_COMMAND`) dos mods do Windhawk durante a troca de tema (`Resource Redirect - Windhawk`, `Windows 11 Taskbar/File Explorer/Start Menu/Notification Center/Settings Styler - Windhawk`), restrito aos processos do shell e com teto anti-loop por geração. Mods auxiliares de coerência Hyprland ativos via `windhawk-ctl.ps1`: `shell-flyout-positions` (Notificações `center`, Action Center `right`, Start `center/bottom`), `dark-menus` (`AppMode=AllowDark`), `windows-animations` (perfil `swell` 220ms GPU + `close_animation=0` + `switch` 160ms).
  - **Restore:** manual como Admin (fechar Windhawk inclusive tray antes de copiar/importar; depois rodar `setup-windhawk-ctl-acl.ps1`).
  - **Performance & Anticheat:** `apply-performance-exclusions.ps1 -SkipDefender` exclui 125 processos CLI/dev/WM/background/anti-cheat/jogos (`glazewm-osd.exe`, Riot/Vanguard `vgtray.exe`/`vgc.exe`/`RiotClientUx.exe`/`VALORANT-Win64-Shipping.exe`/`LeagueClientUx.exe`, Steam/CS2, EAC/BattlEye, `sihost.exe`, `RuntimeBroker.exe`, etc.) de injeção de DLL sem UAC e restringe `explorer-details-better-file-sizes` para `explorer.exe` (a parte opcional do Defender exige Admin).
- **Windows Themes, Tipografia, Lock Screen & Menus (`extras/windows-themes/`, `extras/nilesoft-shell/`):**
  - **Sincronização nativa sem UAC (`apply-windows-theme.ps1`):** lê `windows-theme.json` (gerado por `sync_palette.py`) e aplica `AppsUseLightTheme`/`SystemUsesLightTheme`/`EnableTransparency`, rampa de 8 tons em `AccentPalette` + `DWM\AccentColor` + `SetUserColorPreference` (`#122`) + broadcast `ImmersiveColorSet`, 31 cores Win32 + `SetSysColors`, `WindowMetrics` enxutos (`BorderWidth=-12`, `PaddedBorderWidth=0`, `ScrollWidth/Height=-165`, `CaptionHeight=-270`, `SmCaptionHeight/MenuHeight=-255`), `Custom.theme`, troca silenciosa de `.msstyles` via `SetSystemVisualStyle` (`#65`) quando `DllName` muda, cursor adaptativo **Bibata-Modern-Ice** ↔ **Bibata-Modern-Classic** (`apply-bibata-cursor.ps1`), fonte GUI **`Inter` v4.1** per-user (`apply-inter-font.ps1` em `%LOCALAPPDATA%\Microsoft\Windows\Fonts`), wallpaper nativo estático via `SPI_SETDESKWALLPAPER` (para Mica/Acrylic/Alt+Tab `alt-tab-flip-3d`/boot), higiene da Lock Screen (`RotatingLockScreenOverlayEnabled=0`, `AutoSelectWidgetsOnLockScreen=0`, `NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK=0`) e sync de wallpaper da Lock Screen via `apply-lockscreen-theme.ps1` + `scripts/render_lockscreen_wallpaper.py` (processamento estilo `hyprlock` com blur leve + vinheta/scrim tintado pela paleta salvo em `C:\ProgramData\chezmoi-theme-sync\lockscreen\<slug>-ls-<hash8>.*`, com override opcional por paleta `"lockscreen"` ou global `"_lockscreen"` em `~/.config/colors/wallpapers.local.json`, sem jamais alterar os wallpapers originais em `%USERPROFILE%\Pictures\wallpapers\`).
  - **Setup one-time Admin Fase 3 (`extras/windows-themes/setup-phase3-admin.ps1`):** instala **Nilesoft Shell** (`Nilesoft.Shell`), desativa `explorer-context-menu-classic`, deploya o menu curado (`shell.nss`, `imports/theme.nss`, `imports/modify.nss`, `imports/hyprland-actions.nss`) e concede ACL Modify ao usuário nesses 4 arquivos (sync zero-UAC por `sync_palette.py` + `sync_corners.py` + componentes `nilesoft`/`nilesoftmenu` do `run_onchange_after`), provisiona `C:\ProgramData\chezmoi-theme-sync\lockscreen\` + ACL aditiva em `HKLM\...\PersonalizationCSP` (sync zero-UAC do wallpaper da Lock Screen), configura `lock-screen-clock-styler` (Admin-only, preservando a barreira *fail-closed* de `LockApp.exe`) para **macOS Liquid Glass (`macos`)** + fonte `Inter` + cor da paleta ativa (`topCenter`, `verticalOffset=40`, `liquidGlass=82` em `glass` / `0` em `solid`, overridable via `-ClockStyle`) e aplica políticas `HKLM\SOFTWARE\Policies\Microsoft\Windows\System` (`DisableLockScreenAppNotifications=1` + blur do logon alinhado a `surface_style`/`EnableTransparency`).
  - **Visual Styles buttonless estilo Hyprland + recoloração programática (`scripts/msstyles_recolor.py`):** `AYU - Dark (Night) NA.msstyles` (escuro) e `AYU - Light NA.msstyles` (claro) versionados em `extras/windows-themes/AYU/` servem de base para gerar sob demanda `.msstyles` tintados por paleta (`VARIANT/NORMAL` + PNGs `IMAGE` + pixels cromáticos de `STREAM/1374`) em **`C:\ProgramData\chezmoi-theme-sync\msstyles\<slug>-<hash8>.msstyles`** (NUNCA em `%LOCALAPPDATA%`, pois `Window Manager\DWM-1` sofre `0x80070005 E_ACCESSDENIED` dentro do perfil do usuário). Requer ACL única via `icacls` (`forro:M`, `S-1-1-0:RX`, `S-1-15-2-1:RX`, `S-1-15-2-2:RX`); `apply-windows-theme.ps1` valida a ACL antes de chamar `SetSystemVisualStyle` e cai automaticamente na base `AYU NA` se ausente ou com `-UseBaseVisualStyle`.
  - **Tipografia Global (`extras/windows-themes/apply-system-font-substitute.ps1`):** instala `Inter` em `C:\Windows\Fonts` (`HKLM\...\Fonts`), zera com segurança as 13 entradas de texto `Segoe UI*`/`Segoe UI Variable` em `HKLM\...\Fonts` (requisito do Windows para `FontSubstitutes` ativar em GDI/DirectWrite), mapeia `Segoe UI*` + `MS Shell Dlg 2` → `Inter` em `HKLM\...\FontSubstitutes` e atualiza `HKCU\Control Panel\Desktop\WindowMetrics` (`-WindowMetricsOnly` funciona sem UAC), preservando todas as fontes de ícones/símbolos (`Segoe Fluent Icons`, `Segoe MDL2 Assets`, `Segoe UI Symbol/Emoji`, `Marlett`) com backup JSON v2 e `-Revert` idempotente.
  - **Orquestração:** `run_onchange_after` usa componente único `wintheme` (rastreando também `scripts/msstyles_recolor.py`, respeitando `DOTFILES_SKIP_WINTHEME=1`); `switch_palette.ps1` suprime o hook no apply e executa `apply-windows-theme.ps1` diretamente no Step 8b (suporta `-SkipWindowsTheme` e `-UseBaseVisualStyle`, encaminha warnings/erros/exit codes).
