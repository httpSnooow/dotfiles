#!/usr/bin/env python3
"""Flow Launcher plugin: Live Keybind Cheatsheet (stdlib only, zero dependencies).

Parses live dotfiles on disk so the cheatsheet never drifts out of date:
  - ~/.glzr/glazewm/config.yaml        (keybindings & binding_modes)
  - %APPDATA%/kanata/kanata.kbd        (remaps & layers)
  - ~/scoop/persist/flow-launcher/UserData/Settings/Settings.json (hotkeys & plugin keywords)
  - ~/scoop/persist/mpv/portable_config/input.conf
  - ~/scoop/persist/sioyek/keys_user.config
  - Plus curated hotkeys for CopyQ, Flameshot, PowerToys, QuickLook & WezTerm/Neovim.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HOME = Path.home()
APPDATA = Path(os.environ.get("APPDATA", str(HOME / "AppData" / "Roaming")))
ICO_PATH = "icon.png"


def _humanize_glaze_cmd(cmd: str) -> str:
    c = cmd.strip().strip('"').strip("'")
    if "glazewm-smart-focus-send.exe" in c:
        return f"Focus window {c.split()[-1]}"
    if "glazewm-window-animations-send.exe" in c:
        arg = c.split()[-1].lower()
        if arg.startswith("ws") and len(arg) == 3 and arg[2].isdigit():
            return f"Switch to workspace {arg[2]} (slidefade)"
        if arg in ("next", "prev", "recent"):
            return f"Switch to {arg} workspace (slidefade)"
        return f"Move window {arg} (animated)"
    if "glazewm-power-menu.exe" in c:
        return "Open power menu (wlogout)"
    if "glazewm-palette-switcher.exe" in c:
        if c.endswith(" --settings"):
            return "Open Settings Center"
        if c.endswith(" --bar"):
            return "Open Status Bar styles (YASB)"
        return "Open palette switcher (theme picker + Ctrl+B square/rounded borders)"
    if "glazewm-workspace-overview-send.exe" in c or "glazewm-workspace-overview.exe" in c:
        return "Open Workspace Overview (fullscreen hyprexpo 5x2 grid + Tab fuzzy window jumper)"
    if "glazewm-control-center.exe" in c:
        return "Open Flow Control Center (Bento toggles, Volume/DDC-CI/Night Light sliders & Now Playing)"
    if "glazewm-flow.exe" in c:
        parts = c.split()
        if "focus-or-spawn" in parts:
            idx = parts.index("focus-or-spawn")
            app = parts[idx + 1] if idx + 1 < len(parts) else "app"
            return f"Run-or-Raise {app} (focus, cycle or launch)"
        if "deep-work" in parts:
            return "Toggle Deep Work Focus Mode (DND + stash chat/distractions)"
        if "capture" in parts:
            return "Quick Capture modal (append timestamped note + context to scratchpad.md)"
        if "scene" in parts:
            return "Launch declarative GlazeWM project scene"
        return "GlazeWM Flow action"
    if "glazewm-scratchpad-send.exe" in c or "glazewm-scratchpad.exe" in c:
        action = c.split()[-1].lower()
        if action == "toggle":
            return "Scratchpad toggle"
        if action == "stash":
            return "Scratchpad stash focused window"
        return f"Named scratchpad toggle (special:{action})"
    if "glazewm-wezterm-launcher.exe" in c or "wezterm-gui.exe" in c:
        return "Launch WezTerm (tiling)"
    if "flameshot" in c:
        return f"Screenshot ({c.split('flameshot', 1)[1].strip()})"
    return c


def parse_glazewm(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    entries: list[dict[str, str]] = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    in_keybindings = False
    in_modes = False
    current_mode = ""
    pending_comment = ""
    pending_cmds: list[str] = []

    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue
        if not raw.startswith(" ") and stripped.endswith(":"):
            in_keybindings = stripped == "keybindings:"
            in_modes = stripped == "binding_modes:"
            current_mode = ""
            pending_comment = ""
            pending_cmds = []
            continue
        if in_modes:
            m_name = re.match(r'^-\s*name:\s*["\']?([^"\']+)["\']?', stripped)
            if m_name:
                current_mode = m_name.group(1)
        if not (in_keybindings or in_modes):
            continue
        if stripped.startswith("#"):
            c = stripped.lstrip("#").strip()
            if not c.lower().startswith("anterior:") and not c.lower().startswith("bound to"):
                pending_comment = c
            continue
        m_cmd = re.match(r'^-\s*commands:\s*\[(.+)\]', stripped)
        if m_cmd:
            pending_cmds = [x.strip().strip('"').strip("'") for x in m_cmd.group(1).split(",")]
            continue
        m_bind = re.match(r'^bindings:\s*\[(.+)\]', stripped)
        if m_bind and pending_cmds:
            binds = [x.strip().strip('"').strip("'") for x in m_bind.group(1).split(",")]
            keys = " / ".join(binds)
            cmd_desc = " -> ".join(_humanize_glaze_cmd(c) for c in pending_cmds)
            if current_mode:
                source = f"GlazeWM ({current_mode} mode)"
            else:
                source = "GlazeWM"
            title = f"{keys}  —  {cmd_desc}"
            sub = f"[{source}] {pending_comment}" if pending_comment else f"[{source}]"
            entries.append({"keys": keys, "title": title, "sub": sub, "source": source})
            pending_cmds = []
    return entries


def parse_kanata(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    entries: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if s.startswith(";;") and "->" in s:
            body = s.lstrip(";").strip()
            left, _, right = body.partition("->")
            keys = left.strip()
            desc = right.strip()
            entries.append({
                "keys": keys,
                "title": f"{keys}  —  {desc}",
                "sub": "[Kanata] Low-level keyboard remap",
                "source": "Kanata",
            })
    return entries


def parse_flow_launcher(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries: list[dict[str, str]] = []
    hotkey = cfg.get("Hotkey")
    if hotkey:
        entries.append({
            "keys": hotkey,
            "title": f"{hotkey}  —  Open Flow Launcher palette",
            "sub": "[Flow Launcher] Global launcher (Ctrl+J/K navigate, F1 preview, Ctrl+O actions)",
            "source": "Flow Launcher",
        })
    plugins = cfg.get("PluginSettings", {}).get("Plugins", {})
    for p in plugins.values():
        if p.get("Disabled"):
            continue
        kws = [k for k in p.get("ActionKeywords", []) if k and k != "*"]
        if not kws:
            continue
        name = p.get("Name", "Plugin")
        kw_str = " / ".join(kws)
        entries.append({
            "keys": kw_str,
            "title": f"{kw_str} <query>  —  {name}",
            "sub": "[Flow Launcher] Plugin keyword",
            "source": "Flow Launcher",
        })
    return entries


def parse_mpv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    entries: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 1)
        if len(parts) == 2:
            keys, cmd = parts
            entries.append({
                "keys": keys,
                "title": f"{keys}  —  {cmd}",
                "sub": "[mpv] Borderless media player",
                "source": "mpv",
            })
    return entries


def parse_sioyek(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    entries: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 1)
        if len(parts) == 2:
            cmd, keys = parts
            entries.append({
                "keys": keys,
                "title": f"{keys}  —  {cmd.replace('_', ' ')}",
                "sub": "[Sioyek] Vim/Zathura PDF viewer",
                "source": "Sioyek",
            })
    return entries


CURATED_ENTRIES: list[dict[str, str]] = [
    {"keys": "Alt + N", "title": "Alt + N  —  Open Notification Center drawer (YASB swaync)", "sub": "[YASB] Grouped notifications, dismiss, clear & DND", "source": "YASB"},
    {"keys": "Alt + Shift + N", "title": "Alt + Shift + N  —  Toggle Do Not Disturb (Focus Assist + OSD)", "sub": "[OSD] Instant Focus Assist PriorityOnly toggle", "source": "OSD"},
    {"keys": "Alt + Shift + I", "title": "Alt + Shift + I  —  Toggle Caffeine (inhibit idle-daemon screen dim)", "sub": "[YASB / Idle] Shows CAFF badge on YASB bar while active (or `caffeine` in pwsh)", "source": "YASB"},
    {"keys": "Alt + Shift + G", "title": "Alt + Shift + G  —  Quick Capture modal -> ~/Documents/scratchpad.md", "sub": "[GlazeFlow] Append timestamp + active window context + note (Enter save, Esc cancel)", "source": "GlazeWM"},
    {"keys": "scene [dev|review|study]", "title": "scene [dev|review|study]  —  Declarative GlazeWM Project Scene launcher", "sub": "[PowerShell / GlazeFlow] Position terminal, IDE, browser & Deep Work in one command", "source": "PowerShell"},
    {"keys": "pomo [25|50|stop|status]", "title": "pomo [25|50|stop|status]  —  Pomodoro focus timer in YASB status bar", "sub": "[PowerShell / YASB] Auto-started with Deep Work (Alt+Shift+X); middle-click YASB pill stops", "source": "PowerShell"},
    {"keys": "circadian [-Install|-Uninstall|-Status]", "title": "circadian [-Install|-Uninstall|-Status]  —  Optional circadian Dark/Light & Night Light scheduler", "sub": "[PowerShell] Opt-in ScheduledTask switching Dark/Light & Night Light by time window", "source": "PowerShell"},
    {"keys": "Ctrl + Alt + M", "title": "Ctrl + Alt + M  —  Toggle Microphone Mute (OSD + YASB)", "sub": "[OSD] Core Audio capture mute toggle", "source": "OSD"},
    {"keys": "Ctrl + Alt + N", "title": "Ctrl + Alt + N  —  Toggle Night Light / hyprsunset (4200K <-> 6500K)", "sub": "[OSD] Hardware GPU gamma temperature toggle", "source": "OSD"},
    {"keys": "Ctrl + Alt + F9 / F10", "title": "Ctrl + Alt + F9 / F10  —  Night Light warmer / cooler (-300K / +300K)", "sub": "[OSD] Fine-tune screen color temperature (2700K..6500K)", "source": "OSD"},
    {"keys": "Alt + Shift + T -> Ctrl + W", "title": "Alt + Shift + T -> Ctrl + W  —  Wallpaper Picker (swww mode)", "sub": "[Palette Switcher] Pick wallpaper, sync Wallpaper Engine + Lock Screen", "source": "Palette Switcher"},
    {"keys": "Alt + Shift + T -> Ctrl + W -> Ctrl + G", "title": "Alt + Shift + T -> Ctrl + W -> Ctrl + G  —  Generate OKLCH palette from wallpaper (Matugen-style)", "sub": "[Palette Switcher] Extract WCAG AA theme from selected wallpaper & apply live", "source": "Palette Switcher"},
    {"keys": "Alt + W -> 1..9 / ~", "title": "Alt + W -> 1..9 / ~  —  Jump directly to workspace 1..9 (even empty) or Scratchpad", "sub": "[Workspace Overview] Fullscreen hyprexpo 5x2 grid (HJKL navigate, drag window to move)", "source": "Workspace Overview"},
    {"keys": "Alt + W -> Tab / a..z", "title": "Alt + W -> Tab / a..z  —  Fuzzy window jumper (subsequence search + live preview)", "sub": "[Workspace Overview] Enter focus, ^M summon, ^1..9 move WS, ^S scratchpad, ^X close", "source": "Workspace Overview"},
    {"keys": "Alt + Shift + V", "title": "Alt + Shift + V  —  Clipboard history (j/k, / search, F8 preview)", "sub": "[CopyQ] Hyprland clipboard manager", "source": "CopyQ"},
    {"keys": "PrintScreen", "title": "PrintScreen  —  Interactive screenshot & annotate (Flameshot GUI)", "sub": "[Flameshot] Region capture, blur, arrows, pin & copy", "source": "Flameshot"},
    {"keys": "Ctrl + PrintScreen", "title": "Ctrl + PrintScreen  —  Capture a screen to clipboard", "sub": "[Flameshot] A monitor selection may appear", "source": "Flameshot"},
    {"keys": "Win + Shift + C", "title": "Win + Shift + C  —  Screen Color Picker (copy #hex)", "sub": "[PowerToys] Hyprpicker equivalent", "source": "PowerToys"},
    {"keys": "Win + Shift + T", "title": "Win + Shift + T  —  Screen Text Extractor (OCR)", "sub": "[PowerToys] Copy text from a selected screen region", "source": "PowerToys"},
    {"keys": "Space", "title": "Space  —  Instant file preview in Explorer", "sub": "[QuickLook] Preview images, PDF, code & media", "source": "QuickLook"},
    {"keys": "Alt + Shift + /", "title": "Alt + Shift + /  —  Open Keybind Cheatsheet", "sub": "[Flow Launcher] Search all keybindings (kb)", "source": "Flow Launcher"},
    {"keys": "Ctrl + Alt + Space", "title": "Ctrl + Alt + Space  —  Espanso snippet search bar (:date, :email, :pr, :->)", "sub": "[Espanso] Global text expansion search", "source": "Espanso"},
    # WezTerm core workflow shortcuts
    {"keys": "Ctrl + Shift + Alt + H / V", "title": "Ctrl + Shift + Alt + H / V  —  Split pane Right / Down", "sub": "[WezTerm] Terminal pane splitting", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + K / J", "title": "Ctrl + Shift + K / J  —  Jump to previous / next prompt (OSC 133)", "sub": "[WezTerm] Shell integration scroll-to-prompt", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Click", "title": "Ctrl + Shift + Click  —  Select whole command output (SemanticZone)", "sub": "[WezTerm] Copy a command's full output", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + X", "title": "Ctrl + Shift + X  —  Copy Mode (Vim-style scrollback select)", "sub": "[WezTerm] v / V select, y yank, Esc exit", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Y", "title": "Ctrl + Shift + Y  —  Char Select (emoji / Nerd Font / Unicode)", "sub": "[WezTerm] Pick a glyph and copy it", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + S", "title": "Ctrl + Shift + S  —  Project Sessionizer (named tab in project)", "sub": "[WezTerm] Fuzzy zoxide project picker", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Alt + S", "title": "Ctrl + Shift + Alt + S  —  Project Sessionizer dev layout (2 panes 65/35)", "sub": "[WezTerm] Named tab + side pane in project", "source": "WezTerm"},
    {"keys": "Ctrl + R", "title": "Ctrl + R  —  Atuin offline shell history (filter by dir/session/exit code)", "sub": "[PowerShell] Enter run, Tab edit, Ctrl+R cycles filters", "source": "PowerShell"},
    {"keys": "Ctrl + Alt + D / fcd", "title": "Ctrl + Alt + D / fcd  —  Fuzzy directory jump (fd + fzf + eza preview)", "sub": "[PowerShell] Jump into subdirectories under current tree (Alt+C reserved by GlazeWM)", "source": "PowerShell"},
    {"keys": "Ctrl + Alt + F / rgi", "title": "Ctrl + Alt + F / rgi  —  Live ripgrep fuzzy search + bat preview", "sub": "[PowerShell] Opens exact matched line in Neovim (or -Code for VS Code)", "source": "PowerShell"},
    {"keys": "gw [-Add|-Remove|-Dev]", "title": "gw [-Add|-Remove|-Dev]  —  Fuzzy Git Worktree Manager", "sub": "[PowerShell] Create, switch or prune parallel worktrees (great for AI agents)", "source": "PowerShell"},
    {"keys": "fgb / fgl / fgs", "title": "fgb / fgl / fgs  —  fzf-git branches, commits (Delta) & stashes", "sub": "[PowerShell] Switch branch, browse commits & copy hash, or apply/pop stashes", "source": "PowerShell"},
    {"keys": "p / pdev / pn", "title": "p / pdev / pn  —  Project sessionizer (cd / tab+split / new window)", "sub": "[PowerShell] fzf over zoxide with eza preview", "source": "PowerShell"},
    {"keys": "Ctrl + Alt + H / J / K / L", "title": "Ctrl + Alt + H / J / K / L  —  Focus pane Left / Down / Up / Right", "sub": "[WezTerm] Pane navigation with focus trail", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + U / I / O / P", "title": "Ctrl + Shift + U / I / O / P  —  Resize pane Left / Down / Up / Right", "sub": "[WezTerm] Adjust pane size", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Z", "title": "Ctrl + Shift + Z  —  Toggle Pane Zoom", "sub": "[WezTerm] Focus single pane temporarily", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Space", "title": "Ctrl + Shift + Space  —  Quick Select (Git hash, UUID, path, URL)", "sub": "[WezTerm] Copy matches without mouse", "source": "WezTerm"},
    {"keys": "Ctrl + 9", "title": "Ctrl + 9  —  Pane Select overlay", "sub": "[WezTerm] Jump directly to any pane by label", "source": "WezTerm"},
    {"keys": "Ctrl + Shift + Alt + E", "title": "Ctrl + Shift + Alt + E  —  Toggle Acrylic frosted backdrop", "sub": "[WezTerm] Switch transparent <-> frosted glass", "source": "WezTerm"},
    {"keys": "Ctrl + Alt + O", "title": "Ctrl + Alt + O  —  Toggle opacity (1.0 <-> 0.75)", "sub": "[WezTerm] Instant high-contrast reading mode", "source": "WezTerm"},
    # Mousemaster (Meh = Right Shift via Kanata)
    {"keys": "Meh + F", "title": "Meh + F  —  Hint Grid click (2-letter target)", "sub": "[mousemaster] Keyboard-first screen click (RShift = Meh)", "source": "mousemaster"},
    {"keys": "Meh + Space", "title": "Meh + Space  —  UI Hints (click buttons in active window)", "sub": "[mousemaster] Vimium-style UI element click", "source": "mousemaster"},
    {"keys": "Meh + M", "title": "Meh + M  —  Normal Mode (HJKL move, m/,/. click, r/e scroll, F1 help)", "sub": "[mousemaster] Continuous cursor & wheel control", "source": "mousemaster"},
    {"keys": "Meh + G", "title": "Meh + G  —  Bisection Grid (u/i/j/k quadrants)", "sub": "[mousemaster] Recursive screen bisection", "source": "mousemaster"},
    {"keys": "Meh + S", "title": "Meh + S  —  Screen Selection (jump Monitor 1 <-> Monitor 2)", "sub": "[mousemaster] Multi-monitor cursor jump", "source": "mousemaster"},
    {"keys": "Meh + ;", "title": "Meh + ;  —  Position History (cursor bookmarks)", "sub": "[mousemaster] Recall saved cursor coordinates", "source": "mousemaster"},
]


def collect_entries() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    entries.extend(CURATED_ENTRIES)
    entries.extend(parse_glazewm(HOME / ".glzr" / "glazewm" / "config.yaml"))
    entries.extend(parse_kanata(APPDATA / "kanata" / "kanata.kbd"))
    entries.extend(parse_flow_launcher(HOME / "scoop" / "persist" / "flow-launcher" / "UserData" / "Settings" / "Settings.json"))
    entries.extend(parse_mpv(HOME / "scoop" / "persist" / "mpv" / "portable_config" / "input.conf"))
    entries.extend(parse_sioyek(HOME / "scoop" / "persist" / "sioyek" / "keys_user.config"))
    return entries


def score_entry(entry: dict[str, str], terms: list[str]) -> int:
    if not terms:
        return 100
    haystack = f"{entry['keys']} {entry['title']} {entry['sub']} {entry['source']}".lower()
    score = 0
    for term in terms:
        if term not in haystack:
            return 0
        if term in entry["source"].lower():
            score += 40
        if term in entry["keys"].lower():
            score += 35
        if term in entry["title"].lower():
            score += 25
        else:
            score += 10
    return score


def query(raw_query: str) -> list[dict[str, Any]]:
    terms = [t for t in raw_query.lower().split() if t]
    scored: list[tuple[int, dict[str, str]]] = []
    for entry in collect_entries():
        s = score_entry(entry, terms)
        if s > 0:
            if terms and all(
                term in f"{entry['keys']} {entry['title']} {entry['source']}".lower()
                for term in terms
            ):
                s += 20
            scored.append((s, entry))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["source"], pair[1]["keys"]))
    results = []
    for s, e in scored[:30]:
        results.append({
            "Title": e["title"],
            "SubTitle": e["sub"],
            "IcoPath": ICO_PATH,
            "Score": s,
            "JsonRPCAction": {
                "method": "copy_shortcut",
                "parameters": [e["keys"]],
                "dontHideAfterAction": False,
            },
        })
    if not results:
        results.append({
            "Title": f"No keybinding matching '{raw_query}'",
            "SubTitle": "Try: glazewm, wezterm, mousemaster, kanata, copyq, flameshot, mpv, sioyek, scratchpad, resize",
            "IcoPath": ICO_PATH,
        })
    return results


def copy_shortcut(text: str) -> None:
    try:
        subprocess.run(["clip"], input=text.encode("utf-16-le"), check=False)
    except OSError:
        pass


def main() -> None:
    if len(sys.argv) < 2:
        print(json.dumps({"result": query("")}))
        return
    req = json.loads(sys.argv[1])
    method = req.get("method", "query")
    params = req.get("parameters", [])
    if method == "query":
        q = str(params[0]) if params else ""
        print(json.dumps({"result": query(q)}))
    elif method == "copy_shortcut":
        if params:
            copy_shortcut(str(params[0]))
        print(json.dumps({"result": []}))
    else:
        print(json.dumps({"result": []}))


if __name__ == "__main__":
    main()
