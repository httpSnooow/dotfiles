-- Pull in the wezterm API
local wezterm = require("wezterm")
local act = wezterm.action
-- local mux = wezterm.mux
-- This will hold the configuration.
-- anterior: local config = wezterm.config_builder() (re-valida struct Rust a cada chave: +326ms no cold start)
local config = {}
-- local gpus = wezterm.gui.enumerate_gpus()
-- config.webgpu_preferred_adapter = gpus[1]
-- config.front_end = "WebGpu"

-- anterior: config.front_end = "WebGpu" (vazava ~220MB RAM e ~700 handles/janela via cli spawn no Windows + half-render no tile)
config.front_end = "OpenGL"
-- anterior: config.max_fps = 144 (picos de GPU em streaming de saída / TUIs)
config.max_fps = 60
config.default_cursor_style = "BlinkingBlock"
-- anterior: config.animation_fps = 60 (mantinha ~5% CPU em idle só fazendo fade do cursor)
config.animation_fps = 1
config.cursor_blink_rate = 500
config.cursor_blink_ease_in = "Constant"
config.cursor_blink_ease_out = "Constant"
config.scrollback_lines = 8000
config.warn_about_missing_glyphs = false
config.term = "xterm-256color" -- Set the terminal type

-- anterior: config.font_dirs = { wezterm.home_dir .. "/.wezterm_fonts" }
-- JetBrainsMono Nerd Font já está instalada em C:\Windows\Fonts (DirectWrite), evitando varrer 98 TTF (~235MB) no boot frio
config.check_for_updates = false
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
-- anterior: config.window_background_opacity = 0.84 (anteriormente 0.7)
config.window_background_opacity = 0.75
config.win32_system_backdrop = "Disable"
-- anterior: config.prefer_egl = false (forçava WGL atio6axx.dll com ~475MB Priv e ~210MB VRAM em 1 painel)
config.prefer_egl = true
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
    local pane = tab.active_pane
    local raw_title = (pane and pane.title) or ""
    -- Se o título for um caminho completo de executável (ex: C:\Users\...\pwsh.exe), prefere a pasta atual (CWD)
    local is_shell_path = raw_title:match("[/\\]pwsh%.exe$") or raw_title:match("[/\\]powershell%.exe$") or raw_title:match("^pwsh%.exe$")
    if is_shell_path and pane and pane.current_working_dir then
      local cwd_uri = pane.current_working_dir
      local cwd_path = type(cwd_uri) == "userdata" and cwd_uri.file_path or tostring(cwd_uri)
      if cwd_path and #cwd_path > 0 then
        cwd_path = cwd_path:gsub("^/(%a:)", "%1"):gsub("\\", "/"):gsub("/+$", "")
        local home = wezterm.home_dir:gsub("\\", "/"):gsub("/+$", "")
        if cwd_path:lower() == home:lower() then
          title = "~"
        else
          title = cwd_path:match("([^/]+)$") or cwd_path
        end
      end
    end
    if not title or #title == 0 then
      title = raw_title:gsub("%.exe$", "")
      -- Evita exibir paths gigantes de executáveis truncados na aba
      if title:match("^%a:[/\\]") then
        title = title:match("([^/\\]+)$") or title
      end
    end
  end
  title = wezterm.truncate_right(title, math.max(8, max_width - 6))
  local index = tab.tab_index + 1

  local is_frosted = cfg.win32_system_backdrop == "Acrylic"
  local active_bg = is_frosted and "#434c5e" or "#3b4252"
  local active_idx = "#88c0d0"
  local active_fg = "#eceff4"
  local inactive_bg = "#2e3440"
  local inactive_fg = hover and "#d8dee9" or "#616e88"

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

