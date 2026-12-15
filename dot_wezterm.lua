-- Pull in the wezterm API
local wezterm = require("wezterm")
local act = wezterm.action
-- local mux = wezterm.mux
-- This will hold the configuration.
local config = wezterm.config_builder()
-- local gpus = wezterm.gui.enumerate_gpus()
-- config.webgpu_preferred_adapter = gpus[1]
-- config.front_end = "WebGpu"

-- config.front_end = "OpenGL"
config.front_end = "WebGpu"
config.max_fps = 144
config.default_cursor_style = "BlinkingBlock"
-- anterior: config.animation_fps = 1
config.animation_fps = 60
config.cursor_blink_rate = 500
config.term = "xterm-256color" -- Set the terminal type

config.font_dirs = { wezterm.home_dir .. "/.wezterm_fonts" }
config.font = wezterm.font("JetBrainsMono Nerd Font")
-- config.font = wezterm.font("Monocraft Nerd Font")
-- config.font = wezterm.font("FiraCode Nerd Font Mono")
-- config.font = wezterm.font("JetBrains Mono Regular")
-- config.cell_width = 0.9
config.cell_width = 1.0
-- config.font = wezterm.font("Menlo Regular")
-- config.font = wezterm.font("Hasklig")
-- config.font = wezterm.font("Monoid Retina")
-- config.font = wezterm.font("InputMonoNarrow")
-- config.font = wezterm.font("mononoki Regular")
-- config.font = wezterm.font("Iosevka")
-- config.font = wezterm.font("M+ 1m")
-- config.font = wezterm.font("Hack Regular")
-- config.cell_width = 0.9
config.window_background_opacity = 0.7
config.win32_system_backdrop = "Disable"
config.prefer_egl = false
-- config.font_size = 13.0
config.font_size = 12.0
config.adjust_window_size_when_changing_font_size = false

-- config.window_padding = {
--   left = 0,
--   right = 0,
--   top = 0,
--   bottom = 0,
-- }
config.window_padding = {
  left = 10,
  right = 10,
  top = 8,
  bottom = 8,
}

-- tabs (flat minimalista Rosé Pine quando 2+ abas abertas)
config.hide_tab_bar_if_only_one_tab = true
-- anterior: config.use_fancy_tab_bar = true
config.use_fancy_tab_bar = false
config.tab_max_width = 28
config.show_new_tab_button_in_tab_bar = false
-- config.tab_bar_at_bottom = true

wezterm.on("format-tab-title", function(tab, _tabs, _panes, cfg, hover, max_width)
  local title = tab.tab_title
  if not title or #title == 0 then
    title = tab.active_pane.title
  end
  title = title:gsub("%.exe$", "")
  title = wezterm.truncate_right(title, math.max(8, max_width - 6))
  local index = tab.tab_index + 1

  local is_dawn = cfg.colors and cfg.colors.background == "#faf4ed"
  local active_bg = is_dawn and "#f2e9e1" or "#1a1720"
  local active_idx = is_dawn and "#907aa9" or "#bea3c7"
  local active_fg = is_dawn and "#575279" or "#f8f2f5"
  local inactive_bg = is_dawn and "#faf4ed" or "#0c0b0f"
  local inactive_fg = hover and (is_dawn and "#575279" or "#908caa") or (is_dawn and "#797593" or "#6e6a86")

  if tab.is_active then
    return {
      { Background = { Color = active_bg } },
      { Foreground = { Color = active_idx } },
      { Text = " " .. index .. " " },
      { Foreground = { Color = active_fg } },
      { Text = title .. " " },
    }
  end

  return {
    { Background = { Color = inactive_bg } },
    { Foreground = { Color = inactive_fg } },
    { Text = " " .. index .. " " .. title .. " " },
  }
end)

-- config.inactive_pane_hsb = {
-- 	saturation = 0.0,
-- 	brightness = 1.0,
-- }

-- This is where you actually apply your config choices
--

