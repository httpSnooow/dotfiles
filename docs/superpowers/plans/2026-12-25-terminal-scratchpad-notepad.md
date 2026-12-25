# Terminal Scratchpad Notepad (`micro`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a minimalist, modeless, transparent terminal notepad (`micro`) integrated with Scoop, `chezmoi`, the `palette.yaml` SSOT sync engine, and a `pad` PowerShell command for use inside the GlazeWM scratchpad.

**Architecture:** `micro` (Go binary from Scoop `main/micro`) is configured in zen/notepad mode via `home/dot_config/micro/settings.json`. A dedicated programmatic renderer `render_micro_theme` in `scripts/palette_targets.py` generates `home/dot_config/micro/colorschemes/rose-pine-nebula.micro` directly from `palette.yaml` with a transparent default background so WezTerm's translucency/Acrylic shines through. The PowerShell profile exports `MICRO_CONFIG_HOME` and `MICRO_TRUECOLOR`, and defines `pad` opening `~/Documents/scratchpad.md` by default (or any passed file path).

**Tech Stack:** PowerShell 7 / 5.1, Python 3 + `pytest`, Scoop, `chezmoi`, `micro` 2.0.15.

**Spec:** [docs/superpowers/specs/2026-12-25-terminal-scratchpad-notepad-design.md](../specs/2026-12-25-terminal-scratchpad-notepad-design.md)

## Global Constraints

