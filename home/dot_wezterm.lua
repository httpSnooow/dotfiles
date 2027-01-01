-- Pull in the wezterm API
local wezterm = require("wezterm")
local act = wezterm.action
-- local mux = wezterm.mux
-- This will hold the configuration.
-- Plain table avoids config_builder() Rust struct re-validation overhead (~326ms on cold start)
local config = {}
-- local gpus = wezterm.gui.enumerate_gpus()
-- config.webgpu_preferred_adapter = gpus[1]
-- config.front_end = "WebGpu"

-- OpenGL avoids WebGPU RAM/handle leaks and half-render tiling issues on Windows
config.front_end = "OpenGL"
-- 60 FPS caps GPU spikes during high-throughput TUI output
config.max_fps = 60
config.default_cursor_style = "BlinkingBlock"
-- 1 FPS animation avoids ~5% idle CPU spent on cursor fade
config.animation_fps = 1
config.cursor_blink_rate = 500
config.cursor_blink_ease_in = "Constant"
config.cursor_blink_ease_out = "Constant"
config.scrollback_lines = 8000
config.warn_about_missing_glyphs = false
config.term = "xterm-256color" -- Set the terminal type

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
config.window_background_opacity = 0.8
config.win32_system_backdrop = "Acrylic"
-- Manter 1.0: valores < 1.0 escurecem o fundo das células enquanto os glifos Powerline (caps /) ficam em 100%, criando costura nas pills
config.text_background_opacity = 1.0
-- EGL avoids WGL driver memory/VRAM overhead on AMD/Windows
config.prefer_egl = true
-- config.font_size = 13.0
config.font_size = 12.0
config.adjust_window_size_when_changing_font_size = false

local function terminal_padding()
  local path = wezterm.home_dir .. "/.config/wezterm-padding.local"
  wezterm.add_to_config_reload_watch_list(path)
  local file = io.open(path, "rb")
  if file then
    local raw = file:read(65) or ""
    file:close()
    local left, right, top, bottom = raw:match("^%s*(%d+)%s+(%d+)%s+(%d+)%s+(%d+)%s*$")
    if left and #raw <= 64 then
      left, right, top, bottom = tonumber(left), tonumber(right), tonumber(top), tonumber(bottom)
      if math.max(left, right, top, bottom) <= 96 then
        return { left = left, right = right, top = top, bottom = bottom }
      end
    end
  end
  return { left = 10, right = 10, top = 8, bottom = 8 }
end

config.window_padding = terminal_padding()

-- tabs (flat minimalista Rosé Pine quando 2+ abas abertas)
config.hide_tab_bar_if_only_one_tab = true
config.use_fancy_tab_bar = false
config.tab_max_width = 28
config.show_new_tab_button_in_tab_bar = false
-- config.tab_bar_at_bottom = true

-- Tokens de fundo/superfície sincronizados pelo palette.yaml (base vs terminal).
-- Em temas com fundo de terminal secundário (ex: Paper Minimal post-it), o tema
-- principal usa PALETTE_BASE_* (branco minimal) e Meh+E alterna para PALETTE_TERM_* (post-it).
local PALETTE_BASE_BG = "#0c0b0f" -- base.background
local PALETTE_BASE_SURFACE = "#1a1720" -- base.surface
local PALETTE_BASE_OVERLAY = "#26222f" -- base.overlay
local PALETTE_TERM_BG = "#0c0b0f" -- terminal.background
local PALETTE_TERM_SURFACE = "#1a1720" -- terminal.surface
local PALETTE_TERM_OVERLAY = "#26222f" -- terminal.overlay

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

  local has_alt_terminal_bg = PALETTE_TERM_BG:lower() ~= PALETTE_BASE_BG:lower()
  local cfg_bg = cfg and cfg.colors and cfg.colors.background
  local is_alt_bg_override = has_alt_terminal_bg and type(cfg_bg) == "string" and cfg_bg:lower() == PALETTE_TERM_BG:lower()
  local is_frosted = cfg.win32_system_backdrop == "Acrylic"
  local active_bg = is_alt_bg_override and PALETTE_TERM_SURFACE or (is_frosted and PALETTE_BASE_OVERLAY or PALETTE_BASE_SURFACE)
  local active_idx = "#bea3c7"
  local active_fg = "#f8f2f5"
  local inactive_bg = is_alt_bg_override and PALETTE_TERM_BG or PALETTE_BASE_BG
  local inactive_fg = hover and "#908caa" or "#6e6a86"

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

