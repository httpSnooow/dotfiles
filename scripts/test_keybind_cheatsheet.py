"""Unit tests for Flow Launcher KeybindCheatsheet plugin."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_MAIN = REPO_ROOT / "extras" / "flow-launcher" / "Plugins" / "KeybindCheatsheet" / "main.py"

spec = importlib.util.spec_from_file_location("keybind_cheatsheet_main", PLUGIN_MAIN)
assert spec is not None and spec.loader is not None
kb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kb)


def test_humanize_glaze_cmd_supports_current_helpers():
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/scratchpad/glazewm-scratchpad-send.exe toggle"
        )
        == "Scratchpad toggle"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/scratchpad/glazewm-scratchpad-send.exe stash"
        )
        == "Scratchpad stash focused window"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec C:/Users/x/AppData/Local/Programs/WezTerm/wezterm-gui.exe start --always-new-process"
        )
        == "Launch WezTerm (tiling)"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/smart-focus/glazewm-smart-focus-send.exe left"
        )
        == "Focus window left"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/workspace-overview/glazewm-workspace-overview-send.exe toggle"
        )
        == "Open Workspace Overview (fullscreen hyprexpo 5x2 grid + Tab fuzzy window jumper)"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/flow/glazewm-flow.exe focus-or-spawn zen"
        )
        == "Run-or-Raise zen (focus, cycle or launch)"
    )
    assert (
        kb._humanize_glaze_cmd(
            "shell-exec --hide-window C:/Users/x/.glzr/flow/glazewm-flow.exe deep-work"
        )
        == "Toggle Deep Work Focus Mode (DND + stash chat/distractions)"
    )


def test_query_ranks_strong_matches_first_without_dropping_subtitle_matches(monkeypatch):
    sample_entries = [
        {
            "keys": "Alt + Shift + V",
            "title": "Alt + Shift + V  —  Clipboard history",
            "sub": "[CopyQ] Hyprland clipboard manager",
            "source": "CopyQ",
        },
        {
            "keys": "Win + Shift + T",
            "title": "Win + Shift + T  —  Screen Text Extractor (OCR)",
            "sub": "[PowerToys] Copy text from a selected screen region",
            "source": "PowerToys",
        },
        {
            "keys": "Ctrl + PrintScreen",
            "title": "Ctrl + PrintScreen  —  Capture a screen to clipboard",
            "sub": "[Flameshot] A monitor selection may appear",
            "source": "Flameshot",
        },
        {
            "keys": "Meh + S",
            "title": "Meh + S  —  Screen Selection (jump Monitor 1 <-> Monitor 2)",
            "sub": "[mousemaster] Multi-monitor cursor jump",
            "source": "mousemaster",
        },
    ]
    monkeypatch.setattr(kb, "collect_entries", lambda: sample_entries)

    copy_results = kb.query("copy")
    copy_titles = [r["Title"] for r in copy_results]
    assert copy_titles[0].startswith("Alt + Shift + V")
    assert any("Screen Text Extractor (OCR)" in t for t in copy_titles)

    monitor_results = kb.query("monitor")
    monitor_titles = [r["Title"] for r in monitor_results]
    assert monitor_titles[0].startswith("Meh + S")
    assert any("Ctrl + PrintScreen" in t for t in monitor_titles)


def test_parse_kanata_reads_rctrl_meh_comment():
    kanata_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "kanata" / "kanata.kbd"
    entries = kb.parse_kanata(kanata_path)
    assert any("RCtrl + LAlt + LShift" in e["title"] for e in entries)
    assert any("Layer Nav" in e["title"] for e in entries)
