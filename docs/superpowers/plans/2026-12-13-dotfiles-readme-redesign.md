# Dotfiles README Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild `httpSnooow/dotfiles` `README.md` and generate 13 dark/light Rosé Pine × Nebula / Dawn SVGs from `dot_config/colors/palette.yaml` so the repo visually mirrors `httpSnooow/README.md`.

**Architecture:** A zero-dependency Python 3.12 generator (`scripts/generate_assets.py`) parses `dot_config/colors/palette.yaml` directly and deterministically renders 12 dual-theme SVGs (`hero`, 4 layer cards, `palette`) plus `.github/assets/social-preview.svg`. `README.md` embeds them via `<picture>` dark/light tags and tucks full inventory, keybindings, and manual restore guides into `<details>`. `.chezmoiignore` excludes `docs/**` and `scripts/**` so `chezmoi apply` never touches `$HOME`.

**Tech Stack:** Python 3.12 (stdlib only: `pathlib`, `re`, `html`, `xml.etree.ElementTree`, `unittest`), SVG 1.1, GitHub Flavored Markdown, `chezmoi`.

**Spec:** `docs/superpowers/specs/2026-12-13-dotfiles-readme-redesign-design.md`

## Global Constraints

- Language: English throughout `README.md` (matching `httpSnooow`).
- `chezmoi` safety: `docs/**` and `scripts/**` MUST be ignored in `.chezmoiignore` (alongside existing `assets/**`).
- Zero external Python dependencies: `scripts/generate_assets.py` and tests use Python 3.12 stdlib only (no `PyYAML`).
- Dual-theme parity: every README SVG has `-dark.svg` (Nebula from `palette.yaml`) and `-light.svg` (Dawn UI chrome: `#faf4ed`, `#f2e9e1`, `#fffaf3`, `#797593`, `#6e6a86`, `#575279`, `#423e5c`, accents `#b4637a`, `#ea9d34`, `#d7827e`, `#286983`, `#56949f`, `#795b9e` text, `#907aa9` borders/glow).
- `palette-light.svg` displays the **actual 12 Nebula hexes/swatches from `palette.yaml`** inside the Dawn card frame, with a `1px` swatch border (`#907aa9`, opacity `0.24`) so `#f8f2f5` stays distinct on `#faf4ed`.
- Accessibility & XML validity: every SVG includes `role="img"`, `<title>`, `aria-labelledby`, `@media (prefers-reduced-motion: reduce)` on hero cursor animation, and parses cleanly with `xml.etree.ElementTree.fromstring`.
- No `via.placeholder.com`, no `for-the-badge` shields, no emojis in Markdown headings.
- Keep `assets/screenshots/` intact; do not embed empty screenshot links.

## Review Focus

- **Unescaped XML characters (`&`, `<`, `>`)** in card copy, titles, or tool names (`&` in `Architecture & System Design`, `CLI & Shell`) must be XML-escaped so SVGs never fail to render on GitHub — pinned in Task 1 (`test_xml_escaping_and_valid_xml`).
- **Pill overflow past the `412px` card border** when a layer card has 4 stack pills — right edge of the last pill must stay `<= 394px` — pinned in Task 1 (`test_layer_cards_pills_fit_within_card`).
- **Silent drift or broken parse of `palette.yaml`** if a token is missing or malformed — parser must raise `ValueError` rather than emitting `None` into SVG attributes — pinned in Task 1 (`test_load_nebula_palette_rejects_missing_or_bad_hex`).
- **Light-mode palette card showing wrong hexes or invisible white swatch** — `palette-light.svg` must contain all 12 exact `palette.yaml` hexes and `1px` swatch borders — pinned in Task 1 (`test_palette_light_preserves_nebula_hexes_with_swatch_borders`).
- **Broken relative links or stray `$HOME` targets in `chezmoi`** — every local path in `README.md` must exist in the repo, and `chezmoi status` must not queue `docs/` or `scripts/` — pinned in Task 2 (`test_readme_links_and_structure`) and Task 1 (`.chezmoiignore` check).

---

### Task 1: Chezmoi Ignore Guard + SVG Asset Generator (`scripts/generate_assets.py`)

**Files:**
- Modify: `.chezmoiignore:1-12`
- Create: `scripts/generate_assets.py`
- Create: `scripts/test_generate_assets.py`
- Create (generated): `assets/hero-dark.svg`, `assets/hero-light.svg`, `assets/layers/terminal-shell-{dark,light}.svg`, `assets/layers/editors-ai-{dark,light}.svg`, `assets/layers/wm-desktop-{dark,light}.svg`, `assets/layers/browser-chat-{dark,light}.svg`, `assets/palette-dark.svg`, `assets/palette-light.svg`
- Modify (generated): `.github/assets/social-preview.svg`

