# Showcase Screenshots

Capture standardized screenshots into this folder using [`scripts/capture-showcase.ps1`](../../scripts/capture-showcase.ps1):

```powershell
# Fully automatic staging + capture of all 7 scenes (uses an empty GlazeWM workspace & restores everything after)
& ".\scripts\capture-showcase.ps1" -Shot all -AutoStage -Optimize

# Auto-stage a single scene (e.g. tiling or switcher)
& ".\scripts\capture-showcase.ps1" -Shot tiling -AutoStage -Optimize
& ".\scripts\capture-showcase.ps1" -Shot light -AutoStage -LightMode paper-minimal -Optimize

# Preview the auto-stage plan without opening/closing any windows
& ".\scripts\capture-showcase.ps1" -Shot all -AutoStage -DryRun

# Guided manual mode (prompts + 3s countdown per scene)
& ".\scripts\capture-showcase.ps1" -Shot all -Optimize
```

## Recommended Shot List

| File | Auto-Staged Scene (`-AutoStage`) |
| :--- | :--- |
| `desktop.png` | Focuses an empty GlazeWM workspace (YASB bar + Wallpaper Engine) |
| `terminal.png` | Opens isolated WezTerm frosted Acrylic running `fastfetch` |
| `tiling.png` | Opens 3 tiled WezTerm windows (`fastfetch` + `btop` + `yazi`) with `tacky-borders` |
| `browser.png` | Opens an isolated Zen Browser window on the offline Nebula Startpage (closed cleanly without touching existing browser windows) |
| `editor.png` | Opens Neovim read-only (`nvim -R scripts/palette_targets.py`) inside WezTerm |
| `switcher.png` | Opens WezTerm + `glazewm-palette-switcher.exe --auto-close-ms 3200` showing `^L` Dark/Light & `^B` Corner toggles |
| `light.png` | Temporarily switches to the `dawn` Light variant (or `-LightMode paper-minimal`), captures with WezTerm, then restores your original palette |

Recommended resolution: `1920x1200` or `1920x1080`.  
Optional manual resize/optimization: `magick screenshot.png -resize 1920x -strip -define png:compression-level=9 screenshot.png`
