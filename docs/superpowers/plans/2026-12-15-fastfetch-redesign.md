# Fastfetch Redesign (WezTerm Transparent PNG + Half-Block Fallback) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the generic Windows ASCII Fastfetch startup with Guilherme's transparent pixel-art ghost PNG in WezTerm, an automatic Rosé Pine half-block ghost fallback in non-PNG terminals (like VS Code), clean machine/setup telemetry, and a tracked backup of the original config — all managed via `chezmoi`.

**Architecture:** A deterministic Python generator (`scripts/generate_fastfetch_ghost.py`) cleans the pixel-art ghost sprite into two synchronized assets inside `dot_config/fastfetch/`: an RGBA transparent PNG (`images/ghost.png`) for WezTerm's native graphics protocol (`iterm`) and an ANSI truecolor half-block file (`ghost-halfblock.txt`) mapped strictly to `dot_config/colors/palette.yaml` for fallback terminals. `dot_config/fastfetch/config.jsonc` defines the PNG logo and clean Rosé Pine telemetry, while `readonly_Documents/WindowsPowerShell/profile.ps1` dispatches native PNG in WezTerm and `--logo-type file-raw` elsewhere.

**Tech Stack:** Fastfetch 2.61.0 (`imagemagick7`), WezTerm (`iterm` graphics protocol), PowerShell 7 / Windows PowerShell (`profile.ps1`), Python 3 + Pillow (`PIL`), `pytest`, `chezmoi`.

**Spec:** `docs/superpowers/specs/2026-12-15-fastfetch-redesign-design.md`

## Global Constraints

- Source of truth lives in `C:\Users\forro\.local\share\chezmoi` (`dot_config/fastfetch/` and `readonly_Documents/WindowsPowerShell/profile.ps1`) and applies cleanly via `chezmoi apply`.
- Backup filename MUST NOT use `.bak` (excluded by `.chezmoiignore`); use `dot_config/fastfetch/config.backup.jsonc`.
- All colors MUST come strictly from `dot_config/colors/palette.yaml` (`#0c0b0f`, `#1a1720`, `#26222f`, `#6e6a86`, `#908caa`, `#f8f2f5`, `#eb6f92`, `#f6c177`, `#bea3c7`, `#31748f`, `#9ccfd8`, `#c4a7e7`).
- Zero emojis anywhere in config or output; zero noisy build hashes (`WezTerm 20240203-...`), motherboard serials (`VJFE69B`), or truncated `- NTS` disk labels.
- Must fit cleanly within WezTerm's `initial_cols = 80` without line wrapping.

## Review Focus

