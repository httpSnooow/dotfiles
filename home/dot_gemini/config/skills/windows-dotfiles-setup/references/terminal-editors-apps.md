# Terminal, Shell, TUIs, Editores, AI CLIs & Apps

Referência de caminhos, decisões de performance e integrações da camada de terminal, desenvolvimento, navegador e mídia.

## 1. Terminais & Shell

### WezTerm (terminal principal)
- **Fonte:** `home/dot_wezterm.lua` → `~/.wezterm.lua` (palette-synced via `palette_specs.json`)
- **Shell padrão:** `pwsh.exe` (PowerShell 7) · **Fonte:** `JetBrainsMono Nerd Font` (`12.0`, carregada do DirectWrite em `C:\Windows\Fonts`, sem `font_dirs`)
- **Otimizações críticas já validadas (não regredir):**
  - `local config = {}` em vez de `wezterm.config_builder()` (economiza ~326ms no cold start).
  - `config.front_end = "OpenGL"` + `config.prefer_egl = true` — `WebGpu` vazava ~220MB RAM e ~700 handles/janela + half-render em tile; `prefer_egl = false` forçava WGL `atio6axx.dll` com ~475MB RAM. Inclui handler `window-resized` que alterna `set_right_status` com U+200B/vazio (`8ms`) para forçar um 2º repaint imediato após o swapchain DXGI do ANGLE redimensionar no `eglSwapBuffers()` (evita ~470ms de render parcial no tile), combinado com `--position=-32000,-32000` no `Alt+Enter` do GlazeWM para eliminar o flash inicial `980×664`.
  - `max_fps = 60`, `animation_fps = 1` (evita ~5% CPU em idle no fade do cursor), `cursor_blink_ease_{in,out} = "Constant"`.
  - `use_fancy_tab_bar = false`, `hide_tab_bar_if_only_one_tab = true`.
- **Toggle de fundo (`Ctrl+Shift+Alt+E` / `Meh+E`, evento `toggle-colorscheme`):**
  - Em temas `glass`/`dark` (`terminal.background == base.background`): o padrão é vidro fosco estilo Hyprland (`win32_system_backdrop = "Acrylic"`, `window_background_opacity = 0.62` em `base.background`, `text_background_opacity = 1.0` para manter caps Powerline ``/`` sem costura/contraste com o fundo das células) e `Meh+E` alterna para transparente limpo (`win32_system_backdrop = "Disable"`, `window_background_opacity = 0.75`).
  - Em temas com fundo secundário (`terminal.background != base.background`, como `paper-minimal`): o padrão é `base.{background,surface,overlay}` (branco sólido `#ffffff`, `win32_system_backdrop = "Disable"`) e `Meh+E` alterna para o modo secundário Post-it `terminal.{background,surface,overlay}` (`#fff49a` / `#f3e67c` / `#e6d45c`), sem ativar Acrylic.
- **Integrações especiais:**
  - Calcula posição relativa do cursor em pixels para disparar o `glazewm-focus-trail` na troca de painéis/janelas.
  - Links `file://` abrem em split com `nvim -R`.
  - Quick Select (`Ctrl+Shift+Space`) configurado para hashes Git, UUIDs, paths Windows e URLs.
  - **Shell Integration (OSC 133/7), CopyMode, CharSelect & Project Sessionizer:** `Ctrl+Shift+K/J` (`ScrollToPrompt(-1/1)`), `Ctrl+Shift+Clique` (`SelectTextAtMouseCursor("SemanticZone")`), `Ctrl+Shift+X` (`ActivateCopyMode`), `Ctrl+Shift+Y` (`CharSelect` Unicode/Nerd Fonts), `Ctrl+Shift+S` (fuzzy `InputSelector` sobre `zoxide` abrindo aba nomeada) e `Ctrl+Shift+Alt+S` (aba nomeada + layout dev 2 painéis 65/35), compatível com `--always-new-process`.
  - **Fix ConPTY (`Shift+Enter`, `Ctrl+Backspace`, `Ctrl+Shift+Setas/Home/End`):** `detect_tui_target(pane)` caminha pela árvore de processos (`get_foreground_process_name` + `get_foreground_process_info` + fallback `get_title`, preservando `nvim`/`vim`) para enviar `Ctrl+J` / `Ctrl+W` ao `agy` (que ativa `ENABLE_VIRTUAL_TERMINAL_INPUT`, onde o `OpenConsole.exe` sem CSI-u degrada ambos), `SendString("\r")` / `SendString("\x1b[8;14;127;1;2;1_\x1b[8;14;127;0;2;1_")` (win32-input-mode explícito de `Alt+Backspace` com `uChar=127`) e `micro_ctrl_shift_nav` (`win32-input-mode` explícito `Cs=280` para `Ctrl+Shift+{Left,Right,Up,Down,Home,End}`, contornando o padrão `ActivatePaneDirection` do WezTerm) ao `micro`, mantendo `SendKey`/`ActivatePaneDirection` nativos para os demais apps.

