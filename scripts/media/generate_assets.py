#!/usr/bin/env python3
"""Generate Rosé Pine x Nebula / Dawn SVG assets for httpSnooow/dotfiles.

Reads all dark-mode color tokens directly from dot_config/colors/palette.yaml
using only the Python 3.12 standard library. Run from the repository root:

    python scripts/generate_assets.py
"""

from __future__ import annotations

import html
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import palette_lib as pl  # noqa: E402

REQUIRED_BASE = ("background", "surface", "overlay", "muted", "subtle", "text")
REQUIRED_ACCENT = ("love", "gold", "rose", "pine", "foam", "iris")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DAWN: dict[str, str] = pl.load_palette()["dawn"]

LAYERS: list[dict] = [
    {
        "slug": "terminal-shell",
        "badge": "Shell ↗",
        "accent_key": "foam",
        "lines": [
            "GPU-accelerated WezTerm running PowerShell 7",
            "with Starship prompt, Fastfetch, PSReadLine &",
            "FZF, Zoxide, Yazi, bat, delta, eza and btop.",
        ],
        "pills": [
            ("WezTerm", "foam"),
            ("pwsh 7", "iris"),
            ("Starship", "rose"),
            ("CLI", "gold"),
        ],
    },
    {
        "slug": "editors-ai",
        "badge": "Code ↗",
        "accent_key": "iris",
        "lines": [
            "Chrome-free VS Code with Nebula glass CSS,",
            "Neovim (rose-pine + init_vscode.lua), Codex",
            "and Antigravity CLI, powerline, hooks & MCP.",
        ],
        "pills": [
            ("VS Code", "iris"),
            ("Neovim", "foam"),
            ("agy CLI", "rose"),
            ("Codex", "gold"),
        ],
    },
    {
        "slug": "wm-desktop",
        "badge": "Tiling ↗",
        "accent_key": "rose",
        "lines": [
            "Keyboard-first tiling via GlazeWM (Alt+HJKL)",
            "with YASB, Flow Launcher, tacky-borders,",
            "15 C#/C daemons, 53 Windhawk mods & PowerToys.",
        ],
        "pills": [
            ("GlazeWM", "rose"),
            ("YASB", "foam"),
            ("Flow", "iris"),
            ("Windhawk", "gold"),
        ],
    },
    {
        "slug": "browser-chat",
        "badge": "Apps ↗",
        "accent_key": "gold",
        "lines": [
            "Zen Browser styled with Nebula CSS & 2 mods,",
            "Discord patched with Vencord theme, plus",
            "Git Delta, mpv, Sioyek, CopyQ & Flameshot.",
        ],
        "pills": [
            ("Zen Nebula", "gold"),
            ("Vencord", "rose"),
            ("mpv/Sioyek", "iris"),
            ("Delta", "foam"),
        ],
    },
]

BASE_ROLES: list[tuple[str, str]] = [
    ("background", "Canvas & bg"),
    ("surface", "Panels & cards"),
    ("overlay", "Modals & hover"),
    ("muted", "Comments & dim"),
    ("subtle", "Secondary text"),
    ("text", "Primary copy"),
]

ACCENT_ROLES: list[tuple[str, str]] = [
    ("rose", "Primary accent"),
    ("iris", "Keywords & λ"),
    ("foam", "Links & info"),
    ("pine", "Success & add"),
    ("gold", "Warn & modified"),
    ("love", "Errors & delete"),
]


def _esc(value: str) -> str:
    return html.escape(str(value), quote=True)


def load_full_palette(palette_path: Path) -> dict[str, dict[str, str]]:
    """Load full palette (base, accent, derived, chrome, dawn) via palette_lib."""
    if not palette_path.is_file():
        raise ValueError(f"Palette file not found: {palette_path}")
    return pl.load_palette(palette_path)


def load_nebula_palette(palette_path: Path) -> dict[str, dict[str, str]]:
    """Parse base and accent hex tokens from dot_config/colors/palette.yaml."""
    full = load_full_palette(palette_path)
    return {"base": full["base"], "accent": full["accent"]}


def _palette_identity(nebula: dict[str, dict[str, str]]) -> tuple[str, str, str]:
    """Return (display_name, dark_mode_label, light_mode_label) for the active palette."""
    identities = {
        "#091318": ("Coastal Meadow", "coastal · meadow", "coastal · dawn"),
        "#0c0b0f": ("Rosé Pine × Nebula", "rose-pine · nebula", "rose-pine · dawn"),
        "#1d2021": ("Gruvbox Dark", "gruvbox · dark", "gruvbox · light"),
        "#1e1e2e": ("Catppuccin Mocha", "catppuccin · mocha", "catppuccin · latte"),
        "#1a1b26": ("Tokyo Night", "tokyo-night · dark", "tokyo-night · day"),
        "#1f1f28": ("Kanagawa Wave", "kanagawa · wave", "kanagawa · lotus"),
        "#272e33": ("Everforest Dark", "everforest · dark", "everforest · light"),
        "#2e3440": ("Nord", "nord · polar", "nord · snow"),
        "#ffffff": ("Paper Minimal", "paper · minimal", "paper · minimal"),
    }
    return identities.get(
        nebula["base"]["background"].lower(),
        ("Custom Palette", "palette · dark", "palette · light"),
    )