**Interfaces:**
- Consumes: `dot_config/colors/palette.yaml` (base: `background`, `surface`, `overlay`, `muted`, `subtle`, `text`; accent: `love`, `gold`, `rose`, `pine`, `foam`, `iris`).
- Produces:
  - `load_nebula_palette(palette_path: Path) -> dict[str, dict[str, str]]` returning `{"base": {...}, "accent": {...}}`
  - `LAYERS: list[dict]` defining the 4 layer cards (`terminal-shell`, `editors-ai`, `wm-desktop`, `browser-chat`)
  - `render_hero(mode: str, nebula: dict[str, dict[str, str]]) -> str`
  - `render_layer_card(layer: dict, mode: str, nebula: dict[str, dict[str, str]]) -> str`
  - `render_palette_card(mode: str, nebula: dict[str, dict[str, str]]) -> str`
  - `render_social_preview(nebula: dict[str, dict[str, str]]) -> str`
  - `generate_all(repo_root: Path) -> list[Path]` writing all 13 SVGs and returning their paths.

- [ ] **Step 1: Add `docs/**` and `scripts/**` to `.chezmoiignore`**

Add `docs/**` and `scripts/**` to the repo-only ignore block at the top of `.chezmoiignore` (alphabetically beside `agy-plugins/**`, `assets/**`, `btop/**`).

- [ ] **Step 2: Verify `chezmoi status` ignores `docs/`**

Run: `chezmoi status`
Expected: No `A docs` or `A scripts` entries in output.

- [ ] **Step 3: Write failing unit tests in `scripts/test_generate_assets.py`**

Create `scripts/test_generate_assets.py` using stdlib `unittest` + `xml.etree.ElementTree` with these exact tests:

```python
import pathlib
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

import generate_assets as ga

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestGenerateAssets(unittest.TestCase):
    def test_load_nebula_palette_reads_all_12_tokens(self):
        p = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        self.assertEqual(set(p["base"].keys()), {"background", "surface", "overlay", "muted", "subtle", "text"})
        self.assertEqual(set(p["accent"].keys()), {"love", "gold", "rose", "pine", "foam", "iris"})
        self.assertEqual(p["base"]["background"], "#0c0b0f")
        self.assertEqual(p["accent"]["rose"], "#bea3c7")

    def test_load_nebula_palette_rejects_missing_or_bad_hex(self):
        with tempfile.TemporaryDirectory() as td:
            bad = pathlib.Path(td) / "palette.yaml"
            bad.write_text("base:\n  background:\n    hex: not-a-hex\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                ga.load_nebula_palette(bad)

    def test_xml_escaping_and_valid_xml(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        sample = {
            "slug": "test-card",
            "badge": "A & B ↗",
            "accent_key": "iris",
            "lines": ["Line with & <chars>", "Second line > fine", "Third bold line"],
            "pills": [("VS Code", "iris"), ("C++", "foam")],
        }
        svg = ga.render_layer_card(sample, "dark", nebula)
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["role"], "img")
        self.assertIn("aria-labelledby", root.attrib)

    def test_hero_dark_and_light_contract(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        for mode, bg in [("dark", "#0c0b0f"), ("light", "#faf4ed")]:
            svg = ga.render_hero(mode, nebula)
            root = ET.fromstring(svg)
            self.assertEqual((root.attrib["width"], root.attrib["height"]), ("860", "270"))
            self.assertIn(bg, svg)
            self.assertIn("prefers-reduced-motion", svg)
            self.assertIn("~/dotfiles — wezterm", svg)
            self.assertIn("chezmoi status --summary", svg)

    def test_layer_cards_pills_fit_within_card(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        self.assertEqual(len(ga.LAYERS), 4)
        for layer in ga.LAYERS:
            for mode in ("dark", "light"):
                svg = ga.render_layer_card(layer, mode, nebula)
                root = ET.fromstring(svg)
                self.assertEqual((root.attrib["width"], root.attrib["height"]), ("412", "148"))
                pill_rects = [
                    r for r in root.iter("{http://www.w3.org/2000/svg}rect")
                    if r.attrib.get("height") == "21"
                ]
                self.assertEqual(len(pill_rects), len(layer["pills"]))
                for r in pill_rects:
                    right = float(r.attrib["x"]) + float(r.attrib["width"])
                    self.assertLessEqual(right, 394.0, f"Pill overflow in {layer['slug']}-{mode}: {right}")

    def test_palette_light_preserves_nebula_hexes_with_swatch_borders(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        for mode, frame_bg in [("dark", "#0c0b0f"), ("light", "#faf4ed")]:
            svg = ga.render_palette_card(mode, nebula)
            root = ET.fromstring(svg)
            self.assertEqual((root.attrib["width"], root.attrib["height"]), ("860", "214"))
            self.assertIn(frame_bg, svg)
            for group in ("base", "accent"):
                for hex_val in nebula[group].values():
                    self.assertIn(hex_val, svg)
            if mode == "light":
                self.assertIn('stroke="#907aa9" stroke-opacity="0.24"', svg)

    def test_social_preview_contract(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "dot_config/colors/palette.yaml")
        svg = ga.render_social_preview(nebula)
        root = ET.fromstring(svg)
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("1280", "640"))
        self.assertIn("#ff5f56", svg)
        for hex_val in nebula["accent"].values():
            self.assertIn(hex_val, svg)

    def test_generate_all_writes_13_deterministic_svgs(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_root = pathlib.Path(td)
            (tmp_root / "dot_config/colors").mkdir(parents=True)
            (tmp_root / "dot_config/colors/palette.yaml").write_text(
                (REPO_ROOT / "dot_config/colors/palette.yaml").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            paths1 = ga.generate_all(tmp_root)
            snap1 = {p.relative_to(tmp_root).as_posix(): p.read_bytes() for p in paths1}
            paths2 = ga.generate_all(tmp_root)
            snap2 = {p.relative_to(tmp_root).as_posix(): p.read_bytes() for p in paths2}
            self.assertEqual(len(paths1), 13)
            self.assertEqual(snap1, snap2)
            for content in snap1.values():
                ET.fromstring(content.decode("utf-8"))
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `python -m unittest discover -s scripts -v` (in `C:\Users\forro\.local\share\chezmoi`)
Expected: FAIL with `ModuleNotFoundError: No module named 'generate_assets'`.

- [ ] **Step 5: Implement `scripts/generate_assets.py`**

Implement the module with exact interfaces defined above, mirroring the visual craft of `httpSnooow/assets/hero-{dark,light}.svg` and `httpSnooow/assets/projects/chess-multiplayer-api-{dark,light}.svg`:
- `load_nebula_palette(palette_path: Path) -> dict[str, dict[str, str]]`: lightweight line-based parser tracking top-level sections (`base`, `accent`), 2-space indented token keys, and `hex: "#rrggbb"` lines; validates regex `^#[0-9a-fA-F]{6}$` and asserts all 6 base + 6 accent keys exist (raises `ValueError` otherwise).
- `DAWN` constant holding exact Rosé Pine Dawn tokens from Spec §5.1.
- `LAYERS` list for the 4 cards (`terminal-shell`, `editors-ai`, `wm-desktop`, `browser-chat`) with concise English 3-line descriptions and 4 stack pills each, calculating pill widths from monospace glyph width (`len(label) * 6.5 + 18.0`, gap `7.0px`, starting at `x=18.0`) so all 4 pills stay comfortably inside `<= 394px`.
- `render_hero`, `render_layer_card`, `render_palette_card`, `render_social_preview`, `generate_all` — XML-escaping all text via `html.escape(..., quote=True)` and verifying every generated SVG parses via `ET.fromstring` before writing UTF-8 LF bytes.
- `if __name__ == "__main__":` entrypoint calling `generate_all(Path(__file__).resolve().parent.parent)` and printing the 13 written paths.

