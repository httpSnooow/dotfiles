return {
  "MagicDuck/grug-far.nvim",
  cmd = "GrugFar",
  keys = {
    {
      "<leader>sr",
      function()
        require("grug-far").open({ transient = true })
      end,
      desc = "Search & Replace (project)",
    },
    {
      "<leader>sw",
      function()
        require("grug-far").open({
          transient = true,
          prefills = { search = vim.fn.expand("<cword>") },
        })
      end,
      mode = "n",
      desc = "Search & Replace word under cursor",
    },
    {
      "<leader>sw",
      function()
        require("grug-far").with_visual_selection({ transient = true })
      end,
      mode = "v",
      desc = "Search & Replace selection",
    },
    {
      "<leader>sf",
      function()
        require("grug-far").open({
          transient = true,
          prefills = { paths = vim.fn.expand("%") },
        })
      end,
      desc = "Search & Replace (current file)",
    },
  },
  config = function(_, opts)
    local function apply_highlights()
      local ok, p = pcall(require, "palette")
      if not ok then
        return
      end
      vim.api.nvim_set_hl(0, "GrugFarHelpHeader", { fg = p.rose, bold = true })
      vim.api.nvim_set_hl(0, "GrugFarHelpHeaderKey", { fg = p.gold, bold = true })
      vim.api.nvim_set_hl(0, "GrugFarInputLabel", { fg = p.foam, bold = true })
      vim.api.nvim_set_hl(0, "GrugFarResultsHeader", { fg = p.iris, bold = true })
      vim.api.nvim_set_hl(0, "GrugFarResultsMatch", { fg = p.base, bg = p.gold, bold = true })
      vim.api.nvim_set_hl(0, "GrugFarResultsLineNo", { fg = p.muted })
      vim.api.nvim_set_hl(0, "GrugFarResultsChangeIndicator", { fg = p.pine })
    end

    apply_highlights()
    vim.api.nvim_create_autocmd("ColorScheme", {
      group = vim.api.nvim_create_augroup("PaletteGrugFarHighlights", { clear = true }),
      callback = apply_highlights,
    })

    require("grug-far").setup(opts)
  end,
  opts = {
    headerMaxWidth = 80,
    windowCreationCommand = "vsplit",
    transient = true,
  },
}
