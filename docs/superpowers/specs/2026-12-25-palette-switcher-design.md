# Design: Palette Switcher Overlay (`glazewm-palette-switcher` + Hot-Reload + Wallpaper Engine)

**Date:** 2026-12-25  
**Size:** Project (native C# WinForms modal overlay, preset metadata & Wallpaper Engine schema extension, PowerShell/Python switch orchestrator with surgical hot-reload, GlazeWM/tacky-borders/chezmoi wiring, C# + pytest test suites)  
**Status:** Draft (pending approval)

---

## Intent & Why

The dotfiles repository already has a complete Single Source of Truth palette engine (`home/dot_config/colors/palette.yaml` + `palettes/*.yaml` + `scripts/sync_palette.py`) that compiles and deploys consistent colors to ~50 targets via `chezmoi apply`. However, switching themes in daily use is still a multi-step terminal chore (`python scripts/sync_palette.py --use <preset>` → `chezmoi apply`), does not update the desktop wallpaper in Wallpaper Engine, and does not hot-reload daemons that cache config in memory (`tacky-borders`, `window-animations`, `Flow.Launcher`).

The goal is a **Hyprland / `rofi` / `walker`-style palette manager** native to this Windows 11 GlazeWM setup that:
1. Opens in <50 ms on `Alt+Shift+T` as a compact, centered, keyboard-first floating modal on the focused monitor (without waking `AutoHideMouseCursor`).
2. Lets the user fuzzy-filter presets, navigate with `↑/↓` or `Ctrl+J/K`, see color swatches + live visual preview (modal re-theming + ephemeral `tacky-borders` IPC color preview without touching disk), and see the linked Wallpaper Engine thumbnail (or a live GDI+ mini-desktop mockup fallback).
3. Applies the chosen palette + Wallpaper Engine wallpaper + surgical hot-reload in **one Enter press (~1.5–2.5 s)** while keeping `chezmoi`, Git, `sync_palette.py --check`, all workspaces/scratchpads, and the `mousemaster` → `Kanata` LIFO hook invariant completely intact.
4. Scales cleanly from today's 3 presets to 20+ presets once the planned Phase 2 palette generator lands.

---

## Goals, Non-Goals & Anti-Goals

### Goals
- **Native C# WinForms Modal (`home/dot_glzr/palette-switcher/`):** Built with `.NET Framework 4.x csc.exe` (matching `power-menu` and the other 6 GlazeWM helpers; zero extra runtime dependencies, C# 5 compatible).
- **Compact `rofi`/`walker` Layout:** Top fuzzy search bar, left scrollable preset list (name, active badge, 6 accent swatches), right preview pane (Wallpaper Engine thumbnail or GDI+ mini-desktop preview + palette metadata/swatch grid + wallpaper binding label), bottom keybind hint bar + inline applying/error status bar.
- **Safe Live Preview on Navigation:** Moving selection re-paints the modal itself in the highlighted preset's colors and asynchronously sends a debounced (~80 ms) `tacky-borders.exe set-color` IPC command (never writing files). Because the modal holds foreground focus (and is ignored by `tacky-borders`), all visible tiled windows behind it enter the inactive state; therefore, live preview temporarily applies the hovered preset's active gradient (`derived.rose_dark` → `derived.iris_dark`) to **both** `--active` and `--inactive` so background window borders visibly reflect the hovered preset *(builder call)*. Pressing `Esc`, toggling `Alt+Shift+T`, or losing focus without confirming calls `tacky-borders.exe reload` to restore normal active/inactive border colors cleanly.
- **Deterministic Apply + Surgical Hot-Reload (`scripts/switch_palette.ps1`):**
  1. Acquires a single-flight lock (`Local\GlazeWMPaletteSwitch_ApplyLock`) to prevent concurrent writes.
  2. **Safe-Mode Pre-Flight Drift Check** (default; skipped only when `-Force` is explicitly passed): runs `chezmoi status --exclude scripts` and inspects column 0 (destination-vs-last-applied drift). If any managed file in `$HOME` has unsynced local edits, aborts **before** mutating the repo and returns a clear error listing the drifted path(s) so the modal displays it inline without losing local changes or leaving partial repo edits.
  3. Runs `python scripts/sync_palette.py --use <preset>` (full sync including all ~50 targets + 13 SVGs + `ghost-halfblock.txt`, keeping `--check` 100% green).
  4. Runs `chezmoi apply --no-tty` (or `chezmoi apply --force` when `-Force` is passed), deploying `$HOME`, `extras/`, `bat cache`, CopyQ, and Codex.
  5. Executes **surgical hot-reload** (never restarting GlazeWM or touching `mousemaster`/`Kanata`):
     - `tacky-borders.exe reload` (IPC — also restores normal active/inactive colors after live preview)
     - `glazewm command wm-reload-config` (IPC)
     - `glazewm-window-animations.exe --stop` followed by relaunching `glazewm-window-animations.exe`
     - Background restart of `Flow.Launcher` (opt-out via `-SkipFlowRestart`; reloads XAML theme without stealing focus)
     - Native auto-reload targets need zero action (`YASB` `watch_stylesheet: true`, `WezTerm`, `glazewm-focus-trail` `FileSystemWatcher`, VS Code/Antigravity/Cursor, Windows Terminal, Vencord, `power-menu`, CLIs/TUIs).
  6. Applies the preset's linked **Wallpaper Engine** configuration via `wallpaper64.exe -control ...` (always going through Wallpaper Engine—even for local image files—so per-wallpaper customizations configured inside Wallpaper Engine are preserved).
- **Flexible Wallpaper Engine Binding (Supporting All Modes):**
  - Optional `wallpaper:` block in `palettes/<name>.yaml` (and optional untracked machine-local override `~/.config/colors/wallpapers.local.json`) supporting:
    - `profile: "<WE Profile Name>"` → `wallpaper64.exe -control openProfile -profile "<name>"`
    - `playlist: "<WE Playlist Name>"` → `wallpaper64.exe -control openPlaylist -playlist "<name>"`
    - `file: "<workshop-id | project.json | local image>"` → `wallpaper64.exe -control openWallpaper -file "<resolved>"`
    - `monitors:` map (`0: ...`, `1: ...`) → per-monitor `openWallpaper -file "<resolved>" -monitor <idx>`
    - Optional `preview: "<path>"` override for the modal thumbnail.
  - Presets with no `wallpaper:` section switch colors only and leave Wallpaper Engine untouched.
- **Preset Metadata (`meta:`):** Optional `meta: { name, description }` in `palettes/*.yaml` (falling back to human-formatted filename stem).
- **Full Repo Integration & Testing:**
  - Keybinding `alt+shift+t` + ignore rules for `glazewm-palette-switcher` in `glazewm/config.yaml.tmpl` and `tacky-borders/config.yaml`.
  - Automated build + hash tracking in `home/run_onchange_after_sync-extra-themes.ps1.tmpl`.
  - Unit tests for C# logic (`home/dot_glzr/palette-switcher/tests/RunTests.cs`) and Python/PS1 integration (`scripts/test_palette_switcher.py` + updates to `scripts/test_palette_lib.py` / `scripts/test_hyprland_wm_setup.py`).

### Non-Goals
- **Phase 2 Palette Generator (from wallpaper / `matugen` / Base16 importer):** Deferred to a follow-up project. However, our dynamic `.yaml` scanning and `meta:`/`wallpaper:` schema are designed so any `.yaml` dropped into `palettes/` appears immediately in the modal without recompiling.
- **In-modal Wallpaper Browser/Picker for all 71 Workshop items:** The modal previews and switches the wallpaper bound to each palette preset; choosing/curating which wallpaper goes into a preset happens in the preset `.yaml` / `wallpapers.local.json` or Wallpaper Engine UI.
- **Restarting GlazeWM, `Kanata`, `mousemaster`, or `YASB`:** Explicitly avoided.
- **Editing Windhawk registry or Windows `.msstyles` themes:** Out of scope (admin-gated / compiled binaries).

### Anti-Goals
- **No GlazeWM full restart on theme switch:** Kills 14 processes, uncloaks hidden workspaces, drops tiling/scratchpad state, and risks breaking the `mousemaster` → `Kanata` LIFO `WH_KEYBOARD_LL` hook ordering.
- **No second parallel config-write path outside `chezmoi`:** All config mutations flow through `sync_palette.py` → `chezmoi apply` so `sync_palette.py --check` never drifts and Git history stays clean.
- **No tracked binaries in chezmoi source:** `.exe`, `.pdb`, `.log` must never be created inside `C:\Users\forro\.local\share\chezmoi\home\dot_glzr\palette-switcher\`; build outputs go to `$HOME\.glzr\palette-switcher\`.
- **No breaking `_parse_yaml` minimal subset:** Preset `.yaml` extensions (`meta:`, `wallpaper:`) must use only block maps, inline maps, and scalars (no YAML `- ` list syntax), keeping `scripts/palette_lib.py` stdlib-only and backward-compatible.
- **No silent apply failures:** If `sync_palette.py` or `chezmoi apply` fails, the modal displays the error message inline (and logs details to `palette-switcher.log`) rather than closing silently.

---

## Constraints

- **C# Compiler:** `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` (C# 5 language level — no `$""` string interpolation, no `?.`, no `nameof()`, no pattern matching). References limited to built-in .NET 4.x assemblies (`System.dll`, `System.Core.dll`, `System.Drawing.dll`, `System.Windows.Forms.dll`, `System.Web.Extensions.dll`).
- **Focused-Monitor Placement:** Must use `GetForegroundWindow()` + `Screen.FromHandle(...)` (exact `power-menu` pattern) so opening via keyboard never jumps to the secondary monitor where the hidden cursor last rested.
- **Single-Instance Toggle:** Named `Mutex` (`Local\GlazeWMPaletteSwitcher_Instance`) + `EventWaitHandle` (`Local\GlazeWMPaletteSwitcher_CloseSignal`) so pressing `Alt+Shift+T` while open closes the modal (and restores live preview).
- **Keyboard Focus & Hotkeys:** Typing characters filters the search box immediately; `↑`/`↓` and `Ctrl+J`/`Ctrl+K` (and `Tab`/`Shift+Tab`) move selection without losing search focus; `Enter` applies; `Esc` clears non-empty search text first, and closes on second press (or immediately if search is empty); `Backspace` deletes search characters.
- **Wallpaper Engine Discovery:** Default install path `C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\wallpaper64.exe` with Steam registry (`HKCU:\Software\Valve\Steam\SteamPath` + `libraryfolders.vdf`) fallback and Workshop root `steamapps\workshop\content\431960`. If Wallpaper Engine is not installed or not running when applying a preset with a `wallpaper:` section, log a warning and still succeed on the palette switch.
- **CopyQ Elevated Session Invariant:** `chezmoi apply` is invoked from the user's normal (non-elevated) GlazeWM session, so CopyQ theme sync runs automatically; if elevated, `run_onchange_after` already handles skipping gracefully.
- **Chezmoi Source Path Resolution:** The switcher resolves the chezmoi repo root via `chezmoi source-path` (parent directory) with fast default fallback to `%USERPROFILE%\.local\share\chezmoi` so startup stays <50 ms without spawning `chezmoi` on open.

---

## Approaches Considered

1. **Approach A — Deterministic Pipeline Only (No Live Preview) *(Not picked)***
   - *How it works:* Compact C# rofi/walker modal displays swatches and wallpaper thumbnail; pressing `Enter` runs `switch_palette.ps1` (`sync_palette.py --use` → `chezmoi apply` → surgical hot-reload → Wallpaper Engine).
   - *Trade-offs:* Minimal moving parts and zero side effects while browsing, but feels less responsive than Hyprland switchers because the desktop doesn't react until after confirming.
2. **Approach B — Deterministic Pipeline + Safe Ephemeral Live Preview *(Picked)***
   - *How it works:* Same rock-solid `sync_palette.py` → `chezmoi apply` → surgical hot-reload → Wallpaper Engine pipeline on `Enter`, **plus** while navigating with `Ctrl+J/K` or arrows, the modal dynamically re-skins itself in the highlighted preset's colors and sends a debounced `tacky-borders.exe set-color` IPC update (purely in-memory, zero file writes). Canceling (`Esc` or deactivate) runs `tacky-borders.exe reload` to restore the active theme cleanly.
   - *Trade-offs:* Almost identical simplicity and reliability to Approach A (zero risk of partial disk writes or `chezmoi` drift), while delivering immediate Hyprland-like visual feedback as you browse themes.
3. **Approach C — Two-Phase Fast-Path (Direct Runtime Writes + Background Chezmoi Sync) *(Not picked)***
   - *How it works:* Writes visible runtime files (`yasb/styles.css`, `wezterm`, borders, wallpaper) directly outside `chezmoi` for <300 ms feedback, then reconciles via `sync_palette.py` + `chezmoi apply` in background.
   - *Trade-offs:* Slightly faster perceived apply, but creates a dual write path outside `chezmoi`, complicates error handling and rapid double-switching, and risks temporary config drift.

---

## Architecture & Component Design

### 1. Preset Schema Extension (`home/dot_config/colors/palettes/*.yaml` + `wallpapers.local.json`)

Both `meta:` and `wallpaper:` are **optional** top-level sections compatible with `palette_lib.py`'s minimal YAML parser (maps and scalars only):

```yaml
meta:
  name: "Gruvbox Dark"
  description: "Gruvbox Dark Hard — acento laranja"

wallpaper:
  # Supported modes (precedence if multiple set: profile > playlist > monitors > file):
  profile: "gruvbox-dark"          # Wallpaper Engine saved profile name
  # playlist: "gruvbox"            # Wallpaper Engine playlist name
  # file: "3575762846"             # Workshop ID, project.json path, or local image
  # monitors:                      # Per-monitor override (0 = primary, 1 = secondary)
  #   0: "C:/Users/forro/Pictures/Wallpapers/gruvbox.jpg"
  #   1: "3575762846"
  # preview: "C:/path/to/thumb.jpg" # Optional explicit preview image for the modal
```

**Initial Preset Population:**
- The 3 tracked presets (`gruvbox-dark.yaml`, `coastal-meadow.yaml`, `rose-pine-nebula.yaml`) receive clean `meta:` blocks (`name`, `description`) and **no** machine-local `wallpaper:` paths in Git (keeping the repository portable).
- Machine-local `~/.config/colors/wallpapers.local.json` (untracked in Git) is initialized with the user's current active Wallpaper Engine dual-monitor setup bound to `gruvbox-dark` (`Monitor 0`: local image `C:/Users/forro/Downloads/wallpaperflare.com_wallpaper.jpg` opened via Wallpaper Engine so its Wallpaper Engine adjustments are preserved; `Monitor 1`: Workshop ID `3575762846`). The user can add bindings for `coastal-meadow` and `rose-pine-nebula` anytime in `wallpapers.local.json` or as portable `profile:`/`file:` entries in the `.yaml` files.

**Machine-local override (`~/.config/colors/wallpapers.local.json`, untracked in Git):**
```json
{
  "gruvbox-dark": {
    "monitors": {
      "0": "C:/Users/forro/Downloads/wallpaperflare.com_wallpaper.jpg",
      "1": "3575762846"
    }
  }
}
```
- Resolution order for a preset `<id>`: `wallpapers.local.json[<id>]` overrides `palettes/<id>.yaml`'s `wallpaper:` section (if present). This allows keeping portable Workshop IDs / Profile names in Git while still supporting local file paths on a single machine without polluting `git status`.
- `scripts/palette_lib.py` keeps `load_palette()` backward-compatible and adds a small helper `load_preset_metadata(path)` returning `meta` (`name`, `description`) and `wallpaper` dict so both Python tools and tests share one contract.

### 2. Switch Orchestrator (`scripts/switch_palette.ps1`)

Single entry point callable from both the C# modal and manually from PowerShell (`pwsh -File scripts/switch_palette.ps1 -Preset gruvbox-dark`):

| Step | Action | Failure / Edge Handling |
| :--- | :--- | :--- |
| 1. Lock | Acquire named mutex `Local\GlazeWMPaletteSwitch_ApplyLock` (wait up to 15 s) | Fail cleanly if another switch is stuck |
| 2. Pre-flight | Unless `-Force`: run `chezmoi status --exclude scripts` and check column 0 (`^[^ ]`) for destination drift | Abort **before** Step 3 if any local drift exists; print drifted paths so modal shows actionable error |
| 3. Sync | `python <repo>\scripts\sync_palette.py --use <preset>` | Abort before `chezmoi apply`; emit stderr so modal shows error |
| 4. Apply | `chezmoi apply --no-tty` (or `--force` when `-Force` is set) | Abort hot-reload if `chezmoi` exits non-zero; emit stderr |
| 5. Borders | `& "$HOME\.glzr\tacky-borders\tacky-borders.exe" reload` | Non-fatal warning if `tacky-borders` not running |
| 6. WM | `glazewm command wm-reload-config` | Non-fatal warning if GlazeWM not running |
| 7. WinAnim | If `glazewm-window-animations` running: run `--stop`, wait up to 500 ms, relaunch hidden | Non-fatal warning on failure |
| 8. Flow | Unless `-SkipFlowRestart`: if `Flow.Launcher` running, stop & relaunch hidden/minimized in background | Non-fatal; never steals foreground focus |
| 9. Wallpaper | Resolve preset `wallpaper:` (+ `wallpapers.local.json`) → invoke `wallpaper64.exe -control ...` | Skip silently if preset has no wallpaper binding; warn (non-fatal) if `wallpaper64.exe` or file not found |

Flags:
- `-Preset <name>` (required)
- `-RepoRoot <path>` (optional, defaults to parent of `$PSScriptRoot`)
- `-Force` (optional, skips safe-mode pre-flight drift check and runs `chezmoi apply --force`)
- `-SkipWallpaper` (optional, switches colors only)
- `-SkipFlowRestart` (optional, skips Flow Launcher restart)
- `-DryRun` (prints planned commands without executing; used by automated tests)

**Wallpaper Engine CLI Mapping:**
- `profile` → `wallpaper64.exe -control openProfile -profile "<profile>"`
- `playlist` → `wallpaper64.exe -control openPlaylist -playlist "<playlist>"`
- `monitors` → for each `<idx, target>`: resolve `<target>` (digits-only `^\d+$` → `<SteamWorkshop>\431960\<id>\project.json`; otherwise path as-is) → `wallpaper64.exe -control openWallpaper -file "<resolved>" -monitor <idx>`
- `file` → resolve `<target>` → `wallpaper64.exe -control openWallpaper -file "<resolved>"`

### 3. Native C# Overlay (`home/dot_glzr/palette-switcher/`)

Follows the exact directory, build, and test layout of `home/dot_glzr/power-menu/`:

```text
home/dot_glzr/palette-switcher/
  build.ps1                     # Compiles src/*.cs -> glazewm-palette-switcher.exe via csc.exe (-Test runs RunTests.exe)
  src/
    Program.cs                  # Entry point, DPI V2, single-instance toggle mutex/signal, CLI flags (--dry-run, --auto-close-ms)
    PalettePreset.cs            # Models (PalettePreset, WallpaperBinding, PresetCatalog) + YAML & wallpapers.local.json loader + HLS auto-derivation (rose_dark, iris_dark)
    SwitcherModel.cs            # Pure UI-independent controller: fuzzy filtering, J/K/Arrow/Tab navigation, active marker, Esc-clears-query-then-closes state machine, apply state
    WallpaperPreviewResolver.cs # Resolves thumbnail path (explicit preview -> local image -> Workshop project.json preview -> WE config.json profile lookup)
    BorderPreviewClient.cs      # Debounced async tacky-borders.exe set-color / reload runner (tracks whether preview was sent so Esc only reloads when dirty)
    SwitcherForm.cs             # GDI+ WinForms compact modal (~760x460 scaled by DPI), search bar, left list with 6 swatches, right preview pane (thumbnail or mini-desktop mockup), inline apply/error bar
  tests/
    RunTests.cs                 # Self-contained C# unit test suite covering YAML parsing, HLS derivation matching palette_lib.py, fuzzy search, keyboard state machine, wallpaper path resolution
```

**Modal Visual & Interaction Spec (8px grid, GDI+ AntiAlias + ClearType):**
- **Dimensions:** Compact centered floating panel (~`760 × 460` logical px at 96 DPI, DPI-scaled, clamped to 85% of active monitor work area) with subtle rounded corners (`16px` radius) and outer border colored by the currently highlighted preset's `rose` → `iris` accent (live-reskinned as you navigate!). No opaque fullscreen backdrop (true `rofi`/`walker` modal feel; clicking outside or pressing `Esc` closes via `OnDeactivate`).
- **Top Search Bar (`48px`):** Search icon, live query text + blinking caret, right-aligned count badge (`3 temas` / `1/3`).
- **Left Column (~`44%` width, scrollable):**
  - Each row (`56px` height, `8px` gap): preset display name, subtle `● ativo` pill on the currently active preset, and a row of 6 rounded color swatch chips (`love`, `gold`, `rose`, `pine`, `foam`, `iris`) plus a mini background/surface indicator.
  - Selected row highlighted with highlighted preset's `overlay` fill + `rose` left accent bar.
- **Right Preview Pane (~`56%` width):**
  - Top half (`16:9` rounded frame): async-loaded thumbnail of the linked Wallpaper Engine wallpaper (cached in memory per session so re-highlighting is instant) **or**, when no wallpaper/preview exists, a crisp GDI+ **mini-desktop preview** (mini YASB bar + 2 tiled windows with `rose_dark → iris_dark` active border + mock terminal lines in the preset's exact colors).
  - Bottom half: preset title & description, key hex summary (`bg`, `surface`, `text`, `accent`), full 8-swatch strip, and wallpaper binding summary (`Profile: ...` / `Monitor 0 + 1` / `Sem wallpaper vinculado`).
- **Footer Bar (`36px`):**
  - Normal state: `↑↓ / Ctrl+J/K navegar · digitar filtrar · Enter aplicar · Esc sair`
  - Applying state (non-blocking background process): `Aplicando <Nome>...` with animated progress pulse; inputs locked until complete; closes cleanly on exit code `0`.
  - Error state: inline red (`love`) error summary + `Enter tentar novamente · Esc fechar` (never closes silently on failure).
- **Keyboard Ergonomics:**
  - Any printable character appends to search query and re-filters (fuzzy subsequence + substring priority, case-insensitive, matching `id`, `name`, and `description`).
  - `Backspace` removes last char (`Ctrl+Backspace` clears query).
  - `Up` / `Down` / `Ctrl+K` / `Ctrl+J` / `Tab` / `Shift+Tab` navigate filtered list with wrap-around.
  - `Enter` triggers `switch_palette.ps1 -Preset <selected.Id>`.
  - `Esc`: if query is non-empty, clears query first; if query is empty, restores `tacky-borders` (if dirty) and closes.
  - Pressing `Alt+Shift+T` while open toggles closed cleanly (restoring `tacky-borders` if dirty).

### 4. Repo Wiring & Invariants

1. **`home/dot_glzr/glazewm/config.yaml.tmpl`:**
   - Add `- window_process: {equals: "glazewm-palette-switcher"}` to `ignore` rules.
   - Add keybinding `alt+shift+t`: `shell-exec --hide-window {{ .chezmoi.homeDir }}/.glzr/palette-switcher/glazewm-palette-switcher.exe`.
2. **`home/dot_config/tacky-borders/config.yaml`:**
   - Add `- match: Process` / `name: "glazewm-palette-switcher"` / `enabled: False`.
3. **`home/run_onchange_after_sync-extra-themes.ps1.tmpl`:**
   - Add `paletteswitcher` hash key covering `build.ps1` and every `src/*.cs` file in both the header comment and `$hashes`.
   - Call `Build-GlazeHelperViaScript -Key "paletteswitcher" -DirName "palette-switcher" -Outputs @("glazewm-palette-switcher.exe")`.
4. **`extras/flow-launcher/Plugins/KeybindCheatsheet/` & `README.md`:**
   - Document `Alt+Shift+T` (Palette Switcher) alongside `Alt+X` (Power Menu).
5. **Skill Maintenance:**
   - Update `windows-dotfiles-setup` (`SKILL.md`, `references/palettes.md`, `references/wm-and-input.md`) once implemented.

---

## Left to the Builder

- Exact GDI+ font fallback chain, spacing tweaks (within the 8px grid), and smooth fade-in / progress bar animation timing.
- Internal helper decomposition inside `switch_palette.ps1` (e.g., Steam `libraryfolders.vdf` parsing for non-C: Workshop libraries).
- Exact fuzzy-match scoring weights (as long as exact prefix > substring > ordered subsequence and all C# unit tests pass).
- Whether `BorderPreviewClient` uses `Process.Start` directly or queues latest-wins cancellation to avoid piling up `tacky-borders.exe` invocations during fast key repeat.
- Updating `docs/` / `README.md` keybind tables to include `Alt+Shift+T`.

---

## Verification Plan

1. **C# Unit Tests:** `& "$HOME\.local\share\chezmoi\home\dot_glzr\palette-switcher\build.ps1" -Test` (verifies YAML parsing across all real presets, HLS `rose_dark`/`iris_dark` derivation parity with `palette_lib.py`, fuzzy filtering, keyboard state machine, Esc-restore logic, Wallpaper Engine path/preview resolution).
2. **Python / Integration Tests:** `pytest scripts/` (including new `scripts/test_palette_switcher.py` testing `meta:`/`wallpaper:` parsing, `switch_palette.ps1 -DryRun` command generation for profile/playlist/file/monitors modes, no tracked binaries in `home/dot_glzr/palette-switcher/`, GlazeWM & tacky-borders ignore rules, and `run_onchange_after` hash coverage).
3. **Palette Drift Check:** `python scripts/sync_palette.py --check` exits `0`.
4. **Live Smoke Test:** `chezmoi apply -v` compiles `glazewm-palette-switcher.exe`, opens with `--auto-close-ms 1500` (and manual `Alt+Shift+T`), confirms focused-monitor placement, live border preview + `Esc` restore, and full preset switch round-trip back to `gruvbox-dark`.
