import argparse
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_lib as pl  # noqa: E402
import palette_runtime as pr  # noqa: E402
import sync_corners as sc  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PRESETS = {"classic": "Nebula Classic", "accelerator": "Accelerator"}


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
    if command == "next":
        command = next(name for name in PRESETS if name != current)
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


def draw_preview(canvas, key, y, theme):
    groups = (
        [(32, 108, "1  2  3   ♫"), (140, 274, "Fri Dec 31  21:56"), (295, 383, "Wi-Fi  82%")]
        if key == "classic"
        else [
            (32, 63, "♫"),
            (68, 99, "◈"),
            (146, 199, "21:56"),
            (204, 263, "◉ · ·"),
            (300, 343, "82%"),
            (348, 383, "ᛒ"),
        ]
    )
    for left, right, text in groups:
        panel(canvas, left, y - 11, right, y + 11, 11 if theme.rounded else 0, fill=theme.background, outline="")
        canvas.create_text((left + right) / 2, y, text=text, fill=theme.accent, font=("Segoe UI", 9))


def menu(home):
    import tkinter as tk

    theme = menu_theme(home)
    window = tk.Tk()
    window.title("YASB · Presets")
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    window.geometry(f"416x284+{(window.winfo_screenwidth() - 416) // 2}+{(window.winfo_screenheight() - 284) // 2}")
    mask = "#010203" if theme.rounded else theme.background
    if theme.rounded:
        window.attributes("-transparentcolor", mask)
    canvas = tk.Canvas(window, bg=mask, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    current = pr.active_bar(home)
    keys = list(PRESETS)
    selected = keys.index(current)

    def draw(index):
        nonlocal selected
        selected = index % len(keys)
        canvas.delete("all")
        panel(canvas, 1, 1, 415, 283, 15 if theme.rounded else 0, fill=theme.background, outline=theme.border, width=2)
        canvas.create_text(22, 28, anchor="w", text="Status Bar", fill=theme.text, font=("Segoe UI", 15, "bold"))
        for i, key in enumerate(keys):
            y = 56 + i * 90
            color = theme.accent if selected == i else theme.border
            panel(canvas, 18, y, 398, y + 80, 10 if theme.rounded else 0, fill=theme.surface, outline=color, width=2)
            canvas.create_text(
                32, y + 20, anchor="w", text=PRESETS[key], fill=theme.text, font=("Segoe UI", 11, "bold")
            )
            if key == current:
                canvas.create_text(380, y + 20, anchor="e", text="ACTIVE", fill=theme.accent, font=("Segoe UI", 9))
            draw_preview(canvas, key, y + 54, theme)
        canvas.create_text(
            208, 258, text="↑ ↓  Navigate       Enter  Apply       Esc  Close", fill=theme.hint, font=("Segoe UI", 10)
        )

    choice = None

    def apply(event):
        nonlocal choice
        choice = keys[selected]
        window.destroy()

    def click(event):
        for i in range(len(keys)):
            if 18 <= event.x <= 398 and 0 <= event.y - 56 - i * 90 <= 80:
                draw(i)
                apply(event)
                break

    draw(selected)
    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Up>", lambda _: draw(selected - 1))
    window.bind("<Down>", lambda _: draw(selected + 1))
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
