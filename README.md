<!-- ═══════════════════════════════════════════════════════════════════
     Hero — Terminal Dossier (Gruvbox Dark / Coastal Meadow / Rosé Pine × Nebula)
     ═══════════════════════════════════════════════════════════════════ -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/hero-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/hero-light.svg" />
    <img src="./assets/hero-dark.svg" alt="dotfiles — Windows 11 · Gruvbox Dark · Keyboard-First" width="860" />
  </picture>
</p>

<!-- ═══════════════════════════════════════════════════════════════════
     Philosophy & Core Pillars
     ═══════════════════════════════════════════════════════════════════ -->
Minimal, keyboard-first **Windows 11** environment built around a single multi-palette color source of truth ([`palette.yaml`](./home/dot_config/colors/palette.yaml) — active preset: **Gruvbox Dark**, switchable to **Coastal Meadow** or **Rosé Pine × Nebula**) and managed reproducibly with **chezmoi** (`.chezmoiroot` → [`home/`](./home/)) + **Scoop** + **winget**.  
Every surface — tiling WM, status bar, terminal, shell, editors, browser, chat, media, and AI CLI — speaks the same visual language with zero chrome clutter.

<p align="left">
  <img src="https://img.shields.io/badge/OS-Windows_11-282828?style=flat-square&logo=windows11&logoColor=1d2021&labelColor=83a598" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Managed_with-chezmoi-282828?style=flat-square&logo=git&logoColor=1d2021&labelColor=fe8019" alt="chezmoi" />
  <img src="https://img.shields.io/badge/WM-GlazeWM_%2B_YASB-282828?style=flat-square&labelColor=d3869b" alt="GlazeWM + YASB" />
  <img src="https://img.shields.io/badge/Palette-Gruvbox_Dark-282828?style=flat-square&labelColor=fabd2f" alt="Gruvbox Dark" />
</p>

---

## Environment

<p align="center">
  <a href="./home/dot_wezterm.lua"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/terminal-shell-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/terminal-shell-light.svg" /><img src="./assets/layers/terminal-shell-dark.svg" alt="terminal-shell — WezTerm, PowerShell 7, Starship, Fastfetch &amp; CLI" width="48.8%" /></picture></a>&nbsp;
  <a href="./home/dot_config/vscode/custom.css"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/editors-ai-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/editors-ai-light.svg" /><img src="./assets/layers/editors-ai-dark.svg" alt="editors-ai — VS Code, Neovim, Antigravity CLI &amp; Codex" width="48.8%" /></picture></a>
</p>

<p align="center">
  <a href="./home/dot_glzr/glazewm/config.yaml.tmpl"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/wm-desktop-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/wm-desktop-light.svg" /><img src="./assets/layers/wm-desktop-dark.svg" alt="wm-desktop — GlazeWM, YASB, Flow Launcher, tacky-borders, mousemaster &amp; Windhawk" width="48.8%" /></picture></a>&nbsp;
  <a href="./home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/browser-chat-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/browser-chat-light.svg" /><img src="./assets/layers/browser-chat-dark.svg" alt="browser-chat — Zen Browser Nebula, Discord Vencord, mpv, Sioyek &amp; Git Delta" width="48.8%" /></picture></a>
</p>

---

## Color System

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/palette-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/palette-light.svg" />
    <img src="./assets/palette-dark.svg" alt="Active Color System from palette.yaml" width="860" />
  </picture>
</p>

<sub>Defined in <a href="./home/dot_config/colors/palette.yaml"><code>home/dot_config/colors/palette.yaml</code></a> with presets in <a href="./home/dot_config/colors/palettes/"><code>home/dot_config/colors/palettes/</code></a> (<code>coastal-meadow</code>, <code>gruvbox-dark</code>, <code>rose-pine-nebula</code>). Switch &amp; sync all configs, SVGs &amp; Fastfetch ghost via <a href="./scripts/sync_palette.py"><code>python scripts/sync_palette.py --use gruvbox-dark</code></a> (<code>--list-presets</code> / <code>--check</code> / <code>--diff</code>; or SVGs standalone via <a href="./scripts/generate_assets.py"><code>python scripts/generate_assets.py</code></a>), then <code>chezmoi apply</code>.</sub>

