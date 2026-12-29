# Showcase Screenshots

Capture standardized screenshots into this folder using [`scripts/capture-showcase.ps1`](../../scripts/capture-showcase.ps1):

```powershell
# Guided capture of the complete showcase set
& ".\scripts\capture-showcase.ps1" -Shot all -Optimize

# Or capture a single scene (3s countdown, DPI-aware)
& ".\scripts\capture-showcase.ps1" -Shot desktop
& ".\scripts\capture-showcase.ps1" -Shot switcher -DelaySeconds 4
```

## Recommended Shot List

| File | Scene |
| :--- | :--- |
| `desktop.png` | Empty workspace showing YASB bar, Wallpaper Engine, and clean desktop |
| `terminal.png` | WezTerm frosted Acrylic with Starship prompt + `fastfetch` |
| `tiling.png` | GlazeWM tiling layout (3–4 windows) with `tacky-borders` active gradient |
| `browser.png` | Zen Browser with Nebula CSS + offline Startpage / DevTools |
| `editor.png` | Antigravity IDE / VS Code or Neovim with `custom.css` + `smear-cursor` |
| `switcher.png` | Visual Palette Switcher (`Alt+Shift+T`) showing `^L` Dark/Light & `^B` Corner toggles |
| `light.png` | Light variant (`Ctrl+L` dawn synthesis or `paper-minimal` + Post-it `Meh+E` terminal) |

Recommended resolution: `1920x1200` or `1920x1080`.  
Optional manual resize/optimization: `magick screenshot.png -resize 1920x -strip -define png:compression-level=9 screenshot.png`
