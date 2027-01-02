#!/usr/bin/env python3
"""Out-of-git runtime corner overlay (rounded <-> square) for the Windows 11 dotfiles setup.

The git repository always stays clean on the ``rounded`` baseline. Active corner
preference lives outside git in ``~/.config/colors/corners.local.json`` (matching
``wallpapers.local.json``), and ``--apply`` patches runtime files in ``$HOME``,
Scoop persist, and a runtime Windhawk JSON cache without dirtying ``git status``.

    python scripts/sync_corners.py --status                      # print active style (rounded|square)
    python scripts/sync_corners.py --set square --apply          # write local state + apply runtime + hot-reload
    python scripts/sync_corners.py --set rounded --apply         # restore rounded runtime + hot-reload
    python scripts/sync_corners.py --toggle --apply              # flip rounded <-> square at runtime
    python scripts/sync_corners.py --apply --files-only          # re-apply active style to runtime files (no reloads)
    python scripts/sync_corners.py --check                       # verify repo baseline files are clean rounded
    python scripts/sync_corners.py --diff                        # preview diff without writing
    python scripts/sync_corners.py --filter-non-corner-drift ... # print only genuine non-corner drift paths
"""

from __future__ import annotations

import argparse
import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCAL_STATE_REL = Path(".config") / "colors" / "corners.local.json"
VALID_STYLES = ("rounded", "square")

CREATE_NO_WINDOW = 0x08000000
SW_SHOWMINNOACTIVE = 7


class CornerSyncError(ValueError):
    """Raised when a corner target cannot be parsed or patched cleanly."""


@dataclass(frozen=True)
class CornerTarget:
    rel: str
    render: Callable[[str, str], str]
    phase: int = 2  # 1 = instant desktop chrome (GlazeWM/tacky/YASB/winanim), 2 = secondary apps


# ---------------------------------------------------------------------------
# Text IO preserving BOM and line endings
# ---------------------------------------------------------------------------

def read_text_preserve(path: Path) -> tuple[str, str, bool]:
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        raw = raw[3:]
    text = raw.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), eol, bom


def write_text_preserve(path: Path, text: str, eol: str, bom: bool) -> None:
    data = text.replace("\n", eol).encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


# ---------------------------------------------------------------------------
# Local out-of-git state (~/.config/colors/corners.local.json)
# ---------------------------------------------------------------------------

def local_state_path(home_dir: Path | None = None) -> Path:
    return (home_dir or Path.home()) / LOCAL_STATE_REL


def windhawk_runtime_path(home_dir: Path | None = None) -> Path:
    if home_dir is None:
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    else:
        local_app = home_dir / "AppData" / "Local"
    return local_app / "chezmoi-theme-sync" / "windhawk-theme.runtime.json"


def load_corner_style(home_dir: Path | None = None) -> str:
    state_path = local_state_path(home_dir)
    if not state_path.is_file():
        return "rounded"
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CornerSyncError(f"invalid {state_path}: {exc}") from exc
    style = str(data.get("style", "rounded")).strip().lower()
    if style not in VALID_STYLES:
        raise CornerSyncError(f"invalid corner style {style!r} in {state_path} (expected {VALID_STYLES})")
    return style


def write_corner_style(style: str, home_dir: Path | None = None) -> Path:
    if style not in VALID_STYLES:
        raise CornerSyncError(f"invalid corner style {style!r}")
    state_path = local_state_path(home_dir)
    eol, bom = "\n", False
    if state_path.is_file():
        _, eol, bom = read_text_preserve(state_path)
    payload = json.dumps({"style": style}, indent=2) + "\n"
    write_text_preserve(state_path, payload, eol, bom)
    return state_path


# ---------------------------------------------------------------------------
# Target patch helpers (100% lossless roundtrip)
# ---------------------------------------------------------------------------

def _sub_exact(pattern: str, repl: str, text: str, expected: int, label: str, flags: int = 0) -> str:
    new_text, count = re.subn(pattern, repl, text, flags=flags)
    if count != expected:
        raise CornerSyncError(f"{label}: expected {expected} match(es), found {count}")
    return new_text


def _sub_css_block_radius(text: str, selector_re: str, new_val: str, label: str) -> str:
    # Allow Qt/CopyQ `${var}` tokens inside CSS blocks without terminating the block scan early
    pat = re.compile(
        rf"({selector_re}\s*\{{(?:[^}}]|\$\{{[^}}]*\}})*?\bborder-radius\s*:\s*)([^;\n]+)(;)",
        re.S,
    )
    new_text, count = pat.subn(rf"\g<1>{new_val}\g<3>", text, count=1)
    if count != 1:
        raise CornerSyncError(f"{label}: selector {selector_re!r} border-radius not found")
    return new_text


def render_glazewm(text: str, style: str) -> str:
    return _sub_exact(
        r"(corner_style:\s*\n\s*enabled:\s*true\s*\n\s*style:\s*\")(?:rounded|square)(\")",
        rf"\g<1>{style}\g<2>",
        text,
        expected=2,
        label="glazewm corner_style",
    )