---

## Bootstrap

On a clean Windows 11 installation, run PowerShell to install Scoop, all 36 CLI/desktop packages, winget apps (`YASB Reborn`, `Kanata GUI`), standalone utilities (`tacky-borders`, `mousemaster`, `AutoHideMouseCursor`), PowerShell modules (`PSFzf` on PS 5.1 & `pwsh`), editor extensions, compile the 7 GlazeWM helpers, and apply every config via [`bootstrap.ps1`](./bootstrap.ps1):

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
irm https://raw.githubusercontent.com/httpSnooow/dotfiles/main/bootstrap.ps1 | iex
```

**Repository layout**

- [`home/`](./home/) — chezmoi source root (`.chezmoiroot`): every file deployed into `$HOME` + `run_onchange_after` build/sync hook
- [`extras/`](./extras/) — configs deployed outside `$HOME` (Flow Launcher, PowerToys, Windows Terminal, Windhawk, Windows Themes, mpv, Sioyek, yt-dlp, btop, OBS, Zen helper, agy-notify)
- [`scripts/`](./scripts/) — palette sync engine, SVG/Fastfetch generators, cleanup utility, and `pytest` verification suite

**Daily `chezmoi` workflow**

```powershell
chezmoi edit ~/.wezterm.lua                 # edit a managed file
chezmoi diff                                # preview pending changes
chezmoi apply -v                            # apply to $HOME (also rebuilds changed helpers/themes)
git -C (chezmoi source-path) add -A         # stage changes in source repo
git -C (chezmoi source-path) commit -m "chore: update config"
git -C (chezmoi source-path) push           # sync changes back to GitHub
```

<details>
<summary><strong>Manual Step-by-Step Install</strong></summary>
<br />

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
irm get.scoop.sh | iex
scoop install chezmoi
chezmoi init --apply https://github.com/httpSnooow/dotfiles.git
```

</details>

---

## Reference

<details>
<summary><strong>Full Inventory</strong> · every tracked configuration across shell, editors, WM, browser, media &amp; AI CLI</summary>
<br />

