"""Custom renderers for spec-backed app configs (light/dark/surface aware)."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from typing import Any

import generate_assets as ga
from palette_lib import PaletteError

from .core import _recolor_with_key

ZEN_STARTPAGE_REL = "home/dot_config/zen/startpage/index.html.tmpl"
ZEN_STARTPAGE_LABEL_RE = re.compile(r'(<span id="palette-label">)([^<]*)(</span>)')
WEZTERM_REL = "home/dot_wezterm.lua"
STARSHIP_REL = "home/dot_config/starship.toml"
GITCONFIG_REL = "home/dot_gitconfig.tmpl"
LAZYGIT_REL = "home/AppData/Local/lazygit/config.yml"
POSTING_REL = "home/dot_local/share/posting/themes/rose-pine-nebula.yaml"
FLOW_XAML_REL = "extras/flow-launcher/Themes/Rose Pine Nebula.xaml"
ZEN_USERJS_REL = "extras/zen/profile/user.js.tmpl"
ZEN_NEBULA_CSS_REL = "extras/zen/profile/chrome/rose-pine-nebula.css"
VSCODE_CSS_REL = "home/dot_config/vscode/custom.css"
VENCORD_CSS_REL = "home/AppData/Roaming/Vencord/themes/rose-pine-nebula.theme.css"
YASB_CSS_REL = "home/dot_config/yasb/styles.css"

STARSHIP_DEFAULT_FORMAT = (
    'format = """\n'
    '[┌\\\\[](bold frame)$username[\\\\]](bold frame)$git_branch$git_status$cmd_duration\n'
    '[└\\\\[](bold frame)$directory[\\\\]](bold frame)$character"""'
)
STARSHIP_MINIMAL_FORMAT = 'format = """$directory$git_branch$git_status$cmd_duration$character"""'
STARSHIP_DEFAULT_CHARACTER = (
    "[character]\n"
    'success_symbol = " [λ](bold pine)"\n'
    'error_symbol = " [λ](bold love)"\n'
    'vimcmd_symbol = " [❮](bold rose)"'
)
STARSHIP_MINIMAL_CHARACTER = (
    "[character]\n"
    'success_symbol = " [$](bold text) "\n'
    'error_symbol = " [$](bold love) "\n'
    'vimcmd_symbol = " [❮](bold rose) "'
)


def _sub_rgba_alpha_in_block(text: str, selector_re: str, prop_re: str, alpha: str) -> str:
    """Replace only the alpha component of an ``rgba(r, g, b, a)`` inside a CSS rule block."""
    block_pat = re.compile(rf"({selector_re}\s*\{{[^}}]*?{prop_re}[^;\n]*?rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)([0-9.]+)(\))", re.S)
    return block_pat.sub(rf"\g<1>{alpha}\g<3>", text, count=1)


def _sub_css_var_rgba_alpha(text: str, var_name: str, alpha: str) -> str:
    pat = re.compile(rf"({re.escape(var_name)}\s*:[^;\n]*?rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)([0-9.]+)(\))")
    return pat.sub(rf"\g<1>{alpha}\g<3>", text, count=1)


def render_zen_startpage(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_STARTPAGE_REL, p)
    _, dark_label, _ = ga._palette_identity(p)
    new_text, count = ZEN_STARTPAGE_LABEL_RE.subn(rf"\g<1>{html.escape(dark_label)}\g<3>", text)
    if count != 1:
        raise PaletteError(
            f"expected exactly one #palette-label span in {ZEN_STARTPAGE_REL}, found {count}"
        )
    appearance = p.get("appearance", "dark")
    surface = p.get("surface_style", "glass")
    new_text = re.sub(
        r'(<meta name="color-scheme" content=")(?:dark|light)(" />)',
        rf"\g<1>{appearance}\g<2>",
        new_text,
        count=1,
    )
    new_text = re.sub(
        r'(<body\s+data-surface=")(?:glass|solid)("\s+data-appearance=")(?:dark|light)(">)',
        rf"\g<1>{surface}\g<2>{appearance}\g<3>",
        new_text,
        count=1,
    )
    return new_text


def render_wezterm(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, WEZTERM_REL, p)
    vis = p.get("visual") or {}
    is_solid = p.get("surface_style", "glass") == "solid"
    opacity = vis.get("wezterm_opacity", 1.0 if is_solid else 0.62)
    opacity_str = f"{opacity:g}" if "." in f"{opacity:g}" else f"{opacity:.1f}"
    backdrop = "Disable" if is_solid else "Acrylic"
    text = re.sub(
        r"(?m)^(config\.window_background_opacity\s*=\s*)[0-9.]+",
        rf"\g<1>{opacity_str}",
        text,
        count=1,
    )
    return re.sub(
        r'(?m)^(config\.win32_system_backdrop\s*=\s*)"[^"]+"',
        rf'\g<1>"{backdrop}"',
        text,
        count=1,
    )