def render_tacky_borders(text: str, style: str) -> str:
    global_val = "Square" if style == "square" else "Auto"
    rule_val = "Square" if style == "square" else "Round"
    text = _sub_exact(
        r"(?m)^(  border_radius:\s*)(?:Auto|Round|SmallRound|Square)$",
        rf"\g<1>{global_val}",
        text,
        expected=1,
        label="tacky-borders global.border_radius",
    )
    text = _sub_exact(
        r"(?m)^(    border_radius:\s*)(?:Auto|Round|SmallRound|Square)$",
        rf"\g<1>{rule_val}",
        text,
        expected=2,
        label="tacky-borders window_rules.border_radius",
    )
    return text


YASB_RADIUS_RULES: tuple[tuple[str, str], ...] = (
    (r"\.widget \.widget-container", "10px"),
    (r"\.glazewm-workspaces \.ws-btn", "10px"),
    (r"\.tooltip", "8px"),
    (r"\.calendar,\s*\.weather-card", "10px"),
    (r"\.calendar \.calendar-table::item:selected", "8px"),
    (r"\.glazewm-tiling-direction \.btn", "10px"),
    (r"\.systray \.button", "6px"),
    (r"\.audio-menu,\s*\.microphone-menu,\s*\.media-menu,\s*\.wifi-menu,\s*\.notification-menu,\s*\.systray-popup", "10px"),
)


def render_yasb_styles(text: str, style: str) -> str:
    from palette import bar_styles

    is_square = style == "square"
    preset = bar_styles.detect_css_preset(text)
    if preset is not None:
        for selector_re, rounded_val in bar_styles.PRESET_RADIUS_RULES[preset]:
            val = "0px" if is_square else rounded_val
            text = _sub_css_block_radius(text, selector_re, val, f"yasb {preset} styles.css ({selector_re})")
        for qprop, rounded_val in bar_styles.PRESET_QPROP_RADIUS.get(preset, ()):
            val = "0" if is_square else rounded_val
            text = _sub_exact(
                rf"(?m)^(\s*{re.escape(qprop)}\s*:\s*)\d+(\s*;)",
                rf"\g<1>{val}\g<2>",
                text,
                expected=1,
                label=f"yasb {preset} styles.css ({qprop})",
            )
        return text
    for selector_re, rounded_val in YASB_RADIUS_RULES:
        if selector_re == r"\.widget \.widget-container" and ".palette-widget .widget-container" in text:
            rounded_val = "14px"
        val = "0px" if is_square else rounded_val
        text = _sub_css_block_radius(text, selector_re, val, f"yasb styles.css ({selector_re})")
    return text


def render_yasb_config(text: str, style: str) -> str:
    from palette import bar_styles

    val = "false" if style == "square" else "true"
    preset = bar_styles.detect_yaml_preset(text)
    if preset in bar_styles.BAR_BLUR_ROUNDED_PRESETS:
        text = _sub_exact(
            r"(?m)^(      round_corners:\s*)(?:true|false)$",
            rf"\g<1>{val}",
            text,
            expected=1,
            label=f"yasb {preset} config.yaml bar blur round_corners",
        )
    # Only the 8 popup menus (8-space indent); keeps non-rounded bar blur_effect.round_corners (6-space) untouched.
    return _sub_exact(
        r"(?m)^(        round_corners:\s*)(?:true|false)$",
        rf"\g<1>{val}",
        text,
        expected=8,
        label="yasb config.yaml popup round_corners",
    )


def render_window_animations(text: str, style: str) -> str:
    val = "false" if style == "square" else "true"
    return _sub_exact(
        r'("roundedCorners"\s*:\s*)(?:true|false)',
        rf"\g<1>{val}",
        text,
        expected=1,
        label="window-animations roundedCorners",
    )


FLOW_SETTER_RADIUS_RULES: tuple[tuple[str, str], ...] = (
    ("WindowRadius", "12"),
    ("WindowBorderStyle", "12"),
    ("QueryBoxBgStyle", "8"),
    ("BulletStyle", "1"),
    ("ItemBulletSelectedStyle", "1"),
    ("ItemHotkeyBGStyle", "4"),
    ("ItemHotkeyBGSelectedStyle", "4"),
    ("PreviewWindowBorderStyle", "10"),
)


def render_flow_launcher_xaml(text: str, style: str) -> str:
    is_square = style == "square"
    text = _sub_exact(
        r'(<CornerRadius x:Key="ItemRadius">)\d+(</CornerRadius>)',
        rf"\g<1>{'0' if is_square else '6'}\g<2>",
        text,
        expected=1,
        label="flow-launcher ItemRadius",
    )
    for key, rounded_val in FLOW_SETTER_RADIUS_RULES:
        val = "0" if is_square else rounded_val
        pat = (
            rf'(x:Key="{re.escape(key)}"[\s\S]*?'
            rf'<Setter Property="CornerRadius" Value=")\d+(")'
        )
        new_text, count = re.subn(pat, rf"\g<1>{val}\g<2>", text, count=1)
        if count != 1:
            raise CornerSyncError(f"flow-launcher {key} CornerRadius not found")
        text = new_text
    text = _sub_exact(
        r'(x:Key="ThumbStyle"[\s\S]*?CornerRadius=")\d+(")',
        rf"\g<1>{'0' if is_square else '2'}\g<2>",
        text,
        expected=1,
        label="flow-launcher ThumbStyle CornerRadius",
    )
    return text