def _theme_for(mode: str, nebula: dict[str, dict[str, str]]) -> dict[str, str]:
    dawn = nebula.get("dawn", DAWN)
    _, dark_label, light_label = _palette_identity(nebula)
    if mode == "dark":
        b, a = nebula["base"], nebula["accent"]
        text_strong = nebula.get("derived", {}).get("text_strong", "#e0def4")
        return {
            "bg": b["background"],
            "surface": b["surface"],
            "surface_alt": b["surface"],
            "overlay": b["overlay"],
            "muted": b["muted"],
            "subtle": b["subtle"],
            "text": b["text"],
            "text_strong": text_strong,
            "love": a["love"],
            "gold": a["gold"],
            "rose": a["rose"],
            "pine": a["pine"],
            "foam": a["foam"],
            "iris": a["iris"],
            "iris_text": a["iris"],
            "iris_border": a["rose"],
            "border_opacity": "0.24",
            "card_border_opacity": "0.22",
            "divider_opacity": "0.14",
            "titlebar_opacity": "0.45",
            "pill_border_opacity": "0.20",
            "mode_label": dark_label,
            "prompt_bracket": a["foam"],
            "prompt_host": a["rose"],
            "prompt_lambda": a["iris"],
            "key_color": a["foam"],
            "status_dot": a["foam"],
            "status_text": a["gold"],
        }
    if mode == "light":
        return {
            "bg": dawn["background"],
            "surface": dawn["surface"],
            "surface_alt": dawn["surface_alt"],
            "overlay": dawn["overlay"],
            "muted": dawn["muted"],
            "subtle": dawn["subtle"],
            "text": dawn["text"],
            "text_strong": dawn["text_strong"],
            "love": dawn["love"],
            "gold": dawn["gold"],
            "rose": dawn["rose"],
            "pine": dawn["pine"],
            "foam": dawn["foam"],
            "iris": dawn["iris_border"],
            "iris_text": dawn["iris_text"],
            "iris_border": dawn["iris_border"],
            "border_opacity": "0.30",
            "card_border_opacity": "0.28",
            "divider_opacity": "0.20",
            "titlebar_opacity": "0.72",
            "pill_border_opacity": "0.24",
            "mode_label": light_label,
            "prompt_bracket": dawn["pine"],
            "prompt_host": dawn["iris_text"],
            "prompt_lambda": dawn["iris_border"],
            "key_color": dawn["pine"],
            "status_dot": dawn["pine"],
            "status_text": dawn["love"],
        }
    raise ValueError(f"Unsupported mode: {mode!r}")


def _accent_for_pill(key: str, mode: str, t: dict[str, str], dawn: dict[str, str] | None = None) -> str:
    d = dawn or DAWN
    if mode == "light":
        mapping = {
            "iris": d["iris_text"],
            "foam": d["pine"],
            "rose": d["love"],
            "gold": d.get("gold_pill", "#a86b15"),
            "pine": d["pine"],
            "love": d["love"],
        }
        return mapping[key]
    return t[key]


