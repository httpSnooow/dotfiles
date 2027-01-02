import argparse
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_lib as pl  # noqa: E402
import palette_runtime as pr  # noqa: E402
import sync_corners as sc  # noqa: E402
from palette.bar_styles import PRESETS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def render(home, preset):
    style = sc.load_corner_style(home)
    files = {}
    for name, corners in [("styles.css", sc.render_yasb_styles), ("config.yaml", sc.render_yasb_config)]:
        rel = f"home/dot_config/yasb/{name}"
        text, _, _ = pr.render_active_palette_source(ROOT, rel, home, bar=preset)
        files[name] = corners(text, style).encode("utf-8")
    return files


def switch(command, home):
    folder = home / ".config/yasb"
    current = pr.active_bar(home)
    keys = list(PRESETS)
    if command == "next":
        command = keys[(keys.index(current) + 1) % len(keys)]
    if command == "restore":
        command = current
    if command not in PRESETS:
        raise ValueError("Invalid preset")
    files = render(home, command)
    files["bar.local"] = (command + "\n").encode()
    previous = {}
    try:
        for name, data in files.items():
            path = folder / name
            original = path.read_bytes() if path.exists() else None
            if original != data:
                previous[path] = original
                path.write_bytes(data)
    except OSError:
        for path, data in previous.items():
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)
        raise
    return command


@dataclass(frozen=True)
class MenuTheme:
    background: str
    surface: str
    border: str
    text: str
    hint: str
    accent: str
    rounded: bool


def readable(color, *backgrounds):
    for step in range(51):
        for delta in (-step / 50, step / 50):
            candidate = pl.shift_lightness(color, delta) if step else color
            if all(pl.contrast_ratio(candidate, bg) >= 4.5 for bg in backgrounds):
                return candidate
    return color


def menu_theme(home):
    path, _ = pr.resolve_active_preset_path(ROOT, home)
    palette = pl.load_palette(path, variant=pr.load_local_variant(home))
    base = palette["base"]
    bg, surface = base["background"], base["surface"]
    return MenuTheme(
        background=bg,
        surface=surface,
        border=base["overlay"],
        text=readable(base["text"], bg, surface),
        hint=readable(base["subtle"], bg),
        accent=readable(palette["accent"]["rose"], bg, surface),
        rounded=sc.load_corner_style(home) == "rounded",
    )


def panel(canvas, x, y, right, bottom, radius, **style):
    if not radius:
        return canvas.create_rectangle(x, y, right, bottom, **style)
    return canvas.create_polygon(
        x + radius,
        y,
        right - radius,
        y,
        right,
        y,
        right,
        y + radius,
        right,
        bottom - radius,
        right,
        bottom,
        right - radius,
        bottom,
        x + radius,
        bottom,
        x,
        bottom,
        x,
        bottom - radius,
        x,
        y + radius,
        x,
        y,
        smooth=True,
        splinesteps=16,
        **style,
    )


def draw_preview(canvas, key, x, y, width, theme):
    r = 9 if theme.rounded else 0
    font = ("Segoe UI", 8)
    bold = ("Segoe UI", 8, "bold")
    left, right = x, x + width
    mid = (left + right) / 2

    if key in ("glass", "macos", "dwm", "fluent", "catelier"):
        bar_r = 0 if key in ("macos", "dwm", "fluent") else r
        outline = theme.border if key in ("glass", "catelier") else ""
        panel(canvas, left, y - 11, right, y + 11, bar_r, fill=theme.background, outline=outline)
        if key in ("macos", "dwm", "fluent"):
            canvas.create_line(left, y + 11, right, y + 11, fill=theme.border, width=1)
        if key == "dwm":
            canvas.create_text(left + 26, y, text="1  2  3", fill=theme.text, font=bold)
            canvas.create_line(left + 6, y + 10, left + 18, y + 10, fill=theme.accent, width=2)
            canvas.create_text(right - 6, y, anchor="e", text="CPU | MEM | 21:56", fill=theme.hint, font=font)
        elif key == "macos":
            canvas.create_text(left + 8, y, anchor="w", text="◈  1 2 3", fill=theme.accent, font=bold)
            canvas.create_text(right - 8, y, anchor="e", text="Wi-Fi  82%  21:56", fill=theme.text, font=font)
        elif key == "fluent":
            canvas.create_text(left + 8, y, anchor="w", text="◈ Settings", fill=theme.accent, font=font)
            canvas.create_text(mid, y, text="1 2 3  21:56", fill=theme.text, font=bold)
            canvas.create_text(right - 8, y, anchor="e", text="Wi-Fi  82%", fill=theme.hint, font=font)
        elif key == "catelier":
            for bx, bw, txt in ((left + 6, 56, "1 2 3"), (right - 112, 50, "CPU 82%"), (right - 56, 50, "Wi-Fi")):
                panel(canvas, bx, y - 8, bx + bw, y + 8, 6 if theme.rounded else 0, fill=theme.surface, outline="")
                canvas.create_text(bx + bw / 2, y, text=txt, fill=theme.hint, font=font)
            canvas.create_text(mid, y, text="21:56", fill=theme.accent, font=bold)
        else:  # glass
            panel(canvas, left + 6, y - 7, left + 22, y + 7, 6 if theme.rounded else 0, fill=theme.accent, outline="")
            canvas.create_text(left + 14, y, text="1", fill=theme.background, font=bold)
            canvas.create_text(left + 36, y, text="2  3", fill=theme.hint, font=font)
            canvas.create_text(mid, y, text="Fri 31  21:56", fill=theme.text, font=bold)
            canvas.create_text(right - 8, y, anchor="e", text="CPU  82%", fill=theme.accent, font=font)
        return

    if key == "tonal":
        groups = [
            (left, left + 64, "━ · ·", theme.background, theme.accent),
            (mid - 38, mid + 38, "21:56 · Fri", theme.accent, theme.background),
            (right - 68, right, "Wi-Fi 82%", theme.background, theme.text),
        ]
        for gx, gr, txt, bg, fg in groups:
            panel(canvas, gx, y - 10, gr, y + 10, r, fill=bg, outline="")
            canvas.create_text((gx + gr) / 2, y, text=txt, fill=fg, font=bold if bg == theme.accent else font)
        return

    if key == "islands":
        canvas.create_rectangle(left, y - 11, right, y - 8, fill=theme.background, outline="")
        groups = [
            (left, left + 70, "1 2 3 ⊞"),
            (mid - 42, mid + 42, "21:56  ♪"),
            (right - 72, right, "Wi-Fi 82%"),
        ]
    elif key == "classic":
        groups = [
            (left, left + 68, "1 2 3  ♪"),
            (mid - 48, mid + 48, "Fri 31  21:56"),
            (right - 68, right, "Wi-Fi 82%"),
        ]
    else:  # accelerator
        groups = [
            (left, left + 26, "♪"),
            (left + 30, left + 56, "◈"),
            (mid - 44, mid - 2, "21:56"),
            (mid + 2, mid + 44, "◉ · ·"),
            (right - 56, right - 24, "82%"),
            (right - 20, right, "ᛒ"),
        ]
    for gx, gr, txt in groups:
        panel(canvas, gx, y - 10, gr, y + 10, r, fill=theme.background, outline="")
        canvas.create_text((gx + gr) / 2, y, text=txt, fill=theme.accent, font=font)