COPYQ_CSS_RADIUS_RULES: tuple[tuple[str, str], ...] = (
    (r"QListView#ClipboardBrowser::item", "6px"),
    (r"#dockWidgetItemPreview QScrollBar::handle:vertical", "2px"),
    (r"#dockWidgetItemPreview QScrollBar::handle:horizontal", "2px"),
    (r"#item_notes", "4px"),
    (r"#item_tags", "4px"),
)


def render_copyq_css(text: str, style: str) -> str:
    is_square = style == "square"
    for selector_re, rounded_val in COPYQ_CSS_RADIUS_RULES:
        val = "0px" if is_square else rounded_val
        text = _sub_css_block_radius(text, selector_re, val, f"copyq nebula-items.css ({selector_re})")
    return text


COPYQ_INI_LINE_RULES: tuple[tuple[str, str], ...] = (
    ("menu_bar_selected_css", "6px"),
    ("menu_css", "8px"),
    ("tool_button_css", "6px"),
    ("tab_tree_sel_item_css", "6px"),
    ("search_bar", "8px"),
    ("notes_css", "6px"),
)


def render_copyq_ini(text: str, style: str) -> str:
    is_square = style == "square"
    for key, rounded_val in COPYQ_INI_LINE_RULES:
        val = "0px" if is_square else rounded_val
        text = _sub_exact(
            rf"(?m)^({re.escape(key)}=[^\n]*?\bborder-radius:\s*)\d+px",
            rf"\g<1>{val}",
            text,
            expected=1,
            label=f"copyq ini {key}",
        )
    for selector_re, rounded_val in (
        (r"QMenu::item\s*\{(?:[^}]|\$\{[^}]*\})*?\bborder-radius:\s*", "6px"),
        (r"ItemEditorWidget QPlainTextEdit\s*\{(?:[^}]|\$\{[^}]*\})*?\bborder-radius:\s*", "6px"),
        (r"#Notification\s*\{(?:[^}]|\$\{[^}]*\})*?\bborder-radius:\s*", "8px"),
    ):
        val = "0px" if is_square else rounded_val
        text = _sub_exact(
            rf"({selector_re})\d+px",
            rf"\g<1>{val}",
            text,
            expected=1,
            label=f"copyq ini css ({selector_re})",
        )
    return text


def render_windhawk_theme(text: str, style: str) -> str:
    is_square = style == "square"
    data = json.loads(text)
    mods = data.get("mods", {})

    fe = mods.get("windows-11-file-explorer-styler", {})
    fe_hits = 0
    for rule in fe.get("controlStyles", []):
        styles = rule.get("styles", [])
        for i, s in enumerate(styles):
            if s.startswith("CornerRadius="):
                styles[i] = f"CornerRadius={'0' if is_square else '8'}"
                fe_hits += 1
    if fe_hits != 1:
        raise CornerSyncError(f"windhawk file-explorer CornerRadius: expected 1, found {fe_hits}")

    ss = mods.get("windows-11-settings-styler", {})
    ss_hits = 0
    for rule in ss.get("controlStyles", []):
        styles = rule.get("styles", [])
        for i, s in enumerate(styles):
            if s.startswith("CornerRadius="):
                styles[i] = f"CornerRadius={'0' if is_square else '10'}"
                ss_hits += 1
    if ss_hits != 2:
        raise CornerSyncError(f"windhawk settings CornerRadius: expected 2, found {ss_hits}")

    nc = mods.get("windows-11-notification-center-styler", {})
    nc_consts = nc.get("styleConstants", [])
    nc_hits = 0
    for i, s in enumerate(nc_consts):
        if s.startswith("Radius="):
            nc_consts[i] = f"Radius={'0' if is_square else '10'}"
            nc_hits += 1
    if nc_hits != 1:
        raise CornerSyncError(f"windhawk notification-center Radius: expected 1, found {nc_hits}")

    sm = mods.get("windows-11-start-menu-styler", {})
    sm_hits = 0
    for rule in sm.get("controlStyles", []):
        styles = rule.get("styles", [])
        for i, s in enumerate(styles):
            if s.startswith("CornerRadius="):
                styles[i] = f"CornerRadius={'0' if is_square else '10'}"
                sm_hits += 1
    if sm_hits != 1:
        raise CornerSyncError(f"windhawk start-menu CornerRadius: expected 1, found {sm_hits}")

    tb = mods.get("windows-11-taskbar-styler", {})
    tb_consts = tb.get("styleConstants", [])
    tb_hits = 0
    for i, s in enumerate(tb_consts):
        if s.startswith("CornerRadius="):
            tb_consts[i] = f"CornerRadius={'0' if is_square else '12'}"
            tb_hits += 1
        elif s.startswith("ElementCornerRadius="):
            tb_consts[i] = f"ElementCornerRadius={'0' if is_square else '8'}"
            tb_hits += 1
    if tb_hits != 2:
        raise CornerSyncError(f"windhawk taskbar CornerRadius/ElementCornerRadius: expected 2, found {tb_hits}")

    ep = mods.get("taskbar-elastic-pill", {})
    ep_strings = ep.get("strings", {})
    if "Pill.PillRadius" not in ep_strings:
        raise CornerSyncError("windhawk taskbar-elastic-pill Pill.PillRadius not found")
    ep_strings["Pill.PillRadius"] = "0" if is_square else "2"

    cm = mods.get("winui-context-menu-animation", {})
    cm_dwords = cm.get("dwords", {})
    if "cornerRadius.radius" not in cm_dwords or "cornerRadius.smallRadius" not in cm_dwords:
        raise CornerSyncError("windhawk winui-context-menu-animation cornerRadius dwords not found")
    cm_dwords["cornerRadius.radius"] = 0 if is_square else 8
    cm_dwords["cornerRadius.smallRadius"] = 0 if is_square else 4

    rd = mods.get("modern-run-dialog-ui", {})
    rd_dwords = rd.get("dwords", {})
    rd_strings = rd.get("strings", {})
    if "appearanceGroup.customCornerRadius" not in rd_dwords or "appearanceGroup.innerCornerRadius" not in rd_strings:
        raise CornerSyncError("windhawk modern-run-dialog-ui corner radius keys not found")
    rd_dwords["appearanceGroup.customCornerRadius"] = 0 if is_square else 10
    rd_strings["appearanceGroup.innerCornerRadius"] = "0" if is_square else "6"

    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def render_nilesoft_nss(text: str, style: str) -> str:
    val = "0" if style == "square" else "2"
    return _sub_exact(
        r"(?m)^(\s*radius\s*=\s*)[0-9]+(\s*)$",
        rf"\g<1>{val}\g<2>",
        text,
        expected=2,
        label="nilesoft-shell theme.nss radius",
    )


