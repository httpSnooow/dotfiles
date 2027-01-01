import json
import re
import tomllib
from pathlib import Path

import palette_lib as pl
from palette_targets.spec_apps import STARSHIP_DEFAULT_CHARACTER, STARSHIP_DEFAULT_FORMAT, STARSHIP_REL

STATE = Path(".config/colors/starprompt.local")
PRESETS = {
    "classic": "Nebula Classic",
    "pure": "Pure",
    "powerline": "Pastel Powerline",
    "tokyo": "Tokyo Night",
    "rainbow": "Rainbow",
    "islands": "Rounded Islands",
    "jetpack": "Jetpack",
    "minimal": "Minimal",
    "breeze": "Breeze",
}


def preference(home):
    path = home / STATE
    name = path.read_text(encoding="utf-8").strip() if path.is_file() else None
    return name if name in PRESETS else None


def ink(background):
    return max(("#000000", "#ffffff"), key=lambda color: pl.contrast_ratio(color, background))


LAYOUTS = {
    "powerline": ("iris", "foam", "rose", "gold"),
    "rainbow": ("love", "gold", "pine", "foam"),
    "tokyo": ("rose", "overlay", "surface", "overlay"),
    "islands": ("iris", "foam", "rose", "subtle"),
}
ACCENTS = {"pure": "iris", "rainbow": "gold", "islands": "rose", "tokyo": "rose", "classic": "rose"}


def segments(name, colors):
    user, folder, branch, duration = LAYOUTS[name]

    def block(token, value):
        body = f"[ {value} ](bold fg:{ink(colors[token])} bg:{token})"
        if name == "islands":
            return f"[]({token}){body}[]({token}) "
        if name == "tokyo":
            return body
        return body + f"[]({token})"

    first = block(user, "" if name == "tokyo" else "gui")
    if name == "tokyo":
        first = f"[]({user})" + first
    elif name != "islands":
        first = first.replace(f"[]({user})", f"[](fg:{user} bg:{folder})")
    modules = {
        "directory": block(folder, "$path"),
        "git_branch": block(branch, "$symbol$branch"),
        "cmd_duration": block(duration, "$duration"),
        "prefix": first,
    }
    if name == "tokyo":
        modules["time"] = block(duration, "$time") + f"[]({duration})"
    return modules


def render(home, rel, text, choice=None):
    if rel != STARSHIP_REL:
        return text
    name = choice or preference(home)
    if not name:
        return text
    if name not in PRESETS:
        raise ValueError("Invalid Starship preset")
    text = re.sub(r'(?ms)^format = """.*?"""', lambda _: STARSHIP_DEFAULT_FORMAT, text, count=1)
    text = re.sub(
        r"(?m)^\[character\]\nsuccess_symbol = [^\n]+\nerror_symbol = [^\n]+\nvimcmd_symbol = [^\n]+",
        lambda _: STARSHIP_DEFAULT_CHARACTER,
        text,
        count=1,
    )
    if name == "classic":
        return text
    doc = tomllib.loads(text)
    colors = doc["palettes"][doc["palette"]]
    formats = {
        "pure": "$directory$git_branch$git_status$cmd_duration\n",
        "jetpack": "[ ](gold)$directory$git_branch$git_status$cmd_duration\n",
        "minimal": "$directory",
        "breeze": "$directory\n",
    }
    modules = {"git_branch": " [$symbol$branch](iris)", "cmd_duration": " [$duration](subtle)"}
    if name in formats:
        layout = formats[name]
    else:
        modules = segments(name, colors)
        layout = modules.pop("prefix") + "$directory$git_branch$git_status"
        if name == "tokyo":
            text += '\n[time]\ndisabled = false\ntime_format = "%H:%M"\nformat = ""\n'
            layout += "$time\n"
        else:
            layout += "$cmd_duration\n"
        if name == "rainbow":
            layout += "[╰─](gold)"
    for module, value in modules.items():
        pattern = rf"(?ms)(^\[{module}\]\n[^\[]*?^format = )[^\n]+"
        text = re.sub(pattern, lambda m: m[1] + json.dumps(value, ensure_ascii=False), text, count=1)
    layout = json.dumps(layout + "$character", ensure_ascii=False)
    text = re.sub(r'(?ms)^format = """.*?"""', lambda _: "format = " + layout, text, count=1)
    glyph = "λ" if name == "islands" else "❯"
    accent = ACCENTS.get(name, "foam")
    pad = " " if name == "minimal" else ""
    return text.replace(" [λ](bold rose)", f"{pad}[{glyph}](bold {accent})").replace(
        " [λ](bold love)", f"{pad}[{glyph}](bold love)"
    )
