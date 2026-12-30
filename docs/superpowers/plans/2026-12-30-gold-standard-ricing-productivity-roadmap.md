# Roadmap — Padrões de Ouro em Ricing & Produtividade (Windows 11)

> **Criado em:** 2026-12-30  
> **Propósito:** Plano persistente de execução por etapas para sobreviver à compactação de contexto (`/compact`) e manter rastreabilidade completa dos itens levantados na auditoria (Seções 2 a 4).  
> **Repo raiz:** `C:\Users\forro\.local\share\chezmoi`

## Decisões & Escopo Fixado

- **Execução incremental:** uma etapa por vez, validando cada etapa com `pytest scripts/`, `python scripts/sync_palette.py --check`, `dots-apply` e `dots-doctor` antes de avançar.
- **Cancelado pelo usuário:**
  - Tudo relacionado ao **Obsidian** (integração ao `palette.yaml`, CSS snippets e Quick Capture para vault Obsidian). Obsidian já estava desinstalado (restavam apenas duas pastas de cache/updater locais). Quick Capture será direcionado ao fluxo nativo `~/Documents/scratchpad.md`.
  - **Gravação de tela / GIF** (`wf-recorder` / `ffmpeg` / pílula `● REC` na YASB) — cancelado pelo usuário em 2026-12-30.