def menu(home):
    import tkinter as tk

    theme = menu_theme(home)
    window = tk.Tk()
    window.title("YASB · Presets")
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    keys = list(PRESETS)
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    columns = 3 if sw >= 900 else 2
    card_w, card_h, gap = 276, 86, 10
    rows = (len(keys) + columns - 1) // columns
    width = columns * card_w + (columns - 1) * gap + 32
    height = rows * card_h + (rows - 1) * gap + 104
    window.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2}")
    mask = "#010203" if theme.rounded else theme.background
    if theme.rounded:
        window.attributes("-transparentcolor", mask)
    canvas = tk.Canvas(window, bg=mask, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    current = pr.active_bar(home)
    selected = keys.index(current)

    def draw(index):
        nonlocal selected
        selected = index % len(keys)
        canvas.delete("all")
        panel(
            canvas,
            1,
            1,
            width - 1,
            height - 1,
            15 if theme.rounded else 0,
            fill=theme.background,
            outline=theme.border,
            width=2,
        )
        canvas.create_text(22, 28, anchor="w", text="Status Bar", fill=theme.text, font=("Segoe UI", 15, "bold"))
        for i, key in enumerate(keys):
            x = 16 + (i % columns) * (card_w + gap)
            y = 56 + (i // columns) * (card_h + gap)
            color = theme.accent if selected == i else theme.border
            panel(
                canvas,
                x,
                y,
                x + card_w,
                y + card_h,
                10 if theme.rounded else 0,
                fill=theme.surface,
                outline=color,
                width=2,
            )
            canvas.create_text(
                x + 14, y + 20, anchor="w", text=PRESETS[key], fill=theme.text, font=("Segoe UI", 10, "bold")
            )
            if key == current:
                canvas.create_text(x + card_w - 14, y + 20, anchor="e", text="ACTIVE", fill=theme.accent, font=("Segoe UI", 8, "bold"))
            draw_preview(canvas, key, x + 12, y + 58, card_w - 24, theme)
        canvas.create_text(
            width // 2,
            height - 22,
            text="← ↑ ↓ →  Navigate       Enter  Apply       Esc  Close",
            fill=theme.hint,
            font=("Segoe UI", 10),
        )

    choice = None

    def apply(event):
        nonlocal choice
        choice = keys[selected]
        window.destroy()

    def click(event):
        col, dx = divmod(event.x - 16, card_w + gap)
        row, dy = divmod(event.y - 56, card_h + gap)
        index = row * columns + col
        if 0 <= col < columns and 0 <= index < len(keys) and dx < card_w and dy < card_h:
            draw(index)
            apply(event)

    draw(selected)
    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Left>", lambda _: draw(selected - 1))
    window.bind("<Right>", lambda _: draw(selected + 1))
    window.bind("<Up>", lambda _: draw(selected - columns))
    window.bind("<Down>", lambda _: draw(selected + columns))
    window.bind("<Return>", apply)
    canvas.bind("<Button-1>", click)

    def focus_menu():
        import ctypes

        user32 = ctypes.windll.user32
        user32.SetForegroundWindow(user32.GetParent(window.winfo_id()))
        window.focus_force()

    window.after(220, focus_menu)
    window.mainloop()
    if choice:
        switch(choice, home)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", nargs="?", default="menu", choices=[*PRESETS, "next", "menu", "list", "minimal", "restore"]
    )
    cmd = parser.parse_args(sys.argv[1:] if sys.argv[1:] != [""] else []).command
    home = Path.home()
    if cmd == "menu":
        menu(home)
    elif cmd == "list":
        for key, name in PRESETS.items():
            print("*" if pr.active_bar(home) == key else " ", key, "-", name)
    elif cmd == "minimal":
        runpy.run_path(str(home / ".config/yasb/toggle_mode.py"), run_name="__main__")
    else:
        switch(cmd, home)


if __name__ == "__main__":
    main()