def _render_css_radius_scale(var_name: str, label: str) -> Callable[[str, str], str]:
    def _render(text: str, style: str) -> str:
        val = "0" if style == "square" else "1"
        return _sub_exact(
            rf"(?m)^(\s*{re.escape(var_name)}\s*:\s*)[01](\s*;)",
            rf"\g<1>{val}\g<2>",
            text,
            expected=1,
            label=label,
        )

    return _render


TARGETS: tuple[CornerTarget, ...] = (
    # Phase 1: instant visible desktop shell & windows
    CornerTarget("home/dot_glzr/glazewm/config.yaml.tmpl", render_glazewm, phase=1),
    CornerTarget("home/dot_config/tacky-borders/config.yaml", render_tacky_borders, phase=1),
    CornerTarget("home/dot_config/yasb/styles.css", render_yasb_styles, phase=1),
    CornerTarget("home/dot_config/yasb/config.yaml", render_yasb_config, phase=1),
    CornerTarget("home/dot_glzr/window-animations/config.json", render_window_animations, phase=1),
    # Phase 2: launchers, overlays, WinUI stylers & app themes
    CornerTarget("extras/flow-launcher/Themes/Rose Pine Nebula.xaml", render_flow_launcher_xaml, phase=2),
    CornerTarget("home/dot_config/copyq/nebula-items.css", render_copyq_css, phase=2),
    CornerTarget("home/dot_config/copyq/rose-pine-nebula.ini", render_copyq_ini, phase=2),
    CornerTarget("extras/windhawk/windhawk-theme.json", render_windhawk_theme, phase=2),
    CornerTarget("extras/nilesoft-shell/imports/theme.nss", render_nilesoft_nss, phase=2),
    CornerTarget("home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css", _render_css_radius_scale("--rp-radius-scale", "vencord --rp-radius-scale"), phase=2),
    CornerTarget("home/dot_config/vscode/custom.css", _render_css_radius_scale("--rp-radius-scale", "vscode --rp-radius-scale"), phase=2),
    CornerTarget("extras/zen/profile/chrome/rose-pine-nebula.css", _render_css_radius_scale("--rpn-radius-scale", "zen --rpn-radius-scale"), phase=2),
    CornerTarget("home/dot_config/zen/startpage/index.html.tmpl", _render_css_radius_scale("--sp-radius-scale", "zen startpage --sp-radius-scale"), phase=2),
)


# ---------------------------------------------------------------------------
# Runtime-only deployment (never modifies git working tree)
# ---------------------------------------------------------------------------

def _home_relative_path(rel: str) -> str | None:
    if not rel.startswith("home/"):
        return None
    parts = list(Path(rel).parts[1:])
    mapped: list[str] = []
    for part in parts:
        if part.startswith("dot_"):
            part = "." + part[4:]
        if part.endswith(".tmpl"):
            part = part[:-5]
        mapped.append(part)
    return "/".join(mapped)


def _home_target_path(rel: str, home_dir: Path) -> Path | None:
    rel_home = _home_relative_path(rel)
    if rel_home is None:
        return None
    return home_dir.joinpath(*rel_home.split("/"))