def render_hero(mode: str, nebula: dict[str, dict[str, str]]) -> str:
    t = _theme_for(mode, nebula)
    dawn = nebula.get("dawn", DAWN)
    dots = (
        [
            nebula["accent"]["love"],
            nebula["accent"]["gold"],
            nebula["accent"]["rose"],
            nebula["accent"]["pine"],
            nebula["accent"]["foam"],
            nebula["accent"]["iris"],
        ]
        if mode == "dark"
        else [
            dawn["love"],
            dawn["gold"],
            dawn["rose"],
            dawn["pine"],
            dawn["foam"],
            dawn["iris_border"],
        ]
    )
    dot_markup = "\n".join(
        f'  <circle cx="{35 + i * 17}" cy="238" r="4.5" fill="{c}"/>'
        for i, c in enumerate(dots)
    )
    top_sheen_def = (
        f'    <linearGradient id="top-sheen" x1="0%" y1="0%" x2="100%" y2="0%">\n'
        f'      <stop offset="0%" stop-color="{t["rose"]}" stop-opacity="0"/>\n'
        f'      <stop offset="50%" stop-color="{t["rose"]}" stop-opacity="0.22"/>\n'
        f'      <stop offset="100%" stop-color="{t["rose"]}" stop-opacity="0"/>\n'
        f'    </linearGradient>\n'
        if mode == "dark"
        else ""
    )
    top_sheen_line = (
        '    <line x1="1" y1="2" x2="859" y2="2" stroke="url(#top-sheen)" stroke-width="1"/>\n'
        if mode == "dark"
        else ""
    )
    subtitle_color = t["rose"] if mode == "dark" else t["iris_text"]
    editors_color = t["iris_text"]
    palette_name, _, _ = _palette_identity(nebula)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="860" height="270" viewBox="0 0 860 270"'
        f' role="img" aria-labelledby="hero-title hero-desc">\n'
        f'  <title id="hero-title">dotfiles — Windows 11 · {_esc(palette_name)} · Keyboard-First</title>\n'
        f'  <desc id="hero-desc">Terminal dossier summarizing Guilherme Eduardo\'s Windows 11 dotfiles managed with chezmoi and Scoop.</desc>\n\n'
        f'  <defs>\n'
        f'    <clipPath id="window-clip">\n'
        f'      <rect x="1" y="1" width="858" height="268" rx="12" ry="12"/>\n'
        f'    </clipPath>\n'
        f'    <radialGradient id="ambient-iris" cx="88%" cy="14%" r="46%">\n'
        f'      <stop offset="0%" stop-color="{t["iris"]}" stop-opacity="0.09"/>\n'
        f'      <stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/>\n'
        f'    </radialGradient>\n'
        f'    <radialGradient id="ambient-foam" cx="10%" cy="92%" r="42%">\n'
        f'      <stop offset="0%" stop-color="{t["foam"]}" stop-opacity="0.06"/>\n'
        f'      <stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/>\n'
        f'    </radialGradient>\n'
        f'{top_sheen_def}'
        f'  </defs>\n\n'
        f'  <style>\n'
        f'    .mono {{\n'
        f"      font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;\n"
        f'    }}\n'
        f'    .cursor {{\n'
        f'      animation: blink 1.15s steps(2, start) infinite;\n'
        f'    }}\n'
        f'    @keyframes blink {{\n'
        f'      0%, 49% {{ opacity: 1; }}\n'
        f'      50%, 100% {{ opacity: 0.12; }}\n'
        f'    }}\n'
        f'    @media (prefers-reduced-motion: reduce) {{\n'
        f'      .cursor {{ animation: none; opacity: 1; }}\n'
        f'    }}\n'
        f'  </style>\n\n'
        f'  <g clip-path="url(#window-clip)">\n'
        f'    <rect x="1" y="1" width="858" height="268" fill="{t["bg"]}"/>\n'
        f'    <rect x="1" y="1" width="858" height="268" fill="url(#ambient-iris)"/>\n'
        f'    <rect x="1" y="1" width="858" height="268" fill="url(#ambient-foam)"/>\n'
        f'    <rect x="1" y="1" width="858" height="37" fill="{t["surface"]}" fill-opacity="{t["titlebar_opacity"]}"/>\n'
        f'{top_sheen_line}'
        f'    <line x1="1" y1="38" x2="859" y2="38" stroke="{t["iris_border"]}" stroke-opacity="{t["divider_opacity"]}" stroke-width="1"/>\n'
        f'  </g>\n\n'
        f'  <rect x="1" y="1" width="858" height="268" rx="12" ry="12" fill="none" stroke="{t["iris_border"]}" stroke-opacity="{t["border_opacity"]}" stroke-width="1"/>\n\n'
        f'  <!-- GlazeWM workspace indicator pills (authentic Windows 11 tiling bar) -->\n'
        f'  <rect x="16" y="11" width="22" height="17" rx="5" fill="{t["rose"]}" fill-opacity="0.22" stroke="{t["rose"]}" stroke-opacity="0.65" stroke-width="1"/>\n'
        f'  <text x="27" y="23" text-anchor="middle" class="mono" font-size="10" font-weight="700" fill="{t["text"]}">1</text>\n'
        f'  <rect x="44" y="11" width="22" height="17" rx="5" fill="{t["surface_alt"]}" stroke="{t["iris_border"]}" stroke-opacity="0.22" stroke-width="1"/>\n'
        f'  <text x="55" y="23" text-anchor="middle" class="mono" font-size="10" fill="{t["muted"]}">2</text>\n'
        f'  <rect x="72" y="11" width="22" height="17" rx="5" fill="{t["surface_alt"]}" stroke="{t["iris_border"]}" stroke-opacity="0.22" stroke-width="1"/>\n'
        f'  <text x="83" y="23" text-anchor="middle" class="mono" font-size="10" fill="{t["muted"]}">3</text>\n\n'
        f'  <!-- Titlebar metadata -->\n'
        f'  <text x="430" y="23.5" text-anchor="middle" class="mono" font-size="11.5" fill="{t["subtle"]}">~/dotfiles — wezterm</text>\n'
        f'  <text x="836" y="23.5" text-anchor="end" class="mono" font-size="10.5" fill="{t["muted"]}">{_esc(t["mode_label"])}</text>\n\n'
        f'  <!-- Starship prompt -->\n'
        f'  <text x="30" y="65" class="mono" font-size="12">\n'
        f'    <tspan fill="{t["prompt_bracket"]}">┌[</tspan><tspan fill="{t["text"]}" font-weight="600">gui</tspan><tspan fill="{t["muted"]}">@</tspan><tspan fill="{t["prompt_host"]}" font-weight="600">dotfiles</tspan><tspan fill="{t["prompt_bracket"]}">]</tspan>\n'
        f'  </text>\n'
        f'  <text x="30" y="84" class="mono" font-size="12">\n'
        f'    <tspan fill="{t["prompt_bracket"]}">└[</tspan><tspan fill="{t["subtle"]}">~/.local/share/chezmoi</tspan><tspan fill="{t["prompt_bracket"]}">]</tspan><tspan fill="{t["prompt_lambda"]}" font-weight="700"> λ </tspan><tspan fill="{t["text"]}">chezmoi status --summary</tspan><tspan class="cursor" fill="{t["prompt_host"]}"> ▋</tspan>\n'
        f'  </text>\n\n'
        f'  <!-- Dividers -->\n'
        f'  <line x1="30" y1="102" x2="830" y2="102" stroke="{t["iris_border"]}" stroke-opacity="0.14" stroke-width="1"/>\n'
        f'  <line x1="426" y1="118" x2="426" y2="246" stroke="{t["iris_border"]}" stroke-opacity="0.16" stroke-width="1"/>\n\n'
        f'  <!-- Left column: Identity -->\n'
        f'  <text x="30" y="142" class="mono" font-size="24" font-weight="700" letter-spacing="-0.4" fill="{t["text"]}">dotfiles</text>\n'
        f'  <text x="30" y="166" class="mono" font-size="12.5" font-weight="600" fill="{subtitle_color}">Windows 11 · {_esc(palette_name)} · 9 Palettes</text>\n'
        f'  <text x="30" y="193" class="mono" font-size="11.5" fill="{t["subtle"]}">Keyboard-First · 15 Native GlazeWM Daemons</text>\n'
        f'  <text x="30" y="212" class="mono" font-size="11.5" fill="{t["subtle"]}">17 Dark/Light Modes · Out-of-Git Live Sync</text>\n\n'
        f'{dot_markup}\n\n'
        f'  <!-- Right column: Environment dossier -->\n'
        f'  <text x="452" y="138" class="mono" font-size="12" font-weight="600" fill="{t["key_color"]}">os</text>\n'
        f'  <text x="530" y="138" class="mono" font-size="12" fill="{t["text"]}">Windows 11 · Windhawk + AYU</text>\n\n'
        f'  <text x="452" y="162" class="mono" font-size="12" font-weight="600" fill="{t["key_color"]}">wm</text>\n'
        f'  <text x="530" y="162" class="mono" font-size="12" fill="{t["text"]}">GlazeWM · YASB · Flow Launcher</text>\n\n'
        f'  <text x="452" y="186" class="mono" font-size="12" font-weight="600" fill="{t["key_color"]}">shell</text>\n'
        f'  <text x="530" y="186" class="mono" font-size="12" fill="{t["text"]}">WezTerm · pwsh 7 · Starship</text>\n\n'
        f'  <text x="452" y="210" class="mono" font-size="12" font-weight="600" fill="{t["key_color"]}">editors</text>\n'
        f'  <text x="530" y="210" class="mono" font-size="12" fill="{editors_color}">VS Code · Neovim · agy · Codex</text>\n\n'
        f'  <text x="452" y="238" class="mono" font-size="12" font-weight="600" fill="{t["key_color"]}">restore</text>\n'
        f'  <rect x="530" y="222" width="268" height="23" rx="6" ry="6" fill="{t["surface_alt"]}" stroke="{t["iris_border"]}" stroke-opacity="0.32" stroke-width="1"/>\n'
        f'  <circle cx="544" cy="233.5" r="3.5" fill="{t["status_dot"]}"/>\n'
        f'  <text x="555" y="237.5" class="mono" font-size="11.5" font-weight="600" fill="{t["status_text"]}">chezmoi + Scoop · 59 packages</text>\n'
        f'</svg>\n'
    )