- **Invariantes críticos a preservar em TODAS as etapas:**
  1. Nunca editar apenas runtime em `$HOME` ou `scoop\persist` — sempre editar a fonte em `home/` ou `extras/` e aplicar via `dots-apply` / `chezmoi apply -v`.
  2. Ao adicionar/renomear arquivos em `extras/` ou `.cs`/`.c` em `home/dot_glzr/`, registrar hashes SHA-256 em `home/run_onchange_after_sync-extra-themes.ps1.tmpl`.
  3. Toda cor adicionada deve derivar de `home/dot_config/colors/palette.yaml` (zero hex órfão; validar com `sync_palette.py --check`).
  4. Manter ordem LIFO de hooks `WH_KEYBOARD_LL`: `mousemaster` e `espansod` **antes** do `Kanata`, e `process-unmapped-keys no` em `kanata.kbd`.
  5. Atualizar `.gemini/config/skills/windows-dotfiles-setup/` ao final de mudanças estruturais para evitar drift.
  6. **Documentação do usuário:** sempre atualizar `C:\Users\forro\Desktop\shortcuts\` e `C:\Users\forro\Desktop\como_usar\` (e `KeybindCheatsheet` do Flow Launcher quando for atalho global) ao adicionar ou alterar atalhos/fluxos.
  7. **Validação visual obrigatória:** sempre que uma etapa tiver componente visual (UI, tema, barra, Neovim, modal, animações), capturar screenshot real e inspecionar visualmente antes de concluir a etapa.

---

## Progresso Geral

- [x] **Etapa 1** — Runtime, `dots-doctor`, Watchdog `glazewm-daemon` & Manifesto Scoop *(Seção 2)* — **Concluída em 2026-12-30 (`25 OK | 0 WARN | 0 FAIL`, `381 passed`)**
- [x] **Etapa 2** — Neovim Gold Standard (`gitsigns`, `diffview`, `trouble`, `grapple`, `grug-far`) *(Seção 4D)* — **Concluída em 2026-12-30 (validada visualmente + `pytest` + `dots-status`)**
- [x] **Etapa 3** — CLI & Git Power Workflow (`gw` worktrees, `rgi` live-grep, `fcd`/`Ctrl+Alt+D`, `fzf-git`, `ast-grep`/`jq`/`fx`, `gitleaks` + CI) *(Seção 4E)* — **Concluída em 2026-12-30 (validada visualmente + `24 passed` + `gitleaks 0 leaks`)**
- [x] **Etapa 4** — YASB Polish (`app_icons`, badges Deep Work/Caffeine/Night Light, animação `fade`) & Automação Circadiana *(Seções 3C, 3F)* — **Concluída em 2026-12-30 (validada visualmente + `151 passed`)**
- [x] **Etapa 5** — Ergonomia Kanata (Symbol Layer layout-independente, Numpad Layer, One-Shot Shift) *(Seção 4A)* — **Concluída em 2026-12-30 (`kanata --check` OK + `16 passed` + LIFO OK)**
- [x] **Etapa 6** — GlazeWM Project Scenes, Quick Capture global (`scratchpad.md`) & Pomodoro no Deep Work *(Seções 4B, 4F — 0 MB RAM idle, validado visualmente + `37 passed` + `24 OK | 0 FAIL`)*
- [x] **Etapa 7** — Control Center Unificado (Flow Control Center Bento + SMTC Album Art + sliders Volume/DDC-CI/Night Light, 0 MB RAM idle) & Transição DirectComposition estilo `swww` *(Seções 3B, 3D — validado visualmente + C#/pytest + `dots-doctor`)*
- [x] **Etapa 8** — Secret Management CLI (`age` v1.4 PQ + `sops` + `chezmoi`/`pwsh`), Backup 3-2-1 cifrado (`restic` / `dots-backup`) & Multi-Máquina opt-in (`Atuin E2EE` / `Syncthing` / `Tailscale` — 0 MB RAM idle) *(Seções 4C, 4G — concluída em 2026-12-30)*

---

## Detalhamento das Etapas

### Etapa 1 — Runtime, `dots-doctor`, Watchdog `glazewm-daemon` & Manifesto Scoop
**Origem:** Seção 2 (Achados empíricos no runtime) — **CONCLUÍDA (2026-12-30)**

- [x] **1.1** Investigar causa da queda do `glazewm-daemon.exe`: causa raiz descoberta — `Build-GlazeHelperViaScript` usava `Start-Process` ao reiniciar após rebuild, herdando o Windows Job Object (`KILL_ON_JOB_CLOSE`) de subshells/agentes efêmeros (matando o daemon silenciosamente sem log ao fechar a sessão) + fallback `send.c` subia `glazewm-window-animations.exe` órfão que travava o módulo hosted em `idle`. Corrigido em `run_onchange_after_sync-extra-themes.ps1.tmpl` (detach via `glazewm command shell-exec`) e em `home/dot_glzr/daemon/src/Program.cs` (log global de exceções, `StopOrphanedStandaloneModules` no startup, `AllModules` com 9 módulos e `--status` validando PID vivo).
- [x] **1.2** Corrigir falso-positivo em `scripts/dots-doctor.ps1`: valida `$stObj.pid` contra processos `glazewm-daemon` vivos, adiciona check `glazewm-watchdog` e detecção de `Orphan Helpers`, com teste automatizado `test_dots_doctor_detects_stale_daemon_pid`.
- [x] **1.3** Implementar watchdog puro-C `home/dot_glzr/daemon/src/watch.c` → `glazewm-daemon-watch.exe` (`WaitForMultipleObjects`, 0% CPU idle, backoff exponencial `1s..15s`, circuit breaker, parada limpa via `glazewm-daemon.exe --stop`), integrado ao `build.ps1`, `glazewm/config.yaml.tmpl`, `tacky-borders`, Windhawk exclusions e `run_onchange_after_sync-extra-themes.ps1.tmpl`.
- [x] **1.4** Ajustar intervalo do trimmer de memória no daemon para 3 min (`180000ms`) e validar RAM pós-trimmer.
- [x] **1.5** Sincronizar `home/dot_config/scoop/packages.json` (+ `bootstrap.ps1` e `README.md`) com `main/jq` e `main/poppler` (53 pacotes).
- [x] **1.6** Testes atualizados (`RunTests.cs`, `test_hyprland_wm_setup.py`, `test_dotfiles_sync.py`) e validados: C# OK, `sync_palette.py --check` 0 drift, `381 passed` no `pytest`, `dots-doctor -Deep` = `25 OK | 0 WARN | 0 FAIL`.

---

### Etapa 2 — Neovim Gold Standard
**Origem:** Seção 4D (`home/AppData/Local/nvim/`) — **CONCLUÍDA (2026-12-30)**

- [x] **2.1** Adicionar `lewis6991/gitsigns.nvim` (`lua/plugins/gitsigns.lua`: `]h`/`[h`, `<leader>gs/gr/gS/gu/gp/gb/gB`, `ih`) integrado ao `lua/palette.lua` + ajuste de `signcolumn=yes:1` em `lua/options.lua` (detectado no teste visual — sem right-shift e com gutter Git visível).
- [x] **2.2** Adicionar `sindrets/diffview.nvim` (`lua/plugins/diffview.lua`: `<leader>gd/gD/gh/gH`, `diff3_mixed`) integrado ao `lua/palette.lua`.
- [x] **2.3** Adicionar `folke/trouble.nvim` (`lua/plugins/trouble.lua`: `<leader>xx/xX/xs/xr/xq/xl`) com fundo transparente adaptativo (`p.transparent`) validado visualmente sobre o Acrylic do WezTerm.
- [x] **2.4** Adicionar `cbochs/grapple.nvim` (`lua/plugins/grapple.lua`: `scope = "git_branch"`, `<leader>ha/hl/hn/hp`, `<leader>1..5`) + badge `󰛢 N` condicional na lualine (`lua/plugins/statusline.lua`).
- [x] **2.5** Adicionar `MagicDuck/grug-far.nvim` (`lua/plugins/grug-far.lua`: `<leader>sr/sw/sf`) com highlight groups do `lua/palette.lua`.
- [x] **2.6** Grupos registrados no `which-key.lua`, `lazy-lock.json` sincronizado, guias atualizados (`Desktop\shortcuts\neovim_shortcuts.txt` e `Desktop\como_usar\neovim_como_usar.txt`), skill atualizada, testes em `scripts/test_setup_upgrades.py` (`5 passed`), `sync_palette.py --check` (0 drift) e validação visual real de todos os 5 plugins.

---

### Etapa 3 — CLI, Git Worktrees, FZF Turbo & Segurança Git
**Origem:** Seção 4E (`home/readonly_Documents/WindowsPowerShell/`, `packages.json`, `.github/workflows/ci.yml`) — **CONCLUÍDA (2026-12-30)**

- [x] **3.1** Instalados via Scoop e versionados em `packages.json`, `bootstrap.ps1`, `README.md` (56 pacotes), Windhawk exclusions, Carapace e `dots-doctor.ps1` (20/20 ferramentas): `ast-grep` (0.51.4), `fx` (40.0.2), `gitleaks` (8.30.1) e `jq` (1.8.2).
- [x] **3.2** Criada função `gw` (Git Worktree Manager fuzzy via `fzf`: `gw`, `gw -Add <branch> [-Base]`, `gw -Remove [-Force]`, `-Dev` aba+split 35% WezTerm, `-NewWindow` janela isolada) em `Microsoft.PowerShell_profile.ps1`.
- [x] **3.3** Adicionados `rgi` (`Ctrl+Alt+F` — live `rg` + `fzf` + preview `bat --highlight-line` abrindo na linha exata no `nvim` ou `-Code`), `fcd` (`Ctrl+Alt+D` — fuzzy `cd` na subárvore, respeitando `Alt+C` reservado ao GlazeWM) e helpers `fzf-git`: `fgb` (branches), `fgl` (commits + `delta` + cópia de hash) e `fgs` (stashes + `delta` + `-Pop`/`-Apply`/`-Drop`).
- [x] **3.4** Criados `.gitleaks.toml` (allowlist estreita de 4 falsos positivos verificados — 0 leaks no scan completo de 7.46 MB), hook `.githooks/pre-commit` ativado via `git config core.hooksPath .githooks` e step `gitleaks` em `.github/workflows/ci.yml`.
- [x] **3.5** Atualizados `Desktop\shortcuts\terminal_shortcuts.txt`, `Desktop\como_usar\powershell_fzf_zoxide_como_usar.txt`, `Desktop\como_usar\git_delta_como_usar.txt`, Flow Launcher `KeybindCheatsheet`, skill `terminal-editors-apps.md`, `scripts/test_terminal_workflow.py` (`24 passed`), `sync_palette.py --check` (0 drift), `dots-doctor -Deep` (20/20 CLIs) e validação visual real do `rgi` no WezTerm.

---

### Etapa 4 — YASB Polish & Automação Circadiana
**Origem:** Seções 3C, 3F (`home/dot_config/yasb/`, `scripts/`) — **CONCLUÍDA (2026-12-30)**

- [x] **4.1** Avaliado `app_icons` no `glazewm_workspaces` e revertido por decisão visual do usuário (YASB renderiza HICONs bitmap coloridos que destoavam da estética monocromática Nerd Font e aumentavam a altura da pílula); mantidas pílulas minimalistas `28×28`.
- [x] **4.2** Habilitado `media.show_thumbnail: true` + `thumbnail_edge_fade: true` e criado widget condicional `status_badges` (`home/dot_config/yasb/status_badges.py`, `hide_empty: true` em `exec_options`) exibindo `󰒲 FOCUS` / `󰅶 CAFF` / `󰖔 <K>K` somente quando ativos + suporte a Caffeine (`~/.glzr/idle-daemon/caffeine.enabled`) no `idle-daemon`, atalho `Alt+Shift+I` no GlazeWM e função `caffeine` no PowerShell.
- [x] **4.3** Habilitada animação suave `fade` (`150ms`) na barra YASB (mantendo `blur_effect.enabled: false` no container transparente da barra para não borrar os vãos entre pílulas, e preservando blur nos 8 popups + opacidade adaptativa `glass`/`solid`).
- [x] **4.4** Criada automação circadiana opt-in `scripts/circadian_theme.ps1` + função `circadian` no PowerShell (`-Status`, `-Apply`, `-Install`, `-Uninstall`, `-DryRun`, config local `~/.config/colors/circadian.local.json`).
- [x] **4.5** Atualizados `palette_specs.json`, `Desktop\shortcuts\glazewm_shortcuts.txt`, `Desktop\como_usar\kanata_yasb_como_usar.txt`, Flow Launcher `KeybindCheatsheet`, skill `wm-and-input.md`, `test_yasb_setup.py` + `test_p2_atmosphere.py` (`151 passed`), `yasb.log` 0 erros e inspeção visual da barra 1920×64 aprovada.

---

### Etapa 5 — Ergonomia Kanata
**Origem:** Seção 4A (`home/AppData/Roaming/kanata/kanata.kbd`) — **CONCLUÍDA (2026-12-30)**

- [x] **5.1** Implementada **Symbol Layer** ergonômica segurando `Tab` (`tap-hold-release 200 200`) usando `(unicode ...)` (`KEYEVENTF_UNICODE`) para funcionar 100% igual em ABNT2 (`00010416`) e US-Intl (`00020409`) sem dead keys: mão direita `HJKL;=-(){}`, `YUIOP=_[]=+`, `NM,.=`~|\`; mão esquerda `QWERT=^&*<>`, `ASDFG=!@#$%`. Mantidos `process-unmapped-keys no` e ordem LIFO `mousemaster`/`espansod` → `kanata`.
- [x] **5.2** Adicionada **Numpad Layer** sob a mão direita segurando `Caps + Space` (`UIO=789`, `JKL=456`, `M,.=123`, `N=0`, `H=.`, `P=+`, `;=-`, `Y=*`).
- [x] **5.3** Adicionado **One-Shot Left Shift** (`(tap-hold-release 0 180 (one-shot-press 800 lsft) lsft)`): toque rápido capitaliza a próxima tecla sem segurar Shift; segurar mantém comportamento 100% normal para `Alt+Shift`, `Ctrl+Shift` e seleções.
- [x] **5.4** Validado pelo parser real `kanata_windows_tty_winIOv2_x64.exe --check` (integrado ao `test_hyprland_wm_setup.py`), comentários `;; ... -> ...` atualizados para o plugin `KeybindCheatsheet` (`kb`), atualizados `Desktop\shortcuts\glazewm_shortcuts.txt`, `Desktop\como_usar\kanata_yasb_como_usar.txt` e skill `wm-and-input.md`.

---

### Etapa 6 — Project Scenes, Quick Capture & Pomodoro (Zero Idle Overhead)
**Origem:** Seções 4B, 4F (`dot_glzr/flow/`, `yasb/`, `glazewm/`, `PowerShell`) — **CONCLUÍDA (2026-12-30)**

- [x] **6.1** ~~Persistência de sessões estilo tmux/WSL~~ *(cancelado pelo usuário em 2026-12-30 — evitar daemon/WSL consumindo recursos em idle)*.
- [x] **6.2** **Project Scene / Layout Launcher** no `glazewm-flow` (`home/dot_glzr/flow/scenes.json` + `glazewm-flow.exe scene <dev|review|study>` + função `scene` com seletor fuzzy `fzf` no PowerShell): posiciona apps/terminais nos workspaces declarados com 1 comando (0 MB RAM em idle).
- [x] **6.3** **Quick Capture global** (`home/dot_glzr/flow/src/QuickCaptureForm.cs`, `glazewm-flow.exe capture`, atalho `Alt+Shift+G`): modal C# frameless `580×118` palette-synced + corners-synced que captura janela ativa + nota e grava `- [YYYY-MM-DD HH:mm] (<ctx>) <nota>` em `~/Documents/scratchpad.md` (0 MB RAM em idle, validado visualmente).
- [x] **6.4** **Pomodoro / Focus Timer** integrado ao Deep Work (`Alt+Shift+X` inicia 25m) e `pomo [25|50|stop|status]` no PowerShell, exibindo contagem regressiva na pílula `status_badges` da YASB (`󰒲 FOCUS 25m` / `󰔟 DONE` + clique do meio para parar + notificação toast única ao concluir, validado visualmente).

---

### Etapa 7 — Control Center Unificado & Transição Estilo `swww`
**Origem:** Seções 3B, 3D (`home/dot_glzr/`, `scripts/`) — **CONCLUÍDA (2026-12-30)**

- [x] **7.1** **Flow Control Center** Bento Drawer unificado (`home/dot_glzr/control-center/`, `glazewm-control-center.exe`, `Alt+Shift+O` ou clique do meio no relógio da YASB — **0 MB RAM em idle**, single-instance toggle, palette-synced via `~/.glzr/osd/theme.json` + corners-synced via `corners.local.json`, navegação 100% teclado + mouse):
  - Sliders capsule inline: Volume (Core Audio + Mute), Brilho DDC/CI (+ WMI fallback assíncrono), Night Light (`2700K–6500K` com `SetDeviceGammaRamp` + `nightlight.local.json`);
  - Grade Bento 2×3 de Quick Toggles (`[1]` DND, `[2]` Deep Work, `[3]` Caffeine, `[4]` Night Light, `[5]` Dark/Light, `[6]` Square/Rounded) + atalhos de cabeçalho (Paletas / Quick Capture / Power Menu);
  - Card Hero **Now Playing** via Windows SMTC nativo (`Windows.Media.winmd`) com **Album Art**, barra de progresso, transportes (`P`, `[`, `]`) e estados defensivos (*Loading* / *Empty* / *Ideal*).
- [x] **7.2** **Transição cinemática DirectComposition** (`home/dot_glzr/wallpaper-transition/`, `glazewm-wallpaper-transition.exe`, **0 MB RAM idle**) via `d3d11` + `dcomp`: modo `grow` (`IDCompositionRectangleClip` circular reveal 320ms estilo `swww`) integrado ao `scripts/apply_wallpaper.ps1` e modo `screen-fade` (crossfade GPU 260ms via `IDCompositionEffectGroup.SetOpacity` + `--signal-reveal`) integrado ao `scripts/switch_palette.ps1`.
- [x] **7.3** Testes automatizados C# + `pytest` (`test_hyprland_wm_setup.py`), hashes SHA-256 registrados em `run_onchange_after_sync-extra-themes.ps1.tmpl`, exclusões em GlazeWM/tacky-borders/Windhawk, guias (`Desktop\shortcuts\`, `Desktop\como_usar\`, Flow `KeybindCheatsheet`) e skill atualizados, e validação visual real (`control_center_etapa7_demo_v2.png` + live).

---

### Etapa 8 — Secret Management, Sync Multi-Máquina, Backup 3-2-1 & Rede
**Origem:** Seções 4C, 4G (`chezmoi`, `mise`, `scripts/`, `PowerShell`) — **CONCLUÍDA (2026-12-30)**

- [x] **8.1** **Secret Management CLI local-first (`age` 1.4.0 PQ + `sops` 3.13.3)**: instalados via Scoop e versionados em `packages.json` (59 pacotes), `bootstrap.ps1`, `README.md`, Windhawk exclusions e `dots-doctor.ps1` (23/23 CLIs). Chave pessoal gerada em `~/.config/sops/age/keys.txt` com ACL restrita ao usuário, script `scripts/secret_tools.ps1` + funções `secret-init`/`secret-status`/`secret-edit`/`secret-run` + `$env:SOPS_AGE_KEY_FILE` no perfil PowerShell + suporte condicional `encryption = "age"` em `home/.chezmoi.toml.tmpl`.
- [x] **8.2** **Atuin Sync E2EE opt-in**: preservado padrão 100% offline local-first (`home/dot_atuin/config.toml`), com ativação/desativação em 1 comando via `dots-sync-tools -Action EnableAtuinSync|DisableAtuinSync`.
- [x] **8.3** **Backup 3-2-1 cifrado (`restic` 0.20.0)**: criado `scripts/backup_dots.ps1` + função `dots-backup` (`-Init`, `-Run` com retenção GFS `7d/4w/6m`, `-Status`, `-Restore`, `-InstallSchedule`/`-UninstallSchedule`) cobrindo `scratchpad.md`, `*.local.json`, `scenes.json` e `~/.ssh/config` com config local ACL-restrita (`~/.config/backup/restic.local.json`, 0 MB RAM idle).
- [x] **8.4** **Syncthing & Tailscale opt-in + Guia didático**: criado `scripts/multi_machine.ps1` (`dots-sync-tools`) para instalar Syncthing/Tailscale sob demanda sem daemons residentes hoje, criado guia didático `Desktop\como_usar\seguranca_backup_sync_como_usar.txt`, atualizados `Desktop\shortcuts\terminal_shortcuts.txt`, skill `terminal-editors-apps.md` e suíte `scripts/test_etapa8_security_backup.py`.

---

## Itens Cancelados

- ~~Integração do Obsidian ao `palette.yaml` (`palette-sync.css`)~~ — cancelado pelo usuário em 2026-12-30 (Obsidian não utilizado).
- ~~Quick Capture para vault do Obsidian~~ — redirecionado para `~/Documents/scratchpad.md` na Etapa 6.3.
- ~~Gravação de tela / GIF keyboard-first (`wf-recorder` / `ffmpeg` / pílula `● REC`)~~ — cancelado pelo usuário em 2026-12-30.
- ~~Sessões persistentes estilo tmux / WSL com daemon residente em idle~~ — cancelado pelo usuário em 2026-12-30.