- [ ] **Step 6: Run unit tests and generate all 13 SVGs**

Run:
```powershell
python -m unittest discover -s scripts -v
python scripts/generate_assets.py
```
Expected: All 8 tests PASS; 13 SVG files created/updated in `assets/`, `assets/layers/`, and `.github/assets/social-preview.svg`.

- [ ] **Step 7: Commit Task 1**

```powershell
git add .chezmoiignore docs/ scripts/ assets/ .github/assets/social-preview.svg
git commit -m "feat(assets): add palette-driven SVG generator and Rosé Pine Nebula/Dawn assets"
```

---

### Task 2: Rewrite `README.md` in Terminal Dossier Style + Link/Structure Tests

**Files:**
- Modify: `README.md`
- Modify: `scripts/test_generate_assets.py`

**Interfaces:**
- Consumes: the 12 README SVG paths produced by Task 1 (`assets/hero-{dark,light}.svg`, `assets/layers/{terminal-shell,editors-ai,wm-desktop,browser-chat}-{dark,light}.svg`, `assets/palette-{dark,light}.svg`) and existing repo paths (`dot_config/colors/palette.yaml`, `bootstrap.ps1`, `dot_wezterm.lua`, `dot_config/vscode/custom.css`, `dot_glzr/glazewm/config.yaml`, `AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css`, `windhawk/`, `windows-themes/`, `obs/`).
- Produces: rewritten English `README.md` + `TestReadme` suite in `scripts/test_generate_assets.py`.

- [ ] **Step 1: Add failing `TestReadme` assertions to `scripts/test_generate_assets.py`**