-- color scheme toggling (Rosé Pine Nebula <-> Rosé Pine Dawn)
-- anterior: alternava entre "Zenburn" e "Cloud (terminal.sexy)"
local rose_pine_dawn = {
  background = "#faf4ed",
  foreground = "#575279",
  cursor_border = "#907aa9",
  cursor_bg = "#907aa9",
  cursor_fg = "#faf4ed",
  selection_bg = "#dfdad9",
  selection_fg = "#575279",
  ansi = {
    "#f2e9e1",
    "#b4637a",
    "#286983",
    "#ea9d34",
    "#56949f",
    "#907aa9",
    "#d7827e",
    "#575279",
  },
  brights = {
    "#9893a5",
    "#b4637a",
    "#286983",
    "#ea9d34",
    "#56949f",
    "#907aa9",
    "#d7827e",
    "#575279",
  },
  tab_bar = {
    background = "#faf4ed",
    active_tab = { bg_color = "#f2e9e1", fg_color = "#907aa9" },
    inactive_tab = { bg_color = "#faf4ed", fg_color = "#797593" },
    new_tab = { bg_color = "#faf4ed", fg_color = "#575279" },
  },
}

wezterm.on("toggle-colorscheme", function(window, _pane)
  local overrides = window:get_config_overrides() or {}
  if overrides.colors then
    overrides.colors = nil
    overrides.window_background_opacity = nil
  else
    overrides.colors = rose_pine_dawn
    overrides.window_background_opacity = 0.94
  end
  window:set_config_overrides(overrides)
end)

-- Quick Select (Ctrl+Shift+Space): copia hashes Git, UUIDs, paths e URLs sem usar o mouse
config.quick_select_patterns = {
  "[0-9a-f]{7,40}",
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
  "[A-Za-z]:\\\\[\\w\\.\\-\\\\/]+",
  "https?://[^\\s\\)\\]\"'<>]+",
}

-- keymaps
config.keys = {
  {
    key = "E",
    mods = "CTRL|SHIFT|ALT",
    action = wezterm.action.EmitEvent("toggle-colorscheme"),
  },
  {
    key = "h",
    mods = "CTRL|SHIFT|ALT",
    action = wezterm.action.SplitPane({
      direction = "Right",
      size = { Percent = 50 },
    }),
  },
  {
    key = "v",
    mods = "CTRL|SHIFT|ALT",
    action = wezterm.action.SplitPane({
      direction = "Down",
      size = { Percent = 50 },
    }),
  },
  {
    key = "U",
    mods = "CTRL|SHIFT",
    action = act.AdjustPaneSize({ "Left", 5 }),
  },
  {
    key = "I",
    mods = "CTRL|SHIFT",
    action = act.AdjustPaneSize({ "Down", 5 }),
  },
  {
    key = "O",
    mods = "CTRL|SHIFT",
    action = act.AdjustPaneSize({ "Up", 5 }),
  },
  {
    key = "P",
    mods = "CTRL|SHIFT",
    action = act.AdjustPaneSize({ "Right", 5 }),
  },
  { key = "9", mods = "CTRL", action = act.PaneSelect },
  { key = "L", mods = "CTRL", action = act.ShowDebugOverlay },
  {
    key = "O",
    mods = "CTRL|ALT",
    -- toggling opacity
    action = wezterm.action_callback(function(window, _)
      local overrides = window:get_config_overrides() or {}
      if overrides.window_background_opacity == 1.0 then
        overrides.window_background_opacity = 0.9
      else
        overrides.window_background_opacity = 1.0
      end
      window:set_config_overrides(overrides)
    end),
  },
}