def _apply_runtime_target(
    root: Path,
    target: CornerTarget,
    style: str,
    home_dir: Path,
    wh_runtime: Path,
) -> bool:
    """Render target from repo source (or live rendered template) directly to runtime destination(s).

    Returns True if any runtime file was updated. Never writes inside ``root``.
    """
    src = root / target.rel
    if not src.is_file():
        raise CornerSyncError(f"missing source target: {target.rel}")

    changed = False

    # .tmpl files under home/ — patch deployed rendered file in-place when no palette override is active,
    # or expand chezmoi template variables when rendering from source so raw {{ ... }} never leaks.
    if target.rel == "home/dot_glzr/glazewm/config.yaml.tmpl":
        dst = home_dir / ".glzr" / "glazewm" / "config.yaml"
        if dst.is_file():
            cur, eol, bom = read_text_preserve(dst)
            updated = target.render(cur, style)
            if updated != cur:
                write_text_preserve(dst, updated, eol, bom)
                changed = True
        return changed

    has_palette_override = (home_dir / ".config" / "colors" / "palette.local.json").is_file()
    if target.rel.endswith(".tmpl") and not has_palette_override:
        dst = _home_target_path(target.rel, home_dir)
        if dst is not None and dst.is_file():
            cur, eol, bom = read_text_preserve(dst)
            updated = target.render(cur, style)
            if updated != cur:
                write_text_preserve(dst, updated, eol, bom)
                changed = True
            return changed

    script_dir = str(Path(__file__).resolve().parents[1])
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import palette_runtime as pr

    if has_palette_override:
        src_text, eol, bom = pr.render_active_palette_source(root, target.rel, home_dir)
    else:
        src_text, eol, bom = read_text_preserve(src)
        src_text = pr.render_bar(root, home_dir, target.rel, src_text)
    rendered = target.render(src_text, style)
    if target.rel.endswith(".tmpl"):
        rendered = pr._expand_chezmoi_template(rendered, root, home_dir)

    if target.rel == "extras/flow-launcher/Themes/Rose Pine Nebula.xaml":
        scoop = Path(os.environ.get("SCOOP", str(home_dir / "scoop"))) if home_dir == Path.home() else (home_dir / "scoop")
        dst = scoop / "persist" / "flow-launcher" / "UserData" / "Themes" / "Rose Pine Nebula.xaml"
        if dst.parent.is_dir():
            cur = read_text_preserve(dst)[0] if dst.is_file() else None
            if cur != rendered:
                write_text_preserve(dst, rendered, eol, bom)
                changed = True
        return changed

    if target.rel == "extras/windhawk/windhawk-theme.json":
        cur = read_text_preserve(wh_runtime)[0] if wh_runtime.is_file() else None
        if cur != rendered:
            write_text_preserve(wh_runtime, rendered, eol, bom)
            changed = True
        return changed

    if target.rel == "extras/nilesoft-shell/imports/theme.nss":
        if home_dir == Path.home():
            ns_dst = Path(r"C:\Program Files\Nilesoft Shell\imports\theme.nss")
            if ns_dst.parent.is_dir():
                try:
                    cur = read_text_preserve(ns_dst)[0] if ns_dst.is_file() else None
                    if cur != rendered:
                        write_text_preserve(ns_dst, rendered, eol, bom)
                        changed = True
                except PermissionError:
                    pass
        return changed

    dst = _home_target_path(target.rel, home_dir)
    if dst is not None:
        cur = read_text_preserve(dst)[0] if dst.is_file() else None
        if cur != rendered:
            write_text_preserve(dst, rendered, eol, bom)
            changed = True

    # Mirror CopyQ items stylesheet into Scoop runtime themes directory
    if target.rel == "home/dot_config/copyq/nebula-items.css":
        scoop = Path(os.environ.get("SCOOP", str(home_dir / "scoop"))) if home_dir == Path.home() else (home_dir / "scoop")
        copyq_themes = scoop / "apps" / "copyq" / "current" / "config" / "copyq" / "themes"
        if copyq_themes.is_dir():
            copyq_dst = copyq_themes / "nebula-items.css"
            cur = read_text_preserve(copyq_dst)[0] if copyq_dst.is_file() else None
            if cur != rendered:
                write_text_preserve(copyq_dst, rendered, eol, bom)
                changed = True

    # Mirror Zen Browser rose-pine-nebula.css across all *.Default* profiles
    if target.rel.endswith("/chrome/rose-pine-nebula.css"):
        zen_profiles = home_dir / "AppData" / "Roaming" / "zen" / "Profiles"
        if zen_profiles.is_dir():
            for prof in zen_profiles.glob("*.Default*"):
                chrome_dir = prof / "chrome"
                if chrome_dir.is_dir():
                    zen_dst = chrome_dir / "rose-pine-nebula.css"
                    cur = read_text_preserve(zen_dst)[0] if zen_dst.is_file() else None
                    if cur != rendered:
                        write_text_preserve(zen_dst, rendered, eol, bom)
                        changed = True

    return changed


# ---------------------------------------------------------------------------
# Safe-mode drift filter for switch_palette.ps1 (ignores pure corner-only diffs)
# ---------------------------------------------------------------------------

