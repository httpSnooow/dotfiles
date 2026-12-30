return {
  "folke/trouble.nvim",
  cmd = "Trouble",
  dependencies = { "nvim-tree/nvim-web-devicons" },
  keys = {
    { "<leader>xx", "<cmd>Trouble diagnostics toggle<cr>", desc = "Diagnostics (Trouble)" },
    { "<leader>xX", "<cmd>Trouble diagnostics toggle filter.buf=0<cr>", desc = "Buffer diagnostics (Trouble)" },
    { "<leader>xs", "<cmd>Trouble symbols toggle focus=false<cr>", desc = "Document symbols (Trouble)" },
    { "<leader>xr", "<cmd>Trouble lsp toggle focus=false win.position=right<cr>", desc = "LSP defs/refs (Trouble)" },
    { "<leader>xq", "<cmd>Trouble qflist toggle<cr>", desc = "Quickfix list (Trouble)" },
    { "<leader>xl", "<cmd>Trouble loclist toggle<cr>", desc = "Location list (Trouble)" },
  },
  config = function(_, opts)
    local function apply_highlights()
      local ok, p = pcall(require, "palette")
      if not ok then
        return
      end
      local bg = p.transparent ~= false and "NONE" or p.surface
      vim.api.nvim_set_hl(0, "TroubleNormal", { fg = p.text, bg = bg })
      vim.api.nvim_set_hl(0, "TroubleNormalNC", { fg = p.subtle, bg = bg })
      vim.api.nvim_set_hl(0, "TroubleCount", { fg = p.base, bg = p.rose, bold = true })
      vim.api.nvim_set_hl(0, "TroubleDirectory", { fg = p.foam })
      vim.api.nvim_set_hl(0, "TroublePos", { fg = p.muted })
    end

    apply_highlights()
    vim.api.nvim_create_autocmd("ColorScheme", {
      group = vim.api.nvim_create_augroup("PaletteTroubleHighlights", { clear = true }),
      callback = apply_highlights,
    })

    require("trouble").setup(opts)
  end,
  opts = {
    focus = true,
    warn_no_results = false,
    open_no_results = true,
    win = {
      border = "rounded",
    },
  },
}