def render_layer_card(
    layer: dict, mode: str, nebula: dict[str, dict[str, str]]
) -> str:
    t = _theme_for(mode, nebula)
    dawn = nebula.get("dawn", DAWN)
    slug = layer["slug"]
    accent = _accent_for_pill(layer["accent_key"], mode, t, dawn)
    tid = f"t-{slug}-{mode}"
    clip_id = f"clip-{slug}-{mode}"
    glow_id = f"glow-{slug}-{mode}"
    sheen_id = f"sheen-{slug}-{mode}"

    pills_svg: list[str] = []
    x = 18.0
    for label, pkey in layer["pills"]:
        w = round(len(label) * 6.5 + 18.0, 1)
        cx = round(x + w / 2.0, 1)
        pcolor = _accent_for_pill(pkey, mode, t, dawn)
        pills_svg.append(
            f'  <rect x="{x:.1f}" y="113" width="{w:.1f}" height="21" rx="5" ry="5"'
            f' fill="{t["surface"]}" stroke="{t["iris_border"]}" stroke-opacity="{t["pill_border_opacity"]}" stroke-width="1"/>\n'
            f'  <text x="{cx:.1f}" y="127" text-anchor="middle" class="mono" font-size="10.5" font-weight="500" fill="{pcolor}">{_esc(label)}</text>'
        )
        x = round(x + w + 7.0, 1)

    l1, l2, l3 = layer["lines"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="412" height="148" viewBox="0 0 412 148"'
        f' role="img" aria-labelledby="{_esc(tid)}">\n'
        f'  <title id="{_esc(tid)}">{_esc(slug)}</title>\n'
        f'  <defs>\n'
        f'    <clipPath id="{_esc(clip_id)}">\n'
        f'      <rect x="1" y="1" width="410" height="146" rx="10" ry="10"/>\n'
        f'    </clipPath>\n'
        f'    <radialGradient id="{_esc(glow_id)}" cx="12%" cy="0%" r="72%">\n'
        f'      <stop offset="0%" stop-color="{accent}" stop-opacity="0.08"/>\n'
        f'      <stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/>\n'
        f'    </radialGradient>\n'
        f'    <linearGradient id="{_esc(sheen_id)}" x1="0%" y1="0%" x2="100%" y2="0%">\n'
        f'      <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>\n'
        f'      <stop offset="50%" stop-color="{accent}" stop-opacity="0.26"/>\n'
        f'      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>\n'
        f'    </linearGradient>\n'
        f'  </defs>\n\n'
        f'  <style>\n'
        f"    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}\n"
        f"    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif; }}\n"
        f'  </style>\n\n'
        f'  <g clip-path="url(#{_esc(clip_id)})">\n'
        f'    <rect x="1" y="1" width="410" height="146" fill="{t["bg"]}"/>\n'
        f'    <rect x="1" y="1" width="410" height="146" fill="url(#{_esc(glow_id)})"/>\n'
        f'    <line x1="1" y1="2" x2="411" y2="2" stroke="url(#{_esc(sheen_id)})" stroke-width="1"/>\n'
        f'  </g>\n\n'
        f'  <rect x="1" y="1" width="410" height="146" rx="10" ry="10" fill="none" stroke="{t["iris_border"]}" stroke-opacity="{t["card_border_opacity"]}" stroke-width="1"/>\n\n'
        f'  <!-- Header -->\n'
        f'  <circle cx="22" cy="25.5" r="4" fill="{accent}"/>\n'
        f'  <text x="34" y="29.5" class="mono" font-size="13" font-weight="700" fill="{t["text"]}">{_esc(slug)}</text>\n'
        f'  <text x="394" y="29" text-anchor="end" class="mono" font-size="10.5" fill="{accent}">{_esc(layer["badge"])}</text>\n'
        f'  <line x1="18" y1="43" x2="394" y2="43" stroke="{t["iris_border"]}" stroke-opacity="{t["divider_opacity"]}" stroke-width="1"/>\n\n'
        f'  <!-- Description -->\n'
        f'  <text x="18" y="63" class="sans" font-size="12" font-weight="400" fill="{t["subtle"]}">{_esc(l1)}</text>\n'
        f'  <text x="18" y="80" class="sans" font-size="12" font-weight="400" fill="{t["subtle"]}">{_esc(l2)}</text>\n'
        f'  <text x="18" y="97" class="sans" font-size="12" font-weight="500" fill="{t["text_strong"]}">{_esc(l3)}</text>\n\n'
        f'  <!-- Stack pills -->\n'
        + "\n".join(pills_svg)
        + "\n</svg>\n"
    )


