<!-- ═══════════════════════════════════════════════════════════════════
     Hero — Terminal Dossier (Rosé Pine × Nebula / Dawn)
     ═══════════════════════════════════════════════════════════════════ -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/hero-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/hero-light.svg" />
    <img src="./assets/hero-dark.svg" alt="dotfiles — Windows 11 · Rosé Pine × Nebula · Keyboard-First" width="860" />
  </picture>
</p>

<!-- ═══════════════════════════════════════════════════════════════════
     Philosophy & Core Pillars
     ═══════════════════════════════════════════════════════════════════ -->
Minimal, keyboard-first **Windows 11** environment built around a single color source of truth ([`palette.yaml`](./dot_config/colors/palette.yaml)) and managed reproducibly with **chezmoi** + **Scoop**.  
Every surface — tiling WM, terminal, shell, editors, browser, chat, and AI CLI — speaks the same **Rosé Pine × Nebula** visual language with zero chrome clutter.

<p align="left">
  <img src="https://img.shields.io/badge/OS-Windows_11-112028?style=flat-square&logo=windows11&logoColor=091318&labelColor=a6e6ee" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Managed_with-chezmoi-112028?style=flat-square&logo=git&logoColor=091318&labelColor=38c4e5" alt="chezmoi" />
  <img src="https://img.shields.io/badge/WM-GlazeWM_%2B_Zebar-112028?style=flat-square&labelColor=93a8f4" alt="GlazeWM + Zebar" />
  <img src="https://img.shields.io/badge/Theme-Ros%C3%A9_Pine_%C3%97_Nebula-112028?style=flat-square&labelColor=f2cc7e" alt="Rosé Pine × Nebula" />
</p>

---

## Environment

<p align="center">
  <a href="./dot_wezterm.lua"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/terminal-shell-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/terminal-shell-light.svg" /><img src="./assets/layers/terminal-shell-dark.svg" alt="terminal-shell — WezTerm, PowerShell 7, Starship, Fastfetch &amp; CLI" width="48.8%" /></picture></a>&nbsp;
  <a href="./dot_config/vscode/custom.css"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/editors-ai-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/editors-ai-light.svg" /><img src="./assets/layers/editors-ai-dark.svg" alt="editors-ai — VS Code, Neovim, Antigravity CLI &amp; Copilot" width="48.8%" /></picture></a>
</p>

<p align="center">
  <a href="./dot_glzr/glazewm/config.yaml"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/wm-desktop-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/wm-desktop-light.svg" /><img src="./assets/layers/wm-desktop-dark.svg" alt="wm-desktop — GlazeWM, Zebar, Flow Launcher, Windhawk &amp; PowerToys" width="48.8%" /></picture></a>&nbsp;
  <a href="./AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/layers/browser-chat-dark.svg" /><source media="(prefers-color-scheme: light)" srcset="./assets/layers/browser-chat-light.svg" /><img src="./assets/layers/browser-chat-dark.svg" alt="browser-chat — Zen Browser Nebula, Discord Vencord &amp; Git Delta" width="48.8%" /></picture></a>
</p>

---

## Color System

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/palette-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/palette-light.svg" />
    <img src="./assets/palette-dark.svg" alt="Rosé Pine × Nebula Color System from palette.yaml" width="860" />
  </picture>
</p>

<sub>Defined in <a href="./dot_config/colors/palette.yaml"><code>dot_config/colors/palette.yaml</code></a> · Sync all configs, SVGs &amp; Fastfetch ghost via <a href="./scripts/sync_palette.py"><code>python scripts/sync_palette.py</code></a> (<code>--check</code> / <code>--diff</code>; or SVGs standalone via <a href="./scripts/generate_assets.py"><code>python scripts/generate_assets.py</code></a>), then <code>chezmoi apply</code> (rollback: <code>git checkout pre-palette-sot</code>).</sub>

---

## Bootstrap

