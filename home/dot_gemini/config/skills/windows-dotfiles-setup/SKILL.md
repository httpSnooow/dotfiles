---
name: windows-dotfiles-setup
description: >-
  Complete context, architecture, paths, invariants, and runbooks for the user's
  Windows 11 keyboard-first setup managed by chezmoi/dotfiles. Use this skill
  BEFORE exploring files whenever the user asks about, debugs, customizes, or
  adds anything related to: chezmoi, dotfiles, color palettes/themes
  (palette.yaml, Gruvbox Dark, Coastal Meadow, Rosé Pine Nebula, sync_palette.py),
  GlazeWM, GlazeWM daemons (focus-trail, auto-tiling, smart-focus, scratchpad,
  window-animations, power-menu), YASB, tacky-borders, WezTerm,
  PowerShell, Starship, Fastfetch, btop, bat, yazi, lazygit, lazydocker, gh-dash,
  posting, Flow Launcher, Kanata, Meh, mousemaster, AutoHideMouseCursor, CopyQ,
  Flameshot, QuickLook, Windhawk, PowerToys, Windows Terminal, Windows Themes or
  Bibata cursor, VS Code / Antigravity IDE / Cursor configs (custom.css,
  smear-cursor.js), Neovim, Zen Browser (Nebula/Vimium), Discord/Vencord, mpv,
  yt-dlp, Sioyek, Espanso, Scoop, Codex CLI, or Antigravity CLI customization.
---

# Windows 11 Dotfiles & Setup (`chezmoi`)

Contexto operacional completo do ambiente Windows 11 keyboard-first do usuário. Carregue esta skill no turno 1 para ir direto aos arquivos fonte corretos sem varrer `$HOME` ou redescobrir a arquitetura.

## 1. Estrutura do Repositório

- **Repo raiz (Git):** `$HOME\.local\share\chezmoi`
- **Chezmoi source root (`.chezmoiroot` → `home/`):** `$HOME\.local\share\chezmoi\home` (`chezmoi source-path`)
- **Layout:**
  - `home/` — arquivos gerenciados diretamente no `$HOME`, hooks modulares em `home/.chezmoiscripts/` (`05_install-packages`, `10_deploy-extras`, `20_build-glzr`, `30_sync-os-themes`, `zz98_apply-palette`, `zz99_apply-corners`), templates compartilhados em `home/.chezmoitemplates/` (`ide-shared-settings.json.tmpl` + 6 módulos `powershell/*.ps1`), `.chezmoiignore` condicional para forks e perfil `work` (`include_personal_ai_rules` + `profile`) e assets/binários declarativos com SHA-256 em `home/.chezmoiexternal.toml.tmpl` (`assets-v1`, `tacky-borders`, `mousemaster`)
  - `tools/` — 15 projetos nativos C#/C do GlazeWM em `tools/glzr/` (`src/`, `tests/`, `build.ps1`), compilados para `$HOME\.glzr\` via `20_build-glzr.ps1.tmpl` (com `glob` dinâmico em `src/*`), além de `tools/copyq/copyq-geom.c`
  - `extras/` — configs que moram fora de `$HOME` (perfil portável `extras/zen/profile/`, Scoop persist, WinGet, LocalAppData, ProgramData, Registry)
  - `scripts/` — motor de paletas (`sync_palette.py`, pacote `palette_targets/{core,spec_apps,apps,windows_os}.py`, `palette_specs.json`, `palette_lib.py`, `palette_specgen.py`), verificadores (`verify_templates.py`, `verify_e2e_apply.py`, `lint_powershell.ps1`, `run_csharp_tests.py`) e geradores de assets/social-preview
  - `scripts/media/` — captura, gravação, áudio e publicação do showcase. Os comandos antigos em `scripts/` encaminham para essa pasta.
  - `tests/` — suíte `pytest` com domínios `bootstrap/`, `desktop/`, `glzr/` e `media/`, além dos testes compartilhados na raiz.
  - `bootstrap.ps1` — provisionamento modular em user-space (`-DryRun`, `-LockedPackages`, `-SkipPackages`, `-SkipExtras`, `-SkipExtensions`, `-RunAdminSetup`, `-RepoUrl`)
  - `justfile` + `pyproject.toml` + `.PSScriptAnalyzerSettings.psd1` + `docs/{architecture,troubleshooting}.md` + `docs/adr/` + `SECURITY.md` + `CODE_OF_CONDUCT.md` + `CONTRIBUTING.md` + `CHANGELOG.md` + `LICENSE` (MIT)
  - `README.md` — inventário público, keybindings e instruções de restore manual