1. **JPEG artifact halo on PNG background removal:** The GitHub avatar is JPEG-compressed on black; naive `rgb == (0,0,0)` leaves dark fringes — flood-fill from image corners with a darkness threshold must make the entire exterior `alpha = 0` while preserving interior dark pixels (the ghost's eyes/mouth).
2. **Opaque background box in half-block fallback:** Transparent pixels in `ghost-halfblock.txt` must NEVER emit ANSI background color codes (`48;2;...`), otherwise terminals with translucent backgrounds show a solid dark rectangle.
3. **GlazeWM not running (`wm` module fallback):** If GlazeWM is closed, `{plugin-name}` is empty; the `wm` format string must gracefully display `{pretty-name}` instead of a blank line.
4. **Non-WezTerm terminals (VS Code integrated terminal / Windows Terminal):** When `$env:TERM_PROGRAM -ne 'WezTerm'`, `profile.ps1` must NEVER emit iTerm2/Kitty graphics escape sequences and must pass `--logo-type file-raw --logo "$env:USERPROFILE/.config/fastfetch/ghost-halfblock.txt"`.
5. **Line wrapping at 80 columns:** Combined logo width + padding + right-column telemetry lines must stay `<= 78` visible columns so WezTerm's `initial_cols = 80` never wraps a telemetry row.

---

### Task 1: Backup Current Config & Generate Ghost Assets (Transparent PNG + Rosé Pine Half-Block)

**Files:**
- Create: `dot_config/fastfetch/config.backup.jsonc` (exact copy of current `dot_config/fastfetch/config.jsonc`)
- Create: `scripts/generate_fastfetch_ghost.py`
- Create: `scripts/test_generate_fastfetch_ghost.py`
- Create (generated): `dot_config/fastfetch/images/ghost.png`
- Create (generated): `dot_config/fastfetch/ghost-halfblock.txt`

**Interfaces:**
- Consumes: `dot_config/colors/palette.yaml` (hex palette tokens) and source avatar image (local path or cached download).
- Produces:
  - `remove_outer_black_background(img: Image.Image, threshold: int = 32) -> Image.Image` (corner flood-fill RGBA, keeping interior eyes/mouth opaque)
  - `quantize_to_palette(img: Image.Image) -> list[list[tuple[int, int, int] | None]]` (maps opaque pixels to Rosé Pine neutral/rose shades `#f8f2f5`, `#908caa`, `#6e6a86`, `#26222f` and transparent pixels to `None`)
  - `render_halfblocks(grid: list[list[tuple[int, int, int] | None]]) -> str` (emits `▀`, `▄`, `█`, and space with 24-bit ANSI codes and zero background color on transparent cells)
  - `dot_config/fastfetch/images/ghost.png` (tightly cropped, crisp nearest-neighbor RGBA PNG, 1:1 pixel edges)
  - `dot_config/fastfetch/ghost-halfblock.txt` (UTF-8 without BOM, `<= 26` visible columns wide, `11-13` lines tall)

- [ ] **Step 1: Create backup of existing Fastfetch config**

Copy `dot_config/fastfetch/config.jsonc` verbatim to `dot_config/fastfetch/config.backup.jsonc`.
Verify: `Compare-Object (Get-Content dot_config/fastfetch/config.jsonc) (Get-Content dot_config/fastfetch/config.backup.jsonc)` returns no differences.

- [ ] **Step 2: Write failing unit tests in `scripts/test_generate_fastfetch_ghost.py`**

Write tests covering:
- `test_remove_outer_black_background_preserves_interior_eyes`: synthetic 7x7 RGBA image with black exterior, white ring, and black center pixel -> exterior becomes `alpha == 0`, center pixel stays `alpha == 255`.
- `test_remove_outer_black_background_cleans_jpeg_halo`: exterior pixels with RGB `(18, 18, 18)` (JPEG noise) also become `alpha == 0`.
- `test_render_halfblocks_transparent_cells_emit_no_bg_escape`: a 2-row grid with `(None, None)`, `(color, None)`, `(None, color)`, and `(c1, c2)` emits space, `▀` (fg only, no `48;2`), `▄` (fg only, no `48;2`), and `▀` (fg+bg) respectively, ending every line with `\x1b[0m`.
- `test_generated_assets_exist_and_meet_dimensions`: checks `dot_config/fastfetch/images/ghost.png` is RGBA with transparent corners (`alpha == 0`) and `dot_config/fastfetch/ghost-halfblock.txt` has width `<= 26` visible chars and height `<= 14` lines using only `palette.yaml` RGB values.

- [ ] **Step 3: Run pytest to verify tests fail**

Run: `pytest scripts/test_generate_fastfetch_ghost.py -v`
Expected: FAIL (`ModuleNotFoundError` for `generate_fastfetch_ghost`).

- [ ] **Step 4: Implement `scripts/generate_fastfetch_ghost.py` and generate both assets**

Implement the functions in **Interfaces** using Pillow (`PIL.Image`) and BFS flood-fill from all 4 borders for background removal, nearest-neighbor resampling to crisp sprite grid (~22x22 pixels -> 11 lines of half-blocks for `ghost-halfblock.txt`, and 220x220 crisp nearest-neighbor RGBA PNG for `ghost.png`). Run the script against the downloaded GitHub avatar to write `dot_config/fastfetch/images/ghost.png` and `dot_config/fastfetch/ghost-halfblock.txt`.

- [ ] **Step 5: Run pytest to verify all asset tests pass**

Run: `pytest scripts/test_generate_fastfetch_ghost.py -v`
Expected: PASS (4 passed).

- [ ] **Step 6: Commit Task 1**

```bash
git -C "C:\Users\forro\.local\share\chezmoi" add dot_config/fastfetch/config.backup.jsonc dot_config/fastfetch/images/ghost.png dot_config/fastfetch/ghost-halfblock.txt scripts/generate_fastfetch_ghost.py scripts/test_generate_fastfetch_ghost.py
git -C "C:\Users\forro\.local\share\chezmoi" commit -m "feat(fastfetch): backup current config and generate transparent ghost assets"
```

---

### Task 2: Redesign `dot_config/fastfetch/config.jsonc` (WezTerm PNG + Clean Rosé Pine Telemetry)

**Files:**
- Modify: `dot_config/fastfetch/config.jsonc`
- Modify: `scripts/test_generate_fastfetch_ghost.py` (add config & output contract tests)

**Interfaces:**
- Consumes: `dot_config/fastfetch/images/ghost.png` and `dot_config/colors/palette.yaml`.
- Produces: `dot_config/fastfetch/config.jsonc` configured with:
  - `logo`: `type: "iterm"` (verified in WezTerm on Windows), `source: "~/.config/fastfetch/images/ghost.png"`, `width: 22`, `padding: { top: 1, left: 2, right: 3 }`.
  - `display`: `separator: "  "`, `key: { width: 8 }`, `color: { keys: "#9ccfd8" }`.
  - `modules`:
    1. `custom` header: `gui@httpSnooow` (`#f8f2f5` + `#6e6a86` `@` + `#bea3c7` `httpSnooow`)
    2. `custom` hairline separator: `──────────────────────────────` in `#26222f` / `#6e6a86`
    3. `os` (`key: "os"`, format: `{name} {version} {variant} {codename}`)
    4. `wm` (`key: "wm"`, format: `{?plugin-name}{plugin-name}{?}{pretty-name}{?}`)
    5. `terminal` (`key: "term"`, format: `{pretty-name}`)
    6. `shell` (`key: "shell"`, format: `pwsh {version}` or `{exe-name} {version}` without `.exe`)
    7. `cpu` (`key: "cpu"`, format: `{name} ({cores-logical})`)
    8. `memory` (`key: "mem"`, format: `{used} / {total} ({percentage})`)
    9. `disk` (`key: "disk"`, `folders: "C:\\"`, format: `{size-used} / {size-total} ({size-percentage})`)
    10. `uptime` (`key: "up"`, format: `{?days}{days}d {?}{?hours}{hours}h {?}{minutes}m`)
    11. `break`
    12. `custom` 6 palette dots: `●  ●  ●  ●  ●  ●` in exact `palette.yaml` accents (`#eb6f92`, `#f6c177`, `#bea3c7`, `#31748f`, `#9ccfd8`, `#c4a7e7`).

- [ ] **Step 1: Write failing config validation tests in `scripts/test_generate_fastfetch_ghost.py`**

Add tests:
- `test_fastfetch_config_valid_and_palette_compliant`: strips `//` comments, parses JSON, verifies `logo.type` is `"iterm"` or `"kitty"`, `logo.source` ends with `ghost.png`, every hex color appears in `palette.yaml`, and no emojis are present.
- `test_fastfetch_live_telemetry_clean_and_fits_80_cols`: runs `fastfetch -c dot_config/fastfetch/config.jsonc --logo-type none --pipe true`, verifies exit code 0, output contains `gui@httpSnooow`, `Windows 11`, `WezTerm` (or current terminal without 8-digit build hash), does NOT contain `DESKTOP-T091PRK`, `VJFE69B`, or `- NTS`, and every telemetry line is `<= 52` chars (leaving `>= 28` cols for logo + padding inside 80 cols).

- [ ] **Step 2: Run pytest to verify new tests fail against old config**

Run: `pytest scripts/test_generate_fastfetch_ghost.py -v`
Expected: FAIL (old `config.jsonc` has `logo.source == "windows"`, `forro@DESKTOP-T091PRK`, `VJFE69B`, etc.).

- [ ] **Step 3: Write the redesigned `dot_config/fastfetch/config.jsonc`**

Implement the exact schema above in `dot_config/fastfetch/config.jsonc`. Test `fastfetch -c dot_config/fastfetch/config.jsonc` directly in the session to confirm `wm`, `shell`, `disk`, `uptime`, and `iterm` PNG protocol render cleanly with zero Fastfetch errors.

- [ ] **Step 4: Run pytest to verify all tests pass**

Run: `pytest scripts/test_generate_fastfetch_ghost.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 2**

```bash
git -C "C:\Users\forro\.local\share\chezmoi" add dot_config/fastfetch/config.jsonc scripts/test_generate_fastfetch_ghost.py
git -C "C:\Users\forro\.local\share\chezmoi" commit -m "feat(fastfetch): redesign config with WezTerm ghost PNG and Rose Pine telemetry"
```

---

### Task 3: Add Terminal-Aware Fallback to `profile.ps1`, Apply via `chezmoi`, and Verify All Modes

**Files:**
- Modify: `readonly_Documents/WindowsPowerShell/profile.ps1:22-30`

**Interfaces:**
- Consumes: `~/.config/fastfetch/config.jsonc`, `~/.config/fastfetch/images/ghost.png`, `~/.config/fastfetch/ghost-halfblock.txt`, `$env:TERM_PROGRAM`.
- Produces: terminal-aware startup block in `profile.ps1`:
  - Comments out previous `fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.jsonc"` right above the new block for rollback clarity.
  - When `$env:TERM_PROGRAM -eq 'WezTerm'` and `ghost.png` exists: runs `fastfetch -c "$ffConfig"`.
  - Otherwise, if `ghost-halfblock.txt` exists: runs `fastfetch -c "$ffConfig" --logo-type file-raw --logo "$ffHalfblock" --logo-padding-top 1 --logo-padding-left 2 --logo-padding-right 3`.
  - Otherwise: runs `fastfetch -c "$ffConfig" --logo-type none`.

- [ ] **Step 1: Update `readonly_Documents/WindowsPowerShell/profile.ps1` with terminal-aware dispatch**

Edit lines 26-29 keeping the previous single-line invocation commented above the new conditional block.

- [ ] **Step 2: Apply via `chezmoi` and verify `chezmoi status` is clean**

Run:
```powershell
chezmoi diff
chezmoi apply -v
chezmoi status
```
Expected: `~/.config/fastfetch/config.jsonc`, `~/.config/fastfetch/config.backup.jsonc`, `~/.config/fastfetch/images/ghost.png`, `~/.config/fastfetch/ghost-halfblock.txt`, and `Documents/WindowsPowerShell/profile.ps1` updated cleanly; `chezmoi status` prints nothing.

- [ ] **Step 3: Verify all 3 runtime modes end-to-end**

Run verification commands:
1. **WezTerm PNG mode:** `fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.jsonc"` (exit code 0, no error output, renders cleanly).
2. **VS Code / non-PNG fallback mode:** `fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.jsonc" --logo-type file-raw --logo "$env:USERPROFILE/.config/fastfetch/ghost-halfblock.txt" --logo-padding-top 1 --logo-padding-left 2 --logo-padding-right 3` (exit code 0, renders half-block ghost + aligned telemetry within 80 columns).
3. **Backup rollback check:** `fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.backup.jsonc" --pipe true` (exit code 0, confirms original config remains intact).
4. **Full repo test suite:** `pytest C:\Users\forro\.local\share\chezmoi\scripts -v` (all tests pass).

- [ ] **Step 4: Commit Task 3 (and spec/plan docs)**

```bash
git -C "C:\Users\forro\.local\share\chezmoi" add readonly_Documents/WindowsPowerShell/profile.ps1 docs/superpowers/specs/2026-12-15-fastfetch-redesign-design.md docs/superpowers/plans/2026-12-15-fastfetch-redesign.md
git -C "C:\Users\forro\.local\share\chezmoi" commit -m "feat(shell): add WezTerm PNG and half-block fastfetch fallback to profile.ps1"
```
