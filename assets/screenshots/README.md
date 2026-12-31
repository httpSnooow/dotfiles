# Showcase Screenshots & Recordings

Automated capture scripts for generating consistent, DPI-aware screenshots and GitHub-ready videos of the Windows 11 environment.

## Screenshots (`scripts/media/capture-showcase.ps1`)

Captures crisp WebP (or PNG) screenshots into gitignored `assets/screenshots/` on an isolated GlazeWM workspace without touching your open windows, then publishes them to the orphan [`media`](https://github.com/httpSnooow/dotfiles/tree/media/screenshots) branch so `main` stays lean:

```powershell
# All 10 scenes (7 core + overview, control-center, explorer) & refresh social-preview.png
just screenshots

# Publish updated WebPs to the orphan `media` branch (served in README.md)
just publish-media

# Only the 7 core README scenes
pwsh -File scripts/media/capture-showcase.ps1 -Shot core -AutoStage -RefreshAssets

# Single scene (copies full Windows path to clipboard for instant upload)
pwsh -File scripts/media/capture-showcase.ps1 -Shot switcher -AutoStage -RefreshAssets -CopyPath
```

Available shots: `desktop`, `terminal`, `tiling`, `browser`, `editor`, `switcher`, `light`, `overview`, `control-center`, `explorer` (plus groups `core` and `all`).

## Screen Recordings (`scripts/media/record-showcase.ps1`)

Records smooth H.264 MP4 (`yuv420p` + `faststart`, `< 10 MB` GitHub drag-and-drop ready), 2-pass palette GIF, or VP9 WebM clips into gitignored `assets/recordings/` (automatically copies the full Windows path to clipboard):

```powershell
# Guided 20s free recording (press 'q' in FFmpeg to stop early)
just record

# Hands-free choreographed demo (tiling + Palette Switcher + hyprexpo Overview + Control Center)
just record-demo

# Automated live palette-switching reel (active dark -> dawn light -> presets -> restore)
just record-palettes

# Export as 2-pass high-quality GIF (15fps, 1280px)
pwsh -File scripts/media/record-showcase.ps1 -Preset palette-reel -AutoStage -Format gif -OpenFolder
```

### Embedding MP4 in `README.md`
1. Open any GitHub Issue or PR comment on the repo.
2. Drag & drop the recorded `.mp4` from `assets/recordings/` (Explorer opens directly on the file with `-OpenFolder`).
3. Copy the generated `https://github.com/user-attachments/assets/...` URL and paste it into `README.md`.