On a clean Windows 11 installation, run PowerShell to install Scoop, all 30 CLI/desktop packages, PowerShell modules (`PSFzf` on PS 5.1 & `pwsh`), editor extensions, and apply every config via [`bootstrap.ps1`](./bootstrap.ps1):

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
irm https://raw.githubusercontent.com/httpSnooow/dotfiles/main/bootstrap.ps1 | iex
```

**Daily `chezmoi` workflow**

```powershell
chezmoi edit ~/.wezterm.lua                 # edit a managed file
chezmoi diff                                # preview pending changes
chezmoi apply -v                            # apply to $HOME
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
<summary><strong>Full Inventory</strong> · every tracked configuration across shell, editors, WM, browser &amp; AI CLI</summary>
<br />

| Domain | Tool | Tracked Path(s) |
| :--- | :--- | :--- |
| **Terminal** | WezTerm | `.wezterm.lua` (`pwsh.exe`, Nebula palette, `file://` → `nvim -R` split) |
| **Terminal** | Windows Terminal | `windows-terminal/settings.json` *(restored by `bootstrap.ps1`)* |
| **Prompt** | Starship | `.config/starship.toml` (`rose_pine_nebula` palette) |
| **Shell** | PowerShell 5.1 &amp; 7 (`pwsh`) | `Documents/WindowsPowerShell/` + `Documents/PowerShell/` (`PSReadLine`, `PSFzf`, `zoxide`, `eza`, `yazi`, `starship`) |
| **CLI** | bat / Yazi / btop | `.config/bat/` (`Rose-Pine-Nebula.tmTheme`), `AppData/Roaming/yazi/config/`, `btop/` *(restored by `bootstrap.ps1`)* |
| **Fetch** | Fastfetch | `.config/fastfetch/` (Nebula `config.jsonc` + ASCII art) |
| **WM &amp; Bar** | GlazeWM &amp; Zebar | `.glzr/glazewm/config.yaml`, `.glzr/zebar/settings.json`, [`zebar/`](./zebar/) (`syszebar-preset.json` Rosé Pine × Nebula + `rose-pine-custom`) |
| **Browser** | Zen Browser | `chrome/userChrome.css`, `chrome/userContent.css`, `chrome/rose-pine-nebula.css`, `chrome/rose-pine-devtools.css`, `chrome/rose-pine-web.css`, **Nebula** (15 CSS modules), 2 active Zen Mods, `containers.json` (5 contexts), `customKeys.json`, Betterfox `user.js`, `.config/zen/vimium-options.json`, `.config/zen/startpage/index.html`, [`zen/`](./zen/) (`apply-zen-spaces.py`) |
| **Editors** | VS Code | `AppData/Roaming/Code/User/` (`settings.json`, `keybindings.json`, `extensions.json`) + `.config/vscode/custom.css` |
| **Editors** | Neovim | `AppData/Local/nvim/` (`rose-pine` + fallback `rose-pine-nebula.lua`, themed lualine, `init_vscode.lua`) |
| **Editors** | Antigravity IDE &amp; Cursor | `AppData/Roaming/Antigravity IDE/User/` + `AppData/Roaming/Cursor/User/` (sharing `.config/vscode/custom.css`) |
| **Chat** | Discord (Vencord) | `AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css` + `settings/settings.json` |
| **AI &amp; CLI** | Antigravity / Claude / Copilot | `.gemini/` (rules, skills, hooks), [`agy-plugins/agy-notify/`](./agy-plugins/agy-notify/) (Windows toast on `Stop`), MCP `context7`, `.agy-powerline/statusline.config.json` (`dark-rose-pine` + `pills` + Nebula gradient), `.claude/settings.json`, `.github/copilot/` |
| **Git** | Git &amp; GitHub CLI | `.gitconfig` (`delta` Rosé Pine × Nebula, `histogram`, `zdiff3`, `rerere`), `.gitignore_global`, `AppData/Roaming/GitHub CLI/config.yml` |
| **System** | Flow Launcher | [`flow-launcher/`](./flow-launcher/) (`Rose Pine Nebula.xaml` estilo VS Code `Ctrl+P`, `Alt+Space`, `Ctrl+J`/`Ctrl+K`, `JetBrainsMono NFP/NF`, `Everything` engine) *(restored by `bootstrap.ps1`)* |
| **System** | Kanata | [`AppData/Roaming/kanata/kanata.kbd`](./AppData/Roaming/kanata/kanata.kbd) (`Caps Lock` tap → `Esc`, hold → `Caps Lock`; `RShift` → `Meh` (`LCtrl+LAlt+LShift`); `jtroo.kanata_gui` + Startup &amp; Start Menu shortcuts via `bootstrap.ps1`) |
| **System** | PowerToys | `powertoys/` (`settings.json`, `CmdPal` Acrylic `#112028`, `Keyboard Manager`, `FancyZones`) *(restored by `bootstrap.ps1`)* |
| **System** | Windhawk | [`windhawk/`](./windhawk/) (`userprofile.json` + `mods-settings.reg` — 33 mods) *(manual restore)* |
| **System** | Windows Themes &amp; Cursors | [`windows-themes/`](./windows-themes/) — **Bibata-Modern-Ice** cursor *(automated via `apply-bibata-cursor.ps1` / `bootstrap.ps1`)* + Niivu **AYU Dark (Night) mac NA** visual style *(manual restore)* |
| **System** | Docker &amp; OBS Studio | `.docker/daemon.json`, [`obs/`](./obs/) *(manual restore)* |
| **Packages** | Scoop | `.config/scoop/packages.json` (30 packages) + `config.json` |
| **Colors** | Global Palette | [`dot_config/colors/palette.yaml`](./dot_config/colors/palette.yaml) |

