return {
  {
    "rose-pine/neovim",
    name = "rose-pine",
    lazy = false,
    priority = 1000,
    config = function()
      require("rose-pine").setup({
        variant = "main",
        dark_variant = "main",
        dim_inactive_windows = false,
        extend_background_behind_borders = true,
        styles = {
          bold = true,
          italic = true,
          transparency = true,
        },
        palette = {
          main = {
            base    = "#0c0b0f",
            surface = "#1a1720",
            overlay = "#26222f",
            muted   = "#6e6a86",
            subtle  = "#908caa",
            text    = "#f8f2f5",
            love    = "#eb6f92",
            gold    = "#f6c177",
            rose    = "#bea3c7",
            pine    = "#31748f",
            foam    = "#9ccfd8",
            iris    = "#c4a7e7",
          },
        },
        highlight_groups = {
          Normal = { bg = "none" },
          NormalFloat = { bg = "#1a1720" },
          FloatBorder = { fg = "#bea3c7", bg = "#1a1720" },
          LineNr = { fg = "#6e6a86" },
          CursorLineNr = { fg = "#bea3c7", bold = true },
          Visual = { bg = "#26222f" },
          Search = { fg = "#0c0b0f", bg = "#f6c177" },
          IncSearch = { fg = "#0c0b0f", bg = "#bea3c7" },
          WinSeparator = { fg = "#26222f", bg = "none" },
          TelescopeNormal = { bg = "#1a1720" },
          TelescopeBorder = { fg = "#bea3c7", bg = "#1a1720" },
          TelescopeSelection = { bg = "#26222f", fg = "#f8f2f5" },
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
    lazy = false,
    priority = 1000,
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