def render_palette_card(mode: str, nebula: dict[str, dict[str, str]]) -> str:
    t = _theme_for(mode, nebula)
    dawn = nebula.get("dawn", DAWN)
    swatch_stroke = (
        f' stroke="{dawn["iris_border"]}" stroke-opacity="0.24" stroke-width="1"'
        if mode == "light"
        else f' stroke="{t["iris_border"]}" stroke-opacity="0.22" stroke-width="1"'
    )
    heading_color = t["rose"] if mode == "dark" else t["iris_text"]

    def build_row(
        items: list[tuple[str, str]], group: str, y_top: int, section_label: str
    ) -> str:
        parts = [
            f'  <text x="24" y="{y_top}" class="mono" font-size="10" font-weight="600" letter-spacing="0.8" fill="{t["muted"]}">{section_label}</text>'
        ]
        card_w = 127
        gap = 10
        start_x = 24
        box_y = y_top + 8
        for idx, (name, role) in enumerate(items):
            hx = nebula[group][name]
            x = start_x + idx * (card_w + gap)
            parts.append(
                f'  <rect x="{x}" y="{box_y}" width="{card_w}" height="62" rx="7" ry="7"'
                f' fill="{t["surface"]}" stroke="{t["iris_border"]}" stroke-opacity="0.16" stroke-width="1"/>\n'
                f'  <rect x="{x + 10}" y="{box_y + 10}" width="24" height="24" rx="5" ry="5"'
                f' fill="{hx}"{swatch_stroke}/>\n'
                f'  <text x="{x + 42}" y="{box_y + 21}" class="mono" font-size="10.5" font-weight="600" fill="{t["text"]}">{_esc(name)}</text>\n'
                f'  <text x="{x + 42}" y="{box_y + 34}" class="mono" font-size="9.5" fill="{heading_color}">{_esc(hx)}</text>\n'
                f'  <text x="{x + 10}" y="{box_y + 52}" class="sans" font-size="10" fill="{t["subtle"]}">{_esc(role)}</text>'
            )
        return "\n".join(parts)

    base_row = build_row(BASE_ROLES, "base", 46, "BASE SURFACES &amp; TEXT")
    accent_row = build_row(ACCENT_ROLES, "accent", 132, "SEMANTIC ACCENTS")

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="860" height="214" viewBox="0 0 860 214"'
        f' role="img" aria-labelledby="palette-title-{mode}">\n'
        f'  <title id="palette-title-{mode}">Rosé Pine × Nebula Color System (palette.yaml)</title>\n'
        f'  <style>\n'
        f"    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}\n"
        f"    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif; }}\n"
        f'  </style>\n\n'
        f'  <rect x="1" y="1" width="858" height="212" rx="12" ry="12" fill="{t["bg"]}" stroke="{t["iris_border"]}" stroke-opacity="{t["border_opacity"]}" stroke-width="1"/>\n'
        f'  <text x="24" y="25" class="mono" font-size="11.5" font-weight="700" fill="{t["text"]}">palette.yaml</text>\n'
        f'  <text x="122" y="25" class="mono" font-size="10.5" fill="{t["subtle"]}">— single source of truth across WezTerm, VS Code, Neovim, Starship, Yazi, btop &amp; Discord</text>\n'
        f'  <line x1="24" y1="34" x2="836" y2="34" stroke="{t["iris_border"]}" stroke-opacity="0.14" stroke-width="1"/>\n\n'
        f'{base_row}\n\n'
        f'{accent_row}\n'
        f'</svg>\n'
    )


