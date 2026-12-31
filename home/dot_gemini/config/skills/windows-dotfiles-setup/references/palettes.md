# Sistema de Paletas (Single Source of Truth)

Todas as cores do setup são geradas e sincronizadas a partir de uma única fonte de verdade no repositório `chezmoi`.

## 1. Arquivos Principais

- **Paleta ativa:** `home/dot_config/colors/palette.yaml`
- **Presets salvos:** `home/dot_config/colors/palettes/*.yaml` (9 presets; suportam blocos opcionais `meta: { name, description }`, `wallpaper: { profile, playlist, file, monitors, preview }`, `appearance: dark | light`, `surface_style: glass | solid` e `visual: { wezterm_opacity, wt_opacity, wt_acrylic, ide_color_theme, ide_icon_theme, ide_glassit_alpha, prompt_style }`)
  - `catppuccin-mocha.yaml` (Catppuccin Mocha — acento lavanda `#b4befe`, dawn Latte)
  - `coastal-meadow.yaml` (Ghibli Coast — acento ciano `#38c4e5`)
  - `everforest-dark.yaml` (Everforest Dark Hard — acento aqua `#83c092`, dawn Light Hard)
  - `gruvbox-dark.yaml` (Gruvbox Dark Hard — acento laranja `#fe8019`, dawn Light Hard)
  - `kanagawa-wave.yaml` (Kanagawa Wave — acento azul cristal `#7e9cd8`, dawn Lotus)
  - `nord.yaml` (Nord Polar Night — acento frost `#88c0d0`, dawn Snow Storm)
  - `paper-minimal.yaml` (Paper Minimal — branco sólido `#ffffff`, `appearance: light`, `surface_style: solid`, `chrome_style: mono`, modo secundário amarelo estilo Post-it `#fff49a` via `Meh+E` no WezTerm pela seção `terminal:`, prompt minimalista, Explorer sem ícones, wallpaper cinza neutro `#737373`)
  - `rose-pine-nebula.yaml` (Rosé Pine Nebula — acento rose `#bea3c7`, dawn Rosé Pine Dawn)
  - `tokyo-night.yaml` (Tokyo Night — acento azul `#7aa2f7`, dawn Tokyo Night Day)
- **Wallpapers & Profiles do Wallpaper Engine (versionados no repo):**
  - Imagens em `home/Pictures/wallpapers/` → deployadas em `~/Pictures/wallpapers/` pelo chezmoi
  - Manifesto e sync em `extras/wallpaper-engine/{profiles.json,sync_profiles.py,sync-profiles.ps1}` → sincronizados automaticamente no `config.json` do Wallpaper Engine via passo 17 de `run_onchange_after_sync-extra-themes.ps1.tmpl` e `bootstrap.ps1`
