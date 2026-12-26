return {
  {
    "rose-pine/neovim",
    name = "rose-pine",
    lazy = false,
    priority = 1000,
    config = function()
      local p = require("palette")
      local is_light = p.appearance == "light"
      local is_transparent = p.transparent ~= false
      vim.o.background = is_light and "light" or "dark"
      local pal = {
        base    = p.base,
        surface = p.surface,
        overlay = p.overlay,
        muted   = p.muted,
        subtle  = p.subtle,
        text    = p.text,
        love    = p.love,
        gold    = p.gold,
        rose    = p.rose,
        pine    = p.pine,
        foam    = p.foam,
        iris    = p.iris,
      }
      require("rose-pine").setup({
        variant = is_light and "dawn" or "main",
        dark_variant = "main",
        dim_inactive_windows = false,
        extend_background_behind_borders = true,
        styles = {
          bold = true,
          italic = true,
          transparency = is_transparent,
        },
        palette = {
          main = pal,
          dawn = pal,
        },
        highlight_groups = {
          Normal = { bg = is_transparent and "none" or p.base },
          NormalFloat = { bg = p.surface },
          FloatBorder = { fg = p.rose, bg = p.surface },
          LineNr = { fg = p.muted },
          CursorLineNr = { fg = p.rose, bold = true },
          Visual = { bg = p.overlay },
          Search = { fg = p.base, bg = p.gold },
          IncSearch = { fg = p.base, bg = p.rose },
          WinSeparator = { fg = p.overlay, bg = "none" },
          TelescopeNormal = { bg = p.surface },
          TelescopeBorder = { fg = p.rose, bg = p.surface },
          TelescopeSelection = { bg = p.overlay, fg = p.text },
        },
      })
    end,
  },
  { "vim-scripts/newsprint.vim" },
  { "gbprod/nord.nvim" },
  { "slugbyte/lackluster.nvim", },
  { "vim-scripts/zenesque.vim", },
  { "jaredgorski/fogbell.vim", },
  { "oahlen/iceberg.nvim", },
  { "Skardyy/makurai-nvim", },
  { "ellisonleao/gruvbox.nvim" },
  { "jnurmine/Zenburn", },
  { "RRethy/base16-nvim", },
  {
    "sainnhe/gruvbox-material",
    config = function()
      vim.g.gruvbox_material_background = "hard"
    end,
  },
  {
    "blazkowolf/gruber-darker.nvim",
    opts = {
      bold = false,
    },
  },
  {
    "zenbones-theme/zenbones.nvim",
    dependencies = "rktjmp/lush.nvim",
    lazy = true,
    italic = false,
  },
  {
    "vague2k/vague.nvim",
    config = function()
      require("vague").setup({
        -- optional configuration here
        -- transparent = true,
        style = {
          -- "none" is the same thing as default. But "italic" and "bold" are also valid options
          boolean = "none",
          number = "none",
          float = "none",
          error = "none",
          comments = "none",
          conditionals = "none",
          functions = "none",
          headings = "bold",
          operators = "none",
          strings = "none",
          variables = "none",

          -- keywords
          keywords = "none",
          keyword_return = "none",
          keywords_loop = "none",
          keywords_label = "none",
          keywords_exception = "none",

          -- builtin
          builtin_constants = "none",
          builtin_functions = "none",
          builtin_types = "none",
          builtin_variables = "none",
        },
        colors = {
          func = "#bc96b0",
          keyword = "#787bab",
          -- string = "#d4bd98",
          string = "#8a739a",
          -- string = "#f2e6ff",
          -- number = "#f2e6ff",
          -- string = "#d8d5b1",
          number = "#8f729e",
          -- type = "#dcaed7",
        },
      })
    end,
  },
}