| Domain | Tool | Tracked Path(s) |
| :--- | :--- | :--- |
| **Terminal** | WezTerm | [`home/dot_wezterm.lua`](./home/dot_wezterm.lua) (`pwsh.exe`, EGL/WebGpu, plain tab bar, `file://` → `nvim -R` split) |
| **Terminal** | Windows Terminal | [`extras/windows-terminal/settings.json`](./extras/windows-terminal/settings.json) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **Prompt** | Starship | [`home/dot_config/starship.toml`](./home/dot_config/starship.toml) *(palette-synced)* |
| **Shell** | PowerShell 5.1 &amp; 7 (`pwsh`) | [`home/readonly_Documents/WindowsPowerShell/`](./home/readonly_Documents/WindowsPowerShell/) + [`home/readonly_Documents/PowerShell/`](./home/readonly_Documents/PowerShell/) (cached Starship/Zoxide, lazy `PSFzf`/`gh`/`codex` completion, `eza`, `yazi`, `lg`/`ld`/`ghd`/`api`/`pad`/`ff`) |
| **CLI &amp; TUIs** | bat / Yazi / btop / lazygit / lazydocker / gh-dash / posting / micro | `home/dot_config/bat/`, `home/AppData/Roaming/yazi/config/`, [`extras/btop/`](./extras/btop/), `home/AppData/Local/lazygit/config.yml`, `home/AppData/Roaming/lazydocker/config.yml`, `home/dot_config/gh-dash/config.yml`, `home/dot_config/posting/config.yaml` + `home/dot_local/share/posting/themes/`, `home/dot_config/micro/` |
| **Fetch** | Fastfetch | [`home/dot_config/fastfetch/`](./home/dot_config/fastfetch/) (`config.jsonc` + pixel-art `ghost.png` &amp; half-block fallback) |
| **WM &amp; Bar** | GlazeWM + YASB Reborn | [`home/dot_glzr/glazewm/config.yaml.tmpl`](./home/dot_glzr/glazewm/config.yaml.tmpl) + [`home/dot_config/yasb/`](./home/dot_config/yasb/) (`config.yaml` &amp; `styles.css`; replaces Zebar) |
| **WM Helpers** | GlazeWM C#/C Daemons | [`home/dot_glzr/`](./home/dot_glzr/) — `focus-trail`, `auto-tiling`, `smart-focus`, `scratchpad` (resident daemon + `<5ms` C trigger), `window-animations`, `power-menu`, `wezterm-launcher` *(auto-compiled on `chezmoi apply`)* |
| **WM Borders** | tacky-borders | [`home/dot_config/tacky-borders/config.yaml`](./home/dot_config/tacky-borders/config.yaml) *(active gradient border + window rules)* |
| **Navigation** | Kanata + mousemaster + AutoHideMouseCursor | [`home/AppData/Roaming/kanata/kanata.kbd`](./home/AppData/Roaming/kanata/kanata.kbd) (`Caps` tap → `Esc`, hold → `Caps`; `RShift` → `Meh`) + [`home/dot_config/mousemaster/mousemaster.properties`](./home/dot_config/mousemaster/mousemaster.properties) (Hint Grid, UI Hints, Normal Mode, Bisection Grid via `Meh`) |
| **Clipboard &amp; Capture** | CopyQ + Flameshot + QuickLook | [`home/dot_config/copyq/`](./home/dot_config/copyq/) (`rose-pine-nebula.ini`, `nebula-items.css`, `copyq-geom.c`, `apply.ps1`), [`home/AppData/Roaming/flameshot/flameshot.ini.tmpl`](./home/AppData/Roaming/flameshot/flameshot.ini.tmpl), `QuickLook` |
| **Media &amp; Docs** | mpv + yt-dlp + Sioyek | [`extras/mpv/`](./extras/mpv/) (borderless Vim-bound player), [`extras/yt-dlp/yt-dlp.conf`](./extras/yt-dlp/yt-dlp.conf), [`extras/sioyek/`](./extras/sioyek/) (Zathura-like PDF reader) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **Browser** | Zen Browser | `home/AppData/Roaming/zen/Profiles/` (`userChrome.css`, `userContent.css`, `rose-pine-nebula.css`, `rose-pine-devtools.css`, `rose-pine-web.css`, **Nebula** 15 CSS modules, 2 active Zen Mods, `containers.json`, `customKeys.json`, Betterfox `user.js.tmpl`), `home/dot_config/zen/` (`vimium-options.json`, offline `startpage/index.html`), [`extras/zen/`](./extras/zen/) (`apply-zen-spaces.py`) |
| **Editors** | VS Code / Antigravity IDE / Cursor | `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/` (`settings.json.tmpl`, `keybindings.json`, `extensions.json`) + [`home/dot_config/vscode/`](./home/dot_config/vscode/) (`custom.css` + Neovide-style `smear-cursor.js`) |
| **Editors** | Neovim | [`home/AppData/Local/nvim/`](./home/AppData/Local/nvim/) (lazy-loaded plugins, generated `palette.lua`, themed lualine &amp; Alpha dashboard, `init_vscode.lua`) |
| **Chat** | Discord (Vencord) | [`home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css`](./home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css) + idempotent settings sync via `bootstrap.ps1` |
| **AI &amp; CLI** | Antigravity / Codex / Claude / Copilot | `home/dot_gemini/` (rules, skills, hooks, `settings.json.tmpl`), [`extras/agy-plugins/agy-notify/`](./extras/agy-plugins/agy-notify/) (Windows toast on `Stop`), `home/dot_agy-powerline/`, [`home/dot_codex/`](./home/dot_codex/) (`statusline` + synced `palette-sync.tmTheme`), `home/dot_claude/settings.json`, `home/dot_github/copilot/` |
| **Git** | Git &amp; GitHub CLI | [`home/dot_gitconfig.tmpl`](./home/dot_gitconfig.tmpl) (direct `delta.exe`, `histogram`, `zdiff3`, `rerere`, `fsmonitor`), `home/dot_gitignore_global`, `home/AppData/Roaming/GitHub CLI/config.yml` |
| **Launcher** | Flow Launcher | [`extras/flow-launcher/`](./extras/flow-launcher/) (`Rose Pine Nebula.xaml`, `Alt+Space`, `Ctrl+J`/`Ctrl+K`, `Everything` engine, custom `KeybindCheatsheet` `kb` plugin) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **System** | PowerToys | [`extras/powertoys/`](./extras/powertoys/) (`settings.json`, `CmdPal`, `ColorPicker`, `TextExtractor`, `Keyboard Manager`, `FancyZones`) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **System** | Windhawk | [`extras/windhawk/`](./extras/windhawk/) (`userprofile.json` + `mods-settings.reg` — 45 mods: 22 active, 23 disabled + zero-UAC `windhawk-ctl.ps1` / `setup-windhawk-ctl-acl.ps1` + `apply-performance-exclusions.ps1` + palette-synced `windhawk-theme.json` / `apply-windhawk-theme.ps1` for `translucent-windows`, 4 WinUI XAML stylers, and `icon-resource-redirect`) |
| **System** | Windows Themes &amp; Cursors | [`extras/windows-themes/`](./extras/windows-themes/) — palette-synced native Windows theme (`apply-windows-theme.ps1`: Accent, Dark/Light, Transparency, Win32 colors, `WindowMetrics`, adaptive **Bibata-Modern-Ice/Classic** cursor) + buttonless Niivu **AYU NA** Dark/Light visual styles |
| **System** | Docker &amp; OBS Studio | `home/dot_docker/daemon.json`, [`extras/obs/`](./extras/obs/) *(manual restore)* |
| **Packages** | Scoop | [`home/dot_config/scoop/packages.json`](./home/dot_config/scoop/packages.json) (36 packages) |
| **Colors** | Global Palette | [`home/dot_config/colors/palette.yaml`](./home/dot_config/colors/palette.yaml) + [`home/dot_config/colors/palettes/`](./home/dot_config/colors/palettes/) |