-- background backdrop / post-it toggle (Ctrl+Shift+Alt+E / Meh+E):
-- - temas glass/dark: vidro fosco Hyprland (Acrylic + 0.8, text_bg 1.0) <-> transparente limpo (0.75, sem Acrylic)
-- - temas com fundo secundário (ex: Paper Minimal): base.background sólido (branco minimal) <-> terminal.background (amarelo Post-it)
wezterm.on("toggle-colorscheme", function(window, _pane)
  local overrides = window:get_config_overrides() or {}
  if PALETTE_TERM_BG:lower() ~= PALETTE_BASE_BG:lower() then
    local cur_bg = overrides.colors and overrides.colors.background
    if type(cur_bg) == "string" and cur_bg:lower() == PALETTE_TERM_BG:lower() then
      overrides.win32_system_backdrop = nil
      overrides.window_background_opacity = nil
      overrides.text_background_opacity = nil
      overrides.colors = nil
      overrides.window_frame = nil
    else
      local alt_colors = {}
      for k, v in pairs(config.colors) do
        alt_colors[k] = v
      end
      alt_colors.background = PALETTE_TERM_BG
      alt_colors.cursor_fg = PALETTE_TERM_BG
      alt_colors.selection_bg = PALETTE_TERM_OVERLAY
      if config.colors.tab_bar then
        local tb = {}
        for k, v in pairs(config.colors.tab_bar) do
          if type(v) == "table" then
            local sub = {}
            for sk, sv in pairs(v) do
              sub[sk] = sv
            end
            tb[k] = sub
          else
            tb[k] = v
          end
        end
        tb.background = PALETTE_TERM_BG
        if tb.active_tab then
          tb.active_tab.bg_color = PALETTE_TERM_BG
        end
        if tb.inactive_tab then
          tb.inactive_tab.bg_color = PALETTE_TERM_BG
        end
        if tb.new_tab then
          tb.new_tab.bg_color = PALETTE_TERM_BG
        end
        alt_colors.tab_bar = tb
      end
      overrides.win32_system_backdrop = nil
      overrides.window_background_opacity = nil
      overrides.text_background_opacity = nil
      overrides.colors = alt_colors
      overrides.window_frame = {
        font = config.window_frame.font,
        active_titlebar_bg = PALETTE_TERM_BG,
      }
    end
  elseif overrides.win32_system_backdrop == "Disable" then
    overrides.win32_system_backdrop = nil
    overrides.window_background_opacity = nil
    overrides.text_background_opacity = nil
    overrides.colors = nil
  else
    overrides.win32_system_backdrop = "Disable"
    overrides.window_background_opacity = 0.75
    overrides.text_background_opacity = nil
    overrides.colors = nil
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
  local pad_left = (type(pad.left) == "number") and pad.left or config.window_padding.left
  local pad_top = (type(pad.top) == "number") and pad.top or config.window_padding.top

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

-- Detecta o app TUI ativo no painel (caminha pela árvore de processos no ConPTY/Windows)
-- para corrigir Shift+Enter e Ctrl+Backspace em apps afetados por VT legado (agy) ou
-- defaults do tcell (micro), preservando codex, pwsh (PSReadLine) e nvim intactos.
local function basename_lower(path)
  if type(path) ~= "string" or #path == 0 then
    return ""
  end
  local base = path:match("([^/\\]+)$") or path
  return base:lower():gsub("%.exe$", "")
end

local function detect_tui_target(pane)
  if not pane then
    return nil
  end
  local found = {}
  local ok_fg, fg = pcall(function()
    return pane:get_foreground_process_name()
  end)
  if ok_fg and fg then
    local name = basename_lower(fg)
    if name ~= "" then
      found[name] = true
    end
  end

  local ok_info, info = pcall(function()
    return pane:get_foreground_process_info()
  end)
  if ok_info and type(info) == "table" then
    local function walk(proc, depth)
      if type(proc) ~= "table" or depth > 6 then
        return
      end
      local n = basename_lower(proc.name)
      if n ~= "" then
        found[n] = true
      end
      local e = basename_lower(proc.executable)
      if e ~= "" then
        found[e] = true
      end
      if type(proc.children) == "table" then
        for _, child in pairs(proc.children) do
          walk(child, depth + 1)
        end
      end
    end
    walk(info, 0)
  end

  local ok_title, title = pcall(function()
    return pane:get_title()
  end)
  if ok_title and type(title) == "string" and #title > 0 then
    local name = basename_lower(title)
    if name == "micro" or name == "nvim" or name == "vim" then
      found[name] = true
    else
      local tl = title:lower()
      if tl:match("%-%s*micro%s*$") or tl:match("^micro%s+%-") then
        found["micro"] = true
      end
    end
  end

  -- Se nvim/vim estiver aberto (ex.: Ctrl+G dentro do agy), mantém teclas nativas
  if found["nvim"] or found["vim"] then
    return nil
  end
  if found["agy"] then
    return "agy"
  end
  if found["micro"] then
    return "micro"
  end
  return nil
end

-- Encaminha Ctrl+Shift+Setas/Home/End ao micro via win32-input-mode (?9001h) para
-- permitir seleção de texto no pad sem conflitar com o padrão do WezTerm
-- (ActivatePaneDirection nas setas), preservando o comportamento padrão nos demais apps.
local function micro_ctrl_shift_nav(key, pane_dir, win32_seq)
  return {
    key = key,
    mods = "CTRL|SHIFT",
    action = wezterm.action_callback(function(window, pane)
      if detect_tui_target(pane) == "micro" then
        window:perform_action(act.SendString(win32_seq), pane)
      elseif pane_dir then
        window:perform_action(act.ActivatePaneDirection(pane_dir), pane)
      else
        window:perform_action(act.SendKey({ key = key, mods = "CTRL|SHIFT" }), pane)
      end
    end),
  }
end

-- Sessionizer de projetos (Ctrl+Shift+S / Ctrl+Shift+Alt+S):
-- Compatível com --always-new-process (sem wezterm-mux-server residente).
-- Consulta os diretórios mais frequentes no zoxide e abre aba nomeada (ou layout dev 2 painéis).
local function resolve_zoxide_exe()
  local local_app = os.getenv("LOCALAPPDATA") or ""
  if local_app ~= "" then
    local winget = local_app .. "\\Microsoft\\WinGet\\Packages\\ajeetdsouza.zoxide_Microsoft.Winget.Source_8wekyb3d8bbwe\\zoxide.exe"
    local f = io.open(winget, "rb")
    if f then
      f:close()
      return winget
    end
  end
  local scoop = wezterm.home_dir .. "/scoop/apps/zoxide/current/zoxide.exe"
  local sf = io.open(scoop, "rb")
  if sf then
    sf:close()
    return scoop
  end
  return "zoxide"
end

local function list_sessionizer_choices()
  local choices = {}
  local seen = {}
  local home_norm = wezterm.home_dir:gsub("\\", "/"):gsub("/+$", ""):lower()

  local function add_dir(raw)
    if type(raw) ~= "string" then
      return
    end
    local clean = raw:gsub("[\r\n]+$", ""):gsub("^%s+", ""):gsub("%s+$", "")
    if clean == "" then
      return
    end
    local norm = clean:gsub("\\", "/"):gsub("/+$", "")
    local key = norm:lower()
    if seen[key] then
      return
    end
    seen[key] = true
    local base = norm:match("([^/]+)$") or norm
    local display = norm
    if key == home_norm then
      base = "~"
      display = "~"
    elseif key:sub(1, #home_norm + 1) == home_norm .. "/" then
      display = "~" .. norm:sub(#home_norm + 1)
    end
    table.insert(choices, {
      id = clean,
      label = string.format("%-24s  %s", base, display),
    })
  end

  local ok, success, stdout = pcall(wezterm.run_child_process, { resolve_zoxide_exe(), "query", "-l" })
  if ok and success and type(stdout) == "string" then
    local count = 0
    for line in stdout:gmatch("[^\r\n]+") do
      add_dir(line)
      count = count + 1
      if count >= 35 then
        break
      end
    end
  end
  add_dir(wezterm.home_dir .. "\\.local\\share\\chezmoi")
  return choices
end

local function project_sessionizer_action(dev_layout)
  return wezterm.action_callback(function(window, pane)
    local choices = list_sessionizer_choices()
    if #choices == 0 then
      return
    end
    local title = dev_layout and "Dev Workspace (2 panes)" or "Project Sessionizer (new tab)"
    window:perform_action(
      act.InputSelector({
        title = title,
        choices = choices,
        fuzzy = true,
        fuzzy_description = title .. " > ",
        action = wezterm.action_callback(function(inner_window, _inner_pane, id, _label)
          if not id or id == "" then
            return
          end
          local mux_win = inner_window:mux_window()
          if not mux_win then
            return
          end
          local tab, new_pane = mux_win:spawn_tab({ cwd = id })
          if tab then
            local norm = id:gsub("\\", "/"):gsub("/+$", "")
            local name = norm:match("([^/]+)$") or norm
            tab:set_title(name)
          end
          if dev_layout and new_pane then
            new_pane:split({
              direction = "Right",
              size = 0.35,
              cwd = id,
            })
          end
        end),
      }),
      pane
    )
  end)
end

-- keymaps
config.keys = {
  {
    key = "Enter",
    mods = "SHIFT",
    action = wezterm.action_callback(function(window, pane)
      local target = detect_tui_target(pane)
      if target == "agy" then
        -- agy ativa ENABLE_VIRTUAL_TERMINAL_INPUT; OpenConsole colapsa Shift+Enter em \r.
        -- Ctrl+J (0x0A) é 100% preservado pelo ConPTY e mapeado em prompt.insert_newline.
        window:perform_action(act.SendKey({ key = "j", mods = "CTRL" }), pane)
      elseif target == "micro" then
        window:perform_action(act.SendString("\r"), pane)
      else
        window:perform_action(act.SendKey({ key = "Enter", mods = "SHIFT" }), pane)
      end
    end),
  },
  {
    key = "Backspace",
    mods = "CTRL",
    action = wezterm.action_callback(function(window, pane)
      local target = detect_tui_target(pane)
      if target == "agy" then
        -- agy ativa ENABLE_VIRTUAL_TERMINAL_INPUT; OpenConsole converte Ctrl+Backspace em 0x08 (ctrl+h = 1 char).
        -- Ctrl+W (0x17) é preservado pelo ConPTY e aciona DeleteWordBackward no textarea do agy.
        window:perform_action(act.SendKey({ key = "w", mods = "CTRL" }), pane)
      elseif target == "micro" then
        -- Com win32-input-mode (?9001h) ativo no OpenConsole.exe, emite explicitamente
        -- KEY_EVENT_RECORD de Alt+Backspace (VK_BACK=8, Sc=14, uChar=127/DEL, LEFT_ALT_PRESSED=2),
        -- acionando o default nativo "Alt-Backspace": "DeleteWordLeft" do micro/tcell.
        window:perform_action(act.SendString("\x1b[8;14;127;1;2;1_\x1b[8;14;127;0;2;1_"), pane)
      else
        window:perform_action(act.SendKey({ key = "Backspace", mods = "CTRL" }), pane)
      end
    end),
  },
  -- Ctrl+Shift+Setas/Home/End no micro/pad (Cs=280: LEFT_CTRL_PRESSED|SHIFT_PRESSED|ENHANCED_KEY)
  micro_ctrl_shift_nav("LeftArrow", "Left", "\x1b[37;75;0;1;280;1_\x1b[37;75;0;0;280;1_"),
  micro_ctrl_shift_nav("RightArrow", "Right", "\x1b[39;77;0;1;280;1_\x1b[39;77;0;0;280;1_"),
  micro_ctrl_shift_nav("UpArrow", "Up", "\x1b[38;72;0;1;280;1_\x1b[38;72;0;0;280;1_"),
  micro_ctrl_shift_nav("DownArrow", "Down", "\x1b[40;80;0;1;280;1_\x1b[40;80;0;0;280;1_"),
  micro_ctrl_shift_nav("Home", nil, "\x1b[36;71;0;1;280;1_\x1b[36;71;0;0;280;1_"),
  micro_ctrl_shift_nav("End", nil, "\x1b[35;79;0;1;280;1_\x1b[35;79;0;0;280;1_"),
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
  -- Shell integration (OSC 133): salta entre prompts anteriores/próximos no scrollback
  { key = "K", mods = "CTRL|SHIFT", action = act.ScrollToPrompt(-1) },
  { key = "J", mods = "CTRL|SHIFT", action = act.ScrollToPrompt(1) },
  -- Copy Mode (Vim scrollback yank) & CharSelect (Nerd Font / Unicode picker)
  { key = "X", mods = "CTRL|SHIFT", action = act.ActivateCopyMode },
  {
    key = "Y",
    mods = "CTRL|SHIFT",
    action = act.CharSelect({ copy_on_select = true, copy_to = "ClipboardAndPrimarySelection" }),
  },
  -- Project Sessionizer fuzzy (aba nomeada / layout dev 2 painéis no CWD do projeto)
  { key = "S", mods = "CTRL|SHIFT", action = project_sessionizer_action(false) },
  { key = "S", mods = "CTRL|SHIFT|ALT", action = project_sessionizer_action(true) },
  {
    key = "o",
    mods = "CTRL|ALT",
    -- toggling opacity: 1.0 (opaco focado, sem Acrylic) <-> padrão da config (Acrylic + 0.8)
    action = wezterm.action_callback(function(window, _)
      local overrides = window:get_config_overrides() or {}
      if overrides.window_background_opacity == 1.0 then
        overrides.window_background_opacity = nil
        overrides.win32_system_backdrop = nil
        overrides.text_background_opacity = nil
        overrides.colors = nil
      else
        overrides.window_background_opacity = 1.0
        overrides.win32_system_backdrop = "Disable"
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
  background = "#080f14",
  foreground = "#f8f2f5", -- base.text
  cursor_border = "#bea3c7", -- accent.rose
  cursor_bg = "#bea3c7", -- accent.rose
  cursor_fg = "#0c0b0f", -- base.background
  selection_bg = "#26222f", -- base.overlay
  selection_fg = "#f8f2f5", -- base.text

  ansi = {
    "#26222f", -- black   (ansi.black)
    "#eb6f92", -- red     (ansi.red)
    "#31748f", -- green   (ansi.green)
    "#f6c177", -- yellow  (ansi.yellow)
    "#9ccfd8", -- blue    (ansi.blue)
    "#c4a7e7", -- magenta (ansi.magenta)
    "#bea3c7", -- cyan    (ansi.cyan)
    "#908caa", -- white   (ansi.white)
  },
  brights = {
    "#6e6a86", -- bright black   (ansi.bright_black)
    "#f093ad", -- bright red     (ansi.bright_red)
    "#3b8dad", -- bright green   (ansi.bright_green)
    "#f9d29d", -- bright yellow  (ansi.bright_yellow)
    "#b9dde4", -- bright blue    (ansi.bright_blue)
    "#d9c7f0", -- bright magenta (ansi.bright_magenta)
    "#d0bcd6", -- bright cyan    (ansi.bright_cyan)
    "#f8f2f5", -- bright white   (ansi.bright_white)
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
-- Direct pwsh.exe path avoids Scoop shim overhead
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

-- Custom open-uri handler: opens file:// links in a read-only nvim split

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
  -- Ctrl+Shift+Clique seleciona toda a zona semântica (output completo de um comando via OSC 133)
  {
    event = { Down = { streak = 1, button = "Left" } },
    mods = "CTRL|SHIFT",
    mouse_reporting = false,
    action = act.SelectTextAtMouseCursor("SemanticZone"),
  },
  {
    event = { Down = { streak = 1, button = "Left" } },
    mods = "CTRL|SHIFT",
    mouse_reporting = true,
    action = act.SelectTextAtMouseCursor("SemanticZone"),
  },
}

local function restore_acrylic(window)
  local current = window:get_config_overrides() or {}
  if current.win32_system_backdrop == "Disable" and current.window_background_opacity == 0.75 then
    current.win32_system_backdrop = nil
    current.window_background_opacity = nil
    window:set_config_overrides(current)
  end
end

local function window_animation_active()
  local temp = os.getenv("TEMP") or os.getenv("TMP")
  local journal = temp and io.open(temp .. "/glazewm-window-animations-active.txt", "r")
  if not journal then
    return false
  end
  journal:close()
  return true
end

local function focused_scratchpad()
  local file = io.open(wezterm.home_dir .. "/.glzr/scratchpad/scratchpad-state.json", "r")
  if not file then
    return false
  end
  local raw = file:read("*a")
  file:close()
  local parsed, state = pcall(wezterm.json_parse, raw)
  if not parsed or type(state) ~= "table" then
    return false
  end
  local term = type(state.namedSlots) == "table" and state.namedSlots.term
  if type(state.activeWindowId) ~= "string" and type(term) ~= "string" then
    return false
  end
  local ok, success, output = pcall(wezterm.run_child_process, { "glazewm.exe", "query", "focused" })
  if not ok or not success then
    return false
  end
  local valid, response = pcall(wezterm.json_parse, output)
  local focused = valid and response and response.data and response.data.focused
  return focused and focused.state and focused.state.type == "floating" and type(focused.id) == "string"
    and (focused.id == state.activeWindowId or focused.id == term)
end

local acrylic_focus = {}
local function refresh_acrylic_on_focus(window)
  if config.win32_system_backdrop ~= "Acrylic" or config.window_background_opacity >= 1 then
    return
  end
  local id = window:window_id()
  local token = {}
  acrylic_focus[id] = window:is_focused() and token or nil
  if not acrylic_focus[id] then
    return
  end
  wezterm.time.call_after(0.07, function()
    if acrylic_focus[id] ~= token then
      return
    end
    acrylic_focus[id] = nil
    if not window:is_focused() then
      return
    end
    local overrides = window:get_config_overrides() or {}
    if overrides.win32_system_backdrop or overrides.window_background_opacity then
      return
    end
    if not window_animation_active() and not focused_scratchpad() then
      return
    end
    if not window:is_focused() then
      return
    end
    overrides.win32_system_backdrop = "Disable"
    overrides.window_background_opacity = 0.75
    window:set_config_overrides(overrides)
    wezterm.time.call_after(0, function()
      restore_acrylic(window)
    end)
  end)
end

-- Focus Trail: publica a posicao exata do cursor de texto ao focar/desfocar a janela
-- (usado por ~/.glzr/focus-trail/glazewm-focus-trail.exe no modo "action").
-- Para desativar, basta comentar este bloco.
wezterm.on("window-focus-changed", function(window, pane)
  refresh_acrylic_on_focus(window)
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

-- ANGLE/EGL (Windows D3D11) 1-frame swapchain resize lag workaround:
-- ANGLE só redimensiona o backbuffer DXGI durante eglSwapBuffers(), então o 1º paint
-- após o GlazeWM encaixar/redimensionar o tile ainda desenha no backbuffer antigo (980x664).
-- Alternar brevemente o right_status com U+200B (invisível, sem reload de config) força um
-- 2º NeedRepaint imediato (~65ms) em vez de ficar congelado ~470ms até o prompt do pwsh.
local _angle_resize_seq = {}
wezterm.on("window-resized", function(window, _pane)
  local ok_id, win_id = pcall(function()
    return window:window_id()
  end)
  if not ok_id or not win_id then
    return
  end
  local seq = (_angle_resize_seq[win_id] or 0) + 1
  _angle_resize_seq[win_id] = seq
  pcall(function()
    window:set_right_status("\226\128\139")
  end)
  wezterm.time.call_after(0.008, function()
    if _angle_resize_seq[win_id] ~= seq then
      return
    end
    pcall(function()
      window:set_right_status("")
    end)
  end)
end)

-- and finally, return the configuration to wezterm
return config