## 2. Invariantes Críticos (Regras de Ouro)

1. **Nunca edite apenas o arquivo deployado em `$HOME` ou `scoop\persist`.** Sempre edite a fonte em `home/`, `tools/glzr/` ou `extras/` e aplique via `dots-apply` / `chezmoi apply -v` (exceto quando o usuário pedir explicitamente um teste rápido temporário).
2. **Hooks modulares em `home/.chezmoiscripts/` usam hashes SHA-256 explícitos:**
   - Estado salvo em `%LOCALAPPDATA%\chezmoi-theme-sync\state.json`.
   - O hook 20 lê `tools/glzr/components.json` e detecta fontes em `tools/glzr/<proj>/src/*` via `glob`. Preserve as chaves de cache. Para novos módulos hospedados, atualize também o registro C# e valide com `pytest -q tests/glzr` e `just test-cs`.
   - O hook 10 usa `tree-hash` para o perfil do Zen, o plugin KeybindCheatsheet, mpv e Sioyek. Nos demais destinos de `extras/`, registre o hash no hook 10 ou 30.
   - `dots-status` inclui hooks condicionais pendentes e ignora os dois overlays permanentes. O perfil `work` preserva o Vencord existente e pula sua instalação, configuração e atualização visual.
3. **Arquivos em `home/.chezmoiignore` são intencionalmente ignorados no apply:**
   - `AppData/Roaming/{Code,Antigravity IDE}/User/extensions.json`
   - `.claude/settings.json`, `.config/scoop/config.json`, `AppData/Roaming/Vencord/settings/settings.json`
4. **Nomes de slot de tema (`rose-pine-nebula.*` / `Rose Pine Nebula.*`) são fixos por design.**
   - Mesmo com a paleta ativa em `gruvbox-dark` ou `coastal-meadow`, vários targets mantêm o nome de arquivo/esquema `rose-pine-nebula` como slot estável cujo *conteúdo* é sobrescrito por `sync_palette.py`. Não renomeie esses arquivos sem atualizar `palette_specs.json`, `palette_targets.py`, `run_onchange_after` e os testes.
5. **Cores vêm do SSOT (`palette.yaml`).**
   - Nunca altere hex manualmente em arquivos gerenciados por `palette_specs.json` sem rodar `python scripts/sync_palette.py --check` (ou `--respec <rel>` se adicionou/removeu literais de cor).
6. **Legados removidos:** `komorebi` e `zebar` foram descontinuados e removidos (substituídos por **GlazeWM + YASB Reborn**). Não proponha ou procure configs deles.
7. **CopyQ em sessão elevada:** se `chezmoi apply` rodar como Admin, o tema do CopyQ é pulado; aplicar em PowerShell normal com `& "$HOME\.config\copyq\apply.ps1"`.

8. **Versões de pacotes.** Ao alterar os manifestos do Scoop ou WinGet, atualize `home/dot_config/packages/windows.lock.json`. Para conferir o perfil salvo, use `.\scripts\restore-packages.ps1 -ProfileName personal` ou `work`. O código 2 indica pacotes ausentes. A instalação exige `-Install` ou `bootstrap.ps1 -LockedPackages`. Consulte a seção 9 de `docs/troubleshooting.md` para recuperação.

## 3. Mapa Rápido: Domínio → Fonte ↔ Runtime

