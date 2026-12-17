# Design: Palette Single Source of Truth (`palette.yaml` Compiler + Chezmoi Auto-Deploy)

**Date:** 2026-12-16  
**Size:** Project (palette schema expansion, stdlib Python compiler/sync engine, ~38 active config targets, Neovim & C# token decoupling, chezmoi `run_onchange_` deploy automation, reversibility & drift-guard tests)  
**Status:** Draft (pending builder check and user approval)

---

## Intent & Why

Currently, `dot_config/colors/palette.yaml` acts only as documentation: aside from two Python asset generators (`scripts/generate_assets.py` and `scripts/generate_fastfetch_ghost.py`) and pytest verification helpers, all ~38 active configuration files across terminal, shell, TUIs, editors, WM, bar, launcher, browser, and Discord hardcode colors independently across 10 different serialization formats (`#rrggbb`, `rrggbb`, `#rrggbbaa`, WPF `#AARRGGBB`, `rgba(...)`, JS `[r,g,b]`, ANSI `48;2;r;g;b`, CmdPal `{A,R,G,B}`, Fastfetch `{##hex}`, and CSS custom properties).

Editing a single color—or experimenting with an entirely new palette—requires hunting down dozens of files, translating alpha channels between RGBA and ARGB, updating 3 duplicate IDE `settings.json` files, rebuilding `bat` cache, injecting Zebar's LevelDB store, copying `.chezmoiignore`d app configs, and recompiling C# helpers.

The goal is a **true single source of truth** in `dot_config/colors/palette.yaml` that:
1. Preserves **100% of current colors** (including distinct out-of-palette shades such as terminal brights, diff tints, macOS traffic lights, and the `dawn` light palette), unifying only 5 perceptually near-identical shades (CIELAB ΔE ≤ 3.3).
2. Supports **both** workflows: fine-tuning any individual derived/accent token explicitly AND switching the entire theme by changing only the 12 core hexes (via `"auto"` mathematical derivation).
3. Leaves no active app behind—including `.chezmoiignore`d apps, `bat` cache, Zebar LevelDB, and custom C# GlazeWM helpers.
4. Remains **100% reversible** to the exact pre-migration state, with zero runtime lock-in and zero Python/Node requirement in `bootstrap.ps1`.

---

## Goals, Non-Goals & Anti-Goals

### Goals
- Expand `dot_config/colors/palette.yaml` into a complete, backward-compatible palette contract covering core tokens (`base`, `accent`, `extra`), derived tokens (`derived`, `diff`), chrome utilities (`chrome`), and the light palette (`dawn`), with explicit current hexes by default and `"auto"` derivation support.
- Build a zero-dependency (Python 3.12 stdlib) palette compiler (`scripts/palette_lib.py` + `scripts/sync_palette.py`) supporting `--write` (default), `--check` (CI/test drift gate, non-zero exit if any target is out of sync), `--diff`, and `--auto-derived` (preview/apply with automatic derivation).
- Unify all ~38 active config targets plus README SVGs, README badges, and Fastfetch half-block fallback from `palette.yaml` without blind hex find-and-replace.
- Decouple repeated color blocks cleanly:
  - Neovim: 4 Lua files consume one generated `AppData/Local/nvim/lua/palette.lua`.
  - VS Code / Antigravity IDE / Cursor: share one color/webview generator while preserving each IDE's unique settings and JSONC comments.
  - CSS targets (VS Code, Vencord, Zen Chrome/Content/DevTools/Web, Startpage, Vimium): centralize hex + RGB triplet custom properties (`--rp-*-rgb` / `--rpn-*-rgb`) so alpha transparencies derive cleanly via `rgba(var(...), a)` and non-color CSS remains freely editable.
  - C# GlazeWM helpers (`power-menu` and `focus-trail`): read palette colors at runtime from JSON (`theme.json` / `config.json`) with safe compiled fallbacks, avoiding `.exe` recompilation on palette edits.
- Add a chezmoi `run_onchange_after_sync-extra-themes.ps1.tmpl` script that deploys `.chezmoiignore`d configs (`windows-terminal`, `flow-launcher`, `btop`, `powertoys/CmdPal`), rebuilds `bat` cache, applies Zebar's LevelDB preset, and rebuilds C# `.exe` helpers only when `.cs` sources change.
- Guarantee 3-layer reversibility (annotated Git tag + backup branch before first commit, visual parity invariant with current palette, plain committed dotfiles with zero lock-in).

### Non-Goals
- Migrating **legacy/inactive** files still stored in the repo: `komorebi.json`, `applications.json`, `start-komorebi.ps1`, `executable_start-komorebi.vbs`, `dot_config/komorebi*`, `dot_glzr/zebar/rose-pine-custom/`, `dot_glzr/zebar/vanilla-clear/`, `dot_glzr/zebar/syszebar-komorebi/`, `AppData/Local/nvim/colors/{custom,dosbox,dosbox-black}.vim`, `AppData/Local/nvim/lua/utils/color_overrides.lua`, `AppData/Local/nvim/assets/md*.css`, and `dot_config/fastfetch/config.backup.jsonc`.
- Automating **OS-level binaries / admin-gated registry mods**: `windows-themes/AYU/*.msstyles` (compiled PE binary), `windows-themes/Custom.theme`, `windhawk/mods-settings.reg` (UTF-16LE `HKLM` admin registry import with third-party presets), and `powertoys/FancyZones/settings.json` (kept at its current colors untouched).
- Replacing third-party closed presets when switching color families: `workbench.colorTheme` extension in VS Code/Antigravity/Cursor (UI/chrome/terminal/markdown are fully driven by `colorCustomizations`; syntax tokens remain governed by the installed theme extension unless a future task adds `editor.tokenColorCustomizations`), `agy-powerline`'s `"theme": "dark-rose-pine"` preset (its `gradient` IS synced), Vencord's remote `ShikiCodeblocks` URL in `bootstrap.ps1`, and manual Vimium backup import inside Zen Browser (`dot_config/zen/vimium-options.json` IS synced, but Firefox/Zen WebExtension security requires manual restore click).
- Fixing the pre-existing unrelated failure in `scripts/test_terminal_workflow.py:81` (`gh completion -s powershell` vs lazy-loaded `& $ghCmd.Source completion -s powershell`).

### Anti-Goals
- **No blind hex string replacement:** Replacing `#0c0b0f` with regex across files breaks if two tokens ever swap or share values, and corrupts unrelated sections (e.g., other schemes in `windows-terminal/settings.json` or `vague.nvim` in `colorscheme.lua`).
- **No `.tmpl` sprawl across daily-edited dotfiles:** Users must continue editing keybinds, rules, and layout CSS directly in `dot_wezterm.lua`, `glazewm/config.yaml`, `Code/User/settings.json`, etc., without fighting duplicate template files or losing editor syntax highlighting/linting.
- **No destruction of comments, BOM, or line endings:** JSONC `//` comments, PowerShell UTF-8 BOM (required by Windows PowerShell 5.1 for Unicode glyphs), and existing LF/CRLF endings must be preserved verbatim.
- **No Python/Node runtime dependency in `bootstrap.ps1`:** Clean-machine bootstrap must keep working with pure PowerShell + Scoop + chezmoi because rendered config files remain committed in Git.

---

## Constraints

- **Platform & Runtime:** Windows 11, PowerShell 5.1 & PowerShell 7 (`pwsh`), Python 3.12+ (stdlib-only for `scripts/palette_lib.py` and `scripts/sync_palette.py`; Pillow remains optional only for `generate_fastfetch_ghost.py` image quantization), `.NET Framework 4.x csc.exe` (`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`, C# 5 syntax — no C# 6+ features like `$""` string interpolation or `?.` null-conditional operator!).
- **Backward Compatibility with `palette.yaml`:** Existing `base.<token>.hex` and `accent.<token>.hex` structure (plus `rgb`/`hsl` metadata) must remain valid and consistent.
- **Color Fidelity:** Every current non-palette color with CIELAB ΔE > 3.3 must keep its exact hex value in `palette.yaml` by default.
- **File Encoding & Formatting:**
  - `readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1` MUST retain UTF-8 with BOM (`utf-8-sig`).
  - JSONC files (`Code`, `Antigravity IDE`, `Cursor`, `windows-terminal`, `fastfetch`) MUST retain all `//` comments and non-color settings.
  - Existing LF vs CRLF line endings per file MUST be preserved to prevent noisy diffs.
- **No Tracked Binaries in Chezmoi Source:** Existing tests (`test_hyprland_wm_setup.py`) assert that `*.exe`, `*.pdb`, `*.log` never exist inside `dot_glzr/power-menu/` (and by consistency `dot_glzr/focus-trail/`). Compiled `.exe`s are built directly into `$HOME\.glzr\<tool>\` (destination), never into the chezmoi source tree.
- **Fastfetch Half-Block Offline Regeneration:** `sync_palette.py` must regenerate `dot_config/fastfetch/ghost-halfblock.txt` from the already-tracked `dot_config/fastfetch/images/ghost.png` locally (never requiring network download of GitHub avatar during palette sync); if Pillow is unavailable in a minimal environment, emit a clear warning or skip only the raster step when `ghost.png` is unchanged.

---

## Approaches Considered

1. **Option 1 — Pure Chezmoi Templates (`.chezmoidata/palette.yaml` + `.tmpl` everywhere + `run_onchange_`) *(Not picked)***
   - *How it works:* Convert all ~38 files to `.tmpl` using Go `text/template` reading `.chezmoidata/palette.yaml`.
   - *Trade-offs:* Native single-step `chezmoi apply`, zero Python dependency. **Rejected** because Go templates cannot cleanly compute color math (`"auto"` derivation of brights/diffs/glass, RGB extraction, `#AARRGGBB` vs `#RRGGBBAA`), `.tmpl` breaks editor syntax/linting and GitHub readability, README SVGs still require Python, and all 9 existing `scripts/test_*.py` suites would need rewriting around `chezmoi execute-template`.
2. **Option 2A — Full-File Template Compiler (`palette/templates/*.tmpl` → rendered repo files) *(Not picked)***
   - *How it works:* Store full copies of all ~38 files as templates and render every file from scratch into the repo.
   - *Trade-offs:* Simplest renderer logic, zero risk of marker mistakes. **Rejected** because large hybrid files (`dot_wezterm.lua`, `Microsoft.PowerShell_profile.ps1`, 3 IDE `settings.json` files, `rose-pine-nebula.css`, `glazewm/config.yaml`) contain hundreds of lines of keybinds, window rules, and layout CSS—duplicating them forces editing a separate template file for non-color changes and risks clobbering manual edits.
3. **Option 2B — Token-Isolation & Surgical-Block Compiler (`palette.yaml` → `scripts/sync_palette.py`) + Chezmoi `run_onchange_` *(Picked)***
   - *How it works:* Pure-theme files are generated in full; hybrid files either import a single generated palette module (`lua/palette.lua`, `theme.json`) or have surgical, deterministic color-block updates (CSS `:root` token blocks, structured JSONC property spans, or comment-fenced `@palette:start`..`@palette:end` sections). A chezmoi `run_onchange_after_sync-extra-themes.ps1.tmpl` handles post-deploy of `.chezmoiignore`d targets, `bat` cache, Zebar LevelDB, and C# builds.
   - *Trade-offs:* Slightly more targeted patcher code per file format inside `scripts/sync_palette.py`, in exchange for: keeping normal `chezmoi edit` ergonomics on every daily config, full color math (`"auto"` + explicit), zero Python in `bootstrap.ps1`, readable GitHub files, intact pytest suite + `--check` drift gate, and trivial reversibility.

---

## Palette Schema, Consolidation & Auto-Derivation

### 1. Color Consolidation Decisions (ΔE ≤ 3.3 only)

All 35 unique non-palette RGB colors across the ~38 active files were measured in CIELAB ΔE against the 12 core tokens. Exactly **5 colors** had ΔE ≤ 3.3 and are consolidated as follows:

| Current Color | Location(s) | Nearest Token | CIELAB ΔE | Decision |
| :--- | :--- | :--- | :---: | :--- |
| `#0e0d12` `rgb(14,13,18)` | Zen `rose-pine-nebula.css` (`--nebula-color-glass`, sidebar, `#ctrlTab-panel`) | `base.background` (`#0c0b0f`) | 1.03 | Unify into `base.background` *(Proposal call)* |
| `#0b0b0b` `rgb(11,11,11)` | `dot_glzr/focus-trail/config.json` (`color`) | `base.background` (`#0c0b0f`) | 1.93 | Unify into `base.background` *(Proposal call)* |
| `#16131c` `rgb(22,19,28)` | Vencord `--rp-surface-solid` | `base.surface` (`#1a1720`) | 1.97 | Unify into `base.surface` *(Proposal call)* |
| `#121116` `rgb(18,17,22)` | Zen popups/dialogs/statusbar/menus, Vimium `#vomnibar` | midpoint of `background` & `surface` | 2.50 | Unify with `#141219` into **`derived.glass` (`#141219`)** *(Our call per user)* |
| `#141219` `rgb(20,18,25)` | Zen `#urlbar`/`findbar`, Vencord `--rp-surface-glass`, Vimium HUD | `base.surface` (`#1a1720`) | 3.27 | Canonical value of **`derived.glass` (`#141219`)** *(Our call per user)* |

*(Why `derived.glass = #141219` instead of merging into `base.surface`: `#141219` preserves the intentional smoked-glass step between canvas `#0c0b0f` and cards `#1a1720` across Zen, Vencord, and Vimium while eliminating the redundant `#121116` which is ΔE < 1 from `#141219`.)*

All **other** distinct colors (ΔE ≥ 7.7) are **preserved verbatim** in `palette.yaml`, and pure structural neutrals (`#000000` for shadows / `#00000000` transparent, `#ffffff` for `rgba(255,255,255,0)`) remain structural CSS/JSON literals.

### 2. Expanded `dot_config/colors/palette.yaml` Schema

```yaml
# Top-level mode switch:
#   "explicit" (default) — uses each derived/diff hex as written below (or computes any entry set to "auto")
#   "auto"               — ignores explicit derived/diff hexes and derives them mathematically from base + accent
derived_mode: explicit

base:
  background: { name: "base", hex: "#0c0b0f", rgb: "rgb(12, 11, 15)", hsl: "hsl(270, 15%, 5%)" }
  surface:    { name: "surface", hex: "#1a1720", rgb: "rgb(26, 23, 32)", hsl: "hsl(264, 16%, 11%)" }
  overlay:    { name: "overlay", hex: "#26222f", rgb: "rgb(38, 34, 47)", hsl: "hsl(264, 16%, 16%)" }
  muted:      { name: "muted", hex: "#6e6a86", rgb: "rgb(110, 106, 134)", hsl: "hsl(252, 12%, 47%)" }
  text:       { name: "text", hex: "#f8f2f5", rgb: "rgb(248, 242, 245)", hsl: "hsl(330, 40%, 96%)" }
  subtle:     { name: "subtle", hex: "#908caa", rgb: "rgb(144, 140, 170)", hsl: "hsl(252, 14%, 61%)" }

accent:
  love: { name: "love", hex: "#eb6f92", rgb: "rgb(235, 111, 146)", hsl: "hsl(343, 76%, 68%)" }
  gold: { name: "gold", hex: "#f6c177", rgb: "rgb(246, 193, 119)", hsl: "hsl(35, 88%, 72%)" }
  rose: { name: "rose", hex: "#bea3c7", rgb: "rgb(190, 163, 199)", hsl: "hsl(285, 24%, 71%)" }
  pine: { name: "pine", hex: "#31748f", rgb: "rgb(49, 116, 143)", hsl: "hsl(197, 49%, 38%)" }
  foam: { name: "foam", hex: "#9ccfd8", rgb: "rgb(156, 207, 216)", hsl: "hsl(189, 43%, 73%)" }
  iris: { name: "iris", hex: "#c4a7e7", rgb: "rgb(196, 167, 231)", hsl: "hsl(275, 57%, 78%)" }

extra:
  border_inactive: { hex: "#a1a1a1", rgb: "rgb(161, 161, 161)", hsl: "hsl(0, 0%, 63%)" }
  cursor:          { hex: "#bea3c7", rgb: "rgb(190, 163, 199)", hsl: "hsl(285, 24%, 71%)" }

# Derived tokens: each accepts an explicit "#rrggbb" OR "auto"
derived:
  glass:       { hex: "#141219" } # auto: mix(base.background, base.surface, 0.55)
  pine_bright: { hex: "#3e8fb0" } # auto: lighten_hsl(accent.pine, +0.09)
  pine_dark:   { hex: "#285d73" } # auto: darken_hsl(accent.pine, -0.07)
  rose_bright: { hex: "#d4bddb" } # auto: mix(accent.rose, base.text, 0.38)
  text_strong: { hex: "#e0def4" } # auto: mix(base.text, accent.iris, 0.22)

diff:
  add:         { hex: "#16262f" } # auto: mix(base.background, accent.pine, 0.25)
  add_emph:    { hex: "#214050" } # auto: mix(base.background, accent.pine, 0.50)
  delete:      { hex: "#2d1a26" } # auto: mix(base.background, accent.love, 0.15)
  delete_emph: { hex: "#4a2238" } # auto: mix(base.background, accent.love, 0.28)

chrome:
  close:    { hex: "#ff5f56" }    # macOS traffic light red
  minimize: { hex: "#ffbd2e" }    # macOS traffic light yellow
  maximize: { hex: "#27c93f" }    # macOS traffic light green

dawn:
  background:  { hex: "#faf4ed" }
  surface:     { hex: "#f2e9e1" }
  surface_alt: { hex: "#fffaf3" }
  overlay:     { hex: "#ebe2d8" }
  muted:       { hex: "#797593" }
  subtle:      { hex: "#6e6a86" }
  text:        { hex: "#575279" }
  text_strong: { hex: "#423e5c" }
  love:        { hex: "#b4637a" }
  gold:        { hex: "#ea9d34" }
  gold_pill:   { hex: "#a86b15" }
  rose:        { hex: "#d7827e" }
  pine:        { hex: "#286983" }
  foam:        { hex: "#56949f" }
  iris_text:   { hex: "#795b9e" }
  iris_border: { hex: "#907aa9" }
```

*(Note on `rgb:` / `hsl:` metadata in `palette.yaml` itself: `sync_palette.py` also keeps the `rgb:` and `hsl:` lines inside `base:`/`accent:`/`extra:` synchronized with each `hex:` automatically if a user only edits `hex:`, so a user switching themes only ever edits `hex:` lines! `extra.cursor` also accepts `"auto"` → mirrors `accent.rose`.)*

### 3. Deterministic `"auto"` Derivation Rules
When a token in `derived:` or `diff:` has `hex: "auto"` (or when `derived_mode: auto` or `--auto-derived` is active):
- `mix(c1, c2, t)` performs linear sRGB channel interpolation `round(c1 * (1 - t) + c2 * t)` clamped to `[0, 255]`.
- `shift_lightness(c, delta)` converts to HSL via `colorsys.rgb_to_hls`, shifts `L` by `delta` clamped to `[0.05, 0.95]`, and converts back to RGB.
- Exact formulas:
  - `derived.glass` = `mix(base.background, base.surface, 0.55)`
  - `derived.pine_bright` = `shift_lightness(accent.pine, +0.09)`
  - `derived.pine_dark` = `shift_lightness(accent.pine, -0.07)`
  - `derived.rose_bright` = `mix(accent.rose, base.text, 0.38)`
  - `derived.text_strong` = `mix(base.text, accent.iris, 0.22)`
  - `diff.add` = `mix(base.background, accent.pine, 0.25)`
  - `diff.add_emph` = `mix(base.background, accent.pine, 0.50)`
  - `diff.delete` = `mix(base.background, accent.love, 0.15)`
  - `diff.delete_emph` = `mix(base.background, accent.love, 0.28)`
  - `extra.cursor` = `accent.rose`

These formulas produce colors perceptually faithful to the current Rosé Pine × Nebula shades AND generalize cleanly to any arbitrary dark theme (Nord, Gruvbox, Catppuccin, Tokyo Night, etc.).

---

## Complete Target Inventory & Sync Mechanisms

Every active target falls into one of **3 clean mechanisms**:

### Mechanism 1: Full Generated Dedicated Theme / Token Files (10 targets + 12 asset outputs)
These files contain purely color/theme definitions (or generated assets) and are rendered deterministically in full from `palette.yaml`:

| # | Target File | Format / Notes |
| :---: | :--- | :--- |
| 1 | `AppData/Local/nvim/lua/palette.lua` *(new)* | Lua module exporting `base`, `surface`, `overlay`, `muted`, `subtle`, `text`, `love`, `gold`, `rose`, `pine`, `foam`, `iris`, `diff_add`, `diff_delete` |
| 2 | `dot_glzr/power-menu/theme.json` *(new)* | JSON palette consumed at runtime by `glazewm-power-menu.exe` (7 base/surface/text/rose + 5 action accents) |
| 3 | `dot_config/bat/themes/Rose-Pine-Nebula.tmTheme` | XML plist (`#rrggbb`) |
| 4 | `btop/themes/rose-pine-nebula.theme` | INI-style `theme[key]="#rrggbb"` |
| 5 | `AppData/Roaming/yazi/config/theme.toml` | TOML (`#rrggbb`); preserves `syntect_theme` path |
| 6 | `dot_local/share/posting/themes/rose-pine-nebula.yaml` | YAML (`#rrggbb`) |
| 7 | `flow-launcher/Themes/Rose Pine Nebula.xaml` | WPF XAML (**`#AARRGGBB`** uppercase & `#RRGGBB` uppercase; alpha prefix preserved per element) |
| 8 | `zebar/syszebar-preset.json` | JSON (`syszebar-custom-color`, `syszebar-typography.textColor`, `syszebar-module-colors.*`) |
| 9 | `assets/*.svg` (10 files) + `.github/assets/social-preview.svg` | Delegated to `scripts/generate_assets.py` (refactored to load `base`, `accent`, `derived.text_strong`, `chrome`, and `dawn` from `palette_lib.py` instead of hardcoding `DAWN`!) |
| 10 | `dot_config/fastfetch/ghost-halfblock.txt` | Delegated to `scripts/generate_fastfetch_ghost.py` reading local `dot_config/fastfetch/images/ghost.png` (no network call) + `palette_lib.py` |

### Mechanism 2: Refactored Runtime Consumers (6 files — zero hardcoded theme tables left!)
| # | File(s) | Refactor |
| :---: | :--- | :--- |
| 11 | `AppData/Local/nvim/lua/plugins/colorscheme.lua` | `rose-pine` setup reads `local p = require("palette")` for `palette.main` and `highlight_groups` (`vague.nvim` section untouched) |
| 12 | `AppData/Local/nvim/colors/rose-pine-nebula.lua` | Fallback colorscheme uses `pcall(require, "palette")` with inline fallback |
| 13 | `AppData/Local/nvim/lua/plugins/statusline.lua` | Lualine theme uses `local p = require("palette")` |
| 14 | `AppData/Local/nvim/lua/utils/dashboard.lua` | `M.palette = require("palette")` |
| 15 | `dot_glzr/power-menu/src/{PowerMenuForm,PowerMenuModel,Program}.cs` + `build.ps1` | Add `PowerMenuTheme.cs` loading `theme.json` beside the `.exe` via `JavaScriptSerializer` (`System.Web.Extensions.dll`, same pattern as `focus-trail/src/Config.cs`) with fallback defaults. Zero recompilation needed on future palette changes! |
| 16 | `dot_glzr/focus-trail/src/{Config,OverlayWindow}.cs` | Add optional `glintColor` property to `TrailConfig` (defaulting to `CoreColor`, fallback `#f8f2f5`) so `OverlayWindow.cs` lines 377 & 468 no longer hardcode `0xF8, 0xF2, 0xF5`! Existing `FileSystemWatcher` hot-reloads `config.json` automatically! |

### Mechanism 3: Surgical Block / Structured Patchers on Hybrid Configs (22 files)
All non-color settings, keybinds, window rules, comments, BOM, and EOLs remain completely untouched and directly editable by the user:

#### 3a. CSS & HTML Files (Unified `:root` Token Block + `--*-rgb` Triplets)
Each CSS file defines a clearly fenced `/* @palette:start */ ... /* @palette:end */` block at its `:root` (holding hex tokens AND `r, g, b` triplets such as `--rp-rose-rgb: 190, 163, 199;`), and all rules below reference `var(--...)` or `rgba(var(--...-rgb), <alpha>)`. That way, future CSS edits never fight the compiler, and `sync_palette.py` only rewrites the fenced `:root` block:

| # | Target File | Notes |
| :---: | :--- | :--- |
| 17 | `dot_config/vscode/custom.css` | `:root` block + traffic-light CSS vars (`--rp-traffic-close/min/max`) |
| 18 | `AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css` | `:root, .theme-dark, .theme-darker, .theme-midnight` token block (includes `--rp-pine-bright`, `--rp-pine-dark`, `--rp-glass-rgb`, traffic-light vars); preserves `@import` as first statement and `@container` toggles |
| 19 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/userChrome.css` | Uses CSS vars from imported `rose-pine-nebula.css` OR small fenced `:root` block (keeping `#26222f` and traffic light hexes visible in `userChrome.css` if needed, or updating `test_zen_setup.py` cleanly) |
| 20 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-nebula.css` | `:root` block with dark tokens, `--rpn-glass-rgb`, `--rpn-dawn-*` light tokens for `light-dark(...)`, container colors use `var(--rpn-*)` |
| 21 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/userContent.css` | Fenced `:root` token block (PDF.js + `about:*` + `about:config` + `about:home` reference vars) |
| 22 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-devtools.css` | Fenced `:root` / token block inside `@-moz-document` (DevTools + JSON Viewer + `view-source:`) |
| 23 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/chrome/rose-pine-web.css` | Fenced token block (GitHub, LeetCode, Google, YouTube, Twitch, MDN, ChatGPT/Claude reference vars) |
| 24 | `dot_config/zen/startpage/index.html` | Fenced `/* @palette:start */ ... /* @palette:end */` inside `<style>:root { ... }` |

#### 3b. JSON & JSONC Files (Structured Key/Span Patchers — Preserving All `//` Comments!)
| # | Target File | Surgical Scope |
| :---: | :--- | :--- |
| 25 | `AppData/Roaming/Code/User/settings.json` | Brace-balanced replacement of `"workbench.colorCustomizations"` and `"custom-ui-style.webview.stylesheet"` blocks (preserving all `//` comments & other settings) |
| 26 | `AppData/Roaming/Antigravity IDE/User/settings.json` | Identical shared renderer for those 2 blocks |
| 27 | `AppData/Roaming/Cursor/User/settings.json` | Identical shared renderer for those 2 blocks |
| 28 | `windows-terminal/settings.json` | Updates `"defaults"."cursorColor"` and the `"Rose Pine Nebula"` scheme object only (preserving all `//` comments & other built-in schemes untouched!) |
| 29 | `powertoys/CmdPal/settings.json` | Updates root `"CustomThemeColor"` `{ "A": 255, "R": ..., "G": ..., "B": ... }` from `base.surface` (preserving `DockSettings` and all 700+ other lines!) |
| 30 | `dot_config/zen/vimium-options.json` | Parses JSON, updates `/* @palette:start */ ... /* @palette:end */` inside `"userDefinedLinkHintCss"` string (keeping rules using `var(--rpn-*)`), writes back valid JSON |
| 31 | `dot_glzr/focus-trail/config.json` | Updates `"color"` (`base.background`), `"coreColor"` (`base.text`), `"outlineColor"` (`accent.rose`), `"pulseColor"` (`accent.rose`), `"glintColor"` (`base.text`) |
| 32 | `dot_agy-powerline/statusline.config.json` | Updates `"gradient"` (`"<accent.iris>-<accent.foam>"`) |
| 33 | `dot_config/fastfetch/config.jsonc` | Updates `display.color.keys` and the 3 fenced/matched color format strings (`gui@httpSnooow`, divider, 6 accent dots) preserving JSONC comments |

#### 3c. Non-CSS Hybrid Configs (Fenced Marker Blocks)
Using each language's native comment syntax (`# @palette:start` / `-- @palette:start` / `// @palette:start` / `<!-- @palette:start -->`):

| # | Target File | Fenced Block Scope |
| :---: | :--- | :--- |
| 34 | `dot_wezterm.lua` | Single `-- @palette:start` local `PALETTE` table at top; `format-tab-title`, `config.colors`, and `config.window_frame` all reference `PALETTE.*` |
| 35 | `dot_config/starship.toml` | `[palettes.rose_pine_nebula]` block |
| 36 | `readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1` | `$env:FZF_DEFAULT_OPTS` color flags + `$psrlColors` hashtable (including ANSI `48;2;R;G;Bm` from `base.overlay`); **UTF-8 BOM preserved** |
| 37 | `dot_gitconfig` | `[delta]` color keys + `[alias] lg` format line |
| 38 | `AppData/Local/lazygit/config.yml` | `gui.theme:` block |
| 39 | `AppData/Roaming/lazydocker/config.yml` | `gui.theme:` block |
| 40 | `dot_config/gh-dash/config.yml` | `theme.colors:` block |
| 41 | `dot_glzr/glazewm/config.yaml` | `focused_window.border.color` & `other_windows.border.color` |
| 42 | `dot_config/tacky-borders/config.yaml` | `active_color.colors`, `inactive_color`, `komorebi_colors` |
| 43 | `dot_gemini/antigravity-cli/statusline.mjs` | `const RGB = { ... };` block |
| 44 | `AppData/Roaming/zen/Profiles/6lejpm5c.Default (release)/user.js` | `user_pref("zen.theme.accent-color", ...)` line |
| 45 | `README.md` | Shields.io badge colors (`1a1720`, `0c0b0f`, `9ccfd8`, `bea3c7`, `c4a7e7`, `f6c177`) in top & footer badge blocks |

---

## Post-Deploy Automation (`chezmoi` `run_onchange_`)

To guarantee **zero forgotten apps** on `chezmoi apply`, add one chezmoi script:
`run_onchange_after_sync-extra-themes.ps1.tmpl`

Chezmoi automatically re-runs `run_onchange_` scripts **only when their rendered content changes**. By embedding SHA-256 hashes via chezmoi's `include` + `sha256sum` inside PowerShell comments at the top of the script, each step triggers deterministically:

- **Extra config deploys (triggered when their respective source files change):**
  1. `windows-terminal/settings.json` → `$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal*\LocalState\settings.json` (if installed)
  2. `flow-launcher/Themes/Rose Pine Nebula.xaml` → `$env:USERPROFILE\scoop\persist\flow-launcher\UserData\Themes\Rose Pine Nebula.xaml` (if Flow Launcher dir exists)
  3. `btop/themes/rose-pine-nebula.theme` → active Scoop or WinGet `btop` `themes\` dir (if installed)
  4. `powertoys/CmdPal/settings.json` → `$env:LOCALAPPDATA\Packages\Microsoft.CommandPalette*\LocalState\settings.json` (if installed)
- **Cache & LevelDB updates:**
  5. `bat cache --build` (only when `dot_config/bat/themes/Rose-Pine-Nebula.tmTheme` hash changes and `bat` is in PATH; respects `BAT_CONFIG_DIR`)
  6. `& "<sourceDir>\zebar\apply-syszebar-preset.ps1"` (only when `zebar/syszebar-preset.json` hash changes and Zebar LevelDB exists)
- **C# binary builds (separate hash block keyed ONLY on `.cs` files — does NOT run on palette edits!):**
  7. Compiles `dot_glzr/power-menu/src/*.cs` → `$HOME\.glzr\power-menu\glazewm-power-menu.exe` (via `csc.exe`, never writing `.exe` into chezmoi source!)
  8. Compiles `dot_glzr/focus-trail/src/*.cs` → `$HOME\.glzr\focus-trail\glazewm-focus-trail.exe` (safely stopping/restarting `glazewm-focus-trail.exe` only if rebuilding the binary)
- **Zen profile mirror:**
  9. If additional `*.Default*` profiles exist besides `6lejpm5c.Default (release)`, syncs updated `chrome/` & `user.js` to them (matching `bootstrap.ps1` logic).

*Safety rules for the `run_onchange_` script:*
- Uses per-component state hashes (stored in `$env:LOCALAPPDATA\chezmoi-theme-sync\state.json`) so changing ONLY `palette.yaml` never restarts `focus-trail` or recompiles C# binaries, and changing only `btop` doesn't unnecessarily restart Zebar!
- Never requires Administrator privileges; silently skips apps that are not installed on the machine.
- Does not break `bootstrap.ps1` (which remains self-contained for fresh installs).

---

## Reversibility & Safety Strategy

1. **Layer 1 — Exact Git Snapshot (Pre-Migration):**
   - Before the first implementation commit, create an annotated tag `pre-palette-sot` and backup branch `backup/pre-palette-sot` at current `HEAD` (`09eee4c`).
   - Full rollback at any point: `git -C (chezmoi source-path) checkout pre-palette-sot` followed by `chezmoi apply` (and `bootstrap.ps1`'s `Restore-ExtraConfigs` if desired) restores the repository and `$HOME` byte-for-byte to today's state.
2. **Layer 2 — Visual Parity & Drift Gate:**
   - With `palette.yaml` set to `derived_mode: explicit` and today's hex values, running `python scripts/sync_palette.py` produces an environment visually identical to today (differing only in the 5 approved ΔE ≤ 3.3 unifications).
   - Running `python scripts/sync_palette.py --check` exits `0` when every managed file matches `palette.yaml` and exits non-zero listing drifted files otherwise. This check runs inside `pytest` (`scripts/test_sync_palette.py`).
   - Also keep `git diff` clean and reviewable by committing logical milestones (schema/lib → pure themes → hybrid configs → Neovim/C# refactors → `run_onchange_` & tests).
3. **Layer 3 — Zero Lock-In:**
   - Every target file remains a standard, standalone config file in the repo and in `$HOME`. Deleting `scripts/sync_palette.py` and `run_onchange_after_sync-extra-themes.ps1.tmpl` leaves every tool working indefinitely without any runtime dependency.

---

## Testing Strategy & Existing Test Compatibility

### Compatibility with Existing `scripts/test_*.py`
Several existing tests read `palette.yaml` via raw regex `re.findall(r"#[0-9a-fA-F]{6}", text)` or check explicit hex literals in files we refactor:
- `scripts/test_discord_theme.py`: currently assumes every hex in `palette.yaml` (except `#a1a1a1`) must appear in Discord CSS. **Update:** use `palette_lib.load_palette()` so `core_palette` checks `base` + `accent` (12 tokens) and `allowed` includes `derived`, `chrome`, and `base`/`accent`.
- `scripts/test_setup_upgrades.py`: currently asserts `dashboard.lua` contains raw hexes. **Update:** assert `dashboard.lua` loads `require("palette")` and `AppData/Local/nvim/lua/palette.lua` defines all 12 core + diff tokens from `palette.yaml`.
- `scripts/test_zen_setup.py`: checks `#26222f` in `userChrome.css`, `--theme-body-background: #0c0b0f` in `rose-pine-devtools.css`, and hex subsets across all Zen CSS + Startpage. **Update:** keep all structural/functional assertions intact; update palette checks to validate via `palette_lib` (and allow CSS var references where appropriate, or keep `:root` declarations inside each file so every file still cleanly exposes its resolved palette hexes).
- `scripts/test_generate_assets.py` & `scripts/test_generate_fastfetch_ghost.py`: continue passing verbatim (`generate_assets.py` retains `load_nebula_palette` signature and behavior while reading `dawn`/`chrome`/`text_strong` from `palette_lib`).

### New Test Suite (`scripts/test_sync_palette.py` + C# `RunTests.cs`)
- **Schema & Validation:** rejects malformed hexes, missing required core tokens, invalid `derived_mode`.
- **Dual Mode Math:** verifies `explicit` mode preserves exact current hexes AND `"auto"` mode computes deterministic valid hexes for every `derived.*` and `diff.*` token on arbitrary input palettes.
- **Format Conversions:** unit tests for `#rrggbb`, `rrggbb`, `#rrggbbaa`, WPF `#AARRGGBB` (uppercase), `r, g, b`, `r;g;b`, `{A,R,G,B}`, `{##hex}`.
- **End-to-End Theme Swap Simulation (in `tmp_path`):** copies all managed targets to a temporary repo, replaces the 12 core hexes with an unrelated test palette (e.g., Nord) under `derived_mode: auto`, runs `sync_palette.py`, and verifies:
  1. Zero leftover old Rosé Pine core hexes in managed regions of all targets.
  2. Every JSON, JSONC (comment-stripped), YAML, TOML, XML/XAML, CSS (balanced braces/parens), Lua (`nvim --headless` syntax check if available), and PowerShell (AST parse check) file remains syntactically valid.
  3. UTF-8 BOM on `Microsoft.PowerShell_profile.ps1` and all JSONC `//` comments are preserved.
  4. Second run is a strict no-op (`--check` exits 0).
- **Live Repo Drift Gate:** `test_repo_is_in_sync_with_palette_yaml` asserts `sync_palette.py --check` returns 0 on the real repo.
- **C# Tests:** extend `dot_glzr/power-menu/tests/RunTests.cs` (test `PowerMenuTheme.LoadFromJson` valid/partial/missing/corrupt fallback) and `dot_glzr/focus-trail/tests/RunTests.cs` (test `glintColor` parsing + fallback).

---

## Decided Details vs Proposal Calls vs Left to the Builder

### Decided by Guilherme
- **Architecture:** Option 2 — Python palette compiler reading `palette.yaml` + chezmoi `run_onchange_` post-deploy.
- **Color preservation:** Keep all current colors even if outside the 12-color palette; unify only colors with minimal perceptual difference.
- **Derived mode:** Support both explicit hex control (defaulting to current colors) and `"auto"` derivation for full theme swaps.
- **Glass consolidation:** Delegated to us (resolved as `derived.glass = #141219` unifying `#121116` and `#141219`).
- **Reversibility:** Must be fully reversible to the exact current state.

### Proposal Calls (Review / Override Before Planning)
1. **Token-isolation / surgical patcher (Option 2B)** over full-file template copies (Option 2A), so daily edits to keybinds/rules/CSS happen directly in normal dotfiles.
2. **Exact 5 minimal-ΔE consolidations:** `#0e0d12` & `#0b0b0b` → `base.background` (`#0c0b0f`); `#16131c` → `base.surface` (`#1a1720`); `#121116` & `#141219` → `derived.glass` (`#141219`).
3. **Out-of-scope / untouched:** legacy files (`komorebi*`, unused Zebar packs, old `.vim` schemes), `windhawk/mods-settings.reg`, `windows-themes/`, `powertoys/FancyZones/settings.json`, and pre-existing failure in `test_terminal_workflow.py:81`.
4. **C# runtime theming:** refactor `power-menu` to read `theme.json` and `focus-trail` to read `glintColor` from `config.json` (eliminating recompilation on color edits), with `run_onchange_` compiling `.exe`s directly into `$HOME\.glzr\...` only when `.cs` sources change.
5. **Per-component state file** (`$env:LOCALAPPDATA\chezmoi-theme-sync\state.json`) inside `run_onchange_after_sync-extra-themes.ps1.tmpl` so changing one file doesn't unnecessarily restart unrelated apps (like Zebar or `focus-trail`).
6. **Pre-migration Git snapshot:** annotated tag `pre-palette-sot` + branch `backup/pre-palette-sot` at `HEAD` before any edits.

### Calls added after builder check (my calls, override if you disagree)
7. **All 8 color-checking test suites migrate to `palette_lib`** (`test_discord_theme`, `test_setup_upgrades`, `test_zen_setup`, `test_flow_launcher_theme`, `test_zebar_preset`, `test_hyprland_wm_setup`, `test_generate_assets`, `test_generate_fastfetch_ghost`). Literal Rosé Pine hexes in assertions become lookups (e.g. `P["accent"]["rose"]`), so `pytest` stays green after a real theme swap. Rosé Pine-specific regression is covered by one fixture test that pins the current `palette.yaml` values.
8. **`--auto-derived` is preview-only**: valid only with `--diff` (shows what auto-derivation would change, writes nothing). To apply auto-derivation permanently, the user sets `derived_mode: auto` (or `hex: "auto"` per token) in `palette.yaml`; the explicit hexes stay saved in the file, so switching back to `explicit` restores today's colors. The CLI never mutates `derived_mode`, and `--check` always evaluates against the mode written in `palette.yaml`.

### Left to the Builder
- Internal module layout inside `scripts/palette_lib.py` and `scripts/sync_palette.py` (exact helper function names, CLI flag ergonomics, colored terminal output formatting).
- Exact brace-balanced JSONC span parser implementation (stdlib-only, handling escaped strings and `//`/`/* */` comments safely).
- Exact CSS custom property naming consistency (`--rp-*` vs `--rpn-*` preserved per file to avoid churn in downstream selectors).
- Exact PowerShell error-handling and logging messages inside `run_onchange_after_sync-extra-themes.ps1.tmpl`.
- Exact order of commits during implementation, provided `pre-palette-sot` tag is created before the first edit and every commit keeps `pytest` green (excluding the pre-existing `test_terminal_workflow.py:81` failure).