### Windows Terminal
- **Fonte:** `extras/windows-terminal/settings.json` (palette-synced: `cursorColor` + scheme `"Rose Pine Nebula"`).
- **Sync:** `run_onchange_after` copia para `%LOCALAPPDATA%\Packages\Microsoft.WindowsTerminal*\LocalState\settings.json`.

### PowerShell 5.1 & PowerShell 7 (`pwsh`)
- **Fontes:**
  - `home/.chezmoitemplates/powershell/{10-env-and-theme,20-prompt-and-shell,30-readline-and-completions,40-tools-and-aliases,50-navigation-and-git,60-workflows-and-secrets}.ps1` (`10-env-and-theme.ps1` é palette-synced)
  - `home/readonly_Documents/WindowsPowerShell/{Microsoft.PowerShell_profile.ps1.tmpl,profile.ps1}` (PS 5.1)
  - `home/readonly_Documents/PowerShell/Microsoft.PowerShell_profile.ps1.tmpl` (PS 7 — inline sem overhead de I/O extra no startup)
- **Otimizações:** inicialização inline de Starship e Zoxide sem dot-source externo (economiza ~120–250 ms no startup), hook `zoxide add` assíncrono (fire-and-forget no `prompt`), shell integration **OSC 133 (`A/B/C/D`) + OSC 7 (CWD)**, **Atuin** inline offline SQLite em `Ctrl+R` (sem `New-Module`/`Import-Module`, unificado com `OSC 133;C` em 1 único `PSConsoleHostReadLine` + binário direto, fallback automático para `fzf.exe` se ausente), **Carapace** (`carapace-bin`) via registro único `-Native` preservando completers nativos de `gh`/`codex`, **mise** lazy `hook-env` no `prompt` (verifica `.mise.toml`/`.tool-versions` em `.NET` `<0.2ms` — 0 ms fora de projetos), Project Sessionizer `p`/`pdev`/`pn`, `Clear-Host` removido do startup, `Set-PSReadLineOption` unificado em chamada única, `Ctrl+T` direto via `fzf.exe` preservando 100% de `$env:FZF_DEFAULT_OPTS` (sem `Import-Module PSFzf`), `$env:FZF_DEFAULT_COMMAND` sem `--follow` e excluindo `AppData`/`scoop`/caches, carregamento lazy de `gh` e `codex`, Fastfetch sob demanda via `fetch`, aliases diretos sem shim do Scoop (`eza`, `bat`, `micro`, `lazygit`, `lazydocker`, `gh`, `yazi`, `api`, `pad`, `ff`).
- **Teste:** `scripts/test_terminal_workflow.py`.

## 2. CLI, TUIs & Mídia

