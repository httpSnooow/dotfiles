"""Targets and patch primitives for sync_palette.py (modular package).

``TARGETS`` is the registry iterated by the CLI. Renderers receive the current
file text (LF-normalized, BOM stripped) and the resolved palette, and return the
new text. BOM / EOL are re-applied on write.
"""

from __future__ import annotations

import generate_assets as ga

from .apps import *  # noqa: F403
from .apps import (  # noqa: F401
    _render_ghost_halfblock_for_root,
    _svg_hero_renderer,
    _svg_layer_renderer,
    _svg_palette_renderer,
    _uses_micro_postit,
    render_agy_powerline,
    render_antigravity_cli_theme,
    render_atuin_theme,
    render_cava_config,
    render_cmdpal,
    render_eza_theme,
    render_flameshot_ini,
    render_focus_trail,
    render_ghost_halfblock,
    render_ide_settings,
    render_micro_theme,
    render_mpv_conf,
    render_osd_theme,
    render_overview_theme,
    render_palette_lua,
    render_power_menu_theme,
    render_sioyek_prefs,
    render_vimium,
    render_vimium_c,
    render_window_animations,
    render_windows_terminal,
    render_yasb_config,
)
from .core import *  # noqa: F403
from .core import (  # noqa: F401
    REPO_ROOT,
    SPECS,
    SPECS_PATH,
    VIRTUAL_SPEC_KEYS,
    JsonSpanError,
    Target,
    _recolor_with_key,
    _spec_renderer,
    extract_jsonc_value,
    format_literal,
    literal_rgb,
    load_specs,
    lookup,
    read_text_preserve,
    recolor,
    replace_fenced,
    replace_jsonc_value,
    split_literal,
    write_text_preserve,
)
from .spec_apps import *  # noqa: F403
from .spec_apps import CUSTOM_SPEC_RENDERERS
from .windows_os import *  # noqa: F403
from .windows_os import (  # noqa: F401
    _KNOWN_EXTERNAL_SHA256,
    RECOLOR_ALGORITHM_VERSION,
    WINDHAWK_ICON_DEFAULTS,
    WINDHAWK_WHITELIST,
    _build_windows_accent_ramp,
    _hex_to_abgr_uint32,
    _hex_to_argb_uint32,
    _load_wallpaper_profile_files,
    _repo_file_sha256,
    _resolve_static_wallpaper,
    _slugify_palette_name,
    _windhawk_theme_data,
    _windows_theme_data,
    render_nilesoft_theme_nss,
    render_windhawk_theme_json,
    render_windows_custom_theme,
    render_windows_theme_json,
)

TARGETS: list[Target] = []

TARGETS.extend(
    Target(rel, CUSTOM_SPEC_RENDERERS.get(rel, _spec_renderer(rel)))
    for rel in SPECS
    if rel not in VIRTUAL_SPEC_KEYS
)
TARGETS.append(Target("home/AppData/Local/nvim/lua/palette.lua", render_palette_lua, create=True))
TARGETS.append(Target("home/dot_glzr/power-menu/theme.json", render_power_menu_theme, create=True))
TARGETS.append(Target("home/dot_config/micro/colorschemes/rose-pine-nebula.micro", render_micro_theme, create=True))
TARGETS.append(Target("home/dot_config/eza/theme.yml", render_eza_theme, create=True))
TARGETS.append(Target("home/dot_config/cava/config", render_cava_config, create=True))
TARGETS.append(Target("home/dot_config/yasb/config.yaml", render_yasb_config))
TARGETS.append(Target("home/dot_atuin/themes/palette-sync.toml", render_atuin_theme, create=True))
TARGETS.append(Target("home/dot_gemini/antigravity-cli/themes/palette-sync.json", render_antigravity_cli_theme, create=True))
TARGETS.append(Target("home/.chezmoitemplates/ide-shared-settings.json.tmpl", render_ide_settings))
TARGETS.extend([
    Target("extras/windows-terminal/settings.json", render_windows_terminal),
    Target("extras/powertoys/CmdPal/settings.json", render_cmdpal),
    Target("home/dot_glzr/focus-trail/config.json", render_focus_trail),
    Target("home/dot_glzr/osd/theme.json", render_osd_theme, create=True),
    Target("home/dot_glzr/workspace-overview/theme.json", render_overview_theme, create=True),
    Target("home/dot_glzr/window-animations/config.json", render_window_animations),
    Target("home/dot_agy-powerline/statusline.config.json", render_agy_powerline),
    Target("home/dot_config/zen/vimium-options.json", render_vimium),
    Target("home/dot_config/zen/vimium-c-options.json", render_vimium_c),
    Target("home/AppData/Roaming/flameshot/flameshot.ini.tmpl", render_flameshot_ini),
    Target("extras/mpv/mpv.conf", render_mpv_conf),
    Target("extras/sioyek/prefs_user.config", render_sioyek_prefs),
    Target("extras/windows-themes/windows-theme.json", render_windows_theme_json, create=True),
    Target("extras/windows-themes/Custom.theme", render_windows_custom_theme),
    Target("extras/windhawk/windhawk-theme.json", render_windhawk_theme_json, create=True),
    Target("extras/nilesoft-shell/imports/theme.nss", render_nilesoft_theme_nss, create=True),
])

for _mode in ("dark", "light"):
    TARGETS.append(Target(f"assets/hero-{_mode}.svg", _svg_hero_renderer(_mode), create=True))
    for _layer in ga.LAYERS:
        TARGETS.append(
            Target(f"assets/layers/{_layer['slug']}-{_mode}.svg", _svg_layer_renderer(_layer, _mode), create=True)
        )
    TARGETS.append(Target(f"assets/palette-{_mode}.svg", _svg_palette_renderer(_mode), create=True))
TARGETS.append(Target(".github/assets/social-preview.svg", lambda _t, p: ga.render_social_preview(p), create=True))
TARGETS.append(
    Target(
        "home/dot_config/fastfetch/ghost-halfblock.txt",
        render_ghost_halfblock,
        create=True,
        render_root=_render_ghost_halfblock_for_root,
    )
)