| Domínio / App | Fonte no chezmoi | Runtime / Destino | Sync | Referência |
| :--- | :--- | :--- | :--- | :--- |
| **Paletas (SSOT)** | `home/dot_config/colors/palette.yaml` + `palettes/` + `scripts/{sync_palette.py,switch_palette.ps1}` | `~/.config/colors/` (+ untracked `wallpapers.local.json`) + ~50 targets + 13 SVGs | `Alt+Shift+T` / `switch_palette.ps1` / `sync_palette.py` → `chezmoi apply` | [palettes.md](./references/palettes.md) |
| **Bordas (Square ↔ Rounded)** | `scripts/sync_corners.py` + `home/run_after_99_apply-corners.ps1.tmpl` | Untracked `~/.config/colors/corners.local.json` + runtime overlay (`$HOME`, Scoop, `%LOCALAPPDATA%\chezmoi-theme-sync\windhawk-theme.runtime.json`) | Modal `Alt+Shift+T` (pill clicável / `Ctrl+B` → zero dirt no `git status` + hot-reload 2 fases) | [wm-and-input.md](./references/wm-and-input.md) |
| **GlazeWM** | `home/dot_glzr/glazewm/config.yaml.tmpl` | `~/.glzr/glazewm/config.yaml` | `chezmoi` | [wm-and-input.md](./references/wm-and-input.md) |
| **15 Daemons/Helpers GlazeWM** | `tools/glzr/*` (`src/`, `tests/`, `build.ps1`) + configs runtime em `home/dot_glzr/*` | `~/.glzr/<daemon>/*.exe` | `chezmoi` + `20_build-glzr.ps1.tmpl` (`csc.exe` / C) | [wm-and-input.md](./references/wm-and-input.md) |
| **YASB Reborn** | `home/dot_config/yasb/{config.yaml,styles.css}` | `~/.config/yasb/` (exe: `C:\Program Files\YASB\yasb.exe`) | `chezmoi` | [wm-and-input.md](./references/wm-and-input.md) |
| **tacky-borders** | `home/dot_config/tacky-borders/config.yaml` | `~/.config/tacky-borders/` (exe: `~/.glzr/tacky-borders/`) | `chezmoi` | [wm-and-input.md](./references/wm-and-input.md) |
| **Kanata** | `home/AppData/Roaming/kanata/kanata.kbd` | `%APPDATA%\kanata\kanata.kbd` (WinGet `kanata_windows_gui_winIOv2_x64.exe`) | `chezmoi` | [wm-and-input.md](./references/wm-and-input.md) |
| **mousemaster** | `home/dot_config/mousemaster/mousemaster.properties` | `~/.config/mousemaster/` (exe: `~/.local/bin/mousemaster/`) | `chezmoi` | [wm-and-input.md](./references/wm-and-input.md) |
| **Flow Launcher** | `extras/flow-launcher/{Themes,Settings,Plugins}` | `~/scoop/persist/flow-launcher/UserData/` | `run_onchange` | [wm-and-input.md](./references/wm-and-input.md) |
| **CopyQ / Flameshot** | `home/dot_config/copyq/` · `home/AppData/Roaming/flameshot/flameshot.ini.tmpl` | `~/.config/copyq/` (Scoop) · `%APPDATA%\flameshot\` | `chezmoi` + `apply.ps1` | [wm-and-input.md](./references/wm-and-input.md) |
| **PowerToys / CmdPal** | `extras/powertoys/` | `%LOCALAPPDATA%\Microsoft\PowerToys` · MSIX `Microsoft.CommandPalette*` | `run_onchange` | [wm-and-input.md](./references/wm-and-input.md) |
| **Windhawk** | `extras/windhawk/{windhawk-ctl.ps1,setup-windhawk-ctl-acl.ps1,apply-windhawk-theme.ps1,apply-performance-exclusions.ps1,userprofile.json,mods-settings.reg}` | `C:\ProgramData\Windhawk\` + `HKLM\SOFTWARE\Windhawk\Engine\{Mods,Settings}` | **Zero-UAC (`windhawk-ctl.ps1` + `apply-windhawk-theme.ps1`)** após 1x Admin ACL | [wm-and-input.md](./references/wm-and-input.md) |
| **Themes, Font, Lock & Menus** | `extras/windows-themes/` (`windows-theme.json`, `Custom.theme`, `apply-windows-theme.ps1`, `apply-bibata-cursor.ps1`, `apply-inter-font.ps1`, `apply-lockscreen-theme.ps1`, `setup-phase3-admin.ps1`, Niivu AYU NA) · `extras/nilesoft-shell/imports/theme.nss` | `HKCU` Accent/Dark-Light/Win32/Metrics/Wallpaper/LockHygiene · `%LOCALAPPDATA%\Microsoft\Windows\Fonts` (`Inter`) · `%ProgramData%\chezmoi-theme-sync\{msstyles,lockscreen}` · `C:\Program Files\Nilesoft Shell\imports\theme.nss` | `sync_palette` + `switch_palette` / `sync_corners` / `run_onchange` (`wintheme`, `nilesoft`) | [wm-and-input.md](./references/wm-and-input.md) |
| **WezTerm & WT** | `home/dot_wezterm.lua` · `extras/windows-terminal/settings.json` | `~/.wezterm.lua` · MSIX `Microsoft.WindowsTerminal*` | `chezmoi` / `run_onchange` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **PowerShell 5.1 / 7** | `home/.chezmoitemplates/powershell/{10..60}-*.ps1` + `home/readonly_Documents/{PowerShell,WindowsPowerShell}/` | `~/Documents/{PowerShell,WindowsPowerShell}/` | `chezmoi` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **CLI & TUIs** | `home/dot_config/{starship.toml,bat,fastfetch,gh-dash,posting}`, `AppData/{Local/lazygit,Roaming/{yazi,lazydocker}}`, `extras/{btop,mpv,yt-dlp,sioyek}` | `$HOME`, Scoop persist, WinGet (`btop` multi-path) | `chezmoi` / `run_onchange` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **VS Code / Agy IDE / Cursor** | `home/.chezmoitemplates/ide-shared-settings.json.tmpl` + `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/` + `home/dot_config/vscode/` | `%APPDATA%\{Code,Antigravity IDE,Cursor}\User\` + `~/.config/vscode/` | `chezmoi` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **Neovim** | `home/AppData/Local/nvim/` (incl. `init_vscode.lua`, gerado `lua/palette.lua`) | `%LOCALAPPDATA%\nvim\` | `chezmoi` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **AI CLIs (Agy/Codex/Claude)** | `home/dot_gemini/`, `home/dot_agy-powerline/`, `extras/agy-plugins/`, `home/dot_codex/`, `home/dot_claude/` | `~/.gemini/`, `~/.agy-powerline/`, `~/.codex/` (`config.toml` patched by hook) | `chezmoi` + `run_onchange` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **Zen Browser** | `extras/zen/profile/` + `home/dot_config/zen/` + `extras/zen/apply-zen-spaces.py` | `%APPDATA%\zen\Profiles\*.Default*` | `chezmoi` + `run_onchange` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |
| **Discord (Vencord)** | `home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css` | `%APPDATA%\Vencord\themes\` (settings via `bootstrap.ps1`) | `chezmoi` / `bootstrap` | [terminal-editors-apps.md](./references/terminal-editors-apps.md) |

## 4. Documentação Detalhada Sob Demanda (`references/`)

Leia apenas a referência relevante para a tarefa atual:
- **Paletas, cores, novos temas, SVGs, `sync_palette.py`:** [references/palettes.md](./references/palettes.md)
- **GlazeWM, daemons C#/C, YASB, tacky-borders, Kanata/Meh, mousemaster, Flow Launcher, CopyQ, Windhawk:** [references/wm-and-input.md](./references/wm-and-input.md)
- **WezTerm, PowerShell, TUIs (`btop`, `yazi`, `bat`, etc.), VS Code/Cursor/Agy/Neovim, AI CLIs, Zen Browser, Vencord, mpv/Sioyek:** [references/terminal-editors-apps.md](./references/terminal-editors-apps.md)

## 5. Comandos de Validação Padrão

Execute a partir de `$HOME\.local\share\chezmoi`:

```powershell
# Pipeline completo de validação (paletas, pytest, 15 C#, templates, E2E apply, gitleaks)
just check

# Validar sincronia de paletas sem escrever
python scripts/sync_palette.py --check

# Rodar testes Python e C# (15 suítes)
pytest -q
python scripts/run_csharp_tests.py

# Conferir status real (filtrando paleta/cantos locais), aplicar e diagnosticar runtime vivo
dots-status   # ou: scripts/dotfiles-sync.ps1 -Action Status
dots-apply    # ou: scripts/dotfiles-sync.ps1 -Action Apply (-VerboseApply / -Force)
dots-doctor   # ou: scripts/dots-doctor.ps1 (-Deep / -Json) — 9 módulos daemon, LIFO, ACLs, RAM, SSH signing

# Status Git do repositório de dotfiles
git -C "$HOME\.local\share\chezmoi" status
```

## 6. Auto-Manutenção desta Skill

Ao concluir qualquer alteração estrutural no setup (novo app rastreado, novo daemon, novo target de paleta, mudança de runtime Scoop/WinGet, ou novo bug/invariante resolvido), atualize a seção correspondente em `SKILL.md` ou `references/*.md` no mesmo fluxo para evitar drift.
