<!-- ═══════════════════════════════════════════════════════════════════
     Hero — Terminal Dossier (Gruvbox Dark / Coastal Meadow / Rosé Pine × Nebula)
     ═══════════════════════════════════════════════════════════════════ -->
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/hero-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/hero-light.svg" />
    <img src="./assets/hero-dark.svg" alt="dotfiles — Windows 11 · Rosé Pine Nebula · Keyboard-First" width="860" />
  </picture>
</p>

<!-- ═══════════════════════════════════════════════════════════════════
     Philosophy & Core Pillars
     ═══════════════════════════════════════════════════════════════════ -->
Minimal, keyboard-first **Windows 11** environment built around a single multi-palette color source of truth ([`palette.yaml`](./home/dot_config/colors/palette.yaml) — **9 presets** × **17 Dark/Light combinations** via dynamic `dawn` synthesis, switched out-of-git with `Alt+Shift+T` without dirtying Git) and managed reproducibly with **chezmoi** (`.chezmoiroot` → [`home/`](./home/)) + **Scoop** + **winget**.  
Every surface — tiling WM, unified daemon host, status bar, native `.msstyles` visual style, WinUI 3 / Windhawk, Lock Screen (`hyprlock`-style), Nilesoft Shell menus, terminal, shell, editors, browser, chat, media, and AI CLI — speaks the same visual language with zero chrome clutter.

<p align="left">
  <a href="https://github.com/httpSnooow/dotfiles/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/httpSnooow/dotfiles/ci.yml?branch=main&style=flat-square&label=CI&color=9ccfd8&labelColor=1a1720" alt="Dotfiles CI" />
  </a>
  <a href="https://github.com/httpSnooow/dotfiles/releases/latest">
    <img src="https://img.shields.io/github/v/release/httpSnooow/dotfiles?style=flat-square&label=Release&color=bea3c7&labelColor=1a1720" alt="Latest Release" />
  </a>
  <a href="./LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-1a1720?style=flat-square&labelColor=31748f" alt="MIT License" />
  </a>
  <img src="https://img.shields.io/badge/OS-Windows_11-1a1720?style=flat-square&logo=windows11&logoColor=0c0b0f&labelColor=9ccfd8" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Managed_with-chezmoi-1a1720?style=flat-square&logo=git&logoColor=0c0b0f&labelColor=bea3c7" alt="chezmoi" />
  <img src="https://img.shields.io/badge/WM-GlazeWM_%2B_15_Daemons-1a1720?style=flat-square&labelColor=c4a7e7" alt="GlazeWM + 15 Daemons" />
  <img src="https://img.shields.io/badge/Palettes-9_Presets_%C3%97_17_Modes-1a1720?style=flat-square&labelColor=f6c177" alt="9 Palettes x 17 Modes" />
</p>

<p align="left">
  <sub>
    <a href="#native-glazewm-suite">Native Suite</a> ·
    <a href="#environment">Environment</a> ·
    <a href="#color-system">Color System</a> ·
    <a href="#bootstrap">Bootstrap</a> ·
    <a href="#customization-and-cherry-pick">Customization</a> ·
    <a href="#reference">Reference</a> ·
    <a href="./docs/architecture.md">Architecture</a> ·
    <a href="./docs/troubleshooting.md">Troubleshooting</a>
  </sub>
</p>

<!-- ═══════════════════════════════════════════════════════════════════
     Showcase — Live Animated Demo & Real Desktop Captures (Above the Fold)
     Hosted on the orphan `media` branch to keep `main` clones lean.
     ═══════════════════════════════════════════════════════════════════ -->
<p align="center">
  <a href="https://github.com/httpSnooow/dotfiles/releases/download/v1.0.0/showcase-demo.mp4">
    <img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/demo.webp" alt="Live 18s Demo — GlazeWM 4-pane tiling with Cava visualizer, Palette Switcher, Alt+W hyprexpo &amp; Control Center" width="860" />
  </a>
</p>
<p align="center">
  <sub>Live demo (auto-tiling + <code>cava</code> + Palette Switcher <code>Alt+Shift+T</code> + Workspace Overview <code>Alt+W</code> + Control Center) · <a href="https://github.com/httpSnooow/dotfiles/releases/download/v1.0.0/showcase-demo.mp4">Download full 1920×1200 30fps MP4 with audio</a></sub>
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/tiling.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/tiling.webp" alt="GlazeWM 4-pane tiling — btop, fastfetch, yazi and cava audio visualizer with tacky-borders" width="48.8%" /></a>&nbsp;
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/switcher.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/switcher.webp" alt="Visual Palette Switcher modal (Alt+Shift+T) with Dark/Light and corner toggles" width="48.8%" /></a>
</p>
<p align="center">
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/overview.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/overview.webp" alt="Fullscreen Workspace Overview (Alt+W hyprexpo 5x2 grid with live previews)" width="48.8%" /></a>&nbsp;
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/light.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/light.webp" alt="Dynamic dawn Light variant (Ctrl+L — Rose Pine Dawn)" width="48.8%" /></a>
</p>