</details>

<details>
<summary><strong>Keybindings</strong> · GlazeWM, mousemaster (Meh), Flow Launcher, CopyQ &amp; VS Code + Neovim</summary>
<br />

#### GlazeWM

| Shortcut | Action |
| :--- | :--- |
| `Alt + H / J / K / L` | Smart directional focus ← ↓ ↑ → *(arrows also bound)* |
| `Alt + Shift + H / J / K / L` | Animated window move/swap ← ↓ ↑ → |
| `Alt + Enter` | Launch/reveal WezTerm *(via `glazewm-wezterm-launcher`)* |
| `Alt + Shift + Q` | Close focused window |
| `Alt + ~` / `Alt + Shift + ~` | Toggle scratchpad / stash window to scratchpad `S` (`✦`) |
| `Alt + X` | Visual Power Menu (`Lock` / `Sleep` / `Reboot` / `Shutdown` / `Exit WM`) |
| `Alt + Shift + T` | Visual Palette Switcher (`rofi`-style theme picker + live preview + Wallpaper Engine + `Ctrl + B` / pill toggle for square ↔ rounded corners) |
| `Alt + F` / `Alt + T` / `Alt + Shift + Space` | Toggle fullscreen / tiling / centered floating |
| `Alt + M` / `Alt + V` / `Alt + C` | Minimize / toggle tiling direction / cycle focus |
| `Alt + R` / `Alt + U I O P` | Resize mode / step resize |
| `Alt + 1–9` / `Alt + Shift + 1–9` | Switch workspace / move window to workspace (follow) |
| `Alt + Ctrl + 1–9` | Move focused window silently to workspace 1–9 |
| `Alt + A` / `Alt + S` / `Alt + D` | Previous / next active workspace on monitor / recent workspace |
| `Alt + Shift + A / S / D / F` | Move active workspace to left / down / up / right monitor |
| `PrintScreen` / `Ctrl + PrintScreen` | Flameshot GUI region capture / full screen to clipboard |
| `Alt + Shift + R` / `W` / `P` / `E` | Reload config / redraw / pause bindings / exit GlazeWM |

