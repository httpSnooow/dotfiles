# Design: Fastfetch Startup — Transparent PNG (WezTerm) & Rosé Pine Telemetry

**Date:** 2026-12-15  
**Size:** Small change (redesign of `~/.config/fastfetch/config.jsonc` + transparent PNG asset + smart `profile.ps1` fallback + backup, synced via `chezmoi`)  
**Status:** Approved

## Intent & Why

The current terminal startup (`fastfetch` called by `profile.ps1`) shows the generic Windows ASCII logo alongside noisy machine metadata (`forro@DESKTOP-T091PRK`, motherboard model `VJFE69B`, truncated disk `- NTS`, default ANSI dots), clashing with Guilherme's minimalist, chrome-free **Rosé Pine × Nebula** identity across VS Code, portfolio, and GitHub (`@httpSnooow`). The goal is a terminal greeting that keeps useful machine/setup telemetry while visually matching the rest of his ricing setup, preserving the current config in a tracked backup.

## Goals, Non-Goals & Anti-Goals

- **Goals:**
  - Preserve the current Fastfetch setup untouched in `~/.config/fastfetch/config.backup.jsonc` (and tracked in `chezmoi`, avoiding `.bak` which `.chezmoiignore` excludes) plus commented rollback note in `profile.ps1`.
  - Render a clean, background-removed transparent PNG of Guilherme's pixel-art ghost avatar (`~/.config/fastfetch/images/ghost.png`) using WezTerm's native graphics protocol (`iterm` or `kitty`, verified live in WezTerm on Windows).
  - Display clean, useful system & setup telemetry aligned with `palette.yaml` (`gui@httpSnooow`, `os`, `wm`, `term`, `shell`, `cpu`, `mem`, `disk`, `up`, and the exact 6 Rosé Pine Nebula accent dots).
  - Handle terminals that do not support WezTerm image protocols (such as VS Code's integrated terminal) cleanly via an automatic fallback in `profile.ps1` using Approach 1's Rosé Pine Unicode half-block ghost (`~/.config/fastfetch/ghost-halfblock.txt` via `--logo-type file-raw`).
- **Non-Goals:**
  - Changing WezTerm colors/opacity, Starship prompt, or GlazeWM config.
  - Adding heavy startup scripts, live network calls, or external dependencies.
- **Anti-Goals:**
  - Any emojis, cluttered version hashes (`WezTerm 20240203-...`), motherboard serial codes, truncated disk output (`- NTS`), or solid black rectangle behind the PNG over the transparent WezTerm wallpaper.
  - Raw escape-sequence garbage when opening PowerShell inside VS Code's integrated terminal.

## Constraints

- Source of truth lives in `chezmoi` (`C:\Users\forro\.local\share\chezmoi\dot_config\fastfetch\` and `readonly_Documents\WindowsPowerShell\profile.ps1`), applied cleanly with `chezmoi apply`.
- Must respect `~/.config/colors/palette.yaml` (`#f8f2f5`, `#908caa`, `#6e6a86`, `#9ccfd8`, `#bea3c7`, `#c4a7e7`, `#f6c177`, `#eb6f92`, `#31748f`) and `JetBrainsMono NF`.
- Must stay fast on terminal open (fastfetch 2.61.0 with `imagemagick7` + `chafa` already installed).

## Approaches Considered

1. **Approach 1 — Pixel-Art Ghost in Unicode Half-Blocks (`▀▄█`) *(Not picked)***
   - Pure text half-blocks mapped to `palette.yaml`. Instant and universal across terminals, but rendered in character cells rather than 1:1 pixels.
2. **Approach 2 — Geometric `λ` Crystal Emblem *(Not picked)***
   - Minimal Unicode geometric hexagon + `λ` inspired by `httpSnooow`'s archived `living-fastfetch`. Very lightweight and architectural, but less personal than the ghost emblem.
3. **Approach 3 — Real Transparent PNG via WezTerm Graphics Protocol *(Picked)***
   - Background-removed pixel-art PNG rendered natively in WezTerm (`iterm`/`kitty`), paired with a clean fallback when `$env:TERM_PROGRAM -ne 'WezTerm'` (e.g., VS Code integrated terminal).
   - **Trade-off:** Exact 1:1 pixel fidelity over the transparent WezTerm wallpaper, in exchange for needing a terminal-aware fallback in `profile.ps1` and a small ImageMagick render cost.

## Decided Details & Proposal Calls

**Decided by Guilherme:**
- Keep useful machine/setup telemetry.
- Use **Approach 3** (transparent PNG via WezTerm graphics protocol) in WezTerm, paired with **Approach 1** (Rosé Pine Unicode half-block ghost) as the automatic fallback in terminals without PNG support (e.g., VS Code integrated terminal).
- Save the current initialization in a backup.

**Proposal calls (review/override before planning):**
- **Image asset:** Use your GitHub/portfolio pixel-art ghost avatar, cropped tightly with background removed (`#000000` → alpha) and crisp pixel edges saved to `~/.config/fastfetch/images/ghost.png` (tell me if you'd rather use another image).
- **Protocol selection:** Use `iterm` (or `kitty`, whichever renders sharpest with zero artifacts in your WezTerm 20240203 + Fastfetch 2.61.0 on Windows — verified during implementation).
- **VS Code / non-PNG terminal fallback:** In `profile.ps1`, run default PNG config when `$env:TERM_PROGRAM -eq 'WezTerm'`, and pass `--logo-type file-raw --logo "$env:USERPROFILE/.config/fastfetch/ghost-halfblock.txt"` in VS Code / other terminals so it renders the crisp Rosé Pine half-block ghost with transparent background.
- **Right-side fields:** `gui@httpSnooow` + hairline divider + `os`, `wm` (clean `GlazeWM`), `term` (`WezTerm` without build hash), `shell` (`pwsh`), `cpu` (clean model), `mem`, `disk` (without broken `- NTS`), `up`, and the 6 exact `palette.yaml` accent dots.
- **Backup file:** Copy current `config.jsonc` to `config.backup.jsonc` (tracked by `chezmoi`) and keep the previous `profile.ps1` invocation commented out right above the new block (matching your existing convention).

## Left to the Builder

- Exact PNG crop/resize dimensions and `logo.width`/`height`/`padding` tuning so the ghost aligns vertically with the telemetry block without overlapping text or clipping on 80-col initial WezTerm width (`config.initial_cols = 80`).
- Exact Fastfetch format strings for `wm`, `terminal`, `shell`, `cpu`, `memory`, `disk`, and `uptime` modules, verified against live `fastfetch` output in both WezTerm and non-WezTerm contexts.
