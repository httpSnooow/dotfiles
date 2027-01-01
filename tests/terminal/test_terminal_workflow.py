"""Validation tests for WezTerm, lazygit, lazydocker, PowerShell profile, and Scoop packages."""

from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import tomllib

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_starship_default_prompt_accents():
    config = tomllib.loads((REPO_ROOT / "home/dot_config/starship.toml").read_text(encoding="utf-8"))
    assert config["format"].count("(bold iris)") == 4
    assert config["directory"]["style"] == "foam"
    assert config["character"]["success_symbol"] == " [λ](bold rose)"
    assert config["character"]["error_symbol"] == " [λ](bold love)"


def test_scoop_packages_pruned_legacy_and_added_tui_tools():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    data = json.loads(pkg_path.read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in data["apps"]}

    for removed in ("komorebi", "whkd", "zebar", "yasb"):
        assert removed not in by_name, f"Legacy package still in packages.json: {removed}"

    assert by_name.get("lazygit") == "extras"
    assert by_name.get("lazydocker") == "main"


def test_lazygit_and_lazydocker_configs_use_palette_and_delta(palette, allowed_hexes):

    lg_path = REPO_ROOT / "home" / "AppData" / "Local" / "lazygit" / "config.yml"
    ld_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "lazydocker" / "config.yml"

    lg_text = lg_path.read_text(encoding="utf-8")
    ld_text = ld_path.read_text(encoding="utf-8")

    for name, text in (("lazygit", lg_text), ("lazydocker", ld_text)):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", text)}
        assert used, f"{name} config must define explicit palette hex colors"
        assert used.issubset(allowed_hexes), f"{name} uses non-palette colors: {used - allowed_hexes}"
        assert "border: rounded" in text

    expected_flag = "delta --light" if palette.get("appearance") == "light" else "delta --dark"
    assert expected_flag in lg_text
    assert 'syntax-theme="Rose-Pine-Nebula"' in lg_text
    assert "editPreset: nvim" in lg_text


def test_wezterm_config_syntax_and_nebula_frosted_upgrades():
    wt_path = REPO_ROOT / "home" / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")

    assert "config.animation_fps = 1" in text
    assert "config.use_fancy_tab_bar = false" in text
    assert 'wezterm.on("format-tab-title"' in text
    assert 'config.win32_system_backdrop = "Acrylic"' in text
    assert "config.window_background_opacity = 0.8" in text
    assert "config.text_background_opacity = 1.0" in text
    assert 'overrides.win32_system_backdrop = "Disable"' in text
    assert "config.quick_select_patterns" in text
    assert "Zenburn" not in text.split('wezterm.on("toggle-colorscheme"', 1)[1]

    # Parse dot_wezterm.lua using Neovim's embedded Lua parser (compile-only, no execution)
    if not shutil.which("nvim"):
        pytest.skip("nvim not available")
    lua_check = (
        "local f, err = loadfile([[" + str(wt_path) + "]]); "
        "if not f then io.stderr:write(err); os.exit(1) end"
    )
    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", "+lua " + lua_check, "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"Lua syntax error in dot_wezterm.lua: {proc.stderr}"