#### Kanata &amp; mousemaster (`Meh = Right Shift`)

| Shortcut | Action |
| :--- | :--- |
| `Caps Lock` *(tap / hold)* | `Esc` on tap / `Caps Lock` on hold |
| `Meh + F` | Hint Grid *(2 keys → jump &amp; click; hold to drag)* |
| `Meh + Space` | UI Hints *(Vimium-style overlay on active window controls)* |
| `Meh + M` | Normal Mode *(HJKL cursor, `a`/`d` speed, `m/,/.` clicks, `r/e/w/t` scroll, `v` drag, hold `F1` cheatsheet)* |
| `Meh + G` | Bisection Grid *(quadrants `u/i/j/k`)* |
| `Meh + S` / `Meh + ;` | Jump between monitors / cursor position history |

#### CopyQ (`Alt + Shift + V`)

| Shortcut | Action |
| :--- | :--- |
| `Alt + Shift + V` | Toggle frameless Nebula clipboard panel *(anchored near cursor via `copyq-geom.c`)* |
| `j / k` / `/` / `F8` | Navigate / search / toggle item preview |
| `Enter` / `Ctrl + Shift + Enter` | Paste / paste as plain text |

*(After applying dotfiles, run `& "$HOME\.config\copyq\apply.ps1"` once in a non-elevated PowerShell session if `chezmoi apply` ran elevated.)*