-- Rose Pine / Nebula palette (source of truth: ~/.config/colors/palette.yaml)
-- config.color_scheme = "Cloud (terminal.sexy)"
config.colors = {
  -- background = '#3b224c',
  -- background = "#181616", -- vague.nvim bg
  -- background = "#080808", -- almost black
  background = "#0c0b0f", -- base.background (dark purple)
  foreground = "#f8f2f5", -- base.text
  cursor_border = "#bea3c7", -- accent.rose
  cursor_bg = "#bea3c7", -- accent.rose
  cursor_fg = "#0c0b0f", -- base.background
  selection_bg = "#26222f", -- base.overlay
  selection_fg = "#f8f2f5", -- base.text

  ansi = {
    "#26222f", -- black   (base.overlay)
    "#eb6f92", -- red     (accent.love)
    "#31748f", -- green   (accent.pine)
    "#f6c177", -- yellow  (accent.gold)
    "#9ccfd8", -- blue    (accent.foam)
    "#c4a7e7", -- magenta (accent.iris)
    "#bea3c7", -- cyan    (accent.rose)
    "#f8f2f5", -- white   (base.text)
  },
  brights = {
    "#6e6a86", -- bright black   (base.muted)
    "#eb6f92", -- bright red     (accent.love)
    "#3e8fb0", -- bright green   (pine soft)
    "#f6c177", -- bright yellow  (accent.gold)
    "#9ccfd8", -- bright blue    (accent.foam)
    "#c4a7e7", -- bright magenta (accent.iris)
    "#d4bddb", -- bright cyan    (rose soft)
    "#f8f2f5", -- bright white   (base.text)
  },

  tab_bar = {
    background = "#0c0b0f",
    -- background = "rgba(0, 0, 0, 0%)",
    active_tab = {
      bg_color = "#0c0b0f",
      fg_color = "#bea3c7",
      intensity = "Normal",
      underline = "None",
      italic = false,
      strikethrough = false,
    },
    inactive_tab = {
      bg_color = "#0c0b0f",
      fg_color = "#f8f2f5",
      intensity = "Normal",
      underline = "None",
      italic = false,
      strikethrough = false,
    },

    new_tab = {
      -- bg_color = "rgba(59, 34, 76, 50%)",
      bg_color = "#0c0b0f",
      fg_color = "white",
    },
  },
}

config.window_frame = {
  font = wezterm.font({ family = "JetBrainsMono Nerd Font", weight = "Regular" }),
  active_titlebar_bg = "#0c0b0f",
  -- active_titlebar_bg = "#181616",
}

config.window_decorations = "NONE"
-- config.window_decorations = "INTEGRATED_BUTTONS | RESIZE"
-- config.window_decorations = "NONE | RESIZE"
-- config.window_decorations = "RESIZE"
-- anterior: config.default_prog = { "powershell.exe", "-NoLogo" }
config.default_prog = { "pwsh.exe", "-NoLogo" }
config.initial_cols = 80
-- config.window_background_image = "C:/dev/misc/berk.png"
-- config.window_background_image_hsb = {
-- 	brightness = 0.1,
-- }

-- wezterm.on("gui-startup", function(cmd)
-- 	local args = {}
-- 	if cmd then
-- 		args = cmd.args
-- 	end
--
-- 	local tab, pane, window = mux.spawn_window(cmd or {})
-- 	-- window:gui_window():maximize()
-- 	-- window:gui_window():set_position(0, 0)
-- end)

-- Config anterior: sem handler "open-uri" nem "config.mouse_bindings" customizados
-- (usava o comportamento padrao do WezTerm para links).
-- Para voltar ao comportamento anterior, basta comentar o bloco abaixo.

-- Abre links file:// em um split lateral com Neovim read-only (-R) sem sair do chat
wezterm.on("open-uri", function(window, pane, uri)
  local ok, url = pcall(wezterm.url.parse, uri)
  if ok and url and url.scheme == "file" and url.file_path and url.file_path ~= "" then
    local path = url.file_path:gsub("^/(%a:)", "%1")
    local args = { "nvim", "-R" }

    if url.fragment then
      local line = url.fragment:match("^L(%d+)")
      if line then
        table.insert(args, "+" .. line)
      end
    end
    table.insert(args, path)

    pane:split({
      direction = "Right",
      size = 0.45,
      args = args,
    })
    return false
  end
end)

-- Faz Ctrl+Clique abrir links mesmo quando um TUI (como o agy) captura o mouse
config.mouse_bindings = {
  {
    event = { Down = { streak = 1, button = "Left" } },
    mods = "CTRL",
    mouse_reporting = false,
    action = act.Nop,
  },
  {
    event = { Up = { streak = 1, button = "Left" } },
    mods = "CTRL",
    mouse_reporting = false,
    action = act.OpenLinkAtMouseCursor,
  },
  {
    event = { Down = { streak = 1, button = "Left" } },
    mods = "CTRL",
    mouse_reporting = true,
    action = act.Nop,
  },
  {
    event = { Up = { streak = 1, button = "Left" } },
    mods = "CTRL",
    mouse_reporting = true,
    action = act.OpenLinkAtMouseCursor,
  },
}

-- and finally, return the configuration to wezterm
return config
