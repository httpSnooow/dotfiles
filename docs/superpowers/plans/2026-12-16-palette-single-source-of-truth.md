# Palette Single Source of Truth Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `dot_config/colors/palette.yaml` the single source of truth for every active color in the chezmoi repo, with exact current colors preserved and full reversibility.

**Architecture:** A stdlib-only Python compiler (`scripts/palette_lib.py` + `scripts/sync_palette.py`) renders pure theme files in full and surgically patches fenced/structured color regions of hybrid configs. A chezmoi `run_onchange_after_` script deploys `.chezmoiignore`d targets and rebuilds caches/binaries. C# helpers and Neovim read palette data at runtime from one generated file each.

**Tech Stack:** Python 3.12 stdlib, pytest, PowerShell 5.1/7, chezmoi, Lua (Neovim), C# 5 (`csc.exe` .NET 4, no `$""`/`?.`).

**Spec:** `docs/superpowers/specs/2026-12-16-palette-single-source-of-truth-design.md` (read it first; target inventory #1-#45, schema and auto formulas live there).

## Global Constraints

- Repo root: `C:\Users\forro\.local\share\chezmoi` (`REPO_ROOT`). Run tests with `pytest scripts -q`.
- Pre-existing failure `scripts/test_terminal_workflow.py::test_powershell_profile_parses_cleanly_and_exposes_helpers` (line 81) is out of scope; "green" means 51 passed + only that failure.
- `Microsoft.PowerShell_profile.ps1` keeps UTF-8 BOM; JSONC `//` comments preserved; per-file LF/CRLF preserved (`AppData/Local/nvim/lua/plugins/colorscheme.lua` is CRLF).
- No `.exe`/`.pdb`/`.log` inside chezmoi source tree.
- Only these 5 color changes are allowed vs today: `#0e0d12`,`#0b0b0b` -> `#0c0b0f`; `#16131c` -> `#1a1720`; `#121116`,`#141219` -> `derived.glass` = `#141219` (any `rgb(r,g,b)` form of them likewise). Every other color stays byte-identical.
- Out of scope: legacy files, `windhawk/`, `windows-themes/`, `powertoys/FancyZones`, `*.msstyles`.
- `derived_mode` default `explicit`; `--auto-derived` is valid only with `--diff` (preview) and never mutates `palette.yaml` mode.
- Commit after each task; every commit keeps pytest at baseline.

## Review Focus

- Re-running `sync_palette.py` twice is a strict no-op (idempotent), incl. EOL/BOM preservation.
- Marker block missing/duplicated/unbalanced in a target: fail loudly, never silently write.
- `"auto"` on a palette with extreme values (pure black/white base) yields valid `#rrggbb` within 0-255.
- JSONC span patcher handles `//` and `/* */` inside strings and escaped quotes.
- A target file absent on a machine (e.g. Cursor not installed in repo copy) gives a clear error under `--check`, not a crash.
- Theme-swap to unrelated palette leaves zero old Rosé Pine hexes inside managed regions.

---

## File Structure

- Create: `scripts/palette_lib.py` (schema, validation, derivation, format converters)
- Create: `scripts/sync_palette.py` (CLI, target registry, patch engines)
- Create: `scripts/palette_targets.py` (one render/patch function per target, registered in a list)
- Create: `scripts/test_palette_lib.py`, `scripts/test_sync_palette.py`
- Create (generated): `AppData/Local/nvim/lua/palette.lua`, `dot_glzr/power-menu/theme.json`
- Create: `run_onchange_after_sync-extra-themes.ps1.tmpl`
- Modify: `dot_config/colors/palette.yaml`, every target in spec inventory, existing `scripts/test_*.py`, `scripts/generate_assets.py`, `scripts/generate_fastfetch_ghost.py`, `.chezmoiignore`, `README.md`.

---

### Task 0: Reversibility snapshot

**Files:** none (git only)

- [ ] **Step 1:** Verify clean tree: `git -C <repo> status --porcelain` prints only the two new docs files (spec and plan). Commit them: `docs: add palette SoT spec and plan`.
- [ ] **Step 2:** `git tag -a pre-palette-sot -m "state before palette SoT migration"` and `git branch backup/pre-palette-sot` at that commit. Expected: `git tag -l pre-palette-sot` prints the tag.
- [ ] **Step 3:** Record baseline: run `pytest scripts -q`; expected `1 failed, 51 passed`. Save the output to `.superpowers/baseline-pytest.txt` (git-ignored dir).

### Task 1: Palette schema and `palette_lib`

**Files:**
- Modify: `dot_config/colors/palette.yaml`
- Create: `scripts/palette_lib.py`, `scripts/test_palette_lib.py`

**Interfaces:**
- Produces:
  - `load_palette(path: Path = DEFAULT_PATH, mode: str | None = None) -> Palette` where `Palette` is a dict with sections `base, accent, extra, derived, diff, chrome, dawn`, each token mapped to lowercase `"#rrggbb"` (access `P["accent"]["rose"]`), plus `P["derived_mode"]`.
  - `parse_hex(s: str) -> tuple[int,int,int]`, `to_hex(rgb) -> str`
  - `fmt_rgb_triplet(h) -> "190, 163, 199"`, `fmt_rgba(h, a: float) -> "rgba(190, 163, 199, 0.16)"`, `fmt_hex_alpha(h, a: float) -> "#bea3c729"` (RRGGBBAA), `fmt_argb(h, a: float) -> "#29BEA3C7"` (uppercase, WPF), `fmt_ansi_bg(h) -> "48;2;38;34;47"`, `fmt_ansi_fg(h)`, `fmt_argb_obj(h, a=255) -> {"A":..,"R":..,"G":..,"B":..}`
  - `derive(P_core, name) -> str` implementing the spec auto formulas; `mix(c1, c2, t)`, `shift_lightness(c, delta)`.
  - `delta_e(h1, h2) -> float` (CIELAB, used by tests).
  - `write_metadata(path)` rewrites `rgb:`/`hsl:` lines from each `hex:` (extra.cursor "auto" -> accent.rose).
  - `PaletteError(ValueError)` for invalid hex, missing tokens, bad `derived_mode`.

- [ ] **Step 1: Write failing tests** in `scripts/test_palette_lib.py`: (a) `load_palette()` on current yaml returns `P["base"]["background"] == "#0c0b0f"` and all 12 core tokens; (b) loading a yaml with `hex: not-a-hex` raises `PaletteError`; (c) `fmt_argb("#bea3c7", 0.16) == "#29BEA3C7"` and `fmt_hex_alpha("#bea3c7", 0.16) == "#bea3c729"`; (d) `fmt_ansi_bg("#26222f") == "48;2;38;34;47"`; (e) `mode="auto"` gives valid `#rrggbb` for every `derived.*`/`diff.*`; explicit mode returns the written hexes (`P["derived"]["pine_bright"] == "#3e8fb0"`); (f) `derive` on black base / white text stays in 0-255; (g) `delta_e("#0e0d12","#0c0b0f") < 1.1`.
- [ ] **Step 2:** Run `pytest scripts/test_palette_lib.py -v`; expected FAIL (module missing).
- [ ] **Step 3:** Expand `palette.yaml` with `derived_mode`, `derived`, `diff`, `chrome`, `dawn` sections exactly as in the spec schema (keep existing `base/accent/extra` keys and `name/hex/rgb/hsl` fields untouched; existing `scripts/generate_assets.load_nebula_palette` regex parser must still work).
- [ ] **Step 4:** Implement `palette_lib.py` with a minimal YAML subset reader for this file's shape (no PyYAML). Auto formulas exactly as in spec section 3; `mix` rounds per channel; `shift_lightness` via `colorsys`, clamp L to [0.05, 0.95].
- [ ] **Step 5:** `pytest scripts -q` -> baseline unchanged plus new tests passing.
- [ ] **Step 6:** Commit `feat(palette): expand schema and add palette_lib`.

### Task 2: Sync engine, patch primitives, CLI

**Files:**
- Create: `scripts/sync_palette.py`, `scripts/palette_targets.py`, `scripts/test_sync_palette.py`

**Interfaces:**
- Consumes: Task 1 API.
- Produces in `palette_targets.py`:
  - `@dataclass Target: rel: str; render: Callable[[str, Palette], str]; enc: str = "utf-8"` and `TARGETS: list[Target]` (empty at this task).
  - `replace_fenced(text, start_marker, end_marker, new_body) -> str` (raises `PaletteError` if markers missing, duplicated, or reversed).
  - `replace_jsonc_value(text, key_path: list[str], new_value_json: str) -> str` brace-balanced, string/comment aware; only replaces the value span of the first match of the key path; `JsonSpanError` if key missing.
  - `read_text_preserve(path) -> (text, eol, bom)` / `write_text_preserve(path, text, eol, bom)`.
- Produces in `sync_palette.py`: `main(argv) -> int` with flags `--write` (default), `--check` (exit 1 listing drifted rels), `--diff` (unified diff, no writes), `--auto-derived` (only valid with `--diff`, else exit 2), `--root`. Functions `plan(root, palette) -> list[Change]`, `apply(changes)`.

- [ ] **Step 1: Write failing tests** in `test_sync_palette.py` using `tmp_path`: replace_fenced happy path, missing marker error, duplicate marker error; `replace_jsonc_value` with key containing `//` inside a string and escaped quotes, with a `// comment` before the key, nested key path; BOM and CRLF round-trip identical bytes when body unchanged; CLI `--auto-derived` without `--diff` returns 2; `--check` returns 1 when a registered temp target drifts and 0 after `--write`; second `--write` is a no-op.
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3:** Implement the primitives and CLI (registry iterated; missing target file => report error, exit 1).
- [ ] **Step 4:** Run `pytest scripts/test_sync_palette.py -v`; expected PASS.
- [ ] **Step 5:** Commit `feat(palette): add sync engine and patch primitives`.

### Task 3: Pure generated theme targets

**Files:** Modify `scripts/palette_targets.py`; targets: `btop/themes/rose-pine-nebula.theme`, `AppData/Roaming/yazi/config/theme.toml`, `dot_local/share/posting/themes/rose-pine-nebula.yaml`, `dot_config/bat/themes/Rose-Pine-Nebula.tmTheme`, `flow-launcher/Themes/Rose Pine Nebula.xaml`, `zebar/syszebar-preset.json`, `AppData/Local/nvim/lua/palette.lua` (new), `dot_glzr/power-menu/theme.json` (new).

Approach: for existing files keep non-color text; use **hex-token mapping by role** (a table `role -> palette token` per file), not blind replace. Each file's render replaces each role occurrence by position/key (e.g. btop `theme[key]="..."` lines, yazi inline `fg=`/`bg=` values mapped by table key, XAML `Setter`/`Color` per x:Key preserving alpha via `fmt_argb`, tmTheme `<key>` -> following `<string>`).

- [ ] **Step 1: Write failing parity test** in `test_sync_palette.py`: for each target in this task, `render(original_text, load_palette())` equals the original text (parity) except documented 5-color unifications (none apply here except none) — i.e. exact equality; and with a swapped palette none of the 12 old hexes remain.
- [ ] **Step 2:** Run; expected FAIL (targets unregistered).
- [ ] **Step 3:** Implement renderers and register. `palette.lua` returns a table with keys `base,surface,overlay,muted,subtle,text,love,gold,rose,pine,foam,iris,diff_add,diff_delete` (values `"#rrggbb"`); `theme.json` has keys `base,surface,overlay,muted,subtle,text,rose,lock,sleep,reboot,shutdown,exitWm` (accent hexes `#9ccfd8,#c4a7e7,#f6c177,#eb6f92,#bea3c7`).
- [ ] **Step 4:** `python scripts/sync_palette.py --check` -> exit 0 for these targets; `pytest scripts -q` at baseline.
- [ ] **Step 5:** Commit `feat(palette): generate pure theme files`.

### Task 4: Hybrid text-config targets (fenced/keyed)

**Files:** Modify targets #34-#45 plus statusline: `dot_wezterm.lua`, `dot_config/starship.toml`, `readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1`, `dot_gitconfig`, `AppData/Local/lazygit/config.yml`, `AppData/Roaming/lazydocker/config.yml`, `dot_config/gh-dash/config.yml`, `dot_glzr/glazewm/config.yaml`, `dot_config/tacky-borders/config.yaml`, `dot_gemini/antigravity-cli/statusline.mjs`, Zen `user.js`, `README.md` badges.

- [ ] **Step 1: Failing parity tests** per file: renderer output equals current file bytes (BOM/EOL checked), with swapped palette no old core hex remains in managed regions.
- [ ] **Step 2:** Add fenced markers in each file using native comment syntax around existing color regions; `dot_wezterm.lua` gets one `PALETTE` local table inside markers and `format-tab-title`, `config.colors`, `window_frame` reference `PALETTE.*` (including derived `pine_bright #3e8fb0`, `rose_bright #d4bddb`). PowerShell profile: `$psrlColors` and `FZF_DEFAULT_OPTS` regions fenced; selection ANSI from `fmt_ansi_bg(base.overlay)`. gitconfig: delta lines and `alias.lg` use `diff.*` tokens (`#2d1a26`,`#4a2238`,`#16262f`,`#214050`).
- [ ] **Step 3:** Implement renderers; register.
- [ ] **Step 4:** `--check` exit 0; run `pwsh -NoProfile -Command "[System.Management.Automation.Language.Parser]::ParseFile(...)"` on the profile (0 errors); `git config --list --file dot_gitconfig` succeeds; `pytest scripts -q` at baseline (existing tests still pass because hexes unchanged).
- [ ] **Step 5:** Commit `feat(palette): sync hybrid text configs`.

### Task 5: JSON / JSONC targets

**Files:** `AppData/Roaming/{Code,Antigravity IDE,Cursor}/User/settings.json`, `windows-terminal/settings.json`, `powertoys/CmdPal/settings.json`, `dot_config/zen/vimium-options.json`, `dot_glzr/focus-trail/config.json`, `dot_agy-powerline/statusline.config.json`, `dot_config/fastfetch/config.jsonc`.

- [ ] **Step 1: Failing tests:** parity (render == current); after render, comment-stripped JSON parses; IDE trio share an identical `workbench.colorCustomizations` object; `//` comment count unchanged; windows-terminal other schemes (Campbell etc.) byte-unchanged; `focus-trail/config.json` gains `"glintColor": "#f8f2f5"` and `"color": "#0c0b0f"` (approved unification of `#0b0b0b`); CmdPal `CustomThemeColor` equals RGB of `base.surface`.
- [ ] **Step 2:** Implement via `replace_jsonc_value`; the `colorCustomizations` object is rendered from a role table (role -> token, optional alpha via `fmt_hex_alpha`), webview stylesheet colors via `fmt_rgba`; vimium CSS string rendered inside fenced `/* @palette */` markers within the JSON string (glass vars use `derived.glass`, unifying `#121116`/`#141219`).
- [ ] **Step 3:** `--check` exit 0; `pytest scripts -q` baseline except tests expecting `#0b0b0b` (none pinned today); verify `git diff --stat` touches only expected files.
- [ ] **Step 4:** Commit `feat(palette): sync JSON/JSONC targets`.

### Task 6: CSS/HTML targets

**Files:** `dot_config/vscode/custom.css`, Vencord theme, Zen `userChrome.css`, `rose-pine-nebula.css`, `userContent.css`, `rose-pine-devtools.css`, `rose-pine-web.css`, `dot_config/zen/startpage/index.html`.

- [ ] **Step 1: Failing tests:** each file contains exactly one `@palette:start`/`@palette:end` pair; hexes outside the block never appear except traffic lights and neutrals (`#000000`, `#ffffff`) — i.e. rules below reference `var(--...)` or `rgba(var(--x-rgb), a)`; render parity of the visual tokens: for every resolved `rgba(var(--rp-rose-rgb), 0.16)` equals the old `rgba(190, 163, 199, 0.16)` (test resolves vars and compares token sets before/after per file against the pre-migration copy from tag `pre-palette-sot` via `git show`).
- [ ] **Step 2:** Introduce the fenced `:root` block per file (hex + `-rgb` triplets + traffic-light vars; Zen nebula also `--rpn-dawn-*`), rewrite literal colors in rules to `var()`/`rgba(var())` preserving alpha values; apply the 5 approved unifications (`#0e0d12`->base, `#16131c`->surface, `#121116`/`#141219`->glass). Keep `@import` first in Vencord; keep `@container style(...)` intact; for `@-moz-document` files, tokens declared on the matching root selector inside the block.
- [ ] **Step 3:** Update `test_zen_setup.py`/`test_discord_theme.py` assertions that look for literal hexes in rule bodies to look inside the `:root` block (done fully in Task 10).
- [ ] **Step 4:** `--check` exit 0; braces/parens balanced (existing tests); commit `feat(palette): tokenize CSS targets`.

### Task 7: Neovim consumers

**Files:** `AppData/Local/nvim/lua/plugins/colorscheme.lua` (CRLF), `colors/rose-pine-nebula.lua`, `lua/plugins/statusline.lua`, `lua/utils/dashboard.lua`.

- [ ] **Step 1: Failing test** in `test_setup_upgrades.py`: each of the four files contains `require("palette")` (with `pcall` fallback in the colors file) and no literal core hexes outside `vague.nvim` block; `nvim --headless -c "lua assert(require('palette').rose=='#bea3c7')" -c q` passes when `nvim` is on PATH (skip otherwise).
- [ ] **Step 2:** Replace local palette tables with `local p = require("palette")`; derive `highlight_groups` colors from `p`; fallback colorscheme uses `p.diff_add`/`p.diff_delete` (`#16262f`/`#2d1a26`). Preserve CRLF in `colorscheme.lua`.
- [ ] **Step 3:** Commit `refactor(nvim): consume generated palette module`.

### Task 8: C# runtime theming

**Files:** `dot_glzr/power-menu/src/{PowerMenuTheme.cs (new),PowerMenuForm.cs,PowerMenuModel.cs}`, `dot_glzr/power-menu/build.ps1` (+ `/r:System.Web.Extensions.dll`), `dot_glzr/power-menu/tests/RunTests.cs`, `dot_glzr/focus-trail/src/{Config.cs,OverlayWindow.cs}`, `dot_glzr/focus-trail/tests/RunTests.cs`.

**Interfaces:**
- Produces: `public sealed class PowerMenuTheme { Color Base, Surface, Overlay, Muted, Subtle, Text, Rose; string AccentLock, AccentSleep, AccentReboot, AccentShutdown, AccentExitWm; public static PowerMenuTheme Default(); public static PowerMenuTheme LoadFromJson(string json); public static PowerMenuTheme LoadFromFile(string path); }` (partial/corrupt JSON falls back per field to `Default()`).
- `TrailConfig` gains `public Color GlintColor { get; set; }` (JSON key `glintColor`, default `F8F2F5`).

- [ ] **Step 1: Failing C# tests** (`powershell -File build.ps1 -Test`): `PowerMenuTheme.LoadFromJson` full, partial (missing keys use defaults), corrupt (returns `Default()`); focus-trail `glintColor` parse and default fallback.
- [ ] **Step 2:** Implement (C# 5 only). `PowerMenuForm` static readonly colors become instance/theme-sourced; `PowerMenuController` accents from theme; theme loaded from `theme.json` beside the exe. `OverlayWindow` lines using `0xF8,0xF2,0xF5` use `config.GlintColor`.
- [ ] **Step 3:** Run both `build.ps1 -Test`; expected all pass. Build to a temp dir (not the source tree) and confirm no `.exe` is added in repo: `git status --porcelain` shows no exe.
- [ ] **Step 4:** Commit `refactor(glzr): load colors from JSON at runtime`.

### Task 9: Asset generators on `palette_lib`

**Files:** `scripts/generate_assets.py`, `scripts/generate_fastfetch_ghost.py`, `dot_config/fastfetch/ghost-halfblock.txt` (regenerated), assets SVGs.

- [ ] **Step 1: Failing test:** `generate_assets.DAWN` values equal `palette_lib.load_palette()["dawn"]`; `generate_all()` output is byte-identical to committed SVGs; `text_strong` dark == `derived.text_strong`; traffic lights == `chrome.*`.
- [ ] **Step 2:** Replace hardcoded `DAWN`, `#e0def4`, `#ff5f56`, `#ffbd2e`, `#27c93f`, `#a86b15` with palette lookups; keep `load_nebula_palette` signature and behavior. Add `--from-local` default to `generate_fastfetch_ghost.py` using tracked `ghost.png` (no network) when `--source` absent and PNG exists.
- [ ] **Step 3:** Regenerate; `git diff assets/ .github/assets` empty (parity); commit `refactor(assets): read dawn/chrome tokens from palette`.

### Task 10: Migrate existing tests to `palette_lib`

**Files:** `scripts/test_{discord_theme,setup_upgrades,zen_setup,flow_launcher_theme,zebar_preset,hyprland_wm_setup,generate_assets,generate_fastfetch_ghost,terminal_workflow}.py`

- [ ] **Step 1:** Replace each `_palette_hexes()` regex helper with a shared `scripts/conftest.py` fixture `palette` (from `palette_lib.load_palette()`); allowed sets = flattened `base+accent+extra+derived+diff+chrome` (+ neutrals `#000000`,`#ffffff`); replace literal hex assertions (`#bea3c7`, `#26222f`, etc.) with `palette["accent"]["rose"]`, etc.; discord "core palette present" check uses the 12 core tokens only.
- [ ] **Step 2:** Add one `test_current_palette_matches_rose_pine_nebula` pinning today's 12 core + derived values.
- [ ] **Step 3:** `pytest scripts -q` -> baseline (only pre-existing failure). Commit `test: derive palette expectations from palette_lib`.

### Task 11: Post-deploy chezmoi script

**Files:** Create `run_onchange_after_sync-extra-themes.ps1.tmpl`; Modify `.chezmoiignore` (ignore nothing new except add the script is applied, plus `scripts/**` already ignored).

- [ ] **Step 1:** Write script: header comments embed `{{ include "<file>" | sha256sum }}` for each deployable source (`windows-terminal/settings.json`, flow theme, btop theme+conf, CmdPal settings, tmTheme, `zebar/syszebar-preset.json`, power-menu `src/*.cs`+`build.ps1`, focus-trail `src/*.cs`+`build.ps1`); body does per-component steps from spec Post-Deploy section using state file `$env:LOCALAPPDATA\chezmoi-theme-sync\state.json` (component -> last hash) so only changed components run; missing apps silently skipped; builds output to `$HOME\.glzr\<tool>\`; no admin.
- [ ] **Step 2:** Verify: `chezmoi execute-template < run_onchange_after_sync-extra-themes.ps1.tmpl` renders; parse rendered script with PowerShell AST (0 errors); `chezmoi apply --dry-run -v` lists the script and no unexpected file diffs; `chezmoi status` empty after real apply.
- [ ] **Step 3:** Add pytest `test_extra_themes_script_parses` (AST parse of rendered output via `chezmoi execute-template` when chezmoi available, else skip). Commit `feat(chezmoi): add post-deploy theme sync script`.

### Task 12: End-to-end theme swap, drift gate, docs

**Files:** `scripts/test_sync_palette.py`, `README.md`, spec doc status.

- [ ] **Step 1: Failing/real tests:** (a) `test_repo_is_in_sync_with_palette_yaml`: `sync_palette.main(["--check"]) == 0`; (b) `test_theme_swap_in_tmp_repo`: copy managed targets to `tmp_path`, write a Nord-like core palette with `derived_mode: auto`, run sync; assert no old core hex in managed regions, each target still parses (JSON via comment strip, XML/XAML, TOML via `tomllib`, CSS balanced, YAML shape, PowerShell AST if `pwsh`), BOM/comments preserved, second run no-op; (c) `test_derived_mode_toggle_restores_current`: `explicit` renders equal committed files.
- [ ] **Step 2:** Document workflow in README ("edit hexes in palette.yaml -> `python scripts/sync_palette.py` -> `chezmoi apply`; rollback: `git checkout pre-palette-sot` + `chezmoi apply`"), update the hero/palette text mentioning generators.
- [ ] **Step 3:** Final verification: `pytest scripts -q` baseline; `python scripts/sync_palette.py --check` exit 0; `chezmoi diff` shows only intended changes; spec status -> Approved/Implemented. Commit `docs: document palette workflow and rollback`.

---

## Self-Review

- **Spec coverage:** schema/dual mode (T1), 45-target inventory (T3-T7), runtime C# (T8), assets/fastfetch (T9), tests incl. all 8 suites (T10), run_onchange (T11), swap/drift/reversibility (T0,T12). Legacy and OS-level items intentionally untouched.
- **Type consistency:** `load_palette`, `Target`, `replace_fenced`, `replace_jsonc_value`, `PowerMenuTheme`, `GlintColor` names used identically across tasks.
- **Proportion:** per-file role tables are left to the implementer; plan fixes interfaces, invariants, and verification, not bodies.