#### VS Code + Neovim (`init_vscode.lua`, `<leader> = Space`)

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + H / J / K / L` | Navigate editor splits (Normal/Visual) |
| `<leader>vs` / `<leader>hs` / `<leader>wc` | Split right / split down / close active editor |
| `<leader>ff` / `<leader>fg` / `<leader>fs` | Quick Open / Find in Files / Go to Symbol |
| `<leader>rn` / `<leader>ca` / `<leader>fm` | Rename / Quick Fix / Format Document |
| `[d` / `]d` *(and `[e` / `]e`)* | Previous / next diagnostic marker |
| `<leader>b` / `<leader>tt` | Toggle sidebar / toggle integrated terminal |

#### Flow Launcher (`Alt + Space`)

| Shortcut / Prefix | Action |
| :--- | :--- |
| `Alt + Space` | Open centered palette (`Ctrl+P` style, primary monitor) |
| `Ctrl + J / K` *(or `Tab` / `Shift+Tab`)* | Next / previous result |
| `F1` / `Ctrl + I` / `Ctrl + O` | Toggle preview / Settings / Context menu |
| `> <cmd>` / `kb <query>` | Execute in PowerShell 7 (`pwsh`) / search Keybind Cheatsheet |
| `{ <proj>` / `code <proj>` | Open VS Code workspace |
| `< <window>` | Filter open windows *(Window Walker)* |
| `$ <setting>` / `sys` / `kill` | Windows Settings / system commands / kill process |
| `g` / `gh` / `so` / `wiki` / `yt` | On-demand web search *(zero global noise)* |

</details>

<details>
<summary><strong>Manual Restore</strong> · Windhawk (45 mods), Windows Themes &amp; Cursors, Discord Vencord &amp; OBS</summary>
<br />

#### Windhawk (45 mods — 22 active, 23 disabled)
Install [Windhawk](https://windhawk.net), exit it completely (including tray), then run as **Administrator** inside the repo root:

```powershell
Copy-Item ".\extras\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force
reg import ".\extras\windhawk\mods-settings.reg"
```

Restart Windhawk to reload all 45 mods, then run `.\extras\windhawk\setup-windhawk-ctl-acl.ps1` once as **Administrator** to enable zero-UAC live palette syncing (`Alt+Shift+T` for the 6 visual mods; `windows-11-taskbar-styler` keeps `WindowGlass` untouched) and fail-closed zero-UAC mod/exclusion management via `windhawk-ctl.ps1` (keeping critical login/DWM mods and `C:\ProgramData\Windhawk` Admin-only; full docs in [`extras/windhawk/README.md`](./extras/windhawk/README.md)).

#### Windows Themes &amp; Cursors
Native Windows theming is synchronized automatically from `palette.yaml` via [`extras/windows-themes/apply-windows-theme.ps1`](./extras/windows-themes/apply-windows-theme.ps1) during `switch_palette.ps1` (`Alt+Shift+T`) and `chezmoi apply` (zero UAC): live 8-stop `AccentPalette` + DWM accent, `AppsUseLightTheme`/`SystemUsesLightTheme` + `EnableTransparency`, Win32 colors + `Custom.theme`, slim `WindowMetrics`, programmatic per-palette `.msstyles` recoloring (`scripts/msstyles_recolor.py`, cached in `C:\ProgramData\chezmoi-theme-sync\msstyles\` with verified DWM-1 read ACLs) based on buttonless **Niivu AYU — Dark (Night) NA** / **AYU — Light NA** (requires Windhawk `uxtheme-hook`), and adaptive **Bibata-Modern-Ice** (dark) / **Bibata-Modern-Classic** (light) cursor (`v2.0.7`) via [`apply-bibata-cursor.ps1`](./extras/windows-themes/apply-bibata-cursor.ps1). Full restore commands are documented in [`extras/windows-themes/README.md`](./extras/windows-themes/README.md).

#### Discord (Vencord)
If Discord is installed after running `bootstrap.ps1`, close Discord and run:

```powershell
VencordInstallerCli -install -branch stable
```

The theme `rose-pine-nebula.theme.css` is synced by `chezmoi` and settings/plugins are merged idempotently by `bootstrap.ps1`.

#### OBS Studio
Copy saved scenes and profiles from [`extras/obs/`](./extras/obs/):

```powershell
Get-ChildItem ".\extras\obs" -Exclude "README.md" | Copy-Item -Destination "$env:APPDATA\obs-studio\" -Recurse -Force
```

</details>

---

<p align="center">
  <b>Built for flow on Windows 11 — single palette, zero clutter.</b>
</p>

<p align="center">
  <a href="https://github.com/httpSnooow">
    <img src="https://img.shields.io/badge/GitHub-%40httpSnooow-282828?style=flat-square&logo=github&logoColor=1d2021&labelColor=fe8019" alt="GitHub @httpSnooow" />
  </a>
  <a href="https://linkedin.com/in/gedo">
    <img src="https://img.shields.io/badge/LinkedIn-in%2Fgedo-282828?style=flat-square&labelColor=83a598" alt="LinkedIn" />
  </a>
  <a href="mailto:gededeus@gmail.com">
    <img src="https://img.shields.io/badge/Email-gededeus@gmail.com-282828?style=flat-square&logo=gmail&logoColor=1d2021&labelColor=d3869b" alt="Email" />
  </a>
</p>