Append `TestReadme(unittest.TestCase)` checking:
- `test_no_legacy_patterns`: `README.md` has zero `via.placeholder.com`, zero `for-the-badge`, and zero emojis in `^## ` Markdown headings.
- `test_all_12_svgs_embedded_with_picture_dark_light`: all 6 SVG basenames (`hero`, `layers/terminal-shell`, `layers/editors-ai`, `layers/wm-desktop`, `layers/browser-chat`, `palette`) appear with both `-dark.svg` (`prefers-color-scheme: dark`) and `-light.svg` (`prefers-color-scheme: light`).
- `test_all_local_links_resolve`: every `./...` path extracted from `srcset="..."`, `src="..."`, `href="..."`, and Markdown links `](./...)` resolves to an existing file or directory in `REPO_ROOT`.
- `test_required_sections_and_operational_details_preserved`: `README.md` contains `## Environment`, `## Color System`, `## Bootstrap`, `bootstrap.ps1 | iex`, `chezmoi`, and `<details>` blocks covering Full Inventory, Keybindings (GlazeWM + VS Code/Neovim + whkd), and Manual Restore (Windhawk 26 mods, Windows Themes & Cursors, Discord Vencord, OBS).

- [ ] **Step 2: Run tests to verify `TestReadme` fails on the current README**

Run: `python -m unittest discover -s scripts -v`
Expected: `TestGenerateAssets` PASSES, `TestReadme` FAILS (legacy `via.placeholder.com`, `for-the-badge`, missing SVGs/English sections).

- [ ] **Step 3: Rewrite `README.md`**

Follow Spec §5.3 section-by-section in English matching `httpSnooow/README.md`:
1. Centered `<picture>` Hero (`./assets/hero-dark.svg` / `./assets/hero-light.svg`, `width="860"`).
2. 2-sentence philosophy intro + 4 `flat-square` badges in `#1a1720` (`Windows 11`, `chezmoi`, `GlazeWM`, `Rosé Pine × Nebula`).
3. `## Environment` — 2×2 grid (`width="48.8%"`) linking each clickable layer card to its flagship file (`./dot_wezterm.lua`, `./dot_config/vscode/custom.css`, `./dot_glzr/glazewm/config.yaml`, `./AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css`).
4. `## Color System` — Centered `<picture>` Palette SVG (`width="860"`) + short caption linking `./dot_config/colors/palette.yaml` and noting regeneration via `python scripts/generate_assets.py`.
5. `## Bootstrap` — Single-command PowerShell bootstrap (`irm https://raw.githubusercontent.com/httpSnooow/dotfiles/main/bootstrap.ps1 | iex`), compact `chezmoi` daily workflow (`edit`, `diff`, `apply`, `add`, `push`), and manual 3-step install inside `<details>`.
6. `## Reference` — 3 clean `<details>` blocks:
   - **Full Inventory** (all versioned files/categories preserved accurately, including `agy-notify`, `context7`, `bat`, `yazi`, `btop`, `Vencord`, `CmdPal`, `custom.css`)
   - **Keybindings** (GlazeWM, VS Code / Neovim `init_vscode.lua`, and legacy `whkd`)
   - **Manual Restore** (Windhawk 26 mods + reg import, Windows Themes & Cursors `Niivu AYU` + `Concept Light`, Discord Vencord, OBS Studio)
7. Centered footer linking back to `@httpSnooow` GitHub profile, LinkedIn, and Email in `#1a1720` `flat-square` badges.

- [ ] **Step 4: Run full test suite and verify all tests pass**

Run: `python -m unittest discover -s scripts -v`
Expected: All tests in `TestGenerateAssets` and `TestReadme` PASS.

- [ ] **Step 5: Commit Task 2**

```powershell
git add README.md scripts/test_generate_assets.py
git commit -m "docs(readme): redesign dotfiles README in Rosé Pine Nebula/Dawn Terminal Dossier style"
```

---

### Task 3: End-to-End Idempotency, Chezmoi Safety Check & Push

**Files:**
- Verify only (no code edits expected unless a check catches an issue)

- [ ] **Step 1: Verify generator idempotency and test suite**

Run:
```powershell
python scripts/generate_assets.py
git diff --exit-code
python -m unittest discover -s scripts -v
```
Expected: Zero diff after re-generating SVGs; all unit + README tests PASS.

- [ ] **Step 2: Verify `chezmoi` safety and `assets/screenshots/` preservation**

Run:
```powershell
chezmoi status
Test-Path assets/screenshots/.gitkeep
Test-Path assets/screenshots/README.md
```
Expected: No `docs/` or `scripts/` entries in `chezmoi status`; both `assets/screenshots/` files remain `True`.

- [ ] **Step 3: Push `main` to GitHub (after reviewer check)**

```powershell
git push origin main
git status -sb
git log -n 3 --oneline
```
Expected: `## main...origin/main` clean and pushed.