def render_starship(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, STARSHIP_REL, p)
    style = (p.get("visual") or {}).get("prompt_style", "default")
    fmt = STARSHIP_MINIMAL_FORMAT if style == "minimal" else STARSHIP_DEFAULT_FORMAT
    char_block = STARSHIP_MINIMAL_CHARACTER if style == "minimal" else STARSHIP_DEFAULT_CHARACTER
    text = re.sub(r'(?ms)^format = """.*?"""', lambda _m: fmt, text, count=1)
    text = re.sub(
        r'(?ms)^\[character\]\nsuccess_symbol = [^\n]+\nerror_symbol = [^\n]+\nvimcmd_symbol = [^\n]+',
        lambda _m: char_block,
        text,
        count=1,
    )
    return text


def render_gitconfig(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, GITCONFIG_REL, p)
    delta_mode = "light = true" if p.get("appearance", "dark") == "light" else "dark = true"
    return re.sub(r"(?m)^(\t)(?:dark|light) = true$", rf"\g<1>{delta_mode}", text, count=1)


def render_lazygit(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, LAZYGIT_REL, p)
    flag = "--light" if p.get("appearance", "dark") == "light" else "--dark"
    return re.sub(r"\bdelta --(?:dark|light)\b", f"delta {flag}", text, count=1)


def render_posting_theme(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, POSTING_REL, p)
    val = "false" if p.get("appearance", "dark") == "light" else "true"
    return re.sub(r"(?m)^dark:\s*(?:true|false)$", f"dark: {val}", text, count=1)


def render_flow_launcher_xaml(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, FLOW_XAML_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = re.sub(r"(?m)^(\s*IsDark:\s*)(?:True|False)$", rf"\g<1>{'False' if is_light else 'True'}", text, count=1)
    text = re.sub(r"(?m)^(\s*HasBlur:\s*)(?:True|False)$", rf"\g<1>{'False' if is_solid else 'True'}", text, count=1)
    text = re.sub(
        r'(<system:Boolean x:Key="ThemeBlurEnabled">)(?:True|False)(</system:Boolean>)',
        rf"\g<1>{'False' if is_solid else 'True'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(<system:String x:Key="SystemBG">)(?:Dark|Light)(</system:String>)',
        rf"\g<1>{'Light' if is_light else 'Dark'}\g<2>",
        text,
        count=1,
    )
    shell_alpha = "FF" if is_solid else "E0"
    query_alpha = "FF" if is_solid else "B3"
    text = re.sub(r'(<Color x:Key="LightBG">#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}</Color>)', rf"\g<1>{shell_alpha}\g<2>", text, count=1)
    text = re.sub(r'(<Color x:Key="DarkBG">#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}</Color>)', rf"\g<1>{shell_alpha}\g<2>", text, count=1)
    text = re.sub(
        r'(x:Key="WindowBorderStyle"[\s\S]*?<Setter Property="Background" Value="#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}")',
        rf"\g<1>{shell_alpha}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(x:Key="QueryBoxBgStyle"[\s\S]*?<Setter Property="Background" Value="#)[0-9a-fA-F]{2}([0-9a-fA-F]{6}")',
        rf"\g<1>{query_alpha}\g<2>",
        text,
        count=1,
    )
    return text


def render_zen_user_js(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_USERJS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = re.sub(
        r'(user_pref\("layout\.css\.prefers-color-scheme\.content-override",\s*)[01](\);)',
        rf"\g<1>{'1' if is_light else '0'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("zen\.theme\.acrylic-sidebar",\s*)(?:true|false)(\);)',
        rf"\g<1>{'false' if is_solid else 'true'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("nebula\.theme\.force-dark-shadows",\s*)(?:true|false)(\);)',
        rf"\g<1>{'false' if is_light else 'true'}\g<2>",
        text,
        count=1,
    )
    text = re.sub(
        r'(user_pref\("devtools\.theme",\s*")[^"]+("\);)',
        rf"\g<1>{'light' if is_light else 'dark'}\g<2>",
        text,
        count=1,
    )
    return text


def render_zen_nebula_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, ZEN_NEBULA_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rpn-shadow-lg", "0.14" if is_light else "0.72")
    text = _sub_css_var_rgba_alpha(text, "--rpn-shadow-md", "0.09" if is_light else "0.62")
    text = _sub_rgba_alpha_in_block(text, r"#navigator-toolbox \.zen-toolbar-background", r"background:", "0.98" if is_solid else "0.80")
    text = _sub_rgba_alpha_in_block(text, r"#urlbar\[open\] #urlbar-background", r"background:", "0.99" if is_solid else "0.92")
    text = _sub_rgba_alpha_in_block(text, r"\.zen-glance-background", r"background:", "0.18" if is_light else "0.56")
    return text


def render_vscode_custom_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, VSCODE_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-glass", "0.98" if is_solid else "0.88")
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-solid", "1" if is_solid else "0.95")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-lg", "0.14" if is_light else "0.72")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-md", "0.09" if is_light else "0.62")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-workbench::after", r"background:", "0.14" if is_light else "0.52")
    text = _sub_rgba_alpha_in_block(text, r"\.quick-input-widget \.quick-input-filter \.monaco-inputbox", r"background-color:", "0.98" if is_solid else "0.7")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-editor \.find-widget \.monaco-inputbox", r"background-color:", "0.98" if is_solid else "0.7")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-editor \.suggest-widget \.suggest-status-bar", r"background-color:", "0.95" if is_solid else "0.55")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-hover \.hover-row\.status-bar", r"background-color:", "0.95" if is_solid else "0.55")
    text = _sub_rgba_alpha_in_block(text, r"\.monaco-hover \.hover-contents pre", r"background-color:", "0.96" if is_solid else "0.72")
    return text