def test_wezterm_toggle_colorscheme_postit_and_acrylic(tmp_path):
    if not shutil.which("nvim"):
        pytest.skip("nvim not available")

    import sys
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import palette_lib as pl
    import palette_targets as pt

    wez_src, _, _ = pt.read_text_preserve(REPO_ROOT / "home" / "dot_wezterm.lua")
    paper = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/paper-minimal.yaml")
    gruvbox = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/gruvbox-dark.yaml")
    kanagawa = pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/kanagawa-wave.yaml")

    paper_lua = tmp_path / "wezterm_paper.lua"
    gruv_lua = tmp_path / "wezterm_gruvbox.lua"
    kanagawa_lua = tmp_path / "wezterm_kanagawa.lua"
    kanagawa_lua.write_text(pt.render_wezterm(wez_src, kanagawa), encoding="utf-8")
    paper_lua.write_text(pt.render_wezterm(wez_src, paper), encoding="utf-8")
    gruv_lua.write_text(pt.render_wezterm(wez_src, gruvbox), encoding="utf-8")

    harness = tmp_path / "harness.lua"
    harness.write_text(
        """
local function run_file(path)
  local handlers = {}
  local pending, changes = {}, {}
  local mock_wezterm = {
    home_dir = [[__TMP__]],
    add_to_config_reload_watch_list = function(file)
      assert(file == [[__TMP__]] .. "/.config/wezterm-padding.local")
      handlers.watched = file
    end,
    json_parse = vim.json.decode,
    font = function(x) return x end,
    truncate_right = function(s, n) return s:sub(1, n) end,
    on = function(ev, fn) handlers[ev] = fn end,
    action_callback = function(fn) return fn end,
    action = setmetatable({}, {
      __index = function(_, k)
        return function(...) return { k, ... } end
      end,
    }),
    time = { call_after = function(delay, fn)
      table.insert(pending, {delay = delay, run = fn})
    end },
    url = { parse = function() return nil end },
  }
  package.loaded["wezterm"] = mock_wezterm
  local cfg = assert(loadfile(path))()
  local overrides = {}
  local win = {
    get_config_overrides = function() return overrides end,
    set_config_overrides = function(_, ov)
      overrides = ov
      table.insert(changes, vim.deepcopy(ov))
    end,
    is_focused = function(self) return self.focused end,
    window_id = function() return 1 end,
  }
  local function focus(value)
    win.focused = value
    handlers["window-focus-changed"](win, nil)
  end
  local function flush()
    local callbacks = pending
    pending = {}
    for _, callback in ipairs(callbacks) do callback.run() end
    return callbacks[1] and callbacks[1].delay
  end
  return cfg, handlers, function() return overrides end, win, focus, flush, changes, mock_wezterm
end

vim.env.TEMP = [[__TMP__]]
do
  local cfg, handlers = run_file([[__KANAGAWA__]])
  assert(handlers.watched and cfg.window_padding.left == 10 and cfg.window_padding.top == 8)
  vim.fn.mkdir(vim.env.TEMP .. "/.config", "p")
  vim.fn.writefile({"32 32 28 28"}, handlers.watched)
  for _, theme in ipairs({[[__KANAGAWA__]], [[__PAPER__]], [[__GRUV__]]}) do
    local pad = run_file(theme).window_padding
    assert(pad.left == 32 and pad.right == 32 and pad.top == 28 and pad.bottom == 28)
  end
  vim.fn.writefile({"1 2 3 4"}, handlers.watched)
  local pad = run_file([[__KANAGAWA__]]).window_padding
  assert(pad.left == 1 and pad.right == 2 and pad.top == 3 and pad.bottom == 4)
  vim.fn.writefile({"1 2 3 999"}, handlers.watched)
  assert(run_file([[__KANAGAWA__]]).window_padding.left == 10)
  vim.fn.delete(handlers.watched)
end
local journal = vim.env.TEMP .. "/glazewm-window-animations-active.txt"
do
  local _, _, _, _, focus, flush, changes = run_file([[__KANAGAWA__]])
  focus(true)
  flush()
  assert(#changes == 0, "do not flash Acrylic on ordinary focus")
end
do
  local _, _, get, _, focus, flush, changes, api = run_file([[__KANAGAWA__]])
  local dir = vim.env.TEMP .. "/.glzr/scratchpad"
  vim.fn.mkdir(dir, "p")
  local state = dir .. "/scratchpad-state.json"
  vim.fn.writefile({'{"activeWindowId":"generic","namedSlots":{"term":"named"}}'}, state)
  local target = "regular"
  api.run_child_process = function(args)
    assert(args[2] == "query" and args[3] == "focused")
    return true, vim.json.encode({data={focused={id=target, state={type="floating"}}}})
  end
  local function refocus()
    focus(false)
    focus(true)
    flush()
    flush()
  end
  refocus()
  assert(#changes == 0, "ignore unrelated floating windows")
  target = "generic"
  refocus()
  assert(#changes == 2 and changes[1].win32_system_backdrop == "Disable", "generic scratchpad")
  assert(get().win32_system_backdrop == nil and get().window_background_opacity == nil)
  target = "named"
  refocus()
  assert(#changes == 4, "named terminal")
  get().win32_system_backdrop = "Disable"
  refocus()
  assert(#changes == 4, "preserve manual mode on scratchpad")
  get().win32_system_backdrop = nil
  api.run_child_process = function() return false, "" end
  refocus()
  vim.fn.writefile({"invalid"}, state)
  refocus()
  assert(#changes == 4, "skip unavailable IPC or invalid state")
  vim.fn.delete(state)
end
assert(io.open(journal, "w")):close()
for _, path in ipairs({[[__GRUV__]], [[__KANAGAWA__]]}) do
  local _, _, get, _, focus, flush, changes = run_file(path)
  get().font_size = 16
  focus(false)
  focus(true)
  focus(false)
  flush()
  assert(#changes == 0, "cancel stale focus")
  focus(true)
  assert(flush() == 0.07, "recover inside the workspace animation")
  assert(#changes == 1, "schedule restoration separately")
  assert(changes[1].win32_system_backdrop == "Disable", "cycle Acrylic")
  assert(changes[1].window_background_opacity == 0.75)
  get().font_size = 17
  assert(flush() == 0, "restore on next timer")
  assert(#changes == 2, "refresh Acrylic once on refocus")
  assert(get().win32_system_backdrop == nil and get().window_background_opacity == nil)
  assert(get().font_size == 17)
  focus(false)
  focus(true)
  get().win32_system_backdrop = "Disable"
  flush()
  assert(#changes == 2, "respect manual mode")
  get().win32_system_backdrop = nil
  focus(false)
  focus(true)
  flush()
  get().window_background_opacity = 1
  flush()
  assert(get().window_background_opacity == 1, "preserve manual opaque mode during recovery")
end

do
  local _, _, _, _, focus, flush, changes = run_file([[__PAPER__]])
  focus(false)
  focus(true)
  flush()
  assert(#changes == 0, "skip solid palette")
end

-- 1. Paper Minimal: default solid white (#ffffff) <-> Meh+E Post-it yellow (#fff49a)
do
  local cfg, handlers, get_ov, win = run_file([[__PAPER__]])
  assert(cfg.window_background_opacity == 1.0, "paper opacity")
  assert(cfg.win32_system_backdrop == "Disable", "paper default must stay solid (Disable)")
  assert(cfg.colors.background == "#ffffff", "paper default white bg: " .. tostring(cfg.colors.background))
  assert(cfg.colors.selection_bg == "#e8e8e8", "paper default white selection")
  assert(cfg.colors.tab_bar.background == "#ffffff", "paper default white tab bar")
  assert(cfg.window_frame.active_titlebar_bg == "#ffffff", "paper default white titlebar")

  local tab_active = { tab_title = "pwsh", tab_index = 0, is_active = true }
  local tab_inactive = { tab_title = "nvim", tab_index = 1, is_active = false }
  local r_act_def = handlers["format-tab-title"](tab_active, {}, {}, cfg, false, 28)
  local r_inact_def = handlers["format-tab-title"](tab_inactive, {}, {}, cfg, false, 28)
  assert(r_act_def[1].Background.Color == "#f6f6f6", "white active tab bg")
  assert(r_inact_def[1].Background.Color == "#ffffff", "white inactive tab bg")

  -- 1st Meh+E -> Post-it yellow (#fff49a, solid)
  handlers["toggle-colorscheme"](win, nil)
  local ov = get_ov()
  assert(ov.win32_system_backdrop == nil, "paper Meh+E must stay solid (no Acrylic)")
  assert(ov.colors and ov.colors.background == "#fff49a", "paper Meh+E bg must be #fff49a")
  assert(ov.colors.cursor_fg == "#fff49a", "paper Meh+E cursor_fg")
  assert(ov.colors.selection_bg == "#e6d45c", "paper Meh+E selection_bg")
  assert(ov.colors.tab_bar.background == "#fff49a", "paper Meh+E tab_bar bg")
  assert(ov.window_frame and ov.window_frame.active_titlebar_bg == "#fff49a", "paper Meh+E titlebar")

  local eff_cfg = { win32_system_backdrop = "Disable", colors = ov.colors }
  local r_act_postit = handlers["format-tab-title"](tab_active, {}, {}, eff_cfg, false, 28)
  local r_inact_postit = handlers["format-tab-title"](tab_inactive, {}, {}, eff_cfg, false, 28)
  assert(r_act_postit[1].Background.Color == "#f3e67c", "post-it active tab bg")
  assert(r_inact_postit[1].Background.Color == "#fff49a", "post-it inactive tab bg")

  -- 2nd Meh+E -> back to minimal white
  handlers["toggle-colorscheme"](win, nil)
  ov = get_ov()
  assert(ov.colors == nil, "paper 2nd Meh+E resets colors")
  assert(ov.window_frame == nil, "paper 2nd Meh+E resets window_frame")
end

-- 2. Gruvbox Dark: default frosted Acrylic (Hyprland-style) <-> Meh+E clean transparent (0.75)
do
  local cfg, handlers, get_ov, win = run_file([[__GRUV__]])
  assert(cfg.win32_system_backdrop == "Acrylic", "gruvbox default Acrylic")
  assert(cfg.window_background_opacity == 0.8, "gruvbox default opacity 0.8")
  assert(cfg.text_background_opacity == 1.0, "gruvbox default keeps text_background_opacity 1.0 for Powerline pills")
  assert(cfg.colors.background == "#080f14", "gruvbox bg")

  local tab_active = { tab_title = "pwsh", tab_index = 0, is_active = true }
  local r_act_def = handlers["format-tab-title"](tab_active, {}, {}, cfg, false, 28)
  assert(r_act_def[1].Background.Color == "#3c3836", "gruvbox default frosted active tab bg (overlay)")

  handlers["toggle-colorscheme"](win, nil)
  local ov = get_ov()
  assert(ov.win32_system_backdrop == "Disable", "gruvbox Meh+E disables Acrylic")
  assert(ov.window_background_opacity == 0.75, "gruvbox Meh+E opacity 0.75")
  assert(ov.text_background_opacity == nil, "gruvbox Meh+E clears text_background_opacity override")
  assert(ov.colors == nil, "gruvbox Meh+E inherits background from config.colors")

  local eff_clean = { win32_system_backdrop = ov.win32_system_backdrop, colors = cfg.colors }
  local r_act_clean = handlers["format-tab-title"](tab_active, {}, {}, eff_clean, false, 28)
  assert(r_act_clean[1].Background.Color == "#282828", "gruvbox clean active tab bg (surface)")

  handlers["toggle-colorscheme"](win, nil)
  ov = get_ov()
  assert(ov.win32_system_backdrop == nil, "gruvbox 2nd Meh+E resets backdrop to Acrylic default")
  assert(ov.window_background_opacity == nil, "gruvbox 2nd Meh+E resets opacity to 0.8 default")
  assert(ov.text_background_opacity == nil, "gruvbox 2nd Meh+E resets text opacity")
  assert(ov.colors == nil, "gruvbox 2nd Meh+E resets colors")
end
""".replace("__PAPER__", str(paper_lua))
        .replace("__GRUV__", str(gruv_lua))
        .replace("__KANAGAWA__", str(kanagawa_lua))
        .replace("__TMP__", str(tmp_path)),
        encoding="utf-8",
    )

    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", f"+luafile {harness}", "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0 and not proc.stderr.strip(), f"WezTerm toggle Lua test failed:\n{proc.stderr}\n{proc.stdout}"