def render_social_preview(nebula: dict[str, dict[str, str]]) -> str:
    b, a = nebula["base"], nebula["accent"]
    palette_name, dark_label, _ = _palette_identity(nebula)
    accents = [a["love"], a["gold"], a["rose"], a["pine"], a["foam"], a["iris"]]
    swatches = "\n".join(
        f'  <rect x="{448 + i * 68}" y="510" width="52" height="16" rx="5" fill="{c}"/>'
        for i, c in enumerate(accents)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="640" viewBox="0 0 1280 640"'
        f' role="img" aria-labelledby="social-title">\n'
        f'  <title id="social-title">httpSnooow/dotfiles — Windows 11 · {_esc(palette_name)}</title>\n'
        f'  <defs>\n'
        f'    <clipPath id="sp-clip">\n'
        f'      <rect x="40" y="36" width="1200" height="568" rx="18" ry="18"/>\n'
        f'    </clipPath>\n'
        f'    <radialGradient id="sp-iris" cx="84%" cy="18%" r="48%">\n'
        f'      <stop offset="0%" stop-color="{a["iris"]}" stop-opacity="0.13"/>\n'
        f'      <stop offset="100%" stop-color="{b["background"]}" stop-opacity="0"/>\n'
        f'    </radialGradient>\n'
        f'    <radialGradient id="sp-foam" cx="14%" cy="86%" r="45%">\n'
        f'      <stop offset="0%" stop-color="{a["foam"]}" stop-opacity="0.09"/>\n'
        f'      <stop offset="100%" stop-color="{b["background"]}" stop-opacity="0"/>\n'
        f'    </radialGradient>\n'
        f'    <linearGradient id="sp-sheen" x1="0%" y1="0%" x2="100%" y2="0%">\n'
        f'      <stop offset="0%" stop-color="{a["rose"]}" stop-opacity="0"/>\n'
        f'      <stop offset="50%" stop-color="{a["rose"]}" stop-opacity="0.32"/>\n'
        f'      <stop offset="100%" stop-color="{a["rose"]}" stop-opacity="0"/>\n'
        f'    </linearGradient>\n'
        f'  </defs>\n\n'
        f'  <style>\n'
        f"    .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}\n"
        f'  </style>\n\n'
        f'  <rect width="1280" height="640" fill="{b["background"]}"/>\n'
        f'  <g clip-path="url(#sp-clip)">\n'
        f'    <rect x="40" y="36" width="1200" height="568" fill="{b["background"]}"/>\n'
        f'    <rect x="40" y="36" width="1200" height="568" fill="url(#sp-iris)"/>\n'
        f'    <rect x="40" y="36" width="1200" height="568" fill="url(#sp-foam)"/>\n'
        f'    <rect x="40" y="36" width="1200" height="54" fill="{b["surface"]}" fill-opacity="0.55"/>\n'
        f'    <line x1="40" y1="37" x2="1240" y2="37" stroke="url(#sp-sheen)" stroke-width="1.5"/>\n'
        f'    <line x1="40" y1="90" x2="1240" y2="90" stroke="{a["rose"]}" stroke-opacity="0.16" stroke-width="1"/>\n'
        f'  </g>\n'
        f'  <rect x="40" y="36" width="1200" height="568" rx="18" ry="18" fill="none" stroke="{a["rose"]}" stroke-opacity="0.28" stroke-width="1.5"/>\n\n'
        f'  <!-- GlazeWM workspace indicator pills -->\n'
        f'  <rect x="64" y="51" width="32" height="24" rx="7" fill="{a["rose"]}" fill-opacity="0.24" stroke="{a["rose"]}" stroke-opacity="0.7" stroke-width="1.5"/>\n'
        f'  <text x="80" y="68" text-anchor="middle" class="mono" font-size="14" font-weight="700" fill="{b["text"]}">1</text>\n'
        f'  <rect x="104" y="51" width="32" height="24" rx="7" fill="{b["surface"]}" stroke="{a["rose"]}" stroke-opacity="0.22" stroke-width="1.2"/>\n'
        f'  <text x="120" y="68" text-anchor="middle" class="mono" font-size="14" fill="{b["muted"]}">2</text>\n'
        f'  <rect x="144" y="51" width="32" height="24" rx="7" fill="{b["surface"]}" stroke="{a["rose"]}" stroke-opacity="0.22" stroke-width="1.2"/>\n'
        f'  <text x="160" y="68" text-anchor="middle" class="mono" font-size="14" fill="{b["muted"]}">3</text>\n'
        f'  <text x="640" y="68" text-anchor="middle" class="mono" font-size="16" fill="{b["subtle"]}">~/dotfiles — wezterm</text>\n'
        f'  <text x="1208" y="68" text-anchor="end" class="mono" font-size="14" fill="{b["muted"]}">{_esc(dark_label)}</text>\n\n'
        f'  <!-- Centerpiece -->\n'
        f'  <text x="640" y="290" text-anchor="middle" class="mono" font-size="96" font-weight="700" letter-spacing="-2" fill="{b["text"]}">dotfiles</text>\n'
        f'  <text x="640" y="352" text-anchor="middle" class="mono" font-size="26" font-weight="500" fill="{a["rose"]}">Windows 11 · {_esc(palette_name)} · Keyboard-First</text>\n'
        f'  <text x="640" y="424" text-anchor="middle" class="mono" font-size="20">\n'
        f'    <tspan fill="{a["foam"]}">└[</tspan><tspan fill="{b["subtle"]}">httpSnooow/dotfiles</tspan><tspan fill="{a["foam"]}">]</tspan><tspan fill="{a["iris"]}" font-weight="700"> λ </tspan><tspan fill="{b["text"]}">chezmoi init --apply</tspan>\n'
        f'  </text>\n\n'
        f'  <!-- Accent swatches -->\n'
        f'{swatches}\n'
        f'</svg>\n'
    )