- **Override local de Wallpaper Engine (fora do Git):** `~/.config/colors/wallpapers.local.json` (mapeia `<preset-id>` → `profile` / `playlist` / `file` / `monitors` / `preview`)
- **Switcher Visual (`Alt+Shift+T`) e Orquestrador:**
  - `home/dot_glzr/palette-switcher/` (`glazewm-palette-switcher.exe` — modal C# WinForms estilo `rofi`/`walker` com busca fuzzy, swatches, preview de thumbnail do Wallpaper Engine / mini-desktop GDI+ e live preview de bordas via `tacky-borders set-color`)
  - `scripts/switch_palette.ps1` usa `chezmoi status --exclude scripts` e `sync_palette.py --filter-palette-drift`. Só bloqueia edições locais em `.config/colors/palette.yaml` e nos arquivos de `home/` registrados em `palette_targets.TARGETS`. Mudar o modelo em `.gemini/antigravity-cli/settings.json` não impede a troca. A verificação geral dos dotfiles continua independente.
  - A troca executa `sync_palette.py --set <preset> --apply-runtime` e recarrega os aplicativos e o Wallpaper Engine. O seletor preserva a paleta do repositório e dispensa `chezmoi apply`.
- **Motor Python (`scripts/`):**
  - `scripts/sync_palette.py` — CLI principal
  - `scripts/palette_lib.py` — parser, validação e derivação automática (`derived_mode: auto`)
  - `scripts/palette_targets.py` — registro `TARGETS` (3 tipos de alvos)
  - `scripts/palette_specs.json` — mapa posicional de literais de cor (36 chaves)
  - `scripts/palette_specgen.py` — regeneração de specs (`--respec`)
  - `scripts/generate_assets.py` — gera os 13 SVGs do README e `.github/assets/social-preview.svg`
  - `scripts/generate_fastfetch_ghost.py` — gera `home/dot_config/fastfetch/ghost-halfblock.txt` a partir de `ghost.png` (requer Pillow)
- **Spec de design original:** `docs/superpowers/specs/2026-12-16-palette-single-source-of-truth-design.md`

## 2. Schema de `palette.yaml`

- `derived_mode: auto` — calcula automaticamente `derived.*` (`glass`, `pine_bright`, `pine_dark`, `rose_bright`, `rose_dark`, `iris_dark`, `text_strong`) e `diff.*` (`add`, `add_emph`, `delete`, `delete_emph`) a partir de `base` + `accent`.
- `chrome_style: gradient | mono` *(padrão `gradient`)* — controla bordas ativas (`extra.border_active_start` / `extra.border_active_end`) e ícones da barra YASB (`bar.{clock,memory,cpu,battery,weather}`): `gradient` usa gradiente `rose → iris` + ícones semânticos coloridos; `mono` (usado em `gruvbox-dark`, `everforest-dark`, `nord`, `paper-minimal`) usa borda sólida `rose → rose` + ícones monocromáticos em `accent.rose`.
- `appearance: dark | light` *(padrão `dark`)* e `surface_style: glass | solid` *(padrão `glass`)* + bloco opcional `visual:` — permitem presets claros/sólidos alterarem também opacidade (WezTerm/WT/VS Code `glassit.alpha`), tema base & `iconTheme` dos IDEs (`Default Light Modern`, `null`), blur/sombras (Flow Launcher, `custom.css`, YASB, Zen, Vencord), `devtools.theme`/`prefers-color-scheme` no Zen, `delta --light`/`light = true`, `dark: false` no Posting, `"light": true` no Antigravity CLI, `vim.o.background`/`transparency` no Neovim e `prompt_style: minimal` no Starship, mantendo todos os presets escuros com paridade exata.
- Seções explícitas obrigatórias:
  - `base`: `background`, `surface`, `overlay`, `muted`, `text`, `subtle`
  - `accent`: `love` (red/error), `gold` (yellow/warn), `rose` (acento primário/cursor/borda ativa), `pine` (green/ok/git add), `foam` (blue/cyan/info), `iris` (purple/accent2/borda ativa fim)
  - `extra`: `border_inactive` (usado em `tacky-borders`, `glazewm` e `window-animations`), `cursor`
  - `ansi` *(opcional, 16 slots)*: `black..white` e `bright_black..bright_white` — desacopla ANSI Cyan/Blue do acento primário de UI (`accent.rose`); qualquer slot omitido ou `"auto"` deriva de `base` + `accent`
  - `terminal` *(opcional, 3 slots)*: `background`, `surface`, `overlay` — define fundo secundário do WezTerm no toggle `Meh+E` (usado no `paper-minimal` para alternar branco `#ffffff` ↔ Post-it `#fff49a` / `#f3e67c` / `#e6d45c`); quando omitido ou `"auto"`, herda `base.{background,surface,overlay}` (mantendo o toggle Acrylic padrão)
  - `chrome`: `close`, `minimize`, `maximize` (botões estilo macOS — nunca derivados)
  - `dawn`: variante clara usada nos SVGs light do README e `light-dark()` do Zen Browser

## 3. Comandos do CLI (`scripts/sync_palette.py`)

Rodar sempre a partir de `$HOME\.local\share\chezmoi`:

```powershell
python scripts/sync_palette.py --list-presets           # lista presets (* = ativo)
python scripts/sync_palette.py --use gruvbox-dark       # ativa preset + sincroniza todos os targets
python scripts/sync_palette.py                          # sincroniza a partir do palette.yaml atual
python scripts/sync_palette.py --check                  # CI/validação: exit 1 se houver drift
python scripts/sync_palette.py --diff                   # preview unificado sem escrever
python scripts/sync_palette.py --diff --auto-derived    # preview forçando derived_mode=auto
python scripts/sync_palette.py --respec <rel_path>      # regenera spec após add/remove de cor num arquivo
```

Depois de sincronizar, sempre aplicar e testar:

```powershell
pytest scripts/test_palette_lib.py scripts/test_sync_palette.py scripts/test_generate_assets.py
chezmoi apply -v
```

## 4. Os 3 Tipos de Targets em `scripts/palette_targets/`

### A. Ordered-Spec Targets (`scripts/palette_specs.json` — 36 chaves)
Substituição posicional por regex preservando alpha e caixa (`hex6`, `argb` WPF `#AARRGGBB`, `rgba` `#RRGGBBAA`, `ansi`, `triplet` `[r,g,b]`, `css_rgba`, `badge` shields.io). Token `=` mantém o literal intacto.

- **32 arquivos diretos**, incluindo: `README.md`, `extras/btop/themes/rose-pine-nebula.theme`, `extras/flow-launcher/Themes/Rose Pine Nebula.xaml`, `dot_wezterm.lua`, `dot_glzr/glazewm/config.yaml.tmpl`, `dot_config/yasb/styles.css`, `dot_config/tacky-borders/config.yaml`, `dot_config/starship.toml`, `dot_config/bat/themes/Rose-Pine-Nebula.tmTheme`, `dot_config/copyq/{rose-pine-nebula.ini,nebula-items.css}`, `dot_config/fastfetch/config.jsonc.tmpl`, `dot_config/gh-dash/config.yml`, `dot_config/mousemaster/mousemaster.properties`, `dot_config/vscode/{custom.css,executable_smear-cursor.js}`, `dot_config/zen/startpage/index.html.tmpl`, `dot_codex/themes/palette-sync.tmTheme`, `dot_gemini/antigravity-cli/statusline.mjs`, `dot_gitconfig.tmpl`, `dot_local/share/posting/themes/rose-pine-nebula.yaml`, `home/.chezmoitemplates/powershell/10-env-and-theme.ps1`, `lazygit`, `lazydocker`, `yazi`, `Vencord`, e 6 arquivos do Zen Browser em `extras/zen/profile/` (`user.js.tmpl`, `userChrome.css`, `userContent.css`, `rose-pine-{nebula,devtools,web}.css`).
- **4 chaves virtuais** (usadas dentro de renderers JSON/JSONC): `ide.colorCustomizations`, `ide.webviewStylesheet`, `windows-terminal.scheme`, `vimium.css`.

> **Armadilha comum (`color literal count X != spec length Y`):** acontece sempre que você adiciona ou remove manualmente um literal de cor em um arquivo gerenciado por spec. Resolva com `python scripts/sync_palette.py --respec <caminho-relativo>` e revise o diff em `palette_specs.json`.

### B. Renderers Programáticos Dedicados
- `home/AppData/Local/nvim/lua/palette.lua` (gerado do zero — **nunca editar manualmente**)
- `home/dot_glzr/power-menu/theme.json` (gerado do zero)
- `home/dot_config/micro/colorschemes/rose-pine-nebula.micro` (gerado do zero — tema Post-it amarelo `#fff49a` com tinta escura `#181818` e cabeçalho `# osc-override:` apenas no `paper-minimal` / paletas com `terminal.background != base.background`; nos demais temas acompanha a paleta do terminal com fundo transparente)
- `home/dot_config/eza/theme.yml` (gerado do zero — tema truecolor completo do `eza` via `$env:EZA_CONFIG_DIR`)
- `home/dot_config/cava/config` (gerado do zero — gradiente de 3 tons ou mono para `cava` no terminal) + bloco `@palette:start/@palette:end` do `CavaWidget` em `home/dot_config/yasb/config.yaml`
- `home/dot_atuin/themes/palette-sync.toml` (gerado do zero — tema do Atuin sincronizado com `base` + `accent`, ativo via `home/dot_atuin/config.toml`)
- **Extrator OKLCH estilo *Matugen* (`scripts/extract_wallpaper_palette.py`):** gera `~/.config/colors/palettes/wallpaper-dynamic.yaml` (fora do Git, contraste WCAG AA >= 4.5:1 + `dawn`) a partir de qualquer wallpaper via `Alt+Shift+T` → `Ctrl+W` → `Ctrl+G` ou CLI `--apply`
- `home/dot_gemini/antigravity-cli/themes/palette-sync.json` (gerado do zero — tema nativo `"Palette Sync"` do Antigravity CLI com 22 chaves de UI + 13 tokens `code`, `base: "terminal"`, `paintScreen: false` para manter transparência no WezTerm e live auto-reload)
- `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/settings.json.tmpl` (patch JSONC preservando comentários: `workbench.colorCustomizations`, `editor.tokenColorCustomizations`, `editor.semanticTokenColorCustomizations` e `custom-ui-style.webview.stylesheet`)
- `extras/windows-terminal/settings.json` (`profiles.defaults.cursorColor` + esquema `"Rose Pine Nebula"`)
- `extras/powertoys/CmdPal/settings.json` (`CustomThemeColor` ARGB)
- `home/dot_glzr/focus-trail/config.json`
- `home/dot_agy-powerline/statusline.config.json` (`gradient`)
- `home/dot_config/zen/vimium-options.json` (`userDefinedLinkHintCss`)
- `home/AppData/Roaming/flameshot/flameshot.ini.tmpl`
- `extras/mpv/mpv.conf` (bloco cercado por `@palette:start` / `@palette:end`)
- `extras/sioyek/prefs_user.config` (bloco cercado por `@palette:start` / `@palette:end`, RGB normalizado `0..1`)
- `extras/windows-themes/windows-theme.json` (gerado do zero — contrato completo de tema nativo Windows: `AccentPalette` 32 bytes RGB, `DWM\AccentColor` ABGR, `ColorizationColor` ARGB, Dark/Light, `EnableTransparency`, `msstyles_active`, `msstyles_recolor` com `cache_key` e `output_path` em `%ProgramData%\chezmoi-theme-sync\msstyles\`, cursor `Bibata-Modern-Ice`/`Classic`, 31 cores Win32 e `WindowMetrics`)
- `extras/windows-themes/Custom.theme` (gerado do zero — `.theme` sincronizado com visual style buttonless `AYU NA` Dark/Light, cursores e cores Win32)
- `extras/windhawk/windhawk-theme.json` (gerado do zero — contrato declarativo dos 6 mods visuais do Windhawk: `translucent-windows`, 4 `windows-11-*-styler` XAML com `glass`/`solid` e `dark`/`light`, e `icon-resource-redirect` por paleta via `visual.icon_theme`, aplicado sem UAC por `apply-windhawk-theme.ps1`)

### C. Assets Visuais Gerados + Hook Machine-Local
- **13 SVGs:** `assets/hero-{dark,light}.svg`, `assets/palette-{dark,light}.svg`, `assets/layers/{terminal-shell,editors-ai,wm-desktop,browser-chat}-{dark,light}.svg`, `.github/assets/social-preview.svg`.
- **Fastfetch fallback:** `home/dot_config/fastfetch/ghost-halfblock.txt`.
- **Codex Desktop (`~/.codex/config.toml`):** não fica em `home/` (é machine-local); atualizado diretamente pelo passo 15 de `home/run_onchange_after_sync-extra-themes.ps1.tmpl` sempre que o hash de `palette.yaml` muda.

## 5. Runbooks

### Adicionar uma nova paleta (preset)
1. Copie um preset existente em `home/dot_config/colors/palettes/<novo-nome>.yaml`.
2. Preencha `base`, `accent`, `extra`, `chrome` e `dawn` mantendo `derived_mode: auto`.
3. Teste sem escrever: `python scripts/sync_palette.py --use <novo-nome> --diff`.
4. Ative e aplique: `python scripts/sync_palette.py --use <novo-nome>`, rode `pytest scripts/` e `chezmoi apply -v`.

### Integrar um novo app ao sync de paletas
1. Se for arquivo de tema dedicado (muitos literais de cor): adicione em `palette_specs.json` (ou via `palette_specgen.py`), garantindo que ele esteja em `home/` ou `extras/`.
2. Se for config mista (JSON/INI/conf com poucas cores): crie um renderer em `scripts/palette_targets.py` (usando `replace_fenced` com `@palette:start/@palette:end` ou `replace_jsonc_value`) e registre em `TARGETS`.
3. Se o arquivo ficar em `extras/`: adicione cópia + hash SHA-256 em `home/run_onchange_after_sync-extra-themes.ps1.tmpl` e em `bootstrap.ps1`.
4. Adicione cobertura em `scripts/test_sync_palette.py` (ou teste dedicado) e valide com `python scripts/sync_palette.py --check` + `pytest scripts/`.