</details>

<details>
<summary><strong>Keybindings</strong> · GlazeWM tiling, Flow Launcher &amp; VS Code + Neovim leader maps</summary>
<br />

#### GlazeWM

| Shortcut | Action |
| :--- | :--- |
| `Alt + H / J / K / L` | Focus window ← ↓ ↑ → *(arrows also bound)* |
| `Alt + Shift + H / J / K / L` | Move window ← ↓ ↑ → |
| `Alt + Enter` | Launch WezTerm |
| `Alt + Shift + Q` | Close focused window |
| `Alt + F` / `Alt + T` / `Alt + Shift + Space` | Toggle fullscreen / tiling / floating |
| `Alt + M` / `Alt + V` | Minimize / toggle tiling direction |
| `Alt + R` / `Alt + U I O P` | Resize mode / step resize |
| `Alt + 1–9` / `Alt + Shift + 1–9` | Switch workspace / move window to workspace |
| `Alt + A` / `Alt + S` / `Alt + D` | Previous / next / recent workspace |
| `Alt + Shift + R` / `Alt + Shift + P` / `Alt + Shift + E` | Reload config / pause bindings / exit GlazeWM |

#### VS Code + Neovim (`init_vscode.lua`, `<leader> = Space`)

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + H / J / K / L` | Navigate editor splits (Normal/Visual) |
| `<leader>vs` / `<leader>hs` / `<leader>wc` | Split right / split down / close active editor |
| `<leader>ff` / `<leader>fg` / `<leader>fs` | Quick Open / Find in Files / Go to Symbol |
| `<leader>rn` / `<leader>ca` / `<leader>fm` | Rename / Quick Fix / Format Document |
| `[d` / `]d` *(and `[e` / `]e`)* | Previous / next diagnostic marker |
| `<leader>b` / `<leader>tt` | Toggle sidebar / toggle integrated terminal |

#### Flow Launcher (`Alt + Space`, Rosé Pine × Nebula)

| Shortcut / Prefix | Action |
| :--- | :--- |
| `Alt + Space` | Open centered palette (`Ctrl+P` style) |
| `Ctrl + J / K` *(or `Tab` / `Shift+Tab`)* | Next / previous result |
| `F1` / `Ctrl + I` / `Ctrl + O` | Toggle preview / Settings / Context menu |
| `> <cmd>` | Execute command in PowerShell 7 (`pwsh`) |
| `{ <proj>` / `code <proj>` | Open VS Code workspace |
| `< <window>` | Filter open windows *(Window Walker)* |
| `$ <setting>` / `sys` / `kill` | Windows Settings / system commands / kill process |
| `g` / `gh` / `so` / `wiki` / `yt` | On-demand web search *(zero global noise)* |

</details>

<details>
<summary><strong>Manual Restore</strong> · Windhawk (33 mods), Windows Themes &amp; Cursors, Discord Vencord &amp; OBS</summary>
<br />

#### Windhawk (33 mods)
Install [Windhawk](https://windhawk.net), exit it completely (including tray), then run as **Administrator** inside the repo root:

```powershell
Copy-Item ".\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force
reg import ".\windhawk\mods-settings.reg"
```

Restart Windhawk to reload all 33 mods (`windows-11-taskbar-styler`, `windows-11-start-menu-styler`, `windows-11-file-explorer-styler`, `windows-11-notification-center-styler`, `windows-11-settings-styler`, `translucent-windows`, `translucent-taskmgr`, `uxtheme-hook`, `icon-resource-redirect`, `radial-window-switcher`, `volu-macos-volume-hud`, `taskbar-autohide-instant-show`, `taskbar-dock-animation-plus`, `taskbar-elastic-pill`, `hide-titlebar-elements`, `prevent-focus-stealing`, `invisible-borders`, `fix-explorer-white-flash`, `explorer-details-better-file-sizes`, `hide-start-button`, `shell-flyout-positions`, `taskbar-tray-system-icon-tweaks`, plus 11 saved disabled toggles).

#### Windows Themes &amp; Cursors
The **Bibata-Modern-Ice** cursor theme (`v2.0.7`, Regular / Large / Extra-Large) is installed and applied automatically via [`windows-themes/apply-bibata-cursor.ps1`](./windows-themes/apply-bibata-cursor.ps1) during `bootstrap.ps1` and `chezmoi apply`. The active visual style **Niivu AYU — Dark (Night) mac NA** lives in [`windows-themes/`](./windows-themes/) (requires Windhawk with `uxtheme-hook`). Full restore commands are documented in [`windows-themes/README.md`](./windows-themes/README.md).

#### Discord (Vencord)
If Discord is installed after running `bootstrap.ps1`, close Discord and run:

```powershell
VencordInstallerCli -install -branch stable
```

The theme `rose-pine-nebula.theme.css` and pre-enabled Vencord settings are already synced by `chezmoi`.

#### OBS Studio
Copy saved scenes and profiles from [`obs/`](./obs/):

```powershell
Get-ChildItem ".\obs" -Exclude "README.md" | Copy-Item -Destination "$env:APPDATA\obs-studio\" -Recurse -Force
```

</details>

---

## CopyQ

Install with `scoop install extras/copyq`. After applying the dotfiles, run `& "$HOME\.config\copyq\apply.ps1"` in a non-elevated PowerShell session to set up the Nebula theme, shortcuts, and autostart. Use `Alt+Shift+V` to open the panel, `j/k` to navigate, `/` to search, `F8` to toggle the preview, `Enter` to paste, and `Ctrl+Shift+Enter` to paste as plain text. The clipboard history stays in Scoop's persistent CopyQ data directory.

---

<p align="center">
  <b>Built for flow on Windows 11 — single palette, zero clutter.</b>
</p>

<p align="center">
  <a href="https://github.com/httpSnooow">
    <img src="https://img.shields.io/badge/GitHub-%40httpSnooow-112028?style=flat-square&logo=github&logoColor=091318&labelColor=38c4e5" alt="GitHub @httpSnooow" />
  </a>
  <a href="https://linkedin.com/in/gedo">
    <img src="https://img.shields.io/badge/LinkedIn-in%2Fgedo-112028?style=flat-square&labelColor=a6e6ee" alt="LinkedIn" />
  </a>
  <a href="mailto:gededeus@gmail.com">
    <img src="https://img.shields.io/badge/Email-gededeus@gmail.com-112028?style=flat-square&logo=gmail&logoColor=091318&labelColor=93a8f4" alt="Email" />
  </a>
</p>