- All configuration files live in the `chezmoi` source tree (`C:\Users\forro\.local\share\chezmoi\home\`), never edited solely in `$HOME`.
- The theme filename slot is fixed as `rose-pine-nebula.micro` per the dotfiles SSOT invariant (`scripts/sync_palette.py`), regardless of active palette preset.
- Personal notes live at `~/Documents/scratchpad.md`, outside the `chezmoi` Git repository.
- Do not modify the `glazewm-scratchpad` daemon or `Alt+~` keybinding behavior.
- Do not introduce hardcoded `#rrggbb` literals into `Microsoft.PowerShell_profile.ps1` or `README.md` (both are managed by `palette_specs.json`).
- Validation before completion: `python scripts/sync_palette.py --check`, `pytest scripts/test_sync_palette.py scripts/test_terminal_workflow.py`, and `chezmoi apply -v`.

## Review Focus

- **Opaque background painting over WezTerm translucency:** `color-link default` in `rose-pine-nebula.micro` must set foreground only (no `,bg` hex) so WezTerm's 0.75/Acrylic background remains visible — pinned in Task 1.
- **Stale hex leakage on palette switch:** Swapping palettes (`gruvbox-dark` / `coastal-meadow` / `rose-pine-nebula`) must leave zero old core hexes in `rose-pine-nebula.micro` — pinned in Task 1.
- **Invalid/unwanted `micro` settings or missing Scoop entry:** `settings.json` must be valid JSON with `colorscheme`, `autosave`, `softwrap`, `wordwrap`, `ruler: false`, `scrollbar: false`, `saveundo: true`, `savecursor: true`, and `main/micro` registered in `packages.json` — pinned in Task 2.
- **Windows config dir mismatch or missing truecolor:** `$env:MICRO_CONFIG_HOME` (`$env:USERPROFILE\.config\micro`) and `$env:MICRO_TRUECOLOR = "1"` must be set in the PowerShell profile top block (before early-exit) — pinned in Task 3.
- **PowerShell syntax error or `palette_specs.json` count drift:** Adding `pad` and env vars must parse cleanly in `pwsh` and preserve `sync_palette.py --check` parity — pinned in Task 3.

---

### Task 1: Micro Theme Renderer & Palette SSOT Sync

**Files:**
- Modify: `scripts/palette_targets.py:310-335`
- Modify: `scripts/test_sync_palette.py:225-245`
- Create (generated): `home/dot_config/micro/colorschemes/rose-pine-nebula.micro`

**Interfaces:**
- Consumes: `palette_lib.load_palette` dict structure (`base.{background,surface,overlay,muted,subtle,text}`, `accent.{love,gold,rose,pine,foam,iris}`, `diff.{add,delete}`) and `TARGETS` registry in `scripts/palette_targets.py`.
- Produces: `render_micro_theme(_text: str, p: dict[str, Any]) -> str` registered as `Target("home/dot_config/micro/colorschemes/rose-pine-nebula.micro", render_micro_theme, create=True)`.

- [ ] **Step 1: Write the failing tests in `scripts/test_sync_palette.py`**

Add `test_generated_micro_theme_transparent_and_palette_synced(tmp_path)` right after `test_generated_palette_lua_and_power_menu_theme`:

```python
def test_generated_micro_theme_transparent_and_palette_synced(tmp_path):
    cur = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
    target = next(t for t in pt.TARGETS if t.rel == "home/dot_config/micro/colorschemes/rose-pine-nebula.micro")
    out = target.render("", cur)

    # Default background must be omitted (transparent over WezTerm)
    assert f'color-link default "{cur["base"]["text"]}"' in out
    assert f'color-link selection "{cur["base"]["text"]},{cur["base"]["overlay"]}"' in out
    assert f'color-link statusline "{cur["base"]["subtle"]},{cur["base"]["surface"]}"' in out
    assert f'color-link special "{cur["accent"]["rose"]}"' in out

    # Swapping palette must leave zero old core hex colors
    swapped = _swapped_palette(tmp_path)
    out_swapped = target.render("", swapped)
    old = pl.flat_hexes(cur, ("base", "accent"))
    assert not {h for h in re.findall(r"#[0-9a-fA-F]{6}", out_swapped.lower()) if h in old}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_sync_palette.py -k test_generated_micro_theme_transparent_and_palette_synced -v`
Expected: FAIL with `StopIteration` (target not registered yet).

- [ ] **Step 3: Implement `render_micro_theme` and register target in `scripts/palette_targets.py`**

Add `render_micro_theme(_text: str, p: dict[str, Any]) -> str` right after `render_power_menu_theme` in `scripts/palette_targets.py`, and append `Target("home/dot_config/micro/colorschemes/rose-pine-nebula.micro", render_micro_theme, create=True)` to `TARGETS`.

Map micro color groups cleanly for transparent Markdown/plain-text editing:
- `default`: `base.text` (no `,bg` so terminal transparency is preserved)
- `comment`: `base.muted`
- `identifier`: `accent.foam`
- `constant`: `accent.iris`, `constant.string`: `accent.gold`, `constant.string.char`: `accent.gold`, `constant.specialChar`: `accent.rose`
- `statement`: `bold accent.rose` (Markdown headings / keywords)
- `preproc`: `accent.pine` (Markdown code/quotes/directives)
- `type`: `accent.foam`
- `special`: `accent.rose`
- `underlined`: `underline accent.foam`
- `error`: `bold accent.love`
- `todo`: `bold accent.gold`
- `statusline`: `base.subtle,base.surface`
- `statusline.inactive`: `base.muted,base.surface`
- `tabbar`: `base.subtle,base.surface`
- `indent-char`: `base.overlay`
- `line-number`: `base.muted`, `current-line-number`: `accent.rose`
- `cursor-line`: `,base.surface`
- `color-column`: `,base.surface`
- `gutter-error`: `accent.love`, `gutter-warning`: `accent.gold`
- `selection`: `base.text,base.overlay`
- `hlsearch`: `base.background,accent.gold`
- `divider`: `base.overlay`
- `message`: `base.text`, `error-message`: `accent.love`
- `diff-added`: `accent.pine`, `diff-modified`: `accent.gold`, `diff-deleted`: `accent.love`

- [ ] **Step 4: Generate `home/dot_config/micro/colorschemes/rose-pine-nebula.micro` via `sync_palette.py` and run tests**

Run:
```powershell
python scripts/sync_palette.py
python scripts/sync_palette.py --check
pytest scripts/test_sync_palette.py -v
```
Expected: `sync_palette.py --check` exits 0, all tests in `test_sync_palette.py` PASS.

- [ ] **Step 5: Commit**

```powershell
git add docs/superpowers/specs/2026-12-25-terminal-scratchpad-notepad-design.md docs/superpowers/plans/2026-12-25-terminal-scratchpad-notepad.md scripts/palette_targets.py scripts/test_sync_palette.py home/dot_config/micro/colorschemes/rose-pine-nebula.micro
git commit -m "feat(micro): add SSOT palette-synced transparent micro theme"
```

---

### Task 2: Micro Zen Configuration & Scoop Package Manifest

**Files:**
- Create: `home/dot_config/micro/settings.json`
- Modify: `home/dot_config/scoop/packages.json`
- Modify: `scripts/test_terminal_workflow.py`

**Interfaces:**
- Consumes: `rose-pine-nebula` colorscheme generated by Task 1 (`home/dot_config/micro/colorschemes/rose-pine-nebula.micro`).
- Produces: `home/dot_config/micro/settings.json` deployed to `~/.config/micro/settings.json` via `chezmoi`, and `main/micro` entry in `home/dot_config/scoop/packages.json`.

- [ ] **Step 1: Write the failing test in `scripts/test_terminal_workflow.py`**

Add `test_micro_notepad_settings_and_scoop_package()` to `scripts/test_terminal_workflow.py`:

```python
def test_micro_notepad_settings_and_scoop_package():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    apps = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    assert apps.get("micro") == "main"

    cfg_path = REPO_ROOT / "home" / "dot_config" / "micro" / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["colorscheme"] == "rose-pine-nebula"
    assert cfg["autosave"] == 2
    assert cfg["ruler"] is False
    assert cfg["scrollbar"] is False
    assert cfg["softwrap"] is True
    assert cfg["wordwrap"] is True
    assert cfg["saveundo"] is True
    assert cfg["savecursor"] is True
    assert cfg["mkparents"] is True
    assert cfg["statusline"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_terminal_workflow.py -k test_micro_notepad_settings_and_scoop_package -v`
Expected: FAIL (`apps.get("micro") == "main"` fails).

- [ ] **Step 3: Add `main/micro` to `home/dot_config/scoop/packages.json` and create `home/dot_config/micro/settings.json`**

1. Insert `{ "Source": "main",       "Name": "micro"                },` alphabetically in `home/dot_config/scoop/packages.json`.
2. Create `home/dot_config/micro/settings.json` with:
   - `"colorscheme": "rose-pine-nebula"`
   - `"autosave": 2`
   - `"ruler": false`
   - `"scrollbar": false`
   - `"cursorline": false`
   - `"softwrap": true`
   - `"wordwrap": true`
   - `"saveundo": true`
   - `"savecursor": true`
   - `"mkparents": true`
   - `"eofnewline": true`
   - `"infobar": true`
   - `"statusline": true`
   - `"statusformatl": " $(filename)$(modified)"`
   - `"statusformatr": "$(line)/$(lines) "`
   - `"tabstospaces": true`
   - `"tabsize": 2`
   - `"autoindent": true`
   - `"clipboard": "external"`

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest scripts/test_terminal_workflow.py -k test_micro_notepad_settings_and_scoop_package -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add home/dot_config/scoop/packages.json home/dot_config/micro/settings.json scripts/test_terminal_workflow.py
git commit -m "feat(micro): add minimalist notepad settings and Scoop manifest entry"
```

---

### Task 3: PowerShell `pad` Command & Environment Variables

**Files:**
- Modify: `home/readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1`
- Modify: `scripts/test_terminal_workflow.py`

**Interfaces:**
- Consumes: `micro.exe` (Scoop direct path `$env:USERPROFILE\scoop\apps\micro\current\micro.exe` with fallback to `micro`), `~/.config/micro/settings.json`, `~/Documents/scratchpad.md`.
- Produces: PowerShell env vars `$env:MICRO_CONFIG_HOME`, `$env:MICRO_TRUECOLOR`, and `function pad` in `Microsoft.PowerShell_profile.ps1` (inherited automatically by PS 7 via `home/readonly_Documents/PowerShell/Microsoft.PowerShell_profile.ps1.tmpl`).

- [ ] **Step 1: Update `test_powershell_profile_parses_cleanly_and_exposes_helpers` in `scripts/test_terminal_workflow.py`**

Extend the existing token assertion loop in `test_powershell_profile_parses_cleanly_and_exposes_helpers` to also verify:
- `"MICRO_CONFIG_HOME"`
- `"MICRO_TRUECOLOR"`
- `"function pad"`
- `"scratchpad.md"`

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest scripts/test_terminal_workflow.py -k test_powershell_profile_parses_cleanly_and_exposes_helpers -v`
Expected: FAIL on missing `MICRO_CONFIG_HOME` / `function pad`.

- [ ] **Step 3: Edit `home/readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1`**

1. In the top environment variables block (lines 7–10, before the non-interactive early-exit), add:
   ```powershell
   $env:MICRO_CONFIG_HOME = "$env:USERPROFILE\.config\micro"
   $env:MICRO_TRUECOLOR = "1"
   ```
   (Zero `#rrggbb` literals added, preserving `palette_specs.json` exact count.)
2. Near the TUI helper functions (`lg`, `ld`, `ghd`, `api`), add direct-path resolution for `micro.exe` (same pattern as `$script:__ezaExe` / `$script:__batExe`) and `function pad`:
   - If `$args.Count -eq 0`: ensure `$env:USERPROFILE\Documents` exists and launch `& $script:__microExe "$env:USERPROFILE\Documents\scratchpad.md"`.
   - Otherwise: launch `& $script:__microExe @args`.

- [ ] **Step 4: Verify PowerShell syntax, helper tests, and palette parity**

Run:
```powershell
pytest scripts/test_terminal_workflow.py -k "powershell or micro" -v
python scripts/sync_palette.py --check
```
Expected: Both tests PASS and `sync_palette.py --check` exits 0.

- [ ] **Step 5: Commit**

```powershell
git add home/readonly_Documents/WindowsPowerShell/Microsoft.PowerShell_profile.ps1 scripts/test_terminal_workflow.py
git commit -m "feat(pwsh): add pad scratchpad notepad command and micro env vars"
```

---

### Task 4: Install `micro`, Apply Dotfiles, Smoke-Test Runtime & Update Docs

**Files:**
- Modify: `README.md:107-108`
- Modify: `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\references\terminal-editors-apps.md`
- Modify: `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\references\palettes.md`

**Interfaces:**
- Consumes: Tasks 1–3 committed in `chezmoi` source tree.
- Produces: Installed `micro.exe` via Scoop, deployed `~/.config/micro/{settings.json,colorschemes/rose-pine-nebula.micro}` and PowerShell profiles via `chezmoi apply -v`, updated repo README and dotfiles skill references.

- [ ] **Step 1: Install `micro` via Scoop and apply `chezmoi`**

Run:
```powershell
scoop install main/micro
chezmoi apply -v
```
Expected: `micro` installs cleanly and `chezmoi apply -v` deploys `~/.config/micro/settings.json`, `~/.config/micro/colorschemes/rose-pine-nebula.micro`, and updated PowerShell profiles.

- [ ] **Step 2: Smoke-test `micro` config & theme loading in a real PowerShell subshell**

Run:
```powershell
pwsh -NoProfile -Command '$env:MICRO_CONFIG_HOME="$env:USERPROFILE\.config\micro"; $env:MICRO_TRUECOLOR="1"; & "$env:USERPROFILE\scoop\apps\micro\current\micro.exe" -version; & "$env:USERPROFILE\scoop\apps\micro\current\micro.exe" -options | Select-String "colorscheme|autosave|softwrap|wordwrap|ruler|scrollbar"'
```
Expected: Prints `Version: 2.0.15` and shows `colorscheme` = `rose-pine-nebula`, `autosave` = `2`, `softwrap` = `true`, `wordwrap` = `true`, `ruler` = `false`, `scrollbar` = `false` without config or colorscheme parse errors. (If `micro` flags any unknown option or colorscheme syntax issue, fix in `settings.json` / `render_micro_theme`, re-sync, re-apply, and re-verify.)

- [ ] **Step 3: Update `README.md` and `windows-dotfiles-setup` skill references**

1. In `README.md` lines 107–108 (no hex colors touched), mention `pad` in the Shell row and `micro` (`home/dot_config/micro/`) in the CLI & TUIs row.
2. Update `C:\Users\forro\.gemini\config\skills\windows-dotfiles-setup\references\terminal-editors-apps.md` (add `micro` row in CLI/TUIs table and `pad` in PowerShell aliases) and `palettes.md` (add `home/dot_config/micro/colorschemes/rose-pine-nebula.micro` under Renderers Programáticos Dedicados).

- [ ] **Step 4: Run full validation suite**

Run from `C:\Users\forro\.local\share\chezmoi`:
```powershell
python scripts/sync_palette.py --check
pytest scripts/test_sync_palette.py scripts/test_palette_lib.py scripts/test_terminal_workflow.py -v
chezmoi diff
```
Expected: `sync_palette.py --check` exits 0, `chezmoi diff` is empty, and all new/relevant tests pass (note any pre-existing unrelated failure if present, never hide it).

- [ ] **Step 5: Commit**

```powershell
git add README.md
git commit -m "docs: document micro scratchpad notepad and pad helper"
```