def _all_ps_modules() -> list[pathlib.Path]:
    return sorted((REPO_ROOT / "home" / ".chezmoitemplates" / "powershell").glob("*.ps1"))


def _read_all_ps_profile_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8-sig") for p in _all_ps_modules())


def test_powershell_profile_parses_cleanly_and_exposes_helpers(tmp_path):
    modules = _all_ps_modules()
    assert len(modules) == 6
    text = _read_all_ps_profile_text()

    for token in (
        "function lg",
        "function ld",
        "function ff",
        "function pad",
        "function micro",
        "__Get-MicroOscOverride",
        "__Invoke-Micro",
        "MICRO_CONFIG_HOME",
        "MICRO_TRUECOLOR",
        "TCELL_TRUECOLOR",
        "WT_SESSION",
        "osc-override:",
        "scratchpad.md",
        "completion -s powershell",
    ):
        assert token in text

    for mod_path in modules:
        ps_cmd = (
            "$errs = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{mod_path}', [ref]$null, [ref]$errs); "
            "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        proc = subprocess.run(
            ["pwsh", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f"PowerShell syntax error in {mod_path.name}:\n{proc.stderr}"

    # Verify runtime OSC override detection: active ONLY for Paper Minimal Post-it theme
    import sys
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import palette_lib as pl
    ps_path = REPO_ROOT / "home" / ".chezmoitemplates" / "powershell" / "40-tools-and-aliases.ps1"
    import palette_targets as pt

    micro_target = next(t for t in pt.TARGETS if t.rel == "home/dot_config/micro/colorschemes/rose-pine-nebula.micro")
    paper_dir = tmp_path / "paper"
    (paper_dir / "colorschemes").mkdir(parents=True)
    paper_theme = micro_target.render("", pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/paper-minimal.yaml"))
    (paper_dir / "colorschemes" / "rose-pine-nebula.micro").write_text(paper_theme, encoding="utf-8")

    gruv_dir = tmp_path / "gruv"
    (gruv_dir / "colorschemes").mkdir(parents=True)
    gruv_theme = micro_target.render("", pl.load_palette(REPO_ROOT / "home/dot_config/colors/palettes/gruvbox-dark.yaml"))
    (gruv_dir / "colorschemes" / "rose-pine-nebula.micro").write_text(gruv_theme, encoding="utf-8")

    probe = (
        "$errs = $null; "
        f"$ast = [System.Management.Automation.Language.Parser]::ParseFile('{ps_path}', [ref]$null, [ref]$errs); "
        "$fn = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'script:__Get-MicroOscOverride' }, $true); "
        "if ($null -eq $fn) { throw '__Get-MicroOscOverride not found' }; "
        "Invoke-Expression $fn.Extent.Text; "
        f"$env:MICRO_CONFIG_HOME = '{paper_dir}'; "
        "$p = script:__Get-MicroOscOverride; "
        "if ($null -eq $p -or $p.Bg -ne 'rgb:ff/f4/9a' -or $p.Fg -ne 'rgb:18/18/18' -or $p.Cursor -ne 'rgb:26/26/26') { throw 'expected Post-it OSC override for paper-minimal' }; "
        f"$env:MICRO_CONFIG_HOME = '{gruv_dir}'; "
        "$g = script:__Get-MicroOscOverride; "
        "if ($null -ne $g) { throw 'expected no OSC override for gruvbox-dark' }; "
        f"$env:MICRO_CONFIG_HOME = '{tmp_path / 'missing'}'; "
        "$m = script:__Get-MicroOscOverride; "
        "if ($null -ne $m) { throw 'expected null for missing micro theme' }"
    )
    proc_osc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", probe],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc_osc.returncode == 0, f"Micro OSC probe failed:\n{proc_osc.stderr}\n{proc_osc.stdout}"


def test_chezmoiignore_excludes_volatile_runtime_configs():
    ign = (REPO_ROOT / "home" / ".chezmoiignore").read_text(encoding="utf-8")
    assert ".config/scoop/config.json" in ign
    assert "AppData/Roaming/Vencord/settings/settings.json" in ign


def test_micro_notepad_settings_and_scoop_package():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    apps = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    assert apps.get("micro") == "main"

    cfg_path = REPO_ROOT / "home" / "dot_config" / "micro" / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["colorscheme"] == "rose-pine-nebula"
    assert cfg["autosave"] == 2
    assert cfg["ruler"] is False
    assert cfg["scrollbar"] is False
    assert cfg["softwrap"] is True
    assert cfg["wordwrap"] is True
    assert cfg["saveundo"] is True
    assert cfg["savecursor"] is True
    assert cfg["mkparents"] is True
    assert cfg["statusline"] is True
    assert cfg["truecolor"] == "on"

    bindings_path = REPO_ROOT / "home" / "dot_config" / "micro" / "bindings.json"
    bindings = json.loads(bindings_path.read_text(encoding="utf-8"))
    assert bindings["Shift-Enter"] == "InsertNewline"
    assert bindings["Ctrl-Backspace"] == "DeleteWordLeft"
    assert bindings["Ctrl-OldBackspace"] == "DeleteWordLeft"
    assert bindings["Alt-OldBackspace"] == "DeleteWordLeft"
    assert bindings["F24"] == "DeleteWordLeft"
    assert bindings["Ctrl-Shift-Left"] == "SelectWordLeft"
    assert bindings["Ctrl-Shift-Right"] == "SelectWordRight"
    assert bindings["Ctrl-Shift-Up"] == "SelectToStart"
    assert bindings["Ctrl-Shift-Down"] == "SelectToEnd"
    assert bindings["Ctrl-Shift-Home"] == "SelectToStart"
    assert bindings["Ctrl-Shift-End"] == "SelectToEnd"


def test_wezterm_angle_resize_repaint_workaround(tmp_path):
    """Ensure window-resized schedules a debounced lightweight repaint (no config reload)."""
    wt_path = REPO_ROOT / "home" / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")
    assert 'wezterm.on("window-resized"' in text
    assert 'window:set_right_status("\\226\\128\\139")' in text
    assert 'window:set_right_status("")' in text

    if not shutil.which("nvim"):
        pytest.skip("nvim not available")

    harness = tmp_path / "resize_harness.lua"
    harness.write_text(
        """
local handlers = {}
local scheduled = {}
local mock_wezterm = {
  home_dir = "C:/Users/test",
  font = function(x) return x end,
  truncate_right = function(s, n) return s:sub(1, n) end,
  on = function(ev, fn) handlers[ev] = fn end,
  action_callback = function(fn) return fn end,
  action = setmetatable({}, {
    __index = function(_, k) return function(...) return { k, ... } end end,
  }),
  time = { call_after = function(delay, fn) table.insert(scheduled, { delay = delay, fn = fn }) end },
  url = { parse = function() return nil end },
}
package.loaded["wezterm"] = mock_wezterm
assert(loadfile([[__WEZ__]]))()

local status_calls = {}
local override_calls = 0
local win = {
  window_id = function() return 42 end,
  set_right_status = function(_, s) table.insert(status_calls, s) end,
  set_config_overrides = function() override_calls = override_calls + 1 end,
}

assert(type(handlers["window-resized"]) == "function", "window-resized handler missing")
-- Two rapid resizes: first timer must be superseded (debounced), second clears to ""
handlers["window-resized"](win, nil)
handlers["window-resized"](win, nil)
assert(#scheduled == 2, "expected 2 scheduled callbacks")
assert(scheduled[2].delay <= 0.02, "repaint delay should stay <= 20ms")

scheduled[1].fn()
assert(#status_calls == 2, "stale callback must not clear right_status early")
scheduled[2].fn()
assert(#status_calls == 3, "latest callback must clear right_status")
assert(status_calls[1] == "\\226\\128\\139" and status_calls[2] == "\\226\\128\\139" and status_calls[3] == "")
assert(override_calls == 0, "must not call set_config_overrides (avoids 300ms reload lag)")
""".replace("__WEZ__", str(wt_path)),
        encoding="utf-8",
    )

    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", f"+luafile {harness}", "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"WezTerm resize Lua test failed:\n{proc.stderr}\n{proc.stdout}"


def test_wezterm_process_aware_shift_enter_and_ctrl_backspace(tmp_path):
    wt_path = REPO_ROOT / "home" / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")

    assert "local function detect_tui_target(pane)" in text
    assert "local function micro_ctrl_shift_nav(" in text
    assert 'if found["nvim"] or found["vim"] then' in text
    assert 'key = "Enter"' in text and 'mods = "SHIFT"' in text
    assert 'key = "Backspace"' in text and 'mods = "CTRL"' in text
    assert 'act.SendKey({ key = "j", mods = "CTRL" })' in text
    assert 'act.SendKey({ key = "w", mods = "CTRL" })' in text
    assert 'act.SendString("\\r")' in text
    assert 'act.SendString("\\x1b[8;14;127;1;2;1_\\x1b[8;14;127;0;2;1_")' in text
    assert 'act.SendKey({ key = "Enter", mods = "SHIFT" })' in text
    assert 'act.SendKey({ key = "Backspace", mods = "CTRL" })' in text

    if not shutil.which("nvim"):
        pytest.skip("nvim not available")

    harness = tmp_path / "micro_keys_harness.lua"
    harness.write_text(
        """
local mock_wezterm = {
  home_dir = "C:/Users/test",
  font = function(x) return x end,
  truncate_right = function(s, n) return s:sub(1, n) end,
  on = function() end,
  action_callback = function(fn) return fn end,
  action = setmetatable({}, {
    __index = function(_, k) return function(...) return { k, ... } end end,
  }),
  time = { call_after = function() end },
  url = { parse = function() return nil end },
}
package.loaded["wezterm"] = mock_wezterm
local cfg = assert(loadfile([[__WEZ__]]))()

local by_key = {}
for _, k in ipairs(cfg.keys) do
  by_key[k.mods .. ":" .. k.key] = k.action
end

local function make_pane(proc_name)
  return {
    get_foreground_process_name = function() return "C:/tools/" .. proc_name .. ".exe" end,
    get_foreground_process_info = function() return nil end,
    get_title = function() return proc_name end,
  }
end

local function invoke(action, pane)
  local sent = nil
  local win = { perform_action = function(_, a) sent = a end }
  action(win, pane)
  return sent
end

local expected = {
  { key = "LeftArrow",  dir = "Left",  seq = "\\x1b[37;75;0;1;280;1_\\x1b[37;75;0;0;280;1_" },
  { key = "RightArrow", dir = "Right", seq = "\\x1b[39;77;0;1;280;1_\\x1b[39;77;0;0;280;1_" },
  { key = "UpArrow",    dir = "Up",    seq = "\\x1b[38;72;0;1;280;1_\\x1b[38;72;0;0;280;1_" },
  { key = "DownArrow",  dir = "Down",  seq = "\\x1b[40;80;0;1;280;1_\\x1b[40;80;0;0;280;1_" },
  { key = "Home",       dir = nil,     seq = "\\x1b[36;71;0;1;280;1_\\x1b[36;71;0;0;280;1_" },
  { key = "End",        dir = nil,     seq = "\\x1b[35;79;0;1;280;1_\\x1b[35;79;0;0;280;1_" },
}

local micro_pane = make_pane("micro")
local pwsh_pane = make_pane("pwsh")
for _, item in ipairs(expected) do
  local fn = by_key["CTRL|SHIFT:" .. item.key]
  assert(type(fn) == "function", "missing CTRL|SHIFT:" .. item.key)
  local m_act = invoke(fn, micro_pane)
  assert(m_act[1] == "SendString" and m_act[2] == item.seq, "wrong micro seq for " .. item.key)

  local p_act = invoke(fn, pwsh_pane)
  if item.dir then
    assert(p_act[1] == "ActivatePaneDirection" and p_act[2] == item.dir, "must preserve pane nav for " .. item.key)
  else
    assert(p_act[1] == "SendKey" and p_act[2].key == item.key and p_act[2].mods == "CTRL|SHIFT", "must forward SendKey for " .. item.key)
  end
end
""".replace("__WEZ__", str(wt_path)),
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", f"+luafile {harness}", "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"WezTerm micro Ctrl+Shift Lua test failed:\n{proc.stderr}\n{proc.stdout}"


def test_bootstrap_manifest_and_readme_include_micro():
    pkg_data = json.loads((REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json").read_text(encoding="utf-8"))
    by_name = {app["Name"]: app["Source"] for app in pkg_data["apps"]}
    pkg_count = len(pkg_data["apps"])
    bootstrap_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    assert by_name.get("micro") == "main"
    assert "home\\dot_config\\scoop\\packages.json" in bootstrap_text
    for profile in ("personal", "work"):
        count = sum(app.get("Profile", profile) == profile for app in pkg_data["apps"])
        assert f"{count} {profile}" in readme_text.split("## Bootstrap", 1)[1].split("## ", 1)[0]
    assert f"({pkg_count} packages)" in readme_text


def test_yazi_openers_use_unified_placeholders():
    yazi_path = REPO_ROOT / "home" / "AppData" / "Roaming" / "yazi" / "config" / "yazi.toml"
    cfg = tomllib.loads(yazi_path.read_text(encoding="utf-8"))

    opener = cfg["opener"]
    edit_runs = [entry["run"] for entry in opener["edit"]]
    open_runs = [entry["run"] for entry in opener["open"]]

    assert "nvim %s" in edit_runs
    assert "code %s" in edit_runs
    assert 'start "" %s1' in open_runs

    for group_entries in opener.values():
        for entry in group_entries:
            cmd = entry["run"]
            assert "%*" not in cmd, f"Legacy Windows placeholder %* breaks Yazi 26+: {cmd}"
            assert "%1" not in cmd, f"Legacy Windows placeholder %1 breaks Yazi 26+: {cmd}"
            assert '"%s' not in cmd, f"Do not quote Yazi %s/%s1 placeholders manually: {cmd}"


def test_scoop_packages_and_configs():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    by_name = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    assert by_name.get("atuin") == "main"
    assert by_name.get("carapace-bin") == "extras"
    assert by_name.get("mise") == "main"

    bootstrap_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "home\\dot_config\\scoop\\packages.json" in bootstrap_text

    atuin_cfg = tomllib.loads((REPO_ROOT / "home" / "dot_atuin" / "config.toml").read_text(encoding="utf-8"))
    assert atuin_cfg["auto_sync"] is False
    assert atuin_cfg["update_check"] is False
    assert atuin_cfg["sync"]["records"] is False
    assert atuin_cfg["theme"]["name"] == "palette-sync"

    mise_cfg = tomllib.loads((REPO_ROOT / "home" / "dot_config" / "mise" / "config.toml").read_text(encoding="utf-8"))
    assert mise_cfg["settings"]["not_found_auto_install"] is False
    assert mise_cfg["settings"]["idiomatic_version_file_enable_tools"] == []


def test_wezterm_osc133_copy_mode_char_select_and_sessionizer(tmp_path):
    wt_path = REPO_ROOT / "home" / "dot_wezterm.lua"
    text = wt_path.read_text(encoding="utf-8")
    for token in (
        "ScrollToPrompt(-1)",
        "ScrollToPrompt(1)",
        "ActivateCopyMode",
        "CharSelect",
        'SelectTextAtMouseCursor("SemanticZone")',
        "project_sessionizer_action",
        "list_sessionizer_choices",
    ):
        assert token in text

    if not shutil.which("nvim"):
        pytest.skip("nvim not available")

    harness = tmp_path / "sessionizer_harness.lua"
    harness.write_text(
        """
local mock_wezterm = {
  home_dir = "C:/Users/test",
  font = function(x) return x end,
  truncate_right = function(s, n) return s:sub(1, n) end,
  on = function() end,
  action_callback = function(fn) return fn end,
  action = setmetatable({}, {
    __index = function(_, k) return function(...) return { k, ... } end end,
  }),
  time = { call_after = function() end },
  url = { parse = function() return nil end },
  run_child_process = function()
    return true, "C:\\\\Users\\\\test\\\\Desktop\\\\proj-a\\nC:\\\\Users\\\\test\\\\.local\\\\share\\\\chezmoi\\n", ""
  end,
}
package.loaded["wezterm"] = mock_wezterm
local cfg = assert(loadfile([[__WEZ__]]))()

local by_key = {}
for _, k in ipairs(cfg.keys) do
  by_key[k.mods .. ":" .. k.key] = k.action
end

assert(by_key["CTRL|SHIFT:K"][1] == "ScrollToPrompt" and by_key["CTRL|SHIFT:K"][2] == -1)
assert(by_key["CTRL|SHIFT:J"][1] == "ScrollToPrompt" and by_key["CTRL|SHIFT:J"][2] == 1)
assert(by_key["CTRL|SHIFT:X"] ~= nil)
assert(by_key["CTRL|SHIFT:Y"][1] == "CharSelect")

local selector = nil
local spawned = {}
local split_called = false
local title_set = nil
local fake_tab = { set_title = function(_, t) title_set = t end }
local fake_pane = { split = function(_, opts) split_called = opts end }
local fake_mux = {
  spawn_tab = function(_, opts)
    table.insert(spawned, opts)
    return fake_tab, fake_pane
  end,
}
local fake_win = {
  perform_action = function(_, a) selector = a end,
  mux_window = function() return fake_mux end,
}

-- Dev workspace sessionizer (Ctrl+Shift+Alt+S)
by_key["CTRL|SHIFT|ALT:S"](fake_win, nil)
assert(selector and selector[1] == "InputSelector", "expected InputSelector")
local opts = selector[2]
assert(opts.fuzzy == true and #opts.choices == 2, "expected 2 deduplicated choices")
opts.action(fake_win, nil, opts.choices[1].id, opts.choices[1].label)
assert(#spawned == 1 and spawned[1].cwd == "C:\\\\Users\\\\test\\\\Desktop\\\\proj-a")
assert(title_set == "proj-a", "expected tab title proj-a, got: " .. tostring(title_set))
assert(split_called and split_called.direction == "Right" and split_called.size == 0.35)
""".replace("__WEZ__", str(wt_path)),
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["nvim", "--headless", "-u", "NONE", f"+luafile {harness}", "+qa"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"WezTerm sessionizer Lua test failed:\n{proc.stderr}\n{proc.stdout}"


def test_powershell_profile_osc133_osc7_mise_atuin_carapace_and_sessionizer(tmp_path):
    text = _read_all_ps_profile_text()
    ps_path = REPO_ROOT / "home" / ".chezmoitemplates" / "powershell" / "20-prompt-and-shell.ps1"

    for token in (
        "__Format-Osc7Cwd",
        "__Test-MiseConfigInTree",
        "__Invoke-MiseHookEnv",
        "133;A",
        "133;B",
        "133;C",
        "133;D;",
        "ATUIN_POWERSHELL_PROMPT_OFFSET",
        "CARAPACE_BRIDGES",
        "function mise",
        "function p {",
        "function pdev",
        "function pn",
    ):
        assert token in text

    proj_with_mise = tmp_path / "with_mise" / "nested" / "sub"
    proj_with_mise.mkdir(parents=True)
    (tmp_path / "with_mise" / "mise.toml").write_text('[tools]\nnode = "22"\n', encoding="utf-8")
    plain_dir = tmp_path / "plain_dir"
    plain_dir.mkdir(parents=True)

    probe = (
        "$errs = $null; "
        f"$ast = [System.Management.Automation.Language.Parser]::ParseFile('{ps_path}', [ref]$null, [ref]$errs); "
        "foreach ($name in @('script:__Format-Osc7Cwd', 'script:__Test-MiseConfigInTree')) { "
        "  $fn = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq $name }, $true); "
        "  if ($null -eq $fn) { throw \"Missing $name\" }; "
        "  Invoke-Expression $fn.Extent.Text "
        "}; "
        "$osc = script:__Format-Osc7Cwd 'C:\\Users\\dev\\My Projects\\app'; "
        "$esc = [char]27; $bel = [char]7; "
        "if ($osc -ne \"${esc}]7;file://localhost/C:/Users/dev/My%20Projects/app${bel}\") { throw \"Unexpected OSC 7: $osc\" }; "
        f"if (-not (script:__Test-MiseConfigInTree '{proj_with_mise}')) {{ throw 'Expected mise.toml to be detected up tree' }}; "
        f"if (script:__Test-MiseConfigInTree '{plain_dir}') {{ throw 'Expected false when no mise config exists' }}"
    )
    proc = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", probe],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"PowerShell Block A probe failed:\n{proc.stderr}\n{proc.stdout}"


def test_yazi_plugins_and_modern_cli_toolchain():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    by_name = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    expected_pkgs = {
        "hyperfine": "main",
        "yq": "main",
        "tealdeer": "main",
        "xh": "main",
        "dust": "main",
        "procs": "main",
        "sd": "main",
        "difftastic": "main",
        "glow": "main",
        "just": "main",
        "lazysql": "extras",
    }
    bootstrap_text = (REPO_ROOT / "bootstrap.ps1").read_text(encoding="utf-8")
    assert "home\\dot_config\\scoop\\packages.json" in bootstrap_text
    for name, source in expected_pkgs.items():
        assert by_name.get(name) == source, f"Missing {source}/{name} in packages.json"

    yazi_dir = REPO_ROOT / "home" / "AppData" / "Roaming" / "yazi" / "config"
    pkg_toml = tomllib.loads((yazi_dir / "package.toml").read_text(encoding="utf-8"))
    uses = {d["use"] for d in pkg_toml["plugin"]["deps"]}
    for dep in (
        "yazi-rs/plugins:mime-ext",
        "yazi-rs/plugins:smart-enter",
        "yazi-rs/plugins:git",
        "yazi-rs/plugins:full-border",
        "yazi-rs/plugins:jump-to-char",
    ):
        assert dep in uses

    init_lua = (yazi_dir / "init.lua").read_text(encoding="utf-8")
    assert 'require("full-border"):setup' in init_lua
    assert 'require("git"):setup' in init_lua

    yazi_cfg = tomllib.loads((yazi_dir / "yazi.toml").read_text(encoding="utf-8"))
    fetchers = yazi_cfg["plugin"]["prepend_fetchers"]
    assert any(f.get("run") == "git" and f.get("url") == "*" for f in fetchers)

    keymap_cfg = tomllib.loads((yazi_dir / "keymap.toml").read_text(encoding="utf-8"))
    runs = [k["run"] for k in keymap_cfg["mgr"]["prepend_keymap"]]
    assert "plugin smart-enter" in runs
    assert "plugin jump-to-char" in runs
    assert any("lazygit" in r for r in runs)
    assert any("glow" in r for r in runs)

    ps_text = _read_all_ps_profile_text()
    for fn in ("function db", "function mdv", "function dft"):
        assert fn in ps_text

    git_text = (REPO_ROOT / "home" / "dot_gitconfig.tmpl").read_text(encoding="utf-8")
    assert "dft = -c diff.external=difft diff" in git_text


def test_stage3_cli_git_worktree_fzf_and_gitleaks():
    pkg_path = REPO_ROOT / "home" / "dot_config" / "scoop" / "packages.json"
    by_name = {app["Name"]: app["Source"] for app in json.loads(pkg_path.read_text(encoding="utf-8"))["apps"]}
    for name in ("ast-grep", "fx", "gitleaks", "jq", "poppler"):
        assert by_name.get(name) == "main", f"Missing main/{name} in packages.json"

    ps_text = _read_all_ps_profile_text()
    for marker in (
        "function fcd",
        "function rgi",
        "function gw",
        "function fgb",
        "function fgl",
        "function fgs",
        "-Chord 'Ctrl+Alt+d'",
        "-Chord 'Ctrl+Alt+f'",
        "'ast-grep'",
        "'fx'",
        "'gitleaks'",
    ):
        assert marker in ps_text, f"Missing Stage 3 PowerShell feature: {marker}"

    gl_cfg = REPO_ROOT / ".gitleaks.toml"
    hook = REPO_ROOT / ".githooks" / "pre-commit"
    ci_yml = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert gl_cfg.is_file(), "Missing .gitleaks.toml"
    assert hook.is_file() and "gitleaks protect --staged" in hook.read_text(encoding="utf-8")
    assert "gitleaks dir . --config .gitleaks.toml" in ci_yml.read_text(encoding="utf-8")

    if shutil.which("pwsh"):
        for mod_path in _all_ps_modules():
            ps_check = (
                "$errs = $null; "
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{mod_path}', [ref]$null, [ref]$errs); "
                "if ($errs.Count -gt 0) { $errs | ForEach-Object { Write-Error $_.Message }; exit 1 }"
            )
            res = subprocess.run(
                ["pwsh", "-NoProfile", "-Command", ps_check],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            assert res.returncode == 0, f"PowerShell syntax error in {mod_path.name}:\n{res.stderr}"