| Ferramenta | Fonte no chezmoi | Destino / Notas |
| :--- | :--- | :--- |
| **Starship** | `home/dot_config/starship.toml` | `~/.config/starship.toml` (palette-synced) |
| **Fastfetch** | `home/dot_config/fastfetch/{config.jsonc,images/ghost.png,ghost-halfblock.txt}` | `config.jsonc` e `ghost-halfblock.txt` sincronizados pelo `sync_palette.py` |
| **bat** | `home/dot_config/bat/{config,themes/Rose-Pine-Nebula.tmTheme}` | `run_onchange_after` roda `bat cache --build` quando o `.tmTheme` muda |
| **btop** | `extras/btop/{btop.conf,themes/rose-pine-nebula.theme}` | `run_onchange_after` copia para **todos os paths detectados**: Scoop (`~/scoop/apps/btop/current`), WinGet Packages (`*btop*\btop4win`) e `WinGet\Links` |
| **yazi** | `home/AppData/Roaming/yazi/config/` (`yazi.toml`, `init.lua`, `keymap.toml`, `package.toml`, `theme.toml.tmpl`) | `%APPDATA%\yazi\config\` (Yazi 26.9.1; plugins `mime-ext`, `smart-enter` em `l`, `git` fetchers, `full-border`, `jump-to-char` em `F`; `Ctrl+G` Lazygit, `M` glow, `gc`/`gd`/`gw`; `poppler` via Scoop para `pdftoppm`) |
| **lazygit / lazydocker** | `home/AppData/Local/lazygit/config.yml` · `home/AppData/Roaming/lazydocker/config.yml` | Palette-synced |
| **gh-dash / posting** | `home/dot_config/gh-dash/config.yml` · `home/dot_config/posting/config.yaml` + `home/dot_local/share/posting/themes/rose-pine-nebula.yaml` | Palette-synced |
| **micro (scratchpad notepad)** | `home/dot_config/micro/{settings.json,bindings.json,colorschemes/rose-pine-nebula.micro}` | `~/.config/micro/` (`pad` abre `~/Documents/scratchpad.md`, `"truecolor": "on"`, seleção de alto contraste adaptativa via `pick_micro_selection` com WCAG AA+ >= 4.5:1 contra fundo/texto e distância do cursor/`hlsearch` em todos os temas, tema Post-it amarelo `#fff49a` + texto `#181818` + seleção azul `#ffffff,#0969da` com OSC 11/10/12 restaurado no `finally` **apenas no `paper-minimal`** via `# osc-override:` lido em runtime; nos demais temas acompanha a paleta e transparência do terminal, `bindings.json` com `Shift-Enter`→`InsertNewline`, `Ctrl-Shift-{Left,Right,Up,Down,Home,End}`→seleção de palavra/documento e `F24`/`Ctrl-Backspace`/`Ctrl-OldBackspace`/`Alt-OldBackspace`→`DeleteWordLeft`, Scoop `main/micro`) |
| **Git & Delta** | `home/dot_gitconfig.tmpl`, `home/dot_gitignore_global`, `home/AppData/Roaming/GitHub CLI/config.yml` | Usa `delta.exe` direto, `histogram`, `zdiff3`, `rerere`, `fsmonitor` |
| **mpv** | `extras/mpv/{mpv.conf,input.conf,script-opts/{osc,console}.conf}` | `~/scoop/persist/mpv/portable_config/` (`mpv.conf` usa bloco `@palette:start/@palette:end`) |
| **yt-dlp** | `extras/yt-dlp/yt-dlp.conf` | `~/scoop/persist/yt-dlp/yt-dlp.conf` |
| **Sioyek** | `extras/sioyek/{prefs_user.config,keys_user.config}` | `~/scoop/persist/sioyek/` (`prefs_user.config` usa bloco `@palette:start/@palette:end`) |
| **Atuin** | `home/dot_atuin/{config.toml,themes/palette-sync.toml}` | `~/.atuin/` (SQLite offline local, `Ctrl+R`, tema gerado por `sync_palette.py`, Scoop `main/atuin`) |
| **mise** | `home/dot_config/mise/config.toml` | `~/.config/mise/config.toml` (lazy `hook-env` por projeto no `pwsh`, Scoop `main/mise`) |
| **Modern CLIs / TUIs** | Scoop (`packages.json`) + `pwsh` aliases (`db`, `mdv`, `dft`, `rgi`, `fcd`, `gw`, `fgb`, `fgl`, `fgs`, `secret-*`, `dots-backup`, `dots-sync-tools`) + Git alias `dft` | `age`, `sops`, `restic`, `ast-grep`, `fx`, `gitleaks`, `jq`, `poppler`, `hyperfine`, `yq`, `tealdeer` (`tldr`), `xh`, `dust`, `procs`, `sd`, `difftastic` (`difft`), `glow`, `just`, `lazysql` (todos registrados no Carapace) |
| **Scoop Manifest** | `home/dot_config/scoop/packages.json` | Inventário de 59 pacotes Scoop (usado no `bootstrap.ps1`) |
| **Segredos, Backup & Sync** | `scripts/{secret_tools,backup_dots,multi_machine}.ps1` + `home/.chezmoi.toml.tmpl` | `age` (v1.4 PQ) + `sops` (`~/.config/sops/age/keys.txt`, ACL restrita, `SOPS_AGE_KEY_FILE` no `pwsh`, bloco opcional `[age]` no `chezmoi.toml.tmpl`), `restic` backup 3-2-1 cifrado (`dots-backup`, GFS `7d/4w/6m`, opt-in schedule) e `dots-sync-tools` opt-in para Atuin E2EE / Syncthing / Tailscale (0 MB RAM em idle) |

