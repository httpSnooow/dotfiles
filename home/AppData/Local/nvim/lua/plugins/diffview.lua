return {
  "sindrets/diffview.nvim",
  cmd = { "DiffviewOpen", "DiffviewClose", "DiffviewFileHistory", "DiffviewRefresh" },
  keys = {
    { "<leader>gd", "<cmd>DiffviewOpen<cr>", desc = "Git Diffview open" },
    { "<leader>gD", "<cmd>DiffviewClose<cr>", desc = "Git Diffview close" },
    { "<leader>gh", "<cmd>DiffviewFileHistory %<cr>", desc = "Git file history (current)" },
    { "<leader>gH", "<cmd>DiffviewFileHistory<cr>", desc = "Git repo history" },
  },
  config = function()
    local function apply_highlights()
      local ok, p = pcall(require, "palette")
      if not ok then
        return
      end
      vim.api.nvim_set_hl(0, "DiffAdd", { bg = p.diff_add })
      vim.api.nvim_set_hl(0, "DiffDelete", { fg = p.love, bg = p.diff_delete })
      vim.api.nvim_set_hl(0, "DiffChange", { bg = p.surface })
      vim.api.nvim_set_hl(0, "DiffText", { fg = p.gold, bg = p.overlay, bold = true })
      vim.api.nvim_set_hl(0, "DiffviewFilePanelTitle", { fg = p.rose, bold = true })
      vim.api.nvim_set_hl(0, "DiffviewFilePanelCounter", { fg = p.foam })
      vim.api.nvim_set_hl(0, "DiffviewStatusAdded", { fg = p.pine })
      vim.api.nvim_set_hl(0, "DiffviewStatusModified", { fg = p.gold })
      vim.api.nvim_set_hl(0, "DiffviewStatusDeleted", { fg = p.love })
    end

    apply_highlights()
    vim.api.nvim_create_autocmd("ColorScheme", {
      group = vim.api.nvim_create_augroup("PaletteDiffviewHighlights", { clear = true }),
      callback = apply_highlights,
    })

    require("diffview").setup({
      enhanced_diff_hl = true,
      use_icons = true,
      view = {
        merge_tool = {
          layout = "diff3_mixed",
        },
      },
      file_panel = {
        win_config = {
          position = "left",
          width = 34,
        },
      },
    })
  end,
}