<details>
<summary><strong>More Screenshots</strong> · Control Center, Windows Explorer, Zen Browser Nebula, Neovim, WezTerm &amp; Clean Desktop</summary>
<br />

<p align="center">
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/control-center.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/control-center.webp" alt="Flow Control Center modal with toggles, sliders and SMTC media controls" width="48.8%" /></a>&nbsp;
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/explorer.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/explorer.webp" alt="Frosted Rosé Pine Nebula Windows Explorer via Windhawk and Nilesoft Shell" width="48.8%" /></a>
</p>
<p align="center">
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/browser.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/browser.webp" alt="Zen Browser Nebula borderless offline startpage" width="48.8%" /></a>&nbsp;
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/editor.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/editor.webp" alt="Neovim transparent over WezTerm frosted Acrylic" width="48.8%" /></a>
</p>
<p align="center">
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/terminal.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/terminal.webp" alt="WezTerm frosted Acrylic with Starship and Fastfetch" width="48.8%" /></a>&nbsp;
  <a href="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/desktop.webp"><img src="https://raw.githubusercontent.com/httpSnooow/dotfiles/media/screenshots/desktop.webp" alt="Clean Windows 11 desktop with YASB Reborn status bar" width="48.8%" /></a>
</p>

</details>

---

## Native GlazeWM Suite

Beyond declarative dotfiles, [`tools/glzr/`](./tools/glzr/) ships **15 native C#/C daemons &amp; modals** (hosted inside a single-CLR crash-recovering [`glazewm-daemon`](./tools/glzr/daemon/) with `<5ms` C IPC triggers, auto-compiled on `chezmoi apply`) that bring **Hyprland-class ergonomics** to Windows 11:

| Module | Inspiration | What it does |
| :--- | :--- | :--- |
| **[`workspace-overview`](./tools/glzr/workspace-overview/)** | `hyprexpo` | Fullscreen `Alt+W` 5×2 workspace grid with live `PrintWindow` previews, drag-and-drop moves &amp; `Tab` fuzzy window jumper |
| **[`palette-switcher`](./tools/glzr/palette-switcher/)** | `rofi` + `matugen` | `Alt+Shift+T` visual theme picker, `Ctrl+W` wallpaper picker, `Ctrl+G` OKLCH dynamic palette extraction, `Ctrl+L` Dawn Light &amp; `Ctrl+B` corners |
| **[`window-animations`](./tools/glzr/window-animations/)** | Hyprland `slidefade` | Hardware-smooth move/swap &amp; workspace `slidefade` animations with 960px thumbnail cache and hot-reload |
| **[`scratchpad`](./tools/glzr/scratchpad/)** | `special:` workspaces | Generic stash (`Alt+~`) plus on-demand named scratchpads (`special:term`, `special:pad`, `special:btop`) |
| **[`osd`](./tools/glzr/osd/)** | `swayosd` + `hyprsunset` | Minimal HUD for volume, DDC/CI external monitor brightness, GPU Night Light (`4200K ↔ 6500K`), mic mute, DND &amp; binding mode |
| **[`focus-trail`](./tools/glzr/focus-trail/) &amp; [`smart-focus`](./tools/glzr/smart-focus/)** | Hyprland focus UX | Animated focus indicator trail + multi-monitor aware directional focus (`Alt+HJKL`) |
| **[`inactive-dim`](./tools/glzr/inactive-dim/) &amp; [`idle-daemon`](./tools/glzr/idle-daemon/)** | `dim_inactive` + `hypridle` | Context-aware window dimming (denylisting media/fullscreen) &amp; idle dimming with fullscreen/audio inhibit |
| **[`control-center`](./tools/glzr/control-center/), [`flow`](./tools/glzr/flow/), [`power-menu`](./tools/glzr/power-menu/) &amp; [`wallpaper-transition`](./tools/glzr/wallpaper-transition/)** | `swaync` + `swww` + `wlogout` | Run-or-raise &amp; Deep Work Focus Mode (`Alt+Shift+X`), visual power menu (`Alt+X`), DirectComposition wallpaper transitions &amp; quick toggles |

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

<sub>Defined in <a href="./home/dot_config/colors/palette.yaml"><code>home/dot_config/colors/palette.yaml</code></a> with 9 presets in <a href="./home/dot_config/colors/palettes/"><code>home/dot_config/colors/palettes/</code></a> (<code>catppuccin-mocha</code>, <code>coastal-meadow</code>, <code>everforest-dark</code>, <code>gruvbox-dark</code>, <code>kanagawa-wave</code>, <code>nord</code>, <code>paper-minimal</code>, <code>rose-pine-nebula</code>, <code>tokyo-night</code>) plus dynamic <code>dawn</code> Light synthesis (<code>Ctrl+L</code>) and live corner switching (<code>Ctrl+B</code>, Rounded ↔ Square). Switch live out-of-git via <code>Alt+Shift+T</code> or <a href="./scripts/sync_palette.py"><code>python scripts/sync_palette.py --set gruvbox-dark --apply-runtime</code></a> (repo baseline via <code>--use</code> / <code>--check</code> / <code>--diff</code>; SVGs standalone via <a href="./scripts/generate_assets.py"><code>python scripts/generate_assets.py</code></a>).</sub>