def _render_expected_baseline(root: Path, target: CornerTarget, home_dir: Path) -> str | None:
    src = root / target.rel
    if not src.is_file():
        return None
    if target.rel.startswith("home/dot_config/yasb/"):
        import palette_runtime as pr

        if pr.local_state_path(home_dir).is_file():
            return pr.render_active_palette_source(root, target.rel, home_dir)[0]
        return pr.render_bar(root, home_dir, target.rel, read_text_preserve(src)[0])
    text, _, _ = read_text_preserve(src)
    if target.rel.endswith(".tmpl"):
        # Prefer chezmoi cat when operating on real $HOME; fall back to template token substitution
        home_str = str(home_dir).replace("\\", "/")
        repo_str = str(root).replace("\\", "/")
        rendered = (
            text.replace("{{ .chezmoi.homeDir }}", home_str)
            .replace("{{ .chezmoi.workingTree }}", repo_str)
        )
        if "{{" in rendered:
            chezmoi_exe = shutil.which("chezmoi")
            if chezmoi_exe:
                src_root = root if (root / ".chezmoiroot").is_file() else REPO_ROOT
                res = subprocess.run(
                    [chezmoi_exe, "execute-template", "--source", str(src_root), "--working-tree", str(src_root)],
                    input=rendered.encode("utf-8"),
                    capture_output=True,
                    creationflags=CREATE_NO_WINDOW,
                    check=False,
                )
                if res.returncode == 0 and res.stdout:
                    return res.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
        return rendered
    return text


def filter_non_corner_drift(root: Path, home_dir: Path, drifted_paths: list[str]) -> list[str]:
    """Return only paths whose diff from chezmoi source is NOT solely caused by corner styling."""
    by_home_rel: dict[str, CornerTarget] = {}
    for target in TARGETS:
        hr = _home_relative_path(target.rel)
        if hr is not None:
            by_home_rel[hr.lower()] = target

    genuine: list[str] = []
    for raw in drifted_paths:
        norm = raw.strip().replace("\\", "/")
        if norm.startswith("./"):
            norm = norm[2:]
        norm = norm.lstrip("/")
        if not norm:
            continue
        target = by_home_rel.get(norm.lower())
        if target is None:
            genuine.append(raw.strip())
            continue
        disk_path = home_dir.joinpath(*norm.split("/"))
        if not disk_path.is_file():
            genuine.append(raw.strip())
            continue
        expected = _render_expected_baseline(root, target, home_dir)
        if expected is None:
            genuine.append(raw.strip())
            continue
        try:
            disk_text, _, _ = read_text_preserve(disk_path)
            normalized = target.render(disk_text, "rounded")
        except (OSError, CornerSyncError, json.JSONDecodeError):
            genuine.append(raw.strip())
            continue
        if normalized != expected:
            genuine.append(raw.strip())
    return genuine


# ---------------------------------------------------------------------------
# Process inspection & two-phase hot-reload
# ---------------------------------------------------------------------------

class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _process_running(image_name: str) -> bool:
    if os.name == "nt":
        k32 = ctypes.windll.kernel32
        snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if snap and snap != ctypes.c_void_p(-1).value:
            try:
                entry = _PROCESSENTRY32W()
                entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
                target = image_name.lower()
                if k32.Process32FirstW(snap, ctypes.byref(entry)):
                    while True:
                        if entry.szExeFile.lower() == target:
                            return True
                        if not k32.Process32NextW(snap, ctypes.byref(entry)):
                            break
                return False
            finally:
                k32.CloseHandle(snap)
    try:
        res = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {image_name}", "/NH"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        out = (res.stdout or b"").decode("latin-1", errors="ignore")
        return image_name.lower() in out.lower()
    except OSError:
        return False


def _spawn_hidden(args: list[str]) -> subprocess.Popen[bytes] | None:
    try:
        return subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
    except OSError:
        return None


def _is_elevated() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _reload_phase1(home_dir: Path) -> None:
    procs: list[subprocess.Popen[bytes]] = []

    glazewm = shutil.which("glazewm")
    if glazewm and _process_running("glazewm.exe"):
        p = _spawn_hidden([glazewm, "command", "wm-reload-config"])
        if p:
            procs.append(p)

    tb_exe = home_dir / ".glzr" / "tacky-borders" / "tacky-borders.exe"
    if tb_exe.is_file() and _process_running("tacky-borders.exe"):
        p = _spawn_hidden([str(tb_exe), "reload"])
        if p:
            procs.append(p)

    # YASB watches styles.css and config.yaml automatically (watch_stylesheet / watch_config: true)
    for p in procs:
        try:
            p.wait(timeout=4.0)
        except subprocess.TimeoutExpired:
            pass