-- background backdrop toggling (Ctrl+Shift+Alt+E):
-- padrão (transparente limpo 0.75 em base.background) <-> secundário (vidro fosco: Acrylic + 0.78 em base.surface)
-- anterior: Acrylic + 0.88 em base.background (ficava quase preto pelo double-darkening do DWM)
wezterm.on("toggle-colorscheme", function(window, _pane)
  local overrides = window:get_config_overrides() or {}
  if overrides.win32_system_backdrop == "Acrylic" then
    overrides.win32_system_backdrop = nil
    overrides.window_background_opacity = nil
    overrides.text_background_opacity = nil
    overrides.colors = nil
  else
    local frosted_colors = {}
    for k, v in pairs(config.colors) do
      frosted_colors[k] = v
    end
    frosted_colors.background = "#3b4252" -- base.surface
    overrides.win32_system_backdrop = "Acrylic"
    overrides.window_background_opacity = 0.78
    overrides.text_background_opacity = 1.0
    overrides.colors = frosted_colors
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

-- Focus Trail helpers: calcula posicao exata do cursor de texto em pixels relativos a janela
-- (usado por ~/.glzr/focus-trail/glazewm-focus-trail.exe na troca de janelas e de paineis).
local _focus_trail_seq = 0
local function compute_cursor_rel_pos(window, target_pane)
  if not window or not target_pane then
    return nil
  end

  local tab = window:active_tab()
  if not tab then
    return nil
  end

  local dims = window:get_dimensions()
  local tab_size = tab:get_size()
  if not dims or not tab_size or not tab_size.cols or not tab_size.rows then
    return nil
  end
  if tab_size.cols <= 0 or tab_size.rows <= 0 then
    return nil
  end

  local cursor = target_pane:get_cursor_position()
  if not cursor then
    return nil
  end

  local target_id = target_pane:pane_id()
  local pane_left = 0
  local pane_top = 0
  local panes_info = tab:panes_with_info()
  if panes_info then
    local matched = false
    for _, info in ipairs(panes_info) do
      if info.pane and info.pane:pane_id() == target_id then
        if info.is_zoomed then
          pane_left = 0
          pane_top = 0
        else
          pane_left = info.left or 0
          pane_top = info.top or 0
        end
        matched = true
        break
      end
    end
    if not matched then
      for _, info in ipairs(panes_info) do
        if info.is_active then
          if info.is_zoomed then
            pane_left = 0
            pane_top = 0
          else
            pane_left = info.left or 0
            pane_top = info.top or 0
          end
          break
        end
      end
    end
  end

  -- cursor.y e um indice estavel no scrollback; subtrair physical_top converte para linha visivel
  local p_dims = target_pane:get_dimensions()
  local physical_top = (p_dims and p_dims.physical_top) or 0
  local viewport_rows = (p_dims and p_dims.viewport_rows) or tab_size.rows
  local vis_y = (cursor.y or 0) - physical_top
  if vis_y < 0 then
    vis_y = 0
  elseif vis_y >= viewport_rows then
    vis_y = math.max(0, viewport_rows - 1)
  end

  local cfg = window:effective_config()
  local pad = (cfg and cfg.window_padding) or {}
  local pad_left = (type(pad.left) == "number") and pad.left or 10
  local pad_top = (type(pad.top) == "number") and pad.top or 8

  local cell_w = tab_size.pixel_width / tab_size.cols
  local cell_h = tab_size.pixel_height / tab_size.rows

  local tab_bar_h = 0
  local mux_win = window:mux_window()
  local tabs = mux_win and mux_win:tabs() or nil
  local tab_bar_enabled = not (cfg and cfg.enable_tab_bar == false)
  local has_tab_bar = tab_bar_enabled and ((tabs and #tabs > 1) or (cfg and cfg.hide_tab_bar_if_only_one_tab == false))
  if has_tab_bar and not (cfg and cfg.tab_bar_at_bottom) then
    tab_bar_h = cell_h
  end

  local col = pane_left + (cursor.x or 0)
  local row = pane_top + vis_y
  return {
    rel_x = pad_left + (col + 0.5) * cell_w,
    rel_y = tab_bar_h + pad_top + (row + 0.5) * cell_h,
    pixel_w = dims.pixel_width or 0,
    pixel_h = dims.pixel_height or 0,
    win_id = window:window_id() or 0,
  }
end

local function write_focus_trail_json(filename, win_id, payload)
  local base_dir = wezterm.home_dir .. "/.glzr/focus-trail/"
  local out_path = base_dir .. filename
  local tmp_path = base_dir .. filename .. "." .. tostring(win_id) .. ".tmp"
  local f = io.open(tmp_path, "w")
  if f then
    f:write(payload)
    f:close()
    os.remove(out_path)
    os.rename(tmp_path, out_path)
  end
end

local function activate_pane_with_trail(direction)
  return wezterm.action_callback(function(window, pane)
    local old_id = pane and pane:pane_id() or nil
    local ok_from, from_pos = pcall(compute_cursor_rel_pos, window, pane)

    window:perform_action(act.ActivatePaneDirection(direction), pane)

    local function emit_if_changed()
      pcall(function()
        if not ok_from or not from_pos then
          return
        end
        local new_pane = window:active_pane()
        if not new_pane or new_pane:pane_id() == old_id then
          return
        end
        local to_pos = compute_cursor_rel_pos(window, new_pane)
        if not to_pos then
          return
        end
        _focus_trail_seq = _focus_trail_seq + 1
        local seq = (os.time() * 1000) + (_focus_trail_seq % 1000)
        write_focus_trail_json(
          "wezterm-pane.json",
          to_pos.win_id,
          string.format(
            '{"fromRelX":%.2f,"fromRelY":%.2f,"toRelX":%.2f,"toRelY":%.2f,"pixelW":%d,"pixelH":%d,"winId":%d,"seq":%d}',
            from_pos.rel_x, from_pos.rel_y, to_pos.rel_x, to_pos.rel_y,
            to_pos.pixel_w, to_pos.pixel_h, to_pos.win_id, seq
          )
        )
      end)
    end

    local immediate = window:active_pane()
    if immediate and immediate:pane_id() ~= old_id then
      emit_if_changed()
    else
      wezterm.time.call_after(0.015, emit_if_changed)
    end
  end)
end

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
  {
    key = "h",
    mods = "CTRL|ALT",
    action = activate_pane_with_trail("Left"),
  },
  {
    key = "j",
    mods = "CTRL|ALT",
    action = activate_pane_with_trail("Down"),
  },
  {
    key = "k",
    mods = "CTRL|ALT",
    action = activate_pane_with_trail("Up"),
  },
  {
    key = "l",
    mods = "CTRL|ALT",
    action = activate_pane_with_trail("Right"),
  },
  { key = "9", mods = "CTRL", action = act.PaneSelect },
  { key = "Z", mods = "CTRL|SHIFT", action = act.TogglePaneZoomState },
  { key = "L", mods = "CTRL|SHIFT", action = act.ShowDebugOverlay },
  {
    key = "o",
    mods = "CTRL|ALT",
    -- toggling opacity: 1.0 (opaco focado, sem Acrylic) <-> padrão da config (0.75)
    action = wezterm.action_callback(function(window, _)
      local overrides = window:get_config_overrides() or {}
      if overrides.window_background_opacity == 1.0 then
        overrides.window_background_opacity = nil
        overrides.win32_system_backdrop = nil
        overrides.text_background_opacity = nil
        overrides.colors = nil
      else
        overrides.window_background_opacity = 1.0
        overrides.win32_system_backdrop = nil
        overrides.text_background_opacity = nil
        overrides.colors = nil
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
  background = "#2e3440", -- base.background (dark purple)
  foreground = "#eceff4", -- base.text
  cursor_border = "#88c0d0", -- accent.rose
  cursor_bg = "#88c0d0", -- accent.rose
  cursor_fg = "#2e3440", -- base.background
  selection_bg = "#434c5e", -- base.overlay
  selection_fg = "#eceff4", -- base.text

  ansi = {
    "#434c5e", -- black   (ansi.black)
    "#bf616a", -- red     (ansi.red)
    "#a3be8c", -- green   (ansi.green)
    "#ebcb8b", -- yellow  (ansi.yellow)
    "#81a1c1", -- blue    (ansi.blue)
    "#b48ead", -- magenta (ansi.magenta)
    "#88c0d0", -- cyan    (ansi.cyan)
    "#e5e9f0", -- white   (ansi.white)
  },
  brights = {
    "#616e88", -- bright black   (ansi.bright_black)
    "#cf7880", -- bright red     (ansi.bright_red)
    "#b5cca2", -- bright green   (ansi.bright_green)
    "#f2daa9", -- bright yellow  (ansi.bright_yellow)
    "#95b3d1", -- bright blue    (ansi.bright_blue)
    "#c6a5c0", -- bright magenta (ansi.bright_magenta)
    "#8fbcbb", -- bright cyan    (ansi.bright_cyan)
    "#eceff4", -- bright white   (ansi.bright_white)
  },

  tab_bar = {
    background = "#2e3440",
    -- background = "rgba(0, 0, 0, 0%)",
    active_tab = {
      bg_color = "#2e3440",
      fg_color = "#88c0d0",
      intensity = "Normal",
      underline = "None",
      italic = false,
      strikethrough = false,
    },
    inactive_tab = {
      bg_color = "#2e3440",
      fg_color = "#eceff4",
      intensity = "Normal",
      underline = "None",
      italic = false,
      strikethrough = false,
    },

    new_tab = {
      -- bg_color = "rgba(59, 34, 76, 50%)",
      bg_color = "#2e3440",
      fg_color = "white",
    },
  },
}

config.window_frame = {
  font = wezterm.font({ family = "JetBrainsMono Nerd Font", weight = "Regular" }),
  active_titlebar_bg = "#2e3440",
  -- active_titlebar_bg = "#181616",
}

config.window_decorations = "NONE"
-- config.window_decorations = "INTEGRATED_BUTTONS | RESIZE"
-- config.window_decorations = "NONE | RESIZE"
-- config.window_decorations = "RESIZE"
-- anterior: config.default_prog = { "pwsh.exe", "-NoLogo" } (passava pelo shim do Scoop)
config.default_prog = { wezterm.home_dir .. "/scoop/apps/pwsh/current/pwsh.exe", "-NoLogo" }
config.window_close_confirmation = "NeverPrompt"
config.exit_behavior = "Close"
config.exit_behavior_messaging = "None"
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
    -- Decodifica %20 e caracteres acentuados percent-encoded
    path = path:gsub("%%(%x%x)", function(hex)
      return string.char(tonumber(hex, 16))
    end)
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

-- Focus Trail: publica a posicao exata do cursor de texto ao focar/desfocar a janela
-- (usado por ~/.glzr/focus-trail/glazewm-focus-trail.exe no modo "action").
-- Para desativar, basta comentar este bloco.
wezterm.on("window-focus-changed", function(window, pane)
  pcall(function()
    local pos = compute_cursor_rel_pos(window, pane)
    if not pos then
      return
    end

    _focus_trail_seq = _focus_trail_seq + 1
    local seq = (os.time() * 1000) + (_focus_trail_seq % 1000)
    local filename = window:is_focused() and "wezterm-focus.json" or "wezterm-blur.json"
    write_focus_trail_json(
      filename,
      pos.win_id,
      string.format(
        '{"relX":%.2f,"relY":%.2f,"pixelW":%d,"pixelH":%d,"winId":%d,"seq":%d}',
        pos.rel_x, pos.rel_y, pos.pixel_w, pos.pixel_h, pos.win_id, seq
      )
    )
  end)
end)

-- and finally, return the configuration to wezterm
return config