def _write_validated(path: Path, content: str) -> Path:
    ET.fromstring(content)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return path


def generate_all(repo_root: Path) -> list[Path]:
    nebula = load_full_palette(repo_root / "home/dot_config/colors/palette.yaml")
    written: list[Path] = []

    for mode in ("dark", "light"):
        written.append(
            _write_validated(
                repo_root / f"assets/hero-{mode}.svg",
                render_hero(mode, nebula),
            )
        )
        for layer in LAYERS:
            written.append(
                _write_validated(
                    repo_root / f"assets/layers/{layer['slug']}-{mode}.svg",
                    render_layer_card(layer, mode, nebula),
                )
            )
        written.append(
            _write_validated(
                repo_root / f"assets/palette-{mode}.svg",
                render_palette_card(mode, nebula),
            )
        )

    written.append(
        _write_validated(
            repo_root / ".github/assets/social-preview.svg",
            render_social_preview(nebula),
        )
    )
    return written


def _load_pil_font(candidates: list[str], size: int):
    from PIL import ImageFont

    font_dirs = [
        Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
        Path("C:/Windows/Fonts"),
    ]
    for name in candidates:
        for directory in font_dirs:
            candidate = directory / name
            if candidate.is_file():
                return ImageFont.truetype(str(candidate), size)
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rounded_crop(img, size: tuple[int, int], radius: int):
    from PIL import Image, ImageDraw, ImageOps

    fitted = ImageOps.fit(img.convert("RGBA"), size, method=Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(fitted, (0, 0), mask)
    return out


def generate_social_preview_png(
    repo_root: Path, nebula: dict[str, dict[str, str]]
) -> Path | None:
    """Render a 1280x640 OpenGraph social preview PNG compositing real desktop screenshots."""
    tiling_path = repo_root / "assets/screenshots/tiling.webp"
    switcher_path = repo_root / "assets/screenshots/switcher.webp"
    if not tiling_path.is_file():
        return None

    from PIL import Image, ImageDraw, ImageFilter

    b, a = nebula["base"], nebula["accent"]
    bg = _hex_to_rgb(b["background"])
    surface = _hex_to_rgb(b["surface"])
    text = _hex_to_rgb(b["text"])
    subtle = _hex_to_rgb(b["subtle"])
    muted = _hex_to_rgb(b["muted"])
    rose = _hex_to_rgb(a["rose"])
    iris = _hex_to_rgb(a["iris"])
    foam = _hex_to_rgb(a["foam"])
    gold = _hex_to_rgb(a["gold"])
    pine = _hex_to_rgb(a["pine"])
    love = _hex_to_rgb(a["love"])

    w, h = 1280, 640
    canvas = Image.new("RGBA", (w, h), (*bg, 255))

    # Subtle ambient iris & foam glows
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((740, -140, 1420, 420), fill=(*iris, 42))
    gdraw.ellipse((-120, 320, 520, 820), fill=(*foam, 30))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    canvas = Image.alpha_composite(canvas, glow)

    draw = ImageDraw.Draw(canvas)

    # Outer subtle frame
    draw.rounded_rectangle(
        (20, 20, w - 21, h - 21),
        radius=20,
        outline=(*rose, 65),
        width=2,
    )

    mono_bold = [
        "JetBrainsMonoNerdFont-Bold.ttf",
        "JetBrainsMono-Bold.ttf",
        "consolab.ttf",
    ]
    mono_med = [
        "JetBrainsMonoNerdFont-Medium.ttf",
        "JetBrainsMono-Medium.ttf",
        "consola.ttf",
    ]
    sans_semi = ["Inter-SemiBold.ttf", "seguisb.ttf"]
    sans_reg = ["Inter-Regular.ttf", "segoeui.ttf"]

    f_eyebrow = _load_pil_font(mono_bold, 15)
    f_title = _load_pil_font(mono_bold, 66)
    f_repo = _load_pil_font(mono_med, 20)
    f_feat = _load_pil_font(sans_semi, 19)
    f_sub = _load_pil_font(sans_reg, 16)
    f_cmd = _load_pil_font(mono_med, 16)

    left_x = 58

    # Eyebrow badge
    pill_box = (left_x, 62, left_x + 290, 96)
    draw.rounded_rectangle(pill_box, radius=10, fill=(*surface, 235), outline=(*foam, 95), width=1)
    draw.ellipse((left_x + 14, 74, left_x + 24, 84), fill=(*foam, 255))
    draw.text((left_x + 34, 69), "WINDOWS 11 · KEYBOARD-FIRST", font=f_eyebrow, fill=(*foam, 255))

    # Title & repo handle
    draw.text((left_x, 118), "dotfiles", font=f_title, fill=(*text, 255))
    draw.text((left_x, 200), "httpSnooow/dotfiles", font=f_repo, fill=(*rose, 255))

    # Divider
    draw.line((left_x, 244, left_x + 455, 244), fill=(*rose, 55), width=1)

    # 3 crisp feature pillars
    features = [
        (iris, "GlazeWM + YASB + 15 C#/C Daemons", "hyprexpo overview, animations, OSD & scratchpads"),
        (gold, "9 Palettes × 17 Dark/Light Live", "out-of-git Alt+Shift+T sync across ~50 targets"),
        (pine, "chezmoi + Scoop · Zero-UAC", "reproducible setup, CI-verified & 42 test suites"),
    ]
    fy = 268
    for dot_col, head, sub in features:
        draw.ellipse((left_x, fy + 7, left_x + 10, fy + 17), fill=(*dot_col, 255))
        draw.text((left_x + 22, fy), head, font=f_feat, fill=(*text, 255))
        draw.text((left_x + 22, fy + 26), sub, font=f_sub, fill=(*subtle, 255))
        fy += 66

    # Command pill
    cmd_box = (left_x, 480, left_x + 448, 524)
    draw.rounded_rectangle(cmd_box, radius=10, fill=(*surface, 245), outline=(*rose, 95), width=1)
    draw.text((left_x + 18, 492), "λ", font=f_cmd, fill=(*iris, 255))
    draw.text((left_x + 40, 492), "chezmoi init --apply httpSnooow/dotfiles", font=f_cmd, fill=(*text, 255))

    # Accent palette swatches
    swatches = [love, gold, rose, pine, foam, iris]
    for i, col in enumerate(swatches):
        sx = left_x + i * 52
        draw.rounded_rectangle((sx, 552, sx + 40, 566), radius=5, fill=(*col, 255))
    draw.text((left_x + 322, 550), "MIT · CI Passing", font=f_sub, fill=(*muted, 255))

    # Right showcase: tiling.webp primary frame + switcher.webp inset
    primary_size = (650, 406)
    primary_pos = (576, 66)

    # Drop shadow for primary screenshot
    shadow1 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    s1draw = ImageDraw.Draw(shadow1)
    s1draw.rounded_rectangle(
        (primary_pos[0] + 6, primary_pos[1] + 12, primary_pos[0] + primary_size[0] + 6, primary_pos[1] + primary_size[1] + 12),
        radius=14,
        fill=(0, 0, 0, 170),
    )
    shadow1 = shadow1.filter(ImageFilter.GaussianBlur(18))
    canvas = Image.alpha_composite(canvas, shadow1)

    with Image.open(tiling_path) as tiling_img:
        primary_shot = _rounded_crop(tiling_img, primary_size, radius=14)
    canvas.alpha_composite(primary_shot, primary_pos)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        (primary_pos[0], primary_pos[1], primary_pos[0] + primary_size[0] - 1, primary_pos[1] + primary_size[1] - 1),
        radius=14,
        outline=(*rose, 145),
        width=2,
    )

    if switcher_path.is_file():
        inset_size = (390, 244)
        inset_pos = (820, 342)
        shadow2 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        s2draw = ImageDraw.Draw(shadow2)
        s2draw.rounded_rectangle(
            (inset_pos[0] + 4, inset_pos[1] + 10, inset_pos[0] + inset_size[0] + 4, inset_pos[1] + inset_size[1] + 10),
            radius=12,
            fill=(0, 0, 0, 195),
        )
        shadow2 = shadow2.filter(ImageFilter.GaussianBlur(16))
        canvas = Image.alpha_composite(canvas, shadow2)

        with Image.open(switcher_path) as sw_img:
            # Crop tightly to the centered Palette Switcher modal border
            sw_w, sw_h = sw_img.size
            crop_box = (int(sw_w * 0.247), int(sw_h * 0.278), int(sw_w * 0.753), int(sw_h * 0.768))
            sw_cropped = sw_img.crop(crop_box)
            inset_shot = _rounded_crop(sw_cropped, inset_size, radius=12)
        canvas.alpha_composite(inset_shot, inset_pos)

        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            (inset_pos[0], inset_pos[1], inset_pos[0] + inset_size[0] - 1, inset_pos[1] + inset_size[1] - 1),
            radius=12,
            outline=(*iris, 190),
            width=2,
        )

    out_path = repo_root / ".github/assets/social-preview.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def main():
    root = Path(__file__).resolve().parents[2]
    paths = generate_all(root)
    nebula = load_full_palette(root / "home/dot_config/colors/palette.yaml")
    png_path = generate_social_preview_png(root, nebula)
    if png_path is not None:
        paths.append(png_path)
    for p in paths:
        print(p.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