---

## Bootstrap

**Trying a subset?** Start with the [component examples](#customization-and-cherry-pick) and [fork guide](./docs/fork-and-customize.md). The steps below use the full preset on a new machine.

Choose `personal` or `work` at first initialization. For unattended setup, set `$env:DOTFILES_PROFILE = "work"` before running the installer. Subsequent runs use the saved chezmoi profile. Work machines skip Vencord and Wallpaper Engine profile sync. Switching profiles leaves existing installations and settings in place.

On a clean Windows 11 installation, run [`bootstrap.ps1`](./bootstrap.ps1) in PowerShell. With the full preset it installs the [Scoop and WinGet packages allowed by your profile](./docs/applications.md) (Scoop: 59 personal, 58 work), standalone utilities and editor extensions. It also compiles the unified `glazewm-daemon` host and C/C# helpers. If `chezmoi apply` fails, bootstrap returns its exit code and skips the remaining setup steps.

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
Invoke-WebRequest -Uri https://raw.githubusercontent.com/httpSnooow/dotfiles/main/bootstrap.ps1 -OutFile .\bootstrap.ps1 -TimeoutSec 10
Get-Content .\bootstrap.ps1
.\bootstrap.ps1 -DryRun
.\bootstrap.ps1
```

<details>
<summary><strong>Restore exact package versions</strong> (optional)</summary>
<br />

Run from your initialized chezmoi checkout. Select the same profile you use in chezmoi when checking versions. The first command only reports differences. The last command installs missing packages and continues through regular bootstrap, including dotfile deployment.

```powershell
.\scripts\restore-packages.ps1 -ProfileName personal
.\bootstrap.ps1 -LockedPackages -DryRun
.\bootstrap.ps1 -LockedPackages
```

The [Windows lock](./home/dot_config/packages/windows.lock.json) covers direct Scoop and WinGet packages. Existing version mismatches stop the restore. See [clean setup and retry instructions](./docs/troubleshooting.md#9-restore-a-windows-package-snapshot) for prerequisites, exit codes and limitations.

</details>

**Repository layout**

- [home/](./home/) contains the files, templates and hooks managed by chezmoi. [extras/](./extras/) holds integrations with application-specific locations.
- [tools/](./tools/) contains the native GlazeWM and CopyQ helpers.
- [scripts/](./scripts/) exposes stable commands. The [domain map](./docs/architecture.md#maintenance-by-domain) links each implementation to its [tests](./tests/).

See the [architecture](./docs/architecture.md), [contribution guide](./CONTRIBUTING.md) and [troubleshooting guide](./docs/troubleshooting.md).

**Daily `chezmoi` &amp; `just` workflow**

```powershell
just check                                  # full verification (palette and catalog checks, pytest, C# suites, templates, isolated apply, gitleaks)
just lint                                   # Python lint (ruff)
just lint-ps                                # PowerShell lint (PSScriptAnalyzer)
dots-status                                 # safe 3-way status (filters local palette/corner overlays)
dots-apply                                  # safe apply to $HOME (rebuilds changed helpers & re-applies overlays)
dots-doctor                                 # live runtime healthcheck (9 daemon modules, LIFO order, ACLs, RAM, SSH signing)
chezmoi edit ~/.wezterm.lua                 # edit a managed file
chezmoi diff                                # preview pending changes
git -C (chezmoi source-path) status -sb     # check source repo git status
```

<details>
<summary><strong>Manual Step-by-Step Install</strong></summary>
<br />

With Scoop already installed, review the pending changes before applying them.

```powershell
scoop install chezmoi
chezmoi init https://github.com/httpSnooow/dotfiles.git
chezmoi diff
chezmoi apply
```

</details>

---

## Customization and Cherry-Pick

> [!NOTE]
> **Heads-up before a full install:** this setup is strongly keyboard-first — **Kanata** remaps `Caps Lock` (tap `Esc`, hold global `HJKL` nav layer) and `Right Shift` (`Meh` layer for `mousemaster`), and **Windhawk** modifies Windows shell chrome (opt-in manual step). Preview any change first with `chezmoi diff` or cherry-pick individual modules below.

**Install a subset**

Use the full source checkout so chezmoi can resolve template includes, shared settings and dependencies. Choose a machine policy and a [preset or component](./docs/applications.md). On a fresh Windows account with Git and chezmoi installed, enter your identity during initialization. Review the diff locally before applying.

~~~powershell
$env:DOTFILES_COMPONENTS = 'terminal,neovim'
$env:DOTFILES_PROFILE = 'work'
chezmoi init https://github.com/httpSnooow/dotfiles.git
if ($LASTEXITCODE) { throw 'Check the repository and component IDs.' }
chezmoi managed
chezmoi diff --exclude scripts,externals
chezmoi apply --exclude scripts,externals
~~~

This example renders configuration only. To install dependencies and run the selected hooks, follow the [fork and local customization guide](./docs/fork-and-customize.md). Bootstrap reads the saved selection. Existing installations can change the `components` key under `[data]` with `chezmoi edit-config`.

| Selection | What to expect |
| --- | --- |
| `git` | Git tools and the shared package manifests |
| `terminal` | Git, PowerShell, WezTerm, Starship and CLI utilities |
| `neovim,zen` | Neovim, CLI utilities and Zen settings, including browser profile sync when hooks run |
| `desktop` | Terminal preset, GlazeWM helpers, bar, keyboard remapping and desktop utilities |
| `full` | Default setup with machine policy, external assets and global theme overlays |

**Add your own color palette (3 steps)**

1. Duplicate any YAML preset in [`home/dot_config/colors/palettes/`](./home/dot_config/colors/palettes/) (defining 6 `base` + 6 `accent` hex tokens).
2. Test live out-of-git with `python scripts/sync_palette.py --set <your-preset> --apply-runtime` (or pick it in `Alt+Shift+T`).
3. Verify parity across all ~50 targets with `just palette-check`.

---

## Reference

<details>
<summary><strong>Full Inventory</strong> · every tracked configuration across shell, editors, WM, browser, media &amp; AI CLI</summary>
<br />

| Domain | Tool | Tracked Path(s) |
| :--- | :--- | :--- |
| **Terminal** | WezTerm | [`home/dot_wezterm.lua`](./home/dot_wezterm.lua) (`pwsh.exe`, OpenGL+EGL, frosted Acrylic default + `Meh+E` clean glass / Post-it toggle, OSC 133/7 prompt jump `Ctrl+Shift+K/J` &amp; `SemanticZone`, `Ctrl+Shift+X` CopyMode, `Ctrl+Shift+Y` CharSelect, `Ctrl+Shift+S` fuzzy Project Sessionizer, `file://` → `nvim -R` split, ConPTY fix for `agy`/`micro`) |
| **Terminal** | Windows Terminal | [`extras/windows-terminal/settings.json`](./extras/windows-terminal/settings.json) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **Prompt** | Starship | [`home/dot_config/starship.toml`](./home/dot_config/starship.toml) *(palette-synced + minimal light prompt)* |
| **Shell** | PowerShell 5.1 &amp; 7 (`pwsh`) | [`home/.chezmoitemplates/powershell/`](./home/.chezmoitemplates/powershell/) (6 modular templates inlined into [`WindowsPowerShell/`](./home/readonly_Documents/WindowsPowerShell/) + [`PowerShell/`](./home/readonly_Documents/PowerShell/) with zero extra startup I/O: inline Starship/Zoxide, OSC 133/7 shell integration, offline `Atuin` `Ctrl+R` + palette theme in `home/dot_atuin/`, zero-overhead `Carapace` universal completion, lazy `mise` per-project env/runtimes in `home/dot_config/mise/`, project sessionizer `p`/`pdev`/`pn`, native `fzf` `Ctrl+T`, lazy `gh`/`codex`, `dots-status`/`dots-apply`, `eza`, `yazi`, `lg`/`ld`/`ghd`/`api`/`pad`/`ff`) |
| **CLI &amp; TUIs** | bat / Yazi / btop / lazygit / lazydocker / lazysql / gh-dash / posting / micro / Modern Rust CLIs | `home/dot_config/bat/`, `home/AppData/Roaming/yazi/config/` (`keymap.toml`, `package.toml`: `smart-enter`, `git`, `full-border`, `jump-to-char`), [`extras/btop/`](./extras/btop/), `home/AppData/Local/lazygit/config.yml`, `home/AppData/Roaming/lazydocker/config.yml`, `home/dot_config/gh-dash/config.yml`, `home/dot_config/posting/config.yaml` + `home/dot_local/share/posting/themes/`, `home/dot_config/micro/` (Post-it scratchpad via `pad`), plus `hyperfine`, `yq`, `tealdeer` (`tldr`), `xh`, `dust`, `procs`, `sd`, `difftastic` (`dft`), `glow` (`mdv`), `just` &amp; `lazysql` (`db`) |
| **Fetch** | Fastfetch | [`home/dot_config/fastfetch/`](./home/dot_config/fastfetch/) (`config.jsonc` + pixel-art `ghost.png` &amp; half-block fallback) |
| **WM &amp; Bar** | GlazeWM + YASB Reborn + Cava | [`home/dot_glzr/glazewm/config.yaml.tmpl`](./home/dot_glzr/glazewm/config.yaml.tmpl) + [`home/dot_config/yasb/`](./home/dot_config/yasb/) (`config.yaml` &amp; `styles.css` + palette-synced `CavaWidget` audio visualizer, `hide_empty: true`) + [`home/dot_config/cava/config`](./home/dot_config/cava/config) |
| **WM Helpers** | Unified `glazewm-daemon` + Modals | [`tools/glzr/`](./tools/glzr/) *(sources &amp; tests)* + [`home/dot_glzr/`](./home/dot_glzr/) *(runtime configs)* — single-CLR [`daemon`](./tools/glzr/daemon/) host with crash-recovery supervisor &amp; idle memory trimmer hosting 9 continuous modules: `focus-trail`, `auto-tiling`, `smart-focus`, `scratchpad` (generic + named `special:term`/`pad`/`btop`), `window-animations` (move/swap + workspace `slidefade` + `960px` thumbnail cache, hot-reload), `osd` (volume, DDC/CI brightness, Night Light `hyprsunset`, mic mute, DND, CapsLock &amp; binding-mode HUD), `inactive-dim` (smart `dim_inactive` with media/terminal/fullscreen denylist), `idle-daemon` (`hypridle` dim-only with fullscreen/audio inhibit) &amp; `workspace-overview` (`Alt+W` fullscreen `hyprexpo` 5×2 grid + `PrintWindow` live previews + drag-and-drop + `Tab` subsequence fuzzy window jumper) + `<5ms` C triggers + `power-menu` (`Alt+X`) + `palette-switcher` (`Alt+Shift+T` + `Ctrl+W` Wallpaper Picker) *(auto-compiled on `chezmoi apply`)* |
| **Optional WM Borders** | tacky-borders | [`home/dot_config/tacky-borders/config.yaml`](./home/dot_config/tacky-borders/config.yaml) *(2px active gradient/mono border + live Rounded ↔ Square switch)* |
| **Navigation &amp; Text** | Kanata + mousemaster + Espanso + AutoHideMouseCursor | [`home/AppData/Roaming/kanata/kanata.kbd`](./home/AppData/Roaming/kanata/kanata.kbd) (`Caps` tap → `Esc`, hold → global `Nav` layer `HJKL`/`U/O`/`I/P`/`Tab`=`Caps`; dedicated `RShift` `meh` layer → `F13–F18` &amp; atomic chords), [`home/dot_config/mousemaster/mousemaster.properties`](./home/dot_config/mousemaster/mousemaster.properties) (Hint Grid, UI Hints, Normal Mode, Bisection Grid) &amp; [`extras/espanso/`](./extras/espanso/) (global text expansion `:date`, `:email`, `:pr`, `:->`, `Ctrl+Alt+Space`) |
| **Clipboard &amp; Capture** | CopyQ + Flameshot + QuickLook | [`home/dot_config/copyq/`](./home/dot_config/copyq/) (`rose-pine-nebula.ini`, `nebula-items.css`, `apply.ps1`) + [`tools/copyq/copyq-geom.c`](./tools/copyq/copyq-geom.c), [`home/AppData/Roaming/flameshot/flameshot.ini.tmpl`](./home/AppData/Roaming/flameshot/flameshot.ini.tmpl), `QuickLook` |
| **Media &amp; Docs** | mpv + yt-dlp + Sioyek | [`extras/mpv/`](./extras/mpv/) (borderless Vim-bound player), [`extras/yt-dlp/yt-dlp.conf`](./extras/yt-dlp/yt-dlp.conf), [`extras/sioyek/`](./extras/sioyek/) (Zathura-like PDF reader) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **Browser** | Zen Browser | [`extras/zen/profile/`](./extras/zen/profile/) (portable profile template synced to every `*.Default*` profile: `userChrome.css`, `userContent.css`, `rose-pine-nebula.css`, `rose-pine-devtools.css`, `rose-pine-web.css`, **Nebula** 15 CSS modules, 2 active Zen Mods, `containers.json`, `customKeys.json`, Betterfox `user.js.tmpl`), [`home/dot_config/zen/`](./home/dot_config/zen/) (`vimium-options.json`, offline `startpage/index.html`), [`extras/zen/apply-zen-spaces.py`](./extras/zen/apply-zen-spaces.py) |
| **Editors** | VS Code / Antigravity IDE / Cursor | `home/AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/` (`settings.json.tmpl`, `keybindings.json`, `extensions.json`) + [`home/dot_config/vscode/`](./home/dot_config/vscode/) (`custom.css` + Neovide-style `smear-cursor.js`) |
| **Editors** | Neovim | [`home/AppData/Local/nvim/`](./home/AppData/Local/nvim/) (lazy-loaded plugins, generated `palette.lua`, themed lualine &amp; Alpha dashboard, `init_vscode.lua`) |
| **Chat** | Discord (Vencord) | [`home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css`](./home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css) + idempotent settings sync via `bootstrap.ps1` |
| **AI &amp; CLI** | Antigravity / Codex / Copilot | `home/dot_gemini/` (opt-in personal rules/skills, hooks, `settings.json.tmpl`), [`extras/agy-plugins/agy-notify/`](./extras/agy-plugins/agy-notify/) (Windows toast on `Stop`), `home/dot_agy-powerline/`, [`home/dot_codex/`](./home/dot_codex/) (`statusline` + synced `palette-sync.tmTheme`), `home/dot_github/copilot/` *(opt-in for forks via `include_personal_ai_rules`)* |
| **Git &amp; SSH** | Git, GitHub CLI &amp; SSH | [`home/dot_gitconfig.tmpl`](./home/dot_gitconfig.tmpl) (direct `delta.exe`, `difft` alias, `histogram`, `zdiff3`, `rerere`, `fsmonitor`, `~/.gitconfig.local` SSH signing via `scripts/setup-git-signing.ps1`), `home/dot_gitignore_global`, `home/private_dot_ssh/config`, `home/.chezmoi.toml.tmpl`, `home/AppData/Roaming/GitHub CLI/config.yml` |
| **Launcher** | Flow Launcher | [`extras/flow-launcher/`](./extras/flow-launcher/) (`Rose Pine Nebula.xaml`, `Alt+Space`, `Ctrl+J`/`Ctrl+K`, `Everything` engine, `DialogJump` `Ctrl+Alt+G`, `audio` &amp; `:` emoji plugins, `WezTerm + Yazi` explorer option, custom `KeybindCheatsheet` `kb` plugin) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **System** | PowerToys | [`extras/powertoys/`](./extras/powertoys/) (`settings.json`, `CmdPal`, `ColorPicker`, `TextExtractor`, `Keyboard Manager`, `FancyZones`) *(synced by `chezmoi` & `bootstrap.ps1`)* |
| **System** | Windhawk | [`extras/windhawk/`](./extras/windhawk/) (`userprofile.json` + `mods-settings.reg` — 53 mods: 30 active, 23 disabled + zero-UAC `windhawk-ctl.ps1` / `setup-windhawk-ctl-acl.ps1` + `apply-performance-exclusions.ps1` + palette/corner-synced `windhawk-theme.json` / `apply-windhawk-theme.ps1` across 11 visual mods incl. 5 WinUI XAML stylers, `alt-tab-flip-3d`, `modern-run-dialog-ui`, and `icon-resource-redirect`) |
| **System** | Windows Themes, Lock Screen &amp; Menus | [`extras/windows-themes/`](./extras/windows-themes/) (live zero-UAC `AccentPalette`, Dark/Light, programmatic `.msstyles` recoloring over buttonless Niivu **AYU NA**, adaptive **Bibata-Modern-Ice/Classic** cursor, `Inter` v4.1 + optional `apply-system-font-substitute.ps1`, `hyprlock`-style lockscreen wallpaper &amp; Liquid Glass clock) + curated [`extras/nilesoft-shell/`](./extras/nilesoft-shell/) context menus + [`extras/wallpaper-engine/`](./extras/wallpaper-engine/) profiles |
| **Showcase** | Screenshots &amp; Assets | [`scripts/media/capture-showcase.ps1`](./scripts/media/capture-showcase.ps1) + [`assets/screenshots/`](./assets/screenshots/README.md) + generated theme SVGs |
| **System** | Docker | `home/dot_docker/daemon.json` |
| **Packages** | Scoop + WinGet + DSC | [`home/dot_config/scoop/packages.json`](./home/dot_config/scoop/packages.json) (59 packages) + [`home/dot_config/packages/winget.json`](./home/dot_config/packages/winget.json) + declarative WinGet DSC [`configuration.dsc.yaml`](./home/dot_config/packages/configuration.dsc.yaml) + opt-in `05_install-packages` hook |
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
| `Alt + Enter` | Launch isolated WezTerm (`wezterm-gui.exe start --always-new-process`) |
| `Alt + Shift + Q` | Close focused window |
| `Alt + ~` / `Alt + Shift + ~` | Toggle scratchpad / stash window to scratchpad `S` (`✦`) |
| `Alt + Shift + Enter` / `Alt + G` / `Alt + B` | Named scratchpads (`special:term` / `special:pad` / `special:btop`, spawn on demand) |
| `Alt + W` | Fullscreen Workspace Overview (`hyprexpo` 5×2 grid `HJKL` / `1–9` / `~` + drag-and-drop + `Tab` fuzzy window jumper with `^M` summon, `^1–9` move WS, `^S` scratchpad &amp; `^X` close) |
| `Alt + Shift + Z / C / M` | Run-or-Raise (`glazewm-flow.exe`): focus, cycle or launch **Zen Browser** / **Code (IDE)** / **Discord** |
| `Alt + Shift + X` | Toggle **Deep Work Focus Mode** (enables DND + stashes chat/distractions to `✦` and restores on 2nd press) |
| `Alt + X` | Visual Power Menu (`Lock` / `Sleep` / `Reboot` / `Shutdown` / `Exit WM`) |
| `Alt + ,` | Open **Settings Center** (`settings`) for palettes, wallpapers, appearance, YASB and Starship. Use `/` to search, `↑/↓` or `J/K` to navigate, `Enter` to select and `Esc` to go back or close. |
| `settings` → Indicador de foco | Choose Balanced (Pill + 6% inactive opacity reduction), Minimal (Pill), Ambient (8% reduction), Dynamic (pulse), Clean (active app on YASB), Classic (borders and 10% reduction) or Off. Focus Trail stays active in every mode, including Off. |
| Indicador de foco → Personalizado | ↑/↓ selects a field, ←/→ adjusts it, Enter saves and Esc cancels. Choose Pill, Dot, borders or no marker. Configure color, position, size, animation, opacity, pulse and YASB independently. Preferences live in `~/.config/focus.local.json`. Click the YASB app to toggle the title. |
| `settings` → Espaçamento | Set WezTerm padding or choose Personalizado. Select a side with ↑/↓, adjust with ←/→ (Shift for 4 px), Enter saves and Esc cancels. Stored separately in `~/.config/wezterm-padding.local` (left, right, top, bottom in pixels). |
| `Alt + Shift + B` / `Alt + Ctrl + B` | Open Status Bar styles (`bar`) / cycle YASB layouts. Run `starprompt` to open the Starship page. Both commands still accept `list`, `next` or a preset name. |
| `Alt + Shift + T` | Visual Palette Switcher (`rofi`-style picker + live border preview + `Ctrl + W` Wallpaper Picker + `Ctrl + G` OKLCH *Matugen*-style dynamic palette extraction + `Ctrl + L` Dark/Light `dawn` toggle + `Ctrl + B` square ↔ rounded corners) |
| `Alt + N` / `Alt + Shift + N` | Notification Center drawer (`swaync`-style in YASB) / Toggle Do Not Disturb (Focus Assist + OSD) |
| `Ctrl + Alt + N` / `Ctrl + Alt + F9 / F10` | Night Light (`hyprsunset` GPU gamma toggle `4200K ↔ 6500K` / warmer `-300K` / cooler `+300K` in OSD) |
| `Ctrl + Alt + M` / `Ctrl + Alt + F11 / F12` | OSD Mic Mute toggle (synced with YASB) / DDC/CI external monitor brightness −5% / +5% *(+ volume keys, CapsLock &amp; binding-mode HUD)* |
| `Alt + F` / `Alt + T` / `Alt + Shift + Space` | Toggle fullscreen / tiling / centered floating |
| `Alt + M` / `Alt + V` / `Alt + C` | Minimize / toggle tiling direction / cycle focus |
| `Alt + R` / `Alt + U I O P` | Resize mode / step resize |
| `Alt + 1–9` / `Alt + Shift + 1–9` | Switch workspace (`slidefade` animation) / move window to workspace (follow) |
| `Alt + Ctrl + 1–9` | Move focused window silently to workspace 1–9 |
| `Alt + A` / `Alt + S` / `Alt + D` | Previous / next active workspace on monitor / recent workspace |
| `Alt + Shift + A / S / D / F` | Move active workspace to left / down / up / right monitor |
| `PrintScreen` / `Ctrl + PrintScreen` | Flameshot GUI region capture / full screen to clipboard |
| `Alt + Shift + R` / `W` / `P` / `E` | Reload config / redraw / pause bindings / exit GlazeWM |

#### Kanata, mousemaster (`Meh = Right Shift`) &amp; Espanso

| Shortcut | Action |
| :--- | :--- |
| `Caps Lock` *(tap / hold)* | `Esc` on tap / **Global Nav Layer** on hold (`HJKL` arrows, `U/O` Home/End, `I/P` PgDn/PgUp, `Bspc` delete word, `D` Del, `Tab` real Caps Lock) |
| `Ctrl + Alt + Space` | Espanso fuzzy snippet search (`:date`, `:dt`, `:hoje`, `:email`, `:gh`, `:pr`, `:cb`, `:->`, etc.) |
| `Meh + F` | Hint Grid *(2 keys → jump &amp; click; hold to drag)* |
| `Meh + Space` | UI Hints *(Vimium-style overlay on active window controls)* |
| `Meh + M` | Normal Mode *(HJKL cursor, `a`/`d` speed, `m/,/.` clicks, `r/e/w/t` scroll, `v` drag, hold `F1` cheatsheet)* |
| `Meh + G` | Bisection Grid *(quadrants `u/i/j/k`)* |
| `Meh + S` / `Meh + ;` | Jump between monitors / cursor position history |

#### WezTerm & PowerShell (shell integration, Atuin, sessionizer)

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Shift + K / J` | Jump to previous / next prompt (OSC 133) |
| `Ctrl + Shift + Click` | Select the whole output of a command (`SemanticZone`) |
| `Ctrl + Shift + X` / `Y` | Copy Mode (Vim) / Char Select (emoji, Nerd Font, Unicode) |
| `Ctrl + Shift + S` / `Ctrl + Shift + Alt + S` | Project Sessionizer: named tab / named tab + 2 panes |
| `Ctrl + R` | Atuin offline history search (`Enter` run, `Tab` edit) |
| `p` / `pdev` / `pn` | Project sessionizer in shell: cd / tab + split / new isolated window |
| `<cmd> <Tab>` | Carapace completion for git, docker, cargo, uv, scoop, winget, etc. |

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
<summary><strong>Manual Restore</strong> · Windhawk (53 mods), Phase 3 (Nilesoft + Lock Screen + Inter) &amp; Discord Vencord</summary>
<br />

#### Windhawk (53 mods — 30 active, 23 disabled)
Install [Windhawk](https://windhawk.net), exit it completely (including tray), then run as **Administrator** inside the repo root:

```powershell
Copy-Item ".\extras\windhawk\userprofile.json" "C:\ProgramData\Windhawk\userprofile.json" -Force
reg import ".\extras\windhawk\mods-settings.reg"
```

Restart Windhawk to reload all 53 mods, then run `.\extras\windhawk\setup-windhawk-ctl-acl.ps1` once as **Administrator** to enable zero-UAC live palette/corner syncing (`Alt+Shift+T` / `Ctrl+L` / `Ctrl+B` across all 11 visual mods) and fail-closed zero-UAC mod/exclusion management via `windhawk-ctl.ps1` (keeping critical login/DWM mods and `C:\ProgramData\Windhawk` Admin-only; full docs in [`extras/windhawk/README.md`](./extras/windhawk/README.md)).

#### Windows Themes, Nilesoft Shell, Lock Screen &amp; Global Font
Native Windows theming is synchronized automatically from `palette.yaml` via [`extras/windows-themes/apply-windows-theme.ps1`](./extras/windows-themes/apply-windows-theme.ps1) during `switch_palette.ps1` (`Alt+Shift+T`) and `chezmoi apply` (zero UAC): live 8-stop `AccentPalette` + DWM accent, `AppsUseLightTheme`/`SystemUsesLightTheme` + `EnableTransparency`, Win32 colors + `Custom.theme`, slim `WindowMetrics`, programmatic per-palette `.msstyles` recoloring (`scripts/msstyles_recolor.py`, cached in `C:\ProgramData\chezmoi-theme-sync\msstyles\` with verified DWM-1 read ACLs) based on buttonless **Niivu AYU — Dark (Night) NA** / **AYU — Light NA** (requires Windhawk `uxtheme-hook`), adaptive **Bibata-Modern-Ice** (dark) / **Bibata-Modern-Classic** (light) cursor (`v2.0.7`) via [`apply-bibata-cursor.ps1`](./extras/windows-themes/apply-bibata-cursor.ps1), `Inter` v4.1 GUI font, and `hyprlock`-style Lock Screen rendering (`scripts/render_lockscreen_wallpaper.py`).  
Run [`extras/windows-themes/setup-phase3-admin.ps1`](./extras/windows-themes/setup-phase3-admin.ps1) once as **Administrator** to install/curate **Nilesoft Shell** (with zero-UAC ACLs on `shell.nss` and `imports/*.nss`), provision Lock Screen `PersonalizationCSP` + Liquid Glass clock, and optionally run [`extras/windows-themes/apply-system-font-substitute.ps1`](./extras/windows-themes/apply-system-font-substitute.ps1) to substitute `Segoe UI` → `Inter` globally (preserving icon fonts, with `-Revert` rollback). Full restore commands are documented in [`extras/windows-themes/README.md`](./extras/windows-themes/README.md).

#### Discord (Vencord)
If Discord is installed after running `bootstrap.ps1`, close Discord and run:

```powershell
VencordInstallerCli -install -branch stable
```

The theme `rose-pine-nebula.theme.css` is synced by `chezmoi` and settings/plugins are merged idempotently by `bootstrap.ps1`.

</details>

---

<p align="center">
  <b>Built for flow on Windows 11 — single palette, zero clutter.</b>
</p>

<p align="center">
  <a href="https://github.com/httpSnooow">
    <img src="https://img.shields.io/badge/GitHub-%40httpSnooow-1a1720?style=flat-square&logo=github&logoColor=0c0b0f&labelColor=bea3c7" alt="GitHub @httpSnooow" />
  </a>
  <a href="https://linkedin.com/in/gedo">
    <img src="https://img.shields.io/badge/LinkedIn-in%2Fgedo-1a1720?style=flat-square&labelColor=9ccfd8" alt="LinkedIn" />
  </a>
  <a href="mailto:gededeus@gmail.com">
    <img src="https://img.shields.io/badge/Email-gededeus@gmail.com-1a1720?style=flat-square&logo=gmail&logoColor=0c0b0f&labelColor=c4a7e7" alt="Email" />
  </a>
</p>