def _reload_window_animations(home_dir: Path) -> None:
    if _process_running("glazewm-daemon.exe"):
        return
    exe = home_dir / ".glzr" / "window-animations" / "glazewm-window-animations.exe"
    if not exe.is_file():
        return
    running = _process_running("glazewm-window-animations.exe")
    if not running and not _process_running("glazewm.exe"):
        return
    if running:
        p = _spawn_hidden([str(exe), "--stop"])
        if p:
            try:
                p.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline and _process_running("glazewm-window-animations.exe"):
            time.sleep(0.05)
        if _process_running("glazewm-window-animations.exe"):
            subprocess.run(
                ["taskkill", "/IM", "glazewm-window-animations.exe", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                check=False,
            )
        time.sleep(0.15)
    _spawn_hidden([str(exe)])


def _reload_flow_launcher(home_dir: Path) -> None:
    scoop = Path(os.environ.get("SCOOP", str(home_dir / "scoop")))
    flow_exe = scoop / "apps" / "flow-launcher" / "current" / "Flow.Launcher.exe"
    if not flow_exe.is_file() or not _process_running("Flow.Launcher.exe"):
        return
    subprocess.run(
        ["taskkill", "/IM", "Flow.Launcher.exe", "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )
    time.sleep(0.18)
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = SW_SHOWMINNOACTIVE
    try:
        subprocess.Popen(
            [str(flow_exe)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            startupinfo=si,
        )
    except OSError:
        pass


def _reload_copyq(home_dir: Path) -> None:
    if _is_elevated() or not _process_running("copyq.exe"):
        return
    scoop = Path(os.environ.get("SCOOP", str(home_dir / "scoop")))
    copyq_exe = scoop / "apps" / "copyq" / "current" / "copyq.exe"
    ini_path = home_dir / ".config" / "copyq" / "rose-pine-nebula.ini"
    if copyq_exe.is_file() and ini_path.is_file():
        p = _spawn_hidden([str(copyq_exe), "eval", "loadTheme(arguments[1])", "--", str(ini_path)])
        if p:
            try:
                p.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                pass
    local_app = Path(os.environ.get("LOCALAPPDATA", str(home_dir / "AppData" / "Local")))
    geom_exe = local_app / "copyq-nebula" / "copyq-geom.exe"
    if geom_exe.is_file() and ini_path.is_file():
        border_ref = "0x00C7A3BE"
        try:
            m = re.search(r"(?m)^num_sel_fg=#([0-9a-fA-F]{6})", ini_path.read_text(encoding="utf-8"))
            if m:
                hx = m.group(1)
                r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
                border_ref = str((b << 16) | (g << 8) | r)
        except OSError:
            pass
        p = _spawn_hidden([str(geom_exe), "640", "460", border_ref])
        if p:
            try:
                p.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass


def _reload_windhawk(root: Path, wh_runtime: Path) -> None:
    wh_script = root / "extras" / "windhawk" / "apply-windhawk-theme.ps1"
    wh_cfg = wh_runtime if wh_runtime.is_file() else (root / "extras" / "windhawk" / "windhawk-theme.json")
    if not wh_script.is_file() or not wh_cfg.is_file():
        return
    pwsh = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not pwsh:
        return
    p = _spawn_hidden([
        pwsh,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(wh_script),
        "-ConfigPath",
        str(wh_cfg),
    ])
    if p:
        try:
            p.wait(timeout=8.0)
        except subprocess.TimeoutExpired:
            pass


def _reload_phase2(root: Path, home_dir: Path, wh_runtime: Path) -> None:
    tasks = [
        lambda: _reload_window_animations(home_dir),
        lambda: _reload_flow_launcher(home_dir),
        lambda: _reload_copyq(home_dir),
        lambda: _reload_windhawk(root, wh_runtime),
    ]
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futs = [pool.submit(fn) for fn in tasks]
        for fut in futs:
            try:
                fut.result()
            except Exception:
                pass


class _WinMutex:
    """Process-wide named mutex on Windows to serialize concurrent corner toggles."""

    def __init__(self, name: str, timeout_ms: int = 8000) -> None:
        self._name = name
        self._timeout_ms = timeout_ms
        self._handle: int | None = None

    def __enter__(self) -> bool:
        if os.name != "nt":
            return True
        k32 = ctypes.windll.kernel32
        handle = k32.CreateMutexW(None, False, self._name)
        if not handle:
            return True
        self._handle = handle
        wait_res = k32.WaitForSingleObject(handle, self._timeout_ms)
        if wait_res in (0x00000000, 0x00000080):  # WAIT_OBJECT_0 or WAIT_ABANDONED
            return True
        k32.CloseHandle(handle)
        self._handle = None
        return False

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._handle:
            k32 = ctypes.windll.kernel32
            try:
                k32.ReleaseMutex(self._handle)
            finally:
                k32.CloseHandle(self._handle)
                self._handle = None


# ---------------------------------------------------------------------------
# CLI orchestration
# ---------------------------------------------------------------------------

def check_repo_baseline(root: Path, targets: tuple[CornerTarget, ...] = TARGETS) -> int:
    """Verify all tracked repo source files remain on the clean ``rounded`` baseline."""
    drifted: list[str] = []
    errors = 0
    for target in targets:
        path = root / target.rel
        if not path.is_file():
            print(f"MISSING  {target.rel}", file=sys.stderr)
            errors += 1
            continue
        current, _, _ = read_text_preserve(path)
        try:
            expected = target.render(current, "rounded")
        except (CornerSyncError, json.JSONDecodeError) as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1
            continue
        if expected != current:
            drifted.append(target.rel)
            print(f"DRIFT    {target.rel}")
    return 1 if (drifted or errors) else 0


def diff_against_repo(root: Path, style: str, targets: tuple[CornerTarget, ...] = TARGETS) -> int:
    errors = 0
    for target in targets:
        path = root / target.rel
        if not path.is_file():
            print(f"MISSING  {target.rel}", file=sys.stderr)
            errors += 1
            continue
        current, _, _ = read_text_preserve(path)
        try:
            new = target.render(current, style)
        except (CornerSyncError, json.JSONDecodeError) as exc:
            print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
            errors += 1
            continue
        if new != current:
            sys.stdout.writelines(
                difflib.unified_diff(
                    current.splitlines(True),
                    new.splitlines(True),
                    f"a/{target.rel}",
                    f"b/{target.rel}",
                )
            )
    return 1 if errors else 0


def apply_runtime(
    root: Path,
    style: str,
    *,
    home_dir: Path | None = None,
    files_only: bool = False,
    write_state: bool = True,
    targets: tuple[CornerTarget, ...] = TARGETS,
) -> int:
    script_dir = str(Path(__file__).resolve().parents[1])
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import palette_runtime as pr

    home = home_dir or Path.home()
    wh_runtime = windhawk_runtime_path(home_dir)
    errors = 0
    if not pr.allows_vencord(home):
        targets = tuple(t for t in targets if not t.rel.startswith("home/AppData/Roaming/Vencord/"))

    # Validate peer palette.local.json BEFORE mutating corners.local.json (atomic cross-overlay validation)
    if (home / ".config" / "colors" / "palette.local.json").is_file():
        import palette_lib as pl

        try:
            active_pal_path, _ = pr.resolve_active_preset_path(root, home)
            pl.load_palette(active_pal_path)
        except (OSError, pl.PaletteError) as exc:
            print(f"ERROR    palette.local.json: {exc}", file=sys.stderr)
            return 1

    if write_state:
        write_corner_style(style, home)

    def _run_phase(phase_num: int) -> None:
        nonlocal errors
        for target in targets:
            if target.phase != phase_num:
                continue
            try:
                changed = _apply_runtime_target(root, target, style, home, wh_runtime)
                if changed:
                    print(f"RUNTIME  {target.rel}")
            except (OSError, CornerSyncError, ValueError, json.JSONDecodeError) as exc:
                print(f"ERROR    {target.rel}: {exc}", file=sys.stderr)
                errors += 1

    _run_phase(1)
    if not files_only and errors == 0:
        _reload_phase1(home)

    _run_phase(2)
    if not files_only and errors == 0:
        _reload_phase2(root, home, wh_runtime)

    # Record runtime SHA-256 hashes of deployed $HOME corner targets for 3-way status classification
    try:
        updates: dict[str, str] = {}
        for target in targets:
            hr = _home_relative_path(target.rel)
            if hr is None:
                continue
            dst = home.joinpath(*hr.split("/"))
            if dst.is_file():
                updates[hr] = pr._hash_normalized_text(read_text_preserve(dst)[0])
        pr.record_runtime_hashes(home_dir, updates)
    except Exception:
        pass

    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=REPO_ROOT)
    ap.add_argument("--home", type=Path, default=None, help="override $HOME for runtime deployments and local state")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="print active local corner style and exit")
    mode.add_argument("--set", dest="set_style", choices=VALID_STYLES, help="set explicit local corner style")
    mode.add_argument("--toggle", action="store_true", help="flip local rounded <-> square")
    mode.add_argument("--check", action="store_true", help="verify repo baseline targets are clean rounded")
    mode.add_argument("--diff", action="store_true", help="show unified diff against repo baseline, write nothing")
    mode.add_argument(
        "--filter-non-corner-drift",
        nargs="*",
        metavar="PATH",
        help="print only $HOME-relative paths whose drift is NOT purely corner styling",
    )
    ap.add_argument("--apply", action="store_true", help="apply active/requested style to runtime files (+ hot-reload)")
    ap.add_argument("--files-only", action="store_true", help="with --apply: patch runtime files only, skip process reloads")
    args = ap.parse_args(argv)

    root: Path = args.root
    home_override: Path | None = args.home

    if args.status:
        print(load_corner_style(home_override))
        return 0

    if args.check:
        return check_repo_baseline(root)

    if args.filter_non_corner_drift is not None:
        raw_paths = list(args.filter_non_corner_drift)
        if not raw_paths and not sys.stdin.isatty():
            raw_paths = [line.strip() for line in sys.stdin if line.strip()]
        for p in filter_non_corner_drift(root, home_override or Path.home(), raw_paths):
            print(p)
        return 0

    if args.diff:
        current = load_corner_style(home_override)
        preview = args.set_style or ("square" if current == "rounded" else "rounded")
        return diff_against_repo(root, preview)

    needs_lock = args.apply and not args.files_only and home_override is None
    lock = _WinMutex("Local\\GlazeWMCornerToggle_Lock") if needs_lock else None
    if lock is not None:
        if not lock.__enter__():
            print("ERROR: another corner toggle is already in progress", file=sys.stderr)
            return 1
    try:
        current_style = load_corner_style(home_override)
        if args.set_style:
            target_style = args.set_style
        elif args.toggle:
            target_style = "square" if current_style == "rounded" else "rounded"
        else:
            target_style = current_style

        if args.apply:
            rc = apply_runtime(
                root,
                target_style,
                home_dir=home_override,
                files_only=args.files_only,
                write_state=bool(args.set_style or args.toggle or not local_state_path(home_override).is_file()),
            )
        else:
            write_corner_style(target_style, home_override)
            rc = 0

        if rc == 0:
            print(f"OK: corners={target_style}")
        return rc
    finally:
        if lock is not None:
            lock.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(main())