## 3. Editores & IDEs

### VS Code, Antigravity IDE e Cursor
- **Fontes:** `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/`:
  - `settings.json.tmpl` — sincronizado via `render_ide_settings` (`workbench.colorCustomizations` + `custom-ui-style.electron` + `custom-ui-style.webview.stylesheet`), preserva comentários JSONC. Auto-save ativado em `onWindowChange` (`5ab5de9`), sidebar à direita (`workbench.sideBar.location: "right"`), `workbench.editor.limit: 8`, `workbench.tree.indent: 16`, `diffEditor.hideUnchangedRegions.enabled: true`, `editor.hover.delay: 600`, fonte sans-serif `Inter` na UI e transparência nativa DWM **Acrylic** (paridade com WezTerm: `backgroundMaterial: "acrylic"`, `backgroundColor: "#00000000"`, `--rp-base-glass` com `wezterm_opacity` e texto 100% opaco; `glassit` desinstalado no VS Code).
  - `keybindings.json` — inclui atalhos CRUD keyboard-driven no Explorer (`2bd90ec`).
  - `extensions.json` — referência para `bootstrap.ps1` (ignorado no `chezmoi apply` via `.chezmoiignore`; sem `vscode-docker` legado, `glassit` ou `sonarlint-vscode`).
- **UI customizada compartilhada (`home/dot_config/vscode/`):**
  - `custom.css` (palette-synced; backdrop `--rp-base-glass` + containers transparentes sobre Acrylic + modais Raycast/Telescope)
  - `executable_smear-cursor.js` (cursor trail estilo Neovide, palette-synced, sem subtree `MutationObserver` global)

