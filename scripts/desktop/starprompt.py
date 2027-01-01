import argparse
import ctypes
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_lib as pl
import palette_runtime as pr
from desktop.yasb_bar import menu_theme, panel
from palette.prompt_styles import ACCENTS, LAYOUTS, PRESETS, STARSHIP_REL, STATE, ink, preference

ROOT = Path(__file__).resolve().parents[2]


def active(home):
    if selected := preference(home):
        return selected
    path, _ = pr.resolve_active_preset_path(ROOT, home)
    palette = pl.load_palette(path, variant=pr.load_local_variant(home))
    return "minimal" if palette.get("visual", {}).get("prompt_style") == "minimal" else "classic"


def switch(command, home):
    keys = list(PRESETS)
    if command == "next":
        command = keys[(keys.index(active(home)) + 1) % len(keys)]
    if command == "restore":
        command = preference(home)
        if not command:
            return
    if command not in PRESETS:
        raise ValueError("Invalid preset")
    text, _, _ = pr.render_active_palette_source(ROOT, STARSHIP_REL, home, prompt=command)
    tomllib.loads(text)
    config = home / ".config/starship.toml"
    state = home / STATE
    state.parent.mkdir(parents=True, exist_ok=True)
    previous = config.read_bytes() if config.exists() else None
    data = text.encode()
    if previous != data:
        config.write_bytes(data)
    try:
        if preference(home) != command:
            state.write_text(command + "\n", encoding="utf-8")
    except OSError:
        if previous is None:
            config.unlink(missing_ok=True)
        else:
            config.write_bytes(previous)
        raise


def preview(canvas, key, x, y, colors, rounded):
    start = x
    font = ("JetBrainsMono Nerd Font", -15, "bold")

    def write(value, token, block=False):
        nonlocal x
        color = colors[token]
        item = canvas.create_text(x, y, anchor="w", text=value, fill=ink(color) if block else color, font=font)
        right = canvas.bbox(item)[2]
        if block:
            radius = 10 if rounded and key == "islands" else 0
            bg = panel(canvas, x, y - 11, right, y + 11, radius, fill=color, outline="")
            canvas.tag_lower(bg, item)
        x = right + (5 if key == "islands" else 0)

    if key == "classic":
        write("┌[gui]", "iris")
        write(" on  main", "rose")
        x, y = start, y + 23
        write("└[~/dotfiles] ", "foam")
    elif key in ("breeze", "minimal", "pure", "jetpack"):
        if key == "jetpack":
            write(" ", "gold")
        write("~" if key == "breeze" else "~/dotfiles ", "foam")
        if key in ("pure", "jetpack"):
            write(" main", "iris")
        if key != "minimal":
            x, y = start, y + 23
    else:
        values = ("  ", " ~/dev ", " main ", " 14:32 ") if key == "tokyo" else (" gui ", " ~/dev ", "  main ")
        for value, token in zip(
            values,
            LAYOUTS[key][: len(values)],
            strict=True,
        ):
            write(value, token, True)
            if key in ("rainbow", "powerline"):
                write("", token)
        x, y = start, y + 26
    write(
        {"classic": "λ", "islands": "λ", "rainbow": "╰─❯"}.get(key, "❯"),
        ACCENTS.get(key, "foam"),
    )
    write(" █", "text")


def menu(home):
    import tkinter as tk

    theme = menu_theme(home)
    doc = tomllib.loads(pr.render_active_palette_source(ROOT, STARSHIP_REL, home)[0])
    colors = doc["palettes"][doc["palette"]]
    window = tk.Tk()
    window.title("Starship · Presets")
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    columns = 3 if sw >= 864 else 2
    width, height = columns * 272 + 24, ((len(PRESETS) + columns - 1) // columns) * 112 + 104
    window.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2}")
    mask = "#010203" if theme.rounded else theme.background
    if theme.rounded:
        window.attributes("-transparentcolor", mask)
    canvas = tk.Canvas(window, bg=mask, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    keys = list(PRESETS)
    current = active(home)
    selected = keys.index(current)
    choice = None

    def choose(index):
        nonlocal choice
        choice = keys[index]
        window.destroy()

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
            16 if theme.rounded else 0,
            fill=theme.background,
            outline=theme.border,
            width=2,
        )
        canvas.create_text(24, 28, anchor="w", text="Starship", fill=theme.text, font=("Segoe UI", -21, "bold"))
        for i, key in enumerate(keys):
            x, y = 16 + i % columns * 272, 56 + i // columns * 112
            color = theme.accent if i == selected else theme.border
            panel(
                canvas, x, y, x + 264, y + 104, 10 if theme.rounded else 0, fill=theme.surface, outline=color, width=2
            )
            canvas.create_text(
                x + 16, y + 20, anchor="w", text=PRESETS[key], fill=theme.text, font=("Segoe UI", -15, "bold")
            )
            if key == current:
                canvas.create_text(x + 248, y + 20, anchor="e", text="ATUAL", fill=theme.accent, font=("Segoe UI", -12))
            preview(canvas, key, x + 16, y + 52, colors, theme.rounded)
        canvas.create_text(
            width // 2,
            height - 24,
            text="← ↑ ↓ →   Navegar       Enter   Aplicar       Esc   Fechar",
            fill=theme.hint,
            font=("Segoe UI", -14),
        )

    def click(event):
        col, dx = divmod(event.x - 16, 272)
        row, dy = divmod(event.y - 56, 112)
        index = row * columns + col
        if 0 <= col < columns and 0 <= index < len(keys) and dx < 264 and dy < 104:
            choose(index)

    def focus():
        user32 = ctypes.windll.user32
        user32.SetForegroundWindow(user32.GetParent(window.winfo_id()))
        window.focus_force()

    for key, step in (("Left", -1), ("Right", 1), ("Up", -columns), ("Down", columns)):
        window.bind(f"<{key}>", lambda _, delta=step: draw(selected + delta))
    window.bind("<Escape>", lambda _: window.destroy())
    window.bind("<Return>", lambda _: choose(selected))
    canvas.bind("<Button-1>", click)
    draw(selected)
    window.after(220, focus)
    window.mainloop()
    if choice:
        switch(choice, home)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?", default="menu", choices=[*PRESETS, "next", "menu", "list", "restore"])
    command = parser.parse_args(sys.argv[1:] if sys.argv[1:] != [""] else []).command
    home = Path.home()
    if command == "menu":
        menu(home)
    elif command == "list":
        current = active(home)
        for key, label in PRESETS.items():
            print("*" if key == current else " ", key, "-", label)
    else:
        switch(command, home)


if __name__ == "__main__":
    main()