def render_vencord_css(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, VENCORD_CSS_REL, p)
    is_light = p.get("appearance", "dark") == "light"
    is_solid = p.get("surface_style", "glass") == "solid"
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-glass", "0.98" if is_solid else "0.9")
    text = _sub_css_var_rgba_alpha(text, "--rp-surface-solid", "1" if is_solid else "0.96")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-lg", "0.14" if is_light else "0.74")
    text = _sub_css_var_rgba_alpha(text, "--rp-shadow-md", "0.09" if is_light else "0.62")
    return text


def render_yasb_styles(text: str, p: dict[str, Any]) -> str:
    text = _recolor_with_key(text, YASB_CSS_REL, p)
    is_solid = p.get("surface_style", "glass") == "solid"
    is_light = p.get("appearance", "dark") == "light"
    pill_bg = "0.98" if is_solid else ("0.88" if is_light else "0.78")
    pill_border = "0.95" if is_solid else ("0.78" if is_light else "0.65")
    ws_border = "0.95" if is_solid else ("0.72" if is_light else "0.55")
    hover_bg = "1" if is_solid else ("0.95" if is_light else "0.88")
    active_bg = "1" if is_solid else ("0.96" if is_light else "0.90")
    text = _sub_rgba_alpha_in_block(text, r"\.widget \.widget-container", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.widget \.widget-container", r"border:", pill_border)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn", r"border:", ws_border)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn:hover", r"background-color:", hover_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-workspaces \.ws-btn\.active_populated,\s*\.glazewm-workspaces \.ws-btn\.active_empty", r"background-color:", active_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-tiling-direction \.btn", r"background-color:", pill_bg)
    text = _sub_rgba_alpha_in_block(text, r"\.glazewm-tiling-direction \.btn", r"border:", ws_border)
    text = _sub_rgba_alpha_in_block(text, r"\.tooltip", r"background-color:", "0.99" if is_solid else "0.94")
    text = _sub_rgba_alpha_in_block(text, r"\.calendar,\s*\.weather-card", r"background-color:", "0.99" if is_solid else "0.94")
    return text


CUSTOM_SPEC_RENDERERS: dict[str, Callable[[str, dict[str, Any]], str]] = {
    ZEN_STARTPAGE_REL: render_zen_startpage,
    WEZTERM_REL: render_wezterm,
    STARSHIP_REL: render_starship,
    GITCONFIG_REL: render_gitconfig,
    LAZYGIT_REL: render_lazygit,
    POSTING_REL: render_posting_theme,
    FLOW_XAML_REL: render_flow_launcher_xaml,
    ZEN_USERJS_REL: render_zen_user_js,
    ZEN_NEBULA_CSS_REL: render_zen_nebula_css,
    VSCODE_CSS_REL: render_vscode_custom_css,
    VENCORD_CSS_REL: render_vencord_css,
    YASB_CSS_REL: render_yasb_styles,
}
