-- =============================================================================
-- Alpha Dashboard — Rose Pine x Nebula (httpSnooow · Terminal Dossier)
-- =============================================================================
return {
  "goolord/alpha-nvim",
  event = "VimEnter",
  dependencies = {
    "echasnovski/mini.icons",
  },

  config = function()
    local alpha = require("alpha")
    local dashboard = require("alpha.themes.dashboard")
    local dash_utils = require("utils.dashboard")

    dash_utils.setup_dashboard_image_colors()

    -- Re-apply highlights if colorscheme is switched later
    local group = vim.api.nvim_create_augroup("RosePineAlphaHighlights", { clear = true })
    vim.api.nvim_create_autocmd("ColorScheme", {
      group = group,
      callback = function()
        dash_utils.setup_dashboard_image_colors()
      end,
    })

    -- Build highlighted text line from { { "hl", "text" }, ... } segments using exact UTF-8 byte offsets
    local function build_segmented_line(segments)
      local chunks = {}
      local hl = {}
      local pos = 0
      for _, seg in ipairs(segments) do
        local hl_name, text = seg[1], seg[2]
        local len = #text
        table.insert(chunks, text)
        if hl_name and len > 0 then
          table.insert(hl, { hl_name, pos, pos + len })
        end
        pos = pos + len
      end
      return table.concat(chunks), hl
    end

    -- Ghost pixel silhouette (matching fastfetch/ghost-halfblock.txt & guideus.tech avatar)
    local ghost_lines = {
      { "AlphaGhostTop",   "     ▄▄▀▀▀▀▄       " },
      { "AlphaGhostTop",   "    ▀████████▄     " },
      { "AlphaGhostTop",   "    █▀██▀▀████     " },
      { "AlphaGhostUpper", " ▄▄▀▀▀▀█▀█▀▀██▄    " },
      { "AlphaGhostUpper", "▄▀█▀██▀▀█▀██▀██    " },
      { "AlphaGhostUpper", "█▀▀█████▀▀███▀█    " },
      { "AlphaGhostLower", " ▀▀█████▀▀█▀████   " },
      { "AlphaGhostLower", "   ███████▀█████   " },
      { "AlphaGhostLower", "   ████████████▀▄  " },
      { "AlphaGhostTail",  "    ▀▀▀▀▀███████▀  " },
      { "AlphaGhostTail",  "    ▀▀███▀▀▀▀▀▀▀▀█▄" },
    }

    local header_val = {}
    local header_hl = {}
    for _, item in ipairs(ghost_lines) do
      table.insert(header_val, item[2])
      table.insert(header_hl, { { item[1], 0, #item[2] } })
    end

    -- Blank separator + Starship eyebrow + 6-dot Rose Pine palette bar
    table.insert(header_val, "")
    table.insert(header_hl, {})

    local prompt_user = vim.env.DOTFILES_PROMPT_USER or vim.env.USERNAME or "user"
    local prompt_host = vim.env.DOTFILES_GITHUB_USER or vim.fn.hostname()

    local prompt_line_1, prompt_hl_1 = build_segmented_line({
      { "AlphaPromptBracket", "┌[" },
      { "AlphaPromptUser",    prompt_user },
      { "AlphaPromptAt",      "@" },
      { "AlphaPromptHost",    prompt_host },
      { "AlphaPromptBracket", "]" },
    })
    table.insert(header_val, prompt_line_1)
    table.insert(header_hl, prompt_hl_1)

    local prompt_line_2, prompt_hl_2 = build_segmented_line({
      { "AlphaPromptBracket", "└[" },
      { "AlphaPromptPath",    "~/nvim" },
      { "AlphaPromptBracket", "]" },
      { "AlphaPromptLambda",  " λ  " },
      { "AlphaPromptMeta",    "rose-pine · nebula" },
    })
    table.insert(header_val, prompt_line_2)
    table.insert(header_hl, prompt_hl_2)

    table.insert(header_val, "")
    table.insert(header_hl, {})

    local dots_line, dots_hl = build_segmented_line({
      { "AlphaDotLove", "●" }, { nil, "  " },
      { "AlphaDotGold", "●" }, { nil, "  " },
      { "AlphaDotRose", "●" }, { nil, "  " },
      { "AlphaDotPine", "●" }, { nil, "  " },
      { "AlphaDotFoam", "●" }, { nil, "  " },
      { "AlphaDotIris", "●" },
    })
    table.insert(header_val, dots_line)
    table.insert(header_hl, dots_hl)

    dashboard.section.header.val = header_val
    dashboard.section.header.opts.hl = header_hl
    dashboard.section.header.opts.position = "center"

    -- Clean keyboard-first button builder (λ in iris, label in text, shortcut in rose)
    local function btn(sc, label, cmd)
      local prefix = "λ  "
      local text = prefix .. label
      local b = dashboard.button(sc, text, cmd)
      b.opts.hl = {
        { "AlphaButtonIcon",  0, #prefix },
        { "AlphaButtonLabel", #prefix, #text },
      }
      b.opts.hl_shortcut = "AlphaButtonShortcut"
      b.opts.width = 42
      return b
    end

    dashboard.section.buttons.val = {
      btn("b", "Browse files",       ":Yazi<CR>"),
      btn("z", "Browse directories", ":Telescope zoxide list<CR>"),
      btn("f", "Find file",          ":Telescope find_files<CR>"),
      btn("g", "Live grep",          ":Telescope live_grep<CR>"),
      btn("r", "Recent files",       ":Telescope oldfiles<CR>"),
      btn("e", "New file",           ":ene <BAR> startinsert<CR>"),
      btn("l", "Plugins",            ":Lazy<CR>"),
      btn("q", "Quit",               ":qa<CR>"),
    }
    dashboard.section.buttons.opts.spacing = 1

    -- Minimal dynamic footer with Neovim version & Lazy startup telemetry
    local function build_footer()
      local v = vim.version()
      local version_str = string.format("neovim v%d.%d.%d", v.major, v.minor, v.patch)
      local ok, lazy = pcall(require, "lazy")
      if ok and lazy.stats then
        local stats = lazy.stats()
        local ms = math.floor(stats.startuptime * 100 + 0.5) / 100
        return string.format("%s  ·  %d/%d plugins  ·  %.1fms", version_str, stats.loaded, stats.count, ms)
      end
      return version_str .. "  ·  rose-pine × nebula"
    end

    dashboard.section.footer.val = build_footer()
    dashboard.section.footer.opts.hl = "AlphaFooter"
    dashboard.section.footer.opts.position = "center"

    dashboard.opts.layout = {
      { type = "padding", val = 3 },
      dashboard.section.header,
      { type = "padding", val = 2 },
      dashboard.section.buttons,
      { type = "padding", val = 2 },
      dashboard.section.footer,
    }

    alpha.setup(dashboard.opts)

    vim.api.nvim_create_autocmd("User", {
      group = group,
      pattern = "LazyVimStarted",
      callback = function()
        dashboard.section.footer.val = build_footer()
        pcall(vim.cmd.AlphaRedraw)
      end,
    })
  end,
}