### Neovim
- **Fonte:** `home/AppData/Local/nvim/` → `%LOCALAPPDATA%\nvim\`
- **Estrutura chave:**
  - Plugins com lazy-loading (`1cce28b`).
  - `lua/palette.lua` — **gerado automaticamente** por `sync_palette.py` (nunca editar à mão).
  - Plugins de produtividade integrados à paleta: `gitsigns.nvim` (`]h`/`[h`, `<leader>gs/gr/gS/gu/gp/gb/gB`, `ih`), `diffview.nvim` (`<leader>gd/gD/gh/gH`, `diff3_mixed`), `trouble.nvim` (`<leader>xx/xX/xs/xr/xq/xl`), `grapple.nvim` (`scope = "git_branch"`, `<leader>ha/hl/hn/hp`, `<leader>1..5` + badge `󰛢 N` na lualine) e `grug-far.nvim` (`<leader>sr/sw/sf`).
  - `lua/plugins/cursor.lua` — `smear-cursor.nvim` ajustado para WezTerm transparente 60Hz (`legacy_computing_symbols_support = true`, `stiffness = 0.8`, `trailing_stiffness = 0.4`, `damping = 0.85`, `anticipation = 0`, `distance_stop_animating = 0.4`, `gamma = 1`, `volume_reduction_exponent = 0.15`, `minimum_volume_factor = 0.85`), cores de `lua/palette.lua`.
  - `init_vscode.lua` — camada Neovim dentro do VS Code alinhada 1:1 com o Neovim standalone (`<leader> = Space`, `Ctrl+HJKL` splits, `=`/`-`/`+`/`^` resize, `<leader>zz` ZenMode, `gcc`/`gc` comentários, `<leader><leader>` ping-pong, `grapple.nvim` compartilhando o store `git_branch` com QuickPick nativo `<leader>ha/hl/hn/hp` + `<leader>1..5`, `mini.surround`, `flash.nvim`, Telescope `<leader>jk/fg/fd/ds/ws/fp/fb` + `<C-n>` tema, Yazi `<leader>n`/`cw`, GrugFar `<leader>sr/sw/sf`, Trouble `<leader>xx/xX/xs/xr`, Git hunks/Diffview `]h`/`[h` + `<leader>gs/gr/gS/gu/gp/gd/gD/gh/gH/gg`, LSP `K`/`<leader>e`/`gd`/`gD`/`gi`/`gt`/`gr`/`[e`/`]e`/`<leader>ca`/`rn`/`fm`, Markdown `<leader>mdn/mds`, `<leader>td` todo, `<leader>?` keybindings).
- **Ignorados no chezmoi:** `Session.vim`, `spell/*.spl`, `assets/*.png`.

## 4. Ecossistema de AI CLIs

- **Antigravity CLI (`agy`):**
  - Config CLI: `home/dot_gemini/antigravity-cli/{settings.json.tmpl,keybindings.json,statusline.mjs,title.mjs,themes/palette-sync.json}` (`statusline.mjs` e `themes/palette-sync.json` são palette-synced; `settings.json.tmpl` ativa `"colorScheme": "Palette Sync"` com live auto-reload na troca de paleta).
  - Customizações globais: `home/dot_gemini/config/` (`rules/`, `skills/`, `hooks/`, `hooks.json`, `global_workflows/`).
  - Powerline: `home/dot_agy-powerline/statusline.config.json` (gradiente `iris-foam` palette-synced).
  - Notificações toast (`Stop` hook): `extras/agy-plugins/agy-notify/`.
- **Codex CLI & Desktop:**
  - `home/dot_codex/statusline/codex_statusline.py` e `home/dot_codex/themes/palette-sync.tmTheme` (palette-synced).
  - `~/.codex/config.toml` é machine-local (fora de `home/`); suas cores dark chrome são atualizadas automaticamente pelo passo 15 de `run_onchange_after_sync-extra-themes.ps1.tmpl`.
- **Claude & Copilot:** `home/dot_claude/settings.json` (ignorado no apply via `.chezmoiignore` por conter estado local), `home/dot_github/copilot/`.

## 5. Browser, Chat & Outros Apps

### Zen Browser
- **Perfil fonte (portável):** `extras/zen/profile/`
  - `user.js.tmpl` (Betterfox + prefs), `containers.json`, `customKeys.json`, `zen-themes.json`
  - `chrome/`: `userChrome.css`, `userContent.css`, `rose-pine-nebula.css`, `rose-pine-devtools.css`, `rose-pine-web.css` + 15 módulos CSS do tema **Nebula**
  - **Deploy automático:** `home/.chezmoiscripts/run_onchange_after_10_deploy-extras.ps1.tmpl` aplica `extras/zen/profile/` (renderizando `user.js.tmpl` → `user.js`) para **todos** os perfis `*.Default*` existentes em `%APPDATA%\zen\Profiles\` e sincroniza `zen-space-routing.jsonlz4` (`defaultRouteExternal = "most-recent-space"`) via `apply-zen-spaces.py --routing-only`.
  - **Links externos + GlazeWM cloak:** `user.js.tmpl` define `browser.link.open_newwindow = 3`, `browser.link.open_newwindow.override.external = 3` e `widget.prefer_windows_on_current_virtual_desktop = false` para reusar a janela existente mesmo quando ocultada por DWM cloak em outro workspace.
- **Extras do Zen:**
  - `home/dot_config/zen/vimium-options.json` (CSS de hints palette-synced)
  - `home/dot_config/zen/startpage/index.html.tmpl` (startpage offline palette-synced e parametrizada)
  - `extras/zen/apply-zen-spaces.py` (sincronia de workspaces, search shortcuts e Space Routing)
- **Teste:** `scripts/test_zen_setup.py`.

### Discord (Vencord)
- **Tema (sync automático):** `home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css` (palette-synced).
- **Settings:** `AppData/Roaming/Vencord/settings/settings.json` está no `.chezmoiignore`; merge idempotente é feito via `bootstrap.ps1`.
- **Teste:** `scripts/test_discord_theme.py`.

### Docker
- **Docker:** `home/dot_docker/daemon.json`
