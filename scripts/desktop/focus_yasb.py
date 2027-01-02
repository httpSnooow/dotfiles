import argparse
import json
import sys
from pathlib import Path

SLOT = '        - "focus_window"\n'
WIDGET = """  focus_window:
    type: "yasb.active_window.ActiveWindowWidget"
    options:
      label: "{win[app_name]:.20}"
      label_alt: "{win[title]}"
      label_icon: true
      label_icon_size: 16
      monitor_exclusive: true
      max_length: 24
      max_length_ellipsis: "…"
      callbacks:
        on_left: "toggle_label"

"""


def enabled(home: Path) -> bool:
    path = home / ".config/focus.local.json"
    try:
        if path.stat().st_size > 4096:
            return False
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(settings, dict) and settings.get("Yasb") is True


def render(text: str, show: bool) -> str:
    base = text.replace(SLOT, "").replace(WIDGET, "")
    if "focus_window" in base:
        raise ValueError("Custom focus widget found")
    if not show:
        return base
    left, widgets = "    widgets:\n      left:\n", "\nwidgets:\n"
    if base.count(left) != 1 or base.count(widgets) != 1:
        raise ValueError("Unknown YASB layout")
    return base.replace(left, left + SLOT).replace(widgets, widgets + WIDGET)


def apply(home: Path, show: bool) -> None:
    config = home / ".config/yasb/config.yaml"
    if not show and not config.exists():
        return
    original = config.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in original else "\n"
    result = render(original.replace("\r\n", "\n"), show).replace("\n", eol)
    if result != original:
        config.write_bytes(result.encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["on", "off", "restore"])
    try:
        mode = parser.parse_args().mode
        home = Path.home()
        apply(home, enabled(home) if mode == "restore" else mode == "on")
    except (OSError, ValueError):
        sys.exit("Não foi possível atualizar o indicador de foco da YASB.")
